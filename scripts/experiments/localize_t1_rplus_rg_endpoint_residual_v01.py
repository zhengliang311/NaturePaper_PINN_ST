"""Localize residual RG endpoint misses after a completed parity-passed replay.

Run on GPU2 against the full replay run-summary.json. The compact JSON printed
to stdout is a result-after diagnostic, not a new simulation or formal score.
For the largest signed outside distance, negative means below the lower bound,
positive means above the upper bound, and zero means no tau-level miss.
Overlap categories count tau-level misses, not interval inclusions.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


PARITY_STATUS = "RG_POSTERIOR_ENDPOINT_REPLAY_PARITY_PASSED"
TARGETS = (
    ("RG03", "FLOW_EQUIVALENT_DEMAND_CONTRACTION"),
    ("RG01", "SUPPLY_LOSS"),
)
METHODS = ("ES_MDA", "RESAMPLE_MOVE_SMC")
LEVELS = ("0.8", "0.9")
TRUTHS = ("old_ctm", "same_coordinate_ltm")
ISSUE = "2100"
TAU = 1e-10


def _flat(matrix: list[list[Any]], n_time: int, n_sensor: int) -> list[Any]:
    if len(matrix) != n_time or any(len(row) != n_sensor for row in matrix):
        raise ValueError("a replay coordinate matrix has the wrong shape")
    return [value for row in matrix for value in row]


def _group(indices: list[int], comparisons: Mapping[str, Mapping[str, list[Any]]]) -> dict[str, Any]:
    misses = {truth: 0 for truth in TRUTHS}
    largest = {truth: 0.0 for truth in TRUTHS}
    overlap = {name: 0 for name in ("both_miss", "ctm_only_miss", "ltm_only_miss", "neither_miss")}
    for index in indices:
        ctm_miss = not comparisons["old_ctm"]["inside"][index]
        ltm_miss = not comparisons["same_coordinate_ltm"]["inside"][index]
        pair = "both_miss" if ctm_miss and ltm_miss else "ctm_only_miss" if ctm_miss else "ltm_only_miss" if ltm_miss else "neither_miss"
        overlap[pair] += 1
        for truth, missed in (("old_ctm", ctm_miss), ("same_coordinate_ltm", ltm_miss)):
            if not missed:
                continue
            misses[truth] += 1
            lower = float(comparisons[truth]["lower"][index])
            upper = float(comparisons[truth]["upper"][index])
            if lower < -TAU:
                signed = lower
            elif upper < -TAU:
                signed = -upper
            else:
                raise ValueError("a tau-level miss has no matching outside distance")
            if abs(signed) > abs(largest[truth]):
                largest[truth] = signed
    return {
        "coordinate_count": len(indices),
        "miss_count": misses,
        "overlap_counts": overlap,
        "largest_signed_outside_distance_vehicles": largest,
    }


def localize(result: Mapping[str, Any]) -> dict[str, Any]:
    if result.get("status") != PARITY_STATUS:
        raise ValueError("RG endpoint replay parity status is required")
    if result["numerical_sensitivity_tau_vehicles"] != TAU:
        raise ValueError("the replay numerical sensitivity is not 1e-10 vehicles")
    references = result["references"]
    if len(references) != result["reference_count"]:
        raise ValueError("RG replay reference count differs")
    sensors = result["sensor_order"]
    rows = []
    for profile_id, mechanism in TARGETS:
        matches = [
            reference for reference in references
            if reference["profile_id"] == profile_id and reference["mechanism"] == mechanism
        ]
        if len(matches) != 1:
            raise ValueError(f"expected one {profile_id}/{mechanism} reference")
        reference = matches[0]
        for method in METHODS:
            payload = reference["methods"][method]["issues"][ISSUE]
            ends = payload["future_interval_end_seconds"]
            n_time, n_sensor = len(ends), len(sensors)
            for level in LEVELS:
                comparisons = {
                    truth: {
                        field: _flat(payload["truth_comparison"][truth][level][source], n_time, n_sensor)
                        for field, source in (
                            ("inside", "inside_tau_1e-10_vehicles"),
                            ("lower", "signed_distance_from_lower_vehicles"),
                            ("upper", "signed_distance_from_upper_vehicles"),
                        )
                    }
                    for truth in TRUTHS
                }
                rows.append({
                    "reference_id": reference["reference_id"],
                    "profile_id": profile_id,
                    "mechanism": mechanism,
                    "method": method,
                    "nominal_level": float(level),
                    "all_coordinates": _group(list(range(n_time * n_sensor)), comparisons),
                    "by_sensor": [
                        {"sensor": sensor, **_group(list(range(s, n_time * n_sensor, n_sensor)), comparisons)}
                        for s, sensor in enumerate(sensors)
                    ],
                    "by_future_minute": [
                        {
                            "minute_after_issue": t + 1,
                            "interval_end_seconds": int(end),
                            **_group(list(range(t * n_sensor, (t + 1) * n_sensor)), comparisons),
                        }
                        for t, end in enumerate(ends)
                    ],
                })
    return {
        "status": "RG_ENDPOINT_RESIDUAL_LOCALIZATION",
        "role": "RESULT_AFTER_CONSUMED_RG_DIAGNOSTIC_NOT_FORMAL_V0_1_OR_RW",
        "source_status": PARITY_STATUS,
        "issue_time_seconds": int(ISSUE),
        "numerical_sensitivity_tau_vehicles": TAU,
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay_result", type=Path)
    args = parser.parse_args(argv)
    result = json.loads(args.replay_result.read_text(encoding="utf-8"))
    try:
        output = localize(result)
    except (KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(output, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
