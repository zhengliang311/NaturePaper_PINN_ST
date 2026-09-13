"""Compare CPU1 and CPU2 summaries for the fixed recirculation-FIFO pilot."""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ABSOLUTE_TOLERANCE = 1e-10
RELATIVE_TOLERANCE = 1e-9
RESIDUAL_LIMIT = 1e-12
MAX_REPORTED_DIFFERENCES = 24

RESIDUAL_NAMES = (
    "augmented_step_residual_max_abs",
    "augmented_cumulative_residual_max_abs",
    "independent_mass_difference_max_abs",
)
CASE_CONTINUOUS_SECTIONS = (
    "boundaries",
    "partial_fifo_node_C",
    "numerical_checks",
    "traffic_metrics",
    "terminal_state_difference_at_32",
)
TOP_LEVEL_COLLECTIONS = {
    "grid_comparisons": (
        ("topology_id", "restriction_structure_id", "epsilon"),
        12,
    ),
    "zero_dose_cross_partial_fifo_consistency": (
        ("solver_grid_id", "topology_id"),
        4,
    ),
    "partial_fifo_event_effect_contrasts": (
        ("solver_grid_id", "topology_id"),
        4,
    ),
    "return_on_minus_off_event_effect_contrasts": (
        ("solver_grid_id", "restriction_structure_id"),
        6,
    ),
}
EXCLUDED_CONTINUOUS_KEYS = {
    "epsilon",
    "turning_ratio",
    "expected_primary_flow",
    "expected_active_branch_flow",
    "expected_total_flow",
}
_MISSING = object()


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _case_rows(summary: Mapping[str, Any], label: str) -> dict[str, Mapping[str, Any]]:
    if summary.get("status") != "COMPLETE":
        raise ValueError(f"{label} summary status must be COMPLETE")
    raw_rows = summary.get("cases")
    if not isinstance(raw_rows, list) or len(raw_rows) != 24:
        raise ValueError(f"{label} summary must contain exactly 24 cases")
    rows: dict[str, Mapping[str, Any]] = {}
    for raw in raw_rows:
        if not isinstance(raw, Mapping):
            raise ValueError(f"{label} cases must be JSON objects")
        case_id = raw.get("case_id")
        if not isinstance(case_id, str) or not case_id or case_id in rows:
            raise ValueError(f"{label} case_id values must be 24 unique strings")
        if raw.get("status") != "COMPLETE" or not isinstance(raw.get("case"), Mapping):
            raise ValueError(f"{label} case {case_id} must be COMPLETE and defined")
        rows[case_id] = raw
    return rows


def _aggregate_residuals(summary: Mapping[str, Any], label: str) -> dict[str, float]:
    try:
        values = summary["numerical_checks"]["maximum_across_cases_and_segments"]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"{label} aggregate residual summary is missing") from exc
    result = {}
    for name in RESIDUAL_NAMES:
        value = values.get(name) if isinstance(values, Mapping) else None
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or float(value) < 0.0
        ):
            raise ValueError(f"{label} aggregate residual {name} must be finite")
        result[name] = float(value)
        if result[name] > RESIDUAL_LIMIT:
            raise ValueError(
                f"{label} aggregate residual {name} exceeds {RESIDUAL_LIMIT:.0e}"
            )
    return result


def _path(parts: Sequence[str | int]) -> str:
    return ".".join(str(part) for part in parts)


def _boolean_leaves(value: Any, parts: tuple[str | int, ...]) -> dict[str, bool]:
    result: dict[str, bool] = {}
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_parts = (*parts, str(key))
            if type(child) is bool:
                result[_path(child_parts)] = child
            else:
                result.update(_boolean_leaves(child, child_parts))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            result.update(_boolean_leaves(child, (*parts, index)))
    return result


def _continuous_leaves(
    value: Any, parts: tuple[str | int, ...]
) -> dict[str, float | None]:
    result: dict[str, float | None] = {}
    if isinstance(value, Mapping):
        for key, child in value.items():
            if key in EXCLUDED_CONTINUOUS_KEYS:
                continue
            result.update(_continuous_leaves(child, (*parts, str(key))))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            result.update(_continuous_leaves(child, (*parts, index)))
    elif type(value) is float:
        if not math.isfinite(value):
            raise ValueError(f"{_path(parts)} must be finite")
        result[_path(parts)] = value
    elif value is None:
        result[_path(parts)] = None
    return result


def _indexed_collection(
    summary: Mapping[str, Any], section: str, identity_keys: tuple[str, ...], count: int
) -> dict[str, Mapping[str, Any]]:
    raw = summary.get(section)
    if not isinstance(raw, list) or len(raw) != count:
        raise ValueError(f"{section} must contain exactly {count} records")
    records: dict[str, Mapping[str, Any]] = {}
    for item in raw:
        if not isinstance(item, Mapping) or item.get("status") != "COMPLETE":
            raise ValueError(f"every {section} record must be COMPLETE")
        try:
            identity = "|".join(f"{key}={item[key]}" for key in identity_keys)
        except KeyError as exc:
            raise ValueError(f"{section} record identity is incomplete") from exc
        if identity in records:
            raise ValueError(f"{section} record identities must be unique")
        records[identity] = item
    return records


def _discrete_values(
    summary: Mapping[str, Any], rows: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for case_id in sorted(rows):
        row = rows[case_id]
        prefix = f"cases.{case_id}"
        for key in (
            "classification",
            "qualified_ordered_prefix",
            "single_blocker_interpretable",
        ):
            if key not in row:
                raise ValueError(f"case {case_id} lacks required discrete result {key}")
            values[f"{prefix}.{key}"] = row[key]
        try:
            values[f"{prefix}.partial_fifo_node_C.maximum_simultaneous_blocker_count"] = (
                row["partial_fifo_node_C"]["maximum_simultaneous_blocker_count"]
            )
            values.update(_boolean_leaves(row["boundaries"], (prefix, "boundaries")))
            values.update(
                _boolean_leaves(
                    row["partial_fifo_node_C"], (prefix, "partial_fifo_node_C")
                )
            )
        except (KeyError, TypeError) as exc:
            raise ValueError(f"case {case_id} lacks required discrete results") from exc
    for section, (identity_keys, count) in TOP_LEVEL_COLLECTIONS.items():
        records = _indexed_collection(summary, section, identity_keys, count)
        for identity, record in sorted(records.items()):
            values.update(_boolean_leaves(record, (section, f"[{identity}]")))
    return values


def _continuous_values(
    summary: Mapping[str, Any], rows: Mapping[str, Mapping[str, Any]]
) -> dict[str, float | None]:
    values: dict[str, float | None] = {}
    for case_id in sorted(rows):
        row = rows[case_id]
        for section in CASE_CONTINUOUS_SECTIONS:
            if section not in row:
                raise ValueError(f"case {case_id} lacks {section}")
            values.update(
                _continuous_leaves(
                    row[section], ("cases", case_id, section)
                )
            )
    for section, (identity_keys, count) in TOP_LEVEL_COLLECTIONS.items():
        records = _indexed_collection(summary, section, identity_keys, count)
        for identity, record in sorted(records.items()):
            values.update(
                _continuous_leaves(record, (section, f"[{identity}]"))
            )
    return values


def _shown(value: Any) -> Any:
    return "<MISSING>" if value is _MISSING else value


def _exact_equal(left: Any, right: Any) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(
            _exact_equal(a, b) for a, b in zip(left, right, strict=True)
        )
    return bool(left == right)


def _compare_discrete(left: Mapping[str, Any], right: Mapping[str, Any]) -> dict[str, Any]:
    differences = []
    difference_count = 0
    paths = sorted(set(left) | set(right))
    for path in paths:
        a, b = left.get(path, _MISSING), right.get(path, _MISSING)
        if not _exact_equal(a, b):
            difference_count += 1
            if len(differences) < MAX_REPORTED_DIFFERENCES:
                differences.append({"path": path, "cpu1": _shown(a), "cpu2": _shown(b)})
    return {
        "compared_path_count": len(paths),
        "difference_count": difference_count,
        "differences": differences,
    }


def _compare_continuous(
    left: Mapping[str, float | None], right: Mapping[str, float | None]
) -> dict[str, Any]:
    differences = []
    difference_count = 0
    maximum_absolute_difference = 0.0
    maximum_normalized_exceedance = 0.0
    paths = sorted(set(left) | set(right))
    for path in paths:
        a, b = left.get(path, _MISSING), right.get(path, _MISSING)
        if a is _MISSING or b is _MISSING or a is None or b is None:
            if a is not b:
                difference_count += 1
                if len(differences) < MAX_REPORTED_DIFFERENCES:
                    differences.append(
                        {
                            "path": path,
                            "cpu1": _shown(a),
                            "cpu2": _shown(b),
                            "absolute_difference": None,
                            "normalized_exceedance": None,
                        }
                    )
            continue
        absolute_difference = abs(a - b)
        tolerance = ABSOLUTE_TOLERANCE + RELATIVE_TOLERANCE * max(abs(a), abs(b))
        normalized_exceedance = max(0.0, absolute_difference - tolerance) / tolerance
        maximum_absolute_difference = max(maximum_absolute_difference, absolute_difference)
        maximum_normalized_exceedance = max(
            maximum_normalized_exceedance, normalized_exceedance
        )
        if absolute_difference > tolerance:
            difference_count += 1
            if len(differences) < MAX_REPORTED_DIFFERENCES:
                differences.append(
                    {
                        "path": path,
                        "cpu1": a,
                        "cpu2": b,
                        "absolute_difference": absolute_difference,
                        "tolerance": tolerance,
                        "normalized_exceedance": normalized_exceedance,
                    }
                )
    return {
        "compared_path_count": len(paths),
        "difference_count": difference_count,
        "maximum_absolute_difference": maximum_absolute_difference,
        "maximum_normalized_exceedance": maximum_normalized_exceedance,
        "differences": differences,
    }


def compare_summaries(cpu1: Mapping[str, Any], cpu2: Mapping[str, Any]) -> dict[str, Any]:
    """Compare two complete summaries from the same fixed scientific design."""

    rows1 = _case_rows(cpu1, "CPU1")
    rows2 = _case_rows(cpu2, "CPU2")
    source_commit = cpu1.get("source_commit")
    if (
        not isinstance(source_commit, str)
        or not source_commit
        or source_commit != cpu2.get("source_commit")
    ):
        raise ValueError("CPU1 and CPU2 source_commit values differ")
    if set(rows1) != set(rows2):
        raise ValueError("CPU1 and CPU2 case_id sets differ")
    for case_id in rows1:
        if rows1[case_id]["case"] != rows2[case_id]["case"]:
            raise ValueError(f"CPU1 and CPU2 case definitions differ for {case_id}")

    residuals = {
        "limit": RESIDUAL_LIMIT,
        "CPU1": _aggregate_residuals(cpu1, "CPU1"),
        "CPU2": _aggregate_residuals(cpu2, "CPU2"),
    }
    discrete = _compare_discrete(
        _discrete_values(cpu1, rows1), _discrete_values(cpu2, rows2)
    )
    continuous = _compare_continuous(
        _continuous_values(cpu1, rows1), _continuous_values(cpu2, rows2)
    )
    matched = discrete["difference_count"] == continuous["difference_count"] == 0
    return {
        "status": "MATCH" if matched else "MISMATCH",
        "source_commit": source_commit,
        "case_count": 24,
        "continuous_tolerance": {
            "absolute": ABSOLUTE_TOLERANCE,
            "relative": RELATIVE_TOLERANCE,
        },
        "aggregate_residuals": residuals,
        "discrete": discrete,
        "continuous": continuous,
    }


def compare_files(cpu1_path: Path, cpu2_path: Path) -> dict[str, Any]:
    return compare_summaries(_read_json(cpu1_path), _read_json(cpu2_path))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cpu1_summary", type=Path)
    parser.add_argument("cpu2_summary", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        report = compare_files(args.cpu1_summary, args.cpu2_summary)
        exit_code = 0 if report["status"] == "MATCH" else 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report = {"status": "INVALID_INPUT", "error": f"{type(exc).__name__}: {exc}"}
        exit_code = 2
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output is None:
        print(text, end="")
    else:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
