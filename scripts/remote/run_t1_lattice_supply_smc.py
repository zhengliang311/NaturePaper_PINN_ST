#!/usr/bin/env python3
"""Run one paired-branch panel and its independent readout in one allocation."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import uuid

from run_t1_two_signal_supply_loss_reference import child_matches, inputs_unchanged
from run_t1_signal_reference_attempt import REPO, _process_evidence, _utc_now, runtime, source, write


def panel_identity(index):
    if index not in range(12):
        raise ValueError("panel-index must select one of the twelve fixed identities")
    return index // 4, (index // 2) % 2, (32, 64)[index % 2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "runtime-profile", "dataset-dir", "output-dir"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--panel-index", type=int, required=True)
    parser.add_argument("--cpu", type=int, required=True)
    args = parser.parse_args()
    ii, di, n = panel_identity(args.panel_index)
    config, profile_path, output = args.config.resolve(), args.runtime_profile.resolve(), args.output_dir.resolve()
    if (platform.system() != "Linux" or output.is_relative_to(REPO)
            or config != REPO / "configs/physics/t1_lattice_supply_smc_development_design.json"):
        raise ValueError("fixed lattice SMC requires Linux and an isolated external output")
    design = json.loads(config.read_text(encoding="utf-8"))
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if REPO / design["runtime_profile_path"] != profile_path or profile["design_path"] != config.relative_to(REPO).as_posix():
        raise ValueError("fixed runtime profile differs")
    dataset = args.dataset_dir.resolve()
    if dataset != Path(design["dataset_run_dir"]):
        raise ValueError("only the existing inference dataset is admitted")
    output.mkdir(parents=True, exist_ok=False)
    allocation = "t1-lattice-panel-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation
    expected = {**profile["expected_runtime"], "cpu_affinity": [args.cpu]}
    keys = list(expected["thread_environment"])
    observed, initial_source = runtime(keys), source()
    mismatch = {k: {"expected": expected.get(k), "actual": observed.get(k)}
                for k in set(expected) | set(observed) if expected.get(k) != observed.get(k)}
    admitted = not mismatch and initial_source["commit"] == args.source_commit and not initial_source["dirty"]
    common = {"run_id": "t1-lattice-" + uuid.uuid4().hex, "allocation_id": allocation,
        "panel_index": args.panel_index, "panel_id": f"P{args.panel_index:03d}",
        "issue_index": ii, "design_index": di, "n_particles": n,
        "parent_pid": os.getpid(), "started_at_utc": _utc_now(), "scientific_config": str(config),
        "runtime_profile": str(profile_path), "evidence_scope": design["scope"],
        "scientific_budget": {"constructor_seconds": design["budget"]["constructor_wall_seconds_by_particle_count"][str(n)],
                              "independent_seconds": design["budget"]["independent_wall_seconds_by_particle_count"][str(n)],
                              "peak_rss_mib": 512, "callbacks": 114*n, "forecasts": 2*n},
        "evaluation_labels_opened": False, "numerical_agreement": None}
    write(output / "preflight.json", {**common, "source": initial_source, "runtime": observed,
                                      "runtime_mismatch": mismatch, "admitted": admitted})
    inputs = {"design": config, "runtime_profile": profile_path,
        "base_design": REPO / design["base_design_path"],
        "population_design": REPO / design["population_design_path"],
        "inference_inputs": dataset / design["input_path"]}
    construction, independent = output / "smc-results", output / "independent-analysis"
    commands = [
        ("run_t1_lattice_supply_smc.py", ["--output-dir", str(construction),
         "--server-execution-ack", "ACK_SERVER_ONLY_T1_LATTICE_SUPPLY_SMC"],
         construction / "smc-summary.json", construction / "smc-readout.json", "measurement_allocation_id"),
        ("analyze_t1_lattice_supply_smc.py", ["--input-dir", str(construction), "--output-dir", str(independent)],
         independent / "independent-summary.json", independent / "verified-panel.json", "analysis_allocation_id")]
    records, summaries, matches, failure = [], [], [], None
    try:
        if not admitted:
            raise ValueError("current source or runtime not admitted")
        for index, (script, extra, summary_path, readout_path, allocation_key) in enumerate(commands):
            if index:
                inputs.update(constructor_summary=commands[0][2], constructor_readout=commands[0][3])
                for name in ("forward-records.jsonl", "likelihood-calls.jsonl", "transitions.jsonl"):
                    inputs[name] = construction / name
            record = _process_evidence(
                arguments=[sys.executable, "-B", str(REPO / "scripts" / script), "--config", str(config),
                    "--dataset-dir", str(dataset), "--source-commit", args.source_commit,
                    "--allocation-id", allocation, "--panel-index", str(args.panel_index), *extra],
                cwd=REPO, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / f"{index}-stdout.log", stderr_path=output / f"{index}-stderr.log",
                metadata_path=output / f"{index}-process.json",
                process_role="CONSTRUCTION" if not index else "INDEPENDENT_READOUT",
                input_paths=inputs, input_root=Path(os.path.commonpath([str(p.parent) for p in inputs.values()])),
                output_paths={"summary": summary_path, "readout": readout_path})
            records.append(record)
            summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.is_file() else None
            summaries.append(summary)
            match = child_matches(summary, observed, allocation, allocation_key)
            matches.append(match)
            if (not match or record["exit_code"] not in (0, 2) or not inputs_unchanged(record)
                    or summary.get("source_commit") != args.source_commit
                    or runtime(keys) != observed or source() != initial_source):
                raise RuntimeError("child actual exit, inputs/source or allocation environment differs")
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
    after, final_source = runtime(keys), source()
    unchanged = after == observed and final_source == initial_source
    complete = (admitted and len(records) == 2 and all(matches) and unchanged and failure is None
        and all(r["exit_code"] == 0 and inputs_unchanged(r) for r in records)
        and all(s.get("all_requested_checks_passed") is True and s.get("error") is None for s in summaries))
    write(output / "host-completion.json", {**common, "finished_at_utc": _utc_now(), "runtime": after,
        "source": final_source, "runtime_and_source_unchanged": unchanged,
        "child_runtime_and_allocation_match": matches, "child_inputs_unchanged": [inputs_unchanged(r) for r in records],
        "actual_child_exit_code": records[0]["exit_code"] if records else None,
        "actual_independent_exit_code": records[1]["exit_code"] if len(records) == 2 else None,
        "process_record_failure": failure, "all_requested_checks_passed": complete,
        "status": "COMPLETED" if complete else "FAILED_OR_INCOMPLETE"})
    return 0 if complete else 3


if __name__ == "__main__":
    raise SystemExit(main())
