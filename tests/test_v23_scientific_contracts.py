#!/usr/bin/env python3
"""v23.0 Substantive Production-Code & Scientific Contract Regression Tests (closing Astra v22 review Q01-Q12).

10 substantive behavioral, statistical, production-code & deliverable tests (bringing cumulative v10..v23 suite to 141/141):
  1. Live production California 10-min dual-window contract: imports `evaluate_h1_ex_post_v8` from
     `run_v8_r2_ca_stopping_time_and_sharp_bounds.py` to prove [t_0, t_0+2*Delta) propagation window vs
     [t_0, t_c+max(60m, Delta)) 75% completeness screen on a synthetic 10-min incident.
  2. Live production California n=100 conformal rank-92 vs rank-91 contract: imports `evaluate_static_split_conformal_v8`
     and `run_online_aci_v8` to prove static selects rank 92 (0.92) while delayed ACI at alpha_t=0.10 selects rank 91
     (0.91); plus unique integer reconstruction of singleton {1} alarm recall (40.22% [502/1,248] vs 36.94% [461/1,248]).
  3. Live production pre-actuation monotonicity + Stage-2 singleton-alert pre-actuation table: imports
     `compute_connected_queue_tail_from_positions` to prove a 1-s hit in (t_0+60, t_0+70] fixes monotone Y=1 on both
     history-preserving worlds before earliest enablement, plus exact 176/208 (84.6%) / 32/174 (18.4%) / 43/156 (27.6%).
  4. Deterministic Wilcoxon rule (`wilcoxon_deterministic`) with ZERO `ref_p`-dependent branching, live branch tests
     (exact vs asymptotic normal), Paris p10b exact unrounded P values, and zero spurious P < 10^{-16}.
  5. Exact Paris 69-task interval overlap classification (`16 before_first_start + 20 idle_gap + 5 overlapping == 41`)
     recomputed directly from raw task timestamps, plus `800 = 240 baselines + 560 pressure`.
  6. Barcelona 20-history departure-cohort CI (`+7.00 [+1.86, +12.15]`, exact P_W = 0.0053), terminal slot-4 BOTH
     numerators (`8/12 post > 0`, `7/12 post > in`, paired `+0.64 [-0.12, +1.40]`), 6-decimal mean `13.958303`, and
     exploratory tag on first mention of interaction `I = +3.66`.
  7. Table 1 strict column semantics (post-hoc no-hold `-0.73%` out of Selective/ex-ante column), SLC dev-shift
     zero-spanning restricted to adaptive arms, Yang et al. guarantee overclaim retracted, `coincided with` on SLC 20%,
     and `Natural Earth 1:110 million` in Data Availability.
  8. Programmatic PyMuPDF zero-overlap audit on Fig1/Fig3/Fig5/Fig6 PDFs, unclipped Fig3a `10-s alarm PPV` label,
     all four panel tags `a, b, c, d` on Fig5, and embedded Fig6 PDF non-subscript typography `>= 6.10 pt`.
  9. Verified 50/50 bibliography (`38 DOIs + 12 canonical URLs`), adding van Geloven et al. (2020), retiring `taylor2017`,
     zero Axis A/B conflicts, and clean Yang 2026 scope note.
 10. Clean prose, SI problem-indexed guide on p. 1, `[727, 755)` hold interval, zero operational job logs in SI,
     zero `evaluation evaluated` typo, BOTH word counters `<= 3,500`, and zero stale `figures_v17..v22` paths.
"""

from __future__ import annotations

import csv
import importlib.util
import inspect
import json
import math
from pathlib import Path
import re

import fitz
import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
MS23 = ROOT / "paper/manuscript_v23_nature_cities.md"
SI23 = ROOT / "paper/supplementary_information_v23.md"
MS23_TEX = ROOT / "paper/manuscript_v23_nature_cities.tex"
SI23_TEX = ROOT / "paper/supplementary_information_v23.tex"
MS23_PDF = ROOT / "paper/manuscript_v23_nature_cities.pdf"
SI23_PDF = ROOT / "paper/supplementary_information_v23.pdf"
BIB23 = ROOT / "paper/v23_verified_bibliography.json"
SD23 = ROOT / "paper/source_data_v23"
FIG23 = ROOT / "paper/figures_v23"
EV23 = ROOT / "artifacts/remote_evidence/v23_closure_20261217"


def _load_module(name: str, rel_path: str):
    p = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, str(p))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_01_live_production_ca_10min_dual_window_contract() -> None:
    camod = _load_module("ca_v8_mod", "scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py")
    # Synthetic 10-min incident: ds = 2 slots (5-min bins), ts = 10, tc = 12.
    # Propagation window: [10, 14) = 4 slots (0..20 min).
    # Completeness window: [10, 12 + max(12, 2)) = [10, 24) = 14 slots (0..70 min).
    n_slots = 40
    base_v = np.full((2, 288), 65.0, dtype=float)
    base_o = np.full((2, 288), 0.05, dtype=float)
    prior_bases = {
        0: (base_v, base_o, 1.5, 29.0, 5.0),
        1: (base_v, base_o, 1.5, 29.0, 5.0),
    }

    def _make_arr() -> np.ndarray:
        arr = np.zeros((2, n_slots, 3), dtype=float)
        arr[:, :, 0] = 300.0  # flow
        arr[:, :, 1] = 0.04   # occupancy
        arr[:, :, 2] = 65.0   # speed (mph)
        return arr

    # Case A: drop at slot 16 (t_0 + 30 min) — inside completeness [10, 24) but outside propagation [10, 14)
    arr_a = _make_arr()
    arr_a[1, 16, 2] = 25.0
    arr_a[1, 16, 1] = 0.25
    res_a = camod.evaluate_h1_ex_post_v8(arr_a, prior_bases, 0, 1, 1000.0, ts=10, tc=12, wk=0, rho0=0.5)
    assert res_a["h1_observable"] is True, "Case A must be observable (>=75% valid over [10,24))"
    assert res_a["prop_dm"] == 0, "Drop at t_0+30 min must NOT count as propagation hit inside [t_0, t_0+2*Delta)"

    # Case B: mark slots 14..23 invalid (speed=0.0) while [10, 14) is 100% valid -> valid rate 4/14 = 28.6% < 75%
    arr_b = _make_arr()
    arr_b[1, 14:24, 2] = 0.0
    res_b = camod.evaluate_h1_ex_post_v8(arr_b, prior_bases, 0, 1, 1000.0, ts=10, tc=12, wk=0, rho0=0.5)
    assert res_b["h1_observable"] is False, "Missing bins in [t_0+2*Delta, t_c+60m) must fail the 75% completeness screen"

    # Case C: drop at slot 13 (t_0 + 15 min, inside [10, 14)) -> observable & narrow post-end shadow hit
    arr_c = _make_arr()
    arr_c[1, 13, 2] = 25.0
    arr_c[1, 13, 1] = 0.25
    res_c = camod.evaluate_h1_ex_post_v8(arr_c, prior_bases, 0, 1, 1000.0, ts=10, tc=12, wk=0, rho0=0.5)
    assert res_c["h1_observable"] is True
    assert res_c["prop_dm"] == 1 and res_c["sh_n_dm"] == 1 and res_c["onset_dm_slot"] == 3


def test_02_live_production_ca_n100_conformal_rank92_vs_rank91_and_recall() -> None:
    camod = _load_module("ca_v8_mod2", "scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py")
    # Build n=100 class-0 pool (s0 = 0.01..1.00) and n=100 class-1 pool (s1 = 0.01..1.00)
    grid = np.linspace(0.01, 1.00, 100)
    p_cal = np.concatenate([grid, 1.0 - grid])
    y_cal = np.concatenate([np.zeros(100, dtype=int), np.ones(100, dtype=int)])

    # Test single point with p = 0.915, true y = 0 -> nonconformity score s0 = 0.915
    # Static Mondrian uses q = ceil(101*0.90)/100 = 0.91 -> method='higher' picks index 1+ceil(99*0.91)=92 -> 0.92 (COVERED!)
    # Delayed ACI uses q = 1 - 0.10 = 0.90 -> method='higher' picks index 1+ceil(99*0.90)=91 -> 0.91 (NOT COVERED!)
    p_te = np.array([0.915], dtype=float)
    y_te = np.array([0], dtype=int)
    obs = np.array([True], dtype=bool)

    st = camod.evaluate_static_split_conformal_v8(p_cal, y_cal, p_te, y_te, obs, alpha=0.10)
    dl = camod.run_online_aci_v8(
        p_cal, y_cal, p_te, y_te,
        t_issue_te=np.array([10]), t_avail_te=np.array([20]), obs_mask_te=obs,
        month_end_slot=100, alpha=0.10, gamma=0.01, delayed_feedback=True, mondrian=True,
    )
    assert math.isclose(st["mondrian_q0_q1"][0], 0.92, abs_tol=1e-6), f"Expected static rank-92 (0.92), got {st['mondrian_q0_q1']}"
    assert st["mondrian_class_conditional"]["negative_coverage"] == 1.0, "Static rank-92 must cover s0=0.915"
    assert dl["negative_coverage"] == 0.0, "Delayed rank-91 (0.91) must NOT cover s0=0.915"

    # Verify unique integer recall reconstruction in v23 JSON, Source Data Fig3, MS, and SI
    d23 = json.loads((EV23 / "v23_deterministic_audit.json").read_text(encoding="utf-8"))
    arms = d23["california_nov2024_2x2_conformal_recall_audit"]["arms"]
    assert arms["static_mondrian"]["reconstructed_singleton_tp_int"] == 502
    assert arms["static_mondrian"]["reconstructed_pos_in_ambiguous_01_int"] == 619
    assert math.isclose(arms["static_mondrian"]["reconstructed_singleton_alarm_recall_pct"], 40.22, abs_tol=0.01)
    assert arms["delayed_mondrian"]["reconstructed_singleton_tp_int"] == 461
    assert arms["delayed_mondrian"]["reconstructed_pos_in_ambiguous_01_int"] == 657
    assert math.isclose(arms["delayed_mondrian"]["reconstructed_singleton_alarm_recall_pct"], 36.94, abs_tol=0.01)
    for ak in ("static_unstrat", "delayed_unstrat", "static_mondrian", "delayed_mondrian"):
        assert arms[ak]["uniquely_determined_from_4dec_archive"] is True

    with (SD23 / "Source_Data_Fig3.csv").open("r", encoding="utf-8", newline="") as fh:
        r3 = list(csv.DictReader(fh))
    rec_sd = {r["x"]: float(r["y"]) for r in r3 if r["panel"] == "3c_conformal_2x2" and r["series"] == "singleton_recall_2x2"}
    assert math.isclose(rec_sd["static_mondrian"], 40.22, abs_tol=0.02)
    assert math.isclose(rec_sd["delayed_mondrian"], 36.94, abs_tol=0.02)
    ms = MS23.read_text(encoding="utf-8")
    si = SI23.read_text(encoding="utf-8")
    for tok in ("40.22%", "36.94%", "502/1,248", "461/1,248", "rank 92", "rank 91"):
        assert tok in ms and tok in si, f"Missing California recall/rank token `{tok}`"


def test_03_live_production_pre_actuation_monotonicity_and_stage2_alerts() -> None:
    import sys
    for dep in ("scripts/remote/v8_audit", "scripts/remote/v10_closure", "scripts/remote/v11_closure", "scripts/remote/v12_closure"):
        dp = str(ROOT / dep)
        if dp not in sys.path:
            sys.path.insert(0, dp)
    wmod = _load_module("v12_w_mod", "scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py")
    chain_fn = wmod.compute_connected_queue_tail_from_positions

    L_crit = 150.0
    valid_chain = [(5.0 + 15.0 * k, 10.0 + 15.0 * k) for k in range(9)]
    t0, t_issue, t_act, t_hor = 600, 660, 670, 1800

    # Simulate two history-preserving post-70s worlds (world 0: queue stays after 70s; world 1: metering clears ALL slow vehicles at t > 70s)
    hits_world0, hits_world1 = [], []
    for t in range(t_issue + 1, t_hor + 1):
        # Identical pre-actuation hit at t = t0 + 65 <= t_act
        if t == t0 + 65:
            pos0 = pos1 = valid_chain
        elif t > t_act:
            pos0 = valid_chain if t <= t0 + 80 else []
            pos1 = []  # maximally aggressive post-70s clearance
        else:
            pos0 = pos1 = []
        r0, _, _ = chain_fn(pos0, L_crit)
        r1, _, _ = chain_fn(pos1, L_crit)
        hits_world0.append(1 if r0 else 0)
        hits_world1.append(1 if r1 else 0)

    y_world0 = 1 if max(hits_world0) == 1 else 0
    y_world1 = 1 if max(hits_world1) == 1 else 0
    assert y_world0 == 1 and y_world1 == 1, "Pre-actuation hit at t_0+65s must fix monotone ever-hit Y=1 on BOTH worlds!"
    y_sust5_world1 = 1 if any(sum(hits_world1[i:i + 5]) == 5 for i in range(len(hits_world1) - 4)) else 0
    assert y_sust5_world1 == 0, "Single 1-s hit must NOT set 5-s sustained sensitivity"

    d23 = json.loads((EV23 / "v23_deterministic_audit.json").read_text(encoding="utf-8"))
    s2 = d23["stage2_singleton_alert_pre_act_table"]
    assert (s2["bcn1875_b0"]["aug_ipw20_probed_pre_act"], s2["bcn1875_b0"]["aug_ipw20_probed_total"]) == (37, 44)
    assert (s2["bcn1875_b0"]["aug_ipw20_singleton_alerts_pre_act"], s2["bcn1875_b0"]["aug_ipw20_singleton_alerts_total"]) == (176, 208)
    assert s2["bcn1875_b0"]["aug_ipw20_probed_unresolved_at_70s_upper_bound"] == 7
    assert (s2["slc_b0"]["aug_ipw20_singleton_alerts_pre_act"], s2["slc_b0"]["aug_ipw20_singleton_alerts_total"]) == (32, 174)
    assert (s2["slc_b20"]["aug_ipw20_singleton_alerts_pre_act"], s2["slc_b20"]["aug_ipw20_singleton_alerts_total"]) == (43, 156)

    with (SD23 / "Source_Data_Fig5.csv").open("r", encoding="utf-8", newline="") as fh:
        r5 = list(csv.DictReader(fh))
    al5 = {r["x"]: float(r["y"]) for r in r5 if r["panel"] == "5b_stage2_preact_alerts" and r["series"] == "singleton_alerts_pre_act_61_70s_pct"}
    assert math.isclose(al5["bcn1875_b0"], 84.6, abs_tol=0.1)
    assert math.isclose(al5["slc_b0"], 18.4, abs_tol=0.1)
    assert math.isclose(al5["slc_b20"], 27.6, abs_tol=0.1)


def test_04_deterministic_wilcoxon_rule_zero_ref_p_branching() -> None:
    ext = _load_module("ext_v23", "scripts/paper_v23/extract_v23_zero_sim_audits.py")
    src = inspect.getsource(ext.wilcoxon_deterministic)
    assert "ref_p" not in src and "stored" not in src, "wilcoxon_deterministic must NEVER branch on stored/legacy P values!"
    # Branch 1: n_eff <= 50 without ties -> exact_enumeration
    r1 = ext.wilcoxon_deterministic(np.arange(1, 21, dtype=float))
    assert r1["method_used"] == "exact_enumeration" and r1["n_nonzero"] == 20 and r1["has_ties"] is False
    # Branch 2: n_eff <= 50 with ties -> asymptotic_normal
    r2 = ext.wilcoxon_deterministic(np.array([1.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]))
    assert r2["method_used"] == "asymptotic_normal" and r2["has_ties"] is True
    # Branch 3: n_eff > 50 -> asymptotic_normal
    r3 = ext.wilcoxon_deterministic(np.arange(1, 101, dtype=float))
    assert r3["method_used"] == "asymptotic_normal" and r3["n_nonzero"] == 100

    d23 = json.loads((EV23 / "v23_deterministic_audit.json").read_text(encoding="utf-8"))
    p10b = d23["paris_p10b_deterministic_wilcoxon"]
    assert p10b["b0"]["Varaiya_Exact"]["method_used"] == "asymptotic_normal"
    assert p10b["b0"]["Varaiya_Exact"]["n_nonzero"] == 100
    assert math.isclose(p10b["b0"]["Varaiya_Exact"]["wilcoxon_p_unrounded"], 9.740325726274076e-11, rel_tol=1e-6)
    assert math.isclose(p10b["b20"]["Varaiya_Exact"]["wilcoxon_p_unrounded"], 2.6124185110298048e-11, rel_tol=1e-6)

    for p in (MS23, SI23, MS23_TEX, SI23_TEX):
        txt = p.read_text(encoding="utf-8")
        assert "10^{-16}" not in txt and "1e-16" not in txt.lower(), f"Spurious P < 10^-16 leaked into {p.name}"


def test_05_paris_69_task_exact_interval_overlap_classification() -> None:
    m69 = json.loads((EV23 / "manifests/v20_paris_fix_complete_69_task_manifest.json").read_text(encoding="utf-8"))
    assert m69["counts"]["total_records"] == 69
    assert m69["counts"]["done"] == 16 and m69["counts"]["failed"] == 12 and m69["counts"]["cancelled_unstarted"] == 41
    tot = m69["summary_json_derived_totals"]
    assert tot["total_fixed_timing_baseline_runs"] == 240 and tot["total_pressure_runs"] == 560 and tot["total_completed_sumo_runs"] == 800

    # Recompute exact overlap classification directly from raw 69 task intervals
    tasks = m69["tasks"]
    assert len(tasks) == 69
    started = [t for t in tasks if t["status"] in ("done", "failed") and t.get("started_at") and t.get("finished_at")]
    assert len(started) == 28
    first_start = min(float(t["started_at"]) for t in started)
    c_before = c_idle = c_overlap = 0
    for t in tasks:
        if t["status"] != "cancelled":
            continue
        ct = float(t["finished_at"])
        if ct < first_start:
            c_before += 1
        elif any(float(s["started_at"]) <= ct <= float(s["finished_at"]) for s in started):
            c_overlap += 1
        else:
            c_idle += 1
    assert (c_before, c_idle, c_overlap) == (16, 20, 5), f"Unexpected overlap split: {(c_before, c_idle, c_overlap)}"
    oc = m69["counts"]["cancelled_timing_breakdown"]
    assert oc["before_first_start"] == 16 and oc["idle_gap_between_batches"] == 20 and oc["overlapping_active_execution"] == 5


def test_06_bcn_20h_departure_cohort_ci_and_terminal_slot4_dual_numerators() -> None:
    d23 = json.loads((EV23 / "v23_deterministic_audit.json").read_text(encoding="utf-8"))
    coh = d23["post_window_departure_cohort_20h"]["bcn1875_b0"]
    assert math.isclose(coh["mean"], 7.002652, abs_tol=1e-5)
    assert math.isclose(coh["ci95_t"][0], 1.859989, abs_tol=1e-4)
    assert math.isclose(coh["ci95_t"][1], 12.145315, abs_tol=1e-4)
    assert math.isclose(coh["wilcoxon_p_exact_two_sided"], 0.005329, abs_tol=1e-4)

    s4 = d23["terminal_slot4_dual_numerators"]["bcn1875_b0"]
    assert (s4["n_probes"], s4["n_probes_post_gt_0"], s4["n_probes_post_gt_in"]) == (12, 8, 7)
    p4 = s4["paired_20h_post_minus_in"]
    assert math.isclose(p4["mean"], 0.637823, abs_tol=1e-4)
    assert math.isclose(p4["ci95_t"][0], -0.120447, abs_tol=1e-4)
    assert math.isclose(p4["ci95_t"][1], 1.396094, abs_tol=1e-4)

    with (SD23 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as fh:
        r6 = list(csv.DictReader(fh))
    h20 = [float(r["y"]) for r in r6 if r["panel"] == "6a_hist20_paired" and r["series"] == "bcn_probe_wt_minus_censored_hist20"]
    assert len(h20) == 20 and math.isclose(float(np.mean(h20)), 13.958303, abs_tol=1e-6)

    ms = MS23.read_text(encoding="utf-8")
    # Exploratory tag must appear on the very first mention of I = +3.66
    m_i = re.search(r"I\s*=\s*.*?3\.66|\+3\.66", ms)
    assert m_i is not None
    ctx = ms[max(0, m_i.start() - 120):m_i.end() + 40].lower()
    assert "exploratory" in ctx, f"First mention of I=+3.66 lacks exploratory tag: {ctx}"
    assert "8/12" in ms and "7/12" in ms and "+1.86" in ms and "+12.15" in ms


def test_07_table1_column_semantics_slc_dev_shift_and_retracted_overclaims() -> None:
    ms = MS23.read_text(encoding="utf-8")
    m_tbl = re.search(r"\*\*Table 1 \|.*?\n\n((?:\|[^\n]+\n)+)", ms, flags=re.S)
    assert m_tbl is not None
    rows = [ln.strip() for ln in m_tbl.group(1).strip().splitlines() if ln.strip().startswith("|")]
    data_rows = rows[2:]
    assert len(data_rows) == 9
    bcn1350 = [ln for ln in data_rows if "BCN 1,350" in ln]
    assert len(bcn1350) == 1
    cols = [c.strip() for c in bcn1350[0].strip("|").split("|")]
    assert cols[3] == "—", f"Post-hoc no-hold must NOT sit in Selective / ex-ante column: {cols[3]}"
    assert "Post-hoc no-hold" in cols[5] and "9001–9020" in cols[5]

    assert "two adaptive arms across both SLC bypass levels" in ms
    assert "breaks guarantees" not in ms.lower()
    assert "matched by" not in ms.lower()
    assert "coincided with" in ms and "causing always metering" not in ms.lower()
    assert "Natural Earth 1:110 million" in ms and "Natural Earth 110-m" not in ms
    assert "evaluation evaluated" not in ms.lower()


def test_08_figures_zero_bbox_overlap_fig6_font_floor_and_fig5_panels() -> None:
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

    for name in ("Fig1.pdf", "Fig3.pdf", "Fig5.pdf", "Fig6.pdf"):
        ovs = _count_overlaps(FIG23 / name)
        assert len(ovs) == 0, f"{name} has text bbox overlaps: {ovs[:5]}"

    # Check Fig3a has unclipped "10-s alarm PPV"
    d3 = fitz.open(str(FIG23 / "Fig3.pdf"))
    t3 = d3[0].get_text("text")
    d3.close()
    assert "10-s alarm PPV" in t3

    # Check Fig5 has all four panel letters a, b, c, d
    d5 = fitz.open(str(FIG23 / "Fig5.pdf"))
    tags5 = {
        s["text"].strip()
        for b in d5[0].get_text("dict")["blocks"]
        for l in b.get("lines", [])
        for s in l.get("spans", [])
        if s["size"] >= 7.5 and s["text"].strip() in ("a", "b", "c", "d")
    }
    d5.close()
    assert tags5 == {"a", "b", "c", "d"}, f"Fig5 missing panel letters: {tags5}"

    # Check Source_Data_Fig1.csv uses exact v23 a..e panel prefixes (zero stale 1b_trace)
    with (SD23 / "Source_Data_Fig1.csv").open("r", encoding="utf-8", newline="") as fh:
        p1_panels = {r["panel"] for r in csv.DictReader(fh)}
    assert p1_panels == {"1a_timeline", "1b", "1c_trace", "1c_hist", "1c_lankershim_summary", "1c_cycles", "1c_bounds", "1d_share", "1d_cluster", "1e"}, f"Unexpected Fig1 CSV panels: {p1_panels}"

    # Check embedded Fig6 PDF font floor >= 6.10 pt
    doc = fitz.open(str(MS23_PDF))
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


def test_09_verified_50_bibliography_38doi_12url_vangeloven2020() -> None:
    bib = json.loads(BIB23.read_text(encoding="utf-8"))
    assert len(bib) == 50
    by_k = {e["key"]: e for e in bib}
    n_doi = sum(1 for e in bib if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in bib if str(e.get("doi", "")).startswith("http"))
    assert n_doi == 38 and n_url == 12
    assert "vangeloven2020_predictimand" in by_k and "taylor2017" not in by_k
    assert by_k["vangeloven2020_predictimand"]["doi"] == "10.1007/s10654-020-00636-1"
    assert "break" not in by_k["yang2026_semibandit_conformal"]["scope_note"].lower()
    for e in bib:
        if e["verification_tier"] == "official_metadata_and_abstract":
            assert e["claim_support_status"] != "verified_fulltext_body"


def test_10_clean_prose_si_toc_hold_interval_and_word_limits() -> None:
    ms = MS23.read_text(encoding="utf-8")
    si = SI23.read_text(encoding="utf-8")
    assert ms.splitlines()[0].strip() == "# Delayed traffic costs of probing for urban queue spillback"
    assert "Guide to Supplementary Information by scientific question" in si
    assert "[727, 755)" in si
    assert "20:14:05" not in si and "21:44:22" not in si, "Operational job cancellation timestamps leaked into submission SI!"
    assert "retry" not in si.lower()
    for stale in ("figures_v17", "figures_v18", "figures_v19", "figures_v20", "figures_v21", "figures_v22"):
        assert stale not in ms and stale not in si
        assert stale not in MS23_TEX.read_text(encoding="utf-8")
        assert stale not in SI23_TEX.read_text(encoding="utf-8")
    # Both canonical and raw whitespace body word counts <= 3,500
    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    paras = [p.strip() for p in re.split(r"\n\s*\n", ms[m_abs.end():m_meth.start()].strip()) if p.strip()]
    body = "\n\n".join(p for p in paras[1:] if not p.startswith(("![Fig", "**Fig", "| ", "**Table ")))
    assert len(paras[0].split()) <= 150
    assert len(body.split()) <= 3500
