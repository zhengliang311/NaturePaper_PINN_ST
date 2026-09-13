"""Summarize receiving constraints in the serial road-traffic pilot."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

LINK_ORDER = ("SOURCE", "UPSTREAM", "DOWNSTREAM", "EXIT")
BOUNDARY_LINKS = {
    "A": ("SOURCE", "UPSTREAM"),
    "B": ("UPSTREAM", "DOWNSTREAM"),
    "C": ("DOWNSTREAM", "EXIT"),
}
EVENT_BOUNDARY = {
    "UPSTREAM_ENTRY": "A",
    "MIDDLE_TRANSFER": "B",
    "DOWNSTREAM_EXIT": "C",
}
UPSTREAM_CANDIDATES = {
    "DOWNSTREAM_EXIT": ("B", "A"),
    "MIDDLE_TRANSFER": ("A",),
    "UPSTREAM_ENTRY": (),
}
STRUCTURAL_MAXIMUM_DEPTH = {key: len(value) for key, value in UPSTREAM_CANDIDATES.items()}
NOMINAL_CAPACITY = 0.5
TOLERANCE = 256.0 * np.finfo(np.float64).eps
ARRAY_NAMES = (
    "analysis_times",
    "analysis_density",
    "analysis_queue",
    "analysis_network_mass",
    "analysis_admitted",
    "analysis_sink_discharge",
    *(f"analysis_flux_{link}" for link in LINK_ORDER),
)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def activation_summary(
    times: np.ndarray, active: np.ndarray, *, minimum_duration: float
) -> dict[str, Any]:
    """Return interval duration and the first continuous qualifying episode."""
    if active.dtype != np.dtype(bool) or active.shape != (len(times) - 1,):
        raise ValueError("activation must have one boolean per time interval")
    dt = np.diff(times)
    runs: list[tuple[int, float]] = []
    start: int | None = None
    for index, value in enumerate(active):
        if value and start is None:
            start = index
        if start is not None and (not value or index == len(active) - 1):
            end = index if not value else index + 1
            runs.append((start, float(np.sum(dt[start:end]))))
            start = None
    qualifying = next((run for run in runs if run[1] + TOLERANCE >= minimum_duration), None)
    return {
        "first_time": None if not runs else float(times[runs[0][0]]),
        "total_duration": float(np.sum(dt[active])),
        "maximum_continuous_duration": max((run[1] for run in runs), default=0.0),
        "first_persistent_start_time": (
            None if qualifying is None else float(times[qualifying[0]])
        ),
        "first_persistent_time": (
            None if qualifying is None else float(times[qualifying[0]] + minimum_duration)
        ),
        "persistent": qualifying is not None,
    }


def _event_capacity(case: dict[str, Any], boundary: str, starts: np.ndarray) -> np.ndarray:
    factor = np.ones_like(starts)
    if EVENT_BOUNDARY[case["event_site_id"]] == boundary:
        epsilon = float(case["epsilon"])
        plateau = (starts >= 2.0) & (starts < 4.0)
        recovery = (starts >= 4.0) & (starts < 8.0)
        factor[plateau] = 1.0 - epsilon
        factor[recovery] = 1.0 - epsilon + epsilon * (starts[recovery] - 4.0) / 4.0
    return NOMINAL_CAPACITY * factor


def _boundary_summary(
    case: dict[str, Any],
    arrays: dict[str, np.ndarray],
    boundary: str,
    minimum_duration: float,
) -> dict[str, Any]:
    incoming, outgoing = BOUNDARY_LINKS[boundary]
    times = arrays["analysis_times"]
    density = arrays["analysis_density"][:-1]
    demand = np.minimum(density[:, LINK_ORDER.index(incoming), -1], NOMINAL_CAPACITY)
    supply = np.minimum(1.0 - density[:, LINK_ORDER.index(outgoing), 0], NOMINAL_CAPACITY)
    capacity = _event_capacity(case, boundary, times[:-1])
    incoming_flux = arrays[f"analysis_flux_{incoming}"][:, -1]
    actual = arrays[f"analysis_flux_{outgoing}"][:, 0]
    if np.max(np.abs(incoming_flux - actual)) > TOLERANCE:
        raise ValueError(f"interface flux disagrees across boundary {boundary}")
    if np.max(np.abs(actual - np.minimum(np.minimum(demand, supply), capacity))) > TOLERANCE:
        raise ValueError(f"flow at boundary {boundary} differs from the one-to-one rule")
    reduction = supply < NOMINAL_CAPACITY - TOLERANCE
    receiving = (actual < demand - TOLERANCE) & (np.abs(actual - supply) <= TOLERANCE)
    event = (actual < demand - TOLERANCE) & (np.abs(actual - capacity) <= TOLERANCE)
    masks = {
        "receiving_reduction": reduction,
        "receiving_binding": receiving,
        "physical_receiving_constraint": reduction & receiving,
        "event_capacity_binding": event,
    }
    return {
        "incoming_link": incoming,
        "outgoing_link": outgoing,
        "rate_ranges": {
            "incoming_demand": [float(demand.min()), float(demand.max())],
            "physical_receiving_supply": [float(supply.min()), float(supply.max())],
            "event_capacity": [float(capacity.min()), float(capacity.max())],
            "actual_outgoing_first_interface_flux": [float(actual.min()), float(actual.max())],
        },
        **{
            name: activation_summary(times, mask, minimum_duration=minimum_duration)
            for name, mask in masks.items()
        },
    }


def _traffic_metrics(arrays: dict[str, np.ndarray]) -> dict[str, float]:
    dt = np.diff(arrays["analysis_times"])

    def area(name: str) -> float:
        values = arrays[name]
        return float(np.sum(0.5 * (values[:-1] + values[1:]) * dt))

    network_time, queue_time = area("analysis_network_mass"), area("analysis_queue")
    return {
        "network_time_spent": network_time,
        "total_time_spent": network_time + queue_time,
        "maximum_density": float(arrays["analysis_density"].max()),
        "cumulative_admitted": float(np.dot(arrays["analysis_admitted"], dt)),
        "cumulative_discharged": float(
            np.dot(np.sum(arrays["analysis_sink_discharge"], axis=1), dt)
        ),
        "terminal_total_mass": float(
            arrays["analysis_network_mass"][-1] + arrays["analysis_queue"][-1]
        ),
    }


def _validate_arrays(arrays: dict[str, np.ndarray]) -> None:
    times, density = arrays["analysis_times"], arrays["analysis_density"]
    if (
        times.dtype != np.dtype("float64")
        or times.ndim != 1
        or len(times) < 2
        or np.any(np.diff(times) <= 0.0)
        or times[0] != 2.0
        or times[-1] != 20.0
    ):
        raise ValueError("analysis_times must be an increasing float64 [2, 20] axis")
    if density.ndim != 3 or density.shape[:2] != (len(times), len(LINK_ORDER)):
        raise ValueError("analysis_density axes differ from time x link x cell")
    steps, cells = len(times) - 1, density.shape[2]
    shapes = {
        "analysis_queue": (len(times),),
        "analysis_network_mass": (len(times),),
        "analysis_admitted": (steps,),
        "analysis_sink_discharge": (steps, 1),
        **{f"analysis_flux_{link}": (steps, cells + 1) for link in LINK_ORDER},
    }
    for name, values in arrays.items():
        if values.dtype != np.dtype("float64") or not np.all(np.isfinite(values)):
            raise ValueError(f"{name} must contain finite float64 values")
    if np.any(density < 0.0) or np.any(density > 1.0):
        raise ValueError("analysis density must remain in [0, 1]")
    if any(arrays[name].shape != shape for name, shape in shapes.items()):
        raise ValueError("one or more retained arrays have unexpected axes")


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
        _validate_arrays(arrays)
        return {"status": "READABLE"}, arrays
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"status": "UNAVAILABLE", "error": f"{type(exc).__name__}: {exc}"}, {}


def _complete_case(
    case: dict[str, Any],
    arrays: dict[str, np.ndarray],
    reference: dict[str, np.ndarray],
    minimum_duration: float,
) -> dict[str, Any]:
    boundaries = {
        node: _boundary_summary(case, arrays, node, minimum_duration) for node in BOUNDARY_LINKS
    }
    prefix, previous = [], -np.inf
    for node in UPSTREAM_CANDIDATES[case["event_site_id"]]:
        start = boundaries[node]["physical_receiving_constraint"]["first_persistent_start_time"]
        if start is None or (prefix and start <= previous + TOLERANCE):
            break
        prefix.append(node)
        previous = float(start)
    depth = len(prefix)
    metrics, baseline = _traffic_metrics(arrays), _traffic_metrics(reference)
    difference = {key: metrics[key] - baseline[key] for key in metrics}
    return {
        "event_boundary": EVENT_BOUNDARY[case["event_site_id"]],
        "upstream_candidate_boundaries": list(UPSTREAM_CANDIDATES[case["event_site_id"]]),
        "qualified_ordered_prefix": prefix,
        "development_cascade_depth": depth,
        "classification": f"K{depth}",
        "structural_maximum_cascade_depth": STRUCTURAL_MAXIMUM_DEPTH[case["event_site_id"]],
        "boundaries": boundaries,
        "traffic_metrics": {
            "values": metrics,
            "reference_values": baseline,
            "case_minus_reference": difference,
            "extra_network_time_spent": difference["network_time_spent"],
            "extra_total_time_spent": difference["total_time_spent"],
            "terminal_extra_mass": difference["terminal_total_mass"],
        },
    }


def _grid_comparisons(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, float], dict[str, dict[str, Any]]] = {}
    for row in rows:
        case = row["case"]
        groups.setdefault((case["event_site_id"], float(case["epsilon"])), {})[
            case["solver_grid_id"]
        ] = row
    result = []
    for (site, epsilon), members in groups.items():
        comparison: dict[str, Any] = {"event_site_id": site, "epsilon": epsilon}
        unavailable = any(
            grid not in members or members[grid]["status"] != "COMPLETE" for grid in ("G2", "G3")
        )
        if unavailable:
            comparison["status"] = "UNAVAILABLE"
        else:
            classifications = {grid: members[grid]["classification"] for grid in ("G2", "G3")}
            comparison.update(
                status="COMPLETE",
                classification_by_grid=classifications,
                cascade_depth_by_grid={
                    grid: members[grid]["development_cascade_depth"] for grid in ("G2", "G3")
                },
                classification_agreement=len(set(classifications.values())) == 1,
            )
        result.append(comparison)
    return result


def summarize_run(run_directory: Path) -> dict[str, Any]:
    plan = _read_json(run_directory / "plan.json")
    minimum_duration = float(plan["minimum_persistent_receiving_duration"])
    if (
        plan["analysis_interval"] != [2.0, 20.0]
        or minimum_duration != 0.25
        or plan["structural_maximum_cascade_depth_by_event_site"] != STRUCTURAL_MAXIMUM_DEPTH
        or len(plan["cases"]) != 12
    ):
        raise ValueError("plan differs from the fixed 12-case serial-cascade design")
    loaded = {item["case_id"]: _load_case(run_directory, item) for item in plan["cases"]}
    references = {
        item["case"]["solver_grid_id"]: item["case_id"]
        for item in plan["cases"]
        if item["case"]["event_site_id"] == "DOWNSTREAM_EXIT" and item["case"]["epsilon"] == 0.0
    }
    rows = []
    for item in plan["cases"]:
        status, arrays = loaded[item["case_id"]]
        row = {"case_id": item["case_id"], "case": item["case"]}
        try:
            if status["status"] != "READABLE":
                raise ValueError(status["error"])
            reference_id = references[item["case"]["solver_grid_id"]]
            reference_status, reference = loaded[reference_id]
            if reference_status["status"] != "READABLE":
                raise ValueError("same-grid zero-dose reference is unavailable")
            row.update(
                status="COMPLETE",
                reference_case_id=reference_id,
                **_complete_case(item["case"], arrays, reference, minimum_duration),
            )
        except (ValueError, KeyError, TypeError) as exc:
            row.update(status="UNAVAILABLE", error=f"{type(exc).__name__}: {exc}")
        rows.append(row)
    complete = sum(row["status"] == "COMPLETE" for row in rows)
    counts = Counter(row["classification"] for row in rows if row["status"] == "COMPLETE")
    return {
        "status": "COMPLETE" if complete == 12 else "INCOMPLETE",
        "purpose": "SERIAL_ROAD_TRAFFIC_RECEIVING_CONSTRAINT_DIAGNOSIS",
        "execution_scope": plan["execution_scope"],
        "source_commit": plan["source_commit"],
        "analysis_interval": [2.0, 20.0],
        "minimum_persistent_receiving_duration": minimum_duration,
        "complete_case_count": complete,
        "unavailable_case_count": 12 - complete,
        "classification_counts": dict(sorted(counts.items())),
        "cases": rows,
        "grid_comparisons": _grid_comparisons(rows),
        "limitations": [
            "This deterministic four-road system is a mechanism-development model, "
            "not an observed urban road network.",
            "Depth excludes event-node capacity limitation and the external source queue.",
            "G2--G3 agreement is a numerical sensitivity comparison, "
            "not proof of a continuum limit.",
            "No clearance after the model-time 20 observation boundary is inferred.",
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
