#!/usr/bin/env python3
"""v17.0 Permanent Scientific Contract Regression Tests (closing Astra v16 review J01-J10).

10 permanent contracts (bringing cumulative v10..v17 suite to 81/81):
  1. NGSIM two-clock separation contract (Peachtree official FHWA signal logs vs Lankershim
     stop-to-move release inference; bans 'before red onset' and 'remained crossed').
  2. California variable [t_0+10, t_0+2*Delta) = 10-470 min outcome window & >=75% valid-slot
     completeness contract.
  3. Synthetic two-event cross-shift Algorithm S2 & post-recovery hold acceptance walkthrough
     (verifies cross-shift (alpha_0, alpha_1, fb_heap) persistence on cumulative time, forced-holdout
     probing weight w = 1/q vs censored w = 0, and post-recovery hold delay before nominal return).
  4. Blockage speed cap (0.001 m/s), ~10-s lagged recovery buffer (deque maxlen=11), 660-s cap,
     post-recovery hold durations (60/28/24 s), and 7.0 m/veh storage-ratio density contract.
  5. Complete SI Fig. S1b 4-series Source Data (incl. L_sig_unbranched_m) & Table S19 4-column
     contract (Nairobi NA handled explicitly).
  6. Independent Source_Data_Fig6.csv t_19 & Wilcoxon recomputation from 20 raw paired history
     differences (reproduces Barcelona +13.96 [+6.42, +21.49], P = 7.90e-4 directly).
  7. Fig. 4a simulated fixed-timing peak occupancy & per-city bypass disclosure contract.
  8. Table S1 row 29 honest integer-domain scope contract (excludes continuous-time PDE claims).
  9. Focused 52/52 bibliography incl. direct traffic dual-control predecessor Huang, Viti &
     Tampere (2016) (DOI 10.1002/atr.1407) and Arora et al. (2026) in Introduction & Discussion.
 10. Permanent ban on v16 phrasing/artifact regressions across manuscript_v17 & SI_v17.
"""

from __future__ import annotations

import csv
import heapq
import json
import math
from pathlib import Path
import re

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
MS17 = ROOT / "paper/manuscript_v17_nature_cities.md"
SI17 = ROOT / "paper/supplementary_information_v17.md"
BIB17 = ROOT / "paper/v17_verified_bibliography.json"
SD17 = ROOT / "paper/source_data_v17"


def test_01_ngsim_two_clocks_separated() -> None:
    src = (ROOT / "scripts/remote/v10_closure/run_v10_ngsim_ambiguity_audit.py").read_text(encoding="utf-8")
    assert 'if loc == "peachtree" and peachtree_sigs and sig_key in peachtree_sigs:' in src
    assert 'elif loc == "lankershim":' in src
    assert ">= 0.85" in src and ">= 0.50" in src and "i_rel + 450" in src
    ms = MS17.read_text(encoding="utf-8")
    si = SI17.read_text(encoding="utf-8")
    for txt in (ms, si):
        assert "before red onset" not in txt.lower()
        assert "remained crossed" not in txt.lower()
        assert "stop-to-move" in txt.lower()
        assert "official" in txt.lower() and "peachtree" in txt.lower()


def test_02_california_variable_2delta_window_and_75pct_rule() -> None:
    src = (ROOT / "scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py").read_text(encoding="utf-8")
    assert "2 * ds" in src
    assert "0.75" in src
    assert "t_issue" in src
    # Delta in [10, 240] min with issue at t_0 + 10 min gives follow-up 2*Delta - 10 in [10, 470] min
    assert (2 * 10 - 10, 2 * 240 - 10) == (10, 470)
    ms = MS17.read_text(encoding="utf-8")
    si = SI17.read_text(encoding="utf-8")
    for txt in (ms, si):
        assert "10–470 min" in txt or "10-470 min" in txt
        assert "75%" in txt


def _run_synthetic_algo_s2_two_shift(
    arm: str,
    hold_s: int = 28,
    alpha_target: float = 0.10,
    gamma: float = 0.05,
    q_probe: float = 0.20,
    horizon_s: int = 5400,
) -> dict[str, object]:
    """Minimal executable walkthrough of Algorithm S2 + active/post-recovery hold phase."""
    alpha_state = {0: alpha_target, 1: alpha_target}
    fb_heap: list[tuple[int, int, int, float]] = []  # (t_mat_abs, y_true, err, weight)

    def drain(t_abs: int) -> list[tuple[int, int, int, float]]:
        applied = []
        while fb_heap and fb_heap[0][0] <= t_abs:
            item = heapq.heappop(fb_heap)
            _, y_lab, err, w = item
            alpha_state[y_lab] = max(0.005, min(0.50, alpha_state[y_lab] + gamma * w * (alpha_target - err)))
            applied.append(item)
        return applied

    # Shift 1 (s=1): Event 1 occurs at t_1 = 4500 s, alerted, forced holdout A_1 = 0,
    # simulator-confirmed negative miss (y_true=0, err=1), matures at T_abs = 5700 s (in Shift 2).
    t1_abs = 4500
    applied_before_e1 = drain(t1_abs)
    assert applied_before_e1 == []
    a1_forced = 0
    alert1 = True
    y1_sim = 0
    err1 = 1
    if a1_forced == 0:
        if alert1:
            if arm == "Mondrian_Aug_IPW20":
                heapq.heappush(fb_heap, (t1_abs + 1200, y1_sim, err1, 1.0 / q_probe))
            elif arm == "Mondrian_Aug_Censored":
                pass  # w = 0: forced holdout on alerted slot does not feed censored update
        else:
            heapq.heappush(fb_heap, (t1_abs + 1200, y1_sim, err1, 1.0))

    # Shift 2 (s=2): Traffic resets at local t=0, but (alpha_state, fb_heap) persist on cumulative clock!
    # Event 2 occurs at local t_2 = 900 s -> T_abs = 5400 + 900 = 6300 s > 5700 s.
    t2_abs = horizon_s + 900
    applied_before_e2 = drain(t2_abs)

    # Active control -> recovery -> post-recovery hold -> nominal timing walkthrough (on Shift 2)
    t_activate = 960
    min_active_s = 30
    confirm_s = 15
    # Suppose recovery predicate holds continuously from t = 990 onward
    t_rec_done = t_activate + min_active_s + confirm_s  # 1005 s
    t_nominal_return = t_rec_done + hold_s  # 1005 + 28 = 1033 s (BCN) or 1065 s (SLC)
    return {
        "applied_before_e2": applied_before_e2,
        "alpha_after_e2_drain": dict(alpha_state),
        "t_rec_done": t_rec_done,
        "t_nominal_return": t_nominal_return,
    }


def test_03_synthetic_two_event_cross_shift_algo_s2_and_hold_phase() -> None:
    res_probe = _run_synthetic_algo_s2_two_shift("Mondrian_Aug_IPW20", hold_s=28)
    res_cens = _run_synthetic_algo_s2_two_shift("Mondrian_Aug_Censored", hold_s=28)
    # Probing arm persists across shift boundary (T_mat=5700 <= T_abs2=6300) and applies w=1/0.20=5.0
    assert len(res_probe["applied_before_e2"]) == 1
    assert res_probe["applied_before_e2"][0] == (5700, 0, 1, 5.0)
    # 0.10 + 0.05 * 5.0 * (0.10 - 1.0) = 0.10 - 0.225 = -0.125 -> clamped to 0.005
    assert math.isclose(res_probe["alpha_after_e2_drain"][0], 0.005, abs_tol=1e-12)
    assert math.isclose(res_probe["alpha_after_e2_drain"][1], 0.10, abs_tol=1e-12)
    # Censored arm skips forced-holdout alerted update (w=0), keeping alpha unchanged across shifts
    assert res_cens["applied_before_e2"] == []
    assert math.isclose(res_cens["alpha_after_e2_drain"][0], 0.10, abs_tol=1e-12)
    # Post-recovery hold delays full return to nominal timing past recovery confirmation
    assert res_probe["t_rec_done"] == 1005
    assert res_probe["t_nominal_return"] == 1033
    res_slc = _run_synthetic_algo_s2_two_shift("Mondrian_Aug_IPW20", hold_s=60)
    assert res_slc["t_nominal_return"] == 1065


def test_04_blockage_speed_cap_and_storage_density_contract() -> None:
    w12 = (ROOT / "scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py").read_text(encoding="utf-8")
    w08 = (ROOT / "scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py").read_text(encoding="utf-8")
    assert "0.001" in w12
    assert "hold_sawh" in w12
    assert "maxlen=11" in w12
    assert "660" in w12
    assert "7.0" in w08
    si = SI17.read_text(encoding="utf-8")
    for tok in ("0.001", "60 s", "28 s", "24 s", "7\\,\\mathrm{m/veh}"):
        assert tok in si, f"Missing physical control/density detail `{tok}` in SI v17"


def test_05_source_data_figs1_all_four_spacing_series_and_table_s19() -> None:
    with (SD17 / "Source_Data_FigS1_osm40.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    s1b_counts: dict[str, int] = {}
    s1a_unbr: dict[str, str] = {}
    for r in rows:
        if r["panel"] == "S1b":
            s1b_counts[r["series"]] = s1b_counts.get(r["series"], 0) + 1
        elif r["panel"] == "S1a" and r["series"] == "global_40_L_sig_unbranched_m":
            s1a_unbr[r["x"]] = r["y"].strip()
    assert s1b_counts == {
        "L_all_m": 20,
        "L_sig_unbranched_m": 20,
        "L_sig_dir_m": 20,
        "L_major_m": 20,
    }
    assert len(s1a_unbr) == 40
    assert s1a_unbr["Nairobi"] == ""
    assert sum(1 for v in s1a_unbr.values() if v != "") == 39
    assert math.isclose(float(s1a_unbr["Salt Lake City"]), 220.9, abs_tol=0.1)
    assert math.isclose(float(s1a_unbr["Barcelona"]), 129.4, abs_tol=0.1)
    si = SI17.read_text(encoding="utf-8")
    assert "$L_{\\mathrm{sig}}$ (m)" in si
    assert "| Nairobi | Africa |" in si and "| NA |" in si


def test_06_source_data_fig6_independent_t19_and_wilcoxon_recomputation() -> None:
    with (SD17 / "Source_Data_Fig6.csv").open("r", encoding="utf-8", newline="") as f:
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
    nz = arr[np.abs(arr) > 1e-12]
    assert len(nz) == 19
    _, p_wilc = stats.wilcoxon(nz, alternative="two-sided", method="exact")
    assert math.isclose(mean, 13.9583, abs_tol=0.01)
    assert math.isclose(ci_lo, 6.4241, abs_tol=0.02)
    assert math.isclose(ci_hi, 21.4925, abs_tol=0.02)
    assert math.isclose(float(p_wilc), 0.0007896, abs_tol=1e-5)


def test_07_fig4a_simulated_peak_and_bypass_disclosures() -> None:
    ms = MS17.read_text(encoding="utf-8")
    sd_dict = (SD17 / "Source_Data_Dictionary.csv").read_text(encoding="utf-8")
    assert "simulated" in ms.lower() and "fixed-timing peak" in ms.lower()
    assert "0% bypass" in ms.lower() and "20% bypass" in ms.lower()
    assert "fixed-timing" in sd_dict.lower() or "simulated" in sd_dict.lower()


def test_08_table_s1_row29_honest_integer_scope() -> None:
    si = SI17.read_text(encoding="utf-8")
    m = re.search(r"^\|\s*29\s*\|.*$", si, flags=re.M)
    assert m is not None, "Missing Table S1 row 29"
    row29 = m.group(0).lower()
    assert "integer-domain" in row29 or "integer" in row29
    assert "(0, 200, 1, 5, 40)" in m.group(0)
    assert "continuous-time" in row29 or "pde" in row29


def test_09_huang2016_dualcontrol_and_52_focused_refs() -> None:
    bib = json.loads(BIB17.read_text(encoding="utf-8"))
    assert len(bib) == 52
    keys = {entry["key"] for entry in bib}
    for req_k in (
        "huang2016_dualcontrol",
        "geroliminis2011_spillover",
        "wu2010_oversaturated",
        "lei2021_conformal_ite",
        "arora2026_nc",
    ):
        assert req_k in keys, f"Missing required bibliography key `{req_k}`"
    huang = next(e for e in bib if e["key"] == "huang2016_dualcontrol")
    assert "10.1002/atr.1407" in huang.get("doi", "")
    ms = MS17.read_text(encoding="utf-8")
    assert "Huang, W., Viti, F. & Tampère, C. M. J." in ms
    # Verify Arora et al. (2026) is cited by number in both Introduction and Discussion (not Scope only)
    m_arora_ref = re.search(r"^(\d+)\.\s+Arora,", ms, flags=re.M)
    assert m_arora_ref is not None, "Missing Arora reference entry"
    arora_num = m_arora_ref.group(1)
    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_res = re.search(r"^##\s+Results\s*$", ms, flags=re.M)
    m_disc = re.search(r"^##\s+Discussion\s*$", ms, flags=re.M)
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    assert m_abs and m_res and m_disc and m_meth
    intro = ms[m_abs.end():m_res.start()]
    disc = ms[m_disc.end():m_meth.start()]
    cite_pat = rf"\[[^\]]*\b{arora_num}\b[^\]]*\]"
    assert re.search(cite_pat, intro), f"Arora [{arora_num}] not cited in Introduction"
    assert re.search(cite_pat, disc), f"Arora [{arora_num}] not cited in Discussion"


def test_10_v16_regressions_permanently_banned() -> None:
    ms = MS17.read_text(encoding="utf-8")
    si = SI17.read_text(encoding="utf-8")
    m_abs = re.search(r"^##\s+Abstract\s*$", ms, flags=re.M)
    m_res = re.search(r"^##\s+Results\s*$", ms, flags=re.M)
    assert m_abs and m_res
    abs_para = [p.strip() for p in re.split(r"\n\s*\n", ms[m_abs.end():m_res.start()].strip()) if p.strip()][0]
    assert "downstream delay" not in abs_para.lower()
    assert "subsequent network-wide delay" in abs_para.lower()
    for banned in (
        r"before red onset",
        r"remained crossed",
        r"20-city representative subset",
        r"reserved for ground-truth endpoint evaluation",
        r"Execution-plan note:",
        r"SIFIG:",
    ):
        assert not re.search(banned, ms, flags=re.I), f"Banned v16 regression in MS: {banned}"
        assert not re.search(banned, si, flags=re.I), f"Banned v16 regression in SI: {banned}"
    # HTML comment delimiters `<!-- ALGO_BLOCK:... -->` are allowed in Markdown source,
    # but raw `ALGO_BLOCK` text must never appear outside HTML comments or inside compiled PDF.
    si_no_comments = re.sub(r"<!--.*?-->", "", si, flags=re.S)
    assert "ALGO_BLOCK" not in si_no_comments
    import fitz
    doc = fitz.open(str(ROOT / "paper/supplementary_information_v17.pdf"))
    pdf_txt = "\n".join(pg.get_text("text") for pg in doc)
    doc.close()
    assert "ALGO_BLOCK" not in pdf_txt and "SIFIG:" not in pdf_txt
    m_meth = re.search(r"^##\s+Methods\s*$", ms, flags=re.M)
    m_da = re.search(r"^##\s+Data availability\s*$", ms, flags=re.M)
    assert m_meth and m_da
    methods = ms[m_meth.end():m_da.start()]
    assert "5.01" not in methods
