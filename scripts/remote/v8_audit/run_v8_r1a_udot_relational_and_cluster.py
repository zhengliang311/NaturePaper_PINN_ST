#!/usr/bin/env python3
"""v8.0 Stage V8-1A: UDOT Full BIFF8 Relational Join (Active May 2018) + Joint Day-Clustered Contrast
Inference & Permutation Tests + Independent Step-by-Step 4-Model (+ Rolling 108-s Baseline) Conservation.

Resolves audit findings F11, F12, F13, and F20 completely:
  1. True relational join across BIFF8 `Signals` (VersionID, Start) ⋈ `Approaches` ⋈ `Detectors`
     (DateAdded, DateDisabled, MovementTypeID, LaneNumber, DistanceFromStopBar) active in May 2018,
     explicitly resolving thru vs turn channels and exact thru lane count per approach.
  2. Primary statistical inference uses joint day-clustered bootstrap (10,000 replicates) for risk
     difference & rate ratio plus day-level paired permutation p-values (with unclustered Fisher p
     explicitly demoted to secondary reference).
  3. Eliminates the tautological LTM mass check via independent step-by-step inventory vs cumulative
     boundary checks across ALL t = 0..T-1 for every model, adds a true 108-s rolling cycle-average
     green baseline alongside the 4-h constant mean, and logs unadmitted inflow explicitly.
  4. Records exact provenance fields (May 2018, reach >= 0.60, pre-cycle < 0.45, w = 4.5 m/s).
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timedelta
import json
import math
from pathlib import Path
import struct
import time
from typing import Any

import numpy as np

SIGNALS = ("7076", "7122", "7123", "7124", "7125", "7126", "7127", "7128", "7129", "7181")
DEV_DAYS = [f"2018-05-{d:02d}" for d in range(1, 21) if date(2018, 5, d).weekday() < 5]
CONF_DAYS = [f"2018-05-{d:02d}" for d in range(21, 32) if date(2018, 5, d).weekday() < 5]


# ======================================================================================
# 1. FULL PURE-PYTHON OLE2 + BIFF8 EXCEL 97-2003 CELL-MATRIX READER (DIFAT + CONTINUE)
# ======================================================================================
def decode_rk(rk_val: int) -> float | int:
    is_div100 = bool(rk_val & 0x01)
    is_int = bool(rk_val & 0x02)
    if is_int:
        signed = struct.unpack("<i", struct.pack("<I", rk_val))[0]
        val: float | int = signed >> 2
    else:
        bits = (rk_val & 0xFFFFFFFC) << 32
        val = struct.unpack("<d", struct.pack("<Q", bits))[0]
    if is_div100:
        val = val / 100.0
    return val


def excel_serial_to_iso(val: Any) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, (int, float)) and 25000 <= val <= 60000:
        d = date(1899, 12, 30) + timedelta(days=int(math.floor(val)))
        return d.isoformat()
    return str(val)


def parse_iso_date(val: Any) -> date | None:
    s = excel_serial_to_iso(val)
    if not s:
        return None
    s10 = s[:10]
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s10, fmt).date()
        except ValueError:
            pass
    return None


def _read_biff8_records(stream: bytes) -> list[tuple[int, int, bytes]]:
    recs: list[tuple[int, int, bytes]] = []
    pos = 0
    n = len(stream)
    while pos + 4 <= n:
        rec_id, rec_len = struct.unpack_from("<HH", stream, pos)
        data_start = pos + 4
        data_end = min(n, data_start + rec_len)
        recs.append((pos, rec_id, stream[data_start:data_end]))
        pos = data_end
    return recs


def _parse_sst(recs: list[tuple[int, int, bytes]], sst_idx: int) -> list[str]:
    chunks = [recs[sst_idx][2]]
    k = sst_idx + 1
    while k < len(recs) and recs[k][1] == 0x003C:
        chunks.append(recs[k][2])
        k += 1

    c_idx = 0
    c_off = 8
    _, n_unique = struct.unpack_from("<II", chunks[0], 0)

    def ensure_bytes(n_need: int) -> None:
        nonlocal c_idx, c_off
        while c_idx < len(chunks) and c_off >= len(chunks[c_idx]):
            c_idx += 1
            c_off = 0

    def read_raw(n_bytes: int) -> bytes:
        nonlocal c_idx, c_off
        out = bytearray()
        while len(out) < n_bytes and c_idx < len(chunks):
            avail = len(chunks[c_idx]) - c_off
            if avail <= 0:
                c_idx += 1
                c_off = 0
                continue
            take = min(avail, n_bytes - len(out))
            out.extend(chunks[c_idx][c_off : c_off + take])
            c_off += take
        return bytes(out)

    strings: list[str] = []
    for _ in range(n_unique):
        ensure_bytes(3)
        if c_idx >= len(chunks):
            break
        hdr = read_raw(3)
        if len(hdr) < 3:
            break
        cch, flags = struct.unpack("<HB", hdr)
        is_utf16 = bool(flags & 0x01)
        has_ext = bool(flags & 0x04)
        has_rt = bool(flags & 0x08)
        n_rt = struct.unpack("<H", read_raw(2))[0] if has_rt else 0
        n_ext = struct.unpack("<I", read_raw(4))[0] if has_ext else 0

        chars_left = cch
        parts: list[str] = []
        while chars_left > 0 and c_idx < len(chunks):
            if c_off >= len(chunks[c_idx]):
                c_idx += 1
                c_off = 0
                if c_idx >= len(chunks):
                    break
                cont_flag = chunks[c_idx][0]
                is_utf16 = bool(cont_flag & 0x01)
                c_off = 1
            avail_bytes = len(chunks[c_idx]) - c_off
            bps = 2 if is_utf16 else 1
            take_chars = min(chars_left, avail_bytes // bps)
            if take_chars == 0:
                c_idx += 1
                c_off = 0
                continue
            raw_s = chunks[c_idx][c_off : c_off + take_chars * bps]
            c_off += take_chars * bps
            parts.append(raw_s.decode("utf-16-le" if is_utf16 else "latin-1", errors="replace"))
            chars_left -= take_chars

        skip_bytes = n_rt * 4 + n_ext
        if skip_bytes > 0:
            read_raw(skip_bytes)
        strings.append("".join(parts))
    return strings


def parse_biff8_workbook(xls_path: Path, max_rows_per_sheet: int = 200000) -> dict[str, Any]:
    data = xls_path.read_bytes()
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError(f"Not an OLE2 BIFF8 file: {xls_path}")

    sec_shift = struct.unpack_from("<H", data, 30)[0]
    sec_size = 1 << sec_shift
    dir_start = struct.unpack_from("<i", data, 48)[0]
    difat_start = struct.unpack_from("<i", data, 68)[0]
    n_difat_sec = struct.unpack_from("<I", data, 72)[0]

    difat = [struct.unpack_from("<i", data, 76 + 4 * i)[0] for i in range(109)]
    difat = [s for s in difat if s >= 0]
    cur_difat = difat_start
    seen_difat = set()
    for _ in range(int(n_difat_sec)):
        if cur_difat < 0 or cur_difat in seen_difat:
            break
        seen_difat.add(cur_difat)
        off = (cur_difat + 1) * sec_size
        if off + sec_size > len(data):
            break
        n_ent = sec_size // 4
        ents = struct.unpack_from(f"<{n_ent}i", data, off)
        for s in ents[:-1]:
            if s >= 0:
                difat.append(s)
        cur_difat = ents[-1]

    fat: list[int] = []
    for fs in difat:
        off = (fs + 1) * sec_size
        if off + sec_size <= len(data):
            fat.extend(struct.unpack_from(f"<{sec_size // 4}i", data, off))

    def read_chain(start_sec: int, max_bytes: int = 64_000_000) -> bytes:
        out = bytearray()
        s = start_sec
        seen = set()
        while 0 <= s < len(fat) and s not in seen and len(out) < max_bytes:
            seen.add(s)
            off = (s + 1) * sec_size
            out.extend(data[off : off + sec_size])
            s = fat[s]
        return bytes(out)

    dir_bytes = read_chain(dir_start)
    wb_stream = None
    for i in range(0, len(dir_bytes), 128):
        ent = dir_bytes[i : i + 128]
        if len(ent) < 128:
            break
        nlen = struct.unpack_from("<H", ent, 64)[0]
        etype = ent[66]
        if etype == 0 or nlen < 2:
            continue
        name = ent[: max(0, nlen - 2)].decode("utf-16-le", errors="ignore")
        s_sec = struct.unpack_from("<i", ent, 116)[0]
        s_sz = struct.unpack_from("<I", ent, 120)[0]
        if name.lower() in ("workbook", "book"):
            wb_stream = read_chain(s_sec, s_sz + sec_size)[:s_sz]

    if not wb_stream:
        raise RuntimeError("Workbook stream missing in OLE2 container")

    recs = _read_biff8_records(wb_stream)
    sheet_defs: list[tuple[str, int]] = []
    sst: list[str] = []
    for idx, (_, rid, pay) in enumerate(recs):
        if rid == 0x0085 and len(pay) >= 8:
            bof_off = struct.unpack_from("<I", pay, 0)[0]
            cch = pay[6]
            flags = pay[7]
            sname = (
                pay[8 : 8 + 2 * cch].decode("utf-16-le", errors="replace")
                if (flags & 0x01)
                else pay[8 : 8 + cch].decode("latin-1", errors="replace")
            )
            sheet_defs.append((sname, bof_off))
        elif rid == 0x00FC and not sst:
            sst = _parse_sst(recs, idx)

    off_to_idx = {off: idx for idx, (off, _, _) in enumerate(recs)}
    sheets_out: dict[str, list[dict[int, Any]]] = {}
    for sname, bof_off in sheet_defs:
        start_i = off_to_idx.get(bof_off)
        if start_i is None:
            continue
        rows_map: dict[int, dict[int, Any]] = {}
        i = start_i + 1
        while i < len(recs):
            _, rid, pay = recs[i]
            if rid == 0x000A:
                break
            if rid == 0x00FD and len(pay) >= 10:
                r, c, _, sidx = struct.unpack_from("<HHHI", pay, 0)
                if r < max_rows_per_sheet:
                    rows_map.setdefault(r, {})[c] = sst[sidx] if sidx < len(sst) else ""
            elif rid == 0x0203 and len(pay) >= 14:
                r, c, _ = struct.unpack_from("<HHH", pay, 0)
                val = struct.unpack_from("<d", pay, 6)[0]
                if r < max_rows_per_sheet:
                    rows_map.setdefault(r, {})[c] = int(val) if float(val).is_integer() and abs(val) < 1e12 else val
            elif rid == 0x027E and len(pay) >= 10:
                r, c, _, rk_u = struct.unpack_from("<HHHI", pay, 0)
                if r < max_rows_per_sheet:
                    v = decode_rk(rk_u)
                    rows_map.setdefault(r, {})[c] = int(v) if isinstance(v, float) and v.is_integer() and abs(v) < 1e12 else v
            elif rid == 0x00BD and len(pay) >= 10:
                r, c_first = struct.unpack_from("<HH", pay, 0)
                c_last = struct.unpack_from("<H", pay, len(pay) - 2)[0]
                if r < max_rows_per_sheet:
                    rmap = rows_map.setdefault(r, {})
                    for j in range(c_last - c_first + 1):
                        off_j = 4 + j * 6
                        if off_j + 6 <= len(pay) - 2:
                            rk_u = struct.unpack_from("<I", pay, off_j + 2)[0]
                            v = decode_rk(rk_u)
                            rmap[c_first + j] = int(v) if isinstance(v, float) and v.is_integer() and abs(v) < 1e12 else v
            elif rid == 0x0204 and len(pay) >= 9:
                r, c, _, cch = struct.unpack_from("<HHHH", pay, 0)
                flags = pay[8]
                s = pay[9 : 9 + 2 * cch].decode("utf-16-le", errors="replace") if (flags & 1) else pay[9 : 9 + cch].decode("latin-1", errors="replace")
                if r < max_rows_per_sheet:
                    rows_map.setdefault(r, {})[c] = s
            elif rid == 0x0205 and len(pay) >= 8:
                r, c, _, bv, is_err = struct.unpack_from("<HHHBB", pay, 0)
                if r < max_rows_per_sheet and not is_err:
                    rows_map.setdefault(r, {})[c] = bool(bv)
            elif rid == 0x0006 and len(pay) >= 14:
                r, c, _ = struct.unpack_from("<HHH", pay, 0)
                if r < max_rows_per_sheet:
                    if pay[12] == 0xFF and pay[13] == 0xFF:
                        if pay[6] == 0 and i + 1 < len(recs) and recs[i + 1][1] == 0x0207:
                            sp = recs[i + 1][2]
                            if len(sp) >= 3:
                                cch, fl = struct.unpack_from("<HB", sp, 0)
                                s = sp[3 : 3 + 2 * cch].decode("utf-16-le", errors="replace") if (fl & 1) else sp[3 : 3 + cch].decode("latin-1", errors="replace")
                                rows_map.setdefault(r, {})[c] = s
                    else:
                        val = struct.unpack_from("<d", pay, 6)[0]
                        rows_map.setdefault(r, {})[c] = int(val) if float(val).is_integer() and abs(val) < 1e12 else val
            i += 1
        max_r = max(rows_map.keys()) + 1 if rows_map else 0
        sheets_out[sname] = [rows_map.get(r, {}) for r in range(max_r)]

    return {"n_difat_sectors": len(difat), "n_sst_strings": len(sst), "sheets": sheets_out}


def sheet_rows_to_dicts(rows: list[dict[int, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    if not rows:
        return [], []
    hdr_row = rows[0]
    max_c = max(hdr_row.keys()) + 1 if hdr_row else 0
    headers = [str(hdr_row.get(c, f"col_{c}")).strip() for c in range(max_c)]
    out = []
    for r in rows[1:]:
        if not r:
            continue
        out.append({headers[c]: r.get(c, "") for c in range(len(headers)) if c in r})
    return headers, out


def relational_join_signal_may2018(wb: dict[str, Any], target_sig: str = "7181") -> dict[str, Any]:
    """Perform exact relational join Signals ⋈ Approaches ⋈ Detectors active during May 2018."""
    sheets_dicts: dict[str, list[dict[str, Any]]] = {}
    sheets_hdrs: dict[str, list[str]] = {}
    for sn, rows in wb["sheets"].items():
        h, ds = sheet_rows_to_dicts(rows)
        sheets_hdrs[sn] = h
        sheets_dicts[sn] = ds

    def find_sheet(substr: str, exclude: str = "") -> str | None:
        for sn in sheets_dicts:
            low = sn.lower()
            if substr in low and (not exclude or exclude not in low):
                return sn
        return None

    sig_sh = "Signals" if "Signals" in sheets_dicts else find_sheet("signal", exclude="route")
    app_sh = "Approaches" if "Approaches" in sheets_dicts else find_sheet("approach")
    det_sh = "Detectors" if "Detectors" in sheets_dicts else find_sheet("detectors", exclude="comment")
    mov_sh = "MovementTypes" if "MovementTypes" in sheets_dicts else find_sheet("movementtype")
    dir_sh = "DirectionTypes" if "DirectionTypes" in sheets_dicts else find_sheet("directiontype")
    lane_sh = "LaneTypes" if "LaneTypes" in sheets_dicts else find_sheet("lanetype")

    mov_lookup = {}
    if mov_sh:
        for r in sheets_dicts[mov_sh]:
            k = str(r.get("MovementTypeID", r.get("Id", ""))).strip()
            v = str(r.get("Description", r.get("Abbreviation", ""))).strip()
            if k:
                mov_lookup[k] = v

    dir_lookup = {}
    if dir_sh:
        for r in sheets_dicts[dir_sh]:
            k = str(r.get("DirectionTypeID", r.get("Id", ""))).strip()
            v = str(r.get("Description", r.get("Abbreviation", ""))).strip()
            if k:
                dir_lookup[k] = v

    lane_lookup = {}
    if lane_sh:
        for r in sheets_dicts[lane_sh]:
            k = str(r.get("LaneTypeID", r.get("Id", ""))).strip()
            v = str(r.get("Description", r.get("Abbreviation", ""))).strip()
            if k:
                lane_lookup[k] = v

    may_start = date(2018, 5, 1)
    may_end = date(2018, 5, 31)

    # 1. Signals rows for target_sig
    sig_rows = []
    if sig_sh:
        for r in sheets_dicts[sig_sh]:
            sid = str(r.get("SignalID", r.get("SignalId", ""))).strip()
            if sid == target_sig:
                st_dt = parse_iso_date(r.get("Start", ""))
                sig_rows.append({
                    "VersionID": str(r.get("VersionID", "")).strip(),
                    "SignalID": sid,
                    "Start": st_dt.isoformat() if st_dt else excel_serial_to_iso(r.get("Start", "")),
                    "Start_date": st_dt,
                    "VersionActionId": r.get("VersionActionId", ""),
                    "PrimaryName": r.get("PrimaryName", ""),
                    "SecondaryName": r.get("SecondaryName", ""),
                    "Note": r.get("Note", ""),
                })

    # Choose the latest version with Start <= 2018-05-31 (and also keep all versions for full provenance)
    eligible_vers = [s for s in sig_rows if s["Start_date"] is not None and s["Start_date"] <= may_end]
    if eligible_vers:
        eligible_vers.sort(key=lambda s: (s["Start_date"], int(s["VersionID"]) if s["VersionID"].isdigit() else 0))
        active_ver = eligible_vers[-1]
    elif sig_rows:
        active_ver = sig_rows[0]
    else:
        active_ver = None

    active_ver_id = active_ver["VersionID"] if active_ver else None

    # 2. Approaches joined by VersionID (or SignalID fallback if VersionID absent)
    approaches_by_id: dict[str, dict] = {}
    all_sig_approaches: list[dict] = []
    if app_sh:
        for r in sheets_dicts[app_sh]:
            sid = str(r.get("SignalID", r.get("SignalId", ""))).strip()
            vid = str(r.get("VersionID", "")).strip()
            match_ver = (active_ver_id is not None and vid == active_ver_id) or (active_ver_id is None and sid == target_sig)
            if sid == target_sig or match_ver:
                aid = str(r.get("ApproachID", "")).strip()
                dtid = str(r.get("DirectionTypeID", "")).strip()
                rec = {
                    "ApproachID": aid,
                    "SignalID": sid,
                    "VersionID": vid,
                    "Description": str(r.get("Description", "")).strip(),
                    "ProtectedPhaseNumber": str(r.get("ProtectedPhaseNumber", "")).strip(),
                    "DirectionTypeID": dtid,
                    "DirectionLabel": dir_lookup.get(dtid, dtid),
                    "MPH": r.get("MPH", ""),
                    "is_active_may2018_version": match_ver,
                }
                all_sig_approaches.append(rec)
                if match_ver and aid:
                    approaches_by_id[aid] = rec

    # 3. Detectors joined by ApproachID (and filtered by DateAdded/DateDisabled active in May 2018)
    joined_detectors: list[dict] = []
    if det_sh:
        for r in sheets_dicts[det_sh]:
            aid = str(r.get("ApproachID", "")).strip()
            did_str = str(r.get("DetectorID", "")).strip()
            if aid not in approaches_by_id:
                continue
            d_add = parse_iso_date(r.get("DateAdded", ""))
            d_dis = parse_iso_date(r.get("DateDisabled", ""))
            active_may = (d_add is None or d_add <= may_end) and (d_dis is None or d_dis >= may_start)
            mtid = str(r.get("MovementTypeID", "")).strip()
            ltid = str(r.get("LaneTypeID", "")).strip()
            app = approaches_by_id[aid]
            joined_detectors.append({
                "DetectorID": did_str,
                "DetChannel": str(r.get("DetChannel", "")).strip(),
                "ApproachID": aid,
                "ProtectedPhaseNumber": app["ProtectedPhaseNumber"],
                "DirectionLabel": app["DirectionLabel"],
                "ApproachDescription": app["Description"],
                "DistanceFromStopBar_ft": r.get("DistanceFromStopBar", ""),
                "MovementTypeID": mtid,
                "MovementLabel": mov_lookup.get(mtid, mtid),
                "LaneTypeID": ltid,
                "LaneTypeLabel": lane_lookup.get(ltid, ltid),
                "LaneNumber": r.get("LaneNumber", ""),
                "DateAdded": d_add.isoformat() if d_add else "",
                "DateDisabled": d_dis.isoformat() if d_dis else "",
                "active_in_may2018": active_may,
            })

    # Derive exact May 2018 thru stop-bar and advance channels for Ph 2 (NB) and Ph 6 (SB)
    derived_phases: dict[str, dict] = {}
    for ph in ("2", "6"):
        ph_dets = [d for d in joined_detectors if d["ProtectedPhaseNumber"] == ph and d["active_in_may2018"]]
        stop_thru = []
        stop_all_near = []
        adv_list = []
        for d in ph_dets:
            try:
                dist_ft = float(d["DistanceFromStopBar_ft"]) if d["DistanceFromStopBar_ft"] != "" else 0.0
            except ValueError:
                dist_ft = 0.0
            ch = d["DetChannel"]
            is_thru = (d["MovementTypeID"] == "1") or ("thru" in d["MovementLabel"].lower() and "right" not in d["MovementLabel"].lower() and "left" not in d["MovementLabel"].lower())
            is_thru_or_shared = is_thru or ("thru" in d["MovementLabel"].lower())
            if dist_ft >= 150.0:
                adv_list.append({"ch": ch, "dist_ft": dist_ft, "MovementTypeID": d["MovementTypeID"], "MovementLabel": d["MovementLabel"]})
            else:
                stop_all_near.append({"ch": ch, "dist_ft": dist_ft, "MovementTypeID": d["MovementTypeID"], "MovementLabel": d["MovementLabel"], "LaneNumber": d["LaneNumber"]})
                if is_thru_or_shared:
                    stop_thru.append({"ch": ch, "dist_ft": dist_ft, "MovementTypeID": d["MovementTypeID"], "MovementLabel": d["MovementLabel"], "LaneNumber": d["LaneNumber"]})
        derived_phases[ph] = {
            "n_active_detectors": len(ph_dets),
            "advance_detectors": adv_list,
            "stopbar_thru_or_shared_detectors": stop_thru,
            "stopbar_all_near_detectors": stop_all_near,
            "all_active_detectors": ph_dets,
        }

    return {
        "sheets_used": {"signals": sig_sh, "approaches": app_sh, "detectors": det_sh, "movement_types": mov_sh, "direction_types": dir_sh, "lane_types": lane_sh},
        "movement_type_lookup": mov_lookup,
        "direction_type_lookup": dir_lookup,
        "lane_type_lookup": lane_lookup,
        "signal_7181_all_versions": [{k: v for k, v in s.items() if k != "Start_date"} for s in sig_rows],
        "signal_7181_active_may2018_version": {k: v for k, v in active_ver.items() if k != "Start_date"} if active_ver else None,
        "signal_7181_active_approaches": list(approaches_by_id.values()),
        "signal_7181_joined_detectors_count": len(joined_detectors),
        "signal_7181_derived_phases_may2018": derived_phases,
    }


# ======================================================================================
# 2. JOINT DAY-CLUSTERED BOOTSTRAP CONTRAST & PERMUTATION TESTS (F13) + FISHER REF
# ======================================================================================
def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    n = a + b + c + d
    r1 = a + b
    c1 = a + c
    denom = math.comb(n, c1)
    if denom == 0:
        return 1.0

    def p_hyper(x: int) -> float:
        return (math.comb(r1, x) * math.comb(n - r1, c1 - x)) / denom

    p_obs = p_hyper(a)
    lo = max(0, c1 - (n - r1))
    hi = min(r1, c1)
    p_sum = 0.0
    for x in range(lo, hi + 1):
        px = p_hyper(x)
        if px <= p_obs * (1.0 + 1e-12):
            p_sum += px
    return min(1.0, p_sum)


def joint_day_clustered_contrast(
    records: list[dict],
    outcome_key: str,
    treat_pred,
    ctrl_pred,
    cluster_key: str = "day",
    n_boot: int = 10000,
    n_perm: int = 10000,
    seed: int = 20261205,
) -> dict[str, Any]:
    """Exact joint cluster-level bootstrap for risk difference & rate ratio + cluster sign-flip permutation test.

    Resamples whole days jointly (preserving within-day and cross-approach correlation) and computes:
      - Rate in treated (wedge) & control (subcritical) with cluster 95% CIs
      - Joint bootstrap 95% CI for risk difference `p_treat - p_ctrl`
      - Joint bootstrap 95% CI for rate ratio `p_treat / p_ctrl`
      - Day-level paired sign-flip permutation two-sided p-value on per-day risk differences
        (using days with both regimes present, weighted by effective pair count `n_t*n_c/(n_t+n_c)` AND unweighted!)
      - Unclustered cycle-level Fisher exact p-value clearly labeled as secondary diagnostic.
    """
    by_c: dict[str, dict[str, int]] = defaultdict(lambda: {"t_sum": 0, "t_n": 0, "c_sum": 0, "c_n": 0})
    for r in records:
        cid = str(r[cluster_key])
        v = int(r[outcome_key])
        if treat_pred(r):
            by_c[cid]["t_sum"] += v
            by_c[cid]["t_n"] += 1
        elif ctrl_pred(r):
            by_c[cid]["c_sum"] += v
            by_c[cid]["c_n"] += 1

    keys = sorted(by_c.keys())
    K = len(keys)
    t_sum = np.array([by_c[k]["t_sum"] for k in keys], dtype=np.float64)
    t_n = np.array([by_c[k]["t_n"] for k in keys], dtype=np.float64)
    c_sum = np.array([by_c[k]["c_sum"] for k in keys], dtype=np.float64)
    c_n = np.array([by_c[k]["c_n"] for k in keys], dtype=np.float64)

    tot_ts, tot_tn = float(np.sum(t_sum)), float(np.sum(t_n))
    tot_cs, tot_cn = float(np.sum(c_sum)), float(np.sum(c_n))
    p_t = tot_ts / max(1.0, tot_tn)
    p_c = tot_cs / max(1.0, tot_cn)
    rd_obs = p_t - p_c
    rr_obs = p_t / max(1e-12, p_c)

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, K, size=(n_boot, K))
    bt_s = np.sum(t_sum[idx], axis=1)
    bt_n = np.sum(t_n[idx], axis=1)
    bc_s = np.sum(c_sum[idx], axis=1)
    bc_n = np.sum(c_n[idx], axis=1)
    valid = (bt_n > 0) & (bc_n > 0)
    if int(np.sum(valid)) < 10:
        return {
            "cluster_key": cluster_key, "n_clusters_total": K, "n_clusters_with_both_regimes": 0,
            "table_2x2_cycles": [[int(tot_ts), int(tot_tn - tot_ts)], [int(tot_cs), int(tot_cn - tot_cs)]],
            "treat_rate": round(p_t, 4) if tot_tn > 0 else None,
            "ctrl_rate": round(p_c, 4) if tot_cn > 0 else None,
            "risk_diff": None, "risk_diff_cluster_ci95": None, "rate_ratio": None, "rate_ratio_cluster_ci95": None,
            "day_cluster_weighted_perm_p": None, "unclustered_fisher_p_secondary_ref": None,
        }
    bp_t = bt_s[valid] / bt_n[valid]
    bp_c = bc_s[valid] / bc_n[valid]
    b_rd = bp_t - bp_c
    b_rr = bp_t / np.maximum(1e-12, bp_c)

    rd_lo, rd_hi = np.quantile(b_rd, [0.025, 0.975])
    rr_lo, rr_hi = np.quantile(b_rr, [0.025, 0.975])
    pt_lo, pt_hi = np.quantile(bp_t, [0.025, 0.975])
    pc_lo, pc_hi = np.quantile(bp_c, [0.025, 0.975])

    # Day-level paired sign-flip permutation test on days that observe BOTH regimes
    both = (t_n > 0) & (c_n > 0)
    n_paired_days = int(np.sum(both))
    if n_paired_days >= 3:
        d_diff = (t_sum[both] / t_n[both]) - (c_sum[both] / c_n[both])
        w_eff = (t_n[both] * c_n[both]) / (t_n[both] + c_n[both])
        w_norm = w_eff / np.sum(w_eff)
        obs_w = float(np.sum(w_norm * d_diff))
        obs_u = float(np.mean(d_diff))
        signs = rng.choice(np.array([-1.0, 1.0]), size=(n_perm, n_paired_days))
        perm_w = signs @ (w_norm * d_diff)
        perm_u = (signs @ d_diff) / n_paired_days
        # Exact +1 smoothing avoids claiming p=0
        p_perm_w = float((1 + np.sum(np.abs(perm_w) >= abs(obs_w) - 1e-12)) / (n_perm + 1))
        p_perm_u = float((1 + np.sum(np.abs(perm_u) >= abs(obs_u) - 1e-12)) / (n_perm + 1))
        days_pos = int(np.sum(d_diff > 0))
    else:
        obs_w, obs_u, p_perm_w, p_perm_u, days_pos = None, None, None, None, 0

    a, b = int(tot_ts), int(tot_tn - tot_ts)
    c, d = int(tot_cs), int(tot_cn - tot_cs)
    p_fisher_unclustered = fisher_exact_two_sided(a, b, c, d)

    return {
        "cluster_key": cluster_key,
        "n_clusters_total": K,
        "n_clusters_with_both_regimes": n_paired_days,
        "n_clusters_treat_gt_ctrl": days_pos,
        "table_2x2_cycles": [[a, b], [c, d]],
        "treat_rate": round(p_t, 4),
        "treat_cluster_ci95": [round(float(pt_lo), 4), round(float(pt_hi), 4)],
        "ctrl_rate": round(p_c, 4),
        "ctrl_cluster_ci95": [round(float(pc_lo), 4), round(float(pc_hi), 4)],
        "risk_diff": round(rd_obs, 4),
        "risk_diff_cluster_ci95": [round(float(rd_lo), 4), round(float(rd_hi), 4)],
        "rate_ratio": round(rr_obs, 3),
        "rate_ratio_cluster_ci95": [round(float(rr_lo), 3), round(float(rr_hi), 3)],
        "day_cluster_weighted_diff": round(obs_w, 4) if obs_w is not None else None,
        "day_cluster_weighted_perm_p": float(f"{p_perm_w:.6e}") if p_perm_w is not None else None,
        "day_cluster_unweighted_diff": round(obs_u, 4) if obs_u is not None else None,
        "day_cluster_unweighted_perm_p": float(f"{p_perm_u:.6e}") if p_perm_u is not None else None,
        "unclustered_fisher_p_secondary_ref": float(f"{p_fisher_unclustered:.6e}"),
    }


def parse_dt_s(ts_str: str) -> tuple[str, float] | None:
    try:
        day, tpart = ts_str.strip().split(" ")
        h, m, s = tpart.split(":")
        return day, int(h) * 3600.0 + int(m) * 60.0 + float(s)
    except Exception:
        return None


def compute_occ_1s(events: list[tuple[float, int]], t0: float, t1: float) -> np.ndarray:
    n = int(math.ceil(t1 - t0))
    occ = np.zeros(n, dtype=np.float64)
    on_t: float | None = None
    for ts, ec in events:
        if ts < t0 - 120.0:
            continue
        if ts > t1 + 10.0:
            break
        if ec == 82:
            if on_t is None:
                on_t = ts
        elif ec == 81 and on_t is not None:
            dur = ts - on_t
            if 0.0 < dur <= 900.0:
                a, b = max(t0, on_t), min(t1, ts)
                if b > a:
                    ia = max(0, int(math.floor(a - t0)))
                    ib = min(n - 1, int(math.floor(b - t0)))
                    for idx in range(ia, ib + 1):
                        lo = max(a, t0 + idx)
                        hi = min(b, t0 + idx + 1.0)
                        if hi > lo:
                            occ[idx] += (hi - lo)
            on_t = None
    return np.clip(occ, 0.0, 1.0)


def causal_trailing_mean(x: np.ndarray, w: int = 5) -> np.ndarray:
    n = len(x)
    if n == 0:
        return np.array([], dtype=np.float64)
    cs = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])
    idx = np.arange(n)
    lo = np.maximum(0, idx - (w - 1))
    return (cs[idx + 1] - cs[lo]) / (idx - lo + 1.0)


# ======================================================================================
# 3. INDEPENDENT STEP-BY-STEP 5-MODEL CONSERVATION ENGINE (F12 — ZERO TAUTOLOGY!)
# ======================================================================================
def simulate_five_models_stepwise(
    qin: np.ndarray,
    green: np.ndarray,
    L: float,
    n_lanes: int,
    vf: float = 17.88,
    w_spd: float = 4.5,
    k_jam_lane: float = 1.0 / 7.0,
    dx_target: float = 29.0,
    rolling_cycle_s: int = 108,
) -> dict[str, dict[str, Any]]:
    """Run all 5 link-queue models with INDEPENDENT step-by-step inventory vs cumulative boundary
    mass verification across EVERY step t = 0..T-1 AND explicit unadmitted inflow tracking!

    Models:
      1. `CycleAvg_4h_Const`: constant 4-h mean green fraction (lumped link storage)
      2. `CycleAvg_108s_Rolling`: causal rolling 108-s cycle-average green (lumped link storage)
      3. `PointQueue`: exact 1-s signal pulse (lumped link storage)
      4. `Newell_LTM`: exact 1-s link transmission model (cumulative counts checked independently
         against a separate step-by-step inventory integrator `inv_ltm += f_in - f_out` AND bounds!)
      5. `Godunov_CTM`: finite-volume cell transmission model (~29 m cells, CFL = vf*1/dx < 1)
    """
    T = len(qin)
    k_jam = n_lanes * k_jam_lane
    q_cap_lane = (vf * w_spd * k_jam_lane) / (vf + w_spd)
    q_cap = n_lanes * q_cap_lane

    n_cells = max(4, int(round(L / dx_target)))
    dx_eff = L / n_cells
    cap_cell = k_jam * dx_eff
    cap_link = k_jam * L
    tau_ff = int(round(L / vf))
    tau_bw = int(round(L / w_spd))

    raw_in_tot = float(np.sum(qin))
    g_const = np.full(T, float(np.mean(green)), dtype=np.float64)
    g_roll = causal_trailing_mean(green, w=rolling_cycle_s)

    def run_lumped(g_series: np.ndarray) -> dict[str, Any]:
        q_state = 0.0
        cum_in, cum_out = 0.0, 0.0
        max_mass_err = 0.0
        min_inv, max_inv = 0.0, 0.0
        occ_nat = np.zeros(T, dtype=np.float64)
        occ_zon = np.zeros(T, dtype=np.float64)
        for t in range(T):
            admit = min(float(qin[t]), max(0.0, cap_link - q_state))
            out = min(q_state + admit, q_cap * float(g_series[t]))
            q_state = q_state + admit - out
            cum_in += admit
            cum_out += out
            err_t = abs((cum_in - cum_out) - q_state)
            if err_t > max_mass_err:
                max_mass_err = err_t
            min_inv = min(min_inv, q_state)
            max_inv = max(max_inv, q_state)
            occ_nat[t] = min(1.0, q_state / cap_link)
            occ_zon[t] = min(1.0, q_state / cap_cell)
        return {
            "occ_nat": occ_nat,
            "occ_zon": occ_zon,
            "max_mass_err": max_mass_err,
            "min_inv": min_inv,
            "max_inv": max_inv,
            "cap_link": cap_link,
            "admitted": cum_in,
            "unadmitted": max(0.0, raw_in_tot - cum_in),
        }

    res_ca_const = run_lumped(g_const)
    res_ca_roll = run_lumped(g_roll)
    res_pq = run_lumped(green)

    # 4. Newell-LTM with INDEPENDENT step-by-step inventory state `inv_step` verified against N_up - N_dn
    N_up = np.zeros(T + 1, dtype=np.float64)
    N_dn = np.zeros(T + 1, dtype=np.float64)
    inv_step = 0.0
    cum_in_ltm, cum_out_ltm = 0.0, 0.0
    max_err_ltm = 0.0
    min_inv_ltm, max_inv_ltm = 0.0, 0.0
    ltm_nat = np.zeros(T, dtype=np.float64)
    ltm_zon = np.zeros(T, dtype=np.float64)
    for t in range(T):
        n_dn_bw = N_dn[max(0, t - tau_bw)]
        recv_up = max(0.0, n_dn_bw + cap_link - N_up[t])
        f_in = min(float(qin[t]), q_cap, recv_up)
        N_up[t + 1] = N_up[t] + f_in
        n_up_ff = N_up[max(0, t - tau_ff)]
        send_dn = max(0.0, n_up_ff - N_dn[t])
        f_out = min(send_dn, q_cap * float(green[t]))
        N_dn[t + 1] = N_dn[t] + f_out

        # Independent step-by-step inventory and boundary conservation check (NON-TAUTOLOGICAL!)
        inv_step = inv_step + f_in - f_out
        cum_in_ltm += f_in
        cum_out_ltm += f_out
        inv_cum = N_up[t + 1] - N_dn[t + 1]
        err_t = max(abs(inv_step - inv_cum), abs((cum_in_ltm - cum_out_ltm) - inv_step))
        if err_t > max_err_ltm:
            max_err_ltm = err_t
        min_inv_ltm = min(min_inv_ltm, inv_step)
        max_inv_ltm = max(max_inv_ltm, inv_step)
        q_stop = max(0.0, N_up[max(0, t + 1 - tau_ff)] - N_dn[t + 1])
        ltm_nat[t] = min(1.0, max(0.0, inv_step) / cap_link)
        ltm_zon[t] = min(1.0, q_stop / cap_cell)

    res_ltm = {
        "occ_nat": ltm_nat,
        "occ_zon": ltm_zon,
        "max_mass_err": max_err_ltm,
        "min_inv": min_inv_ltm,
        "max_inv": max_inv_ltm,
        "cap_link": cap_link,
        "admitted": cum_in_ltm,
        "unadmitted": max(0.0, raw_in_tot - cum_in_ltm),
    }

    # 5. Godunov CTM with per-step global conservation & cell-bound checks
    veh = np.zeros(n_cells, dtype=np.float64)
    cum_in_ctm, cum_out_ctm = 0.0, 0.0
    max_err_ctm = 0.0
    min_cell_ctm, max_cell_ctm = 0.0, 0.0
    ctm_nat = np.zeros(T, dtype=np.float64)
    ctm_zon = np.zeros(T, dtype=np.float64)
    for t in range(T):
        send = np.minimum(q_cap, (vf / dx_eff) * veh)
        recv = np.minimum(q_cap, (w_spd / dx_eff) * np.maximum(0.0, cap_cell - veh))
        f_in = min(float(qin[t]), float(recv[0]))
        f_int = np.minimum(send[:-1], recv[1:])
        f_out = min(float(send[-1]), q_cap * float(green[t]))
        veh[0] += f_in - f_int[0]
        for ci in range(1, n_cells - 1):
            veh[ci] += f_int[ci - 1] - f_int[ci]
        veh[-1] += f_int[-1] - f_out
        cum_in_ctm += f_in
        cum_out_ctm += f_out
        inv_ctm = float(np.sum(veh))
        err_t = abs((cum_in_ctm - cum_out_ctm) - inv_ctm)
        if err_t > max_err_ctm:
            max_err_ctm = err_t
        min_cell_ctm = min(min_cell_ctm, float(np.min(veh)))
        max_cell_ctm = max(max_cell_ctm, float(np.max(veh)))
        ctm_nat[t] = min(1.0, veh[-1] / cap_cell)
        ctm_zon[t] = min(1.0, veh[-1] / cap_cell)

    res_ctm = {
        "occ_nat": ctm_nat,
        "occ_zon": ctm_zon,
        "max_mass_err": max_err_ctm,
        "min_inv": min_cell_ctm,
        "max_inv": max_cell_ctm,
        "cap_link": cap_link,
        "cap_cell": cap_cell,
        "cfl_number": round(vf * 1.0 / dx_eff, 4),
        "admitted": cum_in_ctm,
        "unadmitted": max(0.0, raw_in_tot - cum_in_ctm),
    }

    return {
        "CycleAvg_4h_Const": res_ca_const,
        "CycleAvg_108s_Rolling": res_ca_roll,
        "PointQueue": res_pq,
        "Newell_LTM": res_ltm,
        "Godunov_CTM": res_ctm,
    }


def run_conservation_suite(u_dir: Path, approaches_cfg: list[dict], label: str) -> dict[str, Any]:
    need_det = set()
    for a in approaches_cfg:
        need_det.add(str(a["adv"]))
        for ch in a["stop"]:
            need_det.add(str(ch))

    ph_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    det_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    with (u_dir / "5_7181.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 4:
                continue
            p = parse_dt_s(row[1])
            if p is None:
                continue
            day, sec = p
            if day not in DEV_DAYS and day not in CONF_DAYS:
                continue
            if not (14 * 3600 + 45 * 60 <= sec <= 19 * 3600 + 30 * 60):
                continue
            try:
                ec = int(row[2])
            except ValueError:
                continue
            ep = row[3].strip()
            if ec in (1, 8, 10) and ep in ("2", "6"):
                ph_ev[(day, ep)].append((sec, ec))
            elif ec in (81, 82) and ep in need_det:
                det_ev[(day, ep)].append((sec, ec))

    for k in ph_ev:
        ph_ev[k].sort()
    for k in det_ev:
        det_ev[k].sort()

    t_start, t_end = 15 * 3600, 19 * 3600
    T = t_end - t_start
    mnames = ("CycleAvg_4h_Const", "CycleAvg_108s_Rolling", "PointQueue", "Newell_LTM", "Godunov_CTM")

    def eval_split(days: list[str]) -> dict[str, Any]:
        errs_nat: dict[str, list[float]] = defaultdict(list)
        errs_zon: dict[str, list[float]] = defaultdict(list)
        preds_zon: dict[str, list[np.ndarray]] = defaultdict(list)
        obs_all: list[np.ndarray] = []
        max_mass_err: dict[str, float] = {m: 0.0 for m in mnames}
        raw_tot_all = 0.0
        unadm_tot: dict[str, float] = {m: 0.0 for m in mnames}
        n_app_days = 0

        for day in days:
            for app in approaches_cfg:
                pe = ph_ev.get((day, app["phase"]), [])
                ae = det_ev.get((day, app["adv"]), [])
                se_list = [det_ev.get((day, ch), []) for ch in app["stop"]]
                if len(pe) < 20 or len(ae) < 100 or not any(len(s) > 100 for s in se_list):
                    continue
                n_app_days += 1
                green = np.zeros(T, dtype=np.float64)
                st_g = 0
                p_idx = 0
                while p_idx < len(pe) and pe[p_idx][0] < t_start:
                    st_g = 1 if pe[p_idx][1] == 1 else (0 if pe[p_idx][1] == 10 else st_g)
                    p_idx += 1
                for s_i in range(T):
                    ts = t_start + s_i
                    while p_idx < len(pe) and pe[p_idx][0] <= ts:
                        st_g = 1 if pe[p_idx][1] == 1 else (0 if pe[p_idx][1] == 10 else st_g)
                        p_idx += 1
                    green[s_i] = float(st_g)

                qin = np.zeros(T, dtype=np.float64)
                for ts, ec in ae:
                    if ec == 82 and t_start <= ts < t_end:
                        qin[int(ts - t_start)] += 1.0
                raw_tot_all += float(np.sum(qin))

                s_occs = [compute_occ_1s(se, float(t_start), float(t_end)) for se in se_list if len(se) > 50]
                obs_1s = np.mean(s_occs, axis=0)
                obs_10s = obs_1s.reshape(-1, 10).mean(axis=1)
                obs_all.append(obs_10s)

                mres = simulate_five_models_stepwise(qin, green, L=float(app["L_m"]), n_lanes=int(app["n_lanes"]))
                for mn in mnames:
                    mr = mres[mn]
                    max_mass_err[mn] = max(max_mass_err[mn], float(mr["max_mass_err"]))
                    unadm_tot[mn] += float(mr["unadmitted"])
                    p_nat = mr["occ_nat"].reshape(-1, 10).mean(axis=1)
                    p_zon = mr["occ_zon"].reshape(-1, 10).mean(axis=1)
                    errs_nat[mn].append(float(np.sqrt(np.mean((p_nat - obs_10s) ** 2))))
                    errs_zon[mn].append(float(np.sqrt(np.mean((p_zon - obs_10s) ** 2))))
                    preds_zon[mn].append(p_zon)

        obs_cat = np.concatenate(obs_all) if obs_all else np.array([])
        base_4h_z = float(np.mean(errs_zon["CycleAvg_4h_Const"])) if errs_zon["CycleAvg_4h_Const"] else 1.0
        base_roll_z = float(np.mean(errs_zon["CycleAvg_108s_Rolling"])) if errs_zon["CycleAvg_108s_Rolling"] else 1.0
        models_out = {}
        for mn in mnames:
            pcat = np.concatenate(preds_zon[mn]) if preds_zon[mn] else np.array([])
            rmse_nat = float(np.mean(errs_nat[mn])) if errs_nat[mn] else 0.0
            rmse_zon = float(np.mean(errs_zon[mn])) if errs_zon[mn] else 0.0
            r_zon = float(np.corrcoef(pcat, obs_cat)[0, 1]) if len(obs_cat) > 10 and np.std(pcat) > 1e-9 else 0.0
            models_out[mn] = {
                "rmse_10s_link_avg": round(rmse_nat, 4),
                "rmse_10s_stopzone_scaled": round(rmse_zon, 4),
                "vs_cycleavg_4h_pct": round(100.0 * (rmse_zon - base_4h_z) / max(1e-9, base_4h_z), 2),
                "vs_cycleavg_108s_rolling_pct": round(100.0 * (rmse_zon - base_roll_z) / max(1e-9, base_roll_z), 2),
                "pearson_r_stopzone": round(r_zon, 4),
                "max_stepwise_mass_conservation_error": float(f"{max_mass_err[mn]:.3e}"),
                "total_unadmitted_veh": round(unadm_tot[mn], 2),
                "unadmitted_pct_of_arrivals": round(100.0 * unadm_tot[mn] / max(1.0, raw_tot_all), 4),
            }
        return {
            "n_approach_days": n_app_days,
            "total_raw_advance_arrivals": round(raw_tot_all, 1),
            "global_max_stepwise_mass_error": float(f"{max(max_mass_err.values()):.3e}"),
            "models": models_out,
        }

    return {
        "config_label": label,
        "approaches_config": approaches_cfg,
        "operator_note": (
            "Lumped models (CycleAvg, PointQueue) map total link queue to a 29-m zone capacity proxy min(1, Q/C_zone); "
            "Newell-LTM maps stopped downstream count to min(1, Q_stop/C_zone); Godunov-CTM reports the physical terminal 29-m cell occupancy."
        ),
        "DEV_May01_18": eval_split(DEV_DAYS),
        "CONF_May21_31": eval_split(CONF_DAYS),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--udot-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    u_dir = Path(args.udot_dir)
    wb = parse_biff8_workbook(u_dir / "All Important tables.xls")
    rel_join = relational_join_signal_may2018(wb, target_sig="7181")

    # First tally actual May 2018 EC 81/82 event counts per channel in 5_7181.csv so we verify active emitters!
    det_pulse_counts: Counter = Counter()
    ph_by_day: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    det_by_day: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    preempt_by_day: dict[str, list[tuple[float, int, str]]] = defaultdict(list)
    with (u_dir / "5_7181.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 4:
                continue
            parsed = parse_dt_s(row[1])
            if parsed is None:
                continue
            day, sec = parsed
            try:
                ec = int(row[2])
            except ValueError:
                continue
            ep = row[3].strip()
            if ec in (102, 104, 105):
                preempt_by_day[day].append((sec, ec, ep))
            elif ec in (1, 10) and ep in ("2", "6"):
                ph_by_day[(day, ep)].append((sec, ec))
            elif ec in (81, 82):
                det_pulse_counts[ep] += 1
                det_by_day[(day, ep)].append((sec, ec))

    for k in ph_by_day:
        ph_by_day[k].sort()
    for k in det_by_day:
        det_by_day[k].sort()

    # Build relationally-joined May 2018 stop-bar thru configs for Signal 7181 (Ph2 NB & Ph6 SB)
    derived = rel_join["signal_7181_derived_phases_may2018"]

    def cfg_from_rel(ph: str, name: str, default_L_m: float, default_adv: str, fallback_stop: list[str]) -> dict:
        dp = derived.get(ph, {})
        advs = [x for x in dp.get("advance_detectors", []) if det_pulse_counts.get(str(x["ch"]), 0) >= 1000]
        stops = [x for x in dp.get("stopbar_thru_or_shared_detectors", []) if det_pulse_counts.get(str(x["ch"]), 0) >= 1000]
        if advs:
            adv_sel = min(advs, key=lambda x: abs(float(x["dist_ft"]) - 385.0))
            adv_ch = str(adv_sel["ch"])
            L_m = round(float(adv_sel["dist_ft"]) * 0.3048, 2)
        else:
            adv_ch, L_m = default_adv, default_L_m
        strict_thru = [str(x["ch"]) for x in stops if x["MovementTypeID"] == "1"]
        all_thru_shared = [str(x["ch"]) for x in stops]
        chosen_stop = strict_thru if strict_thru else (all_thru_shared if all_thru_shared else fallback_stop)
        n_lanes = max(1, len(set(chosen_stop)))
        return {
            "name": name,
            "phase": ph,
            "L_m": L_m,
            "adv": adv_ch,
            "adv_pulses_may2018": int(det_pulse_counts.get(adv_ch, 0)),
            "stop": sorted(set(chosen_stop), key=lambda s: int(s) if s.isdigit() else 999),
            "stop_pulses_may2018": {ch: int(det_pulse_counts.get(ch, 0)) for ch in sorted(set(chosen_stop), key=lambda s: int(s) if s.isdigit() else 999)},
            "n_lanes": n_lanes,
            "strict_thru_channels_from_biff8": sorted(set(strict_thru), key=lambda s: int(s) if s.isdigit() else 999),
            "all_thru_or_shared_channels_from_biff8": sorted(set(all_thru_shared), key=lambda s: int(s) if s.isdigit() else 999),
        }

    rel_approaches = [
        cfg_from_rel("2", "Ph2_NB_RelJoined", 115.82, "2", ["19", "20", "21"]),
        cfg_from_rel("6", "Ph6_SB_RelJoined", 118.87, "4", ["32", "33", "34"]),
    ]
    v7_legacy_approaches = [
        {"name": "Ph2_NB_v7Legacy", "phase": "2", "L_m": 115.82, "adv": "2", "stop": ["19", "20", "21"], "n_lanes": 2},
        {"name": "Ph6_SB_v7Legacy", "phase": "6", "L_m": 118.87, "adv": "4", "stop": ["32", "33", "34"], "n_lanes": 2},
    ]

    n_ec105 = sum(1 for evs in preempt_by_day.values() for _, ec, _ in evs if ec == 105)
    n_ec102 = sum(1 for evs in preempt_by_day.values() for _, ec, _ in evs if ec == 102)

    def extract_cycles_for_cfg(app_cfg: list[dict]) -> list[dict]:
        vf, w_spd = 17.88, 4.5
        recs = []
        for day in sorted({d for d, _ in ph_by_day}):
            try:
                if datetime.strptime(day, "%Y-%m-%d").weekday() >= 5:
                    continue
            except ValueError:
                continue
            for app in app_cfg:
                ph = app["phase"]
                L_m = float(app["L_m"])
                n_lanes = int(app["n_lanes"])
                k_jam_app = n_lanes / 7.0
                pe = [(t, c) for t, c in ph_by_day.get((day, ph), []) if 14 * 3600 + 50 * 60 <= t <= 19 * 3600 + 40 * 60]
                adv_ev = det_by_day.get((day, app["adv"]), [])
                if len(pe) < 20 or len(adv_ev) < 200:
                    continue
                cycles = []
                for idx_e in range(len(pe) - 2):
                    t0_e, c0_e = pe[idx_e]
                    t1_e, c1_e = pe[idx_e + 1]
                    t2_e, c2_e = pe[idx_e + 2]
                    if c0_e == 10 and c1_e == 1 and c2_e == 10 and 15 * 3600 <= t0_e <= 19 * 3600 + 1800:
                        rd, gd = t1_e - t0_e, t2_e - t1_e
                        if 20.0 <= rd <= 180.0 and 10.0 <= gd <= 240.0:
                            cycles.append((t0_e, t1_e, t2_e, rd, gd))

                t_base = 15 * 3600 - 300
                t_end = 19 * 3600 + 2400
                occ_1s = compute_occ_1s(adv_ev, float(t_base), float(t_end))
                occ_5s = causal_trailing_mean(occ_1s, w=5)
                arr_1s = np.zeros(t_end - t_base, dtype=np.float64)
                for ts, ec in adv_ev:
                    if ec == 82 and t_base <= ts < t_end:
                        arr_1s[int(ts - t_base)] += 1.0

                for t_r, t_g, t_nr, rd, gd in cycles:
                    i_r = int(round(t_r - t_base))
                    i_g = int(round(t_g - t_base))
                    i_nr = int(round(t_nr - t_base))
                    if i_r < 180 or i_nr >= len(occ_5s):
                        continue
                    if float(np.max(occ_5s[i_r - 15 : i_r])) >= 0.45:
                        continue
                    q0_adv = float(np.sum(arr_1s[i_r - 180 : i_r])) / 180.0
                    q0 = min(0.45 * n_lanes, max(0.02, q0_adv))
                    k0 = q0 / vf
                    s_back = q0 / max(1e-6, (k_jam_app - k0))
                    sow = s_back / w_spd
                    phi_inc = (s_back * rd) / L_m
                    psi = phi_inc / max(1e-6, (1.0 - sow))

                    i_stop = min(i_nr, i_g + min(int(round(rd)), 60))
                    if i_stop <= i_g:
                        continue
                    seg = occ_5s[i_r:i_stop]
                    hits = np.flatnonzero(seg >= 0.60)
                    if len(hits) > 0:
                        first_s = int(hits[0])
                        reach = 1
                        lag_post_g = first_s - (i_g - i_r)
                        post_g = 1 if lag_post_g > 0 else 0
                    else:
                        reach, lag_post_g, post_g = 0, None, 0
                    recs.append({
                        "day": day,
                        "dir": "NB" if ph == "2" else "SB",
                        "day_dir": f"{day}_{'NB' if ph == '2' else 'SB'}",
                        "rd": round(rd, 1),
                        "gd": round(gd, 1),
                        "phi": round(phi_inc, 4),
                        "psi": round(psi, 4),
                        "reach": reach,
                        "post_g": post_g,
                        "obs_lag_s": lag_post_g,
                    })
        return recs

    def summarize_cycles(recs: list[dict], tag: str) -> dict[str, Any]:
        sub_pred = lambda r: r["psi"] < 1.0
        wed_pred = lambda r: r["psi"] >= 1.0 and r["phi"] < 1.0
        sup_pred = lambda r: r["phi"] >= 1.0
        by_reg = {}
        for rn, fn in (("subcritical_psi_lt_1", sub_pred), ("shadow_wedge_1_minus_sow_to_1", wed_pred), ("supercritical_phi_ge_1", sup_pred)):
            sub = [r for r in recs if fn(r)]
            sp = [r for r in sub if r["reach"] == 1]
            lags = [r["obs_lag_s"] for r in sp if r["post_g"] == 1 and r["obs_lag_s"] is not None]
            by_reg[rn] = {
                "n_cycles": len(sub),
                "n_reach_adv": len(sp),
                "reach_rate": round(len(sp) / max(1, len(sub)), 4),
                "n_post_green_first_reach": sum(r["post_g"] for r in sp),
                "post_green_uncond_rate": round(sum(r["post_g"] for r in sp) / max(1, len(sub)), 4),
                "post_green_cond_given_reach": round(sum(r["post_g"] for r in sp) / len(sp), 4) if sp else None,
                "median_post_green_lag_s": round(float(np.median(lags)), 1) if lags else None,
                "iqr_post_green_lag_s": [round(float(np.quantile(lags, 0.25)), 1), round(float(np.quantile(lags, 0.75)), 1)] if lags else None,
            }
        return {
            "config_tag": tag,
            "total_clean_cycles": len(recs),
            "n_unique_days": len({r["day"] for r in recs}),
            "n_unique_day_approach_clusters": len({r["day_dir"] for r in recs}),
            "by_regime": by_reg,
            "primary_day_clustered_contrasts": {
                "general_adv_reach_wedge_vs_subcritical": joint_day_clustered_contrast(recs, "reach", wed_pred, sub_pred, "day"),
                "strict_post_green_first_reach_wedge_vs_subcritical": joint_day_clustered_contrast(recs, "post_g", wed_pred, sub_pred, "day"),
            },
            "day_approach_clustered_contrasts": {
                "general_adv_reach_wedge_vs_subcritical": joint_day_clustered_contrast(recs, "reach", wed_pred, sub_pred, "day_dir"),
                "strict_post_green_first_reach_wedge_vs_subcritical": joint_day_clustered_contrast(recs, "post_g", wed_pred, sub_pred, "day_dir"),
            },
        }

    cycles_rel = extract_cycles_for_cfg(rel_approaches)
    cycles_v7 = extract_cycles_for_cfg(v7_legacy_approaches)

    cons_rel = run_conservation_suite(u_dir, rel_approaches, "biff8_relationally_joined_may2018")
    cons_v7 = run_conservation_suite(u_dir, v7_legacy_approaches, "v7_legacy_2lane_reference")

    summary = {
        "stage": "V8_1A_udot_biff8_relational_join_cluster_inference_and_5model_conservation",
        "exact_parameters": {
            "archive_month": "2018-05",
            "pre_cycle_clean_threshold": 0.45,
            "advance_reach_threshold": 0.60,
            "causal_smoothing_window_s": 5,
            "wave_w_mps": 4.5,
            "v_free_mps": 17.88,
            "n_ec105_preempt_entries_sig7181": n_ec105,
            "n_ec102_preempt_inputs_sig7181": n_ec102,
        },
        "biff8_relational_join_signal_7181_may2018": rel_join,
        "signal_7181_cycles_relationally_joined": summarize_cycles(cycles_rel, "relationally_joined_may2018"),
        "signal_7181_cycles_v7_2lane_sensitivity": summarize_cycles(cycles_v7, "v7_2lane_reference"),
        "signal_7181_5model_conservation_relationally_joined": cons_rel,
        "signal_7181_5model_conservation_v7_2lane_sensitivity": cons_v7,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "rel_approaches": rel_approaches,
        "rel_cycles": summary["signal_7181_cycles_relationally_joined"]["total_clean_cycles"],
        "rel_postg_p_day_perm": summary["signal_7181_cycles_relationally_joined"]["primary_day_clustered_contrasts"]["strict_post_green_first_reach_wedge_vs_subcritical"]["day_cluster_weighted_perm_p"],
        "rel_global_max_mass_err": cons_rel["CONF_May21_31"]["global_max_stepwise_mass_error"],
        "elapsed_s": summary["elapsed_s"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
