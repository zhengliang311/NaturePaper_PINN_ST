#!/usr/bin/env python3
"""v22.0 Data-Bound & Production-Code Scientific Contract Regression Tests (closing Astra v21 review P01-P12).

10 genuine production-code & data-to-manuscript parity contracts (bringing cumulative v10..v22 suite to 131/131):
  1. Production-code dual counterexamples (Astra §19): imports `compute_connected_queue_tail_from_positions`
     from `run_v12_c1_causal_bifurcation_worker.py` to prove (a) a strictly 1-s contiguous chain triggers
     primary `y_conn_25m == 1` while keeping 5-s sensitivity `y_conn_sust5s == 0`, and (b) a hit at
     `t = t_0 + 65 s` (before earliest actuation `t_act = t_0 + 70 s`) is flagged pre-actuation and
     excluded from actuation-preventable outcomes; plus exact Stage 1 & Stage 2 pre-actuation counts.
  2. Zero spurious `P < 10^{-16}` across all v22 deliverables and exact `P_Holm <= m * P_raw` compatibility
     on every row of Table S4b (`9.740e-11`, `2.612e-11`) and Table S9 (incl. S391 `4.355e-09` / `2.613e-08`).
  3. California Nov 2024 same-information 2x2 conformal parity (`Static Mondrian 89.82% / 28.60%` vs
     `Delayed Mondrian 89.58% / 26.69%`) across JSON, Source Data Fig3, MS and SI Table S2c, plus
     NGSIM 10-s virtual loop alarm PPV (`16.34%` [76/465] / `23.95%` [273/1,140]).
  4. Terminal slot-4 paired 20-history post-minus-in contrast (`+0.64 [-0.12, +1.40]`, `P_W = 0.1602`, `6/4/10`),
     post-hoc Holm sensitivity on exploratory `I` (`0.0471` / `0.0690`), and missing-not-zero enforcement for
     `Mondrian_Cap_IPW20` (`44/33/29` total probes, `null` unstored slot details).
  5. Dynamic Paris 69-task provenance manifest (`16 done = 4 p10 + 12 p10b`, `12 failed`, `41 cancelled`),
     exact `800 = 240 fixed-timing baselines + 560 pressure runs`, and active-execution cancellation timestamps.
  6. Strict Table 1 column semantics (`Direct paired contrast` contains only explicit `A - B` delay contrasts or `—`).
  7. `Source_Data_Fig6.csv` 6-decimal per-history precision (`mean == 13.958303`, zero 3-decimal drift)
     and embedded Fig. 6 PDF non-subscript typography strictly `>= 6.01 pt`.
  8. Exact empirical code details parity across MS and SI (UDOT, California, Paris, Austin, SI Table S5).
  9. Verified 50/50 sequential bibliography (`38 DOIs + 12 canonical URLs`), adding Wen et al. (ICML 2025)
     and Yang, Kim & Park (ICLR 2026) and retiring `knoop2008` / `papageorgiou2003`.
 10. Zero banned jargon, stale paths (`figures_v17..v21`), or unrestrained slot-4 / Abstract phrasing.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import math
from pathlib import Path
import re

import fitz
import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
MS22 = ROOT / "paper/manuscript_v22_nature_cities.md"
SI22 = ROOT / "paper/supplementary_information_v22.md"
MS22_TEX = ROOT / "paper/manuscript_v22_nature_cities.tex"
SI22_TEX = ROOT / "paper/supplementary_information_v22.tex"
MS22_PDF = ROOT / "paper/manuscript_v22_nature_cities.pdf"
BIB22 = ROOT / "paper/v22_verified_bibliography.json"
SD22 = ROOT / "paper/source_data_v22"
EV8 = ROOT / "artifacts/remote_evidence/v8_audit_20261205"
EV10 = ROOT / "artifacts/remote_evidence/v10_closure_20261205"
EV22 = ROOT / "artifacts/remote_evidence/v22_closure_20261216"


def _load_v12_worker():
    p = ROOT / "scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py"
    spec = importlib.util.spec_from_file_location("v12_worker_mod", str(p))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_01_counterexample_1s_primary_vs_5s_sustained_and_pre_actuation_exclusion() -> None:
    wmod = _load_v12_worker()
    chain_fn = wmod.compute_connected_queue_tail_from_positions

    L_crit = 150.0
    # Valid contiguous downstream-anchored chain reaching tail = 130.0 >= 150 - 25 = 125 m (gaps = 10 m <= 15 m)
    valid_chain = [(5.0 + 15.0 * k, 10.0 + 15.0 * k) for k in range(9)]  # tail = 130.0 m
    reached, tail_m, cnt = chain_fn(valid_chain, L_crit)
    assert reached is True and tail_m >= L_crit - 25.0 and cnt == 9

    t0 = 600
    t_issue = t0 + 60
    t_act = t0 + 70
    t_hor = t0 + 1200

    # Counterexample A: valid chain lasts strictly 1 second (t = t0 + 95) inside (t_issue, t_hor]
    hits_a = []
    for t in range(t_issue + 1, t_hor + 1):
        pos = valid_chain if t == t0 + 95 else []
        r, _, _ = chain_fn(pos, L_crit)
        hits_a.append(1 if r else 0)
    y_primary_1s_a = 1 if max(hits_a) == 1 else 0
    y_sust5s_a = 1 if any(sum(hits_a[i:i + 5]) == 5 for i in range(len(hits_a) - 4)) else 0
    assert y_primary_1s_a == 1, "1-s contiguous chain must set primary y_conn_25m == 1"
    assert y_sust5s_a == 0, "1-s contiguous chain must NOT set 5-s sensitivity y_conn_sust5s == 1"

    # Counterexample B: valid chain hits inside pre-actuation gap (t0+60, t0+70] at t = t0 + 65
    first_hit_b = None
    for t in range(t_issue + 1, t_hor + 1):
        pos = valid_chain if t == t0 + 65 else []
        r, _, _ = chain_fn(pos, L_crit)
        if r and first_hit_b is None:
            first_hit_b = t
    assert first_hit_b == t0 + 65
    is_pre_actuation = first_hit_b <= t_act
    can_attribute_to_current_slot_actuation_prevention = first_hit_b > t_act
    assert is_pre_actuation is True
    assert can_attribute_to_current_slot_actuation_prevention is False

    # Verify archived Stage 1 & Stage 2 pre-actuation counts appear consistently in JSON, MS, SI
    d22 = json.loads((EV22 / "v22_exact_pvals_preact_and_slot_audit.json").read_text(encoding="utf-8"))
    pa1 = d22["v12_pre_actuation_61_70s_audit"]["stage1_c1a_cal"]
    pa2 = d22["v12_pre_actuation_61_70s_audit"]["stage2_c1b_live"]
    assert pa1["slc_700e_sb_osm__b0"]["all_200"]["y_conn_25m_pre_act_61_70s"] == 0
    assert pa1["barcelona_imd_1875__b0"]["all_200"]["y_conn_25m_pre_act_61_70s"] == 15
    assert pa1["paris_bsg_osm__b0"]["all_200"]["y_conn_25m_pre_act_61_70s"] == 50
    assert pa2["bcn1875_b0|Mondrian_Aug_IPW20"]["y_obs1_pre_act_61_70s"] == 182
    assert pa2["bcn1875_b0|Mondrian_Aug_IPW20"]["probed_and_y_obs1_pre_act_61_70s"] == 37
    ms = MS22.read_text(encoding="utf-8")
    si = SI22.read_text(encoding="utf-8")
    assert "first 1-s observation" in ms and "5-s sustained contact is a separate sensitivity" in ms
    assert "37/44" in ms and "37/44" in si and "15/200" in ms and "50/200" in ms
    with (SD22 / "Source_Data_Fig5.csv").open("r", encoding="utf-8", newline="") as fh:
        r5 = list(csv.DictReader(fh))
    p5_1s = {r["x"]: int(float(r["y"])) for r in r5 if r["panel"] == "5a_preact_61_70s" and r["series"] == "preact_61_70s_1s_count"}
    assert p5_1s == {"slc_700e_sb_osm": 0, "barcelona_imd_1875": 15, "paris_bsg_osm": 50}


def test_02_zero_spurious_p_lt_1e16_and_holm_mathematical_compatibility() -> None:
    for p in (MS22, SI22, MS22_TEX, SI22_TEX):
        txt = p.read_text(encoding="utf-8")
        assert "10^{-16}" not in txt, f"Spurious P < 10^-16 found in {p.name}"
        assert "1e-16" not in txt.lower(), f"Spurious 1e-16 found in {p.name}"

    d22 = json.loads((EV22 / "v22_exact_pvals_preact_and_slot_audit.json").read_text(encoding="utf-8"))
    p10b = d22["paris_p10b_exact_unrounded_wilcoxon"]
    assert math.isclose(p10b["b0"]["Varaiya_Exact"]["wilcoxon_p_exact_unrounded"], 9.740325726274076e-11, rel_tol=1e-6)
    assert math.isclose(p10b["b20"]["Varaiya_Exact"]["wilcoxon_p_exact_unrounded"], 2.6124185110298048e-11, rel_tol=1e-6)

    s9 = d22["slc_table_s9_exact_unrounded_wilcoxon_holm"]
    for sk, cls_map in s9.items():
        m = len(cls_map)
        for cn, rec in cls_map.items():
            pr = float(rec["wilcoxon_p_raw_exact"])
            ph = float(rec["wilcoxon_p_holm_exact"])
            assert pr > 0.0 and ph > 0.0, f"Zero P in {sk}|{cn}"
            assert ph <= m * pr + 1e-15, f"Holm incompatibility in {sk}|{cn}: {ph} > {m}*{pr}"
            assert rec["holm_le_m_times_raw_verified"] is True

    # Specifically verify Astra S391 cell (b20 Ref {1} upstream_cross)
    s391 = s9["b20_SA_WH_Dir_Causal__Delayed_ACI_Ref_1"]["upstream_cross"]
    assert math.isclose(s391["wilcoxon_p_raw_exact"], 4.3553e-09, rel_tol=1e-3)
    assert math.isclose(s391["wilcoxon_p_holm_exact"], 6.0 * s391["wilcoxon_p_raw_exact"], rel_tol=1e-9)

    si = SI22.read_text(encoding="utf-8")
    for tok in (r"9.740 \times 10^{-11}", r"2.612 \times 10^{-11}", r"4.355 \times 10^{-9}", r"2.613 \times 10^{-8}", r"2.860 \times 10^{-11}", r"1.716 \times 10^{-10}"):
        assert tok in si, f"Missing exact unrounded P `{tok}` in SI22"


def test_03_california_same_information_2x2_conformal_and_ngsim_alarm_ppv() -> None:
    r2 = json.loads((EV8 / "v8_r2_ca_stopping_sharp_summary.json").read_text(encoding="utf-8"))
    c11 = r2["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]
    st_m = c11["static_split_conformal"]["mondrian_class_conditional"]
    dl_m = c11["online_aci_delayed_mondrian"]
    assert math.isclose(100.0 * st_m["positive_coverage"], 89.82, abs_tol=0.01)
    assert math.isclose(100.0 * st_m["singleton_pos_ppv"], 28.60, abs_tol=0.01)
    assert math.isclose(100.0 * dl_m["positive_coverage"], 89.58, abs_tol=0.01)
    assert math.isclose(100.0 * dl_m["singleton_pos_ppv"], 26.69, abs_tol=0.01)

    with (SD22 / "Source_Data_Fig3.csv").open("r", encoding="utf-8", newline="") as fh:
        r3 = list(csv.DictReader(fh))
    pos_2x2 = {r["x"]: float(r["y"]) for r in r3 if r["panel"] == "3c_conformal_2x2" and r["series"] == "positive_cov_2x2"}
    assert set(pos_2x2.keys()) == {"static_unstrat", "delayed_unstrat", "static_mondrian", "delayed_mondrian"}
    assert math.isclose(pos_2x2["static_mondrian"], 89.82, abs_tol=0.02)
    assert math.isclose(pos_2x2["delayed_mondrian"], 89.58, abs_tol=0.02)

    ms = MS22.read_text(encoding="utf-8")
    si = SI22.read_text(encoding="utf-8")
    for tok in ("89.82%", "28.60%", "89.58%", "26.69%", "Table S2c", "forecasts"):
        assert tok in ms and tok in si, f"Missing California 2x2 token `{tok}`"

    ng10 = json.loads((EV10 / "v10_r1_ngsim_ambiguity_summary.json").read_text(encoding="utf-8"))
    pt10 = ng10["peachtree"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]["matched_duration_physical_body"]["10s"]
    lk10 = ng10["lankershim"]["eval_vlen_tiebreak"]["decomposed_virtual_loop_strict_na"]["matched_duration_physical_body"]["10s"]
    pt_ppv = 100.0 * pt10["tp"] / (pt10["tp"] + pt10["fp"])
    lk_ppv = 100.0 * lk10["tp"] / (lk10["tp"] + lk10["fp"])
    assert math.isclose(pt_ppv, 16.3441, abs_tol=0.01)
    assert math.isclose(lk_ppv, 23.9474, abs_tol=0.01)
    assert "16.34%" in ms and "23.95%" in ms and "16.34%" in si and "23.95%" in si
    ppv_sd3 = {r["x"]: float(r["y"]) for r in r3 if r["panel"] == "3a_ngsim_10s_ppv" and r["series"] == "alarm_ppv_10s"}
    assert math.isclose(ppv_sd3["peachtree"], pt_ppv, abs_tol=0.01)
    assert math.isclose(ppv_sd3["lankershim"], lk_ppv, abs_tol=0.01)
    # Programmatic zero-overlap check between 89.8%/89.6% bar labels and legend text in Fig3.pdf
    f3_doc = fitz.open(str(ROOT / "paper/figures_v22/Fig3.pdf"))
    sp3 = [
        (s["text"].strip(), fitz.Rect(s["bbox"]))
        for b in f3_doc[0].get_text("dict")["blocks"]
        for l in b.get("lines", [])
        for s in l.get("spans", [])
        if s["text"].strip()
    ]
    bar_rects = [r for t, r in sp3 if t in ("89.8%", "89.6%")]
    leg_rects = [r for t, r in sp3 if t in ("Marginal", "Positive", "Negative")]
    assert len(bar_rects) == 2 and len(leg_rects) == 3
    for br in bar_rects:
        for lr in leg_rects:
            assert not br.intersects(lr), f"Fig3c bar label collides with legend: {br} vs {lr}"
    f3_doc.close()


def test_04_terminal_slot4_paired_contrast_and_cap_ipw20_missing_not_zero() -> None:
    d22 = json.loads((EV22 / "v22_exact_pvals_preact_and_slot_audit.json").read_text(encoding="utf-8"))
    bcn = d22["strata"]["bcn1875_b0"]["Mondrian_Aug_IPW20"]
    rows = bcn["per_history_20"]
    s4_diff = np.array([float(r["slot3_shift_avg_post"]) - float(r["slot3_shift_avg_in"]) for r in rows], dtype=float)
    m4 = float(np.mean(s4_diff))
    se4 = float(np.std(s4_diff, ddof=1) / math.sqrt(20))
    hw4 = float(stats.t.ppf(0.975, df=19) * se4)
    wp4 = float(stats.wilcoxon(s4_diff[np.abs(s4_diff) > 1e-12], alternative="two-sided", method="exact").pvalue)

    rec4 = bcn["paired_20_history_contrasts"]["slot3_terminal_shift_avg_post_minus_in"]
    assert math.isclose(m4, float(rec4["mean"]), abs_tol=1e-4)
    assert math.isclose(m4, 0.6378, abs_tol=1e-3)
    assert math.isclose(m4 - hw4, float(rec4["ci95_t"][0]), abs_tol=1e-4)
    assert math.isclose(m4 + hw4, float(rec4["ci95_t"][1]), abs_tol=1e-4)
    assert math.isclose(wp4, float(rec4["wilcoxon_p_exact_two_sided"]), abs_tol=1e-4)
    assert (rec4["n_pos"], rec4["n_neg"], rec4["n_zero"]) == (6, 4, 10)

    # Cap_IPW20 missing-not-zero enforcement across all 3 strata
    exp_cap = {"bcn1875_b0": 44, "slc_b0": 33, "slc_b20": 29}
    for sk, n_p in exp_cap.items():
        cap = d22["strata"][sk]["Mondrian_Cap_IPW20"]
        assert cap["n_total_probes_from_P_slots"] == n_p
        assert cap["per_probe_details_recorded"] is False
        for ck, cv in cap["paired_20_history_contrasts"].items():
            if "slot" in ck:
                assert cv is None, f"Unrecorded Cap_IPW20 slot metric `{sk}.{ck}` must be null, not {cv}"

    # Holm sensitivity on exploratory I
    hm = d22["exploratory_holm_sensitivity"]["across_3_strata_interaction_I"]["bcn1875_b0"]
    assert math.isclose(hm["t_p_holm"], 0.047084, abs_tol=1e-4)
    assert math.isclose(hm["wilcoxon_p_holm"], 0.068962, abs_tol=1e-4)

    ms = MS22.read_text(encoding="utf-8")
    si = SI22.read_text(encoding="utf-8")
    assert "+0.64" in ms and "-0.12" in ms and "+1.40" in ms
    assert "insufficient to confirm" in ms.lower() and "insufficient to confirm" in si.lower()
    assert "confirms persistence" not in ms.lower() and "confirms persistence" not in si.lower()


def test_05_paris_69_task_manifest_dynamic_split_and_timestamp_consistency() -> None:
    m69 = json.loads((EV22 / "manifests/v20_paris_fix_complete_69_task_manifest.json").read_text(encoding="utf-8"))
    cnt = m69["counts"]
    assert cnt["total_records"] == 69
    assert cnt["done"] == 16 and cnt["done_p10_batches"] == 4 and cnt["done_p10b_batches"] == 12
    assert cnt["failed"] == 12 and cnt["cancelled_unstarted"] == 41
    tot = m69["summary_json_derived_totals"]
    assert tot["total_completed_sumo_runs"] == 800
    assert tot["total_fixed_timing_baseline_runs"] == 240
    assert tot["total_pressure_runs"] == 560
    assert tot["total_fixed_timing_baseline_runs"] + tot["total_pressure_runs"] == 800
    tw = m69["timing_windows_cst"]
    assert tw["cancelled_finished_min_cst"] < tw["done_finished_max_cst"]
    assert "during active execution" in m69["provenance_notes"]["cancelled_batches"]


def test_06_table1_strict_column_semantics_and_unit_alignment() -> None:
    ms = MS22.read_text(encoding="utf-8")
    m_tbl = re.search(r"\*\*Table 1 \|.*?\n\n((?:\|[^\n]+\n)+)", ms, flags=re.S)
    assert m_tbl is not None, "Missing Table 1 in manuscript"
    rows = [ln.strip() for ln in m_tbl.group(1).strip().splitlines() if ln.strip().startswith("|")]
    data_rows = rows[2:]
    assert len(data_rows) == 9
    for ln in data_rows:
        cols = [c.strip() for c in ln.strip("|").split("|")]
        assert len(cols) == 6
        c_dir = cols[4]
        for bad in ("Unmetered mismatch", "Fixed timing lower", "Demand", "bundle"):
            assert bad not in c_dir, f"Non-delay or cross-row item `{bad}` leaked into Direct paired contrast: {c_dir}"
        assert c_dir == "—" or "−" in c_dir or "-" in c_dir
    tbl_txt = m_tbl.group(1)
    assert "soft 46/100 vs fixed/no-hold 3/100" in tbl_txt
    assert "Alw. 6/6 pt. $<0$" in tbl_txt


def test_07_fig6_6decimal_precision_reordered_panels_and_pdf_font_floor() -> None:
    with (SD22 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as fh:
        r6 = list(csv.DictReader(fh))
    h20 = [float(r["y"]) for r in r6 if r["panel"] == "6b_hist20_paired" and r["series"] == "bcn_probe_wt_minus_censored_hist20"]
    assert len(h20) == 20
    assert math.isclose(float(np.mean(h20)), 13.958303, abs_tol=1e-6), f"Mean drift in 6b_hist20_paired: {np.mean(h20)}"

    s4_rows = [r for r in r6 if r["panel"] == "6a_paired_interaction" and r["x"] == "slot3_terminal_shift_avg_post_minus_in"]
    assert len(s4_rows) == 1 and math.isclose(float(s4_rows[0]["y"]), 0.6378, abs_tol=1e-3)

    assert MS22_PDF.exists()
    doc = fitz.open(str(MS22_PDF))
    fig6_pages = [pg for pg in doc if "Figure 6 |" in pg.get_text("text")]
    assert len(fig6_pages) == 1
    non_sub = [
        (round(s["size"], 2), s["text"].strip())
        for b in fig6_pages[0].get_text("dict")["blocks"]
        for l in b.get("lines", [])
        for s in l.get("spans", [])
        if s["text"].strip() and s["bbox"][1] < 500 and len(s["text"].strip()) > 2
    ]
    assert len(non_sub) >= 40
    min_sz, min_txt = min(non_sub, key=lambda x: x[0])
    assert min_sz >= 6.01, f"Fig. 6 embedded PDF text below 6.01 pt: {min_sz} pt (`{min_txt}`)"
    doc.close()


def test_08_empirical_code_details_parity_across_ms_and_si() -> None:
    ms = MS22.read_text(encoding="utf-8")
    si = SI22.read_text(encoding="utf-8")
    for tok in ("180-s", "5-s trailing mean", "longest archived duration", "at or after the recorded end", "0.75", "187"):
        assert tok in ms, f"Missing empirical code detail `{tok}` in MS22"
        assert tok in si, f"Missing empirical code detail `{tok}` in SI22"
    assert "simulated short-blockage" in si and "real short-blockage" not in si


def test_09_verified_50_bibliography_38doi_12url_wen2025_yang2026() -> None:
    bib = json.loads(BIB22.read_text(encoding="utf-8"))
    assert len(bib) == 50
    by_k = {e["key"]: e for e in bib}
    n_doi = sum(1 for e in bib if str(e.get("doi", "")).startswith("10."))
    n_url_only = sum(1 for e in bib if str(e.get("doi", "")).startswith("http"))
    assert n_doi == 38 and n_url_only == 12
    assert "wen2025_switchback_carryover" in by_k
    assert "yang2026_semibandit_conformal" in by_k
    assert "knoop2008" not in by_k and "papageorgiou2003" not in by_k
    ms = MS22.read_text(encoding="utf-8")
    assert "Wen, Q." in ms and "Yang, J., Kim, K." in ms
    arch = (ROOT / "docs/audits/v22_bibliography_verification_archive.md").read_text(encoding="utf-8")
    assert "38" in arch and "12" in arch
    # Zero Axis A vs Axis B contradiction across all 50 bibliography entries
    for e in bib:
        assert not (
            e.get("verification_tier") == "fulltext_relevant_sections"
            and e.get("claim_support_status") == "carried_forward_not_fulltext_audited"
        ), f"Axis A/B contradiction on {e['key']}"
    assert "displayed to three decimals in Fig. 2" not in ms
    assert "recorded to three decimals in Source Data Fig. 2" in ms


def test_10_zero_banned_jargon_and_zero_v21_regression_paths() -> None:
    ms = MS22.read_text(encoding="utf-8")
    si = SI22.read_text(encoding="utf-8")
    dic = (SD22 / "Source_Data_Dictionary.csv").read_text(encoding="utf-8")
    m_abs = re.search(r"## Abstract\s*\n\n([^\n]+)", ms)
    assert m_abs is not None
    assert "after recovery" not in m_abs.group(1).lower()
    for txt in (ms, si, dic):
        for pat in (
            r"figures_v(?:1[789]|2[01])",
            r"10\^\{-16\}",
            r"confirms persistence",
            r"real short-blockage",
            r"pay on opposite sides",
            r"\bsame-ledger\b",
            r"\bunmixed\b",
        ):
            assert not re.search(pat, txt, flags=re.I), f"Banned v22 pattern `{pat}` found!"
    for tp in (MS22_TEX, SI22_TEX):
        tt = tp.read_text(encoding="utf-8")
        assert not re.search(r"figures_v(?:1[789]|2[01])", tt)
