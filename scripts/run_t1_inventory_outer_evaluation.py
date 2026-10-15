#!/usr/bin/env python3
"""Generate one retained synthetic event or infer its fixed inventory outer bounds."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
import sys
from time import monotonic

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cascade_pinn.physics.serial_signal_reference import (
    RateProfile, RateSegment, SerialBudget, SerialDesign,
    serial_boundary_record, solve_serial_reference,
)
from cascade_pinn.physics.supply_probability import draw_supply, sample_count, sample_density
from cascade_pinn.observations.finite_supply_measurement import candidate_prediction
from cascade_pinn.observations.cumulative_count_envelope import build_graph, solve_graph
from cascade_pinn.observations.lagged_density_bounds import latest_rows, transported_interval
from run_t1_independent_supply_probability import stages, schedule_rows, observation_panel
from run_t1_two_signal_supply_loss_reference import load_design, write_new
from run_t1_two_signal_finite_measurement import environment

ACK = "ACK_SERVER_ONLY_T1_INVENTORY_OUTER_EVALUATION"
ROLE = "independent_inventory_evaluation"
ISSUES = ("1270", "1470", "2170")
SCHEMES = ("BOUNDARY_COUNTS", "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES")
METHODS = ("STORAGE", "CAUSAL_COUNTS", "CAUSAL_COUNTS_PLUS_DENSITY")
POPULATION_PATH = "configs/physics/t1_independent_supply_probability_development_design.json"
BASE_PATH = "configs/physics/t1_two_signal_internal_supply_loss_development_design.json"


def event_identity(index):
    if type(index) is not int or not 0 <= index < 256:
        raise ValueError("event index must belong to the fixed 256-event allocation")
    return {"event_id": f"OUTER_{index:04d}", "event_index": index, "role": ROLE}


def event_rng(index, observation=False):
    event_identity(index)
    return np.random.default_rng(np.random.SeedSequence([624201 if observation else 624101, index]))


def validate_config(config):
    """Check this new fixed allocation; never relax the completed older contracts."""
    sampling, budget, confidence = config["sampling"], config["budget"], config["confidence"]
    if (config["population_design_path"] != POPULATION_PATH
            or config["base_design_path"] != BASE_PATH
            or sampling["event_count"] != 256 or sampling["role"] != ROLE
            or sampling["event_id_prefix"] != "OUTER"
            or sampling["event_seed"] != 624101 or sampling["observation_seed"] != 624201
            or sampling["rng"] != "PCG64_SEEDSEQUENCE_ROOT_AND_EVENT_INDEX"
            or any(sampling[k] for k in ("select_or_replace_events_after_observation", "old_train_tune_events_reused", "q3_reuse_allowed"))
            or config["issue_times_s"] != list(ISSUES)
            or config["methods"] != list(METHODS)):
        raise ValueError("the fixed independent inventory evaluation differs")
    expected = {"threads": 1, "maximum_new_continuous_solutions": 256, "maximum_new_ctm_solutions": 0,
        "maximum_wall_seconds_per_new_candidate": 15, "maximum_segments_and_root_events_per_new_candidate": 20000,
        "maximum_generation_wall_seconds_per_event": 30, "maximum_inference_wall_seconds_per_event": 60,
        "maximum_independent_wall_seconds_per_event": 90, "maximum_peak_rss_mib": 512,
        "maximum_graphs_per_event": 3, "maximum_vertices_per_graph": 3000, "maximum_edges_per_graph": 30000}
    if any(budget[k] != v for k, v in expected.items()):
        raise ValueError("fixed per-event scientific budget differs")
    if (confidence["poisson_tail_exponent"] != 8 or confidence["unique_count_records"] != 51
            or confidence["pooled_count_quantities"] != 9 or confidence["selected_density_records"] != 6
            or Q(confidence["density_sigma_veh_per_m"]) != Q(1, 200)
            or Q(confidence["density_radius_veh_per_m"]) != Q(1, 50)
            or Q(confidence["outward_conversion_padding"]) != Q(1, 2**40)
            or config["evaluation"]["supply_loss_output"] != ["0", "1"]
            or config["evaluation"]["fit_or_calibration"] or config["evaluation"]["action_selection"]):
        raise ValueError("fixed uncertainty bounds or inference-only scope differs")


def validate_inputs(document, index):
    """The inference boundary admits only the fixed six visible panels."""
    identity = event_identity(index)
    if set(document) != {"panels"} or len(document["panels"]) != 6:
        raise ValueError("inference inputs must contain only six panels")
    expected_keys = {"event_id", "event_index", "role", "issue_time_s", "design_id", "observation_panel"}
    result, seen_counts = [], {}
    for offset, (issue, scheme) in enumerate((i, s) for i in ISSUES for s in SCHEMES):
        wrapper = document["panels"][offset]
        if (set(wrapper) != expected_keys or any(wrapper[k] != v for k, v in identity.items())
                or wrapper["issue_time_s"] != issue or wrapper["design_id"] != scheme):
            raise ValueError("event identity, role or fixed panel ordering differs")
        panel = wrapper["observation_panel"]
        if (set(panel) != {"issue_time_s", "design_id", "report", "observations", "phase_history", "known_fixed_timing_plan"}
                or Q(str(panel["issue_time_s"])) != Q(issue) or panel["design_id"] != scheme):
            raise ValueError("inference panel includes undeclared fields or different issue")
        report = panel["report"]
        if (Q(str(report["available_at_s"])) > Q(issue)
                or Q(str(report["observed_at_s"])) > Q(str(report["available_at_s"]))):
            raise ValueError("incident report is not issue-time visible")
        counts, keys = [], set()
        for row in panel["observations"]:
            if (Q(str(row["available_at_s"])) > Q(issue)
                    or Q(str(row["observed_at_s"])) > Q(str(row["available_at_s"]))
                    or row.get("revised_at_s") is not None):
                raise ValueError("observation is not visible under the fixed clock")
            key = (row["channel_id"], row["observed_at_s"])
            if key in keys:
                raise ValueError("duplicate observation within panel")
            keys.add(key)
            if row["kind"] == "COUNT_INCREMENT":
                counts.append(row)
                if key in seen_counts and seen_counts[key] != row:
                    raise ValueError("one event changed its shared count stream")
                seen_counts[key] = row
            elif row["kind"] != "SPATIAL_MEAN_DENSITY" or scheme == SCHEMES[0]:
                raise ValueError("undeclared observation kind or count-only density")
        count = (15, 23, 51)[ISSUES.index(issue)]
        if len(counts) != count:
            raise ValueError("fixed visible count quantity differs")
        if any(Q(str(row["available_at_s"])) > Q(issue) for row in panel["phase_history"]):
            raise ValueError("future executed phase enters inference")
        result.append(panel)
    for j in range(0, 6, 2):
        if result[j]["observations"] != [r for r in result[j+1]["observations"] if r["kind"] == "COUNT_INCREMENT"]:
            raise ValueError("methods do not share the same visible counts")
    if len(seen_counts) != 51:
        raise ValueError("fixed event confidence family must retain 51 unique counts")
    return result


def generate_event(index, population, base, reference, guard=lambda: None, peak_kib=lambda: 0, progress=None):
    """One forward only; tests replace the solver and projection with artificial stubs."""
    identity = event_identity(index)
    parameters = draw_supply(event_rng(index), population["population"]["onset_s"])
    capacity_stages = stages(parameters, reference.horizon)
    caps = list(reference.node_caps)
    caps[3] = RateProfile(tuple(RateSegment(Q(s["start_s"]), Q(s["end_s"]),
        reference.links[0].capacity * Q(s["capacity_fraction"])) for s in capacity_stages))
    design = SerialDesign(reference.links, tuple(caps), reference.horizon, reference.signal_nodes)
    guard()
    solution = solve_serial_reference(design, SerialBudget(20000, 15., 512., peak_kib))
    record = {**serial_boundary_record(solution), "candidate_id": identity["event_id"], "role": ROLE,
              "parameters": parameters, "capacity_stages": capacity_stages, "new_exact_solution": True}
    payload = progress if progress is not None else {}
    payload.update(event=record, observation_stream=[], evaluation_observation_means=[])
    if record["status"] != "SERIAL_BOUNDARIES_CLOSED":
        return payload, {"panels": []}
    rng = event_rng(index, observation=True)
    stream, means = payload["observation_stream"], payload["evaluation_observation_means"]
    sigma = float(Q(population["observation_model"]["density_sigma_veh_per_m"]))
    jam = float(Q(base["fundamental_diagram"]["jam_density_veh_per_m"]))
    for row in schedule_rows(population):
        guard()
        mean = candidate_prediction(record, row, base)
        value = (sample_count(rng, mean) if row["kind"] == "COUNT_INCREMENT" else
                 sample_density(rng, mean, sigma=sigma, jam_density=jam))
        stream.append({**row, "value": value})
        means.append(mean)
    panels = [{**identity, "issue_time_s": issue, "design_id": scheme,
               "observation_panel": observation_panel(stream, population, issue, scheme, base)}
              for issue in ISSUES for scheme in SCHEMES]
    inputs = {"panels": panels}
    validate_inputs(inputs, index)
    guard()
    return payload, inputs


def intersect_density(count_intervals, transported):
    if count_intervals is None:
        return None
    combined = [[Q(v) for v in interval] for interval in count_intervals]
    if len(combined) != 3 or [r["road_index"] for r in transported] != [1, 2]:
        raise ValueError("three physical roads and two fixed density zones required")
    for row in transported:
        i = row["road_index"]
        lo, hi = map(Q, row["inventory_interval_veh"])
        combined[i] = [max(combined[i][0], lo), min(combined[i][1], hi)]
    return (None if any(lo > hi for lo, hi in combined)
            else [[str(value) for value in interval] for interval in combined])


def method_record(name, intervals):
    return {"method_id": name, "status": "FEASIBLE" if intervals is not None else "INFEASIBLE",
            "inventory_intervals_veh": intervals, "severity_interval": ["0", "1"],
            "future_recovery_intervals": [["0", "1"] for _ in range(3)]}


def infer_event(document, index, base, guard=lambda: None, progress=None):
    """Infer without receiving a trajectory, generating means or supply parameters."""
    panels = validate_inputs(document, index)
    results = progress if progress is not None else []
    for issue, count_panel, combined_panel in zip(ISSUES, panels[::2], panels[1::2]):
        guard()
        graph = build_graph(base, count_panel, with_delays=True)
        result = {"issue_time_s": issue, "count_panel": count_panel, "combined_panel": combined_panel,
                  "graph": graph, "graph_solution": {"status": "PARTIAL"},
                  "selected_density_observations": [], "transported_density_bounds": [], "methods": []}
        results.append(result)
        solution = solve_graph(graph, guard)
        result["graph_solution"] = solution
        if solution["status"] not in ("FEASIBLE", "INFEASIBLE"):
            raise ValueError("count graph has not completed")
        counts = solution["inventory_intervals_veh"] if solution["status"] == "FEASIBLE" else None
        selected = latest_rows(combined_panel)
        transported = [transported_interval(row, issue) for row in selected]
        combined = intersect_density(counts, transported)
        result.update({"selected_density_observations": selected,
            "transported_density_bounds": transported,
            "methods": [method_record(METHODS[0], [["0", "75/2"] for _ in range(3)]),
                        method_record(METHODS[1], counts), method_record(METHODS[2], combined)]})
        guard()
    return results


def read_inference_inputs(input_dir):
    """Read the one declared observation file, not a sibling truth/completion file."""
    return json.loads((input_dir / "inference-inputs.json").read_text(encoding="utf-8"))


def run(args):
    if (platform.system() != "Linux" or args.server_execution_ack != ACK
            or os.environ.get("T1_REFERENCE_ALLOCATION_ID") != args.allocation_id):
        raise RuntimeError("inventory evaluation requires its declared server allocation")
    import resource
    import signal
    config = json.loads(args.config.read_text(encoding="utf-8"))
    validate_config(config)
    identity = event_identity(args.event_index)
    base, _unused, references = load_design(ROOT / config["base_design_path"])
    args.output_dir.mkdir(parents=True, exist_ok=False)
    start, error, payload, results = monotonic(), None, {}, []
    wall_limit = 30 if args.mode == "generate" else 60
    peak_kib = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        if monotonic() - start > wall_limit or peak_kib() > 512 * 1024:
            raise RuntimeError(f"fixed {args.mode} {wall_limit} s/512 MiB budget exhausted")
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    with (args.output_dir / "run.log").open("x", encoding="utf-8", buffering=1) as log:
        log.write(f"START {args.mode} {identity['event_id']}\n")
        try:
            if args.mode == "generate":
                population = json.loads((ROOT / config["population_design_path"]).read_text(encoding="utf-8"))
                payload, inputs = generate_event(args.event_index, population, base, references["NO_EVENT"], guard, peak_kib, payload)
                if payload["event"]["status"] != "SERIAL_BOUNDARIES_CLOSED":
                    raise RuntimeError("new continuous event unresolved: " + str(payload["event"].get("error")))
                write_new(args.output_dir / "inference-inputs.json", inputs)
            else:
                if args.input_dir is None:
                    raise ValueError("inference requires its event inference-input directory")
                # This is the only data file opened by inference. No event record or labels are read.
                inputs = read_inference_inputs(args.input_dir)
                infer_event(inputs, args.event_index, base, guard, results)
                payload = {"results": results, "evaluation_labels_read": False}
            guard()
        except Exception as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
            if args.mode == "infer":
                payload = {"results": results, "evaluation_labels_read": False}
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        complete = error is None
        metadata = {**identity, "scope": config["scope"], "source_commit": args.source_commit,
            "environment": environment(args.allocation_id), "all_requested_checks_passed": complete,
            "error": error, "elapsed_seconds": monotonic()-start, "peak_rss_mib": peak_kib()/1024,
            "scientific_status": "PENDING_INDEPENDENT_READOUT" if complete else "PARTIAL",
            "new_ctm_solutions": 0, "new_continuous_solutions": int(args.mode == "generate" and "event" in payload)}
        if args.mode == "generate":
            write_new(args.output_dir / "event-record.json", {**metadata, **payload})
            summary = {**metadata, "event_status": payload.get("event", {}).get("status"),
                       "observation_count": len(payload.get("observation_stream", []))}
            write_new(args.output_dir / "generation-summary.json", summary)
        else:
            write_new(args.output_dir / "envelope-readout.json", {**metadata, **payload})
            summary = {**metadata, "evaluation_labels_read": False, "graph_count": len(results),
                "panel_statuses": [{"issue_time_s": row["issue_time_s"], "method_id": m["method_id"], "status": m["status"]}
                                   for row in results for m in row["methods"]]}
            write_new(args.output_dir / "inference-summary.json", summary)
        log.write(metadata["scientific_status"] + "\n")
    print(json.dumps({"event_id": identity["event_id"], "mode": args.mode, "complete": complete, "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("generate", "infer"), required=True)
    parser.add_argument("--event-index", type=int, required=True)
    for name in ("config", "output-dir"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--input-dir", type=Path)
    for name in ("source-commit", "allocation-id", "server-execution-ack"):
        parser.add_argument("--" + name, required=True)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
