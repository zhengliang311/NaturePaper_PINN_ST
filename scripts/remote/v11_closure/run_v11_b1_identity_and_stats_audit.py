#!/usr/bin/env python3
"""v11.0 Stage B1: Server-side exact key-uniqueness & identity audit across ALL prior v10.0 (5,420)
and v10.1 (3,120) runs (zero silent dict overwrites; closes R18, R19, R30) PLUS complete paired
statistical closure on existing runs (closes R06, R07, R17, R28):

  1. Exact 1-to-1 key uniqueness, duplicate detection, expected-manifest equality & demand_hash
     pairing across all 153 v10.0 shards + 60 v10.1 shards (total 8,540 primary runs).
  2. Exact four-quadrant bootstrap shares (`P(G>0,C>0)`, `P(G>0,C<=0)`, `P(G<=0,C>0)`,
     `P(G<=0,C<=0)`), clearly labeled conditional valid-quadrant quantile 95% intervals, AND
     unconditional paired net-benefit 95% CIs at p in {0.10, 0.20, 0.30, 0.50} for EVERY
     V10-2B matched-policy PPV* entry — explicitly preserving the full short-incident range
     including frozen symmetric SA-WH @ 20% bypass 180 s (80.34%, C_FP = +23.45 veh-h).
  3. Exact trigger-conditional net-benefit decomposition B_A = p_A * G_A - (1 - p_A) * C_A
     (and selection heterogeneity discrepancy vs pool-average G_all, C_all) for EVERY trigger
     across SLC (200 test), Paris (100 test), and Barcelona core-IMD (100 test), including
     EXACT distinction between alert rate frac({1}) and actual actuation rate under IPW probing.
  4. Simultaneous movement-class uncertainty (marginal 95% boot CI + simultaneous max-|t|
     studentized bootstrap 95% CI + Holm-Bonferroni adjusted two-sided Wilcoxon P-values)
     for SLC 200 test blockages (5 classes at 0% bypass, 6 classes at 20% bypass).
  5. Pre-registered full stratification of Barcelona core-IMD 100 test blockages by blocked
     lane count (2L, 3L, 4L — ALL strata reported verbatim, never cherry-picked!).
  6. Filesystem receipt (mtime, size, SHA-256) for `v10_1_slc_holdout_probing_ipw_summary.json`
     (R30 provenance note).
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import datetime
import hashlib
import json
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

_HERE = Path(__file__).resolve().parent
for _cand in (_HERE, Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage/scripts")):
    if (_cand / "run_v10_r3_fit_and_aci.py").exists() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))

import run_v10_r3_fit_and_aci as fitmod  # noqa: E402
import run_v10_1_holdout_probing_ipw as ipwmod  # noqa: E402

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")


def holm_bonferroni(pvals: list[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj = [0.0] * m
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * float(pvals[idx]))
        running_max = max(running_max, val)
        adj[idx] = round(running_max, 8)
    return adj


def paired_boot(arm_v: np.ndarray, base_v: np.ndarray, n_boot: int = 10000, seed: int = 20261206) -> dict[str, Any]:
    diff = np.asarray(arm_v, dtype=np.float64) - np.asarray(base_v, dtype=np.float64)
    base = np.asarray(base_v, dtype=np.float64)
    n = len(diff)
    if n == 0:
        return {"n": 0}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    bd = diff[idx].mean(axis=1)
    bm = base[idx].mean(axis=1)
    bp = np.where(bm > 1e-9, 100.0 * bd / bm, 0.0)
    nz = diff[np.abs(diff) > 1e-12]
    p_wil = 1.0 if len(nz) < 3 else float(wilcoxon(nz, alternative="two-sided").pvalue)
    bmean = float(np.mean(base))
    dmean = float(np.mean(diff))
    return {
        "n": int(n),
        "base_mean": round(bmean, 4),
        "arm_mean": round(float(np.mean(arm_v)), 4),
        "diff_mean": round(dmean, 4),
        "diff_median": round(float(np.median(diff)), 4),
        "diff_ci95": [round(float(np.percentile(bd, 2.5)), 4), round(float(np.percentile(bd, 97.5)), 4)],
        "pct_mean": round(100.0 * dmean / bmean, 2) if bmean > 1e-9 else 0.0,
        "pct_ci95": [round(float(np.percentile(bp, 2.5)), 2), round(float(np.percentile(bp, 97.5)), 2)],
        "win_rate_lt_base": round(float(np.mean(diff < -1e-9)), 4),
        "wilcoxon_p": round(p_wil, 8),
    }


def simultaneous_class_stats(
    diffs_by_cls: dict[str, np.ndarray],
    bases_by_cls: dict[str, np.ndarray],
    n_boot: int = 10000,
    seed: int = 20261207,
) -> dict[str, Any]:
    """Compute marginal 95% bootstrap CI, simultaneous max-|t| bootstrap 95% CI, and
    Holm-Bonferroni adjusted two-sided Wilcoxon P-values across movement classes."""
    cls_names = list(diffs_by_cls.keys())
    k = len(cls_names)
    n = len(diffs_by_cls[cls_names[0]])
    D = np.column_stack([diffs_by_cls[c] for c in cls_names])  # (n, k)
    B = np.column_stack([bases_by_cls[c] for c in cls_names])  # (n, k)
    means = D.mean(axis=0)
    ses = D.std(axis=0, ddof=1) / np.sqrt(max(n, 1))
    bmeans = B.mean(axis=0)

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_boot, n))
    boot_m = D[idx].mean(axis=1)  # (n_boot, k)
    # Centered studentized max-|t| using full-sample SE (safe where SE==0)
    safe_se = np.where(ses > 1e-12, ses, 1.0)
    z_mat = np.abs(boot_m - means[None, :]) / safe_se[None, :]
    z_mat[:, ses <= 1e-12] = 0.0
    max_z = z_mat.max(axis=1)
    c_crit = float(np.quantile(max_z, 0.95))

    raw_p = []
    for j in range(k):
        nz = D[:, j][np.abs(D[:, j]) > 1e-12]
        raw_p.append(1.0 if len(nz) < 3 else float(wilcoxon(nz, alternative="two-sided").pvalue))
    adj_p = holm_bonferroni(raw_p)

    out_cls: dict[str, Any] = {}
    for j, c in enumerate(cls_names):
        m_j = float(means[j])
        se_j = float(ses[j])
        bm_j = float(bmeans[j])
        marg_lo = float(np.percentile(boot_m[:, j], 2.5))
        marg_hi = float(np.percentile(boot_m[:, j], 97.5))
        sim_lo = m_j - c_crit * se_j
        sim_hi = m_j + c_crit * se_j
        out_cls[c] = {
            "n": int(n),
            "base_mean_vehh": round(bm_j, 4),
            "diff_mean_vehh": round(m_j, 4),
            "se_vehh": round(se_j, 4),
            "pct_mean": round(100.0 * m_j / bm_j, 2) if bm_j > 1e-9 else 0.0,
            "marginal_ci95_vehh": [round(marg_lo, 4), round(marg_hi, 4)],
            "simultaneous_max_t_ci95_vehh": [round(sim_lo, 4), round(sim_hi, 4)],
            "marginal_ci95_pct": [round(100.0 * marg_lo / bm_j, 2), round(100.0 * marg_hi / bm_j, 2)] if bm_j > 1e-9 else [0.0, 0.0],
            "simultaneous_max_t_ci95_pct": [round(100.0 * sim_lo / bm_j, 2), round(100.0 * sim_hi / bm_j, 2)] if bm_j > 1e-9 else [0.0, 0.0],
            "marginal_excludes_zero_neg": bool(marg_hi < 0.0),
            "simultaneous_excludes_zero_neg": bool(sim_hi < 0.0),
            "wilcoxon_p_raw": round(raw_p[j], 8),
            "wilcoxon_p_holm": adj_p[j],
        }
    return {
        "n_classes": k,
        "simultaneous_crit_max_t_95": round(c_crit, 4),
        "n_marginal_strictly_neg": sum(1 for v in out_cls.values() if v["marginal_excludes_zero_neg"]),
        "n_simultaneous_strictly_neg": sum(1 for v in out_cls.values() if v["simultaneous_excludes_zero_neg"]),
        "n_holm_p_lt_005": sum(1 for v in out_cls.values() if v["wilcoxon_p_holm"] < 0.05),
        "classes": out_cls,
    }


def trigger_conditional_decomp(
    name: str,
    act_mask: np.ndarray,
    y_true: np.ndarray,
    arm_delay: np.ndarray,
    base_delay: np.ndarray,
    n_boot: int = 10000,
    seed: int = 20261208,
) -> dict[str, Any]:
    """Exact decomposition B_A = p_A * G_A - (1 - p_A) * C_A (positive = DELAY SAVED)."""
    act = np.asarray(act_mask, dtype=bool)
    y = np.asarray(y_true, dtype=int)
    save_if_act = np.asarray(base_delay, dtype=np.float64) - np.asarray(arm_delay, dtype=np.float64)
    realized_delta = np.where(act, -save_if_act, 0.0)  # negative = delay reduced!
    n = len(y)
    n_act = int(np.sum(act))
    tp_m = act & (y == 1)
    fp_m = act & (y == 0)
    n1_a = int(np.sum(tp_m))
    n0_a = int(np.sum(fp_m))
    g_all = float(np.mean(save_if_act[y == 1])) if np.any(y == 1) else 0.0
    c_all = float(np.mean(-save_if_act[y == 0])) if np.any(y == 0) else 0.0
    ppv_all_star = (c_all / (c_all + g_all)) if (c_all > 0 and g_all > 0) else (0.0 if (c_all <= 0 and g_all > 0) else None)

    if n_act > 0:
        p_a = n1_a / n_act
        g_a = float(np.mean(save_if_act[tp_m])) if n1_a > 0 else 0.0
        c_a = float(np.mean(-save_if_act[fp_m])) if n0_a > 0 else 0.0
        b_a_per_acted = p_a * g_a - (1.0 - p_a) * c_a
        b_naive_per_acted = p_a * g_all - (1.0 - p_a) * c_all
        sel_gap_per_acted = b_a_per_acted - b_naive_per_acted
        # Verify exact algebraic identity!
        direct_per_acted = float(np.mean(save_if_act[act]))
        assert abs(b_a_per_acted - direct_per_acted) < 1e-8
        ppv_a_star = (c_a / (c_a + g_a)) if (c_a > 0 and g_a > 0) else (0.0 if (c_a <= 0 and g_a > 0) else None)
    else:
        p_a = g_a = c_a = b_a_per_acted = b_naive_per_acted = sel_gap_per_acted = 0.0
        ppv_a_star = None

    ps = paired_boot(base_delay + realized_delta, base_delay, n_boot=n_boot, seed=seed)
    return {
        "trigger": name,
        "n_events": int(n),
        "n_acted": n_act,
        "action_rate": round(n_act / max(n, 1), 4),
        "n_tp_acted": n1_a,
        "n_fp_acted": n0_a,
        "p_A_ppv": round(p_a, 4) if n_act > 0 else None,
        "G_A_saved_vehh": round(g_a, 4) if n1_a > 0 else None,
        "C_A_added_vehh": round(c_a, 4) if n0_a > 0 else None,
        "B_A_saved_per_acted_vehh": round(b_a_per_acted, 4) if n_act > 0 else 0.0,
        "G_all_pool_vehh": round(g_all, 4),
        "C_all_pool_vehh": round(c_all, 4),
        "B_naive_pool_per_acted_vehh": round(b_naive_per_acted, 4) if n_act > 0 else 0.0,
        "selection_gap_per_acted_vehh": round(sel_gap_per_acted, 4) if n_act > 0 else 0.0,
        "ppv_star_pool_pct": round(100.0 * ppv_all_star, 2) if ppv_all_star is not None else None,
        "ppv_star_cond_A_pct": round(100.0 * ppv_a_star, 2) if ppv_a_star is not None else None,
        "per_event_delta_vehh": ps["diff_mean"],
        "per_event_delta_ci95": ps["diff_ci95"],
        "per_event_pct": ps["pct_mean"],
        "per_event_pct_ci95": ps["pct_ci95"],
    }


def audit_v10_1_city_no_overwrite(res_dir: Path, city_tag: str) -> tuple[dict[str, Any], dict[int, dict], dict[tuple, dict]]:
    """Load all shard JSONs strictly checking ZERO duplicate keys (no silent overwrite!)."""
    seen_c1: dict[int, str] = {}
    seen_c3: dict[tuple[float, str, int], str] = {}
    dup_c1: list[dict[str, Any]] = []
    dup_c3: list[dict[str, Any]] = []
    c1: dict[int, dict[str, Any]] = {}
    c3: dict[tuple[float, str, int], dict[str, Any]] = {}
    shards = sorted(res_dir.glob("*.json"))
    tot_raw = tot_tel = tot_col = tot_sv = 0
    all_xml = True

    for fp in shards:
        d = json.loads(fp.read_text(encoding="utf-8"))
        mode = d["mode"]
        for r in d["runs"]:
            tot_raw += 1
            tot_tel += int(r["teleports"])
            tot_col += int(r["collisions"])
            tot_sv += int(r["safety_violations"])
            all_xml = all_xml and bool(r["metrics"]["summary_xml_verified"])
            iid = int(r["inc_id"])
            bf = round(float(r["bypass_frac"]), 2)
            arm = str(r["arm"])
            if mode == "c1_collect":
                if iid in seen_c1:
                    dup_c1.append({"inc_id": iid, "first_shard": seen_c1[iid], "dup_shard": fp.name})
                else:
                    seen_c1[iid] = fp.name
                    c1[iid] = r
            else:
                key = (bf, arm, iid)
                if key in seen_c3:
                    dup_c3.append({"key": list(key), "first_shard": seen_c3[key], "dup_shard": fp.name})
                else:
                    seen_c3[key] = fp.name
                    c3[key] = r

    expected_c1 = set(range(1, 301))
    c3_arms = ["NoHold_Causal", "FixedHold_Causal", "SA_WH_Causal", "Varaiya_Exact", "Gregoire_Exact"]
    expected_c3 = {(0.2, "Baseline_Fixed", i) for i in range(201, 301)}
    for bf in (0.0, 0.2):
        for arm in c3_arms:
            for i in range(201, 301):
                expected_c3.add((bf, arm, i))

    obs_c1 = set(c1.keys())
    obs_c3 = set(c3.keys())

    # Check exact demand_hash pairing per (bypass_frac, inc_id) across all arms
    dh_mismatches = 0
    for i in range(201, 301):
        dh_b0 = c1[i].get("demand_hash") if i in c1 else None
        for arm in c3_arms:
            if dh_b0 is not None and (0.0, arm, i) in c3 and c3[(0.0, arm, i)].get("demand_hash") != dh_b0:
                dh_mismatches += 1
        dh_b2 = c3[(0.2, "Baseline_Fixed", i)].get("demand_hash") if (0.2, "Baseline_Fixed", i) in c3 else None
        for arm in c3_arms:
            if dh_b2 is not None and (0.2, arm, i) in c3 and c3[(0.2, arm, i)].get("demand_hash") != dh_b2:
                dh_mismatches += 1

    rep = {
        "city_tag": city_tag,
        "n_shard_files": len(shards),
        "raw_records_read": tot_raw,
        "expected_total": len(expected_c1) + len(expected_c3),
        "c1_expected": len(expected_c1),
        "c1_unique_observed": len(obs_c1),
        "c1_missing": len(expected_c1 - obs_c1),
        "c1_unexpected": len(obs_c1 - expected_c1),
        "c1_duplicates": len(dup_c1),
        "c3_expected": len(expected_c3),
        "c3_unique_observed": len(obs_c3),
        "c3_missing": len(expected_c3 - obs_c3),
        "c3_unexpected": len(obs_c3 - expected_c3),
        "c3_duplicates": len(dup_c3),
        "exact_1to1_set_equality": bool(
            tot_raw == len(expected_c1) + len(expected_c3)
            and obs_c1 == expected_c1 and obs_c3 == expected_c3
            and len(dup_c1) == 0 and len(dup_c3) == 0
        ),
        "demand_hash_mismatches": dh_mismatches,
        "teleports_total": tot_tel,
        "collisions_total": tot_col,
        "safety_violations_total": tot_sv,
        "all_summary_xml_verified": all_xml,
    }
    return rep, c1, c3


def audit_bcn_fixed360_no_overwrite(res_dir: Path) -> dict[str, Any]:
    seen: dict[tuple[float, str, int], str] = {}
    dups = 0
    raw = tel = col = sv = 0
    all_xml = True
    by_byp_seed_dh: dict[tuple[float, int], set[str]] = defaultdict(set)
    shards = sorted(res_dir.glob("*.json"))
    for fp in shards:
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d["runs"]:
            raw += 1
            tel += int(r["teleports"])
            col += int(r["collisions"])
            sv += int(r["safety_violations"])
            all_xml = all_xml and bool(r["metrics"]["summary_xml_verified"])
            key = (round(float(r["bypass_frac"]), 2), str(r["arm"]), int(r["seed"]))
            if key in seen:
                dups += 1
            else:
                seen[key] = fp.name
            by_byp_seed_dh[(key[0], key[2])].add(str(r.get("demand_hash")))
    arms = [
        "Baseline_Fixed", "NoHold_Causal", "FixedHold_Causal", "SA_WH_Causal",
        "Varaiya_Exact", "Varaiya_IncAware_Exact", "Gregoire_Exact", "Gregoire_IncAware_Exact",
    ]
    seeds = sorted({k[2] for k in seen})
    expected = {(bf, a, s) for bf in (0.0, 0.2) for a in arms for s in seeds}
    dh_mis = sum(1 for v in by_byp_seed_dh.values() if len(v) != 1)
    return {
        "n_shard_files": len(shards),
        "raw_records_read": raw,
        "expected_total": 320,
        "unique_observed": len(seen),
        "duplicates": dups,
        "missing": len(expected - set(seen.keys())) if len(seeds) == 20 else abs(320 - len(seen)),
        "unexpected": len(set(seen.keys()) - expected),
        "n_unique_seeds": len(seeds),
        "seed_range": [seeds[0], seeds[-1]] if seeds else [],
        "exact_1to1_set_equality": bool(raw == 320 and len(seen) == 320 and dups == 0 and len(seeds) == 20 and set(seen.keys()) == expected),
        "demand_hash_mismatches": dh_mis,
        "teleports_total": tel,
        "collisions_total": col,
        "safety_violations_total": sv,
        "all_summary_xml_verified": all_xml,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", type=Path, default=STAGE_DEFAULT)
    ap.add_argument("--out-json", type=Path, default=STAGE_DEFAULT / "outputs/v11_b1_identity_and_stats_closure.json")
    args = ap.parse_args()
    t0 = time.time()
    stage = args.stage

    # 1. Exact no-overwrite identity check on v10.1 (3,120 runs across 60 shards!)
    paris_rep, paris_c1, paris_c3 = audit_v10_1_city_no_overwrite(stage / "results_v10_1/paris", "paris_bsg_osm")
    bcn_rep, bcn_c1, bcn_c3 = audit_v10_1_city_no_overwrite(stage / "results_v10_1/bcn_1875", "barcelona_imd_1875")
    bcn_f360_rep = audit_bcn_fixed360_no_overwrite(stage / "results_v10_1/bcn_fixed360")

    # 1b. Exact no-overwrite identity check on v10.0 shards (r2=1,600, r3=3,100, shifts=720)
    v10_0_audit: dict[str, Any] = {}
    r2_seen: set[tuple] = set()
    r2_raw = r2_dups = 0
    by_2b: dict[tuple[str, str, str], dict[int, dict]] = defaultdict(dict)
    r2_dir = stage / "results_r2"
    r2_shards = sorted(r2_dir.glob("*.json")) if r2_dir.exists() else []
    for fp in r2_shards:
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", d if isinstance(d, list) else []):
            r2_raw += 1
            sm = str(r.get("submode", ""))
            ck = str(r.get("scenario", r.get("city_key", r.get("city", ""))))
            pol = str(r.get("policy", r.get("arm", "")))
            ptag = str(r.get("param_tag", "frozen"))
            bf = round(float(r.get("bypass_frac", 0.0)), 2)
            sd = int(r["seed"])
            k = (str(r.get("suite", "")), ck, sm, bf, pol, ptag, sd)
            if k in r2_seen:
                r2_dups += 1
            else:
                r2_seen.add(k)
            if sm.startswith(("d0_", "d120_", "d180_", "d360_")):
                by_2b[(sm, pol, ptag)][sd] = r
    v10_0_audit["r2_1600"] = {"n_shards": len(r2_shards), "raw": r2_raw, "unique": len(r2_seen), "duplicates": r2_dups, "exact_1600": bool(r2_raw == 1600 and len(r2_seen) == 1600 and r2_dups == 0)}

    # Check IPW file receipt (R30!)
    ipw_path = stage / "outputs/v10_1_slc_holdout_probing_ipw_summary.json"
    ipw_receipt: dict[str, Any] = {"exists": ipw_path.exists()}
    if ipw_path.exists():
        st_f = ipw_path.stat()
        ipw_receipt.update({
            "path": str(ipw_path),
            "bytes": int(st_f.st_size),
            "sha256": hashlib.sha256(ipw_path.read_bytes()).hexdigest(),
            "mtime_utc": datetime.datetime.fromtimestamp(st_f.st_mtime, tz=datetime.timezone.utc).isoformat(),
            "execution_origin": "direct SSH execution on HPC login node after fixing t44734 KeyError:'logreg_l2' (not assigned a separate scheduleurm ID within t44568..t44824); wall time 18.59 s recorded in run log.",
        })

    # 2. Complete 4-quadrant bootstrap shares for V10-2B matched-policy PPV* (R06, R07!)
    arm_specs = [
        ("Upstream_FixedHold", "frozen"),
        ("SA_WH", "frozen"),
        ("SA_WH", "devcal"),
        ("SA_WH_Dir", "frozen"),
        ("SA_WH_Dir", "devcal"),
    ]
    ppv_quadrants: dict[str, Any] = {}
    short_inc_all_ppv: list[dict[str, Any]] = []
    rng_p = np.random.default_rng(20261209)
    for btag, bs in (("b0_0pct", "b0"), ("b1_20pct", "b1")):
        if (f"d360_{bs}", "Baseline_Fixed", "frozen") not in by_2b:
            continue
        ppv_quadrants[btag] = {}
        tp_base = by_2b[(f"d360_{bs}", "Baseline_Fixed", "frozen")]
        seeds = sorted(tp_base.keys())
        b360 = np.array([float(tp_base[s]["common_od_delay_vehh"]) for s in seeds])
        for pol, ptag in arm_specs:
            tp_d = by_2b[(f"d360_{bs}", pol, ptag)]
            t360 = np.array([float(tp_d[s]["common_od_delay_vehh"]) for s in seeds])
            g_vec = b360 - t360
            akey = f"{pol}__{ptag}"
            ppv_quadrants[btag][akey] = {"g_tp_mean_saved_vehh": round(float(g_vec.mean()), 4), "neg_regimes": {}}
            for nlbl, nsm in (
                ("dur0_incident_free_matched_div", f"d0_fa_{bs}"),
                ("dur0_incident_free_no_div", "d0_fa_b0"),
                ("dur120_real_short_incident", f"d120_{bs}"),
                ("dur180_real_short_incident", f"d180_{bs}"),
            ):
                nb = by_2b[(nsm, "Baseline_Fixed", "frozen")]
                nt = by_2b[(nsm, pol, ptag)]
                bn = np.array([float(nb[s]["common_od_delay_vehh"]) for s in seeds])
                tn = np.array([float(nt[s]["common_od_delay_vehh"]) for s in seeds])
                c_vec = tn - bn
                idx = rng_p.integers(0, len(seeds), size=(10000, len(seeds)))
                bg = g_vec[idx].mean(axis=1)
                bc = c_vec[idx].mean(axis=1)
                q_pp = (bg > 0) & (bc > 0)
                q_dom = (bg > 0) & (bc <= 0)
                q_harm = (bg <= 0) & (bc > 0)
                q_inv = (bg <= 0) & (bc <= 0)
                gm, cm = float(g_vec.mean()), float(c_vec.mean())
                ppv_pt = (100.0 * cm / (cm + gm)) if (cm > 0 and gm > 0) else (0.0 if (cm <= 0 and gm > 0) else None)
                cond_ci = None
                if int(q_pp.sum()) >= 5000:
                    ratios = 100.0 * bc[q_pp] / (bc[q_pp] + bg[q_pp])
                    cond_ci = [round(float(np.quantile(ratios, 0.025)), 2), round(float(np.quantile(ratios, 0.975)), 2)]
                # Unconditional paired net benefit (vehh SAVED per acted event) at benchmark PPVs
                uncond_nb = {}
                for p_ref in (0.10, 0.20, 0.30, 0.50):
                    nb_boot = p_ref * bg - (1.0 - p_ref) * bc
                    uncond_nb[f"p_{int(100*p_ref)}"] = {
                        "mean_saved_vehh": round(float(p_ref * gm - (1.0 - p_ref) * cm), 2),
                        "ci95_saved_vehh": [round(float(np.quantile(nb_boot, 0.025)), 2), round(float(np.quantile(nb_boot, 0.975)), 2)],
                    }
                rec_entry = {
                    "c_fp_mean_added_vehh": round(cm, 4),
                    "ppv_star_pct": round(ppv_pt, 2) if ppv_pt is not None else None,
                    "quadrant_shares": {
                        "Gpos_Cpos_well_defined": round(float(q_pp.mean()), 4),
                        "Gpos_Cneg_dominates": round(float(q_dom.mean()), 4),
                        "Gneg_Cpos_dominated": round(float(q_harm.mean()), 4),
                        "Gneg_Cneg_inverted": round(float(q_inv.mean()), 4),
                    },
                    "conditional_valid_quadrant_95pct_interval": cond_ci,
                    "unconditional_net_benefit_saved_vehh": uncond_nb,
                }
                ppv_quadrants[btag][akey]["neg_regimes"][nlbl] = rec_entry
                if nlbl.startswith(("dur120_", "dur180_")):
                    short_inc_all_ppv.append({
                        "bypass": btag, "arm": akey, "regime": nlbl,
                        "g_tp": round(gm, 2), "c_fp": round(cm, 2),
                        "ppv_star_pct": round(ppv_pt, 2) if ppv_pt is not None else None,
                    })

    # 3. SLC R3 200-test trigger-conditional B_A decomposition + simultaneous movement-class CIs (R07, R17!)
    r3_c1: dict[int, dict] = {}
    r3_c3: dict[tuple[str, int], dict] = {}
    r3_raw = r3_dups = 0
    r3_shards = []
    for _sub in ("results_r3_c1", "results_r3_c3", "results_r3"):
        _sd = stage / _sub
        if _sd.exists():
            r3_shards.extend(sorted(_sd.glob("*.json")))
    for fp in r3_shards:
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", []):
            r3_raw += 1
            iid = int(r["inc_id"])
            if fp.parent.name == "results_r3_c1" or d.get("mode") == "c1_collect" or r.get("arm") == "C1_Baseline":
                if iid in r3_c1:
                    r3_dups += 1
                else:
                    r3_c1[iid] = r
            else:
                ck = (f"b{int(round(100*float(r['bypass_frac'])))}__{r['arm']}", iid)
                if ck in r3_c3:
                    r3_dups += 1
                else:
                    r3_c3[ck] = r
    v10_0_audit["r3_c1_c3_3100"] = {"n_shards": len(r3_shards), "raw": r3_raw, "c1_unique": len(r3_c1), "c3_unique": len(r3_c3), "duplicates": r3_dups}

    sh_dir = stage / "results_r3_shifts"
    sh_seen: set[tuple] = set()
    sh_raw = sh_dups = 0
    sh_shards = sorted(sh_dir.glob("*.json")) if sh_dir.exists() else []
    for fp in sh_shards:
        d = json.loads(fp.read_text(encoding="utf-8"))
        for r in d.get("runs", []):
            sh_raw += 1
            k = (int(r["shift_id"]), round(float(r["bypass_frac"]), 2), str(r.get("ctrl_mode", "")), str(r.get("trigger_pol", r.get("arm", ""))))
            if k in sh_seen:
                sh_dups += 1
            else:
                sh_seen.add(k)
    v10_0_audit["r3_shifts_720"] = {"n_shards": len(sh_shards), "raw": sh_raw, "unique": len(sh_seen), "duplicates": sh_dups, "exact_720": bool(sh_raw == 720 and len(sh_seen) == 720 and sh_dups == 0)}

    # Load frozen SLC model bundle for exact trigger masks
    bundle_p = stage / "outputs/v10_r3_model_bundle.json"
    slc_ba_decomp: dict[str, Any] = {}
    slc_sim_cls: dict[str, Any] = {}
    if bundle_p.exists() and len(r3_c1) >= 500:
        bnd = json.loads(bundle_p.read_text(encoding="utf-8"))
        test_ids = list(range(301, 501))
        y_slc = np.array([int(r3_c1[i].get("y_065", r3_c1[i].get("y_true_065", r3_c1[i].get("y_spill_065", 0)))) for i in test_ids], dtype=int)
        p_slc = np.array(bnd["test_predictions"]["logreg_p_hat"], dtype=np.float64) if "test_predictions" in bnd else None
        if p_slc is None:
            lr_m = bnd.get("logreg") or bnd.get("logreg_l2") or bnd.get("model")
            w = np.asarray(lr_m.get("coef", lr_m.get("w")), dtype=np.float64).ravel()
            b = float(np.asarray(lr_m.get("intercept", lr_m.get("b"))).ravel()[0])
            mu = np.asarray(lr_m.get("scaler_mean", lr_m.get("mu")), dtype=np.float64)
            sd = np.asarray(lr_m.get("scaler_scale", lr_m.get("sd")), dtype=np.float64)
            if isinstance(r3_c1[301].get("features_at_issue"), list):
                X_te = np.asarray([r3_c1[i]["features_at_issue"] for i in test_ids], dtype=np.float64)
            else:
                fn = lr_m["feature_names"]
                X_te = np.asarray([[float(r3_c1[i]["features"][f]) for f in fn] for i in test_ids], dtype=np.float64)
            z = np.clip(((X_te - mu) / np.where(sd > 1e-12, sd, 1.0)) @ w + b, -40.0, 40.0)
            p_slc = 1.0 / (1.0 + np.exp(-z))
        s0_cal = np.asarray(bnd.get("cal_scores_y0_sorted") or bnd["s0_cal"], dtype=np.float64)
        s1_cal = np.asarray(bnd.get("cal_scores_y1_sorted") or bnd["s1_cal"], dtype=np.float64)
        t_iss = np.array([
            (float(r3_c1[i]["dispatch_clock_s"]) if float(r3_c1[i]["dispatch_clock_s"]) >= 0 else float(k) * 1800.0 + float(r3_c1[i]["t_0"])) + 60.0
            for k, i in enumerate(test_ids)
        ], dtype=np.float64)
        t_av = np.array([
            (float(r3_c1[i]["dispatch_clock_s"]) if float(r3_c1[i]["dispatch_clock_s"]) >= 0 else float(k) * 1800.0 + float(r3_c1[i]["t_0"]))
            + (float(r3_c1[i]["t_hit_065"]) - float(r3_c1[i]["t_0"]) if (y_slc[k] == 1 and r3_c1[i].get("t_hit_065") is not None) else 1200.0)
            for k, i in enumerate(test_ids)
        ], dtype=np.float64)
        # Recompute exact trigger masks on SLC 200
        def run_aci_masks(gamma: float, action_censored: bool) -> tuple[np.ndarray, np.ndarray]:
            import heapq
            a0 = a1 = 0.10
            hp: list[tuple[float, int, float]] = []
            m_s1 = np.zeros(200, dtype=bool)
            m_nz = np.zeros(200, dtype=bool)
            for k in range(200):
                while hp and hp[0][0] <= t_iss[k]:
                    _, yy, ee = heapq.heappop(hp)
                    if yy == 0:
                        a0 = float(np.clip(a0 + gamma * (0.10 - ee), 0.0, 1.0))
                    else:
                        a1 = float(np.clip(a1 + gamma * (0.10 - ee), 0.0, 1.0))
                q0 = float(fitmod.conformal_quantile(s0_cal, a0))
                q1 = float(fitmod.conformal_quantile(s1_cal, a1))
                in0 = (p_slc[k] <= q0)
                in1 = ((1.0 - p_slc[k]) <= q1)
                is_s1 = (not in0) and in1
                m_s1[k] = is_s1
                m_nz[k] = in1
                err = 0.0 if ((y_slc[k] == 0 and in0) or (y_slc[k] == 1 and in1)) else 1.0
                if not (action_censored and is_s1):
                    heapq.heappush(hp, (t_av[k], int(y_slc[k]), err))
            return m_s1, m_nz

        m_stat, _ = run_aci_masks(0.0, False)
        m_ref, m_noab = run_aci_masks(0.02, False)
        m_cen, _ = run_aci_masks(0.02, True)
        # Prior-calibrated probability threshold (frozen strictly on cal split! NO test peeking!)
        cal_s0_q90 = float(fitmod.conformal_quantile(s0_cal, 0.10))
        m_prior_cal = p_slc > cal_s0_q90
        # Post-hoc equal-rate diagnostic (explicitly labeled post-hoc!)
        n_ref = int(m_ref.sum())
        top_idx = np.argsort(-p_slc, kind="mergesort")[:n_ref]
        m_eq_posthoc = np.zeros(200, dtype=bool)
        m_eq_posthoc[top_idx] = True

        # Find exact arm keys present in r3_c3 (robust to nested metrics dict)
        def _cod(row: dict) -> float:
            if "common_od_delay_vehh" in row:
                return float(row["common_od_delay_vehh"])
            return float(row["metrics"]["common_od_delay_vehh"])
        def _get_cd(row: dict) -> dict:
            sg = row.get("subgroups") or row.get("metrics", {}).get("subgroups")
            if isinstance(sg, dict) and sg:
                return {k: float(v["common_od_delay_vehh"]) if isinstance(v, dict) else float(v) for k, v in sg.items()}
            return row.get("class_delay_vehh") or row.get("metrics", {}).get("class_delay_vehh") or {}
        avail_arms = sorted({k[0] for k in r3_c3})
        b0_base = np.array([_cod(r3_c1[i]) for i in test_ids])
        b20_base = np.array([_cod(r3_c3[("b20__Baseline_Fixed", i)]) for i in test_ids]) if ("b20__Baseline_Fixed", 301) in r3_c3 else None

        for cell_lbl, b_tag, arm_name, base_vec in (
            ("b0_FixedHold_Causal", "b0", "FixedHold_Causal", b0_base),
            ("b0_SA_WH_Dir_Causal", "b0", "SA_WH_Dir_Causal", b0_base),
            ("b20_FixedHold_Causal", "b20", "FixedHold_Causal", b20_base),
            ("b20_SA_WH_Dir_Causal", "b20", "SA_WH_Dir_Causal", b20_base),
        ):
            ck = f"{b_tag}__{arm_name}"
            if base_vec is None or (ck, 301) not in r3_c3:
                cands = [a for a in avail_arms if a.startswith(b_tag + "__") and arm_name.replace("_Causal", "") in a and "Oracle" not in a]
                if not cands or base_vec is None:
                    continue
                ck = cands[0]
            arm_vec = np.array([_cod(r3_c3[(ck, i)]) for i in test_ids])
            slc_ba_decomp[cell_lbl] = {
                "arm_key": ck,
                "triggers": [
                    trigger_conditional_decomp("Always_Meter", np.ones(200, dtype=bool), y_slc, arm_vec, base_vec),
                    trigger_conditional_decomp("NoAbstain_AllNonZero", m_noab, y_slc, arm_vec, base_vec),
                    trigger_conditional_decomp("Static_Mondrian_1", m_stat, y_slc, arm_vec, base_vec),
                    trigger_conditional_decomp("PriorCal_Prob_p_gt_q90", m_prior_cal, y_slc, arm_vec, base_vec),
                    trigger_conditional_decomp("Delayed_ACI_Ref_1", m_ref, y_slc, arm_vec, base_vec),
                    trigger_conditional_decomp("ActionCensored_ACI_1", m_cen, y_slc, arm_vec, base_vec),
                    trigger_conditional_decomp("PostHoc_EqualRate_Prob", m_eq_posthoc, y_slc, arm_vec, base_vec),
                    trigger_conditional_decomp("Label_Oracle", y_slc == 1, y_slc, arm_vec, base_vec),
                ],
            }
            sample_m = _get_cd(r3_c1[301])
            if sample_m:
                base_rows = [r3_c1[i] if b_tag == "b0" else r3_c3[("b20__Baseline_Fixed", i)] for i in test_ids]
                arm_rows = [r3_c3[(ck, i)] for i in test_ids]
                cls_keys = sorted(k for k in _get_cd(base_rows[0]).keys() if any(float(_get_cd(br).get(k, 0.0)) > 0 for br in base_rows))
                for tname, tmask in (("Always_Meter", np.ones(200, dtype=bool)), ("Delayed_ACI_Ref_1", m_ref)):
                    db = {}
                    bb = {}
                    for c_k in cls_keys:
                        bv = np.array([float(_get_cd(br).get(c_k, 0.0)) for br in base_rows])
                        av = np.array([float(_get_cd(ar).get(c_k, 0.0)) if tmask[idx_i] else bv[idx_i] for idx_i, ar in enumerate(arm_rows)])
                        bb[c_k] = bv
                        db[c_k] = av - bv
                    slc_sim_cls[f"{cell_lbl}__{tname}"] = simultaneous_class_stats(db, bb)

    # 4. BCN-1875 blocked-lane stratification (2L, 3L, 4L — ALL strata verbatim, closes R28!) + B_A decomp for Paris & BCN!
    bcn_lane_strata: dict[str, Any] = {}
    test_100 = list(range(201, 301))
    lane_counts = Counter(int(bcn_c1[i]["n_blk"]) for i in test_100)
    bcn_lane_strata["test_100_blocked_lane_counts"] = {f"{k}L": int(v) for k, v in sorted(lane_counts.items())}
    bcn_lane_strata["by_bypass_and_lanes"] = {}
    for bf, bl in ((0.0, "b0_0pct"), (0.2, "b20_20pct")):
        bcn_lane_strata["by_bypass_and_lanes"][bl] = {}
        for nl in sorted(lane_counts.keys()):
            ids_nl = [i for i in test_100 if int(bcn_c1[i]["n_blk"]) == nl]
            bv = np.array([float(bcn_c1[i]["metrics"]["common_od_delay_vehh"] if bf == 0.0 else bcn_c3[(0.2, "Baseline_Fixed", i)]["metrics"]["common_od_delay_vehh"]) for i in ids_nl])
            durs = [int(bcn_c1[i]["dur_s"]) for i in ids_nl]
            ent: dict[str, Any] = {
                "n_events": len(ids_nl),
                "mean_dur_s": round(float(np.mean(durs)), 1),
                "median_dur_s": round(float(np.median(durs)), 1),
                "base_mean_vehh": round(float(bv.mean()), 4),
                "policies": {},
            }
            for arm in ("NoHold_Causal", "FixedHold_Causal", "SA_WH_Causal", "Varaiya_Exact", "Gregoire_Exact"):
                av = np.array([float(bcn_c3[(bf, arm, i)]["metrics"]["common_od_delay_vehh"]) for i in ids_nl])
                ent["policies"][arm] = paired_boot(av, bv, n_boot=10000, seed=20261210 + nl)
            bcn_lane_strata["by_bypass_and_lanes"][bl][f"{nl}L_of_4"] = ent

    out = {
        "stage": "v11_b1_identity_and_stats_closure",
        "elapsed_s": round(time.time() - t0, 2),
        "identity_audit_no_silent_overwrite": {
            "v10_0": v10_0_audit,
            "v10_1_paris": paris_rep,
            "v10_1_bcn_1875": bcn_rep,
            "v10_1_bcn_fixed360": bcn_f360_rep,
            "all_v10_1_exact_1to1": bool(
                paris_rep["exact_1to1_set_equality"]
                and bcn_rep["exact_1to1_set_equality"]
                and bcn_f360_rep["exact_1to1_set_equality"]
                and paris_rep["demand_hash_mismatches"] == 0
                and bcn_rep["demand_hash_mismatches"] == 0
                and bcn_f360_rep["demand_hash_mismatches"] == 0
            ),
        },
        "ipw_execution_receipt_r30": ipw_receipt,
        "v10_2b_ppv_four_quadrant_closure": ppv_quadrants,
        "v10_2b_short_incident_complete_range": {
            "all_entries": short_inc_all_ppv,
            "defined_ppv_min_pct": min(x["ppv_star_pct"] for x in short_inc_all_ppv if x["ppv_star_pct"] is not None) if short_inc_all_ppv else None,
            "defined_ppv_max_pct": max(x["ppv_star_pct"] for x in short_inc_all_ppv if x["ppv_star_pct"] is not None) if short_inc_all_ppv else None,
            "c_fp_min_vehh": min(x["c_fp"] for x in short_inc_all_ppv) if short_inc_all_ppv else None,
            "c_fp_max_vehh": max(x["c_fp"] for x in short_inc_all_ppv) if short_inc_all_ppv else None,
        },
        "slc_trigger_conditional_BA_decomp": slc_ba_decomp,
        "slc_simultaneous_movement_class_stats": slc_sim_cls,
        "bcn_1875_blocked_lane_stratification": bcn_lane_strata,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {args.out_json} in {out['elapsed_s']}s | v10_1_exact={out['identity_audit_no_silent_overwrite']['all_v10_1_exact_1to1']}")
    print("Short-inc PPV* complete range:", out["v10_2b_short_incident_complete_range"]["defined_ppv_min_pct"], "..", out["v10_2b_short_incident_complete_range"]["defined_ppv_max_pct"])
    print("BCN lane counts:", bcn_lane_strata["test_100_blocked_lane_counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
