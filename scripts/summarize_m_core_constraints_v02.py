"""Diagnose receiving and event-capacity constraints from retained server trajectories."""

from __future__ import annotations

import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cascade_pinn.mechanisms import m_core_matched_union_network_v02 as matched  # noqa: E402
from cascade_pinn.mechanisms import m_core_v02_output_coordinates as coordinates  # noqa: E402
from cascade_pinn.mechanisms import m_core_v02_signal_execution as signal  # noqa: E402
from cascade_pinn.mechanisms.m_core_pilot_v02 import PilotCase  # noqa: E402
from cascade_pinn.mechanisms.m_core_v02_bound_execution import event_factors_at  # noqa: E402

LINK_ORDER = coordinates.LINK_ORDER
SINK_ORDER = ("MATCHED_BYPASS", "PRIMARY_EXIT")
DIAGNOSTIC_LINKS = ("PRIMARY_EXIT", "FEEDBACK_RETURN", "MATCHED_BYPASS", "TRUNK")


def activation_summary(times: np.ndarray, active: np.ndarray) -> dict:
    """Summarize N interval indicators on their N+1 boundary times."""
    if active.shape != (len(times) - 1,) or active.dtype != np.dtype(bool):
        raise ValueError("activation must have one boolean per evolution interval")
    return {
        "first_time": float(times[:-1][active][0]) if np.any(active) else None,
        "duration": float(np.sum(np.diff(times)[active])),
        "interval_count": int(np.count_nonzero(active)),
    }


def constraint_summary(
    times: np.ndarray,
    demand: np.ndarray,
    receiving: np.ndarray,
    event_capacity: np.ndarray | None,
    inflow: np.ndarray,
    *,
    nominal_receiving_capacity: float,
    tolerance: float,
) -> dict:
    """Separate strict flow-limiting constraints, including ties and congestion."""
    rates = (demand, receiving, inflow)
    if event_capacity is not None:
        rates = (*rates, event_capacity)
    if any(values.shape != (len(times) - 1,) for values in rates):
        raise ValueError("constraint rates must use interval-start states")
    if any(not np.all(np.isfinite(values)) for values in rates):
        raise ValueError("constraint rates must be finite")
    effective = receiving if event_capacity is None else np.minimum(receiving, event_capacity)
    predicted = np.minimum(demand, effective)
    if np.max(np.abs(inflow - predicted)) > tolerance:
        raise ValueError("retained inlet flow differs from the PF0 or aggregate-merge flow rule")
    active = (demand > effective + tolerance) & (np.abs(inflow - effective) <= tolerance)
    if event_capacity is None:
        physical, capacity, joint = active, np.zeros_like(active), np.zeros_like(active)
    else:
        physical = active & (receiving < event_capacity - tolerance)
        capacity = active & (event_capacity < receiving - tolerance)
        joint = active & (np.abs(receiving - event_capacity) <= tolerance)
    receiving_binding = physical | joint
    congested = receiving_binding & (receiving < nominal_receiving_capacity - tolerance)

    def span(values: np.ndarray) -> list[float]:
        return [float(np.min(values)), float(np.max(values))]

    return {
        "rate_ranges": {
            "demand": span(demand),
            "physical_receiving": span(receiving),
            "event_capacity": None if event_capacity is None else span(event_capacity),
            "inlet_flow": span(inflow),
        },
        "nominal_receiving_capacity": nominal_receiving_capacity,
        **{
            name: activation_summary(times, mask)
            for name, mask in (
                ("physical_receiving_only", physical),
                ("event_capacity_only", capacity),
                ("joint_receiving_and_capacity", joint),
                ("effective_supply", active),
                ("receiving_binding", receiving_binding),
                ("congested_receiving_reduction", congested),
            )
        },
    }


@lru_cache(maxsize=3)
def _pair(grid: str):
    return matched.build_m_core_matched_union_pair_v02(solver_grid_id=grid)


def summarize_pair(case: dict, arrays: dict, reference_arrays: dict) -> dict:
    """Reconstruct junction inputs and compare cumulative sink outflows with epsilon=0."""
    parameters = PilotCase(**case)
    if (
        parameters.comparison_id
        not in (
            "MATCHED_UTILIZATION_DOSE",
            "MATCHED_UTILIZATION_LONG_RECOVERY",
        )
        or parameters.epsilon <= 0.0
    ):
        raise ValueError("constraint diagnosis requires a positive matched-utilization dose")
    arm = _pair(parameters.solver_grid_id).arm_by_topology[parameters.topology_id]
    links = {link.link_id: link for link in arm.network.links}
    times = arrays["analysis_times"]
    if not np.array_equal(times, reference_arrays["analysis_times"]):
        raise ValueError("paired trajectories have different time grids")
    dt = np.diff(times)
    densities = {
        key: arrays["analysis_density"][:-1, index, :] for index, key in enumerate(LINK_ORDER)
    }
    tolerance = (
        256.0 * np.finfo(np.float64).eps * max(1.0, *(link.fd.capacity for link in links.values()))
    )
    grants = signal.construct_m_core_v02_signal_topology_projection(
        parameters.topology_id
    ).projected_union_grant
    factors = np.asarray(
        [
            event_factors_at(
                float(time),
                epsilon=parameters.epsilon,
                recovery_id=parameters.recovery_id,
                event_location_id=parameters.event_location_id,
            )
            for time in times[:-1]
        ],
        dtype=np.float64,
    )
    trunk_demand = links["TRUNK"].fd.demand(densities["TRUNK"][:, -1])
    results = {}
    b_outputs = arm.network.junctions[1].outgoing_links
    for key in DIAGNOSTIC_LINKS:
        receiving = links[key].fd.supply(densities[key][:, 0])
        if key == "TRUNK":
            # A has no external capacity intervention in this comparison.
            # At nominal R=C, merge competition is not congested supply loss.
            demand = sum(
                links[source].fd.demand(densities[source][:, -1])
                for source in arm.network.junctions[0].incoming_links
            )
            capacity = None
        else:
            index = b_outputs.index(key)
            ratio = arm.turning_ratios_in_b_order[index]
            if ratio == 0.0 or grants[index] == 0.0:
                continue
            demand = ratio * trunk_demand
            nominal = min(ratio * links["TRUNK"].fd.capacity, links[key].fd.capacity)
            capacity = nominal * grants[index] * factors[:, index + 2]
        results[key] = constraint_summary(
            times,
            demand,
            receiving,
            capacity,
            arrays[f"analysis_flux_{key}"][:, 0],
            nominal_receiving_capacity=float(links[key].fd.capacity),
            tolerance=tolerance,
        )
        inlet = arrays[f"analysis_flux_{key}"][:, 0]
        reference_inlet = reference_arrays[f"analysis_flux_{key}"][:, 0]
        inlet_difference = np.cumsum((inlet - reference_inlet) * dt)
        results[key].update(
            cumulative_inlet_flow=float(np.dot(inlet, dt)),
            reference_cumulative_inlet_flow=float(np.dot(reference_inlet, dt)),
            paired_cumulative_inlet_difference=float(inlet_difference[-1]),
            maximum_absolute_cumulative_inlet_difference=float(np.max(np.abs(inlet_difference))),
        )

    outflows = {}
    for index, key in enumerate(SINK_ORDER):
        perturbed = arrays["analysis_sink_discharge"][:, index]
        reference = reference_arrays["analysis_sink_discharge"][:, index]
        for data, discharge in ((arrays, perturbed), (reference_arrays, reference)):
            if np.max(np.abs(data[f"analysis_flux_{key}"][:, -1] - discharge)) > tolerance:
                raise ValueError("sink-discharge axis differs from the retained road-end flux")
        cumulative_difference = np.cumsum((perturbed - reference) * dt)
        outflows[key] = {
            "cumulative_outflow": float(np.dot(perturbed, dt)),
            "reference_cumulative_outflow": float(np.dot(reference, dt)),
            "paired_cumulative_difference": float(cumulative_difference[-1]),
            "maximum_absolute_cumulative_difference": float(np.max(np.abs(cumulative_difference))),
        }
    return {"flow_tolerance": tolerance, "constraints": results, "sink_outflows": outflows}


def _read_case(run_directory: Path, item: dict) -> dict:
    directory = run_directory / item["case_id"]
    if json.loads((directory / "case.json").read_text(encoding="utf-8")) != item["case"]:
        raise ValueError("stored case differs from plan")
    if json.loads((directory / "summary.json").read_text(encoding="utf-8"))["status"] != "SUCCESS":
        raise ValueError("case did not complete successfully")
    names = (
        "analysis_times",
        "analysis_density",
        "analysis_sink_discharge",
        *(f"analysis_flux_{key}" for key in DIAGNOSTIC_LINKS),
    )
    with np.load(directory / "trajectories.npz", allow_pickle=False) as archive:
        arrays = {name: archive[name] for name in names}
    grid = item["case"]["solver_grid_id"]
    times = coordinates.horizon_boundary_times(grid, "H8")
    if not np.array_equal(arrays["analysis_times"], times):
        raise ValueError("analysis time grid differs from its planned [2, 10] interval")
    cells = 4 * 2 ** int(grid[1:])
    shapes = (
        (len(times),),
        (len(times), len(LINK_ORDER), cells),
        (len(times) - 1, 2),
        *((len(times) - 1, cells + 1) for _ in DIAGNOSTIC_LINKS),
    )
    for name, shape in zip(names, shapes, strict=True):
        data = arrays[name]
        if (
            data.dtype != np.dtype("float64")
            or data.shape != shape
            or not np.all(np.isfinite(data))
        ):
            raise ValueError(f"invalid retained values or axes: {name}")
    return arrays


def summarize_run(run_directory: Path) -> dict:
    plan = json.loads((run_directory / "plan.json").read_text(encoding="utf-8"))
    if plan["comparison_id"] not in (
        "MATCHED_UTILIZATION_DOSE",
        "MATCHED_UTILIZATION_LONG_RECOVERY",
    ):
        raise ValueError(
            "this diagnosis requires a matched-utilization dose or recovery comparison"
        )

    def pair_key(case: dict) -> str:
        return json.dumps(
            {key: value for key, value in case.items() if key != "epsilon"}, sort_keys=True
        )

    references = {
        pair_key(item["case"]): item for item in plan["cases"] if item["case"]["epsilon"] == 0.0
    }
    cached_references = {}
    rows = []
    for item in plan["cases"]:
        if item["case"]["epsilon"] == 0.0:
            continue
        row = {"case_id": item["case_id"], "case": item["case"]}
        try:
            key = pair_key(item["case"])
            reference = references[key]
            if key not in cached_references:
                cached_references[key] = _read_case(run_directory, reference)
            row.update(
                status="SUCCESS",
                reference_case_id=reference["case_id"],
                **summarize_pair(
                    item["case"], _read_case(run_directory, item), cached_references[key]
                ),
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            row.update(status="UNAVAILABLE", error=f"{type(exc).__name__}: {exc}")
        rows.append(row)
    return {
        "comparison_id": plan["comparison_id"],
        "execution_scope": plan["execution_scope"],
        "source_commit": plan["source_commit"],
        "analysis_interval": [2.0, 10.0],
        "definitions": {
            "activation": (
                "strict demand excess above the limiting supply, with inlet flow at that supply"
            ),
            "duration": "sum of evolution-interval lengths; first_time uses left endpoints",
            "joint": "physical receiving and movement capacity agree within flow tolerance",
            "congested_receiving_reduction": (
                "receiving binds and falls strictly below the receiving road's nominal FD capacity"
            ),
            "TRUNK_event_capacity": "null: no external capacity intervention at merge A",
            "outflow_difference": (
                "perturbed minus epsilon=0 on the same topology and grid; "
                "interval-rate rectangular integration"
            ),
        },
        "successful_pairs": sum(row["status"] == "SUCCESS" for row in rows),
        "unavailable_pairs": sum(row["status"] != "SUCCESS" for row in rows),
        "pairs": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    summary = summarize_run(args.run_directory)
    if args.output is None:
        print(json.dumps(summary, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    else:
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(summary, handle, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            handle.write("\n")
    return 0 if summary["unavailable_pairs"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
