#!/usr/bin/env python3
"""v10.0 Stage V10-4: Single Canonical Server-Side Statistical Compilation & Integrity Auditor.

Executes STRICTLY on HPC over the complete raw JSON shards so local figure/SI/manuscript scripts
perform ZERO new statistical calculations. Uses deterministic RNG seeds for every 10,000-resample
percentile bootstrap 95% CI and 10,000-resample two-sided Monte Carlo sign-flip test, plus SciPy
exact/asymptotic Wilcoxon signed-rank tests.

Audits & aggregates:
  1. Read-only v9 dynamic closed-loop shard check (`v9_closed_loop_results_v2`, 20 files = 1,000 runs)
     fixing the per-shift vs per-alert unit splice explicitly!
  2. V10-2A true movement-level Varaiya (2013 Eq. 21) & Gregoire (2015 Alg. 1) across 3 OSM cities.
  3. V10-2B strictly matched-policy, matched-parameter, matched-bypass break-even PPV (`dur=0,120,180,360`).
  4. V10-3 same-target, same-clock online bridge:
       - C1 (`500` runs) + C2 forecast & delayed-feedback Mondrian ACI summary
       - C3 (`2,600` single-incident runs): exact counterfactual pairing across ALL trigger rules,
         pure unconfounded `2x2` Bypass x Controller factorial contrasts, causal vs oracle exit lag,
         and 6-class directional equity
       - C3 continuous 90-min (5,400-s) multi-event live-predictor shifts (with explicit per-shift
         and per-incident units + exit-queue & arrival throughput characterization of tail episodes).
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import time
from typing import Any

import numpy as np
from scipy.stats import wilcoxon

SG_KEYS = ("main_affected", "main_opposing", "crit_cross", "upstream_cross", "downstream_cross", "bypass_diverted")


def paired_stats(
    vals_treat: np.ndarray,
    vals_base: np.ndarray,
    n_boot: int = 10_000,
    seed: int = 20261205,
) -> dict[str, Any]:
    """Paired treatment-minus-baseline summary with 10,000-resample percentile bootstrap 95% CIs,
    10,000-resample Monte Carlo two-sided sign-flip P, and two-sided Wilcoxon signed-rank P."""
    t_arr = np.asarray(vals_treat, dtype=np.float64)
    b_arr = np.asarray(vals_base, dtype=np.float64)
    assert len(t_arr) == len(b_arr) and len(t_arr) > 0
    n = len(t_arr)
    diff = t_arr - b_arr
    rng = np.random.default_rng(seed)

    idx = rng.integers(0, n, size=(n_boot, n))
    boot_diff_mean = np.mean(diff[idx], axis=1)
    boot_diff_med = np.median(diff[idx], axis=1)
    boot_b_mean = np.mean(b_arr[idx], axis=1)
    boot_pct = np.where(np.abs(boot_b_mean) > 1e-9, 100.0 * boot_diff_mean / boot_b_mean, 0.0)

    mean_t = float(np.mean(t_arr))
    mean_b = float(np.mean(b_arr))
    mean_d = float(np.mean(diff))
    med_d = float(np.median(diff))
    pct_d = (100.0 * mean_d / mean_b) if abs(mean_b) > 1e-9 else 0.0

    # Two-sided 10,000-resample Monte Carlo sign-flip P-value (with +1 smoothing)
    obs_abs = abs(mean_d)
    if obs_abs < 1e-12:
        p_flip = 1.0
    else:
        signs = rng.choice(np.array([-1.0, 1.0]), size=(n_boot, n))
        perm_means = np.abs(np.mean(signs * diff[None, :], axis=1))
        p_flip = float((np.sum(perm_means >= obs_abs - 1e-12) + 1) / (n_boot + 1))

    nz = diff[np.abs(diff) > 1e-12]
    if len(nz) >= 1:
        try:
            _, p_wil = wilcoxon(nz, alternative="two-sided", method="auto")
            p_wil = float(p_wil)
        except Exception:
            p_wil = None
    else:
        p_wil = 1.0

    return {
        "n": int(n),
        "treat_mean": round(mean_t, 4),
        "treat_sd": round(float(np.std(t_arr, ddof=1)) if n > 1 else 0.0, 4),
        "treat_median": round(float(np.median(t_arr)), 4),
        "treat_iqr": [round(float(np.quantile(t_arr, 0.25)), 4), round(float(np.quantile(t_arr, 0.75)), 4)],
        "base_mean": round(mean_b, 4),
        "base_median": round(float(np.median(b_arr)), 4),
        "diff_mean": round(mean_d, 4),
        "diff_mean_pct_boot_95ci": [round(float(np.quantile(boot_diff_mean, 0.025)), 4), round(float(np.quantile(boot_diff_mean, 0.975)), 4)],
        "diff_median": round(med_d, 4),
        "diff_iqr": [round(float(np.quantile(diff, 0.25)), 4), round(float(np.quantile(diff, 0.75)), 4)],
        "diff_median_pct_boot_95ci": [round(float(np.quantile(boot_diff_med, 0.025)), 4), round(float(np.quantile(boot_diff_med, 0.975)), 4)],
        "pct_change_of_mean": round(pct_d, 2),
        "pct_change_pct_boot_95ci": [round(float(np.quantile(boot_pct, 0.025)), 2), round(float(np.quantile(boot_pct, 0.975)), 2)],
        "win_rate_lt_base": round(float(np.mean(diff < -1e-9)), 4),
        "tie_rate": round(float(np.mean(np.abs(diff) <= 1e-9)), 4),
        "mc_sign_flip_p_10k": float(f"{p_flip:.4e}"),
        "wilcoxon_two_sided_p": float(f"{p_wil:.4e}") if p_wil is not None else None,
        "ci_method": "percentile_bootstrap_10000",
    }


def _check_manifest(observed_keys: list[tuple], expected_keys: list[tuple], label: str) -> dict[str, Any]:
    obs_c = Counter(observed_keys)
    dups = {str(k): v for k, v in obs_c.items() if v > 1}
    obs_s, exp_s = set(observed_keys), set(expected_keys)
    miss = sorted(exp_s - obs_s)
    unexp = sorted(obs_s - exp_s)
    ok = (len(dups) == 0 and len(miss) == 0 and len(unexp) == 0 and len(observed_keys) == len(expected_keys))
    if not ok:
        raise RuntimeError(f"[{label}] Manifest FAILED: exp={len(expected_keys)} obs={len(observed_keys)} dup={len(dups)} miss={len(miss)} unexp={len(unexp)}")
    return {
        "label": label,
        "expected": len(expected_keys),
        "observed": len(observed_keys),
        "missing": 0,
        "unexpected": 0,
        "duplicates": 0,
        "exact_set_equality": True,
    }


def audit_v9_closed_loop_readonly(v9_dir: Path) -> dict[str, Any]:
    """Read-only verification of existing v9 1,000-run exogenous-alert stress test shards."""
    files = sorted(v9_dir.glob("v9_cl_*.json"))
    runs: list[dict[str, Any]] = []
    shard_meta = []
    for fp in files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        rs = d.get("runs", [])
        runs.extend(rs)
        shard_meta.append({
            "file": fp.name,
            "task_id": d.get("task_id", ""),
            "n_runs": len(rs),
            "sha256_12": hashlib.sha256(fp.read_bytes()).hexdigest()[:12],
        })
    keys = [(r["control_mode"], int(r["shift_seed"]), r["trigger_policy"]) for r in runs]
    modes = sorted({r["control_mode"] for r in runs})
    strats = sorted({r["trigger_policy"] for r in runs})
    sids = sorted({int(r["shift_seed"]) for r in runs})
    exp = [(m, s, st) for m in modes for s in sids for st in strats]
    man = _check_manifest(keys, exp, "v9_closed_loop_readonly")

    # Verify 100% demand hash pairing within (control_mode, shift_seed)
    dh_groups: dict[tuple[str, int], set[str]] = defaultdict(set)
    for r in runs:
        if "demand_hash" in r:
            dh_groups[(r["control_mode"], int(r["shift_seed"]))].add(str(r["demand_hash"]))
    dh_ok = all(len(v) == 1 for v in dh_groups.values()) if dh_groups else None

    by_m_s = {(r["control_mode"], int(r["shift_seed"]), r["trigger_policy"]): r for r in runs}
    unit_corrected = {}
    for m in modes:
        unit_corrected[m] = {}
        b_all = np.array([float(by_m_s[(m, s, "Baseline_Fixed_NeverMeter")]["common_od_delay_vehh"]) for s in sids])
        for st in strats:
            if st == "Baseline_Fixed_NeverMeter":
                continue
            t_all = np.array([float(by_m_s[(m, s, st)]["common_od_delay_vehh"]) for s in sids])
            unit_corrected[m][st] = {
                "per_shift_vehh": paired_stats(t_all, b_all, seed=901),
                "per_alert_slot_div3_vehh": paired_stats(t_all / 3.0, b_all / 3.0, seed=901),
                "n_gt_500_vehh": int(np.sum(t_all > 500.0)),
                "base_n_gt_500_vehh": int(np.sum(b_all > 500.0)),
            }

    return {
        "reclassification_note": (
            "Auxiliary empirically parameterized exogenous-alert stress test (pre-sampled CA Info-2 confusion strings, "
            "Y=0 mapped to zero blockage, 30-s activation). Superseded for same-target, same-clock validation by V10-3."
        ),
        "raw_xml_note": "Temporary tripinfo.xml/summary.xml files were deleted inside worker try/finally during v9 execution; verification covers all 20 immutable shard JSONs.",
        "n_shard_files": len(files),
        "manifest": man,
        "demand_hash_invariant": dh_ok,
        "teleports_total": sum(int(r.get("teleports", 0)) for r in runs),
        "safety_violations_total": sum(int(r.get("safety_violations", 0)) for r in runs),
        "collisions_total": sum(int(r.get("collisions", 0)) for r in runs),
        "unit_corrected_vs_baseline": unit_corrected,
        "shards": shard_meta,
    }


def analyze_v10_r2(res_dir: Path, manifest_path: Path) -> dict[str, Any]:
    exp_rows = [json.loads(ln) for ln in manifest_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    key_fn = lambda r: (
        r["suite"], r["scenario"], r["submode"], r["param_tag"], r["policy"],
        round(float(r["bypass_frac"]), 4), int(r["inc_enabled"]), int(r["false_alarm_trigger"]),
        int(r["inc_dur_s"]), int(r["diversion_window_active"]), int(r["seed"]),
    )
    exp_keys = [key_fn(r) for r in exp_rows]

    runs: list[dict[str, Any]] = []
    shard_files = sorted(res_dir.glob("v10_2*.json"))
    worker_shas = set()
    mov_lanes_by_city = {}
    for fp in shard_files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        worker_shas.add(d.get("worker_sha256_16", ""))
        if d.get("mov_usable_lanes_from_net"):
            mov_lanes_by_city[d["scenario"]] = d["mov_usable_lanes_from_net"]
        runs.extend(d["runs"])

    obs_keys = [key_fn(r) for r in runs]
    man = _check_manifest(obs_keys, exp_keys, "v10_r2_all")

    assert all(r.get("summary_xml_verified") is True for r in runs), "Unverified summary.xml in V10-2!"
    assert sum(int(r["teleports"]) for r in runs) == 0, "Teleports in V10-2!"
    assert sum(int(r["safety_violations"]) for r in runs) == 0, "Safety violations in V10-2!"
    assert all(int(r["max_link_cont_green_zone"]) <= int(r["g_max_zone"]) for r in runs), "Max-green exceeded in V10-2!"

    # Check exact demand_hash invariance across policies sharing (suite, scenario, submode, seed)
    dh_map: dict[tuple, set[str]] = defaultdict(set)
    for r in runs:
        dh_map[(r["suite"], r["scenario"], r["submode"], int(r["seed"]))].add(r["demand_hash"])
    # For dir_b0 on SLC, compare against main_b0 Baseline_Fixed demand_hash too!
    assert all(len(v) == 1 for v in dh_map.values()), "Demand hash mismatch across paired policies in V10-2!"

    # --- V10-2A: True movement-level pressure benchmarks ---
    r2a = [r for r in runs if r["suite"] == "v10_2a_movement_mp"]
    by_2a: dict[tuple[str, str, str], dict[int, dict]] = defaultdict(dict)
    for r in r2a:
        by_2a[(r["scenario"], r["submode"], r["policy"])][int(r["seed"])] = r

    table_2a: dict[str, Any] = {}
    for scen in sorted({r["scenario"] for r in r2a}):
        table_2a[scen] = {}
        for sm in sorted({r["submode"] for r in r2a if r["scenario"] == scen}):
            base_sm = "main_b0" if sm == "dir_b0" else sm
            base_dict = by_2a[(scen, base_sm, "Baseline_Fixed")]
            seeds = sorted(base_dict.keys())
            b_pos = np.array([base_dict[s]["common_od_delay_vehh"] for s in seeds])
            b_sig = np.array([base_dict[s]["signed_excess_vehh"] for s in seeds])
            b_sys = np.array([base_dict[s]["total_sys_time_vehh"] for s in seeds])
            sm_out = {
                "n_seeds": len(seeds),
                "baseline_pos_excess_mean_vehh": round(float(np.mean(b_pos)), 4),
                "baseline_signed_excess_mean_vehh": round(float(np.mean(b_sig)), 4),
                "baseline_total_sys_time_mean_vehh": round(float(np.mean(b_sys)), 4),
                "baseline_crit_lockup_pct_mean": round(float(np.mean([base_dict[s]["crit_lockup_pct"] for s in seeds])), 3),
                "policies": {},
            }
            for pol in sorted({r["policy"] for r in r2a if r["scenario"] == scen and r["submode"] == sm}):
                if pol == "Baseline_Fixed":
                    continue
                pd = by_2a[(scen, sm, pol)]
                assert [pd[s]["demand_hash"] for s in seeds] == [base_dict[s]["demand_hash"] for s in seeds]
                t_pos = np.array([pd[s]["common_od_delay_vehh"] for s in seeds])
                t_sig = np.array([pd[s]["signed_excess_vehh"] for s in seeds])
                t_sys = np.array([pd[s]["total_sys_time_vehh"] for s in seeds])
                sgs = {}
                for k in SG_KEYS:
                    if base_dict[seeds[0]]["subgroups"][k]["n_veh"] == 0 and pd[seeds[0]]["subgroups"][k]["n_veh"] == 0:
                        continue
                    sgs[k] = paired_stats(
                        np.array([pd[s]["subgroups"][k]["common_od_delay_vehh"] for s in seeds]),
                        np.array([base_dict[s]["subgroups"][k]["common_od_delay_vehh"] for s in seeds]),
                        seed=201,
                    )
                sm_out["policies"][pol] = {
                    "pos_excess_vehh": paired_stats(t_pos, b_pos, seed=202),
                    "signed_excess_vehh": paired_stats(t_sig, b_sig, seed=203),
                    "total_sys_time_vehh": paired_stats(t_sys, b_sys, seed=204),
                    "crit_lockup_pct_mean": round(float(np.mean([pd[s]["crit_lockup_pct"] for s in seeds])), 3),
                    "collisions_total": sum(int(pd[s]["collisions"]) for s in seeds),
                    "max_cont_green_zone": max(int(pd[s]["max_link_cont_green_zone"]) for s in seeds),
                    "subgroups_pos_excess_vehh": sgs,
                }
            table_2a[scen][sm] = sm_out

    # --- V10-2B: Strictly matched-policy, matched-parameter, matched-bypass break-even PPV ---
    r2b = [r for r in runs if r["suite"] == "v10_2b_matched_ppv"]
    by_2b: dict[tuple[str, str, str], dict[int, dict]] = defaultdict(dict)
    for r in r2b:
        by_2b[(r["submode"], r["policy"], r["param_tag"])][int(r["seed"])] = r

    # Check baseline physical spillback rate for dur=0, 120, 180, 360
    dur_spill_audit = {}
    for sm in sorted({r["submode"] for r in r2b}):
        bd = by_2b[(sm, "Baseline_Fixed", "frozen")]
        seeds = sorted(bd.keys())
        dur_spill_audit[sm] = {
            "n_seeds": len(seeds),
            "inc_dur_s": bd[seeds[0]]["inc_dur_s"],
            "bypass_frac": bd[seeds[0]]["bypass_frac"],
            "div_on": bd[seeds[0]]["diversion_window_active"],
            "base_mean_vehh": round(float(np.mean([bd[s]["common_od_delay_vehh"] for s in seeds])), 4),
            "mean_max_crit_rho": round(float(np.mean([bd[s]["max_crit_rho_observed"] for s in seeds])), 4),
            "n_spill_ge_065": sum(int(bd[s]["crit_spill_ge_065"]) for s in seeds),
        }

    # Matched-policy PPV* table: every arm compared STRICTLY to its OWN (policy, param_tag, bypass_frac)!
    matched_ppv_table = {}
    arm_specs = [
        ("Upstream_FixedHold", "frozen"),
        ("SA_WH", "frozen"),
        ("SA_WH", "devcal"),
        ("SA_WH_Dir", "frozen"),
        ("SA_WH_Dir", "devcal"),
    ]
    rng_p = np.random.default_rng(20261209)
    for btag, bval in (("b0_0pct", 0.0), ("b1_20pct", 0.20)):
        bs = "b0" if bval == 0.0 else "b1"
        matched_ppv_table[btag] = {}
        tp_base = by_2b[(f"d360_{bs}", "Baseline_Fixed", "frozen")]
        seeds = sorted(tp_base.keys())
        b360 = np.array([tp_base[s]["common_od_delay_vehh"] for s in seeds])
        for pol, ptag in arm_specs:
            tp_d = by_2b[(f"d360_{bs}", pol, ptag)]
            t360 = np.array([tp_d[s]["common_od_delay_vehh"] for s in seeds])
            g_tp_vec = b360 - t360  # positive = delay SAVED on propagating 360-s incident!
            arm_key = f"{pol}__{ptag}"
            arm_entry: dict[str, Any] = {
                "tp_d360_vs_base_vehh": paired_stats(t360, b360, seed=301),
                "g_tp_mean_saved_vehh": round(float(np.mean(g_tp_vec)), 4),
                "neg_regimes": {},
            }
            for neg_lbl, neg_sm in (
                ("dur0_incident_free_matched_div", f"d0_fa_{bs}"),
                ("dur0_incident_free_no_div", "d0_fa_b0"),
                ("dur120_real_short_incident", f"d120_{bs}"),
                ("dur180_real_short_incident", f"d180_{bs}"),
            ):
                nb = by_2b[(neg_sm, "Baseline_Fixed", "frozen")]
                nt = by_2b[(neg_sm, pol, ptag)]
                bn = np.array([nb[s]["common_od_delay_vehh"] for s in seeds])
                tn = np.array([nt[s]["common_od_delay_vehh"] for s in seeds])
                c_fp_vec = tn - bn  # positive = delay ADDED on negative/short event!
                c_m = float(np.mean(c_fp_vec))
                g_m = float(np.mean(g_tp_vec))
                # Bootstrap PPV* over paired seeds
                idx = rng_p.integers(0, len(seeds), size=(10_000, len(seeds)))
                bc = np.mean(c_fp_vec[idx], axis=1)
                bg = np.mean(g_tp_vec[idx], axis=1)
                valid_ppv = (bc > 0.0) & (bg > 0.0)
                if c_m > 0.0 and g_m > 0.0:
                    ppv_star = c_m / (c_m + g_m)
                    ppv_status = "well_defined"
                elif c_m <= 0.0 and g_m > 0.0:
                    ppv_star = 0.0
                    ppv_status = "dominates_both_tp_and_neg"
                elif g_m <= 0.0 and c_m >= 0.0:
                    ppv_star = None
                    ppv_status = "never_breaks_even_tp_harmful"
                else:
                    ppv_star = None
                    ppv_status = "inverted_neg_gain_tp_harm"
                ppv_ci = (
                    [round(float(np.quantile(bc[valid_ppv] / (bc[valid_ppv] + bg[valid_ppv]), 0.025)), 4),
                     round(float(np.quantile(bc[valid_ppv] / (bc[valid_ppv] + bg[valid_ppv]), 0.975)), 4)]
                    if int(np.sum(valid_ppv)) >= 5000 else None
                )
                # Illustrative algebraic expected value at CA Info-2 prevalence 0.0895 & {1} PPV 0.2669 (labeled clearly!)
                ev_always_ca = 0.0895 * (-g_m) + (1.0 - 0.0895) * c_m
                ev_single1_ca_per_acted = 0.2669 * (-g_m) + (1.0 - 0.2669) * c_m
                arm_entry["neg_regimes"][neg_lbl] = {
                    "neg_submode": neg_sm,
                    "neg_vs_base_vehh": paired_stats(tn, bn, seed=302),
                    "c_fp_mean_added_vehh": round(c_m, 4),
                    "ppv_star": round(ppv_star, 4) if ppv_star is not None else None,
                    "ppv_star_pct": round(100.0 * ppv_star, 2) if ppv_star is not None else None,
                    "ppv_star_status": ppv_status,
                    "ppv_star_boot_valid_frac": round(float(np.mean(valid_ppv)), 4),
                    "ppv_star_pct_boot_95ci": [round(100.0 * x, 2) for x in ppv_ci] if ppv_ci else None,
                    "illustrative_ca_always_ev_vehh": round(ev_always_ca, 4),
                    "illustrative_ca_single1_ev_per_acted_vehh": round(ev_single1_ca_per_acted, 4),
                }
            matched_ppv_table[btag][arm_key] = arm_entry

    return {
        "n_shard_files": len(shard_files),
        "worker_sha256_16": sorted(worker_shas),
        "manifest": man,
        "all_summary_xml_verified": True,
        "teleports_total": 0,
        "safety_violations_total": 0,
        "collisions_total": sum(int(r["collisions"]) for r in runs),
        "demand_hash_invariant": True,
        "net_xml_usable_lanes": mov_lanes_by_city,
        "v10_2a_movement_level_pressure": table_2a,
        "v10_2b_baseline_spillback_by_duration": dur_spill_audit,
        "v10_2b_matched_policy_ppv": matched_ppv_table,
    }


def analyze_v10_r3(stage_dir: Path) -> dict[str, Any]:
    # 1. C1 manifest check
    c1_exp = [json.loads(ln) for ln in (stage_dir / "manifests/v10_r3_c1_expected_manifest.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    c1_runs = []
    for fp in sorted((stage_dir / "results_r3_c1").glob("v10_r3_c1_*.json")):
        c1_runs.extend(json.loads(fp.read_text(encoding="utf-8"))["runs"])
    m_c1 = _check_manifest(
        [(int(r["inc_id"]), round(float(r["bypass_frac"]), 4), r["arm"]) for r in c1_runs],
        [(int(r["inc_id"]), round(float(r["bypass_frac"]), 4), r["arm"]) for r in c1_exp],
        "v10_r3_c1",
    )

    # 2. C3 single-incident manifest check
    c3_exp = [json.loads(ln) for ln in (stage_dir / "manifests/v10_r3_c3_expected_manifest.jsonl").read_text(encoding="utf-8").splitlines() if ln.strip()]
    c3_runs = []
    for fp in sorted((stage_dir / "results_r3_c3").glob("v10_r3_c3_*.json")):
        c3_runs.extend(json.loads(fp.read_text(encoding="utf-8"))["runs"])
    m_c3 = _check_manifest(
        [(int(r["inc_id"]), round(float(r["bypass_frac"]), 4), r["arm"]) for r in c3_runs],
        [(int(r["inc_id"]), round(float(r["bypass_frac"]), 4), r["arm"]) for r in c3_exp],
        "v10_r3_c3",
    )

    all_inc = c1_runs + c3_runs
    assert all(r["summary_xml_verified"] is True for r in all_inc)
    assert sum(int(r["teleports"]) for r in all_inc) == 0
    assert sum(int(r["safety_violations"]) for r in all_inc) == 0
    assert all(int(r["max_link_cont_green_zone"]) <= int(r["g_max_zone"]) for r in all_inc)

    # Index test incidents 301..500 by (bypass_frac, arm, inc_id)
    idx_inc: dict[tuple[float, str, int], dict] = {}
    for r in all_inc:
        iid = int(r["inc_id"])
        if 301 <= iid <= 500:
            idx_inc[(round(float(r["bypass_frac"]), 2), r["arm"], iid)] = r

    # Verify exact demand_hash pairing within each (bypass_frac, inc_id)
    for bf in (0.0, 0.20):
        for iid in range(301, 501):
            bhash = idx_inc[(bf, "Baseline_Fixed", iid)]["demand_hash"]
            for arm in ("FixedHold_Causal", "SA_WH_Dir_Causal", "FixedHold_OracleExit", "SA_WH_Dir_OracleExit", "Varaiya_Exact", "Gregoire_Exact"):
                assert idx_inc[(bf, arm, iid)]["demand_hash"] == bhash, f"Demand hash mismatch bf={bf} iid={iid} arm={arm}"

    # Load C2 forecast & live delayed ACI decisions
    c2 = json.loads((stage_dir / "outputs/v10_r3_forecast_and_aci_summary.json").read_text(encoding="utf-8"))
    dec_by_id = {int(d["inc_id"]): d for d in c2["per_incident_test_decisions"]}
    test_ids = list(range(301, 501))
    nom_ids = [i for i in test_ids if dec_by_id[i]["regime"] == "test_nominal"]
    srg_ids = [i for i in test_ids if dec_by_id[i]["regime"] == "test_surge_15pct"]
    y0_ids = [i for i in test_ids if dec_by_id[i]["y_true"] == 0]
    y1_ids = [i for i in test_ids if dec_by_id[i]["y_true"] == 1]

    # Causal clearance exit lag audit
    exit_lags = {}
    for bf in (0.0, 0.20):
        for arm in ("FixedHold_Causal", "SA_WH_Dir_Causal"):
            lags = [int(idx_inc[(bf, arm, i)]["causal_exit_lag_s"]) for i in test_ids if idx_inc[(bf, arm, i)]["causal_exit_lag_s"] is not None]
            reasons = Counter(idx_inc[(bf, arm, i)]["causal_exit_reason"] for i in test_ids)
            exit_lags[f"b{int(bf*100)}_{arm}"] = {
                "median_lag_s": round(float(np.median(lags)), 1),
                "iqr_lag_s": [round(float(np.quantile(lags, 0.25)), 1), round(float(np.quantile(lags, 0.75)), 1)],
                "mean_lag_s": round(float(np.mean(lags)), 1),
                "exit_reasons": dict(reasons),
            }

    # Exact paired counterfactual decision-policy evaluation across the PURE 2x2 factorial!
    trigger_rules = {
        "Always_Meter": lambda d: True,
        "NoAbstain_AllNonZero_ACI": lambda d: d["set_aci_ref_g02"] in ("{1}", "{0,1}"),
        "Static_Mondrian_1": lambda d: d["set_static"] == "{1}",
        "Delayed_ACI_Ref_g02_1": lambda d: d["set_aci_ref_g02"] == "{1}",
        "Delayed_ACI_Ref_g05_1": lambda d: d["set_aci_ref_g05"] == "{1}",
        "Delayed_ACI_ActionCensored_g02_1": lambda d: d["set_aci_cen_g02"] == "{1}",
        "GBDT_Delayed_ACI_Ref_1": lambda d: d["set_gbdt_aci_ref"] == "{1}",
        "EqualRate_Prob_Cal": lambda d: d["act_eqrate_cal"] == 1,
        "EqualRate_Prob_MatchedTest": lambda d: d["act_eqrate_matched_test"] == 1,
        "LabelOracle_SameRule": lambda d: d["y_true"] == 1,
    }

    factorial_2x2: dict[str, Any] = {}
    for bf in (0.0, 0.20):
        for arm in ("FixedHold_Causal", "SA_WH_Dir_Causal", "FixedHold_OracleExit", "SA_WH_Dir_OracleExit"):
            cell_k = f"b{int(bf*100)}_{arm}"
            cell_out: dict[str, Any] = {}
            for rname, rfn in trigger_rules.items():
                acted_map = {i: bool(rfn(dec_by_id[i])) for i in test_ids}
                slices = {}
                for sl_name, sl_ids in (("all_200", test_ids), ("nominal_100", nom_ids), ("surge_100", srg_ids), ("y0_real_nonprop", y0_ids), ("y1_real_prop", y1_ids)):
                    bv = np.array([idx_inc[(bf, "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in sl_ids])
                    tv = np.array([idx_inc[(bf, arm if acted_map[i] else "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in sl_ids])
                    av = np.array([idx_inc[(bf, arm, i)]["common_od_delay_vehh"] for i in sl_ids])
                    bs = np.array([idx_inc[(bf, "Baseline_Fixed", i)]["signed_excess_vehh"] for i in sl_ids])
                    ts = np.array([idx_inc[(bf, arm if acted_map[i] else "Baseline_Fixed", i)]["signed_excess_vehh"] for i in sl_ids])
                    n_act = sum(1 for i in sl_ids if acted_map[i])
                    tp = sum(1 for i in sl_ids if acted_map[i] and dec_by_id[i]["y_true"] == 1)
                    fp = n_act - tp
                    slices[sl_name] = {
                        "n": len(sl_ids),
                        "n_acted": n_act,
                        "act_rate": round(n_act / max(1, len(sl_ids)), 4),
                        "tp": tp, "fp": fp,
                        "ppv": round(tp / n_act, 4) if n_act > 0 else None,
                        "vs_baseline_pos_vehh": paired_stats(tv, bv, seed=401),
                        "vs_baseline_signed_vehh": paired_stats(ts, bs, seed=402),
                        "vs_always_meter_pos_vehh": paired_stats(tv, av, seed=403),
                    }
                # Subgroup equity across all 200 test incidents
                sgs_all = {}
                for k in SG_KEYS:
                    b_sg = np.array([idx_inc[(bf, "Baseline_Fixed", i)]["subgroups"][k]["common_od_delay_vehh"] for i in test_ids])
                    t_sg = np.array([idx_inc[(bf, arm if acted_map[i] else "Baseline_Fixed", i)]["subgroups"][k]["common_od_delay_vehh"] for i in test_ids])
                    if float(np.max(b_sg)) == 0.0 and float(np.max(t_sg)) == 0.0:
                        continue
                    sgs_all[k] = paired_stats(t_sg, b_sg, seed=404)
                cell_out[rname] = {"slices": slices, "subgroups_all_200_pos_vehh": sgs_all}

            # Direct head-to-head: Delayed_ACI_Ref_g02_1 vs EqualRate_Prob_MatchedTest & vs Static_Mondrian_1
            t_aci = np.array([idx_inc[(bf, arm if dec_by_id[i]["set_aci_ref_g02"] == "{1}" else "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
            t_eqm = np.array([idx_inc[(bf, arm if dec_by_id[i]["act_eqrate_matched_test"] == 1 else "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
            t_eqc = np.array([idx_inc[(bf, arm if dec_by_id[i]["act_eqrate_cal"] == 1 else "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
            t_sta = np.array([idx_inc[(bf, arm if dec_by_id[i]["set_static"] == "{1}" else "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
            t_noa = np.array([idx_inc[(bf, arm if dec_by_id[i]["set_aci_ref_g02"] in ("{1}", "{0,1}") else "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
            cell_out["head_to_head_all_200"] = {
                "aci_ref_g02_vs_eqrate_matched_test": paired_stats(t_aci, t_eqm, seed=410),
                "aci_ref_g02_vs_eqrate_cal": paired_stats(t_aci, t_eqc, seed=411),
                "aci_ref_g02_vs_static_mondrian": paired_stats(t_aci, t_sta, seed=412),
                "aci_ref_g02_vs_noabstain": paired_stats(t_aci, t_noa, seed=413),
            }
            factorial_2x2[cell_k] = cell_out

    # Continuous movement-level MP comparators on same 200 held-out incidents
    mp_comp = {}
    for bf in (0.0, 0.20):
        bv = np.array([idx_inc[(bf, "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
        for arm in ("Varaiya_Exact", "Gregoire_Exact"):
            tv = np.array([idx_inc[(bf, arm, i)]["common_od_delay_vehh"] for i in test_ids])
            mp_comp[f"b{int(bf*100)}_{arm}"] = {
                "all_200_vs_base": paired_stats(tv, bv, seed=420),
                "y0_vs_base": paired_stats(
                    np.array([idx_inc[(bf, arm, i)]["common_od_delay_vehh"] for i in y0_ids]),
                    np.array([idx_inc[(bf, "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in y0_ids]), seed=421,
                ),
                "y1_vs_base": paired_stats(
                    np.array([idx_inc[(bf, arm, i)]["common_od_delay_vehh"] for i in y1_ids]),
                    np.array([idx_inc[(bf, "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in y1_ids]), seed=422,
                ),
            }

    # Pure UNCONFOUNDED 2x2 Factorial Contrasts (holding controller fixed for bypass & bypass fixed for controller!)
    pure_2x2_contrasts = {}
    for trig in ("Always_Meter", "Delayed_ACI_Ref_g02_1", "LabelOracle_SameRule"):
        rfn = trigger_rules[trig]
        def _vec(bf_v: float, arm_v: str) -> np.ndarray:
            return np.array([idx_inc[(bf_v, arm_v if rfn(dec_by_id[i]) else "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
        b0_base = np.array([idx_inc[(0.0, "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
        b1_base = np.array([idx_inc[(0.20, "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in test_ids])
        fh0, fh1 = _vec(0.0, "FixedHold_Causal"), _vec(0.20, "FixedHold_Causal")
        sd0, sd1 = _vec(0.0, "SA_WH_Dir_Causal"), _vec(0.20, "SA_WH_Dir_Causal")
        pure_2x2_contrasts[trig] = {
            "baseline_bypass_only_b20_minus_b0": paired_stats(b1_base, b0_base, seed=430),
            "bypass_effect_given_FixedHold_b20_minus_b0": paired_stats(fh1, fh0, seed=431),
            "bypass_effect_given_SA_WH_Dir_b20_minus_b0": paired_stats(sd1, sd0, seed=432),
            "ctrl_effect_given_b0_SA_WH_Dir_minus_FixedHold": paired_stats(sd0, fh0, seed=433),
            "ctrl_effect_given_b20_SA_WH_Dir_minus_FixedHold": paired_stats(sd1, fh1, seed=434),
            "interaction_ctrl_x_bypass": paired_stats((sd1 - fh1), (sd0 - fh0), seed=435),
            "delta_vs_own_base_bypass_given_FixedHold": paired_stats((fh1 - b1_base), (fh0 - b0_base), seed=436),
            "delta_vs_own_base_bypass_given_SA_WH_Dir": paired_stats((sd1 - b1_base), (sd0 - b0_base), seed=437),
        }

    # Matched-target empirical PPV* directly from the SAME 200 real incidents!
    same_target_ppv = {}
    for bf in (0.0, 0.20):
        for arm in ("FixedHold_Causal", "SA_WH_Dir_Causal"):
            c_fp = float(np.mean([idx_inc[(bf, arm, i)]["common_od_delay_vehh"] - idx_inc[(bf, "Baseline_Fixed", i)]["common_od_delay_vehh"] for i in y0_ids]))
            g_tp = float(np.mean([idx_inc[(bf, "Baseline_Fixed", i)]["common_od_delay_vehh"] - idx_inc[(bf, arm, i)]["common_od_delay_vehh"] for i in y1_ids]))
            ppv_s = (c_fp / (c_fp + g_tp)) if (c_fp > 0 and g_tp > 0) else (0.0 if (c_fp <= 0 and g_tp > 0) else None)
            same_target_ppv[f"b{int(bf*100)}_{arm}"] = {
                "n_y0": len(y0_ids), "n_y1": len(y1_ids),
                "c_fp_mean_added_vehh_real_y0": round(c_fp, 4),
                "g_tp_mean_saved_vehh_real_y1": round(g_tp, 4),
                "ppv_star_pct": round(100.0 * ppv_s, 2) if ppv_s is not None else None,
            }

    # 3. Continuous 90-min (5,400-s) live-predictor multi-event shifts (if present!)
    shift_man_p = stage_dir / "manifests/v10_r3_shifts_expected_manifest.jsonl"
    shift_out = None
    if shift_man_p.exists():
        sh_exp = [json.loads(ln) for ln in shift_man_p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        sh_runs = []
        for fp in sorted((stage_dir / "results_r3_shifts").glob("v10_r3_sh_*.json")):
            sh_runs.extend(json.loads(fp.read_text(encoding="utf-8"))["runs"])
        m_sh = _check_manifest(
            [(int(r["shift_id"]), round(float(r["bypass_frac"]), 2), r["ctrl_mode"], r["trigger_pol"]) for r in sh_runs],
            [(int(r["shift_id"]), round(float(r["bypass_frac"]), 2), r["ctrl_mode"], r["trigger_pol"]) for r in sh_exp],
            "v10_r3_continuous_shifts",
        )
        assert all(r["summary_xml_verified"] is True for r in sh_runs)
        assert sum(int(r["teleports"]) for r in sh_runs) == 0
        assert sum(int(r["safety_violations"]) for r in sh_runs) == 0
        assert all(int(r["max_link_cont_green_zone"]) <= int(r["g_max_zone"]) for r in sh_runs)

        sh_idx = {(round(float(r["bypass_frac"]), 2), r["ctrl_mode"], r["trigger_pol"], int(r["shift_id"])): r for r in sh_runs}
        sids = sorted({int(r["shift_id"]) for r in sh_runs})
        nom_s = [s for s in sids if sh_idx[(0.0, "FixedHold", "Baseline_Fixed", s)]["regime"] == "nominal"]
        srg_s = [s for s in sids if sh_idx[(0.0, "FixedHold", "Baseline_Fixed", s)]["regime"] == "surge_15pct"]

        sh_cells: dict[str, Any] = {}
        tail_trajs = []
        for bf in (0.0, 0.20):
            base_map = {s: sh_idx[(bf, "FixedHold", "Baseline_Fixed", s)] for s in sids}
            for cm in ("FixedHold", "SA_WH_Dir"):
                ck = f"b{int(bf*100)}_{cm}"
                sh_cells[ck] = {}
                for tp in ("Always_Meter", "EqualRate_Prob", "Live_Conformal_1", "Oracle_TrueLabel"):
                    if (bf, cm, tp, sids[0]) not in sh_idx:
                        continue
                    sl_dict = {}
                    for sn, sl in (("all_40", sids), ("nominal_20", nom_s), ("surge_20", srg_s)):
                        bv = np.array([base_map[s]["common_od_delay_vehh"] for s in sl])
                        tv = np.array([sh_idx[(bf, cm, tp, s)]["common_od_delay_vehh"] for s in sl])
                        av = np.array([sh_idx[(bf, cm, "Always_Meter", s)]["common_od_delay_vehh"] for s in sl])
                        for s in sl:
                            assert sh_idx[(bf, cm, tp, s)]["demand_hash"] == base_map[s]["demand_hash"]
                        sl_dict[sn] = {
                            "n_shifts": len(sl),
                            "n_incidents_total": 3 * len(sl),
                            "n_acted_total": sum(int(sh_idx[(bf, cm, tp, s)]["n_acted"]) for s in sl),
                            "per_shift_vs_base_vehh": paired_stats(tv, bv, seed=501),
                            "per_incident_div3_vs_base_vehh": paired_stats(tv / 3.0, bv / 3.0, seed=501),
                            "per_shift_vs_always_vehh": paired_stats(tv, av, seed=502),
                            "n_gt_300_vehh": int(np.sum(tv > 300.0)),
                            "n_gt_500_vehh": int(np.sum(tv > 500.0)),
                            "base_n_gt_300_vehh": int(np.sum(bv > 300.0)),
                            "base_n_gt_500_vehh": int(np.sum(bv > 500.0)),
                            "mean_end_halted_zone": round(float(np.mean([sh_idx[(bf, cm, tp, s)]["end_halted_zone"] for s in sl])), 2),
                            "mean_last_10min_arrived": round(float(np.mean([sh_idx[(bf, cm, tp, s)]["last_10min_arrived"] for s in sl])), 1),
                        }
                    sh_cells[ck][tp] = sl_dict
                # Save up to 4 example trajectories (nominal shift 1 + highest-delay shift!)
                worst_s = max(sids, key=lambda s: base_map[s]["common_od_delay_vehh"])
                for ex_s in sorted({1, worst_s}):
                    for tp_e in ("Baseline_Fixed", "Always_Meter", "Live_Conformal_1"):
                        rr = base_map[ex_s] if tp_e == "Baseline_Fixed" else sh_idx.get((bf, cm, tp_e, ex_s))
                        if rr and rr.get("traj_60s"):
                            tail_trajs.append({
                                "cell": ck, "shift_id": ex_s, "trigger_pol": tp_e,
                                "delay_vehh": rr["common_od_delay_vehh"],
                                "end_halted_zone": rr["end_halted_zone"],
                                "last_10min_arrived": rr["last_10min_arrived"],
                                "traj_60s": rr["traj_60s"],
                            })

        # Compact per-shift matrix for Fig 5 / Source Data
        per_shift_compact = []
        for s in sids:
            row = {"shift_id": s, "regime": sh_idx[(0.0, "FixedHold", "Baseline_Fixed", s)]["regime"], "load_factor": sh_idx[(0.0, "FixedHold", "Baseline_Fixed", s)]["load_factor"]}
            for bf in (0.0, 0.20):
                bt = f"b{int(bf*100)}"
                row[f"{bt}_base_vehh"] = sh_idx[(bf, "FixedHold", "Baseline_Fixed", s)]["common_od_delay_vehh"]
                row[f"{bt}_base_n_pos"] = sum(sh_idx[(bf, "FixedHold", "Baseline_Fixed", s)]["ev_y_065"])
                for cm in ("FixedHold", "SA_WH_Dir"):
                    for tp in ("Always_Meter", "EqualRate_Prob", "Live_Conformal_1", "Oracle_TrueLabel"):
                        if (bf, cm, tp, s) in sh_idx:
                            row[f"{bt}_{cm}_{tp}_vehh"] = sh_idx[(bf, cm, tp, s)]["common_od_delay_vehh"]
                            row[f"{bt}_{cm}_{tp}_nact"] = sh_idx[(bf, cm, tp, s)]["n_acted"]
            per_shift_compact.append(row)

        shift_out = {
            "manifest": m_sh,
            "all_summary_xml_verified": True,
            "teleports_total": 0,
            "safety_violations_total": 0,
            "collisions_total": sum(int(r["collisions"]) for r in sh_runs),
            "cells_2x2": sh_cells,
            "per_shift_compact": per_shift_compact,
            "example_trajectories_60s": tail_trajs[:16],
        }

    # Compact per-incident test summary (200 rows) for un-subsampled Source Data!
    per_inc_compact = []
    for i in test_ids:
        d = dec_by_id[i]
        per_inc_compact.append({
            "inc_id": i,
            "regime": d["regime"],
            "n_blk": d["n_blk"],
            "dur_s": d["dur_s"],
            "load_factor": d["load_factor"],
            "y_true_065": d["y_true"],
            "p_lr": d["p_lr"],
            "set_static": d["set_static"],
            "set_aci_ref_g02": d["set_aci_ref_g02"],
            "set_aci_cen_g02": d["set_aci_cen_g02"],
            "act_eqrate_matched": d["act_eqrate_matched_test"],
            "b0_base_vehh": idx_inc[(0.0, "Baseline_Fixed", i)]["common_od_delay_vehh"],
            "b0_fh_causal_vehh": idx_inc[(0.0, "FixedHold_Causal", i)]["common_od_delay_vehh"],
            "b0_sd_causal_vehh": idx_inc[(0.0, "SA_WH_Dir_Causal", i)]["common_od_delay_vehh"],
            "b0_varaiya_vehh": idx_inc[(0.0, "Varaiya_Exact", i)]["common_od_delay_vehh"],
            "b0_gregoire_vehh": idx_inc[(0.0, "Gregoire_Exact", i)]["common_od_delay_vehh"],
            "b20_base_vehh": idx_inc[(0.20, "Baseline_Fixed", i)]["common_od_delay_vehh"],
            "b20_fh_causal_vehh": idx_inc[(0.20, "FixedHold_Causal", i)]["common_od_delay_vehh"],
            "b20_sd_causal_vehh": idx_inc[(0.20, "SA_WH_Dir_Causal", i)]["common_od_delay_vehh"],
            "b20_varaiya_vehh": idx_inc[(0.20, "Varaiya_Exact", i)]["common_od_delay_vehh"],
            "b20_gregoire_vehh": idx_inc[(0.20, "Gregoire_Exact", i)]["common_od_delay_vehh"],
        })

    return {
        "manifests": {"c1": m_c1, "c3_single_incident": m_c3},
        "all_summary_xml_verified": True,
        "teleports_total": 0,
        "safety_violations_total": 0,
        "collisions_total": sum(int(r["collisions"]) for r in all_inc),
        "demand_hash_invariant": True,
        "forecast_and_aci": {k: v for k, v in c2.items() if k != "per_incident_test_decisions"},
        "causal_exit_lag_audit": exit_lags,
        "same_target_empirical_ppv_star": same_target_ppv,
        "factorial_2x2_single_incident_200": factorial_2x2,
        "movement_mp_200": mp_comp,
        "pure_2x2_factorial_contrasts": pure_2x2_contrasts,
        "continuous_90min_live_shifts": shift_out,
        "per_incident_200_compact": per_inc_compact,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-dir", default="/home/zhengliang01/scheduleurm_work/v10_sumo_stage")
    ap.add_argument("--v9-cl-dir", default="/home/zhengliang01/scheduleurm_work/v8_sumo_stage/v9_closed_loop_results_v2")
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    sdir = Path(args.stage_dir)
    out = {
        "stage": "V10_4_canonical_server_side_master_statistics",
        "bootstrap_resamples": 10_000,
        "ci_method": "percentile_bootstrap_10000",
        "sign_flip_method": "monte_carlo_two_sided_10000",
        "v9_closed_loop_readonly_audit": audit_v9_closed_loop_readonly(Path(args.v9_cl_dir)),
        "v10_r2": analyze_v10_r2(sdir / "results_r2", sdir / "manifests/v10_r2_expected_manifest.jsonl"),
        "v10_r3_same_clock_bridge": analyze_v10_r3(sdir),
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    op = Path(args.out_json)
    op.parent.mkdir(parents=True, exist_ok=True)
    op.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({
        "ok": True,
        "out_bytes": op.stat().st_size,
        "v9_runs": out["v9_closed_loop_readonly_audit"]["manifest"]["observed"],
        "r2_runs": out["v10_r2"]["manifest"]["observed"],
        "r3_c1": out["v10_r3_same_clock_bridge"]["manifests"]["c1"]["observed"],
        "r3_c3": out["v10_r3_same_clock_bridge"]["manifests"]["c3_single_incident"]["observed"],
        "r3_shifts": out["v10_r3_same_clock_bridge"]["continuous_90min_live_shifts"]["manifest"]["observed"] if out["v10_r3_same_clock_bridge"]["continuous_90min_live_shifts"] else 0,
        "elapsed_s": out["elapsed_s"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
