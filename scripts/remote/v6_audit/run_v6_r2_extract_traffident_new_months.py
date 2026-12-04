#!/usr/bin/env python3
"""v6.0 Stage R2.1: Fast 16-Thread Parallel HTTP 206 ZIP64 Range Extraction of TraffiDent
Strictly Prior Baseline Months (2023_p04, 2023_p09, 2024_p04, 2024_p09) + Brand-New Unopened
Prospective Locked Test Month (2024_p10) + USDOT NGSIM Reachability Check.

GOVERNANCE:
  - Pure Stage-I/O extraction + CRC32 integrity verification ONLY.
  - ZERO traffic outcome inspection of `2024_p10.npy`!
  - Enables 100% strictly causal prior-month baselines (p04->p05, p09->p10) with ZERO same-month
    future leakage, true 3-way split conformal (Train 23-05 / Cal 23-10 / Val 24-05 / Unopened Test 24-10),
    and online Adaptive Conformal Inference (ACI) over a never-seen month!
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import struct
import time
from urllib.request import Request, urlopen
import zlib

URL = "https://www.kaggle.com/api/v1/datasets/download/gpxlcj/xtraffic"
UA = "Mozilla/5.0 (X11; Linux x86_64) NaturePaper_PINN_ST/6.0"

TARGET_MEMBERS = [
    "year_2023/year_2023/2023_p04.npy",  # Strictly prior baseline for May 2023 (Train)
    "year_2023/year_2023/2023_p09.npy",  # Strictly prior baseline for Oct 2023 (Calibration)
    "year_2024/year_2024/2024_p04.npy",  # Strictly prior baseline for May 2024 (Validation)
    "year_2024/year_2024/2024_p09.npy",  # Strictly prior baseline for Oct 2024 (Unopened Locked Test)
    "year_2024/year_2024/2024_p10.npy",  # UNOPENED PROSPECTIVE LOCKED TEST (CRC32 ONLY - NO OUTCOME READ!)
]


def fetch_range(url: str, start: int, end: int, timeout: int = 90, retries: int = 8) -> bytes:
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
                last_err = RuntimeError(f"short read {len(data)}/{expected}")
        except Exception as e:
            last_err = e
        time.sleep(min(2.0 * (attempt + 1), 10.0))
    raise RuntimeError(f"Range {start}-{end} failed after {retries} retries: {last_err}")


def probe_zip64_directory(url: str) -> tuple[int, dict[str, dict]]:
    req = Request(url, headers={"User-Agent": UA, "Range": "bytes=0-1"})
    with urlopen(req, timeout=30) as resp:
        cr = resp.headers.get("Content-Range", "")
        total_size = int(cr.split("/")[-1])
    tail_len = min(262144, total_size)
    tail = fetch_range(url, total_size - tail_len, total_size - 1)
    eocd = tail.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise RuntimeError("EOCD not found")
    loc = tail.rfind(b"PK\x06\x07", 0, eocd)
    if loc >= 0:
        z64_off = struct.unpack_from("<Q", tail, loc + 8)[0]
        z64 = fetch_range(url, z64_off, z64_off + 55)
        cd_size = struct.unpack_from("<Q", z64, 40)[0]
        cd_off = struct.unpack_from("<Q", z64, 48)[0]
    else:
        cd_size, cd_off = struct.unpack_from("<II", tail, eocd + 12)
    cd = fetch_range(url, cd_off, cd_off + cd_size - 1)
    entries = {}
    pos = 0
    while pos + 46 <= len(cd):
        if cd[pos : pos + 4] != b"PK\x01\x02":
            break
        comp_method = struct.unpack_from("<H", cd, pos + 10)[0]
        crc32_exp, comp_sz, uncomp_sz = struct.unpack_from("<III", cd, pos + 16)
        nlen, xlen, clen = struct.unpack_from("<HHH", cd, pos + 28)
        lh_off = struct.unpack_from("<I", cd, pos + 42)[0]
        name = cd[pos + 46 : pos + 46 + nlen].decode("utf-8", errors="replace")
        extra = cd[pos + 46 + nlen : pos + 46 + nlen + xlen]
        # Parse ZIP64 extra field (0x0001)
        ep = 0
        while ep + 4 <= len(extra):
            hid, hsz = struct.unpack_from("<HH", extra, ep)
            ep += 4
            if hid == 0x0001:
                fp = ep
                if uncomp_sz == 0xFFFFFFFF and fp + 8 <= ep + hsz:
                    uncomp_sz = struct.unpack_from("<Q", extra, fp)[0]; fp += 8
                if comp_sz == 0xFFFFFFFF and fp + 8 <= ep + hsz:
                    comp_sz = struct.unpack_from("<Q", extra, fp)[0]; fp += 8
                if lh_off == 0xFFFFFFFF and fp + 8 <= ep + hsz:
                    lh_off = struct.unpack_from("<Q", extra, fp)[0]; fp += 8
            ep += hsz
        entries[name] = {
            "name": name, "method": comp_method, "crc32": crc32_exp,
            "comp_sz": comp_sz, "uncomp_sz": uncomp_sz, "lh_off": lh_off,
        }
        pos += 46 + nlen + xlen + clen
    return total_size, entries


def extract_member_parallel(url: str, ent: dict, out_path: Path, workers: int = 16, chunk_mb: int = 4) -> dict:
    t0 = time.monotonic()
    if out_path.exists() and out_path.stat().st_size == ent["uncomp_sz"]:
        # Verify existing CRC32 quickly
        crc = 0
        with out_path.open("rb") as f:
            while True:
                b = f.read(4 * 1024 * 1024)
                if not b: break
                crc = zlib.crc32(b, crc)
        if (crc & 0xFFFFFFFF) == ent["crc32"]:
            return {"status": "cached_crc_ok", "file": out_path.name, "size_mb": round(ent["uncomp_sz"] / 1e6, 2), "elapsed_s": round(time.monotonic() - t0, 2)}

    lh = fetch_range(url, ent["lh_off"], ent["lh_off"] + 29)
    nlen, xlen = struct.unpack_from("<HH", lh, 26)
    data_start = ent["lh_off"] + 30 + nlen + xlen
    comp_sz = ent["comp_sz"]
    chunk_sz = chunk_mb * 1024 * 1024
    ranges = []
    off = 0
    while off < comp_sz:
        end = min(comp_sz - 1, off + chunk_sz - 1)
        ranges.append((len(ranges), data_start + off, data_start + end))
        off = end + 1

    tmp_comp = out_path.with_suffix(".comp.tmp")
    with tmp_comp.open("wb") as f:
        f.truncate(comp_sz)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fetch_range, url, a, b): (idx, a - data_start) for idx, a, b in ranges}
        with tmp_comp.open("r+b") as wf:
            for fut in as_completed(futs):
                idx, rel_off = futs[fut]
                buf = fut.result()
                wf.seek(rel_off)
                wf.write(buf)

    # Inflate & CRC32 check
    tmp_out = out_path.with_suffix(".npy.tmp")
    crc = 0
    n_written = 0
    if ent["method"] == 0:
        with tmp_comp.open("rb") as rf, tmp_out.open("wb") as wf:
            while True:
                b = rf.read(4 * 1024 * 1024)
                if not b: break
                wf.write(b)
                crc = zlib.crc32(b, crc)
                n_written += len(b)
    elif ent["method"] == 8:
        dec = zlib.decompressobj(-zlib.MAX_WBITS)
        with tmp_comp.open("rb") as rf, tmp_out.open("wb") as wf:
            while True:
                b = rf.read(4 * 1024 * 1024)
                if not b: break
                out_b = dec.decompress(b)
                if out_b:
                    wf.write(out_b)
                    crc = zlib.crc32(out_b, crc)
                    n_written += len(out_b)
            tail_b = dec.flush()
            if tail_b:
                wf.write(tail_b)
                crc = zlib.crc32(tail_b, crc)
                n_written += len(tail_b)
    else:
        raise RuntimeError(f"Unsupported ZIP method {ent['method']}")

    tmp_comp.unlink(missing_ok=True)
    crc_ok = ((crc & 0xFFFFFFFF) == ent["crc32"]) and (n_written == ent["uncomp_sz"])
    if not crc_ok:
        tmp_out.unlink(missing_ok=True)
        raise RuntimeError(f"CRC32/size mismatch for {out_path.name}: got {crc & 0xFFFFFFFF:08x}/{n_written}, exp {ent['crc32']:08x}/{ent['uncomp_sz']}")
    tmp_out.replace(out_path)
    return {
        "status": "extracted_crc_ok", "file": out_path.name,
        "comp_mb": round(comp_sz / 1e6, 2), "uncomp_mb": round(n_written / 1e6, 2),
        "crc32": f"{crc & 0xFFFFFFFF:08x}", "elapsed_s": round(time.monotonic() - t0, 2),
    }


def probe_ngsim_open_urls() -> dict:
    """Quick read-only probe of USDOT NGSIM Lankershim/Peachtree Socrata API (5 rows only!)."""
    urls = {
        "ngsim_socrata_lankershim": "https://data.transportation.gov/resource/8ect-6jqj.json?location=lankershim&$limit=3",
        "ngsim_socrata_peachtree": "https://data.transportation.gov/resource/8ect-6jqj.json?location=peachtree&$limit=3",
    }
    res = {}
    for k, u in urls.items():
        try:
            req = Request(u, headers={"User-Agent": UA})
            with urlopen(req, timeout=20) as resp:
                body = resp.read(8192).decode("utf-8", errors="ignore")
                js = json.loads(body)
                res[k] = {"ok": True, "status": resp.status, "n_sample": len(js), "keys": list(js[0].keys()) if js else []}
        except Exception as e:
            res[k] = {"ok": False, "error": str(e)}
    return res


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--td-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/traffident_xtraffic/range_extracted")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v6_audit/r2_ingest")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()

    t0 = time.monotonic()
    td_dir = Path(args.td_dir)
    out_dir = Path(args.out_dir)
    td_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    total_sz, entries = probe_zip64_directory(URL)
    avail_2023_2024 = sorted(k for k in entries if ("2023_p" in k or "2024_p" in k))
    results = []
    for m in TARGET_MEMBERS:
        if m not in entries:
            results.append({"status": "missing_in_zip", "member": m})
            continue
        out_p = td_dir / Path(m).name
        r = extract_member_parallel(URL, entries[m], out_p, workers=args.workers)
        results.append(r)
        print(f"DONE {m}: {r}", flush=True)

    ngsim = probe_ngsim_open_urls()

    summary = {
        "stage": "v6_R2_1_traffident_prior_and_unopened_oct2024_ingest",
        "zip_total_gb": round(total_sz / 1e9, 3),
        "available_2023_2024_members": avail_2023_2024,
        "extracted_results": results,
        "ngsim_probe": ngsim,
        "unopened_test_outcome_inspected": False,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = out_dir / "v6_r2_ingest_summary.json"
    txt = json.dumps(summary, indent=2)
    out_p.write_text(txt, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(txt)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
