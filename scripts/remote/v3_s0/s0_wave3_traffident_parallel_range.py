#!/usr/bin/env python3
"""Stage S0 Wave-3B: Fast Parallel HTTP 206 Range Extractor for TraffiDent (Kaggle gpxlcj/xtraffic) + gpu2 env/SUMO audit.

Avoids waiting days on single-stream 21.95 GB download by:
  1. Reading the exact ZIP64 Central Directory via one 128 KiB HTTP 206 tail request.
  2. Extracting the 7 topology/incident/adjacency members (70.48 MB total) directly from
     local `xtraffic_traffident.zip.part` if already present (0s!), else via parallel Range.
  3. Extracting selected DEV months (`2023_p05.npy`, `2023_p10.npy`) and 1 LOCKED_TEST month
     (`2024_p05.npy`, ZERO traffic outcome inspection!) using 16-thread parallel 4 MiB HTTP 206
     byte-range chunks with strict zlib inflate + ZIP CRC32 verification!
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zlib

URL = "https://www.kaggle.com/api/v1/datasets/download/gpxlcj/xtraffic"
UA = "Mozilla/5.0 (X11; Linux x86_64) NaturePaper_PINN_ST/3.0"

META_MEMBERS = [
    "adj_matrix.npy",
    "dis_matrix.npy",
    "incidents_y2022.csv",
    "incidents_y2023.csv",
    "incidents_y2024.csv",
    "node_order.npy",
    "sensor_meta_feature.csv",
]

TRAFFIC_MEMBERS = [
    "year_2023/year_2023/2023_p05.npy",  # DEV Month 1 (May 2023, 491 MB comp)
    "year_2023/year_2023/2023_p10.npy",  # DEV Month 2 (Oct 2023, 495 MB comp)
    "year_2024/year_2024/2024_p05.npy",  # LOCKED_TEST Month (May 2024, 696 MB comp - DO NOT INSPECT OUTCOMES!)
]


def check_env_and_songdo_geom(s0_root: Path) -> dict:
    py_bin = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
    env_info: dict = {"pinn_py311_exists": Path(py_bin).exists()}
    if env_info["pinn_py311_exists"]:
        code = (
            "import json, sys\n"
            "pkgs = ['numpy','pandas','scipy','pyarrow','sklearn','torch','traci','sumolib','matplotlib','xlrd']\n"
            "out = {'python': sys.version.split()[0], 'pkgs': {}}\n"
            "for p in pkgs:\n"
            "  try:\n"
            "    m = __import__(p); out['pkgs'][p] = getattr(m, '__version__', 'ok')\n"
            "  except Exception:\n"
            "    out['pkgs'][p] = None\n"
            "print(json.dumps(out))\n"
        )
        r = subprocess.run([py_bin, "-c", code], capture_output=True, text=True, timeout=20)
        if r.returncode == 0 and r.stdout.strip():
            env_info["pinn_py311"] = json.loads(r.stdout.strip().splitlines()[-1])
    bins = {}
    for b in ("sumo", "netconvert", "duarouter", "pip"):
        bins[b] = shutil.which(b)
    env_info["binaries"] = bins
    # Also grab Songdo EPSG:5186 inter-site geometry & Site A AM3/AM4 summary (truncated in t43793)
    s2 = s0_root / "stage_s2_songdo" / "songdo_s2_compact_summary.json"
    if s2.exists():
        d = json.loads(s2.read_text(encoding="utf-8"))
        env_info["songdo_geometry_epsg5186"] = d.get("inter_site_geometry_epsg5186")
        a_prof = {}
        for k in ("A_AM3", "A_AM4"):
            p = (d.get("site_session_profiles") or {}).get(k) or {}
            secs = p.get("road_sections") or {}
            top = sorted(
                [
                    {
                        "rs": rs,
                        "rows": sv.get("rows"),
                        "p50_kmh": sv.get("speed_p50_mps"),
                        "stop_lt1kmh": sv.get("stopped_frac_lt1mps"),
                        "span_m": sv.get("spatial_span_m"),
                    }
                    for rs, sv in secs.items()
                    if (sv.get("rows") or 0) >= 1000
                ],
                key=lambda x: -(x["stop_lt1kmh"] or 0.0),
            )[:6]
            a_prof[k] = {
                "rows": p.get("rows"),
                "centroid": p.get("centroid_epsg5186"),
                "overall_stop": p.get("overall_stopped_frac_lt1mps"),
                "top6": top,
            }
        env_info["songdo_site_A"] = a_prof
    return env_info


def fetch_range(url: str, start: int, end: int, *, timeout: int = 90, retries: int = 6) -> bytes:
    """Fetch inclusive byte range [start, end] with retries."""
    expected = end - start + 1
    last_err = None
    for attempt in range(retries):
        req = Request(url, headers={"User-Agent": UA, "Range": f"bytes={start}-{end}"})
        try:
            with urlopen(req, timeout=timeout) as resp:
                data = bytearray()
                while len(data) < expected:
                    chunk = resp.read(min(262144, expected - len(data)))
                    if not chunk:
                        break
                    data.extend(chunk)
                if len(data) == expected:
                    return bytes(data)
                last_err = f"short_read {len(data)}/{expected}"
        except (HTTPError, URLError, TimeoutError, OSError, HTTPException) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
        if attempt + 1 < retries:
            time.sleep(min(20.0, 1.5 * (attempt + 1)))
    raise RuntimeError(f"Range {start}-{end} failed after {retries} tries: {last_err}")


def parse_zip64_cd(url: str) -> dict[str, dict]:
    req = Request(url, headers={"User-Agent": UA, "Range": "bytes=0-15"})
    with urlopen(req, timeout=30) as resp:
        cr = resp.headers.get("Content-Range") or ""
        total_sz = int(cr.split("/")[-1])
    tail_len = min(131072, total_sz)
    buf = fetch_range(url, total_sz - tail_len, total_sz - 1)
    entries: dict[str, dict] = {}
    pos = 0
    while True:
        p = buf.find(b"PK\x01\x02", pos)
        if p < 0 or p + 46 > len(buf):
            break
        _, _, _, _, comp_m, _, _, crc, csz, usz, fn_len, ex_len, cm_len = struct.unpack_from(
            "<IHHHHHHIIIHHH", buf, p
        )
        rel_off = struct.unpack_from("<I", buf, p + 42)[0]
        fn_start = p + 46
        fn = buf[fn_start : fn_start + fn_len].decode("utf-8", errors="replace")
        ex = buf[fn_start + fn_len : fn_start + fn_len + ex_len]
        if csz == 0xFFFFFFFF or usz == 0xFFFFFFFF or rel_off == 0xFFFFFFFF:
            ep = 0
            while ep + 4 <= len(ex):
                eid, esz = struct.unpack_from("<HH", ex, ep)
                ep += 4
                if eid == 0x0001:
                    vals = list(struct.unpack_from(f"<{esz // 8}Q", ex, ep))
                    vi = 0
                    if usz == 0xFFFFFFFF and vi < len(vals):
                        usz = vals[vi]; vi += 1
                    if csz == 0xFFFFFFFF and vi < len(vals):
                        csz = vals[vi]; vi += 1
                    if rel_off == 0xFFFFFFFF and vi < len(vals):
                        rel_off = vals[vi]; vi += 1
                    break
                ep += esz
        entries[fn] = {
            "name": fn,
            "comp_method": comp_m,
            "crc32": crc,
            "comp_size": csz,
            "uncomp_size": usz,
            "local_hdr_off": rel_off,
        }
        pos = fn_start + fn_len + ex_len + cm_len
    return entries


def inflate_and_verify(comp_path: Path, out_path: Path, method: int, expected_crc: int, expected_usz: int) -> dict:
    """Stream-inflate raw deflate (method 8) or store (method 0) and verify exact CRC32 + size."""
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    crc = 0
    written = 0
    if method == 0:
        with comp_path.open("rb") as fin, tmp.open("wb") as fout:
            while True:
                b = fin.read(4 * 1024 * 1024)
                if not b:
                    break
                crc = zlib.crc32(b, crc)
                fout.write(b)
                written += len(b)
    elif method == 8:
        decomp = zlib.decompressobj(-zlib.MAX_WBITS)
        with comp_path.open("rb") as fin, tmp.open("wb") as fout:
            while True:
                b = fin.read(4 * 1024 * 1024)
                if not b:
                    break
                out = decomp.decompress(b)
                if out:
                    crc = zlib.crc32(out, crc)
                    fout.write(out)
                    written += len(out)
            tail = decomp.flush()
            if tail:
                crc = zlib.crc32(tail, crc)
                fout.write(tail)
                written += len(tail)
    else:
        raise ValueError(f"Unsupported ZIP compression method: {method}")
    crc &= 0xFFFFFFFF
    ok = (crc == expected_crc) and (written == expected_usz)
    if not ok:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"CRC/size mismatch: got crc={crc:#x}/{written}, exp={expected_crc:#x}/{expected_usz}")
    tmp.replace(out_path)
    return {"crc32_match": True, "uncomp_bytes": written}


def extract_member_parallel(
    entry: dict,
    out_dir: Path,
    *,
    local_part: Path | None,
    workers: int,
    chunk_mb: int,
    deadline: float,
) -> dict:
    t0 = time.monotonic()
    name = entry["name"]
    flat_name = Path(name).name
    out_path = out_dir / flat_name
    if out_path.exists() and out_path.stat().st_size == entry["uncomp_size"]:
        return {"member": flat_name, "status": "ALREADY_VERIFIED", "uncomp_mb": round(entry["uncomp_size"] / 1e6, 2)}

    lh_off = entry["local_hdr_off"]
    csz = entry["comp_size"]
    # Read 30-byte local header to find exact data_start
    if local_part and local_part.exists() and local_part.stat().st_size >= lh_off + 30:
        with local_part.open("rb") as f:
            f.seek(lh_off)
            lh = f.read(30)
    else:
        lh = fetch_range(URL, lh_off, lh_off + 29)
    sig, _, _, _, _, _, _, _, _, fn_len, ex_len = struct.unpack("<IHHHHHIIIHH", lh)
    if sig != 0x04034B50:
        raise RuntimeError(f"Bad local header signature {sig:#x} at {lh_off} for {name}")
    data_start = lh_off + 30 + fn_len + ex_len
    data_end = data_start + csz - 1

    comp_path = out_dir / f".{flat_name}.comp"
    # Fast path: if local_part already contains the entire compressed member!
    if local_part and local_part.exists() and local_part.stat().st_size >= data_end + 1:
        with local_part.open("rb") as fin, comp_path.open("wb") as fout:
            fin.seek(data_start)
            rem = csz
            while rem > 0:
                buf = fin.read(min(4 * 1024 * 1024, rem))
                if not buf:
                    break
                fout.write(buf)
                rem -= len(buf)
        ver = inflate_and_verify(comp_path, out_path, entry["comp_method"], entry["crc32"], entry["uncomp_size"])
        comp_path.unlink(missing_ok=True)
        return {
            "member": flat_name,
            "status": "EXTRACTED_FROM_LOCAL_PART_VERIFIED",
            "comp_mb": round(csz / 1e6, 2),
            "uncomp_mb": round(ver["uncomp_bytes"] / 1e6, 2),
            "elapsed_s": round(time.monotonic() - t0, 2),
        }

    # Parallel chunked HTTP 206 Range download (resumable per chunk!)
    chunk_bytes = chunk_mb * 1024 * 1024
    chunks_dir = out_dir / f".chunks_{flat_name}"
    chunks_dir.mkdir(parents=True, exist_ok=True)
    n_chunks = (csz + chunk_bytes - 1) // chunk_bytes
    todo = []
    for ci in range(n_chunks):
        c_start = data_start + ci * chunk_bytes
        c_end = min(data_end, c_start + chunk_bytes - 1)
        c_len = c_end - c_start + 1
        c_file = chunks_dir / f"c{ci:04d}.bin"
        if c_file.exists() and c_file.stat().st_size == c_len:
            continue
        todo.append((ci, c_start, c_end, c_file))

    if todo:
        def _dl_one(item: tuple[int, int, int, Path]) -> tuple[int, int]:
            ci, cs, ce, cf = item
            if time.monotonic() >= deadline:
                return ci, -1
            b = fetch_range(URL, cs, ce)
            tmp = cf.with_suffix(".tmp")
            tmp.write_bytes(b)
            tmp.replace(cf)
            return ci, len(b)

        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_dl_one, it) for it in todo]
            for fut in as_completed(futs):
                ci, sz = fut.result()
                if sz < 0:
                    return {
                        "member": flat_name,
                        "status": "PARTIAL_DEADLINE",
                        "chunks_done": sum(1 for p in chunks_dir.glob("c*.bin")),
                        "chunks_total": n_chunks,
                        "elapsed_s": round(time.monotonic() - t0, 2),
                    }

    # Check all chunks complete
    done_cnt = 0
    for ci in range(n_chunks):
        c_start = data_start + ci * chunk_bytes
        c_end = min(data_end, c_start + chunk_bytes - 1)
        cf = chunks_dir / f"c{ci:04d}.bin"
        if cf.exists() and cf.stat().st_size == (c_end - c_start + 1):
            done_cnt += 1
    if done_cnt < n_chunks:
        return {
            "member": flat_name,
            "status": "PARTIAL_INCOMPLETE",
            "chunks_done": done_cnt,
            "chunks_total": n_chunks,
            "elapsed_s": round(time.monotonic() - t0, 2),
        }

    # Assemble compressed stream, inflate, verify exact ZIP CRC32, cleanup chunks!
    with comp_path.open("wb") as fout:
        for ci in range(n_chunks):
            fout.write((chunks_dir / f"c{ci:04d}.bin").read_bytes())
    ver = inflate_and_verify(comp_path, out_path, entry["comp_method"], entry["crc32"], entry["uncomp_size"])
    comp_path.unlink(missing_ok=True)
    shutil.rmtree(chunks_dir, ignore_errors=True)
    elapsed = time.monotonic() - t0
    return {
        "member": flat_name,
        "status": "RANGE_EXTRACTED_VERIFIED",
        "comp_mb": round(csz / 1e6, 2),
        "uncomp_mb": round(ver["uncomp_bytes"] / 1e6, 2),
        "elapsed_s": round(elapsed, 2),
        "eff_kib_per_s": round((csz / 1024.0) / max(elapsed, 0.1), 1),
    }


def inspect_npy_header(path: Path) -> dict:
    """Read numpy .npy header (magic, version, shape, dtype) without loading GBs into RAM!"""
    with path.open("rb") as f:
        magic = f.read(6)
        if magic != b"\x93NUMPY":
            return {"error": "not_npy"}
        major, minor = struct.unpack("<BB", f.read(2))
        hlen = struct.unpack("<H", f.read(2))[0] if major == 1 else struct.unpack("<I", f.read(4))[0]
        hdr = f.read(hlen).decode("latin1").strip()
    return {"version": f"{major}.{minor}", "header": hdr, "size_mb": round(path.stat().st_size / 1e6, 2)}


def inspect_csv_meta(path: Path, *, count_only: bool = False) -> dict:
    rows = 0
    hdr = []
    sample = None
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        rdr = csv.reader(f)
        hdr = next(rdr, [])
        for r in rdr:
            rows += 1
            if sample is None and not count_only:
                sample = r[:12]
    res = {"file": path.name, "rows": rows, "num_cols": len(hdr), "cols": hdr[:20]}
    if sample is not None:
        res["sample_row"] = sample
    return res


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--chunk-mb", type=int, default=4)
    parser.add_argument("--max-seconds", type=int, default=3300)
    args = parser.parse_args()

    t0 = time.monotonic()
    deadline = t0 + args.max_seconds
    root = Path(args.root)
    td_dir = root / "traffident_xtraffic"
    out_dir = td_dir / "range_extracted"
    out_dir.mkdir(parents=True, exist_ok=True)
    local_part = td_dir / "xtraffic_traffident.zip.part"

    summary: dict = {
        "stage": "v3_S0_wave3b_traffident_parallel_range",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "disk_free_gib_start": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "gpu2_env_and_songdo_geom": check_env_and_songdo_geom(root),
        "members": [],
        "inspections": {},
        "locked_test_2024_outcomes_inspected": False,
    }

    cd = parse_zip64_cd(URL)
    summary["zip_cd_total_entries"] = len(cd)

    # 1. Extract 7 metadata/incident/adjacency members first!
    for m in META_MEMBERS:
        if m not in cd:
            summary["members"].append({"member": m, "status": "MISSING_IN_CD"})
            continue
        try:
            r = extract_member_parallel(
                cd[m], out_dir, local_part=local_part, workers=args.workers, chunk_mb=args.chunk_mb, deadline=deadline
            )
            summary["members"].append(r)
        except Exception as exc:
            summary["members"].append({"member": m, "status": "ERROR", "error": f"{type(exc).__name__}: {exc}"})

    # Inspect metadata & DEV incident schemas (ONLY row count for 2024 LOCKED_TEST!)
    for fn in ("adj_matrix.npy", "dis_matrix.npy", "node_order.npy"):
        p = out_dir / fn
        if p.exists():
            summary["inspections"][fn] = inspect_npy_header(p)
    for fn, cnt_only in (
        ("sensor_meta_feature.csv", False),
        ("incidents_y2022.csv", False),
        ("incidents_y2023.csv", False),
        ("incidents_y2024.csv", True),
    ):
        p = out_dir / fn
        if p.exists():
            summary["inspections"][fn] = inspect_csv_meta(p, count_only=cnt_only)

    # 2. Extract 2 DEV traffic months (2023_p05, 2023_p10) + 1 LOCKED_TEST month (2024_p05) via 16-thread Range!
    for m in TRAFFIC_MEMBERS:
        if time.monotonic() >= deadline - 60:
            summary["members"].append({"member": Path(m).name, "status": "DEFERRED_DEADLINE"})
            continue
        if m not in cd:
            continue
        try:
            r = extract_member_parallel(
                cd[m], out_dir, local_part=None, workers=args.workers, chunk_mb=args.chunk_mb, deadline=deadline
            )
            summary["members"].append(r)
            p = out_dir / Path(m).name
            if p.exists() and "2024" not in m:
                summary["inspections"][p.name] = inspect_npy_header(p)
        except Exception as exc:
            summary["members"].append({"member": Path(m).name, "status": "ERROR", "error": f"{type(exc).__name__}: {exc}"})

    summary["disk_free_gib_end"] = round(shutil.disk_usage(root).free / (1024 ** 3), 2)
    summary["elapsed_s"] = round(time.monotonic() - t0, 2)
    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (root / "summaries" / "s0_wave3b_traffident_range_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
