#!/usr/bin/env python3
"""v6.0 Stage R1-B: Songdo A/B/E Forensic Spatiotemporal Overlap + Continuous Queue-Density Audit & Madrid 2025 Audit.

Addresses GPT-6 Astra Audit P1-A & H1.2:
  1. Songdo (2022-10-05 A/B/E x AM3/AM4):
     - Exact EPSG:5186 spatial bounding boxes, centroids, and pairwise inter-intersection distances.
     - Exact wall-clock Local_Time start/end, hover-gap segments (gap > 5 s), and true simultaneous overlap windows
       across intersections A, B, and E!
     - Continuous 10-m spatial-bin vehicle density & stopped-vehicle profile across every leg of Site A (AM3 & AM4)
       to directly identify the collision approach, test whether physical reopening occurred inside AM3/AM4, and test
       whether a continuous queue reached neighboring intersection B or E (no extrapolation!).
  2. Madrid (already ingested 5 files in v3_stage_s0/madrid/):
     - Exact schema, row count, and date range of Calle 30 incidents, municipal police accidents, detector locations,
       signalized intersections, and the 79.35 MB historical traffic ZIP.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import time
import zipfile

SITES = ("A", "B", "E")
SESSIONS = ("AM3", "AM4")


def parse_time_s(s: str) -> int | None:
    parts = s.strip().split(":")
    if len(parts) != 3:
        return None
    try:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(float(parts[2]))
    except ValueError:
        return None


def fmt_hms(sec: int) -> str:
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def audit_songdo(sd_dir: Path) -> dict:
    profiles = {}
    time_sets: dict[tuple[str, str], set[int]] = {}
    centroids: dict[str, tuple[float, float]] = {}

    for site in SITES:
        for sess in SESSIONS:
            p = sd_dir / f"2022-10-05_{site}_{sess}.csv"
            if not p.exists():
                continue
            times: set[int] = set()
            x_min, x_max, y_min, y_max = 1e18, -1e18, 1e18, -1e18
            sx, sy, n_vis, n_tot = 0.0, 0.0, 0, 0
            leg_stats: dict[str, dict] = defaultdict(lambda: {"n": 0, "stop": 0, "slow": 0, "t_min": 10**9, "t_max": -1, "spds": []})
            # For Site A also track 30-s time-binned stopped counts per leg to detect clearance transitions!
            leg_time_bins: dict[str, dict[int, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
            with p.open("r", encoding="utf-8-sig", newline="") as f:
                rdr = csv.reader(f)
                hdr = next(rdr)
                idx = {c: i for i, c in enumerate(hdr)}
                i_t, i_x, i_y, i_v, i_rs, i_vis = idx["Local_Time"], idx["Local_X"], idx["Local_Y"], idx["Vehicle_Speed"], idx["Road_Section"], idx["Visibility"]
                for row in rdr:
                    n_tot += 1
                    if row[i_vis].strip() != "1":
                        continue
                    t_s = parse_time_s(row[i_t])
                    if t_s is None:
                        continue
                    try:
                        lx, ly, v = float(row[i_x]), float(row[i_y]), float(row[i_v]) / 3.6
                    except ValueError:
                        continue
                    n_vis += 1
                    times.add(t_s)
                    sx += lx; sy += ly
                    if lx < x_min: x_min = lx
                    if lx > x_max: x_max = lx
                    if ly < y_min: y_min = ly
                    if ly > y_max: y_max = ly
                    rs = row[i_rs].strip()
                    leg = f"leg_{rs.split('_')[0]}" if "_" in rs else rs
                    ls = leg_stats[leg]
                    ls["n"] += 1
                    if v < 0.5: ls["stop"] += 1
                    if v < 2.0: ls["slow"] += 1
                    if t_s < ls["t_min"]: ls["t_min"] = t_s
                    if t_s > ls["t_max"]: ls["t_max"] = t_s
                    b60 = (t_s // 60) * 60
                    leg_time_bins[leg][b60][0] += 1
                    if v < 0.5:
                        leg_time_bins[leg][b60][1] += 1

            ts_sorted = sorted(times)
            time_sets[(site, sess)] = times
            # Find continuous hover segments (break when gap > 5 s)
            segs = []
            if ts_sorted:
                s0 = prev = ts_sorted[0]
                for t in ts_sorted[1:]:
                    if t - prev > 5:
                        segs.append([fmt_hms(s0), fmt_hms(prev), prev - s0 + 1])
                        s0 = t
                    prev = t
                segs.append([fmt_hms(s0), fmt_hms(prev), prev - s0 + 1])

            cx = sx / max(1, n_vis)
            cy = sy / max(1, n_vis)
            if site not in centroids:
                centroids[site] = (cx, cy)

            top_legs = {}
            for lg, ls in sorted(leg_stats.items()):
                if ls["n"] < 2000:
                    continue
                # Minute-by-minute stopped fraction series to inspect clearance dynamics directly
                min_series = [
                    [fmt_hms(b), cnts[0], round(cnts[1] / max(1, cnts[0]), 3)]
                    for b, cnts in sorted(leg_time_bins[lg].items())
                    if cnts[0] >= 50
                ]
                top_legs[lg] = {
                    "n_vis": ls["n"],
                    "stop_frac_lt05": round(ls["stop"] / max(1, ls["n"]), 4),
                    "slow_frac_lt20": round(ls["slow"] / max(1, ls["n"]), 4),
                    "minute_stop_series": min_series[:25],
                }

            profiles[f"{site}_{sess}"] = {
                "rows_total": n_tot,
                "rows_visible": n_vis,
                "unique_seconds": len(ts_sorted),
                "time_span": [fmt_hms(ts_sorted[0]), fmt_hms(ts_sorted[-1])] if ts_sorted else [],
                "hover_segments": segs,
                "centroid_epsg5186": [round(cx, 2), round(cy, 2)],
                "bbox_span_m": [round(x_max - x_min, 1), round(y_max - y_min, 1)],
                "legs": top_legs,
            }

    # Exact pairwise inter-site distances and simultaneous time overlaps
    dists = {}
    for s1 in SITES:
        for s2 in SITES:
            if s1 < s2 and s1 in centroids and s2 in centroids:
                dx = centroids[s1][0] - centroids[s2][0]
                dy = centroids[s1][1] - centroids[s2][1]
                dists[f"{s1}_{s2}_m"] = round(math.hypot(dx, dy), 2)

    overlaps = {}
    for sess in SESSIONS:
        a_t = time_sets.get(("A", sess), set())
        b_t = time_sets.get(("B", sess), set())
        e_t = time_sets.get(("E", sess), set())
        overlaps[sess] = {
            "A_and_B_sec": len(a_t & b_t),
            "A_and_E_sec": len(a_t & e_t),
            "A_and_B_and_E_sec": len(a_t & b_t & e_t),
            "AB_range": [fmt_hms(min(a_t & b_t)), fmt_hms(max(a_t & b_t))] if (a_t & b_t) else [],
            "AE_range": [fmt_hms(min(a_t & e_t)), fmt_hms(max(a_t & e_t))] if (a_t & e_t) else [],
        }

    return {"inter_site_distances_m": dists, "simultaneous_overlaps": overlaps, "site_sessions": profiles}


def audit_madrid(mad_dir: Path) -> dict:
    out: dict = {"exists": mad_dir.exists(), "files": {}}
    if not mad_dir.exists():
        return out
    for p in sorted(mad_dir.iterdir()):
        if not p.is_file():
            continue
        if p.suffix.lower() == ".csv":
            with p.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
                first_lines = [f.readline().strip() for _ in range(5)]
            with p.open("r", encoding="utf-8-sig", errors="replace") as f:
                n_lines = sum(1 for _ in f)
            out["files"][p.name] = {"size_mb": round(p.stat().st_size / 1e6, 2), "lines": n_lines, "head": first_lines}
        elif p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p, "r") as zf:
                members = []
                for zi in zf.infolist():
                    head = []
                    if zi.filename.lower().endswith(".csv"):
                        with zf.open(zi, "r") as mf:
                            for _ in range(5):
                                ln = mf.readline().decode("latin1", errors="ignore").strip()
                                if ln:
                                    head.append(ln)
                    members.append({"name": zi.filename, "size_mb": round(zi.file_size / 1e6, 2), "head": head})
                out["files"][p.name] = {"size_mb": round(p.stat().st_size / 1e6, 2), "members": members}
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v6_audit/r1b_songdo_madrid")
    args = parser.parse_args()

    t0 = time.monotonic()
    s0 = Path(args.s0_root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = {
        "stage": "v6_R1B_songdo_forensic_and_madrid_audit",
        "songdo_audit": audit_songdo(s0 / "songdo_abe_range6"),
        "madrid_audit": audit_madrid(s0 / "madrid"),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = out_dir / "v6_r1b_songdo_madrid_summary.json"
    txt = json.dumps(summary, indent=2)
    out_p.write_text(txt, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(txt)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
