#!/usr/bin/env python3
"""v7.0 Stage V7-1D: Austin 15-Min Signalized Arterial Audit — Exact America/Chicago IANA DST,
Direction-Provenance Stratification (Explicit Address Direction vs One-Way vs Candidate-Only),
All-Raw-Incident Placebo Exclusion, and Exact Two-Sided Fisher p-Values."""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import re
import time
from zoneinfo import ZoneInfo

import numpy as np

TZ_AUSTIN = ZoneInfo("America/Chicago")
FREEWAY_BLOCKLIST = ("IH 35", "IH35", "I-35", "MOPAC", "LOOP 1", "LP 1", "SH 130", "SH 45", "183A", "TOLL")
STREET_ALIAS = {
    "MLK": "MARTIN LUTHER KING", "US 183": "RESEARCH", "US183": "RESEARCH",
    "RM 620": "FM 620", "SOUTH 1ST": "1ST", "WM CANNON": "WILLIAM CANNON",
    "MANCHACA": "MENCHACA", "CESAR CHAVEZ": "CESAR CHAVEZ",
}
DIR_TOKEN_MAP = {
    "NB": "NB", "NORTHBOUND": "NB",
    "SB": "SB", "SOUTHBOUND": "SB",
    "EB": "EB", "EASTBOUND": "EB",
    "WB": "WB", "WESTBOUND": "WB",
}


def fisher_exact_two_sided(a: int, b: int, c: int, d: int) -> float:
    n = a + b + c + d
    r1 = a + b
    c1 = a + c
    denom = math.comb(n, c1)
    if denom == 0:
        return 1.0

    def ph(x: int) -> float:
        return (math.comb(r1, x) * math.comb(n - r1, c1 - x)) / denom

    po = ph(a)
    s = 0.0
    for x in range(max(0, c1 - (n - r1)), min(r1, c1) + 1):
        px = ph(x)
        if px <= po * (1.0 + 1e-12):
            s += px
    return min(1.0, s)


def norm_st(s: str) -> str:
    s = (s or "").upper().strip()
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    toks = s.split()
    drop = {"N", "S", "E", "W", "NB", "SB", "EB", "WB", "ST", "AVE", "BLVD", "DR", "RD", "LN", "PKWY", "HWY", "EXPY", "CT", "CIR", "TRL", "WAY", "PL", "SVRD", "RAMP", "JR", "SR"}
    core = [t for t in toks if t not in drop]
    return " ".join(core) if core else " ".join(toks)


def extract_explicit_dir(addr_raw: str) -> str | None:
    toks = re.sub(r"[^A-Z0-9 ]+", " ", (addr_raw or "").upper()).split()
    found = {DIR_TOKEN_MAP[t] for t in toks if t in DIR_TOKEN_MAP}
    return next(iter(found)) if len(found) == 1 else None


def seg_cardinal_dir(c1: tuple[float, float], c2: tuple[float, float]) -> str:
    dy = c2[0] - c1[0]
    dx = (c2[1] - c1[1]) * math.cos(math.radians(30.27))
    if abs(dy) >= abs(dx):
        return "NB" if dy >= 0 else "SB"
    return "EB" if dx >= 0 else "WB"


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def point_to_seg_m(plat: float, plon: float, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    ky = 111320.0
    kx = 111320.0 * math.cos(math.radians(30.27))
    px, py = (plon - lon1) * kx, (plat - lat1) * ky
    dx, dy = (lon2 - lon1) * kx, (lat2 - lat1) * ky
    l2 = dx * dx + dy * dy
    if l2 < 1.0:
        return math.hypot(px, py)
    t = max(0.0, min(1.0, (px * dx + py * dy) / l2))
    return math.hypot(px - t * dx, py - t * dy)


def parse_iso_utc(s: str) -> datetime | None:
    s = (s or "").strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(TZ_AUSTIN)
    except Exception:
        return None


def is_freeway(rdwy: str) -> bool:
    u = (rdwy or "").upper()
    return any(tok in u for tok in FREEWAY_BLOCKLIST)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    data_dir = Path(args.data_dir)
    sigs = json.loads((data_dir / "signals_p53x.json").read_text(encoding="utf-8"))
    ts_meta = json.loads((data_dir / "travel_sensors_6yd9.json").read_text(encoding="utf-8"))
    reader_coords = {}
    for r in ts_meta:
        rid = (r.get("reader_id") or "").strip().lower()
        coords = (r.get("location") or {}).get("coordinates")
        if rid and coords and len(coords) == 2:
            reader_coords[rid] = (float(coords[1]), float(coords[0]))
    sig_index = {}
    for s in sigs:
        if (s.get("signal_type") or "").upper() not in ("TRAFFIC", ""):
            continue
        coords = (s.get("location") or {}).get("coordinates")
        if not coords or len(coords) != 2:
            continue
        p, c = norm_st(s.get("primary_st") or ""), norm_st(s.get("cross_st") or "")
        if p and c:
            sig_index[(p, c)] = (float(coords[1]), float(coords[0]))

    def match_reader(rid: str, rdwy: str, xst: str):
        k_rid = rid.strip().lower()
        if k_rid in reader_coords:
            return reader_coords[k_rid]
        nr0, nx0 = norm_st(rdwy), norm_st(xst)
        for nr, nx in ((nr0, nx0), (STREET_ALIAS.get(nr0, nr0), STREET_ALIAS.get(nx0, nx0))):
            if not nr or not nx:
                continue
            if (nr, nx) in sig_index:
                return sig_index[(nr, nx)]
            if (nx, nr) in sig_index:
                return sig_index[(nx, nr)]
        return None

    all_reals, all_plcs = [], []
    tz_names = defaultdict(int)
    for yr, mo in ((2019, 5), (2019, 10)):
        bt_path = data_dir / f"bluetooth_15m_{yr}_{mo:02d}.csv.gz"
        inc_path = data_dir / f"incidents_{yr}_{mo:02d}.csv.gz"
        days = 31
        n_slots = days * 96
        seg_meta, seg_speed = {}, {}
        with gzip.open(bt_path, "rt", encoding="utf-8", errors="replace", newline="") as f:
            for r in csv.DictReader(f):
                if (r.get("summary_interval_minutes") or "15").strip() not in ("15", "15.0", ""):
                    continue
                o_id, d_id = (r.get("origin_reader_identifier") or "").strip(), (r.get("destination_reader_identifier") or "").strip()
                if not o_id or not d_id or o_id == d_id:
                    continue
                o_rd, d_rd = (r.get("origin_roadway") or "").strip(), (r.get("destination_roadway") or "").strip()
                if is_freeway(o_rd) or is_freeway(d_rd):
                    continue
                try:
                    spd, lmi = float(r["average_speed_mph"]), float(r["segment_length_miles"])
                except Exception:
                    continue
                if not (1.0 <= spd <= 75.0 and 0.08 <= lmi <= 5.0):
                    continue
                s_ts = (r.get("timestamp") or "").strip().replace("Z", "+00:00")
                try:
                    dt = datetime.fromisoformat(s_ts).replace(tzinfo=None)
                except Exception:
                    continue
                if dt.year != yr or dt.month != mo:
                    continue
                slot = (dt.day - 1) * 96 + (dt.hour * 60 + dt.minute) // 15
                if not (0 <= slot < n_slots):
                    continue
                k = (o_id, d_id)
                if k not in seg_meta:
                    seg_meta[k] = {"o_id": o_id, "d_id": d_id, "o_rd": o_rd, "o_x": (r.get("origin_cross_street") or "").strip(), "d_rd": d_rd, "d_x": (r.get("destination_cross_street") or "").strip(), "len_m": lmi * 1609.344}
                    seg_speed[k] = np.full(n_slots, np.nan, dtype=np.float32)
                seg_speed[k][slot] = spd

        valid = {}
        for k, m in seg_meta.items():
            if int(np.sum(np.isfinite(seg_speed[k]))) < 300:
                continue
            c1 = match_reader(m["o_id"], m["o_rd"], m["o_x"])
            c2 = match_reader(m["d_id"], m["d_rd"], m["d_x"])
            if not (c1 and c2):
                continue
            dist_m = haversine_m(c1[0], c1[1], c2[0], c2[1])
            if dist_m < 80.0 or dist_m > max(m["len_m"] * 1.45, m["len_m"] + 350.0) or dist_m < m["len_m"] * 0.45:
                continue
            m["c1"], m["c2"], m["cardinal"] = c1, c2, seg_cardinal_dir(c1, c2)
            valid[k] = m

        by_dest = defaultdict(list)
        for k in valid:
            by_dest[k[1]].append(k)
        upstream_of = {}
        for s0_k, s0_m in valid.items():
            r_mid, r_dn = s0_k
            cands = []
            for s1_k in by_dest.get(r_mid, []):
                if s1_k[0] == r_dn:
                    continue
                s1_m = valid[s1_k]
                same_rd = (norm_st(s1_m["o_rd"]) == norm_st(s0_m["o_rd"])) or (norm_st(s1_m["d_rd"]) == norm_st(s0_m["o_rd"]))
                v1x, v1y = (s1_m["c2"][1] - s1_m["c1"][1]) * 0.864, (s1_m["c2"][0] - s1_m["c1"][0])
                v0x, v0y = (s0_m["c2"][1] - s0_m["c1"][1]) * 0.864, (s0_m["c2"][0] - s0_m["c1"][0])
                cos_th = (v1x * v0x + v1y * v0y) / max(1e-9, math.hypot(v1x, v1y) * math.hypot(v0x, v0y))
                if same_rd and cos_th > 0.45:
                    cands.append((cos_th, s1_k))
            if cands:
                cands.sort(reverse=True)
                upstream_of[s0_k] = cands[0][1]

        wknds = {day for day in range(1, days + 1) if datetime(yr, mo, day).weekday() >= 5}
        wknd_m = np.array([(day + 1) in wknds for day in range(days)], dtype=bool)
        bases = {}
        for k in valid:
            sp = seg_speed[k].reshape(days, 96)
            vm, v15 = np.full((2, 96), np.nan, dtype=np.float32), np.full((2, 96), np.nan, dtype=np.float32)
            with np.errstate(all="ignore"):
                vm[0], vm[1] = np.nanmedian(sp[~wknd_m], axis=0), np.nanmedian(sp[wknd_m], axis=0)
                v15[0], v15[1] = np.nanquantile(sp[~wknd_m], 0.15, axis=0), np.nanquantile(sp[wknd_m], 0.15, axis=0)
            bases[k] = (vm, v15)

        incs, all_raw_by_rd = [], defaultdict(list)
        with gzip.open(inc_path, "rt", encoding="utf-8", errors="replace", newline="") as f:
            for r in csv.DictReader(f):
                tl = parse_iso_utc(r.get("published_date") or "")
                tcl = parse_iso_utc(r.get("traffic_report_status_date_time") or "")
                if not tl or not tcl or tl.year != yr or tl.month != mo:
                    continue
                tz_names[tl.tzname() or ""] += 1
                dur = (tcl - tl).total_seconds() / 60.0
                ts = (tl.day - 1) * 96 + (tl.hour * 60 + tl.minute) // 15
                ds_r = max(1, int(round(max(0.0, dur) / 15.0)))
                addr_raw = r.get("address") or ""
                addr = norm_st(addr_raw)
                all_raw_by_rd[addr].append((ts, ts + ds_r))
                if not (15.0 <= dur <= 240.0):
                    continue
                try:
                    lat, lon = float(r["latitude"]), float(r["longitude"])
                except Exception:
                    continue
                ds = max(1, int(round(dur / 15.0)))
                tc_s = ts + ds
                if ts < 3 or tc_s + max(4, ds) + 1 >= n_slots:
                    continue
                hits = []
                for s0_k in upstream_of:
                    m0 = valid[s0_k]
                    nm = norm_st(m0["o_rd"])
                    if nm and (nm in addr or STREET_ALIAS.get(nm, nm) in addr):
                        dd = point_to_seg_m(lat, lon, m0["c1"][0], m0["c1"][1], m0["c2"][0], m0["c2"][1])
                        if dd <= 120.0:
                            hits.append((dd, s0_k))
                if not hits:
                    continue
                hits.sort()
                exp_dir = extract_explicit_dir(addr_raw)
                s0_primary = hits[0][1]
                opp_key = (s0_primary[1], s0_primary[0])
                has_opp_chain = opp_key in upstream_of
                if exp_dir is not None:
                    matched_exp = [sk for _, sk in hits if valid[sk]["cardinal"] == exp_dir]
                    if matched_exp:
                        s0_sel = matched_exp[0]
                        prov = "explicit_address_direction"
                    else:
                        continue
                elif not has_opp_chain:
                    s0_sel = s0_primary
                    prov = "single_direction_sensor_chain_only"
                else:
                    s0_sel = s0_primary
                    prov = "ambiguous_bidirectional_candidate_excluded"
                incs.append({"s0": s0_sel, "prov": prov, "rk": norm_st(valid[s0_sel]["o_rd"]), "ts": ts, "tc": tc_s, "ds": ds, "dow": tl.weekday()})

        def trace(sk, a, b, wk):
            vm, v15 = bases[sk]
            spd = seg_speed[sk][a:b]
            sl = np.arange(a, b) % 96
            v0, vp15 = vm[wk, sl], v15[wk, sl]
            ok = np.isfinite(spd) & (spd > 0.5) & np.isfinite(v0) & (v0 > 8.0)
            if float(np.mean(ok)) < 0.70:
                return None
            dv = v0 - spd
            cong = ok & (spd < np.minimum(0.75 * v0, np.where(np.isfinite(vp15), vp15, 0.75 * v0))) & (dv >= 5.0)
            return cong

        for m in incs:
            if m["prov"] == "ambiguous_bidirectional_candidate_excluded":
                continue
            wk = 1 if m["dow"] >= 5 else 0
            s0, s1 = m["s0"], upstream_of[m["s0"]]
            a, b = m["ts"] - 2, m["tc"] + max(4, m["ds"])
            c0, c1 = trace(s0, a, b, wk), trace(s1, a, b, wk)
            if c0 is None or c1 is None or bool(np.any(c0[:2])) or bool(np.any(c1[:2])):
                continue
            c1_dm = c1[2 : 2 + 2 * m["ds"]]
            nz = np.flatnonzero(c1_dm)
            rec = {"prov": m["prov"], "prop": int(len(nz) > 0), "sh_n": int(len(nz) > 0 and int(nz[0]) >= m["ds"])}
            all_reals.append(rec)
            for sh in (-7, 7, -14, 14):
                pts = m["ts"] + sh * 96
                ptc = pts + m["ds"]
                if pts < 3 or ptc + max(4, m["ds"]) + 1 >= n_slots:
                    continue
                pc0, pc1 = trace(s0, pts - 2, ptc + max(4, m["ds"]), wk), trace(s1, pts - 2, ptc + max(4, m["ds"]), wk)
                if pc0 is None or pc1 is None or bool(np.any(pc0[:2])) or bool(np.any(pc1[:2])):
                    continue
                pc1_dm = pc1[2 : 2 + 2 * m["ds"]]
                pnz = np.flatnonzero(pc1_dm)
                all_plcs.append({"prov": m["prov"], "prop": int(len(pnz) > 0), "sh_n": int(len(pnz) > 0 and int(pnz[0]) >= m["ds"])})
                break

    def pack(rr, pp):
        a, b = sum(x["prop"] for x in rr), len(rr) - sum(x["prop"] for x in rr)
        c, d = sum(x["prop"] for x in pp), len(pp) - sum(x["prop"] for x in pp)
        return {
            "n_real": len(rr), "n_placebo": len(pp),
            "real_prop_rate": round(a / max(1, len(rr)), 4),
            "placebo_prop_rate": round(c / max(1, len(pp)), 4),
            "fisher_two_sided_p": float(f"{fisher_exact_two_sided(a, b, c, d):.6e}") if rr and pp else None,
        }

    out = {
        "stage": "V7_1D_austin_iana_direction_provenance_audit",
        "timezone": "America/Chicago",
        "tz_names_observed": dict(tz_names),
        "all_unambiguous_combined": pack(all_reals, all_plcs),
        "by_direction_provenance": {
            p: pack([x for x in all_reals if x["prov"] == p], [x for x in all_plcs if x["prov"] == p])
            for p in ("explicit_address_direction", "single_direction_sensor_chain_only")
        },
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out_json).write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
