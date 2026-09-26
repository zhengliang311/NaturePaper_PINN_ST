"""Read-only, result-after summary of the RG posterior endpoint replay.

Run on the server, after replay reports parity:
    python scripts/experiments/summarize_t1_rplus_rg_posterior_endpoint_replay_v01.py /path/to/replay-result.json

The compact JSON goes to stdout. It is a diagnostic, not formal v0.1 rescoring.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping


PARITY_STATUS = "RG_POSTERIOR_ENDPOINT_REPLAY_PARITY_PASSED"
METHODS = ("ES_MDA", "RESAMPLE_MOVE_SMC")
ISSUES = ("2100", "2700")
LEVELS = ("0.8", "0.9")
TRUTHS = ("old_ctm", "same_coordinate_ltm", "local_sum_ctm")
REFERENCE_TRUTHS = ("old_ctm", "same_coordinate_ltm")
MODES = (("strict", "inside_strict"), ("tau", "inside_tau_1e-10_vehicles"))
PAIR_NAMES = ("ctm_only", "ltm_only", "both", "neither")


def _flat(matrix: list[list[Any]], n_time: int, n_sensor: int) -> list[Any]:
    if len(matrix) != n_time or any(len(row) != n_sensor for row in matrix):
        raise ValueError("a replay coordinate matrix has the wrong shape")
    return [value for row in matrix for value in row]


def _empty_group() -> dict[str, Any]:
    return {
        "coordinate_count": 0,
        "mass_sum": {mode: 0.0 for mode, _ in MODES},
        "inside_count": {truth: {mode: 0 for mode, _ in MODES} for truth in TRUTHS},
        "pair_counts": {mode: {name: 0 for name in PAIR_NAMES} for mode, _ in MODES},
        "flip_count": {truth: 0 for truth in TRUTHS},
        "max_outside": {truth: 0.0 for truth in TRUTHS},
    }


def summarize(result: Mapping[str, Any]) -> dict[str, Any]:
    if result.get("status") != PARITY_STATUS:
        raise ValueError("RG endpoint replay parity status is required")
    references = result["references"]
    if len(references) != result["reference_count"]:
        raise ValueError("RG replay reference count differs")
    n_sensor = len(result["sensor_order"])
    groups: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    reference_rows = []
    for reference in references:
        mechanism = reference["mechanism"]
        for method in METHODS:
            for issue in ISSUES:
                payload = reference["methods"][method]["issues"][issue]
                n_time = len(payload["future_interval_end_seconds"])
                n = n_time * n_sensor
                for level in LEVELS:
                    key = (method, issue, mechanism, level)
                    group = groups.setdefault(key, _empty_group())
                    reference_group = _empty_group()
                    for target in (group, reference_group):
                        target["coordinate_count"] += n
                    mass = {
                        mode: _flat(payload["posterior_mass"][level][field], n_time, n_sensor)
                        for mode, field in (("strict", "strict"), ("tau", "tau_1e-10_vehicles"))
                    }
                    inside = {
                        truth: {
                            mode: _flat(payload["truth_comparison"][truth][level][field], n_time, n_sensor)
                            for mode, field in MODES
                        }
                        for truth in TRUTHS
                    }
                    distances = {
                        truth: (
                            _flat(payload["truth_comparison"][truth][level]["signed_distance_from_lower_vehicles"], n_time, n_sensor),
                            _flat(payload["truth_comparison"][truth][level]["signed_distance_from_upper_vehicles"], n_time, n_sensor),
                        )
                        for truth in TRUTHS
                    }
                    for i in range(n):
                        for target in (group, reference_group):
                            for mode, _ in MODES:
                                target["mass_sum"][mode] += float(mass[mode][i])
                                ctm = inside["old_ctm"][mode][i]
                                ltm = inside["same_coordinate_ltm"][mode][i]
                                pair = "both" if ctm and ltm else "ctm_only" if ctm else "ltm_only" if ltm else "neither"
                                target["pair_counts"][mode][pair] += 1
                            for truth in TRUTHS:
                                for mode, _ in MODES:
                                    target["inside_count"][truth][mode] += int(inside[truth][mode][i])
                                target["flip_count"][truth] += int(
                                    not inside[truth]["strict"][i] and inside[truth]["tau"][i]
                                )
                                lower, upper = distances[truth]
                                target["max_outside"][truth] = max(
                                    target["max_outside"][truth], 0.0, -float(lower[i]), -float(upper[i])
                                )
                    reference_rows.append({
                        "reference_id": reference["reference_id"],
                        "method": method,
                        "issue_time_seconds": int(issue),
                        "mechanism": mechanism,
                        "nominal_level": float(level),
                        "coordinate_count": n,
                        "mean_posterior_mass": {
                            mode: reference_group["mass_sum"][mode] / n for mode, _ in MODES
                        },
                        "inclusion_rate": {
                            truth: {
                                mode: reference_group["inside_count"][truth][mode] / n
                                for mode, _ in MODES
                            }
                            for truth in REFERENCE_TRUTHS
                        },
                        "strict_outside_to_tau_inside_count": {
                            truth: reference_group["flip_count"][truth] for truth in REFERENCE_TRUTHS
                        },
                        "max_strict_outside_distance_vehicles": {
                            truth: reference_group["max_outside"][truth] for truth in REFERENCE_TRUTHS
                        },
                    })

    reference_rows.sort(key=lambda row: (
        METHODS.index(row["method"]), row["issue_time_seconds"],
        row["nominal_level"], row["reference_id"],
    ))
    rows = []
    for method, issue, mechanism, level in sorted(
        groups, key=lambda key: (METHODS.index(key[0]), ISSUES.index(key[1]), key[2], LEVELS.index(key[3]))
    ):
        group = groups[method, issue, mechanism, level]
        count = group["coordinate_count"]
        rows.append({
            "method": method,
            "issue_time_seconds": int(issue),
            "mechanism": mechanism,
            "nominal_level": float(level),
            "coordinate_count": count,
            "mean_posterior_mass": {mode: group["mass_sum"][mode] / count for mode, _ in MODES},
            "inclusion_rate": {
                truth: {mode: group["inside_count"][truth][mode] / count for mode, _ in MODES}
                for truth in TRUTHS
            },
            "pair_counts": group["pair_counts"],
            "strict_outside_to_tau_inside_count": group["flip_count"],
            "max_strict_outside_distance_vehicles": group["max_outside"],
        })
    return {
        "status": "RG_POSTERIOR_ENDPOINT_REPLAY_DIAGNOSTIC_SUMMARY",
        "source_status": PARITY_STATUS,
        "role": "RESULT_AFTER_CONSUMED_RG_DIAGNOSTIC_NOT_FORMAL_V0_1_OR_RW",
        "numerical_sensitivity_tau_vehicles": result["numerical_sensitivity_tau_vehicles"],
        "groups": rows,
        "reference_groups": reference_rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay_result", type=Path)
    args = parser.parse_args(argv)
    result = json.loads(args.replay_result.read_text(encoding="utf-8"))
    try:
        output = summarize(result)
    except (KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(output, sort_keys=True, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
