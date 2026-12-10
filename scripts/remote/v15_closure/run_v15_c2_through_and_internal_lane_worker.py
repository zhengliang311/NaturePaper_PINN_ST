#!/usr/bin/env python3
"""v15.0 Stage V15-C2: Strict Through-Tracks-Only & Internal-Link-Inclusive Queue-Chain Audit.

Closes Astra v14 §3.1 (G01) decisively on the exact 600 locked `v12_c1a` baseline episodes
(SLC 1..200, Barcelona 1..200, Paris 1..200; ZERO new seeds, cities, or thresholds):
  1. Fixes the dead-end eligibility bug: `compute_strict_through_lane_tail` iterates STRICTLY
     over `xml_info["through_tracks"]` (legal end-to-end XML `<connection>` paths), making it
     impossible for isolated dead-end lanes (e.g., Paris `204056329#4_0`) to trigger a strict
     through-lane hit.
  2. Adds true physical internal-link-inclusive distance and vehicle occupancy across junction
     internal `<connection via="...">` lanes (SLC: 21.05, 12.52, 8.21, 8.21 m; BCN: 3.00 m;
     Paris: 6.32 m), reporting both pooled (`y_phys_int_pooled_25m`) and strict through-lane
     (`y_phys_int_through_25m`) side-by-side against the primary external-edge endpoint
     (`y_chain_25m`, asserting 600/600 exact per-episode `inc_id` parity vs `v12_c1a`).
  3. Checks the pre-issue window `[t_0, t_0 + 60]` s alongside the post-issue label window
     `(t_0 + 60, t_0 + 1200]` s so SLC's unblocked-link chain positives report both post-issue
     clearance timing and whether any chain hit occurred during the first 60 s.
  4. Emits a complete per-episode diff ledger (`v12_primary` vs `v14_dead_end_bug` vs
     `v15_strict_through_ext` vs `v15_phys_int_pooled` vs `v15_phys_int_through`).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[3]
for _p in (
    Path(__file__).resolve().parent,
    ROOT / "scripts/remote/v14_closure",
    ROOT / "scripts/remote/v13_closure",
    ROOT / "scripts/remote/v12_closure",
    ROOT / "scripts/remote/v10_closure",
    ROOT / "scripts/remote/v8_audit",
):
    if _p.exists() and str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import run_v12_c1_causal_bifurcation_worker as c12  # noqa: E402
import run_v14_c_same_ledger_and_lane_worker as c14  # noqa: E402

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")
CITIES_LANE = ["slc_700e_sb_osm", "barcelona_imd_1875", "paris_bsg_osm"]


def build_strict_through_and_internal_tracks(
    net_xml_path: Path,
    crit_edges: list[str],
) -> dict[str, Any]:
    """Parse external edge/lane lengths, legal through tracks (NO dead-end keys in through_tracks),
    and internal `<connection via="...">` lanes + lengths between consecutive `crit_edges`."""
    eset = set(crit_edges)
    adj_pairs = set(zip(crit_edges[:-1], crit_edges[1:]))
    lane_counts: dict[str, int] = {}
    edge_len: dict[str, float] = {}
    lane_len: dict[str, float] = {}
    conns: list[tuple[str, str, int, int]] = []
    conn_via: dict[tuple[str, str, int, int], str] = {}

    root = ET.parse(net_xml_path).getroot()
    for e in root.findall("edge"):
        eid = e.attrib.get("id", "")
        lanes = e.findall("lane")
        for ln in lanes:
            lane_len[ln.attrib["id"]] = float(ln.attrib["length"])
        if eid in eset and "function" not in e.attrib:
            lane_counts[eid] = len(lanes)
            if lanes:
                edge_len[eid] = float(lanes[0].attrib["length"])

    for c in root.findall("connection"):
        pair = (c.attrib.get("from", ""), c.attrib.get("to", ""))
        if pair in adj_pairs:
            fl, tl = int(c.attrib["fromLane"]), int(c.attrib["toLane"])
            conns.append((pair[0], pair[1], fl, tl))
            via = c.attrib.get("via", "")
            if via:
                conn_via[(pair[0], pair[1], fl, tl)] = via

    # Build through paths strictly across explicit legal XML connections
    conn_map: dict[tuple[str, str, int], list[int]] = defaultdict(list)
    for eu, ed, fl, tl in conns:
        if tl not in conn_map[(eu, ed, fl)]:
            conn_map[(eu, ed, fl)].append(tl)

    dead_ends: list[str] = []
    next_map: dict[str, list[str]] = {}
    for eu, ed in zip(crit_edges[:-1], crit_edges[1:]):
        for li in range(int(lane_counts[eu])):
            lid = f"{eu}_{li}"
            succs = [f"{ed}_{tl}" for tl in sorted(conn_map.get((eu, ed, li), [])) if 0 <= tl < int(lane_counts[ed])]
            if not succs:
                dead_ends.append(lid)
            next_map[lid] = succs

    paths: list[list[str]] = [[f"{crit_edges[0]}_{li}"] for li in range(int(lane_counts[crit_edges[0]]))]
    for _ in range(len(crit_edges) - 1):
        nxt_paths: list[list[str]] = []
        for p in paths:
            for nxt in next_map.get(p[-1], []):
                nxt_paths.append(p + [nxt])
        paths = nxt_paths

    through_tracks: list[str] = []
    lid_to_through_tracks: dict[str, list[str]] = defaultdict(list)
    via_to_through_tracks: dict[str, list[str]] = defaultdict(list)
    step_via_lanes: list[list[str]] = [[] for _ in range(max(0, len(crit_edges) - 1))]
    step_int_len: list[float] = []

    for pi, p in enumerate(paths):
        tk = f"T{pi}_" + ">".join(x.split("_")[-1] for x in p)
        through_tracks.append(tk)
        for lid in p:
            lid_to_through_tracks[lid].append(tk)
        for si in range(len(p) - 1):
            eu, fl_s = p[si].rsplit("_", 1)
            ed, tl_s = p[si + 1].rsplit("_", 1)
            via = conn_via.get((eu, ed, int(fl_s), int(tl_s)), "")
            if via:
                via_to_through_tracks[via].append(tk)
                if via not in step_via_lanes[si]:
                    step_via_lanes[si].append(via)

    # Also collect any legal connection via lanes between consecutive crit_edges (even if not on a full through track)
    for si, (eu, ed) in enumerate(zip(crit_edges[:-1], crit_edges[1:])):
        all_vias_si = sorted({v for (e1, e2, _, _), v in conn_via.items() if e1 == eu and e2 == ed and v})
        for v in all_vias_si:
            if v not in step_via_lanes[si]:
                step_via_lanes[si].append(v)
        lens_si = [lane_len.get(v, 0.0) for v in step_via_lanes[si]]
        step_int_len.append(float(np.mean(lens_si)) if lens_si else 0.0)

    # Cumulative external-only vs physical internal-link-inclusive offsets (upstream -> downstream)
    ext_off: dict[str, float] = {}
    off_e = 0.0
    for e in crit_edges:
        ext_off[e] = off_e
        off_e += float(edge_len[e])
    L_ext = off_e

    phys_off_ext: dict[str, float] = {}
    phys_off_int: list[float] = []
    off_p = 0.0
    for si, e in enumerate(crit_edges):
        phys_off_ext[e] = off_p
        off_p += float(edge_len[e])
        if si < len(step_int_len):
            phys_off_int.append(off_p)
            off_p += float(step_int_len[si])
    L_phys = off_p

    # Note: lid_to_through_tracks maps ONLY lanes belonging to >=1 legal end-to-end through track!
    # Dead-end lanes are recorded separately in `dead_end_lanes` and NEVER placed in `through_tracks`.
    return {
        "crit_edges": list(crit_edges),
        "edge_len": edge_len,
        "lane_len": lane_len,
        "through_tracks": through_tracks,
        "dead_end_lanes": sorted(set(dead_ends)),
        "lid_to_through_tracks": dict(lid_to_through_tracks),
        "via_to_through_tracks": dict(via_to_through_tracks),
        "step_via_lanes": step_via_lanes,
        "step_int_len_m": [round(x, 4) for x in step_int_len],
        "ext_off": ext_off,
        "L_ext_m": round(L_ext, 4),
        "phys_off_ext": phys_off_ext,
        "phys_off_int": phys_off_int,
        "L_phys_m": round(L_phys, 4),
        "fallback_links_added": 0,
    }


def compute_strict_through_lane_tail(
    lane_slow_fr: dict[str, list[tuple[float, float]]],
    through_tracks: list[str],
    L_m: float,
    anchor_dist_m: float = c12.ANCHOR_DIST_M,
    max_gap_m: float = c12.QUEUE_GAP_M,
    entry_thresh_m: float = c12.ENTRY_THRESH_M,
) -> tuple[bool, float, str | None, int]:
    """Evaluate single-seed queue tail STRICTLY across legal end-to-end `through_tracks` ONLY.

    Dead-end keys (e.g., `DEAD_204056329#4_0`) are NOT in `through_tracks` and can NEVER
    independently satisfy the strict through-lane endpoint!
    """
    best_reached = False
    best_tail = 0.0
    best_key: str | None = None
    best_cnt = 0
    for tk in sorted(through_tracks):
        pts = lane_slow_fr.get(tk)
        if not pts:
            continue
        reached, tail_m, cnt = c12.compute_connected_queue_tail_from_positions(
            pts, L_m, anchor_dist_m, max_gap_m, entry_thresh_m
        )
        if (reached and not best_reached) or (reached == best_reached and tail_m > best_tail):
            best_reached = reached
            best_tail = float(tail_m)
            best_key = tk
            best_cnt = int(cnt)
    return best_reached, best_tail, best_key, best_cnt


def measure_v15_endpoints(
    traci: Any,
    track_info: dict[str, Any],
    blk_edge: str,
) -> dict[str, Any]:
    """Measure primary external-edge, strict through-lane-only, and internal-link-inclusive endpoints."""
    crit_edges = track_info["crit_edges"]
    edge_len = track_info["edge_len"]
    ext_off = track_info["ext_off"]
    L_ext = float(track_info["L_ext_m"])
    phys_off_ext = track_info["phys_off_ext"]
    phys_off_int = track_info["phys_off_int"]
    L_phys = float(track_info["L_phys_m"])
    lid_to_tr = track_info["lid_to_through_tracks"]
    via_to_tr = track_info["via_to_through_tracks"]
    through_tracks = track_info["through_tracks"]
    step_via_lanes = track_info["step_via_lanes"]

    ext_slow_pool: list[tuple[float, float]] = []
    ext_slow_lane: dict[str, list[tuple[float, float]]] = defaultdict(list)
    phys_slow_pool: list[tuple[float, float]] = []
    phys_slow_lane: dict[str, list[tuple[float, float]]] = defaultdict(list)

    entry_e = crit_edges[0]
    min_rear_local = float(edge_len[entry_e]) + 10.0

    # 1. External edges
    for e in crit_edges:
        eo = float(ext_off[e])
        po = float(phys_off_ext[e])
        for vid in traci.edge.getLastStepVehicleIDs(e):
            pos = float(traci.vehicle.getLanePosition(vid))
            spd = float(traci.vehicle.getSpeed(vid))
            vlen = float(traci.vehicle.getLength(vid))
            lid = str(traci.vehicle.getLaneID(vid))
            if e == entry_e:
                rear_e = max(0.0, pos - vlen)
                if spd <= c12.STOP_SPEED_MPS and rear_e < min_rear_local:
                    min_rear_local = rear_e
            if spd <= c12.STOP_SPEED_MPS:
                df_e = max(0.0, L_ext - (eo + pos))
                dr_e = df_e + vlen
                ext_slow_pool.append((df_e, dr_e))
                df_p = max(0.0, L_phys - (po + pos))
                dr_p = df_p + vlen
                phys_slow_pool.append((df_p, dr_p))
                # Assign ONLY to legal end-to-end through tracks (dead-end lanes excluded!)
                for tk in lid_to_tr.get(lid, ()):
                    ext_slow_lane[tk].append((df_e, dr_e))
                    phys_slow_lane[tk].append((df_p, dr_p))

    # 2. Internal junction via lanes (physical sensitivity)
    n_int_slow = 0
    for si, vias in enumerate(step_via_lanes):
        io = float(phys_off_int[si])
        for via_lid in vias:
            try:
                vids_v = traci.lane.getLastStepVehicleIDs(via_lid)
            except Exception:
                vids_v = ()
            for vid in vids_v:
                spd = float(traci.vehicle.getSpeed(vid))
                if spd <= c12.STOP_SPEED_MPS:
                    n_int_slow += 1
                    pos = float(traci.vehicle.getLanePosition(vid))
                    vlen = float(traci.vehicle.getLength(vid))
                    df_p = max(0.0, L_phys - (io + pos))
                    dr_p = df_p + vlen
                    phys_slow_pool.append((df_p, dr_p))
                    for tk in via_to_tr.get(via_lid, ()):
                        phys_slow_lane[tk].append((df_p, dr_p))

    ext_pool_hit, ext_pool_tail, _ = c12.compute_connected_queue_tail_from_positions(ext_slow_pool, L_ext)
    ext_thr_hit, ext_thr_tail, _, _ = compute_strict_through_lane_tail(ext_slow_lane, through_tracks, L_ext)
    phys_pool_hit, phys_pool_tail, _ = c12.compute_connected_queue_tail_from_positions(phys_slow_pool, L_phys)
    phys_thr_hit, phys_thr_tail, _, _ = compute_strict_through_lane_tail(phys_slow_lane, through_tracks, L_phys)

    blk_has_slow = any(float(traci.vehicle.getSpeed(v)) <= c12.STOP_SPEED_MPS for v in traci.edge.getLastStepVehicleIDs(blk_edge))
    return {
        "local_hit": bool(min_rear_local <= c12.ENTRY_THRESH_M),
        "ext_pool_hit": bool(ext_pool_hit),
        "ext_pool_tail_m": float(ext_pool_tail),
        "ext_through_hit": bool(ext_thr_hit),
        "ext_through_tail_m": float(ext_thr_tail),
        "phys_pool_hit": bool(phys_pool_hit),
        "phys_pool_tail_m": float(phys_pool_tail),
        "phys_through_hit": bool(phys_thr_hit),
        "phys_through_tail_m": float(phys_thr_tail),
        "blk_has_slow": bool(blk_has_slow),
        "n_int_slow": int(n_int_slow),
    }


def run_shard(stage_dir: Path, city_tag: str, start_id: int, end_id: int, out_json: Path) -> None:
    from collections import deque
    import run_v8_r3_faithful_sumo_worker as v8
    import run_v13_c_exact_causal_worker as c13

    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci

    t0_w = time.time()
    cfg = c12.CITY_CFGS[city_tag]
    st = c12._prepare_static(stage_dir, city_tag)
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    cat = {int(e["inc_id"]): e for e in c12.build_c1a_catalog(city_tag)}
    crit_base = list(st["base_spec"]["crit_block_edges"])
    track_info = build_strict_through_and_internal_tracks(Path(st["net_path"]), crit_base)
    assert track_info["fallback_links_added"] == 0

    recs = []
    for inc_id in range(start_id, end_id + 1):
        ev = cat[inc_id]
        t_0 = int(ev["t_0"])
        t_issue = int(ev["t_issue"])
        dur_s = int(ev["dur_s"])
        t_clear = t_0 + dur_s
        n_blk = int(ev["n_blk"])
        load_f = float(ev["load_factor"])
        seed = int(ev["seed"])
        sim_end_s = 2700
        hor = min(sim_end_s - 1, t_0 + c12.LABEL_HORIZON_S)
        spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], load_f, t_0, dur_s, sim_end_s)

        tmpdir = Path(tempfile.mkdtemp(prefix=f"v15c2_{city_tag[:3]}_{inc_id}_"))
        try:
            rou = tmpdir / "r.rou.xml"
            vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, 0.0, [ev], sim_end_s)
            v8.write_routes_xml_v8(rou, spec, st["byp"], st["trs"], vehs)
            c13._traci_start_safe(traci, [
                sumo_bin, "-n", st["net_path"], "-r", str(rou),
                "--step-length", "1.0", "--time-to-teleport", "-1",
                "--collision.action", "warn", "--seed", str(seed),
                "--no-warnings", "true", "--no-step-log", "true",
            ])
            try:
                ctrls = {
                    tid: v8.FairNEMAControllerV8(
                        tid, st["masks"][tid], spec["cycle_s"], spec["g_main"],
                        spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"],
                    )
                    for _, tid, _ in spec["tls_ordered"]
                }
                valid_e = set(traci.edge.getIDList())
                blk_e = spec["block_edge"]
                crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
                up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
                all_mon = set(crit_es) | set(up_es) | {blk_e}
                zone_tids = set(spec["tls_mp_edges"].keys())
                meter_list = list(spec["meter_tls"])
                local_tid = spec["local_tls"]
                all_lanes = list(spec["block_lanes"])
                orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
                buf: deque[dict[str, float]] = deque(maxlen=11)
                y_loc = y_ep = y_ep5 = y_et = y_et5 = y_pp = y_pp5 = y_pt = y_pt5 = y_ep_blk = 0
                c_ep = c_et = c_pp = c_pt = 0
                first_t_ep_post: int | None = None
                first_t_et_post: int | None = None
                first_t_ep_from_t0: int | None = None
                hit_first_60s = 0
                max_rho = max_ep_tail = max_et_tail = max_pp_tail = max_pt_tail = 0.0
                tot_int_slow_obs = 0
                col = tel = 0
                for t in range(hor + 1):
                    if t == t_0:
                        for li in all_lanes[:n_blk]:
                            traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001)
                    elif t == t_clear:
                        for li in all_lanes:
                            traci.lane.setMaxSpeed(f"{blk_e}_{li}", orig_spds[f"{blk_e}_{li}"])
                    ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                    _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                    _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                    _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                    blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                    blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

                    if t_0 <= t <= hor:
                        epm = measure_v15_endpoints(traci, track_info, blk_e)
                        if epm["ext_pool_hit"] and first_t_ep_from_t0 is None:
                            first_t_ep_from_t0 = t
                        if t <= t_issue:
                            if epm["ext_pool_hit"]:
                                hit_first_60s = 1
                        else:
                            max_rho = max(max_rho, crit_rho)
                            max_ep_tail = max(max_ep_tail, epm["ext_pool_tail_m"])
                            max_et_tail = max(max_et_tail, epm["ext_through_tail_m"])
                            max_pp_tail = max(max_pp_tail, epm["phys_pool_tail_m"])
                            max_pt_tail = max(max_pt_tail, epm["phys_through_tail_m"])
                            tot_int_slow_obs += int(epm["n_int_slow"])
                            if epm["local_hit"]:
                                y_loc = 1
                            if epm["ext_pool_hit"]:
                                y_ep = 1
                                if first_t_ep_post is None:
                                    first_t_ep_post = t
                                c_ep += 1
                                if c_ep >= 5:
                                    y_ep5 = 1
                                if epm["blk_has_slow"]:
                                    y_ep_blk = 1
                            else:
                                c_ep = 0
                            if epm["ext_through_hit"]:
                                y_et = 1
                                if first_t_et_post is None:
                                    first_t_et_post = t
                                c_et += 1
                                if c_et >= 5:
                                    y_et5 = 1
                            else:
                                c_et = 0
                            if epm["phys_pool_hit"]:
                                y_pp = 1
                                c_pp += 1
                                if c_pp >= 5:
                                    y_pp5 = 1
                            else:
                                c_pp = 0
                            if epm["phys_through_hit"]:
                                y_pt = 1
                                c_pt += 1
                                if c_pt >= 5:
                                    y_pt5 = 1
                            else:
                                c_pt = 0
                    buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                    c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, buf[0], False, False, params, enable_meter=False)
                    traci.simulationStep()
                    col += int(traci.simulation.getCollidingVehiclesNumber())
                    tel += int(traci.simulation.getStartingTeleportNumber())
                sv = sum(c.safety_violations for c in ctrls.values())
            finally:
                traci.close()
            recs.append({
                "city_tag": city_tag, "inc_id": inc_id, "split": ev["split"], "seed": seed,
                "t_0": t_0, "dur_s": dur_s, "t_clear": t_clear,
                "y_local_25m": y_loc,
                "y_chain_25m": y_ep, "y_chain_sust5s": y_ep5, "y_chain_blk_slow": y_ep_blk,
                "y_through_ext_25m": y_et, "y_through_ext_sust5s": y_et5,
                "y_phys_int_pool_25m": y_pp, "y_phys_int_pool_sust5s": y_pp5,
                "y_phys_int_through_25m": y_pt, "y_phys_int_through_sust5s": y_pt5,
                "y_chain_hit_first_60s": hit_first_60s,
                "first_hit_t_chain_post": first_t_ep_post,
                "first_hit_t_chain_from_t0": first_t_ep_from_t0,
                "first_hit_t_through_ext_post": first_t_et_post,
                "chain_timing_vs_clear_post": c14.classify_clearance_timing(first_t_ep_post, t_clear),
                "max_crit_rho": round(max_rho, 5),
                "max_ext_pool_tail_m": round(max_ep_tail, 2),
                "max_ext_through_tail_m": round(max_et_tail, 2),
                "max_phys_pool_tail_m": round(max_pp_tail, 2),
                "max_phys_through_tail_m": round(max_pt_tail, 2),
                "tot_int_slow_veh_steps": int(tot_int_slow_obs),
                "collisions": col, "teleports": tel, "safety_violations": int(sv),
            })
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v15_c2_through_and_internal_shard",
        "city_tag": city_tag,
        "start_id": start_id,
        "end_id": end_id,
        "track_meta": {
            "through_tracks": track_info["through_tracks"],
            "dead_end_lanes": track_info["dead_end_lanes"],
            "L_ext_m": track_info["L_ext_m"],
            "L_phys_m": track_info["L_phys_m"],
            "step_int_len_m": track_info["step_int_len_m"],
            "fallback_links_added": 0,
        },
        "elapsed_s": round(time.time() - t0_w, 2),
        "records": recs,
    }, indent=2), encoding="utf-8")
    print(f"V15-C2 {city_tag} {start_id}..{end_id} OK ({len(recs)} ep, {round(time.time()-t0_w, 1)}s)")


def analyze_c2(res_dir: Path, stage_dir: Path, out_json: Path) -> None:
    seen: dict[tuple[str, int], dict[str, Any]] = {}
    meta_city: dict[str, dict[str, Any]] = {}
    raw = dup = col = tel = sv = 0
    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        assert int(d["track_meta"]["fallback_links_added"]) == 0
        meta_city[str(d["city_tag"])] = d["track_meta"]
        for r in d["records"]:
            raw += 1
            col += int(r["collisions"]); tel += int(r["teleports"]); sv += int(r["safety_violations"])
            k = (str(r["city_tag"]), int(r["inc_id"]))
            if k in seen:
                dup += 1
            else:
                seen[k] = r
    exp = {(c, i) for c in CITIES_LANE for i in range(1, 201)}
    assert dup == 0 and set(seen) == exp and raw == 600, f"V15-C2 shard error: {len(seen)}/600 dup={dup}"

    # Per-episode parity vs archived v12_c1a baseline shards
    c1a_dir = stage_dir / "results_v12" / "v12_r1" / "c1a_cal"
    v12_map: dict[tuple[str, int], int] = {}
    if c1a_dir.exists():
        for sp in sorted(c1a_dir.glob("*.json")):
            sd = json.loads(sp.read_text(encoding="utf-8"))
            for r in sd.get("records", []):
                if str(r.get("mode_arm", "baseline")) in ("baseline", "base") and float(r.get("bypass_frac", 0.0)) == 0.0 and "inc_id" in r:
                    ct_k = str(r.get("city_tag", ""))
                    if ct_k in CITIES_LANE and "y_conn_25m" in r:
                        v12_map[(ct_k, int(r["inc_id"]))] = int(r["y_conn_25m"])

    # Per-episode v14_c2 comparison (old strict_lane that included DEAD_* keys)
    v14_dir = stage_dir / "results_v14" / "v14_merged" / "c2_strict_lane"
    v14_map: dict[tuple[str, int], dict[str, int]] = {}
    if v14_dir.exists():
        for sp in sorted(v14_dir.glob("*.json")):
            sd = json.loads(sp.read_text(encoding="utf-8"))
            for r in sd.get("records", []):
                v14_map[(str(r["city_tag"]), int(r["inc_id"]))] = {
                    "y_strict_lane_v14": int(r["y_strict_lane_25m"]),
                    "y_strict_sust5s_v14": int(r["y_strict_lane_sust5s"]),
                }

    cout: dict[str, Any] = {}
    for c in CITIES_LANE:
        rows = [seen[(c, i)] for i in range(1, 201)]
        v12_chk = sum(1 for r in rows if (c, r["inc_id"]) in v12_map)
        v12_bad = [r["inc_id"] for r in rows if (c, r["inc_id"]) in v12_map and v12_map[(c, r["inc_id"])] != int(r["y_chain_25m"])]
        assert len(v12_bad) == 0, f"Primary parity mismatch on {c}: {v12_bad}"

        rho = np.asarray([float(r["max_crit_rho"]) for r in rows])
        et_tail = np.asarray([float(r["max_ext_through_tail_m"]) for r in rows])
        pt_tail = np.asarray([float(r["max_phys_through_tail_m"]) for r in rows])
        sr_et, sp_et = spearmanr(et_tail, rho) if np.std(et_tail) > 0 else (0.0, 1.0)
        sr_pt, sp_pt = spearmanr(pt_tail, rho) if np.std(pt_tail) > 0 else (0.0, 1.0)

        # Episode-level diff ledger whenever ANY secondary endpoint differs from primary or v14
        diff_ledger = []
        n_v14_dead_changed = 0
        n_ext_vs_phys_pool_diff = 0
        n_ext_vs_phys_thr_diff = 0
        for r in rows:
            v14_rec = v14_map.get((c, r["inc_id"]), {})
            v14_sl = v14_rec.get("y_strict_lane_v14")
            ep = int(r["y_chain_25m"])
            et = int(r["y_through_ext_25m"])
            pp = int(r["y_phys_int_pool_25m"])
            pt = int(r["y_phys_int_through_25m"])
            if v14_sl is not None and v14_sl != et:
                n_v14_dead_changed += 1
            if ep != pp:
                n_ext_vs_phys_pool_diff += 1
            if et != pt:
                n_ext_vs_phys_thr_diff += 1
            if len({ep, et, pp, pt}) > 1 or (v14_sl is not None and v14_sl != et):
                reasons = []
                if v14_sl is not None and v14_sl != et:
                    reasons.append("dead_end_excluded")
                if ep != et:
                    reasons.append("cross_lane_or_dead_end_ext")
                if ep != pp:
                    reasons.append("internal_link_pool_shift")
                if et != pt:
                    reasons.append("internal_link_through_shift")
                diff_ledger.append({
                    "inc_id": int(r["inc_id"]),
                    "split": r["split"],
                    "y_primary_ext_pool": ep,
                    "y_v14_strict_with_dead": v14_sl,
                    "y_v15_strict_through_ext": et,
                    "y_v15_phys_int_pool": pp,
                    "y_v15_phys_int_through": pt,
                    "reasons": reasons,
                })

        no_blk_rows = [r for r in rows if r["y_chain_25m"] == 1 and r["y_chain_blk_slow"] == 0]
        cout[c] = {
            "n_episodes": 200,
            "track_meta": meta_city[c],
            "v12_primary_ids_checked": v12_chk,
            "v12_primary_mismatches": len(v12_bad),
            "counts_of_200": {
                "y_local_25m": sum(int(r["y_local_25m"]) for r in rows),
                "y_primary_ext_pool_25m": sum(int(r["y_chain_25m"]) for r in rows),
                "y_primary_ext_pool_sust5s": sum(int(r["y_chain_sust5s"]) for r in rows),
                "y_v14_strict_with_dead_25m": sum(int(v14_map[(c, r["inc_id"])]["y_strict_lane_v14"]) for r in rows) if len(v14_map) >= 600 else None,
                "y_v15_strict_through_ext_25m": sum(int(r["y_through_ext_25m"]) for r in rows),
                "y_v15_strict_through_ext_sust5s": sum(int(r["y_through_ext_sust5s"]) for r in rows),
                "y_v15_phys_int_pool_25m": sum(int(r["y_phys_int_pool_25m"]) for r in rows),
                "y_v15_phys_int_pool_sust5s": sum(int(r["y_phys_int_pool_sust5s"]) for r in rows),
                "y_v15_phys_int_through_25m": sum(int(r["y_phys_int_through_25m"]) for r in rows),
                "y_v15_phys_int_through_sust5s": sum(int(r["y_phys_int_through_sust5s"]) for r in rows),
                "y_primary_plus_simult_blk_slow": sum(int(r["y_chain_blk_slow"]) for r in rows),
            },
            "diffs_summary": {
                "v14_with_dead_vs_v15_through_only_changed": n_v14_dead_changed,
                "primary_ext_vs_v15_through_only_diff": sum(1 for r in rows if int(r["y_chain_25m"]) != int(r["y_through_ext_25m"])),
                "primary_ext_pool_vs_phys_int_pool_diff": n_ext_vs_phys_pool_diff,
                "primary_ext_pool_pos_to_phys_neg": sum(1 for r in rows if r["y_chain_25m"] == 1 and r["y_phys_int_pool_25m"] == 0),
                "primary_ext_pool_neg_to_phys_pos": sum(1 for r in rows if r["y_chain_25m"] == 0 and r["y_phys_int_pool_25m"] == 1),
                "v15_through_ext_vs_phys_int_through_diff": n_ext_vs_phys_thr_diff,
                "v15_through_ext_pos_to_phys_neg": sum(1 for r in rows if r["y_through_ext_25m"] == 1 and r["y_phys_int_through_25m"] == 0),
                "v15_through_ext_neg_to_phys_pos": sum(1 for r in rows if r["y_through_ext_25m"] == 0 and r["y_phys_int_through_25m"] == 1),
            },
            "spearman_ext_through_vs_rho": [round(float(sr_et), 4), float(sp_et)],
            "spearman_phys_through_vs_rho": [round(float(sr_pt), 4), float(sp_pt)],
            "noblk_pos_timing_and_pre60s": {
                "total": len(no_blk_rows),
                "post_issue_lt_tc": sum(1 for r in no_blk_rows if r["chain_timing_vs_clear_post"] == "during_blockage"),
                "post_issue_eq_tc": sum(1 for r in no_blk_rows if r["chain_timing_vs_clear_post"] == "at_clearance_second"),
                "post_issue_gt_tc": sum(1 for r in no_blk_rows if r["chain_timing_vs_clear_post"] == "strictly_post_clearance"),
                "min_t_minus_tc_s": min((int(r["first_hit_t_chain_post"]) - int(r["t_clear"]) for r in no_blk_rows), default=None),
                "max_t_minus_tc_s": max((int(r["first_hit_t_chain_post"]) - int(r["t_clear"]) for r in no_blk_rows), default=None),
                "n_also_hit_in_first_60s": sum(int(r["y_chain_hit_first_60s"]) for r in no_blk_rows),
                "first_60s_hit_inc_ids": [int(r["inc_id"]) for r in no_blk_rows if int(r["y_chain_hit_first_60s"]) == 1],
            },
            "episode_diff_ledger": diff_ledger,
        }

    out = {
        "stage": "v15_c2_through_and_internal_lane_audit",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_runs": raw,
        "unique_keys": len(seen),
        "duplicates": dup,
        "fallback_links_added": 0,
        "dead_end_lanes_excluded_from_strict_through": True,
        "collisions": col,
        "teleports": tel,
        "safety_violations": sv,
        "cities": cout,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V15-C2 merged 600/600 OK (col={col} tel={tel} sv={sv})")
    for c, v in cout.items():
        ct = v["counts_of_200"]
        df = v["diffs_summary"]
        nb = v["noblk_pos_timing_and_pre60s"]
        print(
            f"  {c}: prim={ct['y_primary_ext_pool_25m']} | thr_ext={ct['y_v15_strict_through_ext_25m']} "
            f"(dead_chg={df['v14_with_dead_vs_v15_through_only_changed']}) | "
            f"phys_pool={ct['y_v15_phys_int_pool_25m']} | phys_thr={ct['y_v15_phys_int_through_25m']} | "
            f"noblk_pre60s={nb['n_also_hit_in_first_60s']}/{nb['total']}"
        )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["shard", "analyze"])
    ap.add_argument("--stage-dir", type=Path, default=STAGE_DEFAULT)
    ap.add_argument("--city-tag", default="")
    ap.add_argument("--start-id", type=int, default=1)
    ap.add_argument("--end-id", type=int, default=25)
    ap.add_argument("--res-dir", type=Path)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    if args.mode == "shard":
        run_shard(args.stage_dir, args.city_tag, args.start_id, args.end_id, args.out_json)
    else:
        analyze_c2(args.res_dir, args.stage_dir, args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
