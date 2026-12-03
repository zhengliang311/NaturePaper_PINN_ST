#!/usr/bin/env python3
"""Stage S0 Wave-3: Expand Paris DEV archive (+123 days: 2026-05-01..2026-08-31) + LOCKED_TEST (+26 days: 2026-10-10..2026-11-04).

STRICT GOVERNANCE:
  - Resumable per-day gzip CSV downloads (skips existing >1KB files).
  - ZERO traffic-outcome inspection of LOCKED_TEST files!
  - Together with existing 2026-09-10..09-30 DEV (21 days) and 2026-11-05..11-25 LOCKED_TEST (21 days),
    this yields 144 DEV days (~600+ independent mother closures) and 47 LOCKED_TEST days (~200+ holdout closures)
    across Paris's 2,977 directed signalized urban arcs!
"""

from __future__ import annotations

import argparse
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

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0-ParisExpand/1.0"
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
    skipped = 0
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
            skipped += 1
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
        "days_ok": ok_days,
        "days_skipped_existing": skipped,
        "compressed_mb": round(total_bytes / 1e6, 2),
        "rows_fetched_this_run": total_rows,
        "error_count": len(errors),
        "errors_sample": errors[:5],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--max-seconds", type=int, default=5400)
    args = parser.parse_args()

    t0 = time.monotonic()
    deadline = t0 + args.max_seconds
    root = Path(args.root)
    p_dir = root / "paris_external"
    dev_dir = p_dir / "dev_2026_05_09"
    test_dir = p_dir / "locked_test_2026_11"

    summary = {
        "stage": "v3_S0_wave3_paris_multi_month_expand",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "disk_free_gib_start": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "dev_expand_may_aug": download_window(dev_dir, date(2026, 5, 1), date(2026, 8, 31), deadline=deadline),
        "locked_test_expand_oct_nov": download_window(test_dir, date(2026, 10, 10), date(2026, 11, 4), deadline=deadline),
        "locked_test_outcomes_inspected": False,
        "disk_free_gib_end": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "elapsed_seconds": round(time.monotonic() - t0, 2),
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (root / "summaries" / "s0_wave3_paris_expand_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
