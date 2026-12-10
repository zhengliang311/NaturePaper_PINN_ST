#!/usr/bin/env python3
"""v16.0 Zero-SUMO Exact Unrounded Table S15 Audit via Farey(16) Rational Recovery.

Each independent adaptive history in V13-C1-hom contains at most 16 evaluated events
(4 sequential shifts x 4 blockages = 16). Therefore every per-history negative-coverage
ratio r_h = k_h / d_h belongs to the Farey sequence of order 16 (d_h in {1..16}, 0 <= k_h <= d_h),
whose minimum separation between any two distinct reduced fractions is 1 / (15 * 16) = 1 / 240
= 0.00416667 -- more than 800x wider than the 5-decimal storage rounding error (<= 0.000005)
in `v13_c1_homogeneous_all_event_targets.json`.

This script recovers EVERY per-history negative coverage as an exact Python `Fraction`
(asserting unique match across all strata/arms/worlds), verifies 18/18 exact consistency against
archived 3-decimal `v13_c1_homogeneous_all_event_targets.json` CIs, and computes unrounded
paired means, t_{n-1} 95% CIs, exact valid paired-history denominators n_valid (explicitly
2/20 and 3/20 on Barcelona where negative events occur in only 2-3 histories), and exact
2^{n_nz} mid-rank sign-flip enumeration P-values.

Zero new SUMO simulations are run.
"""

from __future__ import annotations

from collections import Counter
from fractions import Fraction
import itertools
import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np
from scipy.stats import t as student_t, wilcoxon

ROOT = Path(__file__).resolve().parents[2]
V13_HOM = ROOT / "artifacts/remote_evidence/v13_closure_20261208/v13_c1_homogeneous_all_event_targets.json"
V15_B = ROOT / "artifacts/remote_evidence/v15_closure_20261210/v15_b_surgical_audit.json"
OUT_DIR = ROOT / "artifacts/remote_evidence/v16_closure_20261210"
OUT_JSON = OUT_DIR / "v16_exact_unrounded_s15_audit.json"

FAREY_16: list[Fraction] = sorted({Fraction(k, d) for d in range(1, 17) for k in range(0, d + 1)})
FAREY_16_MIN_GAP: float = min(float(FAREY_16[i + 1] - FAREY_16[i]) for i in range(len(FAREY_16) - 1))


def recover_exact_farey16(val_5dec: float) -> Fraction:
    matches = [f for f in FAREY_16 if abs(round(float(f), 5) - float(val_5dec)) < 1e-9]
    if len(matches) != 1:
        raise ValueError(f"Non-unique Farey(16) match for {val_5dec}: {matches}")
    return matches[0]


def exact_sign_flip_from_fractions(diffs: list[Fraction]) -> dict[str, Any]:
    n_tot = len(diffs)
    nz = [f for f in diffs if f != 0]
    n_nz = len(nz)
    if n_nz == 0:
        return {
            "n_valid_paired_histories": n_tot,
            "n_nonzero": 0,
            "n_zeros_dropped": n_tot,
            "n_pos": 0,
            "n_neg": 0,
            "n_ties": 0,
            "n_tied_groups": 0,
            "has_ties": False,
            "wilcoxon_method": "degenerate_all_zero",
            "wilcoxon_p": 1.0,
            "exact_sign_flip_p": 1.0,
            "exact_sign_flip_method": "degenerate_all_zero",
        }
    abs_f = [abs(f) for f in nz]
    cnt = Counter(abs_f)
    n_tied_groups = sum(1 for c in cnt.values() if c > 1)
    n_ties = sum(c - 1 for c in cnt.values() if c > 1)
    has_ties = n_ties > 0

    order = sorted(range(n_nz), key=lambda i: abs_f[i])
    ranks = [0.0] * n_nz
    i = 0
    while i < n_nz:
        j = i + 1
        while j < n_nz and abs_f[order[j]] == abs_f[order[i]]:
            j += 1
        mid_r = 0.5 * ((i + 1) + j)
        for k in range(i, j):
            ranks[order[k]] = mid_r
        i = j

    tot_r = sum(ranks)
    obs_pos_r = sum(ranks[k] for k in range(n_nz) if nz[k] > 0)
    obs_w = min(obs_pos_r, tot_r - obs_pos_r)
    n_ext = 0
    tot_draws = 1 << n_nz
    for bits in itertools.product((0, 1), repeat=n_nz):
        sp = sum(ranks[k] for k in range(n_nz) if bits[k] == 1)
        if min(sp, tot_r - sp) <= obs_w + 1e-12:
            n_ext += 1
    p_enum = float(n_ext / tot_draws)

    nz_arr = np.array([float(f) * 100.0 for f in nz], dtype=np.float64)
    wr = wilcoxon(
        nz_arr,
        zero_method="wilcox",
        alternative="two-sided",
        method=("exact" if not has_ties else "approx"),
    )
    return {
        "n_valid_paired_histories": n_tot,
        "n_nonzero": n_nz,
        "n_zeros_dropped": n_tot - n_nz,
        "n_pos": sum(1 for f in nz if f > 0),
        "n_neg": sum(1 for f in nz if f < 0),
        "n_ties": n_ties,
        "n_tied_groups": n_tied_groups,
        "has_ties": has_ties,
        "wilcoxon_method": "exact" if not has_ties else "asymptotic_normal",
        "wilcoxon_p": float(wr.pvalue),
        "exact_sign_flip_p": p_enum,
        "exact_sign_flip_method": "exact_sign_flip_midrank_enum_exact_rational",
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    v13h = json.loads(V13_HOM.read_text(encoding="utf-8"))
    v15b = json.loads(V15_B.read_text(encoding="utf-8"))

    strata_out: dict[str, Any] = {}
    n_verified_v13_r3 = 0
    n_verified_v15_p = 0

    for st in ("slc_b0", "slc_b20", "bcn1875_b0"):
        strata_out[st] = {}
        for wk_arm, wk_c in (
            ("world_external_all_baseline", "external_baseline"),
            ("world_homogeneous_pi0", "homogeneous_pi0"),
            ("world_homogeneous_pi_cont", "homogeneous_pi_cont"),
        ):
            strata_out[st][wk_c] = {}
            for a1, a2 in (
                ("Mondrian_Aug_IPW20", "Mondrian_Aug_Censored"),
                ("Mondrian_Aug_IPW20", "Mondrian_Cap_IPW20"),
            ):
                ck = f"{a1}__minus__{a2}"
                d1 = v13h["strata"][st]["arms"][a1][wk_arm]["traj_neg"]
                d2 = v13h["strata"][st]["arms"][a2][wk_arm]["traj_neg"]
                m1 = {int(tid): recover_exact_farey16(v) for tid, v in zip(d1["traj_ids"], d1["traj_neg_cov"])}
                m2 = {int(tid): recover_exact_farey16(v) for tid, v in zip(d2["traj_ids"], d2["traj_neg_cov"])}
                common = sorted(set(m1) & set(m2))
                diffs_f = [m1[t] - m2[t] for t in common]
                arr_pp = np.array([float(f) * 100.0 for f in diffs_f], dtype=np.float64)
                n_val = len(arr_pp)
                mu = float(np.mean(arr_pp)) if n_val > 0 else 0.0
                sd = float(np.std(arr_pp, ddof=1)) if n_val > 1 else 0.0
                se = sd / math.sqrt(n_val) if n_val > 1 else 0.0
                half = float(student_t.ppf(0.975, df=n_val - 1)) * se if n_val > 1 else 0.0
                ci_lo, ci_hi = mu - half, mu + half

                old_c = v13h["strata"][st]["same_world_neg_cov_contrasts"][wk_c][ck]
                old_ps = old_c["traj_paired_stats"]
                assert abs(round(ci_lo / 100.0, 3) - old_ps["diff_t_ci95"][0]) < 1e-9
                assert abs(round(ci_hi / 100.0, 3) - old_ps["diff_t_ci95"][1]) < 1e-9
                n_verified_v13_r3 += 1

                sf = exact_sign_flip_from_fractions(diffs_f)
                old_pe = v15b["same_world_exact_sign_flip"][st][wk_c][ck]["exact_sign_flip_detail"]["exact_sign_flip_p"]
                assert abs(sf["exact_sign_flip_p"] - old_pe) < 1e-12
                n_verified_v15_p += 1

                strata_out[st][wk_c][ck] = {
                    "n_valid_paired_histories": n_val,
                    "n_total_histories": 20,
                    "n_arm1_histories_with_neg": int(d1["n_traj_with_neg"]),
                    "n_arm2_histories_with_neg": int(d2["n_traj_with_neg"]),
                    "paired_history_ids": common,
                    "pooled_diff_pp": float(old_c["pooled_diff_pp"]),
                    "traj_mean_diff_pp": round(mu, 6),
                    "traj_sd_pp": round(sd, 6),
                    "traj_t_ci95_pp": [round(ci_lo, 6), round(ci_hi, 6)],
                    "traj_mean_1dec_pp": round(mu, 1),
                    "traj_t_ci95_1dec_pp": [round(ci_lo, 1), round(ci_hi, 1)],
                    "traj_mean_2dec_pp": round(mu, 2),
                    "traj_t_ci95_2dec_pp": [round(ci_lo, 2), round(ci_hi, 2)],
                    "exact_rational_diffs": [str(f) for f in diffs_f],
                    "exact_sign_flip_detail": sf,
                }

    payload = {
        "schema": "paper1_v16_exact_unrounded_s15_audit",
        "audit_version": "v16.0",
        "method": "exact_farey16_rational_recovery_from_archived_5dec_per_history_neg_cov",
        "farey16_size": len(FAREY_16),
        "farey16_min_gap": round(FAREY_16_MIN_GAP, 8),
        "input_5dec_max_rounding_error": 0.000005,
        "separation_safety_factor": round(FAREY_16_MIN_GAP / 0.000005, 1),
        "contrasts_verified_against_v13_3dec": n_verified_v13_r3,
        "contrasts_verified_against_v15_exact_p": n_verified_v15_p,
        "zero_new_sumo_runs": True,
        "strata": strata_out,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    slc20_pi0 = strata_out["slc_b20"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    print(
        f"Wrote {OUT_JSON} (verified {n_verified_v13_r3}/18 v13-r3 & {n_verified_v15_p}/18 v15-P; "
        f"SLC20 pi0 = {slc20_pi0['traj_mean_diff_pp']:+.4f} {slc20_pi0['traj_t_ci95_pp']} "
        f"-> 1dec {slc20_pi0['traj_mean_1dec_pp']:+.1f} {slc20_pi0['traj_t_ci95_1dec_pp']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
