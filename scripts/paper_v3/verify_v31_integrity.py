#!/usr/bin/env python3
"""Automated Forensic Anti-Cheat & Scientific Integrity Verifier for Paper 1 v3.1.

Programmatically enforces EVERY single scientific governance rule before manuscript/figure sign-off:
  1. Zero dropped tau_blind points (all 9 points [0, 30, 60, 90, 120, 180, 240, 300, 420] s in BOTH cities).
  2. Zero baseline mixing & zero seed-count mismatch (identical 8 paired seeds [101..108] across all Track C tables).
  3. Zero safety violations, zero collisions, zero SUMO teleports, AND pre-incident real-flow GEH < 5 >= 85%.
  4. Window-length deconfounding (both fixed_60m AND delta_matched + fixed_duration_strata + real vs placebo).
  5. Zero-overlap causal H2 ladder (strict_5m_lead & strict_10m_lead + calibration/conformal metrics).
  6. True Spatial Newell-LTM & Godunov CTM mass conservation (< 1e-9) + full non-truncated Songdo leg audit.
  7. Updated evidence_ledger/claim_evidence_ledger.yaml with explicit counterevidence & failure domains.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
EV31 = ROOT / "artifacts" / "remote_evidence" / "v31_audit_20261202"
SD_DIR = ROOT / "paper" / "source_data_v3"
FIG_DIR = ROOT / "paper" / "figures_v3"
LEDGER = ROOT / "evidence_ledger" / "claim_evidence_ledger.yaml"

EXPECTED_TAUS = [0, 30, 60, 90, 120, 180, 240, 300, 420]
EXPECTED_SEEDS = [101, 102, 103, 104, 105, 106, 107, 108]


def check(cond: bool, msg: str, failures: list[str]) -> None:
    if cond:
        print(f"[PASS] {msg}")
    else:
        print(f"[FAIL] {msg}")
        failures.append(msg)


def main() -> int:
    failures: list[str] = []

    # 1. Track A: Deconfounded H1 + Zero-Overlap Causal H2
    pa = EV31 / "track_a_deconfounded_summary.json"
    check(pa.exists(), f"Track A JSON exists: {pa.name}", failures)
    if pa.exists():
        da = json.loads(pa.read_text(encoding="utf-8"))
        for cohort in ("california_2023_dev", "california_2024_confirmatory"):
            c = da.get(cohort, {})
            check("delta_matched_real" in c and "delta_matched_placebo" in c, f"{cohort}: Delta-matched Real & Placebo present", failures)
            check(len(c.get("fixed_duration_strata", {})) >= 3, f"{cohort}: >=3 fixed-duration strata present", failures)
            check(len(c.get("phase_grid_2d_empirical", [])) >= 12, f"{cohort}: real 2D empirical phase grid populated", failures)
        lad = da.get("california_zero_overlap_causal_ladder", {})
        for suite in ("strict_5m_lead_0pct_overlap", "strict_10m_lead_0pct_overlap"):
            s = lad.get(suite, {})
            rungs = s.get("rungs", {})
            check(all(k in rungs for k in ("Info-0", "Info-1", "Info-2", "Info-3", "Info-4_expost_ceiling")), f"{suite}: Info-0..Info-4 complete", failures)
            check("dev_calibration_and_abstention" in rungs.get("Info-3", {}), f"{suite}: calibration & selective abstention present", failures)
        paris_h = da.get("paris_110d_dev_honest_audit", {})
        check("auroc_rho0" in paris_h.get("all", {}), "Paris honest audit reports rho0 alongside phi & psi", failures)

    # 2. Track B: UDOT 4-Model + Songdo Full All-Legs
    pb = EV31 / "track_b_udot_songdo_summary.json"
    check(pb.exists(), f"Track B JSON exists: {pb.name}", failures)
    if pb.exists():
        db = json.loads(pb.read_text(encoding="utf-8"))
        u = db.get("udot_audit", {})
        for sp in ("signal_7181_4model_dev_14d", "signal_7181_4model_confirmatory_9d"):
            d4 = u.get(sp, {})
            check(d4.get("max_mass_err_ltm", 1.0) < 1e-9, f"UDOT {sp}: Spatial Newell-LTM mass_err < 1e-9", failures)
            check(d4.get("max_mass_err_ctm", 1.0) < 1e-9, f"UDOT {sp}: Godunov CTM mass_err < 1e-9", failures)
            check(all(m in d4.get("models", {}) for m in ("spatial_newell_ltm", "godunov_ctm", "pulse_point_queue", "cycle_averaged")), f"UDOT {sp}: all 4 models evaluated", failures)
        sd = db.get("songdo_full_all_legs", {})
        check(sd.get("n_total_legs_all_6_sessions", 0) >= 18, "Songdo non-truncated audit covers >=18 legs across 6 sessions", failures)

    # 3. Track C: Dual-City 6-Signal Calibrated SUMO (Zero Dropping, Zero Mixing, GEH < 5, Strong-MP, Rerouting)
    pc = EV31 / "track_c_sumo_v31_summary.json"
    check(pc.exists(), f"Track C JSON exists: {pc.name}", failures)
    if pc.exists():
        dc = json.loads(pc.read_text(encoding="utf-8"))
        gov = dc.get("governance", {})
        check(gov.get("total_safety_violations", 1) == 0, "Track C: 0 signal safety violations across all runs", failures)
        check(gov.get("total_collisions", 1) == 0, "Track C: 0 vehicle collisions across all runs", failures)
        check(gov.get("total_teleports", 1) == 0, "Track C: 0 SUMO teleports (--time-to-teleport -1)", failures)
        for cname, cdata in dc.get("corridors", {}).items():
            cal = cdata.get("calibration_pre_incident", {})
            check(cal.get("geh_lt_5_pct", 0.0) >= 85.0, f"{cname}: pre-incident GEH < 5 >= 85% (got {cal.get('geh_lt_5_pct')}%)", failures)
            check(cal.get("mape_pct", 99.0) <= 15.0, f"{cname}: pre-incident MAPE <= 15% (got {cal.get('mape_pct')}%)", failures)
            pols = cdata.get("policy_comparison_8seed_paired", {})
            for p_req in ("baseline_actual", "strong_mp", "regime_a_local", "regime_b_sym_tau30", "regime_b_dir_nohold_tau30", "regime_b_dir_wavehold_tau30"):
                check(p_req in pols and pols[p_req].get("seeds") == EXPECTED_SEEDS, f"{cname} {p_req}: exact paired 8 seeds", failures)
            tc = cdata.get("tau_blind_collapse_curve_9pt_8seed_zero_dropped", {})
            check(all(f"tau_{t}s" in tc and tc[f"tau_{t}s"].get("seeds") == EXPECTED_SEEDS for t in EXPECTED_TAUS),
                  f"{cname}: ALL 9/9 tau_blind points present on identical 8 seeds (ZERO dropped points)", failures)
            rr = cdata.get("dynamic_rerouting_sensitivity_5seed", {})
            check("B1_reroute_20pct" in rr and "B2_reroute_40pct" in rr, f"{cname}: B1/B2 dynamic rerouting evaluated", failures)

    # 4. Source Data Fig 5 ZERO-DROPPED-POINTS CHECK
    sd5 = SD_DIR / "Source_Data_Fig5.csv"
    check(sd5.exists(), "Source_Data_Fig5.csv exists", failures)
    if sd5.exists():
        rows = list(csv.DictReader(sd5.open("r", encoding="utf-8")))
        by_corr: dict[str, list[int]] = {}
        for r in rows:
            by_corr.setdefault(r["corridor"], []).append(int(float(r["tau_blind_s"])))
        check(len(by_corr) >= 2, f"Source_Data_Fig5.csv has >=2 corridors ({list(by_corr.keys())})", failures)
        for cn, taus in by_corr.items():
            check(sorted(taus) == EXPECTED_TAUS, f"Source_Data_Fig5.csv {cn}: ALL 9/9 tau points exported ({sorted(taus)})", failures)

    # 5. All 5 figures PNG + PDF exist
    for i in range(1, 6):
        pngs = list(FIG_DIR.glob(f"Fig{i}_*.png"))
        pdfs = list(FIG_DIR.glob(f"Fig{i}_*.pdf"))
        check(bool(pngs) and bool(pdfs), f"Figure {i} PNG + Vector PDF present", failures)

    # 6. Evidence Ledger updated to v3.1 with counterevidence
    if LEDGER.exists():
        txt = LEDGER.read_text(encoding="utf-8")
        check("v3.1" in txt and "counterevidence" in txt and "failure_domains" in txt, "evidence_ledger/claim_evidence_ledger.yaml updated to v3.1 with counterevidence & failure domains", failures)
    else:
        check(False, "evidence_ledger/claim_evidence_ledger.yaml missing", failures)

    print("\n" + ("ALL V3.1 INTEGRITY CHECKS PASSED!" if not failures else f"FAILED {len(failures)} CHECKS!"))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
