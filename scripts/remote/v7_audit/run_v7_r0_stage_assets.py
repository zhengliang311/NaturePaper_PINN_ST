#!/usr/bin/env python3
"""v7.0 Stage V7-0: Pure I/O Staging of Official Supporting Assets on gpu2 (ZERO Outcome Peeking!).

1. Extracts genuinely NEVER-BEFORE-OPENED `year_2024/year_2024/2024_p11.npy` via 16-thread HTTP 206
   ZIP64 range extraction with strict CRC32 integrity verification (NO outcome reading!).
2. Downloads official USDOT FHWA NGSIM supporting files from data.transportation.gov (8ect-6jqj):
   - Lankershim_Blvd_Metadata_Documentation.pdf
   - Peachtree-Street-Atlanta-GA.zip (inspects & extracts official signal timing & geometry files)
   - Algorithms_and_Reports.zip (inspects documentation index)
   - Per-vehicle exact (location, vehicle_id, v_length, v_width, v_class) lookup table via Socrata API
3. Emits a compact staging manifest JSON with exact file sizes, SHA256/CRC32, and ZIP member lists.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import hashlib
import json
from pathlib import Path
import struct
import time
from urllib.parse import quote
from urllib.request import Request, urlopen
import zipfile
import zlib

KAGGLE_URL = "https://www.kaggle.com/api/v1/datasets/download/gpxlcj/xtraffic"
UA_KAGGLE = "Mozilla/5.0 (X11; Linux x86_64) NaturePaper_PINN_ST/7.0"
UA_DOT = "curl/8.4.0"

NGSIM_FILES = [
    (
        "Lankershim_Blvd_Metadata_Documentation.pdf",
        "https://data.transportation.gov/api/views/8ect-6jqj/files/38de7132-edbb-44ea-b9c5-c53b33317ee5?download=true&filename=Lankershim_Blvd_Metadata_Documentation.pdf",
    ),
    (
        "Peachtree-Street-Atlanta-GA.zip",
        "https://data.transportation.gov/api/views/8ect-6jqj/files/7244a8b5-077f-4851-bc06-3cfc7a75f0b0?download=true&filename=Peachtree-Street-Atlanta-GA.zip",
    ),
    (
        "Algorithms_and_Reports.zip",
        "https://data.transportation.gov/api/views/8ect-6jqj/files/fe9732c7-064f-4133-ac25-ac38c3a0048a?download=true&filename=Algorithms_and_Reports.zip",
    ),
]


def fetch_range(url: str, start: int, end: int, ua: str = UA_KAGGLE, timeout: int = 90, retries: int = 8) -> bytes:
    expected = end - start + 1
    last_err = None
    for attempt in range(retries):
        req = Request(url, headers={"User-Agent": ua, "Range": f"bytes={start}-{end}"})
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
    req = Request(url, headers={"User-Agent": UA_KAGGLE, "Range": "bytes=0-1"})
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
        ep = 0
        while ep + 4 <= len(extra):
            hid, hsz = struct.unpack_from("<HH", extra, ep)
            ep += 4
            if hid == 0x0001:
                fp = ep
                if uncomp_sz == 0xFFFFFFFF and fp + 8 <= ep + hsz:
                    uncomp_sz = struct.unpack_from("<Q", extra, fp)[0]
                    fp += 8
                if comp_sz == 0xFFFFFFFF and fp + 8 <= ep + hsz:
                    comp_sz = struct.unpack_from("<Q", extra, fp)[0]
                    fp += 8
                if lh_off == 0xFFFFFFFF and fp + 8 <= ep + hsz:
                    lh_off = struct.unpack_from("<Q", extra, fp)[0]
                    fp += 8
            ep += hsz
        entries[name] = {
            "name": name,
            "method": comp_method,
            "crc32": crc32_exp,
            "comp_sz": comp_sz,
            "uncomp_sz": uncomp_sz,
            "lh_off": lh_off,
        }
        pos += 46 + nlen + xlen + clen
    return total_size, entries


def extract_member_parallel(url: str, ent: dict, out_path: Path, workers: int = 16, chunk_mb: int = 4) -> dict:
    t0 = time.monotonic()
    if out_path.exists() and out_path.stat().st_size == ent["uncomp_sz"]:
        crc = 0
        with out_path.open("rb") as f:
            while True:
                b = f.read(4 * 1024 * 1024)
                if not b:
                    break
                crc = zlib.crc32(b, crc)
        if (crc & 0xFFFFFFFF) == ent["crc32"]:
            return {
                "status": "cached_crc_ok",
                "file": out_path.name,
                "size_mb": round(ent["uncomp_sz"] / 1e6, 2),
                "elapsed_s": round(time.monotonic() - t0, 2),
            }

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
                _, rel_off = futs[fut]
                buf = fut.result()
                wf.seek(rel_off)
                wf.write(buf)

    tmp_out = out_path.with_suffix(".npy.tmp")
    crc = 0
    n_written = 0
    if ent["method"] == 0:
        with tmp_comp.open("rb") as rf, tmp_out.open("wb") as wf:
            while True:
                b = rf.read(4 * 1024 * 1024)
                if not b:
                    break
                wf.write(b)
                crc = zlib.crc32(b, crc)
                n_written += len(b)
    elif ent["method"] == 8:
        dec = zlib.decompressobj(-zlib.MAX_WBITS)
        with tmp_comp.open("rb") as rf, tmp_out.open("wb") as wf:
            while True:
                b = rf.read(4 * 1024 * 1024)
                if not b:
                    break
                u = dec.decompress(b)
                if u:
                    wf.write(u)
                    crc = zlib.crc32(u, crc)
                    n_written += len(u)
            u = dec.flush()
            if u:
                wf.write(u)
                crc = zlib.crc32(u, crc)
                n_written += len(u)
    else:
        raise RuntimeError(f"Unsupported zip method {ent['method']}")

    tmp_comp.unlink(missing_ok=True)
    if n_written != ent["uncomp_sz"] or (crc & 0xFFFFFFFF) != ent["crc32"]:
        tmp_out.unlink(missing_ok=True)
        raise RuntimeError(f"CRC/size mismatch for {out_path.name}: {n_written}/{ent['uncomp_sz']} crc={crc & 0xFFFFFFFF:#x}/{ent['crc32']:#x}")
    tmp_out.replace(out_path)
    return {
        "status": "extracted_crc_ok",
        "file": out_path.name,
        "size_mb": round(n_written / 1e6, 2),
        "crc32": f"{ent['crc32']:08x}",
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def download_file(url: str, dst: Path, ua: str = UA_DOT) -> dict:
    t0 = time.monotonic()
    if dst.exists() and dst.stat().st_size > 1000:
        sha = hashlib.sha256(dst.read_bytes()).hexdigest()[:16]
        return {"status": "cached", "file": dst.name, "size_bytes": dst.stat().st_size, "sha256_16": sha}
    req = Request(url, headers={"User-Agent": ua})
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    h = hashlib.sha256()
    n = 0
    with urlopen(req, timeout=180) as resp, tmp.open("wb") as wf:
        while True:
            b = resp.read(262144)
            if not b:
                break
            wf.write(b)
            h.update(b)
            n += len(b)
    tmp.replace(dst)
    return {"status": "downloaded", "file": dst.name, "size_bytes": n, "sha256_16": h.hexdigest()[:16], "elapsed_s": round(time.monotonic() - t0, 2)}


def fetch_ngsim_vehicle_lengths(out_csv: Path) -> dict:
    """Pull exact per-vehicle (location, vehicle_id, v_length, v_width, v_class) from USDOT Socrata 8ect-6jqj."""
    t0 = time.monotonic()
    rows_all = []
    for loc in ("lankershim", "peachtree"):
        offset = 0
        while True:
            q_sel = quote("location,vehicle_id,v_length,v_width,v_class")
            q_whr = quote(f"location='{loc}'")
            q_grp = quote("location,vehicle_id,v_length,v_width,v_class")
            url = (
                f"https://data.transportation.gov/resource/8ect-6jqj.json?"
                f"%24select={q_sel}&%24where={q_whr}&%24group={q_grp}&%24limit=50000&%24offset={offset}"
            )
            req = Request(url, headers={"User-Agent": UA_DOT})
            with urlopen(req, timeout=90) as resp:
                batch = json.loads(resp.read().decode("utf-8"))
            if not batch:
                break
            rows_all.extend(batch)
            if len(batch) < 50000:
                break
            offset += 50000
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["location", "vehicle_id", "v_length", "v_width", "v_class"])
        w.writeheader()
        for r in rows_all:
            w.writerow({k: r.get(k, "") for k in ("location", "vehicle_id", "v_length", "v_width", "v_class")})
    return {
        "file": out_csv.name,
        "n_rows": len(rows_all),
        "n_lankershim": sum(1 for r in rows_all if r.get("location") == "lankershim"),
        "n_peachtree": sum(1 for r in rows_all if r.get("location") == "peachtree"),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--td-dir", required=True)
    ap.add_argument("--ngsim-dir", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--skip-traffident", action="store_true")
    args = ap.parse_args()

    t0 = time.monotonic()
    td_dir = Path(args.td_dir)
    ng_dir = Path(args.ngsim_dir)
    td_dir.mkdir(parents=True, exist_ok=True)
    ng_dir.mkdir(parents=True, exist_ok=True)

    report: dict = {"stage": "V7-0_asset_staging", "traffident": {}, "ngsim_official": {}}

    # 1. TraffiDent genuinely unopened 2024_p11.npy (PURE I/O + CRC32 ONLY!)
    if not args.skip_traffident:
        _, ents = probe_zip64_directory(KAGGLE_URL)
        target = "year_2024/year_2024/2024_p11.npy"
        assert target in ents, f"Missing {target} in TraffiDent ZIP64 directory"
        report["traffident"]["2024_p11"] = extract_member_parallel(KAGGLE_URL, ents[target], td_dir / "2024_p11.npy", workers=16)

    # 2. Official USDOT FHWA NGSIM supporting files + vehicle lengths
    for fname, url in NGSIM_FILES:
        dst = ng_dir / fname
        info = download_file(url, dst)
        if fname.endswith(".zip"):
            with zipfile.ZipFile(dst, "r") as zf:
                members = [{"name": zi.filename, "size": zi.file_size} for zi in zf.infolist()]
                info["n_members"] = len(members)
                info["members"] = members[:150]
                # Extract non-video small supporting docs/timing/geometry files (< 5 MB each)
                ext_dir = ng_dir / dst.stem
                ext_dir.mkdir(parents=True, exist_ok=True)
                extracted = []
                for zi in zf.infolist():
                    low = zi.filename.lower()
                    if zi.is_dir():
                        continue
                    if zi.file_size <= 5_000_000 and any(
                        low.endswith(ext) for ext in (".txt", ".csv", ".xls", ".xlsx", ".pdf", ".doc", ".xml", ".dat", ".prn", ".htm", ".html")
                    ):
                        zf.extract(zi, ext_dir)
                        extracted.append({"name": zi.filename, "size": zi.file_size})
                info["extracted_docs"] = extracted
        report["ngsim_official"][fname] = info

    report["ngsim_official"]["vehicle_lengths"] = fetch_ngsim_vehicle_lengths(ng_dir / "ngsim_vehicle_lengths.csv")
    report["elapsed_s"] = round(time.monotonic() - t0, 2)

    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "elapsed_s": report["elapsed_s"], "out": str(out_p)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
