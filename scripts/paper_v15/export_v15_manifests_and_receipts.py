#!/usr/bin/env python3
"""Export pure Paper 1 v15.0 Scheduleurm job ledger and full-dependency SHA-256 receipts."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
EV15 = ROOT / "artifacts/remote_evidence/v15_closure_20261210"
MAN_DIR = EV15 / "manifests"
MAN_DIR.mkdir(parents=True, exist_ok=True)
SCHED_STATE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_job_ledger() -> dict:
    by_id: dict[str, dict] = {}
    q_path = SCHED_STATE / "queue.json"
    if q_path.exists():
        raw = json.loads(q_path.read_text(encoding="utf-8"))
        tasks = raw if isinstance(raw, list) else raw.get("tasks", [])
        for t in tasks:
            if not isinstance(t, dict):
                continue
            sig = str(t.get("signature", ""))
            if sig.startswith("NaturePaper_PINN_ST/v15_"):
                by_id[str(t["id"])] = t
    arch_p = SCHED_STATE / "queue_archive.jsonl"
    if arch_p.exists():
        for line in arch_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "NaturePaper_PINN_ST/v15_" not in line:
                continue
            try:
                t = json.loads(line)
            except Exception:
                continue
            sig = str(t.get("signature", ""))
            if sig.startswith("NaturePaper_PINN_ST/v15_") and str(t["id"]) not in by_id:
                by_id[str(t["id"])] = t

    records = []
    for tid in sorted(by_id, key=lambda x: int(x[1:]) if x[1:].isdigit() else 0):
        t = by_id[tid]
        records.append({
            "id": tid,
            "signature": t.get("signature"),
            "status": t.get("status"),
            "node": t.get("node"),
            "exit_code": t.get("exit_code"),
            "description": t.get("description"),
            "submitted_at": t.get("submitted_at"),
            "started_at": t.get("started_at"),
            "finished_at": t.get("finished_at"),
            "peak_ram_mb": t.get("peak_ram_mb"),
        })
    counts = dict(Counter(r["status"] for r in records))
    exit_counts = dict(Counter(str(r["exit_code"]) for r in records))
    out = {
        "schema": "paper1_v15_scheduleurm_job_ledger",
        "exported_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "preregistration_commit_core": "f113386",
        "preregistration_commit_core_time": "2026-12-10T10:46:52+0800",
        "preregistration_commit_launcher_flag_fix": "6883caf",
        "preregistration_commit_launcher_flag_fix_time": "2026-12-10T10:48:21+0800",
        "reanalysis_scope_note": (
            "Pre-locked surgical reanalysis on previously generated v12 baseline episodes and locked histories "
            "(not an unseen traffic dataset and not an external timestamped registry)."
        ),
        "total_v15_records": len(records),
        "status_counts": counts,
        "exit_code_counts": exit_counts,
        "all_terminal": all(r["status"] in ("done", "failed", "cancelled") for r in records),
        "notes": (
            "Includes only Paper 1 v15.0 records (`NaturePaper_PINN_ST/v15_*`). "
            "Prior v10_1 static IPW Monte Carlo remains separately documented without an independent scheduler exit log."
        ),
        "records": records,
    }
    p_out = MAN_DIR / "v15_scheduleurm_job_ledger.json"
    p_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(
        f"Wrote {p_out.name}: {len(records)} records, counts={counts}, "
        f"exits={exit_counts}, all_terminal={out['all_terminal']}"
    )
    return out


def export_sha256_receipts() -> dict:
    rel_paths = [
        # Pre-registration plan & Astra v14 review
        "docs/first_paper_v15_surgical_submission_closure_plan_2026-12-10.md",
        "docs/first_paper_v14_same_ledger_and_clarity_closure_plan_2026-12-08.md",
        "docs/audits/paper1_v14_independent_review_and_revision_plan_20261209.md",
        "output/pdf/paper1_v14_independent_review_and_revision_plan_20261209.pdf",
        "docs/audits/v15_bibliography_verification_archive.md",
        # Formal proofs & contract tests
        "formal_proofs/CascadeWaveTheorems.lean",
        "tests/test_v10_scientific_contracts.py",
        "tests/test_v11_scientific_contracts.py",
        "tests/test_v12_scientific_contracts.py",
        "tests/test_v13_scientific_contracts.py",
        "tests/test_v14_scientific_contracts.py",
        "tests/test_v15_scientific_contracts.py",
        # Remote v15 workers, launcher & upstream imported v8..v14 worker/network dependencies
        "scripts/remote/v15_closure/run_v15_b_zero_sumo_audit.py",
        "scripts/remote/v15_closure/run_v15_c2_through_and_internal_lane_worker.py",
        "scripts/remote/v15_closure/launch_v15_pipeline.py",
        "scripts/remote/v8_audit/run_v8_r3_faithful_sumo_worker.py",
        "scripts/remote/v10_closure/run_v10_r2_movement_and_ppv_worker.py",
        "scripts/remote/v10_closure/run_v10_r3_same_clock_worker.py",
        "scripts/remote/v12_closure/run_v12_c1_causal_bifurcation_worker.py",
        "scripts/remote/v13_closure/run_v13_c_exact_causal_worker.py",
        "scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py",
        "artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml",
        "artifacts/local_data/real_osm_v4/barcelona_eixample_real.net.xml",
        "artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml",
        # Local v15 builders, verifier, traceability report builder & reused v8/v9 helpers
        "scripts/paper_v8/generate_nature_v8_figures.py",
        "scripts/paper_v9/build_nature_v9_pdfs.py",
        "scripts/paper_v15/build_v15_bibliography_and_archive.py",
        "scripts/paper_v15/generate_nature_v15_figures.py",
        "scripts/paper_v15/v15_fig56_panels.py",
        "scripts/paper_v15/build_si_v15.py",
        "scripts/paper_v15/build_manuscript_v15.py",
        "scripts/paper_v15/build_nature_v15_pdfs.py",
        "scripts/paper_v15/verify_v15_scientific_integrity.py",
        "scripts/paper_v15/export_v15_manifests_and_receipts.py",
        "scripts/paper_v15/build_v14_to_v15_traceability_report.py",
        # Upstream raw-data snapshot pins & frozen v8..v14 evidence JSONs read by v15 builders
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
        # v15 Evidence JSONs & manifests
        "artifacts/remote_evidence/v15_closure_20261210/v15_b_surgical_audit.json",
        "artifacts/remote_evidence/v15_closure_20261210/v15_c2_through_and_internal_lane_audit.json",
        "artifacts/remote_evidence/v15_closure_20261210/manifests/v15_submitted_all.json",
        "artifacts/remote_evidence/v15_closure_20261210/manifests/v15_scheduleurm_job_ledger.json",
        # Paper deliverables
        "paper/v15_verified_bibliography.json",
        "paper/manuscript_v15_nature_cities.md",
        "paper/manuscript_v15_nature_cities.tex",
        "paper/manuscript_v15_nature_cities.pdf",
        "paper/supplementary_information_v15.md",
        "paper/supplementary_information_v15.tex",
        "paper/supplementary_information_v15.pdf",
        # Claim evidence ledger & project instructions
        "evidence_ledger/claim_evidence_ledger.yaml",
        "AGENTS.md",
    ]
    for stem in ("Fig1", "Fig2", "Fig3", "Fig4", "Fig5", "Fig6", "FigS1_osm40"):
        rel_paths.append(f"paper/figures_v15/{stem}.png")
        rel_paths.append(f"paper/figures_v15/{stem}.pdf")
        rel_paths.append(f"paper/source_data_v15/Source_Data_{stem}.csv")
    rel_paths.append("paper/source_data_v15/Source_Data_Dictionary.csv")
    rel_paths.append("paper/source_data_v15/plotted_series_manifest.json")

    rec_p = "artifacts/remote_evidence/v15_closure_20261210/manifests/v15_reproduction_verification_receipt.json"
    if (ROOT / rec_p).exists():
        rel_paths.append(rec_p)

    rep_p = "docs/audits/paper1_v14_to_v15_comprehensive_traceability_and_comparison_report_20261210.md"
    if (ROOT / rep_p).exists():
        rel_paths.append(rep_p)

    entries = []
    missing = []
    for rp in rel_paths:
        fp = ROOT / rp
        if not fp.exists():
            missing.append(rp)
            continue
        entries.append({"path": rp, "bytes": fp.stat().st_size, "sha256": sha256_file(fp)})
    out = {
        "schema": "paper1_v15_sha256_receipts",
        "generated_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "scope_note": "Archive integrity hashes only; distinguishes saved deliverables from external raw-city replication.",
        "total_files": len(entries),
        "missing_files": missing,
        "files": entries,
    }
    p_out = MAN_DIR / "v15_sha256_receipts.json"
    p_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {p_out.name}: {len(entries)} files (missing={len(missing)})")
    if missing:
        print("  MISSING:", missing)
    return out


if __name__ == "__main__":
    export_job_ledger()
    export_sha256_receipts()
