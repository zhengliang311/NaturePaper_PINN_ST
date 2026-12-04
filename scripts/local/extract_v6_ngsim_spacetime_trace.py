#!/usr/bin/env python3
"""Extract exact 0.5-s continuous physical space-time trajectory (tail x_tail(t) & release front x_front(t))
from USDOT NGSIM Lankershim Blvd (Los Angeles) & Peachtree St (Atlanta) for Fig. 1 physical verification,
plus multi-aggregation-bin (10s, 30s, 60s, 300s) virtual point-detector vs physical-tail misclassification audit!"""

from __future__ import annotations

from collections import defaultdict
import csv
import json
from pathlib import Path

import numpy as np

FT_TO_M = 0.3048
DATA_DIR = Path("artifacts/local_data/ngsim_v6")
OUT_PATH = Path("artifacts/remote_evidence/v6_audit_20261204/v6_r1c_ngsim_spacetime_and_misclass.json")


def analyze_file(csv_path: Path, loc: str) -> dict:
    veh_prev: dict[tuple[str, str], tuple[int, float]] = {}
    dir_dy: dict[str, float] = defaultdict(float)
    sec_bounds: dict[tuple[str, str], list[float]] = {}
    frames: dict[tuple[str, str], dict[int, list[tuple[float, float]]]] = defaultdict(lambda: defaultdict(list))

    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for idx_r, r in enumerate(csv.DictReader(f)):
            sec = (r.get("section_id") or "").strip()
            direc = (r.get("direction") or "").strip()
            mov = (r.get("movement") or "1").strip()
            if not sec or sec == "0" or direc not in ("2", "4") or mov != "1":
                continue
            try:
                gt_ms = int(float(r["global_time"]))
                ly_m = float(r["local_y"]) * FT_TO_M
                v_mps = float(r["v_vel"]) * FT_TO_M
            except (ValueError, KeyError):
                continue
            vid = r["vehicle_id"].strip()
            if (idx_r % 10) == 0:
                pk = (vid, direc)
                if pk in veh_prev and 0 < (gt_ms - veh_prev[pk][0]) <= 2000:
                    dir_dy[direc] += (ly_m - veh_prev[pk][1])
                veh_prev[pk] = (gt_ms, ly_m)
            if (gt_ms % 500) != 0:
                continue
            k = (sec, direc)
            if k not in sec_bounds:
                sec_bounds[k] = [ly_m, ly_m]
            else:
                if ly_m < sec_bounds[k][0]:
                    sec_bounds[k][0] = ly_m
                if ly_m > sec_bounds[k][1]:
                    sec_bounds[k][1] = ly_m
            frames[k][gt_ms // 500].append((ly_m, v_mps))

    dir_sign = {d: (1.0 if dir_dy[d] >= 0 else -1.0) for d in ("2", "4")}

    # Multi-aggregation-bin (10s, 30s, 60s, 300s) point-detector vs physical queue-tail misclassification
    agg_bins_s = (10, 30, 60, 300)
    det_offsets = (15.0, 30.0, 50.0)
    misclass_counts = {(a, ld): {"tp": 0, "fp": 0, "fn": 0, "tn": 0} for a in agg_bins_s for ld in det_offsets}
    best_traces = []

    for (sec, direc), fr_map in sorted(frames.items()):
        if len(fr_map) < 400:
            continue
        y_lo, y_hi = sec_bounds[(sec, direc)]
        L_m = y_hi - y_lo
        if L_m < 65.0:
            continue
        sgn = dir_sign[direc]
        ts_all = sorted(fr_map.keys())
        chunks, cur = [], [ts_all[0]]
        for t in ts_all[1:]:
            if t - cur[-1] > 20:
                if len(cur) >= 300:
                    chunks.append((cur[0], cur[-1]))
                cur = [t]
            else:
                cur.append(t)
        if len(cur) >= 300:
            chunks.append((cur[0], cur[-1]))

        reach_thresh = max(L_m - 20.0, 0.80 * L_m)
        for c0, c1 in chunks:
            n_st = c1 - c0 + 1
            stop_occ = np.zeros(n_st, dtype=np.float32)
            stop_mov = np.zeros(n_st, dtype=np.float32)
            tail = np.zeros(n_st, dtype=np.float32)
            front = np.zeros(n_st, dtype=np.float32)
            det_ts = {ld: np.zeros(n_st, dtype=np.float32) for ld in det_offsets}

            for i in range(n_st):
                pts = fr_map.get(c0 + i)
                if not pts:
                    continue
                qds = []
                for ly, v in pts:
                    d_up = (y_hi - ly) if sgn > 0 else (ly - y_lo)
                    if not (0.0 <= d_up <= L_m):
                        continue
                    if d_up <= 25.0:
                        if v < 1.5:
                            stop_occ[i] += 1.0
                        elif v > 2.5:
                            stop_mov[i] += 1.0
                    if v < 2.0:
                        qds.append(d_up)
                    for ld in det_offsets:
                        if abs(d_up - ld) <= 3.0:
                            det_ts[ld][i] = 1.0
                if qds:
                    qds.sort()
                    if qds[0] <= 30.0:
                        ce = qds[0]
                        for d in qds[1:]:
                            if d - ce <= 20.0:
                                ce = d
                            else:
                                break
                        tail[i], front[i] = ce, qds[0]
                    else:
                        ce, cnt = qds[0], 1
                        for d in qds[1:]:
                            if d - ce <= 20.0:
                                ce = d
                                cnt += 1
                            else:
                                break
                        if cnt >= 3:
                            tail[i], front[i] = ce, qds[0]

            for agg in agg_bins_s:
                w = agg * 2  # 0.5s steps
                for b0 in range(0, n_st - w + 1, w):
                    true_sp = bool(np.max(tail[b0 : b0 + w]) >= reach_thresh)
                    for ld in det_offsets:
                        if ld > L_m - 10.0:
                            continue
                        hit = bool(np.mean(det_ts[ld][b0 : b0 + w]) >= 0.35)
                        ck = (agg, ld)
                        if true_sp and hit:
                            misclass_counts[ck]["tp"] += 1
                        elif (not true_sp) and hit:
                            misclass_counts[ck]["fp"] += 1
                        elif true_sp and (not hit):
                            misclass_counts[ck]["fn"] += 1
                        else:
                            misclass_counts[ck]["tn"] += 1

            # Capture continuous space-time trace for any episode with strong post-reopening physical queue growth!
            blocked = (stop_occ >= 1.0) & (stop_mov == 0.0)
            i = 0
            while i < n_st:
                if blocked[i]:
                    i0 = i
                    while i < n_st and (blocked[i] or (i + 1 < n_st and blocked[i + 1])):
                        i += 1
                    ic = i
                    dur = (ic - i0) * 0.5
                    if 15.0 <= dur <= 180.0 and ic + 60 < n_st and i0 >= 10:
                        t_c_tail = float(np.max(tail[max(i0, ic - 2) : ic + 1]))
                        post_end = min(n_st, ic + int(min(120, 2 * (ic - i0))))
                        max_post = float(np.max(tail[ic:post_end])) if post_end > ic else t_c_tail
                        pg = max(0.0, max_post - t_c_tail)
                        first_post_reach = (t_c_tail < reach_thresh) and (max_post >= reach_thresh)
                        if first_post_reach or pg >= 25.0:
                            w_lo = max(0, i0 - 10)
                            w_hi = min(n_st, post_end + 10)
                            best_traces.append({
                                "location": loc, "section": sec, "dir": direc, "L_m": round(L_m, 1),
                                "reach_thresh_m": round(reach_thresh, 1),
                                "dur_s": round(dur, 1), "tail_at_reopen_m": round(t_c_tail, 1),
                                "max_tail_post_m": round(max_post, 1), "post_growth_m": round(pg, 1),
                                "first_reach_post_reopen": first_post_reach,
                                "t_rel_to_reopen_s": [round((k - ic) * 0.5, 1) for k in range(w_lo, w_hi)],
                                "tail_m": [round(float(tail[k]), 1) for k in range(w_lo, w_hi)],
                                "front_clear_m": [round(float(front[k]), 1) for k in range(w_lo, w_hi)],
                            })
                else:
                    i += 1

    misclass_summary = {}
    for (agg, ld), c in sorted(misclass_counts.items()):
        tot = c["tp"] + c["fp"] + c["fn"] + c["tn"]
        pos = c["tp"] + c["fn"]
        neg = c["tn"] + c["fp"]
        misclass_summary[f"bin_{agg}s_det_{int(ld)}m"] = {
            "agg_s": agg, "det_m": ld, "n_bins": tot, "n_true_spill": pos,
            "fnr": round(c["fn"] / max(1, pos), 4),
            "fpr": round(c["fp"] / max(1, neg), 4),
            "misclass_rate": round((c["fp"] + c["fn"]) / max(1, tot), 4),
            "precision": round(c["tp"] / max(1, c["tp"] + c["fp"]), 4),
            "recall": round(c["tp"] / max(1, pos), 4),
        }

    best_traces.sort(key=lambda x: (int(x["first_reach_post_reopen"]), x["post_growth_m"]), reverse=True)
    return {"misclass_by_agg_and_offset": misclass_summary, "top_post_reopening_traces": best_traces[:6]}


def main() -> int:
    out = {
        "peachtree": analyze_file(DATA_DIR / "ngsim_peachtree.csv", "peachtree"),
        "lankershim": analyze_file(DATA_DIR / "ngsim_lankershim.csv", "lankershim"),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"SAVED {OUT_PATH}")
    for loc in ("peachtree", "lankershim"):
        tr = out[loc]["top_post_reopening_traces"]
        print(f"=== {loc}: {len(tr)} top traces ===")
        for t in tr[:3]:
            print(f"  sec={t['section']} dir={t['dir']} L={t['L_m']}m dur={t['dur_s']}s tail@tc={t['tail_at_reopen_m']}m -> max={t['max_tail_post_m']}m (+{t['post_growth_m']}m) reach_post={t['first_reach_post_reopen']}")
        for k in ("bin_10s_det_30m", "bin_60s_det_30m", "bin_300s_det_30m"):
            m = out[loc]["misclass_by_agg_and_offset"][k]
            print(f"  {k}: n={m['n_bins']} spill={m['n_true_spill']} fpr={m['fpr']} fnr={m['fnr']} misclass={m['misclass_rate']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
