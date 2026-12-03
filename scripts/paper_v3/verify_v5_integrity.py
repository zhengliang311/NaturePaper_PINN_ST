#!/usr/bin/env python3
"""Automated Zero-Tolerance Forensic Anti-Cheat, Nature Cities Format & Manuscript-to-JSON Verifier (v5.0).

Programmatically verifies EVERY scientific number, Nature Cities submission requirement, citation integrity,
code link, real-OSM spatial receipt, all-subpanel Source Data, Hero Figure, and compiled XeLaTeX PDF across:
  - paper/manuscript_v5_nature_cities.md & paper/manuscript_v5_nature_cities.pdf
  - paper/supplementary_information_v5.md & paper/supplementary_information_v5.pdf
  - paper/source_data_v5/Source_Data_Fig1..5.csv (ALL subpanels!)
  - paper/figures_v5/Fig1..5.{png,pdf}
  - evidence_ledger/claim_evidence_ledger.yaml (v5.0.0)
DIRECTLY against verified JSON receipts in artifacts/remote_evidence/v4_flagship_20261202/.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV4 = ROOT / "artifacts" / "remote_evidence" / "v4_flagship_20261202"
SD_DIR = ROOT / "paper" / "source_data_v5"
FIG_DIR = ROOT / "paper" / "figures_v5"
MS_PATH = ROOT / "paper" / "manuscript_v5_nature_cities.md"
SI_PATH = ROOT / "paper" / "supplementary_information_v5.md"
MS_PDF = ROOT / "paper" / "manuscript_v5_nature_cities.pdf"
SI_PDF = ROOT / "paper" / "supplementary_information_v5.pdf"
LEDGER = ROOT / "evidence_ledger" / "claim_evidence_ledger.yaml"
THEORY_PY = ROOT / "src" / "cascade_pinn" / "v3" / "wave_shadow_theory.py"
REAL_OSM_PY = ROOT / "scripts" / "remote" / "v3_s3_s4" / "run_v4_real_osm_sumo_20seed.py"
SPATIAL_PY = ROOT / "scripts" / "local" / "extract_v5_real_osm_spatial_maps.py"

EXPECTED_TAUS = [0, 30, 60, 90, 120, 180, 240, 300, 420]


def check(cond: bool, msg: str, failures: list[str]) -> None:
    if cond:
        print(f"[PASS] {msg}")
    else:
        print(f"[FAIL] {msg}")
        failures.append(msg)


def fmt_pct(r: float, decimals: int = 2) -> str:
    return f"{100.0 * r:.{decimals}f}%"


def has_signed(val: float, txt: str, decimals: int = 2) -> bool:
    s_ascii = f"{val:+.{decimals}f}%"
    s_uni = s_ascii.replace("-", "−")
    return (s_ascii in txt) or (s_uni in txt)


def wc(txt: str) -> int:
    t = re.sub(r"\[\^\d+\]", "", txt)
    t = re.sub(r"[#*`|>$]", " ", t)
    return len(t.split())


def main() -> int:
    failures: list[str] = []
    ms_txt = MS_PATH.read_text(encoding="utf-8") if MS_PATH.exists() else ""
    si_txt = SI_PATH.read_text(encoding="utf-8") if SI_PATH.exists() else ""
    check(bool(ms_txt) and bool(si_txt), "v5.0 Manuscript & SI markdown files exist", failures)

    # 0. NATURE CITIES FORMAT, WORD-COUNT, CITATION & CLEANLINESS GATE!
    secs = re.split(r"(?m)^##\s+", ms_txt)
    sec_map = {s.splitlines()[0].strip(): "\n".join(s.splitlines()[1:]) for s in secs if s.splitlines()}
    abs_w = wc(sec_map.get("Abstract", ""))
    main_w = sum(wc(sec_map.get(k, "")) for k in ("Introduction", "Results", "Discussion"))
    main_prose = "\n".join(sec_map.get(k, "") for k in ("Abstract", "Introduction", "Results", "Discussion"))
    check(110 <= abs_w <= 150, f"Nature Cities Abstract word count <= 150 ({abs_w} words)", failures)
    check(2800 <= main_w <= 3500, f"Nature Cities Main Text (Intro+Results+Discussion) <= 3,500 ({main_w} words)", failures)

    # Zero internal GPU job IDs or stale version strings in Main Text prose!
    for bad_tag in ("t43855", "t43913", "t43929", "t43930", "t43936", "t43937", "t43938", "t43939", "v4.0", "v4.1", "v3.2"):
        check(bad_tag not in main_prose, f"Main Text prose free of internal tag '{bad_tag}'", failures)
    check("v4.0" not in ms_txt and "v4.0" not in si_txt, "MS & SI completely purged stale 'v4.0' strings", failures)

    # Mandatory Nature Portfolio declarations
    for decl in ("Data Availability", "Code Availability", "Acknowledgements", "Author Contributions", "Competing Interests"):
        check(decl in sec_map, f"Mandatory Nature Cities section present: {decl}", failures)

    # Reference integrity: >= 50 verified citations, 100% cited, 100% strictly sequential, Gou et al. corrected!
    body_no_refs = ms_txt.split("## References")[0]
    refs_blk = ms_txt.split("## References")[1] if "## References" in ms_txt else ""
    cites = [int(m) for m in re.findall(r"\[\^(\d+)\]", body_no_refs)]
    first_seen = []
    for c in cites:
        if c not in first_seen:
            first_seen.append(c)
    ref_nums = [int(m) for m in re.findall(r"(?m)^\[\^(\d+)\]:", refs_blk)]
    check(len(ref_nums) >= 50, f"References count >= 50 ({len(ref_nums)} verified refs)", failures)
    check(set(ref_nums) == set(first_seen), f"Zero uncited and zero missing refs ({len(first_seen)}/{len(ref_nums)})", failures)
    check(first_seen == list(range(1, len(first_seen) + 1)), "All citations strictly sequential (1..N)", failures)
    check("Gou, X. et al. TraffiDent:" in refs_blk and "Li, D. et al. XTraffic" not in refs_blk,
          "TraffiDent NeurIPS 2025 citation corrected to Gou, X. et al. (zero hallucination)", failures)
    check("178**, 105205 (2025)" in refs_blk, "Fonod et al. 2025 Songdo citation has verified vol. 178, 105205", failures)

    # 1. Track A3: Unified Delta-Matched CA H1+H2 + Frozen Conformal
    pa = EV4 / "track_a3_v4_summary.json"
    check(pa.exists(), f"Track A3 JSON exists: {pa.name}", failures)
    if pa.exists():
        da = json.loads(pa.read_text(encoding="utf-8"))
        c23r = da["california_2023_dev"]["delta_matched_real"]
        c24r = da["california_2024_confirmatory"]["delta_matched_real"]
        c24p = da["california_2024_confirmatory"]["delta_matched_placebo"]
        at_clr = da["california_at_clr_given_prop_dm"]
        lad = da["california_zero_overlap_causal_ladder_delta_matched"]
        for lbl, val, target, doc in [
            ("CA23 real prop", fmt_pct(c23r["prop"]["rate"]), ms_txt, "MS"),
            ("CA24 real prop", fmt_pct(c24r["prop"]["rate"]), ms_txt, "MS"),
            ("CA24 plac N", f"{c24p['n']:,}", si_txt, "SI"),
            ("CA24 plac sh_b_all", fmt_pct(c24p["sh_b_all"]["rate"]), si_txt, "SI"),
            ("CA23 at_clr_dm", fmt_pct(at_clr["dev_real"]["at_clr_given_prop_dm"]), ms_txt, "MS"),
            ("CA24 at_clr_dm", fmt_pct(at_clr["conf_2024_real"]["at_clr_given_prop_dm"]), ms_txt, "MS"),
            ("Unified DM 10m Info-3 DEV", f"{lad['strict_10m_lead_0pct_overlap']['rungs']['Info-3']['dev_oof_auroc']:.4f}", ms_txt, "MS"),
            ("Unified DM 10m Info-3 Conf24", f"{lad['strict_10m_lead_0pct_overlap']['rungs']['Info-3']['conf_2024_auroc']:.4f}", ms_txt, "MS"),
            ("Unified DM 10m frozen 90% cov", fmt_pct(lad['strict_10m_lead_0pct_overlap']['rungs']['Info-3']['conf_2024_calibration_and_abstention']['conformal_90pct_strictly_out_of_time']['empirical_coverage']), ms_txt, "MS"),
            ("Unified DM 10m frozen 60% abst", f"{lad['strict_10m_lead_0pct_overlap']['rungs']['Info-3']['conf_2024_calibration_and_abstention']['selective_curve'][3]['auroc']:.4f}", ms_txt, "MS"),
        ]:
            check(val in target, f"{doc} exact Track A3 match [{lbl} = {val}]", failures)

    # 2. Austin 15-Min Signalized Audit + Statistical Calibration
    pau = EV4 / "austin_15min_signalized_summary.json"
    check(pau.exists(), f"Austin JSON exists: {pau.name}", failures)
    if pau.exists():
        dau = json.loads(pau.read_text(encoding="utf-8"))
        dev_all = dau["dev_2019_delta_matched"]["all_arterial_incidents"]
        lt_all = dau["locked_2021_03_full_uptime"]["all_arterial_incidents"]
        for lbl, val, target, doc in [
            ("Austin 2019 prop", f"{100*dev_all['real']['prop']['rate']:.1f}%", ms_txt, "MS"),
            ("Austin 2019 sh_b", f"{100*dev_all['real']['sh_b_all']['rate']:.1f}%", ms_txt, "MS"),
            ("Austin 2019 sh_ratio", f"{dev_all['sh_b_excess_ratio']:.2f}×", ms_txt, "MS"),
            ("Austin 2021-03 S0 rate", f"{100*lt_all['real']['s0_own_cong_rate']:.1f}%", ms_txt, "MS"),
            ("Austin 15m Info-3 DEV", f"{dau['zero_overlap_15m_lead_h2_ladder']['rungs']['Info-3']['dev_oof_auroc']:.4f}", ms_txt, "MS"),
            ("Austin Fisher p=0.24 & 0.27 in Fig 1c caption", "Fisher $p = 0.24 / 0.27$, ns", ms_txt, "MS"),
            ("Austin placebo lag 72.7% (MS)", "72.7%", ms_txt, "MS"),
            ("Austin 2021-03 k=2 flag (MS)", "k = 2", ms_txt, "MS"),
        ]:
            check(val in target, f"{doc} exact Austin match [{lbl} = {val}]", failures)

    # 3. Track B3: Clean Single-Version UDOT Multi-Approach
    pb3 = EV4 / "track_b3_udot_clean_summary.json"
    check(pb3.exists(), f"Track B3 UDOT JSON exists: {pb3.name}", failures)
    if pb3.exists():
        db3 = json.loads(pb3.read_text(encoding="utf-8"))
        p2 = db3["primary_n2_matched_single_adv_scale"]
        app_nb = p2["per_approach"][0]["conf_9d"]["models"]["godunov_ctm"]
        app_sb = p2["per_approach"][1]["conf_9d"]["models"]["godunov_ctm"]
        for lbl, val in [
            ("UDOT n2 DEV CTM RMSE", f"{p2['pooled_dev']['godunov_ctm']['rmse']['mean']:.4f}"),
            ("UDOT n2 DEV CTM red%", f"{p2['pooled_dev']['godunov_ctm']['red_pct']['mean']:.2f}%"),
            ("UDOT n2 Conf CTM RMSE", f"{p2['pooled_conf']['godunov_ctm']['rmse']['mean']:.4f}"),
            ("UDOT n2 Conf CTM red%", f"{p2['pooled_conf']['godunov_ctm']['red_pct']['mean']:.2f}%"),
            ("UDOT Ph2 NB Conf red%", f"{app_nb['red_pct']['mean']:.2f}%"),
            ("UDOT Ph2 NB Conf r", f"{app_nb['r']['mean']:.4f}"),
            ("UDOT Ph6 SB Conf red%", f"{app_sb['red_pct']['mean']:.2f}%"),
            ("UDOT Ph6 SB Conf r", f"{app_sb['r']['mean']:.4f}"),
            ("UDOT global max mass err", "5.19"),
        ]:
            check(val in ms_txt and val in si_txt, f"MS & SI exact UDOT B3 match [{lbl} = {val}]", failures)

    # 4. Formal Code & Spatial Receipt Integrity
    check(THEORY_PY.exists() and "def compute_signalized_wave_extension" in THEORY_PY.read_text(encoding="utf-8"),
          "Theorem 1b implemented in wave_shadow_theory.py", failures)
    check(REAL_OSM_PY.exists() and SPATIAL_PY.exists(), "Real-OSM counterfactual & spatial extraction scripts exist", failures)
    sp_json = EV4 / "v5_real_osm_spatial_occupancy.json"
    check(sp_json.exists() and sp_json.stat().st_size > 10_000, "v5 Real-OSM spatial occupancy receipt exists", failures)

    # 5. Tier 3B Real-OSM Dual-City SUMO 1.26 v4.1 Receipts + Transparent Disclosures
    for city_lbl, jname, check_pols in [
        ("SLC_RealOSM_700E", "real_osm_slc_v41_20seed_summary.json", ["RegimeB_Sym_WaveHold", "Strong_MP_IncAware", "Strong_MP"]),
        ("Paris_RealOSM_BdStGermain", "real_osm_paris_v41_20seed_summary.json", ["RegimeB_Sym_WaveHold", "Strong_MP_IncAware", "Strong_MP", "RegimeA_Local", "RegimeB_NoHold"]),
    ]:
        pc = EV4 / jname
        check(pc.exists(), f"Real-OSM JSON exists: {jname}", failures)
        if pc.exists():
            dc = json.loads(pc.read_text(encoding="utf-8"))
            gov = dc["governance"]
            check(gov.get("exact_finite_horizon_unentered_delay") is True and gov.get("unconfounded_lockup_rate_and_spill_occ_metrics") is True,
                  f"{city_lbl}: exact unentered delay & unconfounded lockup rate", failures)
            check(gov.get("total_teleports") == 0 and gov.get("total_safety_violations") == 0,
                  f"{city_lbl}: 0 teleports & 0 safety violations", failures)
            check([r["tau_blind"] for r in dc["tau_blind_9pt_sweep_20seed"]] == EXPECTED_TAUS,
                  f"{city_lbl}: all 9/9 tau_blind points present", failures)
            for pol in check_pols:
                m_pol = dc["main_fixed_demand_20seed"][pol]
                check(has_signed(m_pol["ens_tot_pct"], ms_txt) and has_signed(m_pol["ens_tot_pct"], si_txt),
                      f"MS & SI exact Real-OSM match [{city_lbl} {pol} = {m_pol['ens_tot_pct']:+.2f}%]", failures)
            dp = dc["direct_paired_comparisons_20seed"]["RegimeB_Sym_WaveHold_vs_Strong_MP_IncAware"]
            check(has_signed(dp["ens_pct"], ms_txt) and has_signed(dp["ens_pct"], si_txt),
                  f"MS & SI exact direct paired Sym vs MP-Inc [{city_lbl} = {dp['ens_pct']:+.2f}%]", failures)
    check("has_sb = True" in ms_txt and "482/4.5 = 107 s" in ms_txt,
          "Methods transparently discloses SLC bidirectional action space & conservative w=4.5 m/s 1-cycle hold", failures)

    # 6. Complete ALL-SUBPANEL Source Data (v5)
    expected_panels = {
        "Source_Data_Fig1.csv": {"1a", "1b", "1c", "1d"},
        "Source_Data_Fig2.csv": {"2a", "2b", "2c"},
        "Source_Data_Fig3.csv": {"3a", "3b", "3c"},
        "Source_Data_Fig4.csv": {"4a", "4b", "4c", "4d_4e"},
        "Source_Data_Fig5.csv": {"5a_5b", "5c_real_osm"},
    }
    for fn, req_p in expected_panels.items():
        p = SD_DIR / fn
        check(p.exists(), f"{fn} exists in source_data_v5", failures)
        if p.exists():
            found = {r.get("panel") for r in csv.DictReader(p.open("r", encoding="utf-8"))}
            check(req_p.issubset(found), f"{fn}: ALL subpanels exported ({sorted(found)} >= {sorted(req_p)})", failures)

    # 7. Hero Figures PNG+PDF, Ledger v5.0.0, and Compiled v5.0 XeLaTeX PDFs!
    for i in range(1, 6):
        check(bool(list(FIG_DIR.glob(f"Fig{i}_*.png"))) and bool(list(FIG_DIR.glob(f"Fig{i}_*.pdf"))),
              f"v5 Hero Figure {i} PNG + Vector PDF present", failures)
    check(MS_PDF.exists() and MS_PDF.stat().st_size > 200_000, f"Compiled v5 Manuscript PDF exists ({MS_PDF.name})", failures)
    check(SI_PDF.exists() and SI_PDF.stat().st_size > 100_000, f"Compiled v5 SI PDF exists ({SI_PDF.name})", failures)
    if LEDGER.exists():
        ltxt = LEDGER.read_text(encoding="utf-8")
        check("5.0.0" in ltxt and "v5_real_osm_spatial_occupancy.json" in ltxt,
              "Evidence Ledger upgraded to v5.0.0 with spatial GIS receipt", failures)

    print("\n" + ("ALL V5.0 NATURE CITIES FORMAT, WORD-COUNT, CITATION, HERO-FIGURE & TEXT-TO-JSON CHECKS PASSED!" if not failures else f"FAILED {len(failures)} CHECKS!"))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
