#!/usr/bin/env python3
"""One bounded, read-only bridge from the preserved CTM event evidence."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

from run_t1_signal_reference_attempt import REPO, _process_evidence, _utc_now, runtime, source, write

DESIGN = REPO / "configs/physics/t1_signalized_link_event_bridge_design.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("runtime-profile", "config", "ctm-run-dir", "origin-run-dir",
                 "ctm-proof-dir", "reference-proof-dir", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    if platform.system() != "Linux":
        raise RuntimeError("the existing traffic evidence is read only on the server")
    output = args.output_dir.resolve()
    if output.is_relative_to(REPO) or output.is_relative_to(args.ctm_run_dir.resolve()):
        raise ValueError("the bridge requires a new output directory outside the source and original data")
    expected = json.loads(args.runtime_profile.read_text(encoding="utf-8"))["expected_runtime"]
    keys = list(expected["thread_environment"])
    output.mkdir(parents=True, exist_ok=False)
    allocation = "pinned-cpu-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    observed, source_before = runtime(keys), source()
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = (not mismatch and source_before["commit"] == args.source_commit
                and not source_before["dirty"] and args.config.resolve() == DESIGN)
    common = {"run_id": "t1-event-bridge-" + uuid.uuid4().hex,
              "allocation_id": allocation, "parent_pid": os.getpid(), "started_at_utc": _utc_now(),
              "traffic_evolution_executed": False, "scientific_config": str(DESIGN)}
    write(output / "preflight.json", {**common, "runtime": observed, "source": source_before,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    record, summary, failure = None, None, None
    try:
        if not admitted:
            raise ValueError("current bridge source or environment does not satisfy the fixed runtime")
        design = json.loads(DESIGN.read_text(encoding="utf-8"))
        inputs = {"design": DESIGN, "runtime_profile": args.runtime_profile.resolve(),
                  "boundary_evidence": args.origin_run_dir / "boundary-evidence.json",
                  "boundary_summary": args.origin_run_dir / "run-summary.json",
                  "ctm_completion": args.ctm_proof_dir / "host-completion.json",
                  "ctm_summary": args.ctm_proof_dir / "independent-summary.json",
                  "reference_completion": args.reference_proof_dir / "host-completion.json",
                  "reference_summary": args.reference_proof_dir / "independent-summary.json"}
        inputs.update({arm + "_" + grid: args.ctm_run_dir / f"{arm}_{grid}.npz"
                       for arm in design["arm_ids"] for grid in design["grid_ids"]})
        command = [sys.executable, "-B", str(REPO / "scripts/analyze_t1_signalized_link_event_bridge.py")]
        for name in ("ctm-run-dir", "origin-run-dir", "ctm-proof-dir", "reference-proof-dir", "config", "output-dir"):
            command.extend(["--" + name, str(getattr(args, name.replace("-", "_")))])
        command.extend(["--source-commit", args.source_commit, "--allocation-id", allocation])
        record = _process_evidence(arguments=command, cwd=REPO, environment=dict(os.environ),
            stdout_path=output / "readout-stdout.log", stderr_path=output / "readout-stderr.log",
            metadata_path=output / "readout-process.json", evidence_root=output,
            process_role="EXISTING_CTM_TWELVE_TIME_EVENT_BRIDGE_ONLY", input_paths=inputs,
            input_root=Path(os.path.commonpath([str(p.resolve().parent) for p in inputs.values()])),
            output_paths={"readout": output / "bridge-readout.json", "summary": output / "bridge-summary.json"})
        if (output / "bridge-summary.json").is_file():
            summary = json.loads((output / "bridge-summary.json").read_text(encoding="utf-8"))
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        after, source_after = runtime(keys), source()
        child = summary.get("environment", {}) if summary else {}
        matches = bool(child) and all((child["analysis_allocation_id"] == allocation,
            child["ppid"] == os.getpid(), child["hostname"] == observed["hostname"],
            child["machine"] == observed["machine"], child["kernel_release"] == observed["kernel"],
            child["python_executable"] == observed["python_executable"], child["python"].split()[0] == observed["python_version"],
            child["numpy"] == observed["numpy_version"], child["numpy_module_file"] == observed["numpy_file"],
            child["cpu_affinity"] == observed["cpu_affinity"], child["thread_environment"] == observed["thread_environment"]))
        exit_code = record["exit_code"] if record else None
        unchanged = after == observed and source_after == source_before
        inputs_unchanged = record is not None and record["input_state_before"] == record["input_state_after"]
        completed = (exit_code == 0 and failure is None and unchanged and inputs_unchanged and matches
                     and summary["all_requested_times_read"] and summary["all_independent_checks_passed"])
        write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(),
            "runtime": after, "source": source_after, "runtime_and_source_unchanged": unchanged,
            "allocation_id_after": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
            "child_runtime_and_allocation_match": matches, "recorded_inputs_unchanged": inputs_unchanged,
            "actual_child_exit_code": exit_code, "failure": failure,
            "status": "COMPLETED" if completed else "FAILED_OR_INCOMPLETE",
            "scientific_status": summary["scientific_status"] if summary else "NOT_READ"})
    return 0 if completed else exit_code if exit_code not in (0, None) else 3


if __name__ == "__main__":
    raise SystemExit(main())
