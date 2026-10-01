#!/usr/bin/env python3
"""Construct and independently read continuous geometry from existing evidence."""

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

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.continuous_interface_geometry import (  # noqa: E402
    build_interface_geometry,
    parse_curve_records,
)
from cascade_pinn.physics.continuous_signal_link import TriangularLink, UnclosedReference  # noqa: E402
from run_m_core_host_roster_v01 import _process_evidence  # noqa: E402

ACK = "ACK_SERVER_ONLY_T1_CONTINUOUS_GEOMETRY_GRAPH"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def write(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, separators=(",", ":"))
        stream.write("\n")


def environment() -> dict:
    return {
        "hostname": platform.node(), "machine": platform.machine(),
        "kernel_release": platform.release(), "python_executable": sys.executable,
        "python": sys.version, "numpy": np.__version__, "numpy_module_file": np.__file__,
        "cpu_affinity": sorted(os.sched_getaffinity(0)),
        "thread_environment": {k: os.environ.get(k) for k in THREAD_KEYS},
        "t1_reference_allocation_id": os.environ["T1_REFERENCE_ALLOCATION_ID"],
        "pid": os.getpid(), "ppid": os.getppid(),
    }


def run(config: Path, output: Path, origin: Path, source_commit: str, ack: str) -> int:
    if platform.system() != "Linux" or ack != ACK or not os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("existing traffic-evidence geometry is server-only")
    design = json.loads(config.read_text(encoding="utf-8"))
    if design["required_server_acknowledgement"] != ACK:
        raise ValueError("geometry readout acknowledgement changed")
    base = json.loads((ROOT / design["base_design_path"]).read_text(encoding="utf-8"))
    origin_summary = json.loads((origin / "run-summary.json").read_text(encoding="utf-8"))
    if (origin_summary["source_commit"] != design["origin_source_commit"]
            or origin_summary["scientific_status"] != "BOUNDARIES_CLOSED_FRONT_LINEAGE_PARTIAL"
            or design["arms"] != ["NO_EVENT", "EVENT_RECOVERY"]
            or design["stopping"]["traffic_evolution_permitted"]):
        raise ValueError("registered completed boundary evidence or read-only scope changed")
    evidence_path = origin / design["origin_evidence_filename"]
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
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
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} geometry_started\n")

            def alarm(_signum, _frame):
                if monotonic() - started > budget["maximum_wall_seconds_per_arm"]:
                    raise UnclosedReference("geometry wall-clock budget exhausted")
                if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > budget["maximum_peak_rss_mib"] * 1024:
                    raise UnclosedReference("geometry peak-RSS budget exhausted")

            signal.signal(signal.SIGALRM, alarm)
            signal.setitimer(signal.ITIMER_REAL, 0.25, 0.25)
            try:
                arm = evidence["arms"][arm_id]
                graph = build_interface_geometry(
                    link, demand, parse_curve_records(arm["entering_segments"]),
                    parse_curve_records(arm["exiting_segments"]), Q(base["horizon_seconds"]),
                    max_events=budget["maximum_segments_and_root_events_per_arm"],
                    max_seconds=budget["maximum_wall_seconds_per_arm"],
                    time_width=Q(design["representation"]["maximum_time_enclosure_width_seconds"]),
                    space_width=Q(design["representation"]["maximum_position_enclosure_width_m"]),
                )
                full[arm_id] = graph
                small[arm_id] = {k: graph[k] for k in (
                    "status", "error", "equality_graph_closed",
                    "physical_location_classification_closed", "full_source_wave_lineage_closed",
                    "initial_arrival_line", "budget")}
                small[arm_id].update({"patch_count": len(graph.get("patches", [])),
                                      "boundary_event_count": len(graph.get("events", [])),
                                      "source_knot_candidate_count": len(graph.get("source_events", [])),
                                      "elapsed_seconds": monotonic() - started,
                                      "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
                failed = (graph["status"] != "EQUALITY_GRAPH_CLOSED_SOURCE_WAVE_LINEAGE_PARTIAL"
                          or not graph["equality_graph_closed"]
                          or not graph["physical_location_classification_closed"])
            except Exception as exc:
                failed = True
                full[arm_id] = {"status": "UNRESOLVED", "error": f"{type(exc).__name__}: {exc}"}
                small[arm_id] = dict(full[arm_id])
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} "
                      f"{'unresolved' if failed else 'geometry_constructed'}\n")
            if failed:
                break
        common = {"scope": design["scope"], "source_commit": source_commit,
                  "source_evidence": str(evidence_path), "traffic_evolution_executed": False,
                  "original_evidence_modified": False,
                  "full_spacetime_front_lineage_closed": False}
        graph_path = output / "geometry-graph.json"
        write(graph_path, {**common, "arms": full})
        independent = None
        independent_exit = None
        if not failed:
            record = _process_evidence(
                arguments=[sys.executable, str(ROOT / "scripts/analyze_t1_continuous_geometry_graph.py"),
                           "--graph", str(graph_path), "--evidence", str(evidence_path),
                           "--config", str(config), "--output", str(output / "independent-readout.json"),
                           "--summary", str(output / "independent-summary.json")],
                cwd=ROOT, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
                metadata_path=output / "independent-process.json",
                process_role="T1_EXISTING_BOUNDARY_GEOMETRY_INDEPENDENT_READOUT",
                input_paths={"geometry_design": config, "constructed_graph": graph_path},
                input_root=Path(os.path.commonpath([str(config.parent), str(output)])),
                output_paths={"readout": output / "independent-readout.json",
                              "summary": output / "independent-summary.json"},
            )
            independent_exit = record["exit_code"]
            failed = independent_exit != 0
            if (output / "independent-summary.json").is_file():
                independent = json.loads((output / "independent-summary.json").read_text(encoding="utf-8"))
                independent_environment = independent["environment"]
                same_allocation = (
                    independent_environment["analysis_allocation_id"] == os.environ["T1_REFERENCE_ALLOCATION_ID"]
                    and independent_environment["python_executable"] == sys.executable
                    and independent_environment["cpu_affinity"] == sorted(os.sched_getaffinity(0))
                    and independent_environment["ppid"] == os.getpid()
                    and independent_environment["thread_environment"] == {k: os.environ.get(k) for k in THREAD_KEYS}
                )
                independent["runtime_and_parent_allocation_match"] = same_allocation
                failed = failed or not same_allocation or not independent["all_equality_graph_and_physical_class_checks_passed"]
            else:
                failed = True
        summary = {**common, "environment": environment(), "arms": small,
                   "scientific_status": "GEOMETRY_UNRESOLVED" if failed else "GEOMETRY_READOUT_COMPLETED_LINEAGE_PARTIAL",
                   "independent_actual_exit_code": independent_exit, "independent_readout": independent}
        write(output / "run-summary.json", summary)
        log.write(f"{datetime.now(timezone.utc).isoformat()} readout_finished status={summary['scientific_status']}\n")
    return 2 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--origin-run-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    return run(args.config, args.output_dir, args.origin_run_dir, args.source_commit, args.server_execution_ack)


if __name__ == "__main__":
    raise SystemExit(main())
