#!/usr/bin/env python3
"""Current GPU allocation for a local neural front and independent readout."""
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
sys.path.insert(0, str(Path(__file__).resolve().parent))
DESIGN = REPO / "configs/physics/t1_neural_moving_front_development_design.json"
PROFILE = REPO / "configs/environments/t1_neural_moving_front_gpu_runtime.json"
ACTIVE_DESIGN = REPO / "configs/physics/t1_neural_active_supply_front_development_design.json"
ACTIVE_PROFILE = REPO / "configs/environments/t1_neural_active_supply_front_gpu_runtime.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if (platform.system() != "Linux" or (config, profile_path) not in ((DESIGN, PROFILE), (ACTIVE_DESIGN, ACTIVE_PROFILE))
            or output.is_relative_to(REPO)):
        raise ValueError("fixed local-front design/profile and a new external server directory required")
    from remote.run_t1_neural_density_forward import child_current, neural_runtime
    from remote.run_t1_signal_reference_attempt import _process_evidence, _utc_now, source, write
    from remote.run_t1_two_signal_supply_loss_reference import inputs_unchanged
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if (REPO / design["runtime_profile_path"] != profile_path
            or profile["design_path"] != config.relative_to(REPO).as_posix()):
        raise ValueError("workload profile does not identify this design")
    output.mkdir(parents=True, exist_ok=False)
    allocation = "t1-neural-front-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    common = {"run_id": "t1-neural-front-" + uuid.uuid4().hex, "allocation_id": allocation,
        "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "budget": design["budget"],
        "scientific_config": str(config), "runtime_profile": str(profile_path), "evidence_scope": design["scope"]}
    observed, initial_source = neural_runtime(), source()
    expected = profile["expected_runtime"]
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = not mismatch and initial_source["commit"] == args.source_commit and not initial_source["dirty"]
    write(output / "preflight.json", {**common, "source": initial_source, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    training, analysis = output / "neural-results", output / "independent-analysis"
    inputs = {"design": config, "runtime_profile": profile_path}
    records, summaries, matches, failure = [], [], [], None
    commands = [
        ("run_t1_neural_moving_front.py", ["--output-dir", str(training)],
         training / "training-summary.json", "NEURAL_LOCAL_SUPPLY_LOSS"),
        ("analyze_t1_neural_moving_front.py", ["--training-dir", str(training), "--output-dir", str(analysis)],
         analysis / "independent-summary.json", "INDEPENDENT_NEURAL_FRONT_READOUT"),
    ]
    try:
        if not admitted:
            raise ValueError("current source or GPU workload environment is not admitted")
        for index, (script, extra, summary_path, role) in enumerate(commands):
            if index:
                if not (training / "trained-state.pt").is_file():
                    raise RuntimeError("no preserved trained field for independent readout")
                inputs = {**inputs, "trained_state": training / "trained-state.pt",
                          "training_summary": training / "training-summary.json"}
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script),
                           "--config", str(config), *extra],
                cwd=REPO, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / f"{index}-stdout.log", stderr_path=output / f"{index}-stderr.log",
                metadata_path=output / f"{index}-process.json", process_role=role,
                input_paths=inputs, input_root=Path(os.path.commonpath([str(p.parent) for p in inputs.values()])),
                output_paths={"summary": summary_path})
            records.append(record)
            summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
            summaries.append(summary)
            match = child_current(summary, observed, allocation, args.source_commit)
            matches.append(match)
            if not (record["exit_code"] in (0, 2) and match and inputs_unchanged(record)
                    and neural_runtime() == observed and source() == initial_source):
                raise RuntimeError("current child input/runtime/allocation or actual-exit record is incomplete")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, final_source = neural_runtime(), source()
    unchanged = (after == observed and final_source == initial_source
                 and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == allocation)
    complete = (admitted and len(records) == 2 and all(matches) and unchanged and failure is None
        and all(row["exit_code"] == 0 and inputs_unchanged(row) for row in records)
        and summaries[0].get("scientific_status") == "OPTIMIZATION_COMPLETE"
        and summaries[1].get("readout_complete") is True)
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": final_source, "runtime_and_source_unchanged": unchanged,
        "child_runtime_and_allocation_match": matches,
        "child_inputs_unchanged": [inputs_unchanged(row) for row in records],
        "actual_child_exit_code": records[0]["exit_code"] if records else None,
        "actual_independent_exit_code": records[1]["exit_code"] if len(records) == 2 else None,
        "process_record_failure": failure, "execution_complete": complete,
        "physical_validation": False, "full_corridor_or_gp2_or_pinn_benefit": False,
        "scientific_status": "LOCAL_FRONT_READOUT_COMPLETE" if complete else "PARTIAL",
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
