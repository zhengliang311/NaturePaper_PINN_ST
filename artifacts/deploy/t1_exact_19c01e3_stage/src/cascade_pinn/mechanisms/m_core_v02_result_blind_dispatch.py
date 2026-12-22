"""Result-blind M-Core v0.2 logical sharding and placement pre-contract.

This module reconstructs the frozen urban-road traffic semantic execution
universe, assigns complete ``parent_pair_id`` blocks to host-neutral logical
shards, and prepares an explicit host/runtime/repeat placement.  It accepts no
runtime outcome, status, latency, or result input, runs no traffic simulation,
and cannot authorize formal research execution.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any

from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as phase1_roster
from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound_execution
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as execution_attempt
from cascade_pinn.mechanisms import m_core_v02_raw_response_pairing as raw_pairing

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_result_blind_dispatch.json"
)
M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256 = (
    "967bbd8043b34a86ae9cebc0cdad9a1740ae0247ad7f96da9ab0a93e01bcfa05"
)
M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_CANONICAL_SHA256 = (
    "085fc35d5f62a3f5c2461811ac3eba82cd8daa81db7213e6fd509afb59fefda4"
)
M_CORE_V02_RESULT_BLIND_DISPATCH_STATUS = "RESULT_BLIND_DISPATCH_PRECONTRACT_FORMAL_RESEARCH_HELD"

SEMANTIC_EXECUTION_COUNT = 26_757
MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT = 26_613
G3_REFERENCE_SUPPORT_SEMANTIC_EXECUTION_COUNT = 144
G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT = 855
CANONICAL_ROSTER_EXECUTION_UNIT_COUNT = 2_973
LEGACY_EXECUTION_UNIT_COUNT = 26
LOGICAL_PARENT_BLOCK_COUNT = 585
G3_PARENT_BLOCK_COUNT = 100
LOGICAL_SHARD_COUNT = 8
CROSS_RUNTIME_SENTINEL_CANDIDATE_BLOCK_COUNT = 485
CROSS_RUNTIME_SENTINEL_BLOCK_COUNT = 24
CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT = 972

LOGICAL_BLOCK_HASH_DOMAIN = "M_CORE_V02_LOGICAL_BLOCK_ORDER_V01"
CROSS_RUNTIME_SENTINEL_HASH_DOMAIN = "M_CORE_V02_CROSS_RUNTIME_SENTINEL_BLOCK_V01"
LOGICAL_SHARD_IDS = tuple(f"LOGICAL_SHARD_{index:02d}" for index in range(8))
BALANCE_AXES = (
    "topology_id",
    "perturbation_family",
    "base_state_id",
    "direction_id",
    "epsilon_label",
    "event_location_id",
    "recovery_id",
    "solver_grid_id",
    "planned_grid_role",
    "canonical_role",
    "restriction_structure_id",
    "operating_point_id",
)
FORBIDDEN_RUNTIME_OBSERVATION_INPUTS = (
    "outcome",
    "status",
    "latency",
    "result",
)
_RAW_PAIR_EQUAL_FIELDS = (
    "execution_scope",
    "implementation_id",
    "source_snapshot_id",
    "source_archive_sha256",
    "host_role",
    "runtime_stack_id",
    "runtime_stack_sha256",
    "dependency_closure_manifest_sha256",
    "host_identity_receipt_sha256",
    "admission_receipt_sha256",
    "thread_environment_id",
    "scheduled_repeat_id",
)
_RAW_PAIR_ALLOWED_INSTANCE_DIFFERENCES = (
    "semantic_sha256",
    "shard_id",
    "attempt_id",
    "content_sha256",
)
_FORBIDDEN_POST_RESULT_IDENTITY_FIELDS = (
    "host_completion_receipt_sha256",
    "runtime_receipt_sha256",
)

_EXPECTED_SHARD_BLOCK_COUNTS = (73, 73, 73, 73, 74, 73, 72, 74)
_EXPECTED_SHARD_SEMANTIC_COUNTS = (3357, 3348, 3339, 3312, 3348, 3375, 3321, 3357)
_EXPECTED_G3_SUPPORT_COUNTS = (18, 18, 18, 18, 18, 18, 18, 18)
_EXPECTED_G3_HASH_SELECTED_COUNTS = (99, 117, 108, 108, 90, 117, 117, 99)
_EXPECTED_INITIAL_PARENT_TO_SHARD_PROJECTION_SHA256 = (
    "454ae67048bf47a162f4438a4a0bb08e1205baeb1cfccc85f463bcdff853f6fa"
)
_EXPECTED_PARENT_TO_SHARD_PROJECTION_SHA256 = (
    "95adf0c0d2fe268f59ca913bc462cdfd4d024ff510d4bdec21dff81ba0906bb9"
)
_EXPECTED_G3_HASH_SELECTED_PROJECTION_SHA256 = (
    "fa8030647a0a77fd78d892fd21b77f7bf1dddcbb3a9feb6abe01e17e519e7015"
)
_EXPECTED_SENTINEL_PARENT_PROJECTION_SHA256 = (
    "725a7e1700d2cdb97c2436c346ac0d993197fc775e7038c7ff8e3fd7f14ec7a1"
)
_EXPECTED_SENTINEL_SEMANTIC_PROJECTION_SHA256 = (
    "11decf363337148014ea0f20ccde572b65686a5442dbe7e5723d75af57c4193e"
)
_EXPECTED_TOTAL_WEIGHT_RANGE = 63
_MAXIMUM_TOTAL_WEIGHT_RANGE = 72
_LEVEL_RANGE_MULTIPLIER = 3
_SENTINEL_FRACTION_NUMERATOR = 1
_SENTINEL_FRACTION_DENOMINATOR = 20
_REQUIRED_TARGET_COUNT = 8
_MINIMUM_DISTINCT_RUNTIME_DEPENDENCY_IDENTITIES = 2
_EXPECTED_REFINEMENT_ITERATION_COUNT = 4
_EXPECTED_PRIMARY_MEASUREMENT_COUNTS = (3339, 3330, 3321, 3294, 3330, 3357, 3303, 3339)
_EXPECTED_POST_CLOSURE_DISPATCH_COUNTS = (5481, 5481, 5481, 5508, 5508, 5481, 5481, 5481)
_EXPECTED_POST_CLOSURE_DISPATCH_RANGE = 27
_MAXIMUM_POST_CLOSURE_DISPATCH_RANGE = 27
_EXPECTED_SHARED_COMPATIBILITY_COUNT = 1_827
_EXPECTED_SHARED_COMPATIBILITY_AND_CLOSURE_COUNT = 2_295
_EXPECTED_TOTAL_DISPATCH_ATTEMPT_COORDINATE_COUNT = 43_902
_POST_CLOSURE_WORKLOAD_DEFINITION = (
    "UNION_OF_PRIMARY_MEASUREMENT_G3_HASH_SELECTED_COMPATIBILITY_"
    "ALL_AXIS_SENTINEL_AND_RAW_PAIR_REFERENCE_CLOSURE"
)

_ENVIRONMENT_IDENTITY_FIELDS = (
    "host_role",
    "host_identity_receipt_sha256",
    "runtime_stack_id",
    "runtime_stack_sha256",
    "dependency_closure_manifest_sha256",
    "thread_environment_id",
)
_ENVIRONMENT_IDENTITY_EXCLUDED_FIELDS = (
    "scheduled_repeat_id",
    "admission_receipt_sha256",
)

_EXPECTED_MATRIX_SHA256 = "e97a47033d217607311fd864e77ebafc96d86b64c0dbe1c1acaec873c45e5108"
_EXPECTED_PAIRING_CATALOG_SHA256 = (
    "5318dbef655e79b291355911fb5e57807cf63d1e8ff5cab97068132bd904dddb"
)
_EXPECTED_PAIRING_RECEIPT_SHA256 = (
    "9674148aa0352c50048224573c4b7b739d8b5492c3fc06c4e82c71917d719149"
)
_EXPECTED_ROSTER_UNIVERSE_SHA256 = (
    "cc3c6171c5d0a58af19199ec2e7b6ef83c82f34aad6f580ce4d951add25b108b"
)

_HEX64 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_SAFE_ASCII_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,511}\Z", re.ASCII)
_EXACT_MAPPING_TYPES = (dict, type(MappingProxyType({})))
_PATH_TYPE = type(Path())
_UNBOUND_ROSTER_FIELDS = (
    "implementation_id",
    "source_snapshot_id",
    "source_archive_sha256",
    "host_role",
    "runtime_stack_id",
    "thread_environment_id",
    "shard_id",
    "scheduled_repeat_id",
    "attempt_id",
)


class MCoreV02ResultBlindDispatchConfigurationError(ValueError):
    """The byte-bound dispatch configuration is missing or inconsistent."""


class MCoreV02ResultBlindDispatchValidationError(ValueError):
    """The result-blind logical plan or placement is inconsistent."""


class MCoreV02FormalResearchDispatchHeld(RuntimeError):
    """Formal research dispatch remains unavailable from this pre-contract."""


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _canonical_bytes(value: object) -> bytes:
    try:
        return (
            json.dumps(
                value,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
                allow_nan=False,
            )
            + "\n"
        ).encode("ascii")
    except (TypeError, ValueError) as exc:
        raise MCoreV02ResultBlindDispatchValidationError(
            "value is not canonical-JSON serializable"
        ) from exc


def canonical_m_core_v02_result_blind_dispatch_bytes(value: object) -> bytes:
    """Return the one-LF ASCII canonical encoding used by dispatch digests."""

    return _canonical_bytes(value)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCoreV02ResultBlindDispatchConfigurationError(
                f"duplicate JSON object key: {key!r}"
            )
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise MCoreV02ResultBlindDispatchConfigurationError(
        f"non-finite JSON number is forbidden: {value}"
    )


def _reject_float(value: str) -> None:
    raise MCoreV02ResultBlindDispatchConfigurationError(
        f"binary floating JSON input is forbidden in the dispatch contract: {value}"
    )


def _decode_strict_json(raw: bytes, *, name: str) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("raw must be exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02ResultBlindDispatchConfigurationError(
            f"{name} must be BOM-free LF-only UTF-8"
        )
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise MCoreV02ResultBlindDispatchConfigurationError(f"{name} is not strict UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02ResultBlindDispatchConfigurationError(f"{name} is not NFC-normalized")
    try:
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
            parse_float=_reject_float,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02ResultBlindDispatchConfigurationError(f"{name} is not valid JSON") from exc
    if type(value) is not dict:
        raise MCoreV02ResultBlindDispatchConfigurationError(f"{name} must be an exact JSON object")
    return value


def _deep_freeze(value: object, *, name: str) -> object:
    if type(value) is dict:
        return MappingProxyType(
            {key: _deep_freeze(item, name=f"{name}.{key}") for key, item in value.items()}
        )
    if type(value) is list:
        return tuple(
            _deep_freeze(item, name=f"{name}[{index}]") for index, item in enumerate(value)
        )
    if type(value) in {str, int, bool} or value is None:
        return value
    raise MCoreV02ResultBlindDispatchConfigurationError(
        f"{name} contains an unsupported or hostile exact type"
    )


def _thaw(value: object) -> object:
    if type(value) in _EXACT_MAPPING_TYPES:
        return {key: _thaw(item) for key, item in value.items()}  # type: ignore[union-attr]
    if type(value) is tuple:
        return [_thaw(item) for item in value]
    return value


def _exact_keys(value: object, expected: set[str], *, name: str) -> Mapping[str, Any]:
    if type(value) not in _EXACT_MAPPING_TYPES:
        raise MCoreV02ResultBlindDispatchConfigurationError(f"{name} must be an exact object")
    if set(value) != expected:  # type: ignore[arg-type]
        raise MCoreV02ResultBlindDispatchConfigurationError(f"{name} keys drifted")
    return value  # type: ignore[return-value]


def _ascii_id(value: object, *, name: str) -> str:
    if type(value) is not str or _SAFE_ASCII_ID.fullmatch(value) is None:
        raise TypeError(f"{name} must be an exact safe ASCII identifier")
    return value


def _hex64(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        raise TypeError(f"{name} must be lowercase SHA-256 hex")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise TypeError(f"{name} must be an exact integer >= {minimum}")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact bool")
    return value


def _ascii_key(value: str) -> bytes:
    try:
        return value.encode("ascii", errors="strict")
    except UnicodeEncodeError as exc:
        raise MCoreV02ResultBlindDispatchValidationError(
            "dispatch identities must be ASCII for an unambiguous tie-break"
        ) from exc


def _domain_hash(domain: str, identifier: str) -> str:
    return _sha256(domain.encode("ascii") + b"\0" + _ascii_key(identifier))


def _validate_configuration(document: Mapping[str, Any]) -> None:
    _exact_keys(
        document,
        {
            "balance",
            "claim_boundary",
            "cross_runtime_sentinel",
            "dependency_binding",
            "expected_universe",
            "forbidden_runtime_observation_inputs",
            "logical_sharding",
            "placement",
            "post_closure_balance",
            "schema_version",
            "scientific_scope",
            "status",
        },
        name="dispatch configuration",
    )
    if (
        document["schema_version"] != "0.2.0"
        or document["status"] != M_CORE_V02_RESULT_BLIND_DISPATCH_STATUS
    ):
        raise MCoreV02ResultBlindDispatchConfigurationError("schema or held status drifted")
    scope = _exact_keys(
        document["scientific_scope"],
        {"domain", "network_meaning", "purpose"},
        name="scientific scope",
    )
    if (
        scope["domain"] != "urban_road_traffic_network_signal_control"
        or scope["network_meaning"] != "road_transportation_network_only"
        or scope["purpose"]
        != "result_blind_parent_block_sharding_and_pre_execution_host_runtime_placement"
    ):
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "urban-road traffic scientific scope drifted"
        )
    claims = _exact_keys(
        document["claim_boundary"],
        {
            "causal_effect_claimed",
            "empirical_evidence_claimed",
            "field_control_effectiveness_claimed",
            "formal_research_execution_allowed",
            "publication_readiness_claimed",
            "research_simulation_executed",
        },
        name="claim boundary",
    )
    if any(value is not False for value in claims.values()):
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "dispatch pre-contract cannot make research claims or authorize execution"
        )
    forbidden = document["forbidden_runtime_observation_inputs"]
    if type(forbidden) is not tuple or forbidden != FORBIDDEN_RUNTIME_OBSERVATION_INPUTS:
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "forbidden result-observation input registry drifted"
        )
    universe = _exact_keys(
        document["expected_universe"],
        {
            "canonical_roster_execution_unit_count",
            "g3_hash_selected_measurement_semantic_execution_count",
            "g3_parent_block_count",
            "g3_reference_support_semantic_execution_count",
            "legacy_execution_unit_count",
            "logical_parent_block_count",
            "measurement_scheduled_semantic_execution_count",
            "semantic_execution_count",
            "structural_not_applicable_attempt_count",
            "u100_attempt_count",
        },
        name="expected universe",
    )
    expected_universe = {
        "canonical_roster_execution_unit_count": CANONICAL_ROSTER_EXECUTION_UNIT_COUNT,
        "g3_hash_selected_measurement_semantic_execution_count": (
            G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
        ),
        "g3_parent_block_count": G3_PARENT_BLOCK_COUNT,
        "g3_reference_support_semantic_execution_count": (
            G3_REFERENCE_SUPPORT_SEMANTIC_EXECUTION_COUNT
        ),
        "legacy_execution_unit_count": LEGACY_EXECUTION_UNIT_COUNT,
        "logical_parent_block_count": LOGICAL_PARENT_BLOCK_COUNT,
        "measurement_scheduled_semantic_execution_count": (
            MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
        ),
        "semantic_execution_count": SEMANTIC_EXECUTION_COUNT,
        "structural_not_applicable_attempt_count": 0,
        "u100_attempt_count": 0,
    }
    if dict(universe) != expected_universe or any(
        type(value) is not int for value in universe.values()
    ):
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "expected semantic execution universe drifted"
        )
    dependencies = _exact_keys(
        document["dependency_binding"],
        {
            "bound_execution_config_path",
            "bound_execution_config_sha256",
            "execution_attempt_config_path",
            "execution_attempt_config_sha256",
            "operating_matrix_content_sha256",
            "phase1_roster_config_path",
            "phase1_roster_config_sha256",
            "raw_pairing_catalog_semantic_sha256",
            "raw_pairing_config_path",
            "raw_pairing_config_sha256",
            "raw_pairing_validation_receipt_sha256",
            "roster_universe_sha256",
        },
        name="dependency binding",
    )
    expected_dependencies = {
        "bound_execution_config_path": "configs/mechanisms/m_core_v02_bound_execution.json",
        "bound_execution_config_sha256": bound_execution.M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256,
        "execution_attempt_config_path": ("configs/mechanisms/m_core_v02_execution_attempt.json"),
        "execution_attempt_config_sha256": (
            execution_attempt.M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256
        ),
        "operating_matrix_content_sha256": _EXPECTED_MATRIX_SHA256,
        "phase1_roster_config_path": (
            "configs/mechanisms/m_core_phase1_roster_development_v0.2.json"
        ),
        "phase1_roster_config_sha256": phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256,
        "raw_pairing_catalog_semantic_sha256": _EXPECTED_PAIRING_CATALOG_SHA256,
        "raw_pairing_config_path": "configs/mechanisms/m_core_v02_raw_response_pairing.json",
        "raw_pairing_config_sha256": raw_pairing.M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256,
        "raw_pairing_validation_receipt_sha256": _EXPECTED_PAIRING_RECEIPT_SHA256,
        "roster_universe_sha256": _EXPECTED_ROSTER_UNIVERSE_SHA256,
    }
    if dict(dependencies) != expected_dependencies:
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "upstream byte or reconstructed-universe binding drifted"
        )
    sharding = _exact_keys(
        document["logical_sharding"],
        {
            "block_hash_domain_separator",
            "block_weight",
            "expected_g3_hash_selected_semantic_counts_per_shard",
            "expected_g3_reference_support_semantic_counts_per_shard",
            "expected_parent_to_shard_projection_sha256",
            "expected_shard_block_counts",
            "expected_shard_semantic_execution_counts",
            "expected_total_semantic_weight_range",
            "host_or_runtime_identity_is_an_input",
            "parent_pair_id_block_must_not_split",
            "shard_count",
            "shard_id_format",
            "tie_break",
        },
        name="logical sharding",
    )
    if (
        sharding["block_hash_domain_separator"] != LOGICAL_BLOCK_HASH_DOMAIN
        or sharding["block_weight"]
        != "COUNT_OF_EXPANDED_STRICT_SUBCRITICAL_PF0_PF1_PF2_SEMANTIC_EXECUTIONS"
        or sharding["expected_g3_hash_selected_semantic_counts_per_shard"]
        != _EXPECTED_G3_HASH_SELECTED_COUNTS
        or sharding["expected_g3_reference_support_semantic_counts_per_shard"]
        != _EXPECTED_G3_SUPPORT_COUNTS
        or sharding["expected_parent_to_shard_projection_sha256"]
        != _EXPECTED_PARENT_TO_SHARD_PROJECTION_SHA256
        or sharding["expected_shard_block_counts"] != _EXPECTED_SHARD_BLOCK_COUNTS
        or sharding["expected_shard_semantic_execution_counts"] != _EXPECTED_SHARD_SEMANTIC_COUNTS
        or sharding["expected_total_semantic_weight_range"] != _EXPECTED_TOTAL_WEIGHT_RANGE
        or sharding["host_or_runtime_identity_is_an_input"] is not False
        or sharding["parent_pair_id_block_must_not_split"] is not True
        or sharding["shard_count"] != LOGICAL_SHARD_COUNT
        or sharding["shard_id_format"] != "LOGICAL_SHARD_{zero_padded_two_digit_index}"
        or sharding["tie_break"] != "FULL_SHA256_THEN_PARENT_PAIR_ID_ASCII"
    ):
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "host-neutral logical sharding rule drifted"
        )
    balance = _exact_keys(
        document["balance"],
        {
            "assignment_objective_order",
            "axes",
            "block_order",
            "coverage_required_when_carrier_block_count_at_least_shard_count",
            "level_range_limit_multiplier_of_max_single_block_contribution",
            "maximum_total_semantic_weight_range",
        },
        name="balance rule",
    )
    if (
        balance["assignment_objective_order"]
        != (
            "MINIMIZE_MAX_NORMALIZED_AXIS_DEVIATION",
            "MINIMIZE_SUM_NORMALIZED_SQUARED_AXIS_AND_WEIGHT_DEVIATION",
            "MINIMIZE_CURRENT_SHARD_WEIGHT",
            "SHARD_ID_ASCII",
        )
        or balance["axes"] != BALANCE_AXES
        or balance["block_order"]
        != (
            "DESCENDING_MAX_AXIS_RARITY_FRACTION",
            "DESCENDING_SUM_AXIS_RARITY_FRACTION",
            "DESCENDING_SEMANTIC_EXECUTION_WEIGHT",
            "BLOCK_HASH_ASCENDING",
            "PARENT_PAIR_ID_ASCII",
        )
        or balance["coverage_required_when_carrier_block_count_at_least_shard_count"] is not True
        or balance["level_range_limit_multiplier_of_max_single_block_contribution"]
        != _LEVEL_RANGE_MULTIPLIER
        or balance["maximum_total_semantic_weight_range"] != _MAXIMUM_TOTAL_WEIGHT_RANGE
    ):
        raise MCoreV02ResultBlindDispatchConfigurationError("result-blind balance rule drifted")
    sentinel = _exact_keys(
        document["cross_runtime_sentinel"],
        {
            "candidate_domain",
            "candidate_parent_block_count",
            "candidate_semantic_execution_count",
            "count_rule",
            "disjoint_from_all_g3_parent_blocks",
            "duplicated_attempts_are_scientific_samples",
            "expected_selected_parent_pair_id_projection_sha256",
            "expected_selected_semantic_execution_id_projection_sha256",
            "fraction_denominator",
            "fraction_numerator",
            "hash_domain_separator",
            "sampling_unit",
            "selected_parent_block_count",
            "selected_semantic_execution_count",
            "selection_objective_order",
            "tie_break",
        },
        name="cross-runtime sentinel",
    )
    if (
        sentinel["candidate_domain"] != "PARENT_BLOCKS_WITH_ONLY_STANDARD_G0_G1_G2_EXECUTIONS"
        or sentinel["candidate_parent_block_count"] != CROSS_RUNTIME_SENTINEL_CANDIDATE_BLOCK_COUNT
        or sentinel["candidate_semantic_execution_count"] != 20_952
        or sentinel["count_rule"]
        != "FLOOR_CANDIDATE_BLOCK_COUNT_TIMES_NUMERATOR_DIVIDED_BY_DENOMINATOR"
        or sentinel["disjoint_from_all_g3_parent_blocks"] is not True
        or sentinel["duplicated_attempts_are_scientific_samples"] is not False
        or sentinel["expected_selected_parent_pair_id_projection_sha256"]
        != _EXPECTED_SENTINEL_PARENT_PROJECTION_SHA256
        or sentinel["expected_selected_semantic_execution_id_projection_sha256"]
        != _EXPECTED_SENTINEL_SEMANTIC_PROJECTION_SHA256
        or sentinel["fraction_denominator"] != _SENTINEL_FRACTION_DENOMINATOR
        or sentinel["fraction_numerator"] != _SENTINEL_FRACTION_NUMERATOR
        or sentinel["hash_domain_separator"] != CROSS_RUNTIME_SENTINEL_HASH_DOMAIN
        or sentinel["sampling_unit"] != "COMPLETE_PARENT_PAIR_ID_BLOCK"
        or sentinel["selected_parent_block_count"] != CROSS_RUNTIME_SENTINEL_BLOCK_COUNT
        or sentinel["selected_semantic_execution_count"]
        != CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT
        or sentinel["selection_objective_order"]
        != (
            "MINIMIZE_MAX_NORMALIZED_PREFIX_AXIS_DEVIATION",
            "MINIMIZE_SUM_NORMALIZED_SQUARED_PREFIX_AXIS_AND_WEIGHT_DEVIATION",
            "SENTINEL_HASH_ASCENDING",
            "PARENT_PAIR_ID_ASCII",
        )
        or sentinel["tie_break"] != "FULL_SHA256_THEN_PARENT_PAIR_ID_ASCII"
    ):
        raise MCoreV02ResultBlindDispatchConfigurationError("cross-runtime sentinel rule drifted")
    post_closure = _exact_keys(
        document["post_closure_balance"],
        {
            "all_axis_cross_runtime_sentinel_semantic_execution_count",
            "expected_dispatched_semantic_execution_count_range",
            "expected_dispatched_semantic_execution_counts_per_shard",
            "expected_g3_hash_selected_projection_sha256",
            "expected_initial_parent_to_shard_projection_sha256",
            "expected_primary_measurement_semantic_execution_counts_per_shard",
            "expected_refinement_iteration_count",
            "expected_shared_compatibility_and_reference_closure_count",
            "expected_shared_compatibility_semantic_execution_count",
            "expected_total_dispatched_attempt_coordinate_count",
            "g3_hash_selected_measurement_semantic_execution_count",
            "maximum_dispatched_semantic_execution_count_range",
            "one_logical_shard_per_target",
            "post_closure_workload_definition",
            "reference_closure_included_in_balance",
            "refinement_candidate_shard_pairs",
            "refinement_hard_constraints",
            "refinement_move",
            "refinement_objective_order",
            "refinement_tie_break",
            "shared_compatibility_domains_disjoint",
            "target_count",
        },
        name="post-closure balance",
    )
    if (
        post_closure["all_axis_cross_runtime_sentinel_semantic_execution_count"]
        != CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT
        or post_closure["expected_dispatched_semantic_execution_count_range"]
        != _EXPECTED_POST_CLOSURE_DISPATCH_RANGE
        or post_closure["expected_dispatched_semantic_execution_counts_per_shard"]
        != _EXPECTED_POST_CLOSURE_DISPATCH_COUNTS
        or post_closure["expected_g3_hash_selected_projection_sha256"]
        != _EXPECTED_G3_HASH_SELECTED_PROJECTION_SHA256
        or post_closure["expected_initial_parent_to_shard_projection_sha256"]
        != _EXPECTED_INITIAL_PARENT_TO_SHARD_PROJECTION_SHA256
        or post_closure["expected_primary_measurement_semantic_execution_counts_per_shard"]
        != _EXPECTED_PRIMARY_MEASUREMENT_COUNTS
        or post_closure["expected_refinement_iteration_count"]
        != _EXPECTED_REFINEMENT_ITERATION_COUNT
        or post_closure["expected_shared_compatibility_and_reference_closure_count"]
        != _EXPECTED_SHARED_COMPATIBILITY_AND_CLOSURE_COUNT
        or post_closure["expected_shared_compatibility_semantic_execution_count"]
        != _EXPECTED_SHARED_COMPATIBILITY_COUNT
        or post_closure["expected_total_dispatched_attempt_coordinate_count"]
        != _EXPECTED_TOTAL_DISPATCH_ATTEMPT_COORDINATE_COUNT
        or post_closure["g3_hash_selected_measurement_semantic_execution_count"]
        != G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
        or post_closure["maximum_dispatched_semantic_execution_count_range"]
        != _MAXIMUM_POST_CLOSURE_DISPATCH_RANGE
        or post_closure["one_logical_shard_per_target"] is not True
        or post_closure["post_closure_workload_definition"] != _POST_CLOSURE_WORKLOAD_DEFINITION
        or post_closure["reference_closure_included_in_balance"] is not True
        or post_closure["refinement_candidate_shard_pairs"]
        != "CURRENT_MAX_DISPATCHED_COUNT_SHARDS_TO_CURRENT_MIN_DISPATCHED_COUNT_SHARDS"
        or post_closure["refinement_hard_constraints"]
        != (
            "COMPLETE_PARENT_PAIR_ID_BLOCKS",
            "EXACT_18_G3_REFERENCE_SUPPORT_SEMANTICS_PER_SHARD",
            "TOTAL_SEMANTIC_WEIGHT_RANGE_AT_MOST_72",
            "ALL_COVERABLE_AXIS_LEVELS_PRESENT_PER_SHARD",
            "AXIS_LEVEL_RANGE_AT_MOST_THREE_MAXIMUM_SINGLE_BLOCK_CONTRIBUTIONS",
        )
        or post_closure["refinement_move"] != "PAIRWISE_PARENT_BLOCK_SWAP"
        or post_closure["refinement_objective_order"]
        != (
            "MINIMIZE_DISPATCHED_COUNT_RANGE",
            "MINIMIZE_SUM_SQUARED_EIGHT_SCALED_DISPATCHED_COUNT_DEVIATION",
            "MINIMIZE_MAXIMUM_DISPATCHED_COUNT",
        )
        or post_closure["refinement_tie_break"]
        != "SOURCE_PARENT_PAIR_ID_ASCII_THEN_DESTINATION_PARENT_PAIR_ID_ASCII_THEN_SHARD_ID_ASCII"
        or post_closure["shared_compatibility_domains_disjoint"] is not True
        or post_closure["target_count"] != _REQUIRED_TARGET_COUNT
    ):
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "post-closure workload balance rule drifted"
        )
    placement = _exact_keys(
        document["placement"],
        {
            "all_target_environment_identities_unique",
            "all_targets_required_equal_fields",
            "all_members_of_same_parent_pair_id_share_logical_shard",
            "attempt_instance_fields_allowed_to_differ_within_pair",
            "cross_runtime_sentinel_repeated_on_every_target",
            "environment_identity_excluded_fields",
            "environment_identity_fields",
            "formal_attempt_identity_constructed_by_this_precontract",
            "forbidden_post_result_identity_fields",
            "g3_hash_selected_compatibility_repeated_on_every_target",
            "g3_hash_selected_measurement_semantic_execution_count",
            "g3_reference_support_role",
            "logical_plan_must_not_change_with_target_list",
            "minimum_distinct_runtime_stack_dependency_identities",
            "one_logical_shard_per_target",
            "pair_attempt_identity_shard_ids_may_differ",
            "post_completion_receipt_binding",
            "primary_shard_assignment",
            "primary_semantic_execution_count",
            "primary_semantic_execution_domain",
            "reference_closure_equal_environment_fields",
            "reference_closure_required_per_host_runtime_repeat",
            "required_target_count",
            "required_target_count_scope",
            "raw_pair_members_from_distinct_parent_pair_ids_may_have_different_logical_shards",
            "runtime_and_repeat_copies_are_scientific_samples",
            "target_authenticity_verified_by_this_contract",
            "upstream_attempt_identity_phase_required",
        },
        name="placement rule",
    )
    if (
        placement["all_target_environment_identities_unique"] is not True
        or placement["all_targets_required_equal_fields"]
        != (
            "execution_scope",
            "implementation_id",
            "source_snapshot_id",
            "source_archive_sha256",
        )
        or placement["attempt_instance_fields_allowed_to_differ_within_pair"]
        != _RAW_PAIR_ALLOWED_INSTANCE_DIFFERENCES
        or placement["all_members_of_same_parent_pair_id_share_logical_shard"] is not True
        or placement["cross_runtime_sentinel_repeated_on_every_target"] is not True
        or placement["environment_identity_excluded_fields"]
        != _ENVIRONMENT_IDENTITY_EXCLUDED_FIELDS
        or placement["environment_identity_fields"] != _ENVIRONMENT_IDENTITY_FIELDS
        or placement["formal_attempt_identity_constructed_by_this_precontract"] is not False
        or placement["forbidden_post_result_identity_fields"]
        != _FORBIDDEN_POST_RESULT_IDENTITY_FIELDS
        or placement["g3_hash_selected_compatibility_repeated_on_every_target"] is not True
        or placement["g3_hash_selected_measurement_semantic_execution_count"]
        != G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
        or placement["g3_reference_support_role"]
        != "REFERENCE_ONLY_NEVER_PERTURBED_OR_LOGICAL_ANCHOR"
        or placement["logical_plan_must_not_change_with_target_list"] is not True
        or placement["minimum_distinct_runtime_stack_dependency_identities"]
        != _MINIMUM_DISTINCT_RUNTIME_DEPENDENCY_IDENTITIES
        or placement["one_logical_shard_per_target"] is not True
        or placement["pair_attempt_identity_shard_ids_may_differ"] is not True
        or placement["post_completion_receipt_binding"]
        != "DEFERRED_NOT_REQUIRED_OR_SYNTHESIZED_BY_THIS_PRECONTRACT"
        or placement["primary_shard_assignment"]
        != "SORT_ENVIRONMENT_ID_ASCENDING_THEN_ONE_TO_ONE_WITH_LOGICAL_SHARDS"
        or type(placement["primary_semantic_execution_count"]) is not int
        or placement["primary_semantic_execution_count"]
        != MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
        or placement["primary_semantic_execution_domain"]
        != "MEASUREMENT_SCHEDULED_ONLY_EXCLUDES_G3_REFERENCE_SUPPORT"
        or placement["reference_closure_equal_environment_fields"] != _RAW_PAIR_EQUAL_FIELDS
        or placement["reference_closure_required_per_host_runtime_repeat"] is not True
        or placement["required_target_count"] != _REQUIRED_TARGET_COUNT
        or placement["required_target_count_scope"]
        != "CURRENT_EIGHT_CPU_ENVIRONMENT_DESIGN_CAPACITY_REQUIRES_NEW_PLACEMENT_VERSION_TO_CHANGE"
        or placement[
            "raw_pair_members_from_distinct_parent_pair_ids_may_have_different_logical_shards"
        ]
        is not True
        or placement["runtime_and_repeat_copies_are_scientific_samples"] is not False
        or placement["target_authenticity_verified_by_this_contract"] is not False
        or placement["upstream_attempt_identity_phase_required"]
        != bound_execution.PRE_RESULT_IDENTITY_PHASE
        or placement["upstream_attempt_identity_phase_required"] != "PRE_RESULT"
    ):
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "host/runtime placement boundary drifted"
        )


@dataclass(frozen=True, slots=True)
class MCoreV02ResultBlindDispatchContract:
    path: Path
    sha256: str
    canonical_sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
        if (
            type(self.path) is not _PATH_TYPE
            or self.path != M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_PATH
        ):
            raise MCoreV02ResultBlindDispatchConfigurationError(
                "only the canonical dispatch configuration path is accepted"
            )
        if self.sha256 != M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256:
            raise MCoreV02ResultBlindDispatchConfigurationError(
                "dispatch configuration byte digest drifted"
            )
        if self.canonical_sha256 != M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_CANONICAL_SHA256:
            raise MCoreV02ResultBlindDispatchConfigurationError(
                "dispatch configuration canonical digest drifted"
            )
        if type(self.document) not in _EXACT_MAPPING_TYPES:
            raise TypeError("dispatch contract document must be exact mapping or mappingproxy")
        _validate_configuration(self.document)
        if _sha256(_canonical_bytes(_thaw(self.document))) != self.canonical_sha256:
            raise MCoreV02ResultBlindDispatchConfigurationError(
                "dispatch configuration canonical bytes disagree with the contract"
            )
        object.__setattr__(self, "document", _deep_freeze(_thaw(self.document), name="document"))


def load_m_core_v02_result_blind_dispatch_contract(
    config_path: Path = M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_PATH,
) -> MCoreV02ResultBlindDispatchContract:
    if type(config_path) is not _PATH_TYPE:
        raise TypeError("config_path must be an exact pathlib.Path")
    try:
        resolved = config_path.resolve(strict=True)
        expected = M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_PATH.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "dispatch configuration path cannot be resolved"
        ) from exc
    if resolved != expected:
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "only the canonical dispatch configuration is accepted"
        )
    try:
        raw = resolved.read_bytes()
    except OSError as exc:
        raise MCoreV02ResultBlindDispatchConfigurationError(
            "cannot read dispatch configuration"
        ) from exc
    if _sha256(raw) != M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256:
        raise MCoreV02ResultBlindDispatchConfigurationError("dispatch configuration bytes changed")
    decoded = _decode_strict_json(raw, name="dispatch configuration")
    frozen = _deep_freeze(decoded, name="dispatch configuration")
    return MCoreV02ResultBlindDispatchContract(
        path=expected,
        sha256=_sha256(raw),
        canonical_sha256=_sha256(_canonical_bytes(decoded)),
        document=frozen,  # type: ignore[arg-type]
    )


def validate_m_core_v02_result_blind_dispatch_contract(contract: object) -> None:
    if type(contract) is not MCoreV02ResultBlindDispatchContract:
        raise TypeError("contract must be exact MCoreV02ResultBlindDispatchContract")
    MCoreV02ResultBlindDispatchContract.__post_init__(contract)


@dataclass(frozen=True, slots=True)
class _ParentBlock:
    parent_pair_id: str
    roster_execution_unit_ids: tuple[str, ...]
    scientific_execution_ids: tuple[str, ...]
    axis_counts: Mapping[str, Mapping[str, int]]
    semantic_execution_weight: int
    contains_g3_execution: bool
    contains_g3_reference_support: bool
    block_hash_sha256: str


@dataclass(frozen=True, slots=True)
class _ValidatedUniverse:
    matrix: bound_execution.MCoreV02OperatingPointExecutionMatrix
    pairing_catalog: raw_pairing.MCoreV02RawResponsePairingCatalog
    pairing_session: raw_pairing.ValidatedMCoreV02RawResponsePairingSession
    rows_by_execution_unit_id: Mapping[str, Mapping[str, Any]]
    blocks_by_parent_pair_id: Mapping[str, _ParentBlock]
    ordered_parent_pair_ids: tuple[str, ...]
    g3_parent_pair_ids: tuple[str, ...]
    g3_hash_selected_measurement_scientific_execution_ids: tuple[str, ...]


def _parse_scientific_execution_id(value: str) -> tuple[str, str, str]:
    _ascii_id(value, name="scientific_execution_id")
    if not value.startswith("SCIENTIFIC::") or "::RESTRICTION::" not in value:
        raise MCoreV02ResultBlindDispatchValidationError("scientific execution id framing drifted")
    prefix, operating = value.rsplit("::OPERATING::", 1)
    execution_prefix, restriction = prefix.rsplit("::RESTRICTION::", 1)
    execution_unit_id = execution_prefix.removeprefix("SCIENTIFIC::")
    if (
        not execution_unit_id.startswith("EXECUTION::")
        or restriction not in raw_pairing.RESTRICTION_STRUCTURE_ORDER
        or operating not in raw_pairing.OPERATING_POINT_ORDER
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "legacy, U100, or unknown semantic execution is forbidden"
        )
    return execution_unit_id, restriction, operating


def _row_axis_values(row: Mapping[str, Any], restriction: str, operating: str) -> dict[str, str]:
    result = {
        "topology_id": row["topology_id"],
        "perturbation_family": row["perturbation_family"],
        "base_state_id": row["base_state_id"],
        "direction_id": row["direction_id"],
        "epsilon_label": row["epsilon"],
        "event_location_id": row["event_location_id"],
        "recovery_id": row["recovery_id"],
        "solver_grid_id": row["solver_grid_id"],
        "planned_grid_role": row["planned_grid_role"],
        "canonical_role": row["canonical_role"],
        "restriction_structure_id": restriction,
        "operating_point_id": operating,
    }
    if tuple(result) != BALANCE_AXES or any(type(value) is not str for value in result.values()):
        raise MCoreV02ResultBlindDispatchValidationError(
            "scientific balance-axis projection drifted"
        )
    return result


def _load_validated_universe() -> _ValidatedUniverse:
    _roster_contract, artifacts = phase1_roster.construct_m_core_phase1_roster_v02()
    rows = artifacts.get("execution_rows.jsonl")
    if type(rows) is not list or len(rows) != (
        CANONICAL_ROSTER_EXECUTION_UNIT_COUNT + LEGACY_EXECUTION_UNIT_COUNT
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "execution roster count or exact type drifted"
        )
    canonical_rows: list[Mapping[str, Any]] = []
    legacy_rows: list[Mapping[str, Any]] = []
    for index, row in enumerate(rows):
        if type(row) is not dict:
            raise MCoreV02ResultBlindDispatchValidationError(
                f"execution roster row {index} has a hostile exact type"
            )
        if row.get("canonical_scenario_id") is None:
            legacy_rows.append(row)
            continue
        canonical_rows.append(row)
        if (
            row.get("row_kind") != "SCIENTIFIC_EXECUTION_UNIT"
            or row.get("execution_authorized") is not False
            or row.get("retained_state") != "UNRESOLVED"
            or row.get("execution_state") != "HELD_NOT_ATTEMPTED"
            or any(row.get(field_name) is not None for field_name in _UNBOUND_ROSTER_FIELDS)
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "a canonical roster row contains an attempted or bound execution"
            )
    if len(canonical_rows) != CANONICAL_ROSTER_EXECUTION_UNIT_COUNT or len(legacy_rows) != (
        LEGACY_EXECUTION_UNIT_COUNT
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "canonical/legacy roster partition drifted"
        )
    rows_by_id: dict[str, Mapping[str, Any]] = {}
    for row in canonical_rows:
        execution_unit_id = _ascii_id(row.get("execution_unit_id"), name="execution_unit_id")
        if execution_unit_id in rows_by_id:
            raise MCoreV02ResultBlindDispatchValidationError(
                "duplicate canonical execution unit id"
            )
        rows_by_id[execution_unit_id] = MappingProxyType(dict(row))

    matrix = bound_execution.construct_m_core_v02_operating_point_execution_matrix()
    bound_execution.validate_m_core_v02_operating_point_execution_matrix(matrix)
    if (
        matrix.content_sha256 != _EXPECTED_MATRIX_SHA256
        or len(matrix.canonical_roster_execution_unit_ids) != CANONICAL_ROSTER_EXECUTION_UNIT_COUNT
        or set(matrix.canonical_roster_execution_unit_ids) != set(rows_by_id)
        or len(matrix.scientific_execution_ids) != SEMANTIC_EXECUTION_COUNT
        or len(matrix.measurement_scheduled_scientific_execution_ids)
        != MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
        or len(matrix.g3_reference_support_scientific_execution_ids)
        != G3_REFERENCE_SUPPORT_SEMANTIC_EXECUTION_COUNT
        or matrix.execution_authorized is not False
    ):
        raise MCoreV02ResultBlindDispatchValidationError("operating matrix exact universe drifted")
    if any("U_ON_1_000_BOUNDARY" in value for value in matrix.scientific_execution_ids):
        raise MCoreV02ResultBlindDispatchValidationError(
            "U100 analytic boundary acquired an execution attempt"
        )

    catalog = raw_pairing.construct_m_core_v02_raw_response_pairing_catalog()
    session = raw_pairing.open_m_core_v02_raw_response_pairing_session(catalog)
    upstream_environment = catalog.contract.document.get("within_pair_attempt_environment_equality")
    expected_pre_result_digest_fields = {
        *_RAW_PAIR_EQUAL_FIELDS,
        "semantic_sha256",
        "shard_id",
        "attempt_id",
    }
    if (
        catalog.semantic_sha256 != _EXPECTED_PAIRING_CATALOG_SHA256
        or session.validation_receipt_sha256 != _EXPECTED_PAIRING_RECEIPT_SHA256
        or session.roster_universe_sha256 != _EXPECTED_ROSTER_UNIVERSE_SHA256
        or type(upstream_environment) not in _EXACT_MAPPING_TYPES
        or upstream_environment.get("required_equal_fields") != _RAW_PAIR_EQUAL_FIELDS
        or upstream_environment.get("allowed_instance_differences")
        != _RAW_PAIR_ALLOWED_INSTANCE_DIFFERENCES
        or bound_execution.PRE_RESULT_IDENTITY_PHASE != "PRE_RESULT"
        or set(bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS)
        != expected_pre_result_digest_fields
        or set(_FORBIDDEN_POST_RESULT_IDENTITY_FIELDS)
        & set(bound_execution.PRE_RESULT_ATTEMPT_DIGEST_FIELDS)
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "raw-pair catalog or roster-universe binding drifted"
        )

    semantic_by_parent: dict[str, list[str]] = defaultdict(list)
    roster_by_parent: dict[str, set[str]] = defaultdict(set)
    counts_by_parent: dict[str, dict[str, Counter[str]]] = defaultdict(
        lambda: {axis: Counter() for axis in BALANCE_AXES}
    )
    for scientific_id in matrix.scientific_execution_ids:
        execution_unit_id, restriction, operating = _parse_scientific_execution_id(scientific_id)
        row = rows_by_id.get(execution_unit_id)
        if row is None:
            raise MCoreV02ResultBlindDispatchValidationError(
                "semantic execution does not bind one current canonical roster row"
            )
        parent_pair_id = _ascii_id(row["parent_pair_id"], name="parent_pair_id")
        semantic_by_parent[parent_pair_id].append(scientific_id)
        roster_by_parent[parent_pair_id].add(execution_unit_id)
        for axis, level in _row_axis_values(row, restriction, operating).items():
            counts_by_parent[parent_pair_id][axis][level] += 1

    if len(semantic_by_parent) != LOGICAL_PARENT_BLOCK_COUNT:
        raise MCoreV02ResultBlindDispatchValidationError("logical parent block count drifted")
    support_set = frozenset(matrix.g3_reference_support_scientific_execution_ids)
    blocks: dict[str, _ParentBlock] = {}
    for parent_pair_id in sorted(semantic_by_parent, key=_ascii_key):
        semantic_ids = tuple(semantic_by_parent[parent_pair_id])
        roster_ids = tuple(sorted(roster_by_parent[parent_pair_id], key=_ascii_key))
        row_roles = {rows_by_id[item]["planned_grid_role"] for item in roster_ids}
        contains_g3 = any(rows_by_id[item]["solver_grid_id"] == "G3" for item in roster_ids)
        contains_support = bool(set(semantic_ids) & support_set)
        if contains_support and "G3_REFERENCE_SUPPORT" not in row_roles:
            raise MCoreV02ResultBlindDispatchValidationError(
                "G3 support semantics lost their reference-only roster role"
            )
        frozen_axis_counts = MappingProxyType(
            {
                axis: MappingProxyType(
                    dict(
                        sorted(
                            counts_by_parent[parent_pair_id][axis].items(),
                            key=lambda item: _ascii_key(item[0]),
                        )
                    )
                )
                for axis in BALANCE_AXES
            }
        )
        blocks[parent_pair_id] = _ParentBlock(
            parent_pair_id=parent_pair_id,
            roster_execution_unit_ids=roster_ids,
            scientific_execution_ids=semantic_ids,
            axis_counts=frozen_axis_counts,
            semantic_execution_weight=len(semantic_ids),
            contains_g3_execution=contains_g3,
            contains_g3_reference_support=contains_support,
            block_hash_sha256=_domain_hash(LOGICAL_BLOCK_HASH_DOMAIN, parent_pair_id),
        )
    g3_parent_ids = tuple(
        parent_pair_id
        for parent_pair_id in sorted(blocks, key=_ascii_key)
        if blocks[parent_pair_id].contains_g3_execution
    )
    if len(g3_parent_ids) != G3_PARENT_BLOCK_COUNT:
        raise MCoreV02ResultBlindDispatchValidationError("G3 parent block count drifted")
    g3_hash_selected_execution_unit_ids = {
        execution_unit_id
        for execution_unit_id, row in rows_by_id.items()
        if row["planned_grid_role"] == "G3_HASH_SELECTED_SENTINEL"
    }
    g3_hash_selected_semantics = tuple(
        semantic_id
        for semantic_id in matrix.measurement_scheduled_scientific_execution_ids
        if _parse_scientific_execution_id(semantic_id)[0] in g3_hash_selected_execution_unit_ids
    )
    if (
        len(g3_hash_selected_semantics) != G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
        or set(g3_hash_selected_semantics) & support_set
        or _sha256(_canonical_bytes(list(g3_hash_selected_semantics)))
        != _EXPECTED_G3_HASH_SELECTED_PROJECTION_SHA256
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "G3 hash-selected compatibility measurement universe drifted"
        )
    return _ValidatedUniverse(
        matrix=matrix,
        pairing_catalog=catalog,
        pairing_session=session,
        rows_by_execution_unit_id=MappingProxyType(rows_by_id),
        blocks_by_parent_pair_id=MappingProxyType(blocks),
        ordered_parent_pair_ids=tuple(sorted(blocks, key=_ascii_key)),
        g3_parent_pair_ids=g3_parent_ids,
        g3_hash_selected_measurement_scientific_execution_ids=(g3_hash_selected_semantics),
    )


def _axis_count_payload(axis_counts: Mapping[str, Mapping[str, int]]) -> dict[str, object]:
    return {axis: dict(axis_counts[axis]) for axis in BALANCE_AXES}


def _block_assignment_payload(value: MCoreV02LogicalBlockAssignment) -> dict[str, object]:
    return {
        "configuration_sha256": value.configuration_sha256,
        "parent_pair_id": value.parent_pair_id,
        "shard_id": value.shard_id,
        "block_hash_sha256": value.block_hash_sha256,
        "semantic_execution_weight": value.semantic_execution_weight,
        "roster_execution_unit_ids": list(value.roster_execution_unit_ids),
        "scientific_execution_ids": list(value.scientific_execution_ids),
        "contains_g3_execution": value.contains_g3_execution,
        "contains_g3_reference_support": value.contains_g3_reference_support,
        "axis_count_sha256": value.axis_count_sha256,
    }


@dataclass(frozen=True, slots=True)
class MCoreV02LogicalBlockAssignment:
    configuration_sha256: str
    parent_pair_id: str
    shard_id: str
    block_hash_sha256: str
    semantic_execution_weight: int
    roster_execution_unit_ids: tuple[str, ...]
    scientific_execution_ids: tuple[str, ...]
    contains_g3_execution: bool
    contains_g3_reference_support: bool
    axis_count_sha256: str
    content_sha256: str

    def __post_init__(self) -> None:
        if self.configuration_sha256 != M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256:
            raise MCoreV02ResultBlindDispatchValidationError(
                "block assignment configuration binding drifted"
            )
        _ascii_id(self.parent_pair_id, name="assignment.parent_pair_id")
        if self.shard_id not in LOGICAL_SHARD_IDS:
            raise MCoreV02ResultBlindDispatchValidationError("unknown logical shard id")
        _hex64(self.block_hash_sha256, name="assignment.block_hash_sha256")
        _hex64(self.axis_count_sha256, name="assignment.axis_count_sha256")
        if type(self.roster_execution_unit_ids) is not tuple or not self.roster_execution_unit_ids:
            raise TypeError("assignment roster ids must be a non-empty exact tuple")
        if type(self.scientific_execution_ids) is not tuple or not self.scientific_execution_ids:
            raise TypeError("assignment scientific ids must be a non-empty exact tuple")
        if len(set(self.roster_execution_unit_ids)) != len(self.roster_execution_unit_ids):
            raise MCoreV02ResultBlindDispatchValidationError("duplicate roster id in block")
        if len(set(self.scientific_execution_ids)) != len(self.scientific_execution_ids):
            raise MCoreV02ResultBlindDispatchValidationError("duplicate semantic id in block")
        if self.semantic_execution_weight != len(self.scientific_execution_ids):
            raise MCoreV02ResultBlindDispatchValidationError("block weight is not exact")
        _exact_bool(self.contains_g3_execution, name="contains_g3_execution")
        _exact_bool(
            self.contains_g3_reference_support,
            name="contains_g3_reference_support",
        )
        for identifier in (*self.roster_execution_unit_ids, *self.scientific_execution_ids):
            _ascii_id(identifier, name="assignment identifier")
        if self.content_sha256 != _sha256(_canonical_bytes(_block_assignment_payload(self))):
            raise MCoreV02ResultBlindDispatchValidationError(
                "block assignment content digest drifted"
            )


def _balance_evidence_payload(value: MCoreV02AxisLevelBalanceEvidence) -> dict[str, object]:
    return {
        field.name: getattr(value, field.name)
        for field in fields(MCoreV02AxisLevelBalanceEvidence)
        if field.name != "content_sha256"
    }


@dataclass(frozen=True, slots=True)
class MCoreV02AxisLevelBalanceEvidence:
    configuration_sha256: str
    axis_id: str
    level_id: str
    global_semantic_execution_count: int
    carrier_parent_block_count: int
    maximum_single_block_contribution: int
    shard_semantic_execution_counts: tuple[int, ...]
    observed_range: int
    allowed_range: int
    coverage_required: bool
    coverage_satisfied: bool
    content_sha256: str

    def __post_init__(self) -> None:
        if self.configuration_sha256 != M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256:
            raise MCoreV02ResultBlindDispatchValidationError(
                "balance evidence configuration binding drifted"
            )
        if self.axis_id not in BALANCE_AXES:
            raise MCoreV02ResultBlindDispatchValidationError("unknown balance axis")
        _ascii_id(self.level_id, name="balance.level_id")
        for name in (
            "global_semantic_execution_count",
            "carrier_parent_block_count",
            "maximum_single_block_contribution",
            "observed_range",
            "allowed_range",
        ):
            _exact_int(
                getattr(self, name),
                name=f"balance.{name}",
                minimum=1
                if name
                in {
                    "global_semantic_execution_count",
                    "carrier_parent_block_count",
                    "maximum_single_block_contribution",
                }
                else 0,
            )
        if (
            type(self.shard_semantic_execution_counts) is not tuple
            or len(self.shard_semantic_execution_counts) != LOGICAL_SHARD_COUNT
            or any(
                type(value) is not int or value < 0
                for value in self.shard_semantic_execution_counts
            )
        ):
            raise TypeError("balance shard counts must be eight exact nonnegative integers")
        if sum(self.shard_semantic_execution_counts) != self.global_semantic_execution_count:
            raise MCoreV02ResultBlindDispatchValidationError(
                "axis-level balance counts do not close globally"
            )
        if self.observed_range != max(self.shard_semantic_execution_counts) - min(
            self.shard_semantic_execution_counts
        ):
            raise MCoreV02ResultBlindDispatchValidationError("axis observed range drifted")
        expected_allowed = self.maximum_single_block_contribution * _LEVEL_RANGE_MULTIPLIER
        if self.allowed_range != expected_allowed or self.observed_range > self.allowed_range:
            raise MCoreV02ResultBlindDispatchValidationError(
                "axis-level block-indivisibility tolerance failed"
            )
        expected_coverage = self.carrier_parent_block_count >= LOGICAL_SHARD_COUNT
        if self.coverage_required is not expected_coverage:
            raise MCoreV02ResultBlindDispatchValidationError("coverage rule drifted")
        expected_satisfied = (not expected_coverage) or all(
            value > 0 for value in self.shard_semantic_execution_counts
        )
        if self.coverage_satisfied is not expected_satisfied or not expected_satisfied:
            raise MCoreV02ResultBlindDispatchValidationError(
                "a coverable scientific axis level is absent from a shard"
            )
        if self.content_sha256 != _sha256(_canonical_bytes(_balance_evidence_payload(self))):
            raise MCoreV02ResultBlindDispatchValidationError(
                "balance evidence content digest drifted"
            )


def _sentinel_payload(value: MCoreV02CrossRuntimeSentinelSelection) -> dict[str, object]:
    return {
        "configuration_sha256": value.configuration_sha256,
        "candidate_parent_pair_ids": list(value.candidate_parent_pair_ids),
        "candidate_universe_sha256": value.candidate_universe_sha256,
        "candidate_semantic_execution_count": value.candidate_semantic_execution_count,
        "selected_parent_pair_ids": list(value.selected_parent_pair_ids),
        "selected_scientific_execution_ids": list(value.selected_scientific_execution_ids),
        "selected_axis_evidence_sha256": value.selected_axis_evidence_sha256,
        "g3_parent_pair_ids": list(value.g3_parent_pair_ids),
        "disjoint_from_g3": value.disjoint_from_g3,
        "duplicated_attempts_are_scientific_samples": (
            value.duplicated_attempts_are_scientific_samples
        ),
        "execution_authorized": value.execution_authorized,
    }


@dataclass(frozen=True, slots=True)
class MCoreV02CrossRuntimeSentinelSelection:
    configuration_sha256: str
    candidate_parent_pair_ids: tuple[str, ...]
    candidate_universe_sha256: str
    candidate_semantic_execution_count: int
    selected_parent_pair_ids: tuple[str, ...]
    selected_scientific_execution_ids: tuple[str, ...]
    selected_axis_evidence_sha256: str
    g3_parent_pair_ids: tuple[str, ...]
    disjoint_from_g3: bool
    duplicated_attempts_are_scientific_samples: bool
    execution_authorized: bool
    content_sha256: str

    def __post_init__(self) -> None:
        if self.configuration_sha256 != M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256:
            raise MCoreV02ResultBlindDispatchValidationError(
                "sentinel configuration binding drifted"
            )
        for value, expected_length, name in (
            (
                self.candidate_parent_pair_ids,
                CROSS_RUNTIME_SENTINEL_CANDIDATE_BLOCK_COUNT,
                "sentinel candidates",
            ),
            (
                self.selected_parent_pair_ids,
                CROSS_RUNTIME_SENTINEL_BLOCK_COUNT,
                "selected sentinels",
            ),
            (self.g3_parent_pair_ids, G3_PARENT_BLOCK_COUNT, "G3 parent blocks"),
        ):
            if (
                type(value) is not tuple
                or len(value) != expected_length
                or len(set(value)) != len(value)
            ):
                raise MCoreV02ResultBlindDispatchValidationError(
                    f"{name} count or uniqueness drifted"
                )
            for identifier in value:
                _ascii_id(identifier, name=name)
        if (
            type(self.selected_scientific_execution_ids) is not tuple
            or len(self.selected_scientific_execution_ids)
            != CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT
            or len(set(self.selected_scientific_execution_ids))
            != len(self.selected_scientific_execution_ids)
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "selected sentinel semantic execution set drifted"
            )
        if (
            _sha256(_canonical_bytes(list(self.selected_parent_pair_ids)))
            != _EXPECTED_SENTINEL_PARENT_PROJECTION_SHA256
            or _sha256(_canonical_bytes(list(self.selected_scientific_execution_ids)))
            != _EXPECTED_SENTINEL_SEMANTIC_PROJECTION_SHA256
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "selected sentinel identity projection drifted"
            )
        if self.candidate_semantic_execution_count != 20_952:
            raise MCoreV02ResultBlindDispatchValidationError(
                "sentinel candidate semantic execution count drifted"
            )
        _hex64(self.candidate_universe_sha256, name="candidate_universe_sha256")
        _hex64(self.selected_axis_evidence_sha256, name="selected_axis_evidence_sha256")
        if (
            self.disjoint_from_g3 is not True
            or set(self.selected_parent_pair_ids) & set(self.g3_parent_pair_ids)
            or self.duplicated_attempts_are_scientific_samples is not False
            or self.execution_authorized is not False
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "cross-runtime sentinels overlapped G3, became samples, or authorized execution"
            )
        if self.content_sha256 != _sha256(_canonical_bytes(_sentinel_payload(self))):
            raise MCoreV02ResultBlindDispatchValidationError(
                "sentinel selection content digest drifted"
            )


def _logical_plan_payload(value: MCoreV02ResultBlindLogicalPlan) -> dict[str, object]:
    return {
        "configuration_sha256": value.contract.sha256,
        "configuration_canonical_sha256": value.contract.canonical_sha256,
        "operating_matrix_content_sha256": value.operating_matrix_content_sha256,
        "pairing_catalog_semantic_sha256": value.pairing_catalog_semantic_sha256,
        "roster_universe_sha256": value.roster_universe_sha256,
        "shard_ids": list(value.shard_ids),
        "block_assignment_content_sha256": [
            item.content_sha256 for item in value.block_assignments
        ],
        "axis_level_balance_content_sha256": [
            item.content_sha256 for item in value.axis_level_balance_evidence
        ],
        "shard_parent_block_counts": dict(value.shard_parent_block_counts),
        "shard_semantic_execution_counts": dict(value.shard_semantic_execution_counts),
        "g3_hash_selected_compatibility_semantic_execution_count": (
            value.g3_hash_selected_compatibility_semantic_execution_count
        ),
        "g3_hash_selected_compatibility_projection_sha256": (
            value.g3_hash_selected_compatibility_projection_sha256
        ),
        "post_closure_primary_measurement_counts": dict(
            value.post_closure_primary_measurement_counts
        ),
        "post_closure_dispatched_counts": dict(value.post_closure_dispatched_counts),
        "post_closure_dispatched_count_range": (value.post_closure_dispatched_count_range),
        "post_closure_refinement_iteration_count": (value.post_closure_refinement_iteration_count),
        "cross_runtime_sentinel_content_sha256": (value.cross_runtime_sentinel.content_sha256),
        "parent_blocks_split": value.parent_blocks_split,
        "runtime_observation_inputs_used": value.runtime_observation_inputs_used,
        "host_or_runtime_inputs_used": value.host_or_runtime_inputs_used,
        "execution_authorized": value.execution_authorized,
        "formal_research_execution_allowed": value.formal_research_execution_allowed,
    }


@dataclass(frozen=True, slots=True)
class MCoreV02ResultBlindLogicalPlan:
    contract: MCoreV02ResultBlindDispatchContract
    operating_matrix_content_sha256: str
    pairing_catalog_semantic_sha256: str
    roster_universe_sha256: str
    shard_ids: tuple[str, ...]
    block_assignments: tuple[MCoreV02LogicalBlockAssignment, ...]
    axis_level_balance_evidence: tuple[MCoreV02AxisLevelBalanceEvidence, ...]
    shard_parent_block_counts: Mapping[str, int]
    shard_semantic_execution_counts: Mapping[str, int]
    g3_hash_selected_compatibility_semantic_execution_count: int
    g3_hash_selected_compatibility_projection_sha256: str
    post_closure_primary_measurement_counts: Mapping[str, int]
    post_closure_dispatched_counts: Mapping[str, int]
    post_closure_dispatched_count_range: int
    post_closure_refinement_iteration_count: int
    cross_runtime_sentinel: MCoreV02CrossRuntimeSentinelSelection
    parent_blocks_split: bool
    runtime_observation_inputs_used: bool
    host_or_runtime_inputs_used: bool
    execution_authorized: bool
    formal_research_execution_allowed: bool
    content_sha256: str

    def __post_init__(self) -> None:
        validate_m_core_v02_result_blind_dispatch_contract(self.contract)
        if (
            self.operating_matrix_content_sha256 != _EXPECTED_MATRIX_SHA256
            or self.pairing_catalog_semantic_sha256 != _EXPECTED_PAIRING_CATALOG_SHA256
            or self.roster_universe_sha256 != _EXPECTED_ROSTER_UNIVERSE_SHA256
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "logical plan reconstructed-universe binding drifted"
            )
        if self.shard_ids != LOGICAL_SHARD_IDS:
            raise MCoreV02ResultBlindDispatchValidationError("logical shard order drifted")
        if (
            type(self.block_assignments) is not tuple
            or len(self.block_assignments) != LOGICAL_PARENT_BLOCK_COUNT
            or any(
                type(item) is not MCoreV02LogicalBlockAssignment for item in self.block_assignments
            )
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "logical block assignment universe drifted"
            )
        if len({item.parent_pair_id for item in self.block_assignments}) != (
            LOGICAL_PARENT_BLOCK_COUNT
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "logical parent block assigned zero or multiple times"
            )
        assignment_projection = [
            {"parent_pair_id": item.parent_pair_id, "shard_id": item.shard_id}
            for item in self.block_assignments
        ]
        if (
            _sha256(_canonical_bytes(assignment_projection))
            != _EXPECTED_PARENT_TO_SHARD_PROJECTION_SHA256
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "parent-to-logical-shard projection drifted"
            )
        all_semantics = tuple(
            semantic_id
            for assignment in self.block_assignments
            for semantic_id in assignment.scientific_execution_ids
        )
        if len(all_semantics) != SEMANTIC_EXECUTION_COUNT or len(set(all_semantics)) != (
            SEMANTIC_EXECUTION_COUNT
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "logical plan does not partition the exact semantic execution universe"
            )
        if (
            type(self.axis_level_balance_evidence) is not tuple
            or not self.axis_level_balance_evidence
        ):
            raise TypeError("axis balance evidence must be a non-empty exact tuple")
        for item in self.axis_level_balance_evidence:
            if type(item) is not MCoreV02AxisLevelBalanceEvidence:
                raise TypeError("axis balance evidence member has a hostile type")
            MCoreV02AxisLevelBalanceEvidence.__post_init__(item)
        expected_balance_keys = {
            (item.axis_id, item.level_id) for item in self.axis_level_balance_evidence
        }
        if len(expected_balance_keys) != len(self.axis_level_balance_evidence):
            raise MCoreV02ResultBlindDispatchValidationError("duplicate axis-level evidence")
        for mapping, expected, name in (
            (self.shard_parent_block_counts, _EXPECTED_SHARD_BLOCK_COUNTS, "block counts"),
            (
                self.shard_semantic_execution_counts,
                _EXPECTED_SHARD_SEMANTIC_COUNTS,
                "semantic counts",
            ),
        ):
            if type(mapping) not in _EXACT_MAPPING_TYPES or tuple(mapping) != LOGICAL_SHARD_IDS:
                raise TypeError(f"logical shard {name} must be an ordered exact mapping")
            if tuple(mapping.values()) != expected:
                raise MCoreV02ResultBlindDispatchValidationError(f"logical shard {name} drifted")
        observed_total_weight_range = max(self.shard_semantic_execution_counts.values()) - min(
            self.shard_semantic_execution_counts.values()
        )
        if (
            observed_total_weight_range != _EXPECTED_TOTAL_WEIGHT_RANGE
            or observed_total_weight_range > _MAXIMUM_TOTAL_WEIGHT_RANGE
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "logical shard total weight range differs from the frozen evidence"
            )
        if (
            self.g3_hash_selected_compatibility_semantic_execution_count
            != G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
            or self.g3_hash_selected_compatibility_projection_sha256
            != _EXPECTED_G3_HASH_SELECTED_PROJECTION_SHA256
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "G3 hash-selected compatibility summary drifted"
            )
        for mapping, expected, name in (
            (
                self.post_closure_primary_measurement_counts,
                _EXPECTED_PRIMARY_MEASUREMENT_COUNTS,
                "post-closure primary measurement counts",
            ),
            (
                self.post_closure_dispatched_counts,
                _EXPECTED_POST_CLOSURE_DISPATCH_COUNTS,
                "post-closure dispatched counts",
            ),
        ):
            if type(mapping) not in _EXACT_MAPPING_TYPES or tuple(mapping) != LOGICAL_SHARD_IDS:
                raise TypeError(f"{name} must be an ordered exact mapping")
            if tuple(mapping.values()) != expected:
                raise MCoreV02ResultBlindDispatchValidationError(f"{name} drifted")
        if (
            self.post_closure_dispatched_count_range != _EXPECTED_POST_CLOSURE_DISPATCH_RANGE
            or self.post_closure_dispatched_count_range > _MAXIMUM_POST_CLOSURE_DISPATCH_RANGE
            or self.post_closure_refinement_iteration_count != _EXPECTED_REFINEMENT_ITERATION_COUNT
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "post-closure range or refinement evidence drifted"
            )
        if type(self.cross_runtime_sentinel) is not MCoreV02CrossRuntimeSentinelSelection:
            raise TypeError("cross-runtime sentinel must have the exact contract type")
        MCoreV02CrossRuntimeSentinelSelection.__post_init__(self.cross_runtime_sentinel)
        if (
            self.parent_blocks_split is not False
            or self.runtime_observation_inputs_used is not False
            or self.host_or_runtime_inputs_used is not False
            or self.execution_authorized is not False
            or self.formal_research_execution_allowed is not False
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "logical plan used forbidden inputs, split blocks, or authorized research"
            )
        object.__setattr__(
            self,
            "shard_parent_block_counts",
            MappingProxyType(dict(self.shard_parent_block_counts)),
        )
        object.__setattr__(
            self,
            "shard_semantic_execution_counts",
            MappingProxyType(dict(self.shard_semantic_execution_counts)),
        )
        object.__setattr__(
            self,
            "post_closure_primary_measurement_counts",
            MappingProxyType(dict(self.post_closure_primary_measurement_counts)),
        )
        object.__setattr__(
            self,
            "post_closure_dispatched_counts",
            MappingProxyType(dict(self.post_closure_dispatched_counts)),
        )
        if self.content_sha256 != _sha256(_canonical_bytes(_logical_plan_payload(self))):
            raise MCoreV02ResultBlindDispatchValidationError("logical plan content digest drifted")


def _global_axis_totals(blocks: Mapping[str, _ParentBlock]) -> dict[str, Counter[str]]:
    totals = {axis: Counter() for axis in BALANCE_AXES}
    for block in blocks.values():
        for axis in BALANCE_AXES:
            totals[axis].update(block.axis_counts[axis])
    return totals


def _block_order(
    blocks: Mapping[str, _ParentBlock], totals: Mapping[str, Counter[str]]
) -> tuple[str, ...]:
    rarity: dict[str, tuple[Fraction, Fraction]] = {}
    for parent_pair_id, block in blocks.items():
        fractions = [
            Fraction(count * LOGICAL_SHARD_COUNT, totals[axis][level])
            for axis in BALANCE_AXES
            for level, count in block.axis_counts[axis].items()
        ]
        rarity[parent_pair_id] = (max(fractions), sum(fractions, Fraction()))
    return tuple(
        sorted(
            blocks,
            key=lambda parent_pair_id: (
                -rarity[parent_pair_id][0],
                -rarity[parent_pair_id][1],
                -blocks[parent_pair_id].semantic_execution_weight,
                blocks[parent_pair_id].block_hash_sha256,
                _ascii_key(parent_pair_id),
            ),
        )
    )


def _assign_blocks(
    blocks: Mapping[str, _ParentBlock], totals: Mapping[str, Counter[str]]
) -> dict[str, str]:
    shard_axis_counts = [{axis: Counter() for axis in BALANCE_AXES} for _ in LOGICAL_SHARD_IDS]
    shard_weights = [0 for _ in LOGICAL_SHARD_IDS]
    assignments: dict[str, str] = {}
    total_weight = sum(block.semantic_execution_weight for block in blocks.values())

    for parent_pair_id in _block_order(blocks, totals):
        block = blocks[parent_pair_id]

        def candidate_score(
            candidate_index: int,
            block: _ParentBlock = block,
        ) -> tuple[Fraction, Fraction, int, bytes]:
            maximum_normalized_deviation = Fraction()
            sum_normalized_squared_deviation = Fraction()
            for shard_index in range(LOGICAL_SHARD_COUNT):
                for axis in BALANCE_AXES:
                    for level, global_count in totals[axis].items():
                        observed = shard_axis_counts[shard_index][axis][level]
                        if shard_index == candidate_index:
                            observed += block.axis_counts[axis].get(level, 0)
                        scaled_deviation = abs(observed * LOGICAL_SHARD_COUNT - global_count)
                        maximum_normalized_deviation = max(
                            maximum_normalized_deviation,
                            Fraction(scaled_deviation, global_count),
                        )
                        sum_normalized_squared_deviation += Fraction(
                            scaled_deviation * scaled_deviation,
                            global_count,
                        )
                observed_weight = shard_weights[shard_index]
                if shard_index == candidate_index:
                    observed_weight += block.semantic_execution_weight
                scaled_weight_deviation = abs(observed_weight * LOGICAL_SHARD_COUNT - total_weight)
                sum_normalized_squared_deviation += Fraction(
                    scaled_weight_deviation * scaled_weight_deviation,
                    total_weight,
                )
            return (
                maximum_normalized_deviation,
                sum_normalized_squared_deviation,
                shard_weights[candidate_index],
                _ascii_key(LOGICAL_SHARD_IDS[candidate_index]),
            )

        selected_index = min(range(LOGICAL_SHARD_COUNT), key=candidate_score)
        assignments[parent_pair_id] = LOGICAL_SHARD_IDS[selected_index]
        shard_weights[selected_index] += block.semantic_execution_weight
        for axis in BALANCE_AXES:
            shard_axis_counts[selected_index][axis].update(block.axis_counts[axis])
    return assignments


def _build_balance_evidence(
    blocks: Mapping[str, _ParentBlock], assignments: Mapping[str, str]
) -> tuple[MCoreV02AxisLevelBalanceEvidence, ...]:
    totals = _global_axis_totals(blocks)
    shard_index = {shard_id: index for index, shard_id in enumerate(LOGICAL_SHARD_IDS)}
    evidence: list[MCoreV02AxisLevelBalanceEvidence] = []
    for axis in BALANCE_AXES:
        for level in sorted(totals[axis], key=_ascii_key):
            shard_counts = [0 for _ in LOGICAL_SHARD_IDS]
            carriers = 0
            maximum_contribution = 0
            for parent_pair_id, block in blocks.items():
                contribution = block.axis_counts[axis].get(level, 0)
                if contribution:
                    carriers += 1
                    maximum_contribution = max(maximum_contribution, contribution)
                    shard_counts[shard_index[assignments[parent_pair_id]]] += contribution
            counts_tuple = tuple(shard_counts)
            observed_range = max(counts_tuple) - min(counts_tuple)
            provisional = {
                "configuration_sha256": M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256,
                "axis_id": axis,
                "level_id": level,
                "global_semantic_execution_count": totals[axis][level],
                "carrier_parent_block_count": carriers,
                "maximum_single_block_contribution": maximum_contribution,
                "shard_semantic_execution_counts": counts_tuple,
                "observed_range": observed_range,
                "allowed_range": maximum_contribution * _LEVEL_RANGE_MULTIPLIER,
                "coverage_required": carriers >= LOGICAL_SHARD_COUNT,
                "coverage_satisfied": (
                    carriers < LOGICAL_SHARD_COUNT or all(value > 0 for value in counts_tuple)
                ),
            }
            evidence.append(
                MCoreV02AxisLevelBalanceEvidence(
                    **provisional,
                    content_sha256=_sha256(
                        _canonical_bytes(
                            {
                                key: (list(value) if type(value) is tuple else value)
                                for key, value in provisional.items()
                            }
                        )
                    ),
                )
            )
    return tuple(evidence)


def _sentinel_axis_evidence(
    candidates: Sequence[str],
    selected: Sequence[str],
    blocks: Mapping[str, _ParentBlock],
) -> dict[str, object]:
    evidence: dict[str, object] = {}
    for axis in BALANCE_AXES:
        candidate_totals: Counter[str] = Counter()
        selected_totals: Counter[str] = Counter()
        maximum_contribution: Counter[str] = Counter()
        for parent_pair_id in candidates:
            candidate_totals.update(blocks[parent_pair_id].axis_counts[axis])
            for level, count in blocks[parent_pair_id].axis_counts[axis].items():
                maximum_contribution[level] = max(maximum_contribution[level], count)
        for parent_pair_id in selected:
            selected_totals.update(blocks[parent_pair_id].axis_counts[axis])
        levels: list[dict[str, object]] = []
        for level in sorted(candidate_totals, key=_ascii_key):
            selected_count = selected_totals[level]
            if selected_count <= 0:
                raise MCoreV02ResultBlindDispatchValidationError(
                    "all-axis sentinel omitted one eligible axis level"
                )
            scaled_deviation = abs(
                selected_count * _SENTINEL_FRACTION_DENOMINATOR
                - candidate_totals[level] * _SENTINEL_FRACTION_NUMERATOR
            )
            allowed = (
                maximum_contribution[level]
                * _LEVEL_RANGE_MULTIPLIER
                * _SENTINEL_FRACTION_DENOMINATOR
            )
            if scaled_deviation > allowed:
                raise MCoreV02ResultBlindDispatchValidationError(
                    "all-axis sentinel exceeds the frozen block-indivisibility tolerance"
                )
            levels.append(
                {
                    "level_id": level,
                    "candidate_semantic_execution_count": candidate_totals[level],
                    "selected_semantic_execution_count": selected_count,
                    "scaled_deviation_denominator_20": scaled_deviation,
                    "allowed_scaled_deviation": allowed,
                }
            )
        evidence[axis] = levels
    return evidence


def _select_cross_runtime_sentinels(
    universe: _ValidatedUniverse,
) -> MCoreV02CrossRuntimeSentinelSelection:
    blocks = universe.blocks_by_parent_pair_id
    candidates = tuple(
        parent_pair_id
        for parent_pair_id in universe.ordered_parent_pair_ids
        if not blocks[parent_pair_id].contains_g3_execution
    )
    if len(candidates) != CROSS_RUNTIME_SENTINEL_CANDIDATE_BLOCK_COUNT:
        raise MCoreV02ResultBlindDispatchValidationError(
            "non-G3 sentinel candidate block count drifted"
        )
    selected_count = math.floor(
        len(candidates) * _SENTINEL_FRACTION_NUMERATOR / _SENTINEL_FRACTION_DENOMINATOR
    )
    if selected_count != CROSS_RUNTIME_SENTINEL_BLOCK_COUNT:
        raise MCoreV02ResultBlindDispatchValidationError("sentinel floor count drifted")
    totals = _global_axis_totals(
        MappingProxyType({parent_pair_id: blocks[parent_pair_id] for parent_pair_id in candidates})
    )
    total_weight = sum(
        blocks[parent_pair_id].semantic_execution_weight for parent_pair_id in candidates
    )
    selected: list[str] = []
    selected_set: set[str] = set()
    selected_axis_counts = {axis: Counter() for axis in BALANCE_AXES}
    selected_weight = 0
    candidate_count = len(candidates)
    sentinel_hash = {
        parent_pair_id: _domain_hash(CROSS_RUNTIME_SENTINEL_HASH_DOMAIN, parent_pair_id)
        for parent_pair_id in candidates
    }
    for step in range(1, selected_count + 1):

        def candidate_score(
            parent_pair_id: str,
            step: int = step,
            selected_weight: int = selected_weight,
        ) -> tuple[Fraction, Fraction, str, bytes]:
            block = blocks[parent_pair_id]
            maximum_normalized_deviation = Fraction()
            sum_normalized_squared_deviation = Fraction()
            for axis in BALANCE_AXES:
                for level, candidate_total in totals[axis].items():
                    observed = selected_axis_counts[axis][level] + block.axis_counts[axis].get(
                        level, 0
                    )
                    scaled_deviation = abs(observed * candidate_count - candidate_total * step)
                    maximum_normalized_deviation = max(
                        maximum_normalized_deviation,
                        Fraction(scaled_deviation, candidate_total * step),
                    )
                    sum_normalized_squared_deviation += Fraction(
                        scaled_deviation * scaled_deviation,
                        candidate_total * step,
                    )
            scaled_weight_deviation = abs(
                (selected_weight + block.semantic_execution_weight) * candidate_count
                - total_weight * step
            )
            sum_normalized_squared_deviation += Fraction(
                scaled_weight_deviation * scaled_weight_deviation,
                total_weight * step,
            )
            return (
                maximum_normalized_deviation,
                sum_normalized_squared_deviation,
                sentinel_hash[parent_pair_id],
                _ascii_key(parent_pair_id),
            )

        selected_parent = min(
            (item for item in candidates if item not in selected_set),
            key=candidate_score,
        )
        selected.append(selected_parent)
        selected_set.add(selected_parent)
        selected_weight += blocks[selected_parent].semantic_execution_weight
        for axis in BALANCE_AXES:
            selected_axis_counts[axis].update(blocks[selected_parent].axis_counts[axis])
    selected_tuple = tuple(selected)
    selected_semantic_set = {
        semantic_id
        for parent_pair_id in selected_tuple
        for semantic_id in blocks[parent_pair_id].scientific_execution_ids
    }
    selected_semantics = tuple(
        semantic_id
        for semantic_id in universe.matrix.scientific_execution_ids
        if semantic_id in selected_semantic_set
    )
    if len(selected_semantics) != CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT:
        raise MCoreV02ResultBlindDispatchValidationError(
            "sentinel selected semantic execution count drifted"
        )
    if (
        _sha256(_canonical_bytes(list(selected_tuple)))
        != _EXPECTED_SENTINEL_PARENT_PROJECTION_SHA256
        or _sha256(_canonical_bytes(list(selected_semantics)))
        != _EXPECTED_SENTINEL_SEMANTIC_PROJECTION_SHA256
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "sentinel selected identity projection drifted"
        )
    axis_evidence = _sentinel_axis_evidence(candidates, selected_tuple, blocks)
    candidate_payload = {
        "hash_domain_separator": CROSS_RUNTIME_SENTINEL_HASH_DOMAIN,
        "candidate_parent_pair_ids": list(candidates),
        "g3_parent_pair_ids": list(universe.g3_parent_pair_ids),
        "fraction_numerator": _SENTINEL_FRACTION_NUMERATOR,
        "fraction_denominator": _SENTINEL_FRACTION_DENOMINATOR,
        "floor_selected_count": selected_count,
    }
    provisional = {
        "configuration_sha256": M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256,
        "candidate_parent_pair_ids": candidates,
        "candidate_universe_sha256": _sha256(_canonical_bytes(candidate_payload)),
        "candidate_semantic_execution_count": total_weight,
        "selected_parent_pair_ids": selected_tuple,
        "selected_scientific_execution_ids": selected_semantics,
        "selected_axis_evidence_sha256": _sha256(_canonical_bytes(axis_evidence)),
        "g3_parent_pair_ids": universe.g3_parent_pair_ids,
        "disjoint_from_g3": not bool(selected_set & set(universe.g3_parent_pair_ids)),
        "duplicated_attempts_are_scientific_samples": False,
        "execution_authorized": False,
    }
    return MCoreV02CrossRuntimeSentinelSelection(
        **provisional,
        content_sha256=_sha256(
            _canonical_bytes(
                {
                    key: (list(value) if type(value) is tuple else value)
                    for key, value in provisional.items()
                }
            )
        ),
    )


def _build_logical_plan() -> MCoreV02ResultBlindLogicalPlan:
    contract = load_m_core_v02_result_blind_dispatch_contract()
    universe = _load_validated_universe()
    blocks = universe.blocks_by_parent_pair_id
    totals = _global_axis_totals(blocks)
    sentinel = _select_cross_runtime_sentinels(universe)
    workload_model = _build_post_closure_workload_model(universe, sentinel)
    initial_assignments = _assign_blocks(blocks, totals)
    initial_projection = [
        {"parent_pair_id": parent_pair_id, "shard_id": initial_assignments[parent_pair_id]}
        for parent_pair_id in universe.ordered_parent_pair_ids
    ]
    if (
        _sha256(_canonical_bytes(initial_projection))
        != _EXPECTED_INITIAL_PARENT_TO_SHARD_PROJECTION_SHA256
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "initial rarity-aware parent-to-shard projection drifted"
        )
    assignments_by_parent, refinement_iteration_count = _refine_post_closure_balance(
        blocks,
        initial_assignments,
        workload_model,
    )
    primary_measurement_counts, post_closure_dispatched_counts = _post_closure_counts(
        assignments_by_parent,
        workload_model,
    )
    assignment_objects: list[MCoreV02LogicalBlockAssignment] = []
    for parent_pair_id in universe.ordered_parent_pair_ids:
        block = blocks[parent_pair_id]
        provisional = {
            "configuration_sha256": contract.sha256,
            "parent_pair_id": parent_pair_id,
            "shard_id": assignments_by_parent[parent_pair_id],
            "block_hash_sha256": block.block_hash_sha256,
            "semantic_execution_weight": block.semantic_execution_weight,
            "roster_execution_unit_ids": block.roster_execution_unit_ids,
            "scientific_execution_ids": block.scientific_execution_ids,
            "contains_g3_execution": block.contains_g3_execution,
            "contains_g3_reference_support": block.contains_g3_reference_support,
            "axis_count_sha256": _sha256(_canonical_bytes(_axis_count_payload(block.axis_counts))),
        }
        assignment_objects.append(
            MCoreV02LogicalBlockAssignment(
                **provisional,
                content_sha256=_sha256(
                    _canonical_bytes(
                        {
                            key: (list(value) if type(value) is tuple else value)
                            for key, value in provisional.items()
                        }
                    )
                ),
            )
        )
    assignments = tuple(assignment_objects)
    assignment_projection = [
        {"parent_pair_id": item.parent_pair_id, "shard_id": item.shard_id} for item in assignments
    ]
    if (
        _sha256(_canonical_bytes(assignment_projection))
        != _EXPECTED_PARENT_TO_SHARD_PROJECTION_SHA256
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "parent-to-logical-shard projection drifted"
        )
    balance = _build_balance_evidence(blocks, assignments_by_parent)
    block_counts = MappingProxyType(
        {
            shard_id: sum(item.shard_id == shard_id for item in assignments)
            for shard_id in LOGICAL_SHARD_IDS
        }
    )
    semantic_counts = MappingProxyType(
        {
            shard_id: sum(
                item.semantic_execution_weight for item in assignments if item.shard_id == shard_id
            )
            for shard_id in LOGICAL_SHARD_IDS
        }
    )
    if (
        tuple(block_counts.values()) != _EXPECTED_SHARD_BLOCK_COUNTS
        or tuple(semantic_counts.values()) != _EXPECTED_SHARD_SEMANTIC_COUNTS
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "deterministic shard assignment no longer matches the frozen evidence"
        )
    observed_total_weight_range = max(semantic_counts.values()) - min(semantic_counts.values())
    if (
        observed_total_weight_range != _EXPECTED_TOTAL_WEIGHT_RANGE
        or observed_total_weight_range > _MAXIMUM_TOTAL_WEIGHT_RANGE
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "logical shard total semantic-weight range drifted"
        )
    support_set = frozenset(universe.matrix.g3_reference_support_scientific_execution_ids)
    observed_support_counts = tuple(
        sum(
            semantic_id in support_set
            for item in assignments
            if item.shard_id == shard_id
            for semantic_id in item.scientific_execution_ids
        )
        for shard_id in LOGICAL_SHARD_IDS
    )
    if observed_support_counts != _EXPECTED_G3_SUPPORT_COUNTS:
        raise MCoreV02ResultBlindDispatchValidationError("G3 reference-support balance drifted")
    observed_g3_hash_selected_counts = tuple(
        sum(
            blocks[item.parent_pair_id]
            .axis_counts["planned_grid_role"]
            .get("G3_HASH_SELECTED_SENTINEL", 0)
            for item in assignments
            if item.shard_id == shard_id
        )
        for shard_id in LOGICAL_SHARD_IDS
    )
    if observed_g3_hash_selected_counts != _EXPECTED_G3_HASH_SELECTED_COUNTS:
        raise MCoreV02ResultBlindDispatchValidationError(
            "G3 hash-selected semantic balance drifted"
        )
    provisional = {
        "contract": contract,
        "operating_matrix_content_sha256": universe.matrix.content_sha256,
        "pairing_catalog_semantic_sha256": universe.pairing_catalog.semantic_sha256,
        "roster_universe_sha256": universe.pairing_session.roster_universe_sha256,
        "shard_ids": LOGICAL_SHARD_IDS,
        "block_assignments": assignments,
        "axis_level_balance_evidence": balance,
        "shard_parent_block_counts": block_counts,
        "shard_semantic_execution_counts": semantic_counts,
        "g3_hash_selected_compatibility_semantic_execution_count": (
            G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
        ),
        "g3_hash_selected_compatibility_projection_sha256": (
            _EXPECTED_G3_HASH_SELECTED_PROJECTION_SHA256
        ),
        "post_closure_primary_measurement_counts": MappingProxyType(
            dict(zip(LOGICAL_SHARD_IDS, primary_measurement_counts, strict=True))
        ),
        "post_closure_dispatched_counts": MappingProxyType(
            dict(zip(LOGICAL_SHARD_IDS, post_closure_dispatched_counts, strict=True))
        ),
        "post_closure_dispatched_count_range": (
            max(post_closure_dispatched_counts) - min(post_closure_dispatched_counts)
        ),
        "post_closure_refinement_iteration_count": refinement_iteration_count,
        "cross_runtime_sentinel": sentinel,
        "parent_blocks_split": False,
        "runtime_observation_inputs_used": False,
        "host_or_runtime_inputs_used": False,
        "execution_authorized": False,
        "formal_research_execution_allowed": False,
    }
    temporary = object.__new__(MCoreV02ResultBlindLogicalPlan)
    for key, value in provisional.items():
        object.__setattr__(temporary, key, value)
    object.__setattr__(temporary, "content_sha256", "0" * 64)
    digest = _sha256(_canonical_bytes(_logical_plan_payload(temporary)))
    return MCoreV02ResultBlindLogicalPlan(**provisional, content_sha256=digest)


_TRUSTED_LOGICAL_PLAN: MCoreV02ResultBlindLogicalPlan | None = None


def _trusted_logical_plan() -> MCoreV02ResultBlindLogicalPlan:
    global _TRUSTED_LOGICAL_PLAN
    if _TRUSTED_LOGICAL_PLAN is None:
        _TRUSTED_LOGICAL_PLAN = _build_logical_plan()
    return _TRUSTED_LOGICAL_PLAN


def construct_m_core_v02_result_blind_logical_plan(
    *,
    config_path: Path = M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_PATH,
) -> MCoreV02ResultBlindLogicalPlan:
    """Reconstruct the exact host-neutral plan without observing any result."""

    load_m_core_v02_result_blind_dispatch_contract(config_path)
    plan = _trusted_logical_plan()
    validate_m_core_v02_result_blind_logical_plan(plan)
    return plan


def validate_m_core_v02_result_blind_logical_plan(plan: object) -> None:
    if type(plan) is not MCoreV02ResultBlindLogicalPlan:
        raise TypeError("plan must be exact MCoreV02ResultBlindLogicalPlan")
    MCoreV02ResultBlindLogicalPlan.__post_init__(plan)
    expected = _trusted_logical_plan()
    if plan is not expected and plan != expected:
        raise MCoreV02ResultBlindDispatchValidationError(
            "logical plan differs from the result-blind reconstruction"
        )


def _environment_identity_payload(
    value: MCoreV02AdmittedHostRuntimeIdentity,
) -> dict[str, object]:
    return {field_name: getattr(value, field_name) for field_name in _ENVIRONMENT_IDENTITY_FIELDS}


def _target_identity_payload(value: MCoreV02AdmittedHostRuntimeIdentity) -> dict[str, object]:
    return {
        field.name: getattr(value, field.name)
        for field in fields(MCoreV02AdmittedHostRuntimeIdentity)
        if field.name not in {"content_sha256", "target_id"}
    }


@dataclass(frozen=True, slots=True)
class MCoreV02AdmittedHostRuntimeIdentity:
    execution_scope: str
    implementation_id: str
    source_snapshot_id: str
    source_archive_sha256: str
    host_role: str
    runtime_stack_id: str
    runtime_stack_sha256: str
    dependency_closure_manifest_sha256: str
    host_identity_receipt_sha256: str
    thread_environment_id: str
    scheduled_repeat_id: str
    admission_receipt_sha256: str
    environment_id: str
    target_authenticity_verified_by_this_contract: bool
    formal_research_execution_authorized: bool
    target_id: str
    content_sha256: str

    def __post_init__(self) -> None:
        for name in (
            "execution_scope",
            "implementation_id",
            "source_snapshot_id",
            "host_role",
            "runtime_stack_id",
            "thread_environment_id",
            "scheduled_repeat_id",
        ):
            _ascii_id(getattr(self, name), name=f"target.{name}")
        _ascii_id(self.environment_id, name="target.environment_id")
        if self.execution_scope != bound_execution.SOFTWARE_VERIFICATION_FIXTURE:
            raise MCoreV02FormalResearchDispatchHeld(
                "placement supports only the existing software-verification fixture scope"
            )
        for name in (
            "source_archive_sha256",
            "runtime_stack_sha256",
            "dependency_closure_manifest_sha256",
            "host_identity_receipt_sha256",
            "admission_receipt_sha256",
        ):
            _hex64(getattr(self, name), name=f"target.{name}")
        if (
            self.target_authenticity_verified_by_this_contract is not False
            or self.formal_research_execution_authorized is not False
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement target cannot acquire authenticity or formal authority here"
            )
        expected_environment_id = (
            f"ENVIRONMENT::{_sha256(_canonical_bytes(_environment_identity_payload(self)))}"
        )
        if self.environment_id != expected_environment_id:
            raise MCoreV02ResultBlindDispatchValidationError("compute environment identity drifted")
        expected_target_id = f"TARGET::{_sha256(_canonical_bytes(_target_identity_payload(self)))}"
        if self.target_id != expected_target_id:
            raise MCoreV02ResultBlindDispatchValidationError("target id drifted")
        if self.content_sha256 != _sha256(_canonical_bytes(_target_identity_payload(self))):
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement target content digest drifted"
            )


def construct_m_core_v02_admitted_host_runtime_identity(
    *,
    execution_scope: str = bound_execution.SOFTWARE_VERIFICATION_FIXTURE,
    implementation_id: str,
    source_snapshot_id: str,
    source_archive_sha256: str,
    host_role: str,
    runtime_stack_id: str,
    runtime_stack_sha256: str,
    dependency_closure_manifest_sha256: str,
    host_identity_receipt_sha256: str,
    thread_environment_id: str,
    scheduled_repeat_id: str,
    admission_receipt_sha256: str,
) -> MCoreV02AdmittedHostRuntimeIdentity:
    """Bind explicit pre-existing target identities without authenticating them."""

    for name, value in (
        ("execution_scope", execution_scope),
        ("implementation_id", implementation_id),
        ("source_snapshot_id", source_snapshot_id),
        ("host_role", host_role),
        ("runtime_stack_id", runtime_stack_id),
        ("thread_environment_id", thread_environment_id),
        ("scheduled_repeat_id", scheduled_repeat_id),
    ):
        _ascii_id(value, name=name)
    for name, value in (
        ("source_archive_sha256", source_archive_sha256),
        ("runtime_stack_sha256", runtime_stack_sha256),
        (
            "dependency_closure_manifest_sha256",
            dependency_closure_manifest_sha256,
        ),
        ("host_identity_receipt_sha256", host_identity_receipt_sha256),
        ("admission_receipt_sha256", admission_receipt_sha256),
    ):
        _hex64(value, name=name)
    provisional = {
        "execution_scope": execution_scope,
        "implementation_id": implementation_id,
        "source_snapshot_id": source_snapshot_id,
        "source_archive_sha256": source_archive_sha256,
        "host_role": host_role,
        "runtime_stack_id": runtime_stack_id,
        "runtime_stack_sha256": runtime_stack_sha256,
        "dependency_closure_manifest_sha256": dependency_closure_manifest_sha256,
        "host_identity_receipt_sha256": host_identity_receipt_sha256,
        "thread_environment_id": thread_environment_id,
        "scheduled_repeat_id": scheduled_repeat_id,
        "admission_receipt_sha256": admission_receipt_sha256,
        "environment_id": "",
        "target_authenticity_verified_by_this_contract": False,
        "formal_research_execution_authorized": False,
    }
    environment_payload = {
        field_name: provisional[field_name] for field_name in _ENVIRONMENT_IDENTITY_FIELDS
    }
    provisional["environment_id"] = f"ENVIRONMENT::{_sha256(_canonical_bytes(environment_payload))}"
    target_id = f"TARGET::{_sha256(_canonical_bytes(provisional))}"
    return MCoreV02AdmittedHostRuntimeIdentity(
        **provisional,
        target_id=target_id,
        content_sha256=_sha256(_canonical_bytes(provisional)),
    )


def _target_placement_payload(value: MCoreV02TargetPlacement) -> dict[str, object]:
    return {
        "target_content_sha256": value.target.content_sha256,
        "primary_shard_ids": list(value.primary_shard_ids),
        "primary_scientific_execution_ids": list(value.primary_scientific_execution_ids),
        "g3_hash_selected_compatibility_scientific_execution_ids": list(
            value.g3_hash_selected_compatibility_scientific_execution_ids
        ),
        "sentinel_scientific_execution_ids": list(value.sentinel_scientific_execution_ids),
        "required_reference_scientific_execution_ids": list(
            value.required_reference_scientific_execution_ids
        ),
        "g3_reference_support_scientific_execution_ids": list(
            value.g3_reference_support_scientific_execution_ids
        ),
        "dispatched_scientific_execution_ids": list(value.dispatched_scientific_execution_ids),
        "reference_closure_complete": value.reference_closure_complete,
        "runtime_and_repeat_copies_are_scientific_samples": (
            value.runtime_and_repeat_copies_are_scientific_samples
        ),
        "execution_authorized": value.execution_authorized,
    }


@dataclass(frozen=True, slots=True)
class MCoreV02TargetPlacement:
    target: MCoreV02AdmittedHostRuntimeIdentity
    primary_shard_ids: tuple[str, ...]
    primary_scientific_execution_ids: tuple[str, ...]
    g3_hash_selected_compatibility_scientific_execution_ids: tuple[str, ...]
    sentinel_scientific_execution_ids: tuple[str, ...]
    required_reference_scientific_execution_ids: tuple[str, ...]
    g3_reference_support_scientific_execution_ids: tuple[str, ...]
    dispatched_scientific_execution_ids: tuple[str, ...]
    reference_closure_complete: bool
    runtime_and_repeat_copies_are_scientific_samples: bool
    execution_authorized: bool
    content_sha256: str

    def __post_init__(self) -> None:
        if type(self.target) is not MCoreV02AdmittedHostRuntimeIdentity:
            raise TypeError("placement target has a hostile exact type")
        MCoreV02AdmittedHostRuntimeIdentity.__post_init__(self.target)
        if type(self.primary_shard_ids) is not tuple or any(
            item not in LOGICAL_SHARD_IDS for item in self.primary_shard_ids
        ):
            raise TypeError("primary shard ids must be an exact logical-shard tuple")
        for name in (
            "primary_scientific_execution_ids",
            "g3_hash_selected_compatibility_scientific_execution_ids",
            "sentinel_scientific_execution_ids",
            "required_reference_scientific_execution_ids",
            "g3_reference_support_scientific_execution_ids",
            "dispatched_scientific_execution_ids",
        ):
            values = getattr(self, name)
            if type(values) is not tuple or len(set(values)) != len(values):
                raise TypeError(f"{name} must be an exact unique tuple")
            for value in values:
                _ascii_id(value, name=name)
        if (
            len(self.primary_shard_ids) != 1
            or len(self.g3_hash_selected_compatibility_scientific_execution_ids)
            != G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
            or len(self.sentinel_scientific_execution_ids)
            != CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT
            or set(self.g3_hash_selected_compatibility_scientific_execution_ids)
            & set(self.sentinel_scientific_execution_ids)
            or set(self.g3_reference_support_scientific_execution_ids)
            & set(self.primary_scientific_execution_ids)
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "target shard, compatibility-copy, or G3 reference-only boundary drifted"
            )
        dispatched = set(self.dispatched_scientific_execution_ids)
        if not (
            set(self.primary_scientific_execution_ids) <= dispatched
            and set(self.g3_hash_selected_compatibility_scientific_execution_ids) <= dispatched
            and set(self.sentinel_scientific_execution_ids) <= dispatched
            and set(self.required_reference_scientific_execution_ids) <= dispatched
            and set(self.g3_reference_support_scientific_execution_ids) <= dispatched
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "target dispatch omits a primary, sentinel, or reference-closure execution"
            )
        if (
            self.reference_closure_complete is not True
            or self.runtime_and_repeat_copies_are_scientific_samples is not False
            or self.execution_authorized is not False
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "target reference closure or sample/authority boundary drifted"
            )
        if self.content_sha256 != _sha256(_canonical_bytes(_target_placement_payload(self))):
            raise MCoreV02ResultBlindDispatchValidationError(
                "target placement content digest drifted"
            )


def _placement_plan_payload(value: MCoreV02ResultBlindPlacementPlan) -> dict[str, object]:
    return {
        "configuration_sha256": value.configuration_sha256,
        "logical_plan_sha256": value.logical_plan_sha256,
        "target_placement_content_sha256": [
            item.content_sha256 for item in value.target_placements
        ],
        "primary_semantic_execution_count": value.primary_semantic_execution_count,
        "g3_hash_selected_compatibility_semantic_execution_count": (
            value.g3_hash_selected_compatibility_semantic_execution_count
        ),
        "all_axis_cross_runtime_sentinel_semantic_execution_count": (
            value.all_axis_cross_runtime_sentinel_semantic_execution_count
        ),
        "shard_dispatched_semantic_execution_counts": dict(
            value.shard_dispatched_semantic_execution_counts
        ),
        "post_closure_dispatched_semantic_execution_count_range": (
            value.post_closure_dispatched_semantic_execution_count_range
        ),
        "total_target_attempt_coordinate_count": value.total_target_attempt_coordinate_count,
        "logical_plan_changed_by_target_list": value.logical_plan_changed_by_target_list,
        "every_target_reference_closed": value.every_target_reference_closed,
        "all_members_of_same_parent_pair_id_share_logical_shard": (
            value.all_members_of_same_parent_pair_id_share_logical_shard
        ),
        "raw_pair_members_from_distinct_parent_pair_ids_may_have_different_logical_shards": (
            value.raw_pair_members_from_distinct_parent_pair_ids_may_have_different_logical_shards
        ),
        "pair_attempt_identity_shard_ids_may_differ": (
            value.pair_attempt_identity_shard_ids_may_differ
        ),
        "target_authenticity_verified_by_this_contract": (
            value.target_authenticity_verified_by_this_contract
        ),
        "runtime_and_repeat_copies_are_scientific_samples": (
            value.runtime_and_repeat_copies_are_scientific_samples
        ),
        "execution_authorized": value.execution_authorized,
        "formal_research_execution_allowed": value.formal_research_execution_allowed,
    }


@dataclass(frozen=True, slots=True)
class MCoreV02ResultBlindPlacementPlan:
    configuration_sha256: str
    logical_plan_sha256: str
    target_placements: tuple[MCoreV02TargetPlacement, ...]
    primary_semantic_execution_count: int
    g3_hash_selected_compatibility_semantic_execution_count: int
    all_axis_cross_runtime_sentinel_semantic_execution_count: int
    shard_dispatched_semantic_execution_counts: Mapping[str, int]
    post_closure_dispatched_semantic_execution_count_range: int
    total_target_attempt_coordinate_count: int
    logical_plan_changed_by_target_list: bool
    every_target_reference_closed: bool
    all_members_of_same_parent_pair_id_share_logical_shard: bool
    raw_pair_members_from_distinct_parent_pair_ids_may_have_different_logical_shards: bool
    pair_attempt_identity_shard_ids_may_differ: bool
    target_authenticity_verified_by_this_contract: bool
    runtime_and_repeat_copies_are_scientific_samples: bool
    execution_authorized: bool
    formal_research_execution_allowed: bool
    content_sha256: str

    def __post_init__(self) -> None:
        if self.configuration_sha256 != M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256:
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement plan configuration binding drifted"
            )
        _hex64(self.logical_plan_sha256, name="placement.logical_plan_sha256")
        if (
            type(self.target_placements) is not tuple
            or len(self.target_placements) != _REQUIRED_TARGET_COUNT
            or any(type(item) is not MCoreV02TargetPlacement for item in self.target_placements)
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement target count or exact type drifted"
            )
        if len({item.target.content_sha256 for item in self.target_placements}) != len(
            self.target_placements
        ):
            raise MCoreV02ResultBlindDispatchValidationError("duplicate placement target")
        if self.primary_semantic_execution_count != MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT:
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement measurement-scheduled primary semantic execution count drifted"
            )
        if (
            self.g3_hash_selected_compatibility_semantic_execution_count
            != G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
            or self.all_axis_cross_runtime_sentinel_semantic_execution_count
            != CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT
            or type(self.shard_dispatched_semantic_execution_counts) not in _EXACT_MAPPING_TYPES
            or tuple(self.shard_dispatched_semantic_execution_counts) != LOGICAL_SHARD_IDS
            or tuple(self.shard_dispatched_semantic_execution_counts.values())
            != _EXPECTED_POST_CLOSURE_DISPATCH_COUNTS
            or self.post_closure_dispatched_semantic_execution_count_range
            != _EXPECTED_POST_CLOSURE_DISPATCH_RANGE
            or self.post_closure_dispatched_semantic_execution_count_range
            > _MAXIMUM_POST_CLOSURE_DISPATCH_RANGE
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement compatibility or post-closure count summary drifted"
            )
        expected_total = sum(
            len(item.dispatched_scientific_execution_ids) for item in self.target_placements
        )
        if (
            self.total_target_attempt_coordinate_count != expected_total
            or expected_total != _EXPECTED_TOTAL_DISPATCH_ATTEMPT_COORDINATE_COUNT
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement attempt-coordinate count drifted"
            )
        if (
            self.logical_plan_changed_by_target_list is not False
            or self.every_target_reference_closed is not True
            or self.all_members_of_same_parent_pair_id_share_logical_shard is not True
            or self.raw_pair_members_from_distinct_parent_pair_ids_may_have_different_logical_shards
            is not True
            or self.pair_attempt_identity_shard_ids_may_differ is not True
            or self.target_authenticity_verified_by_this_contract is not False
            or self.runtime_and_repeat_copies_are_scientific_samples is not False
            or self.execution_authorized is not False
            or self.formal_research_execution_allowed is not False
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement compatibility, sample, authenticity, or authority boundary drifted"
            )
        for item in self.target_placements:
            MCoreV02TargetPlacement.__post_init__(item)
        object.__setattr__(
            self,
            "shard_dispatched_semantic_execution_counts",
            MappingProxyType(dict(self.shard_dispatched_semantic_execution_counts)),
        )
        if self.content_sha256 != _sha256(_canonical_bytes(_placement_plan_payload(self))):
            raise MCoreV02ResultBlindDispatchValidationError(
                "placement plan content digest drifted"
            )


def _reference_map(
    universe: _ValidatedUniverse,
) -> Mapping[str, str]:
    references: dict[str, str] = {}
    for plan in universe.pairing_catalog.raw_pair_plans:
        perturbed = (
            f"SCIENTIFIC::{plan.perturbed_execution_unit_id}::"
            f"RESTRICTION::{plan.restriction_structure_id}::"
            f"OPERATING::{plan.operating_point_id}"
        )
        reference = (
            f"SCIENTIFIC::{plan.reference_execution_unit_id}::"
            f"RESTRICTION::{plan.restriction_structure_id}::"
            f"OPERATING::{plan.operating_point_id}"
        )
        previous = references.setdefault(perturbed, reference)
        if previous != reference:
            raise MCoreV02ResultBlindDispatchValidationError(
                "one perturbed semantic execution has multiple reference identities"
            )
    if set(references) != set(universe.matrix.measurement_scheduled_scientific_execution_ids):
        raise MCoreV02ResultBlindDispatchValidationError(
            "raw-pair reference map does not cover the exact measurement schedule"
        )
    support = set(universe.matrix.g3_reference_support_scientific_execution_ids)
    if support & set(references):
        raise MCoreV02ResultBlindDispatchValidationError(
            "G3 reference support became a perturbed or logical anchor"
        )
    if not support <= set(references.values()):
        raise MCoreV02ResultBlindDispatchValidationError(
            "G3 reference support is absent from the reference closure"
        )
    return MappingProxyType(references)


@dataclass(frozen=True, slots=True)
class _PostClosureWorkloadModel:
    measurement_universe: frozenset[str]
    support_universe: frozenset[str]
    g3_hash_selected_compatibility_ids: tuple[str, ...]
    all_axis_cross_runtime_sentinel_ids: tuple[str, ...]
    shared_compatibility_ids: frozenset[str]
    shared_compatibility_and_reference_closure_ids: frozenset[str]
    block_primary_measurement_ids: Mapping[str, frozenset[str]]
    block_variable_dispatched_ids: Mapping[str, frozenset[str]]


def _build_post_closure_workload_model(
    universe: _ValidatedUniverse,
    sentinel: MCoreV02CrossRuntimeSentinelSelection,
) -> _PostClosureWorkloadModel:
    measurement = frozenset(universe.matrix.measurement_scheduled_scientific_execution_ids)
    support = frozenset(universe.matrix.g3_reference_support_scientific_execution_ids)
    g3_ids = universe.g3_hash_selected_measurement_scientific_execution_ids
    all_axis_ids = sentinel.selected_scientific_execution_ids
    if (
        len(g3_ids) != G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
        or len(all_axis_ids) != CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT
        or set(g3_ids) & set(all_axis_ids)
        or set(g3_ids) & support
        or set(all_axis_ids) & support
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "shared compatibility domains overlap or have drifted"
        )
    references = _reference_map(universe)
    shared = frozenset((*g3_ids, *all_axis_ids))
    fixed = frozenset(
        set(shared)
        | {references[semantic_id] for semantic_id in shared if semantic_id in references}
    )
    if (
        len(shared) != _EXPECTED_SHARED_COMPATIBILITY_COUNT
        or len(fixed) != _EXPECTED_SHARED_COMPATIBILITY_AND_CLOSURE_COUNT
        or not support <= fixed
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "shared compatibility or fixed reference closure count drifted"
        )
    primary_by_block: dict[str, frozenset[str]] = {}
    variable_by_block: dict[str, frozenset[str]] = {}
    for parent_pair_id, block in universe.blocks_by_parent_pair_id.items():
        primary = frozenset(set(block.scientific_execution_ids) & measurement)
        closure = {references[semantic_id] for semantic_id in primary if semantic_id in references}
        primary_by_block[parent_pair_id] = primary
        variable_by_block[parent_pair_id] = frozenset((set(primary) | closure) - fixed)
    return _PostClosureWorkloadModel(
        measurement_universe=measurement,
        support_universe=support,
        g3_hash_selected_compatibility_ids=g3_ids,
        all_axis_cross_runtime_sentinel_ids=all_axis_ids,
        shared_compatibility_ids=shared,
        shared_compatibility_and_reference_closure_ids=fixed,
        block_primary_measurement_ids=MappingProxyType(primary_by_block),
        block_variable_dispatched_ids=MappingProxyType(variable_by_block),
    )


def _post_closure_counts(
    assignments: Mapping[str, str],
    model: _PostClosureWorkloadModel,
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    primary_sets = {shard_id: set() for shard_id in LOGICAL_SHARD_IDS}
    dispatched_sets = {
        shard_id: set(model.shared_compatibility_and_reference_closure_ids)
        for shard_id in LOGICAL_SHARD_IDS
    }
    for parent_pair_id in sorted(assignments, key=_ascii_key):
        shard_id = assignments[parent_pair_id]
        primary_sets[shard_id].update(model.block_primary_measurement_ids[parent_pair_id])
        dispatched_sets[shard_id].update(model.block_variable_dispatched_ids[parent_pair_id])
    primary_counts = tuple(len(primary_sets[shard_id]) for shard_id in LOGICAL_SHARD_IDS)
    dispatched_counts = tuple(len(dispatched_sets[shard_id]) for shard_id in LOGICAL_SHARD_IDS)
    if sum(primary_counts) != MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT or set().union(
        *primary_sets.values()
    ) != set(model.measurement_universe):
        raise MCoreV02ResultBlindDispatchValidationError(
            "post-closure primary measurement partition drifted"
        )
    return primary_counts, dispatched_counts


def _post_closure_score(counts: Mapping[str, int]) -> tuple[int, int, int]:
    values = tuple(counts[shard_id] for shard_id in LOGICAL_SHARD_IDS)
    total = sum(values)
    return (
        max(values) - min(values),
        sum((value * LOGICAL_SHARD_COUNT - total) ** 2 for value in values),
        max(values),
    )


def _counter_union_delta(
    counter: Counter[str],
    removed: frozenset[str],
    added: frozenset[str],
) -> int:
    return sum(
        int(counter.get(identifier, 0) - int(identifier in removed) + int(identifier in added) > 0)
        - int(counter.get(identifier, 0) > 0)
        for identifier in removed | added
    )


def _refine_post_closure_balance(
    blocks: Mapping[str, _ParentBlock],
    initial_assignments: Mapping[str, str],
    model: _PostClosureWorkloadModel,
) -> tuple[Mapping[str, str], int]:
    assignments = dict(initial_assignments)
    members = {
        shard_id: {
            parent_pair_id
            for parent_pair_id, assigned_shard in assignments.items()
            if assigned_shard == shard_id
        }
        for shard_id in LOGICAL_SHARD_IDS
    }
    variable_counters = {
        shard_id: Counter(
            identifier
            for parent_pair_id in members[shard_id]
            for identifier in model.block_variable_dispatched_ids[parent_pair_id]
        )
        for shard_id in LOGICAL_SHARD_IDS
    }
    fixed_count = len(model.shared_compatibility_and_reference_closure_ids)
    workloads = {
        shard_id: fixed_count + len(variable_counters[shard_id]) for shard_id in LOGICAL_SHARD_IDS
    }
    semantic_weights = {
        shard_id: sum(
            blocks[parent_pair_id].semantic_execution_weight for parent_pair_id in members[shard_id]
        )
        for shard_id in LOGICAL_SHARD_IDS
    }
    support_weights = {
        parent_pair_id: len(set(block.scientific_execution_ids) & model.support_universe)
        for parent_pair_id, block in blocks.items()
    }
    support_counts = {
        shard_id: sum(support_weights[parent_pair_id] for parent_pair_id in members[shard_id])
        for shard_id in LOGICAL_SHARD_IDS
    }
    axis_counts = {
        shard_id: {axis: Counter() for axis in BALANCE_AXES} for shard_id in LOGICAL_SHARD_IDS
    }
    for shard_id in LOGICAL_SHARD_IDS:
        for parent_pair_id in members[shard_id]:
            for axis in BALANCE_AXES:
                axis_counts[shard_id][axis].update(blocks[parent_pair_id].axis_counts[axis])
    global_axis_totals = _global_axis_totals(blocks)
    maximum_contribution = {
        axis: {
            level: max(block.axis_counts[axis].get(level, 0) for block in blocks.values())
            for level in levels
        }
        for axis, levels in global_axis_totals.items()
    }
    carrier_counts = {
        axis: {
            level: sum(block.axis_counts[axis].get(level, 0) > 0 for block in blocks.values())
            for level in levels
        }
        for axis, levels in global_axis_totals.items()
    }

    def swap_is_valid(
        source_shard: str,
        destination_shard: str,
        source_parent: str,
        destination_parent: str,
    ) -> bool:
        source_weight = (
            semantic_weights[source_shard]
            - blocks[source_parent].semantic_execution_weight
            + blocks[destination_parent].semantic_execution_weight
        )
        destination_weight = (
            semantic_weights[destination_shard]
            - blocks[destination_parent].semantic_execution_weight
            + blocks[source_parent].semantic_execution_weight
        )
        candidate_weights = tuple(
            source_weight
            if shard_id == source_shard
            else destination_weight
            if shard_id == destination_shard
            else semantic_weights[shard_id]
            for shard_id in LOGICAL_SHARD_IDS
        )
        if max(candidate_weights) - min(candidate_weights) > _MAXIMUM_TOTAL_WEIGHT_RANGE:
            return False
        if (
            support_counts[source_shard]
            - support_weights[source_parent]
            + support_weights[destination_parent]
            != 18
            or support_counts[destination_shard]
            - support_weights[destination_parent]
            + support_weights[source_parent]
            != 18
        ):
            return False
        for axis in BALANCE_AXES:
            levels = set(blocks[source_parent].axis_counts[axis]) | set(
                blocks[destination_parent].axis_counts[axis]
            )
            for level in levels:
                source_count = (
                    axis_counts[source_shard][axis][level]
                    - blocks[source_parent].axis_counts[axis].get(level, 0)
                    + blocks[destination_parent].axis_counts[axis].get(level, 0)
                )
                destination_count = (
                    axis_counts[destination_shard][axis][level]
                    - blocks[destination_parent].axis_counts[axis].get(level, 0)
                    + blocks[source_parent].axis_counts[axis].get(level, 0)
                )
                if carrier_counts[axis][level] >= LOGICAL_SHARD_COUNT and (
                    source_count <= 0 or destination_count <= 0
                ):
                    return False
                candidate_counts = tuple(
                    source_count
                    if shard_id == source_shard
                    else destination_count
                    if shard_id == destination_shard
                    else axis_counts[shard_id][axis][level]
                    for shard_id in LOGICAL_SHARD_IDS
                )
                if max(candidate_counts) - min(candidate_counts) > (
                    _LEVEL_RANGE_MULTIPLIER * maximum_contribution[axis][level]
                ):
                    return False
        return True

    iteration_count = 0
    while True:
        current_score = _post_closure_score(workloads)
        maximum_workload = max(workloads.values())
        minimum_workload = min(workloads.values())
        source_shards = tuple(
            shard_id for shard_id in LOGICAL_SHARD_IDS if workloads[shard_id] == maximum_workload
        )
        destination_shards = tuple(
            shard_id for shard_id in LOGICAL_SHARD_IDS if workloads[shard_id] == minimum_workload
        )
        best: tuple[tuple[int, int, int], bytes, bytes, bytes, bytes, int, int] | None = None
        for source_shard in source_shards:
            for destination_shard in destination_shards:
                for source_parent in sorted(members[source_shard], key=_ascii_key):
                    for destination_parent in sorted(members[destination_shard], key=_ascii_key):
                        if not swap_is_valid(
                            source_shard,
                            destination_shard,
                            source_parent,
                            destination_parent,
                        ):
                            continue
                        source_count = workloads[source_shard] + _counter_union_delta(
                            variable_counters[source_shard],
                            model.block_variable_dispatched_ids[source_parent],
                            model.block_variable_dispatched_ids[destination_parent],
                        )
                        destination_count = workloads[destination_shard] + _counter_union_delta(
                            variable_counters[destination_shard],
                            model.block_variable_dispatched_ids[destination_parent],
                            model.block_variable_dispatched_ids[source_parent],
                        )
                        candidate_workloads = dict(workloads)
                        candidate_workloads[source_shard] = source_count
                        candidate_workloads[destination_shard] = destination_count
                        candidate_score = _post_closure_score(candidate_workloads)
                        if candidate_score >= current_score:
                            continue
                        candidate = (
                            candidate_score,
                            _ascii_key(source_parent),
                            _ascii_key(destination_parent),
                            _ascii_key(source_shard),
                            _ascii_key(destination_shard),
                            source_count,
                            destination_count,
                        )
                        if best is None or candidate < best:
                            best = candidate
        if best is None:
            break
        (
            _best_score,
            source_parent_bytes,
            destination_parent_bytes,
            source_shard_bytes,
            destination_shard_bytes,
            source_count,
            destination_count,
        ) = best
        source_parent = source_parent_bytes.decode("ascii")
        destination_parent = destination_parent_bytes.decode("ascii")
        source_shard = source_shard_bytes.decode("ascii")
        destination_shard = destination_shard_bytes.decode("ascii")
        members[source_shard].remove(source_parent)
        members[source_shard].add(destination_parent)
        members[destination_shard].remove(destination_parent)
        members[destination_shard].add(source_parent)
        assignments[source_parent] = destination_shard
        assignments[destination_parent] = source_shard
        variable_counters[source_shard].subtract(model.block_variable_dispatched_ids[source_parent])
        variable_counters[source_shard].update(
            model.block_variable_dispatched_ids[destination_parent]
        )
        variable_counters[destination_shard].subtract(
            model.block_variable_dispatched_ids[destination_parent]
        )
        variable_counters[destination_shard].update(
            model.block_variable_dispatched_ids[source_parent]
        )
        variable_counters[source_shard] += Counter()
        variable_counters[destination_shard] += Counter()
        semantic_weights[source_shard] += (
            blocks[destination_parent].semantic_execution_weight
            - blocks[source_parent].semantic_execution_weight
        )
        semantic_weights[destination_shard] += (
            blocks[source_parent].semantic_execution_weight
            - blocks[destination_parent].semantic_execution_weight
        )
        support_counts[source_shard] += (
            support_weights[destination_parent] - support_weights[source_parent]
        )
        support_counts[destination_shard] += (
            support_weights[source_parent] - support_weights[destination_parent]
        )
        for axis in BALANCE_AXES:
            axis_counts[source_shard][axis].subtract(blocks[source_parent].axis_counts[axis])
            axis_counts[source_shard][axis].update(blocks[destination_parent].axis_counts[axis])
            axis_counts[destination_shard][axis].subtract(
                blocks[destination_parent].axis_counts[axis]
            )
            axis_counts[destination_shard][axis].update(blocks[source_parent].axis_counts[axis])
        workloads[source_shard] = source_count
        workloads[destination_shard] = destination_count
        iteration_count += 1
    primary_counts, dispatched_counts = _post_closure_counts(assignments, model)
    if (
        iteration_count != _EXPECTED_REFINEMENT_ITERATION_COUNT
        or primary_counts != _EXPECTED_PRIMARY_MEASUREMENT_COUNTS
        or dispatched_counts != _EXPECTED_POST_CLOSURE_DISPATCH_COUNTS
        or max(dispatched_counts) - min(dispatched_counts) != _EXPECTED_POST_CLOSURE_DISPATCH_RANGE
        or _EXPECTED_POST_CLOSURE_DISPATCH_RANGE > _MAXIMUM_POST_CLOSURE_DISPATCH_RANGE
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "deterministic post-closure workload refinement drifted"
        )
    return MappingProxyType(assignments), iteration_count


def _build_placement_plan(
    logical_plan: MCoreV02ResultBlindLogicalPlan,
    targets: tuple[MCoreV02AdmittedHostRuntimeIdentity, ...],
) -> MCoreV02ResultBlindPlacementPlan:
    if len(targets) != _REQUIRED_TARGET_COUNT:
        raise MCoreV02ResultBlindDispatchValidationError(
            "placement requires exactly eight distinct CPU environment identities"
        )
    if len({target.environment_id for target in targets}) != _REQUIRED_TARGET_COUNT:
        raise MCoreV02ResultBlindDispatchValidationError(
            "scheduled repeat or admission receipt cannot manufacture a new environment"
        )
    runtime_dependency_identities = {
        (
            target.runtime_stack_id,
            target.runtime_stack_sha256,
            target.dependency_closure_manifest_sha256,
        )
        for target in targets
    }
    if len(runtime_dependency_identities) < _MINIMUM_DISTINCT_RUNTIME_DEPENDENCY_IDENTITIES:
        raise MCoreV02ResultBlindDispatchValidationError(
            "placement requires at least two distinct runtime/dependency identities"
        )
    if (
        len(
            {
                (
                    target.execution_scope,
                    target.implementation_id,
                    target.source_snapshot_id,
                    target.source_archive_sha256,
                )
                for target in targets
            }
        )
        != 1
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "placement target source and implementation bindings differ"
        )
    universe = _load_validated_universe()
    if logical_plan.content_sha256 != _trusted_logical_plan().content_sha256:
        raise MCoreV02ResultBlindDispatchValidationError(
            "placement does not bind the reconstructed logical plan"
        )
    ordered_targets = tuple(sorted(targets, key=lambda item: _ascii_key(item.environment_id)))
    shard_target = {
        shard_id: ordered_targets[index] for index, shard_id in enumerate(LOGICAL_SHARD_IDS)
    }
    semantics_by_shard: dict[str, set[str]] = {shard_id: set() for shard_id in LOGICAL_SHARD_IDS}
    for assignment in logical_plan.block_assignments:
        semantics_by_shard[assignment.shard_id].update(assignment.scientific_execution_ids)
    matrix_order = universe.matrix.scientific_execution_ids
    sentinel_ids = logical_plan.cross_runtime_sentinel.selected_scientific_execution_ids
    sentinel_set = set(sentinel_ids)
    g3_compatibility_ids = universe.g3_hash_selected_measurement_scientific_execution_ids
    g3_compatibility_set = set(g3_compatibility_ids)
    support_universe = set(universe.matrix.g3_reference_support_scientific_execution_ids)
    references = _reference_map(universe)
    placements: list[MCoreV02TargetPlacement] = []
    for target in ordered_targets:
        primary_shards = tuple(
            shard_id for shard_id in LOGICAL_SHARD_IDS if shard_target[shard_id] == target
        )
        primary_set = (
            set().union(*(semantics_by_shard[item] for item in primary_shards)) - support_universe
        )
        base = primary_set | g3_compatibility_set | sentinel_set
        required_references = {
            references[semantic_id] for semantic_id in base if semantic_id in references
        }
        dispatched = base | required_references
        if not all(
            semantic_id not in references or references[semantic_id] in dispatched
            for semantic_id in dispatched
        ):
            raise MCoreV02ResultBlindDispatchValidationError(
                "target reference closure is incomplete"
            )
        primary_ids = tuple(item for item in matrix_order if item in primary_set)
        reference_ids = tuple(item for item in matrix_order if item in required_references)
        support_ids = tuple(item for item in matrix_order if item in dispatched & support_universe)
        dispatched_ids = tuple(item for item in matrix_order if item in dispatched)
        provisional = {
            "target": target,
            "primary_shard_ids": primary_shards,
            "primary_scientific_execution_ids": primary_ids,
            "g3_hash_selected_compatibility_scientific_execution_ids": (g3_compatibility_ids),
            "sentinel_scientific_execution_ids": sentinel_ids,
            "required_reference_scientific_execution_ids": reference_ids,
            "g3_reference_support_scientific_execution_ids": support_ids,
            "dispatched_scientific_execution_ids": dispatched_ids,
            "reference_closure_complete": True,
            "runtime_and_repeat_copies_are_scientific_samples": False,
            "execution_authorized": False,
        }
        temporary = object.__new__(MCoreV02TargetPlacement)
        for key, value in provisional.items():
            object.__setattr__(temporary, key, value)
        object.__setattr__(temporary, "content_sha256", "0" * 64)
        placements.append(
            MCoreV02TargetPlacement(
                **provisional,
                content_sha256=_sha256(_canonical_bytes(_target_placement_payload(temporary))),
            )
        )
    placements_tuple = tuple(placements)
    primary_union = {
        semantic_id
        for placement in placements_tuple
        for semantic_id in placement.primary_scientific_execution_ids
    }
    measurement_universe = set(universe.matrix.measurement_scheduled_scientific_execution_ids)
    if (
        primary_union != measurement_universe
        or sum(len(item.primary_scientific_execution_ids) for item in placements_tuple)
        != MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "measurement-scheduled primary semantics are missing or duplicated"
        )
    if any(
        set(item.primary_scientific_execution_ids) & support_universe
        or item.g3_hash_selected_compatibility_scientific_execution_ids != g3_compatibility_ids
        or set(item.g3_reference_support_scientific_execution_ids) != support_universe
        for item in placements_tuple
    ):
        raise MCoreV02ResultBlindDispatchValidationError(
            "G3 measurement compatibility copies or reference-only support drifted"
        )
    shard_dispatched_counts = MappingProxyType(
        {
            item.primary_shard_ids[0]: len(item.dispatched_scientific_execution_ids)
            for item in placements_tuple
        }
    )
    shard_dispatched_counts = MappingProxyType(
        {shard_id: shard_dispatched_counts[shard_id] for shard_id in LOGICAL_SHARD_IDS}
    )
    if tuple(shard_dispatched_counts.values()) != _EXPECTED_POST_CLOSURE_DISPATCH_COUNTS or dict(
        shard_dispatched_counts
    ) != dict(logical_plan.post_closure_dispatched_counts):
        raise MCoreV02ResultBlindDispatchValidationError(
            "placement post-closure counts differ from the host-neutral evidence"
        )
    provisional_plan = {
        "configuration_sha256": M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256,
        "logical_plan_sha256": logical_plan.content_sha256,
        "target_placements": placements_tuple,
        "primary_semantic_execution_count": (MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT),
        "g3_hash_selected_compatibility_semantic_execution_count": (
            G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT
        ),
        "all_axis_cross_runtime_sentinel_semantic_execution_count": (
            CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT
        ),
        "shard_dispatched_semantic_execution_counts": shard_dispatched_counts,
        "post_closure_dispatched_semantic_execution_count_range": (
            max(shard_dispatched_counts.values()) - min(shard_dispatched_counts.values())
        ),
        "total_target_attempt_coordinate_count": sum(
            len(item.dispatched_scientific_execution_ids) for item in placements_tuple
        ),
        "logical_plan_changed_by_target_list": False,
        "every_target_reference_closed": True,
        "all_members_of_same_parent_pair_id_share_logical_shard": True,
        "raw_pair_members_from_distinct_parent_pair_ids_may_have_different_logical_shards": True,
        "pair_attempt_identity_shard_ids_may_differ": True,
        "target_authenticity_verified_by_this_contract": False,
        "runtime_and_repeat_copies_are_scientific_samples": False,
        "execution_authorized": False,
        "formal_research_execution_allowed": False,
    }
    temporary_plan = object.__new__(MCoreV02ResultBlindPlacementPlan)
    for key, value in provisional_plan.items():
        object.__setattr__(temporary_plan, key, value)
    object.__setattr__(temporary_plan, "content_sha256", "0" * 64)
    return MCoreV02ResultBlindPlacementPlan(
        **provisional_plan,
        content_sha256=_sha256(_canonical_bytes(_placement_plan_payload(temporary_plan))),
    )


def construct_m_core_v02_result_blind_placement_plan(
    logical_plan: MCoreV02ResultBlindLogicalPlan,
    *,
    admitted_targets: tuple[MCoreV02AdmittedHostRuntimeIdentity, ...],
) -> MCoreV02ResultBlindPlacementPlan:
    """Place frozen logical shards and compatible references on explicit targets."""

    validate_m_core_v02_result_blind_logical_plan(logical_plan)
    if type(admitted_targets) is not tuple:
        raise TypeError("admitted_targets must be an exact tuple")
    if len(admitted_targets) != _REQUIRED_TARGET_COUNT:
        raise MCoreV02ResultBlindDispatchValidationError(
            "placement requires exactly eight explicit CPU environment targets"
        )
    environment_ids: set[str] = set()
    digests: set[str] = set()
    runtime_dependency_identities: set[tuple[str, str, str]] = set()
    common_source_bindings: set[tuple[str, str, str, str]] = set()
    for target in admitted_targets:
        if type(target) is not MCoreV02AdmittedHostRuntimeIdentity:
            raise TypeError("admitted target has a hostile exact type")
        MCoreV02AdmittedHostRuntimeIdentity.__post_init__(target)
        if target.environment_id in environment_ids or target.content_sha256 in digests:
            raise MCoreV02ResultBlindDispatchValidationError(
                "duplicate compute environment identity"
            )
        environment_ids.add(target.environment_id)
        digests.add(target.content_sha256)
        runtime_dependency_identities.add(
            (
                target.runtime_stack_id,
                target.runtime_stack_sha256,
                target.dependency_closure_manifest_sha256,
            )
        )
        common_source_bindings.add(
            (
                target.execution_scope,
                target.implementation_id,
                target.source_snapshot_id,
                target.source_archive_sha256,
            )
        )
    if len(common_source_bindings) != 1:
        raise MCoreV02ResultBlindDispatchValidationError(
            "all placement targets must share execution scope, implementation, and source archive"
        )
    if len(runtime_dependency_identities) < _MINIMUM_DISTINCT_RUNTIME_DEPENDENCY_IDENTITIES:
        raise MCoreV02ResultBlindDispatchValidationError(
            "eight environments must include at least two runtime/dependency identities"
        )
    return _build_placement_plan(logical_plan, admitted_targets)


def validate_m_core_v02_result_blind_placement_plan(
    logical_plan: MCoreV02ResultBlindLogicalPlan,
    placement: object,
) -> None:
    validate_m_core_v02_result_blind_logical_plan(logical_plan)
    if type(placement) is not MCoreV02ResultBlindPlacementPlan:
        raise TypeError("placement must be exact MCoreV02ResultBlindPlacementPlan")
    MCoreV02ResultBlindPlacementPlan.__post_init__(placement)
    targets = tuple(item.target for item in placement.target_placements)
    expected = _build_placement_plan(logical_plan, targets)
    if placement != expected:
        raise MCoreV02ResultBlindDispatchValidationError(
            "placement differs from the deterministic target reconstruction"
        )


def assert_m_core_v02_formal_research_dispatch_held() -> None:
    """Fail closed if a caller tries to treat this pre-contract as execution authority."""

    raise MCoreV02FormalResearchDispatchHeld(
        "M-Core v0.2 formal research execution remains held; this module only prepares "
        "a result-blind logical plan and unauthenticated placement"
    )


__all__ = [
    "BALANCE_AXES",
    "CANONICAL_ROSTER_EXECUTION_UNIT_COUNT",
    "CROSS_RUNTIME_SENTINEL_BLOCK_COUNT",
    "CROSS_RUNTIME_SENTINEL_CANDIDATE_BLOCK_COUNT",
    "CROSS_RUNTIME_SENTINEL_SEMANTIC_EXECUTION_COUNT",
    "FORBIDDEN_RUNTIME_OBSERVATION_INPUTS",
    "G3_HASH_SELECTED_MEASUREMENT_SEMANTIC_EXECUTION_COUNT",
    "G3_PARENT_BLOCK_COUNT",
    "G3_REFERENCE_SUPPORT_SEMANTIC_EXECUTION_COUNT",
    "LEGACY_EXECUTION_UNIT_COUNT",
    "LOGICAL_PARENT_BLOCK_COUNT",
    "LOGICAL_SHARD_COUNT",
    "LOGICAL_SHARD_IDS",
    "M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_CANONICAL_SHA256",
    "M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_PATH",
    "M_CORE_V02_RESULT_BLIND_DISPATCH_CONFIG_SHA256",
    "M_CORE_V02_RESULT_BLIND_DISPATCH_STATUS",
    "MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT",
    "MCoreV02AdmittedHostRuntimeIdentity",
    "MCoreV02AxisLevelBalanceEvidence",
    "MCoreV02CrossRuntimeSentinelSelection",
    "MCoreV02FormalResearchDispatchHeld",
    "MCoreV02LogicalBlockAssignment",
    "MCoreV02ResultBlindDispatchConfigurationError",
    "MCoreV02ResultBlindDispatchContract",
    "MCoreV02ResultBlindDispatchValidationError",
    "MCoreV02ResultBlindLogicalPlan",
    "MCoreV02ResultBlindPlacementPlan",
    "MCoreV02TargetPlacement",
    "SEMANTIC_EXECUTION_COUNT",
    "assert_m_core_v02_formal_research_dispatch_held",
    "canonical_m_core_v02_result_blind_dispatch_bytes",
    "construct_m_core_v02_admitted_host_runtime_identity",
    "construct_m_core_v02_result_blind_logical_plan",
    "construct_m_core_v02_result_blind_placement_plan",
    "load_m_core_v02_result_blind_dispatch_contract",
    "validate_m_core_v02_result_blind_dispatch_contract",
    "validate_m_core_v02_result_blind_logical_plan",
    "validate_m_core_v02_result_blind_placement_plan",
]
