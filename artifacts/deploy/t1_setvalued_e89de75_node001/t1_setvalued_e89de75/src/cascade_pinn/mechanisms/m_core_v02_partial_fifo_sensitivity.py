"""Result-blind partial-FIFO restriction sensitivity contract for M-Core v0.2.

The contract freezes three mutual-restriction tensors on the fixed union
movement axis ``(FEEDBACK_RETURN, MATCHED_BYPASS, PRIMARY_EXIT)``.  It does not
run a road-traffic simulation.  Under the frozen alpha-endpoint, exact-dormant,
single-incoming and current single-blocker solver assumptions, endpoint solver
responses depend only on directed blocked lengths.  The left-zero anchor is
only a canonical encoding.  Nothing here identifies physical lateral road
geometry or supports extrapolation to interior alpha or multiple blockers.

No single restriction structure is selected as scientifically primary.  The
future analysis must retain all three structures and use the frozen robustness
envelope after an effect threshold has been specified elsewhere.  This module
therefore never authorizes research execution or supports an empirical,
causal, operational-safety, field-control, or publication-readiness claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import NDArray

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_partial_fifo_sensitivity.json"
)
M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256 = (
    "37abb293b30d46403c24ea1bd36ae9ed36d63747f52253ec9669ff6ff5891c17"
)
M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_STATUS = (
    "RESULT_BLIND_PARTIAL_FIFO_SENSITIVITY_CONTRACT_EXECUTION_HELD"
)

TOPOLOGY_IDS = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
RESTRICTION_STRUCTURE_IDS = (
    "PF0_CROSS_FIFO_NONE",
    "PF1_NESTED_TWO_STRIP",
    "PF2_ACTIVE_PAIR_FULL_FIFO",
)
OUTGOING_LINK_ORDER = (
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
ROBUSTNESS_RULE_ID = "ROBUSTNESS_ENVELOPE_ACROSS_FROZEN_RESTRICTION_STRUCTURES"
EFFECT_THRESHOLD_STATUS = "UNFROZEN_EXECUTION_HELD"

_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_PATH_TYPE = type(Path("."))
_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_TENSOR_SHAPE = (1, 3, 3, 2)
_ACTIVE_INDICES = {
    "MATCHED_RETURN_OFF": (1, 2),
    "MATCHED_RETURN_ON": (0, 2),
}
_SCIENTIFIC_ROLES = {
    "PF0_CROSS_FIFO_NONE": "LOWER_CROSS_BLOCKING_BOUNDARY_AND_SOFTWARE_REFERENCE",
    "PF1_NESTED_TWO_STRIP": "DIRECTED_PARTIAL_SHARED_SERVICE_STRIP_SENSITIVITY",
    "PF2_ACTIVE_PAIR_FULL_FIFO": "UPPER_ACTIVE_PAIR_FULL_FIFO_BOUNDARY",
}
_DIRECTED_HALF_UNITS = {
    "PF0_CROSS_FIFO_NONE": (0, 0),
    "PF1_NESTED_TWO_STRIP": (1, 2),
    "PF2_ACTIVE_PAIR_FULL_FIFO": (2, 2),
}
_EXPECTED_HALF_UNIT_TENSORS = {
    "PF0_CROSS_FIFO_NONE": (
        (
            ((0, 2), (0, 0), (0, 0)),
            ((0, 0), (0, 2), (0, 0)),
            ((0, 0), (0, 0), (0, 2)),
        ),
    ),
    "PF1_NESTED_TWO_STRIP": (
        (
            ((0, 2), (0, 0), (0, 1)),
            ((0, 0), (0, 2), (0, 1)),
            ((0, 2), (0, 2), (0, 2)),
        ),
    ),
    "PF2_ACTIVE_PAIR_FULL_FIFO": (
        (
            ((0, 2), (0, 0), (0, 2)),
            ((0, 0), (0, 2), (0, 2)),
            ((0, 2), (0, 2), (0, 2)),
        ),
    ),
}
_BOUND_CONFIGURATION_IDENTITIES = (
    (
        "base_state_config_path",
        "configs/mechanisms/m_core_v02_base_states.json",
        "base_state_config_sha256",
        "02bc819a57bb177493c1460df8302ba07f19c3522f6d0781534b05e3832d2f78",
    ),
    (
        "matched_union_config_path",
        "configs/mechanisms/m_core_matched_union_network_development_v0.2.json",
        "matched_union_config_sha256",
        "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957",
    ),
    (
        "output_coordinate_config_path",
        "configs/mechanisms/m_core_v02_output_coordinates.json",
        "output_coordinate_config_sha256",
        "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce",
    ),
    (
        "phase1_roster_config_path",
        "configs/mechanisms/m_core_phase1_roster_development_v0.2.json",
        "phase1_roster_config_sha256",
        "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220",
    ),
)


class MCoreV02PartialFIFOSensitivityConfigurationError(ValueError):
    """The byte-bound companion configuration is invalid."""


class MCoreV02PartialFIFOSensitivityConstructionError(ValueError):
    """A requested restriction object violates the frozen construction."""


class MCoreV02PartialFIFOSensitivityValidationError(ValueError):
    """A constructed companion differs from its independent reconstruction."""


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _source_project_root() -> Path:
    """Derive the project root from this source file, independent of globals."""

    return Path(__file__).resolve().parents[3]


def _resolve_existing_exact_path(value: object, *, name: str) -> Path:
    if type(value) is not _PATH_TYPE:
        raise TypeError(f"{name} must be an exact platform pathlib path")
    try:
        return value.resolve(strict=True)  # type: ignore[union-attr]
    except OSError as exc:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            f"{name} cannot be resolved to an existing file"
        ) from exc


def _canonical_configuration_path() -> Path:
    try:
        return (
            _source_project_root()
            / "configs"
            / "mechanisms"
            / "m_core_v02_partial_fifo_sensitivity.json"
        ).resolve(strict=True)
    except OSError as exc:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "canonical partial-FIFO configuration is missing or inaccessible"
        ) from exc


def _validate_runtime_identity() -> None:
    """Fail closed if public path or digest globals drift from source identity."""

    root = _source_project_root()
    canonical = _canonical_configuration_path()
    if type(PROJECT_ROOT) is not _PATH_TYPE:
        raise MCoreV02PartialFIFOSensitivityConfigurationError("runtime project-root type drifted")
    try:
        observed_root = PROJECT_ROOT.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "runtime project root is missing or inaccessible"
        ) from exc
    if observed_root != root:
        raise MCoreV02PartialFIFOSensitivityConfigurationError("runtime project root drifted")
    if type(M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_PATH) is not _PATH_TYPE:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "runtime configuration-path type drifted"
        )
    try:
        observed_path = M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_PATH.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "runtime canonical configuration path is missing or inaccessible"
        ) from exc
    if observed_path != canonical:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "runtime canonical configuration path drifted"
        )
    if (
        type(M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256) is not str
        or not _HEX64.fullmatch(M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256)
        or M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256
        != "37abb293b30d46403c24ea1bd36ae9ed36d63747f52253ec9669ff6ff5891c17"
    ):
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "runtime configuration digest drifted"
        )


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"duplicate JSON object key: {key!r}"
            )
        result[key] = value
    return result


def _decode_canonical_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration must be BOM-free LF-only UTF-8"
        )
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration must be one canonical JSON record with one terminal LF"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration is not valid UTF-8"
        ) from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration must be NFC-normalized"
        )

    def reject_constant(value: str) -> None:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            f"configuration contains non-finite number {value}"
        )

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration is not valid JSON"
        ) from exc
    if type(document) is not dict:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration root must be an exact JSON object"
        )
    if _canonical_bytes(document) != raw:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration bytes are not canonical JSON"
        )
    return document


def _exact_dict(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            f"{name} must be an exact JSON object"
        )
    return value


def _exact_list(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            f"{name} must be an exact JSON array"
        )
    return value


def _exact_string(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            f"{name} must be a non-empty trimmed exact string"
        )
    return value


def _exact_integer(value: object, *, name: str) -> int:
    if type(value) is not int:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(f"{name} must be an exact integer")
    return value


def _exact_boolean(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(f"{name} must be an exact boolean")
    return value


def _exact_none(value: object, *, name: str) -> None:
    if value is not None:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(f"{name} must be null")


def _require_key_order(value: dict[str, Any], expected: tuple[str, ...], *, name: str) -> None:
    observed = tuple(value.keys())
    if any(type(key) is not str for key in observed) or observed != expected:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            f"{name} key identity or order drifted"
        )


def _string_array(value: object, *, expected: tuple[str, ...], name: str) -> tuple[str, ...]:
    items = _exact_list(value, name=name)
    parsed = tuple(_exact_string(item, name=f"{name}[{index}]") for index, item in enumerate(items))
    if parsed != expected:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(f"{name} values or order drifted")
    return parsed


def _integer_array(value: object, *, expected: tuple[int, ...], name: str) -> tuple[int, ...]:
    items = _exact_list(value, name=name)
    parsed = tuple(
        _exact_integer(item, name=f"{name}[{index}]") for index, item in enumerate(items)
    )
    if parsed != expected:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(f"{name} values or order drifted")
    return parsed


def _parse_half_unit_tensor(value: object, *, name: str) -> tuple[Any, ...]:
    input_slices = _exact_list(value, name=name)
    if len(input_slices) != 1:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            f"{name} must contain exactly one input slice"
        )
    parsed_inputs: list[Any] = []
    for input_index, blockers_value in enumerate(input_slices):
        blockers = _exact_list(blockers_value, name=f"{name}[{input_index}]")
        if len(blockers) != 3:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"{name}[{input_index}] must contain three blocker rows"
            )
        parsed_blockers: list[Any] = []
        for blocker_index, affected_value in enumerate(blockers):
            affected = _exact_list(
                affected_value,
                name=f"{name}[{input_index}][{blocker_index}]",
            )
            if len(affected) != 3:
                raise MCoreV02PartialFIFOSensitivityConfigurationError(
                    f"{name}[{input_index}][{blocker_index}] needs three intervals"
                )
            parsed_affected: list[tuple[int, int]] = []
            for affected_index, interval_value in enumerate(affected):
                interval = _exact_list(
                    interval_value,
                    name=(f"{name}[{input_index}][{blocker_index}][{affected_index}]"),
                )
                if len(interval) != 2:
                    raise MCoreV02PartialFIFOSensitivityConfigurationError(
                        "every half-unit interval needs two endpoints"
                    )
                left = _exact_integer(
                    interval[0],
                    name=(f"{name}[{input_index}][{blocker_index}][{affected_index}][0]"),
                )
                right = _exact_integer(
                    interval[1],
                    name=(f"{name}[{input_index}][{blocker_index}][{affected_index}][1]"),
                )
                if not 0 <= left <= right <= 2:
                    raise MCoreV02PartialFIFOSensitivityConfigurationError(
                        "half-unit interval endpoints must satisfy 0 <= left <= right <= 2"
                    )
                if blocker_index == affected_index and (left, right) != (0, 2):
                    raise MCoreV02PartialFIFOSensitivityConfigurationError(
                        "every diagonal half-unit interval must equal [0, 2]"
                    )
                parsed_affected.append((left, right))
            parsed_blockers.append(tuple(parsed_affected))
        parsed_inputs.append(tuple(parsed_blockers))
    return tuple(parsed_inputs)


def _validate_document(document: object) -> dict[str, Any]:
    _validate_runtime_identity()
    root = _exact_dict(document, name="configuration")
    _require_key_order(
        root,
        (
            "claim_boundary",
            "execution_authorized",
            "identity_binding",
            "interval_encoding",
            "movement_axis",
            "restriction_structure_order",
            "restriction_structures",
            "robustness_envelope",
            "roster_expansion",
            "schema_version",
            "scientific_applicability",
            "scientific_scope",
            "status",
        ),
        name="configuration",
    )
    if _exact_string(root["schema_version"], name="schema_version") != "0.2.0":
        raise MCoreV02PartialFIFOSensitivityConfigurationError("schema version drifted")
    if _exact_string(root["status"], name="status") != M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_STATUS:
        raise MCoreV02PartialFIFOSensitivityConfigurationError("status drifted")
    if _exact_boolean(root["execution_authorized"], name="execution_authorized") is not False:
        raise MCoreV02PartialFIFOSensitivityConfigurationError("execution must remain unauthorized")

    scope = _exact_dict(root["scientific_scope"], name="scientific_scope")
    _require_key_order(
        scope,
        ("domain", "network_meaning", "purpose"),
        name="scientific_scope",
    )
    observed_scope = {
        key: _exact_string(scope[key], name=f"scientific_scope.{key}")
        for key in ("domain", "network_meaning", "purpose")
    }
    expected_scope = {
        "domain": "urban_road_traffic_network_signal_control",
        "network_meaning": "road_transportation_network_only",
        "purpose": "result_blind_partial_fifo_restriction_sensitivity_software_contract",
    }
    if observed_scope != expected_scope:
        raise MCoreV02PartialFIFOSensitivityConfigurationError("scientific scope drifted")

    claims = _exact_dict(root["claim_boundary"], name="claim_boundary")
    _require_key_order(
        claims,
        (
            "causal_effect_claimed",
            "empirical_evidence_claimed",
            "field_control_effectiveness_claimed",
            "publication_readiness_claimed",
            "research_simulation_executed",
        ),
        name="claim_boundary",
    )
    for key, value in claims.items():
        if _exact_boolean(value, name=f"claim_boundary.{key}") is not False:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "claim boundary must remain false"
            )

    bindings = _exact_dict(root["identity_binding"], name="identity_binding")
    expected_binding_keys = tuple(
        sorted(
            key
            for path_key, _path, sha_key, _sha in _BOUND_CONFIGURATION_IDENTITIES
            for key in (path_key, sha_key)
        )
    )
    _require_key_order(bindings, expected_binding_keys, name="identity_binding")
    for path_key, path, sha_key, digest in _BOUND_CONFIGURATION_IDENTITIES:
        if (
            _exact_string(bindings[path_key], name=path_key) != path
            or _exact_string(bindings[sha_key], name=sha_key) != digest
        ):
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"bound configuration identity drifted for {path}"
            )

    encoding = _exact_dict(root["interval_encoding"], name="interval_encoding")
    _require_key_order(
        encoding,
        (
            "alpha_endpoint_solver_response_equivalence_scope",
            "canonical_lateral_anchor",
            "endpoint_denominator",
            "eta_indexing",
            "return_bypass_cross_interval_half_units",
            "union_tensor_shape",
        ),
        name="interval_encoding",
    )
    if (
        _exact_string(
            encoding["alpha_endpoint_solver_response_equivalence_scope"],
            name="alpha_endpoint_solver_response_equivalence_scope",
        )
        != "DIRECTED_BLOCKED_LENGTHS_ONLY_NOT_LATERAL_POSITION_OR_MULTI_BLOCKER_UNION_GEOMETRY"
        or _exact_string(
            encoding["canonical_lateral_anchor"],
            name="canonical_lateral_anchor",
        )
        != "LEFT_ZERO_ANCHOR_IS_CANONICAL_ENCODING_ONLY_WITH_NO_PHYSICAL_LANE_SIDE_MEANING"
        or _exact_integer(encoding["endpoint_denominator"], name="endpoint_denominator") != 2
        or _exact_string(encoding["eta_indexing"], name="eta_indexing")
        != "eta[input_index][blocking_output_index][affected_output_index][left_or_right]"
    ):
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "interval encoding semantics drifted"
        )
    _integer_array(
        encoding["return_bypass_cross_interval_half_units"],
        expected=(0, 0),
        name="return/bypass interval",
    )
    _integer_array(
        encoding["union_tensor_shape"],
        expected=_TENSOR_SHAPE,
        name="union tensor shape",
    )

    movement = _exact_dict(root["movement_axis"], name="movement_axis")
    _require_key_order(
        movement,
        (
            "active_union_indices_by_topology",
            "branch_alternative_indices",
            "incoming_link_id",
            "outgoing_link_order",
            "primary_exit_index",
            "same_union_tensor_in_off_and_on",
        ),
        name="movement_axis",
    )
    if (
        _exact_string(movement["incoming_link_id"], name="incoming_link_id") != "TRUNK"
        or _exact_integer(movement["primary_exit_index"], name="primary_exit_index") != 2
        or _exact_boolean(
            movement["same_union_tensor_in_off_and_on"],
            name="same_union_tensor_in_off_and_on",
        )
        is not True
    ):
        raise MCoreV02PartialFIFOSensitivityConfigurationError("movement axis semantics drifted")
    _string_array(
        movement["outgoing_link_order"],
        expected=OUTGOING_LINK_ORDER,
        name="outgoing link order",
    )
    _integer_array(
        movement["branch_alternative_indices"],
        expected=(0, 1),
        name="branch alternative indices",
    )
    active = _exact_dict(
        movement["active_union_indices_by_topology"],
        name="active_union_indices_by_topology",
    )
    _require_key_order(active, TOPOLOGY_IDS, name="active topology map")
    for topology_id in TOPOLOGY_IDS:
        _integer_array(
            active[topology_id],
            expected=_ACTIVE_INDICES[topology_id],
            name=f"active indices for {topology_id}",
        )

    _string_array(
        root["restriction_structure_order"],
        expected=RESTRICTION_STRUCTURE_IDS,
        name="restriction structure order",
    )
    structures = _exact_list(root["restriction_structures"], name="restriction_structures")
    if len(structures) != len(RESTRICTION_STRUCTURE_IDS):
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "restriction structure count drifted"
        )
    for index, expected_id in enumerate(RESTRICTION_STRUCTURE_IDS):
        row = _exact_dict(structures[index], name=f"restriction_structures[{index}]")
        _require_key_order(
            row,
            (
                "branch_to_primary_blocked_fraction_half_units",
                "primary_to_branch_blocked_fraction_half_units",
                "scientific_role",
                "structure_id",
                "union_tensor_endpoint_half_units",
            ),
            name=f"restriction_structures[{index}]",
        )
        structure_id = _exact_string(row["structure_id"], name="structure_id")
        if structure_id != expected_id:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "restriction structure identity or order drifted"
            )
        expected_directed = _DIRECTED_HALF_UNITS[structure_id]
        observed_directed = (
            _exact_integer(
                row["branch_to_primary_blocked_fraction_half_units"],
                name="branch-to-primary half units",
            ),
            _exact_integer(
                row["primary_to_branch_blocked_fraction_half_units"],
                name="primary-to-branch half units",
            ),
        )
        observed_tensor = _parse_half_unit_tensor(
            row["union_tensor_endpoint_half_units"],
            name=f"restriction_structures[{index}].union_tensor_endpoint_half_units",
        )
        if (
            observed_directed != expected_directed
            or _exact_string(row["scientific_role"], name="scientific_role")
            != _SCIENTIFIC_ROLES[structure_id]
            or observed_tensor != _EXPECTED_HALF_UNIT_TENSORS[structure_id]
        ):
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"restriction tensor or role drifted for {structure_id}"
            )
        if any(observed_tensor[0][left][right] != (0, 0) for left, right in ((0, 1), (1, 0))):
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "return/bypass cross restrictions must remain empty"
            )

    envelope = _exact_dict(root["robustness_envelope"], name="robustness_envelope")
    _require_key_order(
        envelope,
        (
            "aggregation_across_structures",
            "all_scheduled_rows_retained",
            "direction_consistency_required",
            "effect_threshold",
            "effect_threshold_status",
            "failure_classification",
            "primary_single_structure_selected",
            "required_structure_ids",
            "result_based_structure_selection_allowed",
            "rule_id",
            "worst_case_must_exceed_future_frozen_effect_threshold",
        ),
        name="robustness_envelope",
    )
    _string_array(
        envelope["required_structure_ids"],
        expected=RESTRICTION_STRUCTURE_IDS,
        name="required robustness structures",
    )
    if (
        _exact_string(
            envelope["aggregation_across_structures"],
            name="aggregation_across_structures",
        )
        != "FORBIDDEN"
        or _exact_boolean(
            envelope["all_scheduled_rows_retained"],
            name="all_scheduled_rows_retained",
        )
        is not True
        or _exact_boolean(
            envelope["direction_consistency_required"],
            name="direction_consistency_required",
        )
        is not True
        or _exact_none(envelope["effect_threshold"], name="effect_threshold") is not None
        or _exact_string(
            envelope["effect_threshold_status"],
            name="effect_threshold_status",
        )
        != EFFECT_THRESHOLD_STATUS
        or _exact_string(
            envelope["failure_classification"],
            name="failure_classification",
        )
        != "RESTRICTION_SENSITIVE"
        or _exact_boolean(
            envelope["primary_single_structure_selected"],
            name="primary_single_structure_selected",
        )
        is not False
        or _exact_boolean(
            envelope["result_based_structure_selection_allowed"],
            name="result_based_structure_selection_allowed",
        )
        is not False
        or _exact_string(envelope["rule_id"], name="rule_id") != ROBUSTNESS_RULE_ID
        or _exact_boolean(
            envelope["worst_case_must_exceed_future_frozen_effect_threshold"],
            name="worst_case_must_exceed_future_frozen_effect_threshold",
        )
        is not True
    ):
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "robustness envelope semantics drifted"
        )

    roster = _exact_dict(root["roster_expansion"], name="roster_expansion")
    _require_key_order(
        roster,
        (
            "expected_canonical_scenarios",
            "expected_execution_rows_including_26_unexpanded_legacy_rows",
            "expected_g0_rows_including_26_unexpanded_legacy_rows",
            "expected_g1_rows",
            "expected_g2_rows",
            "expected_g3_rows",
            "expected_logical_rows",
            "expected_maximum_full_sensitivity_keys",
            "g3_group_selection_rule",
            "g3_hash_selected_base_scenario_groups",
            "g3_reference_support_base_scenario_groups",
            "g3_reference_support_expanded_rows",
            "g3_reference_support_groups_are_hash_selected",
            "g3_reference_support_rows_are_scientific_samples",
            "legacy_execution_rows_are_not_expanded",
            "phase1_base_canonical_scenarios",
            "phase1_base_logical_rows",
            "restriction_structure_count",
            "rows_are_scientific_samples",
        ),
        name="roster_expansion",
    )
    expected_roster = {
        "expected_canonical_scenarios": 2862,
        "expected_execution_rows_including_26_unexpanded_legacy_rows": 8945,
        "expected_g0_rows_including_26_unexpanded_legacy_rows": 2888,
        "expected_g1_rows": 2862,
        "expected_g2_rows": 2862,
        "expected_g3_rows": 333,
        "expected_logical_rows": 3816,
        "expected_maximum_full_sensitivity_keys": 1717440,
        "g3_group_selection_rule": (
            "EXPAND_95_HASH_SELECTED_AND_16_REFERENCE_SUPPORT_BASE_G3_GROUPS_"
            "ACROSS_ALL_THREE_STRUCTURES"
        ),
        "g3_hash_selected_base_scenario_groups": 95,
        "g3_reference_support_base_scenario_groups": 16,
        "g3_reference_support_expanded_rows": 48,
        "g3_reference_support_groups_are_hash_selected": False,
        "g3_reference_support_rows_are_scientific_samples": False,
        "legacy_execution_rows_are_not_expanded": 26,
        "phase1_base_canonical_scenarios": 954,
        "phase1_base_logical_rows": 1272,
        "restriction_structure_count": 3,
        "rows_are_scientific_samples": False,
    }
    for key, expected in expected_roster.items():
        observed = roster[key]
        if type(expected) is int:
            observed = _exact_integer(observed, name=f"roster_expansion.{key}")
        elif type(expected) is str:
            observed = _exact_string(observed, name=f"roster_expansion.{key}")
        else:
            observed = _exact_boolean(observed, name=f"roster_expansion.{key}")
        if observed != expected:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"roster expansion field {key} drifted"
            )

    applicability = _exact_dict(
        root["scientific_applicability"],
        name="scientific_applicability",
    )
    _require_key_order(
        applicability,
        (
            "endpoint_solver_response_equivalence",
            "extrapolation_to_interior_alpha_allowed",
            "extrapolation_to_multiple_blockers_allowed",
            "physical_lateral_geometry_identified",
            "required_conditions",
        ),
        name="scientific_applicability",
    )
    if (
        _exact_string(
            applicability["endpoint_solver_response_equivalence"],
            name="endpoint_solver_response_equivalence",
        )
        != "DIRECTED_BLOCKED_LENGTHS_ONLY_UNDER_ALL_REQUIRED_CONDITIONS"
        or _exact_boolean(
            applicability["extrapolation_to_interior_alpha_allowed"],
            name="extrapolation_to_interior_alpha_allowed",
        )
        is not False
        or _exact_boolean(
            applicability["extrapolation_to_multiple_blockers_allowed"],
            name="extrapolation_to_multiple_blockers_allowed",
        )
        is not False
        or _exact_boolean(
            applicability["physical_lateral_geometry_identified"],
            name="physical_lateral_geometry_identified",
        )
        is not False
    ):
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "scientific applicability boundary drifted"
        )
    _string_array(
        applicability["required_conditions"],
        expected=(
            "ALPHA_EXACT_ENDPOINT_ZERO_OR_ONE",
            "DORMANT_UNION_MOVEMENT_EXACT_POSITIVE_ZERO",
            "SINGLE_INCOMING_LINK",
            "CURRENT_NODE_SOLVER_SINGLE_BLOCKER_RESPONSE",
        ),
        name="scientific applicability required conditions",
    )
    return root


def validate_m_core_v02_partial_fifo_sensitivity_configuration_document(
    document: object,
) -> None:
    """Validate one mutable decoded JSON document against the exact schema."""

    _validate_document(document)


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(item) for item in value)
    if type(value) in {str, int, float, bool, type(None)}:
        if type(value) is float and (
            not math.isfinite(value) or (value == 0.0 and math.copysign(1.0, value) < 0.0)
        ):
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "configuration contains an invalid float"
            )
        return value
    raise MCoreV02PartialFIFOSensitivityConfigurationError(
        f"unsupported configuration value type {type(value).__name__}"
    )


def _snapshot_frozen_json_once(value: object, *, name: str) -> object:
    """Detach one exact frozen JSON observation without trusting Mapping APIs."""

    if type(value) is _MAPPING_PROXY_TYPE:
        try:
            items = tuple(value.items())  # type: ignore[union-attr]
        except Exception as exc:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"{name} mapping backing could not be observed safely"
            ) from exc
        result: dict[str, object] = {}
        for index, (key, item) in enumerate(items):
            if type(key) is not str:
                raise MCoreV02PartialFIFOSensitivityConfigurationError(
                    f"{name} key[{index}] must be an exact built-in string"
                )
            if key in result:
                raise MCoreV02PartialFIFOSensitivityConfigurationError(
                    f"{name} contains duplicate keys"
                )
            result[key] = _snapshot_frozen_json_once(item, name=f"{name}.{key}")
        return result
    if type(value) is tuple:
        return [
            _snapshot_frozen_json_once(item, name=f"{name}[{index}]")
            for index, item in enumerate(value)
        ]
    if value is None or type(value) in {str, int, bool}:
        return value
    if type(value) is float:
        if not math.isfinite(value) or (value == 0.0 and math.copysign(1.0, value) < 0.0):
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"{name} contains an invalid float"
            )
        return value
    if isinstance(value, Mapping):
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            f"{name} must not use a dynamic or user-defined mapping"
        )
    raise MCoreV02PartialFIFOSensitivityConfigurationError(
        f"{name} contains unsupported type {type(value).__name__}"
    )


def _validate_bound_configuration_files(document: Mapping[str, Any]) -> None:
    binding = document["identity_binding"]
    source_root = _source_project_root()
    for path_key, expected_path, sha_key, expected_sha in _BOUND_CONFIGURATION_IDENTITIES:
        observed_path = binding[path_key]
        observed_sha = binding[sha_key]
        if type(observed_path) is not str or type(observed_sha) is not str:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "configuration-file binding scalars must be exact strings"
            )
        if observed_path != expected_path or observed_sha != expected_sha:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "configuration-file binding document drifted"
            )
        try:
            resolved = (source_root / expected_path).resolve(strict=True)
        except OSError as exc:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"bound configuration is missing or inaccessible: {expected_path}"
            ) from exc
        if source_root not in resolved.parents:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "bound configuration escaped the project root"
            )
        try:
            raw = resolved.read_bytes()
        except OSError as exc:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"bound configuration cannot be read: {expected_path}"
            ) from exc
        if _sha256(raw) != expected_sha:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                f"bound configuration bytes drifted: {expected_path}"
            )


@dataclass(frozen=True, slots=True)
class MCoreV02PartialFIFOSensitivityConfiguration:
    """Deep-frozen byte identity and exact semantic configuration."""

    path: Path
    sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
        _validate_runtime_identity()
        if type(self) is not MCoreV02PartialFIFOSensitivityConfiguration:
            raise TypeError("configuration must have the exact contract type")
        if type(self.sha256) is not str or not _HEX64.fullmatch(self.sha256):
            raise TypeError("configuration sha256 must be exact lowercase hexadecimal")
        resolved = _resolve_existing_exact_path(self.path, name="configuration path")
        canonical_path = _canonical_configuration_path()
        if resolved != canonical_path:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "configuration path must resolve to the canonical partial-FIFO record"
            )
        try:
            raw = canonical_path.read_bytes()
        except OSError as exc:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "canonical partial-FIFO configuration cannot be read"
            ) from exc
        observed = _sha256(raw)
        if observed != self.sha256 or observed != M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "configuration path, bytes and declared digest disagree"
            )
        decoded = _validate_document(_decode_canonical_json(raw))
        canonical = _deep_freeze(decoded)
        if type(self.document) is not _MAPPING_PROXY_TYPE:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "configuration document is not the typed byte-derived frozen tree"
            )
        try:
            supplied = _snapshot_frozen_json_once(self.document, name="configuration.document")
        except MCoreV02PartialFIFOSensitivityConfigurationError:
            raise
        except Exception as exc:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "configuration document could not be observed safely"
            ) from exc
        supplied_document = _validate_document(supplied)
        if _canonical_bytes(supplied_document) != raw:
            raise MCoreV02PartialFIFOSensitivityConfigurationError(
                "configuration document is not the typed byte-derived frozen tree"
            )
        _validate_bound_configuration_files(canonical)  # type: ignore[arg-type]
        object.__setattr__(self, "path", canonical_path)
        object.__setattr__(self, "document", canonical)

    @property
    def execution_authorized(self) -> bool:
        validate_m_core_v02_partial_fifo_sensitivity_configuration(self)
        return False


def load_m_core_v02_partial_fifo_sensitivity_configuration(
    path: Path = M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_PATH,
) -> MCoreV02PartialFIFOSensitivityConfiguration:
    """Load, hash-check, semantically validate and deeply freeze the contract."""

    _validate_runtime_identity()
    resolved = _resolve_existing_exact_path(path, name="configuration path")
    canonical_path = _canonical_configuration_path()
    if resolved != canonical_path:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration path must resolve to the canonical partial-FIFO record"
        )
    try:
        raw = canonical_path.read_bytes()
    except OSError as exc:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "canonical partial-FIFO configuration cannot be read"
        ) from exc
    digest = _sha256(raw)
    if digest != M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "partial-FIFO sensitivity configuration byte identity drifted"
        )
    document = _validate_document(_decode_canonical_json(raw))
    frozen = _deep_freeze(document)
    if type(frozen) is not _MAPPING_PROXY_TYPE:
        raise RuntimeError("deep-freeze did not produce an immutable root")
    return MCoreV02PartialFIFOSensitivityConfiguration(
        path=canonical_path,
        sha256=digest,
        document=frozen,  # type: ignore[arg-type]
    )


def validate_m_core_v02_partial_fifo_sensitivity_configuration(
    configuration: object,
) -> None:
    """Reconstruct from the canonical source path and compare one public object."""

    _validate_runtime_identity()
    if type(configuration) is not MCoreV02PartialFIFOSensitivityConfiguration:
        raise TypeError("configuration must have the exact companion configuration type")
    canonical = load_m_core_v02_partial_fifo_sensitivity_configuration()
    try:
        MCoreV02PartialFIFOSensitivityConfiguration.__post_init__(configuration)
        supplied = _snapshot_frozen_json_once(
            configuration.document,
            name="configuration.document",
        )
        expected = _snapshot_frozen_json_once(
            canonical.document,
            name="canonical.document",
        )
    except MCoreV02PartialFIFOSensitivityConfigurationError:
        raise
    except Exception as exc:
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration failed independent canonical validation"
        ) from exc
    if (
        type(configuration.path) is not _PATH_TYPE
        or configuration.path != canonical.path
        or type(configuration.sha256) is not str
        or configuration.sha256 != canonical.sha256
        or _canonical_bytes(supplied) != _canonical_bytes(expected)
    ):
        raise MCoreV02PartialFIFOSensitivityConfigurationError(
            "configuration differs from independent canonical reconstruction"
        )


def _structure_id(value: object) -> str:
    if type(value) is not str or value not in RESTRICTION_STRUCTURE_IDS:
        raise MCoreV02PartialFIFOSensitivityConstructionError(
            "structure_id must be one exact frozen identifier"
        )
    return value


def _topology_id(value: object) -> str:
    if type(value) is not str or value not in TOPOLOGY_IDS:
        raise MCoreV02PartialFIFOSensitivityConstructionError(
            "topology_id must be one exact frozen identifier"
        )
    return value


def _expected_float_tensor(structure_id: str) -> NDArray[np.float64]:
    half_units = np.asarray(_EXPECTED_HALF_UNIT_TENSORS[structure_id], dtype=np.float64)
    return half_units / 2.0


def _freeze_float_tensor(values: NDArray[np.float64]) -> NDArray[np.float64]:
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    return np.frombuffer(contiguous.tobytes(order="C"), dtype=np.float64).reshape(contiguous.shape)


def _validated_tensor_observation(
    values: object, *, expected: NDArray[np.float64], name: str
) -> NDArray[np.float64]:
    if type(values) is not np.ndarray:
        raise MCoreV02PartialFIFOSensitivityConstructionError(
            f"{name} must be an exact numpy.ndarray"
        )
    observed = np.asarray(values)
    if observed.dtype != np.dtype(np.float64) or observed.shape != _TENSOR_SHAPE:
        raise MCoreV02PartialFIFOSensitivityConstructionError(
            f"{name} must be exact float64 with shape {_TENSOR_SHAPE}"
        )
    snapshot = np.array(observed, dtype=np.float64, copy=True, order="C")
    if not np.all(np.isfinite(snapshot)):
        raise MCoreV02PartialFIFOSensitivityConstructionError(
            f"{name} must contain only finite values"
        )
    if np.any((snapshot == 0.0) & np.signbit(snapshot)):
        raise MCoreV02PartialFIFOSensitivityConstructionError(
            f"{name} must not contain negative zero"
        )
    if not np.array_equal(snapshot, expected):
        raise MCoreV02PartialFIFOSensitivityConstructionError(
            f"{name} differs from the frozen restriction tensor"
        )
    return _freeze_float_tensor(expected)


@dataclass(frozen=True, slots=True)
class PartialFIFORestrictionStructure:
    """One immutable full-union restriction tensor and its directed lengths."""

    structure_id: str
    scientific_role: str
    branch_to_primary_blocked_fraction_half_units: int
    primary_to_branch_blocked_fraction_half_units: int
    union_tensor: NDArray[np.float64]

    def __post_init__(self) -> None:
        if type(self) is not PartialFIFORestrictionStructure:
            raise TypeError("restriction structure must have the exact contract type")
        structure_id = _structure_id(self.structure_id)
        if (
            type(self.scientific_role) is not str
            or self.scientific_role != _SCIENTIFIC_ROLES[structure_id]
        ):
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "restriction scientific role drifted"
            )
        half_units = (
            self.branch_to_primary_blocked_fraction_half_units,
            self.primary_to_branch_blocked_fraction_half_units,
        )
        if any(type(value) is not int for value in half_units):
            raise TypeError("directed blocked fractions must be exact half-unit integers")
        if half_units != _DIRECTED_HALF_UNITS[structure_id]:
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "directed blocked fractions drifted"
            )
        tensor = _validated_tensor_observation(
            self.union_tensor,
            expected=_expected_float_tensor(structure_id),
            name="union_tensor",
        )
        object.__setattr__(self, "union_tensor", tensor)

    @property
    def branch_to_primary_blocked_fraction(self) -> float:
        return self.branch_to_primary_blocked_fraction_half_units / 2.0

    @property
    def primary_to_branch_blocked_fraction(self) -> float:
        return self.primary_to_branch_blocked_fraction_half_units / 2.0


def _active_tensor(
    union_tensor: NDArray[np.float64], active_indices: tuple[int, int]
) -> NDArray[np.float64]:
    selected = union_tensor[:, active_indices, :, :]
    selected = selected[:, :, active_indices, :]
    return _freeze_float_tensor(selected)


@dataclass(frozen=True, slots=True)
class PartialFIFOEndpointRestriction:
    """One topology projection retaining the shared full-union tensor."""

    topology_id: str
    structure: PartialFIFORestrictionStructure
    active_union_indices: tuple[int, int]
    active_tensor: NDArray[np.float64]

    def __post_init__(self) -> None:
        if type(self) is not PartialFIFOEndpointRestriction:
            raise TypeError("endpoint restriction must have the exact contract type")
        topology_id = _topology_id(self.topology_id)
        if type(self.structure) is not PartialFIFORestrictionStructure:
            raise TypeError("endpoint structure must be exact")
        PartialFIFORestrictionStructure.__post_init__(self.structure)
        expected_indices = _ACTIVE_INDICES[topology_id]
        if (
            type(self.active_union_indices) is not tuple
            or any(type(index) is not int for index in self.active_union_indices)
            or self.active_union_indices != expected_indices
        ):
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "endpoint active-union projection drifted"
            )
        expected = _active_tensor(self.structure.union_tensor, expected_indices)
        if type(self.active_tensor) is not np.ndarray:
            raise TypeError("active_tensor must be an exact numpy.ndarray")
        observed = np.asarray(self.active_tensor)
        if (
            observed.dtype != np.dtype(np.float64)
            or observed.shape != (1, 2, 2, 2)
            or not np.all(np.isfinite(observed))
            or np.any((observed == 0.0) & np.signbit(observed))
            or not np.array_equal(observed, expected)
        ):
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "active restriction tensor drifted"
            )
        object.__setattr__(self, "active_tensor", expected)

    @property
    def structure_id(self) -> str:
        return self.structure.structure_id

    @property
    def union_tensor(self) -> NDArray[np.float64]:
        return self.structure.union_tensor


@dataclass(frozen=True, slots=True)
class MCoreV02PartialFIFOSensitivityCompanion:
    """Complete three-structure, two-topology construction-only companion."""

    configuration: MCoreV02PartialFIFOSensitivityConfiguration
    structures: tuple[PartialFIFORestrictionStructure, ...]
    endpoint_restrictions: tuple[PartialFIFOEndpointRestriction, ...]
    robustness_rule_id: str
    effect_threshold_status: str
    effect_threshold: None
    execution_authorized: bool

    def __post_init__(self) -> None:
        if type(self) is not MCoreV02PartialFIFOSensitivityCompanion:
            raise TypeError("companion must have the exact contract type")
        if type(self.configuration) is not MCoreV02PartialFIFOSensitivityConfiguration:
            raise TypeError("companion configuration must be exact")
        MCoreV02PartialFIFOSensitivityConfiguration.__post_init__(self.configuration)
        if (
            type(self.structures) is not tuple
            or tuple(type(value) for value in self.structures)
            != (PartialFIFORestrictionStructure,) * 3
        ):
            raise TypeError("structures must be an exact three-member tuple")
        for structure in self.structures:
            PartialFIFORestrictionStructure.__post_init__(structure)
        if tuple(value.structure_id for value in self.structures) != RESTRICTION_STRUCTURE_IDS:
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "restriction structure order drifted"
            )
        if (
            type(self.endpoint_restrictions) is not tuple
            or tuple(type(value) for value in self.endpoint_restrictions)
            != (PartialFIFOEndpointRestriction,) * 6
        ):
            raise TypeError("endpoint restrictions must be an exact six-member tuple")
        expected_order = tuple(
            (structure_id, topology_id)
            for structure_id in RESTRICTION_STRUCTURE_IDS
            for topology_id in TOPOLOGY_IDS
        )
        observed_order: list[tuple[str, str]] = []
        for index, endpoint in enumerate(self.endpoint_restrictions):
            PartialFIFOEndpointRestriction.__post_init__(endpoint)
            structure_index = index // 2
            if endpoint.structure is not self.structures[structure_index]:
                raise MCoreV02PartialFIFOSensitivityConstructionError(
                    "OFF/ON endpoints must share the exact structure object"
                )
            observed_order.append((endpoint.structure_id, endpoint.topology_id))
        if tuple(observed_order) != expected_order:
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "endpoint restriction order drifted"
            )
        for index in range(0, 6, 2):
            off = self.endpoint_restrictions[index]
            on = self.endpoint_restrictions[index + 1]
            if off.union_tensor is not on.union_tensor:
                raise MCoreV02PartialFIFOSensitivityConstructionError(
                    "OFF/ON must share the exact full-union tensor"
                )
        if (
            type(self.robustness_rule_id) is not str
            or self.robustness_rule_id != ROBUSTNESS_RULE_ID
        ):
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "robustness rule identity drifted"
            )
        if (
            type(self.effect_threshold_status) is not str
            or self.effect_threshold_status != EFFECT_THRESHOLD_STATUS
            or self.effect_threshold is not None
        ):
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "effect threshold must remain explicitly unfrozen"
            )
        if type(self.execution_authorized) is not bool or self.execution_authorized is not False:
            raise MCoreV02PartialFIFOSensitivityConstructionError(
                "companion must not authorize research execution"
            )


@dataclass(frozen=True, slots=True)
class PartialFIFOSensitivityValidation:
    """Narrow validation receipt; not a scientific or execution receipt."""

    configuration_sha256: str
    structure_ids: tuple[str, str, str]
    off_on_union_tensor_shared: tuple[bool, bool, bool]
    robustness_rule_id: str
    effect_threshold_status: str
    execution_authorized: bool

    def __post_init__(self) -> None:
        if type(self) is not PartialFIFOSensitivityValidation:
            raise TypeError("validation receipt must have the exact contract type")
        if (
            type(self.configuration_sha256) is not str
            or self.configuration_sha256 != M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256
            or type(self.structure_ids) is not tuple
            or self.structure_ids != RESTRICTION_STRUCTURE_IDS
            or any(type(value) is not str for value in self.structure_ids)
            or type(self.off_on_union_tensor_shared) is not tuple
            or self.off_on_union_tensor_shared != (True, True, True)
            or any(type(value) is not bool for value in self.off_on_union_tensor_shared)
            or type(self.robustness_rule_id) is not str
            or self.robustness_rule_id != ROBUSTNESS_RULE_ID
            or type(self.effect_threshold_status) is not str
            or self.effect_threshold_status != EFFECT_THRESHOLD_STATUS
            or type(self.execution_authorized) is not bool
            or self.execution_authorized is not False
        ):
            raise MCoreV02PartialFIFOSensitivityValidationError(
                "validation receipt differs from the exact held contract"
            )


def _construct_structure(structure_id: str) -> PartialFIFORestrictionStructure:
    branch_half, primary_half = _DIRECTED_HALF_UNITS[structure_id]
    return PartialFIFORestrictionStructure(
        structure_id=structure_id,
        scientific_role=_SCIENTIFIC_ROLES[structure_id],
        branch_to_primary_blocked_fraction_half_units=branch_half,
        primary_to_branch_blocked_fraction_half_units=primary_half,
        union_tensor=_freeze_float_tensor(_expected_float_tensor(structure_id)),
    )


def _construct_companion(
    configuration: MCoreV02PartialFIFOSensitivityConfiguration,
) -> MCoreV02PartialFIFOSensitivityCompanion:
    structures = tuple(
        _construct_structure(structure_id) for structure_id in RESTRICTION_STRUCTURE_IDS
    )
    endpoints: list[PartialFIFOEndpointRestriction] = []
    for structure in structures:
        for topology_id in TOPOLOGY_IDS:
            indices = _ACTIVE_INDICES[topology_id]
            endpoints.append(
                PartialFIFOEndpointRestriction(
                    topology_id=topology_id,
                    structure=structure,
                    active_union_indices=indices,
                    active_tensor=_active_tensor(structure.union_tensor, indices),
                )
            )
    return MCoreV02PartialFIFOSensitivityCompanion(
        configuration=configuration,
        structures=structures,
        endpoint_restrictions=tuple(endpoints),
        robustness_rule_id=ROBUSTNESS_RULE_ID,
        effect_threshold_status=EFFECT_THRESHOLD_STATUS,
        effect_threshold=None,
        execution_authorized=False,
    )


def _companion_signature(
    companion: MCoreV02PartialFIFOSensitivityCompanion,
) -> tuple[object, ...]:
    return (
        companion.configuration.sha256,
        tuple(
            (
                structure.structure_id,
                structure.scientific_role,
                structure.branch_to_primary_blocked_fraction_half_units,
                structure.primary_to_branch_blocked_fraction_half_units,
                structure.union_tensor.shape,
                structure.union_tensor.dtype.str,
                structure.union_tensor.tobytes(order="C"),
            )
            for structure in companion.structures
        ),
        tuple(
            (
                endpoint.topology_id,
                endpoint.structure_id,
                endpoint.active_union_indices,
                endpoint.active_tensor.shape,
                endpoint.active_tensor.dtype.str,
                endpoint.active_tensor.tobytes(order="C"),
            )
            for endpoint in companion.endpoint_restrictions
        ),
        companion.robustness_rule_id,
        companion.effect_threshold_status,
        companion.effect_threshold,
        companion.execution_authorized,
    )


def validate_m_core_v02_partial_fifo_sensitivity_companion(
    companion: MCoreV02PartialFIFOSensitivityCompanion,
) -> PartialFIFOSensitivityValidation:
    """Rebuild the complete object independently and compare exact signatures."""

    if type(companion) is not MCoreV02PartialFIFOSensitivityCompanion:
        raise TypeError("companion must have the exact contract type")
    try:
        MCoreV02PartialFIFOSensitivityCompanion.__post_init__(companion)
        validate_m_core_v02_partial_fifo_sensitivity_configuration(companion.configuration)
        canonical = load_m_core_v02_partial_fifo_sensitivity_configuration()
        expected = _construct_companion(canonical)
    except (
        MCoreV02PartialFIFOSensitivityConfigurationError,
        MCoreV02PartialFIFOSensitivityConstructionError,
        TypeError,
        ValueError,
    ) as exc:
        raise MCoreV02PartialFIFOSensitivityValidationError(
            "partial-FIFO companion failed exact runtime validation"
        ) from exc
    if _companion_signature(companion) != _companion_signature(expected):
        raise MCoreV02PartialFIFOSensitivityValidationError(
            "partial-FIFO companion differs from independent reconstruction"
        )
    shared = tuple(
        companion.endpoint_restrictions[index].union_tensor
        is companion.endpoint_restrictions[index + 1].union_tensor
        for index in range(0, 6, 2)
    )
    return PartialFIFOSensitivityValidation(
        configuration_sha256=companion.configuration.sha256,
        structure_ids=RESTRICTION_STRUCTURE_IDS,
        off_on_union_tensor_shared=shared,  # type: ignore[arg-type]
        robustness_rule_id=companion.robustness_rule_id,
        effect_threshold_status=companion.effect_threshold_status,
        execution_authorized=False,
    )


def build_m_core_v02_partial_fifo_sensitivity_companion(
    configuration: MCoreV02PartialFIFOSensitivityConfiguration | None = None,
) -> MCoreV02PartialFIFOSensitivityCompanion:
    """Construct and independently validate the complete held companion."""

    if configuration is None:
        configuration = load_m_core_v02_partial_fifo_sensitivity_configuration()
    if type(configuration) is not MCoreV02PartialFIFOSensitivityConfiguration:
        raise TypeError("configuration must have the exact companion configuration type")
    validate_m_core_v02_partial_fifo_sensitivity_configuration(configuration)
    companion = _construct_companion(configuration)
    validate_m_core_v02_partial_fifo_sensitivity_companion(companion)
    return companion


def get_m_core_v02_partial_fifo_endpoint_restriction(
    companion: MCoreV02PartialFIFOSensitivityCompanion,
    *,
    structure_id: str,
    topology_id: str,
) -> PartialFIFOEndpointRestriction:
    """Select one exact preconstructed endpoint without altering the union tensor."""

    validate_m_core_v02_partial_fifo_sensitivity_companion(companion)
    selected_structure = _structure_id(structure_id)
    selected_topology = _topology_id(topology_id)
    for endpoint in companion.endpoint_restrictions:
        if (
            endpoint.structure_id == selected_structure
            and endpoint.topology_id == selected_topology
        ):
            return endpoint
    raise AssertionError("validated companion lacks a frozen endpoint restriction")


__all__ = [
    "EFFECT_THRESHOLD_STATUS",
    "M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_PATH",
    "M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256",
    "M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_STATUS",
    "MCoreV02PartialFIFOSensitivityCompanion",
    "MCoreV02PartialFIFOSensitivityConfiguration",
    "MCoreV02PartialFIFOSensitivityConfigurationError",
    "MCoreV02PartialFIFOSensitivityConstructionError",
    "MCoreV02PartialFIFOSensitivityValidationError",
    "OUTGOING_LINK_ORDER",
    "PartialFIFOEndpointRestriction",
    "PartialFIFORestrictionStructure",
    "PartialFIFOSensitivityValidation",
    "RESTRICTION_STRUCTURE_IDS",
    "ROBUSTNESS_RULE_ID",
    "TOPOLOGY_IDS",
    "build_m_core_v02_partial_fifo_sensitivity_companion",
    "get_m_core_v02_partial_fifo_endpoint_restriction",
    "load_m_core_v02_partial_fifo_sensitivity_configuration",
    "validate_m_core_v02_partial_fifo_sensitivity_companion",
    "validate_m_core_v02_partial_fifo_sensitivity_configuration",
    "validate_m_core_v02_partial_fifo_sensitivity_configuration_document",
]
