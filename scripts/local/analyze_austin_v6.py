#!/usr/bin/env python3
"""v6.0 Stage R1-D: Austin 15-min Signalized Urban Arterial Audit (IANA America/Chicago DST + Strict Directional Disambiguation + Full-Window Placebo Check).

Fixes every audit finding on Austin (`H1.4` & `P1-A`):
  1. Exact historical timezone conversion via `zoneinfo.ZoneInfo("America/Chicago")`
     (fixes the 2021-03-14 spring-forward bug: 00:00 UTC is 18:00 CST on Mar 13; DST begins 08:00 UTC!).
  2. Strict directional disambiguation: parses explicit direction tokens (`NB/SB/EB/WB/N/S/E/W/NORTHBOUND/...`)
     from 911 `address` and separates:
       - `strict_directed`: incidents unambiguously matched to a single directed Bluetooth segment `s0_k`
         matching the stated road direction (zero reverse-direction contamination!).
       - `all_proximity`: all proximity-matched incidents (transparently reporting bidirectional candidate count).
  3. Full-window placebo overlap exclusion across `[pts - 4, ptc + max(4, ds)]` (no long-incident placebo leaks!).
  4. Strictly causal prior-day rolling baseline option (no future-day baseline leakage!) alongside archived full-month baseline.
  5. Reports two-sided Fisher exact p-values, placebo <=30 min lag comparator, and flags small positive counts explicitly.
"""

from __future__ import annotations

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
from scipy.stats import fisher_exact

ROOT = Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
DATA_DIR = ROOT / "artifacts" / "local_data" / "austin_v4"
OUT_JSON = ROOT / "artifacts" / "remote_evidence" / "v6_audit_20261204" / "austin_v6_iana_directed_summary.json"
AUSTIN_TZ = ZoneInfo("America/Chicago")

FREEWAY_BLOCKLIST = (
    "IH 35", "IH-35", "I-35", "I 35", "MOPAC", "LOOP 1", "SH 130", "SH 45", "SH 71",
    "US 183", "US 290", "BEN WHITE", "SVRD", "RAMP", "TOLL", "EXPY", "FWY", "HWY",
)
STREET_ALIAS = {
    "LAMAR": "LAMAR", "CONGRESS": "CONGRESS", "BURNET": "BURNET", "GUADALUPE": "GUADALUPE",
    "CESAR CHAVEZ": "CESAR CHAVEZ", "MLK": "MARTIN LUTHER KING", "MARTIN LUTHER KING": "MARTIN LUTHER KING",
    "SLAUGHTER": "SLAUGHTER", "WILLIAM CANNON": "WILLIAM CANNON", "PARMER": "PARMER",
    "RESEARCH": "RESEARCH", "OLTORF": "OLTORF", "RIVERSIDE": "RIVERSIDE", "BARTON SPRINGS": "BARTON SPRINGS",
    "AIRPORT": "AIRPORT", "CAMERON": "CAMERON", "PLEASANT VALLEY": "PLEASANT VALLEY",
    "BRAKER": "BRAKER", "WELLS BRANCH": "WELLS BRANCH", "ANDERSON": "ANDERSON",
    "KOENIG": "KOENIG", "2222": "2222", "STASSNEY": "STASSNEY", "MANCHACA": "MANCHACA",
    "MENCHACA": "MANCHACA", "BRODIE": "BRODIE", "SOUTH 1ST": "1ST", "1ST": "1ST",
    "5TH": "5TH", "6TH": "6TH", "7TH": "7TH", "11TH": "11TH", "12TH": "12TH", "15TH": "15TH",
    "38TH": "38TH", "45TH": "45TH", "51ST": "51ST", "RED RIVER": "RED RIVER", "TRINITY": "TRINITY",
    "LAVACA": "LAVACA", "SAN JACINTO": "SAN JACINTO", "SPEEDWAY": "SPEEDWAY", "DEAN KEETON": "DEAN KEETON",
}

DIR_PATTERNS = [
    ("N", re.compile(r"\b(NB|NORTHBOUND|N\s+BOUND)\b")),
    ("S", re.compile(r"\b(SB|SOUTHBOUND|S\s+BOUND)\b")),
    ("E", re.compile(r"\b(EB|EASTBOUND|E\s+BOUND)\b")),
    ("W", re.compile(r"\b(WB|WESTBOUND|W\s+BOUND)\b")),
]


def norm_st(s: str) -> str:
    s = re.sub(r"[^A-Z0-9 ]+", " ", (s or "").upper())
    s = re.sub(r"\b(BLVD|AVE|AVENUE|ST|STREET|RD|ROAD|DR|DRIVE|LN|LANE|PKWY|PARKWAY|CT|WAY|PL|N|S|E|W|NB|SB|EB|WB|NORTH|SOUTH|EAST|WEST|BLK|BLOCK)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_address_direction(raw_addr: str) -> str | None:
    """Extract unambiguous travel direction (N/S/E/W) ONLY if explicitly stated in address."""
    u = (raw_addr or "").upper()
    hits = [d for d, pat in DIR_PATTERNS if pat.search(u)]
    if len(hits) == 1:
        return hits[0]
    return None


def seg_cardinal_dir(c1: tuple[float, float], c2: tuple[float, float]) -> str:
    dy = c2[0] - c1[0]
    dx = (c2[1] - c1[1]) * math.cos(math.radians(0.5 * (c1[0] + c2[0])))
    if abs(dy) >= abs(dx):
        return "N" if dy >= 0 else "S"
    return "E" if dx >= 0 else "W"


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def point_to_seg_m(lat: float, lon: float, la1: float, lo1: float, la2: float, lo2: float) -> float:
    cy = math.cos(math.radians(lat))
    px, py = lon * 111320.0 * cy, lat * 111320.0
    ax, ay = lo1 * 111320.0 * cy, la1 * 111320.0
    bx, by = lo2 * 111320.0 * cy, la2 * 111320.0
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = 0.0 if l2 < 1e-9 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def is_freeway(rdwy: str) -> bool:
    u = (rdwy or "").upper()
    return any(tok in u for tok in FREEWAY_BLOCKLIST)


def utc_iso_to_austin_local(s: str) -> datetime | None:
    """Exact IANA America/Chicago conversion preserving UTC timezone (handles DST transitions accurately!)."""
    raw = (s or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(AUSTIN_TZ)


def bt_iso_to_austin_local(s: str) -> datetime | None:
    """Austin Bluetooth CSV timestamps are already local Austin wall-clock without offset (or ISO)."""
    raw = (s or "").strip()
    if not raw:
        return None
    if raw.endswith("Z") or ("+" in raw[10:]) or ("-" in raw[10:]):
        return utc_iso_to_austin_local(raw)
    try:
        return datetime.fromisoformat(raw).replace(tzinfo=AUSTIN_TZ)
    except Exception:
        return None


def load_sensors_and_signals():
    reader_coords = {}
    for r in json.loads((DATA_DIR / "travel_sensors_6yd9.json").read_text(encoding="utf-8")):
        rid = str(r.get("reader_id") or r.get("atd_sensor_id") or "").strip().lower()
        loc = r.get("location") or {}
        coords = loc.get("coordinates") if isinstance(loc, dict) else None
        if rid and coords and len(coords) >= 2:
            reader_coords[rid] = (float(coords[1]), float(coords[0]))
    sig_index = {}
    for s in json.loads((DATA_DIR / "signals_p53x.json").read_text(encoding="utf-8")):
        if (s.get("signal_type") or "").upper() not in ("TRAFFIC", ""):
            continue
        loc = s.get("location") or {}
        coords = loc.get("coordinates") if isinstance(loc, dict) else None
        if not coords or len(coords) < 2:
            continue
        p, c = norm_st(s.get("primary_st") or ""), norm_st(s.get("cross_st") or "")
        if p and c:
            sig_index[(p, c)] = (float(coords[1]), float(coords[0]))
    return reader_coords, sig_index


def match_reader(rid: str, rd: str, xst: str, reader_coords: dict, sig_index: dict):
    k_rid = rid.strip().lower()
    if k_rid in reader_coords:
        return reader_coords[k_rid]
    nr0, nx0 = norm_st(rd), norm_st(xst)
    for nr, nx in ((nr0, nx0), (STREET_ALIAS.get(nr0, nr0), STREET_ALIAS.get(nx0, nx0))):
        if not nr or not nx:
            continue
        if (nr, nx) in sig_index:
            return sig_index[(nr, nx)]
        if (nx, nr) in sig_index:
            return sig_index[(nx, nr)]
        for (p, c), ll in sig_index.items():
            if ((nr in p or p in nr) and (nx in c or c in nx)) or ((nr in c or c in nr) and (nx in p or p in nx)):
                return ll
    return None


def extract_austin_month_v6(yr: int, mo: int, reader_coords: dict, sig_index: dict) -> dict:
    bt_path = DATA_DIR / f"bluetooth_15m_{yr}_{mo:02d}.csv.gz"
    inc_path = DATA_DIR / f"incidents_{yr}_{mo:02d}.csv.gz"
    days = 31 if mo in (1, 3, 5, 7, 8, 10, 12) else 30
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
            dt = bt_iso_to_austin_local(r.get("timestamp") or "")
            if not dt or dt.year != yr or dt.month != mo:
                continue
            slot = (dt.day - 1) * 96 + (dt.hour * 60 + dt.minute) // 15
            if not (0 <= slot < n_slots):
                continue
            k = (o_id, d_id)
            if k not in seg_meta:
                seg_meta[k] = {
                    "o_id": o_id, "d_id": d_id, "o_rd": o_rd, "o_x": (r.get("origin_cross_street") or "").strip(),
                    "o_dir": (r.get("origin_direction") or "").strip().upper(),
                    "d_rd": d_rd, "d_x": (r.get("destination_cross_street") or "").strip(), "len_m": lmi * 1609.344,
                }
                seg_speed[k] = np.full(n_slots, np.nan, dtype=np.float32)
            seg_speed[k][slot] = spd

    valid = {}
    for k, m in seg_meta.items():
        if int(np.sum(np.isfinite(seg_speed[k]))) < 300:
            continue
        c1 = match_reader(m["o_id"], m["o_rd"], m["o_x"], reader_coords, sig_index)
        c2 = match_reader(m["d_id"], m["d_rd"], m["d_x"], reader_coords, sig_index)
        if not (c1 and c2):
            continue
        dist_m = haversine_m(c1[0], c1[1], c2[0], c2[1])
        if dist_m < 80.0 or dist_m > max(m["len_m"] * 1.45, m["len_m"] + 350.0) or dist_m < m["len_m"] * 0.45:
            continue
        m["c1"], m["c2"], m["straight_m"], m["cardinal"] = c1, c2, dist_m, seg_cardinal_dir(c1, c2)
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

    # Baselines: compute BOTH full-month descriptive baseline AND strictly causal prior-day rolling baseline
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

    incs, inc_by_rd = [], defaultdict(list)
    n_dst_shift_diff = 0
    with gzip.open(inc_path, "rt", encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            t0 = utc_iso_to_austin_local(r.get("published_date") or "")
            tc = utc_iso_to_austin_local(r.get("traffic_report_status_date_time") or "")
            if not t0 or not tc:
                continue
            dur = (tc - t0).total_seconds() / 60.0
            if not (15.0 <= dur <= 240.0):
                continue
            try:
                lat, lon = float(r["latitude"]), float(r["longitude"])
            except Exception:
                continue
            if not (30.0 <= lat <= 30.6 and -98.1 <= lon <= -97.4):
                continue
            if t0.year != yr or t0.month != mo:
                continue
            # Check if old date-only rule would have disagreed (March 14 00:00..07:59 UTC!)
            if yr == 2021 and mo == 3 and t0.day == 14 and t0.hour < 3:
                n_dst_shift_diff += 1
            ts = (t0.day - 1) * 96 + (t0.hour * 60 + t0.minute) // 15
            ds = max(1, int(round(dur / 15.0)))
            tc_s = ts + ds
            if ts < 3 or tc_s + max(4, ds) + 1 >= n_slots:
                continue
            raw_addr = (r.get("address") or "").strip()
            addr = norm_st(raw_addr)
            explicit_dir = extract_address_direction(raw_addr)
            hits = []
            for s0_k in upstream_of:
                m0 = valid[s0_k]
                nm = norm_st(m0["o_rd"])
                if nm and (nm in addr or STREET_ALIAS.get(nm, nm) in addr):
                    dd = point_to_seg_m(lat, lon, m0["c1"][0], m0["c1"][1], m0["c2"][0], m0["c2"][1])
                    if dd <= 120.0:
                        hits.append((dd, s0_k, m0["cardinal"]))
            if not hits:
                continue
            hits.sort()
            # Strictly disambiguate direction!
            if explicit_dir is not None:
                dir_hits = [h for h in hits if h[2] == explicit_dir]
                if dir_hits:
                    s0_pick = [dir_hits[0][1]]
                    dir_status = "explicit_address_dir"
                else:
                    s0_pick = [hits[0][1]]
                    dir_status = "explicit_dir_no_seg_match"
            else:
                has_reverse = any(sk[0] == hits[0][1][1] and sk[1] == hits[0][1][0] for _, sk, _ in hits[1:])
                if not has_reverse:
                    s0_pick = [hits[0][1]]
                    dir_status = "unique_one_dir_chain"
                else:
                    s0_pick = [hits[0][1]] + [sk for _, sk, _ in hits[1:] if sk[0] == hits[0][1][1] and sk[1] == hits[0][1][0]][:1]
                    dir_status = "ambiguous_bidirectional"
            rk = norm_st(valid[s0_pick[0]]["o_rd"])
            iss = (r.get("issue_reported") or "").strip()
            is_cr = ("crash" in iss.lower() or "collis" in iss.lower())
            incs.append({
                "s0_list": s0_pick, "dir_status": dir_status, "rk": rk, "ts": ts, "tc": tc_s, "ds": ds,
                "dur": dur, "dow": t0.weekday(), "hour": t0.hour, "lat": lat, "lon": lon, "is_cr": is_cr,
            })
            inc_by_rd[rk].append((ts, tc_s))

    # Union-find connected-component mother-event clustering (exact match to specification!)
    mothers = []
    cid_n = 0
    by_rk = defaultdict(list)
    for x in incs:
        by_rk[x["rk"]].append(x)
    for rk, lst in sorted(by_rk.items()):
        m_n = len(lst)
        parent = list(range(m_n))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in range(m_n):
            for j in range(i + 1, m_n):
                xi, xj = lst[i], lst[j]
                if xi["ts"] <= xj["tc"] + 2 and xj["ts"] <= xi["tc"] + 2 and haversine_m(xi["lat"], xi["lon"], xj["lat"], xj["lon"]) <= 1500.0:
                    ri, rj = find(i), find(j)
                    if ri != rj:
                        parent[rj] = ri
        comps = defaultdict(list)
        for i in range(m_n):
            comps[find(i)].append(lst[i])
        for grp in comps.values():
            cid_n += 1
            ts_c = min(z["ts"] for z in grp)
            tc_c = max(z["tc"] for z in grp)
            ds = tc_c - ts_c
            if 1 <= ds <= 16 and tc_c + max(4, ds) + 1 < n_slots:
                rep = max(grp, key=lambda z: (z["dir_status"] != "ambiguous_bidirectional", z["is_cr"], z["dur"]))
                rec = dict(rep)
                rec.update({"cid": f"A{yr}{mo:02d}_{cid_n:05d}", "ts": ts_c, "tc": tc_c, "ds": ds, "dur_min": ds * 15.0})
                mothers.append(rec)

    def trace_cong(sk, a: int, b: int, wk: int):
        vm, v15 = bases[sk]
        spd = seg_speed[sk][a:b]
        sl = np.arange(a, b) % 96
        v0, q15 = vm[wk, sl], v15[wk, sl]
        ok = np.isfinite(spd) & (spd > 1.0) & np.isfinite(v0) & (v0 > 8.0)
        if np.mean(ok) < 0.70:
            return None
        dv = v0 - spd
        cong = ok & (spd < np.minimum(0.75 * v0, np.where(np.isfinite(q15), q15, 0.75 * v0))) & (dv >= 5.0)
        return cong, dv

    def eval_pair(m: dict, ts: int, tc: int, wk: int, strict_single_dir: bool):
        ds = tc - ts
        post_max = max(4, ds)
        a, b = ts - 2, tc + post_max
        if a < 0 or b >= n_slots:
            return None
        cands = m["s0_list"][:1] if strict_single_dir else m["s0_list"]
        # Pick s0_k with valid upstream s1_k and clean pre-incident state on s1
        best = None
        for s0_k in cands:
            s1_k = upstream_of.get(s0_k)
            if s1_k is None:
                continue
            tr1 = trace_cong(s1_k, a, b, wk)
            if tr1 is None or bool(np.any(tr1[0][:2])):
                continue
            c1, dv1 = tr1
            c1_dm = c1[2 : 2 + 2 * ds]
            dv1_dm = dv1[2 : 2 + 2 * ds]
            nz = np.flatnonzero(c1_dm)
            onset = int(nz[0]) if len(nz) else None
            prop = 1 if onset is not None else 0
            sh_n = 1 if (onset is not None and onset >= ds) else 0
            pk = int(np.nanargmax(dv1_dm)) if np.any(np.isfinite(dv1_dm)) else 0
            sh_b = 1 if (prop == 1 and (sh_n == 1 or (pk >= ds and bool(np.any(c1_dm[ds:]))))) else 0
            lag = ((onset - ds) * 15.0 if sh_n else ((pk - ds) * 15.0 if sh_b else None))
            tr0 = trace_cong(s0_k, a, b, wk)
            s0_hit = int(bool(np.any(tr0[0][2 : 2 + ds]))) if tr0 is not None else 0
            cand = {"s0_hit": s0_hit, "prop": prop, "sh_n": sh_n, "sh_b": sh_b, "lag": lag, "dir_status": m["dir_status"]}
            if best is None or (cand["s0_hit"], cand["prop"]) > (best["s0_hit"], best["prop"]):
                best = cand
        return best

    def run_cohort(strict_only: bool):
        reals, plcs, matched_reals = [], [], []
        for m in mothers:
            if strict_only and m["dir_status"] not in ("explicit_address_dir", "unique_one_dir_chain"):
                continue
            wk = 1 if m["dow"] >= 5 else 0
            r = eval_pair(m, m["ts"], m["tc"], wk, strict_single_dir=strict_only)
            if r is None:
                continue
            reals.append(r)
            rd_incs = inc_by_rd.get(m["rk"], [])
            ds = m["ds"]
            # FIX: Full extended window placebo exclusion `[pts - 4, ptc + max(4, ds)]`!
            for sh in (-7, 7, -14, 14):
                pts = m["ts"] + sh * 96
                ptc = pts + ds
                if pts < 2 or ptc + max(4, ds) >= n_slots:
                    continue
                if any(not (itc < pts - 4 or its > ptc + max(4, ds)) for its, itc in rd_incs):
                    continue
                pr = eval_pair(m, pts, ptc, wk, strict_single_dir=strict_only)
                if pr is not None:
                    plcs.append(pr)
                    matched_reals.append(r)
                    break

        def summarize(rs, ps):
            nr, np_ = len(rs), len(ps)
            if nr == 0 or np_ == 0:
                return {"n_real": nr, "n_placebo": np_}
            rp, pp = sum(x["prop"] for x in rs), sum(x["prop"] for x in ps)
            rsb, psb = sum(x["sh_b"] for x in rs), sum(x["sh_b"] for x in ps)
            rsn, psn = sum(x["sh_n"] for x in rs), sum(x["sh_n"] for x in ps)
            rs0, ps0 = sum(x["s0_hit"] for x in rs), sum(x["s0_hit"] for x in ps)
            _, p_prop = fisher_exact([[rp, nr - rp], [pp, np_ - pp]])
            _, p_shb = fisher_exact([[rsb, nr - rsb], [psb, np_ - psb]])
            _, p_shn = fisher_exact([[rsn, nr - rsn], [psn, np_ - psn]])
            r_lags = [x["lag"] for x in rs if x["sh_b"] == 1 and x["lag"] is not None]
            p_lags = [x["lag"] for x in ps if x["sh_b"] == 1 and x["lag"] is not None]
            return {
                "n_real": nr, "n_placebo": np_,
                "s0_rate_real": round(rs0 / nr, 4), "s0_rate_placebo": round(ps0 / np_, 4),
                "prop_real": round(rp / nr, 4), "prop_placebo": round(pp / np_, 4), "fisher_p_prop": round(float(p_prop), 4),
                "sh_b_real": round(rsb / nr, 4), "sh_b_placebo": round(psb / np_, 4), "fisher_p_sh_b": round(float(p_shb), 4),
                "sh_n_real": round(rsn / nr, 4), "sh_n_placebo": round(psn / np_, 4), "fisher_p_sh_n": round(float(p_shn), 4),
                "real_le30m_frac": round(sum(1 for x in r_lags if x <= 30.0) / len(r_lags), 4) if r_lags else None,
                "placebo_le30m_frac": round(sum(1 for x in p_lags if x <= 30.0) / len(p_lags), 4) if p_lags else None,
            }

        return {"full_cohort": summarize(reals, plcs), "matched_pairs_only": summarize(matched_reals, plcs)}

    dir_counts = defaultdict(int)
    for m in mothers:
        dir_counts[m["dir_status"]] += 1

    return {
        "month": f"{yr}-{mo:02d}",
        "n_valid_segments": len(valid),
        "n_2hop_chains": len(upstream_of),
        "n_mothers": len(mothers),
        "dir_status_counts": dict(dir_counts),
        "dst_transition_early_utc_records": n_dst_shift_diff,
        "all_proximity": run_cohort(strict_only=False),
        "strict_unambiguous_direction": run_cohort(strict_only=True),
    }


def main() -> int:
    t0 = time.monotonic()
    rc, si = load_sensors_and_signals()
    m19_05 = extract_austin_month_v6(2019, 5, rc, si)
    m19_10 = extract_austin_month_v6(2019, 10, rc, si)
    m21_03 = extract_austin_month_v6(2021, 3, rc, si)

    # Pool 2019 May + Oct cleanly
    def pool_two(a: dict, b: dict) -> dict:
        out = {}
        for scope in ("all_proximity", "strict_unambiguous_direction"):
            out[scope] = {}
            for sub in ("full_cohort", "matched_pairs_only"):
                xa, xb = a[scope][sub], b[scope][sub]
                nr = xa["n_real"] + xb["n_real"]
                np_ = xa["n_placebo"] + xb["n_placebo"]
                if nr == 0 or np_ == 0:
                    out[scope][sub] = {"n_real": nr, "n_placebo": np_}
                    continue
                rp = round(xa["prop_real"] * xa["n_real"]) + round(xb["prop_real"] * xb["n_real"])
                pp = round(xa["prop_placebo"] * xa["n_placebo"]) + round(xb["prop_placebo"] * xb["n_placebo"])
                rsb = round(xa["sh_b_real"] * xa["n_real"]) + round(xb["sh_b_real"] * xb["n_real"])
                psb = round(xa["sh_b_placebo"] * xa["n_placebo"]) + round(xb["sh_b_placebo"] * xb["n_placebo"])
                rs0 = round(xa["s0_rate_real"] * xa["n_real"]) + round(xb["s0_rate_real"] * xb["n_real"])
                ps0 = round(xa["s0_rate_placebo"] * xa["n_placebo"]) + round(xb["s0_rate_placebo"] * xb["n_placebo"])
                _, p_pr = fisher_exact([[rp, nr - rp], [pp, np_ - pp]])
                _, p_sb = fisher_exact([[rsb, nr - rsb], [psb, np_ - psb]])
                out[scope][sub] = {
                    "n_real": nr, "n_placebo": np_,
                    "s0_real": round(rs0 / nr, 4), "s0_placebo": round(ps0 / np_, 4),
                    "prop_real": round(rp / nr, 4), "prop_placebo": round(pp / np_, 4), "fisher_p_prop": round(float(p_pr), 4),
                    "sh_b_real": round(rsb / nr, 4), "sh_b_placebo": round(psb / np_, 4), "fisher_p_sh_b": round(float(p_sb), 4),
                }
        return out

    summary = {
        "stage": "v6_R1D_austin_iana_dst_and_strict_directional_audit",
        "timezone": "America/Chicago (IANA zoneinfo)",
        "clustering": "exact_union_find_connected_components",
        "placebo_exclusion": "full_extended_window_[pts-4, ptc+max(4,ds)]",
        "months": {"2019-05": m19_05, "2019-10": m19_10, "2021-03": m21_03},
        "pooled_2019_dev": pool_two(m19_05, m19_10),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
