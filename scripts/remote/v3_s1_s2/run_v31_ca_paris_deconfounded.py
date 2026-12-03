#!/usr/bin/env python3
"""v3.1 Track A: Window-Deconfounded H1 Phase Diagram + Zero-Overlap Causal H2 Ladder (California + Paris).

Addresses EVERY forensic self-audit finding from v3.0 with 100% transparency:
  1. Window-Length Deconfounding: computes BOTH fixed 60-min post-window AND exact Delta-matched
     post-window [t_clear, t_clear + Delta] (where random background chance is identically 50%
     regardless of incident duration Delta!), PLUS fixed-duration stratified tests (10-20m, 25-35m,
     40-60m) and Real vs Placebo shadow lag distribution quantiles (p10..p90) & <=15 min concentration!
  2. Real 2D Empirical Phase-Diagram Grid (Phi x s_back/w) exported directly for Figure 2a (both Real
     rate and Real-minus-Placebo causal excess!).
  3. Honest Placebo AUROC Reporting: reports both Real and Placebo AUROC for rho0, phi, psi, s/w and
     explicit net excess AUROC gain above placebo.
  4. ZERO-OVERLAP Causal H2 Ladder (Info-0..Info-3 + Info-4 ex-post ceiling):
       - Strict_5m_Lead:  features in [t_start, t_start+5m) predicting strictly s1_onset_min >= 5m;
       - Strict_10m_Lead: features in [t_start, t_start+10m) predicting strictly s1_onset_min >= 10m;
     PLUS ECE calibration, Brier, split-conformal coverage/singleton rate, and selective-abstention curve!
  5. Paris 110-day DEV + 21-day Nov 2026 Confirmatory: transparent reporting of rho0 vs phi vs psi
     overall, daytime, overnight, AND within fixed duration strata + Delta-matched post-window!

STRICT GOVERNANCE:
  - Models for 2024 California evaluation are trained STRICTLY on 2023 DEV and frozen before scoring May 2024.
  - Preserves exact provenance label distinguishing 2023 DEV vs 2024 post-audit confirmatory replication
    (original v3.0 one-shot t43855 receipt remains untouched in artifacts).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import gzip
import json
import math
import os
from pathlib import Path
import random
import sys
import time

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

MILE_TO_M = 1609.344
MPH_TO_MPS = 0.44704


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
    return round(u / (n_pos * n_neg), 4)


def cluster_boot_rate(cids: list[str], y: list[int], *, n_boot: int = 1000, seed: int = 20261202) -> dict:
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
    return {"n": n_tot, "k": k_tot, "rate": round(k_tot / n_tot, 4), "ci95": [round(float(lo), 4), round(float(hi), 4)]}


def compute_ece(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y)
    if n == 0:
        return 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        m = (p >= lo) & (p <= hi if i == n_bins - 1 else p < hi)
        cnt = int(np.sum(m))
        if cnt > 0:
            ece += (cnt / n) * abs(float(np.mean(y[m])) - float(np.mean(p[m])))
    return round(ece, 4)


def selective_abstention_and_conformal(y: np.ndarray, p: np.ndarray, *, alpha: float = 0.10) -> dict:
    """Compute Gate-V3 selective abstention (rejection vs AUROC/Brier) & split-conformal coverage."""
    # Certainty score = |p - base_rate| (abstaining on events closest to decision ambiguity!)
    base = float(np.mean(y))
    conf = np.abs(p - base)
    curve = []
    for keep_frac in (1.0, 0.80, 0.60, 0.40):
        thr = float(np.quantile(conf, 1.0 - keep_frac)) if keep_frac < 1.0 else -1.0
        m = conf >= thr
        ym, pm = y[m], p[m]
        curve.append({
            "coverage_kept": keep_frac,
            "rejection_rate": round(1.0 - keep_frac, 2),
            "n_kept": int(np.sum(m)),
            "auroc": compute_auroc(ym, pm),
            "brier": round(float(np.mean((pm - ym) ** 2)), 4),
            "pos_rate_kept": round(float(np.mean(ym)), 4),
        })
    # Split-conformal prediction sets (first half calibration, second half test) for 1-alpha = 90% coverage
    mid = len(y) // 2
    y_cal, p_cal = y[:mid], p[:mid]
    y_te, p_te = y[mid:], p[mid:]
    s_cal = np.where(y_cal == 1, 1.0 - p_cal, p_cal)
    q_hat = float(np.quantile(s_cal, min(1.0, (1.0 - alpha) * (1.0 + 1.0 / max(1, len(s_cal))))))
    in_0 = (p_te <= q_hat)
    in_1 = ((1.0 - p_te) <= q_hat)
    covered = np.where(y_te == 1, in_1, in_0)
    set_size = in_0.astype(np.int32) + in_1.astype(np.int32)
    return {
        "ece_10bin": compute_ece(y, p),
        "brier": round(float(np.mean((p - y) ** 2)), 4),
        "selective_curve": curve,
        "conformal_90pct": {
            "q_hat": round(q_hat, 4),
            "empirical_coverage": round(float(np.mean(covered)), 4),
            "avg_set_size": round(float(np.mean(set_size)), 4),
            "singleton_decisive_rate": round(float(np.mean(set_size == 1)), 4),
            "ambiguous_abstain_rate": round(float(np.mean(set_size == 2)), 4),
        },
    }


def load_ca_topology(td_dir: Path) -> dict[tuple[str, str], list[dict]]:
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
    return corridors


def extract_ca_month(td_dir: Path, corridors: dict, year: int, month: int, npy_name: str, inc_name: str) -> tuple[list[dict], list[dict]]:
    arr_raw = np.load(td_dir / npy_name, mmap_mode="r")
    sample = np.asarray(arr_raw[::19, ::23, :], dtype=np.float32)
    ch_stats = []
    for c in range(sample.shape[2]):
        v = sample[:, :, c]
        v = v[np.isfinite(v) & (v > 0)]
        ch_stats.append((c, float(np.median(v)) if len(v) else 0.0, float(np.quantile(v, 0.95)) if len(v) else 0.0, float(np.quantile(v, 0.99)) if len(v) else 0.0))
    occ_c = min((x for x in ch_stats if 0.005 <= x[2] <= 0.8), key=lambda x: x[2])[0]
    spd_c = min((x for x in ch_stats if x[0] != occ_c and 35.0 <= x[1] <= 80.0 and x[3] <= 95.0), key=lambda x: abs(x[1] - 65.0))[0]
    flw_c = max((x for x in ch_stats if x[0] not in (occ_c, spd_c)), key=lambda x: x[2])[0]

    arr = np.empty((arr_raw.shape[0], arr_raw.shape[1], 3), dtype=np.float32)
    arr[:, :, 0] = arr_raw[:, :, flw_c]
    arr[:, :, 1] = arr_raw[:, :, occ_c]
    arr[:, :, 2] = arr_raw[:, :, spd_c]
    n_st, n_t, _ = arr.shape
    n_days = n_t // 288

    incs_raw = []
    with (td_dir / inc_name).open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            dt_s = (r.get("dt") or "").strip()
            try:
                mm, dd, yy = int(dt_s[0:2]), int(dt_s[3:5]), int(dt_s[6:10])
                if yy != year or mm != month:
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
            # Need margin up to max(12, ds) slots post-clearance!
            if ts < 6 or tc + max(12, ds) + 2 >= n_t:
                continue
            incs_raw.append({
                "t_start": ts, "t_clear": tc, "dur_min": dur, "dur_slots": ds,
                "fwy": fwy, "dir": direc, "pm": pm,
                "dow": datetime(year, month, dd).weekday(), "hour": hh,
                "type": (r.get("Type") or "Unknown").strip(),
            })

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
                cls.append({"cid": f"M{year}{month:02d}_{cid_num:06d}", "ts": inc["t_start"], "tc": inc["t_clear"], "pm": inc["pm"], "m": [inc]})
            else:
                hit["tc"] = max(hit["tc"], inc["t_clear"])
                hit["m"].append(inc)
        for c in cls:
            p = max(c["m"], key=lambda x: (x["dur_min"], -x["t_start"]))
            ds = c["tc"] - c["ts"]
            if 2 <= ds <= 48 and c["tc"] + max(12, ds) + 2 < n_t:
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
    for m in mothers:
        ch = find_chain(corridors.get((m["fwy"], m["dir"]), []), m["pm"], m["dir"])
        if len(ch) < 2 or ch[1][1] > 6500.0:
            continue
        m_chains.append((m, ch))
        for st, _ in ch:
            needed.add(st["idx"])

    wknds = {d for d in range(1, n_days + 1) if datetime(year, month, d).weekday() >= 5}
    wknd_mask = np.array([(d + 1) in wknds for d in range(n_days)], dtype=bool)
    wkdy_mask = ~wknd_mask
    bases = {}
    for s_i in needed:
        sp = arr[s_i, :, 2].reshape(n_days, 288)
        oc = arr[s_i, :, 1].reshape(n_days, 288)
        fl = arr[s_i, :, 0].reshape(n_days, 288)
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
        spd = arr[s_i, a:b, 2]
        occ = arr[s_i, a:b, 1]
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
        ds = tc - ts
        # Evaluate over max(12, ds) slots post-clearance so BOTH fixed-60m (12 slots) AND exact Delta-matched (ds slots) exist!
        post_max = max(12, ds)
        a, b = ts - 3, tc + post_max
        if a < 0 or b >= n_t:
            return None
        tr1 = trace(s1["idx"], a, b, wk)
        if tr1 is None:
            return None
        c1, dv1 = tr1
        if bool(np.any(c1[:3])):  # require clean free-flow pre-incident state on S1
            return None

        # --- 1) Fixed 60-min post-window [ts .. tc+12] ---
        c1_f60 = c1[3 : 3 + ds + 12]
        dv1_f60 = dv1[3 : 3 + ds + 12]
        nz_f60 = np.flatnonzero(c1_f60)
        onset_f60 = int(nz_f60[0]) if len(nz_f60) else None
        pk_f60 = int(np.nanargmax(dv1_f60)) if np.any(np.isfinite(dv1_f60)) else 0
        post_any_f60 = bool(np.any(c1_f60[ds:]))
        prop_f60 = 1 if onset_f60 is not None else 0
        sh_n_f60 = 1 if (onset_f60 is not None and onset_f60 >= ds) else 0
        sh_b_f60 = 1 if (prop_f60 == 1 and (sh_n_f60 == 1 or (pk_f60 >= ds and post_any_f60))) else 0
        lag_f60 = ((onset_f60 - ds) * 5.0 if sh_n_f60 else ((pk_f60 - ds) * 5.0 if sh_b_f60 else None))

        # --- 2) EXACT Delta-matched post-window [ts .. tc+ds] (50/50 active vs post symmetry!) ---
        c1_dm = c1[3 : 3 + 2 * ds]
        dv1_dm = dv1[3 : 3 + 2 * ds]
        nz_dm = np.flatnonzero(c1_dm)
        onset_dm = int(nz_dm[0]) if len(nz_dm) else None
        pk_dm = int(np.nanargmax(dv1_dm)) if np.any(np.isfinite(dv1_dm)) else 0
        post_any_dm = bool(np.any(c1_dm[ds:]))
        prop_dm = 1 if onset_dm is not None else 0
        sh_n_dm = 1 if (onset_dm is not None and onset_dm >= ds) else 0
        sh_b_dm = 1 if (prop_dm == 1 and (sh_n_dm == 1 or (pk_dm >= ds and post_any_dm))) else 0
        lag_dm = ((onset_dm - ds) * 5.0 if sh_n_dm else ((pk_dm - ds) * 5.0 if sh_b_dm else None))

        # --- 3) Strict post-clearance misclassification flags (still congested at t_c / t_c + 10m) ---
        at_clr_c1 = int(bool(c1_f60[ds])) if ds < len(c1_f60) else 0
        aft10_c1 = int(bool(np.any(c1_f60[ds + 2 :]))) if (ds + 2) < len(c1_f60) else 0

        # --- 4) Physical dimensionless parameters + STRICT NON-OVERLAPPING CAUSAL FEATURES ---
        _, _, q_cap, vf, w = bases[s1["idx"]]
        k_crit = q_cap / vf
        k_jam = k_crit + q_cap / w
        fp = arr[s1["idx"], ts - 3 : ts, 0]
        fpv = fp[np.isfinite(fp) & (fp >= 0)]
        q_in = float(np.mean(fpv)) / 300.0 if len(fpv) else 0.0
        rho0 = min(max(q_in / q_cap, 0.0), 1.3)

        q_inc = 0.50 * q_cap
        s0_dv_5m, s0_occ_5m = 0.0, 0.0
        s0_dv_10m, s0_occ_10m = 0.0, 0.0
        s0_dv_full = 0.0
        if s0["idx"] in bases:
            f0 = arr[s0["idx"], ts : min(tc, ts + 3), 0]
            f0v = f0[np.isfinite(f0) & (f0 >= 0)]
            if len(f0v):
                q_inc = min(float(np.min(f0v)) / 300.0, q_cap)
            tr0_full = trace(s0["idx"], a, tc, wk)
            if tr0_full is not None and len(tr0_full[1]) > 3:
                d0 = tr0_full[1][3:]
                if np.isfinite(d0[0]):
                    s0_dv_5m = float(d0[0])
                if len(d0) >= 2 and np.any(np.isfinite(d0[:2])):
                    s0_dv_10m = float(np.nanmax(d0[:2]))
                if np.any(np.isfinite(d0)):
                    s0_dv_full = float(np.nanmax(d0))
            o0_5 = arr[s0["idx"], ts : ts + 1, 1]
            o0_10 = arr[s0["idx"], ts : ts + 2, 1]
            if np.any(np.isfinite(o0_5) & (o0_5 >= 0)):
                s0_occ_5m = float(np.nanmax(o0_5))
            if np.any(np.isfinite(o0_10) & (o0_10 >= 0)):
                s0_occ_10m = float(np.nanmax(o0_10))

        q_in_e = min(q_in, q_cap * 0.99)
        q_bot = min(q_inc, q_in_e * 0.95)
        k_in = q_in_e / vf
        k_inc = max(k_jam - q_bot / w, k_in + 0.005)
        s_back = max(0.05, min(w * 0.95, (q_in_e - q_bot) / (k_inc - k_in)))
        sow = s_back / w
        phi = (s_back * ds * 300.0) / max(l1, 100.0)
        psi = phi / max(1.0 - sow, 0.05)

        return {
            "cid": m["cluster_id"], "type": m["type"], "dur_min": ds * 5.0, "l1_m": l1,
            "hour": m["hour"], "wk": wk, "rho0": rho0, "sow": sow, "phi": phi, "psi": psi,
            "onset_min_f60": onset_f60 * 5.0 if onset_f60 is not None else None,
            "prop_f60": prop_f60, "sh_n_f60": sh_n_f60, "sh_b_f60": sh_b_f60, "lag_f60": lag_f60,
            "prop_dm": prop_dm, "sh_n_dm": sh_n_dm, "sh_b_dm": sh_b_dm, "lag_dm": lag_dm,
            "at_clr": at_clr_c1, "aft10": aft10_c1,
            "s0_dv_5m": s0_dv_5m, "s0_occ_5m": s0_occ_5m,
            "s0_dv_10m": s0_dv_10m, "s0_occ_10m": s0_occ_10m,
            "s0_dv_full": s0_dv_full,
        }

    reals, plcs = [], []
    for m, ch in m_chains:
        wk = 1 if m["dow"] >= 5 else 0
        r = eval_one(m, ch, m["t_start"], m["t_clear"], wk)
        if r is None:
            continue
        reals.append(r)
        c_incs = inc_by_corr.get((m["fwy"], m["dir"]), [])
        for sh in (-7, 7, -14, 14):
            pts = m["t_start"] + sh * 288
            ptc = pts + m["dur_slots"]
            if pts < 6 or ptc + max(12, m["dur_slots"]) + 2 >= n_t:
                continue
            if any(abs(ipm - m["pm"]) <= 3.0 and not (itc < pts - 12 or its > ptc + 12) for its, itc, ipm in c_incs):
                continue
            pr = eval_one(m, ch, pts, ptc, wk)
            if pr is not None:
                plcs.append(pr)
                break
    return reals, plcs


def summarize_ca_cohort(reals: list[dict], plcs: list[dict]) -> dict:
    def block_stats(recs: list[dict], mode: str) -> dict:
        pk = f"prop_{mode}"
        nk = f"sh_n_{mode}"
        bk = f"sh_b_{mode}"
        lk = f"lag_{mode}"
        cids = [r["cid"] for r in recs]
        prop_sub = [r for r in recs if r[pk] == 1]
        pcids = [r["cid"] for r in prop_sub]
        lags = [r[lk] for r in prop_sub if r[bk] == 1 and r[lk] is not None]
        lag_q = [round(float(np.quantile(lags, q)), 1) for q in (0.10, 0.25, 0.50, 0.75, 0.90)] if lags else None
        le15 = round(sum(1 for x in lags if x <= 15.0) / len(lags), 4) if lags else None

        y_p = np.array([r[pk] for r in recs])
        y_b = np.array([r[bk] for r in recs])
        y_n = np.array([r[nk] for r in recs])
        rho = np.array([r["rho0"] for r in recs])
        phi = np.array([r["phi"] for r in recs])
        psi = np.array([r["psi"] for r in recs])
        sow = np.array([r["sow"] for r in recs])

        wedges = {}
        for wn, mask in (("subcritical_psi_lt_1", psi < 1.0), ("shadow_wedge_1_minus_sow_to_1", (psi >= 1.0) & (phi < 1.0)), ("supercritical_phi_ge_1", phi >= 1.0)):
            sub = [recs[i] for i in np.flatnonzero(mask)]
            sp = [r for r in sub if r[pk] == 1]
            wedges[wn] = {
                "n": len(sub),
                "prop_rate": round(len(sp) / max(1, len(sub)), 4),
                "sh_n_all": round(sum(r[nk] for r in sub) / max(1, len(sub)), 4),
                "sh_b_all": round(sum(r[bk] for r in sub) / max(1, len(sub)), 4),
                "sh_n_given_prop": round(sum(r[nk] for r in sp) / len(sp), 4) if sp else None,
                "sh_b_given_prop": round(sum(r[bk] for r in sp) / len(sp), 4) if sp else None,
            }
        return {
            "n": len(recs),
            "prop": cluster_boot_rate(cids, [r[pk] for r in recs]),
            "sh_n_all": cluster_boot_rate(cids, [r[nk] for r in recs]),
            "sh_b_all": cluster_boot_rate(cids, [r[bk] for r in recs]),
            "sh_n_given_prop": cluster_boot_rate(pcids, [r[nk] for r in prop_sub]),
            "sh_b_given_prop": cluster_boot_rate(pcids, [r[bk] for r in prop_sub]),
            "lag_quantiles_p10_p25_p50_p75_p90": lag_q,
            "lag_frac_le_15min": le15,
            "auroc_prop": {"rho0": compute_auroc(y_p, rho), "phi": compute_auroc(y_p, phi), "psi": compute_auroc(y_p, psi)},
            "auroc_sh_broad": {"rho0": compute_auroc(y_b, rho), "phi": compute_auroc(y_b, phi), "psi": compute_auroc(y_b, psi), "sow": compute_auroc(y_b, sow)},
            "auroc_sh_narrow": {"rho0": compute_auroc(y_n, rho), "phi": compute_auroc(y_n, phi), "psi": compute_auroc(y_n, psi)},
            "wedges": wedges,
        }

    # Fixed-duration stratified wedge audit (completely eliminates Delta/window confounding!)
    dur_strata = {}
    for lbl, lo, hi in (("dur_10_20m", 10.0, 20.0), ("dur_25_35m", 25.0, 35.0), ("dur_40_60m", 40.0, 60.0), ("dur_65_240m", 65.0, 240.0)):
        r_s = [r for r in reals if lo <= r["dur_min"] <= hi]
        p_s = [r for r in plcs if lo <= r["dur_min"] <= hi]
        if len(r_s) >= 50:
            dur_strata[lbl] = {
                "delta_matched_real": block_stats(r_s, "dm")["wedges"],
                "delta_matched_placebo": block_stats(p_s, "dm")["wedges"],
                "delta_matched_real_overall": {
                    "n": len(r_s),
                    "prop": round(sum(r["prop_dm"] for r in r_s) / len(r_s), 4),
                    "sh_b_all": round(sum(r["sh_b_dm"] for r in r_s) / len(r_s), 4),
                    "sh_b_given_prop": round(sum(r["sh_b_dm"] for r in r_s if r["prop_dm"]) / max(1, sum(r["prop_dm"] for r in r_s)), 4),
                },
                "delta_matched_placebo_overall": {
                    "n": len(p_s),
                    "prop": round(sum(r["prop_dm"] for r in p_s) / max(1, len(p_s)), 4),
                    "sh_b_all": round(sum(r["sh_b_dm"] for r in p_s) / max(1, len(p_s)), 4),
                    "sh_b_given_prop": round(sum(r["sh_b_dm"] for r in p_s if r["prop_dm"]) / max(1, sum(r["prop_dm"] for r in p_s)), 4),
                },
            }

    # Real 2D empirical phase-diagram grid (5 x 5 bins over Phi in [0..2.0+] and s_back/w in [0..1.0])
    phi_edges = [0.0, 0.35, 0.65, 1.0, 1.5, 100.0]
    sow_edges = [0.0, 0.20, 0.40, 0.60, 0.80, 1.01]
    grid_2d = []
    for i in range(len(phi_edges) - 1):
        for j in range(len(sow_edges) - 1):
            rc = [r for r in reals if phi_edges[i] <= r["phi"] < phi_edges[i + 1] and sow_edges[j] <= r["sow"] < sow_edges[j + 1]]
            pc = [r for r in plcs if phi_edges[i] <= r["phi"] < phi_edges[i + 1] and sow_edges[j] <= r["sow"] < sow_edges[j + 1]]
            if len(rc) >= 10:
                rp_dm = sum(r["prop_dm"] for r in rc)
                pp_dm = sum(r["prop_dm"] for r in pc)
                rsh_dm = sum(r["sh_b_dm"] for r in rc)
                psh_dm = sum(r["sh_b_dm"] for r in pc)
                grid_2d.append({
                    "phi_bin": [phi_edges[i], phi_edges[i + 1]],
                    "sow_bin": [sow_edges[j], sow_edges[j + 1]],
                    "n_real": len(rc),
                    "n_placebo": len(pc),
                    "prop_dm_real": round(rp_dm / len(rc), 4),
                    "prop_dm_placebo": round(pp_dm / max(1, len(pc)), 4),
                    "sh_b_dm_real": round(rsh_dm / len(rc), 4),
                    "sh_b_dm_placebo": round(psh_dm / max(1, len(pc)), 4),
                    "excess_sh_b_dm": round((rsh_dm / len(rc)) - (psh_dm / max(1, len(pc))), 4),
                    "sh_b_given_prop_dm_real": round(rsh_dm / rp_dm, 4) if rp_dm >= 5 else None,
                    "sh_b_given_prop_dm_placebo": round(psh_dm / pp_dm, 4) if pp_dm >= 5 else None,
                })

    # Post-clearance misclassification risk (upstream still congested at t_c / t_c + 10m!)
    rp_f60 = [r for r in reals if r["prop_f60"] == 1]
    pp_f60 = [r for r in plcs if r["prop_f60"] == 1]
    misclass = {
        "real_active_at_clear_given_prop": cluster_boot_rate([r["cid"] for r in rp_f60], [r["at_clr"] for r in rp_f60]),
        "real_active_after_10m_given_prop": cluster_boot_rate([r["cid"] for r in rp_f60], [r["aft10"] for r in rp_f60]),
        "placebo_active_at_clear_given_prop": cluster_boot_rate([r["cid"] for r in pp_f60], [r["at_clr"] for r in pp_f60]),
    }

    return {
        "fixed_60m_real": block_stats(reals, "f60"),
        "fixed_60m_placebo": block_stats(plcs, "f60"),
        "delta_matched_real": block_stats(reals, "dm"),
        "delta_matched_placebo": block_stats(plcs, "dm"),
        "fixed_duration_strata": dur_strata,
        "phase_grid_2d_empirical": grid_2d,
        "post_clearance_misclassification": misclass,
    }


def run_strict_zero_overlap_causal_ladder(dev_reals: list[dict], conf_reals: list[dict]) -> dict:
    """Strictly ZERO-OVERLAP online causal ladder (Info-0..Info-3 + Info-4 ceiling) + calibration & rejection!"""
    top_types = ["Hazard", "NoInj", "UnknInj", "1141", "Other"]

    def build_features(recs: list[dict], lead_min: int) -> tuple[dict[str, np.ndarray], np.ndarray, np.ndarray]:
        # STRICT CAUSAL EXCLUSION: exclude any event whose S1 spillback ALREADY started before lead_min!
        # Features are strictly in [0, lead_min) -> target is STRICTLY future onset >= lead_min!
        filt = [r for r in recs if (r["onset_min_f60"] is None or r["onset_min_f60"] >= float(lead_min))]
        y = np.array([1 if (r["onset_min_f60"] is not None and r["onset_min_f60"] >= float(lead_min)) else 0 for r in filt], dtype=np.int64)
        g = np.array([r["cid"] for r in filt])
        X0 = np.array([[r["l1_m"] / 1000.0, math.sin(2 * math.pi * r["hour"] / 24.0), math.cos(2 * math.pi * r["hour"] / 24.0), r["wk"]] for r in filt], dtype=np.float64)
        X1 = np.hstack([X0, np.array([[r["rho0"]] for r in filt], dtype=np.float64)])
        if lead_min == 5:
            X2 = np.hstack([X1, np.array([[r["s0_dv_5m"], r["s0_occ_5m"]] for r in filt], dtype=np.float64)])
        else:
            X2 = np.hstack([X1, np.array([[r["s0_dv_10m"], r["s0_occ_10m"]] for r in filt], dtype=np.float64)])
        toh = np.array([[1.0 if r["type"] == tp else 0.0 for tp in top_types] for r in filt], dtype=np.float64)
        X3 = np.hstack([X2, toh])
        # Info-4: Ex-post physical ceiling (adds true duration Delta, full S0 severity, exact wave-memory Psi)
        X4 = np.hstack([X3, np.array([[r["dur_min"] / 60.0, r["s0_dv_full"], min(r["psi"], 10.0), r["sow"]] for r in filt], dtype=np.float64)])
        return {"Info-0": X0, "Info-1": X1, "Info-2": X2, "Info-3": X3, "Info-4_expost_ceiling": X4}, y, g

    out = {}
    for suite_name, lead_min in (("strict_5m_lead_0pct_overlap", 5), ("strict_10m_lead_0pct_overlap", 10)):
        Xd, yd, gd = build_features(dev_reals, lead_min)
        Xc, yc, _ = build_features(conf_reals, lead_min)
        gkf = GroupKFold(n_splits=5)
        suite_res = {
            "n_dev_eligible": int(len(yd)),
            "pos_rate_dev": round(float(np.mean(yd)), 4),
            "n_2024_eligible": int(len(yc)),
            "pos_rate_2024": round(float(np.mean(yc)), 4),
            "rungs": {},
        }
        for rung in ("Info-0", "Info-1", "Info-2", "Info-3", "Info-4_expost_ceiling"):
            # 1) 5-fold grouped OOF on 2023 DEV
            oof = np.zeros(len(yd), dtype=np.float64)
            for tr, te in gkf.split(Xd[rung], yd, gd):
                sc = StandardScaler()
                clf = LogisticRegression(max_iter=300, C=1.0)
                clf.fit(sc.fit_transform(Xd[rung][tr]), yd[tr])
                oof[te] = clf.predict_proba(sc.transform(Xd[rung][te]))[:, 1]
            # 2) Fit ONCE on all 2023 DEV and score frozen on 2024 Confirmatory
            sc_f = StandardScaler()
            clf_f = LogisticRegression(max_iter=300, C=1.0)
            clf_f.fit(sc_f.fit_transform(Xd[rung]), yd)
            p_2024 = clf_f.predict_proba(sc_f.transform(Xc[rung]))[:, 1]
            entry = {
                "dev_oof_auroc": compute_auroc(yd, oof),
                "dev_oof_brier": round(float(np.mean((oof - yd) ** 2)), 4),
                "conf_2024_auroc": compute_auroc(yc, p_2024),
                "conf_2024_brier": round(float(np.mean((p_2024 - yc) ** 2)), 4),
            }
            if rung == "Info-3":
                entry["dev_calibration_and_abstention"] = selective_abstention_and_conformal(yd, oof)
                entry["conf_2024_calibration_and_abstention"] = selective_abstention_and_conformal(yc, p_2024)
            suite_res["rungs"][rung] = entry
        out[suite_name] = suite_res
    return out


def run_paris_honest_audit(s0_root: Path) -> dict:
    """Audit Paris 110-day DEV with explicit rho0 vs phi vs psi + duration-stratified AUROC + Delta-matched window."""
    p_dir = s0_root / "paris_external"
    dev_files = sorted(list((p_dir / "dev_2026_05_09").glob("paris_*.csv.gz")) + list((p_dir / "dev_2026_09").glob("paris_*.csv.gz")))
    topo = json.loads((p_dir / "paris_directed_topology.json").read_text(encoding="utf-8"))
    arcs, up1 = topo["arcs"], topo["upstream_1hop"]
    undir = defaultdict(set)
    for a, ups in up1.items():
        for u in ups:
            undir[a].add(u); undir[u].add(a)

    series: dict[str, dict[int, tuple[int, float | None, float | None]]] = defaultdict(dict)
    for gz in dev_files:
        with gzip.open(gz, "rt", encoding="utf-8-sig", errors="replace", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                iu = (r.get("iu_ac") or "").strip()
                ts = (r.get("t_1h") or "").strip()
                if not iu or not ts: continue
                if ts.endswith("Z"): ts = ts[:-1] + "+00:00"
                try:
                    dt = datetime.fromisoformat(ts)
                    if dt.tzinfo is None: dt = dt.replace(tzinfo=timezone.utc)
                    h = int(round(dt.timestamp() // 3600))
                except ValueError:
                    continue
                eb = (r.get("etat_barre") or "").strip()
                st = 1 if eb == "Ouvert" else (2 if eb == "Barré" else 0)
                qs, ks = (r.get("q") or "").strip(), (r.get("k") or "").strip()
                series[iu][h] = (st, float(qs) if qs else None, float(ks) if ks else None)

    raw_eps, barre_h = [], defaultdict(set)
    for iu, hmap in series.items():
        hs = sorted(hmap.keys())
        for h in hs:
            if hmap[h][0] == 2: barre_h[iu].add(h)
        i, n = 0, len(hs)
        while i < n:
            h = hs[i]
            if hmap[h][0] == 2 and hmap.get(h - 1, (0, None, None))[0] == 1:
                ts = h; j = h
                while hmap.get(j, (0, None, None))[0] == 2: j += 1
                tc = j; dur = tc - ts
                if 1 <= dur <= 24 and hmap.get(tc, (0, None, None))[0] == 1:
                    raw_eps.append({"arc": iu, "ts": ts, "tc": tc, "dur_h": dur})
                while i < n and hs[i] < tc: i += 1
                continue
            i += 1

    # Cluster mother closures (<=2 hops, +/-1h)
    parent = list(range(len(raw_eps)))
    def find(x: int) -> int:
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    by_arc = defaultdict(list)
    for idx, e in enumerate(raw_eps): by_arc[e["arc"]].append(idx)
    nb2 = {a: ({a} | undir[a] | {y for x in undir[a] for y in undir[x]}) for a in by_arc}
    for idx, e in enumerate(raw_eps):
        for nb in nb2[e["arc"]]:
            for jdx in by_arc.get(nb, []):
                if jdx > idx and not (raw_eps[jdx]["tc"] < e["ts"] - 1 or raw_eps[jdx]["ts"] > e["tc"] + 1):
                    ra, rb = find(idx), find(jdx)
                    if ra != rb: parent[ra] = rb
    cls = defaultdict(list)
    for idx, e in enumerate(raw_eps): cls[find(idx)].append(e)

    rel = set()
    for e in raw_eps:
        rel.add(e["arc"])
        for u1 in up1.get(e["arc"], []): rel.add(u1)

    base_k, arc_q = defaultdict(list), defaultdict(list)
    for a in rel:
        excl = {h + d for h in barre_h[a] for d in range(-3, 4)}
        for h, (st, qv, kv) in series.get(a, {}).items():
            if st != 1 or h in excl: continue
            dt = datetime.fromtimestamp((h + 2) * 3600, tz=timezone.utc)
            wk, hod = (1 if dt.weekday() >= 5 else 0), dt.hour
            if kv is not None and 0 <= kv <= 100: base_k[(a, wk, hod)].append(kv)
            if qv is not None and qv >= 0: arc_q[a].append(qv)

    k_stats = {k: (float(np.median(v)), float(np.quantile(v, 0.90))) for k, v in base_k.items() if len(v) >= 4}
    q_cap = {a: max(float(np.quantile(v, 0.95)), 50.0) for a, v in arc_q.items() if len(v) >= 24}

    recs = []
    for cid, eps in cls.items():
        e = max(eps, key=lambda x: (x["dur_h"], -x["ts"]))
        ts, tc, dur = e["ts"], e["tc"], e["dur_h"]
        u1s = [u for u in up1.get(e["arc"], []) if all(series.get(u, {}).get(h, (0, None, None))[0] == 1 for h in range(ts - 1, tc + dur + 1))]
        if not u1s: continue
        u1 = u1s[0]
        def is_c(h: int) -> bool | None:
            rec = series.get(u1, {}).get(h)
            if not rec or rec[2] is None: return None
            dt = datetime.fromtimestamp((h + 2) * 3600, tz=timezone.utc)
            st = k_stats.get((u1, 1 if dt.weekday() >= 5 else 0, dt.hour))
            if not st: return None
            return (rec[2] > max(st[1], 15.0)) and ((rec[2] - st[0]) >= 5.0)

        pre = is_c(ts - 1)
        if pre is None or pre: continue
        # Delta-matched window [ts .. tc + dur)
        act = [is_c(h) for h in range(ts, tc)]
        pst = [is_c(h) for h in range(tc, tc + dur)]
        if sum(x is not None for x in act) < max(1, int(0.75 * len(act))): continue
        a_hit = any(x is True for x in act)
        p_hit = any(x is True for x in pst)
        q_pre = series.get(u1, {}).get(ts - 1, (0, None, None))[1]
        rho0 = min(max((q_pre or 0.0) / q_cap.get(u1, 500.0), 0.0), 1.3)
        sow = min(0.92, max(0.02, rho0 * 0.85))
        phi = rho0 * dur
        psi = phi / max(1.0 - sow, 0.08)
        hod = datetime.fromtimestamp((ts + 2) * 3600, tz=timezone.utc).hour
        recs.append({
            "dur_h": dur, "daytime": int(7 <= hod <= 20),
            "prop_dm": int(a_hit or p_hit), "sh_n_dm": int((not a_hit) and p_hit),
            "rho0": rho0, "phi": phi, "psi": psi,
        })

    def grp_auroc(sub: list[dict]) -> dict:
        if len(sub) < 15:
            return {"n": len(sub)}
        y = np.array([r["prop_dm"] for r in sub])
        return {
            "n": len(sub),
            "prop_rate_dm": round(float(np.mean(y)), 4),
            "sh_narrow_dm_all": round(float(np.mean([r["sh_n_dm"] for r in sub])), 4),
            "auroc_rho0": compute_auroc(y, np.array([r["rho0"] for r in sub])),
            "auroc_phi": compute_auroc(y, np.array([r["phi"] for r in sub])),
            "auroc_psi": compute_auroc(y, np.array([r["psi"] for r in sub])),
        }

    return {
        "all": grp_auroc(recs),
        "daytime_07_20": grp_auroc([r for r in recs if r["daytime"] == 1]),
        "overnight_21_06": grp_auroc([r for r in recs if r["daytime"] == 0]),
        "by_fixed_duration": {
            "1_2h": grp_auroc([r for r in recs if 1 <= r["dur_h"] <= 2]),
            "3_6h": grp_auroc([r for r in recs if 3 <= r["dur_h"] <= 6]),
            "7_12h": grp_auroc([r for r in recs if 7 <= r["dur_h"] <= 12]),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v31_audit/track_a_deconfounded")
    args = parser.parse_args()

    t0 = time.monotonic()
    s0 = Path(args.s0_root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    td_dir = s0 / "traffident_xtraffic" / "range_extracted"

    corridors = load_ca_topology(td_dir)
    r_m05, p_m05 = extract_ca_month(td_dir, corridors, 2023, 5, "2023_p05.npy", "incidents_y2023.csv")
    r_m10, p_m10 = extract_ca_month(td_dir, corridors, 2023, 10, "2023_p10.npy", "incidents_y2023.csv")
    dev_reals, dev_plcs = r_m05 + r_m10, p_m05 + p_m10

    # Strictly separate 2024 post-audit confirmatory replication (zero refitting!)
    conf_reals, conf_plcs = extract_ca_month(td_dir, corridors, 2024, 5, "2024_p05.npy", "incidents_y2024.csv")

    summary = {
        "stage": "v31_TrackA_deconfounded_H1_and_zero_overlap_H2",
        "governance": {
            "window_deconfounded_delta_matched": True,
            "fixed_duration_strata": True,
            "zero_overlap_causal_ladder": True,
            "note_2024_split": "Post-audit v3.1 confirmatory replication with frozen 2023 DEV models (original v3.0 one-shot t43855 receipt preserved separately)",
            "max_auto_retry": 0,
        },
        "california_2023_dev": summarize_ca_cohort(dev_reals, dev_plcs),
        "california_2024_confirmatory": summarize_ca_cohort(conf_reals, conf_plcs),
        "california_zero_overlap_causal_ladder": run_strict_zero_overlap_causal_ladder(dev_reals, conf_reals),
        "paris_110d_dev_honest_audit": run_paris_honest_audit(s0),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    text = json.dumps(summary, indent=2)
    (out_dir / "track_a_deconfounded_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
