#!/usr/bin/env python3
"""v19.0 Permanent Scientific Contract Regression Tests (closing GPT-6.3 Astra v18 review L01-L12).

10 permanent contracts (bringing cumulative v10..v19 suite to 101/101):
  1. Fig. 1b complete 148/148 Peachtree distribution (including all 5 negative shrinkages <-12.5 m)
     and Lankershim >=10 m count (12/246).
  2. Fig. 1c strictly separated within-cluster weighted vs pooled risk-difference estimators;
     Fig. 1d min(1, Q/K_zone) stop-zone vs whole-link ranking reversal (0.5598 vs 0.5662) and
     May 1-18 LTM extra rejection (1.3417 veh, 0.0012%).
  3. Fig. 2a NA zero-control ratios (zero epsilon-inflated finite ratios) + 35.65% zoom disclosure;
     Fig. 3b per-month censoring counts (M=37, 44, 29) & complete CA second-station/missing-occ rules.
  4. Fig. 4a mean vehicle storage fraction across all 174 archived positive-mean monitored edges
     (banning "peak edge occupancy"); Fig. 4b SLC 0% frozen symmetric SA_WH (+13.95%, n=30, 4,000 boot)
     distinguished from calibrated directional (-23.9%).
  5. Table S5 four-regime break-even classification across all 40 cells (18 incident-free 8.95%-53.40%,
     2 dominated, 10 short dominating, 8 standard incl. 80.34% [Q_++=0.49], 2 inverted <39.03%, <0.17%)
     plus Table S11 (+5.40%-+12.99%) and Table S14 Barcelona dynamic safety-cap exits (98/320, 83/207, 64/164).
  6. Authentic production execution of `CausalClearanceDetector`, `FairNEMAControllerV8`, and
     `_apply_sawh_step` verifying every exact integer of the SI Note 2 Barcelona worked trace AND
     SLC directional `AFF_Y_OPP_G -> OPP_ONLY_G` safety compliance.
  7. Single-comparator Abstract & Fig. 6d exact 3-approach sum (+5.74 + +5.19 + +3.03 == +13.96)
     with 0/44 observed probe label flips vs pi_0.
  8. Table S10 complete 9-point q grid (including restored q=25%) and same-nominal-20% contrast.
  9. Focused 50/50 nearest-neighbor bibliography (Noaeen 2021, Han 2024, Wei 2021, Heydecker 2004,
     Huang 2016), explicit preprint labels and XTraffic GitHub URL.
 10. Synced Lean 4 header (29 theorem declarations), zero stale figures_v17/v18 paths, and permanent
     ban on all v18 scientific regressions across MS, SI and Source Data.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MS19 = ROOT / "paper/manuscript_v19_nature_cities.md"
SI19 = ROOT / "paper/supplementary_information_v19.md"
MS19_TEX = ROOT / "paper/manuscript_v19_nature_cities.tex"
SI19_TEX = ROOT / "paper/supplementary_information_v19.tex"
BIB19 = ROOT / "paper/v19_verified_bibliography.json"
SD19 = ROOT / "paper/source_data_v19"
LEAN_FILE = ROOT / "formal_proofs/CascadeWaveTheorems.lean"


def test_01_fig1b_complete_148_peachtree_and_lankershim_12_of_246() -> None:
    with (SD19 / "Source_Data_Fig1.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    cyc = [float(r["y"]) for r in rows if r["panel"] == "1b_cycles" and r["series"] == "peachtree_all_cycles"]
    hist = [int(float(r["y"])) for r in rows if r["panel"] == "1b_hist" and r["series"] == "peachtree_growth_hist"]
    assert len(cyc) == 148
    assert sum(hist) == 148
    assert sum(1 for v in cyc if v < -12.5) == 5
    assert math.isclose(min(cyc), -23.31, abs_tol=0.02)
    ms = MS19.read_text(encoding="utf-8")
    si = SI19.read_text(encoding="utf-8")
    assert "148/148" in ms and "-23.31" in ms and "12/246" in ms
    assert "148/148" in si and "12/246" in si


def test_02_fig1c_strict_estimator_split_and_fig1d_matched_inflow_reversal() -> None:
    with (SD19 / "Source_Data_Fig1.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    wc = [r for r in rows if r["panel"] == "1c_cluster" and r["series"] == "udot_2lane_within_cluster_weighted"]
    pl = [r for r in rows if r["panel"] == "1c_cluster" and r["series"] == "udot_2lane_pooled_risk_diff"]
    assert len(wc) == 4 and len(pl) == 4
    assert [round(float(r["y"]), 2) for r in wc] == [5.36, 2.67, 2.03, 0.75]
    assert all(r["ci_lo"].strip() == "" and r["ci_hi"].strip() == "" for r in wc)
    assert [round(float(r["y"]), 2) for r in pl] == [5.53, 5.53, 2.07, 2.07]
    assert all(r["ci_lo"].strip() != "" and r["ci_hi"].strip() != "" for r in pl)

    d1 = [r for r in rows if r["panel"] == "1d" and r["series"] == "conf_may21_31"]
    assert [round(float(r["y"]), 4) for r in d1] == [0.6573, 0.6541, 0.5000, 0.4590, 0.4484]
    ms = MS19.read_text(encoding="utf-8")
    si = SI19.read_text(encoding="utf-8")
    assert "0.5598" in ms and "0.5662" in ms
    assert "1.3417" in ms and "0.0012%" in ms
    assert "K_{\\mathrm{zone}}" in ms
    assert "0.5598" in si and "1.3417" in si


def test_03_fig2a_na_zero_control_ratios_and_california_complete_outcome_rules() -> None:
    with (SD19 / "Source_Data_Fig2.csv").open("r", encoding="utf-8", newline="") as f:
        r2 = list(csv.DictReader(f))
    grid = [r for r in r2 if r["panel"] == "2a" and r["series"] == "ca_5m_phase_grid"]
    assert len(grid) == 31
    zero_ctrl = [r for r in grid if "ctrl_rate=0.0000;" in r["aux"]]
    assert len(zero_ctrl) == 5
    assert all("rr=NA_zero_ctrl" in r["aux"] for r in zero_ctrl)
    raw2 = (SD19 / "Source_Data_Fig2.csv").read_text(encoding="utf-8")
    for bad in ("79.365", "256.410", "612.245", "344.828"):
        assert bad not in raw2

    with (SD19 / "Source_Data_Fig3.csv").open("r", encoding="utf-8", newline="") as f:
        r3 = list(csv.DictReader(f))
    b3 = [r for r in r3 if r["panel"] == "3b"]
    aux3 = " | ".join(r["aux"] for r in b3)
    for tok in ("M_cens=37", "M_cens=44", "M_cens=29"):
        assert tok in aux3
    ms = MS19.read_text(encoding="utf-8")
    si = SI19.read_text(encoding="utf-8")
    for tok in ("35.65%", "2.4 km", "350 m", "6.5 km", "missing-occupancy", "14,333", "364", "M = 37, 44, 29"):
        assert tok in ms.replace("$", ""), f"Missing CA/Fig2a token `{tok}` in MS"
    assert "14,333" in si and "missing occupancy relaxes" in si.lower()


def test_04_fig4a_mean_storage_fraction_all_174_edges_and_fig4b_slc_frozen_sym() -> None:
    with (SD19 / "Source_Data_Fig4.csv").open("r", encoding="utf-8", newline="") as f:
        r4 = list(csv.DictReader(f))
    a4 = [r for r in r4 if r["panel"] == "4a"]
    assert len(a4) == 76 + 33 + 65 == 174
    assert all(r["unit"] == "mean_storage_fraction_0_to_1" for r in a4)
    assert all(float(r["y"]) > 0.0 for r in a4)

    b4 = {(r["series"], r["x"]): r for r in r4 if r["panel"] == "4b"}
    slc_sh = b4[("SA_WH", "SLC 0% byp (SA_WH)")]
    assert math.isclose(float(slc_sh["y"]), 13.95, abs_tol=0.02)
    assert "n_seeds=30" in slc_sh["aux"] and "boot=4000" in slc_sh["aux"]
    ms = MS19.read_text(encoding="utf-8")
    si = SI19.read_text(encoding="utf-8")
    dic = (SD19 / "Source_Data_Dictionary.csv").read_text(encoding="utf-8")
    for txt in (ms, si, dic):
        assert "peak edge occupancy" not in txt.lower()
    assert "13.95" in ms and "-23.9" in ms and "174" in ms


def test_05_table_s5_four_regime_break_even_and_s11_s14_boundaries() -> None:
    b1 = json.loads(
        (ROOT / "artifacts/remote_evidence/v11_closure_20261206/v11_b1_identity_and_stats_closure.json").read_text(encoding="utf-8")
    )
    qtab = b1["v10_2b_ppv_four_quadrant_closure"]
    inc_free = []
    short_blk = []
    for bt in ("b0_0pct", "b1_20pct"):
        for ak, ad in qtab[bt].items():
            g_tp = float(ad["g_tp_mean_saved_vehh"])
            for rk, rd in ad["neg_regimes"].items():
                row = {"bt": bt, "ak": ak, "rk": rk, "G": g_tp, "C": float(rd["c_fp_mean_added_vehh"]), **rd}
                if rk.startswith("dur0_"):
                    inc_free.append(row)
                else:
                    short_blk.append(row)
    assert len(inc_free) == 20 and len(short_blk) == 20
    std_free = [float(r["ppv_star_pct"]) for r in inc_free if r["G"] > 0 and r["C"] > 0]
    dom_free = [r for r in inc_free if r["G"] <= 0 and r["C"] > 0]
    assert len(std_free) == 18 and len(dom_free) == 2
    assert math.isclose(min(std_free), 8.95, abs_tol=0.01)
    assert math.isclose(max(std_free), 53.40, abs_tol=0.01)

    inv_short = [r for r in short_blk if r["G"] < 0 and r["C"] < 0]
    assert len(inv_short) == 2
    inv_pcts = sorted((-r["C"] / (-(r["G"] + r["C"]))) * 100.0 for r in inv_short)
    assert math.isclose(inv_pcts[0], 0.1712, abs_tol=0.01)
    assert math.isclose(inv_pcts[1], 39.03, abs_tol=0.02)

    ms = MS19.read_text(encoding="utf-8")
    si = SI19.read_text(encoding="utf-8")
    ms_clean = ms.replace(r"\%", "%")
    for tok in ("8.95%–53.40%", "39.03%", "0.17%", "80.34%", "5.40", "12.99", "98/320", "83/207", "64/164"):
        assert tok in ms_clean, f"Missing Table S5/S11/S14 token `{tok}` in MS"
    for tok in ("8.95%–53.40%", "Inv. $p < 39.03\\%$", "Inv. $p < 0.17\\%$", "98/320", "83/207", "64/164"):
        assert tok in si, f"Missing Table S5/S14 token `{tok}` in SI"


def test_06_production_green_time_actuation_and_recovery_worked_trace() -> None:
    for rel in ("scripts/remote/v8_audit", "scripts/remote/v10_closure", "scripts/remote/v11_closure", "scripts/remote/v12_closure"):
        p_str = str(ROOT / rel)
        if p_str not in sys.path:
            sys.path.insert(0, p_str)
    import run_v8_r3_faithful_sumo_worker as v8
    import run_v10_r3_same_clock_worker as r3
    import run_v12_c1_causal_bifurcation_worker as w12

    class _DummyTL:
        def setRedYellowGreenState(self, tid: str, st: str) -> None:
            pass

    class _DummyTraci:
        trafficlight = _DummyTL()

    # 1. Barcelona symmetric one-way worked trace (nominal 90 s cycle, 52/28 green, y=3, ar=2, g_min=12)
    bcn_mask = {
        "n": 4, "offset": 0, "has_opp": False, "has_cross": True,
        "MAIN_G": "GGrr", "MAIN_Y": "yyrr", "ALL_R": "rrrr",
        "CROSS_G": "rrGG", "CROSS_Y": "rryy", "OPP_ONLY_G": "rrrr", "OPP_ONLY_Y": "rrrr",
        "main_idx": [0, 1], "cross_idx": [2, 3],
    }
    spec_bcn = {
        "g_main": 52, "g_cross": 28, "g_min": 12,
        "tls_ordered": [(0, "up1", 0), (1, "up2", 0), (2, "loc", 0)],
    }
    ctrls = {
        tid: v8.FairNEMAControllerV8(tid, bcn_mask, 90, 52, 28, 3, 2, 12)
        for tid in ("up1", "up2", "loc")
    }
    params = v8.FROZEN_OPERATING_LAW_PARAMS
    assert math.isclose(params["sawh_rho_lo"], 0.25, abs_tol=1e-12)
    assert math.isclose(params["sawh_rho_hi"], 0.65, abs_tol=1e-12)
    assert math.isclose(params["sawh_min_share"], 0.20, abs_tol=1e-12)

    # Active phase: rho_up = 0.35 -> hd = 0.75 -> up1=25/55, up2=33/47, loc=43/37
    w12._apply_sawh_step(
        _DummyTraci(), spec_bcn, {"use_dir": False}, ctrls, {"up1", "up2", "loc"}, ["up1", "up2"], "loc",
        {"up_rho": 0.35, "crit_rho": 0.40}, True, False, params, True,
    )
    assert (ctrls["up1"].g_main_cur, ctrls["up1"].g_cross_cur) == (25, 55)
    assert (ctrls["up2"].g_main_cur, ctrls["up2"].g_cross_cur) == (33, 47)
    assert (ctrls["loc"].g_main_cur, ctrls["loc"].g_cross_cur) == (43, 37)

    # Post-recovery hold phase: rho_up = 0.35, rho_crit = 0.18 < 0.22 -> hd = 0.75 * 0.35 = 0.2625
    # up1 = 43/37, up2 = 45/35, loc = nominal 52/28 (since crit_rho <= 0.35)
    w12._apply_sawh_step(
        _DummyTraci(), spec_bcn, {"use_dir": False}, ctrls, {"up1", "up2", "loc"}, ["up1", "up2"], "loc",
        {"up_rho": 0.35, "crit_rho": 0.18}, False, True, params, True,
    )
    assert (ctrls["up1"].g_main_cur, ctrls["up1"].g_cross_cur) == (43, 37)
    assert (ctrls["up2"].g_main_cur, ctrls["up2"].g_cross_cur) == (45, 35)
    assert (ctrls["loc"].g_main_cur, ctrls["loc"].g_cross_cur) == (52, 28)

    # 2. Recovery detector exact tick (t=727 exit, t=755 hold end, t=1260 safety cap)
    det = r3.CausalClearanceDetector(t_0=600, t_act=670, v_ff=15.0, min_active_s=30, confirm_s=15, max_cap_s=660)
    cleared_tick = next(
        t for t in range(670, 760)
        if det.update(t, *( (2.0, 0.60, 5.0) if t < 700 else (10.0, 0.10, 0.0) ))
    )
    assert cleared_tick == 727 and cleared_tick + 28 == 755

    # 3. SLC directional mode: cuts g_aff_cur while preserving opposing green safely
    slc_mask = {
        "n": 4, "offset": 0, "has_opp": True, "has_cross": True,
        "MAIN_G": "GGrr", "MAIN_Y": "yyrr", "ALL_R": "rrrr",
        "CROSS_G": "rrGG", "CROSS_Y": "rryy", "OPP_ONLY_G": "rGrr", "OPP_ONLY_Y": "ryrr",
        "main_idx": [0, 1], "cross_idx": [2, 3],
    }
    slc_ctrl = v8.FairNEMAControllerV8("slc_up1", slc_mask, 108, 62, 36, 3, 2, 12)
    spec_slc = {"g_main": 62, "g_cross": 36, "g_min": 12, "tls_ordered": [(0, "slc_up1", 0)]}
    seen_phases: set[str] = set()
    for _ in range(120):
        w12._apply_sawh_step(
            _DummyTraci(), spec_slc, {"use_dir": True}, {"slc_up1": slc_ctrl}, {"slc_up1"}, ["slc_up1"], "slc_loc",
            {"up_rho": 0.35, "crit_rho": 0.40}, True, False, params, True,
        )
        seen_phases.add(slc_ctrl.phase)
    assert slc_ctrl.dir_meter_active is True
    assert slc_ctrl.g_aff_cur == 30 and slc_ctrl.g_main_cur == 62 and slc_ctrl.g_cross_cur == 36
    assert "AFF_Y_OPP_G" in seen_phases and "OPP_ONLY_G" in seen_phases
    assert slc_ctrl.safety_violations == 0


def test_07_single_comparator_abstract_fig6_exact_sum_and_0_of_44_probe_flips() -> None:
    with (SD19 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as f:
        r6 = list(csv.DictReader(f))
    dp = {r["x"]: float(r["y"]) for r in r6 if r["panel"] == "6d_direct_paired"}
    ma = dp["main_affected__probe_wt_minus_censored"]
    cc = dp["crit_cross__probe_wt_minus_censored"]
    uc = dp["upstream_cross__probe_wt_minus_censored"]
    ua = dp["upstream_cross__probe_wt_minus_always_meter"]
    assert math.isclose(ma + cc + uc, 13.96, abs_tol=0.02)
    assert math.isclose(ua, 5.73, abs_tol=0.02)

    hm13 = json.loads(
        (ROOT / "artifacts/remote_evidence/v13_closure_20261208/v13_c1_homogeneous_all_event_targets.json").read_text(encoding="utf-8")
    )
    bcn_dis = hm13["strata"]["bcn1875_b0"]["arms"]["Mondrian_Aug_IPW20"]["label_disagreements_exact_rng_free"]
    assert bcn_dis["probed_obs_vs_exact_pi0_rng_free"] == [0, 44]

    ms = MS19.read_text(encoding="utf-8")
    m_abs = re.search(r"## Abstract\s*\n\n([^\n]+)", ms)
    assert m_abs is not None
    abs_txt = m_abs.group(1)
    for tok in ("0/44", "+13.96", "+5.74", "+5.19", "+3.03"):
        assert tok in abs_txt, f"Missing single-comparator Abstract token `{tok}`"
    assert "+5.73" not in abs_txt and "5.73" not in abs_txt


def test_08_table_s10_complete_9_grid_q25_and_same_nominal_20pct() -> None:
    si = SI19.read_text(encoding="utf-8")
    m_s10 = re.search(r"### Table S10 \|.*?(?=\n### |\n## |\Z)", si, flags=re.S)
    assert m_s10 is not None
    s10 = m_s10.group(0)
    for q_row in ("| 0% |", "| 5% |", "| 10% |", "| 15% |", "| 20% |", "| 25% |", "| 30% |", "| 50% |", "| 100% |"):
        assert q_row in s10, f"Missing Table S10 row `{q_row}`"
    for tok in ("83.3%", "90.1%", "25.2%", "17.5%"):
        assert tok in s10


def test_09_focused_50_bibliography_nearest_neighbors_and_preprints() -> None:
    bib = json.loads(BIB19.read_text(encoding="utf-8"))
    assert len(bib) == 50
    by_k = {e["key"]: e for e in bib}
    for req_k in ("noaeen2021_spillback", "han2024_field_spillover", "wei2021_selective_labels", "heydecker2004_feedback", "huang2016_dualcontrol"):
        assert req_k in by_k, f"Missing required v19 bibliography key `{req_k}`"
    assert "Preprint at https://arxiv.org/abs/2609.07251" in by_k["elhalabi2026_preprint"]["citation"]
    assert "Preprint at https://arxiv.org/abs/2611.17059" in by_k["wang2026_preprint"]["citation"]
    ms = MS19.read_text(encoding="utf-8")
    assert "https://github.com/XAITraffic/XTraffic" in ms


def test_10_lean_header_synced_and_v18_regressions_permanently_banned() -> None:
    lean_txt = LEAN_FILE.read_text(encoding="utf-8")
    assert "29 `theorem` declarations" in lean_txt
    assert "15 `theorem` declarations" not in lean_txt and "15 theorem declarations" not in lean_txt
    ms = MS19.read_text(encoding="utf-8")
    si = SI19.read_text(encoding="utf-8")
    for p in (MS19_TEX, SI19_TEX):
        if p.exists():
            tt = p.read_text(encoding="utf-8")
            assert "figures_v18" not in tt and "figures_v17" not in tt
    for pat in (
        r"8\.95%–24\.13%",
        r"peak edge occupancy",
        r"alters the counterfactual",
        r"figures_v18",
        r"figures_v17",
        r"\b79\.365\b",
        r"\b256\.410\b",
        r"\b612\.245\b",
        r"\b344\.828\b",
    ):
        assert not re.search(pat, ms, flags=re.I), f"Banned v18 regression in MS: {pat}"
        assert not re.search(pat, si, flags=re.I), f"Banned v18 regression in SI: {pat}"
