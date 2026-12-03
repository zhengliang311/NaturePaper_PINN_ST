#!/usr/bin/env python3
"""Stage S0 Wave-2: Parallel resumable downloader + inspector for UDOT 0.1 s ATSPM Month-5 corridor.

Downloads a specified list of files from Zenodo record 8229485 concurrently
(e.g. 5 intersections in parallel) with HTTP 206 Range resume, HTTPException /
IncompleteRead auto-retry, strict MD5 verification against Zenodo metadata, and
streaming ATSPM EventCode / date-range / SignalID structural inspection.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0-UDOT/1.0"
CHUNK_BYTES = 512 * 1024  # 512 KiB chunks keep Zenodo connections resilient against IncompleteRead


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        while True:
            b = f.read(1024 * 1024)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def download_one_file(
    key: str,
    url: str,
    expected_size: int,
    expected_md5: str | None,
    out_dir: Path,
    *,
    deadline: float,
) -> dict:
    started = time.monotonic()
    dest = out_dir / key
    part = out_dir / f"{key}.part"

    if dest.exists() and dest.stat().st_size == expected_size:
        m = md5_file(dest) if expected_md5 else None
        if expected_md5 is None or m == expected_md5:
            return {"key": key, "status": "ALREADY_VERIFIED", "bytes": expected_size, "md5": m}

    existing = part.stat().st_size if part.exists() else 0
    if existing > expected_size:
        part.unlink(missing_ok=True)
        existing = 0

    retries_used = 0
    bytes_this_run = 0
    last_err = None

    while existing < expected_size:
        if time.monotonic() >= deadline:
            return {
                "key": key,
                "status": "DEADLINE_REACHED",
                "have_bytes": existing,
                "expected_bytes": expected_size,
                "bytes_this_run": bytes_this_run,
                "elapsed_s": round(time.monotonic() - started, 2),
            }
        end_byte = min(expected_size - 1, existing + 4 * 1024 * 1024 - 1)  # 4 MiB Range window
        req = Request(url, headers={"User-Agent": USER_AGENT, "Range": f"bytes={existing}-{end_byte}"})
        try:
            with urlopen(req, timeout=90) as resp:
                code = getattr(resp, "status", resp.getcode())
                if code not in (200, 206):
                    raise RuntimeError(f"Unexpected HTTP {code}")
                mode = "ab" if (existing > 0 and code == 206) else "wb"
                if mode == "wb":
                    existing = 0
                with part.open(mode) as out:
                    while existing <= end_byte:
                        if time.monotonic() >= deadline:
                            break
                        buf = resp.read(CHUNK_BYTES)
                        if not buf:
                            break
                        out.write(buf)
                        existing += len(buf)
                        bytes_this_run += len(buf)
            retries_used = 0
        except (HTTPError, URLError, TimeoutError, OSError, HTTPException, RuntimeError) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            retries_used += 1
            if retries_used > 12:
                return {
                    "key": key,
                    "status": "ERROR",
                    "error": last_err,
                    "have_bytes": existing,
                    "expected_bytes": expected_size,
                    "bytes_this_run": bytes_this_run,
                    "elapsed_s": round(time.monotonic() - started, 2),
                }
            time.sleep(min(20.0, 1.5 * retries_used))

    if existing != expected_size:
        return {"key": key, "status": "SIZE_MISMATCH", "have_bytes": existing, "expected_bytes": expected_size}

    actual_md5 = md5_file(part) if expected_md5 else None
    if expected_md5 and actual_md5 != expected_md5:
        part.unlink(missing_ok=True)
        return {"key": key, "status": "MD5_MISMATCH", "got": actual_md5, "expected": expected_md5}

    part.replace(dest)
    elapsed = max(1e-6, time.monotonic() - started)

    # Quick structural inspection of the verified CSV
    insp = {}
    try:
        with dest.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            rdr = csv.reader(f)
            hdr = next(rdr, None)
            rows = 0
            ev_counts: dict[str, int] = {}
            min_ts, max_ts = None, None
            sample_rows = []
            for row in rdr:
                rows += 1
                if rows <= 3:
                    sample_rows.append(row[:6])
                if len(row) >= 4:
                    ts = row[1].strip()
                    ec = row[2].strip()
                    if ts:
                        if min_ts is None or ts < min_ts:
                            min_ts = ts
                        if max_ts is None or ts > max_ts:
                            max_ts = ts
                    if ec in ("1", "7", "8", "10", "11", "81", "82"):
                        ev_counts[ec] = ev_counts.get(ec, 0) + 1
            insp = {
                "columns": hdr,
                "rows": rows,
                "min_ts": min_ts,
                "max_ts": max_ts,
                "key_event_code_counts": ev_counts,
                "sample_rows": sample_rows,
            }
    except Exception as exc:
        insp = {"inspect_error": f"{type(exc).__name__}: {exc}"}

    return {
        "key": key,
        "status": "DOWNLOADED_VERIFIED",
        "bytes": expected_size,
        "bytes_this_run": bytes_this_run,
        "md5": actual_md5,
        "elapsed_s": round(elapsed, 2),
        "avg_kib_per_s": round((bytes_this_run / 1024.0) / elapsed, 2),
        "inspection": insp,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--files", required=True, help="Comma-separated Zenodo file keys, e.g. 5_7076.csv,5_7127.csv")
    parser.add_argument("--tag", default="part")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-seconds", type=int, default=7200)
    args = parser.parse_args()

    started = time.monotonic()
    deadline = started + args.max_seconds
    root = Path(args.root)
    out_dir = root / "udot_atspm_8229485"
    out_dir.mkdir(parents=True, exist_ok=True)
    (root / "summaries").mkdir(parents=True, exist_ok=True)

    target_keys = [k.strip() for k in args.files.split(",") if k.strip()]

    req = Request("https://zenodo.org/api/records/8229485", headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=45) as resp:
        meta = json.loads(resp.read().decode("utf-8"))
    by_key = {f["key"]: f for f in meta.get("files", [])}

    results = []
    with ThreadPoolExecutor(max_workers=min(args.workers, len(target_keys))) as ex:
        futs = {}
        for k in target_keys:
            if k not in by_key:
                results.append({"key": k, "status": "NOT_IN_ZENODO_RECORD"})
                continue
            f = by_key[k]
            cs = f.get("checksum", "")
            md5_exp = cs.split(":", 1)[1] if cs.startswith("md5:") else None
            dl_url = (f.get("links") or {}).get("self")
            fut = ex.submit(download_one_file, k, dl_url, int(f["size"]), md5_exp, out_dir, deadline=deadline)
            futs[fut] = k
        for fut in as_completed(futs):
            results.append(fut.result())

    results.sort(key=lambda r: r.get("key", ""))
    done_cnt = sum(1 for r in results if r.get("status") in ("DOWNLOADED_VERIFIED", "ALREADY_VERIFIED"))
    summary = {
        "stage": f"v3_S0_wave2_udot_month5_{args.tag}",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "disk_free_gib_end": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "verified_count": done_cnt,
        "requested_count": len(target_keys),
        "files": results,
        "elapsed_seconds": round(time.monotonic() - started, 2),
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (root / "summaries" / f"s0_wave2_udot_{args.tag}_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0 if done_cnt == len(target_keys) else 1


if __name__ == "__main__":
    raise SystemExit(main())
