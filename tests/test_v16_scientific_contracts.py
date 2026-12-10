#!/usr/bin/env python3
"""v16.0 Permanent Scientific Contract Regression Tests (closing Astra v15 review H01-H12).

10 permanent contracts (bringing cumulative v10..v16 suite to 71/71):
  1. SI Note 1 joint arrival condition & Astra's (0, 200, 1, 5, 40) non-arrival counterexample.
  2. Exact Farey(16) rational recovery for all 18 Table S15 contrasts (SLC 0% P = 0.3750/0.7695/0.9697,
     SLC 20% fixed-pi0 +5.6017 [+0.1863, +11.0171], BCN valid paired histories n = 2/20 and 3/20).
  3. Austin field audit metric contract (Bluetooth segment average-speed drop >= 5 mph, NOT travel-time drop).
  4. California empirical "higher" quantile (1 + ceil((n-1)(1-a))) vs SUMO split-conformal rank
     (ceil((n+1)(1-a))) divergence contract (n=10, alpha=0.12 -> rank 9 vs rank 10).
  5. Clock & non-overlapping blockage contract (60-480 s blockages at 900+/-30 s onset spacing ->
     >=360 s separation, zero physical blockage overlap; 19-min / 1,140-s post-issue window to onset +20 min).
  6. Same-definition 5-s internal-link comparison contract (SLC pooled 61->61, SLC through 60->59,
     BCN 174->174, Paris 199->194).
  7. Independent Source_Data_Fig6.csv reconstruction contract (+8.35 [+2.87, +13.83],
     +5.73 [+0.79, +10.66] non-zero, +3.03 [-2.40, +8.46] spanning zero).
  8. Independent Source_Data_Fig5.csv reconstruction contract (60->59 SLC through, 199->194 Paris).
  9. Compiled SI PDF Fig. S1 visual-object & zero-placeholder contract (PyMuPDF drawings > 200,
     readable city labels, zero SIFIG: placeholder).
 10. Nearest-neighbor bibliography & v15 regression-ban contract (Geroliminis & Skabardonis 2011,
     Wu, Liu & Gettman 2010, Lei & Candes 2021 present; Austin travel-time drop, SLC 0% P>0.75,
     61-to-59 mix, and 900-s blockages permanently banned).
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import re

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _predict_strict_post_reopening_arrival(x0: float, L: float, s: float, w: float, delta: float) -> tuple[bool, float, float, float]:
    assert 0.0 <= x0 < L and 0.0 < s < w and delta > 0.0
    phi = (x0 + s * delta) / L
    psi = phi + s / w
    x_star = w * (x0 + s * delta) / (w - s)
    arrives_pos_dur_after_reopening = (phi < 1.0) and (psi > 1.0)
    return arrives_pos_dur_after_reopening, phi, psi, x_star


def test_01_si_note1_joint_arrival_condition_and_50m_vs_200m_counterexample() -> None:
    arrived, phi, psi, x_star = _predict_strict_post_reopening_arrival(x0=0.0, L=200.0, s=1.0, w=5.0, delta=40.0)
    assert math.isclose(phi, 0.2, abs_tol=1e-12)
    assert math.isclose(psi, 0.4, abs_tol=1e-12)
    assert math.isclose(x_star, 50.0, abs_tol=1e-12)
    assert phi < 1.0 and x_star < 200.0
    assert arrived is False
    arrived2, phi2, psi2, x_star2 = _predict_strict_post_reopening_arrival(x0=0.0, L=100.0, s=2.0, w=5.0, delta=40.0)
    assert phi2 < 1.0 and psi2 > 1.0 and x_star2 > 100.0 and arrived2 is True


def test_02_exact_farey16_unrounded_s15_audit() -> None:
    p = ROOT / "artifacts/remote_evidence/v16_closure_20261210/v16_exact_unrounded_s15_audit.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    assert d["contrasts_verified_against_v13_3dec"] == 18
    assert d["contrasts_verified_against_v15_exact_p"] == 18
    assert d["zero_new_sumo_runs"] is True
    s0 = d["strata"]["slc_b0"]
    assert math.isclose(s0["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"], 0.375, abs_tol=1e-9)
    assert math.isclose(s0["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"], 0.76953125, abs_tol=1e-9)
    assert math.isclose(s0["homogeneous_pi_cont"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["exact_sign_flip_detail"]["exact_sign_flip_p"], 0.9697265625, abs_tol=1e-9)
    s2p = d["strata"]["slc_b20"]["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]
    assert math.isclose(s2p["traj_mean_diff_pp"], 5.6017, abs_tol=0.002)
    assert math.isclose(s2p["traj_t_ci95_pp"][0], 0.1863, abs_tol=0.002)
    assert math.isclose(s2p["traj_t_ci95_pp"][1], 11.0171, abs_tol=0.002)
    assert s2p["traj_mean_1dec_pp"] == 5.6 and s2p["traj_t_ci95_1dec_pp"] == [0.2, 11.0]
    bcn = d["strata"]["bcn1875_b0"]
    assert bcn["external_baseline"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["n_valid_paired_histories"] == 2
    assert bcn["homogeneous_pi0"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["n_valid_paired_histories"] == 3
    assert bcn["homogeneous_pi_cont"]["Mondrian_Aug_IPW20__minus__Mondrian_Aug_Censored"]["n_valid_paired_histories"] == 3


def test_03_austin_average_speed_drop_contract() -> None:
    src = (ROOT / "scripts/remote/v8_audit/run_v8_r1d_austin_excluded.py").read_text(encoding="utf-8")
    assert 'r["average_speed_mph"]' in src
    assert "dv >= 5.0" in src
    ms = (ROOT / "paper/manuscript_v16_nature_cities.md").read_text(encoding="utf-8")
    assert "travel-time drop" not in ms.lower()
    assert "average-speed" in ms.lower() or "avg.-speed" in ms.lower()


def test_04_california_higher_quantile_vs_sumo_split_conformal() -> None:
    scores = np.arange(1, 11, dtype=float)
    n, alpha = 10, 0.12
    ca_val = float(np.quantile(scores, 1.0 - alpha, method="higher"))
    ca_rank_1idx = 1 + math.ceil((n - 1) * (1.0 - alpha))
    assert ca_rank_1idx == 9 and ca_val == 9.0
    sumo_rank_1idx = math.ceil((n + 1) * (1.0 - alpha))
    assert sumo_rank_1idx == 10 and sumo_rank_1idx != ca_rank_1idx


def test_05_non_overlapping_blockages_vs_overlapping_observation_windows() -> None:
    nominal_spacing = 900
    jitter = 30
    min_inter_onset = nominal_spacing - 2 * jitter
    max_duration = 480
    min_clear_to_next_onset = min_inter_onset - max_duration
    assert min_inter_onset == 840
    assert min_clear_to_next_onset == 360 and min_clear_to_next_onset > 0
    post_issue_len_s = 1200 - 60
    assert post_issue_len_s == 1140 and post_issue_len_s / 60 == 19.0
    assert (1200 - 960, 1200 - 840) == (240, 360)
    assert (1140 - 960, 1140 - 840) == (180, 300)


def test_06_same_definition_5s_internal_link_counts() -> None:
    c2 = json.loads((ROOT / "artifacts/remote_evidence/v15_closure_20261210/v15_c2_through_and_internal_lane_audit.json").read_text(encoding="utf-8"))
    slc = c2["cities"]["slc_700e_sb_osm"]["counts_of_200"]
    bcn = c2["cities"]["barcelona_imd_1875"]["counts_of_200"]
    par = c2["cities"]["paris_bsg_osm"]["counts_of_200"]
    assert (slc["y_primary_ext_pool_sust5s"], slc["y_v15_phys_int_pool_sust5s"]) == (61, 61)
    assert (slc["y_v15_strict_through_ext_sust5s"], slc["y_v15_phys_int_through_sust5s"]) == (60, 59)
    assert (bcn["y_primary_ext_pool_sust5s"], bcn["y_v15_phys_int_pool_sust5s"]) == (174, 174)
    assert (bcn["y_v15_strict_through_ext_sust5s"], bcn["y_v15_phys_int_through_sust5s"]) == (174, 174)
    assert (par["y_primary_ext_pool_sust5s"], par["y_v15_phys_int_pool_sust5s"]) == (199, 194)
    assert (par["y_v15_strict_through_ext_sust5s"], par["y_v15_phys_int_through_sust5s"]) == (199, 194)


def test_07_independent_source_data_fig6_reconstruction() -> None:
    with (ROOT / "paper/source_data_v16/Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    by_psx = {(r["panel"], r["series"], r["x"]): r for r in rows}
    r_pi = by_psx[("6b_paired_contrast", "exploratory_post_minus_in_single_probe", "bcn1875_b0__post_minus_in_single_probe")]
    assert math.isclose(float(r_pi["y"]), 8.3486, abs_tol=0.01)
    assert math.isclose(float(r_pi["ci_lo"]), 2.8671, abs_tol=0.01)
    assert math.isclose(float(r_pi["ci_hi"]), 13.8301, abs_tol=0.01)
    assert "spans_zero=False" in r_pi["aux"]
    r_ia = by_psx[("6d_direct_paired", "bcn_upstream_cross_direct_paired", "probe_wt_minus_always_meter")]
    assert math.isclose(float(r_ia["y"]), 5.7282, abs_tol=0.01)
    assert math.isclose(float(r_ia["ci_lo"]), 0.7919, abs_tol=0.01)
    assert math.isclose(float(r_ia["ci_hi"]), 10.6645, abs_tol=0.01)
    assert "spans_zero=False" in r_ia["aux"]
    r_ic = by_psx[("6d_direct_paired", "bcn_upstream_cross_direct_paired", "probe_wt_minus_censored_adaptive")]
    assert math.isclose(float(r_ic["y"]), 3.0301, abs_tol=0.01)
    assert float(r_ic["ci_lo"]) < 0.0 < float(r_ic["ci_hi"])
    assert math.isclose(float(r_ic["ci_lo"]), -2.4016, abs_tol=0.01)
    assert math.isclose(float(r_ic["ci_hi"]), 8.4617, abs_tol=0.01)
    assert "spans_zero=True" in r_ic["aux"]


def test_08_independent_source_data_fig5_sust5s_reconstruction() -> None:
    with (ROOT / "paper/source_data_v16/Source_Data_Fig5.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    by_psx = {(r["panel"], r["series"], r["x"]): float(r["y"]) for r in rows}
    assert by_psx[("5a_sust5s_audit", "strict_through_ext_sust5s_count", "slc_700e_sb_osm")] == 60.0
    assert by_psx[("5a_sust5s_audit", "phys_int_through_sust5s_count", "slc_700e_sb_osm")] == 59.0
    assert by_psx[("5a_sust5s_audit", "ext_pool_sust5s_count", "slc_700e_sb_osm")] == 61.0
    assert by_psx[("5a_sust5s_audit", "phys_int_pool_sust5s_count", "slc_700e_sb_osm")] == 61.0
    assert by_psx[("5a_sust5s_audit", "strict_through_ext_sust5s_count", "paris_bsg_osm")] == 199.0
    assert by_psx[("5a_sust5s_audit", "phys_int_through_sust5s_count", "paris_bsg_osm")] == 194.0


def test_09_si_pdf_figs1_embedded_and_zero_placeholder() -> None:
    import fitz
    pdf_p = ROOT / "paper/supplementary_information_v16.pdf"
    assert pdf_p.exists()
    doc = fitz.open(str(pdf_p))
    full_txt = "\n".join(pg.get_text("text") for pg in doc)
    assert "SIFIG:" not in full_txt and "SIFIGTOKEN" not in full_txt
    s1_hits = [
        (i + 1, len(doc[i].get_drawings()), len(doc[i].get_images()), doc[i].get_text("text"))
        for i in range(len(doc))
        if "Supplementary Fig. S1 |" in doc[i].get_text("text")
    ]
    assert len(s1_hits) == 1
    _, n_draw, n_img, txt = s1_hits[0]
    assert n_draw > 200 or n_img > 0
    assert "Salt Lake City" in txt and "Barcelona" in txt and "Paris" in txt
    doc.close()


def test_10_nearest_neighbor_bibliography_and_v15_regressions_banned() -> None:
    ms = (ROOT / "paper/manuscript_v16_nature_cities.md").read_text(encoding="utf-8")
    si = (ROOT / "paper/supplementary_information_v16.md").read_text(encoding="utf-8")
    for req in ("Geroliminis, N. & Skabardonis, A.", "Wu, X., Liu, H. X. & Gettman, D.", "Lei, L. & Candès, E. J."):
        assert req in ms, f"Missing nearest-neighbor reference: {req}"
    for banned in (
        r"travel-time drop",
        r"61 to 59 through",
        r"P\s*>\s*0\.75",
        r"900-s blockages",
        r"(?<!non-)overlapping blockages",
        r"Across three corridors,\s*we show",
        r"strict zero-fallback XML",
        r"Legacy hybrid",
    ):
        assert not re.search(banned, ms, flags=re.I), f"Banned v15 regression in MS: {banned}"
        assert not re.search(banned, si, flags=re.I), f"Banned v15 regression in SI: {banned}"
