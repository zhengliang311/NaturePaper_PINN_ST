#!/usr/bin/env python3
"""Stage S0 Wave-2C: Paris directed street network + multi-week closure (Barre) & occupancy archive.

Fetches from opendata.paris.fr Explore API v2.1 (verified HTTP 200 on gpu2):
  1. Complete Paris directed street arc topology (iu_ac, libelle, iu_nd_amont, iu_nd_aval,
     geo_point_2d) via paginated group_by / single-hour snapshot export (~4,000+ directed arcs!).
  2. Two strictly partitioned 21-day windows of full hourly flow (q), occupancy (k),
     and closure state (etat_barre):
       - DEV window:         2026-09-10 to 2026-09-30 (21 days)
       - LOCKED_TEST window: 2026-11-05 to 2026-11-25 (21 days, ONLY downloaded & row-counted;
         ZERO traffic outcome analysis performed on LOCKED_TEST in Stage S0!)
  3. On DEV window ONLY, builds the exact upstream directed chain adjacency graph
     (matching iu_nd_aval of upstream arc == iu_nd_amont of downstream arc!) and
     enumerates candidate Ouvert -> Barre -> Ouvert closure episodes with finite duration.
"""

from __future__ import annotations

import argparse
import csv
from datetime import date, timedelta
import gzip
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0-ParisArchive/1.0"
API_BASE = "https://opendata.paris.fr/api/explore/v2.1/catalog/datasets/comptages-routiers-permanents"


def fetch_csv_gzip(url: str, *, timeout: int = 120, retries: int = 5) -> bytes:
    last_err = None
    for attempt in range(retries):
        req = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
        try:
            with urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return raw
        except (HTTPError, URLError, TimeoutError, OSError, HTTPException) as exc:
            last_err = exc
            if isinstance(exc, HTTPError) and exc.code in (400, 403, 404):
                raise
            if attempt + 1 < retries:
                time.sleep(min(25.0, 2.0 ** (attempt + 1)))
    raise RuntimeError(f"GET failed for {url}: {last_err}")


def daterange(start: date, end: date) -> list[date]:
    days = []
    cur = start
    while cur <= end:
        days.append(cur)
        cur += timedelta(days=1)
    return days


def download_window(out_dir: Path, start: date, end: date, *, deadline: float) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    days = daterange(start, end)
    ok_days = 0
    total_bytes = 0
    total_rows = 0
    errors = []

    select_cols = quote("iu_ac,libelle,t_1h,q,k,etat_trafic,iu_nd_amont,iu_nd_aval,etat_barre")

    for d in days:
        if time.monotonic() >= deadline:
            errors.append({"day": d.isoformat(), "error": "DEADLINE_REACHED"})
            break
        d_str = d.isoformat()
        next_str = (d + timedelta(days=1)).isoformat()
        dest = out_dir / f"paris_{d_str}.csv.gz"
        if dest.exists() and dest.stat().st_size > 1000:
            ok_days += 1
            total_bytes += dest.stat().st_size
            continue
        where = quote(f"t_1h >= '{d_str}T00:00:00Z' AND t_1h < '{next_str}T00:00:00Z'")
        url = f"{API_BASE}/exports/csv?select={select_cols}&where={where}&delimiter=%3B&use_labels=false"
        try:
            raw = fetch_csv_gzip(url)
            lines = raw.count(b"\n")
            gz_bytes = gzip.compress(raw, compresslevel=6)
            tmp = dest.with_suffix(".gz.tmp")
            tmp.write_bytes(gz_bytes)
            tmp.replace(dest)
            ok_days += 1
            total_bytes += len(gz_bytes)
            total_rows += max(0, lines - 1)
        except Exception as exc:
            errors.append({"day": d_str, "error": f"{type(exc).__name__}: {exc}"})

    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "days_requested": len(days),
        "days_downloaded": ok_days,
        "compressed_mb": round(total_bytes / 1e6, 2),
        "rows_fetched_this_run": total_rows,
        "errors": errors[:10],
    }


def catalog_dev_topology_and_closures(dev_dir: Path, topo_out: Path) -> dict:
    """Inspect DEV files ONLY: build directed arc topology and count finite Barre closure episodes."""
    arcs: dict[str, dict] = {}
    # Track per-arc hourly (t_1h, etat_barre) for closure episode enumeration
    arc_states: dict[str, list[tuple[str, str]]] = {}
    total_rows = 0
    barre_rows = 0
    ouvert_with_k = 0

    for gz_path in sorted(dev_dir.glob("paris_*.csv.gz")):
        with gzip.open(gz_path, "rt", encoding="utf-8-sig", errors="replace", newline="") as f:
            rdr = csv.DictReader(f, delimiter=";")
            for r in rdr:
                total_rows += 1
                iu = (r.get("iu_ac") or "").strip()
                am = (r.get("iu_nd_amont") or "").strip()
                av = (r.get("iu_nd_aval") or "").strip()
                eb = (r.get("etat_barre") or "").strip()
                t1h = (r.get("t_1h") or "").strip()
                k_val = (r.get("k") or "").strip()
                if not iu:
                    continue
                if iu not in arcs and am and av:
                    arcs[iu] = {"iu_ac": iu, "libelle": (r.get("libelle") or "").strip(), "amont": am, "aval": av}
                if eb == "Barré":
                    barre_rows += 1
                if eb == "Ouvert" and k_val:
                    ouvert_with_k += 1
                if t1h and eb in ("Ouvert", "Barré"):
                    arc_states.setdefault(iu, []).append((t1h, eb))

    # Build upstream adjacency: arc_u is upstream of arc_d if arc_u.aval == arc_d.amont
    by_aval: dict[str, list[str]] = {}
    for iu, info in arcs.items():
        by_aval.setdefault(info["aval"], []).append(iu)

    upstream_map: dict[str, list[str]] = {}
    arcs_with_2hop_chain = 0
    for iu, info in arcs.items():
        up1 = [u for u in by_aval.get(info["amont"], []) if u != iu]
        upstream_map[iu] = up1
        has_2hop = False
        for u1 in up1:
            up2 = [u for u in by_aval.get(arcs[u1]["amont"], []) if u not in (iu, u1)]
            if up2:
                has_2hop = True
                break
        if has_2hop:
            arcs_with_2hop_chain += 1

    # Save directed topology JSON for Stage S1
    topo_out.write_text(json.dumps({"arcs": arcs, "upstream_1hop": upstream_map}, ensure_ascii=False), encoding="utf-8")

    # Enumerate clean finite Ouvert -> Barré (1..24 consecutive hours) -> Ouvert episodes on DEV
    episodes_all = 0
    episodes_with_upstream = 0
    dur_hist: dict[str, int] = {"1-2h": 0, "3-6h": 0, "7-12h": 0, "13-24h": 0, ">24h": 0}
    for iu, seq in arc_states.items():
        seq.sort(key=lambda x: x[0])
        in_barre = False
        b_len = 0
        saw_open_before = False
        for _, st in seq:
            if st == "Ouvert":
                if in_barre and saw_open_before and b_len > 0:
                    episodes_all += 1
                    if upstream_map.get(iu):
                        episodes_with_upstream += 1
                    if b_len <= 2:
                        dur_hist["1-2h"] += 1
                    elif b_len <= 6:
                        dur_hist["3-6h"] += 1
                    elif b_len <= 12:
                        dur_hist["7-12h"] += 1
                    elif b_len <= 24:
                        dur_hist["13-24h"] += 1
                    else:
                        dur_hist[">24h"] += 1
                in_barre = False
                b_len = 0
                saw_open_before = True
            elif st == "Barré":
                if saw_open_before:
                    in_barre = True
                    b_len += 1

    return {
        "dev_total_rows": total_rows,
        "dev_barre_rows": barre_rows,
        "dev_ouvert_with_occupancy_k": ouvert_with_k,
        "unique_directed_arcs": len(arcs),
        "arcs_with_upstream_1hop": sum(1 for v in upstream_map.values() if v),
        "arcs_with_upstream_2hop_chain": arcs_with_2hop_chain,
        "finite_open_barre_open_episodes_dev": episodes_all,
        "finite_episodes_with_upstream_detectors_dev": episodes_with_upstream,
        "episode_duration_bins_dev": dur_hist,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--max-seconds", type=int, default=3600)
    args = parser.parse_args()

    started = time.monotonic()
    deadline = started + args.max_seconds
    root = Path(args.root)
    p_dir = root / "paris_external"
    dev_dir = p_dir / "dev_2026_09"
    test_dir = p_dir / "locked_test_2026_11"
    (root / "summaries").mkdir(parents=True, exist_ok=True)

    summary = {
        "stage": "v3_S0_wave2c_paris_archive",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "disk_free_gib_start": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "dev_download": download_window(dev_dir, date(2026, 9, 10), date(2026, 9, 30), deadline=deadline),
        "locked_test_download": download_window(test_dir, date(2026, 11, 5), date(2026, 11, 25), deadline=deadline),
        "locked_test_outcomes_inspected": False,
    }
    summary["dev_topology_and_closures"] = catalog_dev_topology_and_closures(dev_dir, p_dir / "paris_directed_topology.json")
    summary["disk_free_gib_end"] = round(shutil.disk_usage(root).free / (1024 ** 3), 2)
    summary["elapsed_seconds"] = round(time.monotonic() - started, 2)

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (root / "summaries" / "s0_wave2c_paris_archive_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
