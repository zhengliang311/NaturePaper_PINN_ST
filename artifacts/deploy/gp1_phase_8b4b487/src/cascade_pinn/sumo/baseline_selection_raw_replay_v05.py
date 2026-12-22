"""Exact native-SUMO replay for a non-authorizing baseline-selection candidate.

This module ranks only the methods in one frozen comparator universe.  It
derives every calibration score from native SUMO artifacts, uses exact rational
arithmetic, and never accepts a runner-reported scalar.  The resulting object
is a candidate for a later externally signed chronology commit; by itself it
does not establish chronology, execution authority, formal admission, or
scientific inference.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, fields
from fractions import Fraction
from pathlib import Path
from typing import Any

from .campaign_manifest_v05 import canonical_json_bytes
from .native_result_adapter import (
    EXPECTED_PAIRED_EVENT_CONTRACT_SHA256 as NATIVE_ADAPTER_CONTRACT_SHA256,
)
from .native_result_adapter import REPORT_SCHEMA_VERSION as NATIVE_RECEIPT_SCHEMA_VERSION
from .native_result_adapter import (
    SumoNativeResultAdapterError,
    SumoNativeResultEvidence,
    derive_native_result_receipt,
)

ROOT = Path(__file__).resolve().parents[3]
CONTRACT_RELATIVE_PATH = (
    "configs/environments/t2_baseline_selection_raw_replay_contract_v0.5.json"
)
DEFAULT_CONTRACT = ROOT / CONTRACT_RELATIVE_PATH
NATIVE_ADAPTER_CONTRACT_RELATIVE_PATH = (
    "configs/physics/sumo_native_result_adapter_paired_event_contract_v0.2.json"
)
DEFAULT_NATIVE_ADAPTER_CONTRACT = ROOT / NATIVE_ADAPTER_CONTRACT_RELATIVE_PATH

CONTRACT_SCHEMA_VERSION = "T2-BASELINE-SELECTION-RAW-REPLAY-CONTRACT-v0.5.0"
REGISTRY_SCHEMA_VERSION = "T2-BASELINE-COMPARATOR-REGISTRY-v0.5.0"
ROSTER_SCHEMA_VERSION = "T2-BASELINE-CALIBRATION-ROSTER-v0.5.0"
CASE_SPEC_SCHEMA_VERSION = "T2-BASELINE-CALIBRATION-CASE-SPECIFICATION-v0.5.0"
RANDOM_SEED_SPEC_SCHEMA_VERSION = "T2-BASELINE-RANDOM-SEED-SPECIFICATION-v0.5.0"
PLANNED_ROUTE_PLAN_SCHEMA_VERSION = "T2-BASELINE-PLANNED-ROUTE-PLAN-v0.5.0"
SUMO_COMMAND_SPEC_SCHEMA_VERSION = (
    "T2-BASELINE-SUMO-COMMAND-SPECIFICATION-v0.5.0"
)
SCIENTIFIC_INPUT_SCHEMA_VERSION = "T2-BASELINE-CALIBRATION-SCIENTIFIC-INPUT-v0.5.0"
MAIN_TEMPLATE_SCHEMA_VERSION = "T2-MAIN-EXPERIMENT-TEMPLATE-v0.5.0"
OUTPUT_SCHEMA_VERSION = "T2-BASELINE-SELECTION-RAW-REPLAY-CANDIDATE-v0.5.0"
OUTPUT_STATUS = "RAW_NATIVE_REPLAY_COMPLETE_EXTERNAL_CHRONOLOGY_ABSENT_NON_AUTHORIZING"
PRIMARY_METRIC_ID = "planned_demand_finite_horizon_system_time_lower_bound_sum_ms"
AGGREGATION_RULE = (
    "EXACT_RATIONAL_REPEAT_MEAN_THEN_PREREGISTERED_SCIENTIFIC_UNIT_WEIGHTED_MEAN"
)
PRIMARY_RANKING_RULE = (
    "LOWEST_WEIGHTED_NOMINAL_EVENT_ARM_MEAN_AMONG_FULLY_FEASIBLE_METHODS"
)
TIE_BREAK_RULE = "ASCENDING_ASCII_BYTE_ORDER"
SELECTION_SCOPE = (
    "PRIMARY_NOMINAL_EVENT_ARM_PERFORMANCE_COMPARATOR_WITHIN_FROZEN_FEASIBLE_UNIVERSE"
)
ALGORITHMIC_REPEAT_TYPE = "CONTROLLER_INITIALIZATION_ONLY"
EXPECTED_CONTRACT_RAW_SHA256 = "731ff24358d2f6c086d21e3e7bd7bce6eb685cd00770dccf2080fb05534522e2"

SOURCE_PATHS = (
    CONTRACT_RELATIVE_PATH,
    NATIVE_ADAPTER_CONTRACT_RELATIVE_PATH,
    "src/cascade_pinn/sumo/campaign_manifest_v05.py",
    "src/cascade_pinn/sumo/native_result_adapter.py",
    "src/cascade_pinn/sumo/baseline_selection_raw_replay_v05.py",
)

MAX_CONTRACT_BYTES = 2_000_000
MAX_REGISTRY_BYTES = 4_000_000
MAX_ROSTER_BYTES = 8_000_000
MAX_MAIN_TEMPLATE_BYTES = 32_000_000
MAX_COMPARATOR_ARTIFACT_BYTES = 64_000_000
MAX_COMPARATOR_ARTIFACT_TOTAL_BYTES = 512_000_000
MAX_NATIVE_EVIDENCE_TOTAL_BYTES = 2_147_483_648
MAX_OUTPUT_BYTES = 16_000_000
MAX_COMPARATORS = 128
MAX_CASES = 4096
MAX_EXECUTIONS = 8192

LOCKED_DESIGN_ARTIFACT_ROLES = (
    "analysis_plan",
    "candidate_artifact_manifest",
    "eligibility_policy",
    "inference_and_multiplicity_policy",
    "locked_case_roster",
    "locked_scientific_unit_weights",
    "split_purge_embargo_manifest",
    "statistical_code_manifest",
    "terminal_horizon_and_sensitivity_plan",
)

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,255}\Z", flags=re.ASCII)
_COMMIT = re.compile(r"[0-9a-f]{40}\Z", flags=re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)


class BaselineSelectionRawReplayV05Error(ValueError):
    """Raised when the frozen universe or native calibration replay drifts."""


@dataclass(frozen=True, slots=True)
class BaselineSelectionRawEvidenceV05:
    """All exact raw evidence needed to derive one selection candidate."""

    comparator_registry_raw: bytes
    calibration_roster_raw: bytes
    main_experiment_template_raw: bytes
    locked_design_artifact_raw_by_role: Mapping[str, bytes]
    calibration_case_specification_raw_by_case: Mapping[str, bytes]
    road_network_raw_by_case: Mapping[str, bytes]
    traffic_demand_raw_by_case: Mapping[str, bytes]
    planned_route_vehicle_plan_raw_by_case: Mapping[str, bytes]
    extreme_event_specification_raw_by_case: Mapping[str, bytes]
    signal_control_evaluation_specification_raw_by_case: Mapping[str, bytes]
    random_seed_specification_raw_by_case: Mapping[str, bytes]
    sumo_configuration_raw_by_case: Mapping[str, bytes]
    sumo_command_specification_raw_by_case: Mapping[str, bytes]
    comparator_configuration_raw_by_method: Mapping[str, bytes]
    comparator_dependency_lock_raw_by_method: Mapping[str, bytes]
    comparator_implementation_artifact_raw_by_method: Mapping[str, bytes]
    comparator_budget_specification_raw_by_method: Mapping[str, bytes]
    comparator_build_manifest_raw_by_method: Mapping[str, bytes]
    comparator_entrypoint_argv_raw_by_method: Mapping[str, bytes]
    scientific_input_manifest_raw_by_execution_id: Mapping[str, bytes]
    native_evidence_by_execution_id: Mapping[str, SumoNativeResultEvidence]


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("hash input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _payload_sha256(value: object) -> str:
    return _sha256(canonical_json_bytes(value))


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BaselineSelectionRawReplayV05Error(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise BaselineSelectionRawReplayV05Error(f"non-finite JSON constant is forbidden: {value}")


def _reject_float(value: str) -> None:
    raise BaselineSelectionRawReplayV05Error(f"JSON float is forbidden: {value}")


def _strict_object(
    raw: bytes,
    *,
    name: str,
    maximum_bytes: int,
    canonical_required: bool = True,
) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum_bytes:
        raise BaselineSelectionRawReplayV05Error(f"{name} must be nonempty bounded exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise BaselineSelectionRawReplayV05Error(
            f"{name} must be BOM-free UTF-8 with one terminal LF"
        )
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_reject_float,
        )
    except BaselineSelectionRawReplayV05Error:
        raise
    except (RecursionError, UnicodeDecodeError, ValueError) as error:
        raise BaselineSelectionRawReplayV05Error(f"{name} is not strict JSON") from error
    if type(value) is not dict or unicodedata.normalize("NFC", text) != text:
        raise BaselineSelectionRawReplayV05Error(f"{name} is not a normalized JSON object")
    if canonical_required and canonical_json_bytes(value) != raw:
        raise BaselineSelectionRawReplayV05Error(f"{name} is not canonical JSON")
    return value


def _exact_keys(value: object, expected: tuple[str, ...], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != set(expected):
        raise BaselineSelectionRawReplayV05Error(f"{name} has missing or additional fields")
    return value


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _IDENTIFIER.fullmatch(value) is None:
        raise BaselineSelectionRawReplayV05Error(f"{name} is not a canonical identifier")
    return value


def _sha256_value(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise BaselineSelectionRawReplayV05Error(f"{name} is not lowercase SHA-256")
    return value


def _source_commit(value: object) -> str:
    if type(value) is not str or _COMMIT.fullmatch(value) is None:
        raise BaselineSelectionRawReplayV05Error(
            "generator_source_commit must be one lowercase 40-character Git commit"
        )
    return value


def _positive_int(value: object, *, name: str) -> int:
    if type(value) is not int or value < 1:
        raise BaselineSelectionRawReplayV05Error(f"{name} must be a positive integer")
    return value


def _nonnegative_int(value: object, *, name: str) -> int:
    if type(value) is not int or value < 0:
        raise BaselineSelectionRawReplayV05Error(f"{name} must be a nonnegative integer")
    return value


def _fraction_value(
    value: object,
    *,
    name: str,
    minimum: Fraction | None = None,
    maximum: Fraction | None = None,
) -> Fraction:
    row = _exact_keys(value, ("denominator", "numerator"), name=name)
    denominator = _positive_int(row["denominator"], name=f"{name} denominator")
    numerator = _nonnegative_int(row["numerator"], name=f"{name} numerator")
    result = Fraction(numerator, denominator)
    if result.denominator != denominator or result.numerator != numerator:
        raise BaselineSelectionRawReplayV05Error(f"{name} must be a reduced exact fraction")
    if minimum is not None and result < minimum:
        raise BaselineSelectionRawReplayV05Error(f"{name} is below its allowed minimum")
    if maximum is not None and result > maximum:
        raise BaselineSelectionRawReplayV05Error(f"{name} exceeds its allowed maximum")
    return result


def _raw_mapping(
    value: Mapping[str, bytes],
    *,
    expected_keys: set[str],
    name: str,
) -> dict[str, bytes]:
    if type(value) is not dict or set(value) != expected_keys:
        raise BaselineSelectionRawReplayV05Error(f"{name} differs from the frozen key set")
    result: dict[str, bytes] = {}
    for key in sorted(value):
        _identifier(key, name=f"{name} key")
        raw = value[key]
        if type(raw) is not bytes or not raw or len(raw) > MAX_COMPARATOR_ARTIFACT_BYTES:
            raise BaselineSelectionRawReplayV05Error(f"{name} contains invalid raw bytes")
        result[key] = raw
    return result


def _validate_contract(raw: bytes) -> dict[str, Any]:
    if _sha256(raw) != EXPECTED_CONTRACT_RAW_SHA256:
        raise BaselineSelectionRawReplayV05Error("baseline-selection contract bytes differ")
    contract = _strict_object(
        raw,
        name="baseline-selection contract",
        maximum_bytes=MAX_CONTRACT_BYTES,
        canonical_required=False,
    )
    admission = contract.get("admission_policy", {})
    if (
        contract.get("schema_version") != CONTRACT_SCHEMA_VERSION
        or contract.get("status")
        != "SOFTWARE_RAW_REPLAY_IMPLEMENTED_EXTERNAL_CHRONOLOGY_AND_STREAMING_ADAPTER_ABSENT"
        or set(admission)
        != {
            "authorizes_pinn_execution",
            "authorizes_sumo_execution",
            "formal_baseline_selection_admission",
            "production_baseline_selection_established",
            "scientific_inference_supported",
        }
        or any(value is not False for value in admission.values())
        or contract.get("metric_policy", {}).get("primary_metric_id") != PRIMARY_METRIC_ID
        or contract.get("metric_policy", {}).get("aggregation_rule") != AGGREGATION_RULE
        or contract.get("metric_policy", {}).get("primary_ranking_rule")
        != PRIMARY_RANKING_RULE
        or contract.get("metric_policy", {}).get("tie_break_rule") != TIE_BREAK_RULE
        or contract.get("selection_claim_policy", {}).get("allowed_scope")
        != SELECTION_SCOPE
        or contract.get("output_policy", {}).get("schema_version") != OUTPUT_SCHEMA_VERSION
        or contract.get("output_policy", {}).get("status") != OUTPUT_STATUS
        or contract.get("native_adapter_policy", {}).get("contract_raw_sha256")
        != NATIVE_ADAPTER_CONTRACT_SHA256
        or contract.get("native_adapter_policy", {}).get("contract_relative_path")
        != NATIVE_ADAPTER_CONTRACT_RELATIVE_PATH
        or contract.get("native_adapter_policy", {}).get("source_raw_sha256")
        != _sha256((ROOT / "src/cascade_pinn/sumo/native_result_adapter.py").read_bytes())
        or contract.get("native_adapter_policy", {}).get("source_relative_path")
        != "src/cascade_pinn/sumo/native_result_adapter.py"
        or contract.get("native_adapter_policy", {}).get("city_scale_streaming_v0_3_implemented")
        is not False
        or contract.get("machine_binding_policy", {}).get(
            "formal_cross_machine_equivalence_established"
        )
        is not False
        or contract.get("chronology_policy", {}).get("trusted_external_chronology_established")
        is not False
        or contract.get("actuation_and_input_consumption_policy", {}).get(
            "extreme_event_actuation_and_readback_closure_established"
        )
        is not False
        or contract.get("actuation_and_input_consumption_policy", {}).get(
            "traffic_signal_control_action_closure_established"
        )
        is not False
    ):
        raise BaselineSelectionRawReplayV05Error("baseline-selection contract semantics differ")
    return contract


def _registry(
    raw: bytes,
    *,
    evidence: BaselineSelectionRawEvidenceV05,
    generator_source_commit: str,
) -> tuple[dict[str, Any], dict[str, dict[str, str]]]:
    registry = _strict_object(raw, name="comparator registry", maximum_bytes=MAX_REGISTRY_BYTES)
    _exact_keys(
        registry,
        ("comparator_universe_id", "comparators", "frozen_source_commit", "schema_version"),
        name="comparator registry",
    )
    if registry["schema_version"] != REGISTRY_SCHEMA_VERSION:
        raise BaselineSelectionRawReplayV05Error("comparator registry schema differs")
    _identifier(registry["comparator_universe_id"], name="comparator universe id")
    if _source_commit(registry["frozen_source_commit"]) != generator_source_commit:
        raise BaselineSelectionRawReplayV05Error("comparator registry source commit differs")
    rows = registry["comparators"]
    if type(rows) is not list or not (2 <= len(rows) <= MAX_COMPARATORS):
        raise BaselineSelectionRawReplayV05Error("comparator universe cardinality is invalid")
    comparators: dict[str, dict[str, str]] = {}
    keys = (
        "budget_specification_raw_sha256",
        "build_manifest_raw_sha256",
        "configuration_raw_sha256",
        "dependency_lock_raw_sha256",
        "entrypoint_argv_raw_sha256",
        "implementation_artifact_raw_sha256",
        "method_id",
    )
    for index, item in enumerate(rows):
        row = _exact_keys(item, keys, name=f"comparator row {index}")
        method_id = _identifier(row["method_id"], name="comparator method id")
        for field in keys[:-1]:
            _sha256_value(row[field], name=f"comparator {field}")
        comparators[method_id] = dict(row)
    if list(comparators) != sorted(comparators) or len(comparators) != len(rows):
        raise BaselineSelectionRawReplayV05Error(
            "comparator rows must be sorted and unique by method id"
        )
    methods = set(comparators)
    mappings = (
        (
            evidence.comparator_configuration_raw_by_method,
            "configuration_raw_sha256",
            "comparator configuration evidence",
        ),
        (
            evidence.comparator_dependency_lock_raw_by_method,
            "dependency_lock_raw_sha256",
            "comparator dependency-lock evidence",
        ),
        (
            evidence.comparator_implementation_artifact_raw_by_method,
            "implementation_artifact_raw_sha256",
            "comparator implementation evidence",
        ),
        (
            evidence.comparator_budget_specification_raw_by_method,
            "budget_specification_raw_sha256",
            "comparator budget evidence",
        ),
        (
            evidence.comparator_build_manifest_raw_by_method,
            "build_manifest_raw_sha256",
            "comparator build-manifest evidence",
        ),
        (
            evidence.comparator_entrypoint_argv_raw_by_method,
            "entrypoint_argv_raw_sha256",
            "comparator entrypoint evidence",
        ),
    )
    total = 0
    for raw_mapping, field, name in mappings:
        exact = _raw_mapping(raw_mapping, expected_keys=methods, name=name)
        total += sum(len(raw_value) for raw_value in exact.values())
        for method_id, raw_value in exact.items():
            if _sha256(raw_value) != comparators[method_id][field]:
                raise BaselineSelectionRawReplayV05Error(f"{name} raw hash differs")
    if total > MAX_COMPARATOR_ARTIFACT_TOTAL_BYTES:
        raise BaselineSelectionRawReplayV05Error("comparator artifact evidence exceeds total cap")
    return registry, comparators


def _roster(
    raw: bytes,
    *,
    registry_raw: bytes,
    main_template_raw: bytes,
    method_ids: list[str],
    generator_source_commit: str,
) -> tuple[
    dict[str, Any],
    list[dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, Any],
]:
    roster = _strict_object(raw, name="calibration roster", maximum_bytes=MAX_ROSTER_BYTES)
    _exact_keys(
        roster,
        (
            "calibration_cases",
            "comparator_registry_raw_sha256",
            "eligibility_policy",
            "execution_records",
            "frozen_source_commit",
            "main_experiment_template_raw_sha256",
            "roster_id",
            "schema_version",
        ),
        name="calibration roster",
    )
    if roster["schema_version"] != ROSTER_SCHEMA_VERSION:
        raise BaselineSelectionRawReplayV05Error("calibration roster schema differs")
    _identifier(roster["roster_id"], name="calibration roster id")
    if _source_commit(roster["frozen_source_commit"]) != generator_source_commit:
        raise BaselineSelectionRawReplayV05Error("calibration roster source commit differs")
    if roster["comparator_registry_raw_sha256"] != _sha256(registry_raw):
        raise BaselineSelectionRawReplayV05Error("calibration roster registry binding differs")
    if roster["main_experiment_template_raw_sha256"] != _sha256(main_template_raw):
        raise BaselineSelectionRawReplayV05Error("main-experiment template binding differs")
    eligibility_raw = _exact_keys(
        roster["eligibility_policy"],
        (
            "maximum_failed_vehicle_fraction_per_case",
            "maximum_no_event_excess_per_repeat_case_ms_per_planned_vehicle",
            "maximum_no_event_excess_per_scientific_unit_mean_ms_per_planned_vehicle",
            "maximum_no_event_excess_weighted_mean_ms_per_planned_vehicle",
            "maximum_weighted_no_event_mean_ms_per_planned_vehicle",
            "minimum_completion_rate_per_case",
            "no_event_guard_reference_method_id",
        ),
        name="calibration eligibility policy",
    )
    eligibility = {
        "maximum_failed_vehicle_fraction_per_case": _fraction_value(
            eligibility_raw["maximum_failed_vehicle_fraction_per_case"],
            name="maximum failed-vehicle fraction",
            maximum=Fraction(1),
        ),
        "maximum_no_event_excess_per_repeat_case_ms_per_planned_vehicle": _fraction_value(
            eligibility_raw[
                "maximum_no_event_excess_per_repeat_case_ms_per_planned_vehicle"
            ],
            name="maximum no-event excess per repeat case",
        ),
        "maximum_no_event_excess_per_scientific_unit_mean_ms_per_planned_vehicle": (
            _fraction_value(
                eligibility_raw[
                    "maximum_no_event_excess_per_scientific_unit_mean_ms_per_planned_vehicle"
                ],
                name="maximum no-event excess per scientific-unit mean",
            )
        ),
        "maximum_no_event_excess_weighted_mean_ms_per_planned_vehicle": _fraction_value(
            eligibility_raw[
                "maximum_no_event_excess_weighted_mean_ms_per_planned_vehicle"
            ],
            name="maximum no-event excess weighted mean",
        ),
        "maximum_weighted_no_event_mean_ms_per_planned_vehicle": _fraction_value(
            eligibility_raw["maximum_weighted_no_event_mean_ms_per_planned_vehicle"],
            name="maximum weighted no-event mean",
        ),
        "minimum_completion_rate_per_case": _fraction_value(
            eligibility_raw["minimum_completion_rate_per_case"],
            name="minimum completion rate",
            maximum=Fraction(1),
        ),
        "no_event_guard_reference_method_id": _identifier(
            eligibility_raw["no_event_guard_reference_method_id"],
            name="no-event guard reference method id",
        ),
    }
    if eligibility["no_event_guard_reference_method_id"] not in method_ids:
        raise BaselineSelectionRawReplayV05Error(
            "no-event guard reference method is outside the frozen comparator universe"
        )
    if eligibility["minimum_completion_rate_per_case"] <= 0:
        raise BaselineSelectionRawReplayV05Error(
            "minimum completion rate must be scientifically non-vacuous"
        )
    if eligibility["maximum_failed_vehicle_fraction_per_case"] >= 1:
        raise BaselineSelectionRawReplayV05Error(
            "maximum failed-vehicle fraction must be scientifically non-vacuous"
        )
    if eligibility["maximum_weighted_no_event_mean_ms_per_planned_vehicle"] <= 0:
        raise BaselineSelectionRawReplayV05Error(
            "maximum weighted no-event mean must be strictly positive"
        )
    cases = roster["calibration_cases"]
    if type(cases) is not list or not (1 <= len(cases) <= MAX_CASES):
        raise BaselineSelectionRawReplayV05Error("calibration case cardinality is invalid")
    case_rows: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(cases):
        row = _exact_keys(
            item,
            (
                "calibration_case_id",
                "algorithmic_repeat_id",
                "algorithmic_repeat_type",
                "case_specification_raw_sha256",
                "city_id",
                "event_arm",
                "parent_event_cluster_id",
                "scientific_unit_id",
                "split_role",
                "traffic_demand_replicate_id",
                "unit_weight",
            ),
            name=f"calibration case {index}",
        )
        case_id = _identifier(row["calibration_case_id"], name="calibration case id")
        _sha256_value(
            row["case_specification_raw_sha256"],
            name="calibration case-specification raw hash",
        )
        if row["split_role"] != "CALIBRATION":
            raise BaselineSelectionRawReplayV05Error(
                "calibration roster contains a locked or unknown split"
            )
        for field in (
            "algorithmic_repeat_id",
            "city_id",
            "parent_event_cluster_id",
            "scientific_unit_id",
            "traffic_demand_replicate_id",
        ):
            _identifier(row[field], name=f"calibration case {field}")
        if row["algorithmic_repeat_type"] != ALGORITHMIC_REPEAT_TYPE:
            raise BaselineSelectionRawReplayV05Error(
                "calibration case algorithmic-repeat type differs"
            )
        if row["event_arm"] not in {"EVENT", "NO_EVENT"}:
            raise BaselineSelectionRawReplayV05Error("calibration case event arm differs")
        normalized = dict(row)
        normalized["unit_weight"] = _fraction_value(
            row["unit_weight"], name="scientific-unit weight"
        )
        if normalized["unit_weight"] <= 0:
            raise BaselineSelectionRawReplayV05Error(
                "scientific-unit weight must be strictly positive"
            )
        case_rows[case_id] = normalized
    case_order = [
        (
            row["scientific_unit_id"],
            row["algorithmic_repeat_id"],
            row["event_arm"],
            case_id,
        )
        for case_id, row in case_rows.items()
    ]
    if case_order != sorted(case_order) or len(case_rows) != len(cases):
        raise BaselineSelectionRawReplayV05Error(
            "calibration cases must be sorted and unique by unit, repeat, and event arm"
        )
    case_ids = list(case_rows)
    unit_rows: dict[str, list[dict[str, Any]]] = {}
    for row in case_rows.values():
        unit_rows.setdefault(row["scientific_unit_id"], []).append(row)
    repeat_roster: tuple[str, ...] | None = None
    unit_weights: dict[str, Fraction] = {}
    for unit_id, rows_for_unit in unit_rows.items():
        repeated_metadata = (
            "algorithmic_repeat_type",
            "city_id",
            "parent_event_cluster_id",
            "traffic_demand_replicate_id",
            "unit_weight",
        )
        if any(
            row[field] != rows_for_unit[0][field]
            for row in rows_for_unit[1:]
            for field in repeated_metadata
        ):
            raise BaselineSelectionRawReplayV05Error(
                "scientific-unit hierarchy or weight changes across paired cases"
            )
        observed_pairs = [
            (row["algorithmic_repeat_id"], row["event_arm"]) for row in rows_for_unit
        ]
        repeats = tuple(sorted({item[0] for item in observed_pairs}))
        expected_pairs = [
            (repeat_id, arm) for repeat_id in repeats for arm in ("EVENT", "NO_EVENT")
        ]
        if observed_pairs != expected_pairs:
            raise BaselineSelectionRawReplayV05Error(
                "each scientific-unit repeat must contain exactly EVENT and NO_EVENT"
            )
        if repeat_roster is None:
            repeat_roster = repeats
        elif repeats != repeat_roster:
            raise BaselineSelectionRawReplayV05Error(
                "algorithmic-repeat roster differs across scientific units"
            )
        unit_weights[unit_id] = rows_for_unit[0]["unit_weight"]
    if sum(unit_weights.values(), Fraction()) != 1:
        raise BaselineSelectionRawReplayV05Error("scientific-unit weights must sum exactly to one")
    rows = roster["execution_records"]
    if type(rows) is not list or len(rows) > MAX_EXECUTIONS:
        raise BaselineSelectionRawReplayV05Error("calibration execution cardinality is invalid")
    expected_coordinates = [
        (method_id, case_id) for method_id in method_ids for case_id in case_ids
    ]
    observed_coordinates: list[tuple[str, str]] = []
    execution_ids: list[str] = []
    authority_hashes: list[str] = []
    input_manifest_hashes: list[str] = []
    namespace_hashes: list[str] = []
    expected_keys = (
        "attempt_id",
        "attempt_index",
        "attempt_policy_id",
        "calibration_case_id",
        "execution_id",
        "expected_run_authority_raw_sha256",
        "expected_scientific_input_manifest_raw_sha256",
        "method_id",
        "output_namespace_sha256",
    )
    normalized_rows: list[dict[str, Any]] = []
    attempt_ids: list[str] = []
    for index, item in enumerate(rows):
        row = _exact_keys(item, expected_keys, name=f"calibration execution {index}")
        case_id = _identifier(row["calibration_case_id"], name="execution calibration case id")
        method_id = _identifier(row["method_id"], name="execution method id")
        execution_id = _identifier(row["execution_id"], name="calibration execution id")
        attempt_id = _identifier(row["attempt_id"], name="calibration attempt id")
        if (
            type(row["attempt_index"]) is not int
            or row["attempt_index"] != 1
            or row["attempt_policy_id"] != "ONE_FROZEN_ATTEMPT_PER_METHOD_CASE_v0.5"
        ):
            raise BaselineSelectionRawReplayV05Error("calibration attempt policy differs")
        _sha256_value(
            row["expected_run_authority_raw_sha256"],
            name="expected run-authority raw hash",
        )
        _sha256_value(
            row["expected_scientific_input_manifest_raw_sha256"],
            name="expected scientific-input-manifest raw hash",
        )
        _sha256_value(row["output_namespace_sha256"], name="expected output namespace hash")
        observed_coordinates.append((method_id, case_id))
        execution_ids.append(execution_id)
        attempt_ids.append(attempt_id)
        authority_hashes.append(row["expected_run_authority_raw_sha256"])
        input_manifest_hashes.append(row["expected_scientific_input_manifest_raw_sha256"])
        namespace_hashes.append(row["output_namespace_sha256"])
        normalized_rows.append(dict(row))
    if observed_coordinates != expected_coordinates:
        raise BaselineSelectionRawReplayV05Error(
            "calibration executions are not the complete frozen method-by-case product"
        )
    unique_fields = (
        (execution_ids, "calibration execution ids"),
        (attempt_ids, "calibration attempt ids"),
        (authority_hashes, "run-authority hashes"),
        (input_manifest_hashes, "scientific-input-manifest hashes"),
        (namespace_hashes, "output namespace hashes"),
    )
    for values, name in unique_fields:
        if len(values) != len(set(values)):
            raise BaselineSelectionRawReplayV05Error(f"{name} are not unique")
    return roster, normalized_rows, case_rows, eligibility


def _case_specifications(
    *,
    evidence: BaselineSelectionRawEvidenceV05,
    case_rows: Mapping[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    case_ids = set(case_rows)
    specification_raw = _raw_mapping(
        evidence.calibration_case_specification_raw_by_case,
        expected_keys=case_ids,
        name="calibration case-specification evidence",
    )
    artifact_bindings = (
        (
            evidence.road_network_raw_by_case,
            "road_network_raw_sha256",
            "road-network evidence",
        ),
        (
            evidence.traffic_demand_raw_by_case,
            "traffic_demand_raw_sha256",
            "traffic-demand evidence",
        ),
        (
            evidence.planned_route_vehicle_plan_raw_by_case,
            "planned_route_vehicle_plan_raw_sha256",
            "planned-route-plan evidence",
        ),
        (
            evidence.extreme_event_specification_raw_by_case,
            "extreme_event_specification_raw_sha256",
            "extreme-event-specification evidence",
        ),
        (
            evidence.signal_control_evaluation_specification_raw_by_case,
            "signal_control_evaluation_specification_raw_sha256",
            "signal-control-evaluation-specification evidence",
        ),
        (
            evidence.random_seed_specification_raw_by_case,
            "random_seed_specification_raw_sha256",
            "random-seed-specification evidence",
        ),
        (
            evidence.sumo_configuration_raw_by_case,
            "sumo_configuration_raw_sha256",
            "SUMO-configuration evidence",
        ),
        (
            evidence.sumo_command_specification_raw_by_case,
            "sumo_command_specification_raw_sha256",
            "SUMO-command-specification evidence",
        ),
    )
    exact_artifacts = [
        (_raw_mapping(raw, expected_keys=case_ids, name=name), field, name)
        for raw, field, name in artifact_bindings
    ]
    total = sum(len(raw) for raw in specification_raw.values()) + sum(
        len(raw) for mapping, _, _ in exact_artifacts for raw in mapping.values()
    )
    if total > MAX_COMPARATOR_ARTIFACT_TOTAL_BYTES:
        raise BaselineSelectionRawReplayV05Error("calibration case evidence exceeds total cap")

    keys = (
        "algorithmic_repeat_id",
        "algorithmic_repeat_type",
        "calibration_case_id",
        "city_id",
        "event_arm",
        "extreme_event_specification_raw_sha256",
        "parent_event_cluster_id",
        "planned_route_vehicle_plan_raw_sha256",
        "random_seed_specification_raw_sha256",
        "road_network_raw_sha256",
        "schema_version",
        "scientific_unit_id",
        "signal_control_evaluation_specification_raw_sha256",
        "start_time_ms",
        "step_length_ms",
        "sumo_command_specification_raw_sha256",
        "sumo_configuration_raw_sha256",
        "terminal_time_ms",
        "traffic_demand_raw_sha256",
        "traffic_demand_replicate_id",
    )
    result: dict[str, dict[str, Any]] = {}
    for case_id in sorted(case_rows):
        raw = specification_raw[case_id]
        if _sha256(raw) != case_rows[case_id]["case_specification_raw_sha256"]:
            raise BaselineSelectionRawReplayV05Error("calibration case-specification hash differs")
        spec = _exact_keys(
            _strict_object(
                raw,
                name="calibration case specification",
                maximum_bytes=MAX_COMPARATOR_ARTIFACT_BYTES,
            ),
            keys,
            name="calibration case specification",
        )
        if spec["schema_version"] != CASE_SPEC_SCHEMA_VERSION:
            raise BaselineSelectionRawReplayV05Error(
                "calibration case-specification schema differs"
            )
        roster_row = case_rows[case_id]
        for field in (
            "algorithmic_repeat_id",
            "algorithmic_repeat_type",
            "calibration_case_id",
            "city_id",
            "event_arm",
            "parent_event_cluster_id",
            "scientific_unit_id",
            "traffic_demand_replicate_id",
        ):
            if spec[field] != roster_row[field]:
                raise BaselineSelectionRawReplayV05Error(
                    "calibration case specification differs from the frozen roster"
                )
        start = _nonnegative_int(spec["start_time_ms"], name="case start time")
        step = _positive_int(spec["step_length_ms"], name="case step length")
        terminal = _positive_int(spec["terminal_time_ms"], name="case terminal time")
        if terminal <= start or (terminal - start) % step:
            raise BaselineSelectionRawReplayV05Error("calibration case time grid is invalid")
        for mapping, field, name in exact_artifacts:
            _sha256_value(spec[field], name=f"case specification {field}")
            if _sha256(mapping[case_id]) != spec[field]:
                raise BaselineSelectionRawReplayV05Error(f"{name} raw hash differs")
        event_specification = _exact_keys(
            _strict_object(
                exact_artifacts[3][0][case_id],
                name="extreme-event specification",
                maximum_bytes=MAX_COMPARATOR_ARTIFACT_BYTES,
            ),
            ("event_arm", "records", "schema_version"),
            name="extreme-event specification",
        )
        if (
            event_specification["schema_version"]
            != "T2-BASELINE-EXTREME-EVENT-SPECIFICATION-v0.5.0"
            or event_specification["event_arm"] != spec["event_arm"]
            or type(event_specification["records"]) is not list
            or (spec["event_arm"] == "EVENT" and not event_specification["records"])
            or (spec["event_arm"] == "NO_EVENT" and event_specification["records"] != [])
        ):
            raise BaselineSelectionRawReplayV05Error(
                "extreme-event specification does not match the frozen event arm"
            )
        random_seed_specification = _exact_keys(
            _strict_object(
                exact_artifacts[5][0][case_id],
                name="random-seed specification",
                maximum_bytes=MAX_COMPARATOR_ARTIFACT_BYTES,
            ),
            (
                "algorithmic_initialization_seed",
                "event_realization_seed",
                "route_choice_seed",
                "schema_version",
                "sumo_simulation_seed",
                "traffic_demand_seed",
            ),
            name="random-seed specification",
        )
        if random_seed_specification["schema_version"] != RANDOM_SEED_SPEC_SCHEMA_VERSION:
            raise BaselineSelectionRawReplayV05Error(
                "random-seed specification schema differs"
            )
        for field in (
            "algorithmic_initialization_seed",
            "event_realization_seed",
            "route_choice_seed",
            "sumo_simulation_seed",
            "traffic_demand_seed",
        ):
            _nonnegative_int(
                random_seed_specification[field],
                name=f"random-seed specification {field}",
            )
        sumo_command_specification = _exact_keys(
            _strict_object(
                exact_artifacts[7][0][case_id],
                name="SUMO command specification",
                maximum_bytes=MAX_COMPARATOR_ARTIFACT_BYTES,
            ),
            (
                "caller_classified_semantic_tokens_allowed",
                "exact_sumo_cli_argv",
                "output_namespace_transport",
                "schema_version",
                "shell_command_allowed",
                "sumo_configuration_raw_sha256",
            ),
            name="SUMO command specification",
        )
        argv = sumo_command_specification["exact_sumo_cli_argv"]
        if (
            sumo_command_specification["schema_version"]
            != SUMO_COMMAND_SPEC_SCHEMA_VERSION
            or sumo_command_specification["caller_classified_semantic_tokens_allowed"] is not False
            or sumo_command_specification["shell_command_allowed"] is not False
            or sumo_command_specification["output_namespace_transport"]
            != "OUT_OF_BAND_ISOLATED_WORKING_DIRECTORY"
            or sumo_command_specification["sumo_configuration_raw_sha256"]
            != spec["sumo_configuration_raw_sha256"]
            or type(argv) is not list
            or not argv
            or any(type(token) is not str or not token for token in argv)
        ):
            raise BaselineSelectionRawReplayV05Error(
                "SUMO command specification semantics differ"
            )
        planned_route_plan = _exact_keys(
            _strict_object(
                exact_artifacts[2][0][case_id],
                name="planned-route plan",
                maximum_bytes=MAX_COMPARATOR_ARTIFACT_BYTES,
            ),
            ("schema_version", "vehicles"),
            name="planned-route plan",
        )
        planned_vehicles = planned_route_plan["vehicles"]
        if (
            planned_route_plan["schema_version"] != PLANNED_ROUTE_PLAN_SCHEMA_VERSION
            or type(planned_vehicles) is not list
            or not planned_vehicles
        ):
            raise BaselineSelectionRawReplayV05Error("planned-route plan semantics differ")
        planned_vehicle_ids: list[str] = []
        for index, vehicle in enumerate(planned_vehicles):
            row = _exact_keys(
                vehicle,
                ("planned_depart_time_ms", "route_edge_ids", "vehicle_id"),
                name=f"planned-route vehicle {index}",
            )
            vehicle_id = _identifier(row["vehicle_id"], name="planned-route vehicle id")
            _nonnegative_int(
                row["planned_depart_time_ms"], name="planned-route vehicle departure"
            )
            edges = row["route_edge_ids"]
            if type(edges) is not list or not edges:
                raise BaselineSelectionRawReplayV05Error(
                    "planned-route vehicle has no route edges"
                )
            for edge_id in edges:
                _identifier(edge_id, name="planned-route edge id")
            planned_vehicle_ids.append(vehicle_id)
        if planned_vehicle_ids != sorted(set(planned_vehicle_ids)):
            raise BaselineSelectionRawReplayV05Error(
                "planned-route vehicles must be sorted and unique"
            )
        normalized_spec = dict(spec)
        normalized_spec["expected_event_records"] = event_specification["records"]
        normalized_spec["expected_planned_route_vehicles"] = planned_vehicles
        normalized_spec["random_seed_specification"] = random_seed_specification
        normalized_spec["expected_sumo_cli_argv"] = argv
        result[case_id] = normalized_spec

    paired_common_fields = (
        "city_id",
        "parent_event_cluster_id",
        "planned_route_vehicle_plan_raw_sha256",
        "traffic_demand_replicate_id",
        "algorithmic_repeat_type",
        "road_network_raw_sha256",
        "traffic_demand_raw_sha256",
        "signal_control_evaluation_specification_raw_sha256",
        "random_seed_specification_raw_sha256",
        "sumo_configuration_raw_sha256",
        "sumo_command_specification_raw_sha256",
        "start_time_ms",
        "step_length_ms",
        "terminal_time_ms",
    )
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for spec in result.values():
        groups.setdefault(
            (spec["scientific_unit_id"], spec["algorithmic_repeat_id"]), []
        ).append(spec)
    for pair in groups.values():
        by_arm = {item["event_arm"]: item for item in pair}
        if set(by_arm) != {"EVENT", "NO_EVENT"} or len(pair) != 2:
            raise BaselineSelectionRawReplayV05Error("paired event-arm membership differs")
        event, no_event = by_arm["EVENT"], by_arm["NO_EVENT"]
        if any(event[field] != no_event[field] for field in paired_common_fields):
            raise BaselineSelectionRawReplayV05Error(
                "EVENT and NO_EVENT cases differ outside the frozen event specification"
            )

    repeat_invariant_fields = (
        "algorithmic_repeat_type",
        "city_id",
        "parent_event_cluster_id",
        "planned_route_vehicle_plan_raw_sha256",
        "road_network_raw_sha256",
        "scientific_unit_id",
        "signal_control_evaluation_specification_raw_sha256",
        "start_time_ms",
        "step_length_ms",
        "sumo_command_specification_raw_sha256",
        "sumo_configuration_raw_sha256",
        "terminal_time_ms",
        "traffic_demand_raw_sha256",
        "traffic_demand_replicate_id",
    )
    shared_seed_fields = (
        "event_realization_seed",
        "route_choice_seed",
        "sumo_simulation_seed",
        "traffic_demand_seed",
    )
    by_unit: dict[str, list[dict[str, Any]]] = {}
    for spec in result.values():
        by_unit.setdefault(spec["scientific_unit_id"], []).append(spec)
    for unit_specs in by_unit.values():
        reference = unit_specs[0]
        if any(
            spec[field] != reference[field]
            for spec in unit_specs[1:]
            for field in repeat_invariant_fields
        ):
            raise BaselineSelectionRawReplayV05Error(
                "algorithmic repeats change frozen traffic or simulation inputs"
            )
        for arm in ("EVENT", "NO_EVENT"):
            arm_specs = [spec for spec in unit_specs if spec["event_arm"] == arm]
            if any(
                spec["expected_event_records"] != arm_specs[0]["expected_event_records"]
                for spec in arm_specs[1:]
            ):
                raise BaselineSelectionRawReplayV05Error(
                    "algorithmic repeats change the frozen event realization"
                )
        seed_by_repeat: dict[str, dict[str, Any]] = {}
        for spec in unit_specs:
            repeat_id = spec["algorithmic_repeat_id"]
            seeds = spec["random_seed_specification"]
            if repeat_id in seed_by_repeat and seeds != seed_by_repeat[repeat_id]:
                raise BaselineSelectionRawReplayV05Error(
                    "paired event arms use different random-seed specifications"
                )
            seed_by_repeat[repeat_id] = seeds
        reference_seeds = next(iter(seed_by_repeat.values()))
        if any(
            seeds[field] != reference_seeds[field]
            for seeds in seed_by_repeat.values()
            for field in shared_seed_fields
        ):
            raise BaselineSelectionRawReplayV05Error(
                "algorithmic repeats change traffic, simulation, or event seeds"
            )
        initialization_seeds = [
            seeds["algorithmic_initialization_seed"] for seeds in seed_by_repeat.values()
        ]
        if len(initialization_seeds) != len(set(initialization_seeds)):
            raise BaselineSelectionRawReplayV05Error(
                "algorithmic repeats reuse an initialization seed"
            )
    return result


def _scientific_input_manifests(
    *,
    evidence: BaselineSelectionRawEvidenceV05,
    executions: list[dict[str, Any]],
    case_rows: Mapping[str, dict[str, Any]],
    case_specifications: Mapping[str, dict[str, Any]],
    comparators: Mapping[str, dict[str, str]],
    main_template_raw: bytes,
    generator_source_commit: str,
) -> dict[str, dict[str, Any]]:
    execution_ids = {row["execution_id"] for row in executions}
    raw_by_execution = _raw_mapping(
        evidence.scientific_input_manifest_raw_by_execution_id,
        expected_keys=execution_ids,
        name="scientific-input-manifest evidence",
    )
    artifact_roles = (
        "budget_specification_raw_sha256",
        "build_manifest_raw_sha256",
        "configuration_raw_sha256",
        "dependency_lock_raw_sha256",
        "entrypoint_argv_raw_sha256",
        "implementation_artifact_raw_sha256",
    )
    keys = (
        "attempt_id",
        "attempt_index",
        "attempt_policy_id",
        "calibration_case_specification_raw_sha256",
        "comparator_artifact_raw_sha256_by_role",
        "main_experiment_template_raw_sha256",
        "method_id",
        "output_namespace_sha256",
        "schema_version",
        "source_commit",
        "sumo_command_specification_raw_sha256",
    )
    result: dict[str, dict[str, Any]] = {}
    for execution in executions:
        execution_id = execution["execution_id"]
        raw = raw_by_execution[execution_id]
        if _sha256(raw) != execution["expected_scientific_input_manifest_raw_sha256"]:
            raise BaselineSelectionRawReplayV05Error(
                "scientific-input-manifest raw hash differs from the frozen roster"
            )
        manifest = _exact_keys(
            _strict_object(
                raw,
                name="calibration scientific-input manifest",
                maximum_bytes=MAX_COMPARATOR_ARTIFACT_BYTES,
            ),
            keys,
            name="calibration scientific-input manifest",
        )
        if manifest["schema_version"] != SCIENTIFIC_INPUT_SCHEMA_VERSION:
            raise BaselineSelectionRawReplayV05Error("scientific-input-manifest schema differs")
        if (
            type(manifest["attempt_index"]) is not int
            or manifest["attempt_index"] != 1
            or manifest["attempt_id"] != execution["attempt_id"]
            or manifest["attempt_index"] != execution["attempt_index"]
            or manifest["attempt_policy_id"] != execution["attempt_policy_id"]
            or manifest["method_id"] != execution["method_id"]
            or manifest["source_commit"] != generator_source_commit
            or manifest["output_namespace_sha256"] != execution["output_namespace_sha256"]
            or manifest["main_experiment_template_raw_sha256"] != _sha256(main_template_raw)
            or manifest["calibration_case_specification_raw_sha256"]
            != case_rows[execution["calibration_case_id"]]["case_specification_raw_sha256"]
            or manifest["sumo_command_specification_raw_sha256"]
            != case_specifications[execution["calibration_case_id"]][
                "sumo_command_specification_raw_sha256"
            ]
        ):
            raise BaselineSelectionRawReplayV05Error(
                "scientific-input manifest differs from frozen method, case, or execution"
            )
        artifact_hashes = _exact_keys(
            manifest["comparator_artifact_raw_sha256_by_role"],
            artifact_roles,
            name="scientific-input comparator artifact bindings",
        )
        comparator = comparators[execution["method_id"]]
        if any(artifact_hashes[field] != comparator[field] for field in artifact_roles):
            raise BaselineSelectionRawReplayV05Error(
                "scientific-input manifest does not bind the frozen comparator artifacts"
            )
        result[execution_id] = dict(manifest)
    return result


def _fraction_record(value: Fraction) -> dict[str, int]:
    return {"denominator": value.denominator, "numerator": value.numerator}


def _metric_records(receipt: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = receipt.get("metric_records")
    if type(rows) is not list:
        raise BaselineSelectionRawReplayV05Error("native receipt lacks metric records")
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        if type(row) is not dict or type(row.get("metric_id")) is not str:
            raise BaselineSelectionRawReplayV05Error("native receipt metric record is malformed")
        result[row["metric_id"]] = row
    if len(result) != len(rows):
        raise BaselineSelectionRawReplayV05Error("native receipt metric ids are duplicated")
    return result


def _native_projection(
    *,
    execution: dict[str, Any],
    evidence: SumoNativeResultEvidence,
    native_contract_raw: bytes,
    case_specification: dict[str, Any],
    scientific_input_manifest_raw: bytes,
    eligibility: Mapping[str, Any],
    expected_source_commit: str,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    if type(evidence) is not SumoNativeResultEvidence:
        raise BaselineSelectionRawReplayV05Error(
            "native calibration evidence must use the exact evidence type"
        )
    try:
        receipt_raw = derive_native_result_receipt(
            evidence=evidence,
            expected_run_authority_sha256=execution["expected_run_authority_raw_sha256"],
            contract_raw=native_contract_raw,
        )
    except SumoNativeResultAdapterError as error:
        raise BaselineSelectionRawReplayV05Error("native calibration replay failed") from error
    receipt = _strict_object(
        receipt_raw,
        name="native result derivation receipt",
        maximum_bytes=MAX_OUTPUT_BYTES,
    )
    if (
        receipt.get("schema_version") != NATIVE_RECEIPT_SCHEMA_VERSION
        or receipt.get("diagnostic_native_result_derivation_pass") is not True
        or receipt.get("efficiency_metric_derivation_valid") is not True
        or receipt.get("native_work_count_replay_passed") is not True
    ):
        raise BaselineSelectionRawReplayV05Error("native receipt replay status differs")
    native_selection_eligible = receipt.get("selection_eligible")
    joint_feasible = receipt.get("joint_feasibility_for_primary_comparison")
    violation_codes = receipt.get("joint_constraint_violation_codes")
    allowed_violation_codes = {
        "COLLISIONS_NONZERO",
        "EMERGENCY_BRAKING_NONZERO",
        "EMERGENCY_STOPS_NONZERO",
        "TELEPORT_ENDS_NONZERO",
        "TELEPORT_STARTS_NONZERO",
    }
    if (
        type(native_selection_eligible) is not bool
        or type(joint_feasible) is not bool
        or native_selection_eligible != joint_feasible
        or type(violation_codes) is not list
        or any(type(code) is not str for code in violation_codes)
        or len(violation_codes) != len(set(violation_codes))
        or not set(violation_codes) <= allowed_violation_codes
        or native_selection_eligible != (violation_codes == [])
    ):
        raise BaselineSelectionRawReplayV05Error("native feasibility projection differs")
    metrics = _metric_records(receipt)
    required = {
        "arrived_vehicle_count",
        "failed_vehicle_count",
        "unfinished_vehicle_count",
        "completion_rate",
        PRIMARY_METRIC_ID,
    }
    if not required.issubset(metrics):
        raise BaselineSelectionRawReplayV05Error("native receipt lacks selection metrics")
    for metric_id in required:
        row = metrics[metric_id]
        if type(row.get("numerator")) is not int or type(row.get("denominator")) is not int:
            raise BaselineSelectionRawReplayV05Error("native metric is not an exact integer ratio")
    for metric_id in (
        "arrived_vehicle_count",
        "failed_vehicle_count",
        "unfinished_vehicle_count",
    ):
        row = metrics[metric_id]
        _nonnegative_int(row["numerator"], name=f"{metric_id} numerator")
        if (
            row["denominator"] != 1
            or row.get("unit") != "vehicles"
        ):
            raise BaselineSelectionRawReplayV05Error("native vehicle-count semantics differ")
    planned_count = _positive_int(
        metrics["completion_rate"]["denominator"],
        name="planned vehicle count",
    )
    if (
        _nonnegative_int(
            metrics["completion_rate"]["numerator"],
            name="completion-rate numerator",
        )
        != metrics["arrived_vehicle_count"]["numerator"]
        or metrics["completion_rate"].get("unit") != "fraction"
    ):
        raise BaselineSelectionRawReplayV05Error("native completion-rate semantics differ")
    observed_partition = sum(
        metrics[metric_id]["numerator"]
        for metric_id in (
            "arrived_vehicle_count",
            "failed_vehicle_count",
            "unfinished_vehicle_count",
        )
    )
    if observed_partition != planned_count:
        raise BaselineSelectionRawReplayV05Error("native planned-demand partition differs")
    primary = metrics[PRIMARY_METRIC_ID]
    primary_numerator = _nonnegative_int(
        primary["numerator"], name="primary selection metric numerator"
    )
    if primary["denominator"] != 1 or primary.get("unit") != "milliseconds":
        raise BaselineSelectionRawReplayV05Error("primary selection metric semantics differ")
    score = Fraction(primary_numerator, planned_count)

    authority = _strict_object(
        evidence.run_authority_raw,
        name="native run authority",
        maximum_bytes=MAX_MAIN_TEMPLATE_BYTES,
    )
    route = _strict_object(
        evidence.route_ledger_raw,
        name="native route ledger",
        maximum_bytes=MAX_MAIN_TEMPLATE_BYTES,
    )
    event = _strict_object(
        evidence.event_ledger_raw,
        name="native event ledger",
        maximum_bytes=MAX_MAIN_TEMPLATE_BYTES,
    )
    if event.get("records") != case_specification["expected_event_records"]:
        raise BaselineSelectionRawReplayV05Error(
            "native extreme-event ledger differs from the frozen event specification"
        )
    route_vehicles = route.get("vehicles")
    if type(route_vehicles) is not list:
        raise BaselineSelectionRawReplayV05Error("native route ledger lacks planned vehicles")
    route_vehicle_ids = [
        row.get("vehicle_id") if type(row) is dict else None for row in route_vehicles
    ]
    if (
        any(type(vehicle_id) is not str for vehicle_id in route_vehicle_ids)
        or len(route_vehicle_ids) != len(set(route_vehicle_ids))
        or len(route_vehicle_ids) != planned_count
        or route_vehicles != case_specification["expected_planned_route_vehicles"]
    ):
        raise BaselineSelectionRawReplayV05Error(
            "route-ledger planned vehicles differ from the frozen case plan or native metric"
        )
    if (
        authority.get("scientific_input_manifest_sha256")
        != _sha256(scientific_input_manifest_raw)
        or authority.get("scientific_input_manifest_sha256")
        != execution["expected_scientific_input_manifest_raw_sha256"]
        or authority.get("output_namespace_sha256") != execution["output_namespace_sha256"]
        or authority.get("source_commit") != expected_source_commit
    ):
        raise BaselineSelectionRawReplayV05Error(
            "native authority does not bind the frozen scientific input or execution namespace"
        )
    if any(
        authority.get(field) != case_specification[field]
        for field in ("start_time_ms", "step_length_ms", "terminal_time_ms")
    ):
        raise BaselineSelectionRawReplayV05Error(
            "native authority time grid differs from the calibration case specification"
        )
    if authority.get("sumo_cli_argv") != case_specification["expected_sumo_cli_argv"]:
        raise BaselineSelectionRawReplayV05Error(
            "native SUMO CLI argv differs from the frozen case command specification"
        )
    traffic_projection = {
        "event_records": event.get("records"),
        "route_vehicles": route_vehicles,
        "start_time_ms": authority.get("start_time_ms"),
        "step_length_ms": authority.get("step_length_ms"),
        "sumo_cli_argv": authority.get("sumo_cli_argv"),
        "terminal_time_ms": authority.get("terminal_time_ms"),
    }
    environment_projection = {
        "source_commit": authority.get("source_commit"),
        "sumo_binary_sha256": authority.get("sumo_binary_sha256"),
        "sumo_semantic_version": authority.get("sumo_semantic_version"),
    }
    completion_rate = Fraction(metrics["completion_rate"]["numerator"], planned_count)
    failed_fraction = Fraction(metrics["failed_vehicle_count"]["numerator"], planned_count)
    threshold_codes: list[str] = []
    if completion_rate < eligibility["minimum_completion_rate_per_case"]:
        threshold_codes.append("BELOW_FROZEN_MINIMUM_COMPLETION_RATE")
    if failed_fraction > eligibility["maximum_failed_vehicle_fraction_per_case"]:
        threshold_codes.append("ABOVE_FROZEN_MAXIMUM_FAILED_VEHICLE_FRACTION")
    cell_eligible = native_selection_eligible and not threshold_codes
    record = {
        "attempt_id": execution["attempt_id"],
        "attempt_index": execution["attempt_index"],
        "attempt_policy_id": execution["attempt_policy_id"],
        "calibration_case_id": execution["calibration_case_id"],
        "completion_rate": _fraction_record(completion_rate),
        "execution_id": execution["execution_id"],
        "failed_vehicle_fraction": _fraction_record(failed_fraction),
        "joint_feasibility_for_primary_comparison": joint_feasible,
        "method_id": execution["method_id"],
        "native_receipt_raw_sha256": _sha256(receipt_raw),
        "native_joint_constraint_violation_codes": sorted(violation_codes),
        "native_selection_eligible": native_selection_eligible,
        "planned_vehicle_count": planned_count,
        "primary_metric_per_planned_vehicle": _fraction_record(score),
        "run_authority_raw_sha256": _sha256(evidence.run_authority_raw),
        "run_id": receipt.get("run_id"),
        "runtime_receipt_sha256": authority.get("runtime_receipt_sha256"),
        "scientific_input_manifest_raw_sha256": _sha256(scientific_input_manifest_raw),
        "selection_eligible_under_frozen_policy": cell_eligible,
        "sumo_cli_argv_sha256": authority.get("sumo_cli_argv_sha256"),
        "sumo_command_specification_raw_sha256": case_specification[
            "sumo_command_specification_raw_sha256"
        ],
        "threshold_violation_codes": threshold_codes,
        "traffic_case_identity_sha256": _payload_sha256(traffic_projection),
    }
    return record, traffic_projection, environment_projection


def _source_binding() -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for order, relative_path in enumerate(SOURCE_PATHS):
        path = (ROOT / relative_path).resolve(strict=True)
        if path.relative_to(ROOT).as_posix() != relative_path:
            raise BaselineSelectionRawReplayV05Error("source binding path escaped")
        raw = path.read_bytes()
        records.append(
            {
                "byte_count": len(raw),
                "relative_path": relative_path,
                "sha256": _sha256(raw),
                "source_order": order,
            }
        )
    preimage = {"source_records": records}
    return {**preimage, "source_set_sha256": _payload_sha256(preimage)}


def _validate_main_experiment_template(
    raw: bytes,
    *,
    method_ids: list[str],
    evidence: BaselineSelectionRawEvidenceV05,
    generator_source_commit: str,
) -> dict[str, Any]:
    template = _exact_keys(
        _strict_object(
            raw,
            name="main-experiment template",
            maximum_bytes=MAX_MAIN_TEMPLATE_BYTES,
        ),
        (
            "baseline_method_ids_retained_in_locked_evaluation",
            "calibration_parent_event_cluster_ids",
            "candidate_method_id",
            "event_arms",
            "frozen_source_commit",
            "locked_design_artifact_raw_sha256_by_role",
            "locked_design_id",
            "locked_parent_event_cluster_ids",
            "locked_result_artifact_raw_sha256_values",
            "primary_metric_id",
            "schema_version",
        ),
        name="main-experiment template",
    )
    candidate_method_id = _identifier(
        template["candidate_method_id"], name="locked-design candidate method id"
    )
    _identifier(template["locked_design_id"], name="locked-design id")
    calibration_clusters = template["calibration_parent_event_cluster_ids"]
    locked_clusters = template["locked_parent_event_cluster_ids"]
    if (
        type(calibration_clusters) is not list
        or type(locked_clusters) is not list
        or not calibration_clusters
        or not locked_clusters
    ):
        raise BaselineSelectionRawReplayV05Error(
            "locked-design event-cluster rosters must be nonempty lists"
        )
    for cluster_id in calibration_clusters + locked_clusters:
        _identifier(cluster_id, name="locked-design parent event-cluster id")
    artifact_hashes = _exact_keys(
        template["locked_design_artifact_raw_sha256_by_role"],
        LOCKED_DESIGN_ARTIFACT_ROLES,
        name="locked-design artifact hash bindings",
    )
    artifact_raw = _raw_mapping(
        evidence.locked_design_artifact_raw_by_role,
        expected_keys=set(LOCKED_DESIGN_ARTIFACT_ROLES),
        name="locked-design artifact evidence",
    )
    if any(
        _sha256(artifact_raw[role]) != _sha256_value(
            artifact_hashes[role], name=f"locked-design {role} raw hash"
        )
        for role in LOCKED_DESIGN_ARTIFACT_ROLES
    ):
        raise BaselineSelectionRawReplayV05Error("locked-design artifact raw hash differs")
    if sum(len(value) for value in artifact_raw.values()) > MAX_COMPARATOR_ARTIFACT_TOTAL_BYTES:
        raise BaselineSelectionRawReplayV05Error("locked-design artifacts exceed total cap")
    if (
        template["schema_version"] != MAIN_TEMPLATE_SCHEMA_VERSION
        or template["frozen_source_commit"] != generator_source_commit
        or template["primary_metric_id"] != PRIMARY_METRIC_ID
        or template["event_arms"] != ["EVENT", "NO_EVENT"]
        or template["baseline_method_ids_retained_in_locked_evaluation"] != method_ids
        or candidate_method_id in method_ids
        or calibration_clusters != sorted(set(calibration_clusters))
        or locked_clusters != sorted(set(locked_clusters))
        or set(calibration_clusters) & set(locked_clusters)
        or template["locked_result_artifact_raw_sha256_values"] != []
    ):
        raise BaselineSelectionRawReplayV05Error("main-experiment template semantics differ")
    return template


def _native_evidence_byte_count(evidence: SumoNativeResultEvidence) -> int:
    total = 0
    for field in fields(SumoNativeResultEvidence):
        raw = getattr(evidence, field.name)
        if type(raw) is not bytes or not raw:
            raise BaselineSelectionRawReplayV05Error("native evidence contains invalid raw bytes")
        total += len(raw)
    return total


def generate_baseline_selection_candidate_v05(
    *,
    evidence: BaselineSelectionRawEvidenceV05,
    generator_source_commit: str,
    contract_raw: bytes | None = None,
    native_adapter_contract_raw: bytes | None = None,
) -> bytes:
    """Replay the complete frozen calibration matrix and return a candidate."""

    if type(evidence) is not BaselineSelectionRawEvidenceV05:
        raise BaselineSelectionRawReplayV05Error("evidence envelope type differs")
    generator_source_commit = _source_commit(generator_source_commit)
    if contract_raw is None:
        contract_raw = DEFAULT_CONTRACT.read_bytes()
    if native_adapter_contract_raw is None:
        native_adapter_contract_raw = DEFAULT_NATIVE_ADAPTER_CONTRACT.read_bytes()
    _validate_contract(contract_raw)
    if _sha256(native_adapter_contract_raw) != NATIVE_ADAPTER_CONTRACT_SHA256:
        raise BaselineSelectionRawReplayV05Error("native adapter contract bytes differ")
    registry, comparators = _registry(
        evidence.comparator_registry_raw,
        evidence=evidence,
        generator_source_commit=generator_source_commit,
    )
    method_ids = list(comparators)
    main_template = _validate_main_experiment_template(
        evidence.main_experiment_template_raw,
        method_ids=method_ids,
        evidence=evidence,
        generator_source_commit=generator_source_commit,
    )
    roster, executions, case_rows, eligibility = _roster(
        evidence.calibration_roster_raw,
        registry_raw=evidence.comparator_registry_raw,
        main_template_raw=evidence.main_experiment_template_raw,
        method_ids=method_ids,
        generator_source_commit=generator_source_commit,
    )
    if sorted({row["parent_event_cluster_id"] for row in case_rows.values()}) != main_template[
        "calibration_parent_event_cluster_ids"
    ]:
        raise BaselineSelectionRawReplayV05Error(
            "calibration event clusters differ from the frozen locked-design partition"
        )
    case_ids = list(case_rows)
    case_specifications = _case_specifications(evidence=evidence, case_rows=case_rows)
    _scientific_input_manifests(
        evidence=evidence,
        executions=executions,
        case_rows=case_rows,
        case_specifications=case_specifications,
        comparators=comparators,
        main_template_raw=evidence.main_experiment_template_raw,
        generator_source_commit=generator_source_commit,
    )
    execution_ids = {row["execution_id"] for row in executions}
    if type(evidence.native_evidence_by_execution_id) is not dict or set(
        evidence.native_evidence_by_execution_id
    ) != execution_ids:
        raise BaselineSelectionRawReplayV05Error(
            "native evidence differs from the complete frozen execution roster"
        )
    if sum(
        _native_evidence_byte_count(item)
        for item in evidence.native_evidence_by_execution_id.values()
    ) > MAX_NATIVE_EVIDENCE_TOTAL_BYTES:
        raise BaselineSelectionRawReplayV05Error("native calibration evidence exceeds total cap")

    native_records: list[dict[str, Any]] = []
    traffic_by_case: dict[str, dict[str, Any]] = {}
    common_environment: dict[str, Any] | None = None
    scores: dict[str, dict[str, Fraction]] = {method_id: {} for method_id in method_ids}
    cell_eligibility: dict[str, dict[str, bool]] = {method_id: {} for method_id in method_ids}
    for execution in executions:
        native_evidence = evidence.native_evidence_by_execution_id[execution["execution_id"]]
        record, traffic_projection, environment_projection = _native_projection(
            execution=execution,
            evidence=native_evidence,
            native_contract_raw=native_adapter_contract_raw,
            case_specification=case_specifications[execution["calibration_case_id"]],
            scientific_input_manifest_raw=evidence.scientific_input_manifest_raw_by_execution_id[
                execution["execution_id"]
            ],
            eligibility=eligibility,
            expected_source_commit=generator_source_commit,
        )
        case_id = execution["calibration_case_id"]
        if case_id in traffic_by_case and traffic_by_case[case_id] != traffic_projection:
            raise BaselineSelectionRawReplayV05Error(
                "methods do not share one exact raw-derived traffic case"
            )
        traffic_by_case[case_id] = traffic_projection
        if common_environment is not None and common_environment != environment_projection:
            raise BaselineSelectionRawReplayV05Error(
                "calibration executions do not share one source and SUMO runtime identity"
            )
        common_environment = environment_projection
        fraction = record["primary_metric_per_planned_vehicle"]
        scores[execution["method_id"]][case_id] = Fraction(
            fraction["numerator"], fraction["denominator"]
        )
        cell_eligibility[execution["method_id"]][case_id] = record[
            "selection_eligible_under_frozen_policy"
        ]
        native_records.append(record)
    if set(traffic_by_case) != set(case_ids) or any(
        set(method_scores) != set(case_ids) for method_scores in scores.values()
    ):
        raise BaselineSelectionRawReplayV05Error("raw-derived score matrix is incomplete")

    paired_traffic: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    for case_id, case_row in case_rows.items():
        paired_traffic.setdefault(
            (case_row["scientific_unit_id"], case_row["algorithmic_repeat_id"]), {}
        )[case_row["event_arm"]] = traffic_by_case[case_id]
    for traffic_pair in paired_traffic.values():
        event_projection = traffic_pair["EVENT"]
        no_event_projection = traffic_pair["NO_EVENT"]
        for field in (
            "route_vehicles",
            "start_time_ms",
            "step_length_ms",
            "terminal_time_ms",
        ):
            if event_projection[field] != no_event_projection[field]:
                raise BaselineSelectionRawReplayV05Error(
                    "EVENT and NO_EVENT native traffic cases differ outside the event ledger"
                )

    coordinates: dict[tuple[str, str, str], str] = {}
    for case_id, row in case_rows.items():
        coordinates[
            (row["scientific_unit_id"], row["algorithmic_repeat_id"], row["event_arm"])
        ] = case_id
    unit_ids = sorted({row["scientific_unit_id"] for row in case_rows.values()})
    repeat_ids = sorted({row["algorithmic_repeat_id"] for row in case_rows.values()})
    no_event_reference_method_id = eligibility["no_event_guard_reference_method_id"]
    reference_no_event_cells_eligible = all(
        cell_eligibility[no_event_reference_method_id][
            coordinates[(unit_id, repeat_id, "NO_EVENT")]
        ]
        for unit_id in unit_ids
        for repeat_id in repeat_ids
    )

    method_records: list[dict[str, Any]] = []
    primary_event_score_by_method: dict[str, Fraction] = {}
    method_selection_eligible: dict[str, bool] = {}
    for method_id in method_ids:
        unit_records: list[dict[str, Any]] = []
        weighted_event = Fraction()
        weighted_no_event = Fraction()
        weighted_degradation = Fraction()
        weighted_no_event_excess = Fraction()
        all_cells_eligible = True
        all_repeat_case_no_event_guards_pass = True
        all_scientific_unit_no_event_guards_pass = True
        for unit_id in unit_ids:
            first_row = next(
                row for row in case_rows.values() if row["scientific_unit_id"] == unit_id
            )
            unit_weight = first_row["unit_weight"]
            repeat_records: list[dict[str, Any]] = []
            event_values: list[Fraction] = []
            no_event_values: list[Fraction] = []
            no_event_excess_values: list[Fraction] = []
            for repeat_id in repeat_ids:
                event_case_id = coordinates[(unit_id, repeat_id, "EVENT")]
                no_event_case_id = coordinates[(unit_id, repeat_id, "NO_EVENT")]
                event_value = scores[method_id][event_case_id]
                no_event_value = scores[method_id][no_event_case_id]
                reference_no_event_value = scores[no_event_reference_method_id][
                    no_event_case_id
                ]
                no_event_excess = no_event_value - reference_no_event_value
                repeat_case_guard_pass = (
                    reference_no_event_cells_eligible
                    and no_event_excess
                    <= eligibility[
                        "maximum_no_event_excess_per_repeat_case_ms_per_planned_vehicle"
                    ]
                )
                degradation = event_value - no_event_value
                pair_eligible = (
                    cell_eligibility[method_id][event_case_id]
                    and cell_eligibility[method_id][no_event_case_id]
                )
                all_cells_eligible = all_cells_eligible and pair_eligible
                event_values.append(event_value)
                no_event_values.append(no_event_value)
                no_event_excess_values.append(no_event_excess)
                all_repeat_case_no_event_guards_pass = (
                    all_repeat_case_no_event_guards_pass and repeat_case_guard_pass
                )
                repeat_records.append(
                    {
                        "algorithmic_repeat_id": repeat_id,
                        "event_case_id": event_case_id,
                        "event_mean_ms_per_planned_vehicle": _fraction_record(event_value),
                        "no_event_case_id": no_event_case_id,
                        "no_event_mean_ms_per_planned_vehicle": _fraction_record(no_event_value),
                        "no_event_excess_vs_reference_ms_per_planned_vehicle": (
                            _fraction_record(no_event_excess)
                        ),
                        "no_event_guard_per_repeat_case_pass": repeat_case_guard_pass,
                        "paired_degradation_ms_per_planned_vehicle": _fraction_record(
                            degradation
                        ),
                        "selection_eligible_pair": pair_eligible,
                    }
                )
            unit_event = sum(event_values, Fraction()) / len(repeat_ids)
            unit_no_event = sum(no_event_values, Fraction()) / len(repeat_ids)
            unit_no_event_excess = sum(no_event_excess_values, Fraction()) / len(
                repeat_ids
            )
            unit_no_event_guard_pass = (
                reference_no_event_cells_eligible
                and unit_no_event_excess
                <= eligibility[
                    "maximum_no_event_excess_per_scientific_unit_mean_ms_per_planned_vehicle"
                ]
            )
            all_scientific_unit_no_event_guards_pass = (
                all_scientific_unit_no_event_guards_pass and unit_no_event_guard_pass
            )
            unit_degradation = unit_event - unit_no_event
            weighted_event += unit_weight * unit_event
            weighted_no_event += unit_weight * unit_no_event
            weighted_degradation += unit_weight * unit_degradation
            weighted_no_event_excess += unit_weight * unit_no_event_excess
            unit_records.append(
                {
                    "city_id": first_row["city_id"],
                    "parent_event_cluster_id": first_row["parent_event_cluster_id"],
                    "repeat_records": repeat_records,
                    "repeat_mean_event_ms_per_planned_vehicle": _fraction_record(unit_event),
                    "repeat_mean_no_event_ms_per_planned_vehicle": _fraction_record(unit_no_event),
                    "repeat_mean_no_event_excess_vs_reference_ms_per_planned_vehicle": (
                        _fraction_record(unit_no_event_excess)
                    ),
                    "repeat_mean_paired_degradation_ms_per_planned_vehicle": _fraction_record(
                        unit_degradation
                    ),
                    "scientific_unit_id": unit_id,
                    "scientific_unit_no_event_guard_pass": unit_no_event_guard_pass,
                    "unit_weight": _fraction_record(unit_weight),
                }
            )
        reason_codes: list[str] = []
        if not all_cells_eligible:
            reason_codes.append("ONE_OR_MORE_PAIRED_CELLS_INELIGIBLE")
        if not reference_no_event_cells_eligible:
            reason_codes.append("NO_EVENT_GUARD_REFERENCE_HAS_INELIGIBLE_CELL")
        if not all_repeat_case_no_event_guards_pass:
            reason_codes.append("ONE_OR_MORE_NO_EVENT_REPEAT_CASE_GUARDS_EXCEEDED")
        if not all_scientific_unit_no_event_guards_pass:
            reason_codes.append("ONE_OR_MORE_NO_EVENT_SCIENTIFIC_UNIT_GUARDS_EXCEEDED")
        weighted_no_event_guard_pass = (
            reference_no_event_cells_eligible
            and weighted_no_event_excess
            <= eligibility[
                "maximum_no_event_excess_weighted_mean_ms_per_planned_vehicle"
            ]
        )
        if not weighted_no_event_guard_pass:
            reason_codes.append("WEIGHTED_NO_EVENT_GUARD_EXCEEDED")
        if weighted_no_event > eligibility[
            "maximum_weighted_no_event_mean_ms_per_planned_vehicle"
        ]:
            reason_codes.append("WEIGHTED_NO_EVENT_PERFORMANCE_EXCEEDS_FROZEN_CEILING")
        method_eligible = not reason_codes
        method_selection_eligible[method_id] = method_eligible
        primary_event_score_by_method[method_id] = weighted_event
        method_records.append(
            {
                "ineligibility_reason_codes": reason_codes,
                "method_id": method_id,
                "no_event_guard_reference_method_id": no_event_reference_method_id,
                "primary_selection_eligible": method_eligible,
                "scientific_unit_records": unit_records,
                "weighted_event_mean_ms_per_planned_vehicle": _fraction_record(weighted_event),
                "weighted_no_event_mean_ms_per_planned_vehicle": _fraction_record(
                    weighted_no_event
                ),
                "weighted_no_event_excess_vs_reference_ms_per_planned_vehicle": (
                    _fraction_record(weighted_no_event_excess)
                ),
                "weighted_no_event_guard_pass": weighted_no_event_guard_pass,
                "weighted_paired_degradation_ms_per_planned_vehicle": _fraction_record(
                    weighted_degradation
                ),
            }
        )
    eligible_methods = [
        method_id for method_id in method_ids if method_selection_eligible[method_id]
    ]
    if eligible_methods:
        best_event_score = min(primary_event_score_by_method[item] for item in eligible_methods)
        co_winners = [
            item
            for item in eligible_methods
            if primary_event_score_by_method[item] == best_event_score
        ]
    else:
        co_winners = []
    unique_primary = co_winners[0] if len(co_winners) == 1 else None
    administrative_representative = co_winners[0] if co_winners else None
    payload = {
        "admission_policy": {
            "authorizes_pinn_execution": False,
            "authorizes_sumo_execution": False,
            "formal_baseline_selection_admission": False,
            "production_baseline_selection_established": False,
            "scientific_inference_supported": False,
        },
        "aggregation_rule": AGGREGATION_RULE,
        "administrative_tie_break_representative_method_id_or_null": (
            administrative_representative
        ),
        "all_frozen_baselines_retained_in_locked_template": True,
        "calibration_case_count": len(case_ids),
        "calibration_roster_raw_sha256": _sha256(evidence.calibration_roster_raw),
        "comparator_count": len(method_ids),
        "comparator_registry_raw_sha256": _sha256(evidence.comparator_registry_raw),
        "comparator_universe_id": registry["comparator_universe_id"],
        "diagnostic_primary_comparator_method_id_or_null": unique_primary,
        "diagnostic_locked_design_raw_role_set_and_hashes_validated": True,
        "exact_primary_co_winner_method_ids": co_winners,
        "external_selection_chronology_established": False,
        "external_preoutcome_locked_design_commitment_established": False,
        "event_and_control_actuation_readback_established": False,
        "extreme_event_actuation_and_readback_closure_established": False,
        "formal_cross_machine_equivalence_established": False,
        "formal_no_event_noninferiority_established": False,
        "generator_source_binding": _source_binding(),
        "generator_source_commit": generator_source_commit,
        "main_experiment_template_raw_sha256": _sha256(evidence.main_experiment_template_raw),
        "method_score_records": method_records,
        "near_tie_analysis_implemented": False,
        "near_tie_margin_prespecified": False,
        "no_hidden_prior_attempts_established": False,
        "native_adapter_contract_raw_sha256": _sha256(native_adapter_contract_raw),
        "native_execution_records": native_records,
        "primary_metric_id": PRIMARY_METRIC_ID,
        "primary_ranking_rule": PRIMARY_RANKING_RULE,
        "production_city_scale_native_replay_supported": False,
        "scientific_unit_count": len(unit_ids),
        "scientifically_supported_primary_comparator_method_id_or_null": None,
        "scientifically_unique_primary_comparator_established": False,
        "selection_stability_established": False,
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "selection_scope": SELECTION_SCOPE,
        "cluster_level_selection_stability_implemented": False,
        "status": OUTPUT_STATUS,
        "tie_break_rule": TIE_BREAK_RULE,
        "traffic_signal_control_action_closure_established": False,
        "trusted_attempt_chronology_established": False,
        "trusted_failure_attribution_established": False,
        "trusted_launcher_input_consumption_established": False,
    }
    payload["selection_candidate_payload_sha256"] = _payload_sha256(payload)
    raw = canonical_json_bytes(payload)
    if len(raw) > MAX_OUTPUT_BYTES:
        raise BaselineSelectionRawReplayV05Error("selection candidate exceeds output cap")
    return raw


def verify_baseline_selection_candidate_v05(
    raw: bytes,
    *,
    expected_candidate_raw_sha256: str,
    evidence: BaselineSelectionRawEvidenceV05,
    expected_generator_source_commit: str,
    contract_raw: bytes | None = None,
    native_adapter_contract_raw: bytes | None = None,
) -> dict[str, Any]:
    """Verify an externally pinned candidate by complete raw regeneration."""

    expected_candidate_raw_sha256 = _sha256_value(
        expected_candidate_raw_sha256,
        name="externally pinned selection-candidate hash",
    )
    if _sha256(raw) != expected_candidate_raw_sha256:
        raise BaselineSelectionRawReplayV05Error(
            "selection candidate differs from the externally pinned hash"
        )
    candidate = _strict_object(
        raw,
        name="baseline selection candidate",
        maximum_bytes=MAX_OUTPUT_BYTES,
    )
    supplied = candidate.get("selection_candidate_payload_sha256")
    _sha256_value(supplied, name="selection candidate payload hash")
    preimage = dict(candidate)
    preimage.pop("selection_candidate_payload_sha256")
    if supplied != _payload_sha256(preimage):
        raise BaselineSelectionRawReplayV05Error("selection candidate payload hash differs")
    expected = generate_baseline_selection_candidate_v05(
        evidence=evidence,
        generator_source_commit=expected_generator_source_commit,
        contract_raw=contract_raw,
        native_adapter_contract_raw=native_adapter_contract_raw,
    )
    if raw != expected:
        raise BaselineSelectionRawReplayV05Error(
            "selection candidate differs from complete native regeneration"
        )
    return candidate


__all__ = [
    "BaselineSelectionRawEvidenceV05",
    "BaselineSelectionRawReplayV05Error",
    "generate_baseline_selection_candidate_v05",
    "verify_baseline_selection_candidate_v05",
]
