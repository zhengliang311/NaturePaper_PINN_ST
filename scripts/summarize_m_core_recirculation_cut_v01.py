"""Summarize the fixed independent-feed recirculation cut-loop pilot."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cascade_pinn.mechanisms import m_core_v02_partial_fifo_sensitivity as pf_contract  # noqa: E402
from cascade_pinn.physics.junctions import priority_merge  # noqa: E402
from cascade_pinn.physics.partial_fifo import (  # noqa: E402
    mutual_restriction_partial_fifo_junction,
)

TOPOLOGY_ID = "MATCHED_RETURN_CUT_INDEPENDENT"
LINK_ORDER = (
    "SOURCE",
    "INDEPENDENT_FEED",
    "UPSTREAM",
    "DOWNSTREAM",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
SOURCE_IDS = ("SOURCE", "INDEPENDENT_FEED")
SINK_IDS = ("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT")
OUTPUT_ORDER = SINK_IDS
TURNING = np.asarray((0.5, 0.0, 0.5), dtype=np.float64)
RESTRICTION_IDS = pf_contract.RESTRICTION_STRUCTURE_IDS
EVENT_DOSES = (0.0, 0.8)
NOMINAL_LINK_CAPACITY = 0.5
NOMINAL_ORIENTED_CAPACITY = 0.25
ENDPOINT_INTERVAL = (2.0, 20.0)
ANALYSIS_INTERVAL = (2.0, 32.0)
MINIMUM_DURATION = 0.25
TOLERANCE = 256.0 * np.finfo(np.float64).eps
GRID_TIME_STEPS = {"G2": 0.025, "G3": 0.0125}
GRID_PRE_EVENT_STEPS = {"G2": 80, "G3": 160}
GRID_ANALYSIS_STEPS = {"G2": 1200, "G3": 2400}
GRID_LINK_CELL_COUNTS = {
    "G2": {
        link: (8 if link in ("INDEPENDENT_FEED", "FEEDBACK_RETURN") else 16)
        for link in LINK_ORDER
    },
    "G3": {
        link: (16 if link in ("INDEPENDENT_FEED", "FEEDBACK_RETURN") else 32)
        for link in LINK_ORDER
    },
}
EXPECTED_BUDGET = {
    "case_count": 12,
    "network_steps": 23040,
    "cell_updates": 3686400,
}
EXPECTED_REGRESSION_BUDGET = {
    "case_count": 2,
    "network_steps": 3840,
    "cell_updates": 614400,
}
EXPECTED_TOTAL_BUDGET = {
    "case_count": 14,
    "network_steps": 26880,
    "cell_updates": 4300800,
}
BASE_ARRAY_NAMES = (
    "analysis_times",
    "analysis_queues",
    "analysis_network_mass",
    "analysis_admitted",
    "analysis_sink_discharge",
    "pre_augmented_step_residual",
    "pre_augmented_cumulative_residual",
    "pre_independent_mass_difference",
    "analysis_augmented_step_residual",
    "analysis_augmented_cumulative_residual",
    "analysis_independent_mass_difference",
)
ARRAY_NAMES = BASE_ARRAY_NAMES + tuple(
    name
    for link in LINK_ORDER
    for name in (f"analysis_density_{link}", f"analysis_flux_{link}")
)
TRAJECTORY_ARRAY_NAMES = (
    "analysis_times",
    "analysis_queues",
    "analysis_network_mass",
    "analysis_admitted",
    "analysis_sink_discharge",
    *(f"analysis_density_{link}" for link in LINK_ORDER),
    *(f"analysis_flux_{link}" for link in LINK_ORDER),
)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def activation_summary(
    times: np.ndarray, active: np.ndarray, *, minimum_duration: float = MINIMUM_DURATION
) -> dict[str, Any]:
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


@cache
def _restriction_tensor(structure_id: str) -> np.ndarray:
    restriction = pf_contract.get_m_core_v02_partial_fifo_endpoint_restriction(
        pf_contract.build_m_core_v02_partial_fifo_sensitivity_companion(),
        structure_id=structure_id,
        topology_id="MATCHED_RETURN_ON",
    )
    return np.asarray(restriction.union_tensor, dtype=np.float64)


def _interval_slice(arrays: dict[str, np.ndarray], end: float) -> dict[str, np.ndarray]:
    times = arrays["analysis_times"]
    hits = np.flatnonzero(np.abs(times - end) <= TOLERANCE)
    if len(hits) != 1:
        raise ValueError(f"analysis time axis does not contain endpoint {end}")
    boundaries = int(hits[0]) + 1
    return {
        name: (values[:boundaries] if len(values) == len(times) else values[: boundaries - 1])
        for name, values in arrays.items()
    }


def _boundary_summaries(arrays: dict[str, np.ndarray]) -> dict[str, Any]:
    times = arrays["analysis_times"]
    source_density = arrays["analysis_density_SOURCE"][:-1]
    feed_density = arrays["analysis_density_INDEPENDENT_FEED"][:-1]
    upstream_density = arrays["analysis_density_UPSTREAM"][:-1]
    downstream_density = arrays["analysis_density_DOWNSTREAM"][:-1]

    source_demand = np.minimum(source_density[:, -1], NOMINAL_LINK_CAPACITY)
    feed_demand = np.minimum(feed_density[:, -1], NOMINAL_LINK_CAPACITY)
    upstream_supply = np.minimum(1.0 - upstream_density[:, 0], NOMINAL_LINK_CAPACITY)
    actual_a = np.column_stack(
        (arrays["analysis_flux_SOURCE"][:, -1], arrays["analysis_flux_INDEPENDENT_FEED"][:, -1])
    )
    expected_a = np.vstack(
        [
            priority_merge((source, feed), (1.0, 1.0), supply).incoming_flows
            for source, feed, supply in zip(
                source_demand, feed_demand, upstream_supply, strict=True
            )
        ]
    )
    if (
        np.max(np.abs(actual_a - expected_a)) > TOLERANCE
        or np.max(np.abs(np.sum(actual_a, axis=1) - arrays["analysis_flux_UPSTREAM"][:, 0]))
        > TOLERANCE
    ):
        raise ValueError("retained node-A flows differ from the priority-merge rule")
    total_a_demand = source_demand + feed_demand
    total_a_flow = np.sum(actual_a, axis=1)
    a_binding = (total_a_demand > upstream_supply + TOLERANCE) & (
        np.abs(total_a_flow - upstream_supply) <= TOLERANCE
    )

    upstream_demand = np.minimum(upstream_density[:, -1], NOMINAL_LINK_CAPACITY)
    downstream_supply = np.minimum(
        1.0 - downstream_density[:, 0], NOMINAL_LINK_CAPACITY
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

    def one(incoming: list[str], demand: np.ndarray, supply: np.ndarray, mask: np.ndarray) -> dict:
        reduced = supply < NOMINAL_LINK_CAPACITY - TOLERANCE
        return {
            "incoming_links": incoming,
            "rate_ranges": {
                "unconstrained_incoming_demand": [float(demand.min()), float(demand.max())],
                "physical_receiving_supply": [float(supply.min()), float(supply.max())],
            },
            "receiving_reduction": activation_summary(times, reduced),
            "physical_receiving_constraint": activation_summary(times, reduced & mask),
        }

    return {
        "A": {
            **one(["SOURCE", "INDEPENDENT_FEED"], total_a_demand, upstream_supply, a_binding),
            "outgoing_link": "UPSTREAM",
        },
        "B": {
            **one(["UPSTREAM"], upstream_demand, downstream_supply, b_binding),
            "outgoing_link": "DOWNSTREAM",
        },
    }


def _c_partial_fifo_summary(case: dict[str, Any], arrays: dict[str, np.ndarray]) -> dict[str, Any]:
    times = arrays["analysis_times"]
    starts = times[:-1]
    demand = np.minimum(
        arrays["analysis_density_DOWNSTREAM"][:-1, -1], NOMINAL_LINK_CAPACITY
    )
    raw_supply = np.column_stack(
        [
            np.minimum(
                1.0 - arrays[f"analysis_density_{name}"][:-1, 0],
                NOMINAL_LINK_CAPACITY,
            )
            for name in OUTPUT_ORDER
        ]
    )
    capacities = np.broadcast_to(NOMINAL_LINK_CAPACITY * TURNING, raw_supply.shape).copy()
    capacities[:, 2] *= _event_factor(float(case["epsilon"]), starts)
    effective_supply = np.minimum(raw_supply, capacities)
    tensor = _restriction_tensor(case["restriction_structure_id"])
    actual_in = arrays["analysis_flux_DOWNSTREAM"][:, -1]
    actual_out = np.column_stack(
        [arrays[f"analysis_flux_{name}"][:, 0] for name in OUTPUT_ORDER]
    )
    blockers = np.zeros(actual_out.shape, dtype=bool)
    physical = np.zeros(actual_out.shape, dtype=bool)
    event = np.zeros(actual_out.shape, dtype=bool)
    for step in range(len(starts)):
        solved = mutual_restriction_partial_fifo_junction(
            (demand[step],), TURNING[None, :], (1.0,), effective_supply[step], tensor
        )
        if (
            abs(actual_in[step] - solved.incoming_flows[0]) > TOLERANCE
            or np.max(np.abs(actual_out[step] - solved.outgoing_flows)) > TOLERANCE
        ):
            raise ValueError("retained node-C flows differ from the partial-FIFO rule")
        labels = set(solved.active_constraints)
        oriented = demand[step] * TURNING
        for output_index in range(len(OUTPUT_ORDER)):
            active = (
                TURNING[output_index] > 0.0
                and f"outgoing_supply[{output_index}]" in labels
                and oriented[output_index] > solved.outgoing_flows[output_index] + TOLERANCE
            )
            blockers[step, output_index] = active
            if active:
                physical[step, output_index] = (
                    raw_supply[step, output_index] <= capacities[step, output_index] + TOLERANCE
                )
                event[step, output_index] = (
                    output_index == 2
                    and capacities[step, output_index]
                    < NOMINAL_ORIENTED_CAPACITY - TOLERANCE
                    and capacities[step, output_index]
                    <= raw_supply[step, output_index] + TOLERANCE
                )
    count = np.sum(blockers, axis=1)
    multi = count >= 2
    expected_total = (
        0.25 if case["restriction_structure_id"] == "PF0_CROSS_FIFO_NONE" else 0.10
    )
    expected_return = 0.20 if expected_total == 0.25 else 0.05
    applicable = float(case["epsilon"]) == 0.8
    algebra_passed = bool(
        not applicable
        or (
            abs(float(actual_out[0, 0]) - expected_return) <= TOLERANCE
            and abs(float(actual_out[0, 2]) - 0.05) <= TOLERANCE
            and abs(float(actual_in[0]) - expected_total) <= TOLERANCE
        )
    )
    if applicable and not algebra_passed:
        raise ValueError("initial event-platform partial-FIFO algebra differs from design")
    outputs = {
        name: {
            "positive_turning_ratio": bool(TURNING[i] > 0.0),
            "turning_ratio": float(TURNING[i]),
            "raw_physical_supply_range": [
                float(raw_supply[:, i].min()),
                float(raw_supply[:, i].max()),
            ],
            "effective_supply_range": [
                float(effective_supply[:, i].min()),
                float(effective_supply[:, i].max()),
            ],
            "actual_flow_range": [float(actual_out[:, i].min()), float(actual_out[:, i].max())],
            "blocker": activation_summary(times, blockers[:, i]),
            "event_capacity_blocker": activation_summary(times, event[:, i]),
            "physical_receiving_blocker": activation_summary(times, physical[:, i]),
        }
        for i, name in enumerate(OUTPUT_ORDER)
    }
    return {
        "output_order": list(OUTPUT_ORDER),
        "active_return_output": "FEEDBACK_RETURN",
        "maximum_simultaneous_blocker_count": int(count.max()),
        "first_multi_blocker_time": activation_summary(times, multi)["first_time"],
        "multi_blocker": activation_summary(times, multi),
        "outputs": outputs,
        "initial_event_platform_algebra": {
            "applicable": applicable,
            "passed": algebra_passed,
            "expected_primary_flow": 0.05 if applicable else None,
            "expected_return_flow": expected_return if applicable else None,
            "expected_total_flow": expected_total if applicable else None,
            "observed_primary_flow": float(actual_out[0, 2]),
            "observed_return_flow": float(actual_out[0, 0]),
            "observed_total_flow": float(actual_in[0]),
        },
    }


def _subtract(current: Any, reference: Any) -> Any:
    if isinstance(current, dict) and isinstance(reference, dict):
        if current.keys() != reference.keys():
            raise ValueError("traffic metric mappings differ")
        return {key: _subtract(current[key], reference[key]) for key in current}
    return float(current) - float(reference)


def _traffic_metrics(arrays: dict[str, np.ndarray], end: float) -> dict[str, Any]:
    selected = _interval_slice(arrays, end)
    times = selected["analysis_times"]
    dt = np.diff(times)

    def area(values: np.ndarray) -> float:
        return float(np.sum(0.5 * (values[:-1] + values[1:]) * dt))

    queue_areas = {
        source: area(selected["analysis_queues"][:, i])
        for i, source in enumerate(SOURCE_IDS)
    }
    network_time = area(selected["analysis_network_mass"])
    queue_time = float(sum(queue_areas.values()))
    admitted = {
        source: float(np.dot(selected["analysis_admitted"][:, i], dt))
        for i, source in enumerate(SOURCE_IDS)
    }
    discharged = {
        sink: float(np.dot(selected["analysis_sink_discharge"][:, i], dt))
        for i, sink in enumerate(SINK_IDS)
    }
    terminal_queues = {
        source: float(selected["analysis_queues"][-1, i])
        for i, source in enumerate(SOURCE_IDS)
    }
    queue_peaks = {
        source: float(np.max(selected["analysis_queues"][:, i]))
        for i, source in enumerate(SOURCE_IDS)
    }
    terminal_queue = float(sum(terminal_queues.values()))
    terminal_network = float(selected["analysis_network_mass"][-1])
    return {
        "network_time_spent": network_time,
        "queue_time_spent_total": queue_time,
        "queue_time_spent_by_source": queue_areas,
        "total_time_spent": network_time + queue_time,
        "maximum_density": float(
            max(np.max(selected[f"analysis_density_{link}"]) for link in LINK_ORDER)
        ),
        "maximum_queue_by_source": queue_peaks,
        "maximum_total_queue": float(np.max(np.sum(selected["analysis_queues"], axis=1))),
        "cumulative_admitted": float(sum(admitted.values())),
        "cumulative_admitted_by_source": admitted,
        "cumulative_discharged": float(sum(discharged.values())),
        "cumulative_discharged_by_sink": discharged,
        "terminal_network_mass": terminal_network,
        "terminal_queue": terminal_queue,
        "terminal_queue_by_source": terminal_queues,
        "terminal_total_mass": terminal_network + terminal_queue,
    }


def _terminal_difference(
    arrays: dict[str, np.ndarray], reference: dict[str, np.ndarray]
) -> dict[str, Any]:
    by_link = {
        link: float(
            np.max(
                np.abs(
                    arrays[f"analysis_density_{link}"][-1]
                    - reference[f"analysis_density_{link}"][-1]
                )
            )
        )
        for link in LINK_ORDER
    }
    by_source = {
        source: float(
            arrays["analysis_queues"][-1, i] - reference["analysis_queues"][-1, i]
        )
        for i, source in enumerate(SOURCE_IDS)
    }
    queue_difference = float(sum(by_source.values()))
    network_difference = float(
        arrays["analysis_network_mass"][-1] - reference["analysis_network_mass"][-1]
    )
    maximum_density = max(by_link.values())
    clearance = bool(
        maximum_density <= TOLERANCE
        and abs(queue_difference) <= TOLERANCE
        and abs(network_difference + queue_difference) <= TOLERANCE
    )
    return {
        "maximum_absolute_density_difference": maximum_density,
        "maximum_absolute_density_difference_by_link": by_link,
        "queue_difference_by_source": by_source,
        "queue_difference": queue_difference,
        "absolute_queue_difference": abs(queue_difference),
        "network_mass_difference": network_difference,
        "total_mass_difference": network_difference + queue_difference,
        "returned_to_zero_event_reference": clearance,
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
        float(min(np.min(arrays[f"analysis_density_{link}"]) for link in LINK_ORDER)),
        float(max(np.max(arrays[f"analysis_density_{link}"]) for link in LINK_ORDER)),
    ]
    return result


def _validate_arrays(arrays: dict[str, np.ndarray], case: dict[str, Any]) -> None:
    grid = case["solver_grid_id"]
    times = arrays["analysis_times"]
    expected_steps = GRID_ANALYSIS_STEPS[grid]
    expected_times = ANALYSIS_INTERVAL[0] + GRID_TIME_STEPS[grid] * np.arange(
        expected_steps + 1, dtype=np.float64
    )
    if (
        times.dtype != np.dtype("float64")
        or times.shape != expected_times.shape
        or not np.array_equal(times, expected_times)
    ):
        raise ValueError(f"analysis_times must match the fixed {grid} [2, 32] time grid")
    pre_steps = GRID_PRE_EVENT_STEPS[grid]
    shapes = {
        "analysis_queues": (expected_steps + 1, len(SOURCE_IDS)),
        "analysis_network_mass": (expected_steps + 1,),
        "analysis_admitted": (expected_steps, len(SOURCE_IDS)),
        "analysis_sink_discharge": (expected_steps, len(SINK_IDS)),
        "pre_augmented_step_residual": (pre_steps,),
        "pre_augmented_cumulative_residual": (pre_steps,),
        "pre_independent_mass_difference": (pre_steps + 1,),
        "analysis_augmented_step_residual": (expected_steps,),
        "analysis_augmented_cumulative_residual": (expected_steps,),
        "analysis_independent_mass_difference": (expected_steps + 1,),
    }
    for link, cells in GRID_LINK_CELL_COUNTS[grid].items():
        shapes[f"analysis_density_{link}"] = (expected_steps + 1, cells)
        shapes[f"analysis_flux_{link}"] = (expected_steps, cells + 1)
    for name, values in arrays.items():
        if (
            values.dtype != np.dtype("float64")
            or values.size == 0
            or not np.all(np.isfinite(values))
        ):
            raise ValueError(f"{name} must contain finite float64 values")
    if any(arrays[name].shape != shape for name, shape in shapes.items()):
        raise ValueError("one or more retained arrays have unexpected axes")
    if any(
        np.any(arrays[f"analysis_density_{link}"] < 0.0)
        or np.any(arrays[f"analysis_density_{link}"] > 1.0)
        for link in LINK_ORDER
    ):
        raise ValueError("analysis density must remain in [0, 1]")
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
    boundaries = _boundary_summaries(_interval_slice(arrays, ENDPOINT_INTERVAL[1]))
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
    single = depth == 2 and all(value is not None for value in completion.values())
    first_multi = c_summary["first_multi_blocker_time"]
    if single and first_multi is not None:
        single = max(completion.values()) < first_multi - TOLERANCE
    traffic = {}
    for end in (ENDPOINT_INTERVAL[1], ANALYSIS_INTERVAL[1]):
        values = _traffic_metrics(arrays, end)
        baseline = _traffic_metrics(reference, end)
        traffic[f"2_to_{int(end)}"] = {
            "values": values,
            "reference_values": baseline,
            "case_minus_reference": _subtract(values, baseline),
        }
    return {
        "qualified_ordered_prefix": prefix,
        "development_cascade_depth": depth,
        "classification": f"K{depth}",
        "structural_maximum_cascade_depth": 2,
        "qualification_completion_time": completion,
        "single_blocker_interpretable": bool(single),
        "boundaries": boundaries,
        "partial_fifo_node_C": c_summary,
        "numerical_checks": _numerical_checks(arrays),
        "traffic_metrics": traffic,
        "terminal_state_difference_at_32": _terminal_difference(arrays, reference),
    }


def _grid_comparisons(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, float], dict[str, dict[str, Any]]] = {}
    for row in rows:
        case = row["case"]
        key = (case["restriction_structure_id"], float(case["epsilon"]))
        groups.setdefault(key, {})[case["solver_grid_id"]] = row
    result = []
    for (structure, epsilon), members in groups.items():
        item: dict[str, Any] = {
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
                qualified_ordered_prefix_by_grid={
                    grid: members[grid]["qualified_ordered_prefix"]
                    for grid in ("G2", "G3")
                },
                qualified_ordered_prefix_agreement=(
                    members["G2"]["qualified_ordered_prefix"]
                    == members["G3"]["qualified_ordered_prefix"]
                ),
                single_blocker_interpretability_by_grid={
                    grid: members[grid]["single_blocker_interpretable"]
                    for grid in ("G2", "G3")
                },
                first_persistent_time_absolute_difference={
                    node: (
                        None
                        if any(
                            members[grid]["boundaries"][node][
                                "physical_receiving_constraint"
                            ]["first_persistent_start_time"]
                            is None
                            for grid in ("G2", "G3")
                        )
                        else abs(
                            members["G2"]["boundaries"][node][
                                "physical_receiving_constraint"
                            ]["first_persistent_start_time"]
                            - members["G3"]["boundaries"][node][
                                "physical_receiving_constraint"
                            ]["first_persistent_start_time"]
                        )
                    )
                    for node in ("B", "A")
                },
                full_clearance_by_grid={
                    grid: members[grid]["terminal_state_difference_at_32"][
                        "returned_to_zero_event_reference"
                    ]
                    for grid in ("G2", "G3")
                },
            )
        result.append(item)
    return result


def _zero_dose_consistency(
    rows: list[dict[str, Any]],
    loaded: dict[str, tuple[dict[str, Any], dict[str, np.ndarray]]],
) -> list[dict[str, Any]]:
    result = []
    analytic_density = {
        "SOURCE": 0.2,
        "INDEPENDENT_FEED": 0.2,
        "UPSTREAM": 0.4,
        "DOWNSTREAM": 0.4,
        "FEEDBACK_RETURN": 0.2,
        "MATCHED_BYPASS": 0.0,
        "PRIMARY_EXIT": 0.2,
    }
    for grid in ("G2", "G3"):
        members = [
            row
            for row in rows
            if row["case"]["solver_grid_id"] == grid and row["case"]["epsilon"] == 0.0
        ]
        item: dict[str, Any] = {"solver_grid_id": grid}
        if len(members) != 3 or any(row["status"] != "COMPLETE" for row in members):
            item["status"] = "UNAVAILABLE"
        else:
            baseline = loaded[members[0]["case_id"]][1]
            maximum = 0.0
            for row in members[1:]:
                arrays = loaded[row["case_id"]][1]
                maximum = max(
                    maximum,
                    *(
                        float(np.max(np.abs(arrays[name] - baseline[name])))
                        for name in TRAJECTORY_ARRAY_NAMES
                    ),
                )
            analytic_checks = {}
            analytic_passed = True
            for row in members:
                arrays = loaded[row["case_id"]][1]
                density_difference = max(
                    float(
                        np.max(
                            np.abs(
                                arrays[f"analysis_density_{link}"]
                                - analytic_density[link]
                            )
                        )
                    )
                    for link in LINK_ORDER
                )
                queue_max = float(np.max(np.abs(arrays["analysis_queues"])))
                network_mass_difference = float(
                    np.max(np.abs(arrays["analysis_network_mass"] - 1.4))
                )
                passed = bool(
                    density_difference <= TOLERANCE
                    and queue_max <= TOLERANCE
                    and network_mass_difference <= TOLERANCE
                    and row["classification"] == "K0"
                    and row["partial_fifo_node_C"][
                        "maximum_simultaneous_blocker_count"
                    ]
                    == 0
                )
                analytic_checks[row["case"]["restriction_structure_id"]] = {
                    "maximum_absolute_density_difference": density_difference,
                    "maximum_absolute_queue": queue_max,
                    "maximum_absolute_network_mass_difference": network_mass_difference,
                    "passed": passed,
                }
                analytic_passed = analytic_passed and passed
            item.update(
                status="COMPLETE",
                maximum_absolute_trajectory_difference=maximum,
                classifications={
                    row["case"]["restriction_structure_id"]: row["classification"]
                    for row in members
                },
                analytic_steady_state_checks=analytic_checks,
                analytic_steady_state_passed=analytic_passed,
                consistent=bool(maximum <= TOLERANCE and analytic_passed),
            )
        result.append(item)
    return result


def _partial_fifo_checks(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    complete = {
        (row["case"]["solver_grid_id"], row["case"]["restriction_structure_id"]): row
        for row in rows
        if row["status"] == "COMPLETE" and row["case"]["epsilon"] == 0.8
    }
    result = []
    for grid in ("G2", "G3"):
        item: dict[str, Any] = {"solver_grid_id": grid}
        keys = [(grid, structure) for structure in RESTRICTION_IDS]
        if any(key not in complete for key in keys):
            item["status"] = "UNAVAILABLE"
        else:
            item.update(
                status="COMPLETE",
                event_classification_by_structure={
                    structure: complete[(grid, structure)]["classification"]
                    for structure in RESTRICTION_IDS
                },
                event_effect_contrasts={},
            )
            for left, right in (
                (RESTRICTION_IDS[1], RESTRICTION_IDS[0]),
                (RESTRICTION_IDS[2], RESTRICTION_IDS[0]),
                (RESTRICTION_IDS[2], RESTRICTION_IDS[1]),
            ):
                contrasts = {}
                for window in ("2_to_20", "2_to_32"):
                    contrasts[window] = _subtract(
                        complete[(grid, left)]["traffic_metrics"][window][
                            "case_minus_reference"
                        ],
                        complete[(grid, right)]["traffic_metrics"][window][
                            "case_minus_reference"
                        ],
                    )
                item["event_effect_contrasts"][f"{left}_minus_{right}"] = contrasts
        result.append(item)
    return result


def _aggregate_numerical_checks(rows: list[dict[str, Any]]) -> dict[str, Any]:
    complete = [row for row in rows if row["status"] == "COMPLETE"]
    names = (
        "augmented_step_residual_max_abs",
        "augmented_cumulative_residual_max_abs",
        "independent_mass_difference_max_abs",
    )
    maxima = {
        name: max(
            (
                row["numerical_checks"]["maximum_across_segments"][name]
                for row in complete
            ),
            default=None,
        )
        for name in names
    }
    return {
        "status": "COMPLETE" if len(complete) == 12 else "INCOMPLETE",
        "complete_case_count": len(complete),
        "maximum_across_cases_and_segments": maxima,
        "all_residuals_at_or_below_1e_minus_12": bool(
            len(complete) == 12
            and all(value is not None and value <= 1e-12 for value in maxima.values())
        ),
        "density_range_across_cases": (
            None
            if not complete
            else [
                min(row["numerical_checks"]["density_range"][0] for row in complete),
                max(row["numerical_checks"]["density_range"][1] for row in complete),
            ]
        ),
    }


def _g4_trigger_assessment(rows: list[dict[str, Any]]) -> dict[str, Any]:
    strong = [
        row
        for row in rows
        if row["status"] == "COMPLETE" and row["case"]["epsilon"] == 0.8
    ]
    gap_rows = []
    small_positive_gap = False
    for row in strong:
        starts = {
            node: row["boundaries"][node]["physical_receiving_constraint"][
                "first_persistent_start_time"
            ]
            for node in ("B", "A")
        }
        gap = (
            None
            if starts["B"] is None or starts["A"] is None
            else float(starts["A"] - starts["B"])
        )
        triggers = bool(
            gap is not None and 0.0 < gap <= MINIMUM_DURATION + TOLERANCE
        )
        small_positive_gap = small_positive_gap or triggers
        gap_rows.append(
            {
                "solver_grid_id": row["case"]["solver_grid_id"],
                "restriction_structure_id": row["case"]["restriction_structure_id"],
                "B_first_persistent_start_time": starts["B"],
                "A_first_persistent_start_time": starts["A"],
                "B_to_A_start_gap": gap,
                "small_positive_gap_trigger": triggers,
            }
        )
    comparisons = _grid_comparisons(rows)
    inconsistent = any(
        item["epsilon"] == 0.8
        and (
            item["status"] != "COMPLETE"
            or not item["classification_agreement"]
            or not item["qualified_ordered_prefix_agreement"]
        )
        for item in comparisons
    )
    complete_matrix = len(strong) == 6
    return {
        "strong_dose_case_count": len(strong),
        "strong_dose_boundary_start_gaps": gap_rows,
        "small_positive_gap_at_or_below_0_25": small_positive_gap,
        "g2_g3_classification_or_order_inconsistency": inconsistent,
        "triggered": bool(not complete_matrix or small_positive_gap or inconsistent),
    }


def summarize_run(run_directory: Path) -> dict[str, Any]:
    plan = _read_json(run_directory / "plan.json")
    expected_matrix = {
        (grid, structure, epsilon)
        for grid in GRID_TIME_STEPS
        for structure in RESTRICTION_IDS
        for epsilon in EVENT_DOSES
    }
    observed_matrix = {
        (
            item["case"]["solver_grid_id"],
            item["case"]["restriction_structure_id"],
            item["case"]["epsilon"],
        )
        for item in plan["cases"]
        if item["case"].get("topology_id") == TOPOLOGY_ID
    }
    if (
        plan["endpoint_interval"] != list(ENDPOINT_INTERVAL)
        or plan["analysis_interval"] != list(ANALYSIS_INTERVAL)
        or plan["minimum_persistent_receiving_duration"] != MINIMUM_DURATION
        or plan["topology_id"] != TOPOLOGY_ID
        or plan["restriction_structure_ids"] != list(RESTRICTION_IDS)
        or plan["event_doses"] != list(EVENT_DOSES)
        or len(plan["cases"]) != 12
        or len({item["case_id"] for item in plan["cases"]}) != 12
        or observed_matrix != expected_matrix
        or plan["budget"] != EXPECTED_BUDGET
        or plan["regression_sentinel_budget"] != EXPECTED_REGRESSION_BUDGET
        or plan["total_execution_budget"] != EXPECTED_TOTAL_BUDGET
    ):
        raise ValueError("plan differs from the fixed 12-case cut-loop design")
    regression = _read_json(run_directory / "regression_sentinels" / "regression_summary.json")
    if regression.get("status") != "MATCH":
        raise ValueError("single-source regression sentinels did not match")
    loaded = {item["case_id"]: _load_case(run_directory, item) for item in plan["cases"]}
    references = {
        (item["case"]["solver_grid_id"], item["case"]["restriction_structure_id"]): item[
            "case_id"
        ]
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
                (case["solver_grid_id"], case["restriction_structure_id"])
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
    numerical_checks = _aggregate_numerical_checks(rows)
    grid_comparisons = _grid_comparisons(rows)
    zero_checks = _zero_dose_consistency(rows, loaded)
    execution_complete = complete_count == 12
    zero_checks_passed = bool(
        len(zero_checks) == 2
        and all(
            item.get("status") == "COMPLETE"
            and item.get("consistent") is True
            and item.get("analytic_steady_state_passed") is True
            for item in zero_checks
        )
    )
    residual_checks_passed = numerical_checks[
        "all_residuals_at_or_below_1e_minus_12"
    ]
    scientific_checks_passed = bool(
        execution_complete and residual_checks_passed and zero_checks_passed
    )
    failures = []
    if not execution_complete:
        failures.append("TWELVE_CASE_EXECUTION_INCOMPLETE")
    if not residual_checks_passed:
        failures.append("NUMERICAL_RESIDUAL_LIMIT_EXCEEDED_OR_UNAVAILABLE")
    if not zero_checks_passed:
        failures.append("ZERO_DOSE_OR_ANALYTIC_STEADY_STATE_CHECK_FAILED")
    status = (
        "COMPLETE"
        if scientific_checks_passed
        else ("SCIENTIFIC_CHECKS_FAILED" if execution_complete else "INCOMPLETE")
    )
    return {
        "status": status,
        "execution_complete": execution_complete,
        "scientific_checks_passed": scientific_checks_passed,
        "scientific_check_failures": failures,
        "purpose": "INDEPENDENT_FEED_CUT_LOOP_ROAD_TRAFFIC_CASCADE_DIAGNOSIS",
        "execution_scope": plan["execution_scope"],
        "source_commit": plan["source_commit"],
        "topology_id": TOPOLOGY_ID,
        "endpoint_interval": list(ENDPOINT_INTERVAL),
        "analysis_interval": list(ANALYSIS_INTERVAL),
        "minimum_persistent_receiving_duration": MINIMUM_DURATION,
        "single_source_regression_status": regression["status"],
        "complete_case_count": complete_count,
        "unavailable_case_count": 12 - complete_count,
        "classification_counts": dict(sorted(counts.items())),
        "numerical_checks": numerical_checks,
        "cases": rows,
        "grid_comparisons": grid_comparisons,
        "zero_dose_cross_partial_fifo_consistency": zero_checks,
        "partial_fifo_event_effect_checks": _partial_fifo_checks(rows),
        "g4_trigger_assessment": _g4_trigger_assessment(rows),
        "limitations": [
            "The independent-feed cut-loop topology is a normalized road-traffic "
            "mechanism control, not an empirical urban-network result.",
            "The comparison with the recirculating topology is restricted to "
            "event-minus-zero effects; raw totals are not cross-topology estimands.",
            "This pilot does not evaluate adaptive traffic-signal feedback control "
            "or PINN prediction performance.",
        ],
    }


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
