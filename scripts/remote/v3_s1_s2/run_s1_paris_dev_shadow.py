#!/usr/bin/env python3
"""Stage S1A: Paris Real-City Signalized Urban Empirical Post-Clearance Spillback Shadow Experiment (DEV ONLY).

STRICT GOVERNANCE:
  - Reads ONLY `paris_external/dev_2026_09/` (21 days, 2026-09-10..2026-09-30),
    `paris_external/paris_directed_topology.json`, and `paris_external/paris_chantiers_perturbants.csv`.
  - NEVER reads or touches `paris_external/locked_test_2026_11/` (LOCKED until Stage S5!).
  - Single-pass scientific run (max_auto_retry=0), fixed denominator accounting,
    independent mother-event clustering, space-time permutation placebo control,
    cluster-bootstrap 95% CIs, and sensitivity across occupancy thresholds.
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
import statistics
import sys
import time


def parse_hour_epoch(ts_str: str) -> int | None:
    """Parse ISO timestamp like '2026-09-10T08:00:00+00:00' or '+02:00' to integer UTC hour index."""
    s = ts_str.strip()
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(round(dt.timestamp() // 3600))
    except ValueError:
        return None


def hour_epoch_to_dow_hod(h_epoch: int) -> tuple[int, int]:
    """Return (is_weekend [0/1], local_paris_hour [0..23] using UTC+2 for September CEST)."""
    # September 2026 in Paris is uniformly CEST (UTC+2)
    dt = datetime.fromtimestamp((h_epoch + 2) * 3600, tz=timezone.utc)
    is_wknd = 1 if dt.weekday() >= 5 else 0
    return is_wknd, dt.hour


def quantile(vals: list[float], q: float) -> float:
    if not vals:
        return math.nan
    s = sorted(vals)
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = min(len(s) - 1, lo + 1)
    frac = pos - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


def compute_auroc(y_true: list[int], scores: list[float]) -> float | None:
    pairs = [(sc, y) for sc, y in zip(scores, y_true) if math.isfinite(sc)]
    n_pos = sum(1 for _, y in pairs if y == 1)
    n_neg = len(pairs) - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    # Mann-Whitney U with exact tie handling
    pairs.sort(key=lambda x: x[0])
    rank_sum_pos = 0.0
    i = 0
    n = len(pairs)
    while i < n:
        j = i
        while j + 1 < n and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg_rank = 0.5 * (i + j) + 1.0
        for idx in range(i, j + 1):
            if pairs[idx][1] == 1:
                rank_sum_pos += avg_rank
        i = j + 1
    u = rank_sum_pos - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)


def cluster_bootstrap_rate(items: list[tuple[str, int]], *, n_boot: int = 1000, seed: int = 20261201) -> dict:
    """Cluster bootstrap (clustered by cluster_id) for binary rate + 95% CI."""
    if not items:
        return {"n": 0, "k": 0, "rate": None, "ci95": [None, None]}
    by_cl: dict[str, list[int]] = defaultdict(list)
    for cid, y in items:
        by_cl[cid].append(int(y))
    clusters = list(by_cl.values())
    n_tot = sum(len(c) for c in clusters)
    k_tot = sum(sum(c) for c in clusters)
    point = k_tot / n_tot
    rng = random.Random(seed)
    m = len(clusters)
    boots = []
    for _ in range(n_boot):
        bn = 0
        bk = 0
        for _ in range(m):
            c = clusters[rng.randrange(m)]
            bn += len(c)
            bk += sum(c)
        boots.append(bk / max(1, bn))
    boots.sort()
    lo = boots[int(0.025 * (n_boot - 1))]
    hi = boots[int(0.975 * (n_boot - 1))]
    return {
        "n": n_tot,
        "k": k_tot,
        "n_clusters": m,
        "rate": round(point, 4),
        "ci95": [round(lo, 4), round(hi, 4)],
    }


def load_chantiers_streets(csv_path: Path) -> set[str]:
    streets: set[str] = set()
    if not csv_path.exists():
        return streets
    with csv_path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        rdr = csv.DictReader(f, delimiter=";")
        for r in rdr:
            voie = (r.get("voie") or "").strip().lower()
            if len(voie) >= 4:
                streets.add(voie)
    return streets


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--s0-root", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s0")
    parser.add_argument("--out-dir", default="/home/erzhu419/NaturePaper_PINN_ST_runs/v3_stage_s1/paris_dev_r1")
    args = parser.parse_args()

    t0 = time.monotonic()
    s0_root = Path(args.s0_root)
    p_dir = s0_root / "paris_external"
    dev_dir = p_dir / "dev_2026_09"
    topo_path = p_dir / "paris_directed_topology.json"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # STRICT GOVERNANCE ASSERTION: never inspect locked_test
    assert dev_dir.exists(), f"Missing DEV dir: {dev_dir}"
    topo = json.loads(topo_path.read_text(encoding="utf-8"))
    arcs: dict[str, dict] = topo["arcs"]
    upstream_1hop: dict[str, list[str]] = topo["upstream_1hop"]

    # Build 2-hop upstream map & undirected 2-hop neighborhood for mother-event clustering
    upstream_2hop: dict[str, list[tuple[str, str]]] = {}
    downstream_1hop: dict[str, list[str]] = defaultdict(list)
    for d_arc, ups in upstream_1hop.items():
        for u in ups:
            downstream_1hop[u].append(d_arc)
    for d_arc, ups in upstream_1hop.items():
        pairs = []
        for u1 in ups:
            for u2 in upstream_1hop.get(u1, []):
                if u2 != d_arc and u2 != u1:
                    pairs.append((u1, u2))
        upstream_2hop[d_arc] = pairs

    undir_1hop: dict[str, set[str]] = defaultdict(set)
    for a, ups in upstream_1hop.items():
        for u in ups:
            undir_1hop[a].add(u)
            undir_1hop[u].add(a)

    chantiers_streets = load_chantiers_streets(p_dir / "paris_chantiers_perturbants.csv")

    # 1. Load DEV hourly series: series[iu_ac][h_epoch] = (state_code, q, k)
    # state_code: 0=Other, 1=Ouvert, 2=Barre
    series: dict[str, dict[int, tuple[int, float | None, float | None]]] = defaultdict(dict)
    min_h = 10**12
    max_h = -10**12
    total_rows = 0

    for gz_path in sorted(dev_dir.glob("paris_*.csv.gz")):
        with gzip.open(gz_path, "rt", encoding="utf-8-sig", errors="replace", newline="") as f:
            rdr = csv.DictReader(f, delimiter=";")
            for r in rdr:
                total_rows += 1
                iu = (r.get("iu_ac") or "").strip()
                if not iu:
                    continue
                h = parse_hour_epoch(r.get("t_1h") or "")
                if h is None:
                    continue
                if h < min_h:
                    min_h = h
                if h > max_h:
                    max_h = h
                eb = (r.get("etat_barre") or "").strip()
                st = 1 if eb == "Ouvert" else (2 if eb == "Barré" else 0)
                qs = (r.get("q") or "").strip()
                ks = (r.get("k") or "").strip()
                qv = float(qs) if qs else None
                kv = float(ks) if ks else None
                series[iu][h] = (st, qv, kv)

    t_load = time.monotonic() - t0

    # 2. Enumerate all clean finite Ouvert -> Barre (1..24h) -> Ouvert episodes on DEV
    raw_episodes: list[dict] = []
    barre_hours_by_arc: dict[str, set[int]] = defaultdict(set)
    for iu, hmap in series.items():
        hours_sorted = sorted(hmap.keys())
        for h in hours_sorted:
            if hmap[h][0] == 2:
                barre_hours_by_arc[iu].add(h)
        # Walk strictly consecutive hours
        n_h = len(hours_sorted)
        i = 0
        while i < n_h:
            h = hours_sorted[i]
            if hmap[h][0] == 2:
                # Must have Ouvert at h-1
                if hmap.get(h - 1, (0, None, None))[0] == 1:
                    t_start = h
                    j = h
                    while hmap.get(j, (0, None, None))[0] == 2:
                        j += 1
                    t_clear = j
                    dur_h = t_clear - t_start
                    # Must have Ouvert at t_clear, finite 1..24h, and ±3h / +5h inside DEV window
                    if (
                        1 <= dur_h <= 24
                        and hmap.get(t_clear, (0, None, None))[0] == 1
                        and (t_start - 3) >= min_h
                        and (t_clear + 5) <= max_h
                    ):
                        raw_episodes.append({
                            "arc": iu,
                            "libelle": arcs.get(iu, {}).get("libelle", ""),
                            "t_start": t_start,
                            "t_clear": t_clear,
                            "dur_h": dur_h,
                        })
                    # Advance i past t_clear
                    while i < n_h and hours_sorted[i] < t_clear:
                        i += 1
                    continue
            i += 1

    # 3. Cluster overlapping & spatially adjacent (<= 2 undirected graph hops) closures into independent mother events!
    # Build 2-hop neighborhood on demand for arcs that have raw episodes
    ep_arcs = {e["arc"] for e in raw_episodes}
    nb2: dict[str, set[str]] = {}
    for a in ep_arcs:
        s1 = undir_1hop.get(a, set())
        s2 = set(s1) | {a}
        for x in s1:
            s2 |= undir_1hop.get(x, set())
        nb2[a] = s2

    # Union-Find over raw_episodes
    n_ep = len(raw_episodes)
    parent = list(range(n_ep))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    by_arc_eps: dict[str, list[int]] = defaultdict(list)
    for idx, ep in enumerate(raw_episodes):
        by_arc_eps[ep["arc"]].append(idx)

    for idx, ep in enumerate(raw_episodes):
        a = ep["arc"]
        ts1, tc1 = ep["t_start"] - 1, ep["t_clear"] + 1
        for nb_arc in nb2[a]:
            for jdx in by_arc_eps.get(nb_arc, []):
                if jdx <= idx:
                    continue
                ep2 = raw_episodes[jdx]
                if not (ep2["t_clear"] < ts1 or ep2["t_start"] > tc1):
                    union(idx, jdx)

    clusters_map: dict[int, list[dict]] = defaultdict(list)
    for idx, ep in enumerate(raw_episodes):
        clusters_map[find(idx)].append(ep)

    # 4. Compute clean non-closure baseline quantiles per (arc, is_wknd, hod) AND per-arc FD parameters
    # Only compute for arcs needed (closed arcs + their U1/U2 upstream arcs) to stay super fast!
    relevant_arcs: set[str] = set()
    for ep in raw_episodes:
        a = ep["arc"]
        relevant_arcs.add(a)
        for u1 in upstream_1hop.get(a, []):
            relevant_arcs.add(u1)
            for u2 in upstream_1hop.get(u1, []):
                relevant_arcs.add(u2)

    # Baseline distributions excluding +/- 3h around any Barre on that arc
    base_k: dict[tuple[str, int, int], list[float]] = defaultdict(list)
    base_q: dict[tuple[str, int, int], list[float]] = defaultdict(list)
    arc_all_q: dict[str, list[float]] = defaultdict(list)
    arc_all_k: dict[str, list[float]] = defaultdict(list)
    arc_qk_pairs: dict[str, list[tuple[float, float]]] = defaultdict(list)

    for a in relevant_arcs:
        bh = barre_hours_by_arc.get(a, set())
        excl = set()
        for h in bh:
            for d in range(-3, 4):
                excl.add(h + d)
        for h, (st, qv, kv) in series.get(a, {}).items():
            if st != 1 or h in excl:
                continue
            wknd, hod = hour_epoch_to_dow_hod(h)
            if kv is not None and 0.0 <= kv <= 100.0:
                base_k[(a, wknd, hod)].append(kv)
                arc_all_k[a].append(kv)
            if qv is not None and qv >= 0.0:
                base_q[(a, wknd, hod)].append(qv)
                arc_all_q[a].append(qv)
            if qv is not None and kv is not None and qv > 0.0 and 0.0 < kv <= 100.0:
                arc_qk_pairs[a].append((kv, qv))

    # Precompute baseline stats & corridor FD wave ratio s_back/w proxy
    k_stats: dict[tuple[str, int, int], tuple[float, float, float, int]] = {}
    for key, vals in base_k.items():
        if len(vals) >= 3:
            k_stats[key] = (quantile(vals, 0.50), quantile(vals, 0.90), quantile(vals, 0.95), len(vals))

    arc_qcap: dict[str, float] = {}
    arc_kcrit: dict[str, float] = {}
    arc_kjam: dict[str, float] = {}
    for a in relevant_arcs:
        qs = arc_all_q.get(a, [])
        if len(qs) >= 24:
            q95 = quantile(qs, 0.95)
            arc_qcap[a] = max(q95, 50.0)
            # Estimate k_crit as median occupancy at top 10% flows, k_jam as max(k99, 55.0)
            pairs = arc_qk_pairs.get(a, [])
            high_q_ks = [kv for kv, qv in pairs if qv >= 0.85 * q95]
            k_crit = quantile(high_q_ks, 0.50) if len(high_q_ks) >= 5 else 15.0
            k_crit = min(max(k_crit, 8.0), 30.0)
            ks = arc_all_k.get(a, [])
            k_jam = max(quantile(ks, 0.99) if ks else 55.0, k_crit + 20.0, 55.0)
            arc_kcrit[a] = k_crit
            arc_kjam[a] = min(k_jam, 95.0)

    def get_k_base(arc: str, h: int) -> tuple[float, float, float] | None:
        wknd, hod = hour_epoch_to_dow_hod(h)
        st = k_stats.get((arc, wknd, hod))
        if st is not None:
            return st[0], st[1], st[2]
        # Fallback to same hod regardless of wknd if weekday/weekend cell has <3 obs
        vals = base_k.get((arc, 0, hod), []) + base_k.get((arc, 1, hod), [])
        if len(vals) >= 3:
            return quantile(vals, 0.50), quantile(vals, 0.90), quantile(vals, 0.95)
        return None

    def eval_episode_chain(
        s0_arc: str,
        u1_arc: str,
        u2_arcs: list[str],
        t_start: int,
        t_clear: int,
        *,
        k_floor: float = 15.0,
        dk_min: float = 5.0,
        q_thresh_idx: int = 1,  # 1 = p90, 2 = p95
    ) -> dict | None:
        """Evaluate upstream U1 (and U2) congestion onset, peak timing, and post-clearance shadow."""
        hmap_u1 = series.get(u1_arc, {})
        # Check observability on U1: need t_start-1, >=50% of active hours, and >=3 of post [t_clear..t_clear+4]
        pre_obs = hmap_u1.get(t_start - 1)
        if pre_obs is None or pre_obs[0] != 1 or pre_obs[2] is None:
            return None
        pre_base = get_k_base(u1_arc, t_start - 1)
        if pre_base is None:
            return None

        dur_h = t_clear - t_start
        # Check U1 is NEVER Barre during [t_start-1 .. t_clear+4]
        for h in range(t_start - 1, t_clear + 5):
            if hmap_u1.get(h, (0, None, None))[0] == 2:
                return None

        active_vals = []
        for h in range(t_start, t_clear):
            rec = hmap_u1.get(h)
            if rec is not None and rec[0] == 1 and rec[2] is not None:
                b = get_k_base(u1_arc, h)
                if b is not None:
                    active_vals.append((h, rec[2], b[0], b[q_thresh_idx], rec[1]))
        post_vals = []
        for h in range(t_clear, t_clear + 5):
            rec = hmap_u1.get(h)
            if rec is not None and rec[0] == 1 and rec[2] is not None:
                b = get_k_base(u1_arc, h)
                if b is not None:
                    post_vals.append((h, rec[2], b[0], b[q_thresh_idx], rec[1]))

        if len(active_vals) < max(1, int(math.ceil(0.5 * dur_h))) or len(post_vals) < 3:
            return None

        def is_cong(kv: float, k50: float, kq: float) -> bool:
            return (kv > max(kq, k_floor)) and ((kv - k50) >= dk_min)

        pre_congested = is_cong(pre_obs[2], pre_base[0], pre_base[q_thresh_idx])

        all_win = active_vals + post_vals
        u1_onset_h = None
        for h, kv, k50, kq, _ in all_win:
            if is_cong(kv, k50, kq):
                u1_onset_h = h
                break

        # Peak excess occupancy dk = kv - k50 across [t_start .. t_clear+4]
        peak_h, peak_dk, peak_k = max(
            ((h, kv - k50, kv) for h, kv, k50, _, _ in all_win),
            key=lambda x: x[1],
        )
        # Active peak vs post-clearance peak
        active_peak_dk = max(kv - k50 for _, kv, k50, _, _ in active_vals)
        post_peak_dk = max(kv - k50 for _, kv, k50, _, _ in post_vals)
        at_clear_rec = next((x for x in post_vals if x[0] == t_clear), None)
        post_congested_any = any(is_cong(kv, k50, kq) for _, kv, k50, kq, _ in post_vals)
        post_strict_after_clear_cong = any(
            is_cong(kv, k50, kq) for h, kv, k50, kq, _ in post_vals if h >= t_clear + 1
        )

        # Check 2-hop upstream U2 (open, non-Barre, observable)
        u2_onset_h = None
        u2_post_after_clear = False
        u2_observed = False
        for u2 in u2_arcs:
            hm2 = series.get(u2, {})
            if any(hm2.get(h, (0, None, None))[0] == 2 for h in range(t_start - 1, t_clear + 5)):
                continue
            pre2 = hm2.get(t_start - 1)
            bpre2 = get_k_base(u2, t_start - 1)
            if pre2 is None or pre2[0] != 1 or pre2[2] is None or bpre2 is None:
                continue
            if is_cong(pre2[2], bpre2[0], bpre2[q_thresh_idx]):
                continue
            obs2 = []
            for h in range(t_start, t_clear + 5):
                rec = hm2.get(h)
                b = get_k_base(u2, h)
                if rec is not None and rec[0] == 1 and rec[2] is not None and b is not None:
                    obs2.append((h, rec[2], b[0], b[q_thresh_idx]))
            if len(obs2) >= 4:
                u2_observed = True
                for h, kv, k50, kq in obs2:
                    if is_cong(kv, k50, kq):
                        if u2_onset_h is None or h < u2_onset_h:
                            u2_onset_h = h
                        if h >= t_clear:
                            u2_post_after_clear = True
                        break

        # Classification (strictly keeping all denominators!)
        if u1_onset_h is None:
            regime = "CONTAINED"
            shadow_narrow = 0
            shadow_broad = 0
            lag_after_clear_h = None
        elif u1_onset_h >= t_clear:
            # Pure delayed post-clearance onset: upstream first hits congestion AFTER physical reopening!
            regime = "POST_CLEARANCE_SHADOW_ONSET"
            shadow_narrow = 1
            shadow_broad = 1
            lag_after_clear_h = u1_onset_h - t_clear
        else:
            # Onset occurred during active closure; check whether peak/secondary hop persists & crests AFTER clearance!
            if (peak_h >= t_clear and post_congested_any) or (u2_onset_h is not None and u2_onset_h >= t_clear):
                regime = "POST_CLEARANCE_SHADOW_PEAK_OR_HOP2"
                shadow_narrow = 0
                shadow_broad = 1
                lag_after_clear_h = max(peak_h - t_clear, (u2_onset_h - t_clear) if u2_onset_h is not None else 0)
            else:
                regime = "ACTIVE_CLOSURE_SPILLBACK"
                shadow_narrow = 0
                shadow_broad = 0
                lag_after_clear_h = 0

        # Physical dimensionless features (strictly pre-closure / baseline causal!)
        # Pre-closure demand ratio rho0 = q(t_start-1) / q_cap(U1) (or fallback to baseline q50 at t_start)
        q_cap = arc_qcap.get(u1_arc, 500.0)
        q_pre = pre_obs[1]
        if q_pre is None:
            wknd, hod = hour_epoch_to_dow_hod(t_start)
            bq = base_q.get((u1_arc, wknd, hod), [])
            q_pre = quantile(bq, 0.50) if bq else 0.0
        rho0 = min(max(q_pre / max(q_cap, 1.0), 0.0), 1.5)
        k_crit = arc_kcrit.get(u1_arc, 15.0)
        k_jam = arc_kjam.get(u1_arc, 60.0)
        # Triangular-FD dimensionless wave ratio s_back / w = (q_in / (k_jam - k_in)) / (q_cap / (k_jam - k_crit))
        # For complete downstream closure (q_inc = 0): k_in ≈ rho0 * k_crit, so:
        # s_back / w = rho0 * (k_jam - k_crit) / (k_jam - rho0 * k_crit)  (exact triangular-FD formula!)
        denom_s = max(k_jam - min(rho0, 0.95) * k_crit, 5.0)
        s_over_w = min(max(rho0 * (k_jam - k_crit) / denom_s, 0.01), 0.92)
        # Static deficit proxy: cumulative inflow demand during closure relative to link buffer proxy
        # (rho0 * dur_h), and Wave-Memory amplification Psi_wave = Phi_static / (1 - s_over_w)!
        phi_static = rho0 * dur_h
        psi_wave = phi_static / max(1.0 - s_over_w, 0.08)

        return {
            "pre_congested": pre_congested,
            "u1_onset_h": u1_onset_h,
            "peak_h": peak_h,
            "peak_dk": round(peak_dk, 2),
            "peak_k": round(peak_k, 2),
            "active_peak_dk": round(active_peak_dk, 2),
            "post_peak_dk": round(post_peak_dk, 2),
            "at_clear_congested": bool(at_clear_rec and is_cong(at_clear_rec[1], at_clear_rec[2], at_clear_rec[3])),
            "post_congested_any": post_congested_any,
            "post_strict_after_clear_cong": post_strict_after_clear_cong,
            "u2_observed": u2_observed,
            "u2_onset_h": u2_onset_h,
            "u2_post_after_clear": u2_post_after_clear,
            "regime": regime,
            "propagated": 1 if u1_onset_h is not None else 0,
            "shadow_narrow": shadow_narrow,
            "shadow_broad": shadow_broad,
            "lag_after_clear_h": lag_after_clear_h,
            "rho0": round(rho0, 4),
            "s_over_w": round(s_over_w, 4),
            "phi_static": round(phi_static, 4),
            "psi_wave": round(psi_wave, 4),
        }

    # 5. Select canonical open upstream boundary for each independent mother cluster & evaluate
    evaluable_events: list[dict] = []
    placebo_events: list[dict] = []
    sensitivity_strict_events: list[dict] = []

    excluded_no_open_u1 = 0
    excluded_low_obs = 0
    excluded_pre_cong_count = 0
    cluster_idx = 0

    for cid_root, members in sorted(clusters_map.items()):
        cluster_idx += 1
        cluster_id = f"M{cluster_idx:04d}"
        # Find candidate (closed_arc, open_u1) pairs on the upstream perimeter of this closed cluster
        # Prefer earliest t_start boundary arc whose U1 is NOT Barre during [t_start-1, t_clear+4]
        members_sorted = sorted(members, key=lambda e: (e["t_start"], -e["dur_h"], e["arc"]))
        chosen = None
        has_any_open_u1 = False
        for ep in members_sorted:
            s0 = ep["arc"]
            ts, tc = ep["t_start"], ep["t_clear"]
            for u1 in upstream_1hop.get(s0, []):
                hm_u1 = series.get(u1, {})
                if any(hm_u1.get(h, (0, None, None))[0] == 2 for h in range(ts - 1, tc + 5)):
                    continue
                has_any_open_u1 = True
                u2s = [u2 for u2 in upstream_1hop.get(u1, []) if u2 != s0]
                res = eval_episode_chain(s0, u1, u2s, ts, tc, k_floor=15.0, dk_min=5.0, q_thresh_idx=1)
                if res is not None:
                    res_strict = eval_episode_chain(s0, u1, u2s, ts, tc, k_floor=20.0, dk_min=7.0, q_thresh_idx=2)
                    chosen = (ep, u1, u2s, res, res_strict)
                    break
            if chosen is not None:
                break

        if not has_any_open_u1:
            excluded_no_open_u1 += 1
            continue
        if chosen is None:
            excluded_low_obs += 1
            continue

        ep, u1, u2s, res, res_strict = chosen
        lib_low = ep["libelle"].lower()
        is_chantier = any(st in lib_low or lib_low in st for st in chantiers_streets if len(lib_low) >= 4)
        wknd, start_hod = hour_epoch_to_dow_hod(ep["t_start"])
        rec = {
            "cluster_id": cluster_id,
            "cluster_size_arcs": len(members),
            "s0_arc": ep["arc"],
            "s0_libelle": ep["libelle"],
            "u1_arc": u1,
            "u1_libelle": arcs.get(u1, {}).get("libelle", ""),
            "t_start": ep["t_start"],
            "t_clear": ep["t_clear"],
            "dur_h": ep["dur_h"],
            "is_weekend": wknd,
            "start_hod_cest": start_hod,
            "matches_chantier_roadwork": is_chantier,
            **res,
        }
        evaluable_events.append(rec)
        if res["pre_congested"]:
            excluded_pre_cong_count += 1
        if res_strict is not None:
            sensitivity_strict_events.append({"cluster_id": cluster_id, "dur_h": ep["dur_h"], **res_strict})

        # Matched space-time permutation placebo on the EXACT same (s0, u1, u2s) & same (wknd, start_hod)!
        s0 = ep["arc"]
        dur_h = ep["dur_h"]
        for day_shift in (-7, 7, -4, 4, -3, 3, -2, 2, -1, 1):
            p_ts = ep["t_start"] + 24 * day_shift
            p_tc = p_ts + dur_h
            if (p_ts - 3) < min_h or (p_tc + 5) > max_h:
                continue
            p_wknd, _ = hour_epoch_to_dow_hod(p_ts)
            if p_wknd != wknd:
                continue
            # Ensure BOTH s0 and u1 are strictly Ouvert throughout [p_ts-2, p_tc+5]
            hm_s0 = series.get(s0, {})
            if any(hm_s0.get(h, (0, None, None))[0] != 1 for h in range(p_ts - 2, p_tc + 5)):
                continue
            pres = eval_episode_chain(s0, u1, u2s, p_ts, p_tc, k_floor=15.0, dk_min=5.0, q_thresh_idx=1)
            if pres is not None:
                placebo_events.append({
                    "cluster_id": cluster_id,
                    "s0_arc": s0,
                    "u1_arc": u1,
                    "dur_h": dur_h,
                    **pres,
                })
                break

    # 6. Aggregate scientific metrics (both ALL evaluable and CLEAN non-pre-congested causal cohort!)
    def summarize_cohort(ev_list: list[dict], *, clean_only: bool = True) -> dict:
        sub = [e for e in ev_list if (not e["pre_congested"])] if clean_only else list(ev_list)
        if not sub:
            return {"n": 0}
        prop = cluster_bootstrap_rate([(e["cluster_id"], e["propagated"]) for e in sub])
        sh_nar = cluster_bootstrap_rate([(e["cluster_id"], e["shadow_narrow"]) for e in sub])
        sh_brd = cluster_bootstrap_rate([(e["cluster_id"], e["shadow_broad"]) for e in sub])
        prop_only = [e for e in sub if e["propagated"] == 1]
        sh_nar_given_prop = cluster_bootstrap_rate([(e["cluster_id"], e["shadow_narrow"]) for e in prop_only])
        sh_brd_given_prop = cluster_bootstrap_rate([(e["cluster_id"], e["shadow_broad"]) for e in prop_only])
        # H2 blind clearance rate: upstream still congested at/after S0 reopens!
        post_blind_at_clear = cluster_bootstrap_rate([(e["cluster_id"], int(e["at_clear_congested"])) for e in prop_only])
        post_blind_after_1h = cluster_bootstrap_rate([(e["cluster_id"], int(e["post_strict_after_clear_cong"])) for e in prop_only])

        regimes: dict[str, int] = defaultdict(int)
        for e in sub:
            regimes[e["regime"]] += 1

        lags = [e["lag_after_clear_h"] for e in prop_only if e["shadow_broad"] == 1 and e["lag_after_clear_h"] is not None]
        # Dimensionless phase-diagram AUROCs (propagated and post-clearance shadow)
        y_prop = [e["propagated"] for e in sub]
        y_sh_b = [e["shadow_broad"] for e in sub]
        auroc_prop_rho0 = compute_auroc(y_prop, [e["rho0"] for e in sub])
        auroc_prop_phi = compute_auroc(y_prop, [e["phi_static"] for e in sub])
        auroc_prop_psi = compute_auroc(y_prop, [e["psi_wave"] for e in sub])
        auroc_sh_phi = compute_auroc(y_sh_b, [e["phi_static"] for e in sub])
        auroc_sh_psi = compute_auroc(y_sh_b, [e["psi_wave"] for e in sub])
        auroc_sh_sow = compute_auroc(y_sh_b, [e["s_over_w"] for e in sub])

        # Stratification by duration bin & pre-closure demand tertile
        by_dur = {}
        for label, lo, hi in (("1-2h", 1, 2), ("3-6h", 3, 6), ("7-12h", 7, 12), ("13-24h", 13, 24)):
            ds = [e for e in sub if lo <= e["dur_h"] <= hi]
            if ds:
                dp = [e for e in ds if e["propagated"] == 1]
                by_dur[label] = {
                    "n": len(ds),
                    "propagated": len(dp),
                    "prop_rate": round(len(dp) / len(ds), 4),
                    "shadow_narrow": sum(e["shadow_narrow"] for e in ds),
                    "shadow_broad": sum(e["shadow_broad"] for e in ds),
                    "shadow_broad_given_prop": round(sum(e["shadow_broad"] for e in dp) / len(dp), 4) if dp else None,
                }

        by_rho = {}
        for label, lo, hi in (("low_rho<0.30", -1.0, 0.30), ("mid_0.30-0.60", 0.30, 0.60), ("high_rho>=0.60", 0.60, 10.0)):
            rs = [e for e in sub if lo <= e["rho0"] < hi]
            if rs:
                rp = [e for e in rs if e["propagated"] == 1]
                by_rho[label] = {
                    "n": len(rs),
                    "propagated": len(rp),
                    "prop_rate": round(len(rp) / len(rs), 4),
                    "shadow_narrow": sum(e["shadow_narrow"] for e in rs),
                    "shadow_broad": sum(e["shadow_broad"] for e in rs),
                    "shadow_broad_given_prop": round(sum(e["shadow_broad"] for e in rp) / len(rp), 4) if rp else None,
                    "mean_s_over_w": round(sum(e["s_over_w"] for e in rs) / len(rs), 3),
                }

        return {
            "n": len(sub),
            "regimes": dict(regimes),
            "upstream_spillback_rate": prop,
            "post_clearance_shadow_narrow_all": sh_nar,
            "post_clearance_shadow_broad_all": sh_brd,
            "post_clearance_shadow_narrow_given_prop": sh_nar_given_prop,
            "post_clearance_shadow_broad_given_prop": sh_brd_given_prop,
            "h2_blind_at_clear_given_prop": post_blind_at_clear,
            "h2_blind_after_1h_given_prop": post_blind_after_1h,
            "shadow_lag_hours_p50_p90_max": (
                [round(quantile(lags, 0.5), 2), round(quantile(lags, 0.9), 2), max(lags)] if lags else None
            ),
            "auroc_propagation": {
                "rho0_only": round(auroc_prop_rho0, 4) if auroc_prop_rho0 is not None else None,
                "phi_static": round(auroc_prop_phi, 4) if auroc_prop_phi is not None else None,
                "psi_wave_memory": round(auroc_prop_psi, 4) if auroc_prop_psi is not None else None,
            },
            "auroc_post_clearance_shadow": {
                "phi_static": round(auroc_sh_phi, 4) if auroc_sh_phi is not None else None,
                "psi_wave_memory": round(auroc_sh_psi, 4) if auroc_sh_psi is not None else None,
                "s_over_w_only": round(auroc_sh_sow, 4) if auroc_sh_sow is not None else None,
            },
            "by_duration": by_dur,
            "by_pre_demand_rho0": by_rho,
        }

    # Stratified by planned chantier vs non-chantier
    chantier_clean = [e for e in evaluable_events if not e["pre_congested"] and e["matches_chantier_roadwork"]]
    non_chantier_clean = [e for e in evaluable_events if not e["pre_congested"] and not e["matches_chantier_roadwork"]]

    # Save full event-level scientific ledger to server disk
    (out_dir / "paris_dev_mother_events.json").write_text(
        json.dumps(evaluable_events, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "paris_dev_placebo_events.json").write_text(
        json.dumps(placebo_events, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Top 8 clearest Post-Clearance Shadow case studies (for Figure 1 / Case validation)
    top_cases = sorted(
        [e for e in evaluable_events if not e["pre_congested"] and e["shadow_broad"] == 1],
        key=lambda e: (-e["post_peak_dk"], -e["dur_h"]),
    )[:8]

    summary = {
        "stage": "v3_S1A_paris_dev_shadow_r1",
        "governance": {
            "split": "DEV_ONLY_2026-09-10_to_2026-09-30",
            "locked_test_touched": False,
            "max_auto_retry": 0,
            "independent_mother_event_clustering": "2-hop undirected graph + +/-1h temporal overlap",
            "open_upstream_requirement": "U1 strictly Ouvert throughout [t_start-1h, t_clear+4h]",
        },
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": os.uname().nodename if hasattr(os, "uname") else sys.platform,
        "fixed_denominator_ledger": {
            "dev_rows_loaded": total_rows,
            "raw_finite_open_barre_open_1_24h_episodes": len(raw_episodes),
            "independent_mother_closure_clusters": len(clusters_map),
            "excluded_no_open_u1_detector": excluded_no_open_u1,
            "excluded_insufficient_k_observability": excluded_low_obs,
            "evaluable_mother_events_total": len(evaluable_events),
            "pre_congested_at_t_start_minus_1h": excluded_pre_cong_count,
            "clean_causal_mother_events_n": len(evaluable_events) - excluded_pre_cong_count,
            "matched_placebo_events_total": len(placebo_events),
        },
        "main_results_clean_causal_cohort": summarize_cohort(evaluable_events, clean_only=True),
        "main_results_all_evaluable_unfiltered": summarize_cohort(evaluable_events, clean_only=False),
        "placebo_negative_control_clean": summarize_cohort(placebo_events, clean_only=True),
        "sensitivity_strict_threshold_k20_p95_clean": summarize_cohort(sensitivity_strict_events, clean_only=True),
        "stratified_chantier_planned_vs_unlisted": {
            "matches_chantier_n": len(chantier_clean),
            "matches_chantier_prop_rate": round(
                sum(e["propagated"] for e in chantier_clean) / max(1, len(chantier_clean)), 4
            ) if chantier_clean else None,
            "non_chantier_n": len(non_chantier_clean),
            "non_chantier_prop_rate": round(
                sum(e["propagated"] for e in non_chantier_clean) / max(1, len(non_chantier_clean)), 4
            ) if non_chantier_clean else None,
            "non_chantier_shadow_broad_given_prop": round(
                sum(e["shadow_broad"] for e in non_chantier_clean if e["propagated"] == 1)
                / max(1, sum(e["propagated"] for e in non_chantier_clean)),
                4,
            ) if any(e["propagated"] for e in non_chantier_clean) else None,
        },
        "top_post_clearance_shadow_examples": [
            {
                "cluster_id": e["cluster_id"],
                "s0": f"{e['s0_arc']} ({e['s0_libelle']})",
                "u1": f"{e['u1_arc']} ({e['u1_libelle']})",
                "dur_h": e["dur_h"],
                "start_hod": e["start_hod_cest"],
                "regime": e["regime"],
                "rho0": e["rho0"],
                "s_over_w": e["s_over_w"],
                "active_peak_dk": e["active_peak_dk"],
                "post_peak_dk": e["post_peak_dk"],
                "lag_h": e["lag_after_clear_h"],
            }
            for e in top_cases
        ],
        "timing_s": {"load_s": round(t_load, 2), "total_s": round(time.monotonic() - t0, 2)},
    }

    text = json.dumps(summary, indent=2, ensure_ascii=False)
    (out_dir / "paris_dev_shadow_summary.json").write_text(text, encoding="utf-8")
    print("===SUMMARY_JSON_START===")
    print(text)
    print("===SUMMARY_JSON_END===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
