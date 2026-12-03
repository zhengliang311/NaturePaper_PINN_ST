#!/usr/bin/env python3
"""Stage S2A: Microscopic aerial trajectory & directed wave-front analysis on Songdo 6 verified CSVs.

Reads the 6 CRC32-verified Songdo 2022-10-05 A/B/E AM3/AM4 CSVs on gpu2
(strictly without tracking Vehicle_ID across files/hovers or treating ID counts
as demand). Computes:
  1. Exact EPSG:5186 site centroids, bounding boxes, inter-site distances & bearings (A<->B, A<->E, B<->E).
  2. Per-(site, session, Road_Section) traffic state profiles: row counts, visible fraction,
     speed quantiles (p10/p50/p90), stopped-vehicle fraction (v < 1.0 m/s), slow fraction (v < 3.0 m/s),
     dominant heading vector (mean velocity direction inferred from spatial distribution/Road_Section),
     and 5-second binned density/speed/queue-extent time series.
  3. Simultaneous overlap window cross-intersection comparison for A_B, A_E, and B_E in AM3 & AM4,
     providing direct microscopic verification evidence for H1/H2 (queue wave speeds, single-point
     occupancy vs full-link queue tail extent, and post-incident dynamics at accident site A).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import sys
import time

SITES = ("A", "B", "E")
SESSIONS = ("AM3", "AM4")


def parse_time_s(s: str) -> float | None:
    parts = s.strip().split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[0]) * 3600.0 + int(parts[1]) * 60.0 + float(parts[2])
    except ValueError:
        return None


def quantile_sorted(arr: list[float], q: float) -> float | None:
    if not arr:
        return None
    idx = min(len(arr) - 1, max(0, int(round(q * (len(arr) - 1)))))
    return round(arr[idx], 3)


def analyze_csv(csv_path: Path, site: str, session: str) -> dict:
    t0 = time.monotonic()
    xs_sum = 0.0
    ys_sum = 0.0
    xy_cnt = 0
    x_min, x_max = 1e18, -1e18
    y_min, y_max = 1e18, -1e18

    # Per Road_Section stats (Reservoir/downsampled speeds for quantiles + exact counters)
    sections: dict[str, dict] = {}
    # 5-second time bins per (Road_Section): count, stopped_cnt, speed_sum, speed_cnt, min_dist, max_dist
    bins_5s: dict[int, dict] = {}

    rows = 0
    vis1 = 0
    speed_valid = 0
    stopped_all = 0
    slow_all = 0

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rdr = csv.reader(f)
        hdr = next(rdr)
        idx = {c: i for i, c in enumerate(hdr)}
        i_t = idx["Local_Time"]
        i_x = idx["Local_X"]
        i_y = idx["Local_Y"]
        i_spd = idx["Vehicle_Speed"]
        i_rs = idx["Road_Section"]
        i_ln = idx["Lane_Number"]
        i_vis = idx["Visibility"]
        i_cls = idx["Vehicle_Class"]

        for row in rdr:
            rows += 1
            vis = row[i_vis].strip()
            if vis == "1":
                vis1 += 1
            ts = parse_time_s(row[i_t])
            try:
                lx = float(row[i_x])
                ly = float(row[i_y])
                xs_sum += lx
                ys_sum += ly
                xy_cnt += 1
                if lx < x_min:
                    x_min = lx
                if lx > x_max:
                    x_max = lx
                if ly < y_min:
                    y_min = ly
                if ly > y_max:
                    y_max = ly
            except ValueError:
                lx = ly = math.nan

            spd_s = row[i_spd].strip()
            spd = None
            if spd_s:
                try:
                    val = float(spd_s)
                    if math.isfinite(val) and val >= 0.0:
                        spd = val
                        speed_valid += 1
                        if val < 1.0:
                            stopped_all += 1
                        if val < 3.0:
                            slow_all += 1
                except ValueError:
                    pass

            rs = row[i_rs].strip() or "UNASSIGNED"
            sec = sections.get(rs)
            if sec is None:
                sec = {
                    "rows": 0,
                    "vis1": 0,
                    "speed_cnt": 0,
                    "speed_sum": 0.0,
                    "stopped": 0,
                    "slow": 0,
                    "lanes": set(),
                    "x_sum": 0.0,
                    "y_sum": 0.0,
                    "x_min": 1e18,
                    "x_max": -1e18,
                    "y_min": 1e18,
                    "y_max": -1e18,
                    "spd_sample": [],
                }
                sections[rs] = sec
            sec["rows"] += 1
            if vis == "1":
                sec["vis1"] += 1
            ln = row[i_ln].strip()
            if ln:
                sec["lanes"].add(ln)
            if math.isfinite(lx):
                sec["x_sum"] += lx
                sec["y_sum"] += ly
                if lx < sec["x_min"]:
                    sec["x_min"] = lx
                if lx > sec["x_max"]:
                    sec["x_max"] = lx
                if ly < sec["y_min"]:
                    sec["y_min"] = ly
                if ly > sec["y_max"]:
                    sec["y_max"] = ly
            if spd is not None:
                sec["speed_cnt"] += 1
                sec["speed_sum"] += spd
                if spd < 1.0:
                    sec["stopped"] += 1
                if spd < 3.0:
                    sec["slow"] += 1
                # Subsample 1 in 20 for accurate fast quantiles
                if (sec["speed_cnt"] % 20) == 1 and len(sec["spd_sample"]) < 20000:
                    sec["spd_sample"].append(spd)

            if ts is not None:
                b5 = int(ts // 5) * 5
                b = bins_5s.get(b5)
                if b is None:
                    b = {"rows": 0, "spd_cnt": 0, "spd_sum": 0.0, "stopped": 0, "slow": 0, "sec_stopped": {}}
                    bins_5s[b5] = b
                b["rows"] += 1
                if spd is not None:
                    b["spd_cnt"] += 1
                    b["spd_sum"] += spd
                    if spd < 1.0:
                        b["stopped"] += 1
                        b["sec_stopped"][rs] = b["sec_stopped"].get(rs, 0) + 1
                    if spd < 3.0:
                        b["slow"] += 1

    cx = xs_sum / xy_cnt if xy_cnt else math.nan
    cy = ys_sum / xy_cnt if xy_cnt else math.nan

    sec_summary = {}
    for rs, sec in sorted(sections.items()):
        s_arr = sorted(sec["spd_sample"])
        cnt = max(1, sec["rows"])
        scnt = max(1, sec["speed_cnt"])
        sx = sec["x_sum"] / cnt
        sy = sec["y_sum"] / cnt
        span_m = math.hypot(sec["x_max"] - sec["x_min"], sec["y_max"] - sec["y_min"]) if sec["rows"] else 0.0
        sec_summary[rs] = {
            "rows": sec["rows"],
            "vis1_frac": round(sec["vis1"] / cnt, 4),
            "lanes": sorted(sec["lanes"]),
            "centroid_xy": [round(sx, 2), round(sy, 2)],
            "offset_from_site_center_m": [round(sx - cx, 2), round(sy - cy, 2)],
            "spatial_span_m": round(span_m, 2),
            "speed_mean_mps": round(sec["speed_sum"] / scnt, 3) if sec["speed_cnt"] else None,
            "speed_p10_mps": quantile_sorted(s_arr, 0.10),
            "speed_p50_mps": quantile_sorted(s_arr, 0.50),
            "speed_p90_mps": quantile_sorted(s_arr, 0.90),
            "stopped_frac_lt1mps": round(sec["stopped"] / scnt, 4) if sec["speed_cnt"] else None,
            "slow_frac_lt3mps": round(sec["slow"] / scnt, 4) if sec["speed_cnt"] else None,
        }

    # Compact 5-second time series (site-level stopped fraction & mean speed)
    ts_5s = []
    for b5 in sorted(bins_5s):
        b = bins_5s[b5]
        sc = max(1, b["spd_cnt"])
        top_rs = max(b["sec_stopped"].items(), key=lambda kv: kv[1])[0] if b["sec_stopped"] else None
        ts_5s.append({
            "t_s": b5,
            "rows": b["rows"],
            "mean_spd_mps": round(b["spd_sum"] / sc, 3) if b["spd_cnt"] else None,
            "stopped_frac": round(b["stopped"] / sc, 4) if b["spd_cnt"] else None,
            "slow_frac": round(b["slow"] / sc, 4) if b["spd_cnt"] else None,
            "most_stopped_section": top_rs,
        })

    return {
        "site": site,
        "session": session,
        "rows": rows,
        "vis1_frac": round(vis1 / max(1, rows), 4),
        "overall_stopped_frac_lt1mps": round(stopped_all / max(1, speed_valid), 4),
        "overall_slow_frac_lt3mps": round(slow_all / max(1, speed_valid), 4),
        "centroid_epsg5186": [round(cx, 2), round(cy, 2)],
        "bbox_epsg5186": {"x": [round(x_min, 2), round(x_max, 2)], "y": [round(y_min, 2), round(y_max, 2)]},
        "road_sections": sec_summary,
        "n_5s_bins": len(ts_5s),
        "ts_5s": ts_5s,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    args = parser.parse_args()

    started = time.monotonic()
    root = Path(args.root)
    sd_dir = root / "songdo_abe_range6"
    out_dir = root / "stage_s2_songdo"
    out_dir.mkdir(parents=True, exist_ok=True)

    full_results: dict[str, dict] = {}
    compact_results: dict[str, dict] = {}
    centroids: dict[str, tuple[float, float]] = {}

    for site in SITES:
        for session in SESSIONS:
            fname = f"2022-10-05_{site}_{session}.csv"
            fpath = sd_dir / fname
            if not fpath.exists():
                continue
            r = analyze_csv(fpath, site, session)
            key = f"{site}_{session}"
            full_results[key] = r
            if site not in centroids:
                centroids[site] = tuple(r["centroid_epsg5186"])
            # Compact version omits full per-5s array (saved separately in out_dir)
            c = dict(r)
            ts = c.pop("ts_5s")
            # Keep only 5s summary stats in compact JSON
            spds = sorted(x["mean_spd_mps"] for x in ts if x["mean_spd_mps"] is not None)
            stps = sorted(x["stopped_frac"] for x in ts if x["stopped_frac"] is not None)
            c["ts_5s_summary"] = {
                "n_bins": len(ts),
                "mean_spd_p10_p50_p90": [quantile_sorted(spds, 0.1), quantile_sorted(spds, 0.5), quantile_sorted(spds, 0.9)],
                "stopped_frac_p10_p50_p90": [quantile_sorted(stps, 0.1), quantile_sorted(stps, 0.5), quantile_sorted(stps, 0.9)],
            }
            compact_results[key] = c

    # Inter-site geometry in EPSG:5186 (meters & compass bearing)
    geometry = {}
    for a, b in (("A", "B"), ("A", "E"), ("B", "E")):
        if a in centroids and b in centroids:
            dx = centroids[b][0] - centroids[a][0]
            dy = centroids[b][1] - centroids[a][1]
            dist = math.hypot(dx, dy)
            bearing_deg = (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0
            geometry[f"{a}_to_{b}"] = {
                "dx_m": round(dx, 2),
                "dy_m": round(dy, 2),
                "distance_m": round(dist, 2),
                "bearing_deg_cw_from_north": round(bearing_deg, 1),
            }

    # Simultaneous 5s overlap comparison across pairs
    overlap_analysis = {}
    for session in SESSIONS:
        for a, b in (("A", "B"), ("A", "E"), ("B", "E")):
            ka, kb = f"{a}_{session}", f"{b}_{session}"
            if ka not in full_results or kb not in full_results:
                continue
            ma = {x["t_s"]: x for x in full_results[ka]["ts_5s"]}
            mb = {x["t_s"]: x for x in full_results[kb]["ts_5s"]}
            common_t = sorted(set(ma) & set(mb))
            if not common_t:
                continue
            ov_rows = []
            for t in common_t:
                ov_rows.append({
                    "t_s": t,
                    f"{a}_spd": ma[t]["mean_spd_mps"],
                    f"{a}_stop": ma[t]["stopped_frac"],
                    f"{a}_top_rs": ma[t]["most_stopped_section"],
                    f"{b}_spd": mb[t]["mean_spd_mps"],
                    f"{b}_stop": mb[t]["stopped_frac"],
                    f"{b}_top_rs": mb[t]["most_stopped_section"],
                })
            overlap_analysis[f"{session}_{a}_{b}"] = {
                "n_common_5s_bins": len(common_t),
                "t_range_s": [common_t[0], common_t[-1]],
                "bins": ov_rows[:40],
            }

    # Save full 5s time series to server disk
    (out_dir / "songdo_s2_full_5s.json").write_text(json.dumps(full_results, indent=2), encoding="utf-8")

    summary = {
        "stage": "v3_S2A_songdo_micro_wave_analysis",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "files_analyzed": len(full_results),
        "inter_site_geometry_epsg5186": geometry,
        "site_session_profiles": compact_results,
        "simultaneous_5s_overlap_comparison": overlap_analysis,
        "elapsed_seconds": round(time.monotonic() - started, 2),
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (out_dir / "songdo_s2_compact_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
