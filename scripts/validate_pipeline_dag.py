"""Fail-closed static validation for the frozen research pipeline DAG.

The validator is intentionally independent of runtime gate decisions.  It
checks whether the declared graph makes bypassing a prerequisite possible.
Results are always emitted as JSON; ``--strict`` turns any finding (including
parse/schema failures) into a non-zero process exit.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DAG = ROOT / "configs" / "governance" / "pipeline_dag.yaml"
FLAGSHIP_REQUIRED_GATES = frozenset({"GP5", "G11", "G12", "G13"})


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """Machine-readable configuration defect."""

    code: str
    message: str
    stage_id: str | None = None
    gate: str | None = None


def _load_yaml(path: Path) -> Any:
    """Load YAML using PyYAML first and ruamel.yaml as a fallback."""

    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        try:
            from ruamel.yaml import YAML  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError("neither PyYAML nor ruamel.yaml is installed") from exc
        parser = YAML(typ="safe")
        with path.open("r", encoding="utf-8") as stream:
            return parser.load(stream)
    with path.open("r", encoding="utf-8") as stream:
        return yaml.safe_load(stream)


def _issue(
    issues: list[ValidationIssue],
    code: str,
    message: str,
    *,
    stage_id: str | None = None,
    gate: str | None = None,
) -> None:
    issues.append(ValidationIssue(code=code, message=message, stage_id=stage_id, gate=gate))


def _string_list(
    stage: dict[str, Any],
    field: str,
    stage_id: str,
    issues: list[ValidationIssue],
) -> list[str]:
    raw = stage.get(field)
    if not isinstance(raw, list):
        _issue(
            issues,
            "INVALID_STAGE_FIELD",
            f"{field} must be a list of non-empty strings",
            stage_id=stage_id,
        )
        return []
    values: list[str] = []
    seen: set[str] = set()
    for value in raw:
        if not isinstance(value, str) or not value.strip():
            _issue(
                issues,
                "INVALID_STAGE_FIELD",
                f"{field} must contain only non-empty strings",
                stage_id=stage_id,
            )
            continue
        value = value.strip()
        if value in seen:
            _issue(
                issues,
                "DUPLICATE_LIST_VALUE",
                f"{field} repeats {value!r}",
                stage_id=stage_id,
                gate=value if "gate" in field else None,
            )
            continue
        seen.add(value)
        values.append(value)
    return values


def _cycle_issues(
    stage_order: list[str], dependencies: dict[str, list[str]]
) -> list[ValidationIssue]:
    """Find deterministic DFS back-edge cycles without recursing forever."""

    issues: list[ValidationIssue] = []
    colour: dict[str, int] = {stage_id: 0 for stage_id in stage_order}
    stack: list[str] = []
    stack_index: dict[str, int] = {}
    reported: set[tuple[str, ...]] = set()

    def visit(stage_id: str) -> None:
        colour[stage_id] = 1
        stack_index[stage_id] = len(stack)
        stack.append(stage_id)
        for dependency in dependencies.get(stage_id, []):
            if dependency not in colour:
                continue
            if colour[dependency] == 0:
                visit(dependency)
            elif colour[dependency] == 1:
                cycle = tuple(stack[stack_index[dependency] :] + [dependency])
                if cycle not in reported:
                    reported.add(cycle)
                    issues.append(
                        ValidationIssue(
                            code="DAG_CYCLE",
                            message="dependency cycle detected: " + " -> ".join(cycle),
                            stage_id=stage_id,
                        )
                    )
        stack.pop()
        stack_index.pop(stage_id, None)
        colour[stage_id] = 2

    for stage_id in stage_order:
        if colour[stage_id] == 0:
            visit(stage_id)
    return issues


def _transitive_ancestors(
    stage_id: str, dependencies: dict[str, list[str]], known_ids: set[str]
) -> set[str]:
    ancestors: set[str] = set()
    pending = list(dependencies.get(stage_id, []))
    while pending:
        dependency = pending.pop()
        if dependency not in known_ids or dependency in ancestors:
            continue
        ancestors.add(dependency)
        pending.extend(dependencies.get(dependency, []))
    ancestors.discard(stage_id)
    return ancestors


def validate_document(document: Any) -> dict[str, Any]:
    """Validate an already parsed pipeline document and return a JSON-ready result."""

    issues: list[ValidationIssue] = []
    if not isinstance(document, dict):
        _issue(issues, "INVALID_DOCUMENT", "top-level YAML value must be a mapping")
        return _result(issues=issues, stage_count=0, gate_count=0)
    raw_stages = document.get("stages")
    if not isinstance(raw_stages, list):
        _issue(issues, "INVALID_STAGES", "top-level 'stages' must be a list")
        return _result(issues=issues, stage_count=0, gate_count=0)

    stage_order: list[str] = []
    stages: dict[str, dict[str, Any]] = {}
    parsed: dict[str, dict[str, list[str] | str]] = {}
    for index, raw_stage in enumerate(raw_stages):
        if not isinstance(raw_stage, dict):
            _issue(
                issues,
                "INVALID_STAGE",
                f"stage at index {index} must be a mapping",
                stage_id=f"<index:{index}>",
            )
            continue
        raw_id = raw_stage.get("id")
        if not isinstance(raw_id, str) or not raw_id.strip():
            _issue(
                issues,
                "INVALID_STAGE_ID",
                f"stage at index {index} must have a non-empty string id",
                stage_id=f"<index:{index}>",
            )
            continue
        stage_id = raw_id.strip()
        if stage_id in stages:
            _issue(
                issues,
                "DUPLICATE_STAGE_ID",
                f"stage id {stage_id!r} is declared more than once",
                stage_id=stage_id,
            )
            continue
        raw_name = raw_stage.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            _issue(
                issues,
                "INVALID_STAGE_NAME",
                "stage name must be a non-empty string",
                stage_id=stage_id,
            )
            name = ""
        else:
            name = raw_name.strip()
        stages[stage_id] = raw_stage
        stage_order.append(stage_id)
        parsed[stage_id] = {
            "name": name,
            "depends_on": _string_list(raw_stage, "depends_on", stage_id, issues),
            "required_gates_in": _string_list(
                raw_stage, "required_gates_in", stage_id, issues
            ),
            "gates_out": _string_list(raw_stage, "gates_out", stage_id, issues),
        }

    known_ids = set(stages)
    dependencies = {
        stage_id: list(parsed[stage_id]["depends_on"]) for stage_id in stage_order
    }
    for stage_id, dependency_ids in dependencies.items():
        for dependency in dependency_ids:
            if dependency not in known_ids:
                _issue(
                    issues,
                    "UNKNOWN_DEPENDENCY",
                    f"depends_on references unknown stage {dependency!r}",
                    stage_id=stage_id,
                )
            if dependency == stage_id:
                _issue(
                    issues,
                    "SELF_DEPENDENCY",
                    "stage may not depend on itself",
                    stage_id=stage_id,
                )
    issues.extend(_cycle_issues(stage_order, dependencies))

    producers: dict[str, list[str]] = defaultdict(list)
    required_gate_names: set[str] = set()
    for stage_id in stage_order:
        gates_out = list(parsed[stage_id]["gates_out"])
        gates_in = list(parsed[stage_id]["required_gates_in"])
        required_gate_names.update(gates_in)
        for gate in gates_out:
            producers[gate].append(stage_id)
        for gate in sorted(set(gates_out) & set(gates_in)):
            _issue(
                issues,
                "SELF_GATE_REQUIREMENT",
                f"stage requires its own output gate {gate!r}",
                stage_id=stage_id,
                gate=gate,
            )

    all_gate_names = set(producers) | required_gate_names
    for gate in sorted(all_gate_names):
        gate_producers = producers.get(gate, [])
        if not gate_producers:
            _issue(
                issues,
                "MISSING_GATE_PRODUCER",
                f"gate {gate!r} is required but has no producer",
                gate=gate,
            )
        elif len(gate_producers) > 1:
            _issue(
                issues,
                "DUPLICATE_GATE_PRODUCER",
                f"gate {gate!r} has multiple producers: {', '.join(gate_producers)}",
                gate=gate,
            )

    for stage_id in stage_order:
        ancestors = _transitive_ancestors(stage_id, dependencies, known_ids)
        gates_in = list(parsed[stage_id]["required_gates_in"])
        for gate in gates_in:
            gate_producers = producers.get(gate, [])
            if len(gate_producers) == 1 and gate_producers[0] not in ancestors:
                _issue(
                    issues,
                    "GATE_PRODUCER_NOT_ANCESTOR",
                    f"producer {gate_producers[0]!r} of gate {gate!r} is not a "
                    "transitive dependency",
                    stage_id=stage_id,
                    gate=gate,
                )

        name = str(parsed[stage_id]["name"])
        lowered_name = name.casefold()
        if "nature" in lowered_name or "flagship" in lowered_name:
            missing = FLAGSHIP_REQUIRED_GATES - set(gates_in)
            for gate in sorted(missing):
                _issue(
                    issues,
                    "FLAGSHIP_GATE_MISSING",
                    f"Nature/flagship stage must explicitly require gate {gate!r}",
                    stage_id=stage_id,
                    gate=gate,
                )

    return _result(
        issues=issues,
        stage_count=len(stage_order),
        gate_count=len(all_gate_names),
    )


def _result(
    *, issues: list[ValidationIssue], stage_count: int, gate_count: int
) -> dict[str, Any]:
    ordered = sorted(
        issues,
        key=lambda item: (item.code, item.stage_id or "", item.gate or "", item.message),
    )
    return {
        "valid": not ordered,
        "summary": {
            "stage_count": stage_count,
            "gate_count": gate_count,
            "error_count": len(ordered),
        },
        "errors": [asdict(issue) for issue in ordered],
    }


def validate_pipeline_dag(path: str | Path = DEFAULT_DAG) -> dict[str, Any]:
    """Load and validate a pipeline DAG, converting all failures to findings."""

    source = Path(path)
    try:
        document = _load_yaml(source)
        result = validate_document(document)
    except Exception as exc:  # Parsing and I/O failures must be fail-closed.
        result = _result(
            issues=[ValidationIssue(code="LOAD_ERROR", message=f"{type(exc).__name__}: {exc}")],
            stage_count=0,
            gate_count=0,
        )
    result["path"] = str(source.resolve())
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=DEFAULT_DAG,
        help="pipeline DAG YAML (default: configs/governance/pipeline_dag.yaml)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit non-zero when the DAG is invalid",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    result = validate_pipeline_dag(arguments.path)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 1 if arguments.strict and not result["valid"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
