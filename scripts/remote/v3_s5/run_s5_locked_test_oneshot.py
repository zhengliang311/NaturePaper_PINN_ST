#!/usr/bin/env python3
"""Stage S5: Pre-Registered ONE-SHOT Out-of-Time LOCKED_TEST Unlock across ALL THREE Real-City Tiers.

STRICT GOVERNANCE (GATE V5):
  - Executed ONCE (`max_auto_retry=0`) using 100% FROZEN formulas, thresholds, and parameters from DEV (Stages S1-S4).
  - Unlocks THREE completely independent, strictly future out-of-time LOCKED_TEST holdouts:
      1. California TraffiDent May 2024 (`2024_p05.npy` + `incidents_y2024.csv` — 1 full year after May 2023 DEV!)
         - Includes frozen H1 Shadow + Phase-Wedge test + Matched Placebo + OUT-OF-TIME Info-0..Info-3 trained on 2023 DEV!
      2. Paris Signalized Streets Nov 2026 (`locked_test_2026_11/`, 21 days — strictly future vs May-Sep 2026 DEV!)
         - Frozen thresholds (k > max(k_p90, 15%), dk >= 5%), 2-hop mother clustering, post_h=2h, matched placebo!
      3. Salt Lake City UDOT 0.1 s ATSPM May 21-31, 2018 (`5_7181.csv`, 9 untouched late-May weekdays!)
         - Frozen Pulse-Resolved Newell-LTM (`lag=7s, sat=0.95 vps`) vs Cycle-Averaged + 390ft Shadow + H2 Aliasing!
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import date, datetime, timezone
import gzip
import json
import math
import os
from pathlib import Path
import random
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np

MILE_TO_M = 1609.344
MPH_TO_MPS = 0.44704
PARIS_TZ = ZoneInfo("Europe/Paris")


def compute_auroc(y_true: np.ndarray, scores: np.ndarray) -> float | None:
    mask = np.isfinite(scores)
    y = y_true[mask]
    s = scores[mask]
    n_pos = int(np.sum(y == 1))
    n_neg = int(len(y) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return None
    order = np.argsort(s, kind="mergesort")
    s_ord = s[order]
    y_ord = y[order]
    n = len(s_ord)
    ranks = np.empty(n, dtype=np.float64)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and s_ord[j + 1] == s_ord[i]:
            j += 1
        ranks[i : j + 1] = 0.5 * (i + j) + 1.0
        i = j + 1
    u = float(np.sum(ranks[y_ord == 1])) - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)


def cluster_boot_rate(cids: list[str], y: list[int], *, n_boot: int = 1000, seed: int = 20261205) -> dict:
    if not y:
        return {"n": 0, "k": 0, "rate": None, "ci95": [None, None]}
    by_cl: dict[str, list[int]] = defaultdict(list)
    for cid, yi in zip(cids, y):
        by_cl[cid].append(int(yi))
    lens = np.array([len(v) for v in by_cl.values()], dtype=np.int64)
    sums = np.array([sum(v) for v in by_cl.values()], dtype=np.int64)
    n_tot, k_tot, m = int(np.sum(lens)), int(np.sum(sums)), len(lens)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, m, size=(n_boot, m))
    br = np.sum(sums[idx], axis=1) / np.maximum(1, np.sum(lens[idx], axis=1))
    lo, hi = np.quantile(br, [0.025, 0.975])
    return {"n": n_tot, "k": k_tot, "n_clusters": m, "rate": round(k_tot / n_tot, 4), "ci95": [round(float(lo), 4), round(float(hi), 4)]}


def boot_mean_ci(vals: list[float], *, n_boot: int = 1000, seed: int = 20261205) -> dict:
    if not vals:
        return {"n": 0, "mean": None, "ci95": [None, None]}
    arr = np.array(vals, dtype=np.float64)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    bm = np.mean(arr[idx], axis=1)
    lo, hi = np.quantile(bm, [0.025, 0.975])
    return {"n": len(vals), "mean": round(float(np.mean(arr)), 4), "ci95": [round(float(lo), 4), round(float(hi), 4)]}


# =============================================================================
# 1. CALIFORNIA TRAFFIDENT MAY 2024 LOCKED_TEST (FROZEN FROM DEV S1C)
# =============================================================================
def run_traffident_2024_locked(s0_root: Path, dev_s1_dir: Path) -> dict:
    t0 = time.monotonic()
    td_dir = s0_root / "traffident_xtraffic" / "range_extracted"
    node_order = np.load(td_dir / "node_order.npy")
    sid_to_idx = {int(sid): int(i) for i, sid in enumerate(node_order)}

    corridors: dict[tuple[str, str], list[dict]] = defaultdict(list)
    with (td_dir / "sensor_meta_feature.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            try:
                sid = int(float((r.get("station_id") or "").strip()))
                pm = float((r.get("Abs PM") or "").strip())
            except ValueError:
                continue
            idx = sid_to_idx.get(sid)
            if idx is None:
                continue
            fwy = (r.get("Fwy") or "").strip().split(".")[0]
            direc = (r.get("Direction") or "").strip().upper()
            stype = (r.get("Type") or "").strip()
            if stype.lower() == "mainline" and fwy and direc in ("N", "S", "E", "W"):
                corridors[(fwy, direc)].append({"idx": idx, "sid": sid, "pm": pm})
    for k in corridors:
        corridors[k].sort(key=lambda x: x["pm"])

    # Load 2024_p05.npy cleanly (inspect shape/dtype & select [flow, occ, speed] channels)
    arr_raw = np.load(td_dir / "2024_p05.npy", mmap_mode="r")
    raw_shape = list(arr_raw.shape)
    raw_dtype = str(arr_raw.dtype)
    # Convert strictly needed first 3 channels (or identify flow/occ/speed across all channels) to float32
    sample = np.asarray(arr_raw[::19, ::23, :], dtype=np.float32)
    ch_stats = []
    for c in range(sample.shape[2]):
        v = sample[:, :, c]
        v = v[np.isfinite(v) & (v > 0)]
        p50 = float(np.median(v)) if len(v) else 0.0
        p95 = float(np.quantile(v, 0.95)) if len(v) else 0.0
        p99 = float(np.quantile(v, 0.99)) if len(v) else 0.0
        ch_stats.append((c, p50, p95, p99))
    # Pick best flow (p95 > 100), occ (0 < p95 <= 0.5), speed (40 <= p50 <= 75, p99 <= 90)
    occ_c = min((x for x in ch_stats if 0.005 <= x[2] <= 0.8), key=lambda x: x[2])[0]
    spd_c = min((x for x in ch_stats if x[0] != occ_c and 35.0 <= x[1] <= 80.0 and x[3] <= 95.0), key=lambda x: abs(x[1] - 65.0))[0]
    flw_c = max((x for x in ch_stats if x[0] not in (occ_c, spd_c)), key=lambda x: x[2])[0]

    # Materialize ONLY those 3 channels in float32 (~1.8 GB) for blazing-fast analysis
    arr = np.empty((arr_raw.shape[0], arr_raw.shape[1], 3), dtype=np.float32)
    arr[:, :, 0] = arr_raw[:, :, flw_c]
    arr[:, :, 1] = arr_raw[:, :, occ_c]
    arr[:, :, 2] = arr_raw[:, :, spd_c]
    c_flw, c_occ, c_spd = 0, 1, 2
    n_st, n_t, _ = arr.shape
    n_days = n_t // 288

    # Parse May 2024 CHP incidents (identical frozen filters: 10..240 min, [-6, +18] slot margins)
    incs_raw = []
    with (td_dir / "incidents_y2024.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            dt_s = (r.get("dt") or "").strip()
            try:
                mm, dd, yy = int(dt_s[0:2]), int(dt_s[3:5]), int(dt_s[6:10])
                if yy != 2024 or mm != 5:
                    continue
                hh, mi = int(dt_s[11:13]), int(dt_s[14:16])
                dur = float((r.get("duration") or "").strip())
                pm = float((r.get("Abs PM") or "").strip())
            except (ValueError, IndexError):
                continue
            if not (10.0 <= dur <= 240.0):
                continue
            fwy = (r.get("Fwy") or "").strip().split(".")[0]
            direc = (r.get("Freeway_direction") or "").strip().upper()
            if not fwy or direc not in ("N", "S", "E", "W"):
                continue
            ts = (dd - 1) * 288 + (hh * 60 + mi) // 5
            ds = max(2, int(round(dur / 5.0)))
            tc = ts + ds
            if ts < 6 or tc + 18 >= n_t:
                continue
            incs_raw.append({
                "t_start": ts, "t_clear": tc, "dur_min": dur, "dur_slots": ds,
                "fwy": fwy, "dir": direc, "pm": pm,
                "dow": datetime(2024, 5, dd).weekday(), "hour": hh,
                "type": (r.get("Type") or "Unknown").strip(),
            })

    # Cluster into independent mother incidents (identical frozen clustering)
    by_corr: dict[tuple[str, str], list[dict]] = defaultdict(list)
    inc_by_corr: dict[tuple[str, str], list[tuple[int, int, float]]] = defaultdict(list)
    for inc in incs_raw:
        by_corr[(inc["fwy"], inc["dir"])].append(inc)
        inc_by_corr[(inc["fwy"], inc["dir"])].append((inc["t_start"], inc["t_clear"], inc["pm"]))

    mothers = []
    cid_num = 0
    for key, lst in sorted(by_corr.items()):
        lst.sort(key=lambda x: (x["t_start"], x["pm"]))
        cls: list[dict] = []
        for inc in lst:
            hit = next((c for c in cls if inc["t_start"] <= c["tc"] + 3 and inc["t_clear"] >= c["ts"] - 3 and abs(inc["pm"] - c["pm"]) <= 2.0), None)
            if hit is None:
                cid_num += 1
                cls.append({"cid": f"T24_{cid_num:06d}", "ts": inc["t_start"], "tc": inc["t_clear"], "pm": inc["pm"], "m": [inc]})
            else:
                hit["tc"] = max(hit["tc"], inc["t_clear"])
                hit["m"].append(inc)
        for c in cls:
            p = max(c["m"], key=lambda x: (x["dur_min"], -x["t_start"]))
            ds = c["tc"] - c["ts"]
            if 2 <= ds <= 48:
                rec = dict(p)
                rec.update({"cluster_id": c["cid"], "t_start": c["ts"], "t_clear": c["tc"], "dur_slots": ds, "dur_min": ds * 5.0})
                mothers.append(rec)

    def find_chain(st_list: list[dict], pm: float, direc: str) -> list[tuple[dict, float]]:
        ups = []
        if direc in ("N", "E"):
            for st in reversed(st_list):
                d = pm - st["pm"]
                if d < 0.03: continue
                if d > 10.0: break
                ups.append((st, d * MILE_TO_M))
        else:
            for st in st_list:
                d = st["pm"] - pm
                if d < 0.03: continue
                if d > 10.0: break
                ups.append((st, d * MILE_TO_M))
        ch: list[tuple[dict, float]] = []
        for st, dm in ups:
            if not ch:
                if dm <= 2400.0: ch.append((st, dm))
            elif dm - ch[-1][1] >= 350.0:
                ch.append((st, dm))
                if len(ch) >= 4: break
        return ch

    m_chains, needed = [], set()
    no_ch = 0
    for m in mothers:
        ch = find_chain(corridors.get((m["fwy"], m["dir"]), []), m["pm"], m["dir"])
        if len(ch) < 2 or ch[1][1] > 6500.0:
            no_ch += 1
            continue
        m_chains.append((m, ch))
        for st, _ in ch:
            needed.add(st["idx"])

    wknds = {d for d in range(1, n_days + 1) if datetime(2024, 5, d).weekday() >= 5}
    wknd_mask = np.array([(d + 1) in wknds for d in range(n_days)], dtype=bool)
    wkdy_mask = ~wknd_mask
    bases = {}
    for s_i in needed:
        sp = arr[s_i, :, c_spd].reshape(n_days, 288)
        oc = arr[s_i, :, c_occ].reshape(n_days, 288)
        fl = arr[s_i, :, c_flw].reshape(n_days, 288)
        sc = np.where((sp > 1.0) & np.isfinite(sp), sp, np.nan)
        oc_c = np.where((oc >= 0.0) & (oc <= 1.0) & np.isfinite(oc), oc, np.nan)
        fl_c = np.where((fl >= 0.0) & np.isfinite(fl), fl, np.nan)
        vm = np.full((2, 288), np.nan, dtype=np.float32)
        kp = np.full((2, 288), np.nan, dtype=np.float32)
        with np.errstate(all="ignore"):
            vm[0], vm[1] = np.nanmedian(sc[wkdy_mask], axis=0), np.nanmedian(sc[wknd_mask], axis=0)
            kp[0], kp[1] = np.nanquantile(oc_c[wkdy_mask], 0.90, axis=0), np.nanquantile(oc_c[wknd_mask], 0.90, axis=0)
        vf_v = fl_c[np.isfinite(fl_c) & (fl_c > 0)]
        vs_v = sc[np.isfinite(sc)]
        if len(vf_v) < 200 or len(vs_v) < 200:
            continue
        bases[s_i] = (vm, kp, max(float(np.quantile(vf_v, 0.95)) / 300.0, 0.10), min(max(float(np.quantile(vs_v, 0.90)) * MPH_TO_MPS, 18.0), 36.0), 5.0)

    def trace(s_i: int, a: int, b: int, wk: int) -> tuple[np.ndarray, np.ndarray] | None:
        bs = bases.get(s_i)
        if bs is None: return None
        vm, kp, _, _, _ = bs
        spd = arr[s_i, a:b, c_spd]
        occ = arr[s_i, a:b, c_occ]
        sl = np.arange(a, b) % 288
        v0, k0 = vm[wk, sl], kp[wk, sl]
        ok = np.isfinite(spd) & (spd > 0.5) & np.isfinite(v0) & (v0 > 15.0)
        if np.mean(ok) < 0.75: return None
        dv = v0 - spd
        ov = np.isfinite(occ) & (occ >= 0.0) & np.isfinite(k0)
        ohi = np.where(ov, occ > np.maximum(k0, 0.08), True)
        cong = ok & (spd < np.minimum(0.75 * v0, 45.0)) & (dv >= 12.0) & (ohi | (spd < 35.0))
        return cong, dv

    def eval_one(m: dict, ch: list[tuple[dict, float]], ts: int, tc: int, wk: int) -> dict | None:
        s0, l0 = ch[0]
        s1, l1 = ch[1]
        a, b = ts - 3, tc + 12
        if a < 0 or b >= n_t: return None
        tr1 = trace(s1["idx"], a, b, wk)
        if tr1 is None: return None
        c1, dv1 = tr1
        pre_c = bool(np.any(c1[:3]))
        ds = tc - ts
        full = c1[3:]
        nz = np.flatnonzero(full)
        onset = int(nz[0]) if len(nz) else None
        pk_rel = int(np.nanargmax(dv1[3:])) if np.any(np.isfinite(dv1[3:])) else 0
        post_any = bool(np.any(c1[3 + ds :]))
        at_clr = bool(c1[3 + ds]) if (3 + ds) < len(c1) else False

        farther = False
        for hi in range(2, len(ch)):
            trh = trace(ch[hi][0]["idx"], a, b, wk)
            if trh is None or np.any(trh[0][:3]): continue
            nzh = np.flatnonzero(trh[0][3:])
            if len(nzh) and int(nzh[0]) >= ds:
                farther = True

        if onset is None:
            sh_n, sh_b = 0, 0
        elif onset >= ds or farther:
            sh_n, sh_b = 1, 1
        elif pk_rel >= ds and post_any:
            sh_n, sh_b = 0, 1
        else:
            sh_n, sh_b = 0, 0

        _, _, qcap, vf, w = bases[s1["idx"]]
        kcrit, kjam = qcap / vf, qcap / vf + qcap / w
        fp = arr[s1["idx"], ts - 3 : ts, c_flw]
        fpv = fp[np.isfinite(fp) & (fp >= 0)]
        qin = float(np.mean(fpv)) / 300.0 if len(fpv) else 0.0
        rho0 = min(max(qin / qcap, 0.0), 1.3)
        qinc = 0.50 * qcap
        s0_dv, s0_occ = 0.0, 0.0
        if s0["idx"] in bases:
            f0 = arr[s0["idx"], ts : min(tc, ts + 3), c_flw]
            f0v = f0[np.isfinite(f0) & (f0 >= 0)]
            if len(f0v): qinc = min(float(np.min(f0v)) / 300.0, qcap)
            tr0 = trace(s0["idx"], a, min(b, ts + 2), wk)
            if tr0 is not None and len(tr0[1]) > 3: s0_dv = float(np.nanmax(tr0[1][3:]))
            o0 = arr[s0["idx"], ts : ts + 2, c_occ]
            o0v = o0[np.isfinite(o0) & (o0 >= 0)]
            if len(o0v): s0_occ = float(np.max(o0v))
        qin_e = min(qin, qcap * 0.99)
        qbot = min(qinc, qin_e * 0.95)
        kin = qin_e / vf
        kinc = max(kjam - qbot / w, kin + 0.005)
        sb = max(0.05, min(w * 0.95, (qin_e - qbot) / (kinc - kin)))
        sow = sb / w
        phi = (sb * ds * 300.0) / max(l1, 100.0)
        psi = phi / max(1.0 - sow, 0.05)
        return {
            "cid": m["cluster_id"], "type": m["type"], "hour": m["hour"], "wk": wk, "l1_m": l1,
            "pre": pre_c, "prop": 1 if onset is not None else 0, "sh_n": sh_n, "sh_b": sh_b, "at_clr": int(at_clr),
            "rho0": rho0, "sow": sow, "phi": phi, "psi": psi, "s0_dv": s0_dv, "s0_occ": s0_occ,
        }

    evals, placebos = [], []
    for m, ch in m_chains:
        wk = 1 if m["dow"] >= 5 else 0
        r = eval_one(m, ch, m["t_start"], m["t_clear"], wk)
        if r is None: continue
        evals.append(r)
        c_incs = inc_by_corr.get((m["fwy"], m["dir"]), [])
        for dsh in (-7, 7, -14, 14):
            pts, ptc = m["t_start"] + dsh * 288, m["t_clear"] + dsh * 288
            if pts < 6 or ptc + 18 >= n_t: continue
            if any(abs(ipm - m["pm"]) <= 3.0 and not (itc < pts - 12 or its > ptc + 12) for its, itc, ipm in c_incs):
                continue
            pr = eval_one(m, ch, pts, ptc, wk)
            if pr is not None:
                placebos.append(pr)
                break

    clean = [r for r in evals if not r["pre"]]
    clean_pl = [r for r in placebos if not r["pre"]]

    def agg(sub: list[dict]) -> dict:
        cids = [r["cid"] for r in sub]
        ps = [r for r in sub if r["prop"] == 1]
        pcids = [r["cid"] for r in ps]
        yp = np.array([r["prop"] for r in sub])
        ysb = np.array([r["sh_b"] for r in sub])
        ysn = np.array([r["sh_n"] for r in sub])
        phi = np.array([r["phi"] for r in sub])
        psi = np.array([r["psi"] for r in sub])
        sow = np.array([r["sow"] for r in sub])
        wedges = {}
        for wn, mk in (("subcritical_psi_lt_1", psi < 1.0), ("shadow_wedge_psi_ge_1_and_phi_lt_1", (psi >= 1.0) & (phi < 1.0)), ("supercritical_phi_ge_1", phi >= 1.0)):
            ix = np.flatnonzero(mk)
            if len(ix):
                ws = [sub[i] for i in ix]
                wp = [r for r in ws if r["prop"] == 1]
                wedges[wn] = {
                    "n": len(ws),
                    "prop_rate": round(len(wp) / len(ws), 4),
                    "sh_n_rate": round(sum(r["sh_n"] for r in ws) / len(ws), 4),
                    "sh_b_rate": round(sum(r["sh_b"] for r in ws) / len(ws), 4),
                    "sh_b_given_prop": round(sum(r["sh_b"] for r in wp) / len(wp), 4) if wp else None,
                }
        return {
            "n": len(sub),
            "upstream_spillback_rate": cluster_boot_rate(cids, [r["prop"] for r in sub]),
            "shadow_narrow_all": cluster_boot_rate(cids, [r["sh_n"] for r in sub]),
            "shadow_broad_all": cluster_boot_rate(cids, [r["sh_b"] for r in sub]),
            "shadow_narrow_given_prop": cluster_boot_rate(pcids, [r["sh_n"] for r in ps]),
            "shadow_broad_given_prop": cluster_boot_rate(pcids, [r["sh_b"] for r in ps]),
            "auroc_prop": {"phi": round(compute_auroc(yp, phi) or 0.0, 4), "psi": round(compute_auroc(yp, psi) or 0.0, 4)},
            "auroc_shadow_broad": {"phi": round(compute_auroc(ysb, phi) or 0.0, 4), "psi": round(compute_auroc(ysb, psi) or 0.0, 4), "sow": round(compute_auroc(ysb, sow) or 0.0, 4)},
            "auroc_shadow_narrow": {"phi": round(compute_auroc(ysn, phi) or 0.0, 4), "psi": round(compute_auroc(ysn, psi) or 0.0, 4)},
            "wedges": wedges,
        }

    # OUT-OF-TIME Info-0..Info-3: fit strictly on 2023 DEV, evaluate strictly on May 2024 LOCKED_TEST!
    oot_info = {}
    dev_ev_path = dev_s1_dir / "traffident_2023_dev_mother_events.json"
    if dev_ev_path.exists():
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler

        dev_all = [r for r in json.loads(dev_ev_path.read_text(encoding="utf-8")) if not r["pre_congested"]]
        top_t = ["Hazard", "NoInj", "UnknInj", "1141", "Other"]
        def make_mats(lst: list[dict], is_dev: bool):
            X0 = np.array([[r["l1_m"] / 1000.0, math.sin(2 * math.pi * r["hour"] / 24.0), math.cos(2 * math.pi * r["hour"] / 24.0), r["is_wknd" if is_dev else "wk"]] for r in lst], dtype=np.float64)
            X1 = np.hstack([X0, np.array([[r["rho0"]] for r in lst])])
            X2 = np.hstack([X1, np.array([[r["s0_early_dv" if is_dev else "s0_dv"], r["s0_early_occ" if is_dev else "s0_occ"]] for r in lst])])
            X3 = np.hstack([X2, np.array([[1.0 if r["type"] == tp else 0.0 for tp in top_t] for r in lst])])
            y = np.array([r["propagated" if is_dev else "prop"] for r in lst], dtype=np.int64)
            return {"Info-0": X0, "Info-1": X1, "Info-2": X2, "Info-3": X3}, y
        Xtr_m, ytr = make_mats(dev_all, True)
        Xte_m, yte = make_mats(clean, False)
        for rung in ("Info-0", "Info-1", "Info-2", "Info-3"):
            sc = StandardScaler()
            clf = LogisticRegression(max_iter=300, C=1.0).fit(sc.fit_transform(Xtr_m[rung]), ytr)
            pr = clf.predict_proba(sc.transform(Xte_m[rung]))[:, 1]
            oot_info[rung] = {"locked_2024_auroc": round(compute_auroc(yte, pr) or 0.0, 4), "locked_2024_brier": round(float(np.mean((pr - yte) ** 2)), 4)}

    return {
        "raw_shape": raw_shape, "raw_dtype": raw_dtype, "channels_used": {"flw": flw_c, "occ": occ_c, "spd": spd_c},
        "raw_incidents_may2024": len(incs_raw), "independent_mothers": len(mothers), "clean_n": len(clean),
        "locked_2024_real": agg(clean),
        "locked_2024_placebo": agg(clean_pl),
        "out_of_time_info_ladder_dev2023_to_locked2024": oot_info,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


# =============================================================================
# 2. PARIS NOV 2026 LOCKED_TEST (21 DAYS, FROZEN FROM DEV S1A-2)
# =============================================================================
def run_paris_nov2026_locked(s0_root: Path) -> dict:
    t0 = time.monotonic()
    p_dir = s0_root / "paris_external"
    lt_files = sorted((p_dir / "locked_test_2026_11").glob("paris_*.csv.gz"))
    topo = json.loads((p_dir / "paris_directed_topology.json").read_text(encoding="utf-8"))
    upstream_1hop: dict[str, list[str]] = topo["upstream_1hop"]
    undir = defaultdict(set)
    for a, ups in upstream_1hop.items():
        for u in ups:
            undir[a].add(u); undir[u].add(a)

    series: dict[str, dict[int, tuple[int, float | None, float | None]]] = defaultdict(dict)
    rows = 0
    for gz_p in lt_files:
        with gzip.open(gz_p, "rt", encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                rows += 1
                iu = (r.get("iu_ac") or "").strip()
                ts = (r.get("t_1h") or "").strip()
                if not iu or not ts: continue
                if ts.endswith("Z"): ts = ts[:-1] + "+00:00"
                try:
                    h = int(round(datetime.fromisoformat(ts).timestamp() // 3600))
                except ValueError:
                    continue
                eb = (r.get("etat_barre") or "").strip()
                st = 1 if eb == "Ouvert" else (2 if eb == "Barré" else 0)
                qs, ks = (r.get("q") or "").strip(), (r.get("k") or "").strip()
                series[iu][h] = (st, float(qs) if qs else None, float(ks) if ks else None)

    def wk_hod(h: int) -> tuple[int, int]:
        dt = datetime.fromtimestamp(h * 3600, tz=timezone.utc).astimezone(PARIS_TZ)
        return (1 if dt.weekday() >= 5 else 0), dt.hour

    raw_eps, barre_h = [], defaultdict(set)
    for iu, hm in series.items():
        hs = sorted(hm)
        for h in hs:
            if hm[h][0] == 2: barre_h[iu].add(h)
        i, n = 0, len(hs)
        while i < n:
            h = hs[i]
            if hm[h][0] == 2 and hm.get(h - 1, (0, None, None))[0] == 1:
                ts, j = h, h
                while hm.get(j, (0, None, None))[0] == 2: j += 1
                tc, dur = j, j - ts
                if 1 <= dur <= 24 and hm.get(tc, (0, None, None))[0] == 1:
                    raw_eps.append({"arc": iu, "t_start": ts, "t_clear": tc, "dur_h": dur})
                while i < n and hs[i] < tc: i += 1
                continue
            i += 1

    # 2-hop cluster
    nb2 = {a: (undir[a] | {a} | {y for x in undir[a] for y in undir[x]}) for a in {e["arc"] for e in raw_eps}}
    par = list(range(len(raw_eps)))
    def find(x: int) -> int:
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    by_a = defaultdict(list)
    for i, e in enumerate(raw_eps): by_a[e["arc"]].append(i)
    for i, e in enumerate(raw_eps):
        for nb in nb2[e["arc"]]:
            for j in by_a.get(nb, []):
                if j > i and not (raw_eps[j]["t_clear"] < e["t_start"] - 1 or raw_eps[j]["t_start"] > e["t_clear"] + 1):
                    ri, rj = find(i), find(j)
                    if ri != rj: par[ri] = rj
    cls = defaultdict(list)
    for i, e in enumerate(raw_eps): cls[find(i)].append(e)

    rel = {e["arc"] for e in raw_eps} | {u for e in raw_eps for u in upstream_1hop.get(e["arc"], [])}
    bk = defaultdict(list)
    for a in rel:
        ex = {h + d for h in barre_h[a] for d in range(-3, 4)}
        for h, (st, _, kv) in series[a].items():
            if st == 1 and h not in ex and kv is not None and 0 <= kv <= 100:
                bk[(a, *wk_hod(h))].append(kv)
    def get_b(a: str, h: int):
        w, hod = wk_hod(h)
        vs = bk.get((a, w, hod), [])
        if len(vs) < 3: vs = bk.get((a, 0, hod), []) + bk.get((a, 1, hod), [])
        if len(vs) < 3: return None
        s = sorted(vs)
        return float(np.quantile(s, 0.50)), float(np.quantile(s, 0.90))

    def eval_c(u1: str, ts: int, tc: int):
        hm = series.get(u1, {})
        pre, bp = hm.get(ts - 1), get_b(u1, ts - 1)
        if pre is None or pre[0] != 1 or pre[2] is None or bp is None: return None
        if any(hm.get(h, (0, None, None))[0] == 2 for h in range(ts - 1, tc + 3)): return None
        act = [(h, hm[h][2], *get_b(u1, h)) for h in range(ts, tc) if h in hm and hm[h][0] == 1 and hm[h][2] is not None and get_b(u1, h) is not None]
        pst = [(h, hm[h][2], *get_b(u1, h)) for h in range(tc, tc + 2) if h in hm and hm[h][0] == 1 and hm[h][2] is not None and get_b(u1, h) is not None]
        if len(act) < max(1, int(math.ceil(0.5 * (tc - ts)))) or len(pst) < 2: return None
        ic = lambda kv, k50, k90: (kv > max(k90, 15.0)) and ((kv - k50) >= 5.0)
        pre_c = ic(pre[2], bp[0], bp[1])
        win = act + pst
        onset = next((h for h, kv, k50, k90 in win if ic(kv, k50, k90)), None)
        pkh = max(win, key=lambda x: x[1] - x[2])[0]
        pc = any(ic(kv, k50, k90) for _, kv, k50, k90 in pst)
        sh_b = 1 if (onset is not None and (onset >= tc or (pkh >= tc and pc))) else 0
        return {"pre": pre_c, "prop": 1 if onset is not None else 0, "sh_b": sh_b}

    evs, pls = [], []
    for ci, (_, ms) in enumerate(sorted(cls.items()), 1):
        cid = f"P26N_{ci:04d}"
        ms.sort(key=lambda e: (e["t_start"], -e["dur_h"], e["arc"]))
        ch = None
        for ep in ms:
            for u1 in upstream_1hop.get(ep["arc"], []):
                r = eval_c(u1, ep["t_start"], ep["t_clear"])
                if r is not None: ch = (ep, u1, r); break
            if ch: break
        if not ch: continue
        ep, u1, r = ch
        _, hod = wk_hod(ep["t_start"])
        evs.append({"cid": cid, "day": 7 <= hod <= 20, **r})
        hm0 = series[ep["arc"]]
        for dsh in (-7, 7, -4, 4, -3, 3):
            pts, ptc = ep["t_start"] + 24 * dsh, ep["t_clear"] + 24 * dsh
            if any(hm0.get(h, (0, None, None))[0] != 1 for h in range(pts - 2, ptc + 3)): continue
            pr = eval_c(u1, pts, ptc)
            if pr is not None:
                pls.append({"cid": cid, "day": 7 <= hod <= 20, **pr}); break

    cl_e = [e for e in evs if not e["pre"]]
    cl_p = [e for e in pls if not e["pre"]]
    return {
        "locked_days": len(lt_files), "locked_rows": rows, "mother_clusters": len(cls),
        "clean_real_all": cluster_boot_rate([e["cid"] for e in cl_e], [e["prop"] for e in cl_e]),
        "clean_placebo_all": cluster_boot_rate([e["cid"] for e in cl_p], [e["prop"] for e in cl_p]),
        "clean_real_daytime": cluster_boot_rate([e["cid"] for e in cl_e if e["day"]], [e["prop"] for e in cl_e if e["day"]]),
        "clean_placebo_daytime": cluster_boot_rate([e["cid"] for e in cl_p if e["day"]], [e["prop"] for e in cl_p if e["day"]]),
        "clean_real_shadow_broad_all": cluster_boot_rate([e["cid"] for e in cl_e], [e["sh_b"] for e in cl_e]),
        "clean_placebo_shadow_broad_all": cluster_boot_rate([e["cid"] for e in cl_p], [e["sh_b"] for e in cl_p]),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


# =============================================================================
# 3. UDOT 0.1 s ATSPM SALT LAKE CITY MAY 21-31 LOCKED_TEST (FROZEN FROM S2B)
# =============================================================================
def run_udot_may21_31_locked(s0_root: Path) -> dict:
    t0 = time.monotonic()
    locked_days = [f"2018-05-{d:02d}" for d in range(21, 32) if date(2018, 5, d).weekday() < 5]
    lset = set(locked_days)
    T0, T1 = 15 * 3600, 19 * 3600 + 1800
    p7181 = s0_root / "udot_atspm_8229485" / "5_7181.csv"

    ph_ev: dict[str, list[tuple[float, int]]] = defaultdict(list)
    dt_ev: dict[str, dict[str, list[tuple[float, int]]]] = defaultdict(lambda: defaultdict(list))
    with p7181.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.reader(f):
            if len(row) < 4: continue
            ts = row[1]
            day = ts[:10]
            if day not in lset: continue
            ec, ep = int(row[2]), row[3].strip()
            if (ec in (1, 7, 8, 10) and ep == "6") or (ec in (81, 82) and ep in ("4", "32", "33")):
                try:
                    h, m, s = ts.split(" ")[1].split(":")
                    sec = int(h) * 3600.0 + int(m) * 60.0 + float(s)
                except Exception:
                    continue
                if (T0 - 300) <= sec <= (T1 + 300):
                    if ec in (1, 7, 8, 10): ph_ev[day].append((sec, ec))
                    else: dt_ev[day][ep].append((sec, ec))

    def occ1(evs):
        n = T1 - T0
        occ = [0.0] * n
        evs.sort()
        on = None
        for ts, ec in evs:
            if ec == 82 and on is None: on = ts
            elif ec == 81 and on is not None:
                if 0 < ts - on <= 900:
                    a, b = max(float(T0), on), min(float(T1), ts)
                    if b > a:
                        for i in range(max(0, int(a) - T0), min(n, int(b) - T0 + 1)):
                            lo, hi = max(a, float(T0 + i)), min(b, float(T0 + i + 1))
                            if hi > lo: occ[i] += hi - lo
                on = None
        return [min(1.0, v) for v in occ]

    def bmean(a, bs): return [sum(a[i * bs : (i + 1) * bs]) / bs for i in range(len(a) // bs)]

    rm_p, rm_c, red_pct, r_p, r_c = [], [], [], [], []
    alias = defaultdict(list)
    sh_tot, sh_reach, sh_post = 0, 0, 0
    for day in locked_days:
        if len(ph_ev[day]) < 50 or len(dt_ev[day]["4"]) < 100 or len(dt_ev[day]["32"]) < 100: continue
        n = T1 - T0
        gmask = [0] * n
        ph_ev[day].sort()
        gs = None
        for ts, ec in ph_ev[day]:
            if ec == 1: gs = ts
            elif ec in (7, 8, 10) and gs is not None:
                if 2 <= ts - gs <= 300:
                    for s in range(max(T0, int(gs)), min(T1, int(math.ceil(ts)))): gmask[s - T0] = 1
                gs = None
        o32 = occ1(dt_ev[day]["32"])
        o33 = occ1(dt_ev[day]["33"]) if len(dt_ev[day]["33"]) >= 100 else o32
        osb = [0.5 * (a + b) for a, b in zip(o32, o33)]
        oadv = occ1(dt_ev[day]["4"])
        arr4 = [0.0] * n
        for ts, ec in dt_ev[day]["4"]:
            if ec == 82:
                ix = int(ts) - T0
                if 0 <= ix < n: arr4[ix] += 1.0

        # FROZEN Pulse-Resolved Newell-LTM vs Cycle-Averaged (lag=7s, sat=0.95 vps, qcap=32)
        gp = [0] * (n + 1)
        for i in range(n): gp[i + 1] = gp[i] + gmask[i]
        qp, qc = 0.0, 0.0
        pp, pc = [0.0] * n, [0.0] * n
        for t in range(n):
            inf = arr4[t - 7] if t >= 7 else 0.0
            qp = max(0.0, min(64.0, qp + inf - (0.95 if gmask[t] else 0.0)))
            lo = max(0, t - 119)
            qc = max(0.0, min(64.0, qc + inf - 0.95 * (gp[t + 1] - gp[lo]) / float(t - lo + 1)))
            pp[t], pc[t] = min(1.0, qp / 2.5), min(1.0, qc / 2.5)

        o10, p10, c10 = np.array(bmean(osb, 10)), np.array(bmean(pp, 10)), np.array(bmean(pc, 10))
        rp = float(np.sqrt(np.mean((o10 - p10) ** 2)))
        rc = float(np.sqrt(np.mean((o10 - c10) ** 2)))
        rm_p.append(rp); rm_c.append(rc); red_pct.append(100.0 * (rc - rp) / rc)
        r_p.append(float(np.corrcoef(o10, p10)[0, 1])); r_c.append(float(np.corrcoef(o10, c10)[0, 1]))

        # Sub-minute 390ft shadow
        sb30, ad30 = bmean(osb, 30), bmean(oadv, 30)
        in_e, st_b = False, 0
        for b in range(2, len(sb30) - 10):
            if not in_e and sb30[b] >= 0.80 and sb30[b - 1] < 0.75: in_e, st_b = True, b
            elif in_e and sb30[b] < 0.55:
                if 1 <= b - st_b <= 30 and ad30[st_b - 1] < 0.35:
                    sh_tot += 1
                    seg = ad30[st_b : b + 6]
                    on_b = next((st_b + i for i, v in enumerate(seg) if v >= 0.35), None)
                    if on_b is not None:
                        sh_reach += 1
                        if on_b >= b: sh_post += 1
                in_e = False

        # H2 Aliasing
        tpk = [1 if v >= 0.85 else 0 for v in o10]
        nt = sum(tpk)
        if nt > 0:
            for dt in (10, 30, 60, 300, 900, 3600):
                ag = bmean(osb, dt)
                rat = dt // 10
                alias[dt].append(sum(1 for i, f in enumerate(tpk) if f and (i // rat) < len(ag) and ag[i // rat] >= 0.85) / nt)

    return {
        "n_locked_weekdays": len(rm_p),
        "rmse_pulse_10s": boot_mean_ci(rm_p),
        "rmse_cycleavg_10s": boot_mean_ci(rm_c),
        "rmse_reduction_pct": boot_mean_ci(red_pct),
        "pearson_r_pulse_10s": boot_mean_ci(r_p),
        "pearson_r_cycleavg_10s": boot_mean_ci(r_c),
        "shadow_390ft": {"total_episodes": sh_tot, "reached_390ft": sh_reach, "post_clearance_onset": sh_post, "post_given_reached": round(sh_post / max(1, sh_reach), 4) if sh_reach else None},
        "h2_aliasing_peak_retention": {f"dt_{dt}s": boot_mean_ci(v) for dt, v in sorted(alias.items())},
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def main() -> int:
    t0 = time.monotonic()
    s0_root = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    dev_s1_dir = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s1/traffident_dev_r1")
    out_dir = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s5/locked_test_oneshot_r1")
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = {
        "stage": "v3_S5_PRE_REGISTERED_ONESHOT_LOCKED_TEST_UNLOCK_R1",
        "governance": {
            "oneshot_unlock": True,
            "max_auto_retry": 0,
            "all_thresholds_and_models_frozen_from_dev": True,
        },
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "tier1_california_traffident_may2024_locked": run_traffident_2024_locked(s0_root, dev_s1_dir),
        "tier1_paris_nov2026_locked": run_paris_nov2026_locked(s0_root),
        "tier2_udot_slc_may21_31_2018_locked": run_udot_may21_31_locked(s0_root),
        "total_elapsed_s": round(time.monotonic() - t0, 2),
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (out_dir / "s5_locked_test_oneshot_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
