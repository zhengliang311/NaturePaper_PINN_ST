#!/usr/bin/env python3
"""Read single-link source-field coverage from completed server evidence."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import resource
import signal
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.continuous_interface_geometry import parse_curve_records
from cascade_pinn.physics.continuous_source_field_coverage import build_constant_source_coverage
from cascade_pinn.physics.continuous_signal_link import TriangularLink, UnclosedReference
from run_m_core_host_roster_v01 import _process_evidence
from run_t1_continuous_geometry_graph import environment, write

ACK = "ACK_SERVER_ONLY_T1_SOURCE_FIELD_COVERAGE"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def run(config, output, origin, geometry, jump, bands, source_commit, ack):
    if platform.system() != "Linux" or ack != ACK or not os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("existing-evidence source-field coverage is server-only")
    design = json.loads(config.read_text(encoding="utf-8"))
    base = json.loads((ROOT / design["base_design_path"]).read_text(encoding="utf-8"))
    sources = ((origin, "origin_source_commit", "BOUNDARIES_CLOSED_FRONT_LINEAGE_PARTIAL"),
               (geometry, "origin_geometry_source_commit", "GEOMETRY_READOUT_COMPLETED_LINEAGE_PARTIAL"),
               (jump, "origin_jump_source_commit", "FINITE_JUMP_CONTACTS_COMPLETED_FULL_LINEAGE_PARTIAL"),
               (bands, "origin_bands_source_commit", "GRADIENT_BANDS_COMPLETED_FULL_LINEAGE_PARTIAL"))
    for directory, commit_key, status in sources:
        summary = json.loads((directory / "run-summary.json").read_text(encoding="utf-8"))
        if summary["source_commit"] != design[commit_key] or summary["scientific_status"] != status:
            raise ValueError("registered completed evidence source changed")
    if (design["required_server_acknowledgement"] != ACK
            or design["arms"] != ["NO_EVENT", "EVENT_RECOVERY"]
            or design["stopping"]["traffic_evolution_permitted"]):
        raise ValueError("registered read-only source-field scope changed")
    paths = {"evidence": origin / design["origin_evidence_filename"],
             "graph": geometry / design["origin_geometry_filename"],
             "lineage": jump / design["origin_jump_filename"],
             "bands": bands / design["origin_bands_filename"]}
    evidence, graph, lineage, gradient = (
        json.loads(paths[name].read_text(encoding="utf-8"))
        for name in ("evidence", "graph", "lineage", "bands"))
    row = base["link"]
    link = TriangularLink(Q(row["length_m"]), Q(row["free_flow_speed_m_per_s"]),
                          Q(row["backward_wave_speed_m_per_s"]), Q(row["jam_density_veh_per_m"]))
    demand = link.capacity * Q(base["demand_capacity_fraction"])
    output.mkdir(parents=True, exist_ok=False)
    full, small, failed = {}, {}, False
    budget = design["budget"]
    with (output / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        for arm_id in design["arms"]:
            started = monotonic()
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} source_field_started\n")

            def alarm(_signum, _frame):
                if monotonic() - started > budget["maximum_wall_seconds_per_arm"]:
                    raise UnclosedReference("source-field wall-clock budget exhausted")
                if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > budget["maximum_peak_rss_mib"] * 1024:
                    raise UnclosedReference("source-field peak-RSS budget exhausted")

            signal.signal(signal.SIGALRM, alarm)
            signal.setitimer(signal.ITIMER_REAL, 0.25, 0.25)
            try:
                arm = evidence["arms"][arm_id]
                result = build_constant_source_coverage(
                    link, demand, parse_curve_records(arm["entering_segments"]),
                    parse_curve_records(arm["exiting_segments"]), graph["arms"][arm_id],
                    lineage["arms"][arm_id], gradient["arms"][arm_id], Q(base["horizon_seconds"]),
                    max_events=budget["maximum_segments_and_root_events_per_arm"],
                    max_seconds=budget["maximum_wall_seconds_per_arm"],
                )
                full[arm_id] = result
                small[arm_id] = {key: result.get(key) for key in (
                    "status", "error", "complete_single_link_source_field_coverage_closed",
                    "full_source_wave_lineage_closed", "budget", "counts")}
                failed = not result["complete_single_link_source_field_coverage_closed"]
            except Exception as exc:
                failed = True
                full[arm_id] = {"status": "UNRESOLVED", "error": f"{type(exc).__name__}: {exc}"}
                small[arm_id] = dict(full[arm_id])
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            small[arm_id].update({"elapsed_seconds": monotonic() - started,
                "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} "
                      f"{'unresolved' if failed else 'source_field_constructed'}\n")
            if failed:
                break
        common = {"scope": design["scope"], "source_commit": source_commit,
                  "source_evidence": str(paths["evidence"]), "source_geometry": str(paths["graph"]),
                  "source_jump_lineage": str(paths["lineage"]), "source_gradient_bands": str(paths["bands"]),
                  "traffic_evolution_executed": False, "original_evidence_modified": False,
                  "original_geometry_modified": False, "original_jump_lineage_modified": False,
                  "original_gradient_bands_modified": False, "full_source_wave_lineage_closed": False}
        coverage_path = output / "source-field-coverage.json"
        write(coverage_path, {**common, "source_field_coverage": False, "arms": full})
        independent, independent_exit = None, None
        if not failed:
            record = _process_evidence(
                arguments=[sys.executable, str(ROOT / "scripts/analyze_t1_continuous_source_field_coverage.py"),
                    "--coverage", str(coverage_path), "--bands", str(paths["bands"]),
                    "--lineage", str(paths["lineage"]), "--graph", str(paths["graph"]),
                    "--evidence", str(paths["evidence"]), "--config", str(config),
                    "--output", str(output / "independent-readout.json"),
                    "--summary", str(output / "independent-summary.json")],
                cwd=ROOT, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
                metadata_path=output / "independent-process.json",
                process_role="T1_SOURCE_FIELD_COVERAGE_INDEPENDENT_READOUT",
                input_paths={"source_field_design": config, "constructed_coverage": coverage_path},
                input_root=Path(os.path.commonpath([str(config.parent), str(output)])),
                output_paths={"readout": output / "independent-readout.json",
                              "summary": output / "independent-summary.json"},
            )
            independent_exit = record["exit_code"]
            failed = independent_exit != 0
            if (output / "independent-summary.json").is_file():
                independent = json.loads((output / "independent-summary.json").read_text(encoding="utf-8"))
                observed = independent["environment"]
                same_allocation = (observed["analysis_allocation_id"] == os.environ["T1_REFERENCE_ALLOCATION_ID"]
                    and observed["python_executable"] == sys.executable
                    and observed["cpu_affinity"] == sorted(os.sched_getaffinity(0))
                    and observed["ppid"] == os.getpid()
                    and observed["thread_environment"] == {key: os.environ.get(key) for key in THREAD_KEYS})
                independent["runtime_and_parent_allocation_match"] = same_allocation
                failed = (failed or not same_allocation
                    or not independent.get("all_source_field_coverage_checks_passed", False)
                    or not independent.get("source_field_coverage_independently_verified", False))
            else:
                failed = True
        summary = {**common, "environment": environment(), "arms": small,
            "source_field_coverage": not failed,
            "scientific_status": "SOURCE_FIELD_COVERAGE_UNRESOLVED" if failed
                else "SOURCE_FIELD_COVERAGE_COMPLETED_WAVE_LINEAGE_PARTIAL",
            "independent_actual_exit_code": independent_exit, "independent_readout": independent}
        write(output / "run-summary.json", summary)
        log.write(f"{datetime.now(timezone.utc).isoformat()} readout_finished status={summary['scientific_status']}\n")
    return 2 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir", "origin-run-dir", "geometry-run-dir", "jump-run-dir", "bands-run-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    return run(args.config.resolve(), args.output_dir.resolve(), args.origin_run_dir.resolve(),
               args.geometry_run_dir.resolve(), args.jump_run_dir.resolve(), args.bands_run_dir.resolve(),
               args.source_commit, args.server_execution_ack)


if __name__ == "__main__":
    raise SystemExit(main())
