"""Aggregate preregistered cross-machine engineering-QC evidence (v0.2)."""

from __future__ import annotations

import argparse
import copy
import math
import sys
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__:
    from scripts.remote.compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        load_json_file,
        require_bool,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from scripts.remote.derive_registered_seeds_v01 import (
        build_assignment,
    )
    from scripts.remote.derive_registered_seeds_v01 import (
        validate_registry as validate_seed_registry,
    )
else:  # pragma: no cover - direct-path CLI smoke tests
    from compute_audit_common import (
        ComputeAuditError,
        canonical_json_bytes,
        load_json_bytes,
        load_json_file,
        require_bool,
        require_exact_keys,
        require_hex_float,
        require_identifier,
        require_int,
        require_sha256,
        sha256_bytes,
        sha256_value,
        write_exclusive,
    )
    from derive_registered_seeds_v01 import (
        build_assignment,
    )
    from derive_registered_seeds_v01 import (
        validate_registry as validate_seed_registry,
    )


DEFAULT_SENSITIVITY_CONTRACT = Path("configs/environments/result_sensitivity_contract_v0.2.json")
DEFAULT_RUNTIME_CONTRACT = Path("configs/environments/compute_runtime_contract_v0.2.json")
DEFAULT_PREREGISTRY = Path(
    "configs/environments/result_sensitivity_preregistration_registry_v0.2.json"
)
DEFAULT_SEED_REGISTRY = Path("configs/environments/seed_registry_v0.1.json")
EXPECTED_SENSITIVITY_CONTRACT_SHA256 = (
    "5795e8b90056c8738bc1c4fa48c1a21d57c4ac5963a20ba30699e7ba4b339c19"
)
ZERO_SHA256 = "0" * 64
GIT_SHA_RE_LENGTH = 40
OUTCOMES = {"BETTER", "EQUIVALENT", "WORSE"}
METHOD_ROLES = {"CANDIDATE", "STRONGEST_BASELINE"}

EnvironmentVerifier = Callable[..., dict[str, Any]]


def _environment_verifier() -> EnvironmentVerifier:
    """Delay the v0.2 import so this CLI remains inspectable during staged deployment."""

    if __package__:
        from scripts.remote.verify_compute_environment_v02 import verify_pair
    else:  # pragma: no cover - exercised after direct deployment
        from verify_compute_environment_v02 import verify_pair

    return verify_pair


def require_git_commit(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) != GIT_SHA_RE_LENGTH
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ComputeAuditError(f"{name} must be a 40-character lowercase Git commit")
    return value


def _require_text(value: object, *, name: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 1000:
        raise ComputeAuditError(f"{name} must be non-empty bounded text")
    return value


def _utc(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise ComputeAuditError(f"{name} must be an explicit UTC timestamp ending in Z")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not an ISO-8601 UTC timestamp") from exc
    if parsed.tzinfo != UTC or parsed.microsecond:
        raise ComputeAuditError(f"{name} must have whole-second UTC precision")
    if parsed.strftime("%Y-%m-%dT%H:%M:%SZ") != value:
        raise ComputeAuditError(f"{name} is not canonical UTC")
    return parsed


def _receipt_utc(value: object, *, name: str) -> datetime:
    if type(value) is not str:
        raise ComputeAuditError(f"{name} must be a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ComputeAuditError(f"{name} is not an ISO-8601 timestamp") from exc
    if parsed.tzinfo != UTC or parsed.microsecond or parsed.isoformat(timespec="seconds") != value:
        raise ComputeAuditError(f"{name} is not canonical compute-v0.2 UTC")
    return parsed


def _reject_json_floats(value: object, *, path: str) -> None:
    if type(value) is float:
        raise ComputeAuditError(f"{path} contains a JSON float; binary64 hex is required")
    if type(value) is dict:
        for key, item in value.items():
            _reject_json_floats(item, path=f"{path}.{key}")
    elif type(value) is list:
        for index, item in enumerate(value):
            _reject_json_floats(item, path=f"{path}[{index}]")


def _finite(value: float, *, name: str) -> float:
    if not math.isfinite(value):
        raise ComputeAuditError(f"{name} became non-finite during binary64 calculation")
    return value


def validate_sensitivity_contract(contract: dict[str, Any], contract_raw: bytes) -> None:
    if sha256_bytes(contract_raw) != EXPECTED_SENSITIVITY_CONTRACT_SHA256:
        raise ComputeAuditError("result-sensitivity contract differs from authority hash")
    require_exact_keys(
        contract,
        {
            "analysis_plan_schema_version",
            "contract_id",
            "engineering_qc_only",
            "environment_pair_schema_version",
            "environment_result_manifest_schema_version",
            "execution_binding_policy",
            "minimums",
            "observations_schema_version",
            "output_schema_version",
            "preregistration",
            "result_artifact_schema_version",
            "r0_policy",
            "r1_independence_policy",
            "r2_policy",
            "runtime_classifications",
            "schema_version",
            "seed_start_binding_schema_version",
            "statistical_inference_replacement",
            "three_class_outcomes",
            "wall_clock_policy",
            "wall_clock_artifact_schemas",
        },
        name="result-sensitivity contract",
    )
    if contract["schema_version"] != "RESULT_SENSITIVITY_CONTRACT-v0.2":
        raise ComputeAuditError("unsupported result-sensitivity contract")
    if contract["contract_id"] != "urban-traffic-cross-machine-engineering-qc-v0.2":
        raise ComputeAuditError("result-sensitivity contract id differs from authority")
    expected_schema_values = {
        "analysis_plan_schema_version": "RESULT_SENSITIVITY_ANALYSIS_PLAN-v0.2",
        "environment_pair_schema_version": "COMPUTE_ENVIRONMENT_PAIR-v0.2",
        "environment_result_manifest_schema_version": ("ENVIRONMENT_RESULT_ARTIFACT_SET-v0.2"),
        "observations_schema_version": "RESULT_SENSITIVITY_OBSERVATIONS-v0.2",
        "output_schema_version": "RESULT_SENSITIVITY_REPORT-v0.2",
        "result_artifact_schema_version": "NORMALIZED_RESULT_ARTIFACT-v0.2",
        "seed_start_binding_schema_version": "SEED_START_BINDING-v0.2",
    }
    if any(contract[field] != expected for field, expected in expected_schema_values.items()):
        raise ComputeAuditError("result-sensitivity schema authority differs")
    if contract["engineering_qc_only"] is not True:
        raise ComputeAuditError("v0.2 must remain engineering QC")
    if contract["statistical_inference_replacement"] is not False:
        raise ComputeAuditError("engineering QC cannot replace scientific inference")
    if contract["three_class_outcomes"] != ["BETTER", "EQUIVALENT", "WORSE"]:
        raise ComputeAuditError("three-class outcomes differ from v0.2")
    expected_execution_binding = {
        "environment_workload_plan_binding_required": True,
        "method_raw_artifact_required": True,
        "result_process_nonce_binding_required": True,
        "scientific_input_raw_artifact_required": True,
        "seed_start_time_order_required": True,
        "workload_spec_raw_artifact_required": True,
    }
    if (
        require_exact_keys(
            contract["execution_binding_policy"],
            set(expected_execution_binding),
            name="execution-binding policy",
        )
        != expected_execution_binding
    ):
        raise ComputeAuditError("execution-binding policy differs from authority")
    expected_r0_policy = {
        "independent_process_nonce_per_repeat": True,
        "same_budget_across_repeats": True,
        "same_scientific_input_across_repeats": True,
        "same_seed_assignment_across_repeats": True,
    }
    if (
        require_exact_keys(contract["r0_policy"], set(expected_r0_policy), name="R0 policy")
        != expected_r0_policy
    ):
        raise ComputeAuditError("R0 policy differs from authority")
    expected_r1_policy = {
        "distinct_scientific_input_sha256_required": True,
        "distinct_scientific_unit_id_required": True,
        "raw_input_hash_replay_required": True,
    }
    if (
        require_exact_keys(
            contract["r1_independence_policy"],
            set(expected_r1_policy),
            name="R1 independence policy",
        )
        != expected_r1_policy
    ):
        raise ComputeAuditError("R1 independence policy differs from authority")
    expected_r2_policy = {
        "all_nonidentical_classified_environments_are_robustness_checks": True,
        "category_invariance_required": True,
        "equivalent_runtime_requires_identical_stable_identity": True,
    }
    if (
        require_exact_keys(contract["r2_policy"], set(expected_r2_policy), name="R2 policy")
        != expected_r2_policy
    ):
        raise ComputeAuditError("R2 policy differs from authority")
    expected_wall_clock_policy = {
        "actual_duration_matches_monotonic_window": True,
        "actual_duration_matches_plan_within_preregistered_fraction": True,
        "raw_sample_endpoints_equal_execution_window": True,
    }
    if (
        require_exact_keys(
            contract["wall_clock_policy"],
            set(expected_wall_clock_policy),
            name="wall-clock policy",
        )
        != expected_wall_clock_policy
    ):
        raise ComputeAuditError("wall-clock policy differs from authority")
    minimums = require_exact_keys(
        contract["minimums"],
        {
            "r0_repeats_per_cell",
            "r1_independent_scientific_units",
            "wall_clock_qc_samples",
        },
        name="minimums",
    )
    if minimums != {
        "r0_repeats_per_cell": 3,
        "r1_independent_scientific_units": 3,
        "wall_clock_qc_samples": 3,
    }:
        raise ComputeAuditError("result-sensitivity minimums differ from authority")
    preregistration = require_exact_keys(
        contract["preregistration"],
        {
            "commitment_algorithm",
            "external_operator_sha256_mode",
            "formal_git_blob_verification_implemented",
            "registry_relative_path",
            "registry_schema_version",
            "trusted_registry_sha256_source",
        },
        name="preregistration policy",
    )
    if preregistration["commitment_algorithm"] != (
        "SHA256_CANONICAL_JSON_WITH_ZEROED_PREREGISTERED_PLAN_SHA256-v1"
    ):
        raise ComputeAuditError("unknown analysis-plan commitment algorithm")
    if (
        preregistration["external_operator_sha256_mode"] != "DIAGNOSTIC_ONLY"
        or preregistration["formal_git_blob_verification_implemented"] is not False
    ):
        raise ComputeAuditError("v0.2 preregistration admission semantics differ")
    if preregistration["registry_relative_path"] != (
        "configs/environments/result_sensitivity_preregistration_registry_v0.2.json"
    ):
        raise ComputeAuditError("preregistration registry path is not repository controlled")
    if preregistration["trusted_registry_sha256_source"] != (
        "INDEPENDENT_REPOSITORY_PREREGISTRATION_AUDIT_INPUT"
    ):
        raise ComputeAuditError("registry trust root cannot come from analysis inputs")
    require_exact_keys(
        contract["wall_clock_artifact_schemas"],
        {"clock_power", "load_envelope"},
        name="wall-clock schemas",
    )
    if contract["wall_clock_artifact_schemas"] != {
        "clock_power": "CLOCK_POWER_SAMPLES-v0.2",
        "load_envelope": "LOAD_ENVELOPE_SAMPLES-v0.2",
    }:
        raise ComputeAuditError("wall-clock evidence schemas differ from authority")
    if contract["runtime_classifications"] != [
        "FULL_RUNTIME_SENSITIVITY",
        "HARDWARE_SENSITIVITY",
        "IDENTICAL_STABLE_IDENTITY",
        "SOFTWARE_RUNTIME_SENSITIVITY",
        "UNCLASSIFIED_STABLE_IDENTITY_DIFFERENCE",
    ]:
        raise ComputeAuditError("runtime classifications differ from authority")


def analysis_plan_commitment(plan: dict[str, Any]) -> str:
    preimage = copy.deepcopy(plan)
    if "preregistered_plan_sha256" not in preimage:
        raise ComputeAuditError("analysis plan lacks its preregistration commitment")
    preimage["preregistered_plan_sha256"] = ZERO_SHA256
    return sha256_value(preimage)


def _validate_preregistry(
    registry: dict[str, Any],
    *,
    registry_raw: bytes,
    contract: dict[str, Any],
    trusted_registry_sha256: str,
) -> dict[str, dict[str, Any]]:
    require_exact_keys(
        registry,
        {"entries", "policy", "registry_id", "schema_version"},
        name="preregistration registry",
    )
    preregistration = contract["preregistration"]
    if registry["schema_version"] != preregistration["registry_schema_version"]:
        raise ComputeAuditError("preregistration registry schema differs")
    require_sha256(trusted_registry_sha256, name="independent trusted preregistry hash")
    if sha256_bytes(registry_raw) != trusted_registry_sha256:
        raise ComputeAuditError("preregistration registry is not the trusted repository artifact")
    require_identifier(registry["registry_id"], name="preregistration registry id")
    policy = require_exact_keys(
        registry["policy"],
        {
            "analysis_plan_commitment_algorithm",
            "entry_must_precede_first_result",
            "metric_contracts_are_frozen_by_plan_commitment",
            "registry_is_repository_controlled",
        },
        name="preregistration registry policy",
    )
    if policy["analysis_plan_commitment_algorithm"] != preregistration["commitment_algorithm"]:
        raise ComputeAuditError("registry and contract commitment algorithms differ")
    if any(
        policy[name] is not True
        for name in (
            "entry_must_precede_first_result",
            "metric_contracts_are_frozen_by_plan_commitment",
            "registry_is_repository_controlled",
        )
    ):
        raise ComputeAuditError("preregistration safeguards must remain enabled")
    if type(registry["entries"]) is not list:
        raise ComputeAuditError("preregistration entries must be a list")
    entries: dict[str, dict[str, Any]] = {}
    ordered_ids: list[str] = []
    for index, value in enumerate(registry["entries"]):
        entry = require_exact_keys(
            value,
            {
                "analysis_id",
                "entry_id",
                "preregistered_plan_sha256",
                "registered_at_utc",
                "source_commit",
            },
            name=f"preregistration entry {index}",
        )
        entry_id = require_identifier(entry["entry_id"], name="entry id")
        require_identifier(entry["analysis_id"], name="registered analysis id")
        require_sha256(entry["preregistered_plan_sha256"], name="registered plan commitment")
        require_git_commit(entry["source_commit"], name="registered source commit")
        _utc(entry["registered_at_utc"], name="registration time")
        if entry_id in entries:
            raise ComputeAuditError("duplicate preregistration entry")
        entries[entry_id] = entry
        ordered_ids.append(entry_id)
    if ordered_ids != sorted(ordered_ids):
        raise ComputeAuditError("preregistration entries must be sorted by entry id")
    return entries


def _validate_methods(value: object) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    if type(value) is not list or len(value) != 2:
        raise ComputeAuditError("exactly candidate and strongest baseline methods are required")
    methods: dict[str, dict[str, Any]] = {}
    roles: dict[str, str] = {}
    for index, item in enumerate(value):
        method = require_exact_keys(
            item,
            {
                "configuration_sha256",
                "frozen_before_observation",
                "implementation_sha256",
                "method_id",
                "role",
                "selection_basis",
            },
            name=f"method {index}",
        )
        method_id = require_identifier(method["method_id"], name="method id")
        if method["role"] not in METHOD_ROLES or method["role"] in roles:
            raise ComputeAuditError("method roles must be candidate and strongest baseline")
        require_sha256(method["implementation_sha256"], name="method implementation hash")
        require_sha256(method["configuration_sha256"], name="method configuration hash")
        _require_text(method["selection_basis"], name="method selection basis")
        if method["frozen_before_observation"] is not True:
            raise ComputeAuditError("method implementation/configuration was not frozen")
        if method_id in methods:
            raise ComputeAuditError("duplicate method id")
        methods[method_id] = method
        roles[method["role"]] = method_id
    if set(roles) != METHOD_ROLES:
        raise ComputeAuditError("strongest baseline is not implementation/configuration bound")
    bindings = {
        (method["implementation_sha256"], method["configuration_sha256"])
        for method in methods.values()
    }
    if len(bindings) != len(methods):
        raise ComputeAuditError("candidate and strongest baseline cannot clone one method binding")
    if list(methods) != sorted(methods):
        raise ComputeAuditError("methods must be sorted by method id")
    return methods, roles


def _validate_cases(value: object) -> dict[str, dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("scientific cases must be a non-empty list")
    cases: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(value):
        case = require_exact_keys(
            item,
            {
                "case_id",
                "scientific_input_sha256",
                "scientific_unit_id",
                "scientific_unit_type",
            },
            name=f"scientific case {index}",
        )
        case_id = require_identifier(case["case_id"], name="case id")
        require_identifier(case["scientific_unit_id"], name="scientific unit id")
        require_identifier(case["scientific_unit_type"], name="scientific unit type")
        require_sha256(case["scientific_input_sha256"], name="scientific input hash")
        if case_id in cases:
            raise ComputeAuditError("duplicate case id")
        cases[case_id] = case
    if list(cases) != sorted(cases):
        raise ComputeAuditError("scientific cases must be sorted by case id")
    unit_ids = [case["scientific_unit_id"] for case in cases.values()]
    input_hashes = [case["scientific_input_sha256"] for case in cases.values()]
    if len(unit_ids) != len(set(unit_ids)):
        raise ComputeAuditError("scientific unit ids must be distinct; renamed cases are not units")
    if len(input_hashes) != len(set(input_hashes)):
        raise ComputeAuditError(
            "scientific input hashes must be distinct; byte-identical inputs are not units"
        )
    return cases


def _validate_metrics(value: object) -> dict[str, dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("metric contracts must be a non-empty list")
    metrics: dict[str, dict[str, Any]] = {}
    diagonal = {f"{outcome}->{outcome}" for outcome in OUTCOMES}
    for index, item in enumerate(value):
        metric = require_exact_keys(
            item,
            {
                "allowed_r2_category_transitions",
                "direction",
                "endpoint_role",
                "formula",
                "metric_id",
                "multiplicity_family",
                "practical_equivalence_margin_hex",
                "r0_absolute_tolerance_hex",
                "r0_comparison",
                "r0_relative_tolerance_hex",
                "r2_advantage_absolute_tolerance_hex",
                "r2_advantage_relative_tolerance_hex",
                "r2_method_shift_absolute_tolerance_hex",
                "tolerance_basis",
                "tolerance_source_id",
                "unit",
            },
            name=f"metric {index}",
        )
        metric_id = require_identifier(metric["metric_id"], name="metric id")
        if metric["direction"] not in {"HIGHER_IS_BETTER", "LOWER_IS_BETTER"}:
            raise ComputeAuditError("metric direction is unknown")
        if metric["endpoint_role"] not in {"PRIMARY", "SECONDARY"}:
            raise ComputeAuditError("endpoint role is unknown")
        _require_text(metric["formula"], name="metric formula")
        _require_text(metric["unit"], name="metric unit")
        require_identifier(metric["multiplicity_family"], name="multiplicity family")
        require_identifier(metric["tolerance_source_id"], name="tolerance source id")
        if metric["tolerance_basis"] not in {
            "MEASUREMENT_RESOLUTION",
            "PRESPECIFIED_MINIMUM_PRACTICALLY_IMPORTANT_DIFFERENCE",
        }:
            raise ComputeAuditError("metric tolerance basis is not independently justified")
        if metric["r0_comparison"] not in {"ARTIFACT_BITWISE", "NUMERIC_EQUIVALENCE"}:
            raise ComputeAuditError("R0 comparison is unknown")
        for field in (
            "practical_equivalence_margin_hex",
            "r0_absolute_tolerance_hex",
            "r0_relative_tolerance_hex",
            "r2_advantage_absolute_tolerance_hex",
            "r2_advantage_relative_tolerance_hex",
            "r2_method_shift_absolute_tolerance_hex",
        ):
            require_hex_float(metric[field], name=f"{metric_id}.{field}", non_negative=True)
        transitions = metric["allowed_r2_category_transitions"]
        if (
            type(transitions) is not list
            or transitions != sorted(set(transitions))
            or set(transitions) != diagonal
        ):
            raise ComputeAuditError("R2 requires exact BETTER/EQUIVALENT/WORSE category invariance")
        if metric_id in metrics:
            raise ComputeAuditError("duplicate metric id")
        metrics[metric_id] = metric
    if list(metrics) != sorted(metrics):
        raise ComputeAuditError("metrics must be sorted by metric id")
    return metrics


def _validate_budgets(value: object) -> dict[str, dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("budget specifications must be non-empty")
    budgets: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(value):
        budget = require_exact_keys(
            item,
            {
                "budget_id",
                "planned_wall_clock_seconds_hex",
                "planned_work_count",
                "semantics",
                "wall_clock_qc",
                "work_unit",
            },
            name=f"budget {index}",
        )
        budget_id = require_identifier(budget["budget_id"], name="budget id")
        if budget["semantics"] == "FIXED_WORK":
            require_int(budget["planned_work_count"], name="planned work", minimum=1)
            if budget["planned_wall_clock_seconds_hex"] is not None:
                raise ComputeAuditError("FIXED_WORK cannot be defined by wall-clock duration")
            if budget["wall_clock_qc"] is not None:
                raise ComputeAuditError("FIXED_WORK must not carry wall-clock QC thresholds")
            if budget["work_unit"] not in {
                "EPOCHS",
                "EPISODES",
                "OPTIMIZER_STEPS",
                "SIMULATION_STEPS",
            }:
                raise ComputeAuditError("FIXED_WORK needs an auditable work unit")
        elif budget["semantics"] == "WALL_CLOCK":
            if budget["planned_work_count"] is not None or budget["work_unit"] != "SECONDS":
                raise ComputeAuditError("WALL_CLOCK budget must use seconds, not a work count")
            planned_seconds = require_hex_float(
                budget["planned_wall_clock_seconds_hex"],
                name="planned wall-clock seconds",
                non_negative=True,
            )
            if planned_seconds <= 0.0:
                raise ComputeAuditError("planned wall-clock duration must be positive")
            qc = require_exact_keys(
                budget["wall_clock_qc"],
                {
                    "max_background_load_fraction_hex",
                    "max_clock_variation_fraction_hex",
                    "max_duration_deviation_fraction_hex",
                    "max_power_variation_fraction_hex",
                    "minimum_samples",
                    "require_clock_power_recording",
                    "require_resource_exclusivity",
                },
                name="wall-clock QC",
            )
            require_int(qc["minimum_samples"], name="wall-clock QC samples", minimum=3)
            for field in (
                "max_background_load_fraction_hex",
                "max_clock_variation_fraction_hex",
                "max_duration_deviation_fraction_hex",
                "max_power_variation_fraction_hex",
            ):
                require_hex_float(qc[field], name=field, non_negative=True)
            if float.fromhex(qc["max_duration_deviation_fraction_hex"]) >= 1.0:
                raise ComputeAuditError("wall-clock duration deviation fraction must be below one")
            if qc["require_clock_power_recording"] is not True:
                raise ComputeAuditError("wall-clock comparisons require clock/power recording")
            if qc["require_resource_exclusivity"] is not True:
                raise ComputeAuditError("wall-clock comparisons require resource exclusivity")
        else:
            raise ComputeAuditError("budget semantics must be FIXED_WORK or WALL_CLOCK")
        if budget_id in budgets:
            raise ComputeAuditError("duplicate budget id")
        budgets[budget_id] = budget
    if list(budgets) != sorted(budgets):
        raise ComputeAuditError("budgets must be sorted by budget id")
    return budgets


def _validate_multiplicity(value: object, metrics: Mapping[str, dict[str, Any]]) -> None:
    strategy = require_exact_keys(
        value,
        {
            "confirmatory_endpoint_ids",
            "familywise_alpha_hex",
            "familywise_strategy",
            "scientific_inference_artifact_required_separately",
        },
        name="multiple-comparison strategy",
    )
    if strategy["familywise_strategy"] not in {
        "HOLM_BONFERRONI",
        "HIERARCHICAL_GATEKEEPING",
        "NONE_SINGLE_PRIMARY",
    }:
        raise ComputeAuditError("multiple-comparison strategy is unknown")
    alpha = require_hex_float(
        strategy["familywise_alpha_hex"], name="familywise alpha", non_negative=True
    )
    if not 0.0 < alpha < 1.0:
        raise ComputeAuditError("familywise alpha must be between zero and one")
    endpoint_ids = strategy["confirmatory_endpoint_ids"]
    if type(endpoint_ids) is not list or endpoint_ids != sorted(set(endpoint_ids)):
        raise ComputeAuditError("confirmatory endpoints must be sorted and unique")
    if set(endpoint_ids) != {
        metric_id for metric_id, metric in metrics.items() if metric["endpoint_role"] == "PRIMARY"
    }:
        raise ComputeAuditError("primary endpoint declaration is inconsistent")
    if strategy["familywise_strategy"] == "NONE_SINGLE_PRIMARY" and len(endpoint_ids) != 1:
        raise ComputeAuditError("NONE_SINGLE_PRIMARY requires exactly one primary endpoint")
    if strategy["scientific_inference_artifact_required_separately"] is not True:
        raise ComputeAuditError("engineering QC must not substitute for scientific inference")


def _row_key(row: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        row["environment_id"],
        row["stage"],
        row["case_id"],
        row["method_id"],
        row["metric_id"],
        row["repeat_index"],
    )


def _validate_matrix(
    value: object,
    *,
    environments: list[str],
    cases: Mapping[str, dict[str, Any]],
    methods: Mapping[str, dict[str, Any]],
    metrics: Mapping[str, dict[str, Any]],
    budgets: Mapping[str, dict[str, Any]],
    seed_manifest: Mapping[tuple[str, int], str],
    repeats: int,
) -> dict[str, dict[str, Any]]:
    if type(value) is not list or not value:
        raise ComputeAuditError("expected observation matrix must be non-empty")
    rows: dict[str, dict[str, Any]] = {}
    actual_keys: set[tuple[Any, ...]] = set()
    for index, item in enumerate(value):
        row = require_exact_keys(
            item,
            {
                "budget_id",
                "case_id",
                "environment_id",
                "method_id",
                "metric_id",
                "observation_id",
                "repeat_index",
                "seed_assignment_sha256",
                "stage",
            },
            name=f"expected observation {index}",
        )
        observation_id = require_identifier(row["observation_id"], name="observation id")
        if row["environment_id"] not in environments:
            raise ComputeAuditError("matrix names an undeclared environment")
        if row["case_id"] not in cases or row["method_id"] not in methods:
            raise ComputeAuditError("matrix names an undeclared case or method")
        if row["metric_id"] not in metrics or row["budget_id"] not in budgets:
            raise ComputeAuditError("matrix names an undeclared metric or budget")
        repeat_index = require_int(row["repeat_index"], name="repeat index", minimum=0)
        if row["stage"] == "R0":
            if repeat_index >= repeats:
                raise ComputeAuditError("R0 repeat index exceeds the preregistered set")
        elif row["stage"] == "R1":
            if repeat_index != 0:
                raise ComputeAuditError("R1 repeat index must be zero")
        else:
            raise ComputeAuditError("matrix stage must be R0 or R1")
        # R0 repeat_index identifies an independently launched repeat, not a
        # new algorithmic seed. R0 and R1 therefore use the same frozen
        # assignment for a scientific case while process nonces remain unique.
        assignment_key = (row["case_id"], 0)
        require_sha256(row["seed_assignment_sha256"], name="seed assignment hash")
        if seed_manifest.get(assignment_key) != row["seed_assignment_sha256"]:
            raise ComputeAuditError("matrix does not bind the registered seed assignment")
        if observation_id in rows or _row_key(row) in actual_keys:
            raise ComputeAuditError("duplicate observation id or matrix cell")
        rows[observation_id] = row
        actual_keys.add(_row_key(row))
    expected_keys = {
        (environment, stage, case_id, method_id, metric_id, repeat_index)
        for environment in environments
        for stage, indices in (("R0", range(repeats)), ("R1", range(1)))
        for case_id in cases
        for method_id in methods
        for metric_id in metrics
        for repeat_index in indices
    }
    if actual_keys != expected_keys:
        missing = len(expected_keys - actual_keys)
        extra = len(actual_keys - expected_keys)
        raise ComputeAuditError(
            "analysis plan lacks the complete R0/R1 method matrix; "
            f"missing={missing}, extra={extra}"
        )
    paired_budget_ids: dict[tuple[Any, ...], set[str]] = defaultdict(set)
    for row in rows.values():
        comparison_key = (
            row["environment_id"],
            row["stage"],
            row["case_id"],
            row["metric_id"],
            row["repeat_index"],
        )
        paired_budget_ids[comparison_key].add(row["budget_id"])
    if any(len(budget_ids) != 1 for budget_ids in paired_budget_ids.values()):
        raise ComputeAuditError(
            "candidate and strongest baseline must use the same preregistered budget"
        )
    r0_repeat_budget_ids: dict[tuple[Any, ...], set[str]] = defaultdict(set)
    for row in rows.values():
        if row["stage"] == "R0":
            r0_repeat_budget_ids[
                (
                    row["environment_id"],
                    row["case_id"],
                    row["method_id"],
                    row["metric_id"],
                )
            ].add(row["budget_id"])
    if any(len(budget_ids) != 1 for budget_ids in r0_repeat_budget_ids.values()):
        raise ComputeAuditError("R0 repeats must use one identical preregistered budget")
    if {row["budget_id"] for row in rows.values()} != set(budgets):
        raise ComputeAuditError("budget specifications must be used by the complete matrix")
    if list(rows) != sorted(rows):
        raise ComputeAuditError("expected observations must be sorted by observation id")
    return rows


def _validate_analysis_plan(
    plan: dict[str, Any],
    *,
    plan_raw: bytes,
    contract: dict[str, Any],
    contract_raw: bytes,
    runtime_raw: bytes,
    preregistry_entries: Mapping[str, dict[str, Any]],
    seed_registry_raw: bytes,
) -> dict[str, Any]:
    require_exact_keys(
        plan,
        {
            "analysis_id",
            "budget_specifications",
            "environments",
            "environment_workloads",
            "expected_observations",
            "methods",
            "metrics",
            "multiple_comparison_strategy",
            "preregistered_plan_sha256",
            "preregistration_entry_id",
            "r2_environment_pairs",
            "runtime_contract_sha256",
            "schema_version",
            "scientific_cases",
            "seed_assignment_manifest",
            "seed_registry_sha256",
            "sensitivity_contract_sha256",
            "source_commit",
        },
        name="analysis plan",
    )
    _reject_json_floats(plan, path="analysis_plan")
    if plan["schema_version"] != contract["analysis_plan_schema_version"]:
        raise ComputeAuditError("analysis-plan schema differs")
    analysis_id = require_identifier(plan["analysis_id"], name="analysis id")
    source_commit = require_git_commit(plan["source_commit"], name="analysis source commit")
    if plan["sensitivity_contract_sha256"] != sha256_bytes(contract_raw):
        raise ComputeAuditError("analysis plan binds another sensitivity contract")
    if plan["runtime_contract_sha256"] != sha256_bytes(runtime_raw):
        raise ComputeAuditError("analysis plan binds another runtime contract")
    if plan["seed_registry_sha256"] != sha256_bytes(seed_registry_raw):
        raise ComputeAuditError("analysis plan binds another seed registry")
    commitment = require_sha256(plan["preregistered_plan_sha256"], name="analysis-plan commitment")
    if commitment != analysis_plan_commitment(plan):
        raise ComputeAuditError("analysis-plan preregistration commitment mismatch")
    entry_id = require_identifier(plan["preregistration_entry_id"], name="preregistration entry")
    if entry_id not in preregistry_entries:
        raise ComputeAuditError("analysis plan is absent from the trusted preregistration registry")
    entry = preregistry_entries[entry_id]
    if (
        entry["analysis_id"] != analysis_id
        or entry["source_commit"] != source_commit
        or entry["preregistered_plan_sha256"] != commitment
    ):
        raise ComputeAuditError("trusted preregistration entry does not bind this analysis plan")
    methods, roles = _validate_methods(plan["methods"])
    cases = _validate_cases(plan["scientific_cases"])
    metrics = _validate_metrics(plan["metrics"])
    budgets = _validate_budgets(plan["budget_specifications"])
    _validate_multiplicity(plan["multiple_comparison_strategy"], metrics)
    environments = plan["environments"]
    if (
        type(environments) is not list
        or environments != sorted(set(environments))
        or not environments
    ):
        raise ComputeAuditError("environments must be a sorted non-empty unique list")
    for environment_id in environments:
        require_identifier(environment_id, name="environment id")
    if type(plan["environment_workloads"]) is not list:
        raise ComputeAuditError("environment workloads must be a list")
    workloads: dict[str, dict[str, str]] = {}
    for index, item in enumerate(plan["environment_workloads"]):
        workload = require_exact_keys(
            item,
            {"environment_id", "workload_id", "workload_spec_sha256"},
            name=f"environment workload {index}",
        )
        environment_id = require_identifier(
            workload["environment_id"], name="workload environment id"
        )
        if environment_id not in environments or environment_id in workloads:
            raise ComputeAuditError("environment workload coverage is invalid or duplicated")
        require_identifier(workload["workload_id"], name="workload id")
        require_sha256(workload["workload_spec_sha256"], name="workload specification hash")
        workloads[environment_id] = dict(workload)
    if list(workloads) != environments:
        raise ComputeAuditError("environment workloads must exactly cover sorted environments")
    if type(plan["seed_assignment_manifest"]) is not list:
        raise ComputeAuditError("seed-assignment manifest must be a list")
    seed_manifest: dict[tuple[str, int], str] = {}
    for index, item in enumerate(plan["seed_assignment_manifest"]):
        record = require_exact_keys(
            item,
            {"case_id", "repeat_index", "seed_assignment_sha256"},
            name=f"seed-assignment manifest row {index}",
        )
        if record["case_id"] not in cases:
            raise ComputeAuditError("seed manifest names an unknown case")
        repeat_index = require_int(record["repeat_index"], name="seed repeat", minimum=0)
        assignment_sha = require_sha256(
            record["seed_assignment_sha256"], name="seed-assignment artifact hash"
        )
        key = (record["case_id"], repeat_index)
        if key in seed_manifest:
            raise ComputeAuditError("duplicate seed-assignment manifest row")
        seed_manifest[key] = assignment_sha
    repeats = contract["minimums"]["r0_repeats_per_cell"]
    expected_seed_keys = {(case_id, 0) for case_id in cases}
    if set(seed_manifest) != expected_seed_keys:
        raise ComputeAuditError(
            "seed-assignment manifest must contain one frozen assignment per scientific case"
        )
    rows = _validate_matrix(
        plan["expected_observations"],
        environments=environments,
        cases=cases,
        methods=methods,
        metrics=metrics,
        budgets=budgets,
        seed_manifest=seed_manifest,
        repeats=repeats,
    )
    if type(plan["r2_environment_pairs"]) is not list or not plan["r2_environment_pairs"]:
        raise ComputeAuditError("at least one R2 environment pair is required")
    r2_pairs: list[dict[str, str]] = []
    pair_ids: list[str] = []
    environment_pairs: set[tuple[str, str]] = set()
    for index, item in enumerate(plan["r2_environment_pairs"]):
        pair = require_exact_keys(
            item,
            {"environment_a", "environment_b", "pair_id"},
            name=f"R2 environment pair {index}",
        )
        pair_id = require_identifier(pair["pair_id"], name="R2 pair id")
        if (
            pair["environment_a"] not in environments
            or pair["environment_b"] not in environments
            or pair["environment_a"] >= pair["environment_b"]
        ):
            raise ComputeAuditError("R2 environment pair is invalid or not lexically ordered")
        pair_ids.append(pair_id)
        environment_pair = (pair["environment_a"], pair["environment_b"])
        if environment_pair in environment_pairs:
            raise ComputeAuditError("duplicate R2 environment pair")
        environment_pairs.add(environment_pair)
        r2_pairs.append(dict(pair))
    if pair_ids != sorted(set(pair_ids)):
        raise ComputeAuditError("R2 pair ids must be sorted and unique")
    return {
        "analysis_id": analysis_id,
        "budgets": budgets,
        "cases": cases,
        "entry": entry,
        "environments": environments,
        "methods": methods,
        "metrics": metrics,
        "plan_sha256": sha256_bytes(plan_raw),
        "r2_pairs": r2_pairs,
        "roles": roles,
        "rows": rows,
        "seed_manifest": seed_manifest,
        "source_commit": source_commit,
        "workloads": workloads,
    }


def _validated_artifacts(
    artifacts: Mapping[str, bytes], *, name: str
) -> dict[str, tuple[dict[str, Any], bytes]]:
    result: dict[str, tuple[dict[str, Any], bytes]] = {}
    for expected_sha, raw in artifacts.items():
        require_sha256(expected_sha, name=f"{name} key")
        value = load_json_bytes(raw, name=name, require_canonical=True)
        if sha256_bytes(raw) != expected_sha:
            raise ComputeAuditError(f"{name} key does not match canonical artifact bytes")
        result[expected_sha] = (value, raw)
    return result


def _validate_raw_artifact_set(
    artifacts: Mapping[str, bytes], *, required: set[str], name: str
) -> None:
    if set(artifacts) != required:
        raise ComputeAuditError(f"supplied {name} artifacts differ from the frozen plan")
    for expected_sha, raw in artifacts.items():
        require_sha256(expected_sha, name=f"{name} artifact key")
        if sha256_bytes(raw) != expected_sha:
            raise ComputeAuditError(f"{name} artifact key does not match raw bytes")


def _validate_seed_assignments(
    *,
    artifacts: Mapping[str, tuple[dict[str, Any], bytes]],
    required: set[str],
    plan: Mapping[str, Any],
    seed_registry: dict[str, Any],
    seed_registry_raw: bytes,
) -> None:
    if set(artifacts) != required:
        raise ComputeAuditError("supplied seed assignments differ from the preregistered set")
    seen_domain_seeds: dict[str, set[int]] = defaultdict(set)
    for (case_id, repeat_index), assignment_sha in sorted(plan["seed_manifest"].items()):
        assignment, raw = artifacts[assignment_sha]
        case = plan["cases"][case_id]
        expected = build_assignment(
            registry=seed_registry,
            registry_raw=seed_registry_raw,
            experiment_id=plan["analysis_id"],
            scientific_replicate_id=case["scientific_unit_id"],
            scientific_replicate_unit=case["scientific_unit_type"],
            algorithmic_repeat_index=repeat_index,
        )
        if raw != canonical_json_bytes(expected):
            raise ComputeAuditError("seed assignment was not derived from the registered algorithm")
        assignment_preimage = dict(assignment)
        embedded_assignment_sha = assignment_preimage.pop("assignment_sha256")
        if embedded_assignment_sha != sha256_value(assignment_preimage):
            raise ComputeAuditError("seed assignment self-hash is invalid")
        values = list(assignment["seeds"].values())
        if len(values) != len(set(values)):
            raise ComputeAuditError("seed-domain collision within an assignment")
        for domain, seed in assignment["seeds"].items():
            if seed in seen_domain_seeds[domain]:
                raise ComputeAuditError("seed collision across the registered assignment batch")
            seen_domain_seeds[domain].add(seed)
        if assignment["pythonhashseed_must_be_set_before_interpreter_start"] is not True:
            raise ComputeAuditError("seed assignment lacks PYTHONHASHSEED pre-start policy")
        if assignment["pythonhashseed_export_value"] != str(assignment["seeds"]["python_hash"]):
            raise ComputeAuditError("PYTHONHASHSEED export value differs from registered seed")


def _validate_observations(
    observations: dict[str, Any],
    *,
    observations_raw: bytes,
    plan: Mapping[str, Any],
    contract: dict[str, Any],
    preregistry_raw: bytes,
) -> tuple[dict[str, dict[str, str]], datetime]:
    require_exact_keys(
        observations,
        {
            "analysis_id",
            "analysis_plan_sha256",
            "preregistration_registry_sha256",
            "records",
            "schema_version",
            "sealed_at_utc",
        },
        name="observations manifest",
    )
    _reject_json_floats(observations, path="observations")
    if observations["schema_version"] != contract["observations_schema_version"]:
        raise ComputeAuditError("observations schema differs")
    if observations["analysis_id"] != plan["analysis_id"]:
        raise ComputeAuditError("observations bind another analysis")
    if observations["analysis_plan_sha256"] != plan["plan_sha256"]:
        raise ComputeAuditError("observations bind another analysis-plan artifact")
    if observations["preregistration_registry_sha256"] != sha256_bytes(preregistry_raw):
        raise ComputeAuditError("observations bind another preregistration registry")
    sealed = _utc(observations["sealed_at_utc"], name="observations seal time")
    if type(observations["records"]) is not list:
        raise ComputeAuditError("observation records must be a list")
    records: dict[str, dict[str, str]] = {}
    for index, item in enumerate(observations["records"]):
        record = require_exact_keys(
            item,
            {
                "observation_id",
                "result_artifact_sha256",
                "seed_start_receipt_sha256",
            },
            name=f"observation record {index}",
        )
        observation_id = require_identifier(record["observation_id"], name="observation id")
        require_sha256(record["result_artifact_sha256"], name="result artifact hash")
        require_sha256(record["seed_start_receipt_sha256"], name="seed-start receipt hash")
        if observation_id in records:
            raise ComputeAuditError("duplicate observation record")
        records[observation_id] = record
    if set(records) != set(plan["rows"]):
        raise ComputeAuditError("observations do not exactly cover the preregistered matrix")
    if list(records) != sorted(records):
        raise ComputeAuditError("observation records must be sorted by observation id")
    if sha256_bytes(observations_raw) != sha256_bytes(canonical_json_bytes(observations)):
        raise ComputeAuditError("observations manifest is not canonical")
    if sealed <= _utc(plan["entry"]["registered_at_utc"], name="registration time"):
        raise ComputeAuditError("observations were sealed before plan registration")
    return records, sealed


def _validate_seed_start_receipt(
    receipt: dict[str, Any],
    *,
    expected_row: Mapping[str, Any],
    plan: Mapping[str, Any],
    assignment: Mapping[str, Any],
    registration_time: datetime,
) -> tuple[str, datetime]:
    require_exact_keys(
        receipt,
        {
            "analysis_plan_sha256",
            "assignment_sha256",
            "case_id",
            "environment_id",
            "event_sequence",
            "interpreter_started_at_utc",
            "method_id",
            "process_nonce_sha256",
            "pythonhashseed_export_value",
            "pythonhashseed_observed_at_process_start",
            "pythonhashseed_set_before_interpreter_start",
            "repeat_index",
            "schema_version",
            "source_commit",
            "stage",
        },
        name="seed-start receipt",
    )
    if receipt["schema_version"] != "SEED_START_BINDING-v0.2":
        raise ComputeAuditError("seed-start receipt schema differs")
    for field in ("case_id", "environment_id", "method_id", "repeat_index", "stage"):
        if receipt[field] != expected_row[field]:
            raise ComputeAuditError("seed-start receipt execution binding differs from plan")
    if receipt["analysis_plan_sha256"] != plan["plan_sha256"]:
        raise ComputeAuditError("seed-start receipt binds another plan")
    if receipt["source_commit"] != plan["source_commit"]:
        raise ComputeAuditError("seed-start receipt binds another source commit")
    if receipt["assignment_sha256"] != expected_row["seed_assignment_sha256"]:
        raise ComputeAuditError("seed-start receipt binds another assignment")
    require_sha256(receipt["process_nonce_sha256"], name="process nonce hash")
    if receipt["event_sequence"] != [
        "PYTHONHASHSEED_EXPORTED",
        "INTERPRETER_STARTED",
        "PYTHONHASHSEED_READ_BACK",
    ]:
        raise ComputeAuditError("PYTHONHASHSEED launcher event order is not proven")
    if receipt["pythonhashseed_set_before_interpreter_start"] is not True:
        raise ComputeAuditError("PYTHONHASHSEED was not bound before interpreter start")
    export_value = assignment["pythonhashseed_export_value"]
    if (
        receipt["pythonhashseed_export_value"] != export_value
        or receipt["pythonhashseed_observed_at_process_start"] != export_value
    ):
        raise ComputeAuditError("PYTHONHASHSEED launch/readback differs from assignment")
    started = _utc(receipt["interpreter_started_at_utc"], name="interpreter start time")
    if started <= registration_time:
        raise ComputeAuditError("seed-bound interpreter started before plan registration")
    return receipt["process_nonce_sha256"], started


def _validate_result_artifact(
    artifact: dict[str, Any],
    *,
    expected_row: Mapping[str, Any],
    plan: Mapping[str, Any],
    contract: Mapping[str, Any],
    registration_time: datetime,
    expected_process_nonce: str,
    interpreter_started: datetime,
    environment_pre_time: datetime,
    environment_post_time: datetime,
    qc_artifacts: Mapping[str, tuple[dict[str, Any], bytes]],
) -> tuple[dict[str, Any], set[str]]:
    require_exact_keys(
        artifact,
        {
            "analysis_plan_sha256",
            "budget_execution",
            "budget_id",
            "case_id",
            "environment_id",
            "execution_process_nonce_sha256",
            "method_configuration_sha256",
            "method_id",
            "method_implementation_sha256",
            "metric_id",
            "normalized_result",
            "observation_id",
            "produced_at_utc",
            "repeat_index",
            "schema_version",
            "scientific_input_sha256",
            "scientific_unit_id",
            "seed_assignment_sha256",
            "source_commit",
            "stage",
        },
        name="normalized result artifact",
    )
    _reject_json_floats(artifact, path="result_artifact")
    if artifact["schema_version"] != contract["result_artifact_schema_version"]:
        raise ComputeAuditError("result artifact schema differs")
    for field in (
        "observation_id",
        "budget_id",
        "case_id",
        "environment_id",
        "method_id",
        "metric_id",
        "repeat_index",
        "seed_assignment_sha256",
        "stage",
    ):
        if artifact[field] != expected_row[field]:
            raise ComputeAuditError("result artifact differs from preregistered matrix")
    if artifact["analysis_plan_sha256"] != plan["plan_sha256"]:
        raise ComputeAuditError("result artifact binds another analysis plan")
    if artifact["source_commit"] != plan["source_commit"]:
        raise ComputeAuditError("result artifact binds another source commit")
    if artifact["execution_process_nonce_sha256"] != expected_process_nonce:
        raise ComputeAuditError("result artifact binds another seed-start process nonce")
    produced = _utc(artifact["produced_at_utc"], name="result production time")
    if produced <= registration_time:
        raise ComputeAuditError("result predates or coincides with plan registration")
    if not (environment_pre_time <= interpreter_started <= produced <= environment_post_time):
        raise ComputeAuditError("ENV_PRE, interpreter start, result, and ENV_POST order is invalid")
    case = plan["cases"][expected_row["case_id"]]
    if (
        artifact["scientific_unit_id"] != case["scientific_unit_id"]
        or artifact["scientific_input_sha256"] != case["scientific_input_sha256"]
    ):
        raise ComputeAuditError("result scientific unit/input binding differs from plan")
    method = plan["methods"][expected_row["method_id"]]
    if (
        artifact["method_implementation_sha256"] != method["implementation_sha256"]
        or artifact["method_configuration_sha256"] != method["configuration_sha256"]
    ):
        raise ComputeAuditError("result method implementation/configuration binding differs")
    metric = plan["metrics"][expected_row["metric_id"]]
    result = require_exact_keys(
        artifact["normalized_result"], {"unit", "value_hex"}, name="normalized result"
    )
    if result["unit"] != metric["unit"]:
        raise ComputeAuditError("result unit differs from the metric contract")
    require_hex_float(result["value_hex"], name="result value")
    budget = plan["budgets"][expected_row["budget_id"]]
    execution = require_exact_keys(
        artifact["budget_execution"],
        {
            "actual_wall_clock_seconds_hex",
            "actual_work_count",
            "clock_power_artifact_sha256",
            "load_envelope_artifact_sha256",
            "resource_exclusive",
            "semantics",
            "finished_monotonic_ns",
            "started_monotonic_ns",
            "work_unit",
        },
        name="budget execution",
    )
    if (
        execution["semantics"] != budget["semantics"]
        or execution["work_unit"] != budget["work_unit"]
    ):
        raise ComputeAuditError("executed budget semantics/unit differs from plan")
    used_qc: set[str] = set()
    if budget["semantics"] == "FIXED_WORK":
        if execution["actual_work_count"] != budget["planned_work_count"]:
            raise ComputeAuditError("actual steps/epochs/episodes differ from FIXED_WORK plan")
        if any(
            execution[field] is not None
            for field in (
                "actual_wall_clock_seconds_hex",
                "clock_power_artifact_sha256",
                "load_envelope_artifact_sha256",
            )
        ):
            raise ComputeAuditError("FIXED_WORK result carries contradictory wall-clock evidence")
        if (
            execution["started_monotonic_ns"] is not None
            or execution["finished_monotonic_ns"] is not None
        ):
            raise ComputeAuditError("FIXED_WORK result carries a wall-clock execution window")
        require_bool(execution["resource_exclusive"], name="resource exclusivity")
    else:
        if execution["actual_work_count"] is not None:
            raise ComputeAuditError("WALL_CLOCK result cannot self-select a work count")
        actual_seconds = require_hex_float(
            execution["actual_wall_clock_seconds_hex"],
            name="actual wall-clock seconds",
            non_negative=True,
        )
        if actual_seconds <= 0.0:
            raise ComputeAuditError("actual wall-clock duration must be positive")
        started_ns = require_int(
            execution["started_monotonic_ns"], name="execution start monotonic time", minimum=0
        )
        finished_ns = require_int(
            execution["finished_monotonic_ns"], name="execution finish monotonic time", minimum=0
        )
        if finished_ns <= started_ns:
            raise ComputeAuditError("wall-clock execution window is not strictly increasing")
        monotonic_seconds = _finite(
            (finished_ns - started_ns) / 1_000_000_000.0,
            name="wall-clock monotonic duration",
        )
        planned_seconds = float.fromhex(budget["planned_wall_clock_seconds_hex"])
        duration_fraction = float.fromhex(
            budget["wall_clock_qc"]["max_duration_deviation_fraction_hex"]
        )
        allowed_deviation = _finite(
            planned_seconds * duration_fraction,
            name="wall-clock allowed duration deviation",
        )
        if abs(actual_seconds - monotonic_seconds) > 1e-9:
            raise ComputeAuditError("actual wall-clock duration differs from monotonic window")
        if abs(actual_seconds - planned_seconds) > allowed_deviation:
            raise ComputeAuditError("actual wall-clock duration differs from preregistered plan")
        if execution["resource_exclusive"] is not True:
            raise ComputeAuditError("WALL_CLOCK result lacks exclusive-resource evidence")
        load_sha = require_sha256(
            execution["load_envelope_artifact_sha256"], name="load-envelope hash"
        )
        clock_sha = require_sha256(
            execution["clock_power_artifact_sha256"], name="clock/power hash"
        )
        if load_sha not in qc_artifacts or clock_sha not in qc_artifacts:
            raise ComputeAuditError("WALL_CLOCK result lacks raw load or clock/power evidence")
        _validate_load_envelope(
            qc_artifacts[load_sha][0],
            artifact["observation_id"],
            plan,
            budget,
            expected_process_nonce=expected_process_nonce,
            started_ns=started_ns,
            finished_ns=finished_ns,
        )
        _validate_clock_power(
            qc_artifacts[clock_sha][0],
            artifact["observation_id"],
            plan,
            budget,
            expected_process_nonce=expected_process_nonce,
            started_ns=started_ns,
            finished_ns=finished_ns,
        )
        used_qc.update((load_sha, clock_sha))
    return {
        "normalized_result_sha256": sha256_value(result),
        "produced_at": produced,
        "value": float.fromhex(result["value_hex"]),
    }, used_qc


def _validate_load_envelope(
    artifact: dict[str, Any],
    observation_id: str,
    plan: Mapping[str, Any],
    budget: Mapping[str, Any],
    *,
    expected_process_nonce: str,
    started_ns: int,
    finished_ns: int,
) -> None:
    require_exact_keys(
        artifact,
        {
            "analysis_plan_sha256",
            "execution_process_nonce_sha256",
            "observation_id",
            "samples",
            "schema_version",
            "source_commit",
        },
        name="load-envelope artifact",
    )
    if artifact["schema_version"] != "LOAD_ENVELOPE_SAMPLES-v0.2":
        raise ComputeAuditError("load-envelope schema differs")
    if (
        artifact["observation_id"] != observation_id
        or artifact["source_commit"] != plan["source_commit"]
        or artifact["analysis_plan_sha256"] != plan["plan_sha256"]
        or artifact["execution_process_nonce_sha256"] != expected_process_nonce
    ):
        raise ComputeAuditError("load-envelope binding differs from result")
    samples = artifact["samples"]
    minimum = budget["wall_clock_qc"]["minimum_samples"]
    if type(samples) is not list or len(samples) < minimum:
        raise ComputeAuditError("load envelope has too few raw samples")
    times: list[int] = []
    loads: list[float] = []
    for index, item in enumerate(samples):
        sample = require_exact_keys(
            item,
            {"background_load_fraction_hex", "monotonic_ns"},
            name=f"load sample {index}",
        )
        times.append(require_int(sample["monotonic_ns"], name="load sample time", minimum=0))
        loads.append(
            require_hex_float(
                sample["background_load_fraction_hex"],
                name="background load fraction",
                non_negative=True,
            )
        )
    if times != sorted(set(times)):
        raise ComputeAuditError("load-envelope sample times are not strictly increasing")
    if times[0] != started_ns or times[-1] != finished_ns:
        raise ComputeAuditError("load-envelope endpoints do not cover the execution window")
    if max(loads) > 1.0:
        raise ComputeAuditError("background load fraction exceeds one")
    threshold = float.fromhex(budget["wall_clock_qc"]["max_background_load_fraction_hex"])
    if max(loads) > threshold:
        raise ComputeAuditError("background load exceeds the preregistered envelope")


def _validate_clock_power(
    artifact: dict[str, Any],
    observation_id: str,
    plan: Mapping[str, Any],
    budget: Mapping[str, Any],
    *,
    expected_process_nonce: str,
    started_ns: int,
    finished_ns: int,
) -> None:
    require_exact_keys(
        artifact,
        {
            "analysis_plan_sha256",
            "execution_process_nonce_sha256",
            "observation_id",
            "samples",
            "schema_version",
            "source_commit",
        },
        name="clock/power artifact",
    )
    if artifact["schema_version"] != "CLOCK_POWER_SAMPLES-v0.2":
        raise ComputeAuditError("clock/power schema differs")
    if (
        artifact["observation_id"] != observation_id
        or artifact["source_commit"] != plan["source_commit"]
        or artifact["analysis_plan_sha256"] != plan["plan_sha256"]
        or artifact["execution_process_nonce_sha256"] != expected_process_nonce
    ):
        raise ComputeAuditError("clock/power binding differs from result")
    samples = artifact["samples"]
    minimum = budget["wall_clock_qc"]["minimum_samples"]
    if type(samples) is not list or len(samples) < minimum:
        raise ComputeAuditError("clock/power record has too few raw samples")
    times: list[int] = []
    clocks: list[float] = []
    powers: list[float] = []
    for index, item in enumerate(samples):
        sample = require_exact_keys(
            item,
            {"clock_mhz_hex", "monotonic_ns", "power_watts_hex"},
            name=f"clock/power sample {index}",
        )
        times.append(require_int(sample["monotonic_ns"], name="clock sample time", minimum=0))
        clocks.append(
            require_hex_float(sample["clock_mhz_hex"], name="clock MHz", non_negative=True)
        )
        powers.append(
            require_hex_float(sample["power_watts_hex"], name="power watts", non_negative=True)
        )
    if times != sorted(set(times)) or min(clocks) <= 0.0 or min(powers) <= 0.0:
        raise ComputeAuditError("clock/power samples are invalid")
    if times[0] != started_ns or times[-1] != finished_ns:
        raise ComputeAuditError("clock/power endpoints do not cover the execution window")
    clock_variation = (max(clocks) - min(clocks)) / max(clocks)
    power_variation = (max(powers) - min(powers)) / max(powers)
    qc = budget["wall_clock_qc"]
    if clock_variation > float.fromhex(qc["max_clock_variation_fraction_hex"]):
        raise ComputeAuditError("clock variation exceeds the preregistered envelope")
    if power_variation > float.fromhex(qc["max_power_variation_fraction_hex"]):
        raise ComputeAuditError("power variation exceeds the preregistered envelope")


def _rebuild_environments(
    *,
    evidence: Mapping[str, tuple[bytes, bytes]],
    expected_ids: Sequence[str],
    runtime_contract: dict[str, Any],
    runtime_contract_raw: bytes,
    source_commit: str,
    workloads: Mapping[str, Mapping[str, str]],
    verifier: EnvironmentVerifier,
) -> dict[str, dict[str, Any]]:
    if set(evidence) != set(expected_ids):
        raise ComputeAuditError("raw environment evidence differs from the analysis plan")
    environments: dict[str, dict[str, Any]] = {}
    for environment_id in sorted(evidence):
        pre_raw, post_raw = evidence[environment_id]
        pair = verifier(
            pre_raw=pre_raw,
            post_raw=post_raw,
            contract=runtime_contract,
            contract_raw=runtime_contract_raw,
        )
        if pair.get("schema_version") != "COMPUTE_ENVIRONMENT_PAIR-v0.2":
            raise ComputeAuditError("environment verifier did not return a v0.2 pair")
        if pair.get("internal_consistency") is not True:
            raise ComputeAuditError("internally inconsistent ENV_PRE/ENV_POST evidence supplied")
        if pair.get("formal_admission") is not True:
            raise ComputeAuditError("environment evidence lacks trusted-launcher formal admission")
        workload = workloads[environment_id]
        if (
            pair.get("workload_id") != workload["workload_id"]
            or pair.get("workload_spec_sha256") != workload["workload_spec_sha256"]
        ):
            raise ComputeAuditError("environment pair binds another workload specification")
        require_identifier(pair.get("run_id"), name="environment run id")
        require_sha256(pair.get("process_nonce"), name="environment process nonce")
        source = pair.get("source_identity")
        if type(source) is not dict:
            raise ComputeAuditError("environment pair lacks formal source identity")
        if (
            source.get("source_commit") != source_commit
            or source.get("preregistered_source_commit") != source_commit
            or source.get("git_repository") is not True
            or source.get("git_clean") is not True
            or source.get("git_status_probe_ok") is not True
        ):
            raise ComputeAuditError(
                "environment source identity differs from the preregistered commit"
            )
        pre = load_json_bytes(pre_raw, name="ENV_PRE receipt", require_canonical=True)
        post = load_json_bytes(post_raw, name="ENV_POST receipt", require_canonical=True)
        if type(pre.get("stable_identity")) is not dict:
            raise ComputeAuditError("ENV_PRE lacks stable identity")
        pre_time = _receipt_utc(pre.get("collected_at_utc"), name="ENV_PRE collection time")
        post_time = _receipt_utc(post.get("collected_at_utc"), name="ENV_POST collection time")
        if post_time <= pre_time:
            raise ComputeAuditError("ENV_POST UTC time is not later than ENV_PRE")
        environments[environment_id] = {
            "pair": pair,
            "post_time": post_time,
            "post_raw_sha256": sha256_bytes(post_raw),
            "pre_time": pre_time,
            "pre_raw_sha256": sha256_bytes(pre_raw),
            "stable_identity": pre["stable_identity"],
        }
    return environments


def _bind_environment_result_manifests(
    *,
    plan: Mapping[str, Any],
    observation_records: Mapping[str, Mapping[str, str]],
    environments: Mapping[str, Mapping[str, Any]],
    contract: Mapping[str, Any],
) -> dict[str, str]:
    manifest_sha256: dict[str, str] = {}
    for environment_id in plan["environments"]:
        artifact_hashes = sorted(
            observation_records[observation_id]["result_artifact_sha256"]
            for observation_id, row in plan["rows"].items()
            if row["environment_id"] == environment_id
        )
        manifest = {
            "analysis_plan_sha256": plan["plan_sha256"],
            "environment_process_nonce": environments[environment_id]["pair"]["process_nonce"],
            "environment_run_id": environments[environment_id]["pair"]["run_id"],
            "environment_id": environment_id,
            "result_artifact_sha256": artifact_hashes,
            "schema_version": contract["environment_result_manifest_schema_version"],
            "workload_id": plan["workloads"][environment_id]["workload_id"],
            "workload_spec_sha256": plan["workloads"][environment_id]["workload_spec_sha256"],
        }
        digest = sha256_value(manifest)
        if environments[environment_id]["pair"].get("result_manifest_sha256") != digest:
            raise ComputeAuditError(
                "ENV_POST result manifest does not bind the normalized result artifact set"
            )
        manifest_sha256[environment_id] = digest
    return manifest_sha256


def _leaf_differences(first: object, second: object, *, path: str = "") -> list[str]:
    if type(first) is dict and type(second) is dict:
        differences: list[str] = []
        for key in sorted(set(first) | set(second)):
            child = f"{path}.{key}" if path else key
            if key not in first or key not in second:
                differences.append(child)
            else:
                differences.extend(_leaf_differences(first[key], second[key], path=child))
        return differences
    if first != second:
        return [path]
    return []


def _runtime_classification(
    first: Mapping[str, Any], second: Mapping[str, Any], runtime_contract: Mapping[str, Any]
) -> tuple[str, list[str], list[str]]:
    rules = runtime_contract["runtime_sensitivity_rules"]
    categories = {
        "FULL_RUNTIME_SENSITIVITY": rules["full_runtime_fields"],
        "SOFTWARE_RUNTIME_SENSITIVITY": rules["software_runtime_fields"],
        "HARDWARE_SENSITIVITY": rules["hardware_fields"],
    }
    first_pair = first["pair"]
    second_pair = second["pair"]
    if first_pair["stable_identity_sha256"] == second_pair["stable_identity_sha256"]:
        if first["stable_identity"] != second["stable_identity"]:
            raise ComputeAuditError("equal stable-identity hashes have unequal verified preimages")
        return "IDENTICAL_STABLE_IDENTITY", [], []
    mismatch_fields = sorted(
        field
        for fields in categories.values()
        for field in fields
        if first_pair["comparison_values"][field] != second_pair["comparison_values"][field]
    )
    raw_differences = _leaf_differences(first["stable_identity"], second["stable_identity"])
    covered_prefixes = {
        field.rsplit(".", 1)[0]
        for field in mismatch_fields
        if field.endswith(("_sha256", ".identity_sha256"))
    }
    unclassified = sorted(
        difference
        for difference in raw_differences
        if difference not in mismatch_fields
        and not any(
            difference == prefix or difference.startswith(prefix + ".")
            for prefix in covered_prefixes
        )
    )
    if unclassified or not mismatch_fields:
        return "UNCLASSIFIED_STABLE_IDENTITY_DIFFERENCE", mismatch_fields, unclassified
    if any(field in rules["full_runtime_fields"] for field in mismatch_fields):
        return "FULL_RUNTIME_SENSITIVITY", mismatch_fields, []
    if any(field in rules["software_runtime_fields"] for field in mismatch_fields):
        return "SOFTWARE_RUNTIME_SENSITIVITY", mismatch_fields, []
    return "HARDWARE_SENSITIVITY", mismatch_fields, []


def _advantage(candidate: float, baseline: float, direction: str) -> float:
    value = candidate - baseline if direction == "HIGHER_IS_BETTER" else baseline - candidate
    return _finite(value, name="candidate-baseline advantage")


def _outcome(value: float, margin: float) -> str:
    _finite(value, name="three-class advantage")
    _finite(margin, name="practical-equivalence margin")
    if value > margin:
        return "BETTER"
    if value < -margin:
        return "WORSE"
    return "EQUIVALENT"


def _evaluate_r0(
    *,
    plan: Mapping[str, Any],
    values: Mapping[str, dict[str, Any]],
    repeats: int,
) -> tuple[list[dict[str, Any]], list[str]]:
    grouped: dict[tuple[str, str, str, str], list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for observation_id, row in plan["rows"].items():
        if row["stage"] == "R0":
            grouped[
                (row["environment_id"], row["case_id"], row["method_id"], row["metric_id"])
            ].append((row["repeat_index"], values[observation_id]))
    rows: list[dict[str, Any]] = []
    reasons: list[str] = []
    for key, records in sorted(grouped.items()):
        environment_id, case_id, method_id, metric_id = key
        records.sort(key=lambda item: item[0])
        metric = plan["metrics"][metric_id]
        numeric = [record["value"] for _, record in records]
        repeat_set_complete = [index for index, _ in records] == list(range(repeats))
        if metric["r0_comparison"] == "ARTIFACT_BITWISE":
            comparison_pass = (
                len({record["normalized_result_sha256"] for _, record in records}) == 1
            )
            tolerance = 0.0
        else:
            spread = _finite(max(numeric) - min(numeric), name="R0 numerical spread")
            tolerance = _finite(
                float.fromhex(metric["r0_absolute_tolerance_hex"])
                + float.fromhex(metric["r0_relative_tolerance_hex"])
                * max(abs(value) for value in numeric),
                name="R0 numerical tolerance",
            )
            comparison_pass = spread <= tolerance
        passed = repeat_set_complete and comparison_pass
        if not passed:
            reasons.append(f"R0_FAILED:{environment_id}:{case_id}:{method_id}:{metric_id}")
        rows.append(
            {
                "case_id": case_id,
                "comparison": metric["r0_comparison"],
                "environment_id": environment_id,
                "method_id": method_id,
                "metric_id": metric_id,
                "passed": passed,
                "repeat_count": len(records),
                "tolerance_hex": tolerance.hex(),
            }
        )
    return rows, reasons


def _evaluate_r1(
    *, plan: Mapping[str, Any], values: Mapping[str, dict[str, Any]], minimum_units: int
) -> tuple[list[dict[str, Any]], dict[tuple[str, str, str], dict[str, Any]], list[str]]:
    by_cell: dict[tuple[str, str, str], dict[str, float]] = defaultdict(dict)
    for observation_id, row in plan["rows"].items():
        if row["stage"] != "R1":
            continue
        key = (row["environment_id"], row["case_id"], row["metric_id"])
        role = plan["methods"][row["method_id"]]["role"]
        by_cell[key][role] = values[observation_id]["value"]
    effects: dict[tuple[str, str, str], dict[str, Any]] = {}
    rows: list[dict[str, Any]] = []
    reasons: list[str] = []
    for key, methods in sorted(by_cell.items()):
        environment_id, case_id, metric_id = key
        if set(methods) != METHOD_ROLES:
            reasons.append(f"R1_INCOMPLETE_PAIR:{environment_id}:{case_id}:{metric_id}")
            continue
        metric = plan["metrics"][metric_id]
        advantage = _advantage(
            methods["CANDIDATE"], methods["STRONGEST_BASELINE"], metric["direction"]
        )
        outcome = _outcome(advantage, float.fromhex(metric["practical_equivalence_margin_hex"]))
        effects[key] = {"advantage": advantage, "methods": methods, "outcome": outcome}
    for environment_id in plan["environments"]:
        for metric_id in plan["metrics"]:
            matching = {
                case_id: effect
                for (environment, case_id, metric), effect in effects.items()
                if (environment, metric) == (environment_id, metric_id)
            }
            independent_units = {
                (
                    plan["cases"][case_id]["scientific_unit_id"],
                    plan["cases"][case_id]["scientific_input_sha256"],
                )
                for case_id in matching
            }
            passed = len(independent_units) >= minimum_units
            if not passed:
                reasons.append(f"R1_INSUFFICIENT_INDEPENDENT_UNITS:{environment_id}:{metric_id}")
            mean = (
                _finite(
                    math.fsum(effect["advantage"] for effect in matching.values()) / len(matching),
                    name="R1 mean advantage",
                )
                if matching
                else None
            )
            rows.append(
                {
                    "environment_id": environment_id,
                    "independent_scientific_unit_count": len(independent_units),
                    "mean_advantage_hex": None if mean is None else mean.hex(),
                    "metric_id": metric_id,
                    "paired_case_count": len(matching),
                    "passed": passed and bool(matching),
                }
            )
    return rows, effects, reasons


def _evaluate_r2(
    *,
    plan: Mapping[str, Any],
    environments: Mapping[str, dict[str, Any]],
    effects: Mapping[tuple[str, str, str], dict[str, Any]],
    runtime_contract: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    rows: list[dict[str, Any]] = []
    reasons: list[str] = []
    for pair in plan["r2_pairs"]:
        left_id = pair["environment_a"]
        right_id = pair["environment_b"]
        classification, mismatch_fields, unclassified = _runtime_classification(
            environments[left_id], environments[right_id], runtime_contract
        )
        for metric_id, metric in plan["metrics"].items():
            left = {
                case_id: effect
                for (environment_id, case_id, metric_name), effect in effects.items()
                if (environment_id, metric_name) == (left_id, metric_id)
            }
            right = {
                case_id: effect
                for (environment_id, case_id, metric_name), effect in effects.items()
                if (environment_id, metric_name) == (right_id, metric_id)
            }
            pair_set_identical = set(left) == set(right) and bool(left)
            category_consistent = True
            advantage_tolerance_pass = True
            method_shift_pass = True
            max_advantage_delta = 0.0
            for case_id in sorted(set(left) & set(right)):
                transition = f"{left[case_id]['outcome']}->{right[case_id]['outcome']}"
                if transition not in metric["allowed_r2_category_transitions"]:
                    category_consistent = False
                first = left[case_id]["advantage"]
                second = right[case_id]["advantage"]
                delta = _finite(abs(first - second), name="R2 advantage delta")
                max_advantage_delta = max(max_advantage_delta, delta)
                tolerance = _finite(
                    float.fromhex(metric["r2_advantage_absolute_tolerance_hex"])
                    + float.fromhex(metric["r2_advantage_relative_tolerance_hex"])
                    * max(abs(first), abs(second)),
                    name="R2 advantage tolerance",
                )
                if delta > tolerance:
                    advantage_tolerance_pass = False
                shift_tolerance = float.fromhex(metric["r2_method_shift_absolute_tolerance_hex"])
                for role in METHOD_ROLES:
                    shift = _finite(
                        abs(left[case_id]["methods"][role] - right[case_id]["methods"][role]),
                        name="R2 method shift",
                    )
                    if shift > shift_tolerance:
                        method_shift_pass = False
            classified = classification != "UNCLASSIFIED_STABLE_IDENTITY_DIFFERENCE"
            passed = (
                pair_set_identical
                and category_consistent
                and advantage_tolerance_pass
                and method_shift_pass
                and classified
            )
            if not pair_set_identical:
                reasons.append(f"R2_PAIR_SET_MISMATCH:{pair['pair_id']}:{metric_id}")
            if not category_consistent:
                reasons.append(f"R2_CATEGORY_TRANSITION_NOT_ALLOWED:{pair['pair_id']}:{metric_id}")
            if not advantage_tolerance_pass:
                reasons.append(f"R2_ADVANTAGE_TOLERANCE_EXCEEDED:{pair['pair_id']}:{metric_id}")
            if not method_shift_pass:
                reasons.append(f"R2_METHOD_SHIFT_EXCEEDED:{pair['pair_id']}:{metric_id}")
            if not classified:
                reasons.append(f"R2_UNCLASSIFIED_RUNTIME_DIFFERENCE:{pair['pair_id']}")
            identical_runtime = classification == "IDENTICAL_STABLE_IDENTITY"
            rows.append(
                {
                    "advantage_tolerance_pass": advantage_tolerance_pass,
                    "category_transition_pass": category_consistent,
                    "different_runtime_robustness_verdict": "NOT_APPLICABLE"
                    if identical_runtime
                    else ("PASS" if passed else "FAIL"),
                    "environment_pair_id": pair["pair_id"],
                    "equivalent_runtime_reproduction_verdict": (
                        ("PASS" if passed else "FAIL") if identical_runtime else "NOT_APPLICABLE"
                    ),
                    "identical_stable_identity": (classification == "IDENTICAL_STABLE_IDENTITY"),
                    "matched_case_count": len(set(left) & set(right)),
                    "max_advantage_delta_hex": max_advantage_delta.hex(),
                    "method_shift_pass": method_shift_pass,
                    "metric_id": metric_id,
                    "pair_set_identical": pair_set_identical,
                    "passed": passed,
                    "runtime_classification": classification,
                    "runtime_mismatch_fields": mismatch_fields,
                    "unclassified_stable_identity_fields": unclassified,
                }
            )
    return rows, reasons


def aggregate(
    *,
    analysis_plan_raw: bytes,
    observations_raw: bytes,
    sensitivity_contract: dict[str, Any],
    sensitivity_contract_raw: bytes,
    runtime_contract: dict[str, Any],
    runtime_contract_raw: bytes,
    preregistry_raw: bytes,
    trusted_preregistry_sha256: str,
    seed_registry_raw: bytes,
    environment_evidence: Mapping[str, tuple[bytes, bytes]],
    method_artifacts: Mapping[str, bytes],
    result_artifacts: Mapping[str, bytes],
    scientific_input_artifacts: Mapping[str, bytes],
    seed_assignment_artifacts: Mapping[str, bytes],
    seed_start_receipts: Mapping[str, bytes],
    workload_spec_artifacts: Mapping[str, bytes],
    qc_artifacts: Mapping[str, bytes] | None = None,
) -> dict[str, Any]:
    """Verify all raw inputs, then calculate R0/R1/R2 engineering-QC verdicts."""

    validate_sensitivity_contract(sensitivity_contract, sensitivity_contract_raw)
    plan = load_json_bytes(analysis_plan_raw, name="analysis plan", require_canonical=True)
    observations = load_json_bytes(
        observations_raw, name="observations manifest", require_canonical=True
    )
    preregistry = load_json_bytes(
        preregistry_raw, name="preregistration registry", require_canonical=True
    )
    seed_registry = load_json_bytes(
        seed_registry_raw, name="seed registry", require_canonical=False
    )
    validate_seed_registry(seed_registry)
    entries = _validate_preregistry(
        preregistry,
        registry_raw=preregistry_raw,
        contract=sensitivity_contract,
        trusted_registry_sha256=trusted_preregistry_sha256,
    )
    validated_plan = _validate_analysis_plan(
        plan,
        plan_raw=analysis_plan_raw,
        contract=sensitivity_contract,
        contract_raw=sensitivity_contract_raw,
        runtime_raw=runtime_contract_raw,
        preregistry_entries=entries,
        seed_registry_raw=seed_registry_raw,
    )
    observation_records, observations_sealed = _validate_observations(
        observations,
        observations_raw=observations_raw,
        plan=validated_plan,
        contract=sensitivity_contract,
        preregistry_raw=preregistry_raw,
    )
    environments = _rebuild_environments(
        evidence=environment_evidence,
        expected_ids=validated_plan["environments"],
        runtime_contract=runtime_contract,
        runtime_contract_raw=runtime_contract_raw,
        source_commit=validated_plan["source_commit"],
        workloads=validated_plan["workloads"],
        verifier=_environment_verifier(),
    )
    environment_result_manifests = _bind_environment_result_manifests(
        plan=validated_plan,
        observation_records=observation_records,
        environments=environments,
        contract=sensitivity_contract,
    )
    results = _validated_artifacts(result_artifacts, name="normalized result artifact")
    assignments = _validated_artifacts(seed_assignment_artifacts, name="seed assignment")
    seed_receipts = _validated_artifacts(seed_start_receipts, name="seed-start receipt")
    qc = _validated_artifacts(qc_artifacts or {}, name="wall-clock QC artifact")
    _validate_raw_artifact_set(
        method_artifacts,
        required={
            digest
            for method in validated_plan["methods"].values()
            for digest in (
                method["implementation_sha256"],
                method["configuration_sha256"],
            )
        },
        name="method implementation/configuration",
    )
    _validate_raw_artifact_set(
        scientific_input_artifacts,
        required={case["scientific_input_sha256"] for case in validated_plan["cases"].values()},
        name="scientific input",
    )
    _validate_raw_artifact_set(
        workload_spec_artifacts,
        required={
            workload["workload_spec_sha256"] for workload in validated_plan["workloads"].values()
        },
        name="workload specification",
    )
    required_assignment_hashes = {
        row["seed_assignment_sha256"] for row in validated_plan["rows"].values()
    }
    _validate_seed_assignments(
        artifacts=assignments,
        required=required_assignment_hashes,
        plan=validated_plan,
        seed_registry=seed_registry,
        seed_registry_raw=seed_registry_raw,
    )
    required_result_hashes = {
        record["result_artifact_sha256"] for record in observation_records.values()
    }
    required_seed_receipts = {
        record["seed_start_receipt_sha256"] for record in observation_records.values()
    }
    if set(results) != required_result_hashes or set(seed_receipts) != required_seed_receipts:
        raise ComputeAuditError("supplied result/seed-start artifacts differ from observations")
    registration_time = _utc(validated_plan["entry"]["registered_at_utc"], name="registration time")
    if any(environment["pre_time"] <= registration_time for environment in environments.values()):
        raise ComputeAuditError("ENV_PRE was collected before or at plan registration")
    values: dict[str, dict[str, Any]] = {}
    used_qc: set[str] = set()
    execution_receipts: dict[tuple[Any, ...], tuple[str, str]] = {}
    nonce_execution: dict[str, tuple[Any, ...]] = {}
    for observation_id, manifest_record in observation_records.items():
        row = validated_plan["rows"][observation_id]
        assignment = assignments[row["seed_assignment_sha256"]][0]
        seed_receipt_sha = manifest_record["seed_start_receipt_sha256"]
        nonce, interpreter_started = _validate_seed_start_receipt(
            seed_receipts[seed_receipt_sha][0],
            expected_row=row,
            plan=validated_plan,
            assignment=assignment,
            registration_time=registration_time,
        )
        execution_key = (
            row["environment_id"],
            row["stage"],
            row["case_id"],
            row["method_id"],
            row["repeat_index"],
        )
        previous = execution_receipts.setdefault(execution_key, (seed_receipt_sha, nonce))
        if previous != (seed_receipt_sha, nonce):
            raise ComputeAuditError("metrics from one execution use different seed-start receipts")
        other_execution = nonce_execution.setdefault(nonce, execution_key)
        if other_execution != execution_key:
            raise ComputeAuditError("process nonce was cloned across distinct executions")
        result, artifact_qc = _validate_result_artifact(
            results[manifest_record["result_artifact_sha256"]][0],
            expected_row=row,
            plan=validated_plan,
            contract=sensitivity_contract,
            registration_time=registration_time,
            expected_process_nonce=nonce,
            interpreter_started=interpreter_started,
            environment_pre_time=environments[row["environment_id"]]["pre_time"],
            environment_post_time=environments[row["environment_id"]]["post_time"],
            qc_artifacts=qc,
        )
        values[observation_id] = result
        used_qc.update(artifact_qc)
    if set(qc) != used_qc:
        raise ComputeAuditError("unreferenced wall-clock QC artifacts were supplied")
    latest_evidence_time = max(
        [record["produced_at"] for record in values.values()]
        + [environment["post_time"] for environment in environments.values()]
    )
    if observations_sealed < latest_evidence_time:
        raise ComputeAuditError("observations were sealed before result or ENV_POST completion")
    r0, r0_reasons = _evaluate_r0(
        plan=validated_plan,
        values=values,
        repeats=sensitivity_contract["minimums"]["r0_repeats_per_cell"],
    )
    r1, effects, r1_reasons = _evaluate_r1(
        plan=validated_plan,
        values=values,
        minimum_units=sensitivity_contract["minimums"]["r1_independent_scientific_units"],
    )
    r2, r2_reasons = _evaluate_r2(
        plan=validated_plan,
        environments=environments,
        effects=effects,
        runtime_contract=runtime_contract,
    )
    reasons = sorted(set(r0_reasons + r1_reasons + r2_reasons))
    report: dict[str, Any] = {
        "analysis_id": validated_plan["analysis_id"],
        "analysis_plan_sha256": validated_plan["plan_sha256"],
        "engineering_qc_only": True,
        "environment_raw_receipt_sha256": {
            environment_id: {
                "env_post": environment["post_raw_sha256"],
                "env_pre": environment["pre_raw_sha256"],
            }
            for environment_id, environment in environments.items()
        },
        "environment_result_manifest_sha256": environment_result_manifests,
        "environment_workload_binding": {
            environment_id: {
                "run_id": environment["pair"]["run_id"],
                "workload_id": environment["pair"]["workload_id"],
                "workload_spec_sha256": environment["pair"]["workload_spec_sha256"],
            }
            for environment_id, environment in environments.items()
        },
        "observations_sha256": sha256_bytes(observations_raw),
        "formal_engineering_qc_pass": False,
        "formal_preregistration_admission": False,
        "overall_engineering_qc_pass": not reasons,
        "preregistration_registry_sha256": sha256_bytes(preregistry_raw),
        "preregistration_evidence_level": "DIAGNOSTIC_EXTERNAL_OPERATOR_SHA256",
        "preregistration_trust_root_provenance": "CALLER_SUPPLIED_DIAGNOSTIC_SHA256",
        "r0_same_machine_repeatability": r0,
        "r1_paired_candidate_baseline": r1,
        "r2_cross_machine_sensitivity": r2,
        "reason_codes": reasons,
        "result_artifact_sha256": sorted(results),
        "runtime_contract_sha256": sha256_bytes(runtime_contract_raw),
        "schema_version": sensitivity_contract["output_schema_version"],
        "scientific_inference_required_separately": True,
        "seed_is_not_a_scientific_replicate": True,
        "sensitivity_contract_sha256": sha256_bytes(sensitivity_contract_raw),
    }
    report["report_sha256"] = sha256_value(report)
    return report


def _hash_path_arg(value: str) -> tuple[str, Path]:
    if "=" not in value:
        raise argparse.ArgumentTypeError("artifact must be SHA256=PATH")
    digest, path = value.split("=", 1)
    try:
        require_sha256(digest, name="artifact hash")
    except ComputeAuditError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    return digest, Path(path)


def _environment_arg(value: str) -> tuple[str, Path, Path]:
    if "=" not in value or "," not in value:
        raise argparse.ArgumentTypeError("environment must be ID=ENV_PRE_PATH,ENV_POST_PATH")
    environment_id, paths = value.split("=", 1)
    pre, post = paths.split(",", 1)
    try:
        require_identifier(environment_id, name="environment id")
    except ComputeAuditError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    return environment_id, Path(pre), Path(post)


def _artifact_args(values: list[tuple[str, Path]] | None) -> dict[str, bytes]:
    artifacts: dict[str, bytes] = {}
    for digest, path in values or []:
        if digest in artifacts:
            raise ComputeAuditError("duplicate artifact hash argument")
        artifacts[digest] = path.read_bytes()
    return artifacts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--analysis-plan", type=Path, required=True)
    parser.add_argument("--observations", type=Path, required=True)
    parser.add_argument("--sensitivity-contract", type=Path, default=DEFAULT_SENSITIVITY_CONTRACT)
    parser.add_argument("--runtime-contract", type=Path, default=DEFAULT_RUNTIME_CONTRACT)
    parser.add_argument("--preregistry", type=Path, default=DEFAULT_PREREGISTRY)
    parser.add_argument("--trusted-preregistry-sha256", required=True)
    parser.add_argument("--seed-registry", type=Path, default=DEFAULT_SEED_REGISTRY)
    parser.add_argument("--environment", type=_environment_arg, action="append", required=True)
    parser.add_argument("--method-artifact", type=_hash_path_arg, action="append", required=True)
    parser.add_argument("--result-artifact", type=_hash_path_arg, action="append", required=True)
    parser.add_argument(
        "--scientific-input-artifact", type=_hash_path_arg, action="append", required=True
    )
    parser.add_argument("--seed-assignment", type=_hash_path_arg, action="append", required=True)
    parser.add_argument("--seed-start-receipt", type=_hash_path_arg, action="append", required=True)
    parser.add_argument(
        "--workload-spec-artifact", type=_hash_path_arg, action="append", required=True
    )
    parser.add_argument("--qc-artifact", type=_hash_path_arg, action="append")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    sensitivity, sensitivity_raw = load_json_file(
        args.sensitivity_contract, name="sensitivity contract", require_canonical=False
    )
    runtime, runtime_raw = load_json_file(
        args.runtime_contract, name="runtime contract", require_canonical=False
    )
    environments: dict[str, tuple[bytes, bytes]] = {}
    for environment_id, pre_path, post_path in args.environment:
        if environment_id in environments:
            raise ComputeAuditError("duplicate environment argument")
        environments[environment_id] = (pre_path.read_bytes(), post_path.read_bytes())
    report = aggregate(
        analysis_plan_raw=args.analysis_plan.read_bytes(),
        observations_raw=args.observations.read_bytes(),
        sensitivity_contract=sensitivity,
        sensitivity_contract_raw=sensitivity_raw,
        runtime_contract=runtime,
        runtime_contract_raw=runtime_raw,
        preregistry_raw=args.preregistry.read_bytes(),
        trusted_preregistry_sha256=args.trusted_preregistry_sha256,
        seed_registry_raw=args.seed_registry.read_bytes(),
        environment_evidence=environments,
        method_artifacts=_artifact_args(args.method_artifact),
        result_artifacts=_artifact_args(args.result_artifact),
        scientific_input_artifacts=_artifact_args(args.scientific_input_artifact),
        seed_assignment_artifacts=_artifact_args(args.seed_assignment),
        seed_start_receipts=_artifact_args(args.seed_start_receipt),
        workload_spec_artifacts=_artifact_args(args.workload_spec_artifact),
        qc_artifacts=_artifact_args(args.qc_artifact),
    )
    raw = canonical_json_bytes(report)
    if args.output is None:
        sys.stdout.buffer.write(raw)
    else:
        write_exclusive(args.output, raw)
        sys.stdout.write(f"{report['report_sha256']}\n")
    return 0 if report["overall_engineering_qc_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
