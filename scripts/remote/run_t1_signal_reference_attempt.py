#!/usr/bin/env python3
"""Record one server-only T1 signal reference development attempt."""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import uuid
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
from run_m_core_host_roster_v01 import (  # noqa: E402
    _canonical_bytes,
    _exclusive_write,
    _process_evidence,
    _utc_now,
)

DESIGN = REPO / "configs/physics/t1_physical_signal_merge_diverge_ltm_ctm_v0.1.json"
RUNNER = REPO / "scripts/run_t1_physical_signal_merge_diverge_ltm_ctm_v01.py"
ACK = "ACK_SERVER_ONLY_T1_PHYSICAL_SIGNAL_V01"
REFINEMENT_DESIGN = REPO / "configs/physics/t1_signal_refinement_development_design.json"
QUARTER_DESIGN = REPO / "configs/physics/t1_signal_quarter_second_development_design.json"
REFINEMENT_RUNNER = REPO / "scripts/run_t1_signal_refinement_diagnostic.py"
REFINEMENT_ACK = "ACK_SERVER_ONLY_T1_SIGNAL_REFINEMENT"
CONTINUOUS_DESIGN = REPO / "configs/physics/t1_signalized_link_continuous_reference_development_design.json"
CONTINUOUS_RUNNER = REPO / "scripts/run_t1_signalized_link_continuous_reference.py"
CONTINUOUS_ACK = "ACK_SERVER_ONLY_T1_CONTINUOUS_SIGNAL_LINK"
GEOMETRY_DESIGN = REPO / "configs/physics/t1_continuous_geometry_graph_readout_design.json"
GEOMETRY_RUNNER = REPO / "scripts/run_t1_continuous_geometry_graph.py"
GEOMETRY_ACK = "ACK_SERVER_ONLY_T1_CONTINUOUS_GEOMETRY_GRAPH"
JUMP_DESIGN = REPO / "configs/physics/t1_continuous_jump_contacts_readout_design.json"
JUMP_RUNNER = REPO / "scripts/run_t1_continuous_jump_contacts.py"
JUMP_ACK = "ACK_SERVER_ONLY_T1_FINITE_JUMP_CONTACTS"
CHARACTERISTIC_BANDS_DESIGN = REPO / "configs/physics/t1_continuous_characteristic_bands_readout_design.json"
CHARACTERISTIC_BANDS_RUNNER = REPO / "scripts/run_t1_continuous_characteristic_bands.py"
CHARACTERISTIC_BANDS_ACK = "ACK_SERVER_ONLY_T1_GRADIENT_CHARACTERISTIC_BANDS"
SOURCE_FIELD_DESIGN = REPO / "configs/physics/t1_continuous_source_field_coverage_readout_design.json"
SOURCE_FIELD_RUNNER = REPO / "scripts/run_t1_continuous_source_field_coverage.py"
SOURCE_FIELD_ACK = "ACK_SERVER_ONLY_T1_SOURCE_FIELD_COVERAGE"
CTM_COMPARISON_DESIGN = REPO / "configs/physics/t1_signalized_link_ctm_comparison_development_design.json"
CTM_COMPARISON_RUNNER = REPO / "scripts/run_t1_signalized_link_ctm_comparison.py"
CTM_COMPARISON_ACK = "ACK_SERVER_ONLY_T1_SIGNALIZED_LINK_CTM_COMPARISON"


def runtime(thread_keys: list[str]) -> dict[str, object]:
    return {
        "system": platform.system(),
        "machine": platform.machine(),
        "kernel": platform.release(),
        "hostname": platform.node(),
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "numpy_file": np.__file__,
        "float64_itemsize": np.dtype(np.float64).itemsize,
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "thread_environment": {key: os.environ.get(key) for key in thread_keys},
    }


def source() -> dict[str, object]:
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO, text=True)
    return {"commit": commit, "dirty": bool(dirty), "status_porcelain": dirty}


def write(path: Path, value: object) -> None:
    _exclusive_write(path, _canonical_bytes(value))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-profile", required=True, type=Path)
    parser.add_argument("--config", type=Path, default=DESIGN)
    parser.add_argument("--origin-run-dir", type=Path)
    parser.add_argument("--geometry-run-dir", type=Path)
    parser.add_argument("--jump-run-dir", type=Path)
    parser.add_argument("--bands-run-dir", type=Path)
    parser.add_argument("--source-field-run-dir", type=Path)
    parser.add_argument("--coverage-readout-dir", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    args = parser.parse_args()
    config_path = args.config.resolve()
    design = json.loads(config_path.read_text(encoding="utf-8"))
    origin = args.origin_run_dir.resolve() if args.origin_run_dir is not None else None
    geometry = args.geometry_run_dir.resolve() if args.geometry_run_dir is not None else None
    jump = args.jump_run_dir.resolve() if args.jump_run_dir is not None else None
    bands = args.bands_run_dir.resolve() if args.bands_run_dir is not None else None
    source_field = args.source_field_run_dir.resolve() if args.source_field_run_dir is not None else None
    coverage_readout = args.coverage_readout_dir.resolve() if args.coverage_readout_dir is not None else None
    if config_path == DESIGN:
        runner, ack, process_role = RUNNER, ACK, "T1_SIGNAL_REFERENCE_SIX_CELLS"
        scientific_inputs = {
            "signal_design": DESIGN,
            "base_design": REPO / design["base_config_path"],
        }
        origin_arguments = []
    elif config_path in (REFINEMENT_DESIGN, QUARTER_DESIGN):
        if origin is None:
            raise ValueError("the registered refinement requires --origin-run-dir")
        runner, ack, process_role = (
            REFINEMENT_RUNNER,
            REFINEMENT_ACK,
            "T1_SIGNAL_QUARTER_SECOND_SIX_CELLS"
            if config_path == QUARTER_DESIGN
            else "T1_SIGNAL_REFINEMENT_SIX_CELLS",
        )
        scientific_inputs = {
            "refinement_design": config_path,
            "signal_design": REPO / design["signal_design_path"],
            "base_design": REPO / design["base_design_path"],
            "origin_summary": origin / "run-summary.json",
        }
        origin_arguments = ["--origin-run-dir", str(origin)]
    elif config_path == CONTINUOUS_DESIGN:
        runner, ack, process_role = (
            CONTINUOUS_RUNNER, CONTINUOUS_ACK, "T1_CONTINUOUS_SIGNAL_LINK_TWO_ARMS"
        )
        scientific_inputs = {"continuous_link_design": config_path}
        origin_arguments = []
    elif config_path == GEOMETRY_DESIGN:
        if origin is None:
            raise ValueError("geometry readout requires the completed boundary directory")
        runner, ack, process_role = (
            GEOMETRY_RUNNER, GEOMETRY_ACK, "T1_EXISTING_BOUNDARY_GEOMETRY_READOUT"
        )
        scientific_inputs = {
            "geometry_design": config_path,
            "base_design": REPO / design["base_design_path"],
            "origin_summary": origin / "run-summary.json",
        }
        origin_arguments = ["--origin-run-dir", str(origin)]
    elif config_path == JUMP_DESIGN:
        if origin is None or geometry is None:
            raise ValueError("finite contacts require completed boundary and geometry directories")
        runner, ack, process_role = (
            JUMP_RUNNER, JUMP_ACK, "T1_EXISTING_BOUNDARY_FINITE_JUMP_CONTACT_READOUT"
        )
        scientific_inputs = {
            "jump_contact_design": config_path,
            "base_design": REPO / design["base_design_path"],
            "origin_summary": origin / "run-summary.json",
            "geometry_summary": geometry / "run-summary.json",
        }
        origin_arguments = ["--origin-run-dir", str(origin), "--geometry-run-dir", str(geometry)]
    elif config_path == CHARACTERISTIC_BANDS_DESIGN:
        if origin is None or geometry is None or jump is None:
            raise ValueError("characteristic bands require completed boundary, geometry and jump directories")
        runner, ack, process_role = (
            CHARACTERISTIC_BANDS_RUNNER,
            CHARACTERISTIC_BANDS_ACK,
            "T1_EXISTING_BOUNDARY_CHARACTERISTIC_BAND_READOUT",
        )
        scientific_inputs = {
            "characteristic_bands_design": config_path,
            "base_design": REPO / design["base_design_path"],
            "origin_summary": origin / "run-summary.json",
            "geometry_summary": geometry / "run-summary.json",
            "jump_summary": jump / "run-summary.json",
        }
        origin_arguments = [
            "--origin-run-dir", str(origin),
            "--geometry-run-dir", str(geometry),
            "--jump-run-dir", str(jump),
        ]
    elif config_path == SOURCE_FIELD_DESIGN:
        if origin is None or geometry is None or jump is None or bands is None:
            raise ValueError("source-field coverage requires completed boundary, geometry, jump and bands directories")
        runner, ack, process_role = (
            SOURCE_FIELD_RUNNER, SOURCE_FIELD_ACK, "T1_EXISTING_SOURCE_FIELD_COVERAGE_READOUT"
        )
        scientific_inputs = {
            "source_field_design": config_path,
            "base_design": REPO / design["base_design_path"],
            "origin_summary": origin / "run-summary.json",
            "geometry_summary": geometry / "run-summary.json",
            "jump_summary": jump / "run-summary.json",
            "bands_summary": bands / "run-summary.json",
        }
        origin_arguments = [
            "--origin-run-dir", str(origin), "--geometry-run-dir", str(geometry),
            "--jump-run-dir", str(jump), "--bands-run-dir", str(bands),
        ]
    elif config_path == CTM_COMPARISON_DESIGN:
        if origin is None or geometry is None or source_field is None or coverage_readout is None:
            raise ValueError("the CTM comparison requires its completed continuous references")
        proof = json.loads((coverage_readout / "host-completion.json").read_text(encoding="utf-8"))
        independent = json.loads((coverage_readout / "independent-summary.json").read_text(encoding="utf-8"))
        boundary = json.loads((origin / "run-summary.json").read_text(encoding="utf-8"))
        geometry_summary = json.loads((geometry / "run-summary.json").read_text(encoding="utf-8"))
        construction = json.loads((source_field / "run-summary.json").read_text(encoding="utf-8"))
        if (proof["source"]["commit"] != design["origin_source_field_independent_commit"]
                or proof["status"] != "COMPLETED" or proof["actual_child_exit_code"] != 0
                or proof["source_field_coverage_independently_verified"] is not True
                or independent["source_field_coverage_independently_verified"] is not True
                or independent["full_source_wave_lineage_closed"] is not False
                or boundary["source_commit"] != design["origin_source_commit"]
                or geometry_summary["source_commit"] != design["origin_geometry_source_commit"]
                or construction["source_commit"] != design["origin_source_field_construction_commit"]
                or Path(proof["input_paths"]["boundary_evidence"]).resolve()
                   != origin / "boundary-evidence.json"
                or Path(proof["input_paths"]["geometry_graph"]).resolve()
                   != geometry / "geometry-graph.json"
                or Path(proof["input_paths"]["constructed_coverage"]).resolve()
                   != source_field / "source-field-coverage.json"):
            raise ValueError("the comparison references are not the registered completed source field")
        runner, ack, process_role = (
            CTM_COMPARISON_RUNNER, CTM_COMPARISON_ACK, "T1_FIXED_INPUT_SINGLE_LINK_CTM_SIX_CELLS"
        )
        scientific_inputs = {
            "comparison_design": config_path, "base_design": REPO / design["base_design_path"],
            "origin_summary": origin / "run-summary.json",
            "boundary_evidence": origin / "boundary-evidence.json",
            "geometry_summary": geometry / "run-summary.json",
            "source_field_summary": source_field / "run-summary.json",
            "coverage_completion": coverage_readout / "host-completion.json",
            "coverage_independent_summary": coverage_readout / "independent-summary.json",
        }
        origin_arguments = ["--origin-run-dir", str(origin), "--geometry-run-dir", str(geometry),
                            "--source-field-run-dir", str(source_field),
                            "--coverage-readout-dir", str(coverage_readout)]
    else:
        raise ValueError("config must select a registered T1 reference design")
    profile_path = args.runtime_profile.resolve()
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    expected = profile["expected_runtime"]
    thread_keys = list(expected["thread_environment"])
    attempt = args.output_dir.resolve()
    if attempt.is_relative_to(REPO):
        raise ValueError("attempt output must be outside the source repository")
    attempt.mkdir(parents=True, exist_ok=False)
    run_id = "t1-signal-" + uuid.uuid4().hex
    allocation_id = "pinned-cpu-" + uuid.uuid4().hex
    os.environ["T1_REFERENCE_ALLOCATION_ID"] = allocation_id
    started = _utc_now()
    observed = runtime(thread_keys)
    source_pre = source()
    mismatch = {
        key: {"expected": expected.get(key), "actual": observed.get(key)}
        for key in set(expected) | set(observed)
        if expected.get(key) != observed.get(key)
    }
    scheduler = {key: os.environ[key] for key in ("SLURM_JOB_ID", "PBS_JOBID") if key in os.environ}
    not_applicable = {
        "gpu_uuid": {"value": "NA", "reason": "CPU_ONLY_NUMPY_REFERENCE"},
        "checkpoint": {"value": "NA", "reason": "NO_TRAINING_OR_CHECKPOINT"},
        "external_data": {"value": "NA", "reason": "SYNTHETIC_INPUTS_FROM_FIXED_CONFIGURATION"},
        "container_digest": {"value": "NA", "reason": "DECLARED_BARE_METAL_T1_RUNTIME"},
        "scheduler_id": scheduler or {"value": "NA", "reason": "UNSCHEDULED_PINNED_CPU_PROCESS"},
    }
    parent_run = (
        str(origin)
        if config_path in (REFINEMENT_DESIGN, QUARTER_DESIGN, GEOMETRY_DESIGN, JUMP_DESIGN,
                           CHARACTERISTIC_BANDS_DESIGN, SOURCE_FIELD_DESIGN, CTM_COMPARISON_DESIGN)
        else {"value": "NA", "reason": "NEW_T1_DEVELOPMENT_ATTEMPT"}
    )
    if config_path in (DESIGN, CONTINUOUS_DESIGN):
        not_applicable["parent_run"] = parent_run
    admitted = (
        not mismatch and source_pre["commit"] == args.source_commit and not source_pre["dirty"]
    )
    write(
        attempt / "preflight.json",
        {
            "run_id": run_id,
            "allocation_id": allocation_id,
            "parent_pid": os.getpid(),
            "started_at_utc": started,
            "runtime": observed,
            "runtime_mismatch": mismatch,
            "source": source_pre,
            "admitted_for_this_t1_attempt": admitted,
            "runtime_profile": str(profile_path),
            "not_applicable": not_applicable,
            "scientific_config": str(config_path),
            "parent_run": parent_run,
        },
    )
    if not admitted:
        write(
            attempt / "host-completion.json",
            {
                "run_id": run_id,
                "allocation_id": allocation_id,
                "parent_pid": os.getpid(),
                "finished_at_utc": _utc_now(),
                "status": "PRE_RUN_REFUSED",
                "runtime": observed,
                "source": source_pre,
                "actual_child_exit_code": {"value": "NA", "reason": "TRAFFIC_PROCESS_NOT_STARTED"},
                "not_applicable": not_applicable,
            },
        )
        return 3
    traffic = attempt / ("analysis-results" if config_path in (GEOMETRY_DESIGN, JUMP_DESIGN,
                                                             CHARACTERISTIC_BANDS_DESIGN,
                                                             SOURCE_FIELD_DESIGN) else "traffic-results")
    input_paths = {"runtime_profile": profile_path, **scientific_inputs}
    input_root = (
        REPO
        if config_path == DESIGN
        else Path(os.path.commonpath([str(path.parent) for path in input_paths.values()]))
    )
    record = None
    failure = None
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    try:
        record = _process_evidence(
            arguments=[
                sys.executable,
                str(runner),
                "--config",
                str(config_path),
                "--output-dir",
                str(traffic),
                "--source-commit",
                args.source_commit,
                "--server-execution-ack",
                ack,
                *origin_arguments,
            ],
            cwd=REPO,
            environment=dict(os.environ),
            evidence_root=attempt,
            stdout_path=attempt / "stdout.log",
            stderr_path=attempt / "stderr.log",
            metadata_path=attempt / "process.json",
            process_role=process_role,
            input_paths=input_paths,
            input_root=input_root,
            output_paths={
                "summary": traffic / "run-summary.json",
                "log": traffic / "run.log",
                **({"boundary_polynomials": traffic / "boundary-evidence.json"}
                   if config_path == CONTINUOUS_DESIGN
                   else {"geometry_graph": traffic / "geometry-graph.json",
                         "independent_summary": traffic / "independent-summary.json",
                         "independent_process": traffic / "independent-process.json"}
                   if config_path == GEOMETRY_DESIGN
                   else {"jump_contacts": traffic / "jump-contact-lineage.json",
                         "independent_summary": traffic / "independent-summary.json",
                         "independent_process": traffic / "independent-process.json"}
                   if config_path == JUMP_DESIGN
                   else {"characteristic_bands": traffic / "characteristic-bands.json",
                         "independent_summary": traffic / "independent-summary.json",
                         "independent_process": traffic / "independent-process.json"}
                   if config_path == CHARACTERISTIC_BANDS_DESIGN
                   else {"source_field_coverage": traffic / "source-field-coverage.json",
                         "independent_summary": traffic / "independent-summary.json",
                         "independent_process": traffic / "independent-process.json"}
                   if config_path == SOURCE_FIELD_DESIGN
                   else {"independent_summary": traffic / "independent-summary.json",
                         "independent_process": traffic / "independent-process.json",
                         **{arm["arm_id"] + "_" + grid["grid_id"]:
                            traffic / (arm["arm_id"] + "_" + grid["grid_id"] + ".npz")
                            for arm in design["arms"] for grid in design["grids"]}}
                   if config_path == CTM_COMPARISON_DESIGN
                   else {"per_step": traffic / "per-step-evidence.npz"}),
            },
        )
    except Exception as exc:
        failure = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        post = runtime(thread_keys)
        source_post = source()
        unchanged = post == observed and source_post == source_pre
        exit_code = record["exit_code"] if record is not None else None
        child_runtime_matches = False
        if (traffic / "run-summary.json").exists():
            child = json.loads((traffic / "run-summary.json").read_text(encoding="utf-8"))[
                "environment"
            ]
            child_runtime_matches = all(
                (
                    child["hostname"] == observed["hostname"],
                    child["machine"] == observed["machine"],
                    child["kernel_release"] == observed["kernel"],
                    child["python_executable"] == observed["python_executable"],
                    child["python"].split()[0] == observed["python_version"],
                    child["numpy"] == observed["numpy_version"],
                    child["numpy_module_file"] == observed["numpy_file"],
                    child["cpu_affinity"] == observed["cpu_affinity"],
                    child["thread_environment"] == observed["thread_environment"],
                    child["t1_reference_allocation_id"] == allocation_id,
                    child["ppid"] == os.getpid(),
                )
            )
        write(
            attempt / "host-completion.json",
            {
                "run_id": run_id,
                "allocation_id": allocation_id,
                "allocation_id_after": os.environ.get("T1_REFERENCE_ALLOCATION_ID"),
                "parent_pid": os.getpid(),
                "started_at_utc": started,
                "finished_at_utc": _utc_now(),
                "runtime": post,
                "source": source_post,
                "runtime_and_source_unchanged": unchanged,
                "child_runtime_and_allocation_match": child_runtime_matches,
                "actual_child_exit_code": exit_code,
                "process_record_failure": failure,
                "status": "COMPLETED"
                if exit_code == 0 and unchanged and child_runtime_matches
                else "FAILED_OR_INCOMPLETE",
                "resources": {
                    "child_user_seconds": after.ru_utime - before.ru_utime,
                    "child_system_seconds": after.ru_stime - before.ru_stime,
                    "child_max_rss_kib": after.ru_maxrss,
                },
                "not_applicable": not_applicable,
                "scientific_config": str(config_path),
                "parent_run": parent_run,
                "evidence_scope": "T1_SYNTHETIC_REFERENCE_DEVELOPMENT_ONLY",
            },
        )
    if record["exit_code"] != 0:
        return record["exit_code"] if record["exit_code"] is not None else 4
    return 0 if unchanged and child_runtime_matches else 5


if __name__ == "__main__":
    raise SystemExit(main())
