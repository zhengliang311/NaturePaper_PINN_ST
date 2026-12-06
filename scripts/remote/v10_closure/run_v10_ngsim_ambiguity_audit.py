#!/usr/bin/env python3
"""v10.0 Stage V10-1A: NGSIM Ambiguity-Propagation, Exact Three-Endpoint Crossing,
Distinct-Vehicle Int5 NB Audit & Empty-Denominator NA Virtual Loop Summary.

Addresses EVERY NGSIM audit finding from Astra v9 review (`App. A §4-5`, `I9-01..I9-02`):
  1. Propagates the exact `[min, max]` candidate `v_length` envelope for ALL `ambiguous_time_overlap`
     entities (the 542 Peachtree tracks sharing overlapping `global_time` windows with differing
     candidate lengths) across ALL Peachtree (`148`) and Lankershim (`246`) lane-cycles!
     Reports `vlen_min`, `vlen_v8_tiebreak`, and `vlen_max` runs side-by-side plus exact counts of
     cycles touched by at least one ambiguous-length vehicle.
  2. Propagates unresolved `ambiguous_lane0` intersection observations: counts cycles in which ANY
     unresolved stopped `Lane_ID=0` vehicle appears in the upstream intersection during `[red, next_red]`
     and separates confirmed crossings vs flagged-ambiguous cycles (never forcing unresolved rows negative!).
  3. Explicitly reports ALL THREE crossing endpoints side-by-side:
       (a) `n_pre_red_ever_crossed_L_official` (e.g., Lankershim 20/246 vs Peachtree 0/148)
       (b) `n_post_resumption_ever_crossed_L_official` (e.g., Lankershim 16/246 vs Peachtree 0/148)
       (c) `n_strict_post_resumption_first_crossed_L_official` (0/246 & 0/148)
  4. Diagnoses Peachtree `1245-0100_Int5_NB` (and all other sessions/intersections) separating:
       - `n_red_crossing_lane_frames` (100 lane-frames in v8)
       - `n_red_crossing_distinct_vehicles` (exact unique `(session, vid)` count!)
       - median/IQR distance to `BG_Thru`, to `BR_Thru`, and to nearest boundary (`min(|t-BG|, |t-BR|)`).
  5. Replaces `max(1, fn+tp)` silent zero-division in `finalize_confusion_agg` with explicit `None` (`NA`)
     whenever a rate denominator equals zero (e.g., Peachtree matched 300-s `0/0 -> null/NA`), and
     reports exact raw `fn / (fn + tp)` ratios (confirming Lankershim 10-s `1/274 = 0.00365` and
     30-s `1/112 = 0.00893`).
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np

_HERE = Path(__file__).resolve().parent
for _cand in (_HERE, _HERE.parent / "v8_audit", Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/scripts")):
    if (_cand / "run_v8_r1b_ngsim_session_lane0_and_loop.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))
import run_v8_r1b_ngsim_session_lane0_and_loop as r1b  # noqa: E402


def safe_rate_or_none(num: int, den: int, digits: int = 4) -> float | None:
    """Explicit None (NA) when denominator is zero — NEVER silently emit 0.0 for 0/0!"""
    if den <= 0:
        return None
    return round(float(num) / float(den), digits)


def finalize_confusion_agg_strict_na(agg: dict[str, dict[str, dict[str, int]]]) -> dict[str, dict[str, dict[str, Any]]]:
    res: dict[str, dict[str, dict[str, Any]]] = {}
    for mode_k, by_w in agg.items():
        res[mode_k] = {}
        for lbl, c in by_w.items():
            tp, fp, fn, tn = int(c["tp"]), int(c["fp"]), int(c["fn"]), int(c["tn"])
            n_s = tp + fp + fn + tn
            res[mode_k][lbl] = {
                "n_windows": n_s,
                "tp": tp, "fp": fp, "fn": fn, "tn": tn,
                "pos_denominator_tp_plus_fn": tp + fn,
                "neg_denominator_fp_plus_tn": fp + tn,
                "pred_pos_denominator_tp_plus_fp": tp + fp,
                "overall_misclassification_rate": safe_rate_or_none(fp + fn, n_s, 6),
                "false_positive_rate": safe_rate_or_none(fp, fp + tn, 6),
                "false_negative_rate": safe_rate_or_none(fn, fn + tp, 6),
                "precision": safe_rate_or_none(tp, tp + fp, 6),
                "recall": safe_rate_or_none(tp, tp + fn, 6),
            }
    return res


def match_session_vlength_envelope(
    loc: str,
    vid: int,
    track_min_gt: float,
    track_max_gt: float,
    track_n_frames: int,
    vlen_index: dict[tuple[str, int], list[dict[str, float]]],
    default_vlen_m: float = 4.6,
) -> tuple[float, float, float, str]:
    """Return `(vlen_tiebreak, vlen_min, vlen_max, status)` for exact ambiguity propagation."""
    tb, status = r1b.match_session_vlength(
        loc, vid, track_min_gt, track_max_gt, track_n_frames, vlen_index, default_vlen_m
    )
    if status != "ambiguous_time_overlap":
        return tb, tb, tb, status
    cands = vlen_index.get((loc, vid), [])
    overlapping = [
        c["vlen_m"] for c in cands
        if track_max_gt >= c["min_gt"] - 5_000.0 and track_min_gt <= c["max_gt"] + 5_000.0
    ]
    if not overlapping:
        return tb, tb, tb, status
    return tb, float(min(overlapping)), float(max(overlapping)), status


def run_cycle_eval_for_vlen_mode(
    loc: str,
    vlen_mode: str,
    veh_tracks: dict[tuple[str, int], list[tuple[int, float, float, float, int, int, int, int]]],
    vlen_env: dict[tuple[str, int], tuple[float, float, float, str]],
    rec_tracks: dict[tuple[str, int], list[tuple[int, float, float, float, int, int, int, int, str]]],
    sec_geom: dict[tuple[int, int], dict[str, Any]],
    up_int_to_secs: dict[tuple[int, int], list[tuple[int, int]]],
    peachtree_sigs: dict[tuple[str, int, str], list[tuple[int, int, int]]] | None,
    compute_loop_and_sig: bool = False,
    return_cycles: bool = False,
) -> dict[str, Any]:
    mode_idx = {"tiebreak": 0, "min": 1, "max": 2}[vlen_mode]

    # Per-lane frames: (d_front, d_rear, v_mps, in_up_int, lsrc, is_amb_vlen, vid)
    lane_frames: dict[tuple[str, int, int, int], dict[int, list[tuple[float, float, float, bool, str, bool, int]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    # Track unresolved ambiguous_lane0 slow vehicles near upstream intersection by (sess, sec, d) -> set of frames
    amb_lane0_up_frames: dict[tuple[str, int, int], set[int]] = defaultdict(set)

    for (sess, vid), rec_tr in rec_tracks.items():
        env = vlen_env[(sess, vid)]
        vlen = env[mode_idx]
        is_amb_vl = (env[3] == "ambiguous_time_overlap")
        for fr, x_m, y_m, v_mps, eff_lane, iid, sid, d, lsrc in rec_tr:
            if eff_lane <= 0:
                if lsrc == "ambiguous_lane0" and v_mps <= 1.5 and iid > 0 and (iid, d) in up_int_to_secs:
                    for (sec_k, d_k) in up_int_to_secs[(iid, d)]:
                        g = sec_geom[(sec_k, d_k)]
                        d_front = (g["y_downstream_stopline_m"] - y_m) * g["travel_sign"]
                        d_rear = d_front + vlen
                        if g["L_official_m"] - 10.0 <= d_rear <= g["L_official_m"] + 60.0:
                            amb_lane0_up_frames[(sess, sec_k, d_k)].add(fr)
                continue
            if (sid, d) in sec_geom:
                g = sec_geom[(sid, d)]
                d_front = (g["y_downstream_stopline_m"] - y_m) * g["travel_sign"]
                d_rear = d_front + vlen
                if -5.0 <= d_front <= g["L_official_m"] + 40.0:
                    lane_frames[(sess, sid, d, eff_lane)][fr].append((d_front, d_rear, v_mps, False, lsrc, is_amb_vl, vid))
            elif iid > 0 and (iid, d) in up_int_to_secs:
                for (sec_k, d_k) in up_int_to_secs[(iid, d)]:
                    g = sec_geom[(sec_k, d_k)]
                    d_front = (g["y_downstream_stopline_m"] - y_m) * g["travel_sign"]
                    d_rear = d_front + vlen
                    if g["L_official_m"] - 10.0 <= d_rear <= g["L_official_m"] + 60.0:
                        lane_frames[(sess, sec_k, d_k, eff_lane)][fr].append((d_front, d_rear, v_mps, True, lsrc, is_amb_vl, vid))

    cycles: list[dict[str, Any]] = []
    loop_agg: dict[str, dict[str, dict[str, int]]] = defaultdict(lambda: defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0, "tn": 0}))
    sig_audit: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "moving_frames_in_green": 0,
            "moving_frames_total": 0,
            "red_frames_count": 0,
            "red_distinct_vids": set(),
            "all_moving_distinct_vids": set(),
            "dist_nearest_s": [],
            "dist_bg_s": [],
            "dist_br_s": [],
            "veh_first_red_dist_nearest_s": {},
        }
    )

    for (sess, sec, d, lane), fmap in sorted(lane_frames.items()):
        if len(fmap) < 1000:
            continue
        g = sec_geom[(sec, d)]
        L_off = g["L_official_m"]
        f_min, f_max = min(fmap.keys()), max(fmap.keys())
        n_f = f_max - f_min + 1
        if n_f < 1000 or n_f > 25000:
            continue

        q_tail = np.zeros(n_f, dtype=np.float32)
        q_cnt = np.zeros(n_f, dtype=np.int16)
        q_has_amb_vl = np.zeros(n_f, dtype=bool)
        in_up_int_arr = np.zeros(n_f, dtype=bool)
        stop_stopped = np.zeros(n_f, dtype=bool)
        stop_moving = np.zeros(n_f, dtype=bool)
        stop_crossing = np.zeros(n_f, dtype=bool)
        stop_crossing_vids: dict[int, list[int]] = defaultdict(list)
        loop_body_occ = np.zeros(n_f, dtype=bool)
        loop_legacy_slow = np.zeros(n_f, dtype=bool)
        x_lo, x_hi = 0.5 * L_off - 3.0, 0.5 * L_off + 3.0

        for fr, vlist in fmap.items():
            idx = fr - f_min
            vlist.sort(key=lambda x: x[0])
            for df, dr, vm, _, _, _, vid in vlist:
                if -2.0 <= df <= 18.0:
                    if vm <= 1.5:
                        stop_stopped[idx] = True
                    elif vm >= 3.0:
                        stop_moving[idx] = True
                if -2.0 <= df <= 4.0 and vm >= 3.0:
                    stop_crossing[idx] = True
                    if compute_loop_and_sig:
                        stop_crossing_vids[idx].append(vid)
                if compute_loop_and_sig:
                    if df <= x_hi and dr >= x_lo:
                        loop_body_occ[idx] = True
                    if abs(df - 0.5 * L_off) <= 3.0 and vm <= 2.5:
                        loop_legacy_slow[idx] = True

            slow = [(df, dr, in_up, lsrc, amb_vl) for df, dr, vm, in_up, lsrc, amb_vl, _ in vlist if vm <= 1.5 and df >= -3.0]
            if not slow:
                continue
            lead_df, lead_dr, lead_up, _, lead_amb = slow[0]
            if lead_df > 45.0:
                continue
            tail_dr = lead_dr
            cnt = 1
            crossed_up = bool(lead_up or tail_dr >= L_off)
            any_amb = bool(lead_amb)
            prev_dr = lead_dr
            for df, dr, in_up, _, amb_vl in slow[1:]:
                if (df - prev_dr) <= 15.0:
                    if dr > tail_dr:
                        tail_dr = dr
                    prev_dr = max(prev_dr, dr)
                    cnt += 1
                    any_amb = any_amb or bool(amb_vl)
                    if in_up or tail_dr >= L_off:
                        crossed_up = True
                else:
                    break
            q_tail[idx] = tail_dr
            q_cnt[idx] = cnt
            in_up_int_arr[idx] = crossed_up
            q_has_amb_vl[idx] = any_amb

        if compute_loop_and_sig:
            phys_queue_at_mid = (q_tail >= 0.5 * L_off) & (q_cnt >= 2)
            d_res = r1b.compute_decomposed_loop_metrics(phys_queue_at_mid, loop_body_occ, loop_legacy_slow)
            for mk, by_w in d_res.items():
                for lbl, vals in by_w.items():
                    for ck in ("tp", "fp", "fn", "tn"):
                        loop_agg[mk][lbl][ck] += vals[ck]

        amb_up_set = amb_lane0_up_frames.get((sess, sec, d), set())

        def record_cycle(i_red: int, i_g: int, i_nr: int) -> None:
            q_at_g = float(np.max(q_tail[max(i_red, i_g - 5) : i_g + 1]))
            if q_at_g < 10.0:
                return
            q_pre_max = float(np.max(q_tail[i_red : i_g + 1]))
            pre_cross = bool(np.any(in_up_int_arr[i_red : i_g + 1]))
            post_slice = q_tail[i_g:i_nr]
            if len(post_slice) < 20:
                return
            post_cross_arr = in_up_int_arr[i_g:i_nr]
            post_ever_cross = bool(np.any(post_cross_arr))
            strict_first = bool((not pre_cross) and post_ever_cross)
            q_post_max = float(np.max(post_slice))
            growth = q_post_max - q_pre_max
            has_amb_vl = bool(np.any(q_has_amb_vl[i_red:i_nr]))
            f_lo, f_hi = i_red + f_min, i_nr + f_min
            has_amb_l0_up = any(f_lo <= fr_a < f_hi for fr_a in amb_up_set) if amb_up_set else False
            cycles.append({
                "key": f"{sess}|sec{sec}|{g['dir_label']}|ln{lane}|g{i_g + f_min}",
                "growth_m": round(growth, 2),
                "q_post_max_m": round(q_post_max, 2),
                "pre_ever_crossed": pre_cross,
                "post_ever_crossed": post_ever_cross,
                "strict_post_first_cross": strict_first,
                "has_ambiguous_vlen_in_queue": has_amb_vl,
                "has_unresolved_lane0_in_up_int": has_amb_l0_up,
            })

        sig_key = (sess, g["downstream_int_id"], g["dir_label"])
        if loc == "peachtree" and peachtree_sigs and sig_key in peachtree_sigs:
            phases = peachtree_sigs[sig_key]
            if compute_loop_and_sig:
                green_mask = np.zeros(n_f, dtype=bool)
                for bg, _, br in phases:
                    a = max(0, bg - f_min)
                    b = min(n_f, br - f_min + 1)
                    if b > a:
                        green_mask[a:b] = True
                ak = f"{sess}_Int{g['downstream_int_id']}_{g['dir_label']}"
                sa = sig_audit[ak]
                sa["moving_frames_total"] += int(np.sum(stop_crossing))
                sa["moving_frames_in_green"] += int(np.sum(stop_crossing & green_mask))
                for idx_c in np.flatnonzero(stop_crossing):
                    for vv in stop_crossing_vids[int(idx_c)]:
                        sa["all_moving_distinct_vids"].add(vv)
                for ri in np.flatnonzero(stop_crossing & (~green_mask)):
                    sa["red_frames_count"] += 1
                    fr_abs = int(ri + f_min)
                    d_bg = min((abs(fr_abs - bg) * 0.1 for bg, _, _ in phases), default=99.0)
                    d_br = min((abs(fr_abs - br) * 0.1 for _, _, br in phases), default=99.0)
                    d_near = min(d_bg, d_br)
                    sa["dist_bg_s"].append(round(d_bg, 1))
                    sa["dist_br_s"].append(round(d_br, 1))
                    sa["dist_nearest_s"].append(round(d_near, 1))
                    for vv in stop_crossing_vids[int(ri)]:
                        sa["red_distinct_vids"].add(vv)
                        if vv not in sa["veh_first_red_dist_nearest_s"] or d_near < sa["veh_first_red_dist_nearest_s"][vv]:
                            sa["veh_first_red_dist_nearest_s"][vv] = round(d_near, 1)

            for pi in range(1, len(phases)):
                _, _, prev_br = phases[pi - 1]
                cur_bg, _, cur_br = phases[pi]
                if prev_br < f_min or cur_bg <= prev_br or cur_br > f_max:
                    continue
                if (cur_br - cur_bg) <= 20:
                    continue
                record_cycle(prev_br - f_min, cur_bg - f_min, cur_br - f_min)

        elif loc == "lankershim":
            i = 20
            while i < n_f - 150:
                if stop_stopped[i] and float(np.mean(stop_stopped[i : i + 100])) >= 0.85:
                    i_red = i
                    j = i + 100
                    i_rel = None
                    while j < n_f - 80:
                        if (not stop_stopped[j]) and float(np.mean(stop_moving[j : j + 20])) >= 0.50:
                            i_rel = j
                            break
                        j += 1
                    if i_rel is None:
                        break
                    rd = (i_rel - i_red) * 0.1
                    if rd < 12.0 or rd > 180.0:
                        i = i_rel + 50
                        continue
                    i_nr = min(n_f, i_rel + 450)
                    for k in range(i_rel + 40, min(n_f - 30, i_rel + 450)):
                        if stop_stopped[k] and float(np.mean(stop_stopped[k : k + 30])) >= 0.85:
                            i_nr = k
                            break
                    record_cycle(i_red, i_rel, i_nr)
                    i = i_nr + 20
                else:
                    i += 5

    n_c = len(cycles)
    g05 = sum(1 for c in cycles if c["growth_m"] >= 5.0)
    g10 = sum(1 for c in cycles if c["growth_m"] >= 10.0)
    pre_x = sum(1 for c in cycles if c["pre_ever_crossed"])
    post_x = sum(1 for c in cycles if c["post_ever_crossed"])
    strict_x = sum(1 for c in cycles if c["strict_post_first_cross"])
    amb_vl_cyc = sum(1 for c in cycles if c["has_ambiguous_vlen_in_queue"])
    amb_l0_cyc = sum(1 for c in cycles if c["has_unresolved_lane0_in_up_int"])
    amb_l0_nonpre = sum(1 for c in cycles if c["has_unresolved_lane0_in_up_int"] and not c["pre_ever_crossed"])
    max_g = max((c["growth_m"] for c in cycles), default=0.0)

    out: dict[str, Any] = {
        "vlen_mode": vlen_mode,
        "n_cycles": n_c,
        "n_growth_ge_5m": g05,
        "frac_growth_ge_5m": safe_rate_or_none(g05, n_c, 4),
        "n_growth_ge_10m": g10,
        "frac_growth_ge_10m": safe_rate_or_none(g10, n_c, 4),
        "max_growth_above_premax_m": round(max_g, 2),
        "n_pre_red_ever_crossed_L_official": pre_x,
        "n_post_resumption_ever_crossed_L_official": post_x,
        "n_strict_post_resumption_first_crossed_L_official": strict_x,
        "n_cycles_with_ambiguous_vlen_vehicle_in_queue": amb_vl_cyc,
        "n_cycles_with_unresolved_lane0_stopped_in_up_int": amb_l0_cyc,
        "n_non_precrossed_cycles_with_unresolved_lane0_in_up_int": amb_l0_nonpre,
    }
    if compute_loop_and_sig:
        out["decomposed_virtual_loop_strict_na"] = finalize_confusion_agg_strict_na(loop_agg)
        if sig_audit:
            sa_out = {}
            for ak, v in sorted(sig_audit.items()):
                dn = v["dist_nearest_s"]
                dbg = v["dist_bg_s"]
                dbr = v["dist_br_s"]
                vd = list(v["veh_first_red_dist_nearest_s"].values())
                sa_out[ak] = {
                    "moving_lane_frames_in_green_yellow": v["moving_frames_in_green"],
                    "moving_lane_frames_total": v["moving_frames_total"],
                    "frame_alignment_frac": safe_rate_or_none(v["moving_frames_in_green"], v["moving_frames_total"], 4),
                    "n_red_crossing_lane_frames": v["red_frames_count"],
                    "n_all_moving_distinct_vehicles": len(v["all_moving_distinct_vids"]),
                    "n_red_crossing_distinct_vehicles": len(v["red_distinct_vids"]),
                    "frame_median_dist_to_nearest_BG_or_BR_s": round(float(np.median(dn)), 1) if dn else None,
                    "frame_iqr_dist_to_nearest_s": [round(float(np.quantile(dn, 0.25)), 1), round(float(np.quantile(dn, 0.75)), 1)] if dn else None,
                    "frame_median_dist_to_BG_s": round(float(np.median(dbg)), 1) if dbg else None,
                    "frame_median_dist_to_BR_s": round(float(np.median(dbr)), 1) if dbr else None,
                    "vehicle_median_min_dist_to_nearest_BG_or_BR_s": round(float(np.median(vd)), 1) if vd else None,
                }
            out["signal_alignment_frames_vs_distinct_vehicles"] = sa_out
    if return_cycles:
        out["cycles"] = cycles
    return out


def audit_site(
    loc: str,
    csv_path: Path,
    vlen_index: dict[tuple[str, int], list[dict[str, float]]],
    pt_sigs: dict[tuple[str, int, str], list[tuple[int, int, int]]] | None,
    return_cycles: bool = False,
) -> dict[str, Any]:
    t0 = time.monotonic()
    veh_tracks: dict[tuple[str, int], list[tuple[int, float, float, float, int, int, int, int]]] = defaultdict(list)
    veh_gt_bounds: dict[tuple[str, int], list[int]] = {}
    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            try:
                vid = int(float(r["vehicle_id"]))
                fr = int(float(r["frame_id"]))
                gt = int(float(r["global_time"]))
                x_m = float(r["local_x"]) * r1b.FT_TO_M
                y_m = float(r["local_y"]) * r1b.FT_TO_M
                v_mps = float(r["v_vel"]) * r1b.FT_TO_M
                lane = int(float(r["lane_id"]))
                iid = int(float(r["int_id"]))
                sid = int(float(r["section_id"]))
                direc = int(float(r["direction"]))
                mov = int(float(r["movement"]))
            except (ValueError, KeyError):
                continue
            if mov != 1:
                continue
            sess = r1b.session_label(loc, gt, fr)
            key = (sess, vid)
            veh_tracks[key].append((fr, x_m, y_m, v_mps, lane, iid, sid, direc))
            if key not in veh_gt_bounds:
                veh_gt_bounds[key] = [gt, gt]
            else:
                veh_gt_bounds[key][0] = min(veh_gt_bounds[key][0], gt)
                veh_gt_bounds[key][1] = max(veh_gt_bounds[key][1], gt)

    vlen_env: dict[tuple[str, int], tuple[float, float, float, str]] = {}
    vlen_status: Counter = Counter()
    amb_spans_m: list[float] = []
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
        env = match_session_vlength_envelope(loc, vid, float(mng), float(mxg), len(tr), vlen_index)
        vlen_env[(sess, vid)] = env
        vlen_status[env[3]] += 1
        if env[3] == "ambiguous_time_overlap":
            amb_spans_m.append(env[2] - env[1])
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
            "section_id": sec,
            "direction": d,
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
        up_int_to_secs[(g["upstream_int_id"], d)].append((sec, d))

    rec_tracks = {
        k: r1b.reconstruct_lane0_continuity(tr, lane_x_medians, up_int_to_secs)
        for k, tr in veh_tracks.items()
    }
    lane0_counts: Counter = Counter()
    for rtr in rec_tracks.values():
        for row in rtr:
            if row[8] != "native_lane":
                lane0_counts[row[8]] += 1

    eval_tb = run_cycle_eval_for_vlen_mode(
        loc, "tiebreak", veh_tracks, vlen_env, rec_tracks, sec_geom, up_int_to_secs, pt_sigs, compute_loop_and_sig=not return_cycles, return_cycles=return_cycles
    )
    eval_min = run_cycle_eval_for_vlen_mode(
        loc, "min", veh_tracks, vlen_env, rec_tracks, sec_geom, up_int_to_secs, pt_sigs, compute_loop_and_sig=False, return_cycles=return_cycles
    )
    eval_max = run_cycle_eval_for_vlen_mode(
        loc, "max", veh_tracks, vlen_env, rec_tracks, sec_geom, up_int_to_secs, pt_sigs, compute_loop_and_sig=False, return_cycles=return_cycles
    )

    return {
        "location": loc,
        "n_unique_session_straight_vehicles": len(veh_tracks),
        "vlen_match_status_counts": dict(vlen_status),
        "ambiguous_vlen_span_m": {
            "count": len(amb_spans_m),
            "median": round(float(np.median(amb_spans_m)), 3) if amb_spans_m else 0.0,
            "iqr": [round(float(np.quantile(amb_spans_m, 0.25)), 3), round(float(np.quantile(amb_spans_m, 0.75)), 3)] if amb_spans_m else [0.0, 0.0],
            "max": round(float(max(amb_spans_m)), 3) if amb_spans_m else 0.0,
        },
        "lane0_counts": dict(lane0_counts),
        "envelope_summary": {
            "n_cycles_range": [min(eval_min["n_cycles"], eval_tb["n_cycles"], eval_max["n_cycles"]), max(eval_min["n_cycles"], eval_tb["n_cycles"], eval_max["n_cycles"])],
            "n_growth_ge_5m_range": [min(eval_min["n_growth_ge_5m"], eval_tb["n_growth_ge_5m"], eval_max["n_growth_ge_5m"]), max(eval_min["n_growth_ge_5m"], eval_tb["n_growth_ge_5m"], eval_max["n_growth_ge_5m"])],
            "n_growth_ge_10m_range": [min(eval_min["n_growth_ge_10m"], eval_tb["n_growth_ge_10m"], eval_max["n_growth_ge_10m"]), max(eval_min["n_growth_ge_10m"], eval_tb["n_growth_ge_10m"], eval_max["n_growth_ge_10m"])],
            "pre_red_ever_crossed_range": [min(eval_min["n_pre_red_ever_crossed_L_official"], eval_tb["n_pre_red_ever_crossed_L_official"], eval_max["n_pre_red_ever_crossed_L_official"]), max(eval_min["n_pre_red_ever_crossed_L_official"], eval_tb["n_pre_red_ever_crossed_L_official"], eval_max["n_pre_red_ever_crossed_L_official"])],
            "post_resumption_ever_crossed_range": [min(eval_min["n_post_resumption_ever_crossed_L_official"], eval_tb["n_post_resumption_ever_crossed_L_official"], eval_max["n_post_resumption_ever_crossed_L_official"]), max(eval_min["n_post_resumption_ever_crossed_L_official"], eval_tb["n_post_resumption_ever_crossed_L_official"], eval_max["n_post_resumption_ever_crossed_L_official"])],
            "strict_post_first_crossed_range": [min(eval_min["n_strict_post_resumption_first_crossed_L_official"], eval_tb["n_strict_post_resumption_first_crossed_L_official"], eval_max["n_strict_post_resumption_first_crossed_L_official"]), max(eval_min["n_strict_post_resumption_first_crossed_L_official"], eval_tb["n_strict_post_resumption_first_crossed_L_official"], eval_max["n_strict_post_resumption_first_crossed_L_official"])],
        },
        "eval_vlen_tiebreak": eval_tb,
        "eval_vlen_min": eval_min,
        "eval_vlen_max": eval_max,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ngsim-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official")
    ap.add_argument("--peachtree-sig-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official/peachtree_signal_change_csv")
    ap.add_argument("--vlen-session-csv", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v8_audit/data/ngsim_vehicle_lengths_session.csv")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    ng_dir = Path(args.ngsim_dir)
    vlen_index = r1b.load_session_vehicle_lengths(Path(args.vlen_session_csv))
    pt_sigs = r1b.load_peachtree_signal_logs(Path(args.peachtree_sig_dir))

    out = {
        "stage": "V10_1A_ngsim_ambiguity_envelope_and_distinct_vehicle_audit",
        "method_note": (
            "Propagates exact [min, max] candidate v_length intervals for all overlapping-time ambiguous vehicles "
            "(Peachtree 542 entities), flags unresolved stopped Lane_ID=0 vehicles in upstream intersections without "
            "forcing them non-crossing, distinguishes pre-red/post-resumption already-crossed vs strict first-crossed "
            "L_official counts, separates Int5 NB red-interval lane-frames from distinct vehicles, and reports explicit "
            "null (NA) for empty loop denominators."
        ),
        "peachtree": audit_site("peachtree", ng_dir / "ngsim_peachtree.csv", vlen_index, pt_sigs),
        "lankershim": audit_site("lankershim", ng_dir / "ngsim_lankershim.csv", vlen_index, None),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")

    pt = out["peachtree"]
    lk = out["lankershim"]
    print(json.dumps({
        "ok": True,
        "peachtree_env": pt["envelope_summary"],
        "peachtree_amb_vlen_cyc": pt["eval_vlen_tiebreak"]["n_cycles_with_ambiguous_vlen_vehicle_in_queue"],
        "peachtree_amb_l0_nonpre": pt["eval_vlen_tiebreak"]["n_non_precrossed_cycles_with_unresolved_lane0_in_up_int"],
        "peachtree_int5_nb_1245": pt["eval_vlen_tiebreak"]["signal_alignment_frames_vs_distinct_vehicles"].get("1245-0100_Int5_NB"),
        "peachtree_300s_matched_fnr": pt["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]["matched_duration_physical_body"].get("300s", {}).get("false_negative_rate"),
        "lankershim_env": lk["envelope_summary"],
        "lankershim_amb_l0_nonpre": lk["eval_vlen_tiebreak"]["n_non_precrossed_cycles_with_unresolved_lane0_in_up_int"],
        "lankershim_10s_matched_fnr": lk["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]["matched_duration_physical_body"].get("10s", {}).get("false_negative_rate"),
        "lankershim_30s_matched_fnr": lk["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]["matched_duration_physical_body"].get("30s", {}).get("false_negative_rate"),
        "elapsed_s": out["elapsed_s"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
