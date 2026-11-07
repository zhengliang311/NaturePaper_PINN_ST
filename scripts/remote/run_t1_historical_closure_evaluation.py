#!/usr/bin/env python3
"""One admitted whole-event (or shared-side) allocation, without retries."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys

REPO = Path(__file__).resolve().parents[2]
CONFIG = "configs/physics/t1_historical_closure_independent_evaluation_design.json"
ROLE = "NEW_INDEPENDENT_CONDITIONAL_ACTION_EVALUATION"
ACK = "ACK_SERVER_ONLY_T1_HISTORICAL_CLOSURE_EVALUATION"


def identity(mode, index):
    if mode == "event" and type(index) is int and 0 <= index < 400:
        return {"mode": mode, "event_index": index, "event_id": f"CLOSURE_Q3_{index:04d}", "role": ROLE}
    if mode == "sides" and index is None:
        return {"mode": mode, "role": ROLE}
    raise ValueError("one fixed mother event or the two shared side components required")


def component_names(mode):
    return ("KEEP", "CUTOFF1536") if mode == "event" else ("S2_LOW_CUTOFF1536", "S2_HIGH_CUTOFF1536")


def summary_complete(summary, expected_identity, commit):
    return (isinstance(summary, dict) and summary.get("status") == "COMPLETE"
            and summary.get("all_requested_checks_passed") is True and summary.get("error") is None
            and summary.get("source_commit") == commit
            and all(summary.get(k) == v for k, v in expected_identity.items()))


def constructor_artifacts(root, mode):
    paths = {"summary": root / "constructor-summary.json", "readout": root / "constructor-readout.json",
             "log": root / "run.log"}
    paths.update({name: root / "components" / f"{name}_boundaries.json" for name in component_names(mode)})
    if mode == "event":
        paths.update({name: root / f"{name}.json" for name in ("visible-packet", "selection", "event-truth")})
    return paths


def run_dependencies():
    """Load the remote matchers explicitly: the evidence helper prepends scripts/."""
    import run_t1_signal_reference_attempt as evidence

    path = Path(__file__).with_name("run_t1_two_signal_supply_loss_reference.py")
    spec = importlib.util.spec_from_file_location("historical_closure_remote_matchers", path)
    matchers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(matchers)
    for module, names in ((evidence, ("_process_evidence", "_utc_now", "runtime", "source", "write")),
                          (matchers, ("child_matches", "inputs_unchanged"))):
        if not all(callable(getattr(module, name, None)) for name in names):
            raise ImportError("the actual parent runtime dependency is incomplete")
    return evidence, matchers


def check_runtime_imports():
    evidence, matchers = run_dependencies()
    return {"evidence_module": str(Path(evidence.__file__).resolve()),
            "matchers_module": str(Path(matchers.__file__).resolve()),
            "required_callables_available": True, "new_traffic_solutions": 0}


def run(args):
    evidence, matchers = run_dependencies()
    _process_evidence, _utc_now = evidence._process_evidence, evidence._utc_now
    runtime, source, write = evidence.runtime, evidence.source, evidence.write
    child_matches, inputs_unchanged = matchers.child_matches, matchers.inputs_unchanged

    ident = identity(args.mode, args.event_index)
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if (platform.system() != "Linux" or config != REPO / CONFIG or output.is_relative_to(REPO)
            or not profile_path.is_relative_to(REPO) or args.cpu < 0 or not args.run_id or not args.allocation_id):
        raise ValueError("fixed source configuration, current host profile and isolated server output required")
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if profile["design_path"] != CONFIG or design["sampling"]["event_count"] != 400:
        raise ValueError("profile or fixed population differs")
    expected = {**profile["expected_runtime"], "cpu_affinity": [args.cpu]}
    thread_keys = list(expected["thread_environment"])
    if any(expected["thread_environment"].get(k) != "1" for k in
           ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")):
        raise ValueError("each physical allocation must be single-threaded")
    output.mkdir(parents=True, exist_ok=False)
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = args.allocation_id
    os.environ["T1_MEASUREMENT_ALLOCATION_ID"] = args.allocation_id
    observed, before = runtime(thread_keys), source()
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = not mismatch and before["commit"] == args.source_commit and not before["dirty"]
    common = {**ident, "run_id": args.run_id, "allocation_id": args.allocation_id,
        "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
        "runtime_profile": str(profile_path), "evidence_scope": design["scope"],
        "scientific_budget": design["budget"], "scientific_auto_retry": 0,
        "not_applicable": {"gpu": "NA_CPU_ONLY", "checkpoint": "NA_NO_TRAINING"}}
    write(output / "preflight.json", {**common, "source": before, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    constructed, independent = output / "constructor-results", output / "independent-analysis"
    inputs = {"design": config, "runtime_profile": profile_path,
              "physical_design": REPO / design["physical_design_path"],
              "population_design": REPO / design["supply_population_path"]}
    ctor_outputs = constructor_artifacts(constructed, args.mode)
    independent_outputs = {"summary": independent / "independent-summary.json",
        "readout": independent / "independent-readout.json",
        "scientific": independent / ("scientific-event.json" if args.mode == "event" else "scientific-sides.json")}
    stage_args = ["--config", str(config), "--source-commit", args.source_commit,
                  "--allocation-id", args.allocation_id, "--mode", args.mode]
    if args.mode == "event":
        stage_args += ["--event-index", str(args.event_index)]
    stages = [
        ("construction", "run_t1_historical_closure_evaluation.py",
         ["--output-dir", str(constructed), "--server-execution-ack", ACK], inputs, ctor_outputs,
         "measurement_allocation_id"),
        ("independent", "analyze_t1_historical_closure_evaluation.py",
         ["--input-dir", str(constructed), "--output-dir", str(independent)],
         {**inputs, **{"constructed_" + k: v for k, v in ctor_outputs.items()}}, independent_outputs,
         "analysis_allocation_id")]
    records, summaries, matches, failure = [], [], [], None
    try:
        if not admitted:
            raise ValueError("current clean source and per-host runtime admission failed")
        for index, (stage, script, extra, in_paths, out_paths, allocation_key) in enumerate(stages):
            if not all(path.is_file() for path in in_paths.values()):
                raise RuntimeError(f"{stage} input missing; child not started")
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), *stage_args, *extra],
                cwd=REPO, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / f"{index}-stdout.log", stderr_path=output / f"{index}-stderr.log",
                metadata_path=output / f"{index}-process.json", process_role=stage.upper(),
                input_paths=in_paths, input_root=Path(os.path.commonpath([str(p.parent) for p in in_paths.values()])),
                output_paths=out_paths)
            records.append(record)
            summary = json.loads(out_paths["summary"].read_text(encoding="utf-8")) if out_paths["summary"].is_file() else None
            summaries.append(summary)
            match = child_matches(summary, observed, args.allocation_id, allocation_key)
            matches.append(match)
            if (record["exit_code"] != 0 or not inputs_unchanged(record) or not match
                    or not summary_complete(summary, ident, args.source_commit)
                    or summary.get("actual_new_reference_count" if stage == "construction"
                                   else "actual_physical_readout_count") != 2
                    or not all(p.is_file() for p in out_paths.values())
                    or runtime(thread_keys) != observed or source() != before):
                raise RuntimeError(f"{stage} failed, partial, or source/input/allocation changed; no retry")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, source_post = runtime(thread_keys), source()
    unchanged = (after == observed and source_post == before
        and os.environ.get("T1_REFERENCE_ALLOCATION_ID") == args.allocation_id
        and os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") == args.allocation_id)
    complete = admitted and len(records) == 2 and failure is None and unchanged and all(matches)
    exits = {stage[0]: records[i]["exit_code"] if i < len(records) else None for i, stage in enumerate(stages)}
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": source_post, "runtime_and_source_unchanged": unchanged,
        "allocation_id_after": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
        "child_runtime_and_allocation_match": matches, "child_inputs_unchanged": [inputs_unchanged(r) for r in records],
        "actual_child_exit_codes": exits, "actual_construction_exit_code": exits["construction"],
        "actual_independent_exit_code": exits["independent"], "process_record_failure": failure,
        "all_requested_checks_passed": complete, "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


def supervise(args, argv):
    """Record the real parent exit for the scheduler's single write-once attempt."""
    ident = identity(args.mode, args.event_index)
    target, output = args.parent_receipt_dir.resolve(), args.output_dir.resolve()
    if (platform.system() != "Linux" or target.is_relative_to(REPO) or target == output
            or target.is_relative_to(output) or output.is_relative_to(target)):
        raise ValueError("server receipt and output must be separate external directories")
    target.mkdir(parents=True, exist_ok=False)
    command = [sys.executable, "-B", str(Path(__file__).resolve()), *[x for x in argv if x != "--supervise"]]
    receipt = {**ident, "source_commit": args.source_commit, "run_id": args.run_id,
        "allocation_id": args.allocation_id, "command": command, "parent_pid": None,
        "actual_parent_exit_code": None, "error": None, "status": "NOT_STARTED",
        "started_at_utc": datetime.now(timezone.utc).isoformat()}
    process = None
    try:
        if output.exists():
            raise FileExistsError("original output already exists; refuse duplicate attempt")
        with (target / "parent-stdout.log").open("xb") as stdout, (target / "parent-stderr.log").open("xb") as stderr:
            process = subprocess.Popen(command, cwd=REPO, env=dict(os.environ), stdin=subprocess.DEVNULL,
                stdout=stdout, stderr=stderr, start_new_session=True)
            receipt["parent_pid"] = process.pid
            # Technical ceiling only: each scientific child enforces its smaller fixed budget.
            try:
                receipt["actual_parent_exit_code"] = process.wait(timeout=240 if args.mode == "event" else 180)
                receipt["status"] = "PARENT_EXITED"
            except subprocess.TimeoutExpired:
                receipt["status"] = "TECHNICAL_TIMEOUT"
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    receipt["actual_parent_exit_code"] = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    receipt["actual_parent_exit_code"] = process.wait()
    except Exception as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)}
        receipt["status"] = "REFUSED_EXISTING_OUTPUT" if isinstance(exc, FileExistsError) else "LAUNCH_OR_WAIT_FAILED"
    receipt["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    with (target / "parent-exit.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
    return 0 if receipt["status"] == "PARENT_EXITED" and receipt["actual_parent_exit_code"] == 0 else 3


def main():
    if sys.argv[1:] == ["--check-runtime-imports"]:
        print(json.dumps(check_runtime_imports()))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-runtime-imports", action="store_true",
                        help="Use alone to import the actual parent dependencies without traffic or file writes")
    for name in ("config", "runtime-profile", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    for name in ("source-commit", "run-id", "allocation-id"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--mode", choices=("event", "sides"), required=True)
    parser.add_argument("--event-index", type=int)
    parser.add_argument("--cpu", type=int, required=True)
    parser.add_argument("--supervise", action="store_true")
    parser.add_argument("--parent-receipt-dir", type=Path)
    args = parser.parse_args()
    if args.supervise and args.parent_receipt_dir is None:
        parser.error("--supervise requires --parent-receipt-dir")
    return supervise(args, sys.argv[1:]) if args.supervise else run(args)


if __name__ == "__main__":
    raise SystemExit(main())
