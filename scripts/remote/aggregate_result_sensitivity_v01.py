"""Aggregate R0/R1/R2 cross-machine result-sensitivity evidence."""

from __future__ import annotations

import argparse
import math
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote.collect_compute_environment_v01 import (
        _validate_contract as validate_runtime_contract,
    )
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_file,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from scripts.remote.verify_compute_environment_v01 import verify_pair_artifact
else:  # pragma: no cover - exercised by direct CLI smoke tests
    from collect_compute_environment_v01 import (
        _validate_contract as validate_runtime_contract,
    )
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_file,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from verify_compute_environment_v01 import verify_pair_artifact


DEFAULT_SENSITIVITY_CONTRACT = Path("configs/environments/result_sensitivity_contract_v0.1.json")
DEFAULT_RUNTIME_CONTRACT = Path("configs/environments/compute_runtime_contract_v0.1.json")
OBSERVATION_KEYS = {
    "artifact_sha256",
    "budget_sha256",
    "environment_id",
    "method",
    "metric_id",
    "pair_id",
    "repeat_index",
    "scenario_id",
    "scientific_input_sha256",
    "scientific_replicate_id",
    "seed_assignment_sha256",
    "stage",
    "value_hex",
}


def validate_sensitivity_contract(contract: dict[str, Any]) -> None:
    require_exact_keys(
        contract,
        {
            "contract_id",
            "environment_pair_schema_version",
            "input_schema_version",
            "metric_numeric_encoding",
            "output_schema_version",
            "runtime_classifications",
            "schema_version",
            "seed_is_not_a_scientific_replicate",
            "stages",
            "tolerance_prespecification",
        },
        name="result sensitivity contract",
    )
    if contract["schema_version"] != "RESULT_SENSITIVITY_CONTRACT-v0.1":
        raise ComputeAuditError("unsupported result sensitivity contract")
    if contract["metric_numeric_encoding"] != "PYTHON_BINARY64_HEX":
        raise ComputeAuditError("result metric encoding differs from v0.1")
    if contract["seed_is_not_a_scientific_replicate"] is not True:
        raise ComputeAuditError("seed/scientific-replicate distinction must remain true")
    stages = require_exact_keys(contract["stages"], {"R0", "R1", "R2"}, name="stages")
    require_exact_keys(
        stages["R0"],
        {"description", "minimum_identical_repeats", "supported_comparisons"},
        name="R0 contract",
    )
    require_exact_keys(
        stages["R1"],
        {"description", "minimum_paired_cases", "required_methods"},
        name="R1 contract",
    )
    require_exact_keys(
        stages["R2"],
        {
            "description",
            "require_advantage_direction_invariance",
            "require_pair_set_identity",
        },
        name="R2 contract",
    )
    if (
        require_int(
            stages["R0"]["minimum_identical_repeats"],
            name="R0 repeat minimum",
            minimum=3,
        )
        != 3
    ):
        raise ComputeAuditError("R0 v0.1 requires exactly the fixed minimum of three")
    if (
        require_int(
            stages["R1"]["minimum_paired_cases"],
            name="R1 pair minimum",
            minimum=3,
        )
        < 3
    ):
        raise ComputeAuditError("R1 needs at least three scientific pairs")
    if stages["R1"]["required_methods"] != ["CANDIDATE", "STRONGEST_BASELINE"]:
        raise ComputeAuditError("R1 method set differs from v0.1")
    if stages["R0"]["supported_comparisons"] != [
        "ARTIFACT_BITWISE",
        "NUMERIC_EQUIVALENCE",
    ]:
        raise ComputeAuditError("R0 comparison modes differ from v0.1")
    tolerance = require_exact_keys(
        contract["tolerance_prespecification"],
        {
            "allowed_bases",
            "frozen_before_observation_required",
            "metric_machine_shift_absolute_tolerance_required",
            "relative_advantage_magnitude_tolerance_required",
        },
        name="tolerance prespecification",
    )
    if tolerance["allowed_bases"] != [
        "MEASUREMENT_RESOLUTION",
        "PRESPECIFIED_MINIMUM_PRACTICALLY_IMPORTANT_DIFFERENCE",
    ] or any(tolerance[name] is not True for name in tolerance if name != "allowed_bases"):
        raise ComputeAuditError("tolerance prespecification differs from v0.1")


def _reject_decimal_floats(value: object, *, path: str = "input") -> None:
    if type(value) is float:
        raise ComputeAuditError(f"{path} contains a JSON float; binary64 hex is required")
    if type(value) is dict:
        for key, item in value.items():
            _reject_decimal_floats(item, path=f"{path}.{key}")
    elif type(value) is list:
        for index, item in enumerate(value):
            _reject_decimal_floats(item, path=f"{path}[{index}]")


def _validate_metric_contracts(value: object) -> dict[str, dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("metric contracts must be a non-empty list")
    result: dict[str, dict[str, Any]] = {}
    metric_ids: list[str] = []
    for index, item in enumerate(value):
        metric = require_exact_keys(
            item,
            {
                "direction",
                "metric_id",
                "practical_equivalence_margin_hex",
                "r0_comparison",
                "r0_absolute_tolerance_hex",
                "r0_relative_tolerance_hex",
                "r2_advantage_absolute_tolerance_hex",
                "r2_advantage_relative_tolerance_hex",
                "r2_metric_machine_shift_absolute_tolerance_hex",
                "tolerance_basis",
                "tolerance_frozen_before_observation",
                "tolerance_source_id",
            },
            name=f"metric contract {index}",
        )
        metric_id = require_identifier(metric["metric_id"], name="metric id")
        if metric["direction"] not in {"HIGHER_IS_BETTER", "LOWER_IS_BETTER"}:
            raise ComputeAuditError("metric direction is unknown")
        if metric["r0_comparison"] not in {"ARTIFACT_BITWISE", "NUMERIC_EQUIVALENCE"}:
            raise ComputeAuditError("R0 comparison mode is unknown")
        if metric["tolerance_basis"] not in {
            "MEASUREMENT_RESOLUTION",
            "PRESPECIFIED_MINIMUM_PRACTICALLY_IMPORTANT_DIFFERENCE",
        }:
            raise ComputeAuditError("metric tolerance basis is unknown")
        if metric["tolerance_frozen_before_observation"] is not True:
            raise ComputeAuditError("metric tolerances were not prespecified")
        require_identifier(metric["tolerance_source_id"], name="tolerance source id")
        for field in (
            "practical_equivalence_margin_hex",
            "r0_absolute_tolerance_hex",
            "r0_relative_tolerance_hex",
            "r2_advantage_absolute_tolerance_hex",
            "r2_advantage_relative_tolerance_hex",
            "r2_metric_machine_shift_absolute_tolerance_hex",
        ):
            require_hex_float(metric[field], name=f"{metric_id}.{field}", non_negative=True)
        if metric["r0_comparison"] == "ARTIFACT_BITWISE" and any(
            require_hex_float(metric[field], name=f"{metric_id}.{field}") != 0.0
            for field in ("r0_absolute_tolerance_hex", "r0_relative_tolerance_hex")
        ):
            raise ComputeAuditError("bitwise R0 comparison must have zero numeric tolerance")
        if metric_id in result:
            raise ComputeAuditError("duplicate metric contract")
        result[metric_id] = metric
        metric_ids.append(metric_id)
    if metric_ids != sorted(metric_ids):
        raise ComputeAuditError("metric contracts must be sorted by metric id")
    return result


def _validate_observations(
    value: object,
    *,
    environments: Mapping[str, dict[str, Any]],
    metrics: Mapping[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("observations must be a non-empty list")
    result: list[dict[str, Any]] = []
    seen: set[bytes] = set()
    for index, item in enumerate(value):
        record = require_exact_keys(item, OBSERVATION_KEYS, name=f"observation {index}")
        if record["stage"] not in {"R0", "R1"}:
            raise ComputeAuditError("observation stage must be R0 or R1")
        if record["method"] not in {"CANDIDATE", "STRONGEST_BASELINE"}:
            raise ComputeAuditError("observation method is unknown")
        for field in (
            "environment_id",
            "metric_id",
            "pair_id",
            "scenario_id",
            "scientific_replicate_id",
        ):
            require_identifier(record[field], name=f"observation {field}")
        if record["environment_id"] not in environments:
            raise ComputeAuditError("observation names an unknown environment")
        if record["metric_id"] not in metrics:
            raise ComputeAuditError("observation names an unknown metric")
        for field in ("budget_sha256", "scientific_input_sha256", "seed_assignment_sha256"):
            require_sha256(record[field], name=f"observation {field}")
        require_sha256(record["artifact_sha256"], name="observation artifact hash")
        require_int(record["repeat_index"], name="observation repeat index", minimum=0)
        require_hex_float(record["value_hex"], name="observation value")
        raw = canonical_json_bytes(record)
        if raw in seen:
            raise ComputeAuditError("duplicate observation")
        seen.add(raw)
        result.append(record)
    return result


def _validate_r2_pairs(
    value: object, environments: Mapping[str, dict[str, Any]]
) -> list[dict[str, str]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("at least one R2 environment pair is required")
    pairs: list[dict[str, str]] = []
    ids: list[str] = []
    seen_hosts: set[tuple[str, str]] = set()
    for index, item in enumerate(value):
        pair = require_exact_keys(
            item, {"environment_a", "environment_b", "pair_id"}, name=f"R2 pair {index}"
        )
        pair_id = require_identifier(pair["pair_id"], name="R2 pair id")
        environment_a = require_identifier(pair["environment_a"], name="R2 environment A")
        environment_b = require_identifier(pair["environment_b"], name="R2 environment B")
        if environment_a not in environments or environment_b not in environments:
            raise ComputeAuditError("R2 pair names an unknown environment")
        if environment_a >= environment_b:
            raise ComputeAuditError("R2 environments must be distinct and lexically ordered")
        if (
            environments[environment_a]["host_identifier_sha256"]
            == environments[environment_b]["host_identifier_sha256"]
        ):
            raise ComputeAuditError("R2 requires receipts from two distinct host identities")
        host_pair = (environment_a, environment_b)
        if host_pair in seen_hosts:
            raise ComputeAuditError("duplicate R2 environment pair")
        seen_hosts.add(host_pair)
        ids.append(pair_id)
        pairs.append(dict(pair))
    if ids != sorted(set(ids)):
        raise ComputeAuditError("R2 pair ids must be sorted and unique")
    return pairs


def _runtime_classification(
    first: dict[str, Any], second: dict[str, Any], runtime_contract: dict[str, Any]
) -> tuple[str, list[str]]:
    rules = runtime_contract["runtime_sensitivity_rules"]
    mismatches = sorted(
        path
        for path in (
            rules["full_runtime_fields"]
            + rules["software_runtime_fields"]
            + rules["hardware_fields"]
        )
        if first["comparison_values"][path] != second["comparison_values"][path]
    )
    if any(path in mismatches for path in rules["full_runtime_fields"]):
        return "FULL_RUNTIME_SENSITIVITY", mismatches
    if any(path in mismatches for path in rules["software_runtime_fields"]):
        return "SOFTWARE_RUNTIME_SENSITIVITY", mismatches
    if any(path in mismatches for path in rules["hardware_fields"]):
        return "HARDWARE_SENSITIVITY", mismatches
    return "IDENTICAL_STABLE_IDENTITY", mismatches


def _tolerance(absolute: float, relative: float, first: float, second: float) -> float:
    return absolute + relative * max(abs(first), abs(second))


def _r0_key(record: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        record["environment_id"],
        record["metric_id"],
        record["method"],
        record["pair_id"],
        record["scenario_id"],
        record["scientific_replicate_id"],
        record["seed_assignment_sha256"],
        record["scientific_input_sha256"],
        record["budget_sha256"],
    )


def _r1_key(record: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        record["environment_id"],
        record["metric_id"],
        record["pair_id"],
        record["scenario_id"],
        record["scientific_replicate_id"],
        record["seed_assignment_sha256"],
        record["scientific_input_sha256"],
        record["budget_sha256"],
    )


def _cross_key(key: tuple[Any, ...]) -> tuple[Any, ...]:
    return key[1:]


def _advantage(candidate: float, baseline: float, direction: str) -> float:
    return candidate - baseline if direction == "HIGHER_IS_BETTER" else baseline - candidate


def _evaluate_r0(
    observations: Iterable[dict[str, Any]],
    metrics: Mapping[str, dict[str, Any]],
    environment_ids: Iterable[str],
    minimum_repeats: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for record in observations:
        if record["stage"] == "R0":
            groups[_r0_key(record)].append(record)
    rows: list[dict[str, Any]] = []
    reasons: list[str] = []
    for environment_id in sorted(environment_ids):
        for metric_id in sorted(metrics):
            matching = [
                group for key, group in groups.items() if key[:2] == (environment_id, metric_id)
            ]
            if not matching:
                reasons.append(f"R0_MISSING:{environment_id}:{metric_id}")
                continue
            metric = metrics[metric_id]
            abs_tol = float.fromhex(metric["r0_absolute_tolerance_hex"])
            rel_tol = float.fromhex(metric["r0_relative_tolerance_hex"])
            for group in matching:
                repeat_indices = sorted(record["repeat_index"] for record in group)
                values = [float.fromhex(record["value_hex"]) for record in group]
                consecutive_indices = repeat_indices == list(range(len(group)))
                sufficient = consecutive_indices and len(group) >= minimum_repeats
                spread = max(values) - min(values)
                allowed = abs_tol + rel_tol * max(abs(value) for value in values)
                artifact_identity = len({record["artifact_sha256"] for record in group}) == 1
                numeric_pass = spread <= allowed
                comparison_pass = (
                    artifact_identity
                    if metric["r0_comparison"] == "ARTIFACT_BITWISE"
                    else numeric_pass
                )
                passed = sufficient and comparison_pass
                if not sufficient:
                    reasons.append(f"R0_REPEAT_SET_INVALID:{environment_id}:{metric_id}")
                if (
                    sufficient
                    and metric["r0_comparison"] == "ARTIFACT_BITWISE"
                    and not artifact_identity
                ):
                    reasons.append(f"R0_ARTIFACT_MISMATCH:{environment_id}:{metric_id}")
                if (
                    sufficient
                    and metric["r0_comparison"] == "NUMERIC_EQUIVALENCE"
                    and not numeric_pass
                ):
                    reasons.append(f"R0_TOLERANCE_EXCEEDED:{environment_id}:{metric_id}")
                rows.append(
                    {
                        "artifact_identity": artifact_identity,
                        "comparison": metric["r0_comparison"],
                        "environment_id": environment_id,
                        "metric_id": metric_id,
                        "observed_spread_hex": spread.hex(),
                        "passed": passed,
                        "repeat_count": len(group),
                        "tolerance_hex": allowed.hex(),
                    }
                )
    rows.sort(key=lambda row: (row["environment_id"], row["metric_id"], row["repeat_count"]))
    return rows, sorted(set(reasons))


def _evaluate_r1(
    observations: Iterable[dict[str, Any]],
    metrics: Mapping[str, dict[str, Any]],
    environment_ids: Iterable[str],
    minimum_pairs: int,
) -> tuple[
    list[dict[str, Any]],
    dict[tuple[Any, ...], float],
    dict[tuple[Any, ...], dict[str, float]],
    list[str],
]:
    grouped: dict[tuple[Any, ...], dict[str, dict[str, Any]]] = defaultdict(dict)
    reasons: list[str] = []
    for record in observations:
        if record["stage"] != "R1":
            continue
        if record["repeat_index"] != 0:
            reasons.append("R1_REPEAT_INDEX_MUST_BE_ZERO")
        key = _r1_key(record)
        method = record["method"]
        if method in grouped[key]:
            reasons.append(f"R1_DUPLICATE_METHOD:{record['environment_id']}:{record['pair_id']}")
        grouped[key][method] = record
    advantages: dict[tuple[Any, ...], float] = {}
    method_values: dict[tuple[Any, ...], dict[str, float]] = {}
    rows: list[dict[str, Any]] = []
    for key, methods in grouped.items():
        if set(methods) != {"CANDIDATE", "STRONGEST_BASELINE"}:
            reasons.append(f"R1_INCOMPLETE_PAIR:{key[0]}:{key[2]}")
            continue
        candidate = float.fromhex(methods["CANDIDATE"]["value_hex"])
        baseline = float.fromhex(methods["STRONGEST_BASELINE"]["value_hex"])
        advantages[key] = _advantage(candidate, baseline, metrics[key[1]]["direction"])
        method_values[key] = {
            "CANDIDATE": candidate,
            "STRONGEST_BASELINE": baseline,
        }
    for environment_id in sorted(environment_ids):
        for metric_id in sorted(metrics):
            values = [
                advantage
                for key, advantage in advantages.items()
                if key[:2] == (environment_id, metric_id)
            ]
            paired_case_ids = {
                key[2] for key in advantages if key[:2] == (environment_id, metric_id)
            }
            sufficient = len(paired_case_ids) >= minimum_pairs
            if not sufficient:
                reasons.append(f"R1_INSUFFICIENT_PAIRED_CASES:{environment_id}:{metric_id}")
            mean = math.fsum(values) / len(values) if values else None
            rows.append(
                {
                    "environment_id": environment_id,
                    "mean_relative_advantage_hex": None if mean is None else mean.hex(),
                    "metric_id": metric_id,
                    "paired_effect_count": len(values),
                    "passed": sufficient and bool(values),
                    "paired_case_count": len(paired_case_ids),
                }
            )
    return rows, advantages, method_values, sorted(set(reasons))


def _sign_outside_margin(value: float, margin: float) -> int:
    if value > margin:
        return 1
    if value < -margin:
        return -1
    return 0


def _evaluate_r2(
    *,
    pairs: Iterable[dict[str, str]],
    environments: Mapping[str, dict[str, Any]],
    advantages: Mapping[tuple[Any, ...], float],
    method_values: Mapping[tuple[Any, ...], Mapping[str, float]],
    metrics: Mapping[str, dict[str, Any]],
    runtime_contract: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    reasons: list[str] = []
    by_environment: dict[str, dict[tuple[Any, ...], float]] = defaultdict(dict)
    values_by_environment: dict[str, dict[tuple[Any, ...], Mapping[str, float]]] = defaultdict(dict)
    for key, value in advantages.items():
        by_environment[key[0]][_cross_key(key)] = value
        values_by_environment[key[0]][_cross_key(key)] = method_values[key]
    for pair in pairs:
        left_id = pair["environment_a"]
        right_id = pair["environment_b"]
        left = by_environment[left_id]
        right = by_environment[right_id]
        classification, mismatch_fields = _runtime_classification(
            environments[left_id], environments[right_id], runtime_contract
        )
        for metric_id, metric in sorted(metrics.items()):
            left_keys = {key for key in left if key[0] == metric_id}
            right_keys = {key for key in right if key[0] == metric_id}
            pair_set_identical = left_keys == right_keys and bool(left_keys)
            if not pair_set_identical:
                reasons.append(f"R2_PAIR_SET_MISMATCH:{pair['pair_id']}:{metric_id}")
            shared = sorted(left_keys & right_keys)
            margin = float.fromhex(metric["practical_equivalence_margin_hex"])
            abs_tol = float.fromhex(metric["r2_advantage_absolute_tolerance_hex"])
            rel_tol = float.fromhex(metric["r2_advantage_relative_tolerance_hex"])
            direction_invariant = True
            tolerance_pass = True
            machine_shift_pass = True
            max_delta = 0.0
            max_machine_shift = 0.0
            worst_case_key: tuple[Any, ...] | None = None
            worst_case_tolerance = 0.0
            worst_shift_key: tuple[Any, ...] | None = None
            worst_shift_method: str | None = None
            left_advantages: list[float] = []
            right_advantages: list[float] = []
            machine_shift_tolerance = float.fromhex(
                metric["r2_metric_machine_shift_absolute_tolerance_hex"]
            )
            for key in shared:
                first = left[key]
                second = right[key]
                left_advantages.append(first)
                right_advantages.append(second)
                delta = abs(first - second)
                allowed = _tolerance(abs_tol, rel_tol, first, second)
                if delta >= max_delta:
                    max_delta = delta
                    worst_case_key = key
                    worst_case_tolerance = allowed
                first_sign = _sign_outside_margin(first, margin)
                second_sign = _sign_outside_margin(second, margin)
                if first_sign and second_sign and first_sign != second_sign:
                    direction_invariant = False
                if delta > allowed:
                    tolerance_pass = False
                first_methods = values_by_environment[left_id][key]
                second_methods = values_by_environment[right_id][key]
                for method in ("CANDIDATE", "STRONGEST_BASELINE"):
                    shift = abs(first_methods[method] - second_methods[method])
                    if shift >= max_machine_shift:
                        max_machine_shift = shift
                        worst_shift_key = key
                        worst_shift_method = method
                    if shift > machine_shift_tolerance:
                        machine_shift_pass = False
            if not direction_invariant:
                reasons.append(f"R2_DIRECTION_CHANGED:{pair['pair_id']}:{metric_id}")
            if not tolerance_pass:
                reasons.append(f"R2_TOLERANCE_EXCEEDED:{pair['pair_id']}:{metric_id}")
            if not machine_shift_pass:
                reasons.append(f"R2_METRIC_SHIFT_EXCEEDED:{pair['pair_id']}:{metric_id}")
            passed = (
                pair_set_identical and direction_invariant and tolerance_pass and machine_shift_pass
            )
            left_mean = (
                math.fsum(left_advantages) / len(left_advantages) if left_advantages else None
            )
            right_mean = (
                math.fsum(right_advantages) / len(right_advantages) if right_advantages else None
            )
            rows.append(
                {
                    "advantage_direction_invariant": direction_invariant,
                    "environment_a_mean_advantage_hex": (
                        None if left_mean is None else left_mean.hex()
                    ),
                    "environment_b_mean_advantage_hex": (
                        None if right_mean is None else right_mean.hex()
                    ),
                    "environment_pair_id": pair["pair_id"],
                    "matched_pair_count": len(shared),
                    "max_advantage_delta_hex": max_delta.hex(),
                    "max_metric_machine_shift_hex": max_machine_shift.hex(),
                    "metric_machine_shift_tolerance_hex": machine_shift_tolerance.hex(),
                    "metric_id": metric_id,
                    "pair_set_identical": pair_set_identical,
                    "paired_mean_advantage_delta_hex": (
                        None
                        if left_mean is None or right_mean is None
                        else abs(left_mean - right_mean).hex()
                    ),
                    "passed": passed,
                    "runtime_classification": classification,
                    "runtime_mismatch_fields": mismatch_fields,
                    "within_metric_machine_shift_tolerance": machine_shift_pass,
                    "within_prespecified_tolerance": tolerance_pass,
                    "worst_advantage_case_tolerance_hex": worst_case_tolerance.hex(),
                    "worst_case_paired_case_id": (
                        None if worst_case_key is None else worst_case_key[1]
                    ),
                    "worst_metric_shift_case_id": (
                        None if worst_shift_key is None else worst_shift_key[1]
                    ),
                    "worst_metric_shift_method": worst_shift_method,
                }
            )
    return rows, sorted(set(reasons))


def aggregate(
    *,
    input_payload: dict[str, Any],
    sensitivity_contract: dict[str, Any],
    sensitivity_contract_raw: bytes,
    runtime_contract: dict[str, Any],
    runtime_contract_raw: bytes,
    environments: Mapping[str, dict[str, Any]],
) -> dict[str, Any]:
    validate_sensitivity_contract(sensitivity_contract)
    validate_runtime_contract(runtime_contract)
    _reject_decimal_floats(input_payload)
    require_exact_keys(
        input_payload,
        {
            "analysis_id",
            "metric_contracts",
            "observations",
            "r2_environment_pairs",
            "runtime_contract_sha256",
            "schema_version",
            "sensitivity_contract_sha256",
        },
        name="result sensitivity input",
    )
    if input_payload["schema_version"] != sensitivity_contract["input_schema_version"]:
        raise ComputeAuditError("result sensitivity input schema differs")
    analysis_id = require_identifier(input_payload["analysis_id"], name="analysis id")
    if input_payload["sensitivity_contract_sha256"] != sha256_bytes(sensitivity_contract_raw):
        raise ComputeAuditError("input binds a different sensitivity contract")
    if input_payload["runtime_contract_sha256"] != sha256_bytes(runtime_contract_raw):
        raise ComputeAuditError("input binds a different runtime contract")
    if not environments:
        raise ComputeAuditError("no verified environment pairs were supplied")
    for environment_id, environment in environments.items():
        require_identifier(environment_id, name="environment id")
        if not environment["eligible"]:
            raise ComputeAuditError("ineligible ENV_PRE/ENV_POST pair supplied")
    metrics = _validate_metric_contracts(input_payload["metric_contracts"])
    observations = _validate_observations(
        input_payload["observations"], environments=environments, metrics=metrics
    )
    r2_pairs = _validate_r2_pairs(input_payload["r2_environment_pairs"], environments)
    stages = sensitivity_contract["stages"]
    r0_rows, r0_reasons = _evaluate_r0(
        observations,
        metrics,
        environments,
        stages["R0"]["minimum_identical_repeats"],
    )
    r1_rows, advantages, method_values, r1_reasons = _evaluate_r1(
        observations,
        metrics,
        environments,
        stages["R1"]["minimum_paired_cases"],
    )
    r2_rows, r2_reasons = _evaluate_r2(
        pairs=r2_pairs,
        environments=environments,
        advantages=advantages,
        method_values=method_values,
        metrics=metrics,
        runtime_contract=runtime_contract,
    )
    reasons = sorted(set(r0_reasons + r1_reasons + r2_reasons))
    report: dict[str, Any] = {
        "analysis_id": analysis_id,
        "environment_pair_sha256": {
            environment_id: environments[environment_id]["pair_sha256"]
            for environment_id in sorted(environments)
        },
        "overall_sensitivity_pass": not reasons,
        "r0_same_machine_repeatability": r0_rows,
        "r1_same_machine_paired_comparison": r1_rows,
        "r2_cross_machine_relative_advantage": r2_rows,
        "reason_codes": reasons,
        "runtime_contract_sha256": sha256_bytes(runtime_contract_raw),
        "schema_version": sensitivity_contract["output_schema_version"],
        "seed_is_not_a_scientific_replicate": True,
        "sensitivity_contract_sha256": sha256_bytes(sensitivity_contract_raw),
    }
    report["report_sha256"] = sha256_value(report)
    return report


def _environment_arg(value: str) -> tuple[str, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("environment must be ID=PATH")
    environment_id, path = value.split("=", 1)
    try:
        require_identifier(environment_id, name="environment id")
    except ComputeAuditError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    return environment_id, Path(path)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--sensitivity-contract", type=Path, default=DEFAULT_SENSITIVITY_CONTRACT)
    parser.add_argument("--runtime-contract", type=Path, default=DEFAULT_RUNTIME_CONTRACT)
    parser.add_argument("--environment", type=_environment_arg, action="append", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    sensitivity, sensitivity_raw = load_json_file(
        args.sensitivity_contract,
        name="result sensitivity contract",
        require_canonical=False,
    )
    runtime, runtime_raw = load_json_file(
        args.runtime_contract, name="compute runtime contract", require_canonical=False
    )
    input_payload, _ = load_json_file(
        args.input, name="result sensitivity input", require_canonical=True
    )
    environments: dict[str, dict[str, Any]] = {}
    for environment_id, path in args.environment:
        if environment_id in environments:
            raise ComputeAuditError("duplicate environment id")
        environments[environment_id] = verify_pair_artifact(
            path.read_bytes(), contract=runtime, contract_raw=runtime_raw
        )
    report = aggregate(
        input_payload=input_payload,
        sensitivity_contract=sensitivity,
        sensitivity_contract_raw=sensitivity_raw,
        runtime_contract=runtime,
        runtime_contract_raw=runtime_raw,
        environments=environments,
    )
    raw = canonical_json_bytes(report)
    if args.output is None:
        sys.stdout.buffer.write(raw)
    else:
        write_exclusive(args.output, raw)
        sys.stdout.write(f"{report['report_sha256']}\n")
    return 0 if report["overall_sensitivity_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
