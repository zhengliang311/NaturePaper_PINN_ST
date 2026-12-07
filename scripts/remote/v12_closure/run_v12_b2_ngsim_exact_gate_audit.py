#!/usr/bin/env python3
"""v12.0 Stage V12-B2: Exact Unrounded NGSIM Peachtree Inclusion-Gate & Rounding Margin Audit (F08).

Checks ALL 542 overlapping-time ambiguous vehicle-length entities directly on the raw 0.1-s
NGSIM Peachtree trajectories without rounding `q_pre_max` or `q_post_max` to 2 decimals:
  1. Detects every single frame/vehicle where varying `v_length` across `[v_min, v_max]` can
     cross the upstream-intersection inclusion gate `[L_off - 10.0, L_off + 60.0]`
     (`run_v10_ngsim_ambiguity_audit.py:134,148`)!
  2. Partitions every candidate cycle in the union universe into:
       - `provably_gate_invariant`: NO ambiguous vehicle crosses `[L_off - 10, L_off + 60]`
         during `[i_red, i_nr)`, AND admitted under BOTH `v_min` and `v_max`.
       - `admission_boundary_only`: gate-invariant, admitted under `v_max` but not `v_min`.
       - `gate_crossing_unknown`: at least one ambiguous vehicle crosses the lower OR upper
         rear-bumper gate between `v_min` and `v_max` (breaks full-operator monotonicity;
         counted conservatively as unknown `[0, 1]` unless solved explicitly!).
  3. Reports exact unrounded `float64` `q_pre_min/max`, `q_post_min/max`, `g_lb = post_min - pre_max`,
     `g_ub = post_max - pre_min`, outward-rounded bounds (accounting for `float64` safety epsilon
     `1e-9 m`), exact minimum safety margins (m) to `5.0 m` and `10.0 m` thresholds, and SEPARATE
     `union (n=148)` max-growth upper bound (never blindly copied from `common 147`!).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np

_HERE = Path(__file__).resolve().parent
for _cand in (
    _HERE,
    _HERE.parent / "v10_closure",
    _HERE.parent / "v8_audit",
):
    if _cand.exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))


def detect_gate_crossing_frames(
    rec_tracks: dict[tuple[str, int], list[tuple]],
    vlen_env: dict[tuple[str, int], tuple[float, float, float, str]],
    sec_geom: dict[tuple[int, int], dict[str, Any]],
    up_int_to_secs: dict[tuple[int, int], list[tuple[int, int]]],
) -> dict[str, Any]:
    """Identify every `(sess, sec, d, lane, fr)` where any ambiguous `v_length` crosses
    the lower (`L-10`) or upper (`L+60`) upstream-intersection rear-bumper inclusion gate."""
    lower_cross_frames: dict[tuple[str, int, int, int], set[int]] = defaultdict(set)
    upper_cross_frames: dict[tuple[str, int, int, int], set[int]] = defaultdict(set)
    n_amb_vehicles_seen = 0
    n_lower_events = 0
    n_upper_events = 0
    upper_slow_events = 0
    lower_slow_events = 0
    upper_examples: list[dict[str, Any]] = []

    for (sess, vid), rec_tr in rec_tracks.items():
        _, vmin, vmax, status = vlen_env[(sess, vid)]
        if status != "ambiguous_time_overlap" or abs(vmax - vmin) <= 1e-12:
            continue
        n_amb_vehicles_seen += 1
        for fr, x_m, y_m, v_mps, eff_lane, iid, sid, d, lsrc in rec_tr:
            if eff_lane <= 0:
                continue
            if (sid, d) in sec_geom:
                # Section inclusion depends ONLY on d_front in [-5, L+40], independent of v_length!
                continue
            if iid > 0 and (iid, d) in up_int_to_secs:
                for sec_k, d_k in up_int_to_secs[(iid, d)]:
                    g = sec_geom[(sec_k, d_k)]
                    L_off = float(g["L_official_m"])
                    df = (float(g["y_downstream_stopline_m"]) - float(y_m)) * float(g["travel_sign"])
                    dr_min = df + float(vmin)
                    dr_max = df + float(vmax)
                    lo_gate = L_off - 10.0
                    hi_gate = L_off + 60.0
                    # Crosses lower gate (excluded at vmin, included at vmax)
                    if dr_min < lo_gate <= dr_max:
                        n_lower_events += 1
                        if v_mps <= 1.5:
                            lower_slow_events += 1
                            lower_cross_frames[(sess, sec_k, d_k, eff_lane)].add(int(fr))
                    # Crosses upper gate (included at vmin, EXCLUDED at vmax -> breaks monotonicity!)
                    if dr_min <= hi_gate < dr_max:
                        n_upper_events += 1
                        if v_mps <= 1.5:
                            upper_slow_events += 1
                            upper_cross_frames[(sess, sec_k, d_k, eff_lane)].add(int(fr))
                            if len(upper_examples) < 10:
                                upper_examples.append({
                                    "sess": sess, "vid": int(vid), "fr": int(fr),
                                    "sec": int(sec_k), "d": int(d_k), "lane": int(eff_lane),
                                    "d_front": round(df, 4), "vmin": round(vmin, 4), "vmax": round(vmax, 4),
                                    "dr_min": round(dr_min, 4), "dr_max": round(dr_max, 4),
                                    "hi_gate": round(hi_gate, 4), "v_mps": round(float(v_mps), 4),
                                })

    return {
        "n_amb_vehicles_seen": n_amb_vehicles_seen,
        "n_lower_gate_cross_rows_all_speed": n_lower_events,
        "n_lower_gate_cross_rows_slow": lower_slow_events,
        "n_upper_gate_cross_rows_all_speed": n_upper_events,
        "n_upper_gate_cross_rows_slow": upper_slow_events,
        "lower_cross_frames": lower_cross_frames,
        "upper_cross_frames": upper_cross_frames,
        "upper_examples": upper_examples,
    }


def _eval_unrounded_lane_tails(
    rec_tracks: dict[tuple[str, int], list[tuple]],
    vlen_env: dict[tuple[str, int], tuple[float, float, float, str]],
    sec_geom: dict[tuple[int, int], dict[str, Any]],
    up_int_to_secs: dict[tuple[int, int], list[tuple[int, int]]],
    pt_sigs: dict[tuple[str, int, str], list[tuple[int, int, int]]],
    mode: str,
) -> dict[str, dict[str, Any]]:
    """Pure float64 unrounded replica of run_v10_ngsim_ambiguity_audit cycle tails."""
    mode_idx = {"tiebreak": 0, "min": 1, "max": 2}[mode]
    lane_frames: dict[tuple[str, int, int, int], dict[int, list[tuple]]] = defaultdict(lambda: defaultdict(list))
    for (sess, vid), rec_tr in rec_tracks.items():
        vlen = float(vlen_env[(sess, vid)][mode_idx])
        for fr, x_m, y_m, v_mps, eff_lane, iid, sid, d, lsrc in rec_tr:
            if eff_lane <= 0:
                continue
            if (sid, d) in sec_geom:
                g = sec_geom[(sid, d)]
                df = (float(g["y_downstream_stopline_m"]) - float(y_m)) * float(g["travel_sign"])
                dr = df + vlen
                if -5.0 <= df <= float(g["L_official_m"]) + 40.0:
                    lane_frames[(sess, sid, d, eff_lane)][int(fr)].append((df, dr, float(v_mps)))
            elif iid > 0 and (iid, d) in up_int_to_secs:
                for sec_k, d_k in up_int_to_secs[(iid, d)]:
                    g = sec_geom[(sec_k, d_k)]
                    df = (float(g["y_downstream_stopline_m"]) - float(y_m)) * float(g["travel_sign"])
                    dr = df + vlen
                    if float(g["L_official_m"]) - 10.0 <= dr <= float(g["L_official_m"]) + 60.0:
                        lane_frames[(sess, sec_k, d_k, eff_lane)][int(fr)].append((df, dr, float(v_mps)))

    out_cycles: dict[str, dict[str, Any]] = {}
    for (sess, sec, d, lane), fmap in sorted(lane_frames.items()):
        if len(fmap) < 1000:
            continue
        g = sec_geom[(sec, d)]
        f_min, f_max = min(fmap.keys()), max(fmap.keys())
        n_f = f_max - f_min + 1
        if n_f < 1000 or n_f > 25000:
            continue
        q_tail = np.zeros(n_f, dtype=np.float64)
        for fr, vlist in fmap.items():
            idx = fr - f_min
            slow = sorted((df, dr) for df, dr, vm in vlist if vm <= 1.5 and df >= -3.0)
            if not slow or slow[0][0] > 45.0:
                continue
            tail_dr = slow[0][1]
            prev_dr = slow[0][1]
            for df, dr in slow[1:]:
                if (df - prev_dr) <= 15.0:
                    if dr > tail_dr:
                        tail_dr = dr
                    if dr > prev_dr:
                        prev_dr = dr
                else:
                    break
            q_tail[idx] = tail_dr

        down_int = int(g["downstream_int_id"])
        dl = str(g["dir_label"])
        sig_list = pt_sigs.get((sess, down_int, dl), [])
        for pi in range(1, len(sig_list)):
            _, _, prev_br = sig_list[pi - 1]
            cur_bg, _, cur_br = sig_list[pi]
            if prev_br < f_min or cur_bg <= prev_br or cur_br > f_max or (cur_br - cur_bg) <= 20:
                continue
            i_red = int(prev_br) - f_min
            i_g = int(cur_bg) - f_min
            i_nr = int(cur_br) - f_min
            if (i_nr - i_g) < 20:
                continue
            q_at_g = float(np.max(q_tail[max(i_red, i_g - 5) : i_g + 1]))
            q_pre = float(np.max(q_tail[i_red : i_g + 1]))
            q_post = float(np.max(q_tail[i_g:i_nr]))
            key = f"{sess}|sec{sec}|{dl}|ln{lane}|g{cur_bg}"
            out_cycles[key] = {
                "key": key,
                "sess": sess, "sec": int(sec), "d": int(d), "lane": int(lane),
                "f_red": int(prev_br), "f_g": int(cur_bg), "f_nr": int(cur_br),
                "admitted": bool(q_at_g >= 10.0),
                "q_at_g_f64": q_at_g,
                "q_pre_max_f64": q_pre,
                "q_post_max_f64": q_post,
                "growth_f64": q_post - q_pre,
            }
    return out_cycles


def run_audit(ngsim_csv: Path, pt_sig_dir: Path, vlen_csv: Path, out_json: Path) -> dict[str, Any]:
    import run_v8_r1b_ngsim_session_lane0_and_loop as r1b
    import run_v10_ngsim_ambiguity_audit as n10
    from collections import Counter
    import csv

    t0 = time.time()
    loc = "peachtree"
    vlen_index = r1b.load_session_vehicle_lengths(vlen_csv)
    pt_sigs = r1b.load_peachtree_signal_logs(pt_sig_dir)
    veh_tracks: dict[tuple[str, int], list[tuple]] = defaultdict(list)
    veh_gt_bounds: dict[tuple[str, int], list[int]] = {}
    with ngsim_csv.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            try:
                vid = int(float(r["vehicle_id"]))
                fr = int(float(r["frame_id"]))
                gt = int(float(r["global_time"]))
                xm = float(r["local_x"]) * r1b.FT_TO_M
                ym = float(r["local_y"]) * r1b.FT_TO_M
                vm = float(r["v_vel"]) * r1b.FT_TO_M
                ln = int(float(r["lane_id"]))
                iid = int(float(r["int_id"]))
                sid = int(float(r["section_id"]))
                d = int(float(r["direction"]))
                mov = int(float(r["movement"]))
            except (ValueError, KeyError):
                continue
            if mov != 1:
                continue
            sess = r1b.session_label(loc, gt, fr)
            key = (sess, vid)
            veh_tracks[key].append((fr, xm, ym, vm, ln, iid, sid, d))
            if key not in veh_gt_bounds:
                veh_gt_bounds[key] = [gt, gt]
            else:
                veh_gt_bounds[key][0] = min(veh_gt_bounds[key][0], gt)
                veh_gt_bounds[key][1] = max(veh_gt_bounds[key][1], gt)

    vlen_env: dict[tuple[str, int], tuple[float, float, float, str]] = {}
    dir_dy: dict[int, list[float]] = defaultdict(list)
    sec_entry_y: dict[tuple[int, int], list[float]] = defaultdict(list)
    sec_exit_y: dict[tuple[int, int], list[float]] = defaultdict(list)
    sec_up_int: dict[tuple[int, int], Counter] = defaultdict(Counter)
    sec_dn_int: dict[tuple[int, int], Counter] = defaultdict(Counter)
    sec_all_y: dict[tuple[int, int], list[float]] = defaultdict(list)
    lane_x_samples: dict[tuple[int, int, int], list[float]] = defaultdict(list)
    for (sess, vid), tr in veh_tracks.items():
        tr.sort(key=lambda x: x[0])
        mng, mxg = veh_gt_bounds[(sess, vid)]
        vlen_env[(sess, vid)] = n10.match_session_vlength_envelope(loc, vid, float(mng), float(mxg), len(tr), vlen_index)
        for k in range(len(tr) - 1):
            fr0, _, y0, _, _, i0, s0, d0 = tr[k]
            fr1, _, y1, _, _, i1, s1, d1 = tr[k + 1]
            if fr1 - fr0 == 1 and d0 == d1:
                if abs(y1 - y0) > 0.2:
                    dir_dy[d0].append(y1 - y0)
                if i0 > 0 and s1 > 0:
                    sec_entry_y[(s1, d1)].append(0.5 * (y0 + y1))
                    sec_up_int[(s1, d1)][i0] += 1
                elif s0 > 0 and i1 > 0:
                    sec_exit_y[(s0, d0)].append(0.5 * (y0 + y1))
                    sec_dn_int[(s0, d0)][i1] += 1
        for _, x0, y0, _, ln0, _, s0, d0 in tr:
            if s0 > 0:
                sec_all_y[(s0, d0)].append(y0)
                if ln0 > 0:
                    lane_x_samples[(s0, d0, ln0)].append(x0)

    dir_sign = {d: (1 if float(np.median(dys)) > 0 else -1) for d, dys in dir_dy.items() if len(dys) >= 50}
    lane_x_medians = {k: float(np.median(xs)) for k, xs in lane_x_samples.items() if len(xs) >= 30}
    sec_geom: dict[tuple[int, int], dict[str, Any]] = {}
    for (sec, d), ys in sorted(sec_all_y.items()):
        if d not in dir_sign or len(ys) < 2000:
            continue
        en = sec_entry_y.get((sec, d), [])
        ex = sec_exit_y.get((sec, d), [])
        if len(en) < 15 or len(ex) < 15:
            continue
        sgn = dir_sign[d]
        y_up = float(np.median(en))
        y_st = float(np.median(ex))
        L_off = (y_st - y_up) * sgn
        if L_off < 35.0:
            continue
        sec_geom[(sec, d)] = {
            "section_id": sec, "direction": d,
            "dir_label": "NB" if sgn > 0 else "SB",
            "travel_sign": sgn,
            "upstream_int_id": sec_up_int[(sec, d)].most_common(1)[0][0],
            "downstream_int_id": sec_dn_int[(sec, d)].most_common(1)[0][0],
            "y_upstream_int_boundary_m": round(y_up, 2),
            "y_downstream_stopline_m": round(y_st, 2),
            "L_official_m": round(L_off, 2),
        }
    up_int_to_secs: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    for (sec, d), g in sec_geom.items():
        up_int_to_secs[(int(g["upstream_int_id"]), d)].append((sec, d))
    rec_tracks = {k: r1b.reconstruct_lane0_continuity(tr, lane_x_medians, up_int_to_secs) for k, tr in veh_tracks.items()}

    gate_info = detect_gate_crossing_frames(rec_tracks, vlen_env, sec_geom, up_int_to_secs)
    c_min = _eval_unrounded_lane_tails(rec_tracks, vlen_env, sec_geom, up_int_to_secs, pt_sigs, "min")
    c_tie = _eval_unrounded_lane_tails(rec_tracks, vlen_env, sec_geom, up_int_to_secs, pt_sigs, "tiebreak")
    c_max = _eval_unrounded_lane_tails(rec_tracks, vlen_env, sec_geom, up_int_to_secs, pt_sigs, "max")

    adm_min = {k for k, v in c_min.items() if v["admitted"]}
    adm_tie = {k for k, v in c_tie.items() if v["admitted"]}
    adm_max = {k for k, v in c_max.items() if v["admitted"]}
    common_keys = sorted(adm_min & adm_max)
    union_keys = sorted(adm_min | adm_tie | adm_max)
    all_sig_keys = sorted(set(c_min) | set(c_max))

    eps = 1e-9  # float64 outward safety margin
    gate_inv_common = []
    gate_cross_common = []
    gate_cross_all_sig = []
    margins_5 = []
    margins_10 = []
    n_ge5_lb = n_ge5_ub = n_ge10_lb = n_ge10_ub = 0
    max_g_ub_common = 0.0
    max_g_ub_union = 0.0
    mono_violations = []

    for k in all_sig_keys:
        cm = c_min.get(k) or c_max[k]
        lk = (cm["sess"], cm["sec"], cm["d"], cm["lane"])
        fr_lo, fr_hi = cm["f_red"], cm["f_nr"]
        u_hit = any(fr_lo <= fr < fr_hi for fr in gate_info["upper_cross_frames"].get(lk, ()))
        l_hit = any(fr_lo <= fr < fr_hi for fr in gate_info["lower_cross_frames"].get(lk, ()))
        if u_hit or l_hit:
            gate_cross_all_sig.append({"key": k, "upper_hit": u_hit, "lower_hit": l_hit, "admitted_min": k in adm_min, "admitted_max": k in adm_max})

    for k in common_keys:
        m0, m1 = c_min[k], c_max[k]
        lk = (m0["sess"], m0["sec"], m0["d"], m0["lane"])
        u_hit = any(m0["f_red"] <= fr < m0["f_nr"] for fr in gate_info["upper_cross_frames"].get(lk, ()))
        if u_hit:
            gate_cross_common.append(k)
            n_ge5_ub += 1
            n_ge10_ub += 1
            continue
        gate_inv_common.append(k)
        if m0["q_post_max_f64"] > m1["q_post_max_f64"] + eps or m0["q_pre_max_f64"] > m1["q_pre_max_f64"] + eps:
            mono_violations.append({"key": k, "pre0": m0["q_pre_max_f64"], "pre1": m1["q_pre_max_f64"], "post0": m0["q_post_max_f64"], "post1": m1["q_post_max_f64"]})
        g_lb = (m0["q_post_max_f64"] - m1["q_pre_max_f64"]) - eps
        g_ub = (m1["q_post_max_f64"] - m0["q_pre_max_f64"]) + eps
        max_g_ub_common = max(max_g_ub_common, g_ub)
        margins_5.extend([abs(g_lb - 5.0), abs(g_ub - 5.0)])
        margins_10.extend([abs(g_lb - 10.0), abs(g_ub - 10.0)])
        if g_lb >= 5.0:
            n_ge5_lb += 1
        if g_ub >= 5.0:
            n_ge5_ub += 1
        if g_lb >= 10.0:
            n_ge10_lb += 1
        if g_ub >= 10.0:
            n_ge10_ub += 1

    extra_union = sorted(set(union_keys) - set(common_keys))
    extra_details = []
    max_g_ub_union = max_g_ub_common
    union_max_provable = (len(gate_cross_common) == 0)
    n_ge5_ub_union = n_ge5_ub
    n_ge10_ub_union = n_ge10_ub
    for k in extra_union:
        m0 = c_min.get(k)
        m1 = c_max.get(k)
        ref = m1 or m0
        lk = (ref["sess"], ref["sec"], ref["d"], ref["lane"])
        u_hit = any(ref["f_red"] <= fr < ref["f_nr"] for fr in gate_info["upper_cross_frames"].get(lk, ()))
        if u_hit or (m0 is None) or (m1 is None):
            union_max_provable = False
            n_ge5_ub_union += 1
            n_ge10_ub_union += 1
            extra_details.append({"key": k, "upper_hit": u_hit, "has_both_tails": (m0 is not None and m1 is not None)})
        else:
            g_lb = (m0["q_post_max_f64"] - m1["q_pre_max_f64"]) - eps
            g_ub = (m1["q_post_max_f64"] - m0["q_pre_max_f64"]) + eps
            max_g_ub_union = max(max_g_ub_union, g_ub)
            if g_ub >= 5.0:
                n_ge5_ub_union += 1
            if g_ub >= 10.0:
                n_ge10_ub_union += 1
            extra_details.append({
                "key": k, "upper_hit": False,
                "q_at_g_min_f64": round(m0["q_at_g_f64"], 6),
                "q_at_g_max_f64": round(m1["q_at_g_f64"], 6),
                "growth_lb_f64": round(g_lb, 6),
                "growth_ub_f64": round(g_ub, 6),
            })

    # Note: lower-gate crossings (entering [L-10, L+60] as v increases) are MONOTONE NON-DECREASING!
    # Only UPPER-gate crossings (exiting [L-10, L+60] as v increases) can decrease q_tail!
    res = {
        "stage": "v12_b2_ngsim_exact_unrounded_gate_audit",
        "elapsed_s": round(time.time() - t0, 2),
        "outward_float64_eps_m": eps,
        "gate_crossing_summary": {
            "n_amb_vehicles_seen": gate_info["n_amb_vehicles_seen"],
            "n_lower_gate_cross_rows_all_speed": gate_info["n_lower_gate_cross_rows_all_speed"],
            "n_lower_gate_cross_rows_slow": gate_info["n_lower_gate_cross_rows_slow"],
            "n_upper_gate_cross_rows_all_speed": gate_info["n_upper_gate_cross_rows_all_speed"],
            "n_upper_gate_cross_rows_slow": gate_info["n_upper_gate_cross_rows_slow"],
            "n_cycles_any_gate_cross_all_signal_windows": len(gate_cross_all_sig),
            "n_common_cycles_upper_gate_cross": len(gate_cross_common),
            "upper_gate_examples": gate_info["upper_examples"],
            "monotonicity_violations_among_gate_invariant": len(mono_violations),
            "note": "Lower-gate crossing (dr_min < L-10 <= dr_max) adds a vehicle as length increases (monotone non-decreasing). Only upper-gate crossing (dr_min <= L+60 < dr_max) drops a vehicle and breaks monotonicity.",
        },
        "three_global_scenarios_unrounded": {
            m: {
                "n_admitted": sum(1 for v in cm.values() if v["admitted"]),
                "ge_5m": sum(1 for v in cm.values() if v["admitted"] and v["growth_f64"] >= 5.0),
                "ge_10m": sum(1 for v in cm.values() if v["admitted"] and v["growth_f64"] >= 10.0),
                "max_growth_f64_m": round(max((v["growth_f64"] for v in cm.values() if v["admitted"]), default=0.0), 6),
            }
            for m, cm in (("min", c_min), ("tiebreak", c_tie), ("max", c_max))
        },
        "common_universe": {
            "n_total": len(common_keys),
            "n_provably_upper_gate_invariant": len(gate_inv_common),
            "n_upper_gate_crossing_unknown": len(gate_cross_common),
            "ge_5m_outward_bound": [n_ge5_lb, n_ge5_ub],
            "ge_10m_outward_bound": [n_ge10_lb, n_ge10_ub],
            "min_margin_to_5m_m": round(float(min(margins_5)), 6) if margins_5 else None,
            "min_margin_to_10m_m": round(float(min(margins_10)), 6) if margins_10 else None,
            "max_growth_ub_outward_m": round(math.ceil(max_g_ub_common * 10000.0) / 10000.0, 4) if len(gate_cross_common) == 0 else None,
        },
        "union_universe": {
            "n_total": len(union_keys),
            "n_admission_boundary_cycles": len(extra_union),
            "admission_boundary_details": extra_details,
            "ge_5m_outward_bound": [n_ge5_lb, n_ge5_ub_union],
            "ge_10m_outward_bound": [n_ge10_lb, n_ge10_ub_union],
            "ge_5m_naive_add_boundary_bound": [n_ge5_lb, n_ge5_ub + len(extra_union)],
            "ge_10m_naive_add_boundary_bound": [n_ge10_lb, n_ge10_ub + len(extra_union)],
            "max_growth_ub_outward_m": round(math.ceil(max_g_ub_union * 10000.0) / 10000.0, 4) if union_max_provable else None,
            "union_max_provable": union_max_provable,
        },
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("elapsed_s", "gate_crossing_summary", "common_universe", "union_universe")}, indent=2))
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ngsim-csv", type=Path, default=Path("artifacts/local_data/ngsim_v6/ngsim_peachtree.csv"))
    ap.add_argument("--pt-sig-dir", type=Path, default=Path("artifacts/local_data/ngsim_v7_official/peachtree_signal_timing/signal-timing"))
    ap.add_argument("--vlen-csv", type=Path, default=Path("artifacts/local_data/ngsim_v7_official/ngsim_vehicle_lengths_session.csv"))
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    run_audit(args.ngsim_csv, args.pt_sig_dir, args.vlen_csv, args.out_json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
