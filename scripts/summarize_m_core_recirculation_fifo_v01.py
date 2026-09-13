"""Summarize the recirculation/partial-FIFO pilot from retained trajectories."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cascade_pinn.mechanisms import m_core_v02_partial_fifo_sensitivity as pf_contract  # noqa: E402
from cascade_pinn.physics.junctions import priority_merge  # noqa: E402
from cascade_pinn.physics.partial_fifo import (  # noqa: E402
    mutual_restriction_partial_fifo_junction,
)

LINK_ORDER = (
    "SOURCE",
    "UPSTREAM",
    "DOWNSTREAM",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
OUTPUT_ORDER = ("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT")
TOPOLOGY_TURNING = {
    "MATCHED_RETURN_OFF": np.asarray((0.0, 0.5, 0.5), dtype=np.float64),
    "MATCHED_RETURN_ON": np.asarray((0.5, 0.0, 0.5), dtype=np.float64),
}
RESTRICTION_IDS = pf_contract.RESTRICTION_STRUCTURE_IDS
EVENT_DOSES = (0.0, 0.8)
NOMINAL_LINK_CAPACITY = 0.5
NOMINAL_ORIENTED_CAPACITY = 0.25
ENDPOINT_INTERVAL = (2.0, 20.0)
ANALYSIS_INTERVAL = (2.0, 32.0)
MINIMUM_DURATION = 0.25
TOLERANCE = 256.0 * np.finfo(np.float64).eps
ARRAY_NAMES = (
    "analysis_times",
    "analysis_density",
    "analysis_queue",
    "analysis_network_mass",
    "analysis_admitted",
    "analysis_sink_discharge",
    "pre_augmented_step_residual",
    "pre_augmented_cumulative_residual",
    "pre_independent_mass_difference",
    "analysis_augmented_step_residual",
    "analysis_augmented_cumulative_residual",
    "analysis_independent_mass_difference",
    *(f"analysis_flux_{link}" for link in LINK_ORDER),
)
TRAJECTORY_ARRAY_NAMES = ARRAY_NAMES[:6] + tuple(
    name for name in ARRAY_NAMES if name.startswith("analysis_flux_")
)
GRID_CELL_COUNTS = {"G2": 16, "G3": 32}
GRID_TIME_STEPS = {"G2": 0.025, "G3": 0.0125}
GRID_PRE_EVENT_STEPS = {"G2": 80, "G3": 160}
GRID_ANALYSIS_STEPS = {"G2": 1200, "G3": 2400}
EXPECTED_BUDGET = {
    "case_count": 24,
    "network_steps": 46080,
    "cell_updates": 7372800,
}


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def activation_summary(
    times: np.ndarray, active: np.ndarray, *, minimum_duration: float = MINIMUM_DURATION
) -> dict[str, Any]:
    """Summarize interval activity and its first persistent episode."""
    if active.dtype != np.dtype(bool) or active.shape != (len(times) - 1,):
        raise ValueError("activation must have one boolean per time interval")
    dt = np.diff(times)
    runs: list[tuple[int, int, float]] = []
    start: int | None = None
    for index, value in enumerate(active):
        if value and start is None:
            start = index
        if start is not None and (not value or index == len(active) - 1):
            end = index if not value else index + 1
            runs.append((start, end, float(np.sum(dt[start:end]))))
            start = None
    qualifying = next((run for run in runs if run[2] + TOLERANCE >= minimum_duration), None)
    return {
        "first_time": None if not runs else float(times[runs[0][0]]),
        "total_duration": float(np.sum(dt[active])),
        "maximum_continuous_duration": max((run[2] for run in runs), default=0.0),
        "first_persistent_start_time": (
            None if qualifying is None else float(times[qualifying[0]])
        ),
        "first_persistent_time": (
            None if qualifying is None else float(times[qualifying[0]] + minimum_duration)
        ),
        "persistent": qualifying is not None,
    }


def _event_factor(epsilon: float, starts: np.ndarray) -> np.ndarray:
    factor = np.ones_like(starts)
    plateau = (starts >= 2.0) & (starts < 4.0)
    recovery = (starts >= 4.0) & (starts < 8.0)
    factor[plateau] = 1.0 - epsilon
    factor[recovery] = 1.0 - epsilon + epsilon * (starts[recovery] - 4.0) / 4.0
    return factor


@lru_cache(maxsize=None)
def _restriction_tensor(structure_id: str, topology_id: str) -> np.ndarray:
    restriction = pf_contract.get_m_core_v02_partial_fifo_endpoint_restriction(
        pf_contract.build_m_core_v02_partial_fifo_sensitivity_companion(),
        structure_id=structure_id,
        topology_id=topology_id,
    )
    return np.asarray(restriction.union_tensor, dtype=np.float64)


def _interval_slice(arrays: dict[str, np.ndarray], end: float) -> dict[str, np.ndarray]:
    times = arrays["analysis_times"]
    hits = np.flatnonzero(np.abs(times - end) <= TOLERANCE)
    if len(hits) != 1:
        raise ValueError(f"analysis time axis does not contain endpoint {end}")
    boundary_count = int(hits[0]) + 1
    result = {}
    for name, values in arrays.items():
        result[name] = (
            values[:boundary_count]
            if len(values) == len(times)
            else values[: boundary_count - 1]
        )
    return result


def _boundary_summaries(arrays: dict[str, np.ndarray]) -> dict[str, Any]:
    times = arrays["analysis_times"]
    density = arrays["analysis_density"][:-1]
    index = {name: LINK_ORDER.index(name) for name in LINK_ORDER}

    source_demand = np.minimum(density[:, index["SOURCE"], -1], NOMINAL_LINK_CAPACITY)
    return_demand = np.minimum(
        density[:, index["FEEDBACK_RETURN"], -1], NOMINAL_LINK_CAPACITY
    )
    upstream_supply = np.minimum(
        1.0 - density[:, index["UPSTREAM"], 0], NOMINAL_LINK_CAPACITY
    )
    actual_a = np.column_stack(
        (
            arrays["analysis_flux_SOURCE"][:, -1],
            arrays["analysis_flux_FEEDBACK_RETURN"][:, -1],
        )
    )
    expected_a = np.vstack(
        [
            priority_merge((s, r), (1.0, 1.0), supply).incoming_flows
            for s, r, supply in zip(source_demand, return_demand, upstream_supply, strict=True)
        ]
    )
    upstream_in = arrays["analysis_flux_UPSTREAM"][:, 0]
    if (
        np.max(np.abs(actual_a - expected_a)) > TOLERANCE
        or np.max(np.abs(np.sum(actual_a, axis=1) - upstream_in)) > TOLERANCE
    ):
        raise ValueError("retained node-A flows differ from the priority-merge rule")
    total_a_demand = source_demand + return_demand
    total_a_flow = np.sum(actual_a, axis=1)
    a_binding = (total_a_demand > upstream_supply + TOLERANCE) & (
        np.abs(total_a_flow - upstream_supply) <= TOLERANCE
    )

    upstream_demand = np.minimum(
        density[:, index["UPSTREAM"], -1], NOMINAL_LINK_CAPACITY
    )
    downstream_supply = np.minimum(
        1.0 - density[:, index["DOWNSTREAM"], 0], NOMINAL_LINK_CAPACITY
    )
    actual_b_left = arrays["analysis_flux_UPSTREAM"][:, -1]
    actual_b_right = arrays["analysis_flux_DOWNSTREAM"][:, 0]
    expected_b = np.minimum(upstream_demand, downstream_supply)
    if (
        np.max(np.abs(actual_b_left - actual_b_right)) > TOLERANCE
        or np.max(np.abs(actual_b_right - expected_b)) > TOLERANCE
    ):
        raise ValueError("retained node-B flows differ from the one-to-one rule")
    b_binding = (upstream_demand > downstream_supply + TOLERANCE) & (
        np.abs(actual_b_right - downstream_supply) <= TOLERANCE
    )

    def one(
        incoming: list[str], outgoing: str, demand: np.ndarray, supply: np.ndarray, mask: np.ndarray
    ) -> dict[str, Any]:
        reduced = supply < NOMINAL_LINK_CAPACITY - TOLERANCE
        return {
            "incoming_links": incoming,
            "outgoing_link": outgoing,
            "rate_ranges": {
                "unconstrained_incoming_demand": [float(demand.min()), float(demand.max())],
                "physical_receiving_supply": [float(supply.min()), float(supply.max())],
            },
            "receiving_reduction": activation_summary(times, reduced),
            "physical_receiving_constraint": activation_summary(times, reduced & mask),
        }

    return {
        "A": one(
            ["SOURCE", "FEEDBACK_RETURN"],
            "UPSTREAM",
            total_a_demand,
            upstream_supply,
            a_binding,
        ),
        "B": one(
            ["UPSTREAM"], "DOWNSTREAM", upstream_demand, downstream_supply, b_binding
        ),
    }


def _c_partial_fifo_summary(case: dict[str, Any], arrays: dict[str, np.ndarray]) -> dict[str, Any]:
    times = arrays["analysis_times"]
    starts = times[:-1]
    density = arrays["analysis_density"][:-1]
    index = {name: LINK_ORDER.index(name) for name in LINK_ORDER}
    turning = TOPOLOGY_TURNING[case["topology_id"]]
    demand = np.minimum(density[:, index["DOWNSTREAM"], -1], NOMINAL_LINK_CAPACITY)
    raw_supply = np.column_stack(
        [
            np.minimum(1.0 - density[:, index[name], 0], NOMINAL_LINK_CAPACITY)
            for name in OUTPUT_ORDER
        ]
    )
    capacities = np.broadcast_to(
        NOMINAL_LINK_CAPACITY * turning, raw_supply.shape
    ).copy()
    capacities[:, 2] *= _event_factor(float(case["epsilon"]), starts)
    effective_supply = np.minimum(raw_supply, capacities)
    tensor = _restriction_tensor(
        case["restriction_structure_id"], case["topology_id"]
    )
    actual_in = arrays["analysis_flux_DOWNSTREAM"][:, -1]
    actual_out = np.column_stack(
        [arrays[f"analysis_flux_{name}"][:, 0] for name in OUTPUT_ORDER]
    )
    blockers = np.zeros(actual_out.shape, dtype=bool)
    physical = np.zeros(actual_out.shape, dtype=bool)
    event = np.zeros(actual_out.shape, dtype=bool)
    joint = np.zeros(actual_out.shape, dtype=bool)
    for step in range(len(starts)):
        solved = mutual_restriction_partial_fifo_junction(
            (demand[step],), turning[None, :], (1.0,), effective_supply[step], tensor
        )
        if (
            abs(actual_in[step] - solved.incoming_flows[0]) > TOLERANCE
            or np.max(np.abs(actual_out[step] - solved.outgoing_flows)) > TOLERANCE
        ):
            raise ValueError("retained node-C flows differ from the partial-FIFO rule")
        labels = set(solved.active_constraints)
        oriented = demand[step] * turning
        for output_index in range(len(OUTPUT_ORDER)):
            active = (
                turning[output_index] > 0.0
                and f"outgoing_supply[{output_index}]" in labels
                and oriented[output_index] > solved.outgoing_flows[output_index] + TOLERANCE
            )
            blockers[step, output_index] = active
            if active:
                physical[step, output_index] = (
                    raw_supply[step, output_index]
                    <= capacities[step, output_index] + TOLERANCE
                )
                event[step, output_index] = (
                    output_index == 2
                    and capacities[step, output_index]
                    < NOMINAL_ORIENTED_CAPACITY - TOLERANCE
                    and capacities[step, output_index]
                    <= raw_supply[step, output_index] + TOLERANCE
                )
                joint[step, output_index] = (
                    physical[step, output_index]
                    and event[step, output_index]
                    and abs(raw_supply[step, output_index] - capacities[step, output_index])
                    <= TOLERANCE
                )

    count = np.sum(blockers, axis=1)
    multi = count >= 2
    outputs = {}
    for output_index, name in enumerate(OUTPUT_ORDER):
        outputs[name] = {
            "positive_turning_ratio": bool(turning[output_index] > 0.0),
            "turning_ratio": float(turning[output_index]),
            "raw_physical_supply_range": [
                float(raw_supply[:, output_index].min()),
                float(raw_supply[:, output_index].max()),
            ],
            "effective_supply_range": [
                float(effective_supply[:, output_index].min()),
                float(effective_supply[:, output_index].max()),
            ],
            "actual_flow_range": [
                float(actual_out[:, output_index].min()),
                float(actual_out[:, output_index].max()),
            ],
            "blocker": activation_summary(times, blockers[:, output_index]),
            "event_capacity_blocker": activation_summary(times, event[:, output_index]),
            "physical_receiving_blocker": activation_summary(
                times, physical[:, output_index]
            ),
            "joint_event_physical_blocker": activation_summary(times, joint[:, output_index]),
        }
    active_branch = "FEEDBACK_RETURN" if case["topology_id"].endswith("ON") else "MATCHED_BYPASS"
    expected_total = (
        0.25
        if case["restriction_structure_id"] == "PF0_CROSS_FIFO_NONE"
        else 0.10
    )
    expected_branch = 0.20 if expected_total == 0.25 else 0.05
    algebra_applicable = float(case["epsilon"]) == 0.8
    observed_branch = float(actual_out[0, OUTPUT_ORDER.index(active_branch)])
    algebra_passed = bool(
        not algebra_applicable
        or (
            abs(float(actual_out[0, 2]) - 0.05) <= TOLERANCE
            and abs(observed_branch - expected_branch) <= TOLERANCE
            and abs(float(actual_in[0]) - expected_total) <= TOLERANCE
        )
    )
    if algebra_applicable and not algebra_passed:
        raise ValueError(
            "initial event-platform partial-FIFO algebra differs from the fixed design"
        )
    multi_summary = activation_summary(times, multi)
    return {
        "output_order": list(OUTPUT_ORDER),
        "active_branch_output": active_branch,
        "maximum_simultaneous_blocker_count": int(count.max()),
        "first_multi_blocker_time": multi_summary["first_time"],
        "multi_blocker": multi_summary,
        "outputs": outputs,
        "initial_event_platform_algebra": {
            "applicable": algebra_applicable,
            "passed": algebra_passed,
            "expected_primary_flow": 0.05 if algebra_applicable else None,
            "expected_active_branch_flow": expected_branch if algebra_applicable else None,
            "expected_total_flow": expected_total if algebra_applicable else None,
            "observed_primary_flow": float(actual_out[0, 2]),
            "observed_active_branch_flow": observed_branch,
            "observed_total_flow": float(actual_in[0]),
        },
    }


def _traffic_metrics(arrays: dict[str, np.ndarray], end: float) -> dict[str, float]:
    selected = _interval_slice(arrays, end)
    times = selected["analysis_times"]
    dt = np.diff(times)

    def area(name: str) -> float:
        values = selected[name]
        return float(np.sum(0.5 * (values[:-1] + values[1:]) * dt))

    network_time = area("analysis_network_mass")
    queue_time = area("analysis_queue")
    return {
        "network_time_spent": network_time,
        "total_time_spent": network_time + queue_time,
        "maximum_density": float(selected["analysis_density"].max()),
        "cumulative_admitted": float(np.dot(selected["analysis_admitted"], dt)),
        "cumulative_discharged": float(
            np.sum(selected["analysis_sink_discharge"] * dt[:, None])
        ),
        "terminal_network_mass": float(selected["analysis_network_mass"][-1]),
        "terminal_queue": float(selected["analysis_queue"][-1]),
        "terminal_total_mass": float(
            selected["analysis_network_mass"][-1] + selected["analysis_queue"][-1]
        ),
    }


def _terminal_difference(
    arrays: dict[str, np.ndarray], reference: dict[str, np.ndarray]
) -> dict[str, float]:
    density_difference = arrays["analysis_density"][-1] - reference["analysis_density"][-1]
    queue_difference = float(arrays["analysis_queue"][-1] - reference["analysis_queue"][-1])
    network_difference = float(
        arrays["analysis_network_mass"][-1] - reference["analysis_network_mass"][-1]
    )
    return {
        "maximum_absolute_density_difference": float(np.max(np.abs(density_difference))),
        "queue_difference": queue_difference,
        "absolute_queue_difference": abs(queue_difference),
        "network_mass_difference": network_difference,
        "total_mass_difference": network_difference + queue_difference,
    }


def _numerical_checks(arrays: dict[str, np.ndarray]) -> dict[str, Any]:
    result: dict[str, Any] = {"by_segment": {}}
    maxima = {
        "augmented_step_residual_max_abs": 0.0,
        "augmented_cumulative_residual_max_abs": 0.0,
        "independent_mass_difference_max_abs": 0.0,
    }
    for segment in ("pre", "analysis"):
        values = {
            "augmented_step_residual_max_abs": float(
                np.max(np.abs(arrays[f"{segment}_augmented_step_residual"]))
            ),
            "augmented_cumulative_residual_max_abs": float(
                np.max(np.abs(arrays[f"{segment}_augmented_cumulative_residual"]))
            ),
            "independent_mass_difference_max_abs": float(
                np.max(np.abs(arrays[f"{segment}_independent_mass_difference"]))
            ),
        }
        result["by_segment"][segment] = values
        for name, value in values.items():
            maxima[name] = max(maxima[name], value)
    result["maximum_across_segments"] = maxima
    result["density_range"] = [
        float(arrays["analysis_density"].min()),
        float(arrays["analysis_density"].max()),
    ]
    return result


def _validate_arrays(arrays: dict[str, np.ndarray], case: dict[str, Any]) -> None:
    times, density = arrays["analysis_times"], arrays["analysis_density"]
    grid = case["solver_grid_id"]
    expected_dt = GRID_TIME_STEPS[grid]
    expected_analysis_steps = GRID_ANALYSIS_STEPS[grid]
    expected_times = ANALYSIS_INTERVAL[0] + expected_dt * np.arange(
        expected_analysis_steps + 1, dtype=np.float64
    )
    if (
        times.dtype != np.dtype("float64")
        or times.ndim != 1
        or times.shape != expected_times.shape
        or not np.array_equal(times, expected_times)
    ):
        raise ValueError(
            f"analysis_times must match the fixed {grid} [2, 32] time grid"
        )
    if density.ndim != 3 or density.shape[:2] != (len(times), len(LINK_ORDER)):
        raise ValueError("analysis_density axes differ from time x link x cell")
    steps, cells = len(times) - 1, density.shape[2]
    expected_cells = GRID_CELL_COUNTS[grid]
    if cells != expected_cells:
        raise ValueError(
            f"{case['solver_grid_id']} trajectories require {expected_cells} cells per link"
        )
    shapes = {
        "analysis_queue": (len(times),),
        "analysis_network_mass": (len(times),),
        "analysis_admitted": (steps,),
        "analysis_sink_discharge": (steps, 2),
        "pre_augmented_step_residual": (GRID_PRE_EVENT_STEPS[grid],),
        "pre_augmented_cumulative_residual": (GRID_PRE_EVENT_STEPS[grid],),
        "pre_independent_mass_difference": (GRID_PRE_EVENT_STEPS[grid] + 1,),
        "analysis_augmented_step_residual": (steps,),
        "analysis_augmented_cumulative_residual": (steps,),
        "analysis_independent_mass_difference": (steps + 1,),
        **{f"analysis_flux_{link}": (steps, cells + 1) for link in LINK_ORDER},
    }
    for name, values in arrays.items():
        if (
            values.dtype != np.dtype("float64")
            or values.size == 0
            or not np.all(np.isfinite(values))
        ):
            raise ValueError(f"{name} must contain finite float64 values")
    if np.any(density < 0.0) or np.any(density > 1.0):
        raise ValueError("analysis density must remain in [0, 1]")
    if any(arrays[name].shape != shape for name, shape in shapes.items()):
        raise ValueError("one or more retained arrays have unexpected axes")
    _interval_slice(arrays, ENDPOINT_INTERVAL[1])


def _load_case(
    run_directory: Path, item: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    directory = run_directory / item["case_id"]
    try:
        if _read_json(directory / "case.json") != item["case"]:
            raise ValueError("case.json differs from plan")
        if _read_json(directory / "summary.json")["status"] != "SUCCESS":
            raise ValueError("case did not complete successfully")
        with np.load(directory / "trajectories.npz", allow_pickle=False) as archive:
            arrays = {name: archive[name] for name in ARRAY_NAMES}
        _validate_arrays(arrays, item["case"])
        return {"status": "READABLE"}, arrays
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"status": "UNAVAILABLE", "error": f"{type(exc).__name__}: {exc}"}, {}


def _complete_case(
    case: dict[str, Any], arrays: dict[str, np.ndarray], reference: dict[str, np.ndarray]
) -> dict[str, Any]:
    endpoint_arrays = _interval_slice(arrays, ENDPOINT_INTERVAL[1])
    boundaries = _boundary_summaries(endpoint_arrays)
    c_summary = _c_partial_fifo_summary(case, arrays)
    prefix: list[str] = []
    previous = -np.inf
    for node in ("B", "A"):
        start = boundaries[node]["physical_receiving_constraint"][
            "first_persistent_start_time"
        ]
        if start is None or (prefix and start <= previous + TOLERANCE):
            break
        prefix.append(node)
        previous = float(start)
    depth = len(prefix)
    completion = {
        node: boundaries[node]["physical_receiving_constraint"]["first_persistent_time"]
        for node in ("B", "A")
    }
    first_multi = c_summary["first_multi_blocker_time"]
    single_interpretable = depth == 2 and all(value is not None for value in completion.values())
    if single_interpretable and first_multi is not None:
        single_interpretable = max(completion.values()) < first_multi - TOLERANCE

    traffic = {}
    for end in (ENDPOINT_INTERVAL[1], ANALYSIS_INTERVAL[1]):
        values = _traffic_metrics(arrays, end)
        baseline = _traffic_metrics(reference, end)
        traffic[f"2_to_{int(end)}"] = {
            "values": values,
            "reference_values": baseline,
            "case_minus_reference": {key: values[key] - baseline[key] for key in values},
        }
    return {
        "qualified_ordered_prefix": prefix,
        "development_cascade_depth": depth,
        "classification": f"K{depth}",
        "structural_maximum_cascade_depth": 2,
        "qualification_completion_time": completion,
        "single_blocker_interpretable": bool(single_interpretable),
        "boundaries": boundaries,
        "partial_fifo_node_C": c_summary,
        "numerical_checks": _numerical_checks(arrays),
        "traffic_metrics": traffic,
        "terminal_state_difference_at_32": _terminal_difference(arrays, reference),
    }


def _grid_comparisons(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, float], dict[str, dict[str, Any]]] = {}
    for row in rows:
        case = row["case"]
        key = (
            case["topology_id"],
            case["restriction_structure_id"],
            float(case["epsilon"]),
        )
        groups.setdefault(key, {})[case["solver_grid_id"]] = row
    result = []
    for (topology, structure, epsilon), members in groups.items():
        item: dict[str, Any] = {
            "topology_id": topology,
            "restriction_structure_id": structure,
            "epsilon": epsilon,
        }
        if any(
            grid not in members or members[grid]["status"] != "COMPLETE"
            for grid in ("G2", "G3")
        ):
            item["status"] = "UNAVAILABLE"
        else:
            classes = {grid: members[grid]["classification"] for grid in ("G2", "G3")}
            item.update(
                status="COMPLETE",
                classification_by_grid=classes,
                classification_agreement=len(set(classes.values())) == 1,
                single_blocker_interpretability_by_grid={
                    grid: members[grid]["single_blocker_interpretable"]
                    for grid in ("G2", "G3")
                },
                first_persistent_time_absolute_difference={
                    node: (
                        None
                        if any(
                            members[grid]["boundaries"][node]["physical_receiving_constraint"][
                                "first_persistent_start_time"
                            ]
                            is None
                            for grid in ("G2", "G3")
                        )
                        else abs(
                            members["G2"]["boundaries"][node]["physical_receiving_constraint"][
                                "first_persistent_start_time"
                            ]
                            - members["G3"]["boundaries"][node]["physical_receiving_constraint"][
                                "first_persistent_start_time"
                            ]
                        )
                    )
                    for node in ("B", "A")
                },
            )
        result.append(item)
    return result


def _zero_dose_consistency(
    rows: list[dict[str, Any]], loaded: dict[str, tuple[dict[str, Any], dict[str, np.ndarray]]]
) -> list[dict[str, Any]]:
    result = []
    for grid in ("G2", "G3"):
        for topology in TOPOLOGY_TURNING:
            members = [
                row
                for row in rows
                if row["case"]["solver_grid_id"] == grid
                and row["case"]["topology_id"] == topology
                and row["case"]["epsilon"] == 0.0
            ]
            item: dict[str, Any] = {"solver_grid_id": grid, "topology_id": topology}
            if len(members) != 3 or any(row["status"] != "COMPLETE" for row in members):
                item["status"] = "UNAVAILABLE"
            else:
                base = loaded[members[0]["case_id"]][1]
                maximum = 0.0
                for row in members[1:]:
                    arrays = loaded[row["case_id"]][1]
                    maximum = max(
                        maximum,
                        *(
                            float(np.max(np.abs(arrays[name] - base[name])))
                            for name in TRAJECTORY_ARRAY_NAMES
                        ),
                    )
                item.update(
                    status="COMPLETE",
                    maximum_absolute_trajectory_difference=maximum,
                    classifications={
                        row["case"]["restriction_structure_id"]: row["classification"]
                        for row in members
                    },
                    consistent=maximum <= TOLERANCE
                    and all(row["classification"] == "K0" for row in members),
                )
            result.append(item)
    return result


def _event_effect_contrasts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    complete = {
        (
            row["case"]["solver_grid_id"],
            row["case"]["topology_id"],
            row["case"]["restriction_structure_id"],
            float(row["case"]["epsilon"]),
        ): row
        for row in rows
        if row["status"] == "COMPLETE"
    }

    def effect(row: dict[str, Any], window: str) -> dict[str, float]:
        return row["traffic_metrics"][window]["case_minus_reference"]

    pf_rows = []
    for grid in ("G2", "G3"):
        for topology in TOPOLOGY_TURNING:
            keys = [(grid, topology, structure, 0.8) for structure in RESTRICTION_IDS]
            if any(key not in complete for key in keys):
                pf_rows.append(
                    {
                        "solver_grid_id": grid,
                        "topology_id": topology,
                        "status": "UNAVAILABLE",
                    }
                )
                continue
            item: dict[str, Any] = {
                "solver_grid_id": grid,
                "topology_id": topology,
                "status": "COMPLETE",
                "event_classification_by_structure": {
                    structure: complete[(grid, topology, structure, 0.8)][
                        "classification"
                    ]
                    for structure in RESTRICTION_IDS
                },
                "event_cascade_depth_by_structure": {
                    structure: complete[(grid, topology, structure, 0.8)][
                        "development_cascade_depth"
                    ]
                    for structure in RESTRICTION_IDS
                },
                "contrasts": {},
            }
            for left, right in (
                (RESTRICTION_IDS[1], RESTRICTION_IDS[0]),
                (RESTRICTION_IDS[2], RESTRICTION_IDS[0]),
                (RESTRICTION_IDS[2], RESTRICTION_IDS[1]),
            ):
                label = f"{left}_minus_{right}"
                item["contrasts"][label] = {}
                item["contrasts"][label]["cascade_depth_difference"] = (
                    complete[(grid, topology, left, 0.8)][
                        "development_cascade_depth"
                    ]
                    - complete[(grid, topology, right, 0.8)][
                        "development_cascade_depth"
                    ]
                )
                for window in ("2_to_20", "2_to_32"):
                    left_values = effect(complete[(grid, topology, left, 0.8)], window)
                    right_values = effect(complete[(grid, topology, right, 0.8)], window)
                    item["contrasts"][label][window] = {
                        key: left_values[key] - right_values[key]
                        for key in left_values
                    }
            pf_rows.append(item)

    topology_rows = []
    for grid in ("G2", "G3"):
        for structure in RESTRICTION_IDS:
            off_key = (grid, "MATCHED_RETURN_OFF", structure, 0.8)
            on_key = (grid, "MATCHED_RETURN_ON", structure, 0.8)
            item: dict[str, Any] = {"solver_grid_id": grid, "restriction_structure_id": structure}
            if off_key not in complete or on_key not in complete:
                item["status"] = "UNAVAILABLE"
            else:
                item.update(
                    status="COMPLETE",
                    event_classification_by_topology={
                        "MATCHED_RETURN_OFF": complete[off_key]["classification"],
                        "MATCHED_RETURN_ON": complete[on_key]["classification"],
                    },
                    event_cascade_depth_on_minus_off=(
                        complete[on_key]["development_cascade_depth"]
                        - complete[off_key]["development_cascade_depth"]
                    ),
                    on_minus_off={},
                )
                for window in ("2_to_20", "2_to_32"):
                    on_values = effect(complete[on_key], window)
                    off_values = effect(complete[off_key], window)
                    item["on_minus_off"][window] = {
                        key: on_values[key] - off_values[key] for key in on_values
                    }
            topology_rows.append(item)
    return {
        "partial_fifo_event_effect_contrasts": pf_rows,
        "return_on_minus_off_event_effect_contrasts": topology_rows,
    }


def _aggregate_numerical_checks(rows: list[dict[str, Any]]) -> dict[str, Any]:
    complete = [row for row in rows if row["status"] == "COMPLETE"]
    names = (
        "augmented_step_residual_max_abs",
        "augmented_cumulative_residual_max_abs",
        "independent_mass_difference_max_abs",
    )
    return {
        "status": "COMPLETE" if len(complete) == 24 else "INCOMPLETE",
        "complete_case_count": len(complete),
        "maximum_across_cases_and_segments": {
            name: max(
                (
                    row["numerical_checks"]["maximum_across_segments"][name]
                    for row in complete
                ),
                default=None,
            )
            for name in names
        },
        "density_range_across_cases": (
            None
            if not complete
            else [
                min(row["numerical_checks"]["density_range"][0] for row in complete),
                max(row["numerical_checks"]["density_range"][1] for row in complete),
            ]
        ),
    }


def summarize_run(run_directory: Path) -> dict[str, Any]:
    plan = _read_json(run_directory / "plan.json")
    expected_matrix = {
        (grid, topology, structure, epsilon)
        for grid in GRID_CELL_COUNTS
        for topology in TOPOLOGY_TURNING
        for structure in RESTRICTION_IDS
        for epsilon in EVENT_DOSES
    }
    observed_matrix = {
        (
            item["case"]["solver_grid_id"],
            item["case"]["topology_id"],
            item["case"]["restriction_structure_id"],
            item["case"]["epsilon"],
        )
        for item in plan["cases"]
    }
    if (
        plan["endpoint_interval"] != list(ENDPOINT_INTERVAL)
        or plan["analysis_interval"] != list(ANALYSIS_INTERVAL)
        or plan["minimum_persistent_receiving_duration"] != MINIMUM_DURATION
        or plan["topology_ids"] != list(TOPOLOGY_TURNING)
        or plan["restriction_structure_ids"] != list(RESTRICTION_IDS)
        or plan["event_doses"] != list(EVENT_DOSES)
        or len(plan["cases"]) != 24
        or len({item["case_id"] for item in plan["cases"]}) != 24
        or observed_matrix != expected_matrix
        or plan["budget"] != EXPECTED_BUDGET
    ):
        raise ValueError("plan differs from the fixed 24-case recirculation-FIFO design")
    loaded = {item["case_id"]: _load_case(run_directory, item) for item in plan["cases"]}
    references = {
        (
            item["case"]["solver_grid_id"],
            item["case"]["topology_id"],
            item["case"]["restriction_structure_id"],
        ): item["case_id"]
        for item in plan["cases"]
        if item["case"]["epsilon"] == 0.0
    }
    rows = []
    for item in plan["cases"]:
        status, arrays = loaded[item["case_id"]]
        row = {"case_id": item["case_id"], "case": item["case"]}
        try:
            if status["status"] != "READABLE":
                raise ValueError(status["error"])
            case = item["case"]
            reference_id = references[
                (
                    case["solver_grid_id"],
                    case["topology_id"],
                    case["restriction_structure_id"],
                )
            ]
            reference_status, reference = loaded[reference_id]
            if reference_status["status"] != "READABLE":
                raise ValueError("same-condition zero-dose reference is unavailable")
            row.update(
                status="COMPLETE",
                reference_case_id=reference_id,
                **_complete_case(case, arrays, reference),
            )
        except (ValueError, KeyError, TypeError) as exc:
            row.update(status="UNAVAILABLE", error=f"{type(exc).__name__}: {exc}")
        rows.append(row)
    complete_count = sum(row["status"] == "COMPLETE" for row in rows)
    counts = Counter(row["classification"] for row in rows if row["status"] == "COMPLETE")
    result = {
        "status": "COMPLETE" if complete_count == 24 else "INCOMPLETE",
        "purpose": "RECIRCULATING_ROAD_TRAFFIC_AND_PARTIAL_FIFO_CASCADE_DIAGNOSIS",
        "execution_scope": plan["execution_scope"],
        "source_commit": plan["source_commit"],
        "endpoint_interval": list(ENDPOINT_INTERVAL),
        "analysis_interval": list(ANALYSIS_INTERVAL),
        "minimum_persistent_receiving_duration": MINIMUM_DURATION,
        "complete_case_count": complete_count,
        "unavailable_case_count": 24 - complete_count,
        "classification_counts": dict(sorted(counts.items())),
        "numerical_checks": _aggregate_numerical_checks(rows),
        "cases": rows,
        "grid_comparisons": _grid_comparisons(rows),
        "zero_dose_cross_partial_fifo_consistency": _zero_dose_consistency(rows, loaded),
        **_event_effect_contrasts(rows),
        "limitations": [
            "The return loop is a road-traffic recirculation topology, not "
            "adaptive traffic-signal feedback control.",
            "After simultaneous output blockers first occur at node C, "
            "PF0/PF1/PF2 remain separate model-structure sensitivities and "
            "are not aggregated.",
            "The fixed zero/high event contrast is not a dose-response result "
            "and the experiment has no event-location control.",
        ],
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    summary = summarize_run(args.run_directory)
    text = json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output is None:
        print(text, end="")
    else:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    return 0 if summary["status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
