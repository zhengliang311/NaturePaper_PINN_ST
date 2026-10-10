#!/usr/bin/env python3
"""Read the completed local-front training state in a new server allocation."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
DESIGN = REPO / "configs/physics/t1_neural_moving_front_development_design.json"
PROFILE = REPO / "configs/environments/t1_neural_moving_front_gpu_runtime.json"
TRAINING_RUN = Path("/home/erzhu419/NaturePaper_PINN_ST_runs/t1_front_e2a7b9c_r1")
TRAINING_COMMIT = "e2a7b9c7b2f49763eb7c2b7e0a187e4ab97a8327"


def completed_training(records, observed, steps):
    """Use the successful training child, not the failed combined completion."""
    pre, host, child, summary = records
    return (pre.get("admitted") is True and pre.get("source", {}).get("commit") == TRAINING_COMMIT
        and pre.get("source", {}).get("dirty") is False
        and host.get("source") == pre.get("source") and host.get("runtime_and_source_unchanged") is True
        and host.get("actual_child_exit_code") == child.get("exit_code") == 0
        and host.get("child_runtime_and_allocation_match", [])[:1] == [True]
        and host.get("child_inputs_unchanged", [])[:1] == [True]
        and child.get("input_state_before") == child.get("input_state_after")
        and summary.get("scientific_status") == "OPTIMIZATION_COMPLETE"
        and summary.get("completed_steps") == steps and summary.get("error") is None
        and summary.get("source_commit") == TRAINING_COMMIT
        and summary.get("allocation_id") == host.get("allocation_id") == pre.get("allocation_id")
        and summary.get("ppid") == host.get("parent_pid")
        and summary.get("runtime_before") == summary.get("runtime_after") == pre.get("runtime") == host.get("runtime") == observed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve()
    if platform.system() != "Linux" or output.is_relative_to(REPO) or output.is_relative_to(TRAINING_RUN):
        raise ValueError("a new external server directory separate from the original training is required")
    from remote.run_t1_neural_density_forward import child_current, neural_runtime
    from remote.run_t1_signal_reference_attempt import _process_evidence, _utc_now, source, write
    from remote.run_t1_two_signal_supply_loss_reference import inputs_unchanged
    config = json.loads(DESIGN.read_text(encoding="utf-8"))
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=False)
    allocation = "t1-neural-front-readout-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    observed, before_source = neural_runtime(), source()
    expected = profile["expected_runtime"]
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = not mismatch and before_source["commit"] == args.source_commit and not before_source["dirty"]
    common = {"run_id": "t1-neural-front-readout-" + uuid.uuid4().hex, "allocation_id": allocation,
        "started_at_utc": _utc_now(), "parent_pid": os.getpid(), "training_run": str(TRAINING_RUN),
        "training_source_commit": TRAINING_COMMIT, "new_training_steps": 0,
        "budget_seconds": config["independent"]["wall_seconds"]}
    write(output / "preflight.json", {**common, "admitted": admitted, "runtime": observed,
        "source": before_source, "runtime_mismatch": mismatch})
    inputs = {"design": DESIGN, "profile": PROFILE, "old_preflight": TRAINING_RUN / "preflight.json",
        "old_completion": TRAINING_RUN / "host-completion.json", "old_training_process": TRAINING_RUN / "0-process.json",
        "training_summary": TRAINING_RUN / "neural-results/training-summary.json",
        "trained_state": TRAINING_RUN / "neural-results/trained-state.pt"}
    record, summary, failure, old_match, match = None, None, None, False, False
    analysis = output / "independent-analysis"
    try:
        if not admitted:
            raise RuntimeError("current source or GPU environment does not match the fixed readout")
        old = [json.loads(inputs[k].read_text(encoding="utf-8")) for k in
               ("old_preflight", "old_completion", "old_training_process", "training_summary")]
        old_match = completed_training(old, observed, config["training"]["steps"])
        if not old_match:
            raise ValueError("the original successful training child is not supported by its actual records")
        record = _process_evidence(arguments=[sys.executable, "-B", str(REPO / "scripts/analyze_t1_neural_moving_front.py"),
            "--config", str(DESIGN), "--training-dir", str(TRAINING_RUN / "neural-results"),
            "--completed-training-run", str(TRAINING_RUN), "--output-dir", str(analysis)],
            cwd=REPO, environment=dict(os.environ), evidence_root=output, stdout_path=output / "0-stdout.log",
            stderr_path=output / "0-stderr.log", metadata_path=output / "0-process.json",
            process_role="INDEPENDENT_PRESERVED_NEURAL_FRONT_READOUT", input_paths=inputs,
            input_root=Path(os.path.commonpath([str(p.parent) for p in inputs.values()])),
            output_paths={"summary": analysis / "independent-summary.json"})
        if (analysis / "independent-summary.json").is_file():
            summary = json.loads((analysis / "independent-summary.json").read_text(encoding="utf-8"))
        match = child_current(summary, observed, allocation, args.source_commit)
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, after_source = neural_runtime(), source()
    unchanged = after == observed and after_source == before_source
    complete = bool(admitted and old_match and record and record["exit_code"] == 0 and match
        and inputs_unchanged(record) and unchanged and failure is None and summary.get("readout_complete") is True)
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "source": after_source,
        "runtime": after, "runtime_and_source_unchanged": unchanged, "original_training_supported": old_match,
        "child_runtime_and_allocation_match": match, "child_inputs_unchanged": inputs_unchanged(record) if record else None,
        "actual_independent_exit_code": record["exit_code"] if record else None,
        "process_record_failure": failure, "execution_complete": complete,
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE", "physical_validation": False})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
