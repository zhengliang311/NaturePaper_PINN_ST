"""Summarize retained M-Core development trajectories without running a simulator."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cascade_pinn.mechanisms import m_core_v02_output_coordinates as coordinates  # noqa: E402

ACTIVE_SETS = ("UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT", "ALL_ROAD_CELLS")
GRIDS = ("G0", "G1", "G2", "G3")
TOPOLOGIES = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
ARRAY_NAMES = (
    "analysis_times",
    "analysis_density",
    "analysis_queue",
    "analysis_network_mass",
    "analysis_admitted",
    "analysis_sink_discharge",
)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _key(case: dict[str, Any], *excluded: str) -> str:
    return json.dumps({k: v for k, v in case.items() if k not in excluded}, sort_keys=True)


def _load_case(root: Path, planned: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    case_id, case = planned["case_id"], planned["case"]
    row = {"case_id": case_id, "case": case}
    directory = root / case_id
    try:
        if _read_json(directory / "case.json") != case:
            raise ValueError("case.json differs from the planned case")
        summary = _read_json(directory / "summary.json")
        row["source_status"] = summary["status"]
        if summary["status"] != "SUCCESS":
            row["status"] = "NOT_SUCCESSFUL"
            row["failure"] = {
                "error_type": summary.get("error_type"),
                "message": summary.get("message"),
            }
            return row, {}
        with np.load(directory / "trajectories.npz", allow_pickle=False) as archive:
            arrays = {name: archive[name] for name in ARRAY_NAMES}
        times = arrays["analysis_times"]
        if not np.array_equal(
            times, coordinates.horizon_boundary_times(case["solver_grid_id"], "H8")
        ):
            raise ValueError("analysis time grid does not span the scheduled [2, 10] interval")
        count = times.size
        cells = 4 * (2 ** int(case["solver_grid_id"][1:]))
        shapes = ((count,), (count, 5, cells), (count,), (count,), (count - 1,), (count - 1, 2))
        for name, shape in zip(ARRAY_NAMES, shapes, strict=True):
            values = arrays[name]
            if values.dtype != np.dtype("float64") or values.shape != shape:
                raise ValueError(f"{name} has an unexpected dtype or shape")
            if not np.all(np.isfinite(values)):
                raise ValueError(f"{name} contains nonfinite values")
        row["status"] = "READABLE"
        return row, arrays
    except FileNotFoundError as exc:
        row.update(status="MISSING", error=str(exc))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        row.update(status="INVALID", error=f"{type(exc).__name__}: {exc}")
    return row, {}


def _traffic_metrics(arrays: dict[str, Any]) -> dict[str, float]:
    times = arrays["analysis_times"]
    dt = np.diff(times)

    def area(name: str) -> float:
        values = arrays[name]
        return float(np.sum(0.5 * (values[:-1] + values[1:]) * dt))

    queue_area = area("analysis_queue")
    network_time = area("analysis_network_mass")
    return {
        "maximum_density": float(arrays["analysis_density"].max()),
        "terminal_external_queue": float(arrays["analysis_queue"][-1]),
        "external_queue_area": queue_area,
        "network_time_spent": network_time,
        "total_time_spent": queue_area + network_time,
        "cumulative_admitted_mass": float(np.dot(dt, arrays["analysis_admitted"])),
        "cumulative_discharged_mass": float(
            np.dot(dt, np.sum(arrays["analysis_sink_discharge"], axis=1))
        ),
    }


def _capacity_balance_reference(case: dict[str, Any]) -> dict[str, float | str]:
    """Continuous point-queue reference through clearance for a linear exit recovery."""

    if case.get("comparison_id") not in (
        "MATCHED_UTILIZATION_STEADY",
        "MATCHED_UTILIZATION_DOSE",
        "MATCHED_UTILIZATION_LONG_RECOVERY",
    ):
        return {"status": "NOT_APPLICABLE"}
    topology = case["topology_id"]
    if topology == "MATCHED_RETURN_ON":
        threshold, margin = 0.2, 0.05
    elif topology == "MATCHED_RETURN_OFF":
        threshold, margin = 0.4, 0.1
    else:
        raise ValueError("unknown topology in capacity-balance reference")
    recovery_duration = {"SHORT_LINEAR": 1.0, "LONG_LINEAR": 4.0}[case["recovery_id"]]
    epsilon = float(case["epsilon"])
    capacity_loss_rate = 0.25 * epsilon
    plateau_deficit_rate = capacity_loss_rate - margin
    if plateau_deficit_rate <= 0.0:
        return {
            "status": "NO_AGGREGATE_CAPACITY_DEFICIT",
            "capacity_loss_threshold": threshold,
            "positive_capacity_deficit_mass": 0.0,
            "queue_peak": 0.0,
            "queue_time_integral": 0.0,
            "clear_time": 2.0,
        }
    queue_at_four = 2.0 * plateau_deficit_rate
    recovery_peak_offset = recovery_duration * plateau_deficit_rate / capacity_loss_rate
    queue_peak = queue_at_four + recovery_duration * plateau_deficit_rate**2 / (
        2.0 * capacity_loss_rate
    )
    queue_at_recovery_end = (2.0 + 0.5 * recovery_duration) * capacity_loss_rate - (
        2.0 + recovery_duration
    ) * margin
    plateau_area = 2.0 * plateau_deficit_rate
    if queue_at_recovery_end >= 0.0:
        recovery_area = (
            recovery_duration * (2.0 + 0.5 * recovery_duration) * plateau_deficit_rate
            - capacity_loss_rate * recovery_duration**2 / 6.0
        )
        post_recovery_area = queue_at_recovery_end**2 / (2.0 * margin)
        queue_area = plateau_area + recovery_area + post_recovery_area
        clear_time = 4.0 + recovery_duration + queue_at_recovery_end / margin
    else:
        clear_offset = (
            (
                plateau_deficit_rate
                + math.sqrt(
                    plateau_deficit_rate**2
                    + 2.0 * capacity_loss_rate * queue_at_four / recovery_duration
                )
            )
            * recovery_duration
            / capacity_loss_rate
        )
        recovery_area = (
            queue_at_four * clear_offset
            + 0.5 * plateau_deficit_rate * clear_offset**2
            - capacity_loss_rate * clear_offset**3 / (6.0 * recovery_duration)
        )
        queue_area = plateau_area + recovery_area
        clear_time = 4.0 + clear_offset
    return {
        "status": "POSITIVE_AGGREGATE_CAPACITY_DEFICIT",
        "capacity_loss_threshold": threshold,
        "positive_deficit_end_time": 4.0 + recovery_peak_offset,
        "positive_capacity_deficit_mass": queue_peak,
        "queue_peak": queue_peak,
        "queue_time_integral": queue_area,
        "clear_time": clear_time,
    }


def _pair(
    reference: dict[str, Any],
    perturbed: dict[str, Any],
    arrays: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    case = perturbed["case"]
    row: dict[str, Any] = {
        "case": case,
        "reference_case_id": reference["case_id"],
        "perturbed_case_id": perturbed["case_id"],
    }
    if reference["status"] != "READABLE" or perturbed["status"] != "READABLE":
        row.update(
            status="UNAVAILABLE",
            reference_status=reference["status"],
            perturbed_status=perturbed["status"],
        )
        return row
    try:
        left, right = arrays[reference["case_id"]], arrays[perturbed["case_id"]]
        projection = coordinates.build_scenario_active_sets(
            case["topology_id"], "MOVEMENT_CAPACITY_LOSS", case["event_location_id"]
        )
        count = coordinates.horizon_boundary_times(case["solver_grid_id"], "H4").size
        ratios = {}
        for active_set in ACTIVE_SETS:
            extractions = [
                coordinates.extract_normalized_density(
                    data["analysis_density"][:count],
                    data["analysis_times"][:count],
                    solver_grid_id=case["solver_grid_id"],
                    horizon_id="H4",
                    projection=projection,
                    active_set_id=active_set,
                )
                for data in (left, right)
            ]
            response = coordinates.pair_coordinate_extractions(
                *extractions,
                pairing_id=f"PILOT::{perturbed['case_id']}::{active_set}",
                reference_scenario_id=reference["case_id"],
                perturbed_scenario_id=perturbed["case_id"],
            )
            ratios[active_set] = asdict(
                coordinates.scheduled_capacity_directional_ratio(
                    response,
                    projection=projection,
                    epsilon=float(case["epsilon"]),
                    recovery_id=case["recovery_id"],
                    event_location_id=case["event_location_id"],
                    norm_id="L2",
                    output_horizon_id="H4",
                )
            )
        reference_metrics, perturbed_metrics = _traffic_metrics(left), _traffic_metrics(right)
        row.update(
            status="COMPLETE",
            directional_responses=ratios,
            traffic_metrics={
                "reference": reference_metrics,
                "perturbed": perturbed_metrics,
                "perturbed_minus_reference": {
                    key: perturbed_metrics[key] - value for key, value in reference_metrics.items()
                },
            },
            capacity_balance_reference=_capacity_balance_reference(case),
        )
    except (ValueError, TypeError, KeyError, RuntimeError) as exc:
        row.update(status="INVALID", error=f"{type(exc).__name__}: {exc}")
    return row


def _comparisons(pairs: list[dict[str, Any]], axis: str) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, dict[str, Any]]] = {}
    for row in pairs:
        groups.setdefault(_key(row["case"], axis), {})[row["case"][axis]] = row
    edges = (
        (("G0", "G1"), ("G1", "G2"), ("G2", "G3")) if axis == "solver_grid_id" else (TOPOLOGIES,)
    )
    result = []
    for group, members in groups.items():
        for first, second in edges:
            row: dict[str, Any] = {"case": json.loads(group), "first": first, "second": second}
            left, right = members.get(first), members.get(second)
            if any(member is None or member["status"] != "COMPLETE" for member in (left, right)):
                row["status"] = "UNAVAILABLE"
            else:
                differences = {}
                for active_set in ACTIVE_SETS:
                    a = left["directional_responses"][active_set]["value"]
                    b = right["directional_responses"][active_set]["value"]
                    differences[active_set] = {
                        "first_value": a,
                        "second_value": b,
                        "second_minus_first": None if a is None or b is None else b - a,
                        "absolute_difference": None if a is None or b is None else abs(b - a),
                        "relative_absolute_difference_to_first": (
                            None if a is None or b is None or a == 0.0 else abs(b - a) / abs(a)
                        ),
                        "relative_difference_status": (
                            "NONNUMERIC"
                            if a is None or b is None
                            else "ZERO_REFERENCE"
                            if a == 0.0
                            else "DEFINED"
                        ),
                    }
                row.update(status="COMPLETE", directional_response_differences=differences)
            result.append(row)
    return result


def _dose_responses(pairs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in pairs:
        groups.setdefault(_key(row["case"], "epsilon"), []).append(row)
    result = []
    for group, members in groups.items():
        members.sort(key=lambda row: row["case"]["epsilon"])
        output: dict[str, Any] = {"case": json.loads(group)}
        if any(row["status"] != "COMPLETE" for row in members):
            output["status"] = "UNAVAILABLE"
            result.append(output)
            continue
        doses = [0.0, *(float(row["case"]["epsilon"]) for row in members)]
        density_norms = [
            0.0,
            *(
                float(row["directional_responses"]["ALL_ROAD_CELLS"]["numerator"])
                for row in members
            ),
        ]
        extra_time = [
            0.0,
            *(
                float(row["traffic_metrics"]["perturbed_minus_reference"]["total_time_spent"])
                for row in members
            ),
        ]

        def trend(values: list[float]) -> dict[str, Any]:
            increments = [right - left for left, right in zip(values[:-1], values[1:], strict=True)]
            return {
                "values": values,
                "successive_differences": increments,
                "observed_non_decreasing": all(value >= 0.0 for value in increments),
            }

        output.update(
            status="COMPLETE",
            doses=doses,
            all_road_density_response_norm=trend(density_norms),
            extra_total_time_spent=trend(extra_time),
            capacity_balance_references=[
                _capacity_balance_reference({**members[0]["case"], "epsilon": dose})
                for dose in doses
            ],
        )
        result.append(output)
    return result


def summarize(root: Path) -> dict[str, Any]:
    plan = _read_json(root / "plan.json")
    cases, arrays = [], {}
    for planned in plan["cases"]:
        row, data = _load_case(root, planned)
        cases.append(row)
        arrays[row["case_id"]] = data
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in cases:
        groups.setdefault(_key(row["case"], "epsilon"), []).append(row)
    pairs = []
    for members in groups.values():
        references = [row for row in members if row["case"]["epsilon"] == 0.0]
        for row in members:
            if row["case"]["epsilon"] <= 0.0:
                continue
            if len(references) != 1:
                pairs.append(
                    {
                        "case": row["case"],
                        "perturbed_case_id": row["case_id"],
                        "status": "UNAVAILABLE",
                        "error": (
                            f"expected one planned zero-dose reference, found {len(references)}"
                        ),
                    }
                )
            else:
                pairs.append(_pair(references[0], row, arrays))
    complete = bool(pairs) and all(row["status"] == "READABLE" for row in cases)
    complete = complete and all(row["status"] == "COMPLETE" for row in pairs)
    return {
        "status": "COMPLETE" if complete else "INCOMPLETE",
        "purpose": "M_CORE_DEVELOPMENT_PILOT_POSTPROCESSING",
        "case_status_counts": dict(Counter(row["status"] for row in cases)),
        "cases": cases,
        "measurement": {
            "coordinate": "NORMALIZED_DENSITY",
            "norm": "L2",
            "output_horizon": "H4",
            "input_horizon": "H4",
            "input_scale": "PHYSICAL_MOVEMENT_CAPACITY",
            "traffic_metric_interval": [2.0, 10.0],
            "topology_contrast": "RETURN_ON_MINUS_RETURN_OFF",
        },
        "paired_responses": pairs,
        "topology_contrasts": _comparisons(pairs, "topology_id"),
        "grid_comparisons": _comparisons(pairs, "solver_grid_id"),
        "dose_responses": _dose_responses(pairs),
        "limitations": [
            "Scheduled directional responses are development diagnostics, not a supremum estimate.",
            "Time spent is not total delay; observations end at model time 10.",
            "Grid differences are descriptive; no convergence threshold is inferred from outcomes.",
            "Capacity-balance references are analytic point queues, not fitted CTM predictions.",
            "Analytic queue areas extend to clearance, which may occur after observation time 10.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rootdir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    report = summarize(args.rootdir)
    text = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if args.output is not None:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    print(text, end="")
    return 0 if report["status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
