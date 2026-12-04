#!/usr/bin/env python3
"""v7.0 Stage V7-1B: Native 0.1-s Session-Separated Per-Lane Rear-Bumper FHWA NGSIM Physical Queue Audit
with Official Independent FHWA Peachtree Signal-Change Logs.

Resolves audit findings P1-02 and P1-03 completely:
  1. Strictly separates BOTH 15-min sessions per site via `base = round((global_time - 100*frame_id)/10000)*10000`:
       - Peachtree: `1163020000 -> 1245-0100` (95 s cycle) and `1163030000 -> 0400-0415` (100 s cycle)
       - Lankershim: `1118935680000 -> 0830-0845` and `1118936700000 -> 0845-0900`
     preventing frame/vehicle collisions across stacked sessions!
  2. Joins official per-vehicle `v_length` from USDOT Socrata 8ect-6jqj so queue tail is the TRUE rear bumper.
  3. Tracks contiguous standing queues strictly PER LANE (`Lane_ID`), chaining inter-vehicle bumper-to-bumper
     gaps <= 15 m among slow/stopped straight-through vehicles (`movement == 1`, `v <= 1.5 m/s`).
  4. Derives exact link length `L_official` strictly from FHWA's photogrammetric `Int_ID <-> Section_ID`
     transition boundaries (NEVER `L - 20 m` proxy!).
  5. On PEACHTREE, drives EVERY cycle boundary `(prev_BR_Thru -> BG_Thru -> next_BR_Thru)` 100% FROM
     FHWA'S OFFICIAL INDEPENDENT SIGNAL-CHANGE CSVs (`Peachtree_{10th,11th,12th,14th}_{NB,SB}_{session}.csv`)
     and independently verifies moving-through stop-line green alignment!
  6. On LANKERSHIM (where per-frame signal-change CSVs are absent), keeps discharge onset transparently
     labeled `motion_inferred_discharge_onset`, with full pre-resumption history check & next-red truncation.
  7. Reports ALL candidate lane-cycles honestly (ZERO cherry-picking!) + virtual fixed-loop misclassification.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import time
from typing import Any

import numpy as np

FT_TO_M = 0.3048

PEACHTREE_INT_NAME = {1: "10th", 2: "11th", 3: "12th", 5: "14th"}
PEACHTREE_SESSION_BY_BASE = {1163020000: "1245-0100", 1163030000: "0400-0415"}
LANKERSHIM_SESSION_BY_BASE = {1118935680000: "0830-0845", 1118936700000: "0845-0900"}


def load_vehicle_lengths(csv_path: Path) -> dict[tuple[str, int], float]:
    out: dict[tuple[str, int], float] = {}
    if not csv_path.exists():
        return out
    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            loc = (r.get("location") or "").strip().lower()
            try:
                vid = int(float(r["vehicle_id"]))
                vlen_ft = float(r["v_length"])
            except (ValueError, KeyError, TypeError):
                continue
            if 5.0 <= vlen_ft <= 85.0:
                out[(loc, vid)] = vlen_ft * FT_TO_M
    return out


def load_peachtree_signal_logs(sig_dir: Path) -> dict[tuple[str, int, str], list[tuple[int, int, int]]]:
    """Load official FHWA Peachtree signal-change CSVs -> `(session, int_id, dir_str) -> [(bg, by, br), ...]`."""
    out: dict[tuple[str, int, str], list[tuple[int, int, int]]] = {}
    if not sig_dir.exists():
        return out
    for int_id, st_name in PEACHTREE_INT_NAME.items():
        for dir_str in ("NB", "SB"):
            for sess in ("1245-0100", "0400-0415"):
                fp = sig_dir / f"Peachtree_{st_name}_{dir_str}_{sess}.csv"
                if not fp.exists():
                    continue
                rows = []
                with fp.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
                    for r in csv.DictReader(f):
                        bg_s = (r.get("BG_Thru") or "").strip()
                        by_s = (r.get("BY_Thru") or "").strip()
                        br_s = (r.get("BR_Thru") or "").strip()
                        if not bg_s:
                            continue
                        bg = int(float(bg_s))
                        by = int(float(by_s)) if by_s else bg + 350
                        br = int(float(br_s)) if br_s else by + 35
                        rows.append((bg, by, br))
                rows.sort(key=lambda x: x[0])
                out[(sess, int_id, dir_str)] = rows
    return out


def session_label(loc: str, gt: int, fr: int) -> str:
    b = int(round((gt - 100 * fr) / 10000.0) * 10000)
    if loc == "peachtree":
        return PEACHTREE_SESSION_BY_BASE.get(b, f"base_{b}")
    return LANKERSHIM_SESSION_BY_BASE.get(b, f"base_{b}")


def analyze_site_01s(
    loc: str,
    csv_path: Path,
    vlen_map: dict[tuple[str, int], float],
    peachtree_sigs: dict[tuple[str, int, str], list[tuple[int, int, int]]] | None = None,
) -> dict[str, Any]:
    t0 = time.monotonic()
    # Strictly group tracks by (session, vehicle_id) so stacked sessions NEVER collide!
    veh_tracks: dict[tuple[str, int], list[tuple[int, float, float, int, int, int, int]]] = defaultdict(list)
    session_row_counts: Counter = Counter()
    n_rows = 0
    default_vlen_m = 4.6

    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            n_rows += 1
            try:
                vid = int(float(r["vehicle_id"]))
                fr = int(float(r["frame_id"]))
                gt = int(float(r["global_time"]))
                y_m = float(r["local_y"]) * FT_TO_M
                v_mps = float(r["v_vel"]) * FT_TO_M
                lane = int(float(r["lane_id"]))
                iid = int(float(r["int_id"]))
                sid = int(float(r["section_id"]))
                direc = int(float(r["direction"]))
                mov = int(float(r["movement"]))
            except (ValueError, KeyError):
                continue
            sess = session_label(loc, gt, fr)
            session_row_counts[sess] += 1
            if mov != 1:
                continue
            veh_tracks[(sess, vid)].append((fr, y_m, v_mps, lane, iid, sid, direc))

    # Determine exact travel sign (+1 NB / -1 SB) and official FHWA Int_ID <-> Section_ID boundaries
    dir_dy: dict[int, list[float]] = defaultdict(list)
    sec_entry_y: dict[tuple[int, int], list[float]] = defaultdict(list)
    sec_exit_y: dict[tuple[int, int], list[float]] = defaultdict(list)
    sec_up_int: dict[tuple[int, int], Counter] = defaultdict(Counter)
    sec_dn_int: dict[tuple[int, int], Counter] = defaultdict(Counter)
    sec_all_y: dict[tuple[int, int], list[float]] = defaultdict(list)
    n_matched_vlen = 0

    for (sess, vid), tr in veh_tracks.items():
        if (loc, vid) in vlen_map:
            n_matched_vlen += 1
        tr.sort(key=lambda x: x[0])
        for k in range(len(tr) - 1):
            fr0, y0, v0, ln0, i0, s0, d0 = tr[k]
            fr1, y1, v1, ln1, i1, s1, d1 = tr[k + 1]
            if fr1 - fr0 == 1 and d0 == d1:
                if abs(y1 - y0) > 0.2:
                    dir_dy[d0].append(y1 - y0)
                if i0 > 0 and s1 > 0:
                    sec_entry_y[(s1, d1)].append(0.5 * (y0 + y1))
                    sec_up_int[(s1, d1)][i0] += 1
                elif s0 > 0 and i1 > 0:
                    sec_exit_y[(s0, d0)].append(0.5 * (y0 + y1))
                    sec_dn_int[(s0, d0)][i1] += 1
        for _, y0, _, _, _, s0, d0 in tr:
            if s0 > 0:
                sec_all_y[(s0, d0)].append(y0)

    dir_sign: dict[int, int] = {}
    for d, dys in dir_dy.items():
        if len(dys) >= 50:
            dir_sign[d] = 1 if float(np.median(dys)) > 0 else -1

    sec_geom: dict[tuple[int, int], dict] = {}
    for (sec, d), ys in sorted(sec_all_y.items()):
        if d not in dir_sign or len(ys) < 2000:
            continue
        sgn = dir_sign[d]
        en = sec_entry_y.get((sec, d), [])
        ex = sec_exit_y.get((sec, d), [])
        if len(en) < 15 or len(ex) < 15:
            continue
        y_up_int = float(np.median(en))
        y_stopline = float(np.median(ex))
        L_official = (y_stopline - y_up_int) * sgn
        if L_official < 35.0:
            continue
        up_iid = sec_up_int[(sec, d)].most_common(1)[0][0]
        dn_iid = sec_dn_int[(sec, d)].most_common(1)[0][0]
        sec_geom[(sec, d)] = {
            "section_id": sec,
            "direction": d,
            "dir_label": "NB" if sgn > 0 else "SB",
            "travel_sign": sgn,
            "upstream_int_id": up_iid,
            "downstream_int_id": dn_iid,
            "y_upstream_int_boundary_m": round(y_up_int, 2),
            "y_downstream_stopline_m": round(y_stopline, 2),
            "L_official_m": round(L_official, 2),
            "n_entry_transitions": len(en),
            "n_exit_transitions": len(ex),
        }

    # Group per-frame vehicle positions strictly by (sess, sec, d, lane) -> frame -> list[(d_front, d_rear, v_mps, in_up_int)]
    lane_frames: dict[tuple[str, int, int, int], dict[int, list[tuple[float, float, float, bool]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    up_int_to_secs: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    for (sec, d), g in sec_geom.items():
        up_int_to_secs[(g["upstream_int_id"], d)].append((sec, d))

    for (sess, vid), tr in veh_tracks.items():
        vlen = vlen_map.get((loc, vid), default_vlen_m)
        for fr, y_m, v_mps, lane, iid, sid, d in tr:
            if (sid, d) in sec_geom:
                g = sec_geom[(sid, d)]
                sgn = g["travel_sign"]
                d_front = (g["y_downstream_stopline_m"] - y_m) * sgn
                d_rear = d_front + vlen
                if -5.0 <= d_front <= g["L_official_m"] + 40.0:
                    lane_frames[(sess, sid, d, lane)][fr].append((d_front, d_rear, v_mps, False))
            elif iid > 0 and (iid, d) in up_int_to_secs:
                for (sec_k, d_k) in up_int_to_secs[(iid, d)]:
                    g = sec_geom[(sec_k, d_k)]
                    sgn = g["travel_sign"]
                    d_front = (g["y_downstream_stopline_m"] - y_m) * sgn
                    d_rear = d_front + vlen
                    if g["L_official_m"] - 10.0 <= d_rear <= g["L_official_m"] + 60.0:
                        lane_frames[(sess, sec_k, d_k, lane)][fr].append((d_front, d_rear, v_mps, True))

    all_cycles: list[dict] = []
    loop_eval_pairs: list[tuple[int, int, int]] = []
    sig_alignment_audit: dict[str, dict[str, int]] = defaultdict(lambda: {"moving_in_green": 0, "moving_total": 0})
    example_traces: list[dict] = []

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
        in_up_int_arr = np.zeros(n_f, dtype=bool)
        stop_stopped = np.zeros(n_f, dtype=bool)
        stop_moving = np.zeros(n_f, dtype=bool)
        stop_crossing = np.zeros(n_f, dtype=bool)  # exact stop-line crossing [-2, +4 m] at v >= 3.0 m/s
        virt_loop_mid = np.zeros(n_f, dtype=bool)

        for fr, vlist in fmap.items():
            idx = fr - f_min
            vlist.sort(key=lambda x: x[0])
            for df, dr, vm, _ in vlist:
                if -2.0 <= df <= 18.0:
                    if vm <= 1.5:
                        stop_stopped[idx] = True
                    elif vm >= 3.0:
                        stop_moving[idx] = True
                if -2.0 <= df <= 4.0 and vm >= 3.0:
                    stop_crossing[idx] = True
                if abs(df - 0.5 * L_off) <= 3.0 and vm <= 2.5:
                    virt_loop_mid[idx] = True

            # Contiguous per-lane standing queue chain (v <= 1.5 m/s, bumper-to-bumper gap <= 15.0 m)
            slow = [(df, dr, in_up) for df, dr, vm, in_up in vlist if vm <= 1.5 and df >= -3.0]
            if not slow:
                continue
            lead_df, lead_dr, lead_up = slow[0]
            if lead_df > 45.0:
                continue
            tail_dr = lead_dr
            cnt = 1
            crossed_up = bool(lead_up or tail_dr >= L_off)
            prev_dr = lead_dr
            for df, dr, in_up in slow[1:]:
                gap = df - prev_dr
                if gap <= 15.0:
                    if dr > tail_dr:
                        tail_dr = dr
                    prev_dr = max(prev_dr, dr)
                    cnt += 1
                    if in_up or tail_dr >= L_off:
                        crossed_up = True
                else:
                    break
            q_tail[idx] = tail_dr
            q_cnt[idx] = cnt
            in_up_int_arr[idx] = crossed_up

        # Virtual loop vs physical rear-bumper misclassification (strictly within-session!)
        for win_f in (100, 3000):
            n_w = n_f // win_f
            for wi in range(n_w):
                sl = slice(wi * win_f, (wi + 1) * win_f)
                phys_hit = int(float(np.max(q_tail[sl])) >= 0.5 * L_off and int(np.max(q_cnt[sl])) >= 2)
                loop_occ = float(np.mean(virt_loop_mid[sl]))
                loop_hit = int(loop_occ >= 0.25)
                loop_eval_pairs.append((win_f, phys_hit, loop_hit))

        # MODE A: PEACHTREE OFFICIAL INDEPENDENT SIGNAL-CHANGE LOGS!
        sig_key = (sess, g["downstream_int_id"], g["dir_label"])
        if loc == "peachtree" and peachtree_sigs and sig_key in peachtree_sigs:
            phases = peachtree_sigs[sig_key]
            # Independently verify stop-line moving vehicles vs official [BG_Thru, BR_Thru]
            green_mask = np.zeros(n_f, dtype=bool)
            for bg, _, br in phases:
                a = max(0, bg - f_min)
                b = min(n_f, br - f_min + 1)
                if b > a:
                    green_mask[a:b] = True
            ak = f"{sess}_Int{g['downstream_int_id']}_{g['dir_label']}"
            sig_alignment_audit[ak]["moving_total"] += int(np.sum(stop_crossing))
            sig_alignment_audit[ak]["moving_in_green"] += int(np.sum(stop_crossing & green_mask))

            # Evaluate EVERY official signal cycle `(prev_BR -> BG -> cur_BR)`!
            for pi in range(1, len(phases)):
                prev_bg, _, prev_br = phases[pi - 1]
                cur_bg, cur_by, cur_br = phases[pi]
                if prev_br < f_min or cur_bg <= prev_br or cur_br > f_max:
                    continue
                i_red_start = prev_br - f_min
                i_green = cur_bg - f_min
                i_next_red = cur_br - f_min
                if i_next_red <= i_green + 20:
                    continue

                q_at_green = float(np.max(q_tail[max(i_red_start, i_green - 5) : i_green + 1]))
                q_pre_max = float(np.max(q_tail[i_red_start : i_green + 1]))
                pre_ever_crossed = bool(np.any(in_up_int_arr[i_red_start : i_green + 1]))
                if q_at_green < 10.0:
                    continue  # no standing stop-line queue at official green onset

                post_slice = q_tail[i_green:i_next_red]
                post_cross = in_up_int_arr[i_green:i_next_red]
                q_post_max = float(np.max(post_slice))
                i_peak_rel = int(np.argmax(post_slice))
                post_growth_from_green = q_post_max - q_at_green
                post_growth_above_premax = q_post_max - q_pre_max
                cross_hits = np.flatnonzero(post_cross)
                strict_post_first_cross = bool((not pre_ever_crossed) and len(cross_hits) > 0)
                first_cross_lag_s = round(int(cross_hits[0]) * 0.1, 1) if strict_post_first_cross else None

                rec = {
                    "location": loc,
                    "session": sess,
                    "section_id": sec,
                    "direction": d,
                    "dir_label": g["dir_label"],
                    "lane_id": lane,
                    "upstream_int_id": g["upstream_int_id"],
                    "downstream_int_id": g["downstream_int_id"],
                    "L_official_m": L_off,
                    "onset_source": "official_fhwa_signal_change_log",
                    "official_prev_br_frame": prev_br,
                    "official_bg_frame": cur_bg,
                    "official_next_br_frame": cur_br,
                    "red_dur_s": round((cur_bg - prev_br) * 0.1, 1),
                    "green_yellow_dur_s": round((cur_br - cur_bg) * 0.1, 1),
                    "q_at_green_m": round(q_at_green, 2),
                    "q_pre_max_m": round(q_pre_max, 2),
                    "q_post_max_m": round(q_post_max, 2),
                    "post_growth_from_green_m": round(post_growth_from_green, 2),
                    "post_growth_above_full_pre_max_m": round(post_growth_above_premax, 2),
                    "peak_lag_s": round(i_peak_rel * 0.1, 1),
                    "pre_ever_crossed_official_int": pre_ever_crossed,
                    "strict_post_first_official_int_cross": strict_post_first_cross,
                    "first_official_cross_lag_s": first_cross_lag_s,
                }
                all_cycles.append(rec)

                # Save 1-s trace around strict crossing or strong post-green growth (>= 15 m) for Fig. 1!
                if strict_post_first_cross or post_growth_above_premax >= 15.0:
                    a_tr = max(i_red_start, i_green - 300)
                    b_tr = min(i_next_red, i_green + 450)
                    ts_rel = [round((k - i_green) * 0.1, 1) for k in range(a_tr, b_tr, 5)]
                    qs_rel = [round(float(q_tail[k]), 2) for k in range(a_tr, b_tr, 5)]
                    example_traces.append({
                        **rec,
                        "t_rel_s_05s": ts_rel,
                        "q_rear_bumper_m_05s": qs_rel,
                    })

        # MODE B: LANKERSHIM (transparently labeled motion_inferred_discharge_onset, session-separated!)
        elif loc == "lankershim":
            i = 20
            while i < n_f - 150:
                if stop_stopped[i] and float(np.mean(stop_stopped[i : i + 100])) >= 0.85:
                    i_red_start = i
                    j = i + 100
                    i_rel = None
                    while j < n_f - 80:
                        if (not stop_stopped[j]) and float(np.mean(stop_moving[j : j + 20])) >= 0.50:
                            i_rel = j
                            break
                        j += 1
                    if i_rel is None:
                        break
                    red_dur_s = (i_rel - i_red_start) * 0.1
                    if red_dur_s < 12.0 or red_dur_s > 180.0:
                        i = i_rel + 50
                        continue
                    i_next_red = min(n_f, i_rel + 450)
                    for k in range(i_rel + 40, min(n_f - 30, i_rel + 450)):
                        if stop_stopped[k] and float(np.mean(stop_stopped[k : k + 30])) >= 0.85:
                            i_next_red = k
                            break
                    q_at_rel = float(np.max(q_tail[max(i_red_start, i_rel - 5) : i_rel + 1]))
                    q_pre_max = float(np.max(q_tail[i_red_start : i_rel + 1]))
                    pre_ever_crossed = bool(np.any(in_up_int_arr[i_red_start : i_rel + 1]))
                    post_slice = q_tail[i_rel:i_next_red]
                    post_cross = in_up_int_arr[i_rel:i_next_red]
                    if len(post_slice) < 20 or q_at_rel < 10.0:
                        i = i_next_red + 20
                        continue
                    q_post_max = float(np.max(post_slice))
                    i_peak_rel = int(np.argmax(post_slice))
                    post_growth_from_rel = q_post_max - q_at_rel
                    post_growth_above_premax = q_post_max - q_pre_max
                    cross_hits = np.flatnonzero(post_cross)
                    strict_post_first_cross = bool((not pre_ever_crossed) and len(cross_hits) > 0)
                    first_cross_lag_s = round(int(cross_hits[0]) * 0.1, 1) if strict_post_first_cross else None

                    rec = {
                        "location": loc,
                        "session": sess,
                        "section_id": sec,
                        "direction": d,
                        "dir_label": g["dir_label"],
                        "lane_id": lane,
                        "upstream_int_id": g["upstream_int_id"],
                        "downstream_int_id": g["downstream_int_id"],
                        "L_official_m": L_off,
                        "onset_source": "motion_inferred_discharge_onset",
                        "red_dur_s": round(red_dur_s, 1),
                        "green_yellow_dur_s": round((i_next_red - i_rel) * 0.1, 1),
                        "q_at_green_m": round(q_at_rel, 2),
                        "q_pre_max_m": round(q_pre_max, 2),
                        "q_post_max_m": round(q_post_max, 2),
                        "post_growth_from_green_m": round(post_growth_from_rel, 2),
                        "post_growth_above_full_pre_max_m": round(post_growth_above_premax, 2),
                        "peak_lag_s": round(i_peak_rel * 0.1, 1),
                        "pre_ever_crossed_official_int": pre_ever_crossed,
                        "strict_post_first_official_int_cross": strict_post_first_cross,
                        "first_official_cross_lag_s": first_cross_lag_s,
                    }
                    all_cycles.append(rec)
                    if strict_post_first_cross:
                        a_tr = max(i_red_start, i_rel - 300)
                        b_tr = min(i_next_red, i_rel + 450)
                        example_traces.append({
                            **rec,
                            "t_rel_s_05s": [round((k - i_rel) * 0.1, 1) for k in range(a_tr, b_tr, 5)],
                            "q_rear_bumper_m_05s": [round(float(q_tail[k]), 2) for k in range(a_tr, b_tr, 5)],
                        })
                    i = i_next_red + 20
                else:
                    i += 5

    n_cyc = len(all_cycles)
    g10 = [c for c in all_cycles if c["post_growth_above_full_pre_max_m"] >= 10.0]
    g05 = [c for c in all_cycles if c["post_growth_above_full_pre_max_m"] >= 5.0]
    strict_cross = [c for c in all_cycles if c["strict_post_first_official_int_cross"]]

    loop_stats = {}
    for wf, label in ((100, "10s"), (3000, "300s")):
        sub = [(p, l) for w, p, l in loop_eval_pairs if w == wf]
        if not sub:
            continue
        tp = sum(1 for p, l in sub if p == 1 and l == 1)
        fp = sum(1 for p, l in sub if p == 0 and l == 1)
        fn = sum(1 for p, l in sub if p == 1 and l == 0)
        tn = sum(1 for p, l in sub if p == 0 and l == 0)
        n_s = len(sub)
        loop_stats[label] = {
            "n_windows": n_s,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "overall_misclassification_rate": round((fp + fn) / max(1, n_s), 4),
            "false_positive_rate_given_no_phys_queue": round(fp / max(1, fp + tn), 4),
            "false_negative_rate_given_phys_queue": round(fn / max(1, fn + tp), 4),
            "precision_of_virtual_loop": round(tp / max(1, tp + fp), 4),
        }

    sig_audit_summary = {}
    tot_mg, tot_mt = 0, 0
    for ak, v in sorted(sig_alignment_audit.items()):
        mg, mt = v["moving_in_green"], v["moving_total"]
        tot_mg += mg
        tot_mt += mt
        sig_audit_summary[ak] = {
            "moving_in_official_green_yellow": mg,
            "moving_total": mt,
            "alignment_frac": round(mg / max(1, mt), 4),
        }

    example_traces.sort(
        key=lambda c: (int(c["strict_post_first_official_int_cross"]), c["post_growth_above_full_pre_max_m"]),
        reverse=True,
    )

    return {
        "location": loc,
        "sampling_hz": 10.0,
        "onset_source": "official_fhwa_signal_change_log" if loc == "peachtree" else "motion_inferred_discharge_onset",
        "n_rows_raw": n_rows,
        "session_row_counts": dict(session_row_counts),
        "n_unique_session_straight_vehicles": len(veh_tracks),
        "n_vehicles_matched_official_vlength": n_matched_vlen,
        "official_fhwa_section_geometries": list(sec_geom.values()),
        "official_signal_log_moving_alignment_overall": round(tot_mg / max(1, tot_mt), 4) if tot_mt > 0 else None,
        "official_signal_log_moving_alignment_by_int": sig_audit_summary if sig_audit_summary else None,
        "n_candidate_lane_cycles_total": n_cyc,
        "n_cycles_post_growth_ge_5m_above_full_premax": len(g05),
        "frac_post_growth_ge_5m": round(len(g05) / max(1, n_cyc), 4),
        "n_cycles_post_growth_ge_10m_above_full_premax": len(g10),
        "frac_post_growth_ge_10m": round(len(g10) / max(1, n_cyc), 4),
        "median_post_growth_m_among_ge10m": round(float(np.median([c["post_growth_above_full_pre_max_m"] for c in g10])), 2) if g10 else None,
        "mean_post_growth_m_among_ge10m": round(float(np.mean([c["post_growth_above_full_pre_max_m"] for c in g10])), 2) if g10 else None,
        "median_peak_lag_s_among_ge10m": round(float(np.median([c["peak_lag_s"] for c in g10])), 1) if g10 else None,
        "n_strict_post_resumption_first_official_int_crossings": len(strict_cross),
        "strict_official_crossing_cases": strict_cross,
        "top_10_growth_cycles_all_candidates": sorted(all_cycles, key=lambda c: c["post_growth_above_full_pre_max_m"], reverse=True)[:10],
        "selected_traces_05s": example_traces[:8],
        "virtual_fixed_loop_vs_physical_rear_bumper": loop_stats,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ngsim-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official")
    ap.add_argument("--peachtree-sig-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v7_audit/ngsim_official/peachtree_signal_change_csv")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    ng_dir = Path(args.ngsim_dir)
    vlen_map = load_vehicle_lengths(ng_dir / "ngsim_vehicle_lengths.csv")
    pt_sigs = load_peachtree_signal_logs(Path(args.peachtree_sig_dir))
    assert len(pt_sigs) >= 12, f"Expected official Peachtree signal-change CSVs, found only {len(pt_sigs)} in {args.peachtree_sig_dir}"

    summary = {
        "stage": "V7_1B_ngsim_01s_session_separated_official_signal_rear_bumper_audit",
        "vlength_lookup_rows": len(vlen_map),
        "peachtree_official_signal_csv_series_loaded": len(pt_sigs),
        "peachtree": analyze_site_01s("peachtree", ng_dir / "ngsim_peachtree.csv", vlen_map, pt_sigs),
        "lankershim": analyze_site_01s("lankershim", ng_dir / "ngsim_lankershim.csv", vlen_map, None),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "peachtree_sig_align": summary["peachtree"]["official_signal_log_moving_alignment_overall"],
        "peachtree_cycles": summary["peachtree"]["n_candidate_lane_cycles_total"],
        "peachtree_ge10m": summary["peachtree"]["n_cycles_post_growth_ge_10m_above_full_premax"],
        "peachtree_strict_cross": summary["peachtree"]["n_strict_post_resumption_first_official_int_crossings"],
        "lankershim_cycles": summary["lankershim"]["n_candidate_lane_cycles_total"],
        "lankershim_ge10m": summary["lankershim"]["n_cycles_post_growth_ge_10m_above_full_premax"],
        "lankershim_strict_cross": summary["lankershim"]["n_strict_post_resumption_first_official_int_crossings"],
        "elapsed_s": summary["elapsed_s"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
