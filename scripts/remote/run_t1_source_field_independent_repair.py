#!/usr/bin/env python3
"""Read the preserved 49bc4ed construction after its metadata-only failure."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

from run_t1_signal_reference_attempt import (
    REPO, SOURCE_FIELD_DESIGN, _process_evidence, _utc_now, runtime, source, write,
)

CONSTRUCTED_COMMIT = "49bc4ed98be68df96bb9c69ea10e523c1100a86d"
THREAD_ENVIRONMENT = {
    "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
    "PYTHONNOUSERSITE": "1", "PYTHONHASHSEED": "0",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime-profile", "config", "constructed-run-dir", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("the preserved source-field readout is server-only")
    config, profile_path = args.config.resolve(), args.runtime_profile.resolve()
    constructed, output = args.constructed_run_dir.resolve(), args.output_dir.resolve()
    if output.is_relative_to(REPO) or output.is_relative_to(constructed):
        raise ValueError("repair output must be a new directory outside both source and original run")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    expected = profile["expected_runtime"]
    thread_keys = list(expected["thread_environment"])
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-cpu-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    observed, source_pre = runtime(thread_keys), source()
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = (not mismatch and source_pre["commit"] == args.source_commit
                and not source_pre["dirty"] and config == SOURCE_FIELD_DESIGN
                and expected["cpu_affinity"] == [23]
                and expected["thread_environment"] == THREAD_ENVIRONMENT)
    common = {
        "run_id": "t1-source-field-repair-" + uuid.uuid4().hex,
        "allocation_id": allocation, "parent_pid": os.getpid(), "started_at_utc": _utc_now(),
        "runtime_profile": str(profile_path), "scientific_config": str(config),
        "constructed_run_dir": str(constructed), "traffic_evolution_executed": False,
        "source_field_construction_executed": False,
        "evidence_scope": "T1_PRESERVED_CONSTRUCTION_INDEPENDENT_READOUT_ONLY",
    }
    write(output / "preflight.json", {
        **common, "runtime": observed, "runtime_mismatch": mismatch, "source": source_pre,
        "admitted_for_this_independent_repair": admitted,
    })
    record, failure, independent, input_paths = None, None, None, {}
    try:
        if not admitted:
            raise ValueError("this independent repair did not satisfy its runtime/source admission")
        original_summary = constructed / "analysis-results/run-summary.json"
        coverage = constructed / "analysis-results/source-field-coverage.json"
        original = json.loads(original_summary.read_text(encoding="utf-8"))
        if (original["source_commit"] != CONSTRUCTED_COMMIT
                or original["scientific_status"] != "SOURCE_FIELD_COVERAGE_UNRESOLVED"
                or list(original["arms"]) != ["NO_EVENT", "EVENT_RECOVERY"]
                or not all(original["arms"][arm]["complete_single_link_source_field_coverage_closed"] is True
                           for arm in ("NO_EVENT", "EVENT_RECOVERY"))):
            raise ValueError("repair requires the preserved failed 49bc4ed two-arm construction")
        evidence = Path(original["source_evidence"]).resolve()
        graph = Path(original["source_geometry"]).resolve()
        lineage = Path(original["source_jump_lineage"]).resolve()
        bands = Path(original["source_gradient_bands"]).resolve()
        input_paths = {
            "runtime_profile": profile_path, "source_field_design": config,
            "constructed_summary": original_summary, "constructed_coverage": coverage,
            "boundary_evidence": evidence, "geometry_graph": graph, "jump_lineage": lineage,
            "gradient_bands": bands, "boundary_summary": evidence.parent / "run-summary.json",
        }
        record = _process_evidence(
            arguments=[sys.executable, str(REPO / "scripts/analyze_t1_continuous_source_field_coverage.py"),
                       "--coverage", str(coverage), "--bands", str(bands), "--lineage", str(lineage),
                       "--graph", str(graph), "--evidence", str(evidence), "--config", str(config),
                       "--output", str(output / "independent-readout.json"),
                       "--summary", str(output / "independent-summary.json")],
            cwd=REPO, environment=dict(os.environ), evidence_root=output,
            stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
            metadata_path=output / "independent-process.json",
            process_role="T1_PRESERVED_SOURCE_FIELD_INDEPENDENT_REPAIR",
            input_paths=input_paths,
            input_root=Path(os.path.commonpath([str(path.parent) for path in input_paths.values()])),
            output_paths={"readout": output / "independent-readout.json",
                          "summary": output / "independent-summary.json"},
        )
        if (output / "independent-summary.json").is_file():
            independent = json.loads((output / "independent-summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        post, source_post = runtime(thread_keys), source()
        unchanged = post == observed and source_post == source_pre
        child = independent["environment"] if independent is not None else {}
        child_matches = bool(child) and all((
            child["analysis_allocation_id"] == allocation,
            child["python_executable"] == sys.executable,
            child["python"].split()[0] == observed["python_version"],
            child["hostname"] == observed["hostname"],
            child["cpu_affinity"] == observed["cpu_affinity"],
            child["thread_environment"] == observed["thread_environment"],
            child["ppid"] == os.getpid(),
        ))
        exit_code = record["exit_code"] if record is not None else None
        inputs_unchanged = record is not None and record["input_state_before"] == record["input_state_after"]
        passed = (exit_code == 0 and failure is None and unchanged and child_matches and inputs_unchanged
                  and independent["all_source_field_coverage_checks_passed"] is True
                  and independent["source_field_coverage_independently_verified"] is True
                  and independent["full_source_wave_lineage_closed"] is False)
        write(output / "host-completion.json", {
            **common, "finished_at_utc": _utc_now(), "runtime": post, "source": source_post,
            "allocation_id_after": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "runtime_and_source_unchanged": unchanged,
            "child_runtime_and_allocation_match": child_matches,
            "recorded_inputs_unchanged": inputs_unchanged, "actual_child_exit_code": exit_code,
            "process_record_failure": failure,
            "source_field_coverage_independently_verified": passed,
            "full_source_wave_lineage_closed": False,
            "status": "COMPLETED" if passed else "PRE_RUN_REFUSED" if record is None else "FAILED_OR_INCOMPLETE",
            "input_paths": {key: str(path) for key, path in input_paths.items()},
        })
    if record is None:
        return 3
    if exit_code != 0:
        return exit_code if exit_code is not None else 4
    return 0 if passed else 5


if __name__ == "__main__":
    raise SystemExit(main())
