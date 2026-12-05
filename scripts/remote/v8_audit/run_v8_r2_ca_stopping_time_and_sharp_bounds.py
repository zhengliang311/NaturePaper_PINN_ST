#!/usr/bin/env python3
"""v8.0 Stage V8-2: True Stopping-Time Delayed-Feedback Online ACI + Exact O(n log n) Sharp
Partial-Identification AUROC Bounds + Pre-Issue Missingness & Masked-Zero-Speed Fixes.

Resolves ALL Information & Statistics audit findings (F01, F02, F03, F04, F17, F18, F24):
  1. F01: Exact O(n log n) sharp partial-identification AUROC bounds (sweeping k = 0..M unknown
     positives and choosing top-k / bottom-k average ranks, Lean 4 Theorem 5a), replacing naive
     uniform all-0 / all-1 imputation (which is retained only as secondary reference).
  2. F02: True stopping-time label maturation (`evaluate_stopping_time_outcome`):
     - Valid upstream congestion at slot `t_hit >= t_issue` PERMANENTLY matures `Y=1` at
       `t_avail = t_hit + 1`; future NaNs at `t > t_hit` NEVER revoke a confirmed positive!
     - `Y=0` matures at window close `ts + 2*ds` iff valid coverage over `[t_issue, ts + 2*ds) >= 0.75`.
     - Otherwise `censored/unobservable` (receives issue-time prediction, never feeds spurious label).
  3. F18 (I7-05 & I7-08):
     - Pre-issue congestion at ANY valid slot in `[ts, t_issue)` ALWAYS sets `s1_already_cong = True`
       even if other pre-issue slots are missing (never coerced to False!).
     - Invalid speed (`<= 0.5` or non-finite) is masked to `NaN` in `dv = v0 - spd` identically to
       trigger detection (zero-speed never creates spurious post-clearance peak!).
  4. F24: Reports ALL-issued (`N_issued`) set-size / abstention / empty distributions alongside
     observable-labeled coverage, separates pending count at last issue vs month end, and records
     fixed chronological split provenance (train 2023-05, cal 2023-10, eval 2024-05/10/11).
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from datetime import datetime
import heapq
import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

MILE_TO_M = 1609.344
MPH_TO_MPS = 0.44704
TOP_TYPES = ("Hazard", "NoInj", "UnknInj", "1141", "Other")


# ======================================================================================
# 1. EXACT O(n log n) SHARP PARTIAL-IDENTIFICATION AUROC BOUNDS (LEAN 4 THEOREM 5a, F01)
# ======================================================================================
def _average_ranks(scores: np.ndarray) -> np.ndarray:
    """Compute exact 1-based mid-ranks (average rank for ties) in O(n log n)."""
    n = len(scores)
    order = np.argsort(scores, kind="mergesort")
    s_ord = scores[order]
    ranks_ord = np.empty(n, dtype=np.float64)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and s_ord[j + 1] == s_ord[i]:
            j += 1
        ranks_ord[i : j + 1] = 0.5 * (i + j) + 1.0
        i = j + 1
    ranks = np.empty(n, dtype=np.float64)
    ranks[order] = ranks_ord
    return ranks


def compute_auroc(y_true: np.ndarray, scores: np.ndarray) -> float | None:
    mask = np.isfinite(scores)
    y, s = np.asarray(y_true[mask], dtype=np.int64), np.asarray(scores[mask], dtype=np.float64)
    n_pos = int(np.sum(y == 1))
    n_neg = int(len(y) - n_pos)
    if n_pos == 0 or n_neg == 0:
        return None
    ranks = _average_ranks(s)
    u = float(np.sum(ranks[y == 1])) - n_pos * (n_pos + 1) / 2.0
    return round(u / (n_pos * n_neg), 4)


def compute_sharp_auroc_bounds(
    y_obs: np.ndarray,
    obs_mask: np.ndarray,
    scores: np.ndarray,
) -> dict[str, Any]:
    """Exact sharp partial-identification bounds [min_AUROC, max_AUROC] over ALL 2^M binary
    label completions of unobservable events (`~obs_mask`) in O(N log N) time (Lean 4 Thm 5a).

    Also returns uniform all-0 / all-1 imputations strictly as reference diagnostics to demonstrate
    the gap between naive uniform imputation and true sharp worst-case bounds!
    """
    finite = np.isfinite(scores)
    y = np.asarray(y_obs[finite], dtype=np.int64)
    om = np.asarray(obs_mask[finite], dtype=bool)
    s = np.asarray(scores[finite], dtype=np.float64)

    ranks = _average_ranks(s)
    known_pos = om & (y == 1)
    known_neg = om & (y == 0)
    unk = ~om

    n1_obs = int(np.sum(known_pos))
    n0_obs = int(np.sum(known_neg))
    m_unk = int(np.sum(unk))
    r_sum_known_pos = float(np.sum(ranks[known_pos]))

    # Sorted average ranks of unknown items
    u_sorted = np.sort(ranks[unk])
    # Prefix sums of smallest k and largest k unknown ranks
    pref_lo = np.concatenate([[0.0], np.cumsum(u_sorted)])
    pref_hi = np.concatenate([[0.0], np.cumsum(u_sorted[::-1])])

    min_auc = float("inf")
    max_auc = float("-inf")
    k_min, k_max = 0, 0
    auc_all0: float | None = None
    auc_all1: float | None = None

    for k in range(m_unk + 1):
        n1 = n1_obs + k
        n0 = n0_obs + (m_unk - k)
        if n1 == 0 or n0 == 0:
            continue
        c_k = n1 * (n1 + 1) / 2.0
        denom = float(n1 * n0)
        a_lo = (r_sum_known_pos + float(pref_lo[k]) - c_k) / denom
        a_hi = (r_sum_known_pos + float(pref_hi[k]) - c_k) / denom
        if k == 0:
            auc_all0 = a_lo
        if k == m_unk:
            auc_all1 = a_hi
        if a_lo < min_auc:
            min_auc = a_lo
            k_min = k
        if a_hi > max_auc:
            max_auc = a_hi
            k_max = k

    if min_auc == float("inf"):
        return {"sharp_min": None, "sharp_max": None}
    return {
        "sharp_min": round(float(min_auc), 4),
        "sharp_max": round(float(max_auc), 4),
        "k_unknown_pos_at_min": int(k_min),
        "k_unknown_pos_at_max": int(k_max),
        "n_unknown": int(m_unk),
        "uniform_all0_ref": round(float(auc_all0), 4) if auc_all0 is not None else None,
        "uniform_all1_ref": round(float(auc_all1), 4) if auc_all1 is not None else None,
    }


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
                rep = min(grp, key=lambda x: (x["t_start"], -x["dur_min"]))
                rec = dict(rep)
                rec.update({
                    "cluster_id": f"M{year}{month:02d}_{cid_num:06d}",
                    "t_start": ts,
                    "t_clear": tc,
                    "dur_slots": ds,
                    "dur_min": ds * 5.0,
                    "n_merged": len(grp),
                })
                mothers.append(rec)
    return mothers


def infer_frozen_channel_order(prior_npy: Path) -> tuple[int, int, int]:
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


# ======================================================================================
# 2. SLOT-LEVEL MASKED CONGESTION & DV (FIXES I7-05 & I7-08!) + STOPPING-TIME MATURATION (F02)
# ======================================================================================
def slot_congestion_and_dv(
    arr: np.ndarray,
    bases: dict,
    s_i: int,
    a: int,
    b: int,
    wk: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Compute per-slot `(ok, cong, dv_masked)` over `[a, b)` WITHOUT prematurely dropping on completeness!

    FIX I7-08: `dv_masked = np.where(ok, v0 - spd, np.nan)` masks invalid `0.0` speeds identically to `NaN`!
    """
    bs = bases.get(s_i)
    if bs is None or a < 0 or b > arr.shape[1] or b <= a:
        return None
    vm, kp, _, _, _ = bs
    spd = arr[s_i, a:b, 2]
    occ = arr[s_i, a:b, 1]
    sl = np.arange(a, b) % 288
    v0, k0 = vm[wk, sl], kp[wk, sl]
    ok = np.isfinite(spd) & (spd > 0.5) & np.isfinite(v0) & (v0 > 15.0)
    dv_masked = np.where(ok, v0 - spd, np.nan)
    ov = np.isfinite(occ) & (occ >= 0.0) & np.isfinite(k0)
    ohi = np.where(ov, occ > np.maximum(k0, 0.08), True)
    cong = ok & (spd < np.minimum(0.75 * v0, 45.0)) & (dv_masked >= 12.0) & (ohi | (spd < 35.0))
    return ok, cong, dv_masked


def extract_issue_time_record_v8(
    arr: np.ndarray,
    prior_bases: dict,
    s0_idx: int,
    s1_idx: int,
    ts: int,
    wk: int,
    lead_slots: int,
) -> dict | None:
    """STRICT ISSUE-TIME FEATURE & ELIGIBILITY EXTRACTOR: reads ONLY `t < ts + lead_slots`!

    FIX I7-05: Checks EVERY valid slot in `[ts, t_issue)` individually so valid congestion at
    slot 50 with missing slot 51 ALWAYS sets `s1_already_cong_before_issue = True` (never False!).
    Also flags `s1_pre_issue_partial_missing` transparently!
    """
    t_issue = ts + lead_slots
    if s1_idx not in prior_bases or ts < 3 or t_issue > arr.shape[1]:
        return None
    # Pre-incident clean check on S1 reads ONLY [ts-3, ts) (15 min = 3 five-min bins!)
    pre = slot_congestion_and_dv(arr, prior_bases, s1_idx, ts - 3, ts, wk)
    if pre is None:
        return None
    ok_pre, cong_pre, _ = pre
    if float(np.mean(ok_pre)) < 0.75 or bool(np.any(cong_pre)):
        return None

    # FIX I7-05: Per-slot pre-issue check over [ts, t_issue) — NO window-completeness coercion!
    early = slot_congestion_and_dv(arr, prior_bases, s1_idx, ts, t_issue, wk)
    if early is None:
        return None
    ok_early, cong_early, _ = early
    s1_already_cong = bool(np.any(cong_early))
    s1_pre_issue_partial_missing = bool((not s1_already_cong) and (not bool(np.all(ok_early))))

    _, _, q_cap, vf, w = prior_bases[s1_idx]
    fp = arr[s1_idx, ts - 3 : ts, 0]
    fpv = fp[np.isfinite(fp) & (fp >= 0)]
    q_in = float(np.mean(fpv)) / 300.0 if len(fpv) else 0.0
    rho0 = min(max(q_in / q_cap, 0.0), 1.3)

    s0_dv, s0_occ, s0_valid = 0.0, 0.0, 0
    if s0_idx in prior_bases:
        vm0 = prior_bases[s0_idx][0]
        sl0 = np.arange(ts, t_issue) % 288
        spd0 = arr[s0_idx, ts:t_issue, 2]
        v0_base = vm0[wk, sl0]
        ok0 = np.isfinite(spd0) & (spd0 > 0.5) & np.isfinite(v0_base) & (v0_base > 15.0)
        if np.any(ok0):
            s0_dv = float(np.nanmax(v0_base[ok0] - spd0[ok0]))
            s0_valid = 1
        occ0 = arr[s0_idx, ts:t_issue, 1]
        ok_o = np.isfinite(occ0) & (occ0 >= 0.0) & (occ0 <= 1.0)
        if np.any(ok_o):
            s0_occ = float(np.nanmax(occ0[ok_o]))

    return {
        "t_issue": t_issue,
        "rho0": rho0,
        "s0_dv": s0_dv,
        "s0_occ": s0_occ,
        "s0_valid": s0_valid,
        "s1_already_cong_before_issue": s1_already_cong,
        "s1_pre_issue_partial_missing": s1_pre_issue_partial_missing,
    }


def evaluate_stopping_time_online_label(
    arr: np.ndarray,
    prior_bases: dict,
    s1_idx: int,
    ts: int,
    tc: int,
    wk: int,
    lead_slots: int,
) -> dict[str, Any]:
    """TRUE STOPPING-TIME ONLINE LABEL MATURATION (Cures F02 / I7-03!).

    Target window for lead `lead_slots`: `[t_issue, ts + 2*ds)` where `t_issue = ts + lead_slots`.
      - Scan slots `s` chronologically from `t_issue` to `ts + 2*ds - 1`:
        * The FIRST valid slot `t_hit` with `cong[t_hit] == True` IMMEDIATELY AND IRREVOCABLY
          matures `obs_online = True, y_online = 1, t_avail_online = t_hit + 1`!
          Subsequent NaNs at `t > t_hit` NEVER revoke this confirmed positive!
      - If NO valid slot triggers congestion inside `[t_issue, ts + 2*ds)`:
        * Once the target window closes at `ts + 2*ds`:
          - If `mean(ok[t_issue : ts + 2*ds]) >= 0.75`: mature `obs_online = True, y_online = 0, t_avail_online = ts + 2*ds`.
          - Else: `obs_online = False, y_online = -1, t_avail_online = -1` (censored/unobservable).
    """
    ds = tc - ts
    t_issue = ts + lead_slots
    t_close = ts + 2 * ds
    if t_close > arr.shape[1] or t_close <= t_issue:
        return {"obs_online": False, "y_online": -1, "t_avail_online": -1, "reason": "horizon_or_empty"}

    res = slot_congestion_and_dv(arr, prior_bases, s1_idx, t_issue, t_close, wk)
    if res is None:
        return {"obs_online": False, "y_online": -1, "t_avail_online": -1, "reason": "no_prior_base"}
    ok_win, cong_win, _ = res

    # Stopping time: first valid congestion hit in [t_issue, t_close)
    hits = np.flatnonzero(cong_win)
    if len(hits) > 0:
        rel_hit = int(hits[0])
        t_hit = t_issue + rel_hit
        return {
            "obs_online": True,
            "y_online": 1,
            "t_avail_online": t_hit + 1,
            "onset_after_issue_slots": rel_hit,
            "reason": "positive_stopping_time_confirmed",
        }

    # No trigger observed before window close: confirm negative ONLY if target window quality >= 75%
    if float(np.mean(ok_win)) >= 0.75:
        return {
            "obs_online": True,
            "y_online": 0,
            "t_avail_online": t_close,
            "onset_after_issue_slots": None,
            "reason": "negative_window_closed_complete",
        }
    return {
        "obs_online": False,
        "y_online": -1,
        "t_avail_online": -1,
        "onset_after_issue_slots": None,
        "reason": "censored_incomplete_no_trigger",
    }


def evaluate_h1_ex_post_v8(
    arr: np.ndarray,
    prior_bases: dict,
    s0_idx: int,
    s1_idx: int,
    l1_m: float,
    ts: int,
    tc: int,
    wk: int,
    rho0: float,
) -> dict[str, Any]:
    """H1 descriptive outcome evaluation with masked `dv` (curing I7-08!) + stopping-time H2 labels."""
    ds = tc - ts
    t_close = ts + 2 * ds
    post_max = max(12, ds)
    b_out = tc + post_max

    lbl10 = evaluate_stopping_time_online_label(arr, prior_bases, s1_idx, ts, tc, wk, lead_slots=2)
    lbl5 = evaluate_stopping_time_online_label(arr, prior_bases, s1_idx, ts, tc, wk, lead_slots=1)

    if b_out > arr.shape[1]:
        return {
            "h1_observable": False,
            "online_10m": lbl10,
            "online_5m": lbl5,
        }

    res_all = slot_congestion_and_dv(arr, prior_bases, s1_idx, ts, b_out, wk)
    if res_all is None:
        return {"h1_observable": False, "online_10m": lbl10, "online_5m": lbl5}
    ok_all, c1, dv1_masked = res_all

    # H1 completeness check over [ts, tc + post_max)
    if float(np.mean(ok_all)) < 0.75:
        h1_obs = False
        prop_dm = sh_n_dm = sh_n_gt = sh_b_dm = rescued_long_fn = 0
        onset_dm = None
    else:
        h1_obs = True
        c1_dm = c1[: 2 * ds]
        dv1_dm = dv1_masked[: 2 * ds]
        nz_dm = np.flatnonzero(c1_dm)
        onset_dm = int(nz_dm[0]) if len(nz_dm) else None
        # FIX I7-08: `dv1_dm` has invalid `0.0` speeds masked to NaN!
        pk_dm = int(np.nanargmax(dv1_dm)) if np.any(np.isfinite(dv1_dm)) else 0
        post_any_dm = bool(np.any(c1_dm[ds:]))
        prop_dm = 1 if onset_dm is not None else 0
        sh_n_dm = 1 if (onset_dm is not None and onset_dm >= ds) else 0
        sh_n_gt = 1 if (onset_dm is not None and onset_dm > ds) else 0
        sh_b_dm = 1 if (prop_dm == 1 and (sh_n_dm == 1 or (pk_dm >= ds and post_any_dm))) else 0
        c1_f60 = c1[: ds + 12]
        nz_f60 = np.flatnonzero(c1_f60)
        onset_f60 = int(nz_f60[0]) if len(nz_f60) else None
        rescued_long_fn = int(onset_dm is not None and onset_f60 is None)

    # Ex-post physical & oracle descriptors (explicitly separated from causal features!)
    _, _, q_cap, vf, w = prior_bases[s1_idx]
    k_crit = q_cap / vf
    k_jam = k_crit + q_cap / w
    q_in = rho0 * q_cap
    q_inc = 0.50 * q_cap
    s0_dv_full = 0.0
    if s0_idx in prior_bases:
        f0 = arr[s0_idx, ts : min(tc, ts + 3), 0]
        f0v = f0[np.isfinite(f0) & (f0 >= 0)]
        if len(f0v):
            q_inc = min(float(np.min(f0v)) / 300.0, q_cap)
        r0 = slot_congestion_and_dv(arr, prior_bases, s0_idx, ts, tc, wk)
        if r0 is not None and float(np.mean(r0[0])) >= 0.75 and np.any(np.isfinite(r0[2])):
            s0_dv_full = float(np.nanmax(r0[2]))

    q_in_e = min(q_in, q_cap * 0.99)
    q_bot = min(q_inc, q_in_e * 0.95)
    k_in = q_in_e / vf
    k_inc = max(k_jam - q_bot / w, k_in + 0.005)
    s_back = max(0.05, min(w * 0.95, (q_in_e - q_bot) / (k_inc - k_in)))
    sow = s_back / w
    phi = (s_back * ds * 300.0) / max(l1_m, 100.0)
    psi = phi / max(1.0 - sow, 0.05)

    return {
        "h1_observable": h1_obs,
        "onset_dm_slot": onset_dm,
        "rescued_long_fn": rescued_long_fn,
        "prop_dm": prop_dm,
        "sh_n_dm": sh_n_dm,
        "sh_n_dm_strict_gt": sh_n_gt,
        "sh_b_dm": sh_b_dm,
        "s0_dv_full": s0_dv_full,
        "sow": sow,
        "phi": phi,
        "psi": psi,
        "online_10m": lbl10,
        "online_5m": lbl5,
    }


# ======================================================================================
# 3. CONFORMAL & STOPPING-TIME ONLINE ACI (WITH ALL-ISSUED SET METRICS + MONTH-END PENDING!)
# ======================================================================================
def summarize_set_distribution_all(inc0: np.ndarray, inc1: np.ndarray) -> dict[str, Any]:
    """Set-size & abstention distribution across ALL issued events (including censored/unobservable, F24!)."""
    n = len(inc0)
    if n == 0:
        return {"n_issued": 0}
    sz = inc0.astype(np.int32) + inc1.astype(np.int32)
    sing_pos = (~inc0) & inc1
    sing_neg = inc0 & (~inc1)
    both = inc0 & inc1
    empty = (~inc0) & (~inc1)
    return {
        "n_issued": int(n),
        "singleton_pos_rate": round(float(np.mean(sing_pos)), 4),
        "singleton_pos_count": int(np.sum(sing_pos)),
        "singleton_neg_rate": round(float(np.mean(sing_neg)), 4),
        "ambiguous_two_label_rate": round(float(np.mean(both)), 4),
        "empty_set_rate": round(float(np.mean(empty)), 4),
        "mean_set_size": round(float(np.mean(sz)), 4),
    }


def summarize_conformal_sets_observable(y: np.ndarray, inc0: np.ndarray, inc1: np.ndarray) -> dict[str, Any]:
    n = len(y)
    if n == 0:
        return {"n_observable": 0}
    pos = y == 1
    neg = y == 0
    covered = np.where(pos, inc1, inc0)
    sz = inc0.astype(np.int32) + inc1.astype(np.int32)
    sing_pos = (~inc0) & inc1
    sing_neg = inc0 & (~inc1)
    both = inc0 & inc1
    empty = (~inc0) & (~inc1)
    n_sp = int(np.sum(sing_pos))
    sp_ppv = float(np.mean(y[sing_pos] == 1)) if n_sp > 0 else None
    pos_cov = float(np.mean(covered[pos])) if np.any(pos) else None
    neg_cov = float(np.mean(covered[neg])) if np.any(neg) else None
    return {
        "n_observable": int(n),
        "n_pos": int(np.sum(pos)),
        "marginal_coverage": round(float(np.mean(covered)), 4),
        "positive_coverage": round(pos_cov, 4) if pos_cov is not None else None,
        "negative_coverage": round(neg_cov, 4) if neg_cov is not None else None,
        "missed_positive_rate": round(1.0 - pos_cov, 4) if pos_cov is not None else None,
        "singleton_pos_rate": round(float(np.mean(sing_pos)), 4),
        "singleton_pos_count": n_sp,
        "singleton_pos_ppv": round(sp_ppv, 4) if sp_ppv is not None else None,
        "singleton_neg_rate": round(float(np.mean(sing_neg)), 4),
        "ambiguous_two_label_rate": round(float(np.mean(both)), 4),
        "empty_set_rate": round(float(np.mean(empty)), 4),
        "mean_set_size": round(float(np.mean(sz)), 4),
    }


def evaluate_static_split_conformal_v8(
    p_cal: np.ndarray,
    y_cal: np.ndarray,
    p_te_all: np.ndarray,
    y_te_all: np.ndarray,
    obs_mask_te: np.ndarray,
    alpha: float = 0.10,
) -> dict:
    s_cal = np.where(y_cal == 1, 1.0 - p_cal, p_cal)
    n_c = len(s_cal)
    q_marg = float(np.quantile(s_cal, min(1.0, math.ceil((n_c + 1) * (1.0 - alpha)) / n_c), method="higher"))
    inc0_m = p_te_all <= q_marg
    inc1_m = (1.0 - p_te_all) <= q_marg

    s0 = p_cal[y_cal == 0]
    s1 = 1.0 - p_cal[y_cal == 1]
    q0 = float(np.quantile(s0, min(1.0, math.ceil((len(s0) + 1) * (1.0 - alpha)) / len(s0)), method="higher"))
    q1 = float(np.quantile(s1, min(1.0, math.ceil((len(s1) + 1) * (1.0 - alpha)) / len(s1)), method="higher"))
    inc0_c = p_te_all <= q0
    inc1_c = (1.0 - p_te_all) <= q1

    om = obs_mask_te.astype(bool)
    return {
        "alpha": alpha,
        "marginal_q_hat": round(q_marg, 4),
        "mondrian_q0_q1": [round(q0, 4), round(q1, 4)],
        "naive_marginal": {
            **summarize_conformal_sets_observable(y_te_all[om], inc0_m[om], inc1_m[om]),
            "all_issued_sets": summarize_set_distribution_all(inc0_m, inc1_m),
        },
        "mondrian_class_conditional": {
            **summarize_conformal_sets_observable(y_te_all[om], inc0_c[om], inc1_c[om]),
            "all_issued_sets": summarize_set_distribution_all(inc0_c, inc1_c),
        },
    }


def run_online_aci_v8(
    p_cal: np.ndarray,
    y_cal: np.ndarray,
    p_te: np.ndarray,
    y_te: np.ndarray,
    t_issue_te: np.ndarray,
    t_avail_te: np.ndarray,
    obs_mask_te: np.ndarray,
    month_end_slot: int,
    alpha: float = 0.10,
    gamma: float = 0.01,
    delayed_feedback: bool = True,
    mondrian: bool = False,
    days_te: np.ndarray | None = None,
) -> dict:
    """Empirical delayed-feedback & class-conditional online ACI extension with true stopping-time labels.

    NOTE (F04): Because thresholds are clipped to `[0.001, 0.999]`, updates are delayed/censored, and
    Mondrian splits by class, this is an empirical delayed-feedback online adaptation (not claiming
    Gibbs & Candes' unprojected immediate-feedback theorem).
    """
    n_all = len(p_te)
    order = np.argsort(t_issue_te, kind="mergesort")
    s_cal_all = np.where(y_cal == 1, 1.0 - p_cal, p_cal)
    s_cal_0 = p_cal[y_cal == 0]
    s_cal_1 = 1.0 - p_cal[y_cal == 1]

    def q_from_alpha(scores: np.ndarray, a_t: float) -> float:
        a_c = min(max(a_t, 1e-4), 1.0 - 1e-4)
        lvl = min(1.0, max(0.0, 1.0 - a_c))
        return float(np.quantile(scores, lvl, method="higher"))

    alpha_t = float(alpha)
    alpha_0, alpha_1 = float(alpha), float(alpha)
    inc0 = np.zeros(n_all, dtype=bool)
    inc1 = np.zeros(n_all, dtype=bool)

    pending_heap: list[tuple[int, int]] = []
    pending_sizes = []
    n_updates_by_last_issue = 0
    pos_delays_min: list[float] = []
    neg_delays_min: list[float] = []
    daily_acc: dict[int, dict[str, float]] = defaultdict(
        lambda: {"n_obs": 0, "cov": 0, "n_pos": 0, "pos_cov": 0, "amb_all": 0, "pend_sum": 0.0, "n_iss": 0, "alpha_end": alpha, "alpha1_end": alpha}
    )

    def apply_update(j: int) -> None:
        nonlocal alpha_t, alpha_0, alpha_1, n_updates_by_last_issue
        yj = int(y_te[j])
        err = 0.0 if ((yj == 1 and inc1[j]) or (yj == 0 and inc0[j])) else 1.0
        if mondrian:
            if yj == 1:
                alpha_1 = min(max(alpha_1 + gamma * (alpha - err), 0.001), 0.999)
            else:
                alpha_0 = min(max(alpha_0 + gamma * (alpha - err), 0.001), 0.999)
        else:
            alpha_t = min(max(alpha_t + gamma * (alpha - err), 0.001), 0.999)
        n_updates_by_last_issue += 1

    for idx in order:
        t_now = int(t_issue_te[idx])
        if delayed_feedback:
            while pending_heap and pending_heap[0][0] <= t_now:
                _, j_done = heapq.heappop(pending_heap)
                apply_update(j_done)
            pending_sizes.append(len(pending_heap))

        if mondrian:
            q0 = q_from_alpha(s_cal_0, alpha_0)
            q1 = q_from_alpha(s_cal_1, alpha_1)
            inc0[idx] = p_te[idx] <= q0
            inc1[idx] = (1.0 - p_te[idx]) <= q1
        else:
            qt = q_from_alpha(s_cal_all, alpha_t)
            inc0[idx] = p_te[idx] <= qt
            inc1[idx] = (1.0 - p_te[idx]) <= qt

        if days_te is not None:
            d_k = int(days_te[idx])
            da = daily_acc[d_k]
            da["n_iss"] += 1
            da["pend_sum"] += float(len(pending_heap))
            if inc0[idx] and inc1[idx]:
                da["amb_all"] += 1
            if bool(obs_mask_te[idx]):
                da["n_obs"] += 1
                yj = int(y_te[idx])
                hit = 1 if ((yj == 1 and inc1[idx]) or (yj == 0 and inc0[idx])) else 0
                da["cov"] += hit
                if yj == 1:
                    da["n_pos"] += 1
                    da["pos_cov"] += hit
            da["alpha_end"] = round(alpha_t, 4)
            da["alpha1_end"] = round(alpha_1, 4)

        if bool(obs_mask_te[idx]):
            t_av = int(t_avail_te[idx])
            delay_min = max(0.0, (t_av - t_now) * 5.0)
            if int(y_te[idx]) == 1:
                pos_delays_min.append(delay_min)
            else:
                neg_delays_min.append(delay_min)
            if delayed_feedback:
                heapq.heappush(pending_heap, (t_av, int(idx)))
            else:
                apply_update(int(idx))

    n_pending_at_last_issue = len(pending_heap)
    # Also compute true pending at month_end_slot (F24!)
    n_pending_at_month_end = sum(1 for t_av, _ in pending_heap if t_av > month_end_slot)

    obs_idx = obs_mask_te.astype(bool)
    res = summarize_conformal_sets_observable(y_te[obs_idx], inc0[obs_idx], inc1[obs_idx])
    res["all_issued_sets"] = summarize_set_distribution_all(inc0, inc1)
    res.update({
        "gamma": gamma,
        "delayed_feedback": delayed_feedback,
        "mondrian": mondrian,
        "n_issued_total": int(n_all),
        "n_updates_before_last_issue": int(n_updates_by_last_issue),
        "n_pending_at_last_issue": int(n_pending_at_last_issue),
        "n_pending_at_month_end": int(n_pending_at_month_end),
        "mean_pending_queue_size": round(float(np.mean(pending_sizes)), 2) if pending_sizes else 0.0,
        "mean_pos_verification_delay_min": round(float(np.mean(pos_delays_min)), 1) if pos_delays_min else None,
        "median_pos_verification_delay_min": round(float(np.median(pos_delays_min)), 1) if pos_delays_min else None,
        "mean_neg_verification_delay_min": round(float(np.mean(neg_delays_min)), 1) if neg_delays_min else None,
        "median_neg_verification_delay_min": round(float(np.median(neg_delays_min)), 1) if neg_delays_min else None,
        "final_alpha_t": round(alpha_t, 5),
        "final_alpha_0": round(alpha_0, 5),
        "final_alpha_1": round(alpha_1, 5),
    })
    if days_te is not None:
        res["daily_trace"] = [
            {
                "day": d,
                "n_issued": int(v["n_iss"]),
                "n_obs": int(v["n_obs"]),
                "marginal_cov": round(v["cov"] / max(1, v["n_obs"]), 4),
                "pos_cov": round(v["pos_cov"] / v["n_pos"], 4) if v["n_pos"] > 0 else None,
                "n_pos": int(v["n_pos"]),
                "ambiguous_rate_all_issued": round(v["amb_all"] / max(1, v["n_iss"]), 4),
                "mean_pending": round(v["pend_sum"] / max(1, v["n_iss"]), 2),
                "alpha_end": v["alpha_end"],
                "alpha1_end": v["alpha1_end"],
            }
            for d, v in sorted(daily_acc.items())
        ]
    return res


def load_ca_corridors(td_dir: Path) -> dict[tuple[str, str], list[dict]]:
    node_order = np.load(td_dir / "node_order.npy", allow_pickle=True)
    id_to_idx = {int(float(str(x).strip())): int(i) for i, x in enumerate(node_order)}
    corrs: dict[tuple[str, str], list[dict]] = defaultdict(list)
    with (td_dir / "sensor_meta_feature.csv").open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        delim = "\t" if sample.count("\t") > sample.count(",") else ","
        for r in csv.DictReader(f, delimiter=delim):
            try:
                sid = int(float((r.get("station_id") or r.get("ID") or "").strip()))
                pm = float((r.get("Abs PM") or r.get("Abs_PM") or r.get("abs_pm") or "").strip())
            except ValueError:
                continue
            if sid not in id_to_idx:
                continue
            fwy = (r.get("Fwy") or r.get("fwy") or "").strip().split(".")[0]
            direc = (r.get("Direction") or r.get("Dir") or r.get("dir") or "").strip().upper()
            stype = (r.get("Type") or "").strip().lower()
            if stype == "mainline" and fwy and direc in ("N", "S", "E", "W"):
                corrs[(fwy, direc)].append({"idx": id_to_idx[sid], "sid": sid, "pm": pm})
    for k in corrs:
        corrs[k].sort(key=lambda x: x["pm"])
    assert len(corrs) >= 50
    return corrs


def extract_ca_month_v8(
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

    all_raw_inc_by_corr: dict[tuple[str, str], list[tuple[int, int, float]]] = defaultdict(list)
    incs_elig = []
    n_all_raw_month = 0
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
            fwy = (r.get("Fwy") or "").strip().split(".")[0]
            direc = (r.get("Freeway_direction") or "").strip().upper()
            if not fwy or direc not in ("N", "S", "E", "W"):
                continue
            ts = (dd - 1) * 288 + (hh * 60 + mi) // 5
            ds_raw = max(1, int(round(max(0.0, dur) / 5.0)))
            n_all_raw_month += 1
            all_raw_inc_by_corr[(fwy, direc)].append((ts, ts + ds_raw, pm))

            if not (10.0 <= dur <= 240.0):
                continue
            ds = max(2, int(round(dur / 5.0)))
            tc = ts + ds
            if ts < 6 or tc + max(12, ds) + 2 >= n_t:
                continue
            incs_elig.append({
                "t_start": ts, "t_clear": tc, "dur_min": dur, "dur_slots": ds,
                "fwy": fwy, "dir": direc, "pm": pm, "day": dd,
                "dow": datetime(year, month, dd).weekday(), "hour": hh,
                "type": (r.get("Type") or "Unknown").strip(),
            })

    mothers = union_find_cluster_incidents(incs_elig, year, month, n_t)

    def find_chain(st_list: list[dict], pm: float, direc: str) -> list[tuple[dict, float]]:
        ups = []
        if direc in ("N", "E"):
            for st in reversed(st_list):
                d = pm - st["pm"]
                if d < 0.03:
                    continue
                if d > 10.0:
                    break
                ups.append((st, d * MILE_TO_M))
        else:
            for st in st_list:
                d = st["pm"] - pm
                if d < 0.03:
                    continue
                if d > 10.0:
                    break
                ups.append((st, d * MILE_TO_M))
        ch: list[tuple[dict, float]] = []
        for st, dm in ups:
            if not ch:
                if dm <= 2400.0:
                    ch.append((st, dm))
            elif dm - ch[-1][1] >= 350.0:
                ch.append((st, dm))
                if len(ch) >= 4:
                    break
        return ch

    m_chains, needed = [], set()
    for m in mothers:
        ch = find_chain(corridors.get((m["fwy"], m["dir"]), []), m["pm"], m["dir"])
        if len(ch) < 2 or ch[1][1] > 6500.0:
            continue
        m_chains.append((m, ch))
        for st, _ in ch:
            needed.add(st["idx"])

    raw_p = np.load(td_dir / prior_npy_name, mmap_mode="r")
    arr_p = np.empty((raw_p.shape[0], raw_p.shape[1], 3), dtype=np.float32)
    arr_p[:, :, 0] = raw_p[:, :, flw_c]
    arr_p[:, :, 1] = raw_p[:, :, occ_c]
    arr_p[:, :, 2] = raw_p[:, :, spd_c]
    prior_bases = build_strict_prior_baselines(arr_p, prior_year, prior_month, needed)
    del arr_p

    def eval_record(m: dict, ch: list[tuple[dict, float]], ts: int, tc: int, wk: int) -> dict | None:
        s0, _ = ch[0]
        s1, l1 = ch[1]
        cf5 = extract_issue_time_record_v8(arr, prior_bases, s0["idx"], s1["idx"], ts, wk, lead_slots=1)
        cf10 = extract_issue_time_record_v8(arr, prior_bases, s0["idx"], s1["idx"], ts, wk, lead_slots=2)
        if cf5 is None or cf10 is None:
            return None
        out = evaluate_h1_ex_post_v8(arr, prior_bases, s0["idx"], s1["idx"], l1, ts, tc, wk, cf10["rho0"])
        return {
            "cid": m["cluster_id"], "day": m["day"], "ts": ts, "tc": tc,
            "dur_slots": tc - ts, "dur_min": (tc - ts) * 5.0,
            "type": m["type"], "l1_m": l1, "hour": m["hour"], "wk": wk,
            "rho0": cf10["rho0"],
            "s0_dv_5m": cf5["s0_dv"], "s0_occ_5m": cf5["s0_occ"],
            "s1_early_5m": cf5["s1_already_cong_before_issue"],
            "s1_partial_miss_5m": cf5["s1_pre_issue_partial_missing"],
            "s0_dv_10m": cf10["s0_dv"], "s0_occ_10m": cf10["s0_occ"],
            "s1_early_10m": cf10["s1_already_cong_before_issue"],
            "s1_partial_miss_10m": cf10["s1_pre_issue_partial_missing"],
            "t_issue_5m": cf5["t_issue"], "t_issue_10m": cf10["t_issue"],
            **out,
        }

    reals_all_issued: list[dict] = []
    plcs_obs: list[dict] = []
    matched_reals_obs: list[dict] = []

    for m, ch in m_chains:
        wk = 1 if m["dow"] >= 5 else 0
        r = eval_record(m, ch, m["t_start"], m["t_clear"], wk)
        if r is None:
            continue
        reals_all_issued.append(r)
        if not r["h1_observable"]:
            continue
        c_incs = all_raw_inc_by_corr.get((m["fwy"], m["dir"]), [])
        ds = m["dur_slots"]
        for sh in (-7, 7, -14, 14):
            pts = m["t_start"] + sh * 288
            ptc = pts + ds
            if pts < 6 or ptc + max(12, ds) + 2 >= n_t:
                continue
            if any(abs(ipm - m["pm"]) <= 3.0 and not (itc < pts - 12 or its > ptc + max(12, ds)) for its, itc, ipm in c_incs):
                continue
            pr = eval_record(m, ch, pts, ptc, wk)
            if pr is not None and pr["h1_observable"]:
                plcs_obs.append(pr)
                matched_reals_obs.append(r)
                break

    del arr
    return {
        "month": f"{year}-{month:02d}",
        "month_end_slot": int(n_t),
        "prior_baseline_month": f"{prior_year}-{prior_month:02d}",
        "n_all_raw_month_incidents_for_exclusion": n_all_raw_month,
        "reals_all_issued": reals_all_issued,
        "plcs_obs": plcs_obs,
        "matched_reals_obs": matched_reals_obs,
    }


def summarize_h1_month_v8(reals_all: list[dict], plcs: list[dict], matched_reals: list[dict]) -> dict:
    obs_reals = [r for r in reals_all if r["h1_observable"]]
    n_iss, n_obs = len(reals_all), len(obs_reals)
    n_unobs = n_iss - n_obs

    def stats(rs: list[dict]) -> dict:
        n = len(rs)
        if n == 0:
            return {"n": 0}
        prop = sum(r["prop_dm"] for r in rs)
        sh_b = sum(r["sh_b_dm"] for r in rs)
        sh_n = sum(r["sh_n_dm"] for r in rs)
        sh_ngt = sum(r["sh_n_dm_strict_gt"] for r in rs)
        rescued = sum(r["rescued_long_fn"] for r in rs)
        wedges = {}
        for wn, pred in (
            ("subcritical", lambda r: r["psi"] < 1.0),
            ("shadow_wedge", lambda r: r["psi"] >= 1.0 and r["phi"] < 1.0),
            ("supercritical", lambda r: r["phi"] >= 1.0),
        ):
            sub = [r for r in rs if pred(r)]
            sp = [r for r in sub if r["prop_dm"] == 1]
            wedges[wn] = {
                "n": len(sub), "n_prop": len(sp),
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
        "issue_time_observability": {
            "n_issued": n_iss, "n_observable": n_obs, "n_unobservable": n_unobs,
            "unobservable_pct": round(100.0 * n_unobs / max(1, n_iss), 2),
        },
        "full_real_observable": stats(obs_reals),
        "matched_real_only": stats(matched_reals),
        "placebo_all_raw_excluded": stats(plcs),
    }


def build_feature_bundle_v8(recs_all_issued: list[dict], lead_min: int) -> dict:
    """Build issue-time eligible cohort & stopping-time online labels (curing I7-03 & I7-05!)."""
    early_key = "s1_early_5m" if lead_min == 5 else "s1_early_10m"
    miss_key = "s1_partial_miss_5m" if lead_min == 5 else "s1_partial_miss_10m"
    dv_key = "s0_dv_5m" if lead_min == 5 else "s0_dv_10m"
    occ_key = "s0_occ_5m" if lead_min == 5 else "s0_occ_10m"
    t_iss_key = "t_issue_5m" if lead_min == 5 else "t_issue_10m"
    lbl_key = "online_5m" if lead_min == 5 else "online_10m"

    # Issue-time eligibility depends ONLY on t < t_issue!
    n_excluded_early_cong = sum(1 for r in recs_all_issued if r[early_key])
    filt = [r for r in recs_all_issued if not r[early_key]]
    n_partial_miss_retained = sum(1 for r in filt if r[miss_key])
    order = np.argsort([r[t_iss_key] for r in filt], kind="mergesort")
    filt = [filt[i] for i in order]

    # True stopping-time online maturation labels!
    obs_mask = np.array([bool(r[lbl_key]["obs_online"]) for r in filt], dtype=bool)
    y = np.array([int(r[lbl_key]["y_online"]) if r[lbl_key]["obs_online"] else 0 for r in filt], dtype=np.int64)
    t_avail = np.array([int(r[lbl_key]["t_avail_online"]) for r in filt], dtype=np.int64)
    t_issue = np.array([int(r[t_iss_key]) for r in filt], dtype=np.int64)
    days_arr = np.array([int(r["day"]) for r in filt], dtype=np.int64)
    # Count how many stopping-time positives were rescued vs v7 full-window completeness gating!
    n_pos_rescued_by_stopping_time = sum(
        1 for r in filt if r[lbl_key]["obs_online"] and r[lbl_key]["y_online"] == 1 and (not r["h1_observable"])
    )

    X0 = np.array([[r["l1_m"] / 1000.0, math.sin(2 * math.pi * r["hour"] / 24.0), math.cos(2 * math.pi * r["hour"] / 24.0), r["wk"]] for r in filt], dtype=np.float64)
    X1 = np.hstack([X0, np.array([[r["rho0"]] for r in filt], dtype=np.float64)])
    X2 = np.hstack([X1, np.array([[r[dv_key], r[occ_key]] for r in filt], dtype=np.float64)])
    toh = np.array([[1.0 if r["type"] == tp else 0.0 for tp in TOP_TYPES] for r in filt], dtype=np.float64)
    X3 = np.hstack([X2, toh])
    X4a = np.hstack([X3, np.array([[r["dur_min"] / 60.0] for r in filt], dtype=np.float64)])
    X4b = np.hstack([X4a, np.array([[r.get("s0_dv_full", 0.0)] for r in filt], dtype=np.float64)])
    X4c = np.hstack([X4b, np.array([[min(r.get("psi", 0.0), 10.0), r.get("sow", 0.0)] for r in filt], dtype=np.float64)])

    return {
        "n_issued": len(filt),
        "n_excluded_early_cong_before_issue": int(n_excluded_early_cong),
        "n_pre_issue_partial_missing_retained": int(n_partial_miss_retained),
        "n_observable_stopping_time": int(np.sum(obs_mask)),
        "n_censored_unobservable": int(np.sum(~obs_mask)),
        "unobservable_pct": round(100.0 * float(np.mean(~obs_mask)), 2) if len(filt) else 0.0,
        "n_pos_rescued_from_future_nan_by_stopping_time": int(n_pos_rescued_by_stopping_time),
        "obs_mask": obs_mask,
        "days": days_arr,
        "y": y,
        "t_issue": t_issue,
        "t_avail": t_avail,
        "features": {
            "Info-0_geom_clock": X0,
            "Info-1_pre_volume": X1,
            "Info-2_realtime_detector_only": X2,
            "Info-3_plus_archived_type": X3,
            "Info-4a_hindsight_plus_dur": X4a,
            "Info-4b_hindsight_plus_full_sev": X4b,
            "Info-4c_hindsight_plus_wave": X4c,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--td-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0/traffident_xtraffic/range_extracted")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    td_dir = Path(args.td_dir)
    corridors = load_ca_corridors(td_dir)
    ch_order = infer_frozen_channel_order(td_dir / "2023_p04.npy")

    month_specs = [
        ("2023-05", 2023, 5, "2023_p05.npy", 2023, 4, "2023_p04.npy", "incidents_y2023.csv", "fixed_train"),
        ("2023-10", 2023, 10, "2023_p10.npy", 2023, 9, "2023_p09.npy", "incidents_y2023.csv", "fixed_calibration"),
        ("2024-05", 2024, 5, "2024_p05.npy", 2024, 4, "2024_p04.npy", "incidents_y2024.csv", "temporal_eval_1"),
        ("2024-10", 2024, 10, "2024_p10.npy", 2024, 9, "2024_p09.npy", "incidents_y2024.csv", "temporal_eval_2"),
        ("2024-11", 2024, 11, "2024_p11.npy", 2024, 10, "2024_p10.npy", "incidents_y2024.csv", "prospective_confirmation_2024_11"),
    ]

    extracted = {}
    h1_months = {}
    with ProcessPoolExecutor(max_workers=5) as ex:
        futs = {
            mkey: (role, ex.submit(extract_ca_month_v8, td_dir, corridors, yr, mo, npy, pyr, pmo, pnpy, incf, ch_order))
            for mkey, yr, mo, npy, pyr, pmo, pnpy, incf, role in month_specs
        }
        for mkey, *_ in month_specs:
            role, fut = futs[mkey]
            ext = fut.result()
            extracted[mkey] = ext
            h1_m = summarize_h1_month_v8(ext["reals_all_issued"], ext["plcs_obs"], ext["matched_reals_obs"])
            h1_m["role"] = role
            h1_m["prior_baseline_month"] = ext["prior_baseline_month"]
            h1_m["n_all_raw_month_incidents_for_exclusion"] = ext["n_all_raw_month_incidents_for_exclusion"]
            h1_months[mkey] = h1_m

    h2_out: dict[str, Any] = {}
    for lead_min in (10, 5):
        bundles = {mk: build_feature_bundle_v8(extracted[mk]["reals_all_issued"], lead_min) for mk in extracted}
        b_tr = bundles["2023-05"]
        b_cal = bundles["2023-10"]
        tr_obs = b_tr["obs_mask"]
        cal_obs = b_cal["obs_mask"]

        ladder_out: dict[str, Any] = {}
        for rung in (
            "Info-0_geom_clock",
            "Info-1_pre_volume",
            "Info-2_realtime_detector_only",
            "Info-3_plus_archived_type",
            "Info-4a_hindsight_plus_dur",
            "Info-4b_hindsight_plus_full_sev",
            "Info-4c_hindsight_plus_wave",
        ):
            Xtr, ytr = b_tr["features"][rung][tr_obs], b_tr["y"][tr_obs]
            sc = StandardScaler().fit(Xtr)
            lr = LogisticRegression(max_iter=1000, C=1.0, solver="lbfgs", random_state=42).fit(sc.transform(Xtr), ytr)
            hgb = HistGradientBoostingClassifier(max_iter=120, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=50, random_state=42).fit(Xtr, ytr)

            rung_res: dict[str, Any] = {"lr_lbfgs_n_iter": int(lr.n_iter_[0]), "hgb_n_iter": int(hgb.n_iter_), "by_eval_month": {}}
            for em in ("2024-05", "2024-10", "2024-11"):
                be = bundles[em]
                om = be["obs_mask"]
                Xe_all, ye_all = be["features"][rung], be["y"]
                p_lr_all = lr.predict_proba(sc.transform(Xe_all))[:, 1]
                p_hgb_all = hgb.predict_proba(Xe_all)[:, 1]
                y_neg_fill = np.where(om, ye_all, 0)
                y_pos_fill = np.where(om, ye_all, 1)
                # FIX F01: EXACT O(n log n) sharp partial-identification AUROC bounds!
                sharp_hgb = compute_sharp_auroc_bounds(ye_all, om, p_hgb_all)
                sharp_lr = compute_sharp_auroc_bounds(ye_all, om, p_lr_all)
                rung_res["by_eval_month"][em] = {
                    "n_issued": be["n_issued"],
                    "n_observable": be["n_observable_stopping_time"],
                    "n_censored": be["n_censored_unobservable"],
                    "unobservable_pct": be["unobservable_pct"],
                    "n_pos_rescued_by_stopping_time": be["n_pos_rescued_from_future_nan_by_stopping_time"],
                    "pos_rate_observable": round(float(np.mean(ye_all[om])), 4),
                    "pos_rate_sharp_bounds": [round(float(np.mean(y_neg_fill)), 4), round(float(np.mean(y_pos_fill)), 4)],
                    "lr_auroc_observable": compute_auroc(ye_all[om], p_lr_all[om]),
                    "lr_auroc_sharp_bounds": [sharp_lr["sharp_min"], sharp_lr["sharp_max"]],
                    "lr_ece_observable": compute_ece(ye_all[om], p_lr_all[om]),
                    "hgb_auroc_observable": compute_auroc(ye_all[om], p_hgb_all[om]),
                    "hgb_auroc_sharp_bounds": [sharp_hgb["sharp_min"], sharp_hgb["sharp_max"]],
                    "hgb_auroc_sharp_detail": sharp_hgb,
                    "hgb_ece_observable": compute_ece(ye_all[om], p_hgb_all[om]),
                    "hgb_brier_observable": compute_brier(ye_all[om], p_hgb_all[om]),
                }
            ladder_out[rung] = rung_res

        conformal_out: dict[str, Any] = {}
        opt_diagnostics: dict[str, Any] = {}
        if lead_min == 10:
            for primary_rung in ("Info-2_realtime_detector_only", "Info-3_plus_archived_type"):
                Xtr, ytr = b_tr["features"][primary_rung][tr_obs], b_tr["y"][tr_obs]
                Xcal, ycal = b_cal["features"][primary_rung][cal_obs], b_cal["y"][cal_obs]
                hgb = HistGradientBoostingClassifier(max_iter=120, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=50, random_state=42).fit(Xtr, ytr)
                p_cal = hgb.predict_proba(Xcal)[:, 1]

                if primary_rung == "Info-3_plus_archived_type":
                    sc = StandardScaler().fit(Xtr)
                    Xtr_s = sc.transform(Xtr)
                    b10, b11 = bundles["2024-10"], bundles["2024-11"]
                    Xval10_s, yval10 = sc.transform(b10["features"][primary_rung][b10["obs_mask"]]), b10["y"][b10["obs_mask"]]
                    Xval11_s, yval11 = sc.transform(b11["features"][primary_rung][b11["obs_mask"]]), b11["y"][b11["obs_mask"]]
                    mlp = MLPClassifier(hidden_layer_sizes=(48, 24), max_iter=1, warm_start=True, alpha=1e-3, random_state=42)
                    mlp_trace = []
                    for ep in range(1, 31):
                        mlp.fit(Xtr_s, ytr)
                        if ep in (1, 2, 5, 10, 15, 20, 25, 30):
                            pv10 = mlp.predict_proba(Xval10_s)[:, 1]
                            mlp_trace.append({
                                "epoch": ep, "n_iter_total": int(mlp.n_iter_),
                                "val_2024_10_auroc": compute_auroc(yval10, pv10),
                                "val_2024_10_logloss": compute_logloss(yval10, pv10),
                            })
                    hgb_trace = []
                    for it_i, probs in enumerate(hgb.staged_predict_proba(b10["features"][primary_rung][b10["obs_mask"]]), start=1):
                        if it_i in (1, 5, 10, 20, 40, 60, 80, 100, 120):
                            hgb_trace.append({
                                "iter": it_i,
                                "val_2024_10_auroc": compute_auroc(yval10, probs[:, 1]),
                                "val_2024_10_logloss": compute_logloss(yval10, probs[:, 1]),
                            })
                    opt_diagnostics = {
                        "mlp_exact_30_epochs_2024_10_auroc": compute_auroc(yval10, mlp.predict_proba(Xval10_s)[:, 1]),
                        "mlp_exact_30_epochs_2024_11_auroc": compute_auroc(yval11, mlp.predict_proba(Xval11_s)[:, 1]),
                        "mlp_trace_exact_epochs": mlp_trace,
                        "hgb_staged_trace_exact_model": hgb_trace,
                    }

                conformal_out[primary_rung] = {}
                for em in ("2024-10", "2024-11"):
                    be = bundles[em]
                    om = be["obs_mask"]
                    me_slot = int(extracted[em]["month_end_slot"])
                    p_all = hgb.predict_proba(be["features"][primary_rung])[:, 1]
                    y_all = be["y"]

                    frontier = []
                    for a_val in (0.05, 0.10, 0.15, 0.20):
                        st_a = evaluate_static_split_conformal_v8(p_cal, ycal, p_all, y_all, om, alpha=a_val)
                        dm_a = run_online_aci_v8(
                            p_cal, ycal, p_all, y_all, be["t_issue"], be["t_avail"], om,
                            month_end_slot=me_slot, alpha=a_val, gamma=0.01, delayed_feedback=True, mondrian=True,
                        )
                        frontier.append({
                            "alpha": a_val,
                            "target_coverage": round(1.0 - a_val, 2),
                            "static_mondrian": st_a["mondrian_class_conditional"],
                            "delayed_aci_mondrian": dm_a,
                        })

                    bins_rel = []
                    edges = np.quantile(p_all[om], np.linspace(0.0, 1.0, 11))
                    for bi in range(10):
                        lo, hi = edges[bi], edges[bi + 1]
                        m_b = (p_all[om] >= lo) & (p_all[om] <= hi if bi == 9 else p_all[om] < hi)
                        if int(np.sum(m_b)) > 0:
                            bins_rel.append({
                                "bin": bi + 1, "n": int(np.sum(m_b)),
                                "mean_pred": round(float(np.mean(p_all[om][m_b])), 4),
                                "emp_rate": round(float(np.mean(y_all[om][m_b])), 4),
                            })

                    conformal_out[primary_rung][em] = {
                        "static_split_conformal": evaluate_static_split_conformal_v8(p_cal, ycal, p_all, y_all, om, alpha=0.10),
                        "online_aci_delayed_marginal": run_online_aci_v8(
                            p_cal, ycal, p_all, y_all, be["t_issue"], be["t_avail"], om,
                            month_end_slot=me_slot, alpha=0.10, gamma=0.01, delayed_feedback=True, mondrian=False, days_te=be["days"],
                        ),
                        "online_aci_delayed_mondrian": run_online_aci_v8(
                            p_cal, ycal, p_all, y_all, be["t_issue"], be["t_avail"], om,
                            month_end_slot=me_slot, alpha=0.10, gamma=0.01, delayed_feedback=True, mondrian=True, days_te=be["days"],
                        ),
                        "online_aci_immediate_oracle_marginal": run_online_aci_v8(
                            p_cal, ycal, p_all, y_all, be["t_issue"], be["t_avail"], om,
                            month_end_slot=me_slot, alpha=0.10, gamma=0.01, delayed_feedback=False, mondrian=False, days_te=be["days"],
                        ),
                        "online_aci_immediate_oracle_mondrian": run_online_aci_v8(
                            p_cal, ycal, p_all, y_all, be["t_issue"], be["t_avail"], om,
                            month_end_slot=me_slot, alpha=0.10, gamma=0.01, delayed_feedback=False, mondrian=True, days_te=be["days"],
                        ),
                        "operational_reliability_abstention_frontier": frontier,
                        "calibration_reliability_deciles": bins_rel,
                    }

        h2_out[f"lead_{lead_min}m"] = {
            "cohort_audit_2024_11": {
                "n_issued": bundles["2024-11"]["n_issued"],
                "n_excluded_early_cong_before_issue": bundles["2024-11"]["n_excluded_early_cong_before_issue"],
                "n_pre_issue_partial_missing_retained": bundles["2024-11"]["n_pre_issue_partial_missing_retained"],
                "n_observable_stopping_time": bundles["2024-11"]["n_observable_stopping_time"],
                "n_censored_unobservable": bundles["2024-11"]["n_censored_unobservable"],
                "n_pos_rescued_from_future_nan_by_stopping_time": bundles["2024-11"]["n_pos_rescued_from_future_nan_by_stopping_time"],
            },
            "ladder": ladder_out,
            "conformal_and_delayed_aci": conformal_out,
            "exact_final_model_diagnostics": opt_diagnostics,
        }

    # 2D pooled descriptive phase grid for Fig. 2
    all_obs_r = [r for mk in extracted for r in extracted[mk]["matched_reals_obs"]]
    all_obs_p = [r for mk in extracted for r in extracted[mk]["plcs_obs"]]
    phi_edges = [0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 3.0, 100.0]
    sow_edges = [0.0, 0.2, 0.35, 0.5, 0.7, 1.01]
    phase_grid_2d = []
    for i in range(len(phi_edges) - 1):
        for j in range(len(sow_edges) - 1):
            pr = [r for r in all_obs_r if phi_edges[i] <= r["phi"] < phi_edges[i + 1] and sow_edges[j] <= r["sow"] < sow_edges[j + 1]]
            pp = [r for r in all_obs_p if phi_edges[i] <= r["phi"] < phi_edges[i + 1] and sow_edges[j] <= r["sow"] < sow_edges[j + 1]]
            nr, np_ = len(pr), len(pp)
            if nr >= 15 and np_ >= 15:
                rr = sum(r["sh_b_dm"] for r in pr) / nr
                rp = sum(r["sh_b_dm"] for r in pp) / np_
                phase_grid_2d.append({
                    "phi_bin": [phi_edges[i], phi_edges[i + 1]],
                    "sow_bin": [sow_edges[j], sow_edges[j + 1]],
                    "n_real": nr, "n_placebo": np_,
                    "real_sh_b": round(rr, 4), "placebo_sh_b": round(rp, 4),
                    "excess_ratio": round(rr / max(1e-4, rp), 3),
                })

    summary = {
        "stage": "V8_2_ca_stopping_time_delayed_aci_and_exact_sharp_auroc_bounds",
        "split_protocol": "fixed_chronological_replay (train=2023-05, cal=2023-10, eval=2024-05/10/11; archived incident catalog)",
        "pre_incident_clean_window_min": 15,
        "frozen_channel_order_from_2023_p04": list(ch_order),
        "aci_gamma_code_value": 0.01,
        "h1_by_month": h1_months,
        "h1_pooled_5m_phase_grid_2d": phase_grid_2d,
        "h2_prospective": h2_out,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    i2_11 = h2_out["lead_10m"]["ladder"]["Info-2_realtime_detector_only"]["by_eval_month"]["2024-11"]
    aci_11 = h2_out["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]["online_aci_delayed_mondrian"]
    print(json.dumps({
        "ok": True,
        "elapsed_s": summary["elapsed_s"],
        "i2_2024_11_auroc": i2_11["hgb_auroc_observable"],
        "i2_2024_11_sharp_bounds": i2_11["hgb_auroc_sharp_bounds"],
        "aci_2024_11_cov": aci_11["marginal_coverage"],
        "aci_2024_11_pos_cov": aci_11["positive_coverage"],
        "aci_2024_11_amb_all": aci_11["all_issued_sets"]["ambiguous_two_label_rate"],
        "aci_2024_11_pend_last_vs_mend": [aci_11["n_pending_at_last_issue"], aci_11["n_pending_at_month_end"]],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
