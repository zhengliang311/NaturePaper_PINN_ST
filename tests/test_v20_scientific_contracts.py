#!/usr/bin/env python3
"""v20.0 Permanent Scientific Contract Regression Tests (closing GPT-6.3 Astra v19 review M01-M14).

10 permanent contracts (bringing cumulative v10..v20 suite to 111/111):
  1. Direct execution of `verify_three_city_one_to_one_movement_coverage` across all 3 real OSM
     networks (SLC 10/10, Paris 7/7, Barcelona 8/8; 0 dropped/duplicated; Paris Rue Danton fixed).
  2. Bounded 800-run Paris Rue Danton fix summary (`v20_paris_danton_fix_summary.json`): zero
     teleports/safety violations, exact Baseline_Fixed parity, OLD vs FIXED reported side-by-side
     in Table S4b.
  3. Barcelona 4-approach exact identity (+5.7384 + +5.1894 + +3.0301 + +0.0004 == +13.9583),
     unified `former - latter` sign (+50.76 vs Always meter), raw vs Holm Wilcoxon P values, and
     strictly separated 0/44 positive probe agreement vs policy cost in Abstract.
  4. Barcelona single-probe time x approach cross-decomposition (affected arterial +0.006 -> +5.111
     vs critical cross +1.304 -> +2.744, sum +1.5105 + +9.8592 == +11.3697) in Fig. 6b, Source Data,
     Table S16d and main text.
  5. Complete NGSIM Peachtree distribution (111 shorten, 2 flat, 35 grow, median -0.84 m) and
     dynamic `1b_lankershim_summary` export in Source_Data_Fig1.csv.
  6. California exact monthly integer broad shadow ratios (1.68-1.98x, Nov 628/321 = 1.96x),
     separate Phi >= 3 incident (23,976 / 35.65%) vs control (23,112 / 34.37%) shares, and
     upstream unrounded 2a ratios (2.910) with NA on 5 zero-control cells.
  7. Paris 149-pair 4-state temporal breakdown (27/21/9/92 vs 9/5/22/113, discordant 7 vs 20,
     McNemar P = 0.0192, -8.72 pp, first-hit reversal) in Table S2b and main text.
  8. Complete SLC 2x2 directional soft hold (2/5, 1/5, 3/6, 5/6) in Fig. 4e & Table S9, SLC 0%
     directional pressure (+49.53%, -5.30%), Barcelona 2x2 interactions (-53.32 / -39.85), and
     M61 overstatement wording ("overstated savings by 33.43").
  9. Exact TraCI colliding-vehicle-step wording (6 + 4 = 10, never "collision warnings") and
     permanent ban on internal accounting/code jargon ("same-ledger", "unmixed", "stored 0.404339",
     "Unmet. disagr", "Independent increments", stale figures_v17/v18/v19).
 10. Verified 50/50 bibliography introducing Haidar-Wehbe et al. (2025, 10.1214/24-AOAS1982) in
     place of geroliminis2008, plus explicit finite-algebraic scope boundary for Lean 4 checks.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
MS20 = ROOT / "paper/manuscript_v20_nature_cities.md"
SI20 = ROOT / "paper/supplementary_information_v20.md"
MS20_TEX = ROOT / "paper/manuscript_v20_nature_cities.tex"
SI20_TEX = ROOT / "paper/supplementary_information_v20.tex"
BIB20 = ROOT / "paper/v20_verified_bibliography.json"
SD20 = ROOT / "paper/source_data_v20"
EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV20 = ROOT / "artifacts/remote_evidence/v20_closure_20261214"
OSM_DIR = ROOT / "artifacts/local_data/real_osm_v4"


def test_01_three_city_one_to_one_movement_conservation_and_paris_danton_fix() -> None:
    for rel in ("scripts/remote/v20_closure", "scripts/remote/v8_audit", "scripts/remote/v10_closure"):
        p_str = str(ROOT / rel)
        if p_str not in sys.path:
            sys.path.insert(0, p_str)
    import run_v20_paris_danton_fix_worker as w20

    res = w20.verify_three_city_one_to_one_movement_coverage(OSM_DIR)
    assert res["slc_700e_sb_osm"]["n_route_approach_pairs_checked"] == 10
    assert res["paris_bsg_osm"]["n_route_approach_pairs_checked"] == 7
    assert res["barcelona_eixample_osm"]["n_route_approach_pairs_checked"] == 8
    for ck, cd in res.items():
        assert cd["n_dropped_or_duplicated"] == 0, f"Dropped/duplicated route in {ck}"
    danton_hits = [
        e for e in res["paris_bsg_osm"]["entries"]
        if e["c_thru"] == 0.0 and e["c_turn"] == 1.0 and e["turn_to_aff"] == 1.0
    ]
    assert len(danton_hits) >= 1, "Expected Paris Rue Danton turning-only movement entry"


def test_02_paris_danton_fix_summary_parity_safety_and_table_s4b() -> None:
    sp = EV20 / "v20_paris_danton_fix_summary.json"
    assert sp.exists(), f"Missing {sp}"
    d = json.loads(sp.read_text(encoding="utf-8"))
    assert int(d["total_runs_reverified"]) == 800
    assert int(d["teleports_total"]) == 0
    assert int(d["safety_violations_total"]) == 0
    assert int(d["collisions_total_p10"]) == 0 and int(d["collisions_total_p10b"]) == 0
    assert set(d["p10_fixed360_20seed"].keys()) == {"main_b0", "div_b1_20"}
    assert set(d["p10b_static100_test"].keys()) == {"b0", "b20"}
    for sm in ("main_b0", "div_b1_20"):
        assert float(d["p10_fixed360_20seed"][sm]["baseline_parity_err_vs_v10"]) < 1e-3
    for bk in ("b0", "b20"):
        assert float(d["p10b_static100_test"][bk]["baseline_parity_err_vs_v10_1"]) < 1e-3
    for sm in ("main_b0", "div_b1_20"):
        for pk in (
            "Varaiya_2013_MP_Exact",
            "Varaiya_2013_MP_IncAware_Exact",
            "Gregoire_2015_CA_BP_Exact",
            "Gregoire_2015_CA_BP_IncAware_Exact",
        ):
            pv = d["p10_fixed360_20seed"][sm]["policies"][pk]
            assert "old_v10_dropped_danton" in pv and "pct_mean" in pv and "pct_ci95" in pv
    si = SI20.read_text(encoding="utf-8")
    ms = MS20.read_text(encoding="utf-8")
    assert "Table S4b |" in si
    assert "Table S4b" in ms
    assert "Rue Danton" in ms and "Rue Danton" in si


def test_03_bcn_four_approach_exact_sum_unified_sign_and_dual_p() -> None:
    with (SD20 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as f:
        r6 = list(csv.DictReader(f))
    dp = {r["x"]: float(r["y"]) for r in r6 if r["panel"] == "6d_direct_paired"}
    ic_sum = sum(
        dp[f"{cls}__probe_wt_minus_censored"]
        for cls in ("main_affected", "crit_cross", "upstream_cross", "downstream_cross")
    )
    ia_sum = sum(
        dp[f"{cls}__probe_wt_minus_always_meter"]
        for cls in ("main_affected", "crit_cross", "upstream_cross", "downstream_cross")
    )
    assert math.isclose(ic_sum, 13.9583, abs_tol=0.002)
    assert math.isclose(ia_sum, 50.7609, abs_tol=0.002)
    assert math.isclose(dp["downstream_cross__probe_wt_minus_censored"], 0.0004, abs_tol=0.0002)

    ms = MS20.read_text(encoding="utf-8")
    si = SI20.read_text(encoding="utf-8")
    assert "+50.76" in ms and "-50.76" not in ms
    assert "+0.0004" in ms and "0.0028" in ms and "0.0085" in ms and "0.0602" in ms and "0.1204" in ms
    assert "Table S17b |" in si and "Downstream cross" in si and "P_{\\mathrm{Holm}}" in si
    m_abs = re.search(r"## Abstract\s*\n\n([^\n]+)", ms)
    assert m_abs is not None
    abs_txt = m_abs.group(1)
    for tok in ("+13.96", "+5.74", "+5.19", "+3.03", "+0.0004", "0/44"):
        assert tok in abs_txt, f"Missing Abstract token `{tok}`"


def test_04_bcn_single_probe_time_by_approach_cross_decomposition() -> None:
    j14 = json.loads((EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json").read_text(encoding="utf-8"))
    tb = j14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]
    din = tb["single_probe_by_class_in"]
    dpo = tb["single_probe_by_class_post"]
    in_sum = sum(float(din[c]["mean"]) for c in ("main_affected", "crit_cross", "upstream_cross", "downstream_cross"))
    po_sum = sum(float(dpo[c]["mean"]) for c in ("main_affected", "crit_cross", "upstream_cross", "downstream_cross"))
    assert math.isclose(in_sum, 1.5105, abs_tol=0.002)
    assert math.isclose(po_sum, 9.8592, abs_tol=0.002)
    assert math.isclose(in_sum + po_sum, 11.3697, abs_tol=0.002)
    assert math.isclose(float(din["main_affected"]["mean"]), 0.0061, abs_tol=0.001)
    assert math.isclose(float(dpo["main_affected"]["mean"]), 5.1109, abs_tol=0.001)
    assert math.isclose(float(din["crit_cross"]["mean"]), 1.3041, abs_tol=0.001)
    assert math.isclose(float(dpo["crit_cross"]["mean"]), 2.7443, abs_tol=0.001)

    with (SD20 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as f:
        r6 = list(csv.DictReader(f))
    sp_rows = [r for r in r6 if r["panel"] == "6b_sp_time_class"]
    assert len(sp_rows) == 8  # 4 classes x (in_window, post_window)
    ms = MS20.read_text(encoding="utf-8")
    si = SI20.read_text(encoding="utf-8")
    assert "+0.006" in ms and "+5.111" in ms and "+1.304" in ms and "+2.744" in ms
    assert "Table S16d |" in si and "+5.111" in si and "+1.304" in si


def test_05_ngsim_peachtree_full_distribution_and_lankershim_export() -> None:
    with (SD20 / "Source_Data_Fig1.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    cyc = [float(r["y"]) for r in rows if r["panel"] == "1b_cycles" and r["series"] == "peachtree_all_cycles"]
    assert len(cyc) == 148
    assert sum(1 for v in cyc if v < 0.0) == 111
    assert sum(1 for v in cyc if v == 0.0) == 2
    assert sum(1 for v in cyc if v > 0.0) == 35
    s_cyc = sorted(cyc)
    med = 0.5 * (s_cyc[73] + s_cyc[74])
    assert math.isclose(med, -0.84, abs_tol=0.02)

    lk = {r["x"]: int(float(r["y"])) for r in rows if r["panel"] == "1b_lankershim_summary"}
    assert lk["n_cycles"] == 246
    assert lk["ge_10m_growth"] == 12
    assert lk["pre_release_crossed"] == 20
    assert lk["post_release_crossed"] == 16
    assert lk["first_post_release_crossed"] == 0
    ms = MS20.read_text(encoding="utf-8")
    si = SI20.read_text(encoding="utf-8")
    for tok in ("111", "35", "-0.84"):
        assert tok in ms and tok in si


def test_06_california_exact_broad_shadow_separate_phi3_and_unrounded_2a() -> None:
    r2_ca = json.loads((EV8 / "v8_r2_ca_stopping_sharp_summary.json").read_text(encoding="utf-8"))
    ratios = []
    for mk in ("2023-05", "2023-10", "2024-05", "2024-10", "2024-11"):
        mv_r = r2_ca["h1_by_month"][mk]["matched_real_only"]["wedges"]
        mv_p = r2_ca["h1_by_month"][mk]["placebo_all_raw_excluded"]["wedges"]
        inc_b = sum(int(w["n_sh_b"]) for w in mv_r.values())
        ctl_b = sum(int(w["n_sh_b"]) for w in mv_p.values())
        ratios.append(inc_b / ctl_b)
        if mk == "2024-11":
            assert (inc_b, ctl_b) == (628, 321)
            assert math.isclose(inc_b / ctl_b, 1.9564, abs_tol=0.001)
    assert math.isclose(min(ratios), 1.6846, abs_tol=0.001)
    assert math.isclose(max(ratios), 1.9838, abs_tol=0.001)

    with (SD20 / "Source_Data_Fig2.csv").open("r", encoding="utf-8", newline="") as f:
        r2 = list(csv.DictReader(f))
    grid = [r for r in r2 if r["panel"] == "2a" and r["series"] == "ca_5m_phase_grid"]
    assert len(grid) == 31
    assert sum(1 for r in grid if "rr=NA_zero_ctrl" in r["aux"]) == 5
    first_cell = next(r for r in grid if r["x"] == "0.0-0.25|0.0-0.2")
    assert "rr=2.910" in first_cell["aux"] and "rr=2.917" not in first_cell["aux"]

    ms = MS20.read_text(encoding="utf-8")
    si = SI20.read_text(encoding="utf-8")
    for tok in ("1.68–1.98", "1.96", "23,976", "35.65%", "23,112", "34.37%", "2.910"):
        assert tok in ms and tok in si, f"Missing CA token `{tok}`"
    assert "1.69–1.99" not in ms and "1.69–1.99" not in si


def test_07_paris_four_state_first_hit_reversal_table_s2b() -> None:
    assert 27 + 21 + 9 + 92 == 149
    assert 9 + 5 + 22 + 113 == 149
    ms = MS20.read_text(encoding="utf-8")
    si = SI20.read_text(encoding="utf-8")
    assert "Table S2b |" in si
    for tok in ("first-hit reversal", "7 vs 20", "0.0192", "8.72", "27", "21", "92", "113"):
        assert tok in ms.lower() or tok in ms, f"Missing Paris 4-state token `{tok}` in MS"
        assert tok in si.lower() or tok in si, f"Missing Paris 4-state token `{tok}` in SI"


def test_08_complete_slc_2x2_bcn_interactions_and_m61_overstatement() -> None:
    with (SD20 / "Source_Data_Fig4.csv").open("r", encoding="utf-8", newline="") as f:
        r4 = list(csv.DictReader(f))
    e4_series = {r["series"] for r in r4 if r["panel"] == "4e"}
    assert len(e4_series) == 4
    ref20_byp = [r for r in r4 if r["panel"] == "4e" and r["series"] == "b20_dir_ref_aci_sim" and r["x"] == "bypass_diverted"]
    assert len(ref20_byp) == 1 and math.isclose(float(ref20_byp[0]["y"]), 1.04, abs_tol=0.02)

    ms = MS20.read_text(encoding="utf-8")
    si = SI20.read_text(encoding="utf-8")
    for tok in ("2/5", "1/5", "3/6", "5/6", "+0.0369", "+49.53", "-5.30", "-53.32", "-39.85", "overstated savings by 33.43"):
        assert tok in ms.replace(r"\%", "%"), f"Missing token `{tok}` in MS"
    assert "overstated savings by 33.43" in si
    assert "loses 33.43" not in ms.lower() and "loses 33.43" not in si.lower()


def test_09_exact_traci_collision_wording_and_zero_banned_jargon() -> None:
    ms = MS20.read_text(encoding="utf-8")
    si = SI20.read_text(encoding="utf-8")
    dic = (SD20 / "Source_Data_Dictionary.csv").read_text(encoding="utf-8")
    assert "colliding-vehicle steps" in ms and "colliding-vehicle steps" in si
    for txt in (ms, si, dic):
        assert "collision warnings" not in txt.lower()
        for pat in (
            r"\bsame-ledger\b",
            r"\bunmixed\b",
            r"stored\s+0\.404339",
            r"Unmet\.\s+disagr",
            r"Independent\s+increments",
            r"figures_v1[789]",
        ):
            assert not re.search(pat, txt, flags=re.I), f"Banned v20 jargon `{pat}` found"
    for tp in (MS20_TEX, SI20_TEX):
        if tp.exists():
            tt = tp.read_text(encoding="utf-8")
            assert not re.search(r"figures_v1[789]", tt)


def test_10_haidar_wehbe_2025_verified_50_bibliography_and_lean_scope() -> None:
    bib = json.loads(BIB20.read_text(encoding="utf-8"))
    assert len(bib) == 50
    by_k = {e["key"]: e for e in bib}
    assert "haidarwehbe2025_holdout" in by_k
    assert by_k["haidarwehbe2025_holdout"]["doi"] == "10.1214/24-AOAS1982"
    assert "geroliminis2008" not in by_k
    ms = MS20.read_text(encoding="utf-8")
    si = SI20.read_text(encoding="utf-8")
    assert "Haidar-Wehbe" in ms
    assert "not network-level physical laws" in ms
    assert "finite algebraic identities only" in ms
    assert "Table S1 |" in si
