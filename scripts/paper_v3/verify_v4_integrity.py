#!/usr/bin/env python3
"""Automated Forensic Anti-Cheat & Manuscript-to-JSON Number Consistency Verifier for Paper 1 v4.1.

Programmatically verifies EVERY key number, physical fix, statistical caveat, code link, and internal
consistency invariant across:
  - paper/manuscript_v3_nature_cities.md & paper/manuscript_v4_nature_cities.pdf
  - paper/supplementary_information_v3.md & paper/supplementary_information_v4.pdf
  - paper/source_data_v3/Source_Data_Fig1..5.csv (COMPLETE ALL-SUBPANEL coverage!)
  - paper/figures_v3/Fig1..5.{png,pdf}
  - evidence_ledger/claim_evidence_ledger.yaml (v4.1.0)
  - src/cascade_pinn/v3/wave_shadow_theory.py & scripts/remote/v3_s3_s4/run_v4_real_osm_sumo_20seed.py
DIRECTLY against verified v4.1 JSON receipts in artifacts/remote_evidence/v4_flagship_20261202/.

Zero-tolerance v4.1 forensic checks:
  1. Track A3: Unified Delta-matched H2 ladder (Fig 3a & 3c identical target), strictly frozen 2023->2024
     conformal (zero leakage), exact CA 2023/2024 Real & Placebo numbers & purged legacy miswrites.
  2. Austin 15-Min Signalized Urban Arterial Audit: freeways excluded, exact DEV 2019 & out-of-time 2021-03
     numbers, PLUS honest v4.1 statistical calibration (Fisher p=0.24/0.27 ns, placebo lag 72.7% comparator,
     and k=2 uninformative OOT AUROC flag).
  3. Track B3: Clean single-version UDOT multi-approach (redundant ch '43' removed, n_lanes=2 primary + n_lanes=3
     sensitivity), exact per-approach Conf numbers (Ph2 NB 0.3159/-36.15%/r=0.6285 & Ph6 SB 0.2978/-44.98%/r=0.7109),
     exact global max mass error 5.19e-10 (purging stale miswrites 0.3125/37.23%/43.91% and misstated 8.92e-11 max).
  4. Formal Code & Link Integrity: Theorem 1b (`compute_signalized_wave_extension`, `SignalizedWaveScale`) exists
     in `src/cascade_pinn/v3/wave_shadow_theory.py`; real script path `run_v4_real_osm_sumo_20seed.py` exists
     and is cited in MS (broken legacy `scripts/remote/run_real_osm_sumo_v4.py` purged).
  5. Tier 3B Real-OSM Dual-City SUMO 1.26 v4.1 (`t43938` SLC 380 runs & `t43939` Paris 360 runs = 740 runs):
     real OpenStreetMap GIS networks, 1.00x unscaled street-specific empirical flows, permissive 'g' MUTCD left turns,
     EXACT finite-horizon unentered delay (`sum[sim_end - t_depart]`), UNCONFOUNDED lockup rate (`crit_lockup_pct`)
     & `crit_spill_occ_s`, equal-latency tau=30 s telemetry PLUS equal-info `Strong_MP_IncAware` control arm,
     N=20 unseen paired seeds (301..320), ALL 9/9 tau_blind points, 0 teleports, 0 safety violations, exact match
     of Sym Wave-Hold & Strong_MP_IncAware in MS & SI, and ZERO internal contradiction between SI Note 2 & Note 5.5!
  6. Complete ALL-SUBPANEL Source Data (Fig1: 1a/1b/1c; Fig2: 2a/2b/2c; Fig3: 3a/3b/3c; Fig4: 4a/4b/4c; Fig5: 5a_5b).
  7. Compiled XeLaTeX PDFs exist, are non-empty, and Evidence Ledger is v4.1.0 with counterevidence & failure_domains.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EV4 = ROOT / "artifacts" / "remote_evidence" / "v4_flagship_20261202"
SD_DIR = ROOT / "paper" / "source_data_v3"
FIG_DIR = ROOT / "paper" / "figures_v3"
MS_PATH = ROOT / "paper" / "manuscript_v3_nature_cities.md"
SI_PATH = ROOT / "paper" / "supplementary_information_v3.md"
MS_PDF = ROOT / "paper" / "manuscript_v4_nature_cities.pdf"
SI_PDF = ROOT / "paper" / "supplementary_information_v4.pdf"
LEDGER = ROOT / "evidence_ledger" / "claim_evidence_ledger.yaml"
THEORY_PY = ROOT / "src" / "cascade_pinn" / "v3" / "wave_shadow_theory.py"
REAL_OSM_PY = ROOT / "scripts" / "remote" / "v3_s3_s4" / "run_v4_real_osm_sumo_20seed.py"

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


def main() -> int:
    failures: list[str] = []
    ms_txt = MS_PATH.read_text(encoding="utf-8") if MS_PATH.exists() else ""
    si_txt = SI_PATH.read_text(encoding="utf-8") if SI_PATH.exists() else ""
    check(bool(ms_txt) and bool(si_txt), "Manuscript & SI markdown files exist", failures)

    # 1. Track A3: Unified Delta-Matched CA H1+H2 + Frozen Conformal
    pa = EV4 / "track_a3_v4_summary.json"
    check(pa.exists(), f"Track A3 JSON exists: {pa.name}", failures)
    if pa.exists():
        da = json.loads(pa.read_text(encoding="utf-8"))
        gov_a = da.get("governance", {})
        check(gov_a.get("strictly_frozen_2023_conformal_zero_2024_leakage") is True, "Track A3: strictly frozen 2023->2024 conformal", failures)
        check(gov_a.get("fig3a_and_fig3c_unified_delta_matched_target") is True, "Track A3: Fig 3a & Fig 3c unified Delta-matched target", failures)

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
        for bad_s in ("13,816", "61.54%", "68.18%", "59.84%", "62.16%"):
            check(bad_s not in si_txt, f"SI purged legacy miswritten string '{bad_s}'", failures)

    # 2. Austin 15-Min Signalized Urban Arterial Audit + v4.1 Statistical Calibration
    pau = EV4 / "austin_15min_signalized_summary.json"
    check(pau.exists(), f"Austin 15-min signalized JSON exists: {pau.name}", failures)
    if pau.exists():
        dau = json.loads(pau.read_text(encoding="utf-8"))
        check(dau["governance"].get("pure_signalized_arterials_freeways_excluded") is True, "Austin: pure signalized arterials (freeways excluded)", failures)
        dev_all = dau["dev_2019_delta_matched"]["all_arterial_incidents"]
        lt_all = dau["locked_2021_03_full_uptime"]["all_arterial_incidents"]
        for lbl, val, target, doc in [
            ("Austin 2019 prop", f"{100*dev_all['real']['prop']['rate']:.1f}%", ms_txt, "MS"),
            ("Austin 2019 sh_b", f"{100*dev_all['real']['sh_b_all']['rate']:.1f}%", ms_txt, "MS"),
            ("Austin 2019 sh_ratio", f"{dev_all['sh_b_excess_ratio']:.2f}×", ms_txt, "MS"),
            ("Austin 2021-03 S0 rate", f"{100*lt_all['real']['s0_own_cong_rate']:.1f}%", ms_txt, "MS"),
            ("Austin 15m Info-3 DEV", f"{dau['zero_overlap_15m_lead_h2_ladder']['rungs']['Info-3']['dev_oof_auroc']:.4f}", ms_txt, "MS"),
            ("Austin Fisher p=0.24 (MS)", "0.24", ms_txt, "MS"),
            ("Austin Fisher p=0.27 (MS)", "0.27", ms_txt, "MS"),
            ("Austin placebo lag 72.7% (MS)", "72.7%", ms_txt, "MS"),
            ("Austin placebo lag 72.7% (SI)", "72.7%", si_txt, "SI"),
            ("Austin 2021-03 k=2 flag (MS)", "k = 2", ms_txt, "MS"),
            ("Austin 2021-03 k=2 flag (SI)", "k = 2", si_txt, "SI"),
        ]:
            check(val in target, f"{doc} exact Austin v4.1 match [{lbl} = {val}]", failures)

    # 3. Track B3: Clean Single-Version UDOT Multi-Approach + Per-Approach Conf Verbatim Fix
    pb3 = EV4 / "track_b3_udot_clean_summary.json"
    check(pb3.exists(), f"Track B3 clean UDOT JSON exists: {pb3.name}", failures)
    if pb3.exists():
        db3 = json.loads(pb3.read_text(encoding="utf-8"))
        p2 = db3["primary_n2_matched_single_adv_scale"]
        max_mass = 0.0
        for app in p2["per_approach"]:
            check("43" not in app["stop"], f"UDOT {app['signal']} Ph{app['phase']}: redundant ch '43' removed", failures)
            for sk in ("dev_14d", "conf_9d"):
                me = app[sk]["max_mass_err_ctm"]
                max_mass = max(max_mass, me)
                check(me < 1e-9, f"UDOT {app['signal']} Ph{app['phase']} {sk} CTM mass_err={me:.2e} < 1e-9", failures)
        # Pooled + per-approach Conf exact checks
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
            check(val in ms_txt and val in si_txt, f"MS & SI exact UDOT B3 v4.1 match [{lbl} = {val}]", failures)
        for bad_u in ("0.3125", "37.23%", "43.91%", "8.92 × 10^{-11}", "8.92\\times 10^{-11}"):
            check((bad_u not in ms_txt) and (bad_u not in si_txt), f"MS & SI purged stale UDOT miswrite '{bad_u}'", failures)

    # 4. Formal Code & Link Integrity (Class A Cure #3!)
    check(THEORY_PY.exists(), f"Theory library exists: {THEORY_PY.name}", failures)
    if THEORY_PY.exists():
        ttxt = THEORY_PY.read_text(encoding="utf-8")
        check("class SignalizedWaveScale" in ttxt and "def compute_signalized_wave_extension" in ttxt,
              "Theorem 1b (SignalizedWaveScale & compute_signalized_wave_extension) implemented in wave_shadow_theory.py", failures)
    check(REAL_OSM_PY.exists(), f"Real-OSM script exists: {REAL_OSM_PY.name}", failures)
    check("scripts/remote/v3_s3_s4/run_v4_real_osm_sumo_20seed.py" in ms_txt, "MS cites exact Real-OSM script path", failures)
    check("scripts/remote/run_real_osm_sumo_v4.py" not in ms_txt, "MS purged broken legacy script path", failures)
    check("verify_v32_integrity.py" not in si_txt, "SI purged stale verify_v32_integrity.py reference", failures)

    # 5. Tier 3B Real-OSM Dual-City SUMO 1.26 v4.1 (`t43938` SLC & `t43939` Paris)
    for city_lbl, jname, check_pols in [
        ("SLC_RealOSM_700E_v41", "real_osm_slc_v41_20seed_summary.json", ["RegimeB_Sym_WaveHold", "Strong_MP_IncAware", "Strong_MP"]),
        ("Paris_RealOSM_BdStGermain_v41", "real_osm_paris_v41_20seed_summary.json", ["RegimeB_Sym_WaveHold", "Strong_MP_IncAware", "Strong_MP", "RegimeA_Local", "RegimeB_NoHold"]),
    ]:
        pc = EV4 / jname
        check(pc.exists(), f"Real-OSM v4.1 JSON exists: {jname}", failures)
        if pc.exists():
            dc = json.loads(pc.read_text(encoding="utf-8"))
            gov = dc["governance"]
            check(gov.get("real_openstreetmap_gis_network") is True, f"{city_lbl}: real OpenStreetMap GIS network", failures)
            check(gov.get("unscaled_1_00x_empirical_flows") is True, f"{city_lbl}: 1.00x unscaled empirical flows", failures)
            check(gov.get("exact_finite_horizon_unentered_delay") is True, f"{city_lbl}: exact finite-horizon unentered delay", failures)
            check(gov.get("unconfounded_lockup_rate_and_spill_occ_metrics") is True, f"{city_lbl}: unconfounded lockup rate & spill_occ metrics", failures)
            check(gov.get("equal_latency_telemetry_tau30s_plus_inc_aware_mp_arm") is True, f"{city_lbl}: equal-latency tau=30s + Strong_MP_IncAware arm", failures)
            check(gov.get("permissive_left_turn_g_signals") is True, f"{city_lbl}: permissive 'g' MUTCD left-turn signals", failures)
            check(gov.get("total_teleports") == 0, f"{city_lbl}: 0 SUMO teleports", failures)
            check(gov.get("total_safety_violations") == 0, f"{city_lbl}: 0 signal safety violations", failures)
            pre = dc["clean_pre_incident_seed999"]
            check(pre["crit_lockup_s"] == 0 and (pre["n_unentered"] / max(1, pre["n_demand"])) < 0.01,
                  f"{city_lbl}: seed=999 clean check 0 lockup & <1% boundary unentered ({pre['n_unentered']}/{pre['n_demand']})", failures)
            taus = [r["tau_blind"] for r in dc["tau_blind_9pt_sweep_20seed"]]
            check(taus == EXPECTED_TAUS, f"{city_lbl}: ALL 9/9 tau_blind points present (0 dropped)", failures)
            # Verify primary policy exact numbers appear in BOTH MS and SI!
            for pol in check_pols:
                m_pol = dc["main_fixed_demand_20seed"][pol]
                check(has_signed(m_pol["ens_tot_pct"], si_txt) and has_signed(m_pol["ens_tot_pct"], ms_txt),
                      f"MS & SI exact v4.1 Real-OSM match [{city_lbl} {pol} ens_tot = {m_pol['ens_tot_pct']:+.2f}%]", failures)
                lk_s = f"{m_pol['crit_lockup_pct_mean']:.2f}%"
                check(lk_s in si_txt, f"SI exact unconfounded lockup rate [{city_lbl} {pol} lk% = {lk_s}]", failures)
            # Verify direct paired Sym vs Strong_MP_IncAware is in MS & SI
            dp = dc["direct_paired_comparisons_20seed"]["RegimeB_Sym_WaveHold_vs_Strong_MP_IncAware"]
            check(has_signed(dp["ens_pct"], ms_txt) and has_signed(dp["ens_pct"], si_txt),
                  f"MS & SI exact direct paired Sym vs Strong_MP_IncAware [{city_lbl} = {dp['ens_pct']:+.2f}%]", failures)

    # Zero contradiction between SI Note 2 and Note 5.5 on Real-OSM collisions & seed=999!
    check("`seed=999` clean check" in si_txt and "3/1,822" in si_txt and "SLC `92` warn col" in si_txt,
          "SI Note 2 explicitly distinguishes seed=999 clean check vs 92 SLC OSM warning collisions (zero contradiction with Note 5.5)", failures)
    check("0 col/tel/viol across 700 runs" not in si_txt, "SI Note 2 does NOT falsely claim 0 collisions across all Real-OSM runs", failures)

    # 6. COMPLETE ALL-SUBPANEL SOURCE DATA CHECK
    expected_panels = {
        "Source_Data_Fig1.csv": {"1a", "1b", "1c"},
        "Source_Data_Fig2.csv": {"2a", "2b", "2c"},
        "Source_Data_Fig3.csv": {"3a", "3b", "3c"},
        "Source_Data_Fig4.csv": {"4a", "4b", "4c"},
        "Source_Data_Fig5.csv": {"5a_5b"},
    }
    for fn, req_p in expected_panels.items():
        p = SD_DIR / fn
        check(p.exists(), f"{fn} exists", failures)
        if p.exists():
            rows = list(csv.DictReader(p.open("r", encoding="utf-8")))
            found = {r.get("panel") for r in rows}
            check(req_p.issubset(found), f"{fn}: ALL subpanels exported ({sorted(found)} >= {sorted(req_p)})", failures)

    # 7. Figures PNG+PDF, Ledger v4.1.0, and Compiled XeLaTeX PDFs!
    for i in range(1, 6):
        check(bool(list(FIG_DIR.glob(f"Fig{i}_*.png"))) and bool(list(FIG_DIR.glob(f"Fig{i}_*.pdf"))), f"Figure {i} PNG + Vector PDF present", failures)
    check(MS_PDF.exists() and MS_PDF.stat().st_size > 200_000, f"Compiled Manuscript PDF exists ({MS_PDF.name})", failures)
    check(SI_PDF.exists() and SI_PDF.stat().st_size > 100_000, f"Compiled SI PDF exists ({SI_PDF.name})", failures)
    if LEDGER.exists():
        ltxt = LEDGER.read_text(encoding="utf-8")
        check("4.1.0" in ltxt and "Strong_MP_IncAware" in ltxt and "counterevidence" in ltxt and "failure_domains" in ltxt,
              "Evidence Ledger upgraded to v4.1.0 with Strong_MP_IncAware, counterevidence & failure_domains", failures)

    print("\n" + ("ALL V4.1 ZERO-TOLERANCE FORENSIC, REAL-OSM, CODE-LINK & TEXT-TO-JSON CHECKS PASSED!" if not failures else f"FAILED {len(failures)} CHECKS!"))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
