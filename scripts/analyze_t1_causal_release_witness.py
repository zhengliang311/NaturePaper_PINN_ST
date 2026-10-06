#!/usr/bin/env python3
"""Server-only exact observation comparison and new release physical readout.

Old physics is not re-evaluated. A negative scientific witness is a completed
readout, whereas invalid new physics or missing evidence is an execution failure.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import platform
from time import monotonic

import numpy as np

import analyze_t1_two_signal_finite_measurement as finite
from analyze_t1_two_signal_supply_catalogue_stress import verify_new_ctm
from analyze_t1_two_signal_supply_loss_reference import (
    AffineCurve, margin_state, node_capacities, physics, reference_count,
    verify_reference_arm,
)

ROOT = Path(__file__).resolve().parents[1]
need = finite.need


def available_schedule(measurement, issue, design_id):
    """Exact clocks; omitted unavailable records never receive zero values."""
    issue, schedule = Q(issue), measurement["observations"]
    channels = [(row, "COUNT_INCREMENT") for row in schedule["counts"]]
    if design_id == "BOUNDARY_COUNTS_AND_TWO_DENSITY_ZONES":
        channels += [(row, "SPATIAL_MEAN_DENSITY") for row in schedule["densities"]]
    rows, index = [], 0
    step = Q(schedule["interval_s"])
    time = Q(schedule["start_s"]) + step
    while time <= issue:
        for channel, kind in channels:
            delay = Q(channel["available_delay_s"])
            if index % schedule["temporal_retention_every_n"] != channel["retain_remainder"] or time + delay > issue:
                continue
            row = {"channel_id": channel["id"], "kind": kind,
                   "observed_at_s": str(time), "available_at_s": str(time + delay)}
            if kind == "COUNT_INCREMENT":
                row.update(node_index=channel["node_index"], interval_start_s=str(time - step))
            else:
                row.update(segment_index=channel["segment_index"], left_m=channel["left_m"], right_m=channel["right_m"])
            rows.append(row)
        index += 1
        time += step
    return rows


def exact_observations(curves, rows, base):
    v, w, jam, _capacity, _demand, lengths = physics(base)
    values = []
    for row in rows:
        time = Q(row["observed_at_s"])
        if row["kind"] == "COUNT_INCREMENT":
            curve = curves[row["node_index"]]
            values.append(curve.value(time) - curve.value(Q(row["interval_start_s"])))
        else:
            i, left, right = row["segment_index"], Q(row["left_m"]), Q(row["right_m"])
            at = lambda x: reference_count(x, time, curves[i], curves[i + 1], lengths[i], v, w, jam)
            values.append((at(left) - at(right)) / (right - left))
    return values


def ctm_observations(data, rows):
    values = []
    for row in rows:
        at = finite.state_index(data, row["observed_at_s"])
        if row["kind"] == "COUNT_INCREMENT":
            before = finite.state_index(data, row["interval_start_s"])
            node = row["node_index"]
            values.append(float(data["node_cumulative_veh"][at, node] - data["node_cumulative_veh"][before, node]))
        else:
            i, left, right = row["segment_index"], Q(row["left_m"]), Q(row["right_m"])
            first, last = map(int, data["segment_cell_offsets"][i:i + 2])
            dx = Q(str(float(data["dx_m"])))
            overlap = [max(Q(0), min((j + 1) * dx, right) - max(j * dx, left)) for j in range(last - first)]
            need("complete prescribed footprint", sum(overlap, Q(0)) == right - left)
            values.append(float(np.dot(data["step_density_veh_per_m"][at, first:last], list(map(float, overlap))) / float(right - left)))
    return np.asarray(values, dtype=float)


def constant_rate(curve, start, end, value):
    cuts = sorted({start, end, *(t for t in curve.starts if start < t < end)})
    return all(curve.rate((a + b) / 2) == value for a, b in zip(cuts[:-1], cuts[1:]))


def equal_curve_prefix(old, new, end):
    for first, second in zip(old, new):
        cuts = {Q(0), end, *(t for t in first.starts if 0 < t < end), *(t for t in second.starts if 0 < t < end)}
        if any(first.value(t) != second.value(t) for t in cuts):
            return False
    return True


def continuous_window(record, curves, design, lower, upper):
    """Only the prescribed current green window, not old full-horizon physics."""
    v, w, jam, capacity, _demand, lengths = physics(design)
    cuts = sorted({lower, upper, *(Q(row[key]) for row in record["intervals"] for key in ("start_s", "end_s")
                                    if lower < Q(row[key]) < upper)})
    pieces, opportunity, duration = [], Q(0), Q(0)
    for a, b in zip(cuts[:-1], cuts[1:]):
        midpoint = (a + b) / 2
        state = margin_state(curves, midpoint, lengths, v, w, jam, capacity)
        sending, receiving = state[2][1], state[3][2]
        permission = node_capacities(midpoint, design, "EVENT_INTERNAL_CLOSURE")[2]
        nominal, actual = min(sending, permission), curves[2].rate(midpoint)
        gap = nominal - actual
        need("nonnegative comparison opportunity gap", gap >= 0)
        opportunity += (b - a) * gap
        if gap > 0:
            duration += b - a
        density = (actual / v if state[1][2] > 0 else jam - curves[3].rate(midpoint - lengths[2] / w) / w)
        pieces.append({"start_s": str(a), "end_s": str(b), "sending_veh_per_s": str(sending),
                       "receiving_veh_per_s": str(receiving), "permitted_capacity_veh_per_s": str(permission),
                       "nominal_permitted_sending_veh_per_s": str(nominal), "actual_flow_veh_per_s": str(actual),
                       "receiving_opportunity_loss_veh_per_s": str(gap), "downstream_right_density_veh_per_m": str(density)})
    blocked = bool(pieces) and all(Q(row["receiving_opportunity_loss_veh_per_s"]) == capacity
                                and Q(row["permitted_capacity_veh_per_s"]) == capacity for row in pieces)
    clear = bool(pieces) and all(Q(row["receiving_opportunity_loss_veh_per_s"]) == 0
                              and Q(row["sending_veh_per_s"]) == capacity
                              and Q(row["receiving_veh_per_s"]) == capacity
                              and Q(row["permitted_capacity_veh_per_s"]) == capacity for row in pieces)
    return {"window_s": [str(lower), str(upper)], "unserved_sending_opportunity_veh": str(opportunity),
            "positive_receiving_loss_duration_s": str(duration), "full_capacity_blockage_throughout_window": blocked,
            "capacity_service_without_receiving_loss_throughout_window": clear, "pieces": pieces,
            "opportunity_is_unique_vehicle_count": False}


def ctm_window(data, lower, upper, issue):
    mask = (data["step_time_start_s"] >= float(lower)) & (data["step_time_end_s"] <= float(upper))
    time = data["step_time_start_s"][mask]
    widths = data["step_time_end_s"][mask] - time
    actual = data["node_flux_veh_per_s"][mask, 2]
    nominal = data["node_nominal_permitted_sending_veh_per_s"][mask, 2]
    gap = nominal - actual
    at = finite.state_index(data, issue)
    return {"actual_service_veh": float(np.sum(widths * actual)),
            "unserved_sending_opportunity_veh": float(np.sum(widths * gap)),
            "minimum_receiving_gap_veh_per_s": float(np.min(gap)), "maximum_receiving_gap_veh_per_s": float(np.max(gap)),
            "strictly_positive_gap_steps": int(np.count_nonzero(gap > 0.)),
            "road_inventory_veh_at_issue": data["road_inventory_veh"][at].tolist(),
            "finite_sharp_front_category_certified": False,
            "step_readout": [{"start_s": float(t), "end_s": float(t + width), "actual_flow_veh_per_s": float(f),
                              "receiving_gap_veh_per_s": float(g)} for t, width, f, g in zip(time, widths, actual, gap)]}


def analyse_witness(config, measurement, base, old_record, new_record, old_ctm, new_ctm, grid, check=lambda: None):
    horizon, issue = Q(config["horizon_seconds"]), Q(config["issue_time_s"])
    old_curves = [AffineCurve(rows, Q(base["horizon_seconds"])) for rows in old_record["boundaries"]]
    released = deepcopy(base)
    released["horizon_seconds"] = str(horizon)
    next(row for row in released["arms"] if row["arm_id"] == "EVENT_INTERNAL_CLOSURE")["capacity_stages"] = config["arm"]["capacity_stages"]
    new_report = verify_reference_arm(new_record, released, "EVENT_INTERNAL_CLOSURE", check)
    new_curves = new_report["curves"]
    need("new exact prospective budget", new_record["elapsed_seconds"] <= 15 and new_record["analytic_event_count"] <= 20000)
    need("one complete fine grid", grid["complete"] and grid["error"] is None and grid["elapsed_seconds"] <= 30)
    physical_ctm = verify_new_ctm(new_ctm, grid, released, check)
    need("actual requested grid dimensions", grid["step_count"] == physical_ctm["step_count"]
         and grid["cell_count"] == physical_ctm["cell_count"])
    observations, observation_sources = [], []
    for design in config["comparison"]["design_ids"]:
        check()
        schedule = available_schedule(measurement, issue, design)
        old_exact, new_exact = exact_observations(old_curves, schedule, base), exact_observations(new_curves, schedule, base)
        old_numeric, new_numeric = ctm_observations(old_ctm, schedule), ctm_observations(new_ctm, schedule)
        exact_equal, grid_equal = old_exact == new_exact, bool(np.array_equal(old_numeric, new_numeric))
        observations.append({"design_id": design, "observation_count": len(schedule),
                             "continuous_observations_exactly_equal": exact_equal, "fine_ctm_observations_exactly_equal": grid_equal})
        observation_sources.append({"design_id": design, "schedule": schedule,
            "continuous_closed_values": list(map(str, old_exact)), "continuous_released_values": list(map(str, new_exact)),
            "fine_ctm_closed_values": old_numeric.tolist(), "fine_ctm_released_values": new_numeric.tolist()})
    release = Q(config["arm"]["capacity_stages"][2]["start_s"])
    lower, upper = map(Q, config["comparison"]["blocking_window_s"])
    v, w, jam, capacity, _demand, lengths = physics(base)
    inventory = old_curves[2].value(release) - old_curves[3].value(release)
    new_inventory = new_curves[2].value(release) - new_curves[3].value(release)
    backward_arrival = release + lengths[2] / w
    prefix = equal_curve_prefix(old_curves, new_curves, release)
    jam_supported = inventory == new_inventory == jam * lengths[2]
    release_flux_supported = constant_rate(new_curves[3], release, upper - lengths[2] / w, capacity)
    no_entry_before_arrival = constant_rate(new_curves[2], release, backward_arrival, Q(0))
    critical = capacity / v
    speed = capacity / (critical - jam)
    proof = {"release_time_s": str(release), "boundary_prefix_exactly_equal": prefix,
             "old_c_up_inventory_veh_at_release": str(inventory), "new_c_up_inventory_veh_at_release": str(new_inventory),
             "jam_storage_veh": str(jam * lengths[2]), "full_jam_at_release_supported": jam_supported,
             "new_point_output_equals_capacity_over_required_history": release_flux_supported,
             "new_point_output_support_window_s": [str(release), str(upper - lengths[2] / w)],
             "no_entry_before_backward_arrival": no_entry_before_arrival,
             "jam_density_veh_per_m": str(jam), "critical_density_veh_per_m": str(critical),
             "release_density_jump_veh_per_m": str(jam - critical), "release_wave_speed_m_per_s": str(speed),
             "backward_release_arrival_s": str(backward_arrival) if jam_supported and release_flux_supported and no_entry_before_arrival else None,
             "backward_release_characteristic_verified": prefix and jam_supported and release_flux_supported
                 and no_entry_before_arrival and speed == -w}
    old_window = continuous_window(old_record, old_curves, base, lower, upper)
    new_window = continuous_window(new_record, new_curves, released, lower, upper)
    expected_verified = (proof["backward_release_characteristic_verified"]
        and backward_arrival == Q(config["comparison"]["expected_release_arrival_s"])
        and Q(old_window["unserved_sending_opportunity_veh"]) == Q(config["comparison"]["expected_closed_unserved_sending_opportunity_veh"])
        and Q(new_window["unserved_sending_opportunity_veh"]) == Q(config["comparison"]["expected_released_unserved_sending_opportunity_veh"]))
    continuous_equal = all(row["continuous_observations_exactly_equal"] for row in observations)
    ctm_equal = all(row["fine_ctm_observations_exactly_equal"] for row in observations)
    established = continuous_equal and expected_verified and old_window["full_capacity_blockage_throughout_window"]
    established = established and new_window["capacity_service_without_receiving_loss_throughout_window"]
    closed_ctm, clear_ctm = ctm_window(old_ctm, lower, upper, issue), ctm_window(new_ctm, lower, upper, issue)
    state = lambda curves: [str(curves[a].value(issue) - curves[b].value(issue)) for a, b in ((0, 1), (1, 2), (2, 4))]
    summary = {"all_requested_checks_passed": True, "observations": observations,
        "continuous_observations_exactly_equal": continuous_equal, "fine_ctm_observations_exactly_equal": ctm_equal,
        "continuous_witness_established": established, "expected_continuous_relations_verified": expected_verified,
        "scientific_status": ("CONTINUOUS_CURRENT_WINDOW_NONIDENTIFIABILITY_WITNESS_ESTABLISHED"
                              if established else "WITNESS_UNRESOLVED"),
        "witness_scope": "CURRENT_J2_GREEN_WINDOW_BLOCKAGE_NOT_EVER_SPILLBACK",
        "release_proof": proof,
        "continuous_closed_window": {k: value for k, value in old_window.items() if k != "pieces"},
        "continuous_released_window": {k: value for k, value in new_window.items() if k != "pieces"},
        "fine_ctm_closed_window": {k: value for k, value in closed_ctm.items() if k != "step_readout"},
        "fine_ctm_released_window": {k: value for k, value in clear_ctm.items() if k != "step_readout"},
        "continuous_physical_road_inventory_veh_at_issue": {"closed": state(old_curves), "released": state(new_curves)},
        "current_supply_loss_at_issue": {"closed": "1", "released": "0"},
        "new_continuous_physical_readout": new_report["summary"], "new_fine_ctm_physical_readout": physical_ctm,
        "old_physical_readout_repeated": False, "fine_ctm_sharp_front_category_certified": False}
    scientific_release = {key: proof[key] for key in (
        "release_time_s", "old_c_up_inventory_veh_at_release", "new_c_up_inventory_veh_at_release",
        "jam_storage_veh", "new_point_output_support_window_s", "jam_density_veh_per_m",
        "critical_density_veh_per_m", "release_density_jump_veh_per_m", "release_wave_speed_m_per_s",
        "backward_release_arrival_s")}
    scientific_window = lambda row: {key: row[key] for key in (
        "window_s", "unserved_sending_opportunity_veh", "positive_receiving_loss_duration_s", "pieces")}
    source = {"issue_time_s": str(issue), "observations": observation_sources, "release": scientific_release,
              "models": {"continuous": "CONTINUOUS_TRIANGULAR_FUNDAMENTAL_DIAGRAM_REFERENCE",
                         "fine_ctm": "CELL_TRANSMISSION_MODEL_6_25_M_0_25_S"},
              "units": {"count": "veh", "density": "veh/m", "flow": "veh/s", "time": "s",
                        "inventory": "veh", "wave_speed": "m/s", "supply_loss": "dimensionless"},
              "continuous_closed_window": scientific_window(old_window),
              "continuous_released_window": scientific_window(new_window),
              "fine_ctm_closed_window": {k: value for k, value in closed_ctm.items() if k != "finite_sharp_front_category_certified"},
              "fine_ctm_released_window": {k: value for k, value in clear_ctm.items() if k != "finite_sharp_front_category_certified"},
              "continuous_physical_road_inventory_veh_at_issue": summary["continuous_physical_road_inventory_veh_at_issue"],
              "current_supply_loss_at_issue": summary["current_supply_loss_at_issue"]}
    return summary, source


def run(args):
    allocation = os.environ.get("T1_REFERENCE_ALLOCATION_ID")
    if platform.system() != "Linux" or not allocation:
        raise RuntimeError("actual causal witness readout requires its admitted server allocation")
    import resource
    import signal
    args.output_path.parent.mkdir(parents=True, exist_ok=True)
    started, report, source, error, source_commit, origin_commit = monotonic(), {}, {}, None, None, None
    peak = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    def guard(_signum=None, _frame=None):
        need("independent 60 s and 512 MiB budget", monotonic() - started <= 60 and peak() <= 512 * 1024)
    signal.signal(signal.SIGALRM, guard)
    signal.setitimer(signal.ITIMER_REAL, .25, .25)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        need("fixed causal release scope and budget", config["scope"] == "T1_CAUSAL_RELEASE_WITNESS_DEVELOPMENT_ONLY"
             and config["budget"]["maximum_independent_readout_wall_seconds_total"] == 60
             and config["budget"]["maximum_peak_rss_mib"] == 512 and config["budget"]["threads"] == 1)
        base = json.loads((ROOT / config["base_design_path"]).read_text(encoding="utf-8"))
        measurement = json.loads((ROOT / config["observation_design_path"]).read_text(encoding="utf-8"))
        need("fixed original input", args.input_run_dir.resolve() == Path(config["origin"]["run_dir"]).resolve())
        origin_commit = config["origin"]["source_commit"]
        old = json.loads((args.input_run_dir / "traffic-results/reference-boundaries.json").read_text(encoding="utf-8"))
        receipt = json.loads((args.input_run_dir / "independent-analysis/independent-summary.json").read_text(encoding="utf-8"))
        need("old independent completion reused", old["source_commit"] == receipt["source_commit"] == origin_commit
             and receipt["error"] is None and receipt["all_independent_physical_checks_passed"] and receipt["all_requested_cells_analyzed"])
        records = json.loads((args.run_dir / "reference-boundaries.json").read_text(encoding="utf-8"))
        construction = json.loads((args.run_dir / "simulation-summary.json").read_text(encoding="utf-8"))
        source_commit = construction["source_commit"]
        arm_id = config["arm"]["arm_id"]
        need("new actual completed source allocation", construction["all_requested_construction_completed"]
             and construction["error"] is None and records["source_commit"] == source_commit
             and records["input_source_commit"] == construction["input_source_commit"] == origin_commit
             and construction["environment"]["t1_reference_allocation_id"] == allocation
             and construction["new_exact_solution_count"] == construction["new_ctm_solution_count"] == 1)
        grid = construction["arms"][arm_id]["grid_results"][0]
        need("one requested fine grid", len(construction["arms"][arm_id]["grid_results"]) == 1
             and grid["grid_id"] == config["grid"]["grid_id"])
        guard()
        with np.load(args.run_dir / grid["npz_filename"], allow_pickle=False) as archive:
            new_ctm = {key: archive[key] for key in archive.files}
        old_file = f"{config['origin']['arm_id']}_{config['origin']['grid_id']}.npz"
        old_keys = set(finite.ARRAY_KEYS) | {"step_time_start_s", "step_time_end_s", "node_flux_veh_per_s", "node_nominal_permitted_sending_veh_per_s"}
        guard()
        with np.load(args.input_run_dir / "traffic-results" / old_file, allow_pickle=False) as archive:
            old_ctm = {key: archive[key] for key in old_keys}
        report, source = analyse_witness(config, measurement, base, old["arms"][config["origin"]["arm_id"]],
                                        records["arms"][arm_id], old_ctm, new_ctm, grid, guard)
        guard()
    except Exception as exc:
        error = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    complete = error is None and report.get("all_requested_checks_passed") is True
    source_path = args.output_path.parent / "causal-release-source-data.json"
    metadata = {"source_commit": source_commit, "input_source_commit": origin_commit,
                "environment": finite.environment(allocation), "error": error, "all_requested_checks_passed": complete,
                "elapsed_seconds": monotonic() - started, "peak_rss_mib": peak() / 1024,
                "scope": "T1_CAUSAL_RELEASE_WITNESS_DEVELOPMENT_ONLY", "source_data_path": str(source_path),
                "full_t1_gp2_pinn_or_real_world_validated": False}
    finite.write_new(source_path, source)
    finite.write_new(args.output_path, {**report, **metadata})
    print(json.dumps({"all_requested_checks_passed": complete, "continuous_witness_established": report.get("continuous_witness_established", False), "error": error}))
    return 0 if complete else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("config", "input-run-dir", "run-dir", "output-path"):
        parser.add_argument("--" + key, required=True, type=Path)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
