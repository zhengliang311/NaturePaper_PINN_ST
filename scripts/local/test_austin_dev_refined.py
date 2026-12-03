import csv, gzip, json, math, pathlib, re, time, urllib.parse, urllib.request
from collections import defaultdict
from datetime import datetime, timezone
import numpy as np

# 1. Check BT row counts in 2020-02, 2021-03, 2021-04 (pure sensor uptime audit, NEVER peeking at results!)
for yr, mo in [(2020, 2), (2021, 3), (2021, 4)]:
    nm = mo + 1 if mo < 12 else 1
    ny = yr if mo < 12 else yr + 1
    w = f"timestamp >= '{yr}-{mo:02d}-01T00:00:00' AND timestamp < '{ny}-{nm:02d}-01T00:00:00'"
    u = "https://data.austintexas.gov/resource/v7zg-5jg9.json?$select=count(*)&$where=" + urllib.parse.quote(w)
    r = json.loads(urllib.request.urlopen(u, timeout=20).read().decode())
    print(f"BT uptime check {yr}-{mo:02d}: {r}")

# 2. Refined DEV-only (2019-05 + 2019-10) Austin check:
#    - Expanded street aliases (MLK, US 183, RM 620, WM CANNON, MANCHACA, SOUTH 1ST)
#    - Strict address-to-roadway matching (eliminates cross-street false snaps!)
#    - Clean pre-incident S0 AND S1 (purely pre-incident, ZERO post-onset leakage!)
#    - Evaluates BOTH directions of the matched roadway (since 911 has no direction flag!)
#      reporting (a) segment-level directed S1 spillback AND (b) corridor-level (either dir) S1 spillback
#      against identically constructed space-time placebos!
import sys
sys.path.insert(0, r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\scripts\local")
import analyze_austin_v4 as A

ALIAS = {
    "MLK": "MARTIN LUTHER KING", "US 183": "RESEARCH", "US183": "RESEARCH",
    "RM 620": "FM 620", "SOUTH 1ST": "1ST", "WM CANNON": "WILLIAM CANNON",
    "MANCHACA": "MENCHACA", "CESAR CHAVEZ": "CESAR CHAVEZ",
}
rc, sl = A.load_signal_and_reader_coords()
si = {(p, c): (lat, lon) for p, c, lat, lon in sl}

def match2(rid, rd, xs):
    c = A.match_reader_to_signal(rid, rd, xs, rc, si)
    if c:
        return c
    nr, nx = A.norm_st(rd), A.norm_st(xs)
    return A.match_reader_to_signal(rid, ALIAS.get(nr, nr), ALIAS.get(nx, nx), rc, si)

def run_dev_month(yr, mo):
    d = A.DATA_DIR
    days = 31 if mo in (1, 3, 5, 7, 8, 10, 12) else 30
    n_slots = days * 96
    seg_meta, seg_speed = {}, {}
    with gzip.open(d / f"bluetooth_15m_{yr}_{mo:02d}.csv.gz", "rt", encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            if (r.get("summary_interval_minutes") or "15").strip() not in ("15", "15.0", ""): continue
            o_id, d_id = r["origin_reader_identifier"].strip(), r["destination_reader_identifier"].strip()
            if not o_id or not d_id or o_id == d_id: continue
            o_rd, d_rd = r["origin_roadway"].strip(), r["destination_roadway"].strip()
            if A.is_freeway(o_rd) or A.is_freeway(d_rd): continue
            try: spd, lmi = float(r["average_speed_mph"]), float(r["segment_length_miles"])
            except: continue
            if not (1.0 <= spd <= 75.0 and 0.08 <= lmi <= 5.0): continue
            dt = A.parse_iso_utc_or_local(r["timestamp"])
            if not dt or dt.year != yr or dt.month != mo: continue
            slot = (dt.day - 1) * 96 + (dt.hour * 60 + dt.minute) // 15
            k = (o_id, d_id)
            if k not in seg_meta:
                seg_meta[k] = {"o_id": o_id, "d_id": d_id, "o_rd": o_rd, "o_x": r["origin_cross_street"], "o_dir": r["origin_direction"], "d_rd": d_rd, "d_x": r["destination_cross_street"], "len_m": lmi * 1609.344}
                seg_speed[k] = np.full(n_slots, np.nan, dtype=np.float32)
            seg_speed[k][slot] = spd

    valid = {}
    for k, m in seg_meta.items():
        if np.sum(np.isfinite(seg_speed[k])) < 300: continue
        c1 = match2(m["o_id"], m["o_rd"], m["o_x"])
        c2 = match2(m["d_id"], m["d_rd"], m["d_x"])
        if not (c1 and c2): continue
        dist_m = A.haversine_m(c1[0], c1[1], c2[0], c2[1])
        if dist_m < 80.0 or dist_m > max(m["len_m"] * 1.45, m["len_m"] + 350.0) or dist_m < m["len_m"] * 0.45: continue
        m["c1"], m["c2"] = c1, c2
        valid[k] = m

    by_dest = defaultdict(list)
    for k in valid: by_dest[k[1]].append(k)
    upstream_of = {}
    for s0_k, s0_m in valid.items():
        r_mid, r_dn = s0_k
        cands = []
        for s1_k in by_dest.get(r_mid, []):
            if s1_k[0] == r_dn: continue
            s1_m = valid[s1_k]
            same_rd = (A.norm_st(s1_m["o_rd"]) == A.norm_st(s0_m["o_rd"])) or (A.norm_st(s1_m["d_rd"]) == A.norm_st(s0_m["o_rd"]))
            v1x, v1y = (s1_m["c2"][1] - s1_m["c1"][1]) * 0.864, (s1_m["c2"][0] - s1_m["c1"][0])
            v0x, v0y = (s0_m["c2"][1] - s0_m["c1"][1]) * 0.864, (s0_m["c2"][0] - s0_m["c1"][0])
            cos_th = (v1x * v0x + v1y * v0y) / max(1e-9, math.hypot(v1x, v1y) * math.hypot(v0x, v0y))
            if same_rd and cos_th > 0.45: cands.append((cos_th, s1_k))
        if cands:
            cands.sort(reverse=True)
            upstream_of[s0_k] = cands[0][1]

    wknds = {day for day in range(1, days + 1) if datetime(yr, mo, day).weekday() >= 5}
    wknd_m = np.array([(day + 1) in wknds for day in range(days)], dtype=bool)
    bases = {}
    for k in set(valid.keys()):
        sp = seg_speed[k].reshape(days, 96)
        vm, v15 = np.full((2, 96), np.nan, dtype=np.float32), np.full((2, 96), np.nan, dtype=np.float32)
        with np.errstate(all="ignore"):
            vm[0], vm[1] = np.nanmedian(sp[~wknd_m], axis=0), np.nanmedian(sp[wknd_m], axis=0)
            v15[0], v15[1] = np.nanquantile(sp[~wknd_m], 0.15, axis=0), np.nanquantile(sp[wknd_m], 0.15, axis=0)
        bases[k] = (vm, v15)

    def trace(sk, a, b, wk):
        vm, v15 = bases[sk]
        spd = seg_speed[sk][a:b]
        sl = np.arange(a, b) % 96
        v0, vp15 = vm[wk, sl], v15[wk, sl]
        ok = np.isfinite(spd) & (spd > 0.5) & np.isfinite(v0) & (v0 > 8.0)
        if np.mean(ok) < 0.70: return None
        dv = v0 - spd
        cong = ok & (spd < np.minimum(0.75 * v0, np.where(np.isfinite(vp15), vp15, 0.75 * v0))) & (dv >= 5.0)
        return cong, dv

    incs = []
    inc_by_rd = defaultdict(list)
    with gzip.open(d / f"incidents_{yr}_{mo:02d}.csv.gz", "rt", encoding="utf-8", errors="replace") as f:
        for r in csv.DictReader(f):
            t0 = A.parse_iso_utc_or_local(r["published_date"])
            tc = A.parse_iso_utc_or_local(r["traffic_report_status_date_time"])
            if not t0 or not tc: continue
            dur = (tc - t0).total_seconds() / 60.0
            if not (15.0 <= dur <= 240.0): continue
            try: lat, lon = float(r["latitude"]), float(r["longitude"])
            except: continue
            addr = A.norm_st(r.get("address") or "")
            tl = datetime.fromtimestamp(t0.replace(tzinfo=timezone.utc).timestamp() - 5 * 3600, tz=timezone.utc).replace(tzinfo=None)
            if tl.year != yr or tl.month != mo: continue
            ts = (tl.day - 1) * 96 + (tl.hour * 60 + tl.minute) // 15
            ds = max(1, int(round(dur / 15.0)))
            tc_s = ts + ds
            if ts < 3 or tc_s + max(4, ds) + 1 >= n_slots: continue
            # Match all S0 segments whose street name is in address AND within 120 m (captures both directions!)
            hits = []
            for s0_k in upstream_of:
                m0 = valid[s0_k]
                nm = A.norm_st(m0["o_rd"])
                if nm and (nm in addr or ALIAS.get(nm, nm) in addr):
                    dd = A.point_to_seg_m(lat, lon, m0["c1"][0], m0["c1"][1], m0["c2"][0], m0["c2"][1])
                    if dd <= 120.0: hits.append((dd, s0_k))
            if not hits: continue
            hits.sort()
            # Keep closest per direction (max 2 opposite directions!)
            s0_list = [hits[0][1]]
            for _, sk in hits[1:]:
                if sk[0] == s0_list[0][1] and sk[1] == s0_list[0][0]:
                    s0_list.append(sk); break
            rk = A.norm_st(valid[s0_list[0]]["o_rd"])
            iss = (r.get("issue_reported") or "").lower()
            is_cr = ("crash" in iss or "collis" in iss)
            incs.append({"s0_list": s0_list, "rk": rk, "ts": ts, "tc": tc_s, "ds": ds, "dur": dur, "wk": 1 if tl.weekday() >= 5 else 0, "lat": lat, "lon": lon, "is_cr": is_cr})
            inc_by_rd[rk].append((ts, tc_s))

    # Deduplicate mothers on same roadway within +/-1.5 km, +/-30 min
    mothers = []
    by_rk = defaultdict(list)
    for x in incs: by_rk[x["rk"]].append(x)
    for rk, lst in by_rk.items():
        lst.sort(key=lambda z: z["ts"])
        cls = []
        for x in lst:
            hit = next((c for c in cls if x["ts"] <= c["tc"] + 2 and x["tc"] >= c["ts"] - 2 and A.haversine_m(x["lat"], x["lon"], c["lat"], c["lon"]) <= 1500.0), None)
            if hit is None: cls.append({"ts": x["ts"], "tc": x["tc"], "lat": x["lat"], "lon": x["lon"], "m": [x]})
            else: hit["tc"] = max(hit["tc"], x["tc"]); hit["m"].append(x)
        for c in cls:
            p = max(c["m"], key=lambda z: (z["is_cr"], z["dur"]))
            ds = c["tc"] - c["ts"]
            if 1 <= ds <= 16 and c["tc"] + max(4, ds) + 1 < n_slots:
                rec = dict(p); rec.update({"ts": c["ts"], "tc": c["tc"], "ds": ds}); mothers.append(rec)

    def eval_m(m, ts, tc):
        ds = tc - ts
        # Evaluate S0 own congestion AND S1 upstream congestion across matched direction(s) requiring CLEAN pre-incident S0 & S1!
        s0_any, s1_any, s1_sh_b, s1_sh_n = 0, 0, 0, 0
        valid_dir = 0
        for s0_k in m["s0_list"]:
            s1_k = upstream_of[s0_k]
            tr0 = trace(s0_k, ts - 2, tc + ds, m["wk"])
            tr1 = trace(s1_k, ts - 2, tc + ds, m["wk"])
            if tr0 is None or tr1 is None: continue
            c0, dv0 = tr0; c1, dv1 = tr1
            if bool(np.any(c0[:2])) or bool(np.any(c1[:2])): continue  # STRICT pre-incident clean S0 & S1!
            valid_dir += 1
            if bool(np.any(c0[2:2+ds])): s0_any = 1
            c1_dm, dv1_dm = c1[2:2+2*ds], dv1[2:2+2*ds]
            nz = np.flatnonzero(c1_dm)
            if len(nz):
                s1_any = 1
                on = int(nz[0])
                pk = int(np.nanargmax(dv1_dm)) if np.any(np.isfinite(dv1_dm)) else 0
                if on >= ds: s1_sh_n = 1; s1_sh_b = 1
                elif pk >= ds and bool(np.any(c1_dm[ds:])): s1_sh_b = 1
        if valid_dir == 0: return None
        return (s0_any, s1_any, s1_sh_b, s1_sh_n, m["is_cr"], ds * 15.0)

    rr, pp = [], []
    for m in mothers:
        ev = eval_m(m, m["ts"], m["tc"])
        if ev is None: continue
        rr.append(ev)
        for sh in (-7, 7, -14, 14):
            pts = m["ts"] + sh * 96; ptc = pts + m["ds"]
            if pts < 3 or ptc + max(4, m["ds"]) + 1 >= n_slots: continue
            if any(not (itc < pts - 4 or its > ptc + 4) for its, itc in inc_by_rd[m["rk"]]): continue
            pev = eval_m(m, pts, ptc)
            if pev is not None: pp.append(pev); break
    print(f"Month {yr}-{mo:02d}: valid_segs={len(valid)}, chained={len(upstream_of)}, mothers={len(mothers)}, real={len(rr)}, plc={len(pp)}")
    return rr, pp

r1, p1 = run_dev_month(2019, 5)
r2, p2 = run_dev_month(2019, 10)
R, P = r1 + r2, p1 + p2
for lbl, fn in [("ALL address-matched", lambda x: True), ("CRASH ONLY", lambda x: x[4]), ("DUR 15-45m CRASH", lambda x: x[4] and x[5] <= 45)]:
    rr = [x for x in R if fn(x)]; pp = [x for x in P if fn(x)]
    print(f"  {lbl:22s}: REAL n={len(rr):3d} S0={np.mean([x[0] for x in rr]):.3f} S1_prop={np.mean([x[1] for x in rr]):.3f} sh_b={np.mean([x[2] for x in rr]):.3f} sh_n={np.mean([x[3] for x in rr]):.3f} | PLC n={len(pp):3d} S0={np.mean([x[0] for x in pp]):.3f} S1_prop={np.mean([x[1] for x in pp]):.3f} sh_b={np.mean([x[2] for x in pp]):.3f} sh_n={np.mean([x[3] for x in pp]):.3f}")
