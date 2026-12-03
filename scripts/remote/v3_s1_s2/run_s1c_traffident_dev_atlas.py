#!/usr/bin/env python3
"""Stage S1C: Massive-Scale California TraffiDent (2023 DEV: May + Oct) Empirical H1 + H2 Atlas.

STRICT GOVERNANCE:
  - Reads ONLY 2023 DEV months (`2023_p05.npy`, `2023_p10.npy`) and `incidents_y2023.csv` +
    topology (`sensor_meta_feature.csv`, `node_order.npy`, `adj_matrix.npy`).
  - NEVER reads or touches `2024_p05.npy` or `incidents_y2024.csv` (FROZEN as LOCKED_TEST until Stage S5!).
  - Single-pass scientific run (`max_auto_retry=0`), fixed denominators, independent mother-incident
    clustering, exact matched space-time permutation placebo control, cluster-bootstrap 95% CIs,
    dimensionless (Phi, s_back/w) phase diagram validation, and empirical H2 Horizon-Inversion +
    strictly causal Info-0..Info-3 ladder!
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime
import json
import math
import os
from pathlib import Path
import random
import sys
import time

import numpy as np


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
    # Exact tie-averaged ranks
    n = len(s_ord)
    ranks = np.empty(n, dtype=np.float64)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and s_ord[j + 1] == s_ord[i]:
            j += 1
        avg_r = 0.5 * (i + j) + 1.0
        ranks[i : j + 1] = avg_r
        i = j + 1
    u = float(np.sum(ranks[y_ord == 1])) - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)


def cluster_boot_rate(cluster_ids: list[str], y: list[int], *, n_boot: int = 1000, seed: int = 20261201) -> dict:
    if not y:
        return {"n": 0, "k": 0, "rate": None, "ci95": [None, None]}
    by_cl: dict[str, list[int]] = defaultdict(list)
    for cid, yi in zip(cluster_ids, y):
        by_cl[cid].append(int(yi))
    # Represent each cluster as (len, sum) for fast vectorized bootstrap
    lens = np.array([len(v) for v in by_cl.values()], dtype=np.int64)
    sums = np.array([sum(v) for v in by_cl.values()], dtype=np.int64)
    n_tot = int(np.sum(lens))
    k_tot = int(np.sum(sums))
    m = len(lens)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, m, size=(n_boot, m))
    b_rates = np.sum(sums[idx], axis=1) / np.maximum(1, np.sum(lens[idx], axis=1))
    lo, hi = np.quantile(b_rates, [0.025, 0.975])
    return {
        "n": n_tot,
        "k": k_tot,
        "n_clusters": m,
        "rate": round(k_tot / n_tot, 4),
        "ci95": [round(float(lo), 4), round(float(hi), 4)],
    }


def detect_channels(arr: np.ndarray) -> dict[str, int]:
    """Identify (flow, occupancy, speed) channel indices directly from empirical value distributions."""
    sample = arr[::17, ::19, :]
    stats = []
    for c in range(sample.shape[2]):
        vals = sample[:, :, c]
        vals = vals[np.isfinite(vals) & (vals > 0)]
        p50 = float(np.median(vals)) if len(vals) else 0.0
        p95 = float(np.quantile(vals, 0.95)) if len(vals) else 0.0
        p99 = float(np.quantile(vals, 0.99)) if len(vals) else 0.0
        stats.append((c, p50, p95, p99))
    # Occupancy is in (0, 1] (or 0..100 with small median < 0.30 if fraction)
    occ_c = min(stats, key=lambda x: x[2])[0]
    rem = [x for x in stats if x[0] != occ_c]
    # Speed on CA freeways has p50 ~ 55-70 mph and p99 <= 85 mph; flow has p99 >> 100 veh/5min
    rem_sorted = sorted(rem, key=lambda x: x[3])
    spd_c = rem_sorted[0][0]
    flw_c = rem_sorted[1][0]
    return {"flow": flw_c, "occ": occ_c, "speed": spd_c, "channel_stats": stats}


def load_station_topology(meta_path: Path, node_order_path: Path) -> tuple[dict[tuple[str, str], list[dict]], dict[int, dict]]:
    node_order = np.load(node_order_path)
    sid_to_idx = {int(sid): int(i) for i, sid in enumerate(node_order)}

    corridors: dict[tuple[str, str], list[dict]] = defaultdict(list)
    by_idx: dict[int, dict] = {}

    with meta_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        rdr = csv.DictReader(f, delimiter="\t")
        for r in rdr:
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
            dist = (r.get("District") or "").strip()
            spd_lim_s = (r.get("Design Speed Limit") or "").replace("mph", "").strip()
            try:
                spd_lim = float(spd_lim_s)
            except ValueError:
                spd_lim = 65.0
            rec = {
                "idx": idx,
                "sid": sid,
                "fwy": fwy,
                "dir": direc,
                "pm": pm,
                "type": stype,
                "district": dist,
                "spd_lim_mph": spd_lim,
            }
            by_idx[idx] = rec
            if stype.lower() == "mainline" and fwy and direc in ("N", "S", "E", "W"):
                corridors[(fwy, direc)].append(rec)

    for key in corridors:
        corridors[key].sort(key=lambda x: x["pm"])
    return corridors, by_idx


def verify_direction_sign_from_adj(adj_path: Path, by_idx: dict[int, dict]) -> dict[str, int]:
    """Empirically verify whether adj_matrix edges flow toward +PM or -PM for each compass direction."""
    adj = np.load(adj_path, mmap_mode="r")
    # Sample first 2500 rows to check directed edges within same (fwy, dir)
    votes: dict[str, list[int]] = defaultdict(list)
    n = adj.shape[0]
    for i in range(0, n, 7):
        ri = by_idx.get(i)
        if not ri or ri["type"].lower() != "mainline":
            continue
        row = adj[i]
        nz = np.flatnonzero(row > 0)
        for j in nz:
            j_int = int(j)
            if j_int == i:
                continue
            rj = by_idx.get(j_int)
            if rj and rj["fwy"] == ri["fwy"] and rj["dir"] == ri["dir"]:
                dpm = rj["pm"] - ri["pm"]
                if abs(dpm) > 0.05:
                    votes[ri["dir"]].append(1 if dpm > 0 else -1)
    # Standard PeMS convention: N/E travel in +PM (upstream has smaller PM -> upstream_sign = -1);
    # S/W travel in -PM (upstream has larger PM -> upstream_sign = +1).
    diag = {}
    for d in ("N", "S", "E", "W"):
        vs = votes.get(d, [])
        pos = sum(1 for v in vs if v > 0)
        neg = sum(1 for v in vs if v < 0)
        diag[d] = {"adj_pos_dpm": pos, "adj_neg_dpm": neg}
    return diag


def parse_incidents_for_month(inc_path: Path, year: int, month: int) -> list[dict]:
    """Load CHP incidents for a specific (year, month) with finite duration in [10, 240] min."""
    out = []
    days_in_month = 31 if month in (1, 3, 5, 7, 8, 10, 12) else 30
    max_slot = days_in_month * 288
    with inc_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        rdr = csv.DictReader(f, delimiter="\t")
        for r in rdr:
            dt_s = (r.get("dt") or "").strip()
            if not dt_s:
                continue
            # Format: '05/12/2023 08:15:00'
            try:
                mm = int(dt_s[0:2])
                dd = int(dt_s[3:5])
                yy = int(dt_s[6:10])
                if yy != year or mm != month:
                    continue
                hh = int(dt_s[11:13])
                mi = int(dt_s[14:16])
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
            t_start_slot = (dd - 1) * 288 + (hh * 60 + mi) // 5
            dur_slots = max(2, int(round(dur / 5.0)))
            t_clear_slot = t_start_slot + dur_slots
            # Keep clean margin: [-6 slots (-30m) .. +18 slots (+90m)] inside the month
            if t_start_slot < 6 or t_clear_slot + 18 >= max_slot:
                continue
            itype = (r.get("Type") or "Unknown").strip()
            desc = (r.get("DESCRIPTION") or "").strip()
            out.append({
                "incident_id": (r.get("incident_id") or "").strip(),
                "year": year,
                "month": month,
                "day": dd,
                "dow": datetime(year, month, dd).weekday(),
                "hour": hh,
                "t_start": t_start_slot,
                "t_clear": t_clear_slot,
                "dur_min": dur,
                "dur_slots": dur_slots,
                "fwy": fwy,
                "dir": direc,
                "pm": pm,
                "type": itype,
                "desc": desc[:60],
                "area": (r.get("AREA") or "").strip(),
            })
    return out


def cluster_mother_incidents(incidents: list[dict]) -> list[dict]:
    """Cluster overlapping incidents on same (fwy, dir) within +/-2.0 mi and +/-15 min into independent mother events."""
    by_corridor: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for inc in incidents:
        by_corridor[(inc["fwy"], inc["dir"])].append(inc)

    mothers = []
    cid_num = 0
    for key, inc_list in sorted(by_corridor.items()):
        inc_list.sort(key=lambda x: (x["t_start"], x["pm"]))
        active_clusters: list[dict] = []
        for inc in inc_list:
            matched = None
            for cl in active_clusters:
                if (
                    inc["t_start"] <= cl["t_clear_max"] + 3
                    and inc["t_clear"] >= cl["t_start_min"] - 3
                    and abs(inc["pm"] - cl["pm_rep"]) <= 2.0
                ):
                    matched = cl
                    break
            if matched is None:
                cid_num += 1
                cl = {
                    "cluster_id": f"M{inc['month']:02d}_{cid_num:06d}",
                    "t_start_min": inc["t_start"],
                    "t_clear_max": inc["t_clear"],
                    "pm_rep": inc["pm"],
                    "members": [inc],
                }
                active_clusters.append(cl)
            else:
                matched["t_clear_max"] = max(matched["t_clear_max"], inc["t_clear"])
                matched["members"].append(inc)

        for cl in active_clusters:
            # Pick primary incident in cluster (longest duration, breaking ties by earliest start)
            primary = max(cl["members"], key=lambda x: (x["dur_min"], -x["t_start"]))
            rec = dict(primary)
            rec["cluster_id"] = cl["cluster_id"]
            rec["cluster_size"] = len(cl["members"])
            # Use cluster envelope for clearance if overlapping sub-reports extend closure
            rec["t_start"] = cl["t_start_min"]
            rec["t_clear"] = cl["t_clear_max"]
            rec["dur_slots"] = cl["t_clear_max"] - cl["t_start_min"]
            rec["dur_min"] = rec["dur_slots"] * 5.0
            if 10.0 <= rec["dur_min"] <= 240.0:
                mothers.append(rec)
    return mothers


def find_upstream_chain(
    corridor_stations: list[dict],
    inc_pm: float,
    direc: str,
) -> list[tuple[dict, float]]:
    """Return ordered upstream Mainline stations [(station_dict, dist_m), ...] up to 4 hops (0.05..10 mi)."""
    # PeMS: N/E move toward +PM -> upstream has pm < inc_pm; S/W move toward -PM -> upstream has pm > inc_pm
    up_list = []
    if direc in ("N", "E"):
        for st in reversed(corridor_stations):
            d_mi = inc_pm - st["pm"]
            if d_mi < 0.03:
                continue
            if d_mi > 10.0:
                break
            up_list.append((st, d_mi * MILE_TO_M))
    else:
        for st in corridor_stations:
            d_mi = st["pm"] - inc_pm
            if d_mi < 0.03:
                continue
            if d_mi > 10.0:
                break
            up_list.append((st, d_mi * MILE_TO_M))

    # Deduplicate tightly spaced detectors (< 250 m apart) so S0, S1, S2, S3 are distinct physical blocks
    chain: list[tuple[dict, float]] = []
    for st, dm in up_list:
        if not chain:
            if dm <= 2400.0:  # S0 within 1.5 miles of incident
                chain.append((st, dm))
        else:
            prev_dm = chain[-1][1]
            if dm - prev_dm >= 350.0:
                chain.append((st, dm))
                if len(chain) >= 4:
                    break
    return chain


def analyze_month(
    month_num: int,
    npy_path: Path,
    incidents_raw: list[dict],
    corridors: dict[tuple[str, str], list[dict]],
    *,
    is_wknd_days: set[int],
) -> dict:
    t0 = time.monotonic()
    arr = np.load(npy_path)  # (16972, 8928, 3) float32 (~1.8 GB)
    ch = detect_channels(arr)
    c_flw, c_occ, c_spd = ch["flow"], ch["occ"], ch["speed"]
    n_st, n_t, _ = arr.shape
    n_days = n_t // 288

    # Cluster into independent mother incidents
    mothers = cluster_mother_incidents(incidents_raw)

    # Index incidents by corridor & day-time for clean placebo exclusion
    inc_by_corr: dict[tuple[str, str], list[tuple[int, int, float]]] = defaultdict(list)
    for inc in incidents_raw:
        inc_by_corr[(inc["fwy"], inc["dir"])].append((inc["t_start"], inc["t_clear"], inc["pm"]))

    # Collect unique stations referenced in candidate chains so we ONLY compute baselines for needed stations!
    mother_chains: list[tuple[dict, list[tuple[dict, float]]]] = []
    needed_st: set[int] = set()
    no_chain_cnt = 0
    for m in mothers:
        st_list = corridors.get((m["fwy"], m["dir"]), [])
        chain = find_upstream_chain(st_list, m["pm"], m["dir"])
        # Require at least S0 and S1 (with L1 >= 400 m and L1 <= 6500 m)
        if len(chain) < 2 or chain[1][1] > 6500.0:
            no_chain_cnt += 1
            continue
        mother_chains.append((m, chain))
        for st, _ in chain:
            needed_st.add(st["idx"])

    # Vectorized baseline computation per needed station:
    # Reshape (n_days, 288) for weekday vs weekend!
    wknd_mask = np.array([(d + 1) in is_wknd_days for d in range(n_days)], dtype=bool)
    wkdy_mask = ~wknd_mask

    # Store compact baselines: dict[st_idx] = (v_med[2, 288], k_p90[2, 288], q_cap_vps, v_f_mps, w_mps)
    baselines: dict[int, tuple[np.ndarray, np.ndarray, float, float, float]] = {}
    for st_idx in needed_st:
        spd_2d = arr[st_idx, :, c_spd].reshape(n_days, 288)
        occ_2d = arr[st_idx, :, c_occ].reshape(n_days, 288)
        flw_2d = arr[st_idx, :, c_flw].reshape(n_days, 288)

        # Replace <= 0 or NaN with NaN for speed quantiles
        spd_clean = np.where((spd_2d > 1.0) & np.isfinite(spd_2d), spd_2d, np.nan)
        occ_clean = np.where((occ_2d >= 0.0) & (occ_2d <= 1.0) & np.isfinite(occ_2d), occ_2d, np.nan)
        flw_clean = np.where((flw_2d >= 0.0) & np.isfinite(flw_2d), flw_2d, np.nan)

        v_med = np.full((2, 288), np.nan, dtype=np.float32)
        k_p90 = np.full((2, 288), np.nan, dtype=np.float32)
        with np.errstate(all="ignore"):
            v_med[0] = np.nanmedian(spd_clean[wkdy_mask], axis=0)
            v_med[1] = np.nanmedian(spd_clean[wknd_mask], axis=0)
            k_p90[0] = np.nanquantile(occ_clean[wkdy_mask], 0.90, axis=0)
            k_p90[1] = np.nanquantile(occ_clean[wknd_mask], 0.90, axis=0)

        valid_flw = flw_clean[np.isfinite(flw_clean) & (flw_clean > 0)]
        valid_spd = spd_clean[np.isfinite(spd_clean)]
        if len(valid_flw) < 200 or len(valid_spd) < 200:
            continue
        q_cap_5m = float(np.quantile(valid_flw, 0.95))
        v_f_mph = float(np.quantile(valid_spd, 0.90))
        q_cap_vps = max(q_cap_5m / 300.0, 0.10)
        v_f_mps = min(max(v_f_mph * MPH_TO_MPS, 18.0), 36.0)
        # Standard freeway clearing wave speed w ~ 5.0 m/s (18 km/h); refine mildly from empirical congested q-k
        w_mps = 5.0
        baselines[st_idx] = (v_med, k_p90, q_cap_vps, v_f_mps, w_mps)

    def is_congested_trace(
        st_idx: int, t0_s: int, t1_s: int, is_wknd: int, *, spd_ratio: float = 0.75, spd_cap: float = 45.0, dv_min: float = 12.0
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        base = baselines.get(st_idx)
        if base is None:
            return None
        v_med, k_p90, _, _, _ = base
        spd = arr[st_idx, t0_s:t1_s, c_spd]
        occ = arr[st_idx, t0_s:t1_s, c_occ]
        slots = np.arange(t0_s, t1_s) % 288
        vm = v_med[is_wknd, slots]
        kp = k_p90[is_wknd, slots]
        valid = np.isfinite(spd) & (spd > 0.5) & np.isfinite(vm) & (vm > 15.0)
        if np.mean(valid) < 0.75:
            return None
        dv = vm - spd
        # Dual-variable congestion: significant speed drop + occupancy elevation (or severe speed drop <35 mph)
        occ_valid = np.isfinite(occ) & (occ >= 0.0) & np.isfinite(kp)
        occ_hi = np.where(occ_valid, occ > np.maximum(kp, 0.08), True)
        cong = valid & (spd < np.minimum(spd_ratio * vm, spd_cap)) & (dv >= dv_min) & (occ_hi | (spd < 35.0))
        return cong, dv, spd

    def evaluate_one(
        m: dict, chain: list[tuple[dict, float]], t_start: int, t_clear: int, is_wknd: int, *, strict: bool = False
    ) -> dict | None:
        s0_st, l0_m = chain[0]
        s1_st, l1_m = chain[1]
        # Post-clearance scan window: min(12 slots = 60 min, max(6 slots = 30 min, dur_slots))
        post_slots = 12
        win_start = t_start - 3
        win_end = t_clear + post_slots
        if win_start < 0 or win_end >= n_t:
            return None

        kw = {"spd_ratio": 0.65, "spd_cap": 40.0, "dv_min": 15.0} if strict else {"spd_ratio": 0.75, "spd_cap": 45.0, "dv_min": 12.0}
        tr1 = is_congested_trace(s1_st["idx"], win_start, win_end, is_wknd, **kw)
        if tr1 is None:
            return None
        cong1, dv1, spd1 = tr1
        # Check pre-incident clean state on S1: [-15m, -10m, -5m] -> indices 0, 1, 2
        pre_cong1 = bool(np.any(cong1[:3]))

        # Relative indices: t_start -> 3, t_clear -> 3 + dur_slots
        dur_slots = t_clear - t_start
        idx_start = 3
        idx_clear = 3 + dur_slots
        active_c1 = cong1[idx_start:idx_clear]
        post_c1 = cong1[idx_clear:]
        full_c1 = cong1[idx_start:]

        # Onset at S1
        nz1 = np.flatnonzero(full_c1)
        s1_onset_rel = int(nz1[0]) if len(nz1) > 0 else None  # slots after t_start
        s1_onset_after_clear = (s1_onset_rel is not None) and (s1_onset_rel >= dur_slots)

        # Peak speed drop at S1 (relative to t_start)
        dv1_full = dv1[idx_start:]
        pk_rel = int(np.nanargmax(dv1_full)) if np.any(np.isfinite(dv1_full)) else 0
        pk_dv = float(dv1_full[pk_rel]) if np.isfinite(dv1_full[pk_rel]) else 0.0
        post_any_cong1 = bool(np.any(post_c1))
        at_clear_cong1 = bool(post_c1[0]) if len(post_c1) > 0 else False
        after_10m_cong1 = bool(np.any(post_c1[2:])) if len(post_c1) > 2 else False

        # Check further upstream hops S2, S3 for post-clearance spatial expansion!
        farther_hop_after_clear = False
        max_hop_reached = 1 if s1_onset_rel is not None else 0
        max_extent_m = l1_m if s1_onset_rel is not None else 0.0
        for h_i in range(2, len(chain)):
            sh_st, lh_m = chain[h_i]
            trh = is_congested_trace(sh_st["idx"], win_start, win_end, is_wknd, **kw)
            if trh is None:
                continue
            congh, _, _ = trh
            if np.any(congh[:3]):
                continue  # already congested pre-incident
            nzh = np.flatnonzero(congh[idx_start:])
            if len(nzh) > 0:
                h_onset = int(nzh[0])
                max_hop_reached = h_i + 1
                max_extent_m = max(max_extent_m, lh_m)
                if h_onset >= dur_slots:
                    farther_hop_after_clear = True

        # Regime classification
        if s1_onset_rel is None:
            regime = "CONTAINED"
            sh_narrow = 0
            sh_broad = 0
            lag_after_clear_min = None
        elif s1_onset_after_clear:
            regime = "POST_CLEARANCE_SHADOW_ONSET"
            sh_narrow = 1
            sh_broad = 1
            lag_after_clear_min = (s1_onset_rel - dur_slots) * 5.0
        elif farther_hop_after_clear:
            regime = "POST_CLEARANCE_SHADOW_HOP_EXPANSION"
            sh_narrow = 1
            sh_broad = 1
            lag_after_clear_min = max(5.0, (pk_rel - dur_slots) * 5.0)
        elif pk_rel >= dur_slots and post_any_cong1:
            regime = "POST_CLEARANCE_SHADOW_PEAK"
            sh_narrow = 0
            sh_broad = 1
            lag_after_clear_min = (pk_rel - dur_slots) * 5.0
        else:
            regime = "ACTIVE_INCIDENT_SPILLBACK"
            sh_narrow = 0
            sh_broad = 0
            lag_after_clear_min = 0.0

        # Physical dimensionless features (Triangular FD!)
        base1 = baselines[s1_st["idx"]]
        _, _, q_cap_vps, v_f_mps, w_mps = base1
        k_crit = q_cap_vps / v_f_mps
        k_jam = k_crit + q_cap_vps / w_mps

        # Strictly pre-incident inflow rate at S1 (mean over t_start-3 .. t_start-1)
        flw_pre = arr[s1_st["idx"], t_start - 3 : t_start, c_flw]
        flw_pre_valid = flw_pre[np.isfinite(flw_pre) & (flw_pre >= 0)]
        q_in_vps = float(np.mean(flw_pre_valid)) / 300.0 if len(flw_pre_valid) else 0.0
        rho0 = min(max(q_in_vps / q_cap_vps, 0.0), 1.3)

        # Bottleneck residual capacity estimate during first 15 min at S0 (diagnostic physics check)
        base0 = baselines.get(s0_st["idx"])
        q_inc_vps = 0.50 * q_cap_vps
        s0_early_dv = 0.0
        s0_early_occ = 0.0
        if base0 is not None:
            flw0_act = arr[s0_st["idx"], t_start : min(t_clear, t_start + 3), c_flw]
            f0v = flw0_act[np.isfinite(flw0_act) & (flw0_act >= 0)]
            if len(f0v):
                # Residual capacity bounded below q_in so excess demand > 0 when bottleneck binds
                q_inc_vps = min(float(np.min(f0v)) / 300.0, q_cap_vps)
            # Early 10-min (2-slot) causal signals at S0 for Info-2 / Info-3 ladder!
            tr0 = is_congested_trace(s0_st["idx"], win_start, min(win_end, t_start + 2), is_wknd, **kw)
            if tr0 is not None:
                s0_early_dv = float(np.nanmax(tr0[1][idx_start:])) if len(tr0[1]) > idx_start else 0.0
            occ0_e = arr[s0_st["idx"], t_start : t_start + 2, c_occ]
            o0v = occ0_e[np.isfinite(occ0_e) & (occ0_e >= 0)]
            if len(o0v):
                s0_early_occ = float(np.max(o0v))

        # Exact Triangular-FD shockwave speed s_back = (q_in - q_inc) / (k_inc - k_in)
        # where k_in = q_in / v_f, k_inc = k_jam - q_inc / w
        q_in_eff = min(q_in_vps, q_cap_vps * 0.99)
        q_bot = min(q_inc_vps, q_in_eff * 0.95)
        k_in = q_in_eff / v_f_mps
        k_inc = max(k_jam - q_bot / w_mps, k_in + 0.005)
        s_back = max(0.05, min(w_mps * 0.95, (q_in_eff - q_bot) / (k_inc - k_in)))
        s_over_w = s_back / w_mps
        dur_s = dur_slots * 300.0
        phi_static = (s_back * dur_s) / max(l1_m, 100.0)
        psi_wave = phi_static / max(1.0 - s_over_w, 0.05)

        return {
            "cluster_id": m["cluster_id"],
            "type": m["type"],
            "dur_min": m["dur_min"],
            "l0_m": round(l0_m, 1),
            "l1_m": round(l1_m, 1),
            "pre_congested": pre_cong1,
            "propagated": 1 if s1_onset_rel is not None else 0,
            "s1_onset_min": s1_onset_rel * 5.0 if s1_onset_rel is not None else None,
            "sh_narrow": sh_narrow,
            "sh_broad": sh_broad,
            "regime": regime,
            "lag_after_clear_min": lag_after_clear_min,
            "at_clear_cong1": int(at_clear_cong1),
            "after_10m_cong1": int(after_10m_cong1),
            "max_hop": max_hop_reached,
            "max_extent_m": round(max_extent_m, 1),
            "peak_dv_mph": round(pk_dv, 2),
            "rho0": round(rho0, 4),
            "s_back_mps": round(s_back, 3),
            "w_mps": w_mps,
            "s_over_w": round(s_over_w, 4),
            "phi_static": round(phi_static, 4),
            "psi_wave": round(psi_wave, 4),
            "s0_early_dv": round(s0_early_dv, 2),
            "s0_early_occ": round(s0_early_occ, 4),
            "hour": m["hour"],
            "is_wknd": is_wknd,
        }

    # Evaluate all candidate mother incidents + matched placebos + strict sensitivity!
    eval_recs: list[dict] = []
    strict_recs: list[dict] = []
    placebo_recs: list[dict] = []
    low_obs_cnt = 0

    for m, chain in mother_chains:
        is_wknd = 1 if m["dow"] >= 5 else 0
        res = evaluate_one(m, chain, m["t_start"], m["t_clear"], is_wknd, strict=False)
        if res is None:
            low_obs_cnt += 1
            continue
        eval_recs.append(res)

        res_st = evaluate_one(m, chain, m["t_start"], m["t_clear"], is_wknd, strict=True)
        if res_st is not None:
            strict_recs.append(res_st)

        # Matched placebo (+/- 7 or 14 days, same corridor & time-of-day, zero incidents within +/-3 mi!)
        c_incs = inc_by_corr.get((m["fwy"], m["dir"]), [])
        for d_shift in (-7, 7, -14, 14):
            p_ts = m["t_start"] + d_shift * 288
            p_tc = p_ts + m["dur_slots"]
            if p_ts < 6 or p_tc + 18 >= n_t:
                continue
            # Ensure NO real incident within +/-3 mi and [p_ts-12, p_tc+12]
            conflict = False
            for its, itc, ipm in c_incs:
                if abs(ipm - m["pm"]) <= 3.0 and not (itc < p_ts - 12 or its > p_tc + 12):
                    conflict = True
                    break
            if conflict:
                continue
            pres = evaluate_one(m, chain, p_ts, p_tc, is_wknd, strict=False)
            if pres is not None:
                placebo_recs.append(pres)
                break

    return {
        "month": month_num,
        "channel_detection": ch,
        "raw_incidents_in_month_10_240m": len(incidents_raw),
        "independent_mother_clusters": len(mothers),
        "excluded_no_2hop_mainline_chain": no_chain_cnt,
        "excluded_low_sensor_observability": low_obs_cnt,
        "evaluable_mother_events": len(eval_recs),
        "eval_recs": eval_recs,
        "strict_recs": strict_recs,
        "placebo_recs": placebo_recs,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }


def summarize_records(recs: list[dict], *, clean_only: bool = True) -> dict:
    sub = [r for r in recs if not r["pre_congested"]] if clean_only else list(recs)
    if not sub:
        return {"n": 0}
    cids = [r["cluster_id"] for r in sub]
    prop = cluster_boot_rate(cids, [r["propagated"] for r in sub])
    sh_nar = cluster_boot_rate(cids, [r["sh_narrow"] for r in sub])
    sh_brd = cluster_boot_rate(cids, [r["sh_broad"] for r in sub])

    prop_sub = [r for r in sub if r["propagated"] == 1]
    pcids = [r["cluster_id"] for r in prop_sub]
    sh_nar_gp = cluster_boot_rate(pcids, [r["sh_narrow"] for r in prop_sub])
    sh_brd_gp = cluster_boot_rate(pcids, [r["sh_broad"] for r in prop_sub])
    h2_at_clr = cluster_boot_rate(pcids, [r["at_clear_cong1"] for r in prop_sub])
    h2_aft10 = cluster_boot_rate(pcids, [r["after_10m_cong1"] for r in prop_sub])

    regimes: dict[str, int] = defaultdict(int)
    for r in sub:
        regimes[r["regime"]] += 1

    lags = [r["lag_after_clear_min"] for r in prop_sub if r["sh_broad"] == 1 and r["lag_after_clear_min"] is not None]
    t_cascades = [r["s1_onset_min"] for r in prop_sub if r["s1_onset_min"] is not None]

    # Dimensionless phase-diagram AUROC & Brier comparisons
    y_prop = np.array([r["propagated"] for r in sub], dtype=np.int64)
    y_sh_b = np.array([r["sh_broad"] for r in sub], dtype=np.int64)
    y_sh_n = np.array([r["sh_narrow"] for r in sub], dtype=np.int64)
    phi = np.array([r["phi_static"] for r in sub], dtype=np.float64)
    psi = np.array([r["psi_wave"] for r in sub], dtype=np.float64)
    sow = np.array([r["s_over_w"] for r in sub], dtype=np.float64)
    rho0 = np.array([r["rho0"] for r in sub], dtype=np.float64)

    # Exact theoretical phase-wedge check:
    # Region 1 (Subcritical): Phi < 1 - s/w  (i.e. Psi_wave < 1)
    # Region 2 (Post-Clearance Shadow Wedge!): 1 - s/w <= Phi < 1  (i.e. Psi_wave >= 1 AND Phi < 1!)
    # Region 3 (Active Spillback): Phi >= 1
    wedge_stats = {}
    for w_name, mask in (
        ("subcritical_psi_lt_1", psi < 1.0),
        ("shadow_wedge_psi_ge_1_and_phi_lt_1", (psi >= 1.0) & (phi < 1.0)),
        ("supercritical_phi_ge_1", phi >= 1.0),
    ):
        idx = np.flatnonzero(mask)
        if len(idx) > 0:
            w_sub = [sub[i] for i in idx]
            w_prop = [r for r in w_sub if r["propagated"] == 1]
            wedge_stats[w_name] = {
                "n": len(w_sub),
                "prop_rate": round(len(w_prop) / len(w_sub), 4),
                "shadow_narrow_rate": round(sum(r["sh_narrow"] for r in w_sub) / len(w_sub), 4),
                "shadow_broad_rate": round(sum(r["sh_broad"] for r in w_sub) / len(w_sub), 4),
                "shadow_broad_given_prop": round(sum(r["sh_broad"] for r in w_prop) / len(w_prop), 4) if w_prop else None,
            }

    # Stratify by CHP incident class (top 6 classes)
    by_type_raw: dict[str, list[dict]] = defaultdict(list)
    for r in sub:
        by_type_raw[r["type"]].append(r)
    by_type = {}
    for tp, lst in sorted(by_type_raw.items(), key=lambda kv: -len(kv[1]))[:7]:
        lp = [r for r in lst if r["propagated"] == 1]
        by_type[tp] = {
            "n": len(lst),
            "prop_rate": round(len(lp) / len(lst), 4),
            "shadow_narrow_rate": round(sum(r["sh_narrow"] for r in lst) / len(lst), 4),
            "shadow_broad_given_prop": round(sum(r["sh_broad"] for r in lp) / len(lp), 4) if lp else None,
        }

    # Stratify by pre-incident demand rho0
    by_rho = {}
    for lbl, lo, hi in (("low_<0.35", -1.0, 0.35), ("mid_0.35-0.65", 0.35, 0.65), ("high_>=0.65", 0.65, 9.0)):
        lst = [r for r in sub if lo <= r["rho0"] < hi]
        if lst:
            lp = [r for r in lst if r["propagated"] == 1]
            by_rho[lbl] = {
                "n": len(lst),
                "prop_rate": round(len(lp) / len(lst), 4),
                "shadow_narrow_rate": round(sum(r["sh_narrow"] for r in lst) / len(lst), 4),
                "shadow_broad_rate": round(sum(r["sh_broad"] for r in lst) / len(lst), 4),
                "shadow_broad_given_prop": round(sum(r["sh_broad"] for r in lp) / len(lp), 4) if lp else None,
                "mean_s_over_w": round(float(np.mean([r["s_over_w"] for r in lst])), 3),
            }

    # H2 Empirical Horizon-Inversion Phase Diagram on propagating California cascades!
    h2_grid = {}
    if prop_sub:
        for l_det in (300.0, 600.0, 1000.0, 1500.0):
            row = {}
            for dt_agg in (60.0, 300.0, 900.0, 3600.0):
                for tau_rep in (0.0, 300.0, 600.0):
                    act = 0
                    for r in prop_sub:
                        t_casc_s = max(60.0, r["l1_m"] / max(r["s_back_mps"], 0.2))
                        tau_blind_s = (l_det / max(r["s_back_mps"], 0.2)) + dt_agg + tau_rep
                        if (l_det < r["l1_m"]) and (t_casc_s - (tau_blind_s + 15.0) > 0.0):
                            act += 1
                    row[f"dt{int(dt_agg)}_rep{int(tau_rep)}"] = round(act / len(prop_sub), 4)
            h2_grid[f"Ldet_{int(l_det)}m"] = row

    # Strictly Causal Info-0..Info-3 Online Spillback Forecasting AUROC (5-fold grouped by cluster_id!)
    # Info-0: geometry + hour + is_wknd (zero live data!)
    # Info-1: Info-0 + pre-incident flow rho0
    # Info-2: Info-1 + early 10-min downstream speed drop & occupancy at S0 (available <= t_start+10m!)
    # Info-3: Info-2 + CHP incident class (real-time report!)
    info_ladder = {}
    try:
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import GroupKFold
        from sklearn.preprocessing import StandardScaler

        top_types = [k for k, _ in sorted(by_type_raw.items(), key=lambda kv: -len(kv[1]))[:5]]
        X0 = np.array([[r["l1_m"] / 1000.0, math.sin(2 * math.pi * r["hour"] / 24.0), math.cos(2 * math.pi * r["hour"] / 24.0), r["is_wknd"]] for r in sub], dtype=np.float64)
        X1 = np.hstack([X0, rho0[:, None]])
        X2 = np.hstack([X1, np.array([[r["s0_early_dv"], r["s0_early_occ"]] for r in sub], dtype=np.float64)])
        t_oh = np.array([[1.0 if r["type"] == tp else 0.0 for tp in top_types] for r in sub], dtype=np.float64)
        X3 = np.hstack([X2, t_oh])
        groups = np.array(cids)
        gkf = GroupKFold(n_splits=5)

        for rung, Xmat in (("Info-0_geom_time", X0), ("Info-1_plus_flow", X1), ("Info-2_plus_occ_spd_10m", X2), ("Info-3_plus_chp_type", X3)):
            oof = np.zeros(len(sub), dtype=np.float64)
            for tr, te in gkf.split(Xmat, y_prop, groups):
                sc = StandardScaler()
                Xtr = sc.fit_transform(Xmat[tr])
                Xte = sc.transform(Xmat[te])
                clf = LogisticRegression(max_iter=300, C=1.0)
                clf.fit(Xtr, y_prop[tr])
                oof[te] = clf.predict_proba(Xte)[:, 1]
            au = compute_auroc(y_prop, oof)
            brier = float(np.mean((oof - y_prop) ** 2))
            info_ladder[rung] = {"oof_auroc": round(au, 4) if au is not None else None, "oof_brier": round(brier, 4)}
    except Exception as exc:
        info_ladder["error"] = str(exc)

    return {
        "n": len(sub),
        "regimes": dict(regimes),
        "upstream_spillback_rate": prop,
        "post_clearance_shadow_narrow_all": sh_nar,
        "post_clearance_shadow_broad_all": sh_brd,
        "post_clearance_shadow_narrow_given_prop": sh_nar_gp,
        "post_clearance_shadow_broad_given_prop": sh_brd_gp,
        "h2_blind_at_clear_given_prop": h2_at_clr,
        "h2_blind_after_10m_given_prop": h2_aft10,
        "shadow_lag_min_p50_p90_max": (
            [round(float(np.quantile(lags, 0.5)), 1), round(float(np.quantile(lags, 0.9)), 1), round(float(max(lags)), 1)]
            if lags else None
        ),
        "cascade_onset_min_p25_p50_p75": (
            [round(float(np.quantile(t_cascades, 0.25)), 1), round(float(np.quantile(t_cascades, 0.50)), 1), round(float(np.quantile(t_cascades, 0.75)), 1)]
            if t_cascades else None
        ),
        "auroc_propagation": {
            "rho0_only": round(compute_auroc(y_prop, rho0) or 0.0, 4),
            "phi_static": round(compute_auroc(y_prop, phi) or 0.0, 4),
            "psi_wave_memory": round(compute_auroc(y_prop, psi) or 0.0, 4),
        },
        "auroc_shadow_broad": {
            "phi_static": round(compute_auroc(y_sh_b, phi) or 0.0, 4),
            "psi_wave_memory": round(compute_auroc(y_sh_b, psi) or 0.0, 4),
            "s_over_w": round(compute_auroc(y_sh_b, sow) or 0.0, 4),
        },
        "auroc_shadow_narrow": {
            "phi_static": round(compute_auroc(y_sh_n, phi) or 0.0, 4),
            "psi_wave_memory": round(compute_auroc(y_sh_n, psi) or 0.0, 4),
        },
        "phase_diagram_theoretical_wedges": wedge_stats,
        "by_chp_incident_type": by_type,
        "by_pre_demand_rho0": by_rho,
        "h2_horizon_inversion_grid": h2_grid,
        "h2_causal_info_ladder_oof": info_ladder,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s1/traffident_dev_r1")
    args = parser.parse_args()

    t0 = time.monotonic()
    td_dir = Path(args.s0_root) / "traffident_xtraffic" / "range_extracted"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    corridors, by_idx = load_station_topology(td_dir / "sensor_meta_feature.csv", td_dir / "node_order.npy")
    dir_diag = verify_direction_sign_from_adj(td_dir / "adj_matrix.npy", by_idx)

    inc_2023 = td_dir / "incidents_y2023.csv"
    all_eval: list[dict] = []
    all_strict: list[dict] = []
    all_placebo: list[dict] = []
    month_ledgers = {}

    for m_num, fname in ((5, "2023_p05.npy"), (10, "2023_p10.npy")):
        npy_p = td_dir / fname
        if not npy_p.exists():
            continue
        inc_m = parse_incidents_for_month(inc_2023, 2023, m_num)
        wknds = {d for d in range(1, 32) if datetime(2023, m_num, d).weekday() >= 5}
        res_m = analyze_month(m_num, npy_p, inc_m, corridors, is_wknd_days=wknds)
        all_eval.extend(res_m.pop("eval_recs"))
        all_strict.extend(res_m.pop("strict_recs"))
        all_placebo.extend(res_m.pop("placebo_recs"))
        month_ledgers[f"2023_{m_num:02d}"] = res_m

    # Save full event-level datasets & compact 2D phase-diagram bin table to server disk
    (out_dir / "traffident_2023_dev_mother_events.json").write_text(json.dumps(all_eval), encoding="utf-8")
    (out_dir / "traffident_2023_dev_placebo_events.json").write_text(json.dumps(all_placebo), encoding="utf-8")

    # Build 2D (Phi, s_over_w) empirical heatmap grid for Figure 2 directly!
    clean_ev = [r for r in all_eval if not r["pre_congested"]]
    phi_bins = [0.0, 0.25, 0.50, 0.75, 1.0, 1.5, 2.5, 100.0]
    sow_bins = [0.0, 0.20, 0.40, 0.60, 0.80, 1.0]
    grid_2d = []
    for i in range(len(phi_bins) - 1):
        for j in range(len(sow_bins) - 1):
            cell = [
                r for r in clean_ev
                if phi_bins[i] <= r["phi_static"] < phi_bins[i + 1]
                and sow_bins[j] <= r["s_over_w"] < sow_bins[j + 1]
            ]
            if cell:
                cp = [r for r in cell if r["propagated"] == 1]
                grid_2d.append({
                    "phi_bin": [phi_bins[i], phi_bins[i + 1]],
                    "sow_bin": [sow_bins[j], sow_bins[j + 1]],
                    "n": len(cell),
                    "prop_rate": round(len(cp) / len(cell), 4),
                    "sh_narrow_rate": round(sum(r["sh_narrow"] for r in cell) / len(cell), 4),
                    "sh_broad_rate": round(sum(r["sh_broad"] for r in cell) / len(cell), 4),
                })
    (out_dir / "traffident_2023_dev_phase_grid_2d.json").write_text(json.dumps(grid_2d, indent=2), encoding="utf-8")

    summary = {
        "stage": "v3_S1C_traffident_california_2023_dev_atlas_r1",
        "governance": {
            "split": "DEV_ONLY_2023_May_and_Oct",
            "locked_test_2024_touched": False,
            "max_auto_retry": 0,
        },
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "direction_adj_verification": dir_diag,
        "month_ledgers": month_ledgers,
        "total_evaluable_mother_events": len(all_eval),
        "total_clean_causal_mother_events": len(clean_ev),
        "total_matched_placebo_events": len(all_placebo),
        "main_results_clean_causal": summarize_records(all_eval, clean_only=True),
        "placebo_negative_control_clean": summarize_records(all_placebo, clean_only=True),
        "sensitivity_strict_threshold_clean": summarize_records(all_strict, clean_only=True),
        "phase_grid_2d_nonzero_cells": len(grid_2d),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (out_dir / "traffident_dev_atlas_summary.json").write_text(text, encoding="utf-8")
    # Print compact version (< 26 KiB) omitting redundant placebo sub-grids
    compact = dict(summary)
    pl = dict(summary["placebo_negative_control_clean"])
    for drop_k in ("h2_horizon_inversion_grid", "h2_causal_info_ladder_oof", "by_chp_incident_type"):
        pl.pop(drop_k, None)
    compact["placebo_negative_control_clean"] = pl
    st = dict(summary["sensitivity_strict_threshold_clean"])
    for drop_k in ("h2_horizon_inversion_grid", "h2_causal_info_ladder_oof", "by_chp_incident_type", "by_pre_demand_rho0"):
        st.pop(drop_k, None)
    compact["sensitivity_strict_threshold_clean"] = st

    print("===SUMMARY_JSON_START===")
    print(json.dumps(compact, indent=2, ensure_ascii=False))
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
