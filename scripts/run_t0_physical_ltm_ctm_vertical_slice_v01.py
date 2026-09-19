#!/usr/bin/env python3
"""Run the fixed 90-minute physical CTM--independent-LTM development slice."""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.physics import (  # noqa: E402
    NetworkJunction,
    NetworkLink,
    SynchronousNetworkCTM,
    TriangularFundamentalDiagram,
)
from cascade_pinn.reference.independent_ltm import (  # noqa: E402
    EmptySerialLTMResult,
    run_empty_serial_ltm,
    triangular_capacity,
)


def _write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n",
        encoding="utf-8",
    )


def _require_server_execution(
    config: dict[str, Any], server_execution_ack: str
) -> None:
    policy = config["execution_policy"]
    if platform.system() != policy["required_operating_system"]:
        raise RuntimeError("traffic evolution is restricted to the declared server OS")
    if server_execution_ack != policy["required_server_acknowledgement"]:
        raise RuntimeError("the explicit server-execution acknowledgement is absent")


def _capacity_factor(arm: dict[str, Any], time_seconds: float) -> float:
    if arm["event_capacity_profile"] == "constant_one":
        return 1.0
    onset = float(arm["onset_seconds"])
    plateau_end = float(arm["plateau_end_seconds"])
    recovery_end = float(arm["recovery_end_seconds"])
    reduced = float(arm["reduced_capacity_factor"])
    if time_seconds < onset:
        return 1.0
    if time_seconds < plateau_end:
        return reduced
    if time_seconds < recovery_end:
        fraction = (time_seconds - plateau_end) / (recovery_end - plateau_end)
        return reduced + fraction * (1.0 - reduced)
    return 1.0


def _restriction_times(
    admission_mass: np.ndarray,
    *,
    requested_mass_per_step: float,
    dt_seconds: float,
) -> tuple[float | None, float | None]:
    tolerance = 1e-10 * max(1.0, requested_mass_per_step)
    restricted = np.flatnonzero(admission_mass < requested_mass_per_step - tolerance)
    if restricted.size == 0:
        return None, None
    onset = float(restricted[0] * dt_seconds)
    clearance = (
        float((restricted[-1] + 1) * dt_seconds)
        if int(restricted[-1]) + 1 < admission_mass.size
        else None
    )
    return onset, clearance


def _common_summary(
    *,
    times: np.ndarray,
    source_mass: np.ndarray,
    sink_mass: np.ndarray,
    total_storage: np.ndarray,
    ledger_residual: np.ndarray,
    hard_violation_count: int,
    source_request_mass_per_step: float,
    output_interval_seconds: float,
    tail_start_seconds: int,
    tail_end_seconds: int,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    cumulative_source = np.concatenate(([0.0], np.cumsum(source_mass)))
    cumulative_sink = np.concatenate(([0.0], np.cumsum(sink_mass)))
    dt_seconds = float(times[1] - times[0])
    output_stride = output_interval_seconds / dt_seconds
    rounded_stride = int(round(output_stride))
    if not np.isclose(output_stride, rounded_stride, rtol=0.0, atol=1e-12):
        raise ValueError("output interval must be an integer multiple of the time step")
    sample_indices = np.arange(0, times.size, rounded_stride, dtype=np.int64)
    onset, clearance = _restriction_times(
        source_mass,
        requested_mass_per_step=source_request_mass_per_step,
        dt_seconds=dt_seconds,
    )
    scale = max(
        1.0,
        float(np.max(np.abs(total_storage))),
        float(cumulative_source[-1]),
        float(cumulative_sink[-1]),
    )
    tail_mask = (times >= tail_start_seconds) & (times <= tail_end_seconds)
    tail_storage = total_storage[tail_mask]
    sampled = {
        "time_seconds": times[sample_indices],
        "cumulative_source_admission_vehicles": cumulative_source[sample_indices],
        "cumulative_sink_discharge_vehicles": cumulative_sink[sample_indices],
        "corridor_vehicle_storage": total_storage[sample_indices],
    }
    summary = {
        "maximum_relative_ledger_error": float(np.max(np.abs(ledger_residual)) / scale),
        "hard_violation_count": int(hard_violation_count),
        "source_restriction_onset_seconds": onset,
        "source_restriction_clearance_seconds": clearance,
        "peak_corridor_vehicle_storage": float(np.max(total_storage)),
        "tail_storage_minimum_vehicles": float(np.min(tail_storage)),
        "tail_storage_maximum_vehicles": float(np.max(tail_storage)),
        "tail_storage_range_vehicles": float(np.ptp(tail_storage)),
        "final_cumulative_source_admission_vehicles": float(cumulative_source[-1]),
        "final_cumulative_sink_discharge_vehicles": float(cumulative_sink[-1]),
        "sampled_trajectory": {key: values.tolist() for key, values in sampled.items()},
    }
    return summary, sampled


def _run_ltm_arm(
    config: dict[str, Any], arm: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    arm_started = time.perf_counter()
    fd = config["fundamental_diagram"]
    network = config["network"]
    simulation = config["simulation"]
    dt = float(simulation["time_step_seconds"])
    steps = int(simulation["duration_seconds"] / dt)
    capacity = float(fd["derived_capacity_vehicles_per_s"])
    factors = np.ones((steps, len(network["link_lengths_m"]) - 1), dtype=np.float64)
    event_node = int(network["event_node_index_zero_based"])
    for step in range(steps):
        factors[step, event_node] = _capacity_factor(arm, step * dt)

    result: EmptySerialLTMResult = run_empty_serial_ltm(
        link_lengths_m=network["link_lengths_m"],
        free_flow_speed_mps=float(fd["free_flow_speed_mps"]),
        congestion_wave_speed_mps=float(fd["congestion_wave_speed_mps"]),
        jam_density_vehicles_per_m=float(fd["jam_density_vehicles_per_m"]),
        dt_seconds=dt,
        steps=steps,
        source_demand_vehicles_per_second=(
            float(network["source_demand_fraction_of_capacity"]) * capacity
        ),
        sink_supply_vehicles_per_second=(
            float(network["sink_supply_fraction_of_capacity"]) * capacity
        ),
        internal_capacity_factors=factors,
    )
    tolerance = 1e-10
    hard_violations = int(
        np.count_nonzero(result.link_vehicle_storage < -tolerance)
        + np.count_nonzero(
            result.link_vehicle_storage
            > result.link_storage_vehicles[np.newaxis, :] + tolerance
        )
        + np.count_nonzero(np.diff(result.cumulative_entries, axis=0) < -tolerance)
        + np.count_nonzero(np.diff(result.cumulative_exits, axis=0) < -tolerance)
    )
    summary, sampled = _common_summary(
        times=result.times_seconds,
        source_mass=result.source_admission_mass,
        sink_mass=result.sink_discharge_mass,
        total_storage=result.total_vehicle_storage,
        ledger_residual=result.ledger_residual,
        hard_violation_count=hard_violations,
        source_request_mass_per_step=(
            float(network["source_demand_fraction_of_capacity"]) * capacity * dt
        ),
        output_interval_seconds=float(simulation["common_output_interval_seconds"]),
        tail_start_seconds=int(config["criteria"]["tail_start_seconds"]),
        tail_end_seconds=int(config["criteria"]["tail_end_seconds"]),
    )
    summary["method"] = "INDEPENDENT_CUMULATIVE_CURVE_LTM"
    summary["free_flow_lag_steps"] = result.free_flow_lag_steps.tolist()
    summary["backward_wave_lag_steps"] = result.backward_wave_lag_steps.tolist()
    summary["budget"] = {
        "solver_steps": steps,
        "ltm_link_steps": steps * len(network["link_lengths_m"]),
        "ltm_node_steps": steps * (len(network["link_lengths_m"]) - 1),
        "ctm_cell_updates": 0,
    }
    summary["elapsed_wall_seconds"] = time.perf_counter() - arm_started
    return summary, sampled


def _run_ctm_arm(
    config: dict[str, Any], arm: dict[str, Any], cell_width_m: float
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    arm_started = time.perf_counter()
    fd_spec = config["fundamental_diagram"]
    network_spec = config["network"]
    simulation = config["simulation"]
    dt = float(simulation["time_step_seconds"])
    duration = int(simulation["duration_seconds"])
    fd = TriangularFundamentalDiagram(
        float(fd_spec["free_flow_speed_mps"]),
        float(fd_spec["congestion_wave_speed_mps"]),
        float(fd_spec["jam_density_vehicles_per_m"]),
    )
    lengths = [float(value) for value in network_spec["link_lengths_m"]]
    cell_counts = [int(round(length / cell_width_m)) for length in lengths]
    links = (
        NetworkLink("link_1", fd, lengths[0], cell_counts[0], None, "node_1"),
        NetworkLink("link_2", fd, lengths[1], cell_counts[1], "node_1", "node_2"),
        NetworkLink("link_3", fd, lengths[2], cell_counts[2], "node_2", None),
    )
    def event_factor(time_seconds: float) -> float:
        return _capacity_factor(arm, time_seconds)

    model = SynchronousNetworkCTM(
        links=links,
        junctions=(
            NetworkJunction(
                "node_1", "one_to_one", ("link_1",), ("link_2",)
            ),
            NetworkJunction(
                "node_2",
                "one_to_one",
                ("link_2",),
                ("link_3",),
                movement_capacity_factors=(event_factor,),
            ),
        ),
        dt=dt,
        source_demands={
            "link_1": float(network_spec["source_demand_fraction_of_capacity"])
            * fd.capacity
        },
        sink_supplies={
            "link_3": float(network_spec["sink_supply_fraction_of_capacity"])
            * fd.capacity
        },
    )
    initial = {
        link.link_id: np.zeros(link.n_cells, dtype=np.float64) for link in links
    }
    result = model.run(initial, steps=int(duration / dt))
    source_mass = np.asarray(result.source_inflows["link_1"]) * dt
    sink_mass = np.asarray(result.sink_outflows["link_3"]) * dt
    total_storage = np.zeros(result.times.size, dtype=np.float64)
    density_violations = 0
    for link in links:
        density = np.asarray(result.link_densities[link.link_id])
        total_storage += np.sum(density, axis=1, dtype=np.float64) * link.dx
        density_violations += int(
            np.count_nonzero(density < -1e-10)
            + np.count_nonzero(density > fd.jam_density + 1e-10)
        )
    ledger_residual = np.concatenate(
        (
            [0.0],
            [step.cumulative_balance_residual for step in result.ledger.steps],
        )
    )
    summary, sampled = _common_summary(
        times=np.asarray(result.times),
        source_mass=source_mass,
        sink_mass=sink_mass,
        total_storage=total_storage,
        ledger_residual=ledger_residual,
        hard_violation_count=density_violations,
        source_request_mass_per_step=(
            float(network_spec["source_demand_fraction_of_capacity"])
            * fd.capacity
            * dt
        ),
        output_interval_seconds=float(simulation["common_output_interval_seconds"]),
        tail_start_seconds=int(config["criteria"]["tail_start_seconds"]),
        tail_end_seconds=int(config["criteria"]["tail_end_seconds"]),
    )
    summary["method"] = "GODUNOV_CTM"
    summary["cell_width_m"] = cell_width_m
    summary["cells_per_link"] = cell_counts
    summary["cfl"] = fd.maximum_wave_speed * dt / cell_width_m
    summary["budget"] = {
        "solver_steps": int(duration / dt),
        "ltm_link_steps": 0,
        "ltm_node_steps": 0,
        "ctm_cell_updates": int(duration / dt) * sum(cell_counts),
    }
    summary["elapsed_wall_seconds"] = time.perf_counter() - arm_started
    return summary, sampled


def _curve_differences(
    candidate: dict[str, np.ndarray], reference: dict[str, np.ndarray]
) -> dict[str, float]:
    return {
        key: float(np.max(np.abs(candidate[key] - reference[key])))
        for key in (
            "cumulative_source_admission_vehicles",
            "cumulative_sink_discharge_vehicles",
            "corridor_vehicle_storage",
        )
    }


def _tail_recovery_metrics(
    no_event: dict[str, np.ndarray],
    event: dict[str, np.ndarray],
    *,
    tail_start_seconds: float,
    tail_end_seconds: float,
) -> dict[str, float | int]:
    times = no_event["time_seconds"]
    tail_mask = (times >= tail_start_seconds) & (times <= tail_end_seconds)
    excess = (
        event["corridor_vehicle_storage"][tail_mask]
        - no_event["corridor_vehicle_storage"][tail_mask]
    )
    return {
        "common_output_count": int(np.count_nonzero(tail_mask)),
        "event_minus_no_event_minimum_vehicles": float(np.min(excess)),
        "event_minus_no_event_maximum_vehicles": float(np.max(excess)),
        "event_minus_no_event_maximum_absolute_vehicles": float(np.max(np.abs(excess))),
    }


def _fine_not_worse_details(
    fine: dict[str, dict[str, Any]],
    coarse: dict[str, dict[str, Any]],
    *,
    tolerance: float,
) -> dict[str, bool]:
    details: dict[str, bool] = {}
    for arm_id, fine_arm in fine.items():
        coarse_arm = coarse[arm_id]
        for field, fine_value in fine_arm[
            "curve_max_absolute_differences_vehicles"
        ].items():
            coarse_value = coarse_arm["curve_max_absolute_differences_vehicles"][field]
            details[f"{arm_id}:curve:{field}"] = fine_value <= coarse_value + tolerance
        for field, fine_value in fine_arm["timing_absolute_differences_seconds"].items():
            coarse_value = coarse_arm["timing_absolute_differences_seconds"][field]
            if fine_value is not None and coarse_value is not None:
                details[f"{arm_id}:timing:{field}"] = (
                    fine_value <= coarse_value + tolerance
                )
    return details


def _realized_budget(
    methods: dict[str, dict[str, dict[str, Any]]]
) -> dict[str, int]:
    runs = [run for method in methods.values() for run in method.values()]
    ltm_runs = list(methods["LTM"].values())
    ctm_runs = [
        run
        for method_id, method in methods.items()
        if method_id != "LTM"
        for run in method.values()
    ]
    return {
        "run_count": len(runs),
        "total_solver_steps": sum(run["budget"]["solver_steps"] for run in runs),
        "ltm_solver_steps": sum(run["budget"]["solver_steps"] for run in ltm_runs),
        "ltm_link_steps": sum(run["budget"]["ltm_link_steps"] for run in ltm_runs),
        "ltm_node_steps": sum(run["budget"]["ltm_node_steps"] for run in ltm_runs),
        "ctm_solver_steps": sum(run["budget"]["solver_steps"] for run in ctm_runs),
        "ctm_cell_updates": sum(run["budget"]["ctm_cell_updates"] for run in ctm_runs),
    }


def run(
    config_path: Path,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
) -> int:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    _require_server_execution(config, server_execution_ack)
    if output_dir.exists():
        raise FileExistsError(f"output directory already exists: {output_dir}")
    output_dir.mkdir(parents=True)
    started = time.time()
    fd_spec = config["fundamental_diagram"]
    derived_capacity = triangular_capacity(
        float(fd_spec["free_flow_speed_mps"]),
        float(fd_spec["congestion_wave_speed_mps"]),
        float(fd_spec["jam_density_vehicles_per_m"]),
    )
    if not np.isclose(
        derived_capacity,
        float(fd_spec["derived_capacity_vehicles_per_s"]),
        rtol=0.0,
        atol=1e-15,
    ):
        raise ValueError("configured derived capacity disagrees with the physical parameters")

    methods: dict[str, dict[str, dict[str, Any]]] = {"LTM": {}}
    samples: dict[str, dict[str, dict[str, np.ndarray]]] = {"LTM": {}}
    for width in config["simulation"]["ctm_cell_widths_m"]:
        method_id = f"CTM_{int(width)}m"
        methods[method_id] = {}
        samples[method_id] = {}

    for arm in config["arms"]:
        arm_id = arm["arm_id"]
        methods["LTM"][arm_id], samples["LTM"][arm_id] = _run_ltm_arm(config, arm)
        for width in config["simulation"]["ctm_cell_widths_m"]:
            method_id = f"CTM_{int(width)}m"
            methods[method_id][arm_id], samples[method_id][arm_id] = _run_ctm_arm(
                config, arm, float(width)
            )

    comparisons: dict[str, dict[str, Any]] = {}
    for method_id in ("CTM_50m", "CTM_25m"):
        comparisons[method_id] = {}
        for arm in config["arms"]:
            arm_id = arm["arm_id"]
            differences = _curve_differences(
                samples[method_id][arm_id], samples["LTM"][arm_id]
            )
            timing = {}
            for field in (
                "source_restriction_onset_seconds",
                "source_restriction_clearance_seconds",
            ):
                candidate = methods[method_id][arm_id][field]
                reference = methods["LTM"][arm_id][field]
                timing[field] = (
                    None
                    if candidate is None or reference is None
                    else abs(float(candidate) - float(reference))
                )
            comparisons[method_id][arm_id] = {
                "curve_max_absolute_differences_vehicles": differences,
                "maximum_curve_difference_vehicles": max(differences.values()),
                "timing_absolute_differences_seconds": timing,
                "maximum_defined_timing_difference_seconds": max(
                    (value for value in timing.values() if value is not None), default=0.0
                ),
            }

    criteria = config["criteria"]
    every_run = [run for method in methods.values() for run in method.values()]
    event_runs = [method["EVENT_RECOVERY"] for method in methods.values()]
    no_event_runs = [method["NO_EVENT"] for method in methods.values()]
    fine_comparisons = comparisons["CTM_25m"]
    coarse_comparisons = comparisons["CTM_50m"]
    fine_not_worse = _fine_not_worse_details(
        fine_comparisons,
        coarse_comparisons,
        tolerance=float(criteria["fine_not_worse_absolute_tolerance"]),
    )
    recovery_tail: dict[str, dict[str, float | int]] = {}
    for method_id, method_samples in samples.items():
        recovery_tail[method_id] = _tail_recovery_metrics(
            method_samples["NO_EVENT"],
            method_samples["EVENT_RECOVERY"],
            tail_start_seconds=float(criteria["tail_start_seconds"]),
            tail_end_seconds=float(criteria["tail_end_seconds"]),
        )
    planned_budget = {key: int(value) for key, value in config["execution_budget"].items()}
    realized_budget = _realized_budget(methods)
    expected_tail_output_count = int(
        (float(criteria["tail_end_seconds"]) - float(criteria["tail_start_seconds"]))
        / float(config["simulation"]["common_output_interval_seconds"])
    ) + 1
    checks = {
        "execution_budget_matches": realized_budget == planned_budget,
        "mass_ledgers": max(run["maximum_relative_ledger_error"] for run in every_run)
        <= float(criteria["open_boundary_relative_ledger_error_max"]),
        "hard_constraints": max(run["hard_violation_count"] for run in every_run)
        <= int(criteria["hard_violation_count_max"]),
        "no_event_has_no_source_restriction": all(
            run["source_restriction_onset_seconds"] is None for run in no_event_runs
        ),
        "event_restricts_source_and_clears_before_tail": all(
            run["source_restriction_onset_seconds"] is not None
            and run["source_restriction_clearance_seconds"] is not None
            and run["source_restriction_clearance_seconds"]
            <= float(criteria["tail_start_seconds"])
            for run in event_runs
        ),
        "entire_tail_storage_is_stable": max(
            run["tail_storage_range_vehicles"] for run in every_run
        )
        <= float(criteria["tail_storage_range_vehicles_max"]),
        "entire_tail_common_output_grid_is_present": all(
            row["common_output_count"] == expected_tail_output_count
            for row in recovery_tail.values()
        ),
        "event_excess_storage_is_absent_throughout_tail": max(
            row["event_minus_no_event_maximum_absolute_vehicles"]
            for row in recovery_tail.values()
        )
        <= float(criteria["tail_event_excess_storage_absolute_max_vehicles"]),
        "fine_ctm_curves_within_tolerance": max(
            arm["maximum_curve_difference_vehicles"] for arm in fine_comparisons.values()
        )
        <= float(criteria["common_curve_max_absolute_difference_vehicles"]),
        "fine_ctm_timing_within_tolerance": max(
            arm["maximum_defined_timing_difference_seconds"]
            for arm in fine_comparisons.values()
        )
        <= float(criteria["fine_ctm_timing_difference_seconds_max"]),
        "coarse_ctm_timing_within_tolerance": max(
            arm["maximum_defined_timing_difference_seconds"]
            for arm in coarse_comparisons.values()
        )
        <= float(criteria["coarse_ctm_timing_difference_seconds_max"]),
        "fine_ctm_not_worse_for_each_defined_metric": all(fine_not_worse.values()),
    }
    passed = all(checks.values())
    summary = {
        "design_id": config["design_id"],
        "status": "DEVELOPMENT_COMPLETED" if passed else "DEVELOPMENT_HOLD",
        "source_commit": source_commit,
        "environment": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "python": sys.version,
            "numpy": np.__version__,
        },
        "physical_capacity_vehicles_per_second": derived_capacity,
        "runs": methods,
        "comparisons_to_independent_ltm": comparisons,
        "fine_not_worse_by_arm_and_metric": fine_not_worse,
        "recovery_tail_event_minus_no_event": recovery_tail,
        "execution_budget": {
            "planned": planned_budget,
            "realized": realized_budget,
        },
        "server_execution_confirmed": True,
        "checks": checks,
        "elapsed_wall_seconds": time.time() - started,
        "claim_boundary": config["claim_boundary"],
    }
    _write_json(output_dir / "run-summary.json", summary)
    (output_dir / "run.log").write_text(
        f"status={summary['status']} checks={json.dumps(checks, sort_keys=True)}\n",
        encoding="utf-8",
    )
    return 0 if passed else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    arguments = parser.parse_args()
    return run(
        arguments.config.resolve(),
        arguments.output_dir.resolve(),
        arguments.source_commit,
        arguments.server_execution_ack,
    )


if __name__ == "__main__":
    raise SystemExit(main())
