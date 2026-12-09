#!/usr/bin/env python3
"""v14.0 Stage V14-C: Pre-Locked Same-Ledger Cumulative Cutoff Decomposition J(h),
Spatial Physical Queue Recovery Trajectories, Strict Zero-Fallback XML Lane-Link Audit,
and Expanded 9-Fork Microscopic Restoration Verification.

Strictly implements `docs/first_paper_v14_same_ledger_and_clarity_closure_plan_2026-12-08.md`
on the exact existing locked `v12` exogenous histories (zero new cities/seeds/tuning):
  - `c0_fork`        : Expanded single-fork restoration verification (9 ultra-parallel shards)
                       adding TLS remaining switch time, phase duration, controller phase/timer,
                       per-link continuous green, max_link_cont_green, safety_violations,
                       conn_tail_m, lane_tail_m, clearance-detector state, and observation buffer.
  - `c2_strict_lane` : Zero-fallback SUMO `.net.xml` lane-to-lane `<connection>` tracking across
                       all 600 baseline runs (12 shards x 50 runs), plus strict 3-way clearance
                       timing (`t < t_c`, `t == t_c`, `t > t_c`) and per-episode `inc_id` parity
                       against archived `V12-C1a` baseline records.
  - `c1_same_ledger` : Exact same-ledger cumulative positive-part per-vehicle excess delay `J(h)`
                       and signed `J_signed(h)` across all 276 distinct 5,400-s common-demand runs
                       (60 shards), computing independent increments on `[0, t_1]`, `(t_1, t_2]`,
                       `(t_2, 5400]`, exact movement-class sums `sum_c J_c(h) == J(h)`, 60-s grid
                       curves, time-resolved multi-probe interaction `M(h)`, departure-cohort
                       splits, `summary.xml` running/waiting curves, and 10-s spatial halted/occ.
                       queue recovery trajectories across all corridor & cross-street groups.
  - `analyze_c0` / `analyze_c2` / `analyze_c1` : Exact-Cartesian remote mergers with hard assertions.
"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import copy
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np
from scipy.stats import spearmanr, t as student_t, wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v13_closure",
    _HERE.parent / "v12_closure",
    _HERE.parent / "v11_closure",
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
    Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts"),
):
    if (_cand / "run_v12_c1_causal_bifurcation_worker.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))
    if (_cand / "run_v13_c_exact_causal_worker.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v8_r3_faithful_sumo_worker as v8  # noqa: E402
import run_v10_r2_movement_and_ppv_worker as r2  # noqa: E402
import run_v10_r3_same_clock_worker as r3  # noqa: E402
import run_v12_c1_causal_bifurcation_worker as c12  # noqa: E402
import run_v13_c_exact_causal_worker as c13  # noqa: E402

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")
ELIGIBLE_STRATA = ["slc_b0", "slc_b20", "bcn1875_b0"]
CITIES_LANE = ["slc_700e_sb_osm", "barcelona_imd_1875", "paris_bsg_osm"]
SG_KEYS = ("main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted")
GRID_60 = [float(h) for h in range(0, c12.SHIFT_END_S + 1, 60)]  # 91 cutoffs: 0, 60, ..., 5400
C0_FORK_SPECS = [
    (st, tid, sh)
    for st in ELIGIBLE_STRATA
    for (tid, sh) in ((1, 1), (2, 1), (3, 3))
]


# ---------------------------------------------------------------------------
# Pure, unit-testable functions (E01, E03, E04, E05)
# ---------------------------------------------------------------------------

def build_strict_xml_lane_tracks_from_graph(
    crit_edges: list[str],
    edge_lane_counts: dict[str, int],
    explicit_connections: list[tuple[str, str, int, int]],
) -> dict[str, Any]:
    """Build directed contiguous lane tracks along `crit_edges` using EXPLICIT connections ONLY.

    Zero geometric lane-index fallback: any lane on `eu` without an explicit `<connection>`
    to `ed` terminates (`dead_end_lanes`) and CANNOT artificially chain to downstream edges.
    Only tracks legally traversing ALL edges `crit_edges[0] -> ... -> crit_edges[-1]` can
    connect the downstream stop line to the upstream entry.
    """
    if not crit_edges:
        return {"lid_to_tracks": {}, "through_tracks": [], "dead_end_lanes": [], "fallback_links_added": 0}
    if len(crit_edges) == 1:
        e = crit_edges[0]
        tracks = [f"T{li}_{li}" for li in range(int(edge_lane_counts[e]))]
        return {
            "lid_to_tracks": {f"{e}_{li}": [f"T{li}_{li}"] for li in range(int(edge_lane_counts[e]))},
            "through_tracks": tracks,
            "dead_end_lanes": [],
            "fallback_links_added": 0,
        }
    conn_map: dict[tuple[str, str, int], list[int]] = defaultdict(list)
    for eu, ed, fl, tl in explicit_connections:
        if tl not in conn_map[(eu, ed, int(fl))]:
            conn_map[(eu, ed, int(fl))].append(int(tl))

    next_map: dict[str, list[str]] = {}
    dead_ends: list[str] = []
    for idx in range(len(crit_edges) - 1):
        eu, ed = crit_edges[idx], crit_edges[idx + 1]
        for li in range(int(edge_lane_counts[eu])):
            lid = f"{eu}_{li}"
            succs = [f"{ed}_{tl}" for tl in sorted(conn_map.get((eu, ed, li), [])) if 0 <= tl < int(edge_lane_counts[ed])]
            if not succs:
                dead_ends.append(lid)
            next_map[lid] = succs

    paths: list[list[str]] = [[f"{crit_edges[0]}_{li}"] for li in range(int(edge_lane_counts[crit_edges[0]]))]
    for _ in range(len(crit_edges) - 1):
        nxt_paths: list[list[str]] = []
        for p in paths:
            for nxt in next_map.get(p[-1], []):
                nxt_paths.append(p + [nxt])
        paths = nxt_paths

    lid_to_tracks: dict[str, list[str]] = defaultdict(list)
    through_tracks: list[str] = []
    for pi, p in enumerate(paths):
        tk = f"T{pi}_" + ">".join(x.split("_")[-1] for x in p)
        through_tracks.append(tk)
        for lid in p:
            lid_to_tracks[lid].append(tk)
    # Isolated/dead-end lanes remain strictly on their own single-lane key (cannot cross edges!)
    for e in crit_edges:
        for li in range(int(edge_lane_counts[e])):
            lid = f"{e}_{li}"
            if lid not in lid_to_tracks:
                lid_to_tracks[lid].append(f"DEAD_{lid}")

    return {
        "lid_to_tracks": dict(lid_to_tracks),
        "through_tracks": through_tracks,
        "dead_end_lanes": sorted(set(dead_ends)),
        "fallback_links_added": 0,
    }


def build_strict_xml_lane_tracks(net_xml_path: Path, crit_edges: list[str]) -> dict[str, Any]:
    """Parse explicit `<edge>` lane counts and `<connection>` tags directly from SUMO `.net.xml`."""
    eset = set(crit_edges)
    adj_pairs = set(zip(crit_edges[:-1], crit_edges[1:]))
    lane_counts: dict[str, int] = {}
    conns: list[tuple[str, str, int, int]] = []
    root = ET.parse(net_xml_path).getroot()
    for e in root.findall("edge"):
        eid = e.attrib.get("id", "")
        if eid in eset and "function" not in e.attrib:
            lane_counts[eid] = len(e.findall("lane"))
    for c in root.findall("connection"):
        pair = (c.attrib.get("from", ""), c.attrib.get("to", ""))
        if pair in adj_pairs:
            conns.append((pair[0], pair[1], int(c.attrib["fromLane"]), int(c.attrib["toLane"])))
    return build_strict_xml_lane_tracks_from_graph(crit_edges, lane_counts, conns)


def classify_clearance_timing(first_hit_t: int | None, t_clear: int) -> str:
    """Strictly separate hit strictly before, exactly at, or strictly after clearance second."""
    if first_hit_t is None:
        return "no_hit"
    if int(first_hit_t) < int(t_clear):
        return "during_blockage"
    if int(first_hit_t) == int(t_clear):
        return "at_clearance_second"
    return "strictly_post_clearance"


def compute_cumulative_j_arrays(
    dep_arr: np.ndarray,
    arr_arr: np.ndarray,
    rff_arr: np.ndarray,
    sg_idx_arr: np.ndarray,
    cutoffs: list[float],
    n_classes: int = len(SG_KEYS),
) -> dict[str, Any]:
    """Compute exact per-vehicle cumulative common-OD excess travel time at arbitrary horizons `h`.

    Matches `v8.compute_common_od_excess_time(dep, arr_h, h, rff)` bit-for-bit:
      - vehicles with `dep >= h` contribute 0;
      - vehicles with `dep < h` and `arr <= h` use `t_out = arr`;
      - vehicles with `dep < h` and (`arr is nan` or `arr > h`) use `t_out = h` (running OR unentered!).
    At `h = 5400.0`, `j_pos == common_od_delay_vehh` to `<= 1e-11 veh-h`.
    """
    n_h = len(cutoffs)
    j_pos = np.zeros(n_h, dtype=np.float64)
    j_signed = np.zeros(n_h, dtype=np.float64)
    j_pos_cls = np.zeros((n_classes, n_h), dtype=np.float64)
    j_sig_cls = np.zeros((n_classes, n_h), dtype=np.float64)
    n_faster = np.zeros(n_h, dtype=np.int64)
    has_arr = np.isfinite(arr_arr)
    rff_nn = np.maximum(0.0, rff_arr)

    for hi, h in enumerate(cutoffs):
        hf = float(h)
        elig = dep_arr < hf
        if not np.any(elig):
            continue
        arr_by = elig & has_arr & (arr_arr <= hf)
        t_out = np.where(arr_by, arr_arr, hf)
        occ = np.where(elig, np.maximum(0.0, t_out - dep_arr), 0.0)
        ref = np.where(elig, np.minimum(rff_nn, np.maximum(0.0, hf - dep_arr)), 0.0)
        sig_s = occ - ref
        pos_s = np.maximum(0.0, sig_s)
        j_pos[hi] = float(np.sum(pos_s) / 3600.0)
        j_signed[hi] = float(np.sum(sig_s) / 3600.0)
        n_faster[hi] = int(np.sum(elig & (sig_s < -1e-6)))
        for ci in range(n_classes):
            m = sg_idx_arr == ci
            if np.any(m):
                j_pos_cls[ci, hi] = float(np.sum(pos_s[m]) / 3600.0)
                j_sig_cls[ci, hi] = float(np.sum(sig_s[m]) / 3600.0)
    return {
        "cutoffs": [float(x) for x in cutoffs],
        "j_pos": j_pos,
        "j_signed": j_signed,
        "j_clamp": j_pos - j_signed,
        "j_pos_cls": j_pos_cls,
        "j_sig_cls": j_sig_cls,
        "n_faster": n_faster,
    }


def compute_independent_interval_diff(
    ja_t1: float, ja_t2: float, ja_H: float,
    jb_t1: float, jb_t2: float, jb_H: float,
) -> dict[str, float]:
    """Independently compute pre-issue, in-window, and post-window differences on one J(h) ledger."""
    d_pre = float(ja_t1 - jb_t1)
    d_in = float((ja_t2 - ja_t1) - (jb_t2 - jb_t1))
    d_post = float((ja_H - ja_t2) - (jb_H - jb_t2))
    d_tot = float(ja_H - jb_H)
    res = abs((d_pre + d_in + d_post) - d_tot)
    return {
        "d_pre": d_pre,
        "d_in": d_in,
        "d_post": d_post,
        "d_total": d_tot,
        "residual": float(res),
    }


def _one_sample_stats(x: np.ndarray) -> dict[str, Any]:
    n = len(x)
    m = float(np.mean(x))
    sd = float(np.std(x, ddof=1)) if n >= 2 else 0.0
    se = sd / math.sqrt(n) if n >= 2 else 0.0
    crit = float(student_t.ppf(0.975, df=n - 1)) if n >= 2 else 0.0
    nz = x[np.abs(x) > 1e-12]
    n_nz = int(len(nz))
    has_ties = bool(len(np.unique(np.abs(np.round(nz, 10)))) < n_nz) if n_nz > 0 else False
    if n_nz == 0:
        wp, meth, stat = 1.0, "degenerate_all_zero", 0.0
    else:
        use_exact = (n_nz <= 50) and (not has_ties)
        wr = wilcoxon(nz, zero_method="wilcox", alternative="two-sided", method=("exact" if use_exact else "approx"))
        wp, meth, stat = float(wr.pvalue), ("exact" if use_exact else "asymptotic_normal"), float(wr.statistic)
    return {
        "n": int(n),
        "n_nonzero": n_nz,
        "has_ties": has_ties,
        "mean": round(m, 6),
        "sd": round(sd, 6),
        "t_ci95": [round(m - crit * se, 6), round(m + crit * se, 6)],
        "wilcoxon_method": meth,
        "wilcoxon_stat": stat,
        "wilcoxon_p": wp,
        "wilcoxon_p_str": f"{wp:.3e}" if wp < 1e-3 else f"{wp:.4f}",
    }


def _extract_vehicle_arrays(
    trip_path: Path,
    veh_meta: dict[str, tuple[float, str, str]],
    rff_map: dict[str, float],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return `(dep, arr, rff, sg_idx)` aligned across ALL `len(veh_meta)` scheduled vehicles."""
    sg_to_i = {k: i for i, k in enumerate(SG_KEYS)}
    arr_map: dict[str, float] = {}
    troot = ET.parse(trip_path).getroot()
    for ti in troot.findall("tripinfo"):
        vid = ti.attrib["id"]
        av = float(ti.attrib.get("arrival", "-1"))
        if av >= 0.0:
            arr_map[vid] = av
    vids = sorted(veh_meta.keys())
    n = len(vids)
    dep = np.empty(n, dtype=np.float64)
    arr = np.full(n, np.nan, dtype=np.float64)
    rff = np.empty(n, dtype=np.float64)
    sgi = np.empty(n, dtype=np.int64)
    for i, vid in enumerate(vids):
        ds, brid, sg = veh_meta[vid]
        dep[i] = float(ds)
        rff[i] = float(rff_map[brid])
        sgi[i] = sg_to_i[sg]
        if vid in arr_map:
            arr[i] = arr_map[vid]
    return dep, arr, rff, sgi


def _parse_summary_10s(summ_path: Path, n_bins: int = 540) -> tuple[np.ndarray, np.ndarray]:
    """Aggregate SUMO `summary.xml` `running` and `waiting` counts into 10-s bin means."""
    run_sum = np.zeros(n_bins, dtype=np.float64)
    wait_sum = np.zeros(n_bins, dtype=np.float64)
    cnt = np.zeros(n_bins, dtype=np.float64)
    sroot = ET.parse(summ_path).getroot()
    for st in sroot.findall("step"):
        tf = int(float(st.attrib["time"]))
        bi = tf // 10
        if 0 <= bi < n_bins:
            run_sum[bi] += float(st.attrib["running"])
            wait_sum[bi] += float(st.attrib["waiting"])
            cnt[bi] += 1.0
    m = cnt > 0
    run_sum[m] /= cnt[m]
    wait_sum[m] /= cnt[m]
    return run_sum, wait_sum


def _snapshot_full_state(
    traci: Any,
    zone_tids: set[str],
    blk_e: str,
    all_lanes: list[int],
    ctrls: dict[str, Any],
    buf: deque,
    active_det: Any,
    hold_until: int,
    ep_snap: dict[str, Any],
) -> dict[str, Any]:
    """Complete microscopic + controller + detector + queue-tail snapshot at fork instant."""
    base = c13._snapshot_micro_state(traci, zone_tids, blk_e, all_lanes)
    tls_timing = {}
    for tid in sorted(zone_tids):
        try:
            ns = float(traci.trafficlight.getNextSwitch(tid))
            pd = float(traci.trafficlight.getPhaseDuration(tid))
        except Exception:
            ns = pd = float("nan")
        tls_timing[tid] = (ns, pd)
    ctrl_snap = {}
    for tid in sorted(ctrls.keys()):
        c = ctrls[tid]
        ctrl_snap[tid] = {
            "phase": str(c.phase),
            "timer": int(c.timer),
            "g_main_cur": int(c.g_main_cur),
            "g_cross_cur": int(c.g_cross_cur),
            "g_aff_cur": int(c.g_aff_cur),
            "dir_meter_active": bool(c.dir_meter_active),
            "link_cont_green": list(int(x) for x in c.link_cont_green),
            "max_link_cont_green": int(c.max_link_cont_green),
            "safety_violations": int(c.safety_violations),
            "exec_main_g_s": int(c.exec_main_g_s),
            "exec_cross_g_s": int(c.exec_cross_g_s),
            "exec_switches": int(c.exec_switches),
        }
    det_snap = None if active_det is None else {
        k: v for k, v in active_det.__dict__.items() if isinstance(v, (int, float, str, bool, type(None)))
    }
    base["tls_timing"] = tls_timing
    base["ctrl_snap"] = ctrl_snap
    base["det_snap"] = det_snap
    base["hold_until"] = int(hold_until)
    base["obs_buf"] = [dict(x) for x in buf]
    base["conn_tail_m"] = float(ep_snap["conn_tail_m"])
    base["lane_tail_m"] = float(ep_snap["lane_tail_m"])
    return base


def _compare_full_state(ref: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    out = c13._compare_micro_state(ref, cand)
    # TLS timing
    ns_diffs, pd_diffs = [], []
    for tid in ref["tls_timing"]:
        r_ns, r_pd = ref["tls_timing"][tid]
        c_ns, c_pd = cand["tls_timing"][tid]
        if math.isfinite(r_ns) and math.isfinite(c_ns):
            ns_diffs.append(abs(r_ns - c_ns))
        if math.isfinite(r_pd) and math.isfinite(c_pd):
            pd_diffs.append(abs(r_pd - c_pd))
    out["max_tls_next_switch_diff_s"] = max(ns_diffs) if ns_diffs else 0.0
    out["max_tls_phase_dur_diff_s"] = max(pd_diffs) if pd_diffs else 0.0
    # Controller Python state
    out["ctrl_phase_equal"] = all(ref["ctrl_snap"][t]["phase"] == cand["ctrl_snap"][t]["phase"] for t in ref["ctrl_snap"])
    out["ctrl_timer_max_diff_s"] = max(abs(ref["ctrl_snap"][t]["timer"] - cand["ctrl_snap"][t]["timer"]) for t in ref["ctrl_snap"])
    out["ctrl_g_cur_equal"] = all(
        (ref["ctrl_snap"][t]["g_main_cur"], ref["ctrl_snap"][t]["g_cross_cur"], ref["ctrl_snap"][t]["g_aff_cur"])
        == (cand["ctrl_snap"][t]["g_main_cur"], cand["ctrl_snap"][t]["g_cross_cur"], cand["ctrl_snap"][t]["g_aff_cur"])
        for t in ref["ctrl_snap"]
    )
    out["ctrl_link_cont_green_equal"] = all(ref["ctrl_snap"][t]["link_cont_green"] == cand["ctrl_snap"][t]["link_cont_green"] for t in ref["ctrl_snap"])
    out["ctrl_max_link_cont_green_diff"] = max(abs(ref["ctrl_snap"][t]["max_link_cont_green"] - cand["ctrl_snap"][t]["max_link_cont_green"]) for t in ref["ctrl_snap"])
    out["ctrl_safety_violations_equal"] = all(ref["ctrl_snap"][t]["safety_violations"] == cand["ctrl_snap"][t]["safety_violations"] for t in ref["ctrl_snap"])
    out["ctrl_exec_counters_equal"] = all(
        (ref["ctrl_snap"][t]["exec_main_g_s"], ref["ctrl_snap"][t]["exec_cross_g_s"], ref["ctrl_snap"][t]["exec_switches"])
        == (cand["ctrl_snap"][t]["exec_main_g_s"], cand["ctrl_snap"][t]["exec_cross_g_s"], cand["ctrl_snap"][t]["exec_switches"])
        for t in ref["ctrl_snap"]
    )
    out["det_state_equal"] = (ref["det_snap"] == cand["det_snap"])
    out["hold_until_equal"] = (ref["hold_until"] == cand["hold_until"])
    buf_diffs = [0.0]
    if len(ref["obs_buf"]) != len(cand["obs_buf"]):
        buf_diffs.append(9999.0)
    else:
        for rb, cb in zip(ref["obs_buf"], cand["obs_buf"]):
            for k in rb:
                buf_diffs.append(abs(float(rb[k]) - float(cb[k])))
    out["obs_buf_max_diff"] = max(buf_diffs)
    out["conn_tail_diff_m"] = abs(float(ref["conn_tail_m"]) - float(cand["conn_tail_m"]))
    out["lane_tail_diff_m"] = abs(float(ref["lane_tail_m"]) - float(cand["lane_tail_m"]))
    out["all_extended_fields_exact"] = bool(
        out["veh_id_set_equal"] and out["lane_id_mismatches"] == 0
        and out["max_pos_diff_m"] == 0.0 and out["max_spd_diff_mps"] == 0.0
        and out["tls_equal"] and out["lane_maxspd_equal"]
        and out["max_tls_next_switch_diff_s"] == 0.0 and out["max_tls_phase_dur_diff_s"] == 0.0
        and out["ctrl_phase_equal"] and out["ctrl_timer_max_diff_s"] == 0
        and out["ctrl_g_cur_equal"] and out["ctrl_link_cont_green_equal"]
        and out["ctrl_max_link_cont_green_diff"] == 0 and out["ctrl_safety_violations_equal"]
        and out["ctrl_exec_counters_equal"] and out["det_state_equal"]
        and out["hold_until_equal"] and out["obs_buf_max_diff"] == 0.0
        and out["conn_tail_diff_m"] == 0.0 and out["lane_tail_diff_m"] == 0.0
    )
    return out


# ---------------------------------------------------------------------------
# Mode 1: V14-C0 Expanded Single-Fork Restoration Gate (9 shards!)
# ---------------------------------------------------------------------------

def _run_c0_full(
    sumo_bin: str, st: dict, cfg: dict, spec: dict, rou_p: Path, veh_meta: dict,
    seed: int, evs: list[dict], avec: tuple[int, ...], t_end: int,
    t_snap: int, track_slot: int, lid_tracks: dict, need_full_od: bool,
    save_opts: tuple[Path, bool, int | None] | None = None,
) -> dict[str, Any]:
    import traci
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    tmpdir = Path(tempfile.mkdtemp(prefix="v14c0_")) if need_full_od else None
    try:
        cmd = [
            sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
            "--step-length", "1.0", "--time-to-teleport", "-1",
            "--collision.action", "warn", "--seed", str(seed),
            "--no-warnings", "true", "--no-step-log", "true",
        ]
        if save_opts is not None:
            _, use_rng, prec = save_opts
            if use_rng:
                cmd += ["--save-state.rng", "true"]
            if prec is not None:
                cmd += ["--save-state.precision", str(prec)]
        trip_p = summ_p = None
        if need_full_od and tmpdir is not None:
            trip_p = tmpdir / "tripinfo.xml"; summ_p = tmpdir / "summary.xml"
            cmd += ["--tripinfo-output", str(trip_p), "--tripinfo-output.write-unfinished", "true", "--summary-output", str(summ_p)]
        c13._traci_start_safe(traci, cmd)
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
            v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
            hold_sawh = int(cfg["hold_sawh_s"])
            buf: deque[dict[str, float]] = deque(maxlen=11)
            active_det = None; hold_until = -1
            col = tel = 0; y_conn = y_lane = 0; thit_c = thit_l = None; occ_win = 0.0
            t_iss_trk = int(evs[track_slot]["t_issue"])
            hor_trk = min(c12.SHIFT_END_S - 1, int(evs[track_slot]["t_0"]) + c12.LABEL_HORIZON_S)
            snap_full = None; py_snap = None
            for t in range(t_end + 1):
                blk_n = 0
                for ev in evs:
                    if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                        blk_n = max(blk_n, int(ev["n_blk"]))
                if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                    for li in all_lanes:
                        traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n else orig_spds[f"{blk_e}_{li}"])
                ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))
                if t_iss_trk < t <= hor_trk and (thit_c is None or thit_l is None):
                    epm = c13.measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)
                    if thit_c is None and epm["conn_hit"]:
                        y_conn = 1; thit_c = t
                    if thit_l is None and epm["lane_hit"]:
                        y_lane = 1; thit_l = t
                if t == t_snap:
                    ep_sn = c13.measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)
                    snap_full = _snapshot_full_state(traci, zone_tids, blk_e, all_lanes, ctrls, buf, active_det, hold_until, ep_sn)
                    if save_opts is not None:
                        traci.simulation.saveState(str(save_opts[0]))
                        py_snap = (copy.deepcopy(ctrls), list(copy.deepcopy(buf)), copy.deepcopy(active_det), int(hold_until))
                for si, ev in enumerate(evs):
                    if t == ev["t_act"] and bool(avec[si]):
                        active_det = r3.CausalClearanceDetector(t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff, min_active_s=30, confirm_s=15, max_cap_s=660)
                buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                obs = buf[0]; active_inc = False
                if active_det is not None:
                    if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                        hold_until = max(hold_until, t + hold_sawh); active_det = None
                    else:
                        active_inc = True
                in_hold = (not active_inc) and (t < hold_until)
                c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)
                if t_iss_trk <= t <= hor_trk:
                    occ_win += float(traci.simulation.getMinExpectedNumber())
                traci.simulationStep()
                col += int(traci.simulation.getCollidingVehiclesNumber())
                tel += int(traci.simulation.getStartingTeleportNumber())
            max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
            sv = sum(c.safety_violations for c in ctrls.values())
        finally:
            traci.close()
        delay_od = None
        if need_full_od and trip_p is not None and summ_p is not None:
            delay_od = float(r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(c12.SHIFT_END_S), tel)["common_od_delay_vehh"])
        return {
            "snap_full": snap_full, "py_snap": py_snap, "y_conn": y_conn, "y_lane": y_lane,
            "thit_conn": thit_c, "occ_win_vehh": occ_win / 3600.0, "delay_od": delay_od,
            "max_g": int(max_g), "sv": int(sv), "col": int(col), "tel": int(tel),
        }
    finally:
        if tmpdir is not None:
            shutil.rmtree(tmpdir, ignore_errors=True)


def run_mode_c0_fork(stage_dir: Path, fork_idx: int, out_json: Path) -> None:
    st_name, tid, sh_idx = C0_FORK_SPECS[fork_idx]
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    sumo_ver = subprocess.check_output([sumo_bin, "--version"], text=True).splitlines()[0]
    ct, bf, _ = c12.STRATA_POOL[st_name]
    cfg = c12.CITY_CFGS[ct]
    st = c12._prepare_static(stage_dir, ct)
    lt_info = build_strict_xml_lane_tracks(Path(st["net_path"]), list(st["base_spec"]["crit_block_edges"]))
    lid_tracks = lt_info["lid_to_tracks"]

    sd = json.loads((stage_dir / "results_v12" / "v12_r1" / "c1b_live" / f"v12_c1b_{st_name}_t{tid:02d}.json").read_text(encoding="utf-8"))
    ao = next(a for a in sd["arm_results"] if a["arm"] == "Mondrian_Aug_IPW20")
    g0 = (sh_idx - 1) * 4
    evs_rec = sorted([e for e in ao["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
    avec = tuple(int(bool(e["acted"])) for e in evs_rec)
    slot = next((k for k in (0, 1, 2) if bool(evs_rec[k]["is_s1"]) or bool(evs_rec[k]["acted"])), 0)
    sh_info = c12.build_traj_shifts(st_name, tid)[sh_idx - 1]
    evs = sh_info["events"]; seed = int(sh_info["seed"]); lf = float(sh_info["load_factor"])
    spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], c12.SHIFT_END_S)
    t_iss = int(evs[slot]["t_issue"])
    hor = min(c12.SHIFT_END_S - 1, int(evs[slot]["t_0"]) + c12.LABEL_HORIZON_S)
    sh_v12 = next(r for r in ao["shifts"] if int(r["shift_idx"]) == sh_idx)

    t0_w = time.time()
    tmpdir = Path(tempfile.mkdtemp(prefix=f"v14c0f{fork_idx}_"))
    try:
        rou_p = tmpdir / "r.rou.xml"
        vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, evs, c12.SHIFT_END_S)
        v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
        veh_meta = {vid: (dep, brid, sg) for dep, vid, _, brid, sg in vehs}
        sp_def = tmpdir / "st_def.xml"; sp_rng = tmpdir / "st_rng.xml"

        ref_def = _run_c0_full(sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, avec, hor, t_iss, slot, lid_tracks, False, (sp_def, False, None))
        ref_full = _run_c0_full(sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, avec, c12.SHIFT_END_S - 1, t_iss, slot, lid_tracks, True, (sp_rng, True, 8))
        rep_t0 = _run_c0_full(sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, avec, c12.SHIFT_END_S - 1, t_iss, slot, lid_tracks, True, None)
        rl_def = c13._run_reload_shadow(sumo_bin, st, cfg, spec, rou_p, sp_def, t_iss, hor, seed, evs, avec, ref_def["py_snap"], slot)
        rl_rng = c13._run_reload_shadow(sumo_bin, st, cfg, spec, rou_p, sp_rng, t_iss, hor, seed, evs, avec, ref_full["py_snap"], slot)

        cmp_t0 = _compare_full_state(ref_full["snap_full"], rep_t0["snap_full"])
        t0_occ_d = abs(rep_t0["occ_win_vehh"] - ref_full["occ_win_vehh"])
        t0_del_d = abs(rep_t0["delay_od"] - ref_full["delay_od"])
        v12_del_d = abs(ref_full["delay_od"] - float(sh_v12["common_od_delay_vehh"]))
        t0_pass = bool(
            cmp_t0["all_extended_fields_exact"]
            and rep_t0["y_conn"] == ref_full["y_conn"] and rep_t0["y_lane"] == ref_full["y_lane"]
            and rep_t0["thit_conn"] == ref_full["thit_conn"]
            and t0_occ_d == 0.0 and t0_del_d == 0.0
            and rep_t0["max_g"] == ref_full["max_g"] and rep_t0["sv"] == ref_full["sv"]
            and rep_t0["col"] == ref_full["col"] and rep_t0["tel"] == ref_full["tel"]
        )
        def _rl_sum(rl: dict, ref: dict) -> dict[str, Any]:
            sc = c13._compare_micro_state(ref["snap_full"], rl["snap_start"])
            od = abs(float(rl["occ_win_vehh"]) - float(ref["occ_win_vehh"]))
            return {
                "max_pos_diff_m": sc["max_pos_diff_m"],
                "max_spd_diff_mps": sc["max_spd_diff_mps"],
                "y_conn_flip": int(rl["y_conn"] != ref["y_conn"]),
                "y_lane_flip": int(rl["y_lane"] != ref["y_lane"]),
                "occ_win_diff_vehh": round(od, 10),
                "exact_pass": bool(sc["max_pos_diff_m"] == 0.0 and sc["max_spd_diff_mps"] == 0.0 and od <= 1e-9 and rl["y_conn"] == ref["y_conn"]),
            }
        rec = {
            "fork_idx": fork_idx, "fork_id": f"{st_name}_t{tid:02d}_s{sh_idx}_slot{slot}",
            "sumo_version": sumo_ver, "stratum": st_name, "traj_id": tid, "shift_idx": sh_idx,
            "regime": sh_info["regime"], "slot": slot, "t_issue": t_iss, "hor": hor,
            "action_vec": list(avec), "elapsed_s": round(time.time() - t0_w, 2),
            "v12_archived_delay_diff_vehh": round(v12_del_d, 8),
            "saveState_v12_default": _rl_sum(rl_def, ref_def),
            "saveState_rng_prec8": _rl_sum(rl_rng, ref_full),
            "common_prefix_replay_t0": {
                "at_fork_extended": cmp_t0,
                "y_conn_flip": int(rep_t0["y_conn"] != ref_full["y_conn"]),
                "y_lane_flip": int(rep_t0["y_lane"] != ref_full["y_lane"]),
                "end_max_cont_green_diff": abs(rep_t0["max_g"] - ref_full["max_g"]),
                "end_safety_violations_diff": abs(rep_t0["sv"] - ref_full["sv"]),
                "occ_win_diff_vehh": round(t0_occ_d, 10),
                "common_od_delay_diff_vehh": round(t0_del_d, 10),
                "collisions": rep_t0["col"], "teleports": rep_t0["tel"], "safety_violations": rep_t0["sv"],
                "exact_pass": t0_pass,
            },
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    print(f"V14-C0 fork {fork_idx} ({rec['fork_id']}) OK | t0_pass={t0_pass} v12_diff={v12_del_d:.2e} ({rec['elapsed_s']}s)")


def analyze_c0(res_dir: Path, out_json: Path) -> None:
    forks = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(res_dir.glob("*.json"))]
    forks.sort(key=lambda x: int(x["fork_idx"]))
    assert len(forks) == 9 and [f["fork_idx"] for f in forks] == list(range(9)), f"Expected 9 forks, got {len(forks)}"
    def _agg(k: str) -> dict[str, Any]:
        xs = [f[k] for f in forks]
        out = {
            "n_forks": len(xs),
            "n_exact_pass": sum(int(x["exact_pass"]) for x in xs),
            "n_y_conn_flips": sum(int(x["y_conn_flip"]) for x in xs),
            "n_y_lane_flips": sum(int(x["y_lane_flip"]) for x in xs),
            "max_occ_win_diff_vehh": max(float(x["occ_win_diff_vehh"]) for x in xs),
            "mean_occ_win_diff_vehh": round(float(np.mean([float(x["occ_win_diff_vehh"]) for x in xs])), 6),
        }
        if k == "common_prefix_replay_t0":
            out["all_extended_fork_fields_exact"] = sum(int(x["at_fork_extended"]["all_extended_fields_exact"]) for x in xs)
            out["max_tls_next_switch_diff_s"] = max(float(x["at_fork_extended"]["max_tls_next_switch_diff_s"]) for x in xs)
            out["max_ctrl_timer_diff_s"] = max(int(x["at_fork_extended"]["ctrl_timer_max_diff_s"]) for x in xs)
            out["max_conn_tail_diff_m"] = max(float(x["at_fork_extended"]["conn_tail_diff_m"]) for x in xs)
            out["max_lane_tail_diff_m"] = max(float(x["at_fork_extended"]["lane_tail_diff_m"]) for x in xs)
            out["max_end_cont_green_diff"] = max(int(x["end_max_cont_green_diff"]) for x in xs)
            out["max_delay_diff_vehh"] = max(float(x["common_od_delay_diff_vehh"]) for x in xs)
            out["max_pos_diff_at_fork_m"] = max(float(x["at_fork_extended"]["max_pos_diff_m"]) for x in xs)
            out["max_spd_diff_at_fork_mps"] = max(float(x["at_fork_extended"]["max_spd_diff_mps"]) for x in xs)
            out["collisions"] = sum(int(x["collisions"]) for x in xs)
            out["teleports"] = sum(int(x["teleports"]) for x in xs)
            out["safety_violations"] = sum(int(x["safety_violations"]) for x in xs)
        else:
            out["max_pos_diff_at_fork_m"] = max(float(x["max_pos_diff_m"]) for x in xs)
            out["max_spd_diff_at_fork_mps"] = max(float(x["max_spd_diff_mps"]) for x in xs)
            out["max_delay_diff_vehh"] = None
        return out
    res = {
        "stage": "v14_c0_expanded_restoration_fidelity_gate",
        "sumo_version": forks[0]["sumo_version"],
        "n_forks_tested": 9,
        "slots_tested": sorted(set(int(f["slot"]) for f in forks)),
        "scope_note": "Nine pre-specified controls covering slots 0 and 1 across nominal and +15% surge regimes; compares all recorded microscopic, TLS-timing, controller, queue-tail, detector, buffer, label, occupancy-window and 5,400-s delay outputs.",
        "max_v12_archived_delay_diff_vehh": max(float(f["v12_archived_delay_diff_vehh"]) for f in forks),
        "summary": {
            "saveState_v12_default": _agg("saveState_v12_default"),
            "saveState_rng_prec8": _agg("saveState_rng_prec8"),
            "common_prefix_replay_t0": _agg("common_prefix_replay_t0"),
        },
        "selected_method": "common_prefix_replay_t0" if _agg("common_prefix_replay_t0")["n_exact_pass"] == 9 else "HALT",
        "gate_passed": _agg("common_prefix_replay_t0")["n_exact_pass"] == 9,
        "forks": forks,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"V14-C0 merged 9/9 OK | prefix_t0={res['summary']['common_prefix_replay_t0']['n_exact_pass']}/9 ext_exact={res['summary']['common_prefix_replay_t0']['all_extended_fork_fields_exact']}/9")


# ---------------------------------------------------------------------------
# Mode 2: V14-C2 Strict Zero-Fallback XML Lane-Link Audit (12 shards = 600 runs)
# ---------------------------------------------------------------------------

def run_mode_c2_strict_lane(stage_dir: Path, city_tag: str, start_id: int, end_id: int, out_json: Path) -> None:
    sumo_bin, _ = v8.configure_sumo_runtime("", "", "")
    import traci
    cfg = c12.CITY_CFGS[city_tag]
    st = c12._prepare_static(stage_dir, city_tag)
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    cat = {int(e["inc_id"]): e for e in c12.build_c1a_catalog(city_tag)}
    crit_base = list(st["base_spec"]["crit_block_edges"])
    xml_info = build_strict_xml_lane_tracks(Path(st["net_path"]), crit_base)
    assert xml_info["fallback_links_added"] == 0
    lid_tracks = xml_info["lid_to_tracks"]

    recs = []
    t0_w = time.time()
    for inc_id in range(start_id, end_id + 1):
        ev = cat[inc_id]
        t_0, t_issue, dur_s, n_blk, lf, seed = int(ev["t_0"]), int(ev["t_issue"]), int(ev["dur_s"]), int(ev["n_blk"]), float(ev["load_factor"]), int(ev["seed"])
        t_clear = t_0 + dur_s
        sim_end_s = 2700
        hor = min(sim_end_s - 1, t_0 + c12.LABEL_HORIZON_S)
        spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, t_0, dur_s, sim_end_s)
        tmpdir = Path(tempfile.mkdtemp(prefix=f"v14ln_{city_tag[:3]}_{inc_id}_"))
        try:
            rou_p = tmpdir / "r.rou.xml"
            vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, 0.0, [ev], sim_end_s)
            v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
            c13._traci_start_safe(traci, [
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
                buf: deque[dict[str, float]] = deque(maxlen=11)
                y_loc = y_chn = y_chn5 = y_lane = y_lane5 = 0
                y_chn_blkslow = y_lane_blkslow = y_chn_blkent = y_chn_blkspan = y_lane_blkspan = 0
                first_t_chn: int | None = None
                first_t_lane: int | None = None
                cc = cl = 0; max_tail = max_ltail = max_rho = 0.0; col = tel = 0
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
                    if t_issue < t <= hor:
                        epm = c13.measure_extended_endpoints(traci, crit_es, elen, blk_e, entry_lanes, lid_tracks)
                        max_rho = max(max_rho, crit_rho)
                        max_tail = max(max_tail, epm["conn_tail_m"])
                        max_ltail = max(max_ltail, epm["lane_tail_m"])
                        if epm["local_hit"]:
                            y_loc = 1
                        if epm["conn_hit"]:
                            y_chn = 1
                            if first_t_chn is None:
                                first_t_chn = t
                            cc += 1
                            if cc >= 5:
                                y_chn5 = 1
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
                            if first_t_lane is None:
                                first_t_lane = t
                            cl += 1
                            if cl >= 5:
                                y_lane5 = 1
                            if epm["blk_has_slow"]:
                                y_lane_blkslow = 1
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
                "t_0": t_0, "dur_s": dur_s, "t_clear": t_clear,
                "y_local_25m": y_loc, "y_chain_25m": y_chn, "y_chain_sust5s": y_chn5,
                "y_strict_lane_25m": y_lane, "y_strict_lane_sust5s": y_lane5,
                "y_chain_blk_slow": y_chn_blkslow, "y_chain_blk_entry_slow": y_chn_blkent, "y_chain_blk_span": y_chn_blkspan,
                "y_strict_lane_blk_slow": y_lane_blkslow, "y_strict_lane_blk_span": y_lane_blkspan,
                "first_hit_t_chain": first_t_chn, "first_hit_t_strict_lane": first_t_lane,
                "chain_timing_vs_clear": classify_clearance_timing(first_t_chn, t_clear),
                "max_crit_rho": round(max_rho, 5), "max_chain_tail_m": round(max_tail, 2), "max_strict_lane_tail_m": round(max_ltail, 2),
                "collisions": col, "teleports": tel, "safety_violations": int(sv), "max_cont_green_zone": int(max_g),
            })
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v14_c2_strict_xml_lane_shard", "city_tag": city_tag, "start_id": start_id, "end_id": end_id,
        "xml_through_tracks": xml_info["through_tracks"], "xml_dead_end_lanes": xml_info["dead_end_lanes"],
        "fallback_links_added": 0, "elapsed_s": round(time.time() - t0_w, 2), "records": recs,
    }, indent=2), encoding="utf-8")
    print(f"V14-C2 {city_tag} {start_id}..{end_id} OK (tracks={len(xml_info['through_tracks'])} dead={len(xml_info['dead_end_lanes'])} {round(time.time()-t0_w,1)}s)")


def analyze_c2(res_dir: Path, stage_dir: Path, out_json: Path) -> None:
    seen: dict[tuple[str, int], dict] = {}
    meta_city: dict[str, dict] = {}
    raw = dup = col = tel = sv = 0
    for fp in sorted(res_dir.glob("*.json")):
        d = json.loads(fp.read_text(encoding="utf-8"))
        assert int(d["fallback_links_added"]) == 0
        meta_city[str(d["city_tag"])] = {"through_tracks": d["xml_through_tracks"], "dead_end_lanes": d["xml_dead_end_lanes"]}
        for r in d["records"]:
            raw += 1; col += int(r["collisions"]); tel += int(r["teleports"]); sv += int(r["safety_violations"])
            k = (str(r["city_tag"]), int(r["inc_id"]))
            if k in seen:
                dup += 1
            else:
                seen[k] = r
    exp = {(c, i) for c in CITIES_LANE for i in range(1, 201)}
    assert dup == 0 and set(seen) == exp and raw == 600, f"C2 error: {len(seen)}/600 dup={dup}"

    # Per-episode inc_id parity check against archived v12_c1a baseline shards!
    c1a_dir = stage_dir / "results_v12" / "v12_r1" / "c1a_cal"
    v12_ep_map: dict[tuple[str, int], int] = {}
    if c1a_dir.exists():
        for sp in sorted(c1a_dir.glob("*.json")):
            sd = json.loads(sp.read_text(encoding="utf-8"))
            for r in sd.get("records", sd.get("episodes", [])):
                if isinstance(r, dict) and str(r.get("mode_arm", r.get("mode", "baseline"))) in ("baseline", "base") and float(r.get("bypass_frac", 0.0)) == 0.0 and "inc_id" in r:
                    ct_k = str(r.get("city_tag", sd.get("city_tag", "")))
                    if ct_k in CITIES_LANE and "y_conn_25m" in r:
                        v12_ep_map[(ct_k, int(r["inc_id"]))] = int(r["y_conn_25m"])

    bnd = json.loads((stage_dir / "outputs" / "v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
    cout = {}
    for c in CITIES_LANE:
        rows = [seen[(c, i)] for i in range(1, 201)]
        v12_tot = int(bnd["cities"][c]["endpoint_diagnostics"]["y_conn_25m"]["train_pos"]) + int(bnd["cities"][c]["endpoint_diagnostics"]["y_conn_25m"]["cal_pos"])
        yc = np.array([int(r["y_chain_25m"]) for r in rows])
        yn = np.array([int(r["y_strict_lane_25m"]) for r in rows])
        yl = np.array([int(r["y_local_25m"]) for r in rows])
        ybs = np.array([int(r["y_chain_blk_slow"]) for r in rows])
        assert int(yc.sum()) == v12_tot, f"City total mismatch on {c}: {yc.sum()} != {v12_tot}"
        matched_ids = [r["inc_id"] for r in rows if (c, r["inc_id"]) in v12_ep_map]
        id_mism = [r["inc_id"] for r in rows if (c, r["inc_id"]) in v12_ep_map and v12_ep_map[(c, r["inc_id"])] != int(r["y_chain_25m"])]
        no_blk_rows = [r for r in rows if r["y_chain_25m"] == 1 and r["y_chain_blk_slow"] == 0]
        rho = np.array([float(r["max_crit_rho"]) for r in rows])
        ltail = np.array([float(r["max_strict_lane_tail_m"]) for r in rows])
        sr_l, sp_l = spearmanr(ltail, rho) if np.std(ltail) > 0 else (0.0, 1.0)
        n_loc = int(yl.sum()); n_loc_only = int(np.sum((yl == 1) & (yc == 0)))
        n_stitch_1s = int(np.sum((yc == 1) & (yn == 0)))
        n_sust_diff = int(sum(1 for r in rows if r["y_chain_sust5s"] == 1 and r["y_strict_lane_sust5s"] == 0))
        cout[c] = {
            "n_episodes": 200,
            "xml_through_tracks": meta_city[c]["through_tracks"],
            "n_xml_through_tracks": len(meta_city[c]["through_tracks"]),
            "xml_dead_end_lanes": meta_city[c]["dead_end_lanes"],
            "fallback_links_added": 0,
            "v12_city_total_parity_exact": True,
            "v12_per_episode_ids_checked": len(matched_ids),
            "v12_per_episode_id_mismatches": len(id_mism),
            "counts_of_200": {
                "y_local_25m": n_loc,
                "y_chain_25m_pooled": int(yc.sum()),
                "y_chain_sust5s_pooled": int(sum(int(r["y_chain_sust5s"]) for r in rows)),
                "y_strict_lane_25m": int(yn.sum()),
                "y_strict_lane_sust5s": int(sum(int(r["y_strict_lane_sust5s"]) for r in rows)),
                "y_chain_plus_simult_blk_slow": int(ybs.sum()),
                "y_strict_lane_plus_simult_blk_slow": int(sum(int(r["y_strict_lane_blk_slow"]) for r in rows)),
                "y_chain_plus_simult_blk_entry": int(sum(int(r["y_chain_blk_entry_slow"]) for r in rows)),
                "y_chain_plus_simult_blk_span": int(sum(int(r["y_chain_blk_span"]) for r in rows)),
                "y_strict_lane_plus_simult_blk_span": int(sum(int(r["y_strict_lane_blk_span"]) for r in rows)),
            },
            "local_only_not_chain": {"count": n_loc_only, "share_of_200": round(n_loc_only / 200.0, 4), "share_of_local_pos": round(n_loc_only / n_loc, 4) if n_loc else None},
            "pooled_1s_not_strict_lane_1s": {"count": n_stitch_1s, "inc_ids": [int(r["inc_id"]) for r in rows if r["y_chain_25m"] == 1 and r["y_strict_lane_25m"] == 0]},
            "pooled_sust5s_not_strict_lane_sust5s": n_sust_diff,
            "pooled_pos_without_simult_blk_slow_timing": {
                "total": len(no_blk_rows),
                "first_hit_during_blockage_lt_tc": sum(1 for r in no_blk_rows if r["chain_timing_vs_clear"] == "during_blockage"),
                "first_hit_at_clearance_eq_tc": sum(1 for r in no_blk_rows if r["chain_timing_vs_clear"] == "at_clearance_second"),
                "first_hit_strictly_after_gt_tc": sum(1 for r in no_blk_rows if r["chain_timing_vs_clear"] == "strictly_post_clearance"),
                "first_hit_at_or_after_ge_tc": sum(1 for r in no_blk_rows if r["chain_timing_vs_clear"] in ("at_clearance_second", "strictly_post_clearance")),
                "min_t_minus_tc_s": min((int(r["first_hit_t_chain"]) - int(r["t_clear"]) for r in no_blk_rows if r["first_hit_t_chain"] is not None), default=None),
                "max_t_minus_tc_s": max((int(r["first_hit_t_chain"]) - int(r["t_clear"]) for r in no_blk_rows if r["first_hit_t_chain"] is not None), default=None),
            },
            "spearman_strict_lane_tail_vs_crit_rho": [round(float(sr_l), 4), float(f"{sp_l:.3e}")],
        }
    out = {
        "stage": "v14_c2_strict_xml_lane_endpoint_audit",
        "fallback_links_added": 0,
        "total_runs": raw, "unique_keys": len(seen), "duplicates": dup,
        "collisions": col, "teleports": tel, "safety_violations": sv,
        "cities": cout,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V14-C2 merged 600/600 OK (fallback=0, col={col} tel={tel} sv={sv})")
    for c, ci in cout.items():
        ct = ci["counts_of_200"]
        tm = ci["pooled_pos_without_simult_blk_slow_timing"]
        print(f"  {c}: tracks={ci['n_xml_through_tracks']} dead={ci['xml_dead_end_lanes']} pool={ct['y_chain_25m_pooled']} strict_lane={ct['y_strict_lane_25m']} diff1s={ci['pooled_1s_not_strict_lane_1s']['count']} sust={ct['y_chain_sust5s_pooled']}/{ct['y_strict_lane_sust5s']} v12_ep_chk={ci['v12_per_episode_ids_checked']}(bad={ci['v12_per_episode_id_mismatches']}) noblk={tm}")


# ---------------------------------------------------------------------------
# Mode 3: V14-C1 Exact Same-Ledger J(h) & Spatial Queue Recovery (60 shards!)
# ---------------------------------------------------------------------------

def _run_5400s_with_j_and_spatial(
    sumo_bin: str, st: dict, cfg: dict, spec: dict, rou_p: Path,
    veh_meta: dict[str, tuple[float, str, str]], seed: int, evs: list[dict],
    avec: tuple[int, int, int, int], extra_cutoffs: list[float],
) -> dict[str, Any]:
    import traci
    elen, elan = st["edge_len_m"], st["edge_lanes_net"]
    params = dict(v8.FROZEN_OPERATING_LAW_PARAMS)
    n_bins = c12.SHIFT_END_S // 10  # 540 ten-second bins
    tmpdir = Path(tempfile.mkdtemp(prefix="v14c1_"))
    try:
        trip_p = tmpdir / "tripinfo.xml"; summ_p = tmpdir / "summary.xml"
        cmd = [
            sumo_bin, "-n", st["net_path"], "-r", str(rou_p),
            "--step-length", "1.0", "--time-to-teleport", "-1",
            "--collision.action", "warn", "--seed", str(seed),
            "--no-warnings", "true", "--no-step-log", "true",
            "--tripinfo-output", str(trip_p),
            "--tripinfo-output.write-unfinished", "true",
            "--summary-output", str(summ_p),
        ]
        c13._traci_start_safe(traci, cmd)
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
            main_opp = set(spec.get("main_opp_approach_edges", []))
            zone_tids = set(spec["tls_mp_edges"].keys())
            meter_list = list(spec["meter_tls"]); local_tid = spec["local_tls"]
            # Derive native upstream cross-street incoming edges from meter_tls minus arterial edges
            upcr_set: set[str] = set()
            art_excl = set(crit_es) | set(up_es) | set(opp_es) | main_opp | {blk_e} | set(cr_es)
            for mtid in meter_list:
                try:
                    for cl in traci.trafficlight.getControlledLanes(mtid):
                        ce = str(cl).rsplit("_", 1)[0]
                        if ce in valid_e and not ce.startswith(":") and ce not in art_excl:
                            upcr_set.add(ce)
                except Exception:
                    pass
            upcr_es = sorted(upcr_set)
            all_mon = set(crit_es) | set(up_es) | set(cr_es) | set(upcr_es) | {blk_e}
            all_lanes = list(spec["block_lanes"])
            orig_spds = {f"{blk_e}_{li}": float(traci.lane.getMaxSpeed(f"{blk_e}_{li}")) for li in all_lanes}
            v_ff = float(np.mean(list(orig_spds.values()))) if orig_spds else 13.89
            hold_sawh = int(cfg["hold_sawh_s"])
            buf: deque[dict[str, float]] = deque(maxlen=11)
            active_det = None; hold_until = -1; col = tel = 0

            sp_halt = {k: np.zeros(n_bins, dtype=np.float64) for k in ("blk", "crit", "up", "cr", "upcr")}
            sp_occ = {k: np.zeros(n_bins, dtype=np.float64) for k in ("blk", "crit", "up", "cr", "upcr")}
            sp_cnt = np.zeros(n_bins, dtype=np.float64)
            n_exp_curve = np.zeros(c12.SHIFT_END_S, dtype=np.float64)

            for t in range(c12.SHIFT_END_S):
                blk_n = 0
                for ev in evs:
                    if ev["t_0"] <= t < ev["t_0"] + ev["dur_s"]:
                        blk_n = max(blk_n, int(ev["n_blk"]))
                if any(t == ev["t_0"] or t == ev["t_0"] + ev["dur_s"] for ev in evs):
                    for li in all_lanes:
                        traci.lane.setMaxSpeed(f"{blk_e}_{li}", 0.001 if li < blk_n else orig_spds[f"{blk_e}_{li}"])
                ev_now = {e: float(traci.edge.getLastStepVehicleNumber(e)) for e in all_mon}
                _, _, up_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, up_es)
                _, _, crit_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, crit_es)
                _, _, blk_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, [blk_e])
                blk_spd = float(traci.edge.getLastStepMeanSpeed(blk_e))
                blk_halt = float(traci.edge.getLastStepHaltingNumber(blk_e))
                bi = t // 10
                sp_cnt[bi] += 1.0
                sp_halt["blk"][bi] += blk_halt; sp_occ["blk"][bi] += blk_rho
                sp_halt["crit"][bi] += sum(float(traci.edge.getLastStepHaltingNumber(e)) for e in crit_es); sp_occ["crit"][bi] += crit_rho
                sp_halt["up"][bi] += sum(float(traci.edge.getLastStepHaltingNumber(e)) for e in up_es); sp_occ["up"][bi] += up_rho
                if cr_es:
                    _, _, cr_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, cr_es)
                    sp_halt["cr"][bi] += sum(float(traci.edge.getLastStepHaltingNumber(e)) for e in cr_es); sp_occ["cr"][bi] += cr_rho
                if upcr_es:
                    _, _, uc_rho, _, _ = v8.compute_physical_block_density_v8(ev_now, elen, elan, upcr_es)
                    sp_halt["upcr"][bi] += sum(float(traci.edge.getLastStepHaltingNumber(e)) for e in upcr_es); sp_occ["upcr"][bi] += uc_rho

                for si, ev in enumerate(evs):
                    if t == ev["t_act"] and bool(avec[si]):
                        active_det = r3.CausalClearanceDetector(t_0=ev["t_0"], t_act=ev["t_act"], v_ff=v_ff, min_active_s=30, confirm_s=15, max_cap_s=660)
                buf.append({"up_rho": up_rho, "crit_rho": crit_rho, "blk_spd": blk_spd, "blk_rho": blk_rho, "blk_halt": blk_halt})
                obs = buf[0]; active_inc = False
                if active_det is not None:
                    if active_det.update(t, obs["blk_spd"], obs["blk_rho"], obs["blk_halt"]):
                        hold_until = max(hold_until, t + hold_sawh); active_det = None
                    else:
                        active_inc = True
                in_hold = (not active_inc) and (t < hold_until)
                c12._apply_sawh_step(traci, spec, cfg, ctrls, zone_tids, meter_list, local_tid, obs, active_inc, in_hold, params, enable_meter=True)
                n_exp_curve[t] = float(traci.simulation.getMinExpectedNumber())
                traci.simulationStep()
                col += int(traci.simulation.getCollidingVehiclesNumber())
                tel += int(traci.simulation.getStartingTeleportNumber())
            max_g = max((ctrls[tid].max_link_cont_green for tid in zone_tids), default=0)
            sv = sum(c.safety_violations for c in ctrls.values())
        finally:
            traci.close()
        assert max_g <= cfg["max_g_s"]
        for k in sp_halt:
            m = sp_cnt > 0; sp_halt[k][m] /= sp_cnt[m]; sp_occ[k][m] /= sp_cnt[m]
        metrics = r2.verify_and_reconcile_sumo_outputs(trip_p, summ_p, veh_meta, st["rff"], float(c12.SHIFT_END_S), tel)
        delay_od = float(metrics["common_od_delay_vehh"])
        dep, arr, rff, sgi = _extract_vehicle_arrays(trip_p, veh_meta, st["rff"])
        all_cuts = sorted(set(GRID_60) | set(float(x) for x in extra_cutoffs) | {float(c12.SHIFT_END_S)})
        ja = compute_cumulative_j_arrays(dep, arr, rff, sgi, all_cuts)
        c_idx = {h: i for i, h in enumerate(all_cuts)}
        j_end = float(ja["j_pos"][c_idx[float(c12.SHIFT_END_S)]])
        j_cls_err = float(np.max(np.abs(np.sum(ja["j_pos_cls"], axis=0) - ja["j_pos"])))
        j_end_round4_err = abs(round(j_end, 4) - delay_od)
        assert abs(j_end - delay_od) <= 5.01e-5, f"J(5400) mismatch vs rounded delay_od: {j_end} vs {delay_od}"
        assert j_end_round4_err <= 1e-4, f"J(5400) round4 mismatch: {round(j_end, 4)} vs {delay_od}"
        assert j_cls_err <= 1e-8, f"Class sum mismatch: {j_cls_err}"
        run_10, wait_10 = _parse_summary_10s(summ_p, n_bins)
        # Also keep per-vehicle 5,400-s positive excess for exact departure-cohort split!
        has_a = np.isfinite(arr)
        t_out_f = np.where(has_a & (arr <= c12.SHIFT_END_S), arr, float(c12.SHIFT_END_S))
        occ_f = np.maximum(0.0, t_out_f - dep)
        ref_f = np.minimum(np.maximum(0.0, rff), np.maximum(0.0, float(c12.SHIFT_END_S) - dep))
        exc_f_vehh = np.maximum(0.0, occ_f - ref_f) / 3600.0
        assert abs(float(np.sum(exc_f_vehh)) - j_end) <= 1e-10, "Per-vehicle exc_f sum != J(5400)"
        return {
            "delay_od": delay_od, "j_end_exact": j_end, "xml_ok": bool(metrics["summary_xml_verified"]),
            "j_end_err": abs(float(np.sum(exc_f_vehh)) - j_end), "j_end_round4_err": j_end_round4_err,
            "j_cls_err": j_cls_err,
            "c_idx": c_idx, "ja": ja, "dep": dep, "exc_f_vehh": exc_f_vehh,
            "n_exp_curve": n_exp_curve, "run_10": run_10, "wait_10": wait_10,
            "sp_halt": sp_halt, "sp_occ": sp_occ, "upcr_edges": upcr_es,
            "col": int(col), "tel": int(tel), "sv": int(sv),
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def run_mode_c1_same_ledger(stage_dir: Path, stratum: str, traj_id: int, out_json: Path) -> None:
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
    max_v12_err = max_pre_err = max_tel_res = max_cls_err = 0.0
    pairs_out: dict[str, list[dict[str, Any]]] = {"Mondrian_Aug_IPW20": [], "Mondrian_Cap_IPW20": []}
    g_n = len(GRID_60)
    upcr_edges_seen: list[str] = []

    for sh_info in shifts:
        sh_idx = int(sh_info["shift_idx"]); evs = sh_info["events"]
        seed = int(sh_info["seed"]); lf = float(sh_info["load_factor"])
        spec = c12.scale_spec(st["base_spec"], cfg["main_vph"], lf, evs[0]["t_0"], evs[0]["dur_s"], c12.SHIFT_END_S)
        g0 = (sh_idx - 1) * 4
        ec = sorted([e for e in arm_map["Mondrian_Aug_Censored"]["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
        ac = tuple(int(bool(e["acted"])) for e in ec)
        jc_v12 = float(next(r for r in arm_map["Mondrian_Aug_Censored"]["shifts"] if int(r["shift_idx"]) == sh_idx)["common_od_delay_vehh"])

        extra_cuts = []
        for ev in evs:
            extra_cuts.append(float(ev["t_issue"]))
            extra_cuts.append(float(min(c12.SHIFT_END_S - 1, int(ev["t_0"]) + c12.LABEL_HORIZON_S)))
            extra_cuts.append(float(min(c12.SHIFT_END_S, int(ev["t_0"]) + c12.LABEL_HORIZON_S)))

        vecs_needed: set[tuple[int, int, int, int]] = set()
        meta: dict[str, dict[str, Any]] = {}
        for ipw_arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            ei = sorted([e for e in arm_map[ipw_arm]["events"] if g0 <= int(e["global_idx"]) < g0 + 4], key=lambda x: int(x["slot"]))
            ai = tuple(int(bool(e["acted"])) for e in ei)
            ji_v12 = float(next(r for r in arm_map[ipw_arm]["shifts"] if int(r["shift_idx"]) == sh_idx)["common_od_delay_vehh"])
            ps = [k for k in range(4) if bool(ei[k]["probed"]) and ai[k] == 0 and ac[k] == 1]
            es = [k for k in range(4) if ai[k] != ac[k] and k not in ps]
            ah = tuple(0 if k in ps else ac[k] for k in range(4))
            ahp = tuple(ai[k] if k in es else ac[k] for k in range(4))
            sp_vecs = {k: tuple(0 if j == k else ac[j] for j in range(4)) for k in ps}
            meta[ipw_arm] = {"ai": ai, "ps": ps, "es": es, "ah": ah, "ahp": ahp, "sp_vecs": sp_vecs, "ji_v12": ji_v12}
            if ai != ac:
                vecs_needed.update([ac, ai, ah, ahp])
                vecs_needed.update(sp_vecs.values())

        cache: dict[tuple[int, int, int, int], dict[str, Any]] = {}
        if vecs_needed:
            tmpdir = Path(tempfile.mkdtemp(prefix=f"v14r_{stratum}_t{traj_id}_s{sh_idx}_"))
            try:
                rou_p = tmpdir / "r.rou.xml"
                vehs = c12._gen_multi_demand(spec, st["byp"], st["trs"], seed, bf, evs, c12.SHIFT_END_S)
                v8.write_routes_xml_v8(rou_p, spec, st["byp"], st["trs"], vehs)
                veh_meta = {vid: (dep, brid, sg) for dep, vid, _, brid, sg in vehs}
                for vec in sorted(vecs_needed):
                    rr = _run_5400s_with_j_and_spatial(sumo_bin, st, cfg, spec, rou_p, veh_meta, seed, evs, vec, extra_cuts)
                    cache[vec] = rr
                    upcr_edges_seen = rr["upcr_edges"]
                    tot_runs += 1; tot_col += rr["col"]; tot_tel += rr["tel"]; tot_sv += rr["sv"]
                    all_xml = all_xml and rr["xml_ok"]
                    max_cls_err = max(max_cls_err, rr["j_cls_err"], rr["j_end_err"])
            finally:
                shutil.rmtree(tmpdir, ignore_errors=True)

        for ipw_arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            m = meta[ipw_arm]; ai = m["ai"]
            if ai == ac:
                id_diff = abs(m["ji_v12"] - jc_v12)
                assert id_diff <= 1e-9, f"Identical action archived diff != 0: {id_diff}"
                pairs_out[ipw_arm].append({
                    "stratum": stratum, "traj_id": traj_id, "shift_idx": sh_idx, "identical": True,
                    "P_slots": [], "E_slots": [],
                    "total_diff": 0.0, "total_signed_diff": 0.0, "total_clamp_diff": 0.0,
                    "shapley_probe": 0.0, "shapley_adapt": 0.0, "interaction_pe": 0.0,
                    "fwd_probe_block": 0.0, "fwd_adapt_given_probe": 0.0,
                    "sp_jpos_pre": 0.0, "sp_jpos_in": 0.0, "sp_jpos_post": 0.0, "sp_jpos_full": 0.0,
                    "sp_jsig_in": 0.0, "sp_jsig_post": 0.0, "sp_jclamp_in": 0.0, "sp_jclamp_post": 0.0,
                    "sp_nexp_in_legacy": 0.0, "sp_cohort_pre": 0.0, "sp_cohort_in": 0.0, "sp_cohort_post": 0.0,
                    "multi_jpos_total": 0.0, "multi_jpos_in_any_win": 0.0, "multi_jpos_after_all_win": 0.0,
                    "sp_jpos_in_5400hor": 0.0, "sp_jpos_post_5400hor": 0.0,
                    "sp_cls_in": {k: 0.0 for k in SG_KEYS}, "sp_cls_post": {k: 0.0 for k in SG_KEYS},
                    "grid60_total": [0.0] * g_n, "grid60_probe_blk": [0.0] * g_n,
                    "grid60_sp_sum": [0.0] * g_n, "grid60_multi": [0.0] * g_n, "grid60_adapt_fwd": [0.0] * g_n,
                    "grid60_signed": [0.0] * g_n, "grid60_cls_total": {k: [0.0] * g_n for k in SG_KEYS},
                    "sp_rel_details": [],
                    "diff10_run": None, "diff10_wait": None, "diff10_halt": None, "diff10_occ": None,
                })
                continue

            rc, ri, rh, rhp = cache[ac], cache[ai], cache[m["ah"]], cache[m["ahp"]]
            perr = max(abs(round(rc["delay_od"], 5) - jc_v12), abs(round(ri["delay_od"], 5) - m["ji_v12"]))
            max_v12_err = max(max_v12_err, perr)
            assert perr <= 1e-4, f"v12 parity err {perr}"
            g_idx = [rc["c_idx"][h] for h in GRID_60]
            H_f = float(c12.SHIFT_END_S); hi_H = rc["c_idx"][H_f]

            jc, ji, jh, jhp = rc["j_end_exact"], ri["j_end_exact"], rh["j_end_exact"], rhp["j_end_exact"]
            tot_d = ji - jc
            sh_p = 0.5 * ((jh - jc) + (ji - jhp))
            sh_e = 0.5 * ((jhp - jc) + (ji - jh))
            inter_pe = (ji - jh) - (jhp - jc)
            fwd_p = jh - jc; fwd_e = ji - jh

            sp_pre = sp_in = sp_post = sp_full = 0.0
            sp_in_sig = sp_post_sig = sp_in_nexp = 0.0
            sp_in_54 = sp_post_54 = 0.0
            coh_pre = coh_in = coh_post = 0.0
            sp_cls_in = {k: 0.0 for k in SG_KEYS}; sp_cls_post = {k: 0.0 for k in SG_KEYS}
            grid_sp_sum = np.zeros(g_n, dtype=np.float64)
            sp_rel_list = []

            for k in m["ps"]:
                rk = cache[m["sp_vecs"][k]]
                t1 = float(evs[k]["t_issue"])
                t2 = float(min(c12.SHIFT_END_S - 1, int(evs[k]["t_0"]) + c12.LABEL_HORIZON_S))
                t2_54 = float(min(c12.SHIFT_END_S, int(evs[k]["t_0"]) + c12.LABEL_HORIZON_S))
                i1, i2, i2_54 = rc["c_idx"][t1], rc["c_idx"][t2], rc["c_idx"][t2_54]
                iv = compute_independent_interval_diff(
                    rk["ja"]["j_pos"][i1], rk["ja"]["j_pos"][i2], rk["ja"]["j_pos"][hi_H],
                    rc["ja"]["j_pos"][i1], rc["ja"]["j_pos"][i2], rc["ja"]["j_pos"][hi_H],
                )
                assert abs(iv["d_pre"]) <= 1e-10, f"Pre-issue J(t_1) != 0: {iv['d_pre']}"
                assert iv["residual"] <= 1e-9, f"Telescope residual: {iv['residual']}"
                max_pre_err = max(max_pre_err, abs(iv["d_pre"]))
                max_tel_res = max(max_tel_res, iv["residual"])
                sp_pre += iv["d_pre"]; sp_in += iv["d_in"]; sp_post += iv["d_post"]; sp_full += iv["d_total"]

                iv54 = compute_independent_interval_diff(
                    rk["ja"]["j_pos"][i1], rk["ja"]["j_pos"][i2_54], rk["ja"]["j_pos"][hi_H],
                    rc["ja"]["j_pos"][i1], rc["ja"]["j_pos"][i2_54], rc["ja"]["j_pos"][hi_H],
                )
                sp_in_54 += iv54["d_in"]; sp_post_54 += iv54["d_post"]

                ivs = compute_independent_interval_diff(
                    rk["ja"]["j_signed"][i1], rk["ja"]["j_signed"][i2], rk["ja"]["j_signed"][hi_H],
                    rc["ja"]["j_signed"][i1], rc["ja"]["j_signed"][i2], rc["ja"]["j_signed"][hi_H],
                )
                sp_in_sig += ivs["d_in"]; sp_post_sig += ivs["d_post"]
                din_nexp = float(np.sum(rk["n_exp_curve"][int(t1) : int(t2) + 1] - rc["n_exp_curve"][int(t1) : int(t2) + 1]) / 3600.0)
                sp_in_nexp += din_nexp

                for ci, sg in enumerate(SG_KEYS):
                    ic = compute_independent_interval_diff(
                        rk["ja"]["j_pos_cls"][ci, i1], rk["ja"]["j_pos_cls"][ci, i2], rk["ja"]["j_pos_cls"][ci, hi_H],
                        rc["ja"]["j_pos_cls"][ci, i1], rc["ja"]["j_pos_cls"][ci, i2], rc["ja"]["j_pos_cls"][ci, hi_H],
                    )
                    sp_cls_in[sg] += ic["d_in"]; sp_cls_post[sg] += ic["d_post"]
                assert abs(sum(sp_cls_in.values()) - sp_in) <= 1e-8
                assert abs(sum(sp_cls_post.values()) - sp_post) <= 1e-8

                # Exact vehicle departure-cohort split of full 5,400-s positive excess diff!
                dex = rk["exc_f_vehh"] - rc["exc_f_vehh"]
                dep_v = rc["dep"]
                c_pre = float(np.sum(dex[dep_v < t1]))
                c_in = float(np.sum(dex[(dep_v >= t1) & (dep_v <= t2)]))
                c_pst = float(np.sum(dex[dep_v > t2]))
                assert abs((c_pre + c_in + c_pst) - iv["d_total"]) <= 1e-8
                coh_pre += c_pre; coh_in += c_in; coh_post += c_pst

                grid_sp_sum += (rk["ja"]["j_pos"][g_idx] - rc["ja"]["j_pos"][g_idx])
                # Compact per-probe relative halted/occupancy curve (tau = -120..+3600 s at 60-s step = 63 pts)
                if ipw_arm == "Mondrian_Aug_IPW20":
                    taus = list(range(-120, 3601, 60))
                    def _rel(arr_k: np.ndarray, arr_c: np.ndarray) -> list[float | None]:
                        out_v = []
                        for tau in taus:
                            ts = int(t1) + tau
                            if 0 <= ts < c12.SHIFT_END_S:
                                bi = ts // 10
                                out_v.append(round(float(arr_k[bi] - arr_c[bi]), 4))
                            else:
                                out_v.append(None)
                        return out_v
                    sp_rel_list.append({
                        "slot": k, "t_issue": int(t1), "t_hor": int(t2),
                        "jpos_in": round(iv["d_in"], 6), "jpos_post": round(iv["d_post"], 6), "jpos_full": round(iv["d_total"], 6),
                        "jsig_in": round(ivs["d_in"], 6), "jsig_post": round(ivs["d_post"], 6),
                        "nexp_in_legacy": round(din_nexp, 6),
                        "coh_pre": round(c_pre, 6), "coh_in": round(c_in, 6), "coh_post": round(c_pst, 6),
                        "rel_crit_halt": _rel(rk["sp_halt"]["crit"], rc["sp_halt"]["crit"]),
                        "rel_up_halt": _rel(rk["sp_halt"]["up"], rc["sp_halt"]["up"]),
                        "rel_cr_halt": _rel(rk["sp_halt"]["cr"], rc["sp_halt"]["cr"]),
                        "rel_upcr_halt": _rel(rk["sp_halt"]["upcr"], rc["sp_halt"]["upcr"]),
                        "rel_run": _rel(rk["run_10"], rc["run_10"]),
                        "rel_wait": _rel(rk["wait_10"], rc["wait_10"]),
                    })

            # Exact time-resolved multi-probe interaction M(h) = [J(h; a^H)-J(h; a^C)] - sum_{p in P}[J(h; a^{(p)})-J(h; a^C)]!
            g_tot = ri["ja"]["j_pos"][g_idx] - rc["ja"]["j_pos"][g_idx]
            g_pblk = rh["ja"]["j_pos"][g_idx] - rc["ja"]["j_pos"][g_idx]
            g_multi = g_pblk - grid_sp_sum
            g_afwd = g_tot - g_pblk
            g_sig = ri["ja"]["j_signed"][g_idx] - rc["ja"]["j_signed"][g_idx]
            g_cls_tot = {sg: [round(float(x), 6) for x in (ri["ja"]["j_pos_cls"][ci, g_idx] - rc["ja"]["j_pos_cls"][ci, g_idx])] for ci, sg in enumerate(SG_KEYS)}

            multi_tot = fwd_p - sp_full
            if len(m["ps"]) >= 2:
                t_max_hor = float(max(min(c12.SHIFT_END_S - 1, int(evs[k]["t_0"]) + c12.LABEL_HORIZON_S) for k in m["ps"]))
                imh = rc["c_idx"][t_max_hor]
                m_at_maxh = float((rh["ja"]["j_pos"][imh] - rc["ja"]["j_pos"][imh]) - sum(cache[m["sp_vecs"][k]]["ja"]["j_pos"][imh] - rc["ja"]["j_pos"][imh] for k in m["ps"]))
                multi_in_any = m_at_maxh
                multi_after_all = multi_tot - m_at_maxh
            else:
                multi_in_any = 0.0; multi_after_all = 0.0
            max_tel_res = max(max_tel_res, abs((sp_in + sp_post + multi_in_any + multi_after_all + fwd_e) - tot_d))
            assert abs((sp_in + sp_post + multi_in_any + multi_after_all + fwd_e) - tot_d) <= 1e-8

            keep_10s = (ipw_arm == "Mondrian_Aug_IPW20")
            pairs_out[ipw_arm].append({
                "stratum": stratum, "traj_id": traj_id, "shift_idx": sh_idx, "identical": False,
                "P_slots": m["ps"], "E_slots": m["es"],
                "total_diff": round(tot_d, 8),
                "total_signed_diff": round(float(ri["ja"]["j_signed"][hi_H] - rc["ja"]["j_signed"][hi_H]), 8),
                "total_clamp_diff": round(float(tot_d - (ri["ja"]["j_signed"][hi_H] - rc["ja"]["j_signed"][hi_H])), 8),
                "shapley_probe": round(sh_p, 8), "shapley_adapt": round(sh_e, 8), "interaction_pe": round(inter_pe, 8),
                "fwd_probe_block": round(fwd_p, 8), "fwd_adapt_given_probe": round(fwd_e, 8),
                "sp_jpos_pre": round(sp_pre, 10), "sp_jpos_in": round(sp_in, 8), "sp_jpos_post": round(sp_post, 8), "sp_jpos_full": round(sp_full, 8),
                "sp_jsig_in": round(sp_in_sig, 8), "sp_jsig_post": round(sp_post_sig, 8),
                "sp_jclamp_in": round(sp_in - sp_in_sig, 8), "sp_jclamp_post": round(sp_post - sp_post_sig, 8),
                "sp_nexp_in_legacy": round(sp_in_nexp, 8),
                "sp_cohort_pre": round(coh_pre, 8), "sp_cohort_in": round(coh_in, 8), "sp_cohort_post": round(coh_post, 8),
                "multi_jpos_total": round(multi_tot, 8), "multi_jpos_in_any_win": round(multi_in_any, 8), "multi_jpos_after_all_win": round(multi_after_all, 8),
                "sp_jpos_in_5400hor": round(sp_in_54, 8), "sp_jpos_post_5400hor": round(sp_post_54, 8),
                "sp_cls_in": {k: round(v, 8) for k, v in sp_cls_in.items()},
                "sp_cls_post": {k: round(v, 8) for k, v in sp_cls_post.items()},
                "grid60_total": [round(float(x), 6) for x in g_tot],
                "grid60_probe_blk": [round(float(x), 6) for x in g_pblk],
                "grid60_sp_sum": [round(float(x), 6) for x in grid_sp_sum],
                "grid60_multi": [round(float(x), 6) for x in g_multi],
                "grid60_adapt_fwd": [round(float(x), 6) for x in g_afwd],
                "grid60_signed": [round(float(x), 6) for x in g_sig],
                "grid60_cls_total": g_cls_tot,
                "sp_rel_details": sp_rel_list,
                "diff10_run": [round(float(x), 3) for x in (ri["run_10"] - rc["run_10"])] if keep_10s else None,
                "diff10_wait": [round(float(x), 3) for x in (ri["wait_10"] - rc["wait_10"])] if keep_10s else None,
                "diff10_halt": {k: [round(float(x), 3) for x in (ri["sp_halt"][k] - rc["sp_halt"][k])] for k in ("blk", "crit", "up", "cr", "upcr")} if keep_10s else None,
                "diff10_occ": {k: [round(float(x), 4) for x in (ri["sp_occ"][k] - rc["sp_occ"][k])] for k in ("blk", "crit", "up", "cr", "upcr")} if keep_10s else None,
            })

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps({
        "stage": "v14_c1_same_ledger_shard", "stratum": stratum, "traj_id": traj_id,
        "elapsed_s": round(time.time() - t0_w, 2),
        "n_distinct_5400s_runs": tot_runs, "all_summary_xml_verified": all_xml,
        "upcr_edges": upcr_edges_seen,
        "max_v12_delay_parity_err": round(max_v12_err, 8),
        "max_pre_issue_j_diff": max_pre_err,
        "max_telescoping_residual": max_tel_res,
        "max_class_sum_err": max_cls_err,
        "collisions": tot_col, "teleports": tot_tel, "safety_violations": tot_sv,
        "pairs": pairs_out,
    }), encoding="utf-8")
    print(f"V14-C1 {stratum} t{traj_id:02d} OK (runs={tot_runs} col={tot_col} pre={max_pre_err:.1e} res={max_tel_res:.1e} {round(time.time()-t0_w,1)}s)")


def analyze_c1(res_dir: Path, out_json: Path) -> None:
    seen: dict[tuple[str, str, int, int], dict] = {}
    dup = tot_runs = col = tel = sv = 0
    all_xml = True
    max_v12 = max_pre = max_res = max_cls = 0.0
    upcr_by_st: dict[str, list[str]] = {}
    files = sorted(res_dir.glob("*.json"))
    for fp in files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        tot_runs += int(d["n_distinct_5400s_runs"])
        col += int(d["collisions"]); tel += int(d["teleports"]); sv += int(d["safety_violations"])
        all_xml = all_xml and bool(d["all_summary_xml_verified"])
        max_v12 = max(max_v12, float(d["max_v12_delay_parity_err"]))
        max_pre = max(max_pre, float(d["max_pre_issue_j_diff"]))
        max_res = max(max_res, float(d["max_telescoping_residual"]))
        max_cls = max(max_cls, float(d["max_class_sum_err"]))
        if d.get("upcr_edges"):
            upcr_by_st[str(d["stratum"])] = list(d["upcr_edges"])
        for ipw_arm, rows in d["pairs"].items():
            for r in rows:
                k = (ipw_arm, str(r["stratum"]), int(r["traj_id"]), int(r["shift_idx"]))
                if k in seen:
                    dup += 1
                else:
                    seen[k] = r
    exp = {(a, s, t, sh) for a in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20") for s in ELIGIBLE_STRATA for t in range(1, 21) for sh in range(1, 5)}
    assert dup == 0 and set(seen) == exp, f"C1 keys mismatch: {len(seen)}/{len(exp)} dup={dup}"
    assert max_pre <= 1e-10 and max_res <= 1e-8 and max_cls <= 1e-8 and all_xml, f"Hard gate failed: pre={max_pre} res={max_res} cls={max_cls}"

    scalar_keys = [
        "total_diff", "total_signed_diff", "total_clamp_diff",
        "shapley_probe", "shapley_adapt", "interaction_pe",
        "fwd_probe_block", "fwd_adapt_given_probe",
        "sp_jpos_pre", "sp_jpos_in", "sp_jpos_post", "sp_jpos_full",
        "sp_jsig_in", "sp_jsig_post", "sp_jclamp_in", "sp_jclamp_post",
        "sp_nexp_in_legacy", "sp_cohort_pre", "sp_cohort_in", "sp_cohort_post",
        "multi_jpos_total", "multi_jpos_in_any_win", "multi_jpos_after_all_win",
        "sp_jpos_in_5400hor", "sp_jpos_post_5400hor",
    ]
    g_n = len(GRID_60)
    crit19 = float(student_t.ppf(0.975, df=19))
    sout = {}
    for st in ELIGIBLE_STRATA:
        pout = {}
        for ipw_arm in ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"):
            sh_rows = [seen[(ipw_arm, st, t, sh)] for t in range(1, 21) for sh in range(1, 5)]
            comps = {}
            for ck in scalar_keys:
                tvec = np.array([np.mean([seen[(ipw_arm, st, t, sh)][ck] for sh in range(1, 5)]) for t in range(1, 21)], dtype=np.float64)
                comps[ck] = _one_sample_stats(tvec)
            cls_in_st = {}
            cls_post_st = {}
            for sg in SG_KEYS:
                vi = np.array([np.mean([seen[(ipw_arm, st, t, sh)]["sp_cls_in"][sg] for sh in range(1, 5)]) for t in range(1, 21)], dtype=np.float64)
                vp = np.array([np.mean([seen[(ipw_arm, st, t, sh)]["sp_cls_post"][sg] for sh in range(1, 5)]) for t in range(1, 21)], dtype=np.float64)
                cls_in_st[sg] = _one_sample_stats(vi)
                cls_post_st[sg] = _one_sample_stats(vp)

            entry: dict[str, Any] = {
                "n_shifts": 80, "n_trajectories": 20,
                "n_shifts_identical": sum(int(r["identical"]) for r in sh_rows),
                "n_P_slots": sum(len(r["P_slots"]) for r in sh_rows),
                "n_E_slots": sum(len(r["E_slots"]) for r in sh_rows),
                "upcr_edges": upcr_by_st.get(st, []),
                "components_vehh_per_shift": comps,
                "single_probe_by_class_in": cls_in_st,
                "single_probe_by_class_post": cls_post_st,
            }
            if ipw_arm == "Mondrian_Aug_IPW20":
                # 60-s grid n=20 mean + t_19 CI
                grids = {}
                for gk in ("grid60_total", "grid60_probe_blk", "grid60_sp_sum", "grid60_multi", "grid60_adapt_fwd", "grid60_signed"):
                    mat = np.array([np.mean([seen[(ipw_arm, st, t, sh)][gk] for sh in range(1, 5)], axis=0) for t in range(1, 21)], dtype=np.float64)
                    gm = np.mean(mat, axis=0); gse = np.std(mat, axis=0, ddof=1) / math.sqrt(20.0)
                    grids[gk] = {
                        "mean": [round(float(x), 4) for x in gm],
                        "ci_lo": [round(float(x), 4) for x in (gm - crit19 * gse)],
                        "ci_hi": [round(float(x), 4) for x in (gm + crit19 * gse)],
                    }
                grids_cls = {}
                for sg in SG_KEYS:
                    mat = np.array([np.mean([seen[(ipw_arm, st, t, sh)]["grid60_cls_total"][sg] for sh in range(1, 5)], axis=0) for t in range(1, 21)], dtype=np.float64)
                    grids_cls[sg] = [round(float(x), 4) for x in np.mean(mat, axis=0)]
                entry["grid_60s_cutoffs"] = [int(h) for h in GRID_60]
                entry["grid_60s_curves"] = grids
                entry["grid_60s_cls_total_mean"] = grids_cls

                # 10-s shift-clock spatial & running/waiting mean diff (n=20 trajectories, averaged to 30-s bins for compact JSON = 180 pts!)
                def _agg_30s(getter) -> list[float]:
                    t_arr = []
                    for t in range(1, 21):
                        s_vecs = []
                        for sh in range(1, 5):
                            v = getter(seen[(ipw_arm, st, t, sh)])
                            s_vecs.append(np.zeros(540) if v is None else np.asarray(v, dtype=np.float64))
                        t_arr.append(np.mean(s_vecs, axis=0))
                    m540 = np.mean(t_arr, axis=0)
                    return [round(float(x), 4) for x in np.mean(m540.reshape(180, 3), axis=1)]
                entry["shift_30s_t_mid_s"] = [i * 30 + 15 for i in range(180)]
                entry["shift_30s_diff_mean"] = {
                    "running": _agg_30s(lambda r: r["diff10_run"]),
                    "waiting_unentered": _agg_30s(lambda r: r["diff10_wait"]),
                    "halt_blk": _agg_30s(lambda r: None if r["diff10_halt"] is None else r["diff10_halt"]["blk"]),
                    "halt_crit": _agg_30s(lambda r: None if r["diff10_halt"] is None else r["diff10_halt"]["crit"]),
                    "halt_up": _agg_30s(lambda r: None if r["diff10_halt"] is None else r["diff10_halt"]["up"]),
                    "halt_cr": _agg_30s(lambda r: None if r["diff10_halt"] is None else r["diff10_halt"]["cr"]),
                    "halt_upcr": _agg_30s(lambda r: None if r["diff10_halt"] is None else r["diff10_halt"]["upcr"]),
                    "occ_crit": _agg_30s(lambda r: None if r["diff10_occ"] is None else r["diff10_occ"]["crit"]),
                    "occ_up": _agg_30s(lambda r: None if r["diff10_occ"] is None else r["diff10_occ"]["up"]),
                    "occ_upcr": _agg_30s(lambda r: None if r["diff10_occ"] is None else r["diff10_occ"]["upcr"]),
                }
                # Probe-aligned spatial curve (tau = -120..+3600 s at 60-s step)
                sp_all = [sp for r in sh_rows for sp in r["sp_rel_details"]]
                taus = list(range(-120, 3601, 60))
                rel_out: dict[str, Any] = {"n_probes": len(sp_all), "tau_s": taus, "n_valid_at_tau": []}
                if sp_all:
                    rel_out["per_probe_jpos_in_mean"] = round(float(np.mean([x["jpos_in"] for x in sp_all])), 4)
                    rel_out["per_probe_jpos_post_mean"] = round(float(np.mean([x["jpos_post"] for x in sp_all])), 4)
                    rel_out["per_probe_jpos_full_mean"] = round(float(np.mean([x["jpos_full"] for x in sp_all])), 4)
                    rel_out["per_probe_nexp_in_legacy_mean"] = round(float(np.mean([x["nexp_in_legacy"] for x in sp_all])), 4)
                    for rk in ("rel_crit_halt", "rel_up_halt", "rel_cr_halt", "rel_upcr_halt", "rel_run", "rel_wait"):
                        ms = []
                        for ti in range(len(taus)):
                            vs = [x[rk][ti] for x in sp_all if x[rk][ti] is not None]
                            if rk == "rel_crit_halt":
                                rel_out["n_valid_at_tau"].append(len(vs))
                            ms.append(round(float(np.mean(vs)), 4) if vs else None)
                        rel_out[rk] = ms
                entry["probe_aligned_60s"] = rel_out
            pout[f"{ipw_arm}__minus__Aug_Censored"] = entry
        sout[st] = pout

    out = {
        "stage": "v14_c1_same_ledger_time_and_spatial_decomp",
        "ledger": "cumulative_positive_part_per_vehicle_common_od_excess_delay_J_of_h",
        "horizon_s": c12.SHIFT_END_S,
        "n_shards": len(files),
        "unique_pair_shifts": len(seen),
        "duplicates": dup,
        "total_distinct_5400s_runs": tot_runs,
        "all_summary_xml_verified": all_xml,
        "max_v12_delay_parity_err": round(max_v12, 8),
        "max_pre_issue_j_diff": max_pre,
        "max_telescoping_residual": max_res,
        "max_class_sum_err": max_cls,
        "safety": {"collisions": col, "teleports": tel, "safety_violations": sv},
        "hard_gate_passed": True,
        "strata": sout,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"V14-C1 merged {len(seen)}/480 OK | runs={tot_runs} col={col} pre={max_pre:.1e} res={max_res:.1e} cls={max_cls:.1e}")
    for st in ELIGIBLE_STRATA:
        cm = sout[st]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]
        print(
            f"  {st}: tot={cm['total_diff']['mean']:+.2f} (sig={cm['total_signed_diff']['mean']:+.2f}, clp={cm['total_clamp_diff']['mean']:+.2f}) | "
            f"Shap({cm['shapley_probe']['mean']:+.2f}, {cm['shapley_adapt']['mean']:+.2f}) | "
            f"sp_J(in={cm['sp_jpos_in']['mean']:+.2f}, post={cm['sp_jpos_post']['mean']:+.2f} [vs nexp_in={cm['sp_nexp_in_legacy']['mean']:+.2f}]) | "
            f"multi(tot={cm['multi_jpos_total']['mean']:+.2f}, in_any={cm['multi_jpos_in_any_win']['mean']:+.2f}, after_all={cm['multi_jpos_after_all_win']['mean']:+.2f}) | "
            f"fwd_adapt={cm['fwd_adapt_given_probe']['mean']:+.2f}"
        )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=[
        "c0_fork", "c2_strict_lane", "c1_same_ledger",
        "analyze_c0", "analyze_c2", "analyze_c1",
    ])
    ap.add_argument("--stage-dir", type=Path, default=STAGE_DEFAULT)
    ap.add_argument("--fork-idx", type=int, default=0)
    ap.add_argument("--city-tag", type=str, default="")
    ap.add_argument("--start-id", type=int, default=1)
    ap.add_argument("--end-id", type=int, default=50)
    ap.add_argument("--stratum", type=str, default="")
    ap.add_argument("--traj-id", type=int, default=1)
    ap.add_argument("--res-dir", type=Path, default=None)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()

    if args.mode == "c0_fork":
        run_mode_c0_fork(args.stage_dir, args.fork_idx, args.out_json)
    elif args.mode == "c2_strict_lane":
        run_mode_c2_strict_lane(args.stage_dir, args.city_tag, args.start_id, args.end_id, args.out_json)
    elif args.mode == "c1_same_ledger":
        run_mode_c1_same_ledger(args.stage_dir, args.stratum, args.traj_id, args.out_json)
    elif args.mode == "analyze_c0":
        analyze_c0(args.res_dir, args.out_json)
    elif args.mode == "analyze_c2":
        analyze_c2(args.res_dir, args.stage_dir, args.out_json)
    elif args.mode == "analyze_c1":
        analyze_c1(args.res_dir, args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
