#!/usr/bin/env python3
"""Server-only one complete new mother event or two shared new side components."""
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
from cascade_pinn.physics.competing_service import component_statistics
from cascade_pinn.physics.historical_closure_evaluation import (
    acquisition_times, draw_event, event_identity, generate_visible_packet, load_contract,
    main_design, select_packet, side_design,
)
from cascade_pinn.physics.serial_signal_reference import (
    SerialBudget, UnresolvedSerialReference, serial_boundary_record, solve_serial_reference,
)
from run_t1_two_signal_finite_measurement import environment
from run_t1_two_signal_supply_loss_reference import write_new

ACK = "ACK_SERVER_ONLY_T1_HISTORICAL_CLOSURE_EVALUATION"


def construct_components(config, physical, output, mode, event_index, solve_component, guard):
    """Order records and choices before counterfactual computation; no old assets."""
    components, identity, truth, selection = {}, {}, None, None
    if mode == "event":
        identity, supply, latents = draw_event(config, event_index)
        truth = {**identity, "supply": supply,
            "observation_latents": {key: str(value) for key, value in latents.items()},
            "acquisition_physical_times_s": {key: str(value) for key, value in acquisition_times(config, latents).items()}}
        write_new(output / "event-truth.json", truth)
        specs = [{"component_id": action, "group": "MAIN", "load": None, "action": action}
                 for action in ("KEEP", "CUTOFF1536")]
    else:
        identity = {"role": config["sampling"]["role"]}
        specs = [{"component_id": f"S2_{load}_CUTOFF1536", "group": "SIDE_J2",
                  "load": load, "action": "CUTOFF1536"} for load in ("LOW", "HIGH")]
    # Expose the live records to the caller, retaining completed and partial arms.
    yield "metadata", {"identity": identity, "components": components}
    for spec in specs:
        guard()
        design = (main_design(physical, supply, spec["action"]) if mode == "event"
                  else side_design(physical, spec["load"]))
        filename = "components/" + spec["component_id"] + "_boundaries.json"
        row = {**spec, "component_file": filename, "status": "STARTED"}
        components[spec["component_id"]] = row
        solution = solve_component(spec["component_id"], design)
        record = serial_boundary_record(solution)
        write_new(output / filename, record)
        row.update({key: record[key] for key in ("status", "error", "completed_until_s",
                                                 "analytic_event_count", "elapsed_seconds")})
        if solution.status != "SERIAL_BOUNDARIES_CLOSED":
            raise UnresolvedSerialReference("new component incomplete: " + str(solution.error))
        row.update(component_statistics(solution, spec))
        guard()
        if mode == "event" and spec["action"] == "KEEP":
            packet = generate_visible_packet(config, identity, latents, supply, solution.boundaries)
            write_new(output / "visible-packet.json", packet)
            selection = select_packet(config, packet)
            write_new(output / "selection.json", selection)
            # The counterfactual is evaluated only after these write-new records.
            yield "selection", selection
    yield "complete", {"identity": identity, "components": components, "selection": selection}


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or not args.allocation_id
            or os.environ.get("T1_MEASUREMENT_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("new physical evaluation requires its explicit server allocation")
    if (len(os.sched_getaffinity(0)) != 1
            or any(os.environ.get(key) != "1" for key in
                   ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "PYTHONNOUSERSITE"))
            or os.environ.get("PYTHONHASHSEED") != "0"):
        raise RuntimeError("one assigned CPU and the fixed single-thread environment are required")
    if (args.mode == "event") != (args.event_index is not None):
        raise ValueError("event mode requires its fixed event index; sides mode accepts none")
    import resource
    import signal
    config, physical, _population = load_contract(args.config)
    initial_identity = (event_identity(config, args.event_index) if args.mode == "event"
                        else {"role": config["sampling"]["role"]})
    args.output_dir.mkdir(parents=True, exist_ok=False)
    (args.output_dir / "components").mkdir()
    start, count, error, components, identity, selection = monotonic(), 0, None, {}, initial_identity, None
    before = environment(args.allocation_id)
    max_seconds = config["budget"]["maximum_constructor_seconds_per_event" if args.mode == "event"
                                   else "maximum_side_constructor_seconds_total"]
    peak_kib = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    def guard(_signum=None, _frame=None):
        if monotonic() - start > max_seconds or peak_kib() > 512 * 1024:
            raise UnresolvedSerialReference("fixed constructor time or 512 MiB budget exhausted")

    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        def solve(component_id, design):
            nonlocal count
            guard()
            count += 1
            log.write(datetime.now(timezone.utc).isoformat() + " " + component_id + " START\n")
            solution = solve_serial_reference(design, SerialBudget(20000, 15., 512., peak_kib))
            log.write(datetime.now(timezone.utc).isoformat() + " " + component_id + " " + solution.status + "\n")
            return solution
        completed = False
        try:
            for kind, value in construct_components(config, physical, args.output_dir, args.mode,
                                                     args.event_index, solve, guard):
                if kind in ("metadata", "complete"):
                    components, identity = value["components"], value["identity"]
                if kind == "selection":
                    selection = value
                    log.write(datetime.now(timezone.utc).isoformat()
                              + " VISIBLE_PACKET_AND_SELECTION_SAVED\n")
                completed = kind == "complete"
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        after = environment(args.allocation_id)
        if before != after and error is None:
            error = {"type": "RuntimeError", "message": "constructor environment changed"}
        complete = completed and error is None and count == 2
        summary = {"source_commit": args.source_commit, "mode": args.mode, **identity,
            "status": "COMPLETE" if complete else "PARTIAL", "all_requested_checks_passed": complete,
            "error": error, "environment": after, "environment_before": before, "environment_after": after,
            "actual_new_reference_count": count, "new_ctm_solutions": 0,
            "elapsed_seconds": monotonic() - start, "peak_rss_mib": peak_kib() / 1024,
            "completed_components": sum("ledger" in row for row in components.values()),
            "component_statuses": {key: row["status"] for key, row in components.items()},
            "rule_status": selection["rule_status"] if selection else None,
            "scientific_status": "PENDING_INDEPENDENT_EVALUATION" if complete else "PARTIAL"}
        write_new(args.output_dir / "constructor-readout.json", {**summary, "components": components})
        write_new(args.output_dir / "constructor-summary.json", summary)
        log.write(summary["status"] + "\n")
    print(json.dumps({key: summary[key] for key in ("status", "actual_new_reference_count", "error")}))
    return 0 if complete else 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("config", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    for name in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--mode", required=True, choices=("event", "sides"))
    parser.add_argument("--event-index", type=int)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
