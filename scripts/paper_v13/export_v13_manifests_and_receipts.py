#!/usr/bin/env python3
"""Export pure Paper 1 v13.0 Scheduleurm job ledger, SHA-256 receipts,
and deterministic reproduction verification receipt.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
EV13 = ROOT / "artifacts/remote_evidence/v13_closure_20261208"
MAN_DIR = EV13 / "manifests"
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
            if sig.startswith("NaturePaper_PINN_ST/v13_"):
                by_id[str(t["id"])] = t
    arch_p = SCHED_STATE / "queue_archive.jsonl"
    if arch_p.exists():
        for line in arch_p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "NaturePaper_PINN_ST/v13_" not in line:
                continue
            try:
                t = json.loads(line)
            except Exception:
                continue
            sig = str(t.get("signature", ""))
            if sig.startswith("NaturePaper_PINN_ST/v13_") and str(t["id"]) not in by_id:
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
    out = {
        "schema": "paper1_v13_scheduleurm_job_ledger",
        "exported_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "preregistration_commit": "ff5e27b",
        "preregistration_commit_time": "2026-12-08T12:09:21+0800",
        "total_v13_records": len(records),
        "status_counts": counts,
        "all_terminal": all(r["status"] in ("done", "failed", "cancelled") for r in records),
        "notes": (
            "Includes only Paper 1 v13.0 records (`NaturePaper_PINN_ST/v13_*`). "
            "Prior v10_1 static IPW Monte Carlo remains separately documented without an independent scheduler exit log."
        ),
        "records": records,
    }
    p_out = MAN_DIR / "v13_scheduleurm_job_ledger.json"
    p_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {p_out.name}: {len(records)} records, counts={counts}, all_terminal={out['all_terminal']}")
    return out


def export_sha256_receipts() -> dict:
    rel_paths = [
        # Pre-registration plan & Astra v12 review package
        "docs/first_paper_v13_exact_causal_and_target_closure_plan_2026-12-08.md",
        "docs/first_paper_v12_decisive_causal_closure_plan_2026-12-07.md",
        "docs/audits/paper1_v12_independent_review_and_revision_plan_20261208.md",
        "output/pdf/paper1_v12_independent_review_and_revision_plan_20261208.pdf",
        "docs/audits/v13_bibliography_verification_archive.md",
        # Formal proofs & contract tests
        "formal_proofs/CascadeWaveTheorems.lean",
        "tests/test_v10_scientific_contracts.py",
        "tests/test_v11_scientific_contracts.py",
        "tests/test_v12_scientific_contracts.py",
        "tests/test_v13_scientific_contracts.py",
        # Remote v13 workers & launcher
        "scripts/remote/v13_closure/run_v13_b_existing_c1_audit.py",
        "scripts/remote/v13_closure/run_v13_c_exact_causal_worker.py",
        "scripts/remote/v13_closure/launch_v13_pipeline.py",
        # Local v13 builders, verifier & traceability report builder
        "scripts/paper_v13/build_v13_bibliography_and_archive.py",
        "scripts/paper_v13/generate_nature_v13_figures.py",
        "scripts/paper_v13/build_si_v13.py",
        "scripts/paper_v13/build_manuscript_v13.py",
        "scripts/paper_v13/build_nature_v13_pdfs.py",
        "scripts/paper_v13/verify_v13_scientific_integrity.py",
        "scripts/paper_v13/export_v13_manifests_and_receipts.py",
        "scripts/paper_v13/build_v12_to_v13_traceability_report.py",
        # Upstream raw-data snapshot pins reused by v13
        "artifacts/remote_evidence/v11_closure_20261206/manifests/global_osm_40city_snapshot_sha256.json",
        "artifacts/remote_evidence/v12_closure_20261207/manifests/ngsim_peachtree_snapshot_sha256.json",
        # Evidence JSONs
        "artifacts/remote_evidence/v13_closure_20261208/v13_b_existing_c1_and_stats_audit.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_c0_restoration_fidelity_gate.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_c1_lane_endpoint_sensitivity.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_c1_homogeneous_all_event_targets.json",
        "artifacts/remote_evidence/v13_closure_20261208/v13_c2_exact_telescoping_hybrid_decomposition.json",
        "artifacts/remote_evidence/v13_closure_20261208/manifests/v13_scheduleurm_job_ledger.json",
        # Paper deliverables
        "paper/v13_verified_bibliography.json",
        "paper/manuscript_v13_nature_cities.md",
        "paper/manuscript_v13_nature_cities.tex",
        "paper/manuscript_v13_nature_cities.pdf",
        "paper/supplementary_information_v13.md",
        "paper/supplementary_information_v13.tex",
        "paper/supplementary_information_v13.pdf",
        # Claim evidence ledger
        "evidence_ledger/claim_evidence_ledger.yaml",
    ]
    # Add Astra v12 review asset files
    for ap in sorted((ROOT / "docs/audits/paper1_v12_review_assets_20261208").glob("*")):
        if ap.is_file():
            rel_paths.append(ap.relative_to(ROOT).as_posix())
    # Add figures & source data
    for stem in ("Fig1", "Fig2", "Fig3", "Fig4", "Fig5", "FigS1_osm40"):
        rel_paths.append(f"paper/figures_v13/{stem}.png")
        rel_paths.append(f"paper/figures_v13/{stem}.pdf")
        rel_paths.append(f"paper/source_data_v13/Source_Data_{stem}.csv")
    rel_paths.append("paper/source_data_v13/Source_Data_Dictionary.csv")
    rel_paths.append("paper/source_data_v13/plotted_series_manifest.json")

    rep_p = "docs/audits/paper1_v12_to_v13_comprehensive_traceability_and_comparison_report_20261208.md"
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
        "schema": "paper1_v13_sha256_receipts",
        "generated_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "total_files": len(entries),
        "missing_files": missing,
        "files": entries,
    }
    p_out = MAN_DIR / "v13_sha256_receipts.json"
    p_out.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {p_out.name}: {len(entries)} files (missing={len(missing)})")
    if missing:
        print("  MISSING:", missing)
    return out


if __name__ == "__main__":
    export_job_ledger()
    export_sha256_receipts()
