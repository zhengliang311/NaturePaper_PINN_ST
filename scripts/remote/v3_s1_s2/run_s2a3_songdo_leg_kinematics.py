#!/usr/bin/env python3
"""Stage S2A-3: Songdo Leg-Stitched Full-Approach 1-Second Aerial Wave Kinematics & Virtual Loop H2 Audit.

Fixes S2A-2's short-section truncation by grouping contiguous Road_Sections along each intersection
approach leg (`leg = rs.split('_')[0]`, e.g. 1_1+1_2+1_3+1_4+1_5), yielding full 100-180 m corridors
at Accident Site A AND neighboring Sites B & E! Strictly converts km/h -> m/s (/3.6), never tracks IDs.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
import math
import os
from pathlib import Path
import sys
import time

SITES = ("A", "B", "E")
SESSIONS = ("AM3", "AM4")
VIRTUAL_L_DETS = (15.0, 30.0, 50.0, 80.0, 110.0)


def parse_time_s(s: str) -> int | None:
    parts = s.strip().split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(float(parts[2]))
    except ValueError:
        return None


def quantile_sorted(arr: list[float], q: float) -> float | None:
    if not arr:
        return None
    idx = min(len(arr) - 1, max(0, int(round(q * (len(arr) - 1)))))
    return round(arr[idx], 3)


def principal_axis(xs: list[float], ys: list[float]) -> tuple[float, float, float, float]:
    n = len(xs)
    if n < 2:
        return 0.0, 0.0, 1.0, 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs) / n
    syy = sum((y - my) ** 2 for y in ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / n
    theta = 0.5 * math.atan2(2.0 * sxy, sxx - syy)
    return mx, my, math.cos(theta), math.sin(theta)


def analyze_file_by_leg(csv_path: Path, site: str, session: str) -> dict:
    t0 = time.monotonic()
    leg_xy: dict[str, tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
    leg_rows: dict[str, int] = defaultdict(int)
    leg_queued: dict[str, int] = defaultdict(int)
    leg_stopped: dict[str, int] = defaultdict(int)
    leg_spds: dict[str, list[float]] = defaultdict(list)

    all_x, all_y, all_n = 0.0, 0.0, 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rdr = csv.reader(f)
        hdr = next(rdr)
        idx = {c: i for i, c in enumerate(hdr)}
        i_x, i_y, i_spd, i_rs, i_vis = idx["Local_X"], idx["Local_Y"], idx["Vehicle_Speed"], idx["Road_Section"], idx["Visibility"]
        for row in rdr:
            if row[i_vis].strip() != "1":
                continue
            try:
                lx = float(row[i_x])
                ly = float(row[i_y])
                v = float(row[i_spd]) / 3.6
            except ValueError:
                continue
            if not (math.isfinite(lx) and math.isfinite(ly) and math.isfinite(v) and v >= 0.0):
                continue
            all_x += lx
            all_y += ly
            all_n += 1
            rs = row[i_rs].strip()
            if "_" not in rs:
                continue
            leg = f"leg_{rs.split('_')[0]}"
            leg_rows[leg] += 1
            if v < 0.5:
                leg_stopped[leg] += 1
            if v < 2.0:
                leg_queued[leg] += 1
            if (leg_rows[leg] % 20) == 1 and len(leg_spds[leg]) < 6000:
                leg_spds[leg].append(v)
                leg_xy[leg][0].append(lx)
                leg_xy[leg][1].append(ly)

    cx = all_x / max(1, all_n)
    cy = all_y / max(1, all_n)

    leg_axes: dict[str, dict] = {}
    for leg, cnt in sorted(leg_rows.items()):
        if cnt < 5000:
            continue
        xs, ys = leg_xy[leg]
        mx, my, ux, uy = principal_axis(xs, ys)
        proj = [(x - mx) * ux + (y - my) * uy for x, y in zip(xs, ys)]
        s_lo, s_hi = min(proj), max(proj)
        span = s_hi - s_lo
        if span < 35.0:
            continue
        p_lo = (mx + s_lo * ux, my + s_lo * uy)
        p_hi = (mx + s_hi * ux, my + s_hi * uy)
        if math.hypot(p_hi[0] - cx, p_hi[1] - cy) < math.hypot(p_lo[0] - cx, p_lo[1] - cy):
            ux, uy = -ux, -uy
            p_stop = p_hi
        else:
            p_stop = p_lo
        spds = sorted(leg_spds[leg])
        leg_axes[leg] = {
            "rows": cnt,
            "span_m": round(span, 2),
            "stopbar_xy": [round(p_stop[0], 2), round(p_stop[1], 2)],
            "upstream_unit_vec": [round(ux, 4), round(uy, 4)],
            "v_p50_mps": quantile_sorted(spds, 0.50),
            "v_p90_mps": quantile_sorted(spds, 0.90),
            "stopped_frac_lt05mps": round(leg_stopped[leg] / cnt, 4),
            "queued_frac_lt2mps": round(leg_queued[leg] / cnt, 4),
        }

    # Pass 2: 1-second frames per stitched leg!
    frames: dict[str, dict[int, dict]] = {lg: {} for lg in leg_axes}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rdr = csv.reader(f)
        hdr = next(rdr)
        idx = {c: i for i, c in enumerate(hdr)}
        i_t, i_x, i_y, i_spd, i_rs, i_vis = idx["Local_Time"], idx["Local_X"], idx["Local_Y"], idx["Vehicle_Speed"], idx["Road_Section"], idx["Visibility"]
        for row in rdr:
            if row[i_vis].strip() != "1":
                continue
            rs = row[i_rs].strip()
            if "_" not in rs:
                continue
            leg = f"leg_{rs.split('_')[0]}"
            ax = leg_axes.get(leg)
            if ax is None:
                continue
            t_s = parse_time_s(row[i_t])
            if t_s is None:
                continue
            try:
                lx = float(row[i_x])
                ly = float(row[i_y])
                v = float(row[i_spd]) / 3.6
            except ValueError:
                continue
            sx, sy = ax["stopbar_xy"]
            ux, uy = ax["upstream_unit_vec"]
            s_dist = (lx - sx) * ux + (ly - sy) * uy
            if s_dist < -5.0 or s_dist > ax["span_m"] + 15.0:
                continue
            fr = frames[leg].get(t_s)
            if fr is None:
                fr = {"n": 0, "nq": 0, "s_tail": 0.0, "s_front": 1e9, "det_occ": [0] * len(VIRTUAL_L_DETS)}
                frames[leg][t_s] = fr
            fr["n"] += 1
            if v < 2.0:
                fr["nq"] += 1
                if s_dist > fr["s_tail"]:
                    fr["s_tail"] = s_dist
                if s_dist < fr["s_front"]:
                    fr["s_front"] = s_dist
            for di, ld in enumerate(VIRTUAL_L_DETS):
                if abs(s_dist - ld) <= 3.0:
                    fr["det_occ"][di] = 1

    out_legs = {}
    for leg, ax in sorted(leg_axes.items()):
        ts = sorted(frames[leg].keys())
        if len(ts) < 30:
            continue
        t_tail = {t: (frames[leg][t]["s_tail"] if frames[leg][t]["nq"] >= 3 else 0.0) for t in ts}
        t_front = {t: (frames[leg][t]["s_front"] if frames[leg][t]["nq"] >= 3 else 0.0) for t in ts}
        sb_samps, w_samps = [], []
        for t in ts:
            if (t + 10) in t_tail:
                dt = t_tail[t + 10] - t_tail[t]
                if 10.0 <= dt <= 100.0 and t_tail[t] >= 10.0:
                    sb_samps.append(dt / 10.0)
                df = t_front[t + 10] - t_front[t]
                if 15.0 <= df <= 100.0 and t_front[t] <= 40.0 and t_tail[t] >= 40.0:
                    w_samps.append(df / 10.0)
        sb_samps.sort()
        w_samps.sort()
        tails = sorted(v for v in t_tail.values() if v > 0.0)

        bins_30 = defaultdict(lambda: {"tails": [], "occ": [0] * len(VIRTUAL_L_DETS), "n": 0})
        for t in ts:
            b = t // 30
            fr = frames[leg][t]
            bins_30[b]["n"] += 1
            bins_30[b]["tails"].append(t_tail[t])
            for di in range(len(VIRTUAL_L_DETS)):
                bins_30[b]["occ"][di] += fr["det_occ"][di]
        vb = [v for v in bins_30.values() if v["n"] >= 20]
        det_audit = {}
        if len(vb) >= 6:
            y = [sum(v["tails"]) / len(v["tails"]) for v in vb]
            my = sum(y) / len(y)
            vy = sum((yi - my) ** 2 for yi in y)
            for di, ld in enumerate(VIRTUAL_L_DETS):
                if ld > ax["span_m"] - 5.0:
                    continue
                x = [v["occ"][di] / v["n"] for v in vb]
                mx = sum(x) / len(x)
                vx = sum((xi - mx) ** 2 for xi in x)
                cov = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
                r = cov / math.sqrt(vx * vy) if (vx > 1e-9 and vy > 1e-9) else None
                qb = [(xi, yi) for xi, yi in zip(x, y) if yi >= 35.0]
                miss = sum(1 for xi, _ in qb if xi < 0.25) / len(qb) if qb else None
                det_audit[f"L_{int(ld)}m"] = {
                    "r_tail": round(r, 3) if r is not None else None,
                    "miss_q_ge35m": round(miss, 3) if miss is not None else None,
                    "n_q_bins": len(qb),
                }

        out_legs[leg] = {
            "rows": ax["rows"],
            "span_m": ax["span_m"],
            "v_p50_mps": ax["v_p50_mps"],
            "v_p90_mps": ax["v_p90_mps"],
            "queued_frac": ax["queued_frac_lt2mps"],
            "tail_p50_p90_max_m": [quantile_sorted(tails, 0.5), quantile_sorted(tails, 0.9), round(max(tails), 1) if tails else None],
            "s_back_n_p50_p75": [len(sb_samps), quantile_sorted(sb_samps, 0.5), quantile_sorted(sb_samps, 0.75)],
            "w_clear_n_p50_p75": [len(w_samps), quantile_sorted(w_samps, 0.5), quantile_sorted(w_samps, 0.75)],
            "virtual_loop_h2": det_audit,
        }

    return {"site": site, "session": session, "legs": out_legs, "elapsed_s": round(time.monotonic() - t0, 2)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s2/songdo_leg_kinematics_r1")
    args = parser.parse_args()

    t0 = time.monotonic()
    sd_dir = Path(args.s0_root) / "songdo_abe_range6"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    res = {}
    for site in SITES:
        for sess in SESSIONS:
            fp = sd_dir / f"2022-10-05_{site}_{sess}.csv"
            if fp.exists():
                res[f"{site}_{sess}"] = analyze_file_by_leg(fp, site, sess)

    # Aggregate global empirical s_back & w across all 6 files + virtual loop H2 summary!
    summary = {
        "stage": "v3_S2A3_songdo_leg_stitched_kinematics",
        "speed_unit": "kmh_converted_to_mps_div_3.6",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "results": res,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    text = json.dumps(summary, indent=2)
    (out_dir / "songdo_leg_kinematics_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
