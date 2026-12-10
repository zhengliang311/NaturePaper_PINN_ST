#!/usr/bin/env python3
"""v15.0 Stage V15-B: Zero-New-SUMO Surgical Re-Audit (closing Astra v14 G02/G04/G05/G06).

Computes strictly from frozen v11/v12/v13/v14 archives without running any new SUMO simulations:
  1. SLC 20% OWN calibration pool (`v12_c1a_slc_b20_base_101_200`) check between stored
     `0.404339` and approximate `0.404281` (alongside reused `cal_b0` pool and 320 live scores).
  2. Exact sign-flip enumeration P-values (handling small-sample ties explicitly!) + `n_nonzero`,
     `n_ties`, `n_tied_groups`, exact sign-flip P, and Wilcoxon P across all `V13-C1-hom`
     same-world contrasts (explicitly separating SLC 20% external `5` all-positive tied diffs:
     exact sign-flip `2/2^5 = 0.0625` vs asymptotic `0.0422`).
  3. Exploratory post-hoc paired post-minus-in-window contrast (`P - I`) directly from `V14-C1`
     locked per-history statistics using exact parallelogram identity
     `Var(P - I) = 2*(Var(P) + Var(I)) - Var(F)` (cross-checked directly against per-history
     `V14-C1` shard arrays when present!) + all 3 explicit denominators for `+7.00`.
  4. Exact 60-90 min positive-bin counts (out of 60 half-minute bins) on Barcelona 30-s spatial
     differentials (`halt_crit`, `halt_up`, `halt_upcr`, `halt_cr`, `waiting_unentered`, `running`).
  5. Canonical 9-row `Table S7b` sensing inventory directly from `v11_c1` JSON: exact integer
     `train_pos/100`, `cal_pos/60`, `test_pos/80`, `test_neg/80`, `total_pos/240`, exact `status`
     (separating Paris's 3 endpoints: `240/240`, `239/240`, and `4/240` unfitted due to `2/100`
     training positives rather than undefined test AUROC!), and all 4-tier AUROCs.
  6. Exact internal-junction link geometry inventory parsed from the 3 real `.net.xml` networks.
"""

from __future__ import annotations

import argparse
from collections import Counter
import itertools
import json
import math
from pathlib import Path
import time
from typing import Any
import xml.etree.ElementTree as ET

import numpy as np
from scipy.stats import t as student_t, wilcoxon

STAGE_DEFAULT = Path("/home/zhengliang01/scheduleurm_work/v10_sumo_stage")
ELIGIBLE_STRATA = ["slc_b0", "slc_b20", "bcn1875_b0"]

CITY_NET_CRIT = {
    "slc_700e_sb_osm": (
        "slc_700e_central_real.net.xml",
        ["382414704#0", "382414704#2", "382414704#3", "1344384426", "1344384425#0"],
    ),
    "barcelona_imd_1875": (
        "barcelona_eixample_real.net.xml",
        ["238324880#0", "908375878"],
    ),
    "paris_bsg_osm": (
        "paris_bsg_real.net.xml",
        ["204056329#4", "668237354"],
    ),
}


def exact_sign_flip_wilcoxon(diffs: np.ndarray, max_enum_n: int = 20) -> dict[str, Any]:
    """Full small-sample signed-rank diagnostic including exact sign-flip enumeration with ties."""
    nz = np.asarray([float(v) for v in diffs if abs(float(v)) > 1e-12], dtype=np.float64)
    n_tot = int(len(diffs))
    n_nz = int(len(nz))
    if n_nz == 0:
        return {
            "n_total": n_tot,
            "n_nonzero": 0,
            "n_zeros_dropped": n_tot,
            "n_pos": 0,
            "n_neg": 0,
            "n_ties": 0,
            "n_tied_groups": 0,
            "has_ties": False,
            "wilcoxon_method": "degenerate_all_zero",
            "wilcoxon_stat": 0.0,
            "wilcoxon_p": 1.0,
            "exact_sign_flip_p": 1.0,
            "exact_sign_flip_method": "degenerate_all_zero",
        }
    abs_r = np.abs(np.round(nz, 10))
    cnt = Counter(abs_r.tolist())
    n_tied_groups = sum(1 for c in cnt.values() if c > 1)
    n_ties = sum(c - 1 for c in cnt.values() if c > 1)
    has_ties = n_ties > 0

    use_exact_w = (n_nz <= 50) and (not has_ties)
    wr = wilcoxon(nz, zero_method="wilcox", alternative="two-sided", method=("exact" if use_exact_w else "approx"))
    wp = float(wr.pvalue)
    wstat = float(wr.statistic)

    # Mid-ranks for exact sign-flip enumeration under symmetric paired-difference null
    order = np.argsort(abs_r)
    ranks = np.empty(n_nz, dtype=np.float64)
    i = 0
    while i < n_nz:
        j = i + 1
        while j < n_nz and abs_r[order[j]] == abs_r[order[i]]:
            j += 1
        mid_r = 0.5 * ((i + 1) + j)
        for k in range(i, j):
            ranks[order[k]] = mid_r
        i = j

    tot_r = float(np.sum(ranks))
    obs_pos_r = float(np.sum(ranks[nz > 0]))
    obs_w = min(obs_pos_r, tot_r - obs_pos_r)

    if n_nz <= max_enum_n:
        # Exact 2^n_nz sign-flip enumeration on mid-ranks
        n_ext = 0
        tot_draws = 1 << n_nz
        for bits in itertools.product((0, 1), repeat=n_nz):
            sp = sum(ranks[k] for k in range(n_nz) if bits[k] == 1)
            w_draw = min(sp, tot_r - sp)
            if w_draw <= obs_w + 1e-12:
                n_ext += 1
        enum_p = float(n_ext / tot_draws)
        enum_meth = "exact_sign_flip_midrank_enum"
    else:
        enum_p = wp
        enum_meth = "asymptotic_normal_n_gt_20"

    return {
        "n_total": n_tot,
        "n_nonzero": n_nz,
        "n_zeros_dropped": n_tot - n_nz,
        "n_pos": int(np.sum(nz > 0)),
        "n_neg": int(np.sum(nz < 0)),
        "n_ties": int(n_ties),
        "n_tied_groups": int(n_tied_groups),
        "has_ties": has_ties,
        "wilcoxon_method": "exact" if use_exact_w else "asymptotic_normal",
        "wilcoxon_stat": wstat,
        "wilcoxon_p": wp,
        "exact_sign_flip_p": enum_p,
        "exact_sign_flip_method": enum_meth,
    }


def _paired_t_stats(x: np.ndarray) -> dict[str, Any]:
    n = int(len(x))
    m = float(np.mean(x))
    sd = float(np.std(x, ddof=1)) if n >= 2 else 0.0
    se = sd / math.sqrt(n) if n >= 2 else 0.0
    crit = float(student_t.ppf(0.975, df=n - 1)) if n >= 2 else 0.0
    return {
        "n": n,
        "mean": round(m, 6),
        "sd": round(sd, 6),
        "se": round(se, 6),
        "t_ci95": [round(m - crit * se, 6), round(m + crit * se, 6)],
        "wilcoxon": exact_sign_flip_wilcoxon(x),
    }


def audit_slc_b20_own_cal_pool(stage_dir: Path) -> dict[str, Any]:
    """Score SLC 20%'s OWN 100 calibration episodes with the locked 0%-bypass logistic model."""
    bnd = json.loads((stage_dir / "outputs" / "v12_c1a_connected_endpoint_bundles.json").read_text(encoding="utf-8"))
    s0 = bnd["strata"]["slc_b0"]
    s2 = bnd["strata"]["slc_b20"]
    p_stored = float(s2["ex_ante_breakeven_p_thr"])
    p_approx = 0.404281
    lo_thr, hi_thr = min(p_stored, p_approx), max(p_stored, p_approx)

    lr = bnd["cities"]["slc_700e_sb_osm"]["logreg"]
    mu = np.asarray(lr["scaler_mean"], dtype=np.float64)
    sc = np.asarray(lr["scaler_scale"], dtype=np.float64)
    w = np.asarray(lr["coef"], dtype=np.float64)
    b = float(lr["intercept"])

    def _score_recs(recs: list[dict[str, Any]]) -> list[float]:
        ps = []
        for r in recs:
            x = np.asarray(r["features_60s"], dtype=np.float64)
            z = float(np.dot((x - mu) / np.where(sc > 1e-12, sc, 1.0), w) + b)
            p = 1.0 / (1.0 + math.exp(-max(-35.0, min(35.0, z))))
            ps.append(p)
        return ps

    c1a_dir = stage_dir / "results_v12" / "v12_r1" / "c1a_cal"
    b0_recs, b20_recs = [], []
    for sp in sorted(c1a_dir.glob("*.json")):
        sd_j = json.loads(sp.read_text(encoding="utf-8"))
        for r in sd_j.get("records", []):
            if str(r.get("city_tag")) != "slc_700e_sb_osm":
                continue
            if str(r.get("mode_arm")) != "base":
                continue
            if not (101 <= int(r.get("inc_id", 0)) <= 200):
                continue
            if abs(float(r.get("bypass_frac", 0.0)) - 0.0) < 1e-9:
                b0_recs.append(r)
            elif abs(float(r.get("bypass_frac", 0.0)) - 0.2) < 1e-9:
                b20_recs.append(r)

    b0_recs.sort(key=lambda x: int(x["inc_id"]))
    b20_recs.sort(key=lambda x: int(x["inc_id"]))
    p_b0 = _score_recs(b0_recs)
    p_b20 = _score_recs(b20_recs)
    bet_b0 = [round(p, 6) for p in p_b0 if lo_thr <= p <= hi_thr]
    bet_b20 = [round(p, 6) for p in p_b20 if lo_thr <= p <= hi_thr]
    near_b20 = sorted([round(p, 6) for p in p_b20 if 0.35 <= p <= 0.45])
    return {
        "p_thr_stored": round(p_stored, 6),
        "p_thr_approx": p_approx,
        "cal_b0_reused_n": len(p_b0),
        "cal_b0_gt_stored": sum(1 for p in p_b0 if p > p_stored),
        "cal_b0_gt_approx": sum(1 for p in p_b0 if p > p_approx),
        "cal_b0_between": bet_b0,
        "cal_b20_own_n": len(p_b20),
        "cal_b20_own_gt_stored": sum(1 for p in p_b20 if p > p_stored),
        "cal_b20_own_gt_approx": sum(1 for p in p_b20 if p > p_approx),
        "cal_b20_own_between": bet_b20,
        "cal_b20_own_near_035_045": near_b20,
        "cal_b0_vs_b20_max_abs_p_diff": round(max(abs(a - c) for a, c in zip(p_b0, p_b20)), 6) if len(p_b0) == len(p_b20) and p_b0 else None,
        "slc_b0_G_cal": s0["G_cal_saved_vehh"],
        "slc_b0_C_cal": s0["C_cal_added_vehh"],
        "slc_b20_G_cal": s2["G_cal_saved_vehh"],
        "slc_b20_C_cal": s2["C_cal_added_vehh"],
    }


def audit_same_world_exact_sign_flip(stage_dir: Path) -> dict[str, Any]:
    """Compute exact sign-flip enumeration alongside Wilcoxon for every same-world contrast."""
    hm13 = json.loads((stage_dir / "outputs" / "v13_c1_homogeneous_all_event_targets.json").read_text(encoding="utf-8"))
    out: dict[str, Any] = {}
    for sk in ELIGIBLE_STRATA:
        out[sk] = {}
        sw = hm13["strata"][sk]["same_world_neg_cov_contrasts"]
        for wk, wv in sw.items():
            out[sk][wk] = {}
            for ck, cv in wv.items():
                ud = np.asarray(cv["traj_paired_stats"]["unit_diffs"], dtype=np.float64) * 100.0
                out[sk][wk][ck] = {
                    "pooled_diff_pp": cv["pooled_diff_pp"],
                    "traj_mean_diff_pp": round(float(np.mean(ud)), 4),
                    "traj_t_ci95_pp": _paired_t_stats(ud)["t_ci95"],
                    "exact_sign_flip_detail": exact_sign_flip_wilcoxon(ud),
                }
    return out


def audit_post_minus_in_and_spatial_bins(stage_dir: Path) -> dict[str, Any]:
    """Exploratory paired post-minus-in contrast (cross-checked against per-history shards)
    + all 3 denominators for `+7.00` + exact 60-90 min positive-bin counts on BCN."""
    c1_14 = json.loads((stage_dir / "outputs" / "v14_c1_same_ledger_time_and_spatial_decomp.json").read_text(encoding="utf-8"))
    shard_dir = stage_dir / "results_v14" / "v14_merged" / "c1_same_ledger"

    post_vs_in: dict[str, Any] = {}
    for sk in ELIGIBLE_STRATA:
        pk = "Mondrian_Aug_IPW20__minus__Aug_Censored"
        cm = c1_14["strata"][sk][pk]["components_vehh_per_shift"]
        # Formula recovery from archived summary SDs (Theorem 6g parallelogram identity!)
        m_i, sd_i = float(cm["sp_jpos_in"]["mean"]), float(cm["sp_jpos_in"]["sd"])
        m_p, sd_p = float(cm["sp_jpos_post"]["mean"]), float(cm["sp_jpos_post"]["sd"])
        m_f, sd_f = float(cm["sp_jpos_full"]["mean"]), float(cm["sp_jpos_full"]["sd"])
        var_diff_formula = 2.0 * (sd_p ** 2 + sd_i ** 2) - (sd_f ** 2)
        sd_diff_formula = math.sqrt(max(0.0, var_diff_formula))
        se_f = sd_diff_formula / math.sqrt(20.0)
        crit = float(student_t.ppf(0.975, df=19))
        diff_m = m_p - m_i
        ci_formula = [round(diff_m - crit * se_f, 4), round(diff_m + crit * se_f, 4)]

        # Direct per-history check from merged V14-C1 shards!
        traj_diffs = []
        if shard_dir.exists():
            for tid in range(1, 21):
                sp = shard_dir / f"v14_c1_{sk}_t{tid:02d}.json"
                if sp.exists():
                    sj = json.loads(sp.read_text(encoding="utf-8"))
                    shs = sj.get("pairs", {}).get("Mondrian_Aug_IPW20", [])
                    assert len(shs) == 4, f"Expected 4 shifts in {sp.name}, got {len(shs)}"
                    in_t = float(np.mean([float(r["sp_jpos_in"]) for r in shs]))
                    po_t = float(np.mean([float(r["sp_jpos_post"]) for r in shs]))
                    traj_diffs.append(po_t - in_t)

        direct_block = _paired_t_stats(np.asarray(traj_diffs, dtype=np.float64)) if len(traj_diffs) == 20 else None
        formula_vs_direct_sd_err = abs(sd_diff_formula - direct_block["sd"]) if direct_block else None
        post_vs_in[sk] = {
            "exploratory_post_hoc_note": (
                "Post-hoc paired readout on locked V14-C1 histories (not a pre-registered new confirmatory test); "
                "compares cumulative delay across unequal windows (t_2 - t_1 <= 1,140 s vs 5,400 - t_2), not per-minute intensity."
            ),
            "in_mean": round(m_i, 6),
            "post_mean": round(m_p, 6),
            "full_single_probe_mean": round(m_f, 6),
            "post_minus_in_mean": round(diff_m, 6),
            "formula_sd": round(sd_diff_formula, 6),
            "formula_t19_ci95": ci_formula,
            "direct_per_history_stats": direct_block,
            "formula_vs_direct_sd_err": round(formula_vs_direct_sd_err, 8) if formula_vs_direct_sd_err is not None else None,
        }

    # All 3 explicit denominators for BCN +7.00 post-t_2 departure cohort
    bcn_cm = c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]
    coh_post = float(bcn_cm["sp_cohort_post"]["mean"])
    sp_full = float(bcn_cm["sp_jpos_full"]["mean"])
    sp_post = float(bcn_cm["sp_jpos_post"]["mean"])
    tot_all = float(bcn_cm["total_diff"]["mean"])
    bcn_cohort_denoms = {
        "cohort_dep_gt_t2_vehh": round(coh_post, 6),
        "cohort_dep_lt_t1_vehh": round(float(bcn_cm["sp_cohort_pre"]["mean"]), 6),
        "cohort_dep_t1_to_t2_vehh": round(float(bcn_cm["sp_cohort_in"]["mean"]), 6),
        "pct_of_single_probe_full_shift_11_37": round(100.0 * coh_post / sp_full, 2),
        "pct_of_single_probe_post_window_9_86": round(100.0 * coh_post / sp_post, 2),
        "pct_of_full_policy_shift_diff_13_96": round(100.0 * coh_post / tot_all, 2),
    }

    # Exact 60-90 min (60 half-minute bins) positive-bin counts on Barcelona
    tb = c1_14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    t30 = tb["shift_30s_t_mid_s"]
    sd30 = tb["shift_30s_diff_mean"]
    late_idx = [i for i, tm in enumerate(t30) if float(tm) >= 3600.0]
    late_bins = {}
    for k in ("halt_crit", "halt_up", "halt_upcr", "halt_cr", "waiting_unentered", "running"):
        vals = [float(sd30[k][i]) for i in late_idx]
        late_bins[k] = {
            "n_bins_60_to_90min": len(vals),
            "n_positive_bins": sum(1 for v in vals if v > 0.0),
            "n_negative_bins": sum(1 for v in vals if v < 0.0),
            "mean_vehs": round(float(np.mean(vals)), 4),
            "max_vehs": round(float(np.max(vals)), 4),
            "min_vehs": round(float(np.min(vals)), 4),
        }

    return {
        "paired_post_minus_in": post_vs_in,
        "bcn_cohort_three_denominators": bcn_cohort_denoms,
        "bcn_late_shift_60_to_90min_30s_bins": late_bins,
    }


def audit_canonical_s7b_sensing(stage_dir: Path) -> dict[str, Any]:
    """Build exact 9-row canonical Table S7b from frozen v11_c1 JSON with integer counts."""
    c1_11 = json.loads((stage_dir / "outputs" / "v11_c1_unified_endpoint_and_live_mondrian.json").read_text(encoding="utf-8"))
    p1 = c1_11["part1_phys_collect_summary"]["cities"]
    rows = []
    for ck in ("slc_700e_sb_osm", "barcelona_imd_1875", "paris_bsg_osm"):
        cv = p1[ck]
        prev = cv["prevalence_physical_endpoints"]
        stc = cv["sensing_tier_comparison"]
        for ek in ("y_phys_25m", "y_phys_25m_sust5s", "y_recv_50"):
            pr = prev[ek]
            tr_pos = int(round(float(pr["train"]) * 100))
            ca_pos = int(round(float(pr["cal"]) * 60))
            te_pos = int(round(float(pr["test_all"]) * 80))
            te_neg = 80 - te_pos
            tot_pos = tr_pos + ca_pos + te_pos
            td = stc[ek]
            tiers = {}
            for tk in ("point_loop_only_no_nblk", "point_loop_plus_nblk", "full_link_no_nblk", "full_link_plus_nblk"):
                tiers[tk] = {
                    "status": td[tk]["status"],
                    "test_auroc": td[tk].get("test_auroc"),
                }
            # Clarify exact reason when unfitted!
            st0 = tiers["point_loop_only_no_nblk"]["status"]
            if st0 == "ok":
                reason = "fitted_and_evaluated"
            elif te_pos in (0, 80) and tr_pos in (0, 100):
                reason = "single_class_train_and_test"
            elif tr_pos < 5 or (100 - tr_pos) < 5:
                reason = f"unfitted_insufficient_train_positives ({tr_pos}/100 train; test has {te_pos} pos / {te_neg} neg)"
            else:
                reason = st0
            rows.append({
                "city": ck,
                "endpoint": ek,
                "train_pos_of_100": tr_pos,
                "cal_pos_of_60": ca_pos,
                "test_pos_of_80": te_pos,
                "test_neg_of_80": te_neg,
                "total_pos_of_240": tot_pos,
                "test_prev": round(te_pos / 80.0, 4),
                "fit_status": st0,
                "fit_reason_detail": reason,
                "tiers": tiers,
            })
    return {"n_total_runs": 720, "split_sizes": {"train": 100, "cal": 60, "test": 80}, "rows": rows}


def audit_internal_link_geometry(stage_dir: Path) -> dict[str, Any]:
    """Parse exact external and junction-internal lane lengths from the 3 real `.net.xml` files."""
    out = {}
    for ck, (net_fn, crit_es) in CITY_NET_CRIT.items():
        net_p = stage_dir / "nets" / net_fn
        if not net_p.exists():
            net_p = stage_dir / "real_osm_v4" / net_fn
        if not net_p.exists():
            net_p = Path("artifacts/local_data/real_osm_v4") / net_fn
        root = ET.parse(net_p).getroot()
        lane_len: dict[str, float] = {}
        edge_len: dict[str, float] = {}
        for e in root.findall("edge"):
            eid = e.attrib.get("id", "")
            lanes = e.findall("lane")
            if lanes:
                edge_len[eid] = float(lanes[0].attrib["length"])
            for ln in lanes:
                lane_len[ln.attrib["id"]] = float(ln.attrib["length"])
        ext_lens = {e: round(edge_len[e], 2) for e in crit_es}
        int_links = []
        for eu, ed in zip(crit_es[:-1], crit_es[1:]):
            vias = []
            for c in root.findall("connection"):
                if c.attrib.get("from") == eu and c.attrib.get("to") == ed:
                    via = c.attrib.get("via", "")
                    vias.append({
                        "fromLane": int(c.attrib["fromLane"]),
                        "toLane": int(c.attrib["toLane"]),
                        "via_lane": via,
                        "length_m": round(lane_len.get(via, 0.0), 2),
                    })
            uniq_lens = sorted({v["length_m"] for v in vias})
            int_links.append({
                "from_edge": eu,
                "to_edge": ed,
                "connections": vias,
                "junction_internal_length_m": uniq_lens[0] if uniq_lens else 0.0,
            })
        ext_sum = sum(edge_len[e] for e in crit_es)
        int_sum = sum(x["junction_internal_length_m"] for x in int_links)
        out[ck] = {
            "net_xml": net_fn,
            "external_edges_m": ext_lens,
            "external_length_sum_m": round(ext_sum, 2),
            "internal_junction_links": int_links,
            "internal_length_list_m": [x["junction_internal_length_m"] for x in int_links],
            "internal_length_sum_m": round(int_sum, 2),
            "physical_total_length_m": round(ext_sum + int_sum, 2),
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-dir", type=Path, default=STAGE_DEFAULT)
    ap.add_argument("--out-json", type=Path, required=True)
    args = ap.parse_args()
    t0 = time.time()
    out = {
        "stage": "v15_b_surgical_zero_sumo_audit",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "slc_b20_own_cal_threshold_audit": audit_slc_b20_own_cal_pool(args.stage_dir),
        "same_world_exact_sign_flip": audit_same_world_exact_sign_flip(args.stage_dir),
        "post_minus_in_and_spatial_bins": audit_post_minus_in_and_spatial_bins(args.stage_dir),
        "canonical_s7b_sensing_9rows": audit_canonical_s7b_sensing(args.stage_dir),
        "real_net_internal_link_geometry": audit_internal_link_geometry(args.stage_dir),
        "elapsed_s": round(time.time() - t0, 3),
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(out, indent=2), encoding="utf-8")
    cal_a = out["slc_b20_own_cal_threshold_audit"]
    bcn_pi = out["post_minus_in_and_spatial_bins"]["paired_post_minus_in"]["bcn1875_b0"]
    sw_ext = out["same_world_exact_sign_flip"]["slc_b20"]["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]
    print(
        f"V15-B OK ({out['elapsed_s']}s): cal_b20_between={len(cal_a['cal_b20_own_between'])}/{cal_a['cal_b20_own_n']} | "
        f"BCN P-I={bcn_pi['post_minus_in_mean']:+.2f} {bcn_pi['formula_t19_ci95']} (sd_err={bcn_pi['formula_vs_direct_sd_err']}) | "
        f"SLC20_ext enum_p={sw_ext['exact_sign_flip_p']:.4f} vs approx={sw_ext['wilcoxon_p']:.4f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
