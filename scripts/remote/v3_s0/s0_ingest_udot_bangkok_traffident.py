#!/usr/bin/env python3
"""Stage S0 Wave-1 (Tier 2 + TraffiDent discovery) ingestion on Linux.

Pure Stage S0 I/O & structural alignment script (no scientific claim evaluation):
1. UDOT 0.1 s ATSPM (Zenodo 8229485): fetch metadata, resumable download with MD5
   verification (bounded by --max-udot-bytes), inspect archive/CSV structure.
2. Bangkok Sathorn (Figshare 14643411): fetch metadata & 3 manual RARs (~99.8 KB),
   probe local extractors, extract & inspect headers/date windows if extractor available.
3. TraffiDent / XTraffic + RESCO + NUMo GitHub metadata/README capture to lock
   exact public download URLs for Stage S0 Wave-2.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
from http.client import HTTPException
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zipfile

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0/1.0 (+https://zenodo.org)"
CHUNK_BYTES = 1024 * 1024


def http_get_bytes(url: str, *, timeout: int = 45, max_bytes: int = 8 * 1024 * 1024, retries: int = 3) -> tuple[int, dict, bytes]:
    last_err = None
    for attempt in range(retries):
        req = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", resp.getcode())
                headers = dict(resp.headers.items())
                chunks = []
                total = 0
                while total < max_bytes:
                    buf = resp.read(min(65536, max_bytes - total))
                    if not buf:
                        break
                    chunks.append(buf)
                    total += len(buf)
                return status, headers, b"".join(chunks)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            last_err = exc
            if isinstance(exc, HTTPError) and exc.code in (400, 403, 404, 410):
                raise
            if attempt + 1 < retries:
                time.sleep(min(15.0, 2.0 ** (attempt + 1)))
    raise RuntimeError(f"GET failed for {url}: {last_err}")


def http_get_json(url: str, *, timeout: int = 45, retries: int = 3):
    status, headers, raw = http_get_bytes(url, timeout=timeout, max_bytes=16 * 1024 * 1024, retries=retries)
    return status, headers, json.loads(raw.decode("utf-8", errors="replace"))


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        while True:
            b = f.read(CHUNK_BYTES)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def resumable_download(
    url: str,
    dest: Path,
    *,
    expected_size: int | None = None,
    expected_md5: str | None = None,
    timeout: int = 60,
    max_retries: int = 5,
    deadline: float | None = None,
) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    started = time.monotonic()

    if dest.exists():
        actual_size = dest.stat().st_size
        size_ok = expected_size is None or actual_size == expected_size
        md5_val = md5_file(dest) if expected_md5 else None
        md5_ok = expected_md5 is None or (md5_val == expected_md5)
        if size_ok and md5_ok:
            return {
                "status": "ALREADY_PRESENT_VERIFIED",
                "bytes": actual_size,
                "md5": md5_val,
                "elapsed_s": round(time.monotonic() - started, 3),
            }

    last_err = None
    for attempt in range(max_retries):
        if deadline is not None and time.monotonic() >= deadline:
            return {"status": "DEADLINE_REACHED", "bytes": part.stat().st_size if part.exists() else 0}
        existing = part.stat().st_size if part.exists() else 0
        if expected_size is not None and existing > expected_size:
            part.unlink(missing_ok=True)
            existing = 0
        headers = {"User-Agent": USER_AGENT}
        if existing > 0:
            headers["Range"] = f"bytes={existing}-"
        req = Request(url, headers=headers)
        try:
            with urlopen(req, timeout=timeout) as resp:
                code = getattr(resp, "status", resp.getcode())
                mode = "ab" if (existing > 0 and code == 206) else "wb"
                if mode == "wb":
                    existing = 0
                with part.open(mode) as out:
                    while True:
                        if deadline is not None and time.monotonic() >= deadline:
                            return {"status": "DEADLINE_REACHED", "bytes": existing}
                        buf = resp.read(CHUNK_BYTES)
                        if not buf:
                            break
                        out.write(buf)
                        existing += len(buf)
            if expected_size is not None and existing != expected_size:
                last_err = f"size mismatch: got {existing}, expected {expected_size}"
                time.sleep(min(15.0, 2.0 ** attempt))
                continue
            md5_val = md5_file(part) if expected_md5 else None
            if expected_md5 is not None and md5_val != expected_md5:
                part.unlink(missing_ok=True)
                last_err = f"md5 mismatch: got {md5_val}, expected {expected_md5}"
                time.sleep(min(15.0, 2.0 ** attempt))
                continue
            part.replace(dest)
            return {
                "status": "DOWNLOADED_VERIFIED" if expected_md5 else "DOWNLOADED",
                "bytes": existing,
                "md5": md5_val,
                "elapsed_s": round(time.monotonic() - started, 3),
                "attempts": attempt + 1,
            }
        except (HTTPError, URLError, TimeoutError, OSError, HTTPException) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            if isinstance(exc, HTTPError) and exc.code == 416 and expected_size and part.exists() and part.stat().st_size == expected_size:
                md5_val = md5_file(part) if expected_md5 else None
                if expected_md5 is None or md5_val == expected_md5:
                    part.replace(dest)
                    return {"status": "DOWNLOADED_VERIFIED", "bytes": expected_size, "md5": md5_val}
            if attempt + 1 < max_retries:
                time.sleep(min(20.0, 2.0 ** (attempt + 1)))
    return {
        "status": "ERROR",
        "error": str(last_err),
        "partial_bytes": part.stat().st_size if part.exists() else 0,
        "elapsed_s": round(time.monotonic() - started, 3),
    }


def inspect_csv_stream(text_stream, max_scan_rows: int = 50000) -> dict:
    sample = text_stream.read(8192)
    text_stream.seek(0)
    delim = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.reader(text_stream, delimiter=delim)
    header = next(reader, None)
    if header is None:
        return {"empty": True}
    sample_rows = []
    row_count = 0
    truncated = False
    unique_cols: dict[str, set[str]] = {}
    track_indices = []
    for idx, col in enumerate(header):
        cl = col.strip().lower()
        if any(k in cl for k in ("signal", "eventcode", "event_code", "corridor", "intersection", "detector", "phase", "device", "date", "time", "timestamp")):
            if len(track_indices) < 6:
                track_indices.append((idx, col.strip()))
                unique_cols[col.strip()] = set()

    min_max_ts: dict[str, list[str]] = {}
    for row in reader:
        row_count += 1
        if len(sample_rows) < 3:
            sample_rows.append(row[: min(12, len(row))])
        for idx, cname in track_indices:
            if idx < len(row):
                val = row[idx].strip()
                if not val:
                    continue
                cl = cname.lower()
                if any(k in cl for k in ("time", "date")):
                    if cname not in min_max_ts:
                        min_max_ts[cname] = [val, val]
                    else:
                        if val < min_max_ts[cname][0]:
                            min_max_ts[cname][0] = val
                        if val > min_max_ts[cname][1]:
                            min_max_ts[cname][1] = val
                else:
                    if len(unique_cols[cname]) < 50:
                        unique_cols[cname].add(val)
        if row_count >= max_scan_rows:
            truncated = True
            break

    return {
        "delimiter": delim,
        "columns": header[:30],
        "num_columns": len(header),
        "scanned_rows": row_count,
        "scan_truncated": truncated,
        "sample_rows": sample_rows,
        "time_bounds_lex": min_max_ts,
        "sample_unique_values": {k: sorted(v)[:20] for k, v in unique_cols.items() if v},
    }


def inspect_downloaded_file(path: Path) -> dict:
    ext = path.suffix.lower()
    info: dict = {"file": path.name, "bytes": path.stat().st_size, "ext": ext}
    if ext == ".zip":
        try:
            with zipfile.ZipFile(path) as zf:
                entries = zf.infolist()
                info["zip_member_count"] = len(entries)
                info["zip_total_uncompressed_bytes"] = sum(e.file_size for e in entries)
                info["zip_members_preview"] = [
                    {"name": e.filename, "bytes": e.file_size} for e in entries[:25]
                ]
                inspected = []
                for e in entries:
                    if e.is_dir():
                        continue
                    el = e.filename.lower()
                    if el.endswith((".csv", ".txt", ".tsv")) and len(inspected) < 4:
                        with zf.open(e) as raw:
                            raw_head = raw.read(2 * 1024 * 1024)
                        stream = io.StringIO(raw_head.decode("utf-8-sig", errors="replace"))
                        inspected.append({"member": e.filename, **inspect_csv_stream(stream, max_scan_rows=20000)})
                info["zip_text_inspections"] = inspected
        except Exception as exc:
            info["zip_error"] = f"{type(exc).__name__}: {exc}"
    elif ext in (".csv", ".txt", ".tsv"):
        try:
            with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
                info["csv_inspection"] = inspect_csv_stream(f, max_scan_rows=50000)
        except Exception as exc:
            info["csv_error"] = f"{type(exc).__name__}: {exc}"
    return info


def ingest_udot(root: Path, max_bytes: int, deadline: float) -> dict:
    out_dir = root / "udot_atspm_8229485"
    out_dir.mkdir(parents=True, exist_ok=True)
    res: dict = {"record_id": 8229485, "api_url": "https://zenodo.org/api/records/8229485"}
    try:
        status, _, data = http_get_json(res["api_url"])
        res["http_status"] = status
        meta = data.get("metadata", {})
        res["title"] = meta.get("title")
        res["doi"] = data.get("doi")
        res["license"] = (meta.get("license") or {}).get("id")
        res["publication_date"] = meta.get("publication_date")
        files = data.get("files", [])
        res["file_count"] = len(files)
        res["total_catalog_bytes"] = sum(int(f.get("size", 0)) for f in files)
        # Prioritize metadata tables (Approaches/Detectors/Lanetypes/MovementTypes/xls)
        # followed by one complete aligned corridor-month (month 5 across all 10 signals: ~1.77 GB)
        meta_names = {
            "Approaches.csv", "Detectors.csv", "Lanetypes.csv",
            "MovementTypes.csv", "All Important tables.xls",
        }
        def sort_key(f: dict) -> tuple[int, int, str]:
            k = str(f.get("key") or "")
            if k in meta_names:
                return (0, int(f.get("size", 0)), k)
            if k.startswith("5_") and k.endswith(".csv"):
                return (1, int(f.get("size", 0)), k)
            return (2, int(f.get("size", 0)), k)

        files_sorted = sorted(files, key=sort_key)
        downloaded_total = 0
        file_reports = []
        for f in files_sorted:
            key = f.get("key")
            size = int(f.get("size", 0))
            checksum = f.get("checksum", "")
            md5_hex = checksum.split(":", 1)[1] if checksum.startswith("md5:") else None
            dl_url = (f.get("links") or {}).get("self")
            # Keep summary compact: only download metadata tables + month 5 corridor in Wave 1
            in_wave1 = (key in meta_names) or (str(key or "").startswith("5_") and str(key or "").endswith(".csv"))
            if not in_wave1:
                continue
            entry = {"key": key, "size": size, "md5_expected": md5_hex, "url": dl_url}
            if downloaded_total + size > max_bytes:
                entry["download"] = {"status": "SKIPPED_OVER_BUDGET"}
                file_reports.append(entry)
                continue
            if not dl_url or not key:
                entry["download"] = {"status": "MISSING_LINK"}
                file_reports.append(entry)
                continue
            dest = out_dir / key
            dl_res = resumable_download(
                dl_url, dest, expected_size=size, expected_md5=md5_hex, deadline=deadline
            )
            entry["download"] = dl_res
            if dl_res.get("status", "").startswith(("DOWNLOADED", "ALREADY_PRESENT")):
                downloaded_total += size
                entry["inspection"] = inspect_downloaded_file(dest)
            file_reports.append(entry)
        res["downloaded_bytes"] = downloaded_total
        res["files"] = file_reports
        res["status"] = "OK"
    except Exception as exc:
        res["status"] = "ERROR"
        res["error"] = f"{type(exc).__name__}: {exc}"
    return res


def ingest_bangkok(root: Path, deadline: float) -> dict:
    out_dir = root / "bangkok_sathorn"
    out_dir.mkdir(parents=True, exist_ok=True)
    res: dict = {"article_id": 14643411, "api_url": "https://api.figshare.com/v2/articles/14643411"}
    extractors = {tool: shutil.which(tool) for tool in ("unrar", "unar", "7z", "7zz", "bsdtar", "patool")}
    res["available_extractors"] = {k: v for k, v in extractors.items() if v}
    try:
        status, _, data = http_get_json(res["api_url"])
        res["http_status"] = status
        res["title"] = data.get("title")
        res["doi"] = data.get("doi")
        res["license"] = (data.get("license") or {}).get("name")
        files = data.get("files", [])
        res["file_count"] = len(files)
        file_reports = []
        extract_dir = out_dir / "extracted"
        extract_dir.mkdir(exist_ok=True)

        for f in files:
            name = f.get("name")
            size = int(f.get("size", 0))
            dl_url = f.get("download_url")
            md5_hex = f.get("computed_md5") or f.get("supplied_md5")
            entry = {"name": name, "size": size, "md5_expected": md5_hex, "url": dl_url}
            if size > 100 * 1024 * 1024 or not dl_url or not name:
                entry["download"] = {"status": "SKIPPED_SIZE_OR_URL"}
                file_reports.append(entry)
                continue
            dest = out_dir / name
            dl_res = resumable_download(
                dl_url, dest, expected_size=size, expected_md5=md5_hex, deadline=deadline
            )
            entry["download"] = dl_res
            if dl_res.get("status", "").startswith(("DOWNLOADED", "ALREADY_PRESENT")):
                with dest.open("rb") as fh:
                    magic = fh.read(8)
                entry["magic_hex"] = magic.hex()
                sub = extract_dir / dest.stem
                sub.mkdir(exist_ok=True)
                extracted_ok = False
                if name.lower().endswith(".rar"):
                    cmd = None
                    if extractors.get("unrar"):
                        cmd = [extractors["unrar"], "x", "-o+", str(dest), str(sub) + "/"]
                    elif extractors.get("7z"):
                        cmd = [extractors["7z"], "x", "-y", f"-o{sub}", str(dest)]
                    elif extractors.get("7zz"):
                        cmd = [extractors["7zz"], "x", "-y", f"-o{sub}", str(dest)]
                    elif extractors.get("unar"):
                        cmd = [extractors["unar"], "-f", "-o", str(sub), str(dest)]
                    elif extractors.get("bsdtar"):
                        cmd = [extractors["bsdtar"], "-xf", str(dest), "-C", str(sub)]
                    if cmd:
                        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                        entry["extract_cmd"] = cmd[0]
                        entry["extract_exit"] = proc.returncode
                        if proc.returncode == 0:
                            extracted_ok = True
                        else:
                            entry["extract_stderr"] = (proc.stderr or proc.stdout)[-400:]
                    else:
                        entry["extract_status"] = "NO_RAR_EXTRACTOR_ON_HOST"
                if extracted_ok:
                    ex_files = sorted(p for p in sub.rglob("*") if p.is_file())
                    entry["extracted_count"] = len(ex_files)
                    entry["extracted_files"] = [
                        inspect_downloaded_file(p) for p in ex_files[:10]
                    ]
            file_reports.append(entry)
        res["files"] = file_reports
        res["status"] = "OK"
    except Exception as exc:
        res["status"] = "ERROR"
        res["error"] = f"{type(exc).__name__}: {exc}"
    return res


def discover_github_repo(owner_repo: str) -> dict:
    out: dict = {"repo": owner_repo}
    try:
        _, _, meta = http_get_json(f"https://api.github.com/repos/{owner_repo}")
        branch = meta.get("default_branch", "main")
        out["default_branch"] = branch
        out["description"] = meta.get("description")
        out["pushed_at"] = meta.get("pushed_at")
        out["stars"] = meta.get("stargazers_count")
        _, _, readme_bytes = http_get_bytes(
            f"https://raw.githubusercontent.com/{owner_repo}/{branch}/README.md",
            max_bytes=256 * 1024,
        )
        readme = readme_bytes.decode("utf-8", errors="replace")
        urls = sorted(set(re.findall(r"https?://[^\s\)\]>\"']+", readme)))
        out["readme_chars"] = len(readme)
        out["readme_links"] = [
            u for u in urls
            if any(k in u.lower() for k in ("kaggle", "zenodo", "huggingface", "drive.google", "dataverse", "figshare", "dropbox", "github", "xaitraffic", "download", "doi.org", "jartic", "sumo"))
        ][:40]
        # Grab compact directory listing of repo root
        _, _, contents = http_get_json(f"https://api.github.com/repos/{owner_repo}/contents")
        if isinstance(contents, list):
            out["root_entries"] = [
                {"name": c.get("name"), "type": c.get("type"), "size": c.get("size")}
                for c in contents[:30]
            ]
        out["status"] = "OK"
    except Exception as exc:
        out["status"] = "ERROR"
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def discover_xaitraffic_site() -> dict:
    out: dict = {"url": "https://xaitraffic.github.io/"}
    try:
        status, _, raw = http_get_bytes(out["url"], max_bytes=256 * 1024)
        out["http_status"] = status
        text = raw.decode("utf-8", errors="replace")
        urls = sorted(set(re.findall(r"https?://[^\s\)\]>\"']+", text)))
        out["data_links"] = [
            u for u in urls
            if any(k in u.lower() for k in ("kaggle", "zenodo", "huggingface", "drive.google", "dataverse", "figshare", "github", "arxiv", "download", "doi"))
        ][:40]
        out["status"] = "OK"
    except Exception as exc:
        out["status"] = "ERROR"
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--max-udot-bytes", type=int, default=3 * 1024 * 1024 * 1024)
    parser.add_argument("--max-seconds", type=int, default=1800)
    args = parser.parse_args()

    started = time.monotonic()
    deadline = started + args.max_seconds
    root = Path(args.root)
    (root / "summaries").mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(root)
    free_gib = round(disk.free / (1024 ** 3), 2)
    safe_udot_cap = min(args.max_udot_bytes, max(0, disk.free - 10 * 1024 ** 3))

    summary = {
        "stage": "v3_S0_wave1_tier2_and_discovery",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "python": sys.version.split()[0],
        "root": str(root),
        "disk_free_gib_start": free_gib,
        "disk_total_gib": round(disk.total / (1024 ** 3), 2),
    }

    summary["bangkok_sathorn"] = ingest_bangkok(root, deadline)
    summary["traffident_github"] = discover_github_repo("XAITraffic/XTraffic")
    summary["traffident_site"] = discover_xaitraffic_site()
    summary["resco_github"] = discover_github_repo("Pi-Star-Lab/RESCO")
    summary["numo_github"] = discover_github_repo("ToyotaInfoTech/numo")
    summary["udot_atspm_8229485"] = ingest_udot(root, safe_udot_cap, deadline)
    summary["disk_free_gib_end"] = round(shutil.disk_usage(root).free / (1024 ** 3), 2)
    summary["elapsed_seconds"] = round(time.monotonic() - started, 3)

    summary_path = root / "summaries" / "s0_wave1_tier2_summary.json"
    summary_text = json.dumps(summary, indent=2, ensure_ascii=False)
    summary_path.write_text(summary_text, encoding="utf-8")

    print("===SUMMARY_JSON_START===")
    print(summary_text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
