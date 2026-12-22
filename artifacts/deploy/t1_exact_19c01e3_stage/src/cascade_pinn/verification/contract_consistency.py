"""Fail-closed binding between narrow YAML scalar paths and runtime values.

This is deliberately not a general YAML parser.  It recognizes the simple,
indented mapping/scalar subset used by the frozen verification contract and
does not require PyYAML.  Required paths fail closed when they are absent,
duplicated (including through a duplicated ancestor), malformed, of the wrong
scalar type, or unequal to their runtime value.
"""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, TypeAlias


Scalar: TypeAlias = str | int | float | bool | None
URBAN_JUNCTION_CONTRACT_SOURCE = (
    "configs/physics/t1_urban_junction_contract.yaml"
)
URBAN_JUNCTION_CONTRACT_PATH = (
    Path(__file__).resolve().parents[3] / URBAN_JUNCTION_CONTRACT_SOURCE
)

_KEY_PATTERN = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(?:[ ]*(.*))?$")
_INTEGER_PATTERN = re.compile(r"[-+]?(?:0|[1-9][0-9]*)")
_FLOAT_PATTERN = re.compile(
    r"[-+]?(?:(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?|"
    r"[0-9]+[eE][-+]?[0-9]+)"
)
_PATH_COMPONENT_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")


@dataclass(frozen=True, slots=True)
class _Occurrence:
    line: int
    raw_value: str


class _ScalarParseError(ValueError):
    pass


def _scalar_type(value: Scalar) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return "string"


def _strip_inline_comment(raw: str) -> str:
    quote: str | None = None
    index = 0
    while index < len(raw):
        character = raw[index]
        if quote == '"':
            if character == "\\":
                index += 2
                continue
            if character == '"':
                quote = None
        elif quote == "'":
            if character == "'" and index + 1 < len(raw) and raw[index + 1] == "'":
                index += 2
                continue
            if character == "'":
                quote = None
        elif character in {'"', "'"}:
            quote = character
        elif character == "#" and (index == 0 or raw[index - 1].isspace()):
            return raw[:index].rstrip()
        index += 1
    if quote is not None:
        raise _ScalarParseError("unterminated quoted scalar")
    return raw.rstrip()


def _parse_scalar(raw: str) -> Scalar:
    value = raw.strip()
    if not value:
        raise _ScalarParseError("required path names a mapping, not a scalar")
    if value.startswith('"'):
        try:
            parsed = json.loads(value)
        except (json.JSONDecodeError, TypeError) as exc:
            raise _ScalarParseError("invalid double-quoted scalar") from exc
        if not isinstance(parsed, str):
            raise _ScalarParseError("double-quoted YAML scalar must be a string")
        return parsed
    if value.startswith("'"):
        if len(value) < 2 or not value.endswith("'"):
            raise _ScalarParseError("invalid single-quoted scalar")
        return value[1:-1].replace("''", "'")
    lowered = value.lower()
    if lowered in {"true", "false"}:
        return lowered == "true"
    if lowered in {"null", "~"}:
        return None
    if _INTEGER_PATTERN.fullmatch(value):
        return int(value)
    if _FLOAT_PATTERN.fullmatch(value):
        parsed_float = float(value)
        if not math.isfinite(parsed_float):
            raise _ScalarParseError("numeric scalar must be finite")
        return parsed_float
    return value


def _validate_expected(expected: Mapping[str, Scalar]) -> None:
    if not expected:
        raise ValueError("expected scalar-path mapping must not be empty")
    for path, value in expected.items():
        if not isinstance(path, str) or not path:
            raise TypeError("expected paths must be non-empty strings")
        components = path.split(".")
        if not all(_PATH_COMPONENT_PATTERN.fullmatch(item) for item in components):
            raise ValueError(f"unsupported scalar path: {path!r}")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"expected value for {path!r} must be finite")
        if not isinstance(value, (str, int, float, bool)) and value is not None:
            raise TypeError(f"expected value for {path!r} is not a scalar")


def _scan_mapping_scalars(
    text: str,
) -> tuple[dict[str, list[_Occurrence]], list[dict[str, Any]]]:
    occurrences: dict[str, list[_Occurrence]] = defaultdict(list)
    syntax_errors: list[dict[str, Any]] = []
    stack: list[tuple[int, str]] = []
    for line_number, original_line in enumerate(text.splitlines(), start=1):
        line = original_line.removeprefix("\ufeff") if line_number == 1 else original_line
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        leading = line[: len(line) - len(line.lstrip(" \t"))]
        if "\t" in leading:
            syntax_errors.append(
                {
                    "code": "invalid_yaml_syntax",
                    "path": "$",
                    "line_numbers": [line_number],
                    "detail": "tab indentation is not accepted",
                }
            )
            continue
        indentation = len(leading)
        content = line[indentation:]
        if content.startswith("-"):
            continue
        match = _KEY_PATTERN.fullmatch(content)
        if match is None:
            continue
        key = match.group(1)
        raw_value = match.group(2) or ""
        try:
            raw_value = _strip_inline_comment(raw_value)
        except _ScalarParseError as exc:
            syntax_errors.append(
                {
                    "code": "invalid_yaml_syntax",
                    "path": "$",
                    "line_numbers": [line_number],
                    "detail": str(exc),
                }
            )
        while stack and stack[-1][0] >= indentation:
            stack.pop()
        path = ".".join([item[1] for item in stack] + [key])
        occurrences[path].append(_Occurrence(line_number, raw_value))
        if not raw_value:
            stack.append((indentation, key))
    return dict(occurrences), syntax_errors


def _unreadable_audit(
    expected: Mapping[str, Scalar],
    source: str,
    error: BaseException,
) -> dict[str, Any]:
    return {
        "passed": False,
        "scope": "REQUIRED_MAPPING_SCALARS_ONLY",
        "complete_yaml_validation": False,
        "source": source,
        "required_path_count": len(expected),
        "matched_path_count": 0,
        "bindings": [],
        "mismatches": [
            {
                "code": "contract_unreadable",
                "path": "$",
                "line_numbers": [],
                "detail": f"contract could not be read ({type(error).__name__})",
            }
        ],
    }


def audit_contract_scalars(
    contract_path: str | Path,
    expected: Mapping[str, Scalar],
    *,
    source: str = URBAN_JUNCTION_CONTRACT_SOURCE,
) -> dict[str, Any]:
    """Compare required dotted YAML scalar paths with frozen runtime values.

    Values are compared with exact scalar type and value equality.  In
    particular, a quoted number is not accepted as an integer or float.
    """

    _validate_expected(expected)
    path = Path(contract_path)
    try:
        text = path.read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeError) as exc:
        return _unreadable_audit(expected, source, exc)

    occurrences, mismatches = _scan_mapping_scalars(text)
    relevant_prefixes: dict[str, list[str]] = defaultdict(list)
    for required_path in expected:
        components = required_path.split(".")
        for length in range(1, len(components) + 1):
            relevant_prefixes[".".join(components[:length])].append(required_path)
    duplicated_prefixes: set[str] = set()
    for prefix, affected_paths in sorted(relevant_prefixes.items()):
        found = occurrences.get(prefix, [])
        if len(found) > 1:
            duplicated_prefixes.add(prefix)
            mismatches.append(
                {
                    "code": "duplicate_path",
                    "path": prefix,
                    "line_numbers": [item.line for item in found],
                    "occurrences": len(found),
                    "affected_paths": sorted(set(affected_paths)),
                    "detail": "required path or ancestor occurs more than once",
                }
            )

    bindings: list[dict[str, Any]] = []
    for required_path, expected_value in sorted(expected.items()):
        found = occurrences.get(required_path, [])
        components = required_path.split(".")
        prefixes = {
            ".".join(components[:length])
            for length in range(1, len(components) + 1)
        }
        ambiguous = bool(prefixes.intersection(duplicated_prefixes))
        binding: dict[str, Any] = {
            "path": required_path,
            "expected": expected_value,
            "expected_type": _scalar_type(expected_value),
            "observed": None,
            "observed_type": "missing",
            "line_numbers": [item.line for item in found],
            "matched": False,
        }
        if not found:
            mismatches.append(
                {
                    "code": "missing_path",
                    "path": required_path,
                    "line_numbers": [],
                    "expected": expected_value,
                    "expected_type": _scalar_type(expected_value),
                    "detail": "required scalar path is absent",
                }
            )
            bindings.append(binding)
            continue
        if len(found) > 1:
            binding["observed_type"] = "duplicate"
            bindings.append(binding)
            continue
        occurrence = found[0]
        try:
            observed = _parse_scalar(occurrence.raw_value)
        except _ScalarParseError as exc:
            binding["observed_type"] = "invalid"
            mismatches.append(
                {
                    "code": "invalid_scalar",
                    "path": required_path,
                    "line_numbers": [occurrence.line],
                    "expected": expected_value,
                    "expected_type": _scalar_type(expected_value),
                    "detail": str(exc),
                }
            )
            bindings.append(binding)
            continue
        observed_type = _scalar_type(observed)
        expected_type = _scalar_type(expected_value)
        binding["observed"] = observed
        binding["observed_type"] = observed_type
        type_matches = observed_type == expected_type
        value_matches = type_matches and observed == expected_value
        binding["matched"] = value_matches and not ambiguous
        if not type_matches:
            mismatches.append(
                {
                    "code": "scalar_type_mismatch",
                    "path": required_path,
                    "line_numbers": [occurrence.line],
                    "expected": expected_value,
                    "expected_type": expected_type,
                    "observed": observed,
                    "observed_type": observed_type,
                    "detail": "observed scalar type differs from runtime type",
                }
            )
        elif not value_matches:
            mismatches.append(
                {
                    "code": "scalar_value_mismatch",
                    "path": required_path,
                    "line_numbers": [occurrence.line],
                    "expected": expected_value,
                    "expected_type": expected_type,
                    "observed": observed,
                    "observed_type": observed_type,
                    "detail": "observed scalar value differs from runtime value",
                }
            )
        bindings.append(binding)

    matched_count = sum(bool(item["matched"]) for item in bindings)
    return {
        "passed": not mismatches and matched_count == len(expected),
        "scope": "REQUIRED_MAPPING_SCALARS_ONLY",
        "complete_yaml_validation": False,
        "source": source,
        "required_path_count": len(expected),
        "matched_path_count": matched_count,
        "bindings": bindings,
        "mismatches": mismatches,
    }
