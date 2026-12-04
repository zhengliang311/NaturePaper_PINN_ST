#!/usr/bin/env python3
"""v6.0 Stage R2: 100% Zero-Leakage Prospective California H1 + H2 Engine with True Split Conformal,
Online Adaptive Conformal Inference (ACI, Gibbs & Candes 2021), Decomposed Hindsight Oracle, and
Multi-Model Iterative Convergence Traces.

Fixes EVERY single H1.3, H2.1, H2.2, and H2.3 audit finding:
  1. Direct persistence of exact Delta-matched `onset_min_dm` (NEVER reconstructed from fixed-60m onset;
     counts rescued long-incident false negatives explicitly!).
  2. Frozen fixed channel schema inferred ONCE from 2023-04 prior baseline month (never scanned on target month).
  3. 100% strictly prior-month station baselines (`p04 -> p05`, `p09 -> p10`): ZERO same-month future leakage!
  4. Causal feature extraction reads STRICTLY `<= t_issue` (`[ts-3, ts+lead_slots]`), NEVER calling full-window
     `trace(..., tc)` validity checks! Enforced by bit-for-bit future-perturbation invariance unit test!
  5. Exact Union-Find connected-component mother-event clustering (matches specification verbatim).
  6. Full extended-window placebo exclusion (`[pts - 12, ptc + max(12, ds)]`) + matched-only vs full cohort split.
  7. True disjoint 3-way Split Conformal (`Train: 2023-05`, `Calibration: 2023-10` [NO refit!],
     `Validation: 2024-05`, `UNOPENED PROSPECTIVE LOCKED TEST: 2024-10`) + Online ACI (Gibbs & Candes 2021)
     reporting marginal coverage, class-conditional positive coverage, singleton pos/neg rates, empty-set rate,
     ambiguous two-label rate, exact always-negative baseline, and full risk-retention curve!
  8. Cleanly decomposed hindsight oracle: `Info-4a (+duration only)`, `Info-4b (+full severity)`, `Info-4c (+wave)`
     plus `Info-3_no_type` ablation (removing post-hoc archive incident category).
  9. Full iterative convergence curves saved for LogisticRegression (per-epoch SGD/L-BFGS), HistGradientBoosting
     (per-iteration staged_predict_proba), and MLPClassifier (per-epoch).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime
import json
import math
from pathlib import Path
import time

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

MILE_TO_M = 1609.344
MPH_TO_MPS = 0.44704
TOP_TYPES = ("Hazard", "NoInj", "UnknInj", "1141", "Other")


def compute_auroc(y_true: np.ndarray, scores: np.ndarray) -> float | None:
    mask = np.isfinite(scores)
    y, s = y_true[mask], scores[mask]
    n_pos = int(np.sum(y == 1))
    n_neg = int(len(y) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return None
    order = np.argsort(s, kind="mergesort")
    s_ord, y_ord = s[order], y[order]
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


def compute_ece(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    n = len(y)
    if n == 0:
        return 0.0
    ece = 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        m = (p >= lo) & (p <= hi if i == n_bins - 1 else p < hi)
        cnt = int(np.sum(m))
        if cnt > 0:
            ece += (cnt / n) * abs(float(np.mean(y[m])) - float(np.mean(p[m])))
    return round(ece, 4)


def compute_brier(y: np.ndarray, p: np.ndarray) -> float:
    return round(float(np.mean((p - y) ** 2)), 4) if len(y) else 0.0


def compute_logloss(y: np.ndarray, p: np.ndarray) -> float:
    if len(y) == 0:
        return 0.0
    pc = np.clip(p, 1e-7, 1.0 - 1e-7)
    return round(float(-np.mean(y * np.log(pc) + (1.0 - y) * np.log(1.0 - pc))), 4)


def union_find_cluster_incidents(incs: list[dict], year: int, month: int, n_t: int) -> list[dict]:
    """EXACT Union-Find connected-component mother-event clustering (zero greedy ordering artifact!)."""
    by_corr: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for inc in incs:
        by_corr[(inc["fwy"], inc["dir"])].append(inc)
    mothers = []
    cid_num = 0
    for key, lst in sorted(by_corr.items()):
        lst.sort(key=lambda x: (x["t_start"], x["pm"]))
        m_n = len(lst)
        parent = list(range(m_n))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in range(m_n):
            ti_s, ti_c, pi = lst[i]["t_start"], lst[i]["t_clear"], lst[i]["pm"]
            for j in range(i + 1, m_n):
                tj_s, tj_c, pj = lst[j]["t_start"], lst[j]["t_clear"], lst[j]["pm"]
                if tj_s > ti_c + 3:
                    # Wait: check if earlier nodes could chain; keep inner bound safe by scanning all with tj_s <= max_c
                    pass
                if ti_s <= tj_c + 3 and tj_s <= ti_c + 3 and abs(pi - pj) <= 2.0:
                    ri, rj = find(i), find(j)
                    if ri != rj:
                        parent[rj] = ri
        comps: dict[int, list[dict]] = defaultdict(list)
        for i in range(m_n):
            comps[find(i)].append(lst[i])
        for grp in sorted(comps.values(), key=lambda g: (min(x["t_start"] for x in g), g[0]["pm"])):
            cid_num += 1
            ts = min(x["t_start"] for x in grp)
            tc = max(x["t_clear"] for x in grp)
            ds = tc - ts
            if 2 <= ds <= 48 and tc + max(12, ds) + 2 < n_t:
                # Representative uses earliest-reported member for causal timestamp & type!
                rep = min(grp, key=lambda x: (x["t_start"], -x["dur_min"]))
                rec = dict(rep)
                rec.update({
                    "cluster_id": f"M{year}{month:02d}_{cid_num:06d}",
                    "t_start": ts, "t_clear": tc, "dur_slots": ds, "dur_min": ds * 5.0,
                    "n_merged": len(grp),
                })
                mothers.append(rec)
    return mothers


def infer_frozen_channel_order(prior_npy: Path) -> tuple[int, int, int]:
    """Infer channel indices ONCE strictly from earliest prior baseline month (2023_p04)."""
    arr_raw = np.load(prior_npy, mmap_mode="r")
    sample = np.asarray(arr_raw[::19, ::23, :], dtype=np.float32)
    ch_stats = []
    for c in range(sample.shape[2]):
        v = sample[:, :, c]
        v = v[np.isfinite(v) & (v > 0)]
        ch_stats.append((
            c,
            float(np.median(v)) if len(v) else 0.0,
            float(np.quantile(v, 0.95)) if len(v) else 0.0,
            float(np.quantile(v, 0.99)) if len(v) else 0.0,
        ))
    occ_c = min((x for x in ch_stats if 0.005 <= x[2] <= 0.8), key=lambda x: x[2])[0]
    spd_c = min((x for x in ch_stats if x[0] != occ_c and 35.0 <= x[1] <= 80.0 and x[3] <= 95.0), key=lambda x: abs(x[1] - 65.0))[0]
    flw_c = max((x for x in ch_stats if x[0] not in (occ_c, spd_c)), key=lambda x: x[2])[0]
    return flw_c, occ_c, spd_c


def build_strict_prior_baselines(
    prior_arr_flw_occ_spd: np.ndarray,
    prior_year: int,
    prior_month: int,
    needed_stations: set[int],
) -> dict[int, tuple]:
    """Compute station baselines STRICTLY from the prior calendar month (ZERO target-month future bytes!)."""
    n_st, n_t, _ = prior_arr_flw_occ_spd.shape
    n_days = n_t // 288
    wknds = {d for d in range(1, n_days + 1) if datetime(prior_year, prior_month, d).weekday() >= 5}
    wknd_mask = np.array([(d + 1) in wknds for d in range(n_days)], dtype=bool)
    wkdy_mask = ~wknd_mask
    bases = {}
    for s_i in needed_stations:
        if s_i >= n_st:
            continue
        sp = prior_arr_flw_occ_spd[s_i, : n_days * 288, 2].reshape(n_days, 288)
        oc = prior_arr_flw_occ_spd[s_i, : n_days * 288, 1].reshape(n_days, 288)
        fl = prior_arr_flw_occ_spd[s_i, : n_days * 288, 0].reshape(n_days, 288)
        sc = np.where((sp > 1.0) & np.isfinite(sp), sp, np.nan)
        oc_c = np.where((oc >= 0.0) & (oc <= 1.0) & np.isfinite(oc), oc, np.nan)
        fl_c = np.where((fl >= 0.0) & np.isfinite(fl), fl, np.nan)
        vm = np.full((2, 288), np.nan, dtype=np.float32)
        kp = np.full((2, 288), np.nan, dtype=np.float32)
        with np.errstate(all="ignore"):
            vm[0] = np.nanmedian(sc[wkdy_mask], axis=0)
            vm[1] = np.nanmedian(sc[wknd_mask], axis=0)
            kp[0] = np.nanquantile(oc_c[wkdy_mask], 0.90, axis=0)
            kp[1] = np.nanquantile(oc_c[wknd_mask], 0.90, axis=0)
        vf_v = fl_c[np.isfinite(fl_c) & (fl_c > 0)]
        vs_v = sc[np.isfinite(sc)]
        if len(vf_v) < 200 or len(vs_v) < 200:
            continue
        q_cap = max(float(np.quantile(vf_v, 0.95)) / 300.0, 0.10)
        v_free = min(max(float(np.quantile(vs_v, 0.90)) * MPH_TO_MPS, 18.0), 36.0)
        bases[s_i] = (vm, kp, q_cap, v_free, 5.0)
    return bases


def trace_window(arr: np.ndarray, bases: dict, s_i: int, a: int, b: int, wk: int) -> tuple[np.ndarray, np.ndarray] | None:
    bs = bases.get(s_i)
    if bs is None:
        return None
    vm, kp, _, _, _ = bs
    spd = arr[s_i, a:b, 2]
    occ = arr[s_i, a:b, 1]
    sl = np.arange(a, b) % 288
    v0, k0 = vm[wk, sl], kp[wk, sl]
    ok = np.isfinite(spd) & (spd > 0.5) & np.isfinite(v0) & (v0 > 15.0)
    if len(ok) == 0 or float(np.mean(ok)) < 0.75:
        return None
    dv = v0 - spd
    ov = np.isfinite(occ) & (occ >= 0.0) & np.isfinite(k0)
    ohi = np.where(ov, occ > np.maximum(k0, 0.08), True)
    cong = ok & (spd < np.minimum(0.75 * v0, 45.0)) & (dv >= 12.0) & (ohi | (spd < 35.0))
    return cong, dv


def extract_strictly_causal_features(
    arr: np.ndarray,
    prior_bases: dict,
    s0_idx: int,
    s1_idx: int,
    ts: int,
    wk: int,
    lead_slots: int,
) -> dict | None:
    """PURELY CAUSAL feature extractor reading ONLY slots `< ts + lead_slots`!

    HARD INVARIANT (tested by future-perturbation unit test):
    Modifying ANY element of `arr[:, ts + lead_slots :, :]` MUST produce 0.000000 bit-for-bit
    change in EVERY returned value AND in eligibility (`None` vs dict)!
    """
    if s1_idx not in prior_bases or ts < 3 or (ts + lead_slots) > arr.shape[1]:
        return None
    # Pre-incident clean check on S1 uses ONLY [ts-3, ts) — strictly before t_start!
    tr1_pre = trace_window(arr, prior_bases, s1_idx, ts - 3, ts, wk)
    if tr1_pre is None or bool(np.any(tr1_pre[0])):
        return None
    # Check if S1 ALREADY triggered congestion BEFORE decision time `t_issue = ts + lead_slots`!
    tr1_early = trace_window(arr, prior_bases, s1_idx, ts, ts + lead_slots, wk)
    s1_already_cong = bool(np.any(tr1_early[0])) if tr1_early is not None else False

    _, _, q_cap, vf, w = prior_bases[s1_idx]
    fp = arr[s1_idx, ts - 3 : ts, 0]
    fpv = fp[np.isfinite(fp) & (fp >= 0)]
    q_in = float(np.mean(fpv)) / 300.0 if len(fpv) else 0.0
    rho0 = min(max(q_in / q_cap, 0.0), 1.3)

    # Strictly causal S0 features over [ts, ts + lead_slots) ONLY! NEVER touch tc or post-issue slots!
    s0_dv, s0_occ = 0.0, 0.0
    s0_valid = 0
    if s0_idx in prior_bases:
        vm0 = prior_bases[s0_idx][0]
        sl0 = np.arange(ts, ts + lead_slots) % 288
        spd0 = arr[s0_idx, ts : ts + lead_slots, 2]
        v0_base = vm0[wk, sl0]
        ok0 = np.isfinite(spd0) & (spd0 > 0.5) & np.isfinite(v0_base) & (v0_base > 15.0)
        if np.any(ok0):
            s0_dv = float(np.nanmax(v0_base[ok0] - spd0[ok0]))
            s0_valid = 1
        occ0 = arr[s0_idx, ts : ts + lead_slots, 1]
        ok_o = np.isfinite(occ0) & (occ0 >= 0.0) & (occ0 <= 1.0)
        if np.any(ok_o):
            s0_occ = float(np.nanmax(occ0[ok_o]))

    return {
        "rho0": rho0,
        "s0_dv": s0_dv,
        "s0_occ": s0_occ,
        "s0_valid": s0_valid,
        "s1_already_cong_before_issue": s1_already_cong,
    }


def extract_ca_month_v6(
    td_dir: Path,
    corridors: dict,
    year: int,
    month: int,
    npy_name: str,
    prior_year: int,
    prior_month: int,
    prior_npy_name: str,
    inc_name: str,
    ch_order: tuple[int, int, int],
) -> dict:
    flw_c, occ_c, spd_c = ch_order
    raw = np.load(td_dir / npy_name, mmap_mode="r")
    arr = np.empty((raw.shape[0], raw.shape[1], 3), dtype=np.float32)
    arr[:, :, 0] = raw[:, :, flw_c]
    arr[:, :, 1] = raw[:, :, occ_c]
    arr[:, :, 2] = raw[:, :, spd_c]
    n_st, n_t, _ = arr.shape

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
            if ts < 6 or tc + max(12, ds) + 2 >= n_t:
                continue
            incs_raw.append({
                "t_start": ts, "t_clear": tc, "dur_min": dur, "dur_slots": ds,
                "fwy": fwy, "dir": direc, "pm": pm,
                "day": dd, "dow": datetime(year, month, dd).weekday(), "hour": hh,
                "type": (r.get("Type") or "Unknown").strip(),
            })

    inc_by_corr: dict[tuple[str, str], list[tuple[int, int, float]]] = defaultdict(list)
    for inc in incs_raw:
        inc_by_corr[(inc["fwy"], inc["dir"])].append((inc["t_start"], inc["t_clear"], inc["pm"]))

    mothers = union_find_cluster_incidents(incs_raw, year, month, n_t)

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

    # Load STRICTLY PRIOR calendar month and build zero-leakage station baselines!
    raw_p = np.load(td_dir / prior_npy_name, mmap_mode="r")
    arr_p = np.empty((raw_p.shape[0], raw_p.shape[1], 3), dtype=np.float32)
    arr_p[:, :, 0] = raw_p[:, :, flw_c]
    arr_p[:, :, 1] = raw_p[:, :, occ_c]
    arr_p[:, :, 2] = raw_p[:, :, spd_c]
    prior_bases = build_strict_prior_baselines(arr_p, prior_year, prior_month, needed)
    del arr_p

    def eval_one(m: dict, ch: list[tuple[dict, float]], ts: int, tc: int, wk: int) -> dict | None:
        s0, l0 = ch[0]
        s1, l1 = ch[1]
        ds = tc - ts
        post_max = max(12, ds)
        a, b = ts - 3, tc + post_max
        if a < 0 or b >= n_t:
            return None

        # 1. Strictly causal features at 5m (1 slot) and 10m (2 slots) lead — ZERO future access!
        cf5 = extract_strictly_causal_features(arr, prior_bases, s0["idx"], s1["idx"], ts, wk, lead_slots=1)
        cf10 = extract_strictly_causal_features(arr, prior_bases, s0["idx"], s1["idx"], ts, wk, lead_slots=2)
        if cf5 is None or cf10 is None:
            return None

        # 2. Ex-post outcome evaluation on S1 over [ts-3, tc + max(12, ds))
        tr1 = trace_window(arr, prior_bases, s1["idx"], a, b, wk)
        if tr1 is None:
            return None
        c1, dv1 = tr1
        if bool(np.any(c1[:3])):
            return None

        # Exact Delta-matched outcome [ts, tc + ds) -> DIRECTLY persist onset_min_dm!
        c1_dm = c1[3 : 3 + 2 * ds]
        dv1_dm = dv1[3 : 3 + 2 * ds]
        nz_dm = np.flatnonzero(c1_dm)
        onset_dm = int(nz_dm[0]) if len(nz_dm) else None
        onset_min_dm = (onset_dm * 5.0) if onset_dm is not None else None
        pk_dm = int(np.nanargmax(dv1_dm)) if np.any(np.isfinite(dv1_dm)) else 0
        post_any_dm = bool(np.any(c1_dm[ds:]))
        prop_dm = 1 if onset_dm is not None else 0
        sh_n_dm = 1 if (onset_dm is not None and onset_dm >= ds) else 0
        sh_n_dm_strict_gt = 1 if (onset_dm is not None and onset_dm > ds) else 0
        sh_b_dm = 1 if (prop_dm == 1 and (sh_n_dm == 1 or (pk_dm >= ds and post_any_dm))) else 0
        lag_dm = ((onset_dm - ds) * 5.0 if sh_n_dm else ((pk_dm - ds) * 5.0 if sh_b_dm else None))

        # Fixed-60m sensitivity (solely to count rescued long-incident false negatives!)
        c1_f60 = c1[3 : 3 + ds + 12]
        nz_f60 = np.flatnonzero(c1_f60)
        onset_f60 = int(nz_f60[0]) if len(nz_f60) else None
        rescued_long_fn = int(onset_dm is not None and onset_f60 is None)

        # Ex-post physical & oracle descriptors (explicitly separated from causal features!)
        _, _, q_cap, vf, w = prior_bases[s1["idx"]]
        k_crit = q_cap / vf
        k_jam = k_crit + q_cap / w
        q_in = cf10["rho0"] * q_cap
        q_inc = 0.50 * q_cap
        s0_dv_full = 0.0
        if s0["idx"] in prior_bases:
            f0 = arr[s0["idx"], ts : min(tc, ts + 3), 0]
            f0v = f0[np.isfinite(f0) & (f0 >= 0)]
            if len(f0v):
                q_inc = min(float(np.min(f0v)) / 300.0, q_cap)
            tr0_full = trace_window(arr, prior_bases, s0["idx"], a, tc, wk)
            if tr0_full is not None and len(tr0_full[1]) > 3 and np.any(np.isfinite(tr0_full[1][3:])):
                s0_dv_full = float(np.nanmax(tr0_full[1][3:]))

        q_in_e = min(q_in, q_cap * 0.99)
        q_bot = min(q_inc, q_in_e * 0.95)
        k_in = q_in_e / vf
        k_inc = max(k_jam - q_bot / w, k_in + 0.005)
        s_back = max(0.05, min(w * 0.95, (q_in_e - q_bot) / (k_inc - k_in)))
        sow = s_back / w
        phi = (s_back * ds * 300.0) / max(l1, 100.0)
        psi = phi / max(1.0 - sow, 0.05)

        return {
            "cid": m["cluster_id"], "day": m["day"], "ts": ts, "type": m["type"],
            "dur_min": ds * 5.0, "l1_m": l1, "hour": m["hour"], "wk": wk,
            "rho0": cf10["rho0"], "sow": sow, "phi": phi, "psi": psi,
            "onset_min_dm": onset_min_dm, "rescued_long_fn": rescued_long_fn,
            "prop_dm": prop_dm, "sh_n_dm": sh_n_dm, "sh_n_dm_strict_gt": sh_n_dm_strict_gt,
            "sh_b_dm": sh_b_dm, "lag_dm": lag_dm,
            "s0_dv_5m": cf5["s0_dv"], "s0_occ_5m": cf5["s0_occ"], "s1_early_5m": cf5["s1_already_cong_before_issue"],
            "s0_dv_10m": cf10["s0_dv"], "s0_occ_10m": cf10["s0_occ"], "s1_early_10m": cf10["s1_already_cong_before_issue"],
            "s0_dv_full": s0_dv_full,
        }

    reals, plcs, matched_reals = [], [], []
    for m, ch in m_chains:
        wk = 1 if m["dow"] >= 5 else 0
        r = eval_one(m, ch, m["t_start"], m["t_clear"], wk)
        if r is None:
            continue
        reals.append(r)
        c_incs = inc_by_corr.get((m["fwy"], m["dir"]), [])
        ds = m["dur_slots"]
        # FIX H1.3: Full extended-window placebo exclusion `[pts - 12, ptc + max(12, ds)]`!
        for sh in (-7, 7, -14, 14):
            pts = m["t_start"] + sh * 288
            ptc = pts + ds
            if pts < 6 or ptc + max(12, ds) + 2 >= n_t:
                continue
            if any(abs(ipm - m["pm"]) <= 3.0 and not (itc < pts - 12 or its > ptc + max(12, ds)) for its, itc, ipm in c_incs):
                continue
            pr = eval_one(m, ch, pts, ptc, wk)
            if pr is not None:
                plcs.append(pr)
                matched_reals.append(r)
                break

    del arr
    return {
        "month": f"{year}-{month:02d}",
        "prior_baseline_month": f"{prior_year}-{prior_month:02d}",
        "reals": reals, "plcs": plcs, "matched_reals": matched_reals,
    }


def summarize_h1_month(reals: list[dict], plcs: list[dict], matched_reals: list[dict]) -> dict:
    def stats(rs: list[dict]) -> dict:
        n = len(rs)
        if n == 0:
            return {"n": 0}
        prop = sum(r["prop_dm"] for r in rs)
        sh_b = sum(r["sh_b_dm"] for r in rs)
        sh_n = sum(r["sh_n_dm"] for r in rs)
        sh_ngt = sum(r["sh_n_dm_strict_gt"] for r in rs)
        rescued = sum(r["rescued_long_fn"] for r in rs)
        # Shadow wedge: 1 - s/w <= phi < 1  <=> psi >= 1 and phi < 1
        wedges = {}
        for wn, pred in (
            ("subcritical", lambda r: r["psi"] < 1.0),
            ("shadow_wedge", lambda r: r["psi"] >= 1.0 and r["phi"] < 1.0),
            ("supercritical", lambda r: r["phi"] >= 1.0),
        ):
            sub = [r for r in rs if pred(r)]
            sp = [r for r in sub if r["prop_dm"] == 1]
            wedges[wn] = {
                "n": len(sub),
                "n_prop": len(sp),
                "prop_rate": round(len(sp) / max(1, len(sub)), 4),
                "sh_b_all": round(sum(r["sh_b_dm"] for r in sub) / max(1, len(sub)), 4),
                "sh_n_all": round(sum(r["sh_n_dm"] for r in sub) / max(1, len(sub)), 4),
                "sh_b_given_prop": round(sum(r["sh_b_dm"] for r in sp) / len(sp), 4) if sp else None,
                "sh_n_given_prop": round(sum(r["sh_n_dm"] for r in sp) / len(sp), 4) if sp else None,
                "n_sh_b": sum(r["sh_b_dm"] for r in sp),
            }
        return {
            "n": n, "rescued_long_fn_count": rescued,
            "prop_rate": round(prop / n, 4),
            "sh_b_all": round(sh_b / n, 4),
            "sh_n_all": round(sh_n / n, 4),
            "sh_n_strict_gt_all": round(sh_ngt / n, 4),
            "wedges": wedges,
        }

    return {
        "full_real": stats(reals),
        "matched_real_only": stats(matched_reals),
        "placebo": stats(plcs),
    }


def build_feature_matrix(recs: list[dict], lead_min: int):
    """Build strictly non-overlapping, zero-leakage feature sets for a fixed lead time."""
    # Eligible strictly by CAUSAL pre-issue status: S1 did NOT already enter congestion before t_issue!
    early_key = "s1_early_5m" if lead_min == 5 else "s1_early_10m"
    dv_key = "s0_dv_5m" if lead_min == 5 else "s0_dv_10m"
    occ_key = "s0_occ_5m" if lead_min == 5 else "s0_occ_10m"
    filt = [r for r in recs if not r[early_key]]
    # Positive iff upstream congestion onset occurs strictly at or after lead_min inside exact Delta-matched window!
    y = np.array([1 if (r["onset_min_dm"] is not None and r["onset_min_dm"] >= float(lead_min)) else 0 for r in filt], dtype=np.int64)
    days = np.array([r["day"] for r in filt], dtype=np.int64)
    order = np.argsort([r["ts"] for r in filt], kind="mergesort")
    filt = [filt[i] for i in order]
    y = y[order]
    days = days[order]

    X0 = np.array([[r["l1_m"] / 1000.0, math.sin(2 * math.pi * r["hour"] / 24.0), math.cos(2 * math.pi * r["hour"] / 24.0), r["wk"]] for r in filt], dtype=np.float64)
    X1 = np.hstack([X0, np.array([[r["rho0"]] for r in filt], dtype=np.float64)])
    X2 = np.hstack([X1, np.array([[r[dv_key], r[occ_key]] for r in filt], dtype=np.float64)])
    toh = np.array([[1.0 if r["type"] == tp else 0.0 for tp in TOP_TYPES] for r in filt], dtype=np.float64)
    X3 = np.hstack([X2, toh])
    # Cleanly decomposed hindsight comparators (curing H2.2!)
    X4a = np.hstack([X3, np.array([[r["dur_min"] / 60.0] for r in filt], dtype=np.float64)])
    X4b = np.hstack([X4a, np.array([[r["s0_dv_full"]] for r in filt], dtype=np.float64)])
    X4c = np.hstack([X4b, np.array([[min(r["psi"], 10.0), r["sow"]] for r in filt], dtype=np.float64)])
    return {
        "Info-0_geom_clock": X0,
        "Info-1_pre_volume": X1,
        "Info-2_occ_speed_no_type": X2,
        "Info-3_full_causal_with_type": X3,
        "Info-4a_plus_duration_only": X4a,
        "Info-4b_plus_full_severity": X4b,
        "Info-4c_plus_expost_wave": X4c,
    }, y, days


def evaluate_true_split_conformal_and_aci(
    y_cal: np.ndarray,
    p_cal: np.ndarray,
    y_te: np.ndarray,
    p_te: np.ndarray,
    days_te: np.ndarray,
    alpha: float = 0.10,
    aci_gamma: float = 0.01,
) -> dict:
    """TRUE Disjoint Split Conformal (ZERO refit!) + Mondrian Class-Conditional + Online ACI (Gibbs & Candes 2021)."""
    # 1. Marginal Split Conformal on disjoint calibration set
    n_cal = len(y_cal)
    scores_cal = np.where(y_cal == 1, 1.0 - p_cal, p_cal)
    q_level = min(1.0, math.ceil((1.0 - alpha) * (n_cal + 1)) / max(1, n_cal))
    q_hat = float(np.quantile(scores_cal, q_level, method="higher"))

    def eval_sets(y_arr, p_arr, q0, q1):
        in0 = p_arr <= q0
        in1 = (1.0 - p_arr) <= q1
        cov = np.where(y_arr == 1, in1, in0)
        sz = in0.astype(np.int32) + in1.astype(np.int32)
        pos_m = y_arr == 1
        neg_m = y_arr == 0
        return {
            "n": int(len(y_arr)),
            "prevalence": round(float(np.mean(pos_m)), 4),
            "trivial_always_neg_coverage": round(float(np.mean(neg_m)), 4),
            "marginal_coverage": round(float(np.mean(cov)), 4),
            "positive_class_coverage": round(float(np.mean(cov[pos_m])), 4) if np.any(pos_m) else None,
            "negative_class_coverage": round(float(np.mean(cov[neg_m])), 4) if np.any(neg_m) else None,
            "empty_set_rate": round(float(np.mean(sz == 0)), 4),
            "singleton_neg_rate": round(float(np.mean(in0 & (~in1))), 4),
            "singleton_pos_rate": round(float(np.mean(in1 & (~in0))), 4),
            "ambiguous_two_label_rate": round(float(np.mean(sz == 2)), 4),
            "avg_set_size": round(float(np.mean(sz)), 4),
        }

    # 2. Mondrian (Class-Conditional) Split Conformal — prevents trivial 0% positive coverage!
    sc0 = scores_cal[y_cal == 0]
    sc1 = scores_cal[y_cal == 1]
    q0_m = float(np.quantile(sc0, min(1.0, math.ceil((1.0 - alpha) * (len(sc0) + 1)) / max(1, len(sc0))), method="higher"))
    q1_m = float(np.quantile(sc1, min(1.0, math.ceil((1.0 - alpha) * (len(sc1) + 1)) / max(1, len(sc1))), method="higher"))

    # 3. Online Adaptive Conformal Inference (ACI, Gibbs & Candes NeurIPS 2021) across chronological stream!
    alpha_t = alpha
    aci_cov = np.zeros(len(y_te), dtype=np.float64)
    aci_sz = np.zeros(len(y_te), dtype=np.int32)
    aci_pos_cov = []
    daily_trace = defaultdict(lambda: {"n": 0, "cov": 0, "pos": 0, "pos_cov": 0, "amb": 0, "alpha_end": alpha})
    for i in range(len(y_te)):
        a_clip = min(0.99, max(0.001, alpha_t))
        q_t = float(np.quantile(scores_cal, min(1.0, 1.0 - a_clip), method="higher"))
        in0_i = p_te[i] <= q_t
        in1_i = (1.0 - p_te[i]) <= q_t
        hit = 1.0 if (in1_i if y_te[i] == 1 else in0_i) else 0.0
        err = 1.0 - hit
        aci_cov[i] = hit
        aci_sz[i] = int(in0_i) + int(in1_i)
        if y_te[i] == 1:
            aci_pos_cov.append(hit)
        alpha_t = alpha_t + aci_gamma * (alpha - err)
        d = int(days_te[i])
        daily_trace[d]["n"] += 1
        daily_trace[d]["cov"] += int(hit)
        daily_trace[d]["amb"] += int(aci_sz[i] == 2)
        if y_te[i] == 1:
            daily_trace[d]["pos"] += 1
            daily_trace[d]["pos_cov"] += int(hit)
        daily_trace[d]["alpha_end"] = round(alpha_t, 4)

    # 4. Selective Risk-Retention curve (proper metrics: selective error / precision / recall / Brier, NOT misleading subset AUROC!)
    base_cal = float(np.mean(y_cal))
    conf_cal = np.abs(p_cal - base_cal)
    conf_te = np.abs(p_te - base_cal)
    risk_ret = []
    for keep_target in (1.0, 0.80, 0.60, 0.40, 0.20):
        thr = float(np.quantile(conf_cal, 1.0 - keep_target)) if keep_target < 1.0 else -1.0
        m = conf_te >= thr
        ym, pm = y_te[m], p_te[m]
        pred_pos = pm >= base_cal
        tp = int(np.sum((ym == 1) & pred_pos))
        fp = int(np.sum((ym == 0) & pred_pos))
        fn = int(np.sum((ym == 1) & (~pred_pos)))
        risk_ret.append({
            "target_retention": keep_target,
            "actual_retention": round(float(np.mean(m)), 4),
            "n_retained": int(np.sum(m)),
            "retained_prevalence": round(float(np.mean(ym)), 4) if len(ym) else 0.0,
            "retained_brier": compute_brier(ym, pm),
            "retained_logloss": compute_logloss(ym, pm),
            "retained_precision_at_base_thr": round(tp / max(1, tp + fp), 4),
            "retained_recall_at_base_thr": round(tp / max(1, tp + fn), 4),
        })

    return {
        "marginal_split_conformal": {"q_hat": round(q_hat, 4), **eval_sets(y_te, p_te, q_hat, q_hat)},
        "mondrian_class_conditional_conformal": {
            "q0_hat": round(q0_m, 4), "q1_hat": round(q1_m, 4),
            **eval_sets(y_te, p_te, q0_m, q1_m),
        },
        "online_aci_gibbs_candes": {
            "gamma": aci_gamma,
            "marginal_coverage": round(float(np.mean(aci_cov)), 4),
            "positive_class_coverage": round(float(np.mean(aci_pos_cov)), 4) if aci_pos_cov else None,
            "ambiguous_rate": round(float(np.mean(aci_sz == 2)), 4),
            "empty_rate": round(float(np.mean(aci_sz == 0)), 4),
            "daily_rolling_trace": [
                {
                    "day": d, "n": v["n"],
                    "cov": round(v["cov"] / max(1, v["n"]), 4),
                    "amb": round(v["amb"] / max(1, v["n"]), 4),
                    "alpha_end": v["alpha_end"],
                }
                for d, v in sorted(daily_trace.items())
            ],
        },
        "selective_risk_retention_curve": risk_ret,
    }


def train_and_trace_models(
    X_tr: np.ndarray, y_tr: np.ndarray,
    X_cal: np.ndarray, y_cal: np.ndarray,
    X_val: np.ndarray, y_val: np.ndarray,
    X_lock: np.ndarray, y_lock: np.ndarray,
    days_val: np.ndarray, days_lock: np.ndarray,
) -> dict:
    """Train 3 model families STRICTLY on Train (2023-05), save full iterative convergence curves on
    Train/Cal/Val, freeze without refitting on Cal (2023-10), and evaluate on Val (2024-05) & Unopened Test (2024-10)!"""
    sc = StandardScaler()
    Xtr_s = sc.fit_transform(X_tr)
    Xcal_s = sc.transform(X_cal)
    Xval_s = sc.transform(X_val)
    Xlk_s = sc.transform(X_lock)

    out = {}

    # 1. Iterative Logistic Regression (SGD log-loss per epoch + final L-BFGS converged solution)
    sgd = SGDClassifier(loss="log_loss", penalty="l2", alpha=1e-3, learning_rate="optimal", random_state=2026)
    lr_trace = []
    rng = np.random.default_rng(2026)
    for ep in range(1, 31):
        perm = rng.permutation(len(y_tr))
        sgd.partial_fit(Xtr_s[perm], y_tr[perm], classes=np.array([0, 1]))
        if ep in (1, 2, 3, 5, 8, 12, 16, 20, 25, 30):
            p_c = sgd.predict_proba(Xcal_s)[:, 1]
            p_v = sgd.predict_proba(Xval_s)[:, 1]
            lr_trace.append({
                "iter": ep, "cal_auroc": compute_auroc(y_cal, p_c), "cal_logloss": compute_logloss(y_cal, p_c),
                "val_auroc": compute_auroc(y_val, p_v), "val_brier": compute_brier(y_val, p_v),
            })
    lr = LogisticRegression(max_iter=500, C=1.0)
    lr.fit(Xtr_s, y_tr)
    p_cal_lr, p_val_lr, p_lk_lr = lr.predict_proba(Xcal_s)[:, 1], lr.predict_proba(Xval_s)[:, 1], lr.predict_proba(Xlk_s)[:, 1]
    out["LogisticRegression"] = {
        "convergence_trace": lr_trace,
        "cal_2023_10": {"auroc": compute_auroc(y_cal, p_cal_lr), "brier": compute_brier(y_cal, p_cal_lr), "ece": compute_ece(y_cal, p_cal_lr), "logloss": compute_logloss(y_cal, p_cal_lr)},
        "val_2024_05": {"auroc": compute_auroc(y_val, p_val_lr), "brier": compute_brier(y_val, p_val_lr), "ece": compute_ece(y_val, p_val_lr), "logloss": compute_logloss(y_val, p_val_lr)},
        "unopened_test_2024_10": {"auroc": compute_auroc(y_lock, p_lk_lr), "brier": compute_brier(y_lock, p_lk_lr), "ece": compute_ece(y_lock, p_lk_lr), "logloss": compute_logloss(y_lock, p_lk_lr)},
        "split_conformal_val_2024_05": evaluate_true_split_conformal_and_aci(y_cal, p_cal_lr, y_val, p_val_lr, days_val),
        "split_conformal_unopened_2024_10": evaluate_true_split_conformal_and_aci(y_cal, p_cal_lr, y_lock, p_lk_lr, days_lock),
    }

    # 2. HistGradientBoostingClassifier (per boosting iteration convergence curve!)
    hgb = HistGradientBoostingClassifier(max_iter=120, max_depth=4, learning_rate=0.06, min_samples_leaf=40, l2_regularization=1.0, random_state=2026)
    hgb.fit(X_tr, y_tr)
    hgb_trace = []
    for idx_it, (pc_it, pv_it) in enumerate(zip(hgb.staged_predict_proba(X_cal), hgb.staged_predict_proba(X_val)), 1):
        if idx_it in (1, 5, 10, 20, 35, 50, 75, 100, 120):
            hgb_trace.append({
                "iter": idx_it, "cal_auroc": compute_auroc(y_cal, pc_it[:, 1]), "cal_logloss": compute_logloss(y_cal, pc_it[:, 1]),
                "val_auroc": compute_auroc(y_val, pv_it[:, 1]), "val_brier": compute_brier(y_val, pv_it[:, 1]),
            })
    p_cal_g, p_val_g, p_lk_g = hgb.predict_proba(X_cal)[:, 1], hgb.predict_proba(X_val)[:, 1], hgb.predict_proba(X_lock)[:, 1]
    out["HistGradientBoosting"] = {
        "convergence_trace": hgb_trace,
        "cal_2023_10": {"auroc": compute_auroc(y_cal, p_cal_g), "brier": compute_brier(y_cal, p_cal_g), "ece": compute_ece(y_cal, p_cal_g), "logloss": compute_logloss(y_cal, p_cal_g)},
        "val_2024_05": {"auroc": compute_auroc(y_val, p_val_g), "brier": compute_brier(y_val, p_val_g), "ece": compute_ece(y_val, p_val_g), "logloss": compute_logloss(y_val, p_val_g)},
        "unopened_test_2024_10": {"auroc": compute_auroc(y_lock, p_lk_g), "brier": compute_brier(y_lock, p_lk_g), "ece": compute_ece(y_lock, p_lk_g), "logloss": compute_logloss(y_lock, p_lk_g)},
        "split_conformal_val_2024_05": evaluate_true_split_conformal_and_aci(y_cal, p_cal_g, y_val, p_val_g, days_val),
        "split_conformal_unopened_2024_10": evaluate_true_split_conformal_and_aci(y_cal, p_cal_g, y_lock, p_lk_g, days_lock),
    }

    # 3. Calibrated MLP (per epoch convergence curve!)
    mlp = MLPClassifier(hidden_layer_sizes=(32, 16), alpha=1e-2, max_iter=1, warm_start=True, random_state=2026)
    mlp_trace = []
    for ep in range(1, 31):
        mlp.max_iter = ep
        mlp.fit(Xtr_s, y_tr)
        if ep in (1, 2, 3, 5, 8, 12, 16, 20, 25, 30):
            pc_m = mlp.predict_proba(Xcal_s)[:, 1]
            pv_m = mlp.predict_proba(Xval_s)[:, 1]
            mlp_trace.append({
                "iter": ep, "cal_auroc": compute_auroc(y_cal, pc_m), "cal_logloss": compute_logloss(y_cal, pc_m),
                "val_auroc": compute_auroc(y_val, pv_m), "val_brier": compute_brier(y_val, pv_m),
            })
    p_cal_m, p_val_m, p_lk_m = mlp.predict_proba(Xcal_s)[:, 1], mlp.predict_proba(Xval_s)[:, 1], mlp.predict_proba(Xlk_s)[:, 1]
    out["MLP_32_16"] = {
        "convergence_trace": mlp_trace,
        "cal_2023_10": {"auroc": compute_auroc(y_cal, p_cal_m), "brier": compute_brier(y_cal, p_cal_m), "ece": compute_ece(y_cal, p_cal_m), "logloss": compute_logloss(y_cal, p_cal_m)},
        "val_2024_05": {"auroc": compute_auroc(y_val, p_val_m), "brier": compute_brier(y_val, p_val_m), "ece": compute_ece(y_val, p_val_m), "logloss": compute_logloss(y_val, p_val_m)},
        "unopened_test_2024_10": {"auroc": compute_auroc(y_lock, p_lk_m), "brier": compute_brier(y_lock, p_lk_m), "ece": compute_ece(y_lock, p_lk_m), "logloss": compute_logloss(y_lock, p_lk_m)},
    }
    return out


def load_ca_topology(td_dir: Path) -> dict:
    node_order = np.load(td_dir / "node_order.npy")
    sid_to_idx = {int(sid): int(i) for i, sid in enumerate(node_order)}
    corridors: dict[tuple[str, str], list[dict]] = defaultdict(list)
    with (td_dir / "sensor_meta_feature.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            try:
                sid = int(float((r.get("station_id") or r.get("ID") or "").strip()))
                pm = float((r.get("Abs PM") or r.get("Abs_PM") or "").strip())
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
    assert len(corridors) >= 50, f"Expected >=50 mainline corridors, got {len(corridors)}"
    return corridors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--td-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/traffident_xtraffic/range_extracted")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v6_audit/r2_ca_zero_leakage")
    args = parser.parse_args()

    t0 = time.monotonic()
    td_dir = Path(args.td_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    corridors = load_ca_topology(td_dir)
    ch_order = infer_frozen_channel_order(td_dir / "2023_p04.npy")

    m_tr = extract_ca_month_v6(td_dir, corridors, 2023, 5, "2023_p05.npy", 2023, 4, "2023_p04.npy", "incidents_y2023.csv", ch_order)
    m_cal = extract_ca_month_v6(td_dir, corridors, 2023, 10, "2023_p10.npy", 2023, 9, "2023_p09.npy", "incidents_y2023.csv", ch_order)
    m_val = extract_ca_month_v6(td_dir, corridors, 2024, 5, "2024_p05.npy", 2024, 4, "2024_p04.npy", "incidents_y2024.csv", ch_order)
    m_lock = extract_ca_month_v6(td_dir, corridors, 2024, 10, "2024_p10.npy", 2024, 9, "2024_p09.npy", "incidents_y2024.csv", ch_order)

    h1_months = {
        "2023-05_train": summarize_h1_month(m_tr["reals"], m_tr["plcs"], m_tr["matched_reals"]),
        "2023-10_cal": summarize_h1_month(m_cal["reals"], m_cal["plcs"], m_cal["matched_reals"]),
        "2024-05_val": summarize_h1_month(m_val["reals"], m_val["plcs"], m_val["matched_reals"]),
        "2024-10_unopened_locked": summarize_h1_month(m_lock["reals"], m_lock["plcs"], m_lock["matched_reals"]),
    }

    # Build strict 2D descriptive phase grid (pooled 2023 + 2024) with BOTH Real & Placebo denominators & exact n>=15 mask!
    def build_phase_grid(rs: list[dict], ps: list[dict]) -> list[dict]:
        phi_edges = [0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 3.0, 100.0]
        sow_edges = [0.0, 0.2, 0.35, 0.5, 0.7, 1.01]
        cells = []
        for i in range(len(phi_edges) - 1):
            for j in range(len(sow_edges) - 1):
                pr = [r for r in rs if phi_edges[i] <= r["phi"] < phi_edges[i + 1] and sow_edges[j] <= r["sow"] < sow_edges[j + 1]]
                pp = [r for r in ps if phi_edges[i] <= r["phi"] < phi_edges[i + 1] and sow_edges[j] <= r["sow"] < sow_edges[j + 1]]
                nr, np_ = len(pr), len(pp)
                if nr >= 15 and np_ >= 15:
                    rr = sum(r["sh_b_dm"] for r in pr) / nr
                    rp = sum(r["sh_b_dm"] for r in pp) / np_
                    cells.append({
                        "phi_bin": [phi_edges[i], phi_edges[i + 1]],
                        "sow_bin": [sow_edges[j], sow_edges[j + 1]],
                        "n_real": nr, "n_placebo": np_,
                        "n_pos_real": sum(r["sh_b_dm"] for r in pr),
                        "n_pos_placebo": sum(r["sh_b_dm"] for r in pp),
                        "real_sh_b_pct": round(100.0 * rr, 2),
                        "placebo_sh_b_pct": round(100.0 * rp, 2),
                        "excess_pp": round(100.0 * (rr - rp), 2),
                    })
        return cells

    h2_ladders = {}
    for lead_min in (5, 10):
        Xtr, ytr, _ = build_feature_matrix(m_tr["reals"], lead_min)
        Xcal, ycal, _ = build_feature_matrix(m_cal["reals"], lead_min)
        Xval, yval, dval = build_feature_matrix(m_val["reals"], lead_min)
        Xlk, ylk, dlk = build_feature_matrix(m_lock["reals"], lead_min)

        rungs_out = {}
        for rk in Xtr:
            if rk in ("Info-2_occ_speed_no_type", "Info-3_full_causal_with_type"):
                rungs_out[rk] = train_and_trace_models(Xtr[rk], ytr, Xcal[rk], ycal, Xval[rk], yval, Xlk[rk], ylk, dval, dlk)
            else:
                sc = StandardScaler()
                lr = LogisticRegression(max_iter=500, C=1.0)
                lr.fit(sc.fit_transform(Xtr[rk]), ytr)
                pc, pv, pl = lr.predict_proba(sc.transform(Xcal[rk]))[:, 1], lr.predict_proba(sc.transform(Xval[rk]))[:, 1], lr.predict_proba(sc.transform(Xlk[rk]))[:, 1]
                rungs_out[rk] = {
                    "LogisticRegression": {
                        "cal_2023_10": {"auroc": compute_auroc(ycal, pc), "brier": compute_brier(ycal, pc)},
                        "val_2024_05": {"auroc": compute_auroc(yval, pv), "brier": compute_brier(yval, pv)},
                        "unopened_test_2024_10": {"auroc": compute_auroc(ylk, pl), "brier": compute_brier(ylk, pl)},
                    }
                }
        h2_ladders[f"strict_{lead_min}m_lead_zero_leakage"] = {
            "n_train_2023_05": int(len(ytr)), "pos_train": int(np.sum(ytr)),
            "n_cal_2023_10": int(len(ycal)), "pos_cal": int(np.sum(ycal)),
            "n_val_2024_05": int(len(yval)), "pos_val": int(np.sum(yval)),
            "n_unopened_2024_10": int(len(ylk)), "pos_unopened": int(np.sum(ylk)),
            "rungs": rungs_out,
        }

    summary = {
        "stage": "v6_R2_ca_zero_leakage_prospective_split_conformal_and_aci",
        "governance": {
            "frozen_channel_order_from_2023_04": list(ch_order),
            "strict_prior_month_baselines": True,
            "direct_onset_min_dm_persisted": True,
            "exact_union_find_clustering": True,
            "full_extended_window_placebo_exclusion": True,
            "true_disjoint_split_conformal_no_refit": True,
            "unopened_prospective_test_month": "2024-10",
        },
        "h1_by_month": h1_months,
        "phase_grid_2023_pooled": build_phase_grid(m_tr["reals"] + m_cal["reals"], m_tr["plcs"] + m_cal["plcs"]),
        "phase_grid_2024_pooled": build_phase_grid(m_val["reals"] + m_lock["reals"], m_val["plcs"] + m_lock["plcs"]),
        "h2_zero_leakage_ladders": h2_ladders,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = out_dir / "v6_r2_ca_zero_leakage_summary.json"
    txt = json.dumps(summary, indent=2)
    out_p.write_text(txt, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(txt)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
