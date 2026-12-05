#!/usr/bin/env python3
"""Merge and statistically verify all 20 Stage E2 dynamic closed-loop SUMO shards (1,000 continuous
5,400-s real-OSM shifts = 3,000 operational alert episodes)."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import time

import numpy as np


def paired_bootstrap_diff(base_vals: np.ndarray, pol_vals: np.ndarray, n_boot: int = 10000, seed: int = 20261205) -> dict:
    rng = np.random.default_rng(seed)
    n = len(base_vals)
    diff = pol_vals - base_vals
    mean_diff = float(np.mean(diff))
    mean_base = float(np.mean(base_vals))
    ens_pct = 100.0 * mean_diff / max(1e-9, mean_base)
    idx = rng.integers(0, n, size=(n_boot, n))
    b_diff = np.mean(diff[idx], axis=1)
    b_pct = 100.0 * np.sum(diff[idx], axis=1) / np.maximum(1e-9, np.sum(base_vals[idx], axis=1))
    d_lo, d_hi = np.quantile(b_diff, [0.025, 0.975])
    p_lo, p_hi = np.quantile(b_pct, [0.025, 0.975])
    # Exact two-sided sign-flip permutation p-value on shift-level paired differences
    signs = rng.choice(np.array([-1.0, 1.0]), size=(n_boot, n))
    perm_m = np.mean(signs * diff[None, :], axis=1)
    p_perm = float((1 + np.sum(np.abs(perm_m) >= abs(mean_diff) - 1e-12)) / (n_boot + 1))
    win_frac = float(np.mean(pol_vals < base_vals - 1e-9))
    tie_frac = float(np.mean(np.abs(pol_vals - base_vals) <= 1e-9))
    return {
        "n_shifts": int(n),
        "mean_diff_vehh_per_shift": round(mean_diff, 4),
        "diff_ci95_vehh_per_shift": [round(float(d_lo), 4), round(float(d_hi), 4)],
        "mean_diff_vehh_per_alert": round(mean_diff / 3.0, 4),
        "diff_ci95_vehh_per_alert": [round(float(d_lo) / 3.0, 4), round(float(d_hi) / 3.0, 4)],
        "ens_pct": round(ens_pct, 3),
        "ens_pct_ci95": [round(float(p_lo), 3), round(float(p_hi), 3)],
        "paired_perm_p": float(f"{p_perm:.6e}"),
        "win_frac_strict": round(win_frac, 4),
        "tie_frac": round(tie_frac, 4),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards-dir", required=True)
    ap.add_argument("--out-json", required=True)
    args = ap.parse_args()

    t0 = time.monotonic()
    sdir = Path(args.shards_dir)
    files = sorted(sdir.glob("v9_cl_*.json"))
    all_runs = []
    for fp in files:
        d = json.loads(fp.read_text(encoding="utf-8"))
        all_runs.extend(d.get("runs", []))

    seen = set()
    dups = 0
    for r in all_runs:
        key = (r["control_mode"], r["trigger_policy"], int(r["shift_seed"]))
        if key in seen:
            dups += 1
        seen.add(key)

    audit = {
        "n_shard_files": len(files),
        "n_runs_total": len(all_runs),
        "n_unique_keys": len(seen),
        "n_duplicate_keys": dups,
        "all_summary_xml_verified": all(bool(r["summary_xml_verified"]) for r in all_runs),
        "global_teleports_total": sum(int(r["teleports"]) for r in all_runs),
        "global_safety_violations_total": sum(int(r["safety_violations"]) for r in all_runs),
        "global_max_cont_green_violation_count": sum(int(r["max_cont_green_violation"]) for r in all_runs),
        "global_max_cont_green_observed": max((int(r["max_link_cont_green"]) for r in all_runs), default=0),
        "global_collisions_total": sum(int(r["collisions"]) for r in all_runs),
    }

    # Verify identical demand hashes across all 5 policies for every (control_mode, shift_seed)
    by_ms: dict[tuple[str, int], set[str]] = defaultdict(set)
    for r in all_runs:
        by_ms[(r["control_mode"], int(r["shift_seed"]))].add(str(r["demand_hash"]))
    audit["decoupled_demand_invariance_verified"] = all(len(v) == 1 for v in by_ms.values())

    by_mode: dict[str, dict[str, dict[int, dict]]] = defaultdict(lambda: defaultdict(dict))
    for r in all_runs:
        by_mode[r["control_mode"]][r["trigger_policy"]][int(r["shift_seed"])] = r

    modes_out = {}
    for mode, pol_map in sorted(by_mode.items()):
        base_map = pol_map["Baseline_Fixed_NeverMeter"]
        seeds = sorted(base_map.keys())
        base_arr = np.array([base_map[s]["common_od_delay_vehh"] for s in seeds], dtype=np.float64)

        # Realized stream counts across the 100 shifts (300 alert episodes)
        tot_eps = len(seeds) * 3
        tot_inc = sum(base_map[s]["n_true_incidents"] for s in seeds)
        pol_res = {}
        for pol, smap in sorted(pol_map.items()):
            arr = np.array([smap[s]["common_od_delay_vehh"] for s in seeds], dtype=np.float64)
            n_trig = sum(smap[s]["n_triggers"] for s in seeds)
            n_tp = sum(smap[s]["n_tp"] for s in seeds)
            n_fp = sum(smap[s]["n_fp"] for s in seeds)
            pol_res[pol] = {
                "n_shifts": len(seeds),
                "total_episodes": tot_eps,
                "total_triggers": int(n_trig),
                "total_tp": int(n_tp),
                "total_fp": int(n_fp),
                "realized_trigger_rate": round(n_trig / max(1, tot_eps), 4),
                "realized_ppv": round(n_tp / max(1, n_trig), 4) if n_trig > 0 else None,
                "mean_common_od_vehh_per_shift": round(float(np.mean(arr)), 4),
                "mean_unentered_veh": round(float(np.mean([smap[s]["n_unentered_veh"] for s in seeds])), 2),
                "mean_unfinished_veh": round(float(np.mean([smap[s]["n_unfinished_veh"] for s in seeds])), 2),
                "mean_crit_lockup_pct": round(float(np.mean([smap[s]["crit_lockup_pct"] for s in seeds])), 3),
                "vs_baseline_fixed": paired_bootstrap_diff(base_arr, arr),
            }

        # Direct paired tests: Conformal_Abstain_Singleton1 vs Uncalibrated_AlwaysMeter & vs NoAbstain_ActOn_1_or_01
        conf_arr = np.array([pol_map["Conformal_Abstain_Singleton1"][s]["common_od_delay_vehh"] for s in seeds], dtype=np.float64)
        alw_arr = np.array([pol_map["Uncalibrated_AlwaysMeter"][s]["common_od_delay_vehh"] for s in seeds], dtype=np.float64)
        noa_arr = np.array([pol_map["NoAbstain_ActOn_1_or_01"][s]["common_od_delay_vehh"] for s in seeds], dtype=np.float64)
        direct = {
            "Conformal_vs_Uncalibrated_AlwaysMeter": paired_bootstrap_diff(alw_arr, conf_arr),
            "Conformal_vs_NoAbstain_ActOn_1_or_01": paired_bootstrap_diff(noa_arr, conf_arr),
        }

        # Compact per-shift table (100% un-subsampled for Source Data!)
        shift_rows = []
        for s in seeds:
            shift_rows.append({
                "shift_seed": s,
                "n_true_incidents": base_map[s]["n_true_incidents"],
                "n_s1_triggers": pol_map["Conformal_Abstain_Singleton1"][s]["n_triggers"],
                "n_s1_tp": pol_map["Conformal_Abstain_Singleton1"][s]["n_tp"],
                "baseline_vehh": base_map[s]["common_od_delay_vehh"],
                "always_vehh": pol_map["Uncalibrated_AlwaysMeter"][s]["common_od_delay_vehh"],
                "no_abstain_vehh": pol_map["NoAbstain_ActOn_1_or_01"][s]["common_od_delay_vehh"],
                "conformal_vehh": pol_map["Conformal_Abstain_Singleton1"][s]["common_od_delay_vehh"],
                "oracle_vehh": pol_map["Oracle_PerfectForesight"][s]["common_od_delay_vehh"],
            })

        modes_out[mode] = {
            "realized_stream_summary": {
                "n_shifts": len(seeds),
                "total_episodes": tot_eps,
                "total_true_incidents": int(tot_inc),
                "realized_base_rate": round(tot_inc / max(1, tot_eps), 4),
            },
            "policies": pol_res,
            "direct_paired_comparisons": direct,
            "all_shifts_compact": shift_rows,
        }

    out = {
        "stage": "V9_E2_dynamic_multi_event_closed_loop_sumo_validation",
        "shift_duration_s": 5400,
        "episodes_per_shift": 3,
        "manifest_and_safety_audit": audit,
        "by_control_mode": modes_out,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    out_p = Path(args.out_json)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "audit": audit, "elapsed_s": out["elapsed_s"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
