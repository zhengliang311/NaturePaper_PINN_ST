#!/usr/bin/env python3
"""Stage S0 Wave-2: Resumable download & structural inventory of TraffiDent (Kaggle gpxlcj/xtraffic).

Uses Kaggle's verified public unauthenticated ZIP endpoint
(`https://www.kaggle.com/api/v1/datasets/download/gpxlcj/xtraffic`) with
HTTP Range resume, HTTPException retry, strict disk-free headroom guard (>= 40 GiB),
and post-download ZIP directory + incident CSV (2022/2023/2024) + sensor metadata inspection.
"""

from __future__ import annotations

import argparse
import csv
from http.client import HTTPException
import io
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0-TraffiDent/1.0"
KAGGLE_URL = "https://www.kaggle.com/api/v1/datasets/download/gpxlcj/xtraffic"
CHUNK_BYTES = 2 * 1024 * 1024


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--max-seconds", type=int, default=7200)
    parser.add_argument("--min-free-gib", type=float, default=40.0)
    args = parser.parse_args()

    started = time.monotonic()
    deadline = started + args.max_seconds
    root = Path(args.root)
    out_dir = root / "traffident_xtraffic"
    out_dir.mkdir(parents=True, exist_ok=True)
    (root / "summaries").mkdir(parents=True, exist_ok=True)

    dest = out_dir / "xtraffic_traffident.zip"
    part = out_dir / "xtraffic_traffident.zip.part"
    free_gib = shutil.disk_usage(root).free / (1024 ** 3)

    summary: dict = {
        "stage": "v3_S0_wave2_traffident_download",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "url": KAGGLE_URL,
        "disk_free_gib_start": round(free_gib, 2),
    }

    if free_gib < args.min_free_gib and not dest.exists():
        summary["status"] = "ABORTED_LOW_DISK"
        print("===SUMMARY_JSON_START===\n" + json.dumps(summary, indent=2) + "\n===SUMMARY_JSON_END===")
        return 1

    if not dest.exists():
        existing = part.stat().st_size if part.exists() else 0
        expected_total = None
        bytes_this_run = 0
        retries = 0
        last_err = None

        while True:
            if time.monotonic() >= deadline:
                summary["download"] = {
                    "status": "DEADLINE_REACHED",
                    "have_bytes": existing,
                    "expected_bytes": expected_total,
                    "bytes_this_run": bytes_this_run,
                    "elapsed_s": round(time.monotonic() - started, 2),
                }
                break
            headers = {"User-Agent": USER_AGENT}
            if existing > 0:
                headers["Range"] = f"bytes={existing}-"
            req = Request(KAGGLE_URL, headers=headers)
            try:
                with urlopen(req, timeout=120) as resp:
                    code = getattr(resp, "status", resp.getcode())
                    cl = resp.headers.get("Content-Length")
                    cr = resp.headers.get("Content-Range")
                    if cr and "/" in cr:
                        expected_total = int(cr.rsplit("/", 1)[1])
                    elif code == 200 and cl:
                        expected_total = int(cl)
                    mode = "ab" if (existing > 0 and code == 206) else "wb"
                    if mode == "wb":
                        existing = 0
                    with part.open(mode) as out:
                        while True:
                            if time.monotonic() >= deadline:
                                break
                            buf = resp.read(CHUNK_BYTES)
                            if not buf:
                                break
                            out.write(buf)
                            existing += len(buf)
                            bytes_this_run += len(buf)
                            if expected_total and existing >= expected_total:
                                break
                if expected_total and existing >= expected_total:
                    part.replace(dest)
                    el = max(1e-6, time.monotonic() - started)
                    summary["download"] = {
                        "status": "DOWNLOADED_COMPLETE",
                        "bytes": existing,
                        "bytes_this_run": bytes_this_run,
                        "elapsed_s": round(el, 2),
                        "avg_mib_per_s": round((bytes_this_run / (1024 * 1024)) / el, 3),
                    }
                    break
                retries = 0
            except (HTTPError, URLError, TimeoutError, OSError, HTTPException) as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                retries += 1
                if retries > 10:
                    summary["download"] = {
                        "status": "ERROR",
                        "error": last_err,
                        "have_bytes": existing,
                        "expected_bytes": expected_total,
                        "bytes_this_run": bytes_this_run,
                    }
                    break
                time.sleep(min(20.0, 2.0 * retries))
    else:
        summary["download"] = {"status": "ALREADY_PRESENT", "bytes": dest.stat().st_size}

    # Inspect ZIP catalog and extract small core incident & sensor metadata CSVs for Stage S1
    if dest.exists():
        try:
            with zipfile.ZipFile(dest) as zf:
                entries = zf.infolist()
                summary["zip_member_count"] = len(entries)
                summary["zip_total_uncompressed_gib"] = round(sum(e.file_size for e in entries) / (1024 ** 3), 3)
                summary["zip_members"] = [
                    {"name": e.filename, "compressed_mb": round(e.compress_size / 1e6, 2), "uncompressed_mb": round(e.file_size / 1e6, 2)}
                    for e in entries[:40]
                ]
                extracted_meta = {}
                for e in entries:
                    low = e.filename.lower()
                    if any(k in low for k in ("incident", "meta", "adj", "sensor")) and e.file_size <= 500 * 1024 * 1024:
                        target = out_dir / Path(e.filename).name
                        if not target.exists():
                            with zf.open(e) as src, target.open("wb") as dst:
                                shutil.copyfileobj(src, dst, length=1024 * 1024)
                        info = {"bytes": target.stat().st_size}
                        if target.suffix.lower() == ".csv":
                            with target.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
                                rdr = csv.reader(f)
                                hdr = next(rdr, None)
                                rows = 0
                                sample = []
                                for r in rdr:
                                    rows += 1
                                    if rows <= 2:
                                        sample.append(r[:12])
                                info.update({"columns": hdr[:25] if hdr else [], "rows": rows, "sample": sample})
                        extracted_meta[target.name] = info
                summary["extracted_core_tables"] = extracted_meta
                summary["status"] = "OK"
        except Exception as exc:
            summary["status"] = "ZIP_ERROR"
            summary["zip_error"] = f"{type(exc).__name__}: {exc}"
    else:
        summary["status"] = summary.get("download", {}).get("status", "INCOMPLETE")

    summary["disk_free_gib_end"] = round(shutil.disk_usage(root).free / (1024 ** 3), 2)
    summary["elapsed_seconds"] = round(time.monotonic() - started, 2)

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (root / "summaries" / "s0_wave2_traffident_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0 if summary.get("status") == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
