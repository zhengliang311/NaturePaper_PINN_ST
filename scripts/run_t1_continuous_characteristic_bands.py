#!/usr/bin/env python3
"""Read continuous gradient-source bands from already completed server evidence."""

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
from cascade_pinn.physics.continuous_characteristic_bands import build_characteristic_bands
from cascade_pinn.physics.continuous_signal_link import TriangularLink, UnclosedReference
from run_m_core_host_roster_v01 import _process_evidence
from run_t1_continuous_geometry_graph import environment, write

ACK = "ACK_SERVER_ONLY_T1_GRADIENT_CHARACTERISTIC_BANDS"
THREAD_KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
               "PYTHONNOUSERSITE", "PYTHONHASHSEED")


def run(config, output, origin, geometry, jump, source_commit, ack):
    if platform.system() != "Linux" or ack != ACK or not os.environ.get("T1_REFERENCE_ALLOCATION_ID"):
        raise RuntimeError("existing-evidence characteristic-band analysis is server-only")
    design = json.loads(config.read_text(encoding="utf-8"))
    base = json.loads((ROOT / design["base_design_path"]).read_text(encoding="utf-8"))
    sources = ((origin, "origin_source_commit", "BOUNDARIES_CLOSED_FRONT_LINEAGE_PARTIAL"),
               (geometry, "origin_geometry_source_commit", "GEOMETRY_READOUT_COMPLETED_LINEAGE_PARTIAL"),
               (jump, "origin_jump_source_commit", "FINITE_JUMP_CONTACTS_COMPLETED_FULL_LINEAGE_PARTIAL"))
    for directory, commit_key, status in sources:
        summary = json.loads((directory / "run-summary.json").read_text(encoding="utf-8"))
        if summary["source_commit"] != design[commit_key] or summary["scientific_status"] != status:
            raise ValueError("registered completed evidence source changed")
    if (design["required_server_acknowledgement"] != ACK
            or design["arms"] != ["NO_EVENT", "EVENT_RECOVERY"]
            or design["stopping"]["traffic_evolution_permitted"]):
        raise ValueError("registered read-only analysis scope changed")
    evidence_path = origin / design["origin_evidence_filename"]
    graph_path = geometry / design["origin_geometry_filename"]
    jump_path = jump / design["origin_jump_filename"]
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    lineage = json.loads(jump_path.read_text(encoding="utf-8"))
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
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} gradient_bands_started\n")

            def alarm(_signum, _frame):
                if monotonic() - started > budget["maximum_wall_seconds_per_arm"]:
                    raise UnclosedReference("characteristic-band wall-clock budget exhausted")
                if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss > budget["maximum_peak_rss_mib"] * 1024:
                    raise UnclosedReference("characteristic-band peak-RSS budget exhausted")

            signal.signal(signal.SIGALRM, alarm)
            signal.setitimer(signal.ITIMER_REAL, 0.25, 0.25)
            try:
                arm = evidence["arms"][arm_id]
                bands = build_characteristic_bands(
                    link, demand, parse_curve_records(arm["entering_segments"]),
                    parse_curve_records(arm["exiting_segments"]), graph["arms"][arm_id],
                    lineage["arms"][arm_id], Q(base["horizon_seconds"]),
                    max_events=budget["maximum_segments_and_root_events_per_arm"],
                    max_seconds=budget["maximum_wall_seconds_per_arm"],
                    time_width=Q(design["representation"]["maximum_time_enclosure_width_seconds"]),
                    space_width=Q(design["representation"]["maximum_position_enclosure_width_m"]),
                )
                full[arm_id] = bands
                small[arm_id] = {key: bands[key] for key in (
                    "status", "error", "gradient_characteristic_bands_closed",
                    "full_source_wave_lineage_closed", "budget")}
                small[arm_id].update({"gradient_source_family_count": len(bands.get("families", [])),
                    "elapsed_seconds": monotonic() - started,
                    "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss})
                failed = not bands["gradient_characteristic_bands_closed"]
            except Exception as exc:
                failed = True
                full[arm_id] = {"status": "UNRESOLVED", "error": f"{type(exc).__name__}: {exc}"}
                small[arm_id] = dict(full[arm_id])
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
            log.write(f"{datetime.now(timezone.utc).isoformat()} {arm_id} "
                      f"{'unresolved' if failed else 'gradient_bands_constructed'}\n")
            if failed:
                break
        common = {"scope": design["scope"], "source_commit": source_commit,
                  "source_evidence": str(evidence_path), "source_geometry": str(graph_path),
                  "source_jump_lineage": str(jump_path), "traffic_evolution_executed": False,
                  "original_evidence_modified": False, "original_geometry_modified": False,
                  "original_jump_lineage_modified": False, "full_spacetime_front_lineage_closed": False}
        bands_path = output / "characteristic-bands.json"
        write(bands_path, {**common, "arms": full})
        independent, independent_exit = None, None
        if not failed:
            record = _process_evidence(
                arguments=[sys.executable, str(ROOT / "scripts/analyze_t1_continuous_characteristic_bands.py"),
                    "--bands", str(bands_path), "--lineage", str(jump_path), "--graph", str(graph_path),
                    "--evidence", str(evidence_path), "--config", str(config),
                    "--output", str(output / "independent-readout.json"),
                    "--summary", str(output / "independent-summary.json")],
                cwd=ROOT, environment=dict(os.environ), evidence_root=output,
                stdout_path=output / "independent-stdout.log", stderr_path=output / "independent-stderr.log",
                metadata_path=output / "independent-process.json",
                process_role="T1_GRADIENT_CHARACTERISTIC_BAND_INDEPENDENT_READOUT",
                input_paths={"characteristic_band_design": config, "constructed_bands": bands_path},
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
                failed = failed or not same_allocation or not independent["all_gradient_band_checks_passed"]
            else:
                failed = True
        summary = {**common, "environment": environment(), "arms": small,
            "scientific_status": "GRADIENT_BANDS_UNRESOLVED" if failed else "GRADIENT_BANDS_COMPLETED_FULL_LINEAGE_PARTIAL",
            "independent_actual_exit_code": independent_exit, "independent_readout": independent}
        write(output / "run-summary.json", summary)
        log.write(f"{datetime.now(timezone.utc).isoformat()} readout_finished status={summary['scientific_status']}\n")
    return 2 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir", "origin-run-dir", "geometry-run-dir", "jump-run-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    args = parser.parse_args()
    return run(args.config, args.output_dir, args.origin_run_dir, args.geometry_run_dir,
               args.jump_run_dir, args.source_commit, args.server_execution_ack)


if __name__ == "__main__":
    raise SystemExit(main())
