#!/usr/bin/env python3
"""Server-only continuous boundary reference for the specified empty road link."""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import signal
import sys
import time
from datetime import datetime, timezone
from fractions import Fraction as Q
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.continuous_signal_link import (  # noqa: E402
    TriangularLink,
    UnclosedReference,
    boundary_record,
    service_curve,
    solution_summary,
    solve_signal_link,
)

THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")
ACK = "ACK_SERVER_ONLY_T1_CONTINUOUS_SIGNAL_LINK"


def load_design(path: Path) -> tuple[dict, TriangularLink, Q]:
    design = json.loads(path.read_text(encoding="utf-8"))
    row = design["link"]
    link = TriangularLink(Q(row["length_m"]), Q(row["free_flow_speed_m_per_s"]),
                          Q(row["backward_wave_speed_m_per_s"]), Q(row["jam_density_veh_per_m"]))
    s = design["signal"]
    if (Q(row["initial_vehicles"]) != 0 or Q(design["horizon_seconds"]) != 5400
            or (link.capacity, link.free_time, link.backward_time, link.storage)
            != (Q(25, 52), Q(36), Q(120), Q(75))
            or Q(s["cycle_seconds"]) != 60 or list(map(Q, s["permitted_interval_seconds"])) != [0, 26]
            or list(map(Q, s["phase_durations_seconds"])) != [26, 3, 1, 26, 3, 1]
            or list(map(Q, s["movement_service_factors"])) != [1, 0, 0, 0, 0, 0]
            or Q(s["initial_cycle_offset_seconds"]) != 0
            or design["unadmitted_demand"] != "DISCARDED_NO_EXTERNAL_QUEUE_OR_READMISSION"
            or Q(design["demand_capacity_fraction"]) != Q(3, 8)
            or [a["arm_id"] for a in design["arms"]] != ["NO_EVENT", "EVENT_RECOVERY"]):
        raise ValueError("the specified empty-link physical instance changed")
    event = design["arms"][1]
    if (tuple(Q(event[k]) for k in ("onset_seconds", "low_supply_end_seconds", "recovery_end_seconds", "low_supply_factor"))
            != (Q(1200), Q(2100), Q(2700), Q(1, 4))
            or event["event_location"] != "DOWNSTREAM_SIGNAL_SERVICE_BOUNDARY"
            or event["recovery"] != "LINEAR" or Q(design["arms"][0]["supply_factor"]) != 1):
        raise ValueError("the specified two-arm signal service changed")
    if design["budget"] != {"arm_count": 2, "threads": 1,
                            "maximum_polynomial_segments_and_root_events_per_arm": 20000,
                            "maximum_wall_seconds_per_arm": 60, "maximum_peak_rss_mib": 512}:
        raise ValueError("the prospective two-arm budget changed")
    if (Q(design["representation"]["maximum_time_root_enclosure_width_seconds"]) != Q(1, 10**12)
            or Q(design["representation"]["maximum_front_root_enclosure_width_m"]) != Q(1, 10**9)
            or Q(design["readout"]["public_sample_spacing_seconds"]) != 10):
        raise ValueError("the prospective root/readout accuracy changed")
    return design, link, link.capacity * Q(design["demand_capacity_fraction"])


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


def run(config: Path, output: Path, source_commit: str, ack: str) -> int:
    if (platform.system() != "Linux" or ack != ACK
            or not os.environ.get("T1_REFERENCE_ALLOCATION_ID")):
        raise RuntimeError("continuous boundary evolution requires the declared server allocation")
    design, link, demand = load_design(config)
    output.mkdir(parents=True, exist_ok=False)
    time_width = Q(design["representation"]["maximum_time_root_enclosure_width_seconds"])
    space_width = Q(design["representation"]["maximum_front_root_enclosure_width_m"])
    horizon = Q(design["horizon_seconds"])
    public_times = [Q(t) for t in range(0, int(horizon) + 1, 10)]
    raw, small, failed = {}, {}, False
    with (output / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        for arm in design["arms"]:
            arm_id = arm["arm_id"]
            arm_start = time.monotonic()
            solution = None
            record = None
            error = None

            def budget_alarm(_signum, _frame):
                if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
                    raise UnclosedReference("512 MiB peak-RSS budget exhausted")
                if time.monotonic() - arm_start > 60:
                    raise UnclosedReference("60 s solve-and-readout wall-clock budget exhausted")

            signal.signal(signal.SIGALRM, budget_alarm)
            signal.setitimer(signal.ITIMER_REAL, 0.25, 0.25)
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} started\n")
            try:
                kwargs = {} if arm_id == "NO_EVENT" else {
                    "event_onset": Q(arm["onset_seconds"]),
                    "event_low_end": Q(arm["low_supply_end_seconds"]),
                    "event_recovery_end": Q(arm["recovery_end_seconds"]),
                    "event_factor": Q(arm["low_supply_factor"]),
                }
                offered = service_curve(horizon, link.capacity, Q(60), Q(26), **kwargs)
                solution = solve_signal_link(link, demand, offered, max_events=20000,
                                             max_seconds=max(0.01, 60 - (time.monotonic() - arm_start)))
                if solution.status == "BOUNDARIES_CLOSED":
                    record = solution_summary(solution, public_times, time_width, space_width)
                else:
                    error = solution.error
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            if solution is not None:
                if record is None:
                    # Serialization only after a stopped attempt: no resumed traffic or front readout.
                    record = boundary_record(solution, time_width)
                if time.monotonic() - arm_start > 60:
                    error = error or "60 s solve-and-readout wall-clock budget exhausted"
                if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > 512 * 1024:
                    error = error or "512 MiB peak-RSS budget exhausted"
                record["error"] = error or record.get("error")
                raw[arm_id] = record
                public = record.get("public_readout", [])
                selected = {"0", "120", "1200", "1650", "2100", "2700", "3600", "4200", "4800", "5400"}
                receiving = record.get("receiving_and_entrance_contact", {})
                small[arm_id] = {
                    "boundary_status": solution.status, "error": record["error"],
                    "completed_until_s": record["completed_until_s"],
                    "boundary_segment_counts": {"entering": len(solution.entering.segments),
                                                "exiting": len(solution.exiting.segments)},
                    "analytic_event_count": solution.event_count,
                    "elapsed_solve_and_readout_seconds": time.monotonic() - arm_start,
                    "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "exact_within_segment_physical_conditions": solution.physical_checks,
                    "first_entrance_queue_contact": receiving.get("first_entrance_queue_contact"),
                    "receiving_restriction_interval_count": len(receiving.get("receiving_restriction_intervals", [])),
                    "selected_public_readout": [r for r in public if r["time_s"] in selected],
                    "full_internal_contact_wave_lineage_closed": False,
                }
            else:
                raw[arm_id] = {"status": "UNRESOLVED", "error": error, "completed_until_s": "0"}
                small[arm_id] = dict(raw[arm_id])
            failed = error is not None or solution is None or solution.status != "BOUNDARIES_CLOSED"
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} "
                      f"{'stopped' if failed else 'boundaries_closed_front_lineage_partial'}\n")
            if failed:
                break
        summary = {
            "scope": design["scope"], "source_commit": source_commit,
            "scientific_status": "BOUNDARY_OR_READOUT_UNRESOLVED" if failed else "BOUNDARIES_CLOSED_FRONT_LINEAGE_PARTIAL",
            "environment": environment(), "arms": small,
            "full_continuous_reference_completed": False,
            "event_count_scope": "BOUNDARY_CONSTRUCTION_AND_FRONT_RECEIVING_ROOT_EVENTS",
            "old_five_link_results_changed": False,
        }
        write(output / "boundary-evidence.json", {"scope": design["scope"], "arms": raw})
        write(output / "run-summary.json", summary)
    return 2 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    return run(args.config, args.output_dir, args.source_commit, args.server_execution_ack)


if __name__ == "__main__":
    raise SystemExit(main())
