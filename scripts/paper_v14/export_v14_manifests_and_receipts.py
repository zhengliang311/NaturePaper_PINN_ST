#!/usr/bin/env python3
"""Export pure Paper 1 v14.0 Scheduleurm job ledger and SHA-256 receipts."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
EV14 = ROOT / "artifacts/remote_evidence/v14_closure_20261208"
MAN_DIR = EV14 / "manifests"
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
            if sig.startswith("NaturePaper_PINN_ST/v14_"):
                by_id[str(t["id"])] = t
    arch_p = SCHED_STATE / "queue_archive.jsonl"
    if arch_p.exists():
        for line in arch_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "NaturePaper_PINN_ST/v14_" not in line:
                continue
            try:
                t = json.loads(line)
            except Exception:
                continue
            sig = str(t.get("signature", ""))
            if sig.startswith("NaturePaper_PINN_ST/v14_") and str(t["id"]) not in by_id:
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
        "schema": "paper1_v14_scheduleurm_job_ledger",
        "exported_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "preregistration_commit_core": "e7096e2",
        "preregistration_commit_core_time": "2026-12-08T19:05:56+0800",
        "preregistration_commit_launcher_flag_fix": "e2cb2f3",
        "preregistration_commit_launcher_flag_fix_time": "2026-12-08T19:08:32+0800",
        "reanalysis_scope_note": (
            "Pre-locked reanalysis on previously generated v12 histories (not an unseen traffic dataset "
            "and not an external timestamped registry)."
        ),
        "total_v14_records": len(records),
        "status_counts": counts,
        "exit_code_counts": exit_counts,
        "all_terminal": all(r["status"] in ("done", "failed", "cancelled") for r in records),
        "notes": (
            "Includes only Paper 1 v14.0 records (`NaturePaper_PINN_ST/v14_*`). "
            "Prior v10_1 static IPW Monte Carlo remains separately documented without an independent scheduler exit log."
        ),
        "records": records,
    }
    p_out = MAN_DIR / "v14_scheduleurm_job_ledger.json"
    p_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(
        f"Wrote {p_out.name}: {len(records)} records, counts={counts}, "
        f"exits={exit_counts}, all_terminal={out['all_terminal']}"
    )
    return out


def export_sha256_receipts() -> dict:
    rel_paths = [
        # Pre-registration plan & Astra v13 review
        "docs/first_paper_v14_same_ledger_and_clarity_closure_plan_2026-12-08.md",
        "docs/first_paper_v13_exact_causal_and_target_closure_plan_2026-12-08.md",
        "docs/audits/paper1_v13_independent_review_and_revision_plan_20261208.md",
        "output/pdf/paper1_v13_independent_review_and_revision_plan_20261208.pdf",
        "docs/audits/v14_bibliography_verification_archive.md",
        # Formal proofs & contract tests
        "formal_proofs/CascadeWaveTheorems.lean",
        "tests/test_v10_scientific_contracts.py",
        "tests/test_v11_scientific_contracts.py",
        "tests/test_v12_scientific_contracts.py",
        "tests/test_v13_scientific_contracts.py",
        "tests/test_v14_scientific_contracts.py",
        # Remote v14 workers & launcher
        "scripts/remote/v14_closure/run_v14_b_zero_sumo_audit.py",
        "scripts/remote/v14_closure/run_v14_c_same_ledger_and_lane_worker.py",
        "scripts/remote/v14_closure/launch_v14_pipeline.py",
        # Local v14 builders, verifier & traceability report builder
        "scripts/paper_v14/build_v14_bibliography_and_archive.py",
        "scripts/paper_v14/generate_nature_v14_figures.py",
        "scripts/paper_v14/v14_fig56_panels.py",
        "scripts/paper_v14/build_si_v14.py",
        "scripts/paper_v14/build_manuscript_v14.py",
        "scripts/paper_v14/build_nature_v14_pdfs.py",
        "scripts/paper_v14/verify_v14_scientific_integrity.py",
        "scripts/paper_v14/export_v14_manifests_and_receipts.py",
        "scripts/paper_v14/build_v13_to_v14_traceability_report.py",
        # Upstream raw-data snapshot pins
        "artifacts/remote_evidence/v11_closure_20261206/manifests/global_osm_40city_snapshot_sha256.json",
        "artifacts/remote_evidence/v12_closure_20261207/manifests/ngsim_peachtree_snapshot_sha256.json",
        # v14 Evidence JSONs & ledger
        "artifacts/remote_evidence/v14_closure_20261208/v14_b_zero_sumo_audit.json",
        "artifacts/remote_evidence/v14_closure_20261208/v14_c0_expanded_restoration_fidelity_gate.json",
        "artifacts/remote_evidence/v14_closure_20261208/v14_c2_strict_xml_lane_endpoint_audit.json",
        "artifacts/remote_evidence/v14_closure_20261208/v14_c1_same_ledger_time_and_spatial_decomp.json",
        "artifacts/remote_evidence/v14_closure_20261208/manifests/v14_scheduleurm_job_ledger.json",
        # Paper deliverables
        "paper/v14_verified_bibliography.json",
        "paper/manuscript_v14_nature_cities.md",
        "paper/manuscript_v14_nature_cities.tex",
        "paper/manuscript_v14_nature_cities.pdf",
        "paper/supplementary_information_v14.md",
        "paper/supplementary_information_v14.tex",
        "paper/supplementary_information_v14.pdf",
        # Claim evidence ledger
        "evidence_ledger/claim_evidence_ledger.yaml",
    ]
    for stem in ("Fig1", "Fig2", "Fig3", "Fig4", "Fig5", "Fig6", "FigS1_osm40"):
        rel_paths.append(f"paper/figures_v14/{stem}.png")
        rel_paths.append(f"paper/figures_v14/{stem}.pdf")
        rel_paths.append(f"paper/source_data_v14/Source_Data_{stem}.csv")
    rel_paths.append("paper/source_data_v14/Source_Data_Dictionary.csv")
    rel_paths.append("paper/source_data_v14/plotted_series_manifest.json")

    rec_p = "artifacts/remote_evidence/v14_closure_20261208/manifests/v14_reproduction_verification_receipt.json"
    if (ROOT / rec_p).exists():
        rel_paths.append(rec_p)

    rep_p = "docs/audits/paper1_v13_to_v14_comprehensive_traceability_and_comparison_report_20261208.md"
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
        "schema": "paper1_v14_sha256_receipts",
        "generated_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "scope_note": "Archive integrity hashes only; distinguishes saved deliverables from external raw-city replication.",
        "total_files": len(entries),
        "missing_files": missing,
        "files": entries,
    }
    p_out = MAN_DIR / "v14_sha256_receipts.json"
    p_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {p_out.name}: {len(entries)} files (missing={len(missing)})")
    if missing:
        print("  MISSING:", missing)
    return out


if __name__ == "__main__":
    export_job_ledger()
    export_sha256_receipts()
