#!/usr/bin/env python3
"""Export Paper 1 v16.0 full-dependency SHA-256 receipts (zero new HPC jobs in v16.0).

Explicitly includes EVERY file read during offline regeneration — including the
Git-tracked Natural Earth 110-m land basemap (`artifacts/local_data/global_osm_v9/ne_110m_land.geojson`)
and prior bibliography registries (`paper/v14_verified_bibliography.json`, `paper/v15_verified_bibliography.json`)
flagged in Astra's v15 §6 audit.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
EV16 = ROOT / "artifacts/remote_evidence/v16_closure_20261210"
MAN_DIR = EV16 / "manifests"
MAN_DIR.mkdir(parents=True, exist_ok=True)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_sha256_receipts() -> dict:
    rel_paths = [
        # Plans, independent reviews & traceability report
        "docs/first_paper_v16_submission_readiness_closure_plan_2026-12-10.md",
        "docs/first_paper_v15_surgical_submission_closure_plan_2026-12-10.md",
        "docs/audits/paper1_v15_independent_review_and_revision_plan_20261210.md",
        "output/pdf/paper1_v15_independent_review_and_revision_plan_20261210.pdf",
        "docs/audits/paper1_v15_to_v16_comprehensive_traceability_and_comparison_report_20261210.md",
        "docs/audits/v16_bibliography_verification_archive.md",
        # Formal proofs & all 7 contract test suites (71/71)
        "formal_proofs/CascadeWaveTheorems.lean",
        "tests/test_v10_scientific_contracts.py",
        "tests/test_v11_scientific_contracts.py",
        "tests/test_v12_scientific_contracts.py",
        "tests/test_v13_scientific_contracts.py",
        "tests/test_v14_scientific_contracts.py",
        "tests/test_v15_scientific_contracts.py",
        "tests/test_v16_scientific_contracts.py",
        # Upstream simulation/empirical workers & road networks + Natural Earth basemap
        "scripts/remote/v8_audit/run_v8_r1d_austin_excluded.py",
        "scripts/remote/v8_audit/run_v8_r2_ca_stopping_time_and_sharp_bounds.py",
        "scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py",
        "scripts/remote/v10_closure/run_v10_r2_movement_and_ppv_worker.py",
        "scripts/remote/v10_closure/run_v10_r3_same_clock_worker.py",
        "scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py",
        "scripts/remote/v13_closure/run_v13_c_exact_causal_worker.py",
        "scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py",
        "scripts/remote/v15_closure/run_v15_b_zero_sumo_audit.py",
        "scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py",
        "artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml",
        "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml",
        "artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml",
        "artifacts/local_data/global_osm_v9/ne_110m_land.geojson",
        # Local v16 builders, verifier & reused v8/v9 helpers
        "scripts/paper_v8/generate_nature_v8_figures.py",
        "scripts/paper_v9/build_nature_v9_pdfs.py",
        "scripts/paper_v16/compute_v16_unrounded_s15_audit.py",
        "scripts/paper_v16/build_v16_bibliography_and_archive.py",
        "scripts/paper_v16/generate_nature_v16_figures.py",
        "scripts/paper_v16/v16_fig56_panels.py",
        "scripts/paper_v16/build_si_v16.py",
        "scripts/paper_v16/build_manuscript_v16.py",
        "scripts/paper_v16/build_nature_v16_pdfs.py",
        "scripts/paper_v16/verify_v16_scientific_integrity.py",
        "scripts/paper_v16/export_v16_manifests_and_receipts.py",
        # Upstream raw-data snapshot pins & frozen v8..v16 evidence JSONs
        "artifacts/remote_evidence/v11_closure_20261206/manifests/global_osm_40city_snapshot_sha256.json",
        "artifacts/remote_evidence/v12_closure_20261207/manifests/ngsim_peachtree_snapshot_sha256.json",
        "artifacts/remote_evidence/v8_audit_20261205/v8_r1a_udot_relational_cluster_summary.json",
        "artifacts/remote_evidence/v8_audit_20261205/v8_r1b_ngsim_session_lane0_loop_summary.json",
        "artifacts/remote_evidence/v8_audit_20261205/v8_r1c_paris_mcnemar_summary.json",
        "artifacts/remote_evidence/v8_audit_20261205/v8_r1d_austin_excluded_summary.json",
        "artifacts/remote_evidence/v8_audit_20261205/v8_r2_ca_stopping_sharp_summary.json",
        "artifacts/remote_evidence/v8_audit_20261205/v8_r3_faithful_sumo_master_summary.json",
        "artifacts/remote_evidence/v8_audit_20261205/v8_r3_spatial_maps.json",
        "artifacts/remote_evidence/v10_closure_20261205/v10_1_slc_holdout_probing_ipw_summary.json",
        "artifacts/remote_evidence/v10_closure_20261205/v10_master_statistics.json",
        "artifacts/remote_evidence/v10_closure_20261205/v10_r1_40city_boeing_morphology.json",
        "artifacts/remote_evidence/v10_closure_20261205/v10_r1_ngsim_ambiguity_summary.json",
        "artifacts/remote_evidence/v10_closure_20261205/v10_r1_udot_matched_boundary_summary.json",
        "artifacts/remote_evidence/v11_closure_20261206/v11_b1_identity_and_stats_closure.json",
        "artifacts/remote_evidence/v11_closure_20261206/v11_c1_unified_endpoint_and_live_mondrian.json",
        "artifacts/remote_evidence/v11_closure_20261206/v11_c2_bcn_single_factor_demand.json",
        "artifacts/remote_evidence/v12_closure_20261207/v12_b1_existing_live_and_paired_audit.json",
        "artifacts/remote_evidence/v12_closure_20261207/v12_b2_ngsim_exact_unrounded_gate_audit.json",
        "artifacts/remote_evidence/v12_closure_20261207/v12_b3_40city_true_directed_and_simplified_wcc.json",
        "artifacts/remote_evidence/v12_closure_20261207/v12_c1a_connected_endpoint_bundles.json",
        "artifacts/remote_evidence/v12_closure_20261207/v12_c1b_decisive_causal_bifurcation.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_b_existing_c1_and_stats_audit.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_c0_restoration_fidelity_gate.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_c1_homogeneous_all_event_targets.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_c1_lane_endpoint_sensitivity.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_c2_exact_telescoping_hybrid_decomposition.json",
        "artifacts/remote_evidence/v14_closure_20261208/v14_b_zero_sumo_audit.json",
        "artifacts/remote_evidence/v14_closure_20261208/v14_c0_expanded_restoration_fidelity_gate.json",
        "artifacts/remote_evidence/v14_closure_20261208/v14_c2_strict_xml_lane_endpoint_audit.json",
        "artifacts/remote_evidence/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json",
        "artifacts/remote_evidence/v15_closure_20261210/v15_b_surgical_audit.json",
        "artifacts/remote_evidence/v15_closure_20261210/v15_c2_through_and_internal_lane_audit.json",
        "artifacts/remote_evidence/v15_closure_20261210/manifests/v15_scheduleurm_job_ledger.json",
        "artifacts/remote_evidence/v16_closure_20261210/v16_exact_unrounded_s15_audit.json",
        # Bibliography lineage & v16 paper deliverables
        "paper/v14_verified_bibliography.json",
        "paper/v15_verified_bibliography.json",
        "paper/v16_verified_bibliography.json",
        "paper/manuscript_v16_nature_cities.md",
        "paper/manuscript_v16_nature_cities.tex",
        "paper/manuscript_v16_nature_cities.pdf",
        "paper/supplementary_information_v16.md",
        "paper/supplementary_information_v16.tex",
        "paper/supplementary_information_v16.pdf",
        # Claim evidence ledger & project instructions
        "evidence_ledger/claim_evidence_ledger.yaml",
        "AGENTS.md",
    ]
    for stem in ("Fig1", "Fig2", "Fig3", "Fig4", "Fig5", "Fig6", "FigS1_osm40"):
        rel_paths.append(f"paper/figures_v16/{stem}.png")
        rel_paths.append(f"paper/figures_v16/{stem}.pdf")
        rel_paths.append(f"paper/source_data_v16/Source_Data_{stem}.csv")
    rel_paths.append("paper/source_data_v16/Source_Data_Dictionary.csv")
    rel_paths.append("paper/source_data_v16/plotted_series_manifest.json")

    rec_p = "artifacts/remote_evidence/v16_closure_20261210/manifests/v16_reproduction_verification_receipt.json"
    if (ROOT / rec_p).exists():
        rel_paths.append(rec_p)

    entries = []
    missing = []
    for rp in rel_paths:
        fp = ROOT / rp
        if not fp.exists():
            missing.append(rp)
            continue
        entries.append({"path": rp, "bytes": fp.stat().st_size, "sha256": sha256_file(fp)})
    out = {
        "schema": "paper1_v16_sha256_receipts",
        "generated_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "zero_new_hpc_jobs_in_v16": True,
        "scope_note": (
            "Full offline-rebuild dependency integrity hashes (including Natural Earth 110-m land basemap "
            "and prior bibliography registries). Distinguishes saved local deliverables from external raw-city replication."
        ),
        "total_files": len(entries),
        "missing_files": missing,
        "files": entries,
    }
    p_out = MAN_DIR / "v16_sha256_receipts.json"
    p_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {p_out.name}: {len(entries)} files (missing={len(missing)})")
    if missing:
        print("  MISSING:", missing)
    return out


if __name__ == "__main__":
    export_sha256_receipts()
