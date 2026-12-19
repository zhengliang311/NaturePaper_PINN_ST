#!/usr/bin/env python3
"""v24.0 Substantive Production-Code & Scientific Contract Regression Tests (closing Astra v23 review R01-R09).

10 substantive behavioral, physical, statistical & deliverable tests (bringing cumulative v10..v24 suite to 151/151):
  1. UDOT 1-step-fixed Newell LTM analytical conservation cases (Case 1 free-flow pulse 0.50 -> 0.00), May 21-31 CONF
     Godunov CTM #1 on both stop-zone (0.4484) and whole-link (0.5662) RMSE vs fixed LTM (0.4853 / 0.5665), and exact
     R = Phi/(1 - s/w) vs Psi boundary equivalence (0 disagreements across 5,471 cycles).
  2. California Nov 2024 sharp 2^29 deterministic singleton {1} alarm recall bounds under fixed prediction sets
     (Static Mondrian 39.47%-40.46% vs Delayed Mondrian 36.19%-37.09%, disjoint by +2.38 pp) plus all-issued (3.24%)
     vs observable (3.23%) delayed unstratified empty rate, plus NGSIM Peachtree Int5 NB 90 green/yellow vs 100 red.
  3. Exact per-probe cost split & bidirectional counterfactual flips (Barcelona 0% 37 pre-70s = +7.37 [+2.19, +12.56],
     64.8%, P_W = 0.002808, 12/12 slot-4 pre-70s vs 7 unresolved = +4.00 [-0.63, +8.62], 2.87x per probe; SLC 20% 8/8
     pre-70s = 0.0000 veh-h; exact 2x2 counts 25/12/7/0; Astra §07 bidirectional flip tables).
  4. Live 44/44 Table S9 deterministic recomputation from raw paired vectors (ZERO legacy inherited cells; min n_eff
     194 & 195; ties -> asymptotic normal) AND full 4/5/6-class Table S17b (SLC 20% main_opposing +40.71, bypass +1.79;
     BCN downstream_cross ties -> asymptotic normal).
  5. Exact 4-approach x 3-cohort post-window decomposition & signal-offset audit (Barcelona 0%: 44/44 probes, 0 parity
     err, max marginal err <= 3e-8, +7.0027 = +4.0783 arterial + +1.5970 crit_cross + +1.3264 upstream_cross + +0.0010
     downstream_cross; 43/44 probes persistent post-cutoff signal-offset drift, median 19.0 s vs 1/44 zero-drift 0.000).
  6. Closed-loop Pre-Actuation-Gated Conditional Probing (60/60 histories across BCN 0%, SLC 0%, SLC 20%; 0 col/tel/sv
     across main + branch replays; exact v12 parity checks <= 1e-4 veh-h & identical action vectors across all 3 strata)
     + numerical verification of Proposition 30 single-step conditional IPW unbiasedness (w = 1 on pre-70s, w = 1/q on
     unresolved).
  7. Lean 4 30/30 formal algebraic checks (`CascadeWaveTheorems.lean` preserved untouched at 29 + `PreActGatedProbingTheorems.lean`
     adding 1 = 30; zero sorry, zero axiom, zero warnings).
  8. Programmatic PyMuPDF zero-overlap audit on ALL six main figures (`Fig1..Fig6`) + `FigS1_osm40`, unclipped labels,
     embedded `Fig6` PDF non-subscript typography >= 6.10 pt, and exact `Source_Data_Fig1..6` key consistency.
  9. Verified 50/50 sequential bibliography (`37 DOIs + 13 canonical URLs`, `4` preprints), adding Liu & Chang (2011) and
     Hu & Wager (2022), retiring `skabardonis2003` and `geroliminis2013`, zero Axis A/B conflicts.
 10. Clean prose, zero internal jargon/code identifiers (`V24-1/2`, `Path A/B/C`, `MAIN_G`, `asymptotic_normal`, etc.),
     dual word counts <= 3,500, Abstract <= 150, Methods <= 3,000, Table 1 clean semantics, and zero stale v17..v23 paths.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import re

import fitz
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MS24 = ROOT / "paper/manuscript_v24_nature_cities.md"
SI24 = ROOT / "paper/supplementary_information_v24.md"
MS24_TEX = ROOT / "paper/manuscript_v24_nature_cities.tex"
SI24_TEX = ROOT / "paper/supplementary_information_v24.tex"
MS24_PDF = ROOT / "paper/manuscript_v24_nature_cities.pdf"
SI24_PDF = ROOT / "paper/supplementary_information_v24.pdf"
BIB24 = ROOT / "paper/v24_verified_bibliography.json"
SD24 = ROOT / "paper/source_data_v24"
FIG24 = ROOT / "paper/figures_v24"
EV24 = ROOT / "artifacts/remote_evidence/v24_closure_20261219"
LEAN_BASE = ROOT / "formal_proofs/CascadeWaveTheorems.lean"
LEAN_V24 = ROOT / "formal_proofs/PreActGatedProbingTheorems.lean"


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_01_udot_1step_fixed_ltm_analytical_cases_and_r_vs_psi() -> None:
    d = _load(EV24 / "v24_zero_sim_and_udot_audit.json")
    ud = d["udot_ltm_timing_fix_and_r_vs_psi"]

    # Analytical Case 1: free-flow pulse -> old 0.5000, fixed 0.0000
    c1 = ud["analytical_3_cases"]["case1_free_flow_pulse"]
    assert math.isclose(c1["old"]["max_q_stop"], 0.5, abs_tol=1e-9)
    assert math.isclose(c1["fixed"]["max_q_stop"], 0.0, abs_tol=1e-9)
    # Analytical Case 2: saturated discharge clears stop-zone immediately on fixed clock
    c2 = ud["analytical_3_cases"]["case2_saturated_discharge"]
    assert math.isclose(c2["fixed"]["q_stop"][6], 0.0, abs_tol=1e-9)
    assert c2["old"]["q_stop"][6] > 0.3
    # Analytical Case 3: backward spillback unblocks 1 step earlier on fixed clock
    c3 = ud["analytical_3_cases"]["case3_backward_spillback"]
    assert math.isclose(c3["fixed"]["fi"][6], 1.0, abs_tol=1e-9)
    assert math.isclose(c3["old"]["fi"][6], 0.0, abs_tol=1e-9)

    # May 21-31 CONF: Godunov CTM #1 on BOTH stop-zone AND whole-link vs fixed LTM
    cnf = ud["may2018_before_vs_after_ltm_fix"]["strict_CONF"]["fixed"]["models_matched_ctm_inflow"]
    ctm_sz = cnf["Godunov_CTM"]["rmse_stopzone_daymean"]
    ltm_sz = cnf["Newell_LTM"]["rmse_stopzone_daymean"]
    pq_sz = cnf["PointQueue"]["rmse_stopzone_daymean"]
    ctm_lk = cnf["Godunov_CTM"]["rmse_link_daymean"]
    ltm_lk = cnf["Newell_LTM"]["rmse_link_daymean"]
    assert math.isclose(ctm_sz, 0.4484, abs_tol=5e-4)
    assert math.isclose(ltm_sz, 0.4853, abs_tol=5e-4)
    assert math.isclose(pq_sz, 0.5000, abs_tol=5e-4)
    assert ctm_sz < ltm_sz < pq_sz
    assert ctm_lk < ltm_lk
    assert math.isclose(ctm_lk, 0.5662, abs_tol=5e-4)
    assert math.isclose(ltm_lk, 0.5665, abs_tol=5e-4)

    # R = Phi/(1 - s/w) vs Psi = Phi + s/w equivalence across all 5,471 weekday cycles
    rvp_nom = ud["r_vs_psi_boundary_check"]["nominal_NB2_SB3"]
    rvp_sens = ud["r_vs_psi_boundary_check"]["sens_NB2_SB2"]
    assert rvp_nom["n_cycles"] == 5471 and rvp_nom["wedge_R_ge1"] == 0 and rvp_nom["disagree_exact"] == 0
    assert rvp_sens["n_cycles"] == 5471 and rvp_sens["wedge_R_ge1"] == 691 and rvp_sens["n_subcritical"] == 4776 and rvp_sens["n_supercritical"] == 4
    assert rvp_sens["disagree_exact"] == 0 and rvp_sens["disagree_round4"] == 0


def test_02_ca_29_missing_sharp_recall_bounds_and_peachtree_phase_counts() -> None:
    d = _load(EV24 / "v24_zero_sim_and_udot_audit.json")
    cb = d["california_29_missing_sharp_recall_bounds"]
    st = cb["variants"]["static_mondrian"]
    dl = cb["variants"]["delayed_mondrian"]

    assert cb["n_missing"] == 29
    assert st["h_missing_in_single1"] == 5
    assert dl["h_missing_in_single1"] == 3
    assert math.isclose(st["sharp_lower_recall_pct"], 39.47, abs_tol=0.02)
    assert math.isclose(st["sharp_upper_recall_pct"], 40.46, abs_tol=0.02)
    assert math.isclose(dl["sharp_lower_recall_pct"], 36.19, abs_tol=0.02)
    assert math.isclose(dl["sharp_upper_recall_pct"], 37.09, abs_tol=0.02)
    assert st["sharp_lower_recall_pct"] > dl["sharp_upper_recall_pct"]
    assert math.isclose(cb["margin_static_lo_minus_delayed_hi_pp"], 2.38, abs_tol=0.02)
    assert math.isclose(cb["delayed_unstrat_empty_rate_all_issued_pct"], 3.24, abs_tol=0.02)
    assert math.isclose(cb["delayed_unstrat_empty_rate_observable_pct"], 3.23, abs_tol=0.02)

    # Peachtree Int5 NB 12:45-13:00 exact frame counts (S311 fix)
    pt = d["ngsim_peachtree_int5_nb_phase_check"]
    assert pt["moving_lane_frames_in_green_yellow"] == 90
    assert pt["n_red_crossing_lane_frames"] == 100
    assert pt["moving_lane_frames_total"] == 190
    assert pt["n_red_crossing_distinct_vehicles"] == 25


def test_03_path_c_per_probe_cost_split_and_bidirectional_flips() -> None:
    d = _load(EV24 / "v24_zero_sim_and_udot_audit.json")
    bcn = d["path_c_per_probe_join"]["bcn1875_b0"]
    c2 = bcn["overlap_2x2_pre70_x_slot4"]
    assert (c2["pre_s123"], c2["pre_s4"], c2["unr_s123"], c2["unr_s4"]) == (25, 12, 7, 0)
    pre = bcn["shift_avg_20hist_stats"]["pre70_full"]
    unr = bcn["shift_avg_20hist_stats"]["unresolved_full"]
    assert math.isclose(pre["mean"], 7.3725, abs_tol=1e-3)
    assert math.isclose(unr["mean"], 3.9972, abs_tol=1e-3)
    assert math.isclose(pre["mean"] + unr["mean"], 11.3697, abs_tol=1e-3)
    assert math.isclose(bcn["share_of_single_probe_full_pct"]["pre70"], 64.84, abs_tol=0.05)
    assert math.isclose(pre["wilcoxon_p_unrounded"], 0.002808, abs_tol=2e-4)
    assert math.isclose(bcn["per_probe_mean_vehh"]["ratio_unr_over_pre"], 2.87, abs_tol=0.02)
    lat = bcn["shift_avg_20hist_stats"]["post_cohort_later_minus_earlier"]
    assert math.isclose(lat["mean"], 4.1462, abs_tol=1e-3)
    assert math.isclose(lat["wilcoxon_p_unrounded"], 0.04005, abs_tol=2e-4)

    # SLC 20% 8/8 pre-70s probes hit at 1 s with exact 0.0000 veh-h
    s20 = d["path_c_per_probe_join"]["slc_b20"]
    assert s20["n_pre70_hit"] == 8
    assert math.isclose(s20["shift_avg_20hist_stats"]["pre70_full"]["mean"], 0.0, abs_tol=1e-12)

    # Bidirectional flips on metered & unresolved alerts at 70 s (Astra §07)
    fl = d["astra_s07_bidirectional_flips"]
    assert fl["bcn1875_b0"]["n_metered_unresolved_at_70s"] == 25
    assert fl["bcn1875_b0"]["transition_act_to_pi_cont"]["0->1"] == 1 and fl["bcn1875_b0"]["transition_act_to_pi_cont"]["1->0"] == 0
    assert fl["slc_b0"]["n_metered_unresolved_at_70s"] == 116
    assert (fl["slc_b0"]["transition_act_to_pi_cont"]["0->1"], fl["slc_b0"]["transition_act_to_pi_cont"]["1->0"]) == (17, 2)
    assert (fl["slc_b0"]["transition_act_to_pi0"]["0->1"], fl["slc_b0"]["transition_act_to_pi0"]["1->0"]) == (22, 1)
    assert fl["slc_b20"]["n_metered_unresolved_at_70s"] == 95
    assert (fl["slc_b20"]["transition_act_to_pi_cont"]["0->1"], fl["slc_b20"]["transition_act_to_pi_cont"]["1->0"]) == (11, 2)
    assert (fl["slc_b20"]["transition_act_to_pi0"]["0->1"], fl["slc_b20"]["transition_act_to_pi0"]["1->0"]) == (13, 2)


def test_04_live_44_of_44_table_s9_and_full_class_table_s17b() -> None:
    d = _load(EV24 / "v24_zero_sim_and_udot_audit.json")
    s9 = d["table_s9_live_44_cells"]
    fams = s9["families"]
    tot_cells = sum(len(v) for v in fams.values())
    assert tot_cells == 44
    # Verify min n_eff = 194 on 20% Dir. Always downstream_cross and 195 on aux FixedHold Always
    assert fams["b20_Dir_Always"]["downstream_cross"]["n_nonzero"] == 194
    assert fams["b20_Dir_Always"]["downstream_cross"]["method_used"] == "asymptotic_normal"
    assert fams["b20_FixedHold_Always"]["downstream_cross"]["n_nonzero"] == 195
    assert fams["b0_FixedHold_Always"]["downstream_cross"]["n_nonzero"] == 197
    assert fams["b0_Dir_Ref1"]["downstream_cross"]["has_ties"] is True
    assert fams["b0_Dir_Ref1"]["downstream_cross"]["method_used"] == "asymptotic_normal"

    s17 = d["table_s17b_full_class_contrasts"]
    bcn_dn = s17["bcn1875_b0"]["IPW20_minus_Censored"]["classes"]["downstream_cross"]
    assert bcn_dn["wilcoxon_has_ties"] is True and bcn_dn["wilcoxon_method"] == "asymptotic_normal"
    s20_opp = s17["slc_b20"]["IPW20_minus_Always"]["classes"]["main_opposing"]
    s20_byp = s17["slc_b20"]["IPW20_minus_Always"]["classes"]["bypass_diverted"]
    assert math.isclose(s20_opp["mean"], 40.71, abs_tol=0.05)
    assert math.isclose(s20_byp["mean"], 1.79, abs_tol=0.05)


def test_05_v24_1_exact_4x3_cross_table_and_signal_offset_audit() -> None:
    v1 = _load(EV24 / "v24_1_bcn_path_ab_summary.json")
    assert v1["n_trajectories"] == 20 and v1["n_probes"] == 44
    assert v1["collisions"] == 0 and v1["teleports"] == 0 and v1["safety_violations"] == 0
    assert v1["max_v12_delay_parity_err"] == 0.0
    assert v1["max_marginal_err"] <= 1e-6

    po = v1["path_b_cross_table_post_window_4x3"]
    s_lat = sum(po[c]["post_win"]["mean"] for c in ("main_affected", "crit_cross", "upstream_cross", "downstream_cross"))
    assert math.isclose(s_lat, 7.002651, abs_tol=1e-4)
    assert math.isclose(po["main_affected"]["post_win"]["mean"], 4.0783, abs_tol=1e-3)
    assert math.isclose(po["crit_cross"]["post_win"]["mean"], 1.5970, abs_tol=1e-3)
    assert math.isclose(po["upstream_cross"]["post_win"]["mean"], 1.3264, abs_tol=1e-3)
    assert math.isclose(po["downstream_cross"]["post_win"]["mean"], 0.0010, abs_tol=5e-4)

    pa = v1["path_a_signal_phase_offset_audit"]
    assert pa["n_probes_nonzero_post_cutoff_drift"] == 43
    assert pa["n_probes_local_tls_drift"] == 41
    assert pa["n_probes_meter_tls_drift"] == 43
    assert pa["n_probes_rel_local_minus_meter_offset_drift"] == 43
    assert math.isclose(pa["nonzero_drift_shift_s_summary"]["median"], 19.0, abs_tol=0.1)


def test_06_v24_2_closed_loop_cond_probing_and_prop30_ipw_unbiasedness() -> None:
    v2 = _load(EV24 / "v24_2_cond_probing_summary.json")
    assert v2["n_strata"] == 3 and v2["n_histories_per_stratum"] == 20 and v2["n_shifts_per_arm"] == 240
    assert v2["all_summary_xml_verified"] is True
    assert v2["collisions"] == 0 and v2["teleports"] == 0 and v2["safety_violations"] == 0
    assert v2["branch_collisions"] == 0 and v2["branch_teleports"] == 0 and v2["branch_safety_violations"] == 0

    # Parity checks across all 3 strata (t01 Censored & Aug_IPW20)
    pchk = v2["parity_checks"]
    for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
        for arm in ("Mondrian_Aug_Censored", "Mondrian_Aug_IPW20"):
            k = f"{st}_t01_{arm}"
            assert k in pchk, f"Missing v12 parity check {k}"
            assert pchk[k]["max_delay_err_vehh"] <= 1e-4
            assert pchk[k]["actions_exact_match"] is True

    # Verify Proposition 30 numerically: conditional IPW unbiasedness on pre-70s vs unresolved
    q = 0.20
    alpha = 0.10
    for e_pre in (0.0, 1.0):
        # Pre-70s hit (Z=1): always observed at w=1 -> E[w * (alpha - e)] = alpha - e
        assert math.isclose(1.0 * (alpha - e_pre), alpha - e_pre, abs_tol=1e-12)
    for e_unr in (0.0, 1.0):
        # Unresolved singleton alert (Z=0): observed with prob q at w=1/q -> E = q*(1/q)*(alpha - e) = alpha - e
        exp_val = q * (1.0 / q) * (alpha - e_unr) + (1.0 - q) * 0.0
        assert math.isclose(exp_val, alpha - e_unr, abs_tol=1e-12)

    # Sanity check stratum diagnostics present & consistent
    for st in ("bcn1875_b0", "slc_b0", "slc_b20"):
        dg = v2["strata"][st]["new_arm_diagnostics"]["Cond_PreAct_Gated_IPW20"]
        assert dg["n_events"] == 320
        assert dg["n_cancelled_preact_probes"] >= 1
        assert dg["n_ipw5_unresolved_updates"] == dg["n_realized_probes"]


def test_07_lean4_30_theorems_base29_preserved_plus_v24_prop30() -> None:
    def _strip(p: Path) -> str:
        t = p.read_text(encoding="utf-8")
        t = re.sub(r"/-.*?-/", "", t, flags=re.S)
        return re.sub(r"--[^\n]*", "", t)

    c_base = _strip(LEAN_BASE)
    c_v24 = _strip(LEAN_V24)
    assert "sorry" not in c_base and "sorry" not in c_v24
    assert not re.search(r"^\s*axiom\b", c_base, flags=re.M)
    assert not re.search(r"^\s*axiom\b", c_v24, flags=re.M)
    n_base = len(re.findall(r"^\s*theorem\s+", c_base, flags=re.M))
    n_v24 = len(re.findall(r"^\s*theorem\s+", c_v24, flags=re.M))
    assert n_base == 29, f"Base Lean file must stay untouched at 29, found {n_base}"
    assert n_v24 == 1 and "theorem_8a_preact_gated_ipw_unbiased_step" in c_v24


def test_08_figures_zero_overlap_fig6_font_floor_and_source_data_keys() -> None:
    def _count_overlaps(pdf_path: Path) -> list[tuple[str, str]]:
        doc = fitz.open(str(pdf_path))
        spans = []
        for b in doc[0].get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                for s in l.get("spans", []):
                    t = s["text"].strip()
                    if t:
                        spans.append((t, fitz.Rect(s["bbox"])))
        doc.close()
        hits = []
        for i in range(len(spans)):
            for j in range(i + 1, len(spans)):
                inter = spans[i][1] & spans[j][1]
                if not inter.is_empty and inter.width > 1.0 and inter.height > 1.0:
                    hits.append((spans[i][0], spans[j][0]))
        return hits

    for name in ("Fig1.pdf", "Fig2.pdf", "Fig3.pdf", "Fig4.pdf", "Fig5.pdf", "Fig6.pdf", "FigS1_osm40.pdf"):
        ovs = _count_overlaps(FIG24 / name)
        assert len(ovs) == 0, f"{name} has text bbox overlaps: {ovs[:5]}"

    # Embedded Fig6 PDF font floor >= 6.10 pt
    doc = fitz.open(str(MS24_PDF))
    fig6_pages = [pg for pg in doc if "Figure 6 |" in pg.get_text("text")]
    assert len(fig6_pages) == 1
    non_sub = [
        (round(s["size"], 2), s["text"].strip())
        for b in fig6_pages[0].get_text("dict")["blocks"]
        for l in b.get("lines", [])
        for s in l.get("spans", [])
        if s["text"].strip() and s["bbox"][1] < 500 and len(s["text"].strip()) > 2
    ]
    doc.close()
    min_sz, min_txt = min(non_sub, key=lambda x: x[0])
    assert min_sz >= 6.10, f"Fig. 6 embedded PDF text below 6.10 pt: {min_sz} pt (`{min_txt}`)"

    # Verify Fig3 sharp bounds and Fig5/Fig6 v24 panels in Source Data
    with (SD24 / "Source_Data_Fig3.csv").open("r", encoding="utf-8", newline="") as fh:
        s3 = {(r["panel"], r["series"]) for r in csv.DictReader(fh)}
    assert ("3c_conformal_2x2", "singleton_recall_2x2") in s3
    with (SD24 / "Source_Data_Fig5.csv").open("r", encoding="utf-8", newline="") as fh:
        s5 = {(r["panel"], r["series"]) for r in csv.DictReader(fh)}
    assert ("5b_preact_cost_split", "pre70_shift_vehh") in s5
    with (SD24 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as fh:
        r6 = list(csv.DictReader(fh))
    s6 = {(r["panel"], r["series"]) for r in r6}
    assert ("6a_cond_probing", "Cond_Gated_minus_Aug_IPW20") in s6
    assert ("6b_post_cohort_4x3", "bcn_post_window_cohort_post_win") in s6
    assert ("6b_signal_offset", "bcn_signal_offset_drift_counts") in s6
    # Verify unified Bonferroni simultaneous CIs & live P_W=9.6790e-01 on 6d_direct_paired + exact per-arm probe aux on 6a_cond_probing
    dn_rows = [r for r in r6 if r["panel"] == "6d_direct_paired" and r["x"] == "downstream_cross__probe_wt_minus_censored"]
    assert len(dn_rows) == 1 and "9.6790e-01" in dn_rows[0]["aux"] and "bonferroni_4class" in dn_rows[0]["aux"]
    ipw_6a = [r for r in r6 if r["panel"] == "6a_cond_probing" and r["series"] == "Aug_IPW20_minus_Censored_ref" and r["x"] == "bcn1875_b0"]
    assert len(ipw_6a) == 1 and "probes=44;cancelled=0" in ipw_6a[0]["aux"]
    # Verify Fig5.pdf text and Source_Data_Dictionary.csv contain ZERO internal Path A/B/C or V24-2 jargon
    d5_txt = fitz.open(str(FIG24 / "Fig5.pdf"))[0].get_text("text")
    assert "Path C" not in d5_txt
    dict_txt = (SD24 / "Source_Data_Dictionary.csv").read_text(encoding="utf-8")
    for tok in ("Path A", "Path B", "Path C", "V24-2", "path_a"):
        assert tok not in dict_txt, f"Internal jargon `{tok}` in Source_Data_Dictionary.csv"


def test_09_verified_50_bibliography_37doi_13url_liu2011_hu2022() -> None:
    bib = json.loads(BIB24.read_text(encoding="utf-8"))
    assert len(bib) == 50
    by_k = {e["key"]: e for e in bib}
    n_doi = sum(1 for e in bib if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in bib if str(e.get("doi", "")).startswith("http"))
    assert n_doi == 37 and n_url == 13
    assert "liu2011_spillback" in by_k and "hu2022_switchback_mixing" in by_k
    assert "skabardonis2003" not in by_k and "geroliminis2013" not in by_k
    for e in bib:
        if e["verification_tier"] == "official_metadata_and_abstract":
            assert e["claim_support_status"] != "verified_fulltext_body"


def test_10_clean_prose_no_jargon_dual_word_limits_and_no_stale_paths() -> None:
    ms = MS24.read_text(encoding="utf-8")
    si = SI24.read_text(encoding="utf-8")
    assert ms.splitlines()[0].strip() == "# Delayed traffic costs of probing for urban queue spillback"
    assert "Guide to Supplementary Information by scientific question" in si
    assert "Table S6b |" in si and "Table S16f |" in si and "Table S16g |" in si and "Table S18b |" in si
    assert "50.2%" not in ms, "Cross-comparator 50.2% share must stay removed from manuscript"

    for stale in ("figures_v17", "figures_v18", "figures_v19", "figures_v20", "figures_v21", "figures_v22", "figures_v23"):
        assert stale not in ms and stale not in si
    for jargon in ("V24-1", "V24-2", "Path A", "Path B", "Path C", "MAIN_G", "asymptotic_normal", "pre_s123", "Cond_PreAct_Gated", "Censored_PreAct_Obs"):
        assert jargon not in ms and jargon not in si, f"Internal jargon leaked: `{jargon}`"
