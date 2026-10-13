#!/usr/bin/env python3
"""Server-only fourteen exact serial components for finite competing service."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.competing_service import component_design, component_specs, component_statistics, network_cases
from cascade_pinn.physics.serial_signal_reference import SerialBudget, UnresolvedSerialReference, serial_boundary_record, solve_serial_reference
from run_t1_two_signal_supply_loss_reference import environment, write_new

ACK = "ACK_SERVER_ONLY_T1_COMPETING_SERVICE"


def run(args):
    allocation = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    if platform.system() != "Linux" or args.server_execution_ack != ACK or not allocation:
        raise RuntimeError("new competing traffic requires its declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    specs, cases = component_specs(config), network_cases(config)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    (args.output_dir / "components").mkdir()
    start, components, error, actual_count = monotonic(), {}, None, 0
    peak_kib = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - start > 240 or peak_kib() > 512 * 1024:
            raise UnresolvedSerialReference("fixed competing-service 240 s/512 MiB construction budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        try:
            for spec in specs:
                guard()
                component_id = spec["component_id"]
                filename = "components/" + component_id + "_boundaries.json"
                components[component_id] = {**spec, "component_file": filename, "status": "STARTED"}
                log.write(datetime.now(timezone.utc).isoformat() + " " + component_id + " START\n")
                design = component_design(config, spec)
                actual_count += 1
                solution = solve_serial_reference(design, SerialBudget(20000, 60., 512., peak_kib))
                if solution.status != "SERIAL_BOUNDARIES_CLOSED":
                    # Evolution has stopped; preserve its actual prefix before returning PARTIAL.
                    signal.setitimer(signal.ITIMER_REAL, 0)
                record = serial_boundary_record(solution)
                write_new(args.output_dir / filename, record)
                components[component_id].update({key: record[key] for key in (
                    "status", "error", "completed_until_s", "analytic_event_count", "elapsed_seconds")})
                log.write(datetime.now(timezone.utc).isoformat() + " " + component_id + " " + record["status"] + "\n")
                if solution.status != "SERIAL_BOUNDARIES_CLOSED":
                    raise RuntimeError("new serial component unresolved: " + str(solution.error))
                components[component_id].update(component_statistics(solution, spec))
                guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = (error is None and actual_count == 14 and len(components) == 14
                    and all(row["status"] == "SERIAL_BOUNDARIES_CLOSED" and "ledger" in row for row in components.values()))
        summary = {"source_commit": args.source_commit, "environment": environment(),
            "all_requested_checks_passed": complete, "error": error, "budget": config["budget"],
            "elapsed_seconds": monotonic() - start, "peak_rss_mib": peak_kib() / 1024,
            "actual_new_reference_count": actual_count, "new_ctm_solutions": 0,
            "completed_components": sum("ledger" in row for row in components.values()),
            "component_statuses": {key: row["status"] for key, row in components.items()},
            "case_count": len(cases), "scientific_status": "PENDING_INDEPENDENT_COMPETING_SERVICE_READOUT" if complete else "PARTIAL"}
        write_new(args.output_dir / "service-readout.json", {**summary, "components": components, "cases": cases})
        write_new(args.output_dir / "service-summary.json", summary)
        log.write(summary["scientific_status"] + "\n")
    print(json.dumps({"complete": complete, "actual_new_reference_count": actual_count, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    for name in ("source-commit", "server-execution-ack"):
        parser.add_argument("--" + name, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
