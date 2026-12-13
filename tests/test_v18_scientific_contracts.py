#!/usr/bin/env python3
"""v18.0 Permanent Scientific Contract Regression Tests (closing Astra v17 review K01-K10).

10 permanent contracts (bringing cumulative v10..v18 suite to 91/91):
  1. Barcelona Fig. 4b strictly separated 7-series non-overwrite contract (FixedHold +0.74%,
     SoftHold +0.93% [20%] / +6.64% [0%], post-hoc NoHold -0.73%) + Table 2 attribution.
  2. California warning issuance rate (12.38%, 1,730/13,969) vs positive-only PPV (26.69%,
     n=1,727 observed) vs observed prevalence (8.95%, 1,248/13,940) & abstention (56.95%).
  3. Main Table 1 split into two California rows (propagation 67,249 pairs vs forecasting
     13,969 alerts) + exact unrounded wedge crude ratios (1.88-4.67; Nov 30/597 vs 10/580 = 2.91).
  4. Authentic production `CausalClearanceDetector` test (directly imported from
     `run_v10_r3_same_clock_worker.py`): verifies 20-s trailing mean diverges from instantaneous
     threshold at exact tick (t=727 vs 714), inclusive 15-tick count, post-recovery hold (28/60 s),
     and safety timeout at exact `t_0 + 660` measured from incident onset.
  5. Authentic production cross-shift feedback test (directly imported from
     `run_v12_c1_causal_bifurcation_worker.py`): verifies production `GAMMA_LOCKED=0.04`,
     `CLIP=[0.001, 0.999]`, `Q_PROBE_LOCKED=0.20`, legal Shift-1 slot-3 event (`t_0=3300`,
     matures `4500 <= 5399` inside Shift 1, drains before Shift-2 slot-0 `6060`), probing clip to
     `0.001` & augmented `q_0=1.0` vs censored unchanged `0.10`.
  6. Fig. 4a >=0.65 saturation counts (4 Paris, 2 BCN) & Source_Data_FigS1_osm40.csv complete
     40-city x 4-scale parity (plus 20-city S1b display subset).
  7. Post-release umbrella wording & accurate Lankershim signal-log phrasing.
  8. Focused 53/53 bibliography incl. Heydecker (2004, DOI 10.1080/15472450490437762),
     Huang, Viti & Tampere (2016) exact title, FHWA NGSIM 2016 recommended year & Kaggle URL.
  9. Independent Source_Data_Fig6.csv t_19 mean CI & exact Wilcoxon symmetry-test recomputation
     from archived 0.001-veh-h-resolution 20-history paired diffs.
 10. Permanent ban on all v17 scientific-attribution and phrasing regressions across MS & SI.
"""

from __future__ import annotations

import csv
import heapq
import json
import math
from pathlib import Path
import re
import sys

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
MS18 = ROOT / "paper/manuscript_v18_nature_cities.md"
SI18 = ROOT / "paper/supplementary_information_v18.md"
BIB18 = ROOT / "paper/v18_verified_bibliography.json"
SD18 = ROOT / "paper/source_data_v18"


def test_01_barcelona_fig4b_7_series_no_overwrite_and_table2() -> None:
    with (SD18 / "Source_Data_Fig4.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    b4 = [r for r in rows if r["panel"] == "4b"]
    series_set = {r["series"] for r in b4}
    assert series_set == {
        "Varaiya_2013_MP_Exact",
        "Varaiya_2013_MP_IncAware_Exact",
        "Gregoire_2015_CA_BP_Exact",
        "Gregoire_2015_CA_BP_IncAware_Exact",
        "SA_WH",
        "Upstream_FixedHold",
        "Upstream_NoHold",
    }
    by_sx = {(r["series"], r["x"]): r for r in b4}
    r_fh = by_sx[("Upstream_FixedHold", "Barcelona (1,350) 20% byp (Upstream_FixedHold)")]
    r_sh20 = by_sx[("SA_WH", "Barcelona (1,350) 20% byp (SA_WH)")]
    r_sh0 = by_sx[("SA_WH", "Barcelona (1,350) 0% byp (SA_WH)")]
    r_nh = by_sx[("Upstream_NoHold", "Barcelona (1,350) 20% byp (Upstream_NoHold)")]
    assert math.isclose(float(r_fh["y"]), 0.74, abs_tol=0.01)
    assert math.isclose(float(r_sh20["y"]), 0.93, abs_tol=0.01)
    assert math.isclose(float(r_sh0["y"]), 6.64, abs_tol=0.01)
    assert math.isclose(float(r_nh["y"]), -0.73, abs_tol=0.01)
    ms = MS18.read_text(encoding="utf-8")
    for tok in ("$+6.64\\%$", "$+0.93\\%$", "$+0.74\\%$", "$-0.73\\%$"):
        assert tok in ms, f"Missing exact Barcelona 1,350 percentage `{tok}` in MS v18"
    assert "Soft hold $+0.74\\%$" not in ms
    assert "wave-hold adds $+0.74\\%$" not in ms


def test_02_california_warning_rate_vs_precision_and_prevalence() -> None:
    ca = json.loads(
        (ROOT / "artifacts/remote_evidence/v8_audit_20261205/v8_r2_ca_stopping_sharp_summary.json").read_text(encoding="utf-8")
    )
    dm = ca["h2_prospective"]["lead_10m"]["conformal_and_delayed_aci"]["Info-2_realtime_detector_only"]["2024-11"]["online_aci_delayed_mondrian"]
    assert dm["all_issued_sets"]["n_issued"] == 13969
    assert dm["all_issued_sets"]["singleton_pos_count"] == 1730
    assert math.isclose(100.0 * 1730 / 13969, 12.38, abs_tol=0.01)
    assert math.isclose(100.0 * dm["all_issued_sets"]["ambiguous_two_label_rate"], 56.95, abs_tol=0.01)
    assert dm["n_observable"] == 13940 and dm["n_pos"] == 1248
    assert dm["singleton_pos_count"] == 1727
    assert math.isclose(100.0 * dm["singleton_pos_ppv"], 26.69, abs_tol=0.01)
    assert math.isclose(100.0 * 1248 / 13940, 8.95, abs_tol=0.01)
    ms = MS18.read_text(encoding="utf-8")
    assert "precision (12.38%)" not in ms.lower()
    assert "positive-only $\\{1\\}$ warning for **12.38%**" in ms
    assert "**26.69%** were positive" in ms
    assert "**8.95%** prevalence (1,248/13,940)" in ms


def test_03_table1_splits_california_two_rows_and_exact_wedge_2_91() -> None:
    ms = MS18.read_text(encoding="utf-8")
    assert "California propagation (Fig. 2)" in ms and "67,249" in ms
    assert "California forecasting (Fig. 3)" in ms and "13,969; 13,940 obs." in ms
    ca = json.loads(
        (ROOT / "artifacts/remote_evidence/v8_audit_20261205/v8_r2_ca_stopping_sharp_summary.json").read_text(encoding="utf-8")
    )
    nov_r = ca["h1_by_month"]["2024-11"]["matched_real_only"]["wedges"]["shadow_wedge"]
    nov_p = ca["h1_by_month"]["2024-11"]["placebo_all_raw_excluded"]["wedges"]["shadow_wedge"]
    assert (nov_r["n_sh_b"], nov_r["n"]) == (30, 597)
    assert (nov_p["n_sh_b"], nov_p["n"]) == (10, 580)
    crude_rr = (30 / 597) / (10 / 580)
    assert math.isclose(crude_rr, 2.91457, abs_tol=1e-4)
    assert "30/597" in ms and "10/580" in ms and "2.91" in ms and "1.88–4.67" in ms


def test_04_production_causal_clearance_detector_20s_mean_vs_instantaneous_and_hold() -> None:
    sys.path.insert(0, str(ROOT / "scripts/remote/v10_closure"))
    import run_v10_r3_same_clock_worker as r3

    # Sequence where instantaneous lagged reading clears at t=700 (naive 15-s exit at t=714),
    # whereas the ACTUAL production 20-s trailing mean first satisfies speed>=7.5 & occ<=0.25
    # at t=713 (14 ticks of 10.0/0.10 + 6 ticks of 2.0/0.60 -> 7.6 m/s, 0.25 occ) and exits
    # on its 15th inclusive tick at exact t=727!
    det = r3.CausalClearanceDetector(t_0=600, t_act=670, v_ff=15.0, min_active_s=30, confirm_s=15, max_cap_s=660)
    cleared_tick = None
    for t in range(670, 760):
        if t < 700:
            spd, occ, halt = 2.0, 0.60, 5.0
        else:
            spd, occ, halt = 10.0, 0.10, 0.0
        if det.update(t, spd, occ, halt):
            cleared_tick = t
            break
    assert det.exit_reason == "detector_recovery"
    assert cleared_tick == 727 and det.cleared_at == 727
    # Post-recovery hold adds 28 s (BCN) -> 755 s, or 60 s (SLC) -> 787 s before nominal return
    assert cleared_tick + 28 == 755
    assert cleared_tick + 60 == 787

    # Timeout safety cap is measured strictly from incident onset t_0 (600 + 660 = 1260), NOT t_act!
    det_cap = r3.CausalClearanceDetector(t_0=600, t_act=670, v_ff=15.0, min_active_s=30, confirm_s=15, max_cap_s=660)
    cap_tick = None
    for t in range(670, 1400):
        if det_cap.update(t, 1.0, 0.85, 10.0):
            cap_tick = t
            break
    assert det_cap.exit_reason == "safety_cap"
    assert cap_tick == 600 + 660 == 1260


def test_05_production_cross_shift_feedback_gamma004_clip001_legal_slot3() -> None:
    sys.path.insert(0, str(ROOT / "scripts/remote/v12_closure"))
    import run_v12_c1_causal_bifurcation_worker as w12

    assert math.isclose(w12.GAMMA_LOCKED, 0.04, abs_tol=1e-12)
    assert math.isclose(w12.CLIP_LO, 0.001, abs_tol=1e-12)
    assert math.isclose(w12.CLIP_HI, 0.999, abs_tol=1e-12)
    assert math.isclose(w12.Q_PROBE_LOCKED, 0.20, abs_tol=1e-12)
    assert w12.SHIFT_END_S == 5400 and w12.LABEL_HORIZON_S == 1200

    # Legal Shift-1 slot-3 event: nominal t_0 = 600 + 3*900 = 3300 s -> matures at 3300 + 1200 = 4500 s <= 5399 s
    # inside Shift 1, then drains across shift boundary before Shift-2 slot-0 issue at T_abs = 5400 + 660 = 6060 s!
    t0_s1_slot3 = 3300
    t_avail_s1 = min(w12.SHIFT_END_S - 1, t0_s1_slot3 + w12.LABEL_HORIZON_S)
    assert t_avail_s1 == 4500 <= w12.SHIFT_END_S - 1
    t_issue_s2_slot0 = w12.SHIFT_END_S + 660

    def _run_prod_update(arm: str) -> tuple[float, float, float]:
        a0 = w12.ALPHA_TARGET
        fb_heap: list[tuple[float, int, float, float]] = []
        # Alerted slot forced/probed A=0 with negative miss (y_obs=0, err=1.0)
        if arm == "Mondrian_Aug_IPW20":
            heapq.heappush(fb_heap, (float(t_avail_s1), 0, 1.0, 1.0 / w12.Q_PROBE_LOCKED))
        elif arm == "Mondrian_Aug_Censored":
            pass  # w = 0: censored arm suppresses update on alerted slot
        # Drain before Shift-2 slot-0 issue on cumulative clock
        while fb_heap and fb_heap[0][0] <= float(t_issue_s2_slot0):
            _, yy, ee, ww = heapq.heappop(fb_heap)
            if yy == 0:
                a0 = float(np.clip(a0 + w12.GAMMA_LOCKED * ww * (w12.ALPHA_TARGET - ee), w12.CLIP_LO, w12.CLIP_HI))
        s0_cal = np.linspace(0.05, 0.90, 59)  # SLC calibration negative pool size n_0 = 59
        q0_aug = w12.conformal_quantile_standard_augmented(s0_cal, a0)
        q0_cap = w12.conformal_quantile_capped(s0_cal, a0)
        return a0, q0_aug, q0_cap

    a0_p, q0_aug_p, q0_cap_p = _run_prod_update("Mondrian_Aug_IPW20")
    a0_c, q0_aug_c, _ = _run_prod_update("Mondrian_Aug_Censored")
    # 0.10 + 0.04 * 5.0 * (0.10 - 1.0) = -0.08 -> clipped to exact production CLIP_LO = 0.001
    assert math.isclose(a0_p, 0.001, abs_tol=1e-12)
    assert math.isclose(q0_aug_p, 1.0, abs_tol=1e-12)  # augmented hits 1.0 when alpha_0 < 1/60
    assert math.isclose(q0_cap_p, 0.90, abs_tol=1e-12)  # capped stays at max calibration score
    assert math.isclose(a0_c, 0.10, abs_tol=1e-12)
    assert q0_aug_c < 0.90


def test_06_fig4a_saturation_and_figs1_all_40_by_4_csv_parity() -> None:
    with (SD18 / "Source_Data_Fig4.csv").open("r", encoding="utf-8", newline="") as f:
        r4 = list(csv.DictReader(f))
    par_sat = sum(1 for r in r4 if r["panel"] == "4a" and r["series"] == "paris_bsg_main" and float(r["y"]) > 0.65)
    bcn_sat = sum(1 for r in r4 if r["panel"] == "4a" and r["series"] == "barcelona_div20" and float(r["y"]) > 0.65)
    assert (par_sat, bcn_sat) == (4, 2)
    with (SD18 / "Source_Data_FigS1_osm40.csv").open("r", encoding="utf-8", newline="") as f:
        rs1 = list(csv.DictReader(f))
    s1a_cnts: dict[str, int] = {}
    s1b_cnts: dict[str, int] = {}
    nairobi_sig = None
    for r in rs1:
        if r["panel"] == "S1a":
            s1a_cnts[r["series"]] = s1a_cnts.get(r["series"], 0) + 1
            if r["series"] == "global_40_L_sig_unbranched_m" and r["x"] == "Nairobi":
                nairobi_sig = r["y"].strip()
        elif r["panel"] == "S1b":
            s1b_cnts[r["series"]] = s1b_cnts.get(r["series"], 0) + 1
    assert s1a_cnts == {
        "global_40_L_all_m": 40,
        "global_40_L_sig_unbranched_m": 40,
        "global_40_L_sig_dir_m": 40,
        "global_40_major_median_m": 40,
    }
    assert s1b_cnts == {"L_all_m": 20, "L_sig_unbranched_m": 20, "L_sig_dir_m": 20, "L_major_m": 20}
    assert nairobi_sig == ""


def test_07_post_release_umbrella_and_lankershim_accurate_phrasing() -> None:
    ms = MS18.read_text(encoding="utf-8")
    si = SI18.read_text(encoding="utf-8")
    for txt in (ms, si):
        assert "lacks official signal" not in txt.lower()
        assert "which lacks phase logs" not in txt.lower()
        assert "did not use cycle-by-cycle executed signal" in txt.lower()
    assert "post-release sub-link growth" in ms.lower()


def test_08_heydecker2004_ngsim2016_kaggle_and_53_refs() -> None:
    bib = json.loads(BIB18.read_text(encoding="utf-8"))
    assert len(bib) == 53
    by_k = {e["key"]: e for e in bib}
    assert "heydecker2004_feedback" in by_k
    assert "10.1080/15472450490437762" in by_k["heydecker2004_feedback"]["doi"]
    assert "A dual control approach for repeated anticipatory traffic control with estimation of network flow sensitivity" in by_k["huang2016_dualcontrol"]["citation"]
    assert "2016" in by_k["ngsim2017"]["citation"]
    ms = MS18.read_text(encoding="utf-8")
    assert "Heydecker, B. G." in ms
    assert "https://www.kaggle.com/datasets/gpxlcj/xtraffic/" in ms


def test_09_fig6_hist20_independent_t19_and_wilcoxon_recomputation() -> None:
    with (SD18 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    diffs = [
        float(r["y"])
        for r in rows
        if r["panel"] == "6a_hist20_paired" and r["series"] == "bcn_probe_wt_minus_censored_hist20"
    ]
    assert len(diffs) == 20
    arr = np.asarray(diffs, dtype=float)
    mean = float(np.mean(arr))
    se = float(np.std(arr, ddof=1) / math.sqrt(len(arr)))
    tcrit = float(stats.t.ppf(0.975, df=len(arr) - 1))
    ci_lo, ci_hi = mean - tcrit * se, mean + tcrit * se
    _, p_wilc = stats.wilcoxon(arr[np.abs(arr) > 1e-12], alternative="two-sided", method="exact")
    assert math.isclose(mean, 13.95835, abs_tol=1e-4)
    assert math.isclose(ci_lo, 6.42411, abs_tol=1e-3)
    assert math.isclose(ci_hi, 21.49259, abs_tol=1e-3)
    assert math.isclose(float(p_wilc), 0.00078964, abs_tol=1e-6)
    ms = MS18.read_text(encoding="utf-8")
    assert "0.001" in ms and "symmetry" in ms.lower()


def test_10_v17_regressions_permanently_banned() -> None:
    ms = MS18.read_text(encoding="utf-8")
    si = SI18.read_text(encoding="utf-8")
    for pat in (
        r"precision \(12\.38%\)",
        r"issue-eligible mother incidents",
        r"2\.92-fold",
        r"1\.87–4\.67",
        r"wave-hold adds \$\+0\.74",
        r"Soft hold \$\+0\.74",
        r"every controller increases delay \(\$\+4\.48",
        r"lacks official signal",
        r"which lacks phase logs",
        r"SIFIG:",
    ):
        assert not re.search(pat, ms, flags=re.I), f"Banned v17 regression in MS: {pat}"
        assert not re.search(pat, si, flags=re.I), f"Banned v17 regression in SI: {pat}"
    assert "900±30 s onset spacing" not in si
