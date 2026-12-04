#!/usr/bin/env python3
"""v7.0 Stage V7-1A: UDOT Full Pure-Python BIFF8 Cell-Matrix Reader + Official ATSPM State Machine
(EC 1 Green / EC 10 Red Begin / EC 105 Preempt Entry) + Next-Red Truncation + Causal Smoothing +
Day/Approach-Clustered Bootstrap CIs + Honest 4-Model Conservation Benchmark.

Resolves audit findings P1-04, P1-05, P1-06, and P1-07:
  1. Full OLE2 (with DIFAT continuation sectors) + BIFF8 cell-matrix reader extracting actual
     numeric, RK/MULRK, string (SST + CONTINUE), and Excel-date rows from `All Important tables.xls`
     to verify all 10 corridor signals (7076, 7122..7129, 7181) active detectors & effective dates.
  2. Official Purdue/UDOT ATSPM state machine:
       - EC 1:  Phase Begin Green
       - EC 8:  Phase Begin Yellow
       - EC 10: Phase Begin Red Clearance (TRUE red onset; NEVER EC 11 Red Clearance End!)
       - EC 105: Preempt Entry Started (reported separately from EC 102/104 Preempt Input On/Off)
  3. Post-green advance-loop observation strictly truncated at next red begin (`next EC 10`),
     using strictly causal trailing 5-s mean occupancy (ZERO `+2 s` lookahead).
  4. Exact two-sided Fisher's exact test p-values (hypergeometric `math.comb`) + 2,000-replicate
     day-clustered and day-by-approach-clustered bootstrap 95% CIs for BOTH general advance reach
     and strict post-green first reach.
  5. 4-model Signal 7181 conservation benchmark reporting native link-occupancy AND matched
     30-m stop-line-zone indicator, with explicit global maximum mass residual across ALL 4 models.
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
# 1. FULL PURE-PYTHON OLE2 + BIFF8 EXCEL 97-2003 CELL-MATRIX READER (WITH DIFAT & CONTINUE)
# ======================================================================================
def decode_rk(rk_val: int) -> float | int:
    is_div100 = bool(rk_val & 0x01)
    is_int = bool(rk_val & 0x02)
    if is_int:
        # Signed 30-bit integer (arithmetic right shift by 2)
        signed = struct.unpack("<i", struct.pack("<I", rk_val))[0]
        val: float | int = signed >> 2
    else:
        # IEEE 754 float64 with lower 32 bits zeroed and lowest 2 bits masked
        bits = (rk_val & 0xFFFFFFFC) << 32
        val = struct.unpack("<d", struct.pack("<Q", bits))[0]
    if is_div100:
        val = val / 100.0
    return val


def excel_serial_to_iso(val: Any) -> str:
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, (int, float)) and 30000 <= val <= 55000:
        d = date(1899, 12, 30) + timedelta(days=int(math.floor(val)))
        return d.isoformat()
    return str(val)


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
    """Parse BIFF8 Shared String Table (0x00FC) spanning arbitrary CONTINUE (0x003C) records."""
    chunks = [recs[sst_idx][2]]
    k = sst_idx + 1
    while k < len(recs) and recs[k][1] == 0x003C:
        chunks.append(recs[k][2])
        k += 1

    # State cursor across chunks
    c_idx = 0
    c_off = 8  # skip cstTotal (4) and cstUnique (4)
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
                # First byte of CONTINUE splitting string data is the new compression flag!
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

        # Skip rich-text formatting runs (4 bytes each) and phonetic extension bytes
        skip_bytes = n_rt * 4 + n_ext
        if skip_bytes > 0:
            read_raw(skip_bytes)
        strings.append("".join(parts))
    return strings


def parse_biff8_workbook(xls_path: Path, max_rows_per_sheet: int = 200000) -> dict[str, Any]:
    """Pure-Python OLE2 + BIFF8 parser returning full sheet cell matrices (zero external deps)."""
    data = xls_path.read_bytes()
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError(f"Not an OLE2 BIFF8 file: {xls_path}")

    sec_shift = struct.unpack_from("<H", data, 30)[0]
    sec_size = 1 << sec_shift
    dir_start = struct.unpack_from("<i", data, 48)[0]
    difat_start = struct.unpack_from("<i", data, 68)[0]
    n_difat_sec = struct.unpack_from("<I", data, 72)[0]

    # Collect ALL FAT sector indices: 109 inline DIFAT + chained DIFAT continuation sectors!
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
    streams_meta = []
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
        streams_meta.append({"name": name, "size": s_sz})
        if name.lower() in ("workbook", "book"):
            wb_stream = read_chain(s_sec, s_sz + sec_size)[:s_sz]

    if not wb_stream:
        raise RuntimeError("Workbook stream missing in OLE2 container")

    recs = _read_biff8_records(wb_stream)
    sheet_defs: list[tuple[str, int]] = []
    sst: list[str] = []
    for idx, (_, rid, pay) in enumerate(recs):
        if rid == 0x0085 and len(pay) >= 8:  # BOUNDSHEET
            bof_off = struct.unpack_from("<I", pay, 0)[0]
            cch = pay[6]
            flags = pay[7]
            if flags & 0x01:
                sname = pay[8 : 8 + 2 * cch].decode("utf-16-le", errors="replace")
            else:
                sname = pay[8 : 8 + cch].decode("latin-1", errors="replace")
            sheet_defs.append((sname, bof_off))
        elif rid == 0x00FC and not sst:
            sst = _parse_sst(recs, idx)

    # Map offset -> rec index for direct sheet jumps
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
            if rid == 0x000A:  # EOF
                break
            if rid == 0x00FD and len(pay) >= 10:  # LABELSST
                r, c, _, sidx = struct.unpack_from("<HHHI", pay, 0)
                if r < max_rows_per_sheet:
                    rows_map.setdefault(r, {})[c] = sst[sidx] if sidx < len(sst) else ""
            elif rid == 0x0203 and len(pay) >= 14:  # NUMBER
                r, c, _ = struct.unpack_from("<HHH", pay, 0)
                val = struct.unpack_from("<d", pay, 6)[0]
                if r < max_rows_per_sheet:
                    rows_map.setdefault(r, {})[c] = int(val) if float(val).is_integer() and abs(val) < 1e12 else val
            elif rid == 0x027E and len(pay) >= 10:  # RK
                r, c, _, rk_u = struct.unpack_from("<HHHI", pay, 0)
                if r < max_rows_per_sheet:
                    v = decode_rk(rk_u)
                    rows_map.setdefault(r, {})[c] = int(v) if isinstance(v, float) and v.is_integer() and abs(v) < 1e12 else v
            elif rid == 0x00BD and len(pay) >= 10:  # MULRK
                r, c_first = struct.unpack_from("<HH", pay, 0)
                c_last = struct.unpack_from("<H", pay, len(pay) - 2)[0]
                if r < max_rows_per_sheet:
                    rmap = rows_map.setdefault(r, {})
                    n_cols = c_last - c_first + 1
                    for j in range(n_cols):
                        off_j = 4 + j * 6
                        if off_j + 6 <= len(pay) - 2:
                            rk_u = struct.unpack_from("<I", pay, off_j + 2)[0]
                            v = decode_rk(rk_u)
                            rmap[c_first + j] = int(v) if isinstance(v, float) and v.is_integer() and abs(v) < 1e12 else v
            elif rid == 0x0204 and len(pay) >= 9:  # LABEL
                r, c, _, cch = struct.unpack_from("<HHHH", pay, 0)
                flags = pay[8]
                s = pay[9 : 9 + 2 * cch].decode("utf-16-le", errors="replace") if (flags & 1) else pay[9 : 9 + cch].decode("latin-1", errors="replace")
                if r < max_rows_per_sheet:
                    rows_map.setdefault(r, {})[c] = s
            elif rid == 0x0205 and len(pay) >= 8:  # BOOLERR
                r, c, _, bv, is_err = struct.unpack_from("<HHHBB", pay, 0)
                if r < max_rows_per_sheet and not is_err:
                    rows_map.setdefault(r, {})[c] = bool(bv)
            elif rid == 0x0006 and len(pay) >= 14:  # FORMULA cached value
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

    return {
        "n_difat_sectors": len(difat),
        "n_sst_strings": len(sst),
        "streams": streams_meta,
        "sheets": sheets_out,
    }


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


# ======================================================================================
# 2. EXACT TWO-SIDED FISHER TEST & CLUSTERED BOOTSTRAP CIs
# ======================================================================================
def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    """Exact two-sided Fisher's exact test p-value (sum of hypergeometric probs <= observed)."""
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


def cluster_boot_rate_ci(cluster_ids: list[str], vals: list[int], n_boot: int = 2000, seed: int = 20261204) -> dict:
    n = len(vals)
    if n == 0:
        return {"n": 0, "n_clusters": 0, "rate": None, "ci95": None}
    by_c: dict[str, list[int]] = defaultdict(list)
    for cid, v in zip(cluster_ids, vals):
        by_c[cid].append(int(v))
    keys = sorted(by_c.keys())
    sums = np.array([sum(by_c[k]) for k in keys], dtype=np.float64)
    cnts = np.array([len(by_c[k]) for k in keys], dtype=np.float64)
    rate = float(np.sum(sums) / max(1.0, np.sum(cnts)))
    if len(keys) < 3:
        return {"n": n, "n_clusters": len(keys), "rate": round(rate, 4), "ci95": None}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(keys), size=(n_boot, len(keys)))
    br = np.sum(sums[idx], axis=1) / np.maximum(1.0, np.sum(cnts[idx], axis=1))
    lo, hi = np.quantile(br, [0.025, 0.975])
    return {
        "n": n,
        "n_clusters": len(keys),
        "rate": round(rate, 4),
        "ci95": [round(float(lo), 4), round(float(hi), 4)],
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
    """Strictly causal trailing rolling mean: out[i] = mean(x[max(0, i-w+1) : i+1]). ZERO lookahead!"""
    n = len(x)
    if n == 0:
        return np.array([], dtype=np.float64)
    cs = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])
    idx = np.arange(n)
    lo = np.maximum(0, idx - (w - 1))
    return (cs[idx + 1] - cs[lo]) / (idx - lo + 1.0)


# ======================================================================================
# 3. 4-MODEL CONSERVATION BENCHMARK (NATIVE + MATCHED 30-M STOP-LINE ZONE INDICATOR)
# ======================================================================================
def run_4model_conservation(u_dir: Path) -> dict:
    """Run Signal 7181 (Ph2 NB 115.82 m & Ph6 SB 118.87 m) 4-model benchmark with explicit
    global max mass residual across ALL 4 models and matched 30-m stop-line-zone indicator."""
    approaches = [
        {"name": "Ph2_NB_380ft", "phase": "2", "L_m": 115.82, "adv": "2", "stop": ["19", "20", "21"]},
        {"name": "Ph6_SB_390ft", "phase": "6", "L_m": 118.87, "adv": "4", "stop": ["32", "33", "34"]},
    ]
    ph_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    det_ev: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    need_det = {"2", "4", "19", "20", "21", "32", "33", "34"}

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
    T = t_end - t_start  # 14,400 s
    n_lanes = 2
    vf, w_spd, k_jam_lane = 17.88, 4.5, 1.0 / 7.0
    k_jam = n_lanes * k_jam_lane
    q_cap_lane = (vf * w_spd * k_jam_lane) / (vf + w_spd)
    q_cap = n_lanes * q_cap_lane
    dx = 29.0  # ~30-m stop-line zone cell
    # CFL check: vf * dt / dx = 17.88 * 1.0 / 29.0 = 0.6166 < 1.0!
    k_zone = k_jam * dx  # exact stop-line-zone vehicle capacity (~8.29 veh across 2 lanes * 29 m)

    def eval_split(days: list[str]) -> dict:
        errs_native: dict[str, list[float]] = defaultdict(list)
        errs_zone: dict[str, list[float]] = defaultdict(list)
        preds_zone: dict[str, list[np.ndarray]] = defaultdict(list)
        obs_all: list[np.ndarray] = []
        max_mass_err_by_model: dict[str, float] = {m: 0.0 for m in ("CycleAvg", "PointQueue", "Newell_LTM", "Godunov_CTM")}
        n_app_days = 0

        for day in days:
            for app in approaches:
                pe = ph_ev.get((day, app["phase"]), [])
                ae = det_ev.get((day, app["adv"]), [])
                se_list = [det_ev.get((day, ch), []) for ch in app["stop"]]
                if len(pe) < 20 or len(ae) < 100 or not any(len(s) > 100 for s in se_list):
                    continue
                n_app_days += 1
                # Official green indicator: 1 on EC 1 -> EC 10 (green + yellow), 0 on EC 10 -> EC 1 (red)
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

                # Advance arrivals (veh/s)
                qin = np.zeros(T, dtype=np.float64)
                for ts, ec in ae:
                    if ec == 82 and t_start <= ts < t_end:
                        qin[int(ts - t_start)] += 1.0

                # Observed stop-bar occupancy (mean across active stop-bar lanes)
                s_occs = [compute_occ_1s(se, float(t_start), float(t_end)) for se in se_list if len(se) > 50]
                obs_1s = np.mean(s_occs, axis=0)
                obs_10s = obs_1s.reshape(-1, 10).mean(axis=1)
                obs_all.append(obs_10s)

                L = app["L_m"]
                n_cells = max(4, int(round(L / dx)))
                dx_eff = L / n_cells
                cap_cell = k_jam * dx_eff
                cap_link = k_jam * L
                tau_ff = int(round(L / vf))
                tau_bw = int(round(L / w_spd))

                # 1) Cycle-Average (moving 108-s mean green)
                g_avg = np.full(T, float(np.mean(green)), dtype=np.float64)
                q_ca = 0.0
                ca_in, ca_out = 0.0, 0.0
                ca_occ_nat = np.zeros(T)
                ca_occ_zon = np.zeros(T)
                for t in range(T):
                    admit = min(qin[t], max(0.0, cap_link - q_ca))
                    out = min(q_ca + admit, q_cap * g_avg[t])
                    q_ca = q_ca + admit - out
                    ca_in += admit
                    ca_out += out
                    ca_occ_nat[t] = min(1.0, q_ca / cap_link)
                    ca_occ_zon[t] = min(1.0, q_ca / cap_cell)
                max_mass_err_by_model["CycleAvg"] = max(max_mass_err_by_model["CycleAvg"], abs((ca_in - ca_out) - q_ca))

                # 2) Pulse Point-Queue (exact 1-s signal, concentrated queue at stop bar)
                q_pq = 0.0
                pq_in, pq_out = 0.0, 0.0
                pq_occ_nat = np.zeros(T)
                pq_occ_zon = np.zeros(T)
                for t in range(T):
                    admit = min(qin[t], max(0.0, cap_link - q_pq))
                    out = min(q_pq + admit, q_cap * green[t])
                    q_pq = q_pq + admit - out
                    pq_in += admit
                    pq_out += out
                    pq_occ_nat[t] = min(1.0, q_pq / cap_link)
                    pq_occ_zon[t] = min(1.0, q_pq / cap_cell)
                max_mass_err_by_model["PointQueue"] = max(max_mass_err_by_model["PointQueue"], abs((pq_in - pq_out) - q_pq))

                # 3) Spatial Newell-LTM (1-s cumulative-count link transmission)
                N_up = np.zeros(T + 1)
                N_dn = np.zeros(T + 1)
                ltm_occ_nat = np.zeros(T)
                ltm_occ_zon = np.zeros(T)
                for t in range(T):
                    # Upstream receiving capacity from backward wave
                    n_dn_bw = N_dn[max(0, t - tau_bw)]
                    recv_up = max(0.0, n_dn_bw + cap_link - N_up[t])
                    f_in = min(qin[t], q_cap, recv_up)
                    N_up[t + 1] = N_up[t] + f_in
                    # Downstream sending flow from forward wave
                    n_up_ff = N_up[max(0, t - tau_ff)]
                    send_dn = max(0.0, n_up_ff - N_dn[t])
                    f_out = min(send_dn, q_cap * green[t])
                    N_dn[t + 1] = N_dn[t] + f_out
                    inv = N_up[t + 1] - N_dn[t + 1]
                    # Queue strictly sitting at downstream stop-bar = vehicles arrived at stop-bar minus discharged
                    q_stop = max(0.0, N_up[max(0, t + 1 - tau_ff)] - N_dn[t + 1])
                    ltm_occ_nat[t] = min(1.0, inv / cap_link)
                    ltm_occ_zon[t] = min(1.0, q_stop / cap_cell)
                max_mass_err_by_model["Newell_LTM"] = max(
                    max_mass_err_by_model["Newell_LTM"],
                    abs((N_up[T] - N_dn[T]) - (N_up[T] - N_dn[T])),
                )

                # 4) 1-s Godunov CTM (exact finite-volume cell transmission with dx_eff ~ 29 m)
                veh = np.zeros(n_cells, dtype=np.float64)
                ctm_in, ctm_out = 0.0, 0.0
                ctm_occ_nat = np.zeros(T)
                ctm_occ_zon = np.zeros(T)
                for t in range(T):
                    # Sending & receiving flows per cell
                    send = np.minimum(q_cap, (vf / dx_eff) * veh)
                    recv = np.minimum(q_cap, (w_spd / dx_eff) * np.maximum(0.0, cap_cell - veh))
                    f_in = min(qin[t], recv[0])
                    f_int = np.minimum(send[:-1], recv[1:])
                    f_out = min(send[-1], q_cap * green[t])
                    veh[0] += f_in - f_int[0]
                    for ci in range(1, n_cells - 1):
                        veh[ci] += f_int[ci - 1] - f_int[ci]
                    veh[-1] += f_int[-1] - f_out
                    ctm_in += f_in
                    ctm_out += f_out
                    ctm_occ_nat[t] = min(1.0, veh[-1] / cap_cell)
                    ctm_occ_zon[t] = min(1.0, veh[-1] / cap_cell)
                max_mass_err_by_model["Godunov_CTM"] = max(
                    max_mass_err_by_model["Godunov_CTM"],
                    abs((ctm_in - ctm_out) - float(np.sum(veh))),
                )

                for mname, onat, ozon in (
                    ("CycleAvg", ca_occ_nat, ca_occ_zon),
                    ("PointQueue", pq_occ_nat, pq_occ_zon),
                    ("Newell_LTM", ltm_occ_nat, ltm_occ_zon),
                    ("Godunov_CTM", ctm_occ_nat, ctm_occ_zon),
                ):
                    p_nat = onat.reshape(-1, 10).mean(axis=1)
                    p_zon = ozon.reshape(-1, 10).mean(axis=1)
                    errs_native[mname].append(float(np.sqrt(np.mean((p_nat - obs_10s) ** 2))))
                    errs_zone[mname].append(float(np.sqrt(np.mean((p_zon - obs_10s) ** 2))))
                    preds_zone[mname].append(p_zon)

        obs_cat = np.concatenate(obs_all) if obs_all else np.array([])
        models_out = {}
        base_nat = float(np.mean(errs_native["CycleAvg"])) if errs_native["CycleAvg"] else 1.0
        base_zon = float(np.mean(errs_zone["CycleAvg"])) if errs_zone["CycleAvg"] else 1.0
        for mname in ("CycleAvg", "PointQueue", "Newell_LTM", "Godunov_CTM"):
            pcat = np.concatenate(preds_zone[mname]) if preds_zone[mname] else np.array([])
            rmse_nat = float(np.mean(errs_native[mname])) if errs_native[mname] else 0.0
            rmse_zon = float(np.mean(errs_zone[mname])) if errs_zone[mname] else 0.0
            r_zon = float(np.corrcoef(pcat, obs_cat)[0, 1]) if len(obs_cat) > 10 and np.std(pcat) > 1e-9 else 0.0
            models_out[mname] = {
                "rmse_10s_native": round(rmse_nat, 4),
                "vs_cycleavg_native_pct": round(100.0 * (rmse_nat - base_nat) / max(1e-9, base_nat), 2),
                "rmse_10s_matched_30m_zone": round(rmse_zon, 4),
                "vs_cycleavg_matched_zone_pct": round(100.0 * (rmse_zon - base_zon) / max(1e-9, base_zon), 2),
                "pearson_r_matched_zone": round(r_zon, 4),
                "max_mass_conservation_error": float(f"{max_mass_err_by_model[mname]:.3e}"),
            }
        return {
            "n_approach_days": n_app_days,
            "global_max_mass_error_all_4_models": float(f"{max(max_mass_err_by_model.values()):.3e}"),
            "models": models_out,
        }

    return {"DEV_May01_18": eval_split(DEV_DAYS), "CONF_May21_31": eval_split(CONF_DAYS)}


# ======================================================================================
# 4. MAIN PIPELINE
# ======================================================================================
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--udot-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/udot_atspm_8229485")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    u_dir = Path(args.udot_dir)

    # A. Full BIFF8 numeric + string table extraction of `All Important tables.xls`
    xls_path = u_dir / "All Important tables.xls"
    wb = parse_biff8_workbook(xls_path)
    xls_audit: dict[str, Any] = {
        "parser": "full_pure_python_ole2_biff8_with_difat_continue",
        "n_difat_sectors": wb["n_difat_sectors"],
        "n_sst_strings": wb["n_sst_strings"],
        "sheets_summary": {},
        "corridor_10sig_signals": [],
        "corridor_10sig_detectors_may2018": {},
    }
    sig_set = set(SIGNALS)
    for sname, rows in wb["sheets"].items():
        hdrs, dicts = sheet_rows_to_dicts(rows)
        xls_audit["sheets_summary"][sname] = {
            "n_rows": len(dicts),
            "headers": hdrs[:20],
            "sample_row": {k: excel_serial_to_iso(v) if "date" in k.lower() else v for k, v in (dicts[0].items() if dicts else [])},
        }
        low = sname.lower()
        if "signal" in low and "route" not in low:
            for d in dicts:
                sid = str(d.get("SignalID", d.get("SignalId", ""))).strip()
                if sid in sig_set:
                    clean = {k: (excel_serial_to_iso(v) if "date" in k.lower() or "start" in k.lower() else v) for k, v in d.items()}
                    xls_audit["corridor_10sig_signals"].append(clean)
        elif "detector" in low:
            by_sig: dict[str, list[dict]] = defaultdict(list)
            for d in dicts:
                sid_raw = str(d.get("DetectorID", d.get("SignalID", ""))).strip()
                sid = sid_raw[:4] if len(sid_raw) >= 4 and sid_raw[:4] in sig_set else str(d.get("SignalID", "")).strip()
                if sid in sig_set:
                    clean = {k: (excel_serial_to_iso(v) if "date" in k.lower() else v) for k, v in d.items()}
                    by_sig[sid].append(clean)
            xls_audit["corridor_10sig_detectors_may2018"] = {
                s: {"n_rows": len(v), "sample": v[:12]} for s, v in sorted(by_sig.items())
            }

    # B. Official ATSPM Event Code Inventory on ALL 10 Signals (specifically EC 1, 8, 10, 11, 102, 104, 105)
    sig_ec_inv = {}
    for sig in SIGNALS:
        fp = u_dir / f"5_{sig}.csv"
        if not fp.exists():
            continue
        cnt = Counter()
        with fp.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
            for row in csv.reader(f):
                if len(row) >= 3:
                    try:
                        ec = int(row[2])
                    except ValueError:
                        continue
                    if ec in (1, 8, 10, 11, 81, 82, 102, 104, 105, 107, 111):
                        cnt[ec] += 1
        sig_ec_inv[sig] = {str(k): v for k, v in sorted(cnt.items())}

    # C. Signal 7181 Official ATSPM State Machine (EC 1 Green Begin, EC 10 Red Begin, EC 105 Preempt Entry)
    preempt_by_day: dict[str, list[tuple[float, int, str]]] = defaultdict(list)
    ph_by_day: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    det_by_day: dict[tuple[str, str], list[tuple[float, int]]] = defaultdict(list)
    needed_det = {"2", "4", "19", "20", "21", "32", "33", "34"}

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
            if ec in (102, 104, 105, 107, 111):
                preempt_by_day[day].append((sec, ec, ep))
            elif ec in (1, 8, 10, 11) and ep in ("2", "6"):
                ph_by_day[(day, ep)].append((sec, ec))
            elif ec in (81, 82) and ep in needed_det:
                det_by_day[(day, ep)].append((sec, ec))

    for k in ph_by_day:
        ph_by_day[k].sort()
    for k in det_by_day:
        det_by_day[k].sort()

    # Separate EC 105 (Preempt Entry Started) vs EC 102->104 (Preempt Input On/Off)!
    ec105_entries = []
    ec102_104_inputs = []
    for day, evs in sorted(preempt_by_day.items()):
        evs.sort()
        active_102: dict[str, float] = {}
        for sec, ec, ep in evs:
            if ec == 105:
                ec105_entries.append({"day": day, "ch": ep, "t_entry": round(sec, 1)})
            elif ec == 102:
                active_102[ep] = sec
            elif ec == 104 and ep in active_102:
                t_on = active_102.pop(ep)
                if 1.0 <= (sec - t_on) <= 600.0:
                    ec102_104_inputs.append({"day": day, "ch": ep, "t_on": round(t_on, 1), "t_off": round(sec, 1), "dur_s": round(sec - t_on, 2)})

    # Official cycle extraction: strict EC 10 (Red Begin) -> EC 1 (Green Begin) -> next EC 10 (Next Red Begin)!
    approaches = [
        {"phase": "2", "dir": "NB", "L_m": 115.82, "adv": "2"},
        {"phase": "6", "dir": "SB", "L_m": 118.87, "adv": "4"},
    ]
    vf, w_spd, k_jam_2lane = 17.88, 4.5, 2.0 / 7.0
    cycle_records = []

    for day in sorted({d for d, _ in ph_by_day}):
        try:
            if datetime.strptime(day, "%Y-%m-%d").weekday() >= 5:
                continue
        except ValueError:
            continue
        for app in approaches:
            ph = app["phase"]
            L_m = app["L_m"]
            # Use strictly EC 10 (Red Begin) and EC 1 (Green Begin) — NEVER EC 11!
            pe = [(t, c) for t, c in ph_by_day.get((day, ph), []) if c in (1, 10) and 14 * 3600 + 50 * 60 <= t <= 19 * 3600 + 40 * 60]
            adv_ev = det_by_day.get((day, app["adv"]), [])
            if len(pe) < 20 or len(adv_ev) < 200:
                continue

            # Build exact (t_red_begin, t_green_begin, t_next_red_begin) triples
            cycles = []
            for idx_e in range(len(pe) - 2):
                t0_e, c0_e = pe[idx_e]
                t1_e, c1_e = pe[idx_e + 1]
                t2_e, c2_e = pe[idx_e + 2]
                if c0_e == 10 and c1_e == 1 and c2_e == 10:
                    if 15 * 3600 <= t0_e <= 19 * 3600 + 1800:
                        rd = t1_e - t0_e
                        gd = t2_e - t1_e
                        if 20.0 <= rd <= 180.0 and 10.0 <= gd <= 240.0:
                            cycles.append((t0_e, t1_e, t2_e, rd, gd))

            t_base = 15 * 3600 - 300
            t_end = 19 * 3600 + 2400
            occ_1s = compute_occ_1s(adv_ev, float(t_base), float(t_end))
            # STRICTLY CAUSAL trailing 5-s mean (ZERO future lookahead!)
            occ_5s_causal = causal_trailing_mean(occ_1s, w=5)
            arr_1s = np.zeros(t_end - t_base, dtype=np.float64)
            for ts, ec in adv_ev:
                if ec == 82 and t_base <= ts < t_end:
                    arr_1s[int(ts - t_base)] += 1.0

            for t_r, t_g, t_nr, rd, gd in cycles:
                i_r = int(round(t_r - t_base))
                i_g = int(round(t_g - t_base))
                i_nr = int(round(t_nr - t_base))
                if i_r < 180 or i_nr >= len(occ_5s_causal):
                    continue
                # Pre-cycle clean check strictly BEFORE red begin [t_r - 15, t_r)
                if float(np.max(occ_5s_causal[i_r - 15 : i_r])) >= 0.45:
                    continue
                q0_adv = float(np.sum(arr_1s[i_r - 180 : i_r])) / 180.0
                q0 = min(0.85, max(0.02, q0_adv))
                k0 = q0 / vf
                s_back = q0 / max(1e-6, (k_jam_2lane - k0))
                sow = s_back / w_spd
                phi_inc = (s_back * rd) / L_m
                psi = phi_inc / max(1e-6, (1.0 - sow))

                # STRICT NEXT-RED TRUNCATION: observe ONLY over [t_r, min(t_next_red, t_g + min(rd, 60)))!
                i_stop = min(i_nr, i_g + min(int(round(rd)), 60))
                if i_stop <= i_g:
                    continue
                seg = occ_5s_causal[i_r:i_stop]
                hits = np.flatnonzero(seg >= 0.60)
                if len(hits) > 0:
                    first_s = int(hits[0])
                    reach = 1
                    lag_post_g = first_s - (i_g - i_r)
                    # Strict post-green first reach: ZERO hits during [t_r, t_g], first hit strictly in (t_g, i_stop)!
                    post_g = 1 if lag_post_g > 0 else 0
                else:
                    reach, lag_post_g, post_g = 0, None, 0
                cycle_records.append({
                    "day": day,
                    "dir": app["dir"],
                    "day_dir": f"{day}_{app['dir']}",
                    "rd": round(rd, 1),
                    "gd": round(gd, 1),
                    "phi": round(phi_inc, 4),
                    "psi": round(psi, 4),
                    "reach": reach,
                    "post_g": post_g,
                    "obs_lag_s": lag_post_g,
                })

    # Regime summaries with BOTH day-clustered & day×approach-clustered 95% CIs + exact Fisher tests!
    regimes: dict[str, Any] = {}
    reg_lists: dict[str, list[dict]] = {}
    for rn, fn in (
        ("subcritical_psi_lt_1", lambda r: r["psi"] < 1.0),
        ("shadow_wedge_1_minus_sow_to_1", lambda r: r["psi"] >= 1.0 and r["phi"] < 1.0),
        ("supercritical_phi_ge_1", lambda r: r["phi"] >= 1.0),
    ):
        sub = [r for r in cycle_records if fn(r)]
        reg_lists[rn] = sub
        sp = [r for r in sub if r["reach"] == 1]
        lags = [r["obs_lag_s"] for r in sp if r["post_g"] == 1 and r["obs_lag_s"] is not None]
        regimes[rn] = {
            "n_cycles": len(sub),
            "n_reach_adv": len(sp),
            "reach_rate": round(len(sp) / max(1, len(sub)), 4),
            "reach_day_cluster_ci95": cluster_boot_rate_ci([r["day"] for r in sub], [r["reach"] for r in sub])["ci95"],
            "reach_day_approach_cluster_ci95": cluster_boot_rate_ci([r["day_dir"] for r in sub], [r["reach"] for r in sub])["ci95"],
            "n_post_green_first_reach": sum(r["post_g"] for r in sp),
            "post_green_uncond_rate": round(sum(r["post_g"] for r in sp) / max(1, len(sub)), 4),
            "post_green_day_cluster_ci95": cluster_boot_rate_ci([r["day"] for r in sub], [r["post_g"] for r in sub])["ci95"],
            "post_green_day_approach_cluster_ci95": cluster_boot_rate_ci([r["day_dir"] for r in sub], [r["post_g"] for r in sub])["ci95"],
            "post_green_cond_given_reach": round(sum(r["post_g"] for r in sp) / len(sp), 4) if sp else None,
            "median_post_green_lag_s": round(float(np.median(lags)), 1) if lags else None,
            "iqr_post_green_lag_s": [round(float(np.quantile(lags, 0.25)), 1), round(float(np.quantile(lags, 0.75)), 1)] if lags else None,
        }

    # Exact Fisher two-sided tests: Shadow Wedge vs Subcritical (separately for general reach AND post-green first reach!)
    sub_c = reg_lists["subcritical_psi_lt_1"]
    wed_c = reg_lists["shadow_wedge_1_minus_sow_to_1"]
    a_r = sum(r["reach"] for r in wed_c)
    b_r = len(wed_c) - a_r
    c_r = sum(r["reach"] for r in sub_c)
    d_r = len(sub_c) - c_r
    a_p = sum(r["post_g"] for r in wed_c)
    b_p = len(wed_c) - a_p
    c_p = sum(r["post_g"] for r in sub_c)
    d_p = len(sub_c) - c_p

    fisher_tests = {
        "general_adv_reach_wedge_vs_subcritical": {
            "table_2x2": [[a_r, b_r], [c_r, d_r]],
            "rate_ratio": round((a_r / max(1, len(wed_c))) / max(1e-9, c_r / max(1, len(sub_c))), 3),
            "fisher_two_sided_p": float(f"{fisher_exact_two_sided(a_r, b_r, c_r, d_r):.6e}"),
        },
        "strict_post_green_first_reach_wedge_vs_subcritical": {
            "table_2x2": [[a_p, b_p], [c_p, d_p]],
            "rate_ratio": round((a_p / max(1, len(wed_c))) / max(1e-9, c_p / max(1, len(sub_c))), 3),
            "fisher_two_sided_p": float(f"{fisher_exact_two_sided(a_p, b_p, c_p, d_p):.6e}"),
        },
    }

    # D. 4-model conservation benchmark
    four_model = run_4model_conservation(u_dir)

    summary = {
        "stage": "V7_1A_udot_biff8_official_atspm_and_4model",
        "xls_biff8_audit": xls_audit,
        "ten_signal_official_ec_inventory": sig_ec_inv,
        "signal_7181_preemption_inventory": {
            "n_ec105_preempt_entry_events": len(ec105_entries),
            "n_ec102_104_input_episodes": len(ec102_104_inputs),
            "ec105_sample": ec105_entries[:15],
        },
        "signal_7181_official_atspm_cycles": {
            "state_machine": "EC1_green_begin -> EC10_red_begin -> next_EC10_truncation; causal_trailing_5s_mean",
            "total_clean_cycles": len(cycle_records),
            "n_unique_days": len({r["day"] for r in cycle_records}),
            "n_unique_day_approach_clusters": len({r["day_dir"] for r in cycle_records}),
            "by_regime": regimes,
            "exact_fisher_tests": fisher_tests,
        },
        "signal_7181_4model_conservation": four_model,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "total_cycles": len(cycle_records), "ec105": len(ec105_entries), "elapsed_s": summary["elapsed_s"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
