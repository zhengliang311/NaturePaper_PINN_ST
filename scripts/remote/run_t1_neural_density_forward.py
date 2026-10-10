#!/usr/bin/env python3
"""One server GPU allocation for a known-supply neural forward and readout."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
REPO = Path(__file__).resolve().parents[2]
DESIGN = REPO / "configs/physics/t1_neural_density_forward_development_design.json"
PROFILE = REPO / "configs/environments/t1_neural_density_gpu_runtime.json"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "PYTHONNOUSERSITE",
               "PYTHONHASHSEED", "CUDA_VISIBLE_DEVICES", "CUBLAS_WORKSPACE_CONFIG")


def neural_runtime():
    """Apply the declared eager policy and observe the current CUDA workload runtime."""
    import torch
    from run_t1_signal_reference_attempt import runtime
    torch.set_default_dtype(torch.float64)
    torch.set_num_threads(1)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    devices = []
    if torch.cuda.is_available():
        for index in range(torch.cuda.device_count()):
            prop = torch.cuda.get_device_properties(index)
            devices.append({"visible_index": index, "name": prop.name, "uuid": str(prop.uuid),
                "compute_capability": [prop.major, prop.minor], "total_memory_bytes": prop.total_memory,
                "sm_count": prop.multi_processor_count})
    driver = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"], text=True).splitlines()[0].strip()
    return {**runtime(list(THREAD_KEYS)), "torch_version": torch.__version__, "torch_file": torch.__file__,
        "torch_cuda": torch.version.cuda, "cuda_available": torch.cuda.is_available(),
        "visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"), "gpu_properties": devices,
        "driver_version": driver, "default_dtype": str(torch.get_default_dtype()),
        "deterministic": torch.are_deterministic_algorithms_enabled(),
        "cudnn_benchmark": torch.backends.cudnn.benchmark,
        "cudnn_deterministic": torch.backends.cudnn.deterministic,
        "matmul_tf32": torch.backends.cuda.matmul.allow_tf32, "cudnn_tf32": torch.backends.cudnn.allow_tf32,
        "threads": [torch.get_num_threads(), torch.get_num_interop_threads()]}


def child_current(summary, observed, allocation, commit):
    """Check this child's actual runtime/allocation, not a historical CPU admission."""
    return (summary is not None and summary.get("runtime_before") == observed
            and summary.get("runtime_after") == observed and summary.get("allocation_id") == allocation
            and summary.get("source_commit") == commit and summary.get("ppid") == os.getpid())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if platform.system() != "Linux" or config != DESIGN or profile_path != PROFILE or output.is_relative_to(REPO):
        raise ValueError("the neural forward requires its fixed server design/profile and new external directory")
    from run_t1_signal_reference_attempt import _process_evidence, _utc_now, source, write
    from remote.run_t1_two_signal_supply_loss_reference import inputs_unchanged
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if REPO / design["runtime_profile_path"] != profile_path or profile["design_path"] != config.relative_to(REPO).as_posix():
        raise ValueError("the workload and GPU profile do not match")
    output.mkdir(parents=True, exist_ok=False)
    allocation = "t1-neural-gpu-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    common = {"run_id": "t1-neural-forward-" + uuid.uuid4().hex, "allocation_id": allocation,
        "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "budget": design["budget"],
        "scientific_config": str(config), "runtime_profile": str(profile_path), "evidence_scope": design["scope"]}
    observed, initial_source = neural_runtime(), source()
    expected = profile["expected_runtime"]
    mismatch = {key: {"expected": expected.get(key), "actual": observed.get(key)}
                for key in set(expected) | set(observed) if expected.get(key) != observed.get(key)}
    admitted = not mismatch and initial_source["commit"] == args.source_commit and not initial_source["dirty"]
    write(output / "preflight.json", {**common, "source": initial_source, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    reference = Path(design["reference_path"])
    receipt_path = Path(design["reference_completion_path"])
    inputs = {"design": config, "base_design": REPO / design["base_design_path"],
              "runtime_profile": profile_path, "reference": reference, "reference_completion": receipt_path}
    training, analysis = output / "neural-results", output / "independent-analysis"
    records, summaries, matches, failure = [], [], [], None
    commands = [("run_t1_neural_density_forward.py", ["--output-dir", str(training)],
                 training / "training-summary.json", "NEURAL_KNOWN_SUPPLY_FORWARD"),
                ("analyze_t1_neural_density_forward.py", ["--training-dir", str(training), "--output-dir", str(analysis)],
                 analysis / "independent-summary.json", "INDEPENDENT_NEURAL_DENSITY_READOUT")]
    try:
        if not admitted:
            raise ValueError("current neural source or GPU runtime is not admitted")
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        if (receipt.get("status") != "COMPLETED" or receipt.get("source", {}).get("commit") != design["reference_source_commit"]
                or receipt.get("actual_child_exit_code") != 0 or receipt.get("actual_independent_exit_code") != 0):
            raise ValueError("the existing training reference is not the registered completed input")
        for index, (script, extra, summary_path, role) in enumerate(commands):
            if index:
                if not (training / "trained-state.pt").is_file():
                    raise RuntimeError("no preserved neural state is available for independent readout")
                inputs = {**inputs, "trained_state": training / "trained-state.pt",
                          "training_summary": training / "training-summary.json"}
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), "--config", str(config),
                           "--reference-path", str(reference), *extra],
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
                raise RuntimeError("child input, runtime, allocation or actual-exit evidence is incomplete")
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
        "child_inputs_unchanged": [inputs_unchanged(r) for r in records],
        "actual_child_exit_code": records[0]["exit_code"] if records else None,
        "actual_independent_exit_code": records[1]["exit_code"] if len(records) == 2 else None,
        "process_record_failure": failure, "execution_complete": complete,
        "physical_validation": False, "full_t1_gp2_or_pinn_benefit": False,
        "scientific_status": "FORWARD_READOUT_COMPLETE_NOT_PHYSICS_QUALIFIED" if complete else "PARTIAL",
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
