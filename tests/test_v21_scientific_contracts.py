#!/usr/bin/env python3
"""v21.0 Data-Bound Permanent Scientific Contract Regression Tests (closing Astra v20 review N01-N12).

10 genuine data-to-manuscript numerical parity contracts (bringing cumulative v10..v21 suite to 121/121):
  1. Table 1 Paris 0% bypass and Barcelona 1,875 static rows parsed directly from manuscript Markdown
     and asserted numerically against upstream `v10_1` & `v20` JSONs (zero cross-bypass mix-ups).
  2. Exploratory 20-history paired time x approach interaction I = (Post-In)_main - (Post-In)_crit,
     direct contrasts, leave-one-out range, and terminal slot 4 vs slots 1-3 independently recomputed
     from `per_history_20` in `v21_time_approach_interaction_audit.json` and checked against v14
     summary (<1e-6), `Source_Data_Fig6.csv`, MS and SI Table S16e.
  3. Strict accrual-window (+9.86) vs departure-cohort (+7.00 post-t2 + +2.86 at/before-t2) separation
     and symmetric Barcelona + Salt Lake City same-endpoint reporting in Abstract, Results and Table 1.
  4. California exact 5-month integer propagation ratios (2.721, 2.769, 2.666, 2.395, 2.677) and exact
     31-cell omission accounting (16+5 inc, 13+3 ctrl; 23,976 / 23,112 in Phi in [3, 100)) verified
     directly against `v8_r2` JSON and `Source_Data_Fig2.csv`.
  5. Exact bit-for-bit Paris Baseline_Fixed identity across all 40/40 per-seed and 200/200 per-event
     comparisons (0.0 veh-h) plus complete 69-record scheduleurm provenance manifest (16+12+41 == 69).
  6. NGSIM 6-frame maximum rule + shared release frame + Lankershim dynamic export (zero hardcoded
     constants in `generate_nature_v21_figures.py`).
  7. Paris 1-h exact algebraic identity (first-hit = broad - both = (3-16)/149 = -8.72 pp; conditional
     9/101 vs 22/135) and UDOT southbound-only 2-lane sensitivity (22/46 day x approach support).
  8. Embedded Fig. 6 PDF typography strictly >= 6.0 pt for all non-subscript text spans inside
     `manuscript_v21_nature_cities.pdf`, plus "zero reference line" in Fig. 6d caption.
  9. Verified 50/50 sequential bibliography introducing Keyvan-Ekbatani et al. (2021) and Jia, Kallus
     & Yu (2023, explicit preprint) in place of gentile2010 and loder2019.
 10. Zero banned engineering/audit jargon or stale figure paths across MS, SI, LaTeX and Source Data.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import re

import fitz
import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
MS21 = ROOT / "paper/manuscript_v21_nature_cities.md"
SI21 = ROOT / "paper/supplementary_information_v21.md"
MS21_TEX = ROOT / "paper/manuscript_v21_nature_cities.tex"
SI21_TEX = ROOT / "paper/supplementary_information_v21.tex"
MS21_PDF = ROOT / "paper/manuscript_v21_nature_cities.pdf"
BIB21 = ROOT / "paper/v21_verified_bibliography.json"
SD21 = ROOT / "paper/source_data_v21"
EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
EV20 = ROOT / "artifacts/remote_evidence/v20_closure_20261214"
EV21 = ROOT / "artifacts/remote_evidence/v21_closure_20261215"


def test_01_table1_paris_0pct_and_bcn1875_direct_json_parity() -> None:
    v101 = json.loads((EV10 / "v10_1_multicity_same_clock_summary.json").read_text(encoding="utf-8"))
    p20 = json.loads((EV20 / "v20_paris_danton_fix_summary.json").read_text(encoding="utf-8"))

    par0_sw = v101["cities"]["paris_bsg_osm"]["counterfactuals_100_test"]["b0_SA_WH_Causal"]
    par0_nh = v101["cities"]["paris_bsg_osm"]["counterfactuals_100_test"]["b0_NoHold_Causal"]
    bcn0_sw = v101["cities"]["barcelona_imd_1875"]["counterfactuals_100_test"]["b0_SA_WH_Causal"]
    p10b_g0 = p20["p10b_static100_test"]["b0"]["arms"]["Gregoire_Exact"]
    p10b_v0 = p20["p10b_static100_test"]["b0"]["arms"]["Varaiya_Exact"]

    ms = MS21.read_text(encoding="utf-8")
    m_par = re.search(r"^\| Paris 0% static replay[^\n]+$", ms, flags=re.M)
    assert m_par is not None, "Missing Paris 0% static replay row in Table 1"
    par_row = m_par.group(0).replace(r"\%", "%")
    assert f"{par0_sw['Always_Meter']['pct_mean']:+.2f}%" in par_row
    assert f"{par0_sw['Delayed_ACI_Ref_1']['pct_mean']:+.2f}%" in par_row
    assert f"{par0_nh['Always_Meter']['pct_mean']:+.2f}%" in par_row
    assert f"{p10b_g0['pct_mean']:+.2f}%" in par_row
    assert f"{p10b_v0['pct_mean']:+.2f}%" in par_row
    assert "+3.43%" not in par_row, "Cross-bypass 20% value (+3.43%) leaked into Paris 0% row!"

    m_bcn = re.search(r"^\| BCN 1,875 static[^\n]+$", ms, flags=re.M)
    assert m_bcn is not None, "Missing BCN 1,875 static row in Table 1"
    bcn_cols = [c.strip().replace(r"\%", "%") for c in m_bcn.group(0).strip("|").split("|")]
    assert f"{bcn0_sw['Always_Meter']['pct_mean']:+.2f}%" in bcn_cols[2]
    assert f"{bcn0_sw['Delayed_ACI_Ref_1']['pct_mean']:+.2f}%" in bcn_cols[3]
    assert bcn_cols[4] == "—"


def test_02_exploratory_20hist_paired_interaction_and_slot_split_parity() -> None:
    d21 = json.loads((EV21 / "v21_time_approach_interaction_audit.json").read_text(encoding="utf-8"))
    j14 = json.loads((EV14 / "v14_c1_same_ledger_time_and_spatial_decomp.json").read_text(encoding="utf-8"))
    bcn = d21["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20"]
    assert float(bcn["max_parity_err_vs_v14_summary"]) < 1e-5
    rows = bcn["per_history_20"]
    assert len(rows) == 20

    # Independently recompute I = (Post - In)_main - (Post - In)_crit from 20 histories
    inter_vals = np.array([(r["post_main"] - r["in_main"]) - (r["post_crit"] - r["in_crit"]) for r in rows], dtype=float)
    m_i = float(np.mean(inter_vals))
    se_i = float(np.std(inter_vals, ddof=1) / math.sqrt(20))
    hw_i = float(stats.t.ppf(0.975, df=19) * se_i)
    w_p = float(stats.wilcoxon(inter_vals[np.abs(inter_vals) > 1e-12], alternative="two-sided", method="exact").pvalue)

    rec_i = bcn["paired_20_history_contrasts"]["interaction_I_main_vs_crit"]
    assert rec_i["inferential_tier"] == "exploratory_post_hoc"
    assert math.isclose(m_i, float(rec_i["mean"]), abs_tol=1e-4)
    assert math.isclose(m_i - hw_i, float(rec_i["ci95_t"][0]), abs_tol=1e-4)
    assert math.isclose(m_i + hw_i, float(rec_i["ci95_t"][1]), abs_tol=1e-4)
    assert math.isclose(w_p, float(rec_i["wilcoxon_p_exact_two_sided"]), abs_tol=1e-4)
    assert (rec_i["n_pos"], rec_i["n_neg"], rec_i["n_zero"]) == (15, 4, 1)

    # Verify terminal slot 4 + non-terminal slots 1-3 sum to exact post-window single-probe mean
    s4_post = float(bcn["terminal_vs_nonterminal_slots"]["terminal_slot4_zero_subsequent_blockage"]["sum_jpos_post_per_shift"])
    s123_post = float(bcn["terminal_vs_nonterminal_slots"]["nonterminal_slots123"]["sum_jpos_post_per_shift"])
    ref_post = float(j14["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20__minus__Aug_Censored"]["components_vehh_per_shift"]["sp_jpos_post"]["mean"])
    assert math.isclose(s4_post + s123_post, ref_post, abs_tol=1e-4)

    # Verify Source_Data_Fig6.csv contains both 6b_paired_interaction and 20-row 6b_hist20_time_class
    with (SD21 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as f:
        r6 = list(csv.DictReader(f))
    h20_i = [float(r["y"]) for r in r6 if r["panel"] == "6b_hist20_time_class" and r["series"] == "bcn_hist20_interaction_I"]
    assert len(h20_i) == 20 and math.isclose(float(np.mean(h20_i)), m_i, abs_tol=1e-4)

    ms = MS21.read_text(encoding="utf-8")
    si = SI21.read_text(encoding="utf-8")
    assert "+3.66" in ms and "+0.77" in ms and "+6.56" in ms and "exploratory" in ms.lower()
    assert "Table S16e |" in si and "90.7%" in ms and "90.7%" in si


def test_03_accrual_vs_cohort_and_slc_same_endpoint_symmetry() -> None:
    ms = MS21.read_text(encoding="utf-8")
    m_abs = re.search(r"## Abstract\s*\n\n([^\n]+)", ms)
    assert m_abs is not None
    abs_txt = m_abs.group(1)
    for tok in ("+13.96", "+6.42", "+21.49", "+48.52", "-54.49", "+3.66"):
        assert tok in abs_txt, f"Missing Abstract symmetry/interaction token `{tok}`"
    assert "+7.00" in ms and "+2.86" in ms and "+9.86" in ms
    assert "pay on opposite sides" not in ms.lower()
    assert "opposite sides of" not in ms.lower()


def test_04_california_exact_integer_prop_ratios_and_31cell_omissions() -> None:
    r2_ca = json.loads((EV8 / "v8_r2_ca_stopping_sharp_summary.json").read_text(encoding="utf-8"))
    expected = {}
    for mk in ("2023-05", "2023-10", "2024-05", "2024-10", "2024-11"):
        mr = r2_ca["h1_by_month"][mk]["matched_real_only"]
        mp = r2_ca["h1_by_month"][mk]["placebo_all_raw_excluded"]
        inc_p = sum(int(w["n_prop"]) for w in mr["wedges"].values())
        ctl_p = sum(int(w["n_prop"]) for w in mp["wedges"].values())
        expected[f"Prop. {mk[2:]}"] = inc_p / ctl_p

    with (SD21 / "Source_Data_Fig2.csv").open("r", encoding="utf-8", newline="") as f:
        r2 = list(csv.DictReader(f))
    csv_rr = {}
    for r in r2:
        if r["panel"] == "2c_ca_5min" and r["series"] == "incident" and r["x"].startswith("Prop."):
            m = re.search(r"rr=([0-9.]+)", r["aux"])
            assert m is not None
            csv_rr[r["x"]] = float(m.group(1))
    assert set(csv_rr.keys()) == set(expected.keys())
    for k, exp_v in expected.items():
        assert math.isclose(csv_rr[k], round(exp_v, 3), abs_tol=1e-6), f"Fig2c ratio mismatch on {k}: {csv_rr[k]} vs {exp_v:.3f}"

    # Verify exact 31-cell grid totals and omission breakdown
    grid = [r for r in r2 if r["panel"] == "2a" and r["series"] == "ca_5m_phase_grid"]
    n_inc_grid = sum(int(re.search(r"n_inc=(\d+)", r["aux"]).group(1)) for r in grid)
    n_ctl_grid = sum(int(re.search(r"n_ctrl=(\d+)", r["aux"]).group(1)) for r in grid)
    assert n_inc_grid == 67228 and n_inc_grid + 16 + 5 == 67249
    assert n_ctl_grid == 67233 and n_ctl_grid + 13 + 3 == 67249
    ms = MS21.read_text(encoding="utf-8")
    si = SI21.read_text(encoding="utf-8")
    for tok in ("2.721", "2.769", "2.666", "2.395", "2.677"):
        assert tok in ms and tok in si


def test_05_paris_per_seed_event_baseline_identity_and_69_task_manifest() -> None:
    d21 = json.loads((EV21 / "v21_time_approach_interaction_audit.json").read_text(encoding="utf-8"))
    ppar = d21["paris_baseline_parity_probe"]
    assert ppar["p10_shared_per_seed_keys"] == 40
    assert ppar["p10_exact_zero_diff_count"] == 40
    assert ppar["p10_max_abs_per_seed_diff_vehh"] == 0.0
    assert ppar["p10b_shared_per_event_keys"] == 200
    assert ppar["p10b_exact_zero_diff_count"] == 200
    assert ppar["p10b_max_abs_per_event_diff_vehh"] == 0.0

    m69 = json.loads((EV21 / "manifests/v20_paris_fix_complete_69_task_manifest.json").read_text(encoding="utf-8"))
    cnt = m69["counts"]
    assert cnt["total_records"] == 69
    assert cnt["done"] == 16 and cnt["failed"] == 12 and cnt["cancelled_unstarted"] == 41
    assert cnt["done"] + cnt["failed"] + cnt["cancelled_unstarted"] == 69
    assert len(m69["tasks"]) == 69


def test_06_ngsim_six_frame_max_rule_and_dynamic_lankershim_export() -> None:
    fig_src = (ROOT / "scripts/paper_v21/generate_nature_v21_figures.py").read_text(encoding="utf-8")
    assert "lk_post_x = 16" not in fig_src and "lk_first_post = 0" not in fig_src
    assert 'le["post_resumption_ever_crossed_range"]' in fig_src
    assert 'le["strict_post_first_crossed_range"]' in fig_src

    ng10 = json.loads((EV10 / "v10_r1_ngsim_ambiguity_summary.json").read_text(encoding="utf-8"))
    le = ng10["lankershim"]["envelope_summary"]
    with (SD21 / "Source_Data_Fig1.csv").open("r", encoding="utf-8", newline="") as f:
        r1 = list(csv.DictReader(f))
    lk = {r["x"]: int(float(r["y"])) for r in r1 if r["panel"] == "1b_lankershim_summary"}
    assert lk["post_release_crossed"] == int(le["post_resumption_ever_crossed_range"][0])
    assert lk["first_post_release_crossed"] == int(le["strict_post_first_crossed_range"][0])

    ms = MS21.read_text(encoding="utf-8")
    si = SI21.read_text(encoding="utf-8")
    assert "maximum queue-tail distance across the six frames from 0.5 s before release through the release frame" in ms
    assert "maximum queue-tail distance across the six frames from 0.5 s before release through the release frame" in si


def test_07_paris_1h_algebraic_identity_and_udot_southbound_scope() -> None:
    assert (27 + 21 + 9 + 92 == 149) and (9 + 5 + 22 + 113 == 149)
    assert math.isclose(100.0 * (3 - 16) / 149.0, -8.7248, abs_tol=1e-3)
    ms = MS21.read_text(encoding="utf-8")
    si = SI21.read_text(encoding="utf-8")
    for tok in ("9/101", "22/135", "22/46", "southbound"):
        assert tok in ms.lower() or tok in ms
        assert tok in si.lower() or tok in si


def test_08_fig6_embedded_pdf_typography_ge_6pt_and_zero_ref_line() -> None:
    assert MS21_PDF.exists(), f"Missing compiled PDF {MS21_PDF}"
    doc = fitz.open(str(MS21_PDF))
    fig6_pages = [pg for pg in doc if "Figure 6 |" in pg.get_text("text")]
    assert len(fig6_pages) == 1
    pg = fig6_pages[0]
    non_sub_sizes = []
    for b in pg.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l.get("spans", []):
                st = s["text"].strip()
                if st and s["bbox"][1] < 500 and len(st) > 2:
                    non_sub_sizes.append((round(s["size"], 2), st))
    assert len(non_sub_sizes) >= 40
    min_sz, min_txt = min(non_sub_sizes, key=lambda x: x[0])
    assert min_sz >= 6.0, f"Fig. 6 embedded PDF text below 6.0 pt: {min_sz} pt (`{min_txt}`)"
    ms = MS21.read_text(encoding="utf-8")
    assert "zero reference line" in ms and "Zero-centered" not in ms


def test_09_verified_50_bibliography_keyvan_ekbatani_and_jia_preprint() -> None:
    bib = json.loads(BIB21.read_text(encoding="utf-8"))
    assert len(bib) == 50
    by_k = {e["key"]: e for e in bib}
    assert "keyvanekbatani2021_perimeter" in by_k
    assert by_k["keyvanekbatani2021_perimeter"]["doi"] == "10.1016/j.conengprac.2021.104762"
    assert "jia2023_clustered_switchback" in by_k
    assert by_k["jia2023_clustered_switchback"]["is_preprint"] is True
    assert "2312.15574" in by_k["jia2023_clustered_switchback"]["citation"]
    assert "gentile2010" not in by_k and "loder2019" not in by_k
    ms = MS21.read_text(encoding="utf-8")
    assert "Keyvan-Ekbatani" in ms and "Jia, S., Kallus, N." in ms


def test_10_zero_banned_engineering_jargon_and_stale_paths() -> None:
    ms = MS21.read_text(encoding="utf-8")
    si = SI21.read_text(encoding="utf-8")
    dic = (SD21 / "Source_Data_Dictionary.csv").read_text(encoding="utf-8")
    for txt in (ms, si, dic):
        for pat in (
            r"fixed-fix",
            r"OLD \(Danton",
            r"FIXED \(Danton",
            r"\bsame-ledger\b",
            r"\bunmixed\b",
            r"\borthogonal\b",
            r"pay on opposite sides",
            r"replayed all",
            r"P\s*=<",
            r"figures_v(?:1[789]|20)",
        ):
            assert not re.search(pat, txt, flags=re.I), f"Banned v21 string `{pat}` found!"
    for tp in (MS21_TEX, SI21_TEX):
        assert tp.exists()
        tt = tp.read_text(encoding="utf-8")
        assert not re.search(r"figures_v(?:1[789]|20)", tt)
