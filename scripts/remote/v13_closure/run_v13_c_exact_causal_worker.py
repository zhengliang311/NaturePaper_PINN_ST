#!/usr/bin/env python3
"""v13.0 Stage V13-C: Pre-Registered Exact Restoration, Homogeneous Counterfactual Targets,
Zero-Residual Common-Horizon Hybrid-Policy Decomposition & Per-Lane Endpoint Sensitivity.

Strictly implements `docs/first_paper_v13_exact_causal_and_target_closure_plan_2026-12-08.md`:
  - `c0_fidelity`           : Pre-gate on 9 non-trivial forks (3 strata x 3 shifts) testing
                              (a) v12 default saveState (no RNG, prec 2),
                              (b) saveState w/ --save-state.rng true --save-state.precision 8,
                              (c) common-prefix deterministic replay from t = 0.
  - `c1_lane_endpoint`      : Secondary endpoint sensitivity (600 baseline runs, exact C1a seeds)
                              comparing legacy local contact, primary pooled downstream-anchored
                              chain (`y_chain_25m`), strict same-lane contiguous chain
                              (`y_lane_chain_25m`), and cross-junction blockage-spanning chains.
  - `c1_homogeneous_targets`: Strictly homogeneous ALL-EVENT evaluation across all 3 adaptive arms
                              (`Mondrian_Aug_Censored`, `Mondrian_Aug_IPW20`, `Mondrian_Cap_IPW20`)
                              on ALL 960 events/arm (2,880 arm-events; alerted AND non-alerted),
                              yielding 3 pure unmixed targets:
                                (1) Y_i(0_bar)           : external all-baseline
                                (2) Y_i(H_i, 0; pi_0)    : fixed no-future-action (ALL events!)
                                (3) Y_i(H_i, 0; pi_{>i}) : true closed-loop continuation (ALL events!)
                              with full safety metrics recorded on every branch (closes D01 & D02).
  - `c2_telescoping_decomp` : Exact common-horizon 5,400-s common-OD hybrid-policy telescoping
                              and symmetric 2-player Shapley decomposition between IPW20 and
                              Censored (`Aug` and `Cap`), zero residual <= 1e-9 veh-h (closes D03).
  - `analyze_lane` / `analyze_hom` / `analyze_tel` : Strict exact-Cartesian remote mergers.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import copy
import hashlib
import heapq
import json
import math
from pathlib import Path
import shutil
import socket
import struct
import sys
import tempfile
import time
from typing import Any

import numpy as np
from scipy.stats import spearmanr, wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v12_closure",
    _HERE.parent / "v11_closure",
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
):
    if (_cand / "run_v12_c1_causal_bifurcation_worker.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v10_r2_movement_and_ppv_worker as r2  # noqa: E402
import run_v10_r3_same_clock_worker as r3  # noqa: E402
import run_v12_b1_existing_live_audit as b1_12  # noqa: E402
import run_v12_c1_causal_bifurcation_worker as c12  # noqa: E402

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")
ADAPTIVE_ARMS = ["Mondrian_Aug_Censored", "Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"]
ELIGIBLE_STRATA = ["slc_b0", "slc_b20", "bcn1875_b0"]


# ---------------------------------------------------------------------------
# Pure, unit-testable functions (D01, D03, D04, D06, D07)
# ---------------------------------------------------------------------------

def compute_per_lane_connected_queue_tail(
    lane_slow_fr: dict[str, list[tuple[float, float]]],
    L_crit_m: float,
    anchor_dist_m: float = c12.ANCHOR_DIST_M,
    max_gap_m: float = c12.QUEUE_GAP_M,
    entry_thresh_m: float = c12.ENTRY_THRESH_M,
) -> tuple[bool, float, str | None, int]:
    """Strict same-lane contiguous queue-chain operator (D04 sensitivity diagnostic).

    Evaluates `compute_connected_queue_tail_from_positions` independently on each
    directed single-lane track (`lane_slow_fr[lane_key]`), preventing cross-lane
    longitudinal stitching of staggered vehicles on different lanes.
    """
    best_reached = False
    best_tail = 0.0
    best_key: str | None = None
    best_cnt = 0
    for lk in sorted(lane_slow_fr.keys()):
        reached, tail_m, cnt = c12.compute_connected_queue_tail_from_positions(
            lane_slow_fr[lk], L_crit_m, anchor_dist_m, max_gap_m, entry_thresh_m
        )
        if (reached and not best_reached) or (reached == best_reached and tail_m > best_tail):
            best_reached = reached
            best_tail = float(tail_m)
            best_key = lk
            best_cnt = int(cnt)
    return best_reached, best_tail, best_key, best_cnt


def compute_exact_shapley_and_forward_decomp(
    j_c: float,
    j_i: float,
    j_h: float,
    j_hp: float,
    single_probe_full_diffs: list[float],
    single_probe_inwin_diffs: list[float],
    chrono_delays: list[float] | None = None,
) -> dict[str, float]:
    """Exact zero-residual common-horizon decomposition (Lean 4 `theorem_6e`, D03)."""
    total = float(j_i - j_c)
    fwd_probe = float(j_h - j_c)
    fwd_adapt = float(j_i - j_h)
    rev_adapt = float(j_hp - j_c)
    rev_probe = float(j_i - j_hp)
    shap_probe = 0.5 * (fwd_probe + rev_probe)
    shap_adapt = 0.5 * (fwd_adapt + rev_adapt)
    interaction = float(fwd_adapt - rev_adapt)
    interaction_check = float(rev_probe - fwd_probe)
    assert abs(interaction - interaction_check) <= 1e-9

    in_win_sum = float(sum(single_probe_inwin_diffs))
    single_full_sum = float(sum(single_probe_full_diffs))
    tail_sum = float(single_full_sum - in_win_sum)
    multi_probe_inter = float(fwd_probe - single_full_sum)

    res_shap = abs((shap_probe + shap_adapt) - total)
    res_fwd4 = abs((in_win_sum + tail_sum + multi_probe_inter + fwd_adapt) - total)
    assert res_shap <= 1e-9 and res_fwd4 <= 1e-9, f"Non-zero residual: shap={res_shap} fwd4={res_fwd4}"

    out = {
        "total_diff": total,
        "fwd_probe_full": fwd_probe,
        "fwd_adapt_given_probe": fwd_adapt,
        "rev_adapt_only": rev_adapt,
        "rev_probe_given_adapt": rev_probe,
        "shapley_probe_full": shap_probe,
        "shapley_adapt_full": shap_adapt,
        "interaction_probe_x_adapt": interaction,
        "probe_in_window_sum": in_win_sum,
        "probe_post_window_tail_sum": tail_sum,
        "probe_multi_interaction": multi_probe_inter,
        "single_probe_full_sum": single_full_sum,
        "residual_abs_max": max(res_shap, res_fwd4),
    }
    if chrono_delays is not None:
        assert len(chrono_delays) == 5
        steps = [float(chrono_delays[m] - chrono_delays[m - 1]) for m in range(1, 5)]
        out["chrono_step_sum_residual"] = abs(sum(steps) - total)
        assert out["chrono_step_sum_residual"] <= 1e-9
    return out


def compute_strict_homogeneous_coverage(
    records: list[dict[str, Any]],
    label_key: str,
    world_name: str,
) -> dict[str, Any]:
    """Compute strictly unmixed all-event coverage; forbids nulls or mixed world labels (D01)."""
    if not records:
        raise ValueError("Empty records")
    missing = [i for i, r in enumerate(records) if r.get(label_key) is None]
    if missing:
        raise ValueError(f"Homogeneous world '{world_name}' missing {len(missing)} labels for key '{label_key}'")
    ys = np.array([int(r[label_key]) for r in records], dtype=int)
    in0 = np.array([bool(r["in0"]) for r in records], dtype=bool)
    in1 = np.array([bool(r["in1"]) for r in records], dtype=bool)
    acted = np.array([bool(r["acted"]) for r in records], dtype=bool)
    srg = np.array([r.get("regime") == "surge_15pct" for r in records], dtype=bool)
    cov = np.where(ys == 0, in0, in1).astype(float)
    return {
        "world": world_name,
        "label_key": label_key,
        "n_events": int(len(records)),
        "n_missing": 0,
        "exact_homogeneous_all_events": True,
        "n_pos": int(np.sum(ys == 1)),
        "n_neg": int(np.sum(ys == 0)),
        "prevalence": round(float(np.mean(ys == 1)), 4),
        "marginal": round(float(np.mean(cov)), 4),
        "pos_all": round(float(np.mean(cov[ys == 1])), 4) if np.any(ys == 1) else None,
        "pos_surge": round(float(np.mean(cov[(ys == 1) & srg])), 4) if np.any((ys == 1) & srg) else None,
        "neg_all": round(float(np.mean(cov[ys == 0])), 4) if np.any(ys == 0) else None,
        "ppv_acted": round(float(np.mean(ys[acted] == 1)), 4) if np.any(acted) else None,
        "n_acted": int(np.sum(acted)),
    }


def outward_round_interval(lo: float, hi: float, decimals: int) -> tuple[float, float]:
    """Strictly outward-rounded closed interval `[floor(lo), ceil(hi)]` at given decimal places (D06)."""
    scale = 10.0 ** decimals
    return math.floor(lo * scale) / scale, math.ceil(hi * scale) / scale


def average_selection_bias_gap(n1: int, n0: int, g_a: float, c_a: float, g_all: float, c_all: float) -> tuple[float, float]:
    """Returns `(avg_per_actuation_gap, total_count_gap)` verifying `total = n_A * avg` (D06)."""
    na = n1 + n0
    if na <= 0:
        raise ValueError("n_A must be positive")
    pa = n1 / na
    avg_gap = pa * (g_a - g_all) - (1.0 - pa) * (c_a - c_all)
    tot_gap = n1 * (g_a - g_all) - n0 * (c_a - c_all)
    assert abs(tot_gap - na * avg_gap) <= 1e-12 * max(1.0, abs(tot_gap))
    return avg_gap, tot_gap


# ---------------------------------------------------------------------------
# TraCI safe startup (eliminates transient localhost port race seen on t45363)
# ---------------------------------------------------------------------------

def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _traci_start_safe(traci: Any, cmd: list[str], retries: int = 5) -> None:
    last_exc: Exception | None = None
    for attempt in range(retries):
        port = _pick_free_port()
        try:
            traci.start(cmd, port=port, numRetries=40)
            return
        except (struct.error, OSError, traci.exceptions.FatalTraCIError, traci.exceptions.TraCIException) as exc:
            last_exc = exc
            try:
                traci.close()
            except Exception:
                pass
            time.sleep(0.25 * (attempt + 1))
    raise RuntimeError(f"traci.start failed after {retries} retries: {last_exc}")


# ---------------------------------------------------------------------------
# Extended endpoint sensor: primary pooled + strict same-lane + blockage-spanning
# ---------------------------------------------------------------------------

def _build_lane_tracks(traci: Any, crit_edges: list[str], elan: dict[str, int]) -> dict[str, list[str]]:
    """Map each `edge_laneIdx` on `crit_edges` to contiguous directed single-lane track IDs."""
    # Single edge -> direct laneID tracks; multi-edge -> trace traci.lane.getLinks downstream.
    if len(crit_edges) == 1:
        e = crit_edges[0]
        return {f"{e}_{li}": [f"L{li}"] for li in range(int(elan[e]))}
    # Build upstream->downstream lane chains along crit_edges via getLinks
    edge_set = set(crit_edges)
    next_map: dict[str, list[str]] = {}
    for idx in range(len(crit_edges) - 1):
        eu, ed = crit_edges[idx], crit_edges[idx + 1]
        for li in range(int(elan[eu])):
            lid = f"{eu}_{li}"
            succs = []
            try:
                for lnk in traci.lane.getLinks(lid):
                    tl = str(lnk[0])
                    if tl.startswith(ed + "_"):
                        succs.append(tl)
            except Exception:
                pass
            if not succs:
                # Geometric lane-index fallback only if edge transition omits explicit internal link
                fb = min(li, int(elan[ed]) - 1)
                succs = [f"{ed}_{fb}"]
            next_map[lid] = sorted(set(succs))
    paths: list[list[str]] = [[f"{crit_edges[0]}_{li}"] for li in range(int(elan[crit_edges[0]]))]
    for _ in range(len(crit_edges) - 1):
        new_p: list[list[str]] = []
        for p in paths:
            for nxt in next_map.get(p[-1], []):
                new_p.append(p + [nxt])
        paths = new_p
    lid_to_tracks: dict[str, list[str]] = defaultdict(list)
    for pi, p in enumerate(paths):
        tk = f"T{pi}_" + ">".join(x.split("_")[-1] for x in p)
        for lid in p:
            lid_to_tracks[lid].append(tk)
    # Also include any downstream lane without an upstream predecessor on its own track
    for e in crit_edges:
        for li in range(int(elan[e])):
            lid = f"{e}_{li}"
            if lid not in lid_to_tracks:
                lid_to_tracks[lid].append(f"ISO_{lid}")
    _ = edge_set
    return dict(lid_to_tracks)


def measure_extended_endpoints(
    traci: Any,
    crit_edges: list[str],
    edge_len_m: dict[str, float],
    blk_edge: str,
    entry_lanes: int,
    lid_to_tracks: dict[str, list[str]],
) -> dict[str, Any]:
    cum_off: dict[str, float] = {}
    off = 0.0
    for e in crit_edges:
        cum_off[e] = off
        off += float(edge_len_m[e])
    L_crit = off
    slow_fr: list[tuple[float, float]] = []
    lane_slow_fr: dict[str, list[tuple[float, float]]] = defaultdict(list)
    entry_e = crit_edges[0]
    entry_len = float(edge_len_m[entry_e])
    min_rear_local = entry_len + 10.0

    for e in crit_edges:
        e_off = cum_off[e]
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
                df = max(0.0, L_crit - (e_off + pos))
                dr = df + vlen
                slow_fr.append((df, dr))
                for tk in lid_to_tracks.get(lid, [lid]):
                    lane_slow_fr[tk].append((df, dr))

    conn_hit, tail_m, chain_n = c12.compute_connected_queue_tail_from_positions(slow_fr, L_crit)
    lane_hit, lane_tail_m, _, lane_n = compute_per_lane_connected_queue_tail(lane_slow_fr, L_crit)

    # Blockage-link slow vehicle & downstream-anchored blockage-spanning chain
    blk_len = float(edge_len_m[blk_edge])
    blk_slow_fr: list[tuple[float, float]] = []
    blk_has_slow = False
    for vid in traci.edge.getLastStepVehicleIDs(blk_edge):
        spd = float(traci.vehicle.getSpeed(vid))
        if spd <= c12.STOP_SPEED_MPS:
            blk_has_slow = True
            pos = float(traci.vehicle.getLanePosition(vid))
            vlen = float(traci.vehicle.getLength(vid))
            df = max(0.0, blk_len - pos)
            blk_slow_fr.append((df, df + vlen))
    # Does a slow chain on blk_edge reach within 25 m of blk_edge's upstream entrance (anchored <=25 m or from any slow vehicle downstream of midpoint when incident blocks whole lane)?
    blk_span_stopbar, blk_tail_m, _ = c12.compute_connected_queue_tail_from_positions(
        blk_slow_fr, blk_len, anchor_dist_m=max(25.0, blk_len * 0.15) if blk_len < 120.0 else 25.0
    )
    # Also check strict 25-m stop-line anchor on blk_edge + check if a slow vehicle sits within 25 m of blk_edge upstream entry
    blk_entry_slow = any(dr >= (blk_len - c12.ENTRY_THRESH_M) for _, dr in blk_slow_fr)
    blk_span_strict, _, _ = c12.compute_connected_queue_tail_from_positions(blk_slow_fr, blk_len, anchor_dist_m=25.0)
    _ = entry_lanes
    return {
        "local_hit": bool(min_rear_local <= c12.ENTRY_THRESH_M),
        "conn_hit": bool(conn_hit),
        "conn_tail_m": float(tail_m),
        "conn_chain_n": int(chain_n),
        "lane_hit": bool(lane_hit),
        "lane_tail_m": float(lane_tail_m),
        "lane_chain_n": int(lane_n),
        "blk_has_slow": bool(blk_has_slow),
        "blk_entry_slow": bool(blk_entry_slow),
        "blk_span_strict": bool(blk_span_strict),
        "blk_span_stopbar": bool(blk_span_stopbar),
        "blk_tail_m": float(blk_tail_m),
        "L_crit_m": float(L_crit),
        "L_blk_m": float(blk_len),
    }


def _snapshot_micro_state(traci: Any, zone_tids: set[str], blk_e: str, all_lanes: list[int]) -> dict[str, Any]:
    vids = sorted(traci.vehicle.getIDList())
    pos = {v: float(traci.vehicle.getLanePosition(v)) for v in vids}
    spd = {v: float(traci.vehicle.getSpeed(v)) for v in vids}
    lid = {v: str(traci.vehicle.getLaneID(v)) for v in vids}
    tls = {tid: (int(traci.trafficlight.getPhase(tid)), str(traci.trafficlight.getRedYellowGreenState(tid))) for tid in sorted(zone_tids)}
    lmax = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
    return {"vids": vids, "pos": pos, "spd": spd, "lid": lid, "tls": tls, "lmax": lmax}


def _compare_micro_state(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    set_eq = (a["vids"] == b["vids"])
    common = set(a["vids"]) & set(b["vids"])
    max_pos = max((abs(a["pos"][v] - b["pos"][v]) for v in common), default=0.0)
    max_spd = max((abs(a["spd"][v] - b["spd"][v]) for v in common), default=0.0)
    lid_mis = sum(1 for v in common if a["lid"][v] != b["lid"][v])
    tls_eq = (a["tls"] == b["tls"])
    lmax_eq = all(abs(a["lmax"][k] - b["lmax"][k]) <= 1e-12 for k in a["lmax"])
    return {
        "veh_id_set_equal": bool(set_eq),
        "n_veh_a": len(a["vids"]),
        "n_veh_b": len(b["vids"]),
        "lane_id_mismatches": int(lid_mis),
        "max_pos_diff_m": float(max_pos),
        "max_spd_diff_mps": float(max_spd),
        "tls_equal": bool(tls_eq),
        "lane_maxspd_equal": bool(lmax_eq),
    }


# ---------------------------------------------------------------------------
# Fixed-action-vector deterministic shift runner (full 5,400 s or truncated t_end)
# ---------------------------------------------------------------------------

def _run_fixed_action_shift(
    sumo_bin: str,
    st: dict[str, Any],
    cfg: dict[str, Any],
    spec: dict[str, Any],
    rou_p: Path,
    veh_meta: dict[str, tuple],
    seed: int,
    evs: list[dict[str, Any]],
    action_vec: tuple[int, int, int, int],
    t_end: int,
    enable_meter: bool = True,
    need_full_od: bool = False,
    record_occ_curve: bool = False,
    snapshot_at_t: int | None = None,
    save_state_opts: tuple[Path, bool, int | None] | None = None,
    track_slot: int | None = None,
    live_ep: str = "y_conn_25m",
) -> dict[str, Any]:
    import traci

    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    tmpdir = Path(tempfile.mkdtemp(prefix="v13_fix_")) if need_full_od else None
    try:
        cmd = [
            sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
            "--step-length", "1.0", "--time-to-teleport", "-1",
            "--collision.action", "warn", "--seed", str(seed),
            "--no-warnings", "true", "--no-step-log", "true",
        ]
        trip_p = summ_p = None
        if need_full_od and tmpdir is not None:
            trip_p, summ_p = tmpdir / "t.xml", tmpdir / "s.xml"
            cmd += ["--tripinfo-output", str(trip_p), "--tripinfo-output.write-unfinished", "true", "--summary-output", str(summ_p)]
        if save_state_opts is not None:
            _, use_rng, prec = save_state_opts
            if use_rng:
                cmd += ["--save-state.rng", "true"]
            if prec is not None:
                cmd += ["--save-state.precision", str(prec)]
        _traci_start_safe(traci, cmd)
        try:
            ctrls = {
                tid: v8.FairNEMAControllerV8(tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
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
            entry_lanes = int(elan[crit_es[0]])
            all_lanes = list(spec["block_lanes"])
            orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
            v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
            hold_sawh = int(cfg["hold_sawh_s"])
            lid_tracks = _build_lane_tracks(traci, crit_es, elan) if (track_slot is not None or snapshot_at_t is not None) else {}

            buf: deque[dict[str, float]] = deque(maxlen=11)
            active_det = None
            hold_until = -1
            cap_exits = col = tel = 0
            snap_micro = None
            py_snap = None
            occ_curve = np.zeros(t_end + 1, dtype=np.float64) if record_occ_curve else None

            y_conn = y_lane = 0
            consec_c = consec_l = 0
            thit_c = thit_l = None
            occ_win_veh_s = 0.0
            t_iss_trk = int(evs[track_slot]["t_issue"]) if track_slot is not None else -1
            hor_trk = min(c12.SHIFT_END_S - 1, int(evs[track_slot]["t_0"]) + c12.LABEL_HORIZON_S) if track_slot is not None else -1

            for t in range(t_end + 1):
                blk_n_now = 0
                for ev in evs:
                    if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                        blk_n_now = max(blk_n_now, int(ev["n_blk"]))
                if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                    for li in all_lanes:
                        traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n_now else orig_spds[f"{blk_e}_{li}"])

                ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

                if track_slot is not None and t_iss_trk < t <= hor_trk and (thit_c is None or thit_l is None):
                    epm = measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)
                    if thit_c is None:
                        if live_ep == "y_conn_25m" and epm["conn_hit"]:
                            y_conn = 1; thit_c = t
                        elif live_ep == "y_conn_sust5s":
                            consec_c = (consec_c + 1) if epm["conn_hit"] else 0
                            if consec_c >= 5:
                                y_conn = 1; thit_c = t
                    if thit_l is None:
                        if live_ep == "y_conn_25m" and epm["lane_hit"]:
                            y_lane = 1; thit_l = t
                        elif live_ep == "y_conn_sust5s":
                            consec_l = (consec_l + 1) if epm["lane_hit"] else 0
                            if consec_l >= 5:
                                y_lane = 1; thit_l = t

                if snapshot_at_t is not None and t == snapshot_at_t:
                    snap_micro = _snapshot_micro_state(traci, zone_tids, blk_e, all_lanes)
                    ep_sn = measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)
                    snap_micro["conn_tail_m"] = ep_sn["conn_tail_m"]
                    if save_state_opts is not None:
                        sp_file = save_state_opts[0]
                        traci.simulation.saveState(str(sp_file))
                        py_snap = (copy.deepcopy(ctrls), list(copy.deepcopy(buf)), copy.deepcopy(active_det), int(hold_until))

                for si, ev in enumerate(evs):
                    if t == ev["t_act"] and bool(action_vec[si]):
                        active_det = r3.CausalClearanceDetector(t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff, min_active_s=30, confirm_s=15, max_cap_s=660)

                buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                obs = buf[0]
                active_inc = False
                if active_det is not None:
                    if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                        if active_det.exit_reason == "safety_cap":
                            cap_exits += 1
                        hold_until = max(hold_until, t + hold_sawh)
                        active_det = None
                    else:
                        active_inc = True
                in_hold = (not active_inc) and (t < hold_until)
                _apply_sawh_step_v12 = c12._apply_sawh_step
                _apply_sawh_step_v12(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=enable_meter)
                if record_occ_curve or (track_slot is not None and t_iss_trk <= t <= hor_trk):
                    n_exp = float(traci.simulation.getMinExpectedNumber())
                    if occ_curve is not None:
                        occ_curve[t] = n_exp
                    if track_slot is not None and t_iss_trk <= t <= hor_trk:
                        occ_win_veh_s += n_exp
                traci.simulationStep()
                col += int(traci.simulation.getCollidingVehiclesNumber())
                tel += int(traci.simulation.getStartingTeleportNumber())

            max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
            sv = sum(c.safety_violations for c in ctrls.values())
        finally:
            traci.close()

        delay_od = None
        xml_ok = None
        cls_d = None
        if need_full_od and trip_p is not None and summ_p is not None:
            metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(c12.SHIFT_END_S), tel)
            delay_od = float(metrics["common_od_delay_vehh"])
            xml_ok = bool(metrics["summary_xml_verified"])
            cls_d = {
                k: round(float(v["common_od_delay_vehh"]) if isinstance(v, dict) else float(v), 5)
                for k, v in (metrics.get("subgroups") or metrics.get("class_delay_vehh") or {}).items()
            }
        assert max_g <= cfg["max_g_s"], f"maxG violation: {max_g} > {cfg['max_g_s']}"
        return {
            "action_vec": list(action_vec),
            "y_conn": int(y_conn),
            "y_lane": int(y_lane),
            "thit_conn": thit_c,
            "thit_lane": thit_l,
            "occ_win_vehh": float(occ_win_veh_s / 3600.0),
            "common_od_delay_vehh": delay_od,
            "summary_xml_verified": xml_ok,
            "class_delay_vehh": cls_d,
            "occ_curve": occ_curve,
            "snap_micro": snap_micro,
            "py_snap": py_snap,
            "collisions": int(col),
            "teleports": int(tel),
            "safety_violations": int(sv),
            "max_cont_green_zone": int(max_g),
            "cap_exits": int(cap_exits),
        }
    finally:
        if tmpdir is not None:
            shutil.rmtree(tmpdir, ignore_errors=True)


def _run_reload_shadow(
    sumo_bin: str,
    st: dict[str, Any],
    cfg: dict[str, Any],
    spec: dict[str, Any],
    rou_p: Path,
    state_p: Path,
    t_start: int,
    t_end: int,
    seed: int,
    evs: list[dict[str, Any]],
    action_vec: tuple[int, int, int, int],
    py_snap: tuple,
    track_slot: int,
    live_ep: str = "y_conn_25m",
) -> dict[str, Any]:
    """Reload SUMO saved state and execute the EXACT SAME future action vector (V13-C0 check)."""
    import traci

    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    ctrls = copy.deepcopy(py_snap[0])
    buf = deque(copy.deepcopy(py_snap[1]), maxlen=11)
    active_det = copy.deepcopy(py_snap[2])
    hold_until = int(py_snap[3])
    cmd = [
        sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
        "--load-state", str(state_p), "--begin", str(t_start),
        "--step-length", "1.0", "--time-to-teleport", "-1",
        "--collision.action", "warn", "--seed", str(seed),
        "--no-warnings", "true", "--no-step-log", "true",
    ]
    _traci_start_safe(traci, cmd)
    try:
        valid_e = set(traci.edge.getIDList())
        blk_e = spec["block_edge"]
        crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
        up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
        all_mon = set(crit_es) | set(up_es) | {blk_e}
        zone_tids = set(spec["tls_mp_edges"].keys())
        meter_list = list(spec["meter_tls"])
        local_tid = spec["local_tls"]
        entry_lanes = int(elan[crit_es[0]])
        all_lanes = list(spec["block_lanes"])
        orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
        v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
        hold_sawh = int(cfg["hold_sawh_s"])
        lid_tracks = _build_lane_tracks(traci, crit_es, elan)
        hor_trk = min(c12.SHIFT_END_S - 1, int(evs[track_slot]["t_0"]) + c12.LABEL_HORIZON_S)

        snap_start = None
        y_conn = y_lane = 0
        thit_c = thit_l = None
        occ_win_veh_s = 0.0
        col = tel = 0
        for t in range(t_start, t_end + 1):
            blk_n_now = 0
            for ev in evs:
                if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                    blk_n_now = max(blk_n_now, int(ev["n_blk"]))
            if t == t_start or any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                for li in all_lanes:
                    traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n_now else orig_spds[f"{blk_e}_{li}"])
            if t == t_start:
                snap_start = _snapshot_micro_state(traci, zone_tids, blk_e, all_lanes)
                snap_start["conn_tail_m"] = measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)["conn_tail_m"]

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

            if t > t_start and t <= hor_trk and (thit_c is None or thit_l is None):
                epm = measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)
                if thit_c is None and live_ep == "y_conn_25m" and epm["conn_hit"]:
                    y_conn = 1; thit_c = t
                if thit_l is None and live_ep == "y_conn_25m" and epm["lane_hit"]:
                    y_lane = 1; thit_l = t

            for si, ev in enumerate(evs):
                if t == ev["t_act"] and bool(action_vec[si]):
                    active_det = r3.CausalClearanceDetector(t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff, min_active_s=30, confirm_s=15, max_cap_s=660)

            buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
            obs = buf[0]
            active_inc = False
            if active_det is not None:
                if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                    hold_until = max(hold_until, t + hold_sawh)
                    active_det = None
                else:
                    active_inc = True
            in_hold = (not active_inc) and (t < hold_until)
            c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)
            if t <= hor_trk:
                occ_win_veh_s += float(traci.simulation.getMinExpectedNumber())
            traci.simulationStep()
            col += int(traci.simulation.getCollidingVehiclesNumber())
            tel += int(traci.simulation.getStartingTeleportNumber())
        snap_end = _snapshot_micro_state(traci, zone_tids, blk_e, all_lanes)
    finally:
        traci.close()
    return {
        "y_conn": int(y_conn),
        "y_lane": int(y_lane),
        "thit_conn": thit_c,
        "thit_lane": thit_l,
        "occ_win_vehh": float(occ_win_veh_s / 3600.0),
        "snap_start": snap_start,
        "snap_end": snap_end,
        "collisions": int(col),
        "teleports": int(tel),
    }


# ---------------------------------------------------------------------------
# Closed-loop continuation runner for World 3: Y_i(H_i, 0; pi_{>i})
# ---------------------------------------------------------------------------

def _run_continuation_policy_replay(
    sumo_bin: str,
    st: dict[str, Any],
    cfg: dict[str, Any],
    spec: dict[str, Any],
    rou_p: Path,
    seed: int,
    abs_off: float,
    evs: list[dict[str, Any]],
    prefix_actions: list[int],
    target_slot: int,
    arm: str,
    bnd: dict[str, Any],
    a0_init_shift: float,
    a1_init_shift: float,
    fb_heap_init_shift: list[tuple[float, int, float, float]],
    parent_target_meta: dict[str, Any],
    live_ep: str = "y_conn_25m",
) -> dict[str, Any]:
    """Exact t=0 common-prefix replay forcing A_{target_slot}=0 and continuing live policy pi_{>i}."""
    import traci

    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    lr_m = bnd["logreg"]
    s0_cal = np.asarray(bnd["cal_s0_sorted"], dtype=np.float64)
    s1_cal = np.asarray(bnd["cal_s1_sorted"], dtype=np.float64)
    use_aug = arm in ("Mondrian_Aug_Censored", "Mondrian_Aug_IPW20")
    t_iss_t = int(evs[target_slot]["t_issue"])
    hor_t = min(c12.SHIFT_END_S - 1, int(evs[target_slot]["t_0"]) + c12.LABEL_HORIZON_S)

    a0 = float(a0_init_shift)
    a1 = float(a1_init_shift)
    fb_heap = list(copy.deepcopy(fb_heap_init_shift))
    heapq.heapify(fb_heap)

    cmd = [
        sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
        "--step-length", "1.0", "--time-to-teleport", "-1",
        "--collision.action", "warn", "--seed", str(seed),
        "--no-warnings", "true", "--no-step-log", "true",
    ]
    _traci_start_safe(traci, cmd)
    try:
        ctrls = {
            tid: v8.FairNEMAControllerV8(tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
            for _, tid, _ in spec["tls_ordered"]
        }
        valid_e = set(traci.edge.getIDList())
        blk_e = spec["block_edge"]
        crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
        up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
        cr_es = [e for e in spec["crit_cross_edges"] if e in valid_e]
        opp_es = [e for e in spec.get("opp_block_edges", []) if e in valid_e]
        all_mon = set(crit_es) | set(up_es) | set(cr_es) | set(opp_es) | {blk_e}
        zone_tids = set(spec["tls_mp_edges"].keys())
        meter_list = list(spec["meter_tls"])
        local_tid = spec["local_tls"]
        entry_lanes = int(elan[crit_es[0]])
        all_lanes = list(spec["block_lanes"]); n_tot_l = len(all_lanes)
        orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
        v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
        hold_sawh = int(cfg["hold_sawh_s"])
        lid_tracks = _build_lane_tracks(traci, crit_es, elan)

        acc = {k: 0.0 for k in ("blk_occ", "blk_spd", "blk_halt", "crit_occ", "crit_spd", "crit_halt", "up_occ", "up_spd", "opp_occ", "cross_occ")}
        acc_n = 0; s10: list[dict[str, float]] = []
        buf: deque[dict[str, float]] = deque(maxlen=11)
        active_det = None; hold_until = -1
        ev_state: dict[int, dict[str, Any]] = {}
        ev_consec = [0] * c12.N_EVENTS_PER_SHIFT
        ev_thit: list[int | None] = [None] * c12.N_EVENTS_PER_SHIFT
        ev_thit_lane: list[int | None] = [None] * c12.N_EVENTS_PER_SHIFT
        ev_pushed: set[int] = set()
        col = tel = 0
        later_actions_taken: list[int] = []
        prefix_p_diff = 0.0

        for t in range(hor_t + 1):
            blk_n_now = 0
            for ev in evs:
                if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                    blk_n_now = max(blk_n_now, int(ev["n_blk"]))
            if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                for li in all_lanes:
                    traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n_now else orig_spds[f"{blk_e}_{li}"])

            ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
            _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
            _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
            _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
            blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
            blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

            epm = measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)
            for si, ev in enumerate(evs):
                hor = min(c12.SHIFT_END_S - 1, ev["t_0"] + c12.LABEL_HORIZON_S)
                if ev["t_issue"] < t <= hor:
                    if ev_thit[si] is None:
                        if live_ep == "y_conn_25m" and epm["conn_hit"]:
                            ev_thit[si] = t
                        elif live_ep == "y_conn_sust5s":
                            ev_consec[si] = (ev_consec[si] + 1) if epm["conn_hit"] else 0
                            if ev_consec[si] >= 5:
                                ev_thit[si] = t
                    if si == target_slot and ev_thit_lane[si] is None and epm["lane_hit"]:
                        ev_thit_lane[si] = t
                if si in ev_state and si not in ev_pushed:
                    m_pos = ev_thit[si] is not None
                    m_neg = t >= hor
                    if m_pos or m_neg:
                        y_obs = 1 if m_pos else 0
                        abs_av = abs_off + float(ev_thit[si] if m_pos else hor)
                        es = ev_state[si]
                        err = 0.0 if ((y_obs == 0 and es["in0"]) or (y_obs == 1 and es["in1"])) else 1.0
                        if arm == "Mondrian_Aug_Censored":
                            if si != target_slot and (not es["acted"]):
                                heapq.heappush(fb_heap, (abs_av, y_obs, err, 1.0))
                            # Under forced holdout of a metered censored alert, weight=0 preserves censored update rule (no probe weight exists).
                        else:
                            if not es["is_s1"]:
                                heapq.heappush(fb_heap, (abs_av, y_obs, err, 1.0))
                            elif es["probed"]:
                                heapq.heappush(fb_heap, (abs_av, y_obs, err, 1.0 / c12.Q_PROBE_LOCKED))
                        ev_pushed.add(si)

            crit_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in crit_es]))
            crit_halt = float(sum(traci.edge.getLastStepHaltingNumber(e) for e in crit_es))
            up_spd = float(np.mean([traci.edge.getLastStepMeanSpeed(e) for e in up_es]))
            _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cr_es)
            _, _, opp_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, opp_es) if opp_es else (0, 0, 0.0, 0, 0)
            acc["blk_occ"] += blk_rho; acc["blk_spd"] += blk_spd; acc["blk_halt"] += blk_halt
            acc["crit_occ"] += crit_rho; acc["crit_spd"] += crit_spd; acc["crit_halt"] += crit_halt
            acc["up_occ"] += up_rho; acc["up_spd"] += up_spd; acc["opp_occ"] += opp_rho; acc["cross_occ"] += cr_rho
            acc_n += 1
            if acc_n == 10 or any(t == ev["t_issue"] for ev in evs):
                r10 = {k: acc[k] / acc_n for k in acc}; r10["t_end"] = float(t); r10["still_blk"] = 1.0 if blk_n_now > 0 else 0.0
                s10.append(r10)
                for k in acc: acc[k] = 0.0
                acc_n = 0

            for si, ev in enumerate(evs):
                if t == ev["t_issue"]:
                    abs_now = abs_off + float(t)
                    while fb_heap and fb_heap[0][0] <= abs_now:
                        _, yy, ee, ww = heapq.heappop(fb_heap)
                        if yy == 0:
                            a0 = float(np.clip(a0 + c12.GAMMA_LOCKED * ww * (c12.ALPHA_TARGET - ee), c12.CLIP_LO, c12.CLIP_HI))
                        else:
                            a1 = float(np.clip(a1 + c12.GAMMA_LOCKED * ww * (c12.ALPHA_TARGET - ee), c12.CLIP_LO, c12.CLIP_HI))
                    ff = r3.extract_causal_features_at_issue(s10, t_0=ev["t_0"], t_issue=ev["t_issue"], n_blk=ev["n_blk"], cycle_s=int(spec["cycle_s"]))
                    ff[0] = float(ev["n_blk"]) / float(n_tot_l)
                    p_hat = c12._pred_lr(lr_m, ff)
                    q_fn = c12.conformal_quantile_standard_augmented if use_aug else c12.conformal_quantile_capped
                    q0 = float(q_fn(s0_cal, a0))
                    q1 = float(q_fn(s1_cal, a1))
                    in0 = bool(p_hat <= q0)
                    in1 = bool((1.0 - p_hat) <= q1)
                    is_s1 = bool((not in0) and in1)
                    if si < target_slot:
                        act = bool(prefix_actions[si])
                        probed = bool(arm != "Mondrian_Aug_Censored" and is_s1 and (not act))
                    elif si == target_slot:
                        # Exact parity check with parent trajectory at fork instant t_issue!
                        prefix_p_diff = abs(round(p_hat, 5) - float(parent_target_meta["p_hat"]))
                        assert prefix_p_diff <= 1e-9, f"Prefix p_hat mismatch at slot {si}: {p_hat} vs {parent_target_meta['p_hat']}"
                        assert abs(round(a0, 5) - float(parent_target_meta["a0_at_issue"])) <= 1e-9, "Prefix a0 mismatch"
                        assert abs(round(a1, 5) - float(parent_target_meta["a1_at_issue"])) <= 1e-9, "Prefix a1 mismatch"
                        # Intervene: do(A_i = 0); for IPW arms this equals flipping the probe coin probe_i=1 (exact HT estimand).
                        act = False
                        probed = bool(arm != "Mondrian_Aug_Censored" and is_s1)
                    else:
                        if arm == "Mondrian_Aug_Censored":
                            probed = False; act = is_s1
                        else:
                            if is_s1 and float(ev["probe_u"]) < c12.Q_PROBE_LOCKED:
                                probed = True; act = False
                            else:
                                probed = False; act = is_s1
                        if act and ev["t_act"] <= hor_t:
                            later_actions_taken.append(si)
                    ev_state[si] = {"in0": in0, "in1": in1, "is_s1": is_s1, "probed": probed, "acted": act}
                if t == ev["t_act"] and si in ev_state and ev_state[si]["acted"]:
                    active_det = r3.CausalClearanceDetector(t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff, min_active_s=30, confirm_s=15, max_cap_s=660)

            buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
            obs = buf[0]
            active_inc = False
            if active_det is not None:
                if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                    hold_until = max(hold_until, t + hold_sawh)
                    active_det = None
                else:
                    active_inc = True
            in_hold = (not active_inc) and (t < hold_until)
            c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)
            traci.simulationStep()
            col += int(traci.simulation.getCollidingVehiclesNumber())
            tel += int(traci.simulation.getStartingTeleportNumber())
        max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
        sv = sum(c.safety_violations for c in ctrls.values())
    finally:
        traci.close()
    assert max_g <= cfg["max_g_s"]
    return {
        "y_cont": 1 if ev_thit[target_slot] is not None else 0,
        "y_cont_lane": 1 if ev_thit_lane[target_slot] is not None else 0,
        "thit_cont": ev_thit[target_slot],
        "later_actions_in_win": later_actions_taken,
        "prefix_p_diff": float(prefix_p_diff),
        "collisions": int(col),
        "teleports": int(tel),
        "safety_violations": int(sv),
        "max_cont_green_zone": int(max_g),
    }


# ---------------------------------------------------------------------------
# Mode 1: Pre-Gate V13-C0 Restoration Fidelity (9 non-trivial forks)
# ---------------------------------------------------------------------------

def run_mode_c0_fidelity(stage_dir: Path, out_json: Path) -> dict[str, Any]:
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import subprocess
    sumo_ver = subprocess.check_output([sumo_bin, "--version"], text=True).splitlines()[0]
    c1b_dir = stage_dir / "results_v12" / "v12_r1" / "c1b_live"
    static_cache: dict[str, dict] = {}
    forks_out = []
    t0_wall = time.time()

    for st_name in ELIGIBLE_STRATA:
        ct, bf, _ = c12.STRATA_POOL[st_name]
        cfg = c12.CITY_CFGS[ct]
        if ct not in static_cache:
            static_cache[ct] = c12._prepare_static(stage_dir, ct)
        st = static_cache[ct]
        for tid, sh_idx in ((1, 1), (2, 1), (3, 3)):
            sh_file = c1b_dir / f"v12_c1b_{st_name}_t{tid:02d}.json"
            sd = json.loads(sh_file.read_text(encoding="utf-8"))
            ao = next(a for a in sd["arm_results"] if a["arm"] == "Mondrian_Aug_IPW20")
            g0 = (sh_idx - 1) * 4
            evs_rec = [e for e in ao["events"] if g0 <= int(e["global_idx"]) < g0 + 4]
            evs_rec.sort(key=lambda x: int(x["slot"]))
            avec = tuple(int(bool(e["acted"])) for e in evs_rec)
            # Pick first alerted or acted slot in {0, 1} (non-trivial!)
            slot = next((k for k in (0, 1, 2) if bool(evs_rec[k]["is_s1"]) or bool(evs_rec[k]["acted"])), 0)
            shifts = c12.build_traj_shifts(st_name, tid)
            sh_info = shifts[sh_idx - 1]
            evs = sh_info["events"]
            seed = int(sh_info["seed"])
            lf = float(sh_info["load_factor"])
            spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], c12.SHIFT_END_S)
            t_iss = int(evs[slot]["t_issue"])
            hor = min(c12.SHIFT_END_S - 1, int(evs[slot]["t_0"]) + c12.LABEL_HORIZON_S)

            tmpdir = Path(tempfile.mkdtemp(prefix=f"v13c0_{st_name}_t{tid}_"))
            try:
                rou_p = tmpdir / "r.rou.xml"
                vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, evs, c12.SHIFT_END_S)
                v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
                veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
                sp_def = tmpdir / "st_def.xml"
                sp_rng = tmpdir / "st_rng.xml"

                # 1. Unbroken run saving v12 default state (no RNG, default prec 2)
                ref_def = _run_fixed_action_shift(
                    sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, avec, hor,
                    need_full_od=False, snapshot_at_t=t_iss, save_state_opts=(sp_def, False, None), track_slot=slot,
                )
                # 2. Unbroken full 5,400-s run saving RNG + precision=8 state
                ref_full = _run_fixed_action_shift(
                    sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, avec, c12.SHIFT_END_S - 1,
                    need_full_od=True, snapshot_at_t=t_iss, save_state_opts=(sp_rng, True, 8), track_slot=slot,
                )
                # Archived v12 shift delay check!
                sh_rec_v12 = next(r for r in ao["shifts"] if int(r["shift_idx"]) == sh_idx)
                v12_delay_diff = abs(float(ref_full["common_od_delay_vehh"]) - float(sh_rec_v12["common_od_delay_vehh"]))

                # Candidate A: v12 default saveState reload (same future actions!)
                rl_def = _run_reload_shadow(sumo_bin, st, cfg, spec, rou_p, sp_def, t_iss, hor, seed, evs, avec, ref_def["py_snap"], slot)
                # Candidate B: saveState --save-state.rng true --save-state.precision 8 reload
                rl_rng = _run_reload_shadow(sumo_bin, st, cfg, spec, rou_p, sp_rng, t_iss, hor, seed, evs, avec, ref_full["py_snap"], slot)
                # Candidate C: independent common-prefix replay from t = 0 (full 5,400 s!)
                rep_t0 = _run_fixed_action_shift(
                    sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, avec, c12.SHIFT_END_S - 1,
                    need_full_od=True, snapshot_at_t=t_iss, save_state_opts=None, track_slot=slot,
                )

                def _cmp_cand(cand: dict, ref_r: dict, has_delay: bool) -> dict[str, Any]:
                    st_cmp = _compare_micro_state(ref_r["snap_micro"], cand["snap_start"] if "snap_start" in cand else cand["snap_micro"])
                    occ_d = abs(float(cand["occ_win_vehh"]) - float(ref_r["occ_win_vehh"]))
                    del_d = abs(float(cand["common_od_delay_vehh"]) - float(ref_r["common_od_delay_vehh"])) if has_delay else None
                    l_flip = int(cand["y_conn"] != ref_r["y_conn"])
                    ll_flip = int(cand["y_lane"] != ref_r["y_lane"])
                    th_diff = None if (cand["thit_conn"] == ref_r["thit_conn"]) else (
                        (cand["thit_conn"] - ref_r["thit_conn"]) if (cand["thit_conn"] is not None and ref_r["thit_conn"] is not None) else 9999
                    )
                    exact_pass = bool(
                        st_cmp["veh_id_set_equal"] and st_cmp["lane_id_mismatches"] == 0
                        and st_cmp["max_pos_diff_m"] == 0.0 and st_cmp["max_spd_diff_mps"] == 0.0
                        and st_cmp["tls_equal"] and st_cmp["lane_maxspd_equal"]
                        and l_flip == 0 and ll_flip == 0 and occ_d <= 1e-9
                        and (del_d is None or del_d <= 1e-9)
                        and cand["collisions"] == ref_r["collisions"] and cand["teleports"] == ref_r["teleports"]
                    )
                    return {
                        "at_fork": st_cmp,
                        "y_conn_ref": ref_r["y_conn"], "y_conn_cand": cand["y_conn"], "y_conn_flip": l_flip,
                        "y_lane_flip": ll_flip, "thit_diff_s": th_diff,
                        "occ_win_diff_vehh": round(occ_d, 10),
                        "common_od_delay_diff_vehh": round(del_d, 10) if del_d is not None else None,
                        "exact_pass": exact_pass,
                    }

                forks_out.append({
                    "fork_id": f"{st_name}_t{tid:02d}_s{sh_idx}_slot{slot}",
                    "stratum": st_name, "traj_id": tid, "shift_idx": sh_idx, "regime": sh_info["regime"],
                    "slot": slot, "t_issue": t_iss, "hor": hor, "action_vec": list(avec),
                    "v12_archived_delay_diff_vehh": round(v12_delay_diff, 6),
                    "saveState_v12_default": _cmp_cand(rl_def, ref_def, False),
                    "saveState_rng_prec8": _cmp_cand(rl_rng, ref_full, False),
                    "common_prefix_replay_t0": _cmp_cand(rep_t0, ref_full, True),
                })
            finally:
                shutil.rmtree(tmpdir, ignore_errors=True)

    def _agg(key: str) -> dict[str, Any]:
        items = [f[key] for f in forks_out]
        return {
            "n_forks": len(items),
            "n_exact_pass": sum(int(x["exact_pass"]) for x in items),
            "n_y_conn_flips": sum(int(x["y_conn_flip"]) for x in items),
            "n_y_lane_flips": sum(int(x["y_lane_flip"]) for x in items),
            "max_pos_diff_at_fork_m": max(x["at_fork"]["max_pos_diff_m"] for x in items),
            "max_spd_diff_at_fork_mps": max(x["at_fork"]["max_spd_diff_mps"] for x in items),
            "max_occ_win_diff_vehh": max(x["occ_win_diff_vehh"] for x in items),
            "mean_occ_win_diff_vehh": round(float(np.mean([x["occ_win_diff_vehh"] for x in items])), 6),
            "max_delay_diff_vehh": max((x["common_od_delay_diff_vehh"] for x in items if x["common_od_delay_diff_vehh"] is not None), default=None),
        }

    s_def = _agg("saveState_v12_default")
    s_rng = _agg("saveState_rng_prec8")
    s_t0 = _agg("common_prefix_replay_t0")
    if s_rng["n_exact_pass"] == len(forks_out):
        selected = "saveState_rng_prec8"
    elif s_t0["n_exact_pass"] == len(forks_out):
        selected = "common_prefix_replay_t0"
    else:
        selected = "HALT_NONE_EXACT"

    out = {
        "stage": "v13_c0_restoration_fidelity_gate",
        "sumo_version": sumo_ver,
        "elapsed_s": round(time.time() - t0_wall, 2),
        "n_forks_tested": len(forks_out),
        "summary": {
            "saveState_v12_default": s_def,
            "saveState_rng_prec8": s_rng,
            "common_prefix_replay_t0": s_t0,
        },
        "max_v12_archived_delay_diff_vehh": max(f["v12_archived_delay_diff_vehh"] for f in forks_out),
        "selected_method": selected,
        "gate_passed": selected != "HALT_NONE_EXACT",
        "forks": forks_out,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V13-C0 DONE in {out['elapsed_s']}s | SUMO={sumo_ver}")
    print(f"  v12_default : pass={s_def['n_exact_pass']}/9 flips={s_def['n_y_conn_flips']} max_occ_diff={s_def['max_occ_win_diff_vehh']} max_pos={s_def['max_pos_diff_at_fork_m']}")
    print(f"  rng_prec8   : pass={s_rng['n_exact_pass']}/9 flips={s_rng['n_y_conn_flips']} max_occ_diff={s_rng['max_occ_win_diff_vehh']} max_pos={s_rng['max_pos_diff_at_fork_m']}")
    print(f"  prefix_t0   : pass={s_t0['n_exact_pass']}/9 flips={s_t0['n_y_conn_flips']} max_occ_diff={s_t0['max_occ_win_diff_vehh']} max_delay={s_t0['max_delay_diff_vehh']}")
    print(f"  SELECTED    : {selected}")
    return out


# ---------------------------------------------------------------------------
# Mode 2: V13-C1-lane (Secondary same-lane & blockage-spanning sensitivity)
# ---------------------------------------------------------------------------

def run_mode_c1_lane(stage_dir: Path, city_tag: str, start_id: int, end_id: int, out_json: Path) -> None:
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci

    cfg = c12.CITY_CFGS[city_tag]
    st = c12._prepare_static(stage_dir, city_tag)
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    cat = {int(e["inc_id"]): e for e in c12.build_c1a_catalog(city_tag)}
    recs = []
    t0_w = time.time()

    for inc_id in range(start_id, end_id + 1):
        ev = cat[inc_id]
        t_0, t_issue, dur_s, n_blk, lf, seed = (
            int(ev["t_0"]), int(ev["t_issue"]), int(ev["dur_s"]),
            int(ev["n_blk"]), float(ev["load_factor"]), int(ev["seed"]),
        )
        sim_end_s = 2700
        hor = min(sim_end_s - 1, t_0 + c12.LABEL_HORIZON_S)
        spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, t_0, dur_s, sim_end_s)
        tmpdir = Path(tempfile.mkdtemp(prefix=f"v13ln_{city_tag[:3]}_{inc_id}_"))
        try:
            rou_p = tmpdir / "r.rou.xml"
            vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, 0.0, [ev], sim_end_s)
            v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
            _traci_start_safe(traci, [
                sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
                "--step-length", "1.0", "--time-to-teleport", "-1",
                "--collision.action", "warn", "--seed", str(seed),
                "--no-warnings", "true", "--no-step-log", "true",
            ])
            try:
                ctrls = {
                    tid: v8.FairNEMAControllerV8(tid, st["masks"][tid], spec["cycle_s"], spec["g_main"], spec["g_cross"], spec["yellow_s"], spec["allred_s"], spec["g_min"])
                    for _, tid, _ in spec["tls_ordered"]
                }
                valid_e = set(traci.edge.getIDList())
                blk_e = spec["block_edge"]
                crit_es = [e for e in spec["crit_block_edges"] if e in valid_e]
                up_es = [e for e in spec["upstream_guard_edges"] if e in valid_e]
                all_mon = set(crit_es) | set(up_es) | {blk_e}
                zone_tids = set(spec["tls_mp_edges"].keys())
                meter_list = list(spec["meter_tls"]); local_tid = spec["local_tls"]
                entry_lanes = int(elan[crit_es[0]])
                all_lanes = list(spec["block_lanes"])
                orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
                lid_tracks = _build_lane_tracks(traci, crit_es, elan)

                buf: deque[dict[str, float]] = deque(maxlen=11)
                y_loc = y_chn = y_chn5 = y_lane = y_lane5 = 0
                y_chn_blkslow = y_chn_blkent = y_chn_blkspan = y_lane_blkslow = y_lane_blkent = y_lane_blkspan = 0
                y_chn_during_blk = y_chn_after_blk = 0
                cc = cl = 0
                max_tail = max_ltail = max_rho = 0.0
                col = tel = 0

                for t in range(hor + 1):
                    if t == t_0:
                        for li in all_lanes[:n_blk]:
                            traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001)
                    elif t == t_0 + dur_s:
                        for li in all_lanes:
                            traci.lane.setMaxSpeed(f"{blk_e}_{li}", orig_spds[f"{blk_e}_{li}"])

                    ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                    _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                    _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                    _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                    blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                    blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))

                    if t_issue < t <= hor:
                        epm = measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)
                        max_rho = max(max_rho, crit_rho)
                        max_tail = max(max_tail, epm["conn_tail_m"])
                        max_ltail = max(max_ltail, epm["lane_tail_m"])
                        if epm["local_hit"]:
                            y_loc = 1
                        if epm["conn_hit"]:
                            y_chn = 1
                            cc += 1
                            if cc >= 5:
                                y_chn5 = 1
                            if t < t_0 + dur_s:
                                y_chn_during_blk = 1
                            else:
                                y_chn_after_blk = 1
                            if epm["blk_has_slow"]:
                                y_chn_blkslow = 1
                            if epm["blk_entry_slow"]:
                                y_chn_blkent = 1
                            if epm["blk_span_strict"]:
                                y_chn_blkspan = 1
                        else:
                            cc = 0
                        if epm["lane_hit"]:
                            y_lane = 1
                            cl += 1
                            if cl >= 5:
                                y_lane5 = 1
                            if epm["blk_has_slow"]:
                                y_lane_blkslow = 1
                            if epm["blk_entry_slow"]:
                                y_lane_blkent = 1
                            if epm["blk_span_strict"]:
                                y_lane_blkspan = 1
                        else:
                            cl = 0

                    buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                    c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, buf[0], False, False, params, enable_meter=False)
                    traci.simulationStep()
                    col += int(traci.simulation.getCollidingVehiclesNumber())
                    tel += int(traci.simulation.getStartingTeleportNumber())
                max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
                sv = sum(c.safety_violations for c in ctrls.values())
            finally:
                traci.close()
            recs.append({
                "city_tag": city_tag, "inc_id": inc_id, "split": ev["split"], "seed": seed,
                "n_crit_edges": len(crit_es), "n_tracks": len(set(x for vs in lid_tracks.values() for x in vs)),
                "y_local_25m": y_loc, "y_chain_25m": y_chn, "y_chain_sust5s": y_chn5,
                "y_lane_chain_25m": y_lane, "y_lane_chain_sust5s": y_lane5,
                "y_chain_blk_slow": y_chn_blkslow, "y_chain_blk_entry_slow": y_chn_blkent, "y_chain_blk_span": y_chn_blkspan,
                "y_lane_blk_slow": y_lane_blkslow, "y_lane_blk_entry_slow": y_lane_blkent, "y_lane_blk_span": y_lane_blkspan,
                "y_chain_hit_during_blk": y_chn_during_blk, "y_chain_hit_post_blk": y_chn_after_blk,
                "max_crit_rho": round(max_rho, 5), "max_chain_tail_m": round(max_tail, 2), "max_lane_tail_m": round(max_ltail, 2),
                "collisions": col, "teleports": tel, "safety_violations": int(sv), "max_cont_green_zone": int(max_g),
            })
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v13_c1_lane_shard", "city_tag": city_tag, "start_id": start_id, "end_id": end_id,
        "elapsed_s": round(time.time() - t0_w, 2), "records": recs,
    }, indent=2), encoding="utf-8")
    print(f"V13-C1-lane {city_tag} {start_id}..{end_id} OK ({len(recs)} runs, {round(time.time()-t0_w,1)}s)")


# ---------------------------------------------------------------------------
# Mode 3: V13-C1-hom (Strictly Homogeneous All-Event Targets via Exact t=0 Prefix Replay)
# ---------------------------------------------------------------------------

def run_mode_c1_hom(stage_dir: Path, stratum: str, traj_id: int, out_json: Path) -> None:
    """Compute exact unmixed Y_i(H_i,0;pi_0) AND Y_i(H_i,0;pi_{>i}) for ALL 16 events x 3 arms."""
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    ct, bf, _ = c12.STRATA_POOL[stratum]
    cfg = c12.CITY_CFGS[ct]
    st = c12._prepare_static(stage_dir, ct)
    bnd_all = json.loads((stage_dir / "outputs" / "v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
    bnd = bnd_all["strata"][stratum]
    live_ep = str(bnd["endpoint"])
    v12_shard = json.loads((stage_dir / "results_v12" / "v12_r1" / "c1b_live" / f"v12_c1b_{stratum}_t{traj_id:02d}.json").read_text(encoding="utf-8"))
    arm_map = {a["arm"]: a for a in v12_shard["arm_results"]}
    base_evs = {int(e["global_idx"]): int(e["y_obs_sim"]) for e in arm_map["Baseline_Fixed"]["events"]}
    shifts = c12.build_traj_shifts(stratum, traj_id)

    t0_w = time.time()
    out_arms = []
    tot_replays_pi0 = tot_replays_cont = 0
    tot_col = tot_tel = tot_sv = 0

    for arm in ADAPTIVE_ARMS:
        ao = arm_map[arm]
        evs_by_g = {int(e["global_idx"]): e for e in ao["events"]}
        # Reconstruct exact inter-shift calibration state (a0, a1, fb_heap) causally from parent events!
        a0 = a1 = c12.ALPHA_TARGET
        fb_heap: list[tuple[float, int, float, float]] = []
        ev_out = []

        for sh_info in shifts:
            sh_idx = int(sh_info["shift_idx"])
            abs_off = float((sh_idx - 1) * c12.SHIFT_END_S)
            evs = sh_info["events"]
            seed = int(sh_info["seed"])
            lf = float(sh_info["load_factor"])
            spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], c12.SHIFT_END_S)
            g0 = (sh_idx - 1) * 4
            sh_recs = [evs_by_g[g0 + k] for k in range(4)]
            avec = [int(bool(e["acted"])) for e in sh_recs]

            a0_start = float(a0)
            a1_start = float(a1)
            heap_start = list(copy.deepcopy(fb_heap))

            # Advance parent (a0, a1, fb_heap) across this shift and assert exact parity with v12 shard!
            for k in range(4):
                er = sh_recs[k]
                abs_iss = float(er["abs_t_issue"])
                while fb_heap and fb_heap[0][0] <= abs_iss:
                    _, yy, ee, ww = heapq.heappop(fb_heap)
                    if yy == 0:
                        a0 = float(np.clip(a0 + c12.GAMMA_LOCKED * ww * (c12.ALPHA_TARGET - ee), c12.CLIP_LO, c12.CLIP_HI))
                    else:
                        a1 = float(np.clip(a1 + c12.GAMMA_LOCKED * ww * (c12.ALPHA_TARGET - ee), c12.CLIP_LO, c12.CLIP_HI))
                assert abs(round(a0, 5) - float(er["a0_at_issue"])) <= 1e-9, f"a0 replay mismatch {arm} s{sh_idx} k{k}: {a0} vs {er['a0_at_issue']}"
                assert abs(round(a1, 5) - float(er["a1_at_issue"])) <= 1e-9, f"a1 replay mismatch {arm} s{sh_idx} k{k}: {a1} vs {er['a1_at_issue']}"
                yo = int(er["y_obs_sim"])
                abs_av = float(er["abs_t_avail"])
                err = 0.0 if ((yo == 0 and bool(er["in0"])) or (yo == 1 and bool(er["in1"]))) else 1.0
                if arm == "Mondrian_Aug_Censored":
                    if not bool(er["acted"]):
                        heapq.heappush(fb_heap, (abs_av, yo, err, 1.0))
                else:
                    if not bool(er["is_s1"]):
                        heapq.heappush(fb_heap, (abs_av, yo, err, 1.0))
                    elif bool(er["probed"]):
                        heapq.heappush(fb_heap, (abs_av, yo, err, 1.0 / c12.Q_PROBE_LOCKED))

            tmpdir = Path(tempfile.mkdtemp(prefix=f"v13h_{stratum}_t{traj_id}_s{sh_idx}_"))
            try:
                rou_p = tmpdir / "r.rou.xml"
                vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, evs, c12.SHIFT_END_S)
                v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
                veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}

                # Cache identical truncated pi_0 replays inside same shift if desired (distinct action_vec[:k+1] + zeros)
                for k in range(4):
                    er = sh_recs[k]
                    hor = min(c12.SHIFT_END_S - 1, int(evs[k]["t_0"]) + c12.LABEL_HORIZON_S)
                    acted_k = bool(er["acted"])
                    later_real_act = any(bool(avec[j]) and int(evs[j]["t_act"]) <= hor for j in range(k + 1, 4))

                    # WORLD 2: Y_i(H_i, 0; pi_0) -- exact prefix A_{<k}, force A_k=0 and A_{>k}=0!
                    if (not acted_k) and (not later_real_act):
                        y_pi0 = int(er["y_obs_sim"])
                        y_pi0_lane = None
                        thit_pi0 = None
                        pi0_src = "exact_realized_zero_actions_in_window"
                        pi0_col = pi0_tel = pi0_sv = 0
                    else:
                        pi0_vec = tuple(avec[j] if j < k else 0 for j in range(4))
                        r_pi0 = _run_fixed_action_shift(
                            sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, pi0_vec, hor,
                            need_full_od=False, track_slot=k, live_ep=live_ep,
                        )
                        y_pi0 = int(r_pi0["y_conn"])
                        y_pi0_lane = int(r_pi0["y_lane"])
                        thit_pi0 = r_pi0["thit_conn"]
                        pi0_src = "exact_common_prefix_t0_replay"
                        pi0_col, pi0_tel, pi0_sv = r_pi0["collisions"], r_pi0["teleports"], r_pi0["safety_violations"]
                        tot_replays_pi0 += 1
                        tot_col += pi0_col; tot_tel += pi0_tel; tot_sv += pi0_sv

                    # WORLD 3: Y_i(H_i, 0; pi_{>i}) -- exact prefix A_{<k}, force A_k=0, continue live policy pi_{>i}!
                    if not acted_k:
                        y_cont = int(er["y_obs_sim"])
                        y_cont_lane = None
                        thit_cont = None
                        cont_src = "exact_realized_unmetered"
                        later_cont_acts = [j for j in range(k + 1, 4) if bool(avec[j]) and int(evs[j]["t_act"]) <= hor]
                        cont_col = cont_tel = cont_sv = 0
                    else:
                        r_ct = _run_continuation_policy_replay(
                            sumo_bin, st, cfg, spec, rou_p, seed, abs_off, evs, avec[:k], k, arm, bnd,
                            a0_start, a1_start, heap_start, er, live_ep=live_ep,
                        )
                        y_cont = int(r_ct["y_cont"])
                        y_cont_lane = int(r_ct["y_cont_lane"])
                        thit_cont = r_ct["thit_cont"]
                        cont_src = "exact_common_prefix_t0_continuation_replay"
                        later_cont_acts = r_ct["later_actions_in_win"]
                        cont_col, cont_tel, cont_sv = r_ct["collisions"], r_ct["teleports"], r_ct["safety_violations"]
                        tot_replays_cont += 1
                        tot_col += cont_col; tot_tel += cont_tel; tot_sv += cont_sv

                    ev_out.append({
                        "global_idx": int(er["global_idx"]), "shift_idx": sh_idx, "slot": k,
                        "regime": str(er["regime"]),
                        "in0": bool(er["in0"]), "in1": bool(er["in1"]),
                        "is_s1": bool(er["is_s1"]), "acted": acted_k, "probed": bool(er["probed"]),
                        "y_obs_sim": int(er["y_obs_sim"]),
                        "y_base_0bar": int(base_evs[int(er["global_idx"])]),
                        "y_v12_savestate_twin_pi0": er.get("y_twin_a0_pi0"),
                        "y_exact_pi0": int(y_pi0),
                        "y_exact_pi0_lane": y_pi0_lane,
                        "thit_exact_pi0": thit_pi0,
                        "pi0_source": pi0_src,
                        "y_exact_pi_cont": int(y_cont),
                        "y_exact_pi_cont_lane": y_cont_lane,
                        "thit_exact_pi_cont": thit_cont,
                        "pi_cont_source": cont_src,
                        "later_realized_act_in_win": bool(later_real_act),
                        "later_cont_acts_in_win": later_cont_acts,
                        "branch_collisions": int(pi0_col + cont_col),
                        "branch_teleports": int(pi0_tel + cont_tel),
                        "branch_safety_violations": int(pi0_sv + cont_sv),
                    })
            finally:
                shutil.rmtree(tmpdir, ignore_errors=True)
        out_arms.append({"arm": arm, "events": ev_out})

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v13_c1_hom_shard", "stratum": stratum, "traj_id": traj_id,
        "method": "common_prefix_replay_t0",
        "elapsed_s": round(time.time() - t0_w, 2),
        "replays_pi0": tot_replays_pi0, "replays_pi_cont": tot_replays_cont,
        "branch_collisions": tot_col, "branch_teleports": tot_tel, "branch_safety_violations": tot_sv,
        "arm_results": out_arms,
    }, indent=2), encoding="utf-8")
    print(f"V13-C1-hom {stratum} t{traj_id:02d} OK (pi0={tot_replays_pi0} cont={tot_replays_cont} col={tot_col} {round(time.time()-t0_w,1)}s)")


# ---------------------------------------------------------------------------
# Mode 4: V13-C2-tel (Exact 5,400-s Common-OD Hybrid-Policy Telescoping & Shapley)
# ---------------------------------------------------------------------------

def run_mode_c2_tel(stage_dir: Path, stratum: str, traj_id: int, out_json: Path) -> None:
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    ct, bf, _ = c12.STRATA_POOL[stratum]
    cfg = c12.CITY_CFGS[ct]
    st = c12._prepare_static(stage_dir, ct)
    v12_shard = json.loads((stage_dir / "results_v12" / "v12_r1" / "c1b_live" / f"v12_c1b_{stratum}_t{traj_id:02d}.json").read_text(encoding="utf-8"))
    arm_map = {a["arm"]: a for a in v12_shard["arm_results"]}
    shifts = c12.build_traj_shifts(stratum, traj_id)

    t0_w = time.time()
    tot_runs = tot_col = tot_tel = tot_sv = 0
    all_xml = True
    max_v12_diff = 0.0
    pair_shift_recs: dict[str, list[dict[str, Any]]] = {
        "Mondrian_Aug_IPW20": [],
        "Mondrian_Cap_IPW20": [],
    }

    for sh_info in shifts:
        sh_idx = int(sh_info["shift_idx"])
        evs = sh_info["events"]
        seed = int(sh_info["seed"])
        lf = float(sh_info["load_factor"])
        spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], c12.SHIFT_END_S)
        g0 = (sh_idx - 1) * 4

        ec = sorted([e for e in arm_map["Mondrian_Aug_Censored"]["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
        ac = tuple(int(bool(e["acted"])) for e in ec)
        sh_c_v12 = next(r for r in arm_map["Mondrian_Aug_Censored"]["shifts"] if int(r["shift_idx"]) == sh_idx)

        # Determine union of ALL distinct 4-bit action vectors required across both pairs for this shift
        vecs_needed: set[tuple[int, int, int, int]] = set()
        need_occ: set[tuple[int, int, int, int]] = set()
        meta_by_arm: dict[str, dict[str, Any]] = {}

        for ipw_arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            ei = sorted([e for e in arm_map[ipw_arm]["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
            ai = tuple(int(bool(e["acted"])) for e in ei)
            sh_i_v12 = next(r for r in arm_map[ipw_arm]["shifts"] if int(r["shift_idx"]) == sh_idx)
            ps = [k for k in range(4) if bool(ei[k]["probed"]) and ai[k] == 0 and ac[k] == 1]
            es = [k for k in range(4) if ai[k] != ac[k] and k not in ps]
            ah = tuple(0 if k in ps else ac[k] for k in range(4))
            ahp = tuple(ai[k] if k in es else ac[k] for k in range(4))
            sp_vecs = {k: tuple(0 if j == k else ac[j] for j in range(4)) for k in ps}
            chrono_vecs = [ai[:m] + ac[m:] for m in range(5)]
            meta_by_arm[ipw_arm] = {
                "ai": ai, "ps": ps, "es": es, "ah": ah, "ahp": ahp,
                "sp_vecs": sp_vecs, "chrono_vecs": chrono_vecs,
                "v12_delay_i": float(sh_i_v12["common_od_delay_vehh"]),
                "v12_delay_c": float(sh_c_v12["common_od_delay_vehh"]),
                "e_q0_diff": [k for k in es if abs(float(ei[k]["q0_at_issue"]) - float(ec[k]["q0_at_issue"])) > 1e-9 or abs(float(ei[k]["q1_at_issue"]) - float(ec[k]["q1_at_issue"])) > 1e-9],
            }
            if ai != ac:
                vecs_needed.update([ac, ai, ah, ahp])
                vecs_needed.update(sp_vecs.values())
                vecs_needed.update(chrono_vecs)
                if ps:
                    need_occ.add(ac)
                    need_occ.update(sp_vecs.values())

        cache: dict[tuple[int, int, int, int], dict[str, Any]] = {}
        if vecs_needed:
            tmpdir = Path(tempfile.mkdtemp(prefix=f"v13t_{stratum}_t{traj_id}_s{sh_idx}_"))
            try:
                rou_p = tmpdir / "r.rou.xml"
                vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, evs, c12.SHIFT_END_S)
                v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
                veh_meta = {vid: (dep, base_rid, sg) for dep, vid, _, base_rid, sg in vehs}
                for vec in sorted(vecs_needed):
                    rr = _run_fixed_action_shift(
                        sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, vec,
                        c12.SHIFT_END_S - 1, need_full_od=True, record_occ_curve=(vec in need_occ),
                    )
                    cache[vec] = rr
                    tot_runs += 1
                    tot_col += rr["collisions"]; tot_tel += rr["teleports"]; tot_sv += rr["safety_violations"]
                    all_xml = all_xml and bool(rr["summary_xml_verified"])
            finally:
                shutil.rmtree(tmpdir, ignore_errors=True)

        for ipw_arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            m = meta_by_arm[ipw_arm]
            ai = m["ai"]
            if ai == ac:
                jc = m["v12_delay_c"]
                decomp = compute_exact_shapley_and_forward_decomp(jc, jc, jc, jc, [], [], [jc] * 5)
                pair_shift_recs[ipw_arm].append({
                    "stratum": stratum, "traj_id": traj_id, "shift_idx": sh_idx, "regime": sh_info["regime"],
                    "a_cens": list(ac), "a_ipw": list(ai), "P_slots": [], "E_slots": [], "E_slots_q_diff": [],
                    "identical": True, "j_cens": jc, "j_ipw": jc, "v12_parity_err": 0.0,
                    "single_probe_details": [], "chrono_steps": [0.0, 0.0, 0.0, 0.0],
                    **{k: round(v, 8) for k, v in decomp.items()},
                })
            else:
                jc = float(cache[ac]["common_od_delay_vehh"])
                ji = float(cache[ai]["common_od_delay_vehh"])
                jh = float(cache[m["ah"]]["common_od_delay_vehh"])
                jhp = float(cache[m["ahp"]]["common_od_delay_vehh"])
                perr = max(abs(round(jc, 5) - m["v12_delay_c"]), abs(round(ji, 5) - m["v12_delay_i"]))
                max_v12_diff = max(max_v12_diff, perr)
                assert perr <= 1e-4, f"v12 delay parity mismatch {stratum} t{traj_id} s{sh_idx} {ipw_arm}: err={perr}"

                sp_full, sp_inw, sp_det = [], [], []
                occ_c = cache[ac]["occ_curve"]
                for k in m["ps"]:
                    vk = m["sp_vecs"][k]
                    jk = float(cache[vk]["common_od_delay_vehh"])
                    dfull = jk - jc
                    t_iss_k = int(evs[k]["t_issue"])
                    hor_k = min(c12.SHIFT_END_S - 1, int(evs[k]["t_0"]) + c12.LABEL_HORIZON_S)
                    occ_k = cache[vk]["occ_curve"]
                    dinw = float(np.sum(occ_k[t_iss_k : hor_k + 1] - occ_c[t_iss_k : hor_k + 1]) / 3600.0)
                    dtail = dfull - dinw
                    sp_full.append(dfull); sp_inw.append(dinw)
                    sp_det.append({"slot": k, "t_issue": t_iss_k, "hor": hor_k, "full_5400_diff": round(dfull, 6), "in_win_diff": round(dinw, 6), "post_win_tail_diff": round(dtail, 6)})

                c_delays = [float(cache[v]["common_od_delay_vehh"]) for v in m["chrono_vecs"]]
                decomp = compute_exact_shapley_and_forward_decomp(jc, ji, jh, jhp, sp_full, sp_inw, c_delays)
                pair_shift_recs[ipw_arm].append({
                    "stratum": stratum, "traj_id": traj_id, "shift_idx": sh_idx, "regime": sh_info["regime"],
                    "a_cens": list(ac), "a_ipw": list(ai), "P_slots": m["ps"], "E_slots": m["es"], "E_slots_q_diff": m["e_q0_diff"],
                    "identical": False, "j_cens": round(jc, 6), "j_ipw": round(ji, 6), "v12_parity_err": round(perr, 7),
                    "single_probe_details": sp_det,
                    "chrono_steps": [round(c_delays[idx] - c_delays[idx - 1], 6) for idx in range(1, 5)],
                    **{k: round(v, 8) for k, v in decomp.items()},
                })

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v13_c2_tel_shard", "stratum": stratum, "traj_id": traj_id,
        "elapsed_s": round(time.time() - t0_w, 2),
        "n_distinct_5400s_runs": tot_runs,
        "max_v12_delay_parity_err": round(max_v12_diff, 7),
        "all_summary_xml_verified": all_xml,
        "collisions": tot_col, "teleports": tot_tel, "safety_violations": tot_sv,
        "pairs": pair_shift_recs,
    }, indent=2), encoding="utf-8")
    print(f"V13-C2-tel {stratum} t{traj_id:02d} OK (runs={tot_runs} col={tot_col} err={max_v12_diff:.2e} {round(time.time()-t0_w,1)}s)")


# ---------------------------------------------------------------------------
# Strict exact-Cartesian remote mergers
# ---------------------------------------------------------------------------

def analyze_lane(res_dir: Path, v12_c1a_bundle: Path, out_json: Path) -> None:
    seen: dict[tuple[str, int], dict] = {}
    dup = col = tel = sv = raw = 0
    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d["records"]:
            raw += 1; col += int(r["collisions"]); tel += int(r["teleports"]); sv += int(r["safety_violations"])
            k = (str(r["city_tag"]), int(r["inc_id"]))
            if k in seen:
                dup += 1
            else:
                seen[k] = r
    cities = ["slc_700e_sb_osm", "barcelona_imd_1875", "paris_bsg_osm"]
    exp = {(c, i) for c in cities for i in range(1, 201)}
    assert dup == 0 and set(seen) == exp and raw == 600, f"Lane shard error: {len(seen)}/600 dup={dup}"
    bnd = json.loads(v12_c1a_bundle.read_text(encoding="utf-8"))

    cout = {}
    for c in cities:
        rows = [seen[(c, i)] for i in range(1, 201)]
        v12_pos = int(bnd["cities"][c]["endpoint_diagnostics"]["y_conn_25m"]["train_pos"]) + int(bnd["cities"][c]["endpoint_diagnostics"]["y_conn_25m"]["cal_pos"])
        v13_pos = sum(int(r["y_chain_25m"]) for r in rows)
        assert v13_pos == v12_pos, f"Exact V12-C1a parity mismatch on {c}: {v13_pos} != {v12_pos}"
        yl = np.array([int(r["y_local_25m"]) for r in rows])
        yc = np.array([int(r["y_chain_25m"]) for r in rows])
        yn = np.array([int(r["y_lane_chain_25m"]) for r in rows])
        ybs = np.array([int(r["y_chain_blk_slow"]) for r in rows])
        ybe = np.array([int(r["y_chain_blk_entry_slow"]) for r in rows])
        ybsp = np.array([int(r["y_chain_blk_span"]) for r in rows])
        ylsp = np.array([int(r["y_lane_blk_span"]) for r in rows])
        ylbs = np.array([int(r["y_lane_blk_slow"]) for r in rows])
        rho = np.array([float(r["max_crit_rho"]) for r in rows])
        ltail = np.array([float(r["max_lane_tail_m"]) for r in rows])
        sr_l, sp_l = spearmanr(ltail, rho) if np.std(ltail) > 0 else (0.0, 1.0)
        n_loc = int(yl.sum())
        n_loc_not_chn = int(np.sum((yl == 1) & (yc == 0)))
        n_chn_not_lane = int(np.sum((yc == 1) & (yn == 0)))
        cout[c] = {
            "n_episodes": 200,
            "n_crit_edges": int(rows[0]["n_crit_edges"]),
            "n_directed_lane_tracks": int(rows[0]["n_tracks"]),
            "v12_primary_y_chain_parity_exact": True,
            "counts_of_200": {
                "y_local_25m": n_loc,
                "y_chain_25m_pooled_primary": int(yc.sum()),
                "y_chain_sust5s": int(sum(int(r["y_chain_sust5s"]) for r in rows)),
                "y_lane_chain_25m_same_lane": int(yn.sum()),
                "y_lane_chain_sust5s": int(sum(int(r["y_lane_chain_sust5s"]) for r in rows)),
                "y_chain_plus_blk_slow": int(ybs.sum()),
                "y_chain_plus_blk_entry_slow": int(ybe.sum()),
                "y_chain_plus_blk_span_strict": int(ybsp.sum()),
                "y_lane_plus_blk_slow": int(ylbs.sum()),
                "y_lane_plus_blk_span_strict": int(ylsp.sum()),
            },
            "local_only_not_chain": {
                "count": n_loc_not_chn,
                "share_of_all_200": round(n_loc_not_chn / 200.0, 4),
                "share_of_local_positives": round(n_loc_not_chn / n_loc, 4) if n_loc > 0 else None,
            },
            "cross_lane_stitched_only_pooled_not_same_lane": {
                "count": n_chn_not_lane,
                "share_of_all_200": round(n_chn_not_lane / 200.0, 4),
                "share_of_pooled_positives": round(n_chn_not_lane / int(yc.sum()), 4) if yc.sum() > 0 else None,
            },
            "pooled_positive_without_blk_slow": {
                "count": int(np.sum((yc == 1) & (ybs == 0))),
                "of_which_hit_post_clearance_only": int(sum(1 for r in rows if r["y_chain_25m"] == 1 and r["y_chain_blk_slow"] == 0 and r["y_chain_hit_during_blk"] == 0)),
            },
            "same_lane_train_cal_split": {
                "train_pos": int(yn[:100].sum()), "train_neg": int(100 - yn[:100].sum()),
                "cal_pos": int(yn[100:].sum()), "cal_neg": int(100 - yn[100:].sum()),
            },
            "spearman_same_lane_tail_vs_crit_rho": [round(float(sr_l), 4), float(f"{sp_l:.3e}")],
        }

    out = {
        "stage": "v13_c1_lane_endpoint_sensitivity",
        "total_runs": raw, "unique_keys": len(seen), "duplicates": dup,
        "collisions": col, "teleports": tel, "safety_violations": sv,
        "cities": cout,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V13-C1-lane merged 600/600 OK (col={col} tel={tel} sv={sv})")
    for c, info in cout.items():
        ct_d = info["counts_of_200"]
        print(f"  {c}: local={ct_d['y_local_25m']} pooled={ct_d['y_chain_25m_pooled_primary']} same_lane={ct_d['y_lane_chain_25m_same_lane']} (stitch_only={info['cross_lane_stitched_only_pooled_not_same_lane']['count']}) blk_slow={ct_d['y_chain_plus_blk_slow']} blk_span={ct_d['y_chain_plus_blk_span_strict']}")


def _traj_cov_stats(evs_all: list[dict], label_key: str) -> dict[str, Any]:
    """Per-trajectory (n=20) negative coverage vector + paired stats helper."""
    vals, valid_t = [], []
    for t in range(1, 21):
        sl = evs_all[(t - 1) * 16 : t * 16]
        negs = [e for e in sl if int(e[label_key]) == 0]
        if negs:
            vals.append(float(np.mean([1.0 if bool(e["in0"]) else 0.0 for e in negs])))
            valid_t.append(t)
    arr = np.asarray(vals, dtype=float)
    return {
        "n_traj_with_neg": len(valid_t),
        "traj_ids": valid_t,
        "traj_neg_cov": [round(float(x), 5) for x in vals],
        "mean": round(float(arr.mean()), 4) if len(arr) else None,
        "sd": round(float(arr.std(ddof=1)), 4) if len(arr) >= 2 else None,
        "p05_p95": [round(float(np.quantile(arr, 0.05)), 4), round(float(np.quantile(arr, 0.95)), 4)] if len(arr) >= 2 else None,
    }


def analyze_hom(res_dir: Path, out_json: Path) -> None:
    seen: dict[tuple[str, int, int, str], dict] = {}
    dup = col = tel = sv = rep_pi0 = rep_cont = 0
    files = sorted(res_dir.glob("*.json"))
    for fp in files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        st, tid = str(d["stratum"]), int(d["traj_id"])
        col += int(d["branch_collisions"]); tel += int(d["branch_teleports"]); sv += int(d["branch_safety_violations"])
        rep_pi0 += int(d["replays_pi0"]); rep_cont += int(d["replays_pi_cont"])
        for ao in d["arm_results"]:
            arm = str(ao["arm"])
            for er in ao["events"]:
                k = (st, tid, int(er["global_idx"]), arm)
                if k in seen:
                    dup += 1
                else:
                    seen[k] = er
    exp = {(st, t, g, arm) for st in ELIGIBLE_STRATA for t in range(1, 21) for g in range(16) for arm in ADAPTIVE_ARMS}
    assert dup == 0 and set(seen) == exp, f"Hom error: {len(seen)}/{len(exp)} dup={dup}"

    sout = {}
    for st in ELIGIBLE_STRATA:
        aout = {}
        for arm in ADAPTIVE_ARMS:
            evs_all = [seen[(st, t, g, arm)] for t in range(1, 21) for g in range(16)]
            # Three strictly homogeneous unmixed worlds!
            w_base = compute_strict_homogeneous_coverage(evs_all, "y_base_0bar", "external_all_baseline_Y0bar")
            w_pi0 = compute_strict_homogeneous_coverage(evs_all, "y_exact_pi0", "homogeneous_fixed_pi0_Y_H_0_pi0")
            w_cont = compute_strict_homogeneous_coverage(evs_all, "y_exact_pi_cont", "homogeneous_continuation_Y_H_0_pi_gt_i")
            w_base["traj_neg"] = _traj_cov_stats(evs_all, "y_base_0bar")
            w_pi0["traj_neg"] = _traj_cov_stats(evs_all, "y_exact_pi0")
            w_cont["traj_neg"] = _traj_cov_stats(evs_all, "y_exact_pi_cont")

            # Legacy v12 hybrid comparison (for transparent audit delta!)
            has_v12_tw = arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20")
            if has_v12_tw:
                hyb_recs = [{**e, "y_hyb": int(e["y_v12_savestate_twin_pi0"]) if e["y_v12_savestate_twin_pi0"] is not None else int(e["y_obs_sim"])} for e in evs_all]
                v12_hyb_cov = compute_strict_homogeneous_coverage(hyb_recs, "y_hyb", "legacy_v12_HYBRID_NOT_HOMOGENEOUS")
                v12_hyb_cov["exact_homogeneous_all_events"] = False
            else:
                v12_hyb_cov = None

            # Pure RNG-free label disagreement diagnostics!
            s1_evs = [e for e in evs_all if e["is_s1"]]
            ns1_evs = [e for e in evs_all if not e["is_s1"]]
            pr_evs = [e for e in evs_all if e["probed"]]
            v12_rng_flips_s1 = sum(1 for e in s1_evs if e["y_v12_savestate_twin_pi0"] is not None and int(e["y_v12_savestate_twin_pi0"]) != int(e["y_exact_pi0"])) if has_v12_tw else None

            aout[arm] = {
                "world_external_all_baseline": w_base,
                "world_homogeneous_pi0": w_pi0,
                "world_homogeneous_pi_cont": w_cont,
                "legacy_v12_hybrid_reference": v12_hyb_cov,
                "label_disagreements_exact_rng_free": {
                    "all_320_pi0_vs_base": [sum(1 for e in evs_all if e["y_exact_pi0"] != e["y_base_0bar"]), 320],
                    "all_320_picont_vs_base": [sum(1 for e in evs_all if e["y_exact_pi_cont"] != e["y_base_0bar"]), 320],
                    "all_320_picont_vs_pi0_true_future_action_interference": [sum(1 for e in evs_all if e["y_exact_pi_cont"] != e["y_exact_pi0"]), 320],
                    "alert_s1_pi0_vs_base": [sum(1 for e in s1_evs if e["y_exact_pi0"] != e["y_base_0bar"]), len(s1_evs)],
                    "alert_s1_picont_vs_pi0": [sum(1 for e in s1_evs if e["y_exact_pi_cont"] != e["y_exact_pi0"]), len(s1_evs)],
                    "non_alert_pi0_vs_base": [sum(1 for e in ns1_evs if e["y_exact_pi0"] != e["y_base_0bar"]), len(ns1_evs)],
                    "non_alert_obs_vs_pi0_hidden_in_v12_hybrid": [sum(1 for e in ns1_evs if e["y_obs_sim"] != e["y_exact_pi0"]), len(ns1_evs)],
                    "probed_obs_vs_exact_pi0_rng_free": [sum(1 for e in pr_evs if e["y_obs_sim"] != e["y_exact_pi0"]), len(pr_evs)],
                    "v12_savestate_no_rng_vs_exact_pi0_on_s1": [v12_rng_flips_s1, len(s1_evs)] if has_v12_tw else None,
                    "replayed_pi0_count": sum(1 for e in evs_all if e["pi0_source"] == "exact_common_prefix_t0_replay"),
                    "replayed_picont_count": sum(1 for e in evs_all if e["pi_cont_source"] == "exact_common_prefix_t0_continuation_replay"),
                },
            }

        # Same-world paired coverage contrasts (Aug_IPW20 - Aug_Censored, Aug_IPW20 - Cap_IPW20)
        same_world_pairs = {}
        for wk, lk in (("external_baseline", "y_base_0bar"), ("homogeneous_pi0", "y_exact_pi0"), ("homogeneous_pi_cont", "y_exact_pi_cont")):
            pinfo = {}
            for a1, a2 in (("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"), ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20")):
                e1 = [seen[(st, t, g, a1)] for t in range(1, 21) for g in range(16)]
                e2 = [seen[(st, t, g, a2)] for t in range(1, 21) for g in range(16)]
                # Pooled pp diff + paired trajectory diff over trajectories where BOTH have >=1 neg
                t_a, t_b = [], []
                for t in range(1, 21):
                    s1 = [e for e in e1[(t - 1) * 16 : t * 16] if int(e[lk]) == 0]
                    s2 = [e for e in e2[(t - 1) * 16 : t * 16] if int(e[lk]) == 0]
                    if s1 and s2:
                        t_a.append(float(np.mean([1.0 if e["in0"] else 0.0 for e in s1])))
                        t_b.append(float(np.mean([1.0 if e["in0"] else 0.0 for e in s2])))
                n1_cov = float(np.mean([1.0 if e["in0"] else 0.0 for e in e1 if int(e[lk]) == 0])) if any(int(e[lk]) == 0 for e in e1) else None
                n2_cov = float(np.mean([1.0 if e["in0"] else 0.0 for e in e2 if int(e[lk]) == 0])) if any(int(e[lk]) == 0 for e in e2) else None
                st_p = b1_12.trajectory_paired_stats(np.asarray(t_a), np.asarray(t_b), n_boot=10000, seed=20261310) if len(t_a) >= 2 else None
                pinfo[f"{a1}__minus__{a2}"] = {
                    "pooled_neg_cov_a1": round(n1_cov, 4) if n1_cov is not None else None,
                    "pooled_neg_cov_a2": round(n2_cov, 4) if n2_cov is not None else None,
                    "pooled_diff_pp": round((n1_cov - n2_cov) * 100.0, 2) if (n1_cov is not None and n2_cov is not None) else None,
                    "n_paired_traj": len(t_a),
                    "traj_paired_stats": st_p,
                }
            same_world_pairs[wk] = pinfo
        sout[st] = {"arms": aout, "same_world_neg_cov_contrasts": same_world_pairs}

    out = {
        "stage": "v13_c1_homogeneous_all_event_targets",
        "method": "common_prefix_replay_t0",
        "n_shards": len(files),
        "unique_arm_events": len(seen),
        "duplicates": dup,
        "explicit_replays_pi0": rep_pi0,
        "explicit_replays_pi_cont": rep_cont,
        "branch_safety": {"collisions": col, "teleports": tel, "safety_violations": sv},
        "strata": sout,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V13-C1-hom merged {len(seen)}/2880 OK | replays pi0={rep_pi0} cont={rep_cont} | col={col} tel={tel} sv={sv}")
    for st in ELIGIBLE_STRATA:
        for arm in ADAPTIVE_ARMS:
            ad = sout[st]["arms"][arm]
            dis = ad["label_disagreements_exact_rng_free"]
            print(
                f"  {st} {arm[:16]:16s}: base={ad['world_external_all_baseline']['neg_all']} "
                f"pi0={ad['world_homogeneous_pi0']['neg_all']} cont={ad['world_homogeneous_pi_cont']['neg_all']} "
                f"| ns1_obs!=pi0={dis['non_alert_obs_vs_pi0_hidden_in_v12_hybrid']} pr_obs!=pi0={dis['probed_obs_vs_exact_pi0_rng_free']} "
                f"v12_rng_flip={dis['v12_savestate_no_rng_vs_exact_pi0_on_s1']}"
            )


def _one_sample_traj_stats(x: np.ndarray, seed: int) -> dict[str, Any]:
    """Paired/zero-centered t_{n-1} 95% CI + exact two-sided Wilcoxon vs 0."""
    zeros = np.zeros_like(x)
    d = b1_12.trajectory_paired_stats(x, zeros, n_boot=10000, seed=seed)
    nz = x[np.abs(x) > 1e-12]
    if len(nz) > 0:
        wp = float(wilcoxon(nz, alternative="two-sided").pvalue)
    else:
        wp = 1.0
    d["wilcoxon_p_exact"] = float(f"{wp:.6e}")
    d["n_nonzero_traj"] = int(len(nz))
    return d


def analyze_tel(res_dir: Path, out_json: Path) -> None:
    seen: dict[tuple[str, str, int, int], dict] = {}
    dup = tot_runs = col = tel = sv = 0
    all_xml = True
    max_par = 0.0
    max_res = 0.0
    files = sorted(res_dir.glob("*.json"))
    for fp in files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        tot_runs += int(d["n_distinct_5400s_runs"])
        col += int(d["collisions"]); tel += int(d["teleports"]); sv += int(d["safety_violations"])
        all_xml = all_xml and bool(d["all_summary_xml_verified"])
        max_par = max(max_par, float(d["max_v12_delay_parity_err"]))
        for ipw_arm, rows in d["pairs"].items():
            for r in rows:
                k = (ipw_arm, str(r["stratum"]), int(r["traj_id"]), int(r["shift_idx"]))
                if k in seen:
                    dup += 1
                else:
                    seen[k] = r
                max_res = max(max_res, float(r["residual_abs_max"]))
    exp = {(arm, st, t, s) for arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20") for st in ELIGIBLE_STRATA for t in range(1, 21) for s in range(1, 5)}
    assert dup == 0 and set(seen) == exp and max_res <= 1e-7, f"Tel error: {len(seen)}/{len(exp)} dup={dup} res={max_res}"

    comp_keys = [
        "total_diff", "shapley_probe_full", "shapley_adapt_full", "interaction_probe_x_adapt",
        "fwd_probe_full", "fwd_adapt_given_probe", "rev_adapt_only", "rev_probe_given_adapt",
        "probe_in_window_sum", "probe_post_window_tail_sum", "probe_multi_interaction", "single_probe_full_sum",
    ]
    sout = {}
    for st in ELIGIBLE_STRATA:
        pout = {}
        for ipw_arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            sh_rows = [seen[(ipw_arm, st, t, s)] for t in range(1, 21) for s in range(1, 5)]
            comps = {}
            for ci, ck in enumerate(comp_keys):
                tvec = np.array([
                    np.mean([seen[(ipw_arm, st, t, s)][ck] for s in range(1, 5)])
                    for t in range(1, 21)
                ], dtype=np.float64)
                comps[ck] = _one_sample_traj_stats(tvec, seed=20261320 + ci)
            chrono_means = {}
            for slot in range(4):
                tvec = np.array([
                    np.mean([seen[(ipw_arm, st, t, s)]["chrono_steps"][slot] for s in range(1, 5)])
                    for t in range(1, 21)
                ], dtype=np.float64)
                chrono_means[f"slot_{slot}"] = _one_sample_traj_stats(tvec, seed=20261340 + slot)
            sp_all = [sp for r in sh_rows for sp in r["single_probe_details"]]
            tot_m = comps["total_diff"]["diff_mean"]
            # Check exact zero residual on aggregated trajectory means!
            agg_res_shap = abs((comps["shapley_probe_full"]["diff_mean"] + comps["shapley_adapt_full"]["diff_mean"]) - tot_m)
            agg_res_fwd4 = abs((comps["probe_in_window_sum"]["diff_mean"] + comps["probe_post_window_tail_sum"]["diff_mean"] + comps["probe_multi_interaction"]["diff_mean"] + comps["fwd_adapt_given_probe"]["diff_mean"]) - tot_m)
            pout[f"{ipw_arm}__minus__Aug_Censored"] = {
                "n_shifts": 80,
                "n_trajectories": 20,
                "n_shifts_identical": sum(int(r["identical"]) for r in sh_rows),
                "n_P_slots": sum(len(r["P_slots"]) for r in sh_rows),
                "n_E_slots": sum(len(r["E_slots"]) for r in sh_rows),
                "n_E_slots_with_quantile_diff": sum(len(r["E_slots_q_diff"]) for r in sh_rows),
                "per_probe_mean_full_5400_vehh": round(float(np.mean([x["full_5400_diff"] for x in sp_all])), 4) if sp_all else 0.0,
                "per_probe_mean_in_win_vehh": round(float(np.mean([x["in_win_diff"] for x in sp_all])), 4) if sp_all else 0.0,
                "per_probe_mean_post_win_tail_vehh": round(float(np.mean([x["post_win_tail_diff"] for x in sp_all])), 4) if sp_all else 0.0,
                "agg_residual_shapley": round(agg_res_shap, 9),
                "agg_residual_fwd4": round(agg_res_fwd4, 9),
                "components_vehh_per_shift": comps,
                "chronological_slot_steps": chrono_means,
            }
        sout[st] = pout

    out = {
        "stage": "v13_c2_exact_telescoping_hybrid_decomposition",
        "horizon_s": c12.SHIFT_END_S,
        "ledger": "full_5400s_common_od_delay_vehh",
        "n_shards": len(files),
        "unique_pair_shifts": len(seen),
        "duplicates": dup,
        "total_distinct_5400s_runs": tot_runs,
        "max_v12_delay_parity_err": round(max_par, 7),
        "max_shift_identity_residual": round(max_res, 10),
        "all_summary_xml_verified": all_xml,
        "safety": {"collisions": col, "teleports": tel, "safety_violations": sv},
        "strata": sout,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V13-C2-tel merged {len(seen)}/480 OK | runs={tot_runs} col={col} max_res={max_res:.2e} max_par={max_par:.2e}")
    for st in ELIGIBLE_STRATA:
        d = sout[st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
        cm = d["components_vehh_per_shift"]
        print(
            f"  {st}: tot={cm['total_diff']['diff_mean']:+.2f} | "
            f"Shap(probe={cm['shapley_probe_full']['diff_mean']:+.2f}, adapt={cm['shapley_adapt_full']['diff_mean']:+.2f}, inter={cm['interaction_probe_x_adapt']['diff_mean']:+.2f}) | "
            f"Fwd4(inw={cm['probe_in_window_sum']['diff_mean']:+.2f}, tail={cm['probe_post_window_tail_sum']['diff_mean']:+.2f}, "
            f"multi={cm['probe_multi_interaction']['diff_mean']:+.2f}, adapt={cm['fwd_adapt_given_probe']['diff_mean']:+.2f}) "
            f"[P={d['n_P_slots']} E={d['n_E_slots']}]"
        )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=[
        "c0_fidelity", "c1_lane_endpoint", "c1_homogeneous_targets", "c2_telescoping_decomp",
        "analyze_lane", "analyze_hom", "analyze_tel",
    ])
    ap.add_argument("--stage-dir", type=Path, default=STAGE_DEFAULT)
    ap.add_argument("--city-tag", type=str, default="")
    ap.add_argument("--start-id", type=int, default=1)
    ap.add_argument("--end-id", type=int, default=50)
    ap.add_argument("--stratum", type=str, default="")
    ap.add_argument("--traj-id", type=int, default=1)
    ap.add_argument("--res-dir", type=Path, default=None)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()

    if args.mode == "c0_fidelity":
        run_mode_c0_fidelity(args.stage_dir, args.out_json)
    elif args.mode == "c1_lane_endpoint":
        run_mode_c1_lane(args.stage_dir, args.city_tag, args.start_id, args.end_id, args.out_json)
    elif args.mode == "c1_homogeneous_targets":
        run_mode_c1_hom(args.stage_dir, args.stratum, args.traj_id, args.out_json)
    elif args.mode == "c2_telescoping_decomp":
        run_mode_c2_tel(args.stage_dir, args.stratum, args.traj_id, args.out_json)
    elif args.mode == "analyze_lane":
        analyze_lane(args.res_dir, args.stage_dir / "outputs" / "v12_c1a_connected_endpoint_bundles.json", args.out_json)
    elif args.mode == "analyze_hom":
        analyze_hom(args.res_dir, args.out_json)
    elif args.mode == "analyze_tel":
        analyze_tel(args.res_dir, args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
