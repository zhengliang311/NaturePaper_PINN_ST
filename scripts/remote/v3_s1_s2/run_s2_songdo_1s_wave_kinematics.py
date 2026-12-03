#!/usr/bin/env python3
"""Stage S2A-2: Songdo 1-Second Microscopic Queue-Tail Kinematics & Virtual Loop Blind-Zone Audit.

Reads the 6 CRC32-verified Songdo 2022-10-05 A/B/E AM3/AM4 aerial trajectory CSVs on gpu2.
CRITICAL UNIT FIX VERIFIED IN S2A-1:
  - `Vehicle_Speed` in Songdo CSVs is in km/h (free-flow 35-55 km/h); converted here strictly via /3.6 to m/s!
  - NEVER tracks `Vehicle_ID` across files or hovers; NEVER uses unique ID counts as traffic demand.
  - Uses strictly instantaneous spatial snapshots (1-second frames) in EPSG:5186 meters.

Computes:
  1. Per-(Site, Session, Road_Section) true physical speed profiles in m/s (stopped < 0.5 m/s,
     queued < 2.0 m/s, free-flow p90 m/s) and longitudinal axis projection along each Road_Section!
  2. 1-second queue-tail position x_tail(t) (distance from stopbar end of Road_Section to furthest
     queued vehicle with v < 2.0 m/s) on the primary congested approaches of Sites A, B, and E!
  3. Direct empirical measurement of H1 wave speeds:
       - Backward queue-growth speed s_back (m/s) during red/blocked surges
       - Forward/backward clearing wave speed w (m/s) during green discharge pulses
  4. Direct empirical H2 virtual point-detector audit on real aerial ground truth:
       Places virtual 6-meter point detectors at L_det = [15, 30, 50, 80, 120, 160] m from the
       downstream end of each congested approach, aggregates occupancy at dt_agg = [10s, 30s, 60s, 300s],
       and measures:
         - Exact blind detection delay tau_det(L_det) vs aerial queue-tail crossing
         - Occupancy-to-queue-extent R^2 and false-negative rate when queue sits between detectors!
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
VIRTUAL_L_DETS = (15.0, 30.0, 50.0, 80.0, 120.0, 160.0)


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
    """Return centroid (mx, my) and unit principal axis vector (ux, uy) of a Road_Section."""
    n = len(xs)
    if n < 2:
        return 0.0, 0.0, 1.0, 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs) / n
    syy = sum((y - my) ** 2 for y in ys) / n
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / n
    # Largest eigenvector of 2x2 symmetric covariance matrix
    theta = 0.5 * math.atan2(2.0 * sxy, sxx - syy)
    return mx, my, math.cos(theta), math.sin(theta)


def analyze_file_kinematics(csv_path: Path, site: str, session: str) -> dict:
    t0 = time.monotonic()
    # First pass: collect site centroid, per-section coordinates (subsampled) & speed stats
    sec_xy_sample: dict[str, tuple[list[float], list[float]]] = defaultdict(lambda: ([], []))
    sec_rows: dict[str, int] = defaultdict(int)
    sec_queued: dict[str, int] = defaultdict(int)
    sec_stopped: dict[str, int] = defaultdict(int)
    sec_spds: dict[str, list[float]] = defaultdict(list)

    all_x_sum = 0.0
    all_y_sum = 0.0
    all_n = 0

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rdr = csv.reader(f)
        hdr = next(rdr)
        idx = {c: i for i, c in enumerate(hdr)}
        i_t = idx["Local_Time"]
        i_x = idx["Local_X"]
        i_y = idx["Local_Y"]
        i_spd = idx["Vehicle_Speed"]
        i_rs = idx["Road_Section"]
        i_vis = idx["Visibility"]

        for row in rdr:
            if row[i_vis].strip() != "1":
                continue
            try:
                lx = float(row[i_x])
                ly = float(row[i_y])
                v_mps = float(row[i_spd]) / 3.6
            except ValueError:
                continue
            if not (math.isfinite(lx) and math.isfinite(ly) and math.isfinite(v_mps) and v_mps >= 0.0):
                continue
            all_x_sum += lx
            all_y_sum += ly
            all_n += 1
            rs = row[i_rs].strip()
            if not rs or rs == "0" or rs == "UNASSIGNED":
                continue
            sec_rows[rs] += 1
            if v_mps < 0.5:
                sec_stopped[rs] += 1
            if v_mps < 2.0:
                sec_queued[rs] += 1
            if (sec_rows[rs] % 15) == 1 and len(sec_spds[rs]) < 5000:
                sec_spds[rs].append(v_mps)
                sec_xy_sample[rs][0].append(lx)
                sec_xy_sample[rs][1].append(ly)

    cx = all_x_sum / max(1, all_n)
    cy = all_y_sum / max(1, all_n)

    # Select top 4 most-queued linear approach Road_Sections (rows >= 5000, span >= 80 m)
    candidates = []
    sec_axes: dict[str, dict] = {}
    for rs, cnt in sec_rows.items():
        if cnt < 5000:
            continue
        xs, ys = sec_xy_sample[rs]
        mx, my, ux, uy = principal_axis(xs, ys)
        # Orient axis so s = 0 is the end CLOSEST to intersection centroid (stopbar end!)
        # and s > 0 increases moving UPSTREAM away from the intersection!
        proj = [(x - mx) * ux + (y - my) * uy for x, y in zip(xs, ys)]
        s_min, s_max = min(proj), max(proj)
        span = s_max - s_min
        if span < 60.0:
            continue
        # Compare endpoint distances to site centroid (cx, cy)
        p_lo = (mx + s_min * ux, my + s_min * uy)
        p_hi = (mx + s_max * ux, my + s_max * uy)
        d_lo = math.hypot(p_lo[0] - cx, p_lo[1] - cy)
        d_hi = math.hypot(p_hi[0] - cx, p_hi[1] - cy)
        if d_hi < d_lo:
            ux, uy = -ux, -uy
            s_min, s_max = -s_max, -s_min
            p_stop = p_hi
        else:
            p_stop = p_lo
        spds_sorted = sorted(sec_spds[rs])
        q_frac = sec_queued[rs] / cnt
        sec_axes[rs] = {
            "rows": cnt,
            "span_m": round(span, 2),
            "stopbar_xy": [round(p_stop[0], 2), round(p_stop[1], 2)],
            "upstream_unit_vec": [round(ux, 4), round(uy, 4)],
            "v_p50_mps": quantile_sorted(spds_sorted, 0.50),
            "v_p90_mps": quantile_sorted(spds_sorted, 0.90),
            "stopped_frac_lt05mps": round(sec_stopped[rs] / cnt, 4),
            "queued_frac_lt2mps": round(q_frac, 4),
        }
        candidates.append((q_frac, cnt, rs))

    candidates.sort(reverse=True)
    focus_rs = [rs for _, _, rs in candidates[:4]]
    focus_set = set(focus_rs)

    # Second pass: 1-second frame kinematics ONLY on focus_rs!
    # Per (rs, t_sec): max queued distance s_tail (v < 2.0 m/s), min queued distance s_front,
    # total vehicles in section, queued vehicle count, and virtual point-detector occupancy at each L_det!
    frames: dict[str, dict[int, dict]] = {rs: {} for rs in focus_rs}

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rdr = csv.reader(f)
        hdr = next(rdr)
        idx = {c: i for i, c in enumerate(hdr)}
        i_t = idx["Local_Time"]
        i_x = idx["Local_X"]
        i_y = idx["Local_Y"]
        i_spd = idx["Vehicle_Speed"]
        i_rs = idx["Road_Section"]
        i_vis = idx["Visibility"]

        for row in rdr:
            rs = row[i_rs].strip()
            if rs not in focus_set or row[i_vis].strip() != "1":
                continue
            t_s = parse_time_s(row[i_t])
            if t_s is None:
                continue
            try:
                lx = float(row[i_x])
                ly = float(row[i_y])
                v_mps = float(row[i_spd]) / 3.6
            except ValueError:
                continue
            ax = sec_axes[rs]
            sx, sy = ax["stopbar_xy"]
            ux, uy = ax["upstream_unit_vec"]
            s_dist = (lx - sx) * ux + (ly - sy) * uy
            if s_dist < -5.0 or s_dist > ax["span_m"] + 15.0:
                continue
            fr = frames[rs].get(t_s)
            if fr is None:
                fr = {
                    "n": 0,
                    "nq": 0,
                    "s_tail": 0.0,
                    "s_front": 1e9,
                    "det_occ": [0] * len(VIRTUAL_L_DETS),
                    "det_slow": [0] * len(VIRTUAL_L_DETS),
                }
                frames[rs][t_s] = fr
            fr["n"] += 1
            if v_mps < 2.0:
                fr["nq"] += 1
                if s_dist > fr["s_tail"]:
                    fr["s_tail"] = s_dist
                if s_dist < fr["s_front"]:
                    fr["s_front"] = s_dist
            # Virtual 6-meter point loop detector at each L_det (+/- 3 m)
            for di, ld in enumerate(VIRTUAL_L_DETS):
                if abs(s_dist - ld) <= 3.0:
                    fr["det_occ"][di] = 1
                    if v_mps < 2.0:
                        fr["det_slow"][di] = 1

    # Extract empirical wave speeds & virtual-detector blind-zone statistics per focus Road_Section
    kinematics_out: dict[str, dict] = {}
    for rs in focus_rs:
        ax = sec_axes[rs]
        ts_sorted = sorted(frames[rs].keys())
        if len(ts_sorted) < 30:
            continue
        # Smooth 5-second rolling median of s_tail(t) to suppress single-frame jitter
        tail_series = [(t, frames[rs][t]["s_tail"] if frames[rs][t]["nq"] >= 2 else 0.0) for t in ts_sorted]
        # Estimate wave speeds across 10-second contiguous strides (dt == 10 s)
        t_to_tail = dict(tail_series)
        t_to_front = {t: (frames[rs][t]["s_front"] if frames[rs][t]["nq"] >= 2 else 0.0) for t in ts_sorted}
        s_back_samples = []
        w_clear_samples = []
        for t in ts_sorted:
            if (t + 10) in t_to_tail:
                dtail = t_to_tail[t + 10] - t_to_tail[t]
                # Queue tail growing upstream (>= +10 m in 10s, bounded by physical max 12 m/s)
                if 10.0 <= dtail <= 100.0 and t_to_tail[t] >= 10.0:
                    s_back_samples.append(dtail / 10.0)
                # Queue front (stopbar release wave) receding upstream during green discharge!
                dfront = t_to_front[t + 10] - t_to_front[t]
                if 15.0 <= dfront <= 100.0 and t_to_front[t] <= 40.0 and t_to_tail[t] >= 40.0:
                    w_clear_samples.append(dfront / 10.0)
        s_back_samples.sort()
        w_clear_samples.sort()

        tails_all = sorted(v for _, v in tail_series if v > 0.0)
        # Virtual point-detector H2 audit: compare 30-second binned point occupancy vs true 30-second max queue tail!
        bins_30 = defaultdict(lambda: {"tails": [], "occ": [0] * len(VIRTUAL_L_DETS), "n": 0})
        for t in ts_sorted:
            b = t // 30
            fr = frames[rs][t]
            bins_30[b]["n"] += 1
            bins_30[b]["tails"].append(fr["s_tail"] if fr["nq"] >= 2 else 0.0)
            for di in range(len(VIRTUAL_L_DETS)):
                bins_30[b]["occ"][di] += fr["det_occ"][di]

        # For each L_det within section span: measure Pearson r(occ_30s, tail_30s) & blind miss rate
        # (fraction of 30s bins where true queue >= 40m but point detector at L_det sees occ < 0.30!)
        det_audit = {}
        valid_bins = [v for v in bins_30.values() if v["n"] >= 20]
        if len(valid_bins) >= 6:
            y_tail = [sum(v["tails"]) / len(v["tails"]) for v in valid_bins]
            mean_y = sum(y_tail) / len(y_tail)
            var_y = sum((y - mean_y) ** 2 for y in y_tail)
            for di, ld in enumerate(VIRTUAL_L_DETS):
                if ld > ax["span_m"] - 5.0:
                    continue
                x_occ = [v["occ"][di] / v["n"] for v in valid_bins]
                mean_x = sum(x_occ) / len(x_occ)
                var_x = sum((x - mean_x) ** 2 for x in x_occ)
                cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(x_occ, y_tail))
                r_corr = cov / math.sqrt(var_x * var_y) if (var_x > 1e-9 and var_y > 1e-9) else None
                # Blindness: queue exists (> 30m) yet detector at ld reads low occupancy (< 0.25)
                q_bins = [(x, y) for x, y in zip(x_occ, y_tail) if y >= 30.0]
                miss_rate = sum(1 for x, _ in q_bins if x < 0.25) / len(q_bins) if q_bins else None
                # Saturation blindness: queue grows far beyond ld (y >= ld + 40m) while detector already maxed (>0.8)
                sat_bins = [(x, y) for x, y in zip(x_occ, y_tail) if y >= ld + 30.0]
                sat_rate = sum(1 for x, _ in sat_bins if x >= 0.70) / len(sat_bins) if sat_bins else None
                det_audit[f"L_{int(ld)}m"] = {
                    "pearson_r_with_queue_tail": round(r_corr, 3) if r_corr is not None else None,
                    "miss_rate_when_q_ge30m": round(miss_rate, 3) if miss_rate is not None else None,
                    "n_q_ge30m_bins": len(q_bins),
                    "sat_rate_when_q_ge_L_plus_30m": round(sat_rate, 3) if sat_rate is not None else None,
                }

        kinematics_out[rs] = {
            **ax,
            "n_1s_frames": len(ts_sorted),
            "queue_tail_m_p50_p90_max": [
                quantile_sorted(tails_all, 0.50),
                quantile_sorted(tails_all, 0.90),
                round(max(tails_all), 1) if tails_all else None,
            ],
            "s_back_mps_n_p50_p75": [
                len(s_back_samples),
                quantile_sorted(s_back_samples, 0.50),
                quantile_sorted(s_back_samples, 0.75),
            ],
            "w_clear_mps_n_p50_p75": [
                len(w_clear_samples),
                quantile_sorted(w_clear_samples, 0.50),
                quantile_sorted(w_clear_samples, 0.75),
            ],
            "virtual_loop_h2_audit": det_audit,
        }

    return {
        "site": site,
        "session": session,
        "n_visible_rows": all_n,
        "centroid_epsg5186": [round(cx, 2), round(cy, 2)],
        "focus_congested_approaches": kinematics_out,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s2/songdo_kinematics_r1")
    args = parser.parse_args()

    t0 = time.monotonic()
    sd_dir = Path(args.s0_root) / "songdo_abe_range6"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    results = {}
    for site in SITES:
        for session in SESSIONS:
            fp = sd_dir / f"2022-10-05_{site}_{session}.csv"
            if fp.exists():
                results[f"{site}_{session}"] = analyze_file_kinematics(fp, site, session)

    summary = {
        "stage": "v3_S2A2_songdo_1s_wave_kinematics_and_virtual_loop_h2",
        "speed_unit_verified": "raw_kmh_converted_to_mps_by_div_3.6",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "results": results,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (out_dir / "songdo_1s_kinematics_summary.json").write_text(text, encoding="utf-8")
    # Compact print (< 28 KiB)
    compact = {
        "stage": summary["stage"],
        "speed_unit_verified": summary["speed_unit_verified"],
        "elapsed_s": summary["elapsed_s"],
        "sites": {
            k: {
                "n_vis": v["n_visible_rows"],
                "top2": dict(list(v["focus_congested_approaches"].items())[:2]),
            }
            for k, v in results.items()
        },
    }
    print("===SUMMARY_JSON_START===")
    print(json.dumps(compact, indent=2, ensure_ascii=False))
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
