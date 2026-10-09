#!/usr/bin/env python3
"""Server-only exact observation equivalence of four finite supply prefixes."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from fractions import Fraction as Q
import json
import math
import os
from pathlib import Path
import platform
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.observations.causal_supply_prefix import (
    build_supply_design, issue_prefix_horizons, prefix_likelihood, select_inputs,
)
from cascade_pinn.physics.serial_signal_reference import (
    SerialBudget, serial_boundary_record, solve_serial_reference, UnresolvedSerialReference,
)
from run_t1_two_signal_supply_loss_reference import load_design, write_new
from run_t1_two_signal_finite_measurement import environment as original_environment

ACK = "ACK_SERVER_ONLY_T1_CAUSAL_PREFIX_CONTRACT"


def environment(allocation_id):
    result = original_environment(allocation_id)
    result["analysis_allocation_id"] = result.pop("measurement_allocation_id")
    return result


def check_design(config):
    expected = {"maximum_new_full_horizon_solutions": 4, "maximum_new_prefix_solutions": 12,
        "maximum_new_continuous_solutions": 16,
        "maximum_new_ctm_solutions": 0, "maximum_constructor_wall_seconds": 120,
        "maximum_independent_wall_seconds": 120, "maximum_wall_seconds_per_forward": 15,
        "maximum_segments_and_root_events_per_forward": 20000, "maximum_peak_rss_mib": 512, "threads": 1}
    if any(config["budget"].get(key) != value for key, value in expected.items()):
        raise ValueError("bounded causal-prefix resource allocation differs")
    supplies = config["supplies"]
    if (config["event_id"] != "TUNE_00" or config["issue_times_s"] != ["1270", "1470", "2170"]
            or config["observation_designs"] != ["BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES"]
            or len(supplies) != 4 or len({s["supply_id"] for s in supplies}) != 4
            or config["input_path"] != "dataset-results/inference-inputs.json"):
        raise ValueError("the finite prefix comparison or inference-only input changed")
    for supply in supplies:
        p = supply["parameters"]
        if (set(p) != {"onset_s", "a0", "t1_s", "a1", "t2_s"} or Q(p["onset_s"]) != 1200
                or not 180 <= Q(p["t1_s"]) - 1200 <= 1200
                or not 120 <= Q(p["t2_s"]) - Q(p["t1_s"]) <= 900
                or not 0 <= Q(p["a0"]) <= Q(p["a1"]) <= 1):
            raise ValueError("declared finite supply is outside the original restoration law")


def likelihood_record(value):
    if not math.isfinite(value) and value != -math.inf:
        raise ValueError("likelihood produced an invalid nonfinite value")
    return value if math.isfinite(value) else None, value == -math.inf


def compare_panel(full_record, prefix_record, panel, base, *, sigma, jam_density):
    full, full_log = prefix_likelihood(full_record, panel, base, sigma=sigma, jam_density=jam_density)
    prefix, prefix_log = prefix_likelihood(prefix_record, panel, base, sigma=sigma, jam_density=jam_density)
    f_log, f_zero = likelihood_record(full_log)
    p_log, p_zero = likelihood_record(prefix_log)
    return {"issue_time_s": str(Q(str(panel["issue_time_s"]))), "design_id": panel["design_id"],
        "observation_panel": panel, "full_means_exact": list(map(str, full)),
        "prefix_means_exact": list(map(str, prefix)), "full_log_likelihood": f_log,
        "prefix_log_likelihood": p_log, "full_zero_likelihood": f_zero,
        "prefix_zero_likelihood": p_zero, "exact_means_equal": full == prefix,
        "original_likelihood_equal": full_log == prefix_log}


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("physical prefixes require their declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    check_design(config)
    population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
    base, _parameters, references = load_design(ROOT / population["base_design_path"])
    panels = select_inputs(json.loads((args.dataset_dir / config["input_path"]).read_text(encoding="utf-8")), config)
    horizons = issue_prefix_horizons(panels)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    started, supplies, error, counts = monotonic(), [], None, {"FULL_HORIZON": 0, "CAUSAL_PREFIX": 0}
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - started > 120 or peak() > 512 * 1024:
            signal.setitimer(signal.ITIMER_REAL, 0)
            raise UnresolvedSerialReference("causal-prefix construction exceeded 120 s or 512 MiB")
    sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log, \
         (args.output_dir / "forward-records.jsonl").open("x", encoding="utf-8") as stream:
        def forward(supply, horizon, kind, issue=None):
            guard()
            forward_id = f"F{sum(counts.values()):05d}"
            design, stages = build_supply_design(references["NO_EVENT"], supply["parameters"], horizon)
            counts[kind] += 1
            solution = solve_serial_reference(design, SerialBudget(20000, 15., 512., peak))
            record = serial_boundary_record(solution)
            row = {"forward_id": forward_id, "supply_id": supply["supply_id"], "parameters": supply["parameters"],
                "kind": kind, "issue_time_s": issue, "horizon_s": str(horizon),
                "capacity_stages": stages, "record": record}
            stream.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
            stream.flush()
            descriptor = {"forward_id": forward_id, "horizon_s": str(horizon),
                "status": record["status"], "error": record["error"],
                "elapsed_seconds": record["elapsed_seconds"], "analytic_event_count": record["analytic_event_count"]}
            log.write(f"{datetime.now(timezone.utc).isoformat()} {forward_id} {record['status']}\n")
            return record, descriptor
        try:
            for supply in config["supplies"]:
                current = {**supply, "full": None, "prefixes": []}
                supplies.append(current)
                full, current["full"] = forward(supply, references["NO_EVENT"].horizon, "FULL_HORIZON")
                if full["status"] != "SERIAL_BOUNDARIES_CLOSED":
                    raise UnresolvedSerialReference(str(full["error"]))
                for issue in config["issue_times_s"]:
                    prefix, descriptor = forward(supply, horizons[issue], "CAUSAL_PREFIX", issue)
                    item = {**descriptor, "issue_time_s": issue, "panels": []}
                    current["prefixes"].append(item)
                    if prefix["status"] != "SERIAL_BOUNDARIES_CLOSED":
                        raise UnresolvedSerialReference(str(prefix["error"]))
                    for scheme in config["observation_designs"]:
                        comparison = compare_panel(full, prefix, panels[(issue, scheme)], base, sigma=sigma, jam_density=jam)
                        item["panels"].append(comparison)
                        if not comparison["exact_means_equal"] or not comparison["original_likelihood_equal"]:
                            raise ValueError("causal prefix differs from the full-horizon observation callback")
                    guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None and counts == {"FULL_HORIZON": 4, "CAUSAL_PREFIX": 12}
        metadata = {"scope": config["scope"], "source_commit": args.source_commit,
            "config_path": str(args.config), "dataset_run_id": config["dataset_run_id"],
            "input_path": config["input_path"], "base_design_path": population["base_design_path"],
            "population_design_path": config["population_design_path"], "environment": environment(args.allocation_id),
            "all_requested_checks_passed": complete, "new_full_horizon_solution_count": counts["FULL_HORIZON"],
            "new_prefix_solution_count": counts["CAUSAL_PREFIX"], "new_ctm_solution_count": 0,
            "new_exact_solution_count": sum(counts.values()),
            "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024, "error": error,
            "scientific_status": "CAUSAL_PREFIX_CONSTRUCTED_PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
            "strong_r_numerical_sufficiency_or_calibration": False, "new_dataset_or_labels_generated": False,
            "formal_rplus_result_changed": False, "rw2700_enabled": False}
        write_new(args.output_dir / "prefix-readout.json", {**metadata, "supplies": supplies})
        compact = [{"supply_id": s["supply_id"], "full": s["full"], "prefixes": [
            {k: v for k, v in p.items() if k != "panels"} | {"panel_count": len(p["panels"]),
                "exact_means_equal": all(r["exact_means_equal"] for r in p["panels"]),
                "original_likelihood_equal": all(r["original_likelihood_equal"] for r in p["panels"])}
            for p in s["prefixes"]]} for s in supplies]
        write_new(args.output_dir / "prefix-summary.json", {**metadata, "supplies": compact})
        log.write(f"{datetime.now(timezone.utc).isoformat()} {metadata['scientific_status']}\n")
    print(json.dumps({k: metadata[k] for k in ("all_requested_checks_passed", "new_prefix_solution_count", "error")}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "dataset-dir", "output-dir"):
        parser.add_argument("--" + key, type=Path, required=True)
    for key in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + key, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
