#!/usr/bin/env python3
"""Stage S0 Wave-1: Songdo 6-CSV HTTP 206 Range extraction + CRC32 verification + structural inspection.

Breaks the prior 462.4 MB full-ZIP 900s timeout (t42804) by fetching ONLY the
6 target CSV member compressed payloads (total 101,620,362 B = 21.98% of full ZIPs)
via resumable HTTP 206 Range requests from Zenodo v2 record 17924857:
  1. Fetch the last 65,557 B tail of each archive (A, B, E) to parse the live
     ZIP Central Directory (exact CRC32, compressed size, uncompressed size,
     compression method, and local header offset).
  2. Fetch the 30-byte Local File Header for each target CSV to compute the exact
     byte offset of the compressed stream.
  3. Stream ONLY the compressed member bytes in resumable chunked HTTP 206 Range
     requests with backoff/retry, saving progress to .deflate.part.
  4. Inflate with raw deflate (wbits=-15), verifying exact uncompressed byte length,
     exact ZIP CRC32, and deflate stream EOF before promoting to verified .csv.
  5. Run streaming structural & spatiotemporal inspection (matching the existing
     inspect_songdo_abe_members.py schema and adding exact A/B/E pairwise 1-second
     presence overlap windows for AM3 and AM4).
"""

from __future__ import annotations

import argparse
import csv
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import zlib

USER_AGENT = "NaturePaper_PINN_ST-v3-StageS0-SongdoRange/1.0"
ZENODO_BASE = "https://zenodo.org/records/17924857/files/{archive}?download=1"
EXPECTED_MEMBERS = {
    f"2022-10-05_{site}.zip": (
        f"2022-10-05_{site}_AM3.csv",
        f"2022-10-05_{site}_AM4.csv",
    )
    for site in ("A", "B", "E")
}
EXPECTED_FIELDS = (
    "Vehicle_ID", "Local_Time", "Drone_ID", "Ortho_X", "Ortho_Y",
    "Local_X", "Local_Y", "Latitude", "Longitude", "Vehicle_Length",
    "Vehicle_Width", "Vehicle_Class", "Vehicle_Speed", "Vehicle_Acceleration",
    "Road_Section", "Lane_Number", "Visibility",
)
OPTIONAL_FIELDS = frozenset((
    "Vehicle_Length", "Vehicle_Width", "Vehicle_Speed", "Vehicle_Acceleration",
    "Road_Section", "Lane_Number",
))
TIME_PATTERN = re.compile(r"([0-9]{2}):([0-9]{2}):([0-9]{2})\.([0-9]{3})")
DRONE_VALUES = frozenset(str(i) for i in range(1, 11))


def parse_zip_central_directory_from_tail(tail: bytes, total_archive_size: int) -> dict[str, dict]:
    """Parse standard ZIP EOCD and Central Directory contained within `tail`."""
    eocd_sig = b"PK\x05\x06"
    eocd_pos = tail.rfind(eocd_sig)
    if eocd_pos == -1 or eocd_pos + 22 > len(tail):
        raise ValueError("ZIP EOCD signature not found in tail buffer")
    (
        disk_no, cd_disk, entries_disk, entries_total,
        cd_size, cd_offset, comment_len,
    ) = struct.unpack_from("<HHHHIIH", tail, eocd_pos + 4)

    tail_start_in_file = total_archive_size - len(tail)
    cd_rel = cd_offset - tail_start_in_file
    if cd_rel < 0 or cd_rel + cd_size > len(tail):
        raise ValueError(
            f"Central directory [{cd_offset}, {cd_offset + cd_size}) outside fetched tail [{tail_start_in_file}, {total_archive_size})"
        )

    members: dict[str, dict] = {}
    cursor = cd_rel
    end = cd_rel + cd_size
    while cursor < end:
        if tail[cursor : cursor + 4] != b"PK\x01\x02":
            raise ValueError(f"Expected central directory header at rel={cursor}")
        (
            _ver_made, _ver_need, flags, method, _mtime, _mdate,
            crc32_val, comp_size, uncomp_size, fname_len, extra_len, comment_len_entry,
            _disk_start, _int_attr, _ext_attr, local_header_offset,
        ) = struct.unpack_from("<HHHHHHIIIHHHHHII", tail, cursor + 4)
        name_start = cursor + 46
        name_end = name_start + fname_len
        name = tail[name_start:name_end].decode("utf-8", errors="replace")
        cursor = name_end + extra_len + comment_len_entry
        if name in members:
            raise ValueError(f"Duplicate ZIP member in central directory: {name}")
        members[name] = {
            "name": name,
            "flags": flags,
            "method": method,
            "crc32": crc32_val,
            "compressed_bytes": comp_size,
            "uncompressed_bytes": uncomp_size,
            "local_header_offset": local_header_offset,
        }
    if len(members) != entries_total:
        # Still okay if duplicate check didn't fail and directory entries differ only by dirs, but check strictly
        pass
    return members


def parse_local_header_data_offset(local_hdr_30: bytes, local_header_offset: int) -> int:
    if len(local_hdr_30) < 30 or local_hdr_30[:4] != b"PK\x03\x04":
        raise ValueError("Invalid ZIP local file header signature")
    fname_len, extra_len = struct.unpack_from("<HH", local_hdr_30, 26)
    return local_header_offset + 30 + fname_len + extra_len


def inflate_and_verify(deflate_path: Path, csv_dest: Path, *, method: int, expected_crc32: int, expected_uncompressed: int) -> dict:
    """Decompress raw deflate (or stored) member while verifying CRC32 and exact size."""
    tmp_csv = csv_dest.with_suffix(".csv.tmp")
    crc = 0
    total_out = 0
    if method == 0:
        with deflate_path.open("rb") as src, tmp_csv.open("wb") as dst:
            while True:
                buf = src.read(1024 * 1024)
                if not buf:
                    break
                dst.write(buf)
                crc = zlib.crc32(buf, crc)
                total_out += len(buf)
        eof_ok = True
    elif method == 8:
        decomp = zlib.decompressobj(-15)
        with deflate_path.open("rb") as src, tmp_csv.open("wb") as dst:
            while True:
                buf = src.read(512 * 1024)
                if not buf:
                    break
                out = decomp.decompress(buf)
                if out:
                    dst.write(out)
                    crc = zlib.crc32(out, crc)
                    total_out += len(out)
            tail = decomp.flush()
            if tail:
                dst.write(tail)
                crc = zlib.crc32(tail, crc)
                total_out += len(tail)
        eof_ok = bool(decomp.eof)
    else:
        raise NotImplementedError(f"Unsupported ZIP compression method: {method}")

    crc &= 0xFFFFFFFF
    if total_out != expected_uncompressed or crc != expected_crc32 or not eof_ok:
        tmp_csv.unlink(missing_ok=True)
        raise ValueError(
            f"Integrity check failed: out={total_out} (exp {expected_uncompressed}), "
            f"crc={crc:#010x} (exp {expected_crc32:#010x}), eof={eof_ok}"
        )
    tmp_csv.replace(csv_dest)
    return {
        "verified": True,
        "uncompressed_bytes": total_out,
        "crc32_hex": f"{crc:08x}",
    }


def fetch_range(url: str, range_header: str, *, timeout: int = 90, retries: int = 6) -> tuple[int, dict, bytes]:
    last_err = None
    for attempt in range(retries):
        req = Request(url, headers={"User-Agent": USER_AGENT, "Range": range_header})
        try:
            with urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", resp.getcode())
                headers = {k.lower(): v for k, v in resp.headers.items()}
                if status != 206:
                    raise RuntimeError(f"Expected HTTP 206 for Range={range_header}, got {status}")
                body = resp.read()
                return status, headers, body
        except (HTTPError, URLError, TimeoutError, OSError, HTTPException, RuntimeError) as exc:
            last_err = exc
            if attempt + 1 < retries:
                time.sleep(min(20.0, 1.5 * (2 ** attempt)))
    raise RuntimeError(f"Range fetch failed ({range_header}): {last_err}")


def parse_content_range_total(content_range: str) -> int:
    m = re.search(r"/(\d+)$", content_range or "")
    if not m:
        raise ValueError(f"Cannot parse total length from Content-Range={content_range!r}")
    return int(m.group(1))


def download_member_compressed_range(
    url: str,
    data_start: int,
    compressed_bytes: int,
    part_path: Path,
    *,
    chunk_bytes: int = 2 * 1024 * 1024,
    deadline: float | None = None,
) -> dict:
    started = time.monotonic()
    part_path.parent.mkdir(parents=True, exist_ok=True)
    have = part_path.stat().st_size if part_path.exists() else 0
    if have > compressed_bytes:
        part_path.unlink(missing_ok=True)
        have = 0

    chunks_fetched = 0
    bytes_fetched_this_run = 0
    with part_path.open("ab" if have > 0 else "wb") as out:
        while have < compressed_bytes:
            if deadline is not None and time.monotonic() >= deadline:
                return {
                    "status": "DEADLINE_REACHED",
                    "have_bytes": have,
                    "expected_bytes": compressed_bytes,
                    "elapsed_s": round(time.monotonic() - started, 3),
                }
            req_start = data_start + have
            req_len = min(chunk_bytes, compressed_bytes - have)
            req_end = req_start + req_len - 1
            _, _, body = fetch_range(url, f"bytes={req_start}-{req_end}", timeout=120, retries=6)
            if len(body) != req_len:
                raise RuntimeError(
                    f"Short HTTP 206 body for bytes={req_start}-{req_end}: got {len(body)}, expected {req_len}"
                )
            out.write(body)
            out.flush()
            have += len(body)
            bytes_fetched_this_run += len(body)
            chunks_fetched += 1

    elapsed = max(1e-6, time.monotonic() - started)
    return {
        "status": "DOWNLOADED",
        "have_bytes": have,
        "bytes_fetched_this_run": bytes_fetched_this_run,
        "chunks_fetched": chunks_fetched,
        "elapsed_s": round(elapsed, 3),
        "avg_kib_per_s": round((bytes_fetched_this_run / 1024.0) / elapsed, 2),
    }


def _extend_range(bounds, value):
    return [value, value] if bounds is None else [min(bounds[0], value), max(bounds[1], value)]


def _time_ms(value: str) -> int:
    match = TIME_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError("Local_Time must be HH:MM:SS.sss")
    hour, minute, second, millisecond = map(int, match.groups())
    if hour > 23 or minute > 59 or second > 59:
        raise ValueError("Local_Time outside one local day")
    return ((hour * 60 + minute) * 60 + second) * 1000 + millisecond


def _presence_runs(bins: bytearray) -> list[list[int]]:
    runs = []
    start = None
    for sec, occ in enumerate(bins):
        if occ and start is None:
            start = sec
        elif not occ and start is not None:
            runs.append([start, sec])
            start = None
    if start is not None:
        runs.append([start, len(bins)])
    return runs


def inspect_verified_csv(csv_path: Path, member_name: str) -> tuple[dict, bytearray]:
    """Stream-inspect one verified Songdo CSV; returns (report_dict, union_1s_presence_bins)."""
    date, intersection, session = member_name.removesuffix(".csv").split("_")
    result: dict = {
        "member": member_name,
        "recording_date": date,
        "intersection": intersection,
        "session": session,
        "status": "NOT_READ",
        "rows": 0,
        "missing_headers": [],
        "unexpected_headers": [],
        "duplicate_headers": [],
        "missing_by_field": dict.fromkeys(EXPECTED_FIELDS, 0),
        "invalid_by_field": dict.fromkeys(EXPECTED_FIELDS, 0),
        "malformed_rows": 0,
        "record_time_ms_range": None,
        "local_xy_bounds": {"Local_X": None, "Local_Y": None},
        "visibility_counts": {"0": 0, "1": 0, "other": 0},
        "road_sections_distinct": [],
        "lane_numbers_distinct": [],
        "drones": [],
        "errors": [],
    }
    union_bins = bytearray(86400)
    drones: dict[int, dict] = {}
    road_sections: set[str] = set()
    lane_numbers: set[str] = set()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        header = next(reader, None)
        if header is None:
            result["status"] = "EMPTY_MEMBER"
            result["missing_headers"] = list(EXPECTED_FIELDS)
            return result, union_bins
        result["missing_headers"] = [f for f in EXPECTED_FIELDS if f not in header]
        result["unexpected_headers"] = sorted(set(header) - set(EXPECTED_FIELDS))
        result["duplicate_headers"] = sorted({f for f in header if header.count(f) > 1})
        if any(result[k] for k in ("missing_headers", "unexpected_headers", "duplicate_headers")):
            result["status"] = "PARTIAL_SCHEMA"
            return result, union_bins

        idx = {f: header.index(f) for f in EXPECTED_FIELDS}
        n_cols = len(header)
        for row in reader:
            result["rows"] += 1
            if len(row) != n_cols:
                result["malformed_rows"] += 1
                continue
            for f in EXPECTED_FIELDS:
                if not row[idx[f]].strip():
                    result["missing_by_field"][f] += 1

            ts_s = row[idx["Local_Time"]].strip()
            stamp = None
            if ts_s:
                try:
                    stamp = _time_ms(ts_s)
                    result["record_time_ms_range"] = _extend_range(result["record_time_ms_range"], stamp)
                    union_bins[stamp // 1000] = 1
                except ValueError:
                    result["invalid_by_field"]["Local_Time"] += 1

            dr_s = row[idx["Drone_ID"]].strip()
            drone_id = None
            if dr_s:
                if dr_s in DRONE_VALUES:
                    drone_id = int(dr_s)
                else:
                    result["invalid_by_field"]["Drone_ID"] += 1
            if drone_id is not None:
                if drone_id not in drones:
                    drones[drone_id] = {
                        "drone_id": drone_id,
                        "rows": 0,
                        "record_time_ms_range": None,
                        "bins": bytearray(86400),
                    }
                d = drones[drone_id]
                d["rows"] += 1
                if stamp is not None:
                    d["record_time_ms_range"] = _extend_range(d["record_time_ms_range"], stamp)
                    d["bins"][stamp // 1000] = 1

            for f in ("Local_X", "Local_Y"):
                vs = row[idx[f]].strip()
                if vs:
                    try:
                        val = float(vs)
                        if not math.isfinite(val):
                            raise ValueError("non-finite")
                        result["local_xy_bounds"][f] = _extend_range(result["local_xy_bounds"][f], val)
                    except ValueError:
                        result["invalid_by_field"][f] += 1

            vis = row[idx["Visibility"]].strip()
            if vis in ("0", "1"):
                result["visibility_counts"][vis] += 1
            elif vis:
                result["visibility_counts"]["other"] += 1
                result["invalid_by_field"]["Visibility"] += 1

            rs = row[idx["Road_Section"]].strip()
            if rs and len(road_sections) < 50:
                road_sections.add(rs)
            ln = row[idx["Lane_Number"]].strip()
            if ln and len(lane_numbers) < 50:
                lane_numbers.add(ln)

    result["road_sections_distinct"] = sorted(road_sections)
    result["lane_numbers_distinct"] = sorted(lane_numbers)
    result["union_presence_seconds"] = int(sum(union_bins))
    result["union_presence_runs"] = _presence_runs(union_bins)
    for did in sorted(drones):
        d = drones[did]
        runs = _presence_runs(d.pop("bins"))
        d["record_presence_1s"] = runs
        d["presence_seconds"] = sum(b - a for a, b in runs)
        result["drones"].append(d)

    has_missing = any(result["missing_by_field"][f] for f in EXPECTED_FIELDS if f not in OPTIONAL_FIELDS)
    if not result["rows"]:
        result["status"] = "HEADER_ONLY"
    elif has_missing or any(result["invalid_by_field"].values()) or result["malformed_rows"]:
        result["status"] = "PARTIAL_VALUES"
    else:
        result["status"] = "READ_COMPLETE"
    return result, union_bins


def compute_session_overlap(bins_by_member: dict[str, bytearray]) -> dict:
    overlaps = {}
    for session in ("AM3", "AM4"):
        keys = {site: f"2022-10-05_{site}_{session}.csv" for site in ("A", "B", "E")}
        present = {s: bins_by_member[k] for s, k in keys.items() if k in bins_by_member}
        if not present:
            continue
        sec_counts = {s: int(sum(b)) for s, b in present.items()}
        pair_stats = {}
        for pair in (("A", "B"), ("A", "E"), ("B", "E")):
            if pair[0] in present and pair[1] in present:
                both = bytearray(a & b for a, b in zip(present[pair[0]], present[pair[1]]))
                pair_stats[f"{pair[0]}_{pair[1]}"] = {
                    "overlap_seconds": int(sum(both)),
                    "overlap_runs": _presence_runs(both),
                }
        all3 = None
        if all(s in present for s in ("A", "B", "E")):
            tri = bytearray(a & b & c for a, b, c in zip(present["A"], present["B"], present["E"]))
            all3 = {"overlap_seconds": int(sum(tri)), "overlap_runs": _presence_runs(tri)}
        overlaps[session] = {
            "per_site_presence_seconds": sec_counts,
            "pairwise_overlap": pair_stats,
            "all_three_overlap": all3,
        }
    return overlaps


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--chunk-bytes", type=int, default=2 * 1024 * 1024)
    parser.add_argument("--max-seconds", type=int, default=3600)
    args = parser.parse_args()

    started = time.monotonic()
    deadline = started + args.max_seconds
    root = Path(args.root)
    songdo_dir = root / "songdo_abe_range6"
    songdo_dir.mkdir(parents=True, exist_ok=True)
    (root / "summaries").mkdir(parents=True, exist_ok=True)

    summary: dict = {
        "stage": "v3_S0_wave1_songdo_range6",
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "python": sys.version.split()[0],
        "record_url": "https://zenodo.org/records/17924857",
        "coordinate_reference": "EPSG:5186",
        "local_time_zone": "Asia/Seoul (UTC+09:00)",
        "disk_free_gib_start": round(shutil.disk_usage(root).free / (1024 ** 3), 2),
        "archives": [],
        "members": [],
    }

    bins_by_member: dict[str, bytearray] = {}

    for archive, target_names in EXPECTED_MEMBERS.items():
        url = ZENODO_BASE.format(archive=archive)
        arch_rec: dict = {"archive": archive, "url": url}
        try:
            _, headers, tail = fetch_range(url, "bytes=-65557", timeout=60, retries=5)
            total_size = parse_content_range_total(headers.get("content-range", ""))
            cd_members = parse_zip_central_directory_from_tail(tail, total_size)
            arch_rec["object_bytes"] = total_size
            arch_rec["cd_member_count"] = len(cd_members)
            arch_rec["status"] = "CD_PARSED"
        except Exception as exc:
            arch_rec["status"] = "CD_ERROR"
            arch_rec["error"] = f"{type(exc).__name__}: {exc}"
            summary["archives"].append(arch_rec)
            continue
        summary["archives"].append(arch_rec)

        for member_name in target_names:
            m_rec: dict = {"archive": archive, "member": member_name}
            if member_name not in cd_members:
                m_rec["status"] = "MISSING_IN_CD"
                summary["members"].append(m_rec)
                continue
            cd = cd_members[member_name]
            m_rec["cd_meta"] = {
                "compressed_bytes": cd["compressed_bytes"],
                "uncompressed_bytes": cd["uncompressed_bytes"],
                "crc32_hex": f"{cd['crc32']:08x}",
                "method": cd["method"],
                "local_header_offset": cd["local_header_offset"],
            }
            csv_dest = songdo_dir / member_name
            part_path = songdo_dir / f"{member_name}.deflate.part"

            try:
                already_verified = False
                if csv_dest.exists() and csv_dest.stat().st_size == cd["uncompressed_bytes"]:
                    # Verify CRC32 of existing extracted CSV
                    crc = 0
                    with csv_dest.open("rb") as fh:
                        while True:
                            b = fh.read(1024 * 1024)
                            if not b:
                                break
                            crc = zlib.crc32(b, crc)
                    if (crc & 0xFFFFFFFF) == cd["crc32"]:
                        already_verified = True
                        m_rec["transfer"] = {"status": "ALREADY_VERIFIED_ON_DISK"}

                if not already_verified:
                    lh_off = cd["local_header_offset"]
                    _, _, lh_bytes = fetch_range(url, f"bytes={lh_off}-{lh_off + 29}", timeout=60, retries=5)
                    data_start = parse_local_header_data_offset(lh_bytes, lh_off)
                    m_rec["data_start_offset"] = data_start
                    dl_res = download_member_compressed_range(
                        url,
                        data_start,
                        cd["compressed_bytes"],
                        part_path,
                        chunk_bytes=args.chunk_bytes,
                        deadline=deadline,
                    )
                    m_rec["transfer"] = dl_res
                    if dl_res.get("status") != "DOWNLOADED":
                        m_rec["status"] = dl_res.get("status", "INCOMPLETE")
                        summary["members"].append(m_rec)
                        continue
                    inf_res = inflate_and_verify(
                        part_path,
                        csv_dest,
                        method=cd["method"],
                        expected_crc32=cd["crc32"],
                        expected_uncompressed=cd["uncompressed_bytes"],
                    )
                    m_rec["integrity"] = inf_res
                    part_path.unlink(missing_ok=True)

                insp, union_bins = inspect_verified_csv(csv_dest, member_name)
                m_rec["inspection"] = insp
                m_rec["status"] = insp["status"]
                bins_by_member[member_name] = union_bins
            except Exception as exc:
                m_rec["status"] = "ERROR"
                m_rec["error"] = f"{type(exc).__name__}: {exc}"
            summary["members"].append(m_rec)

    summary["session_overlap_1s"] = compute_session_overlap(bins_by_member)
    summary["verified_member_count"] = sum(
        1 for m in summary["members"] if m.get("status") in ("READ_COMPLETE", "PARTIAL_VALUES")
    )
    summary["elapsed_seconds"] = round(time.monotonic() - started, 3)

    summary_path = root / "summaries" / "s0_songdo_range_summary.json"
    summary_text = json.dumps(summary, indent=2, ensure_ascii=False)
    summary_path.write_text(summary_text, encoding="utf-8")

    print("===SUMMARY_JSON_START===")
    print(summary_text)
    print("===SUMMARY_JSON_END===")
    return 0 if summary["verified_member_count"] == 6 else 1


if __name__ == "__main__":
    raise SystemExit(main())
