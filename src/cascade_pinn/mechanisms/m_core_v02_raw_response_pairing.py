"""Logical-anchor-preserving raw M-Core v0.2 response pairing.

The module maps retained logical design rows to same-grid canonical traffic
executions, binds successful failure-preserving attempts, and extracts only raw
coordinates and perturbed-minus-reference response numerators.  It never
computes an input denominator or a directional gain.  Structural design N/A
contexts remain explicit metadata and never acquire an execution attempt.

Dependencies point one way from this layer to the public roster, bound
execution, execution-attempt, and output-coordinate APIs.  Formal research
execution remains held.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as phase1_roster
from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound_execution
from cascade_pinn.mechanisms import m_core_v02_execution_attempt as execution_attempt
from cascade_pinn.mechanisms import m_core_v02_output_coordinates as output_coordinates

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_raw_response_pairing.json"
)
M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256 = (
    "3f8f341e13827816c6dd36595a1cd00cbf7423e55a70a8cfab6cfda30dba92c0"
)
M_CORE_V02_RAW_RESPONSE_PAIRING_STATUS = (
    "BOUND_RAW_RESPONSE_PAIRING_SOFTWARE_FIXTURE_CONTRACT_FORMAL_EXECUTION_HELD"
)
BOUND = "BOUND"
RAW_PAIRED_RESPONSE_NORM_NUMERATOR = "RAW_PAIRED_RESPONSE_NORM_NUMERATOR"

GRID_ORDER = ("G0", "G1", "G2", "G3")
STANDARD_GRID_ORDER = ("G0", "G1", "G2")
RESTRICTION_STRUCTURE_ORDER = (
    "PF0_CROSS_FIFO_NONE",
    "PF1_NESTED_TWO_STRIP",
    "PF2_ACTIVE_PAIR_FULL_FIFO",
)
OPERATING_POINT_ORDER = bound_execution.STRICT_SUBCRITICAL_OPERATING_POINT_ORDER
COORDINATE_ORDER = output_coordinates.COORDINATE_ORDER
ACTIVE_SET_ORDER = output_coordinates.ACTIVE_SET_ORDER
HORIZON_ORDER = output_coordinates.HORIZON_ORDER
NORM_ORDER = output_coordinates.NORM_ORDER

RAW_RESPONSE_PAIR_COUNT = 29_394
COORDINATE_RESPONSES_PER_PAIR = 64
BOUND_RAW_COORDINATE_RESPONSE_COUNT = 1_881_216
NORM_MEASUREMENTS_PER_PAIR = 192
RAW_RESPONSE_NORM_MEASUREMENT_ROW_COUNT = 5_643_648
BASE_LOGICAL_ROW_COUNT = 1_272
BASE_STRUCTURAL_NOT_APPLICABLE_COUNT = 216
CONTEXTUAL_STRUCTURAL_NOT_APPLICABLE_COUNT = 5_832
LOGICAL_CONTEXT_MEASUREMENT_ROW_COUNT_INCLUDING_NA = 6_763_392
G3_POSITIVE_ANCHOR_COUNT = 94
G3_ZERO_ALIAS_ANCHOR_COUNT = 4
G3_REFERENCE_SUPPORT_EXECUTION_UNIT_COUNT = 16

_ROSTER_CONFIG_PATH = "configs/mechanisms/m_core_phase1_roster_development_v0.2.json"
_ROSTER_CONFIG_SHA256 = "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220"
_OUTPUT_CONFIG_PATH = "configs/mechanisms/m_core_v02_output_coordinates.json"
_OUTPUT_CONFIG_SHA256 = "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce"
_BOUND_CONFIG_PATH = "configs/mechanisms/m_core_v02_bound_execution.json"
_BOUND_CONFIG_SHA256 = "3bdd8d557b5af015cad0b54ce188a87a46589bd759627771512c27954ad92063"
_ATTEMPT_CONFIG_PATH = "configs/mechanisms/m_core_v02_execution_attempt.json"
_ATTEMPT_CONFIG_SHA256 = "eca399f2148ecb64492c7e13866b0fe4c261001b8eb0be00f63888371a22afd4"
_DEPENDENCY_BINDINGS = (
    (_BOUND_CONFIG_PATH, _BOUND_CONFIG_SHA256),
    (_ATTEMPT_CONFIG_PATH, _ATTEMPT_CONFIG_SHA256),
    (_OUTPUT_CONFIG_PATH, _OUTPUT_CONFIG_SHA256),
    (_ROSTER_CONFIG_PATH, _ROSTER_CONFIG_SHA256),
)

_CAPACITY_ALLOWED_DIFFERENCES = frozenset(
    {
        "direction_id",
        "epsilon_label",
        "epsilon_milli",
        "epsilon",
        "applied_capacity_event_epsilon",
        "event_location_id",
        "recovery_id",
        "event_context_id",
        "roster_execution_unit_id",
        "roster_parent_pair_id",
        "roster_canonical_scenario_id",
        "roster_row_content_sha256",
        "scientific_execution_id",
        "raw_pair_member_role",
        "logical_measurement_anchor_eligible",
        "content_sha256",
    }
)
_INITIAL_ALLOWED_DIFFERENCES = frozenset(
    {
        "direction_id",
        "epsilon_label",
        "epsilon_milli",
        "epsilon",
        "roster_execution_unit_id",
        "roster_parent_pair_id",
        "roster_canonical_scenario_id",
        "roster_row_content_sha256",
        "scientific_execution_id",
        "initial_state_content_sha256",
        "raw_pair_member_role",
        "logical_measurement_anchor_eligible",
        "content_sha256",
    }
)
_ATTEMPT_ENVIRONMENT_EQUAL_FIELDS = (
    "execution_scope",
    "implementation_id",
    "source_snapshot_id",
    "source_archive_sha256",
    "host_role",
    "runtime_stack_id",
    "runtime_stack_sha256",
    "dependency_closure_manifest_sha256",
    "host_identity_receipt_sha256",
    "thread_environment_id",
    "scheduled_repeat_id",
)
_ATTEMPT_INSTANCE_DIFFERENCE_FIELDS = (
    "semantic_sha256",
    "host_completion_receipt_sha256",
    "runtime_receipt_sha256",
    "shard_id",
    "attempt_id",
    "content_sha256",
)

_PATH_TYPE = type(Path())
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")


class MCoreV02RawResponsePairingConfigurationError(ValueError):
    """The byte-bound raw-response pairing configuration drifted."""


class MCoreV02RawResponsePairingValidationError(ValueError):
    """A raw-response plan, bound pair, or measurement drifted."""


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


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if not value or unicodedata.normalize("NFC", value) != value:
        raise ValueError(f"{name} must be non-empty and NFC-normalized")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise ValueError(f"{name} must not contain control characters")
    return value


def _hex64(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        raise TypeError(f"{name} must be an exact lowercase SHA-256 string")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact int")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact bool")
    return value


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCoreV02RawResponsePairingConfigurationError(
                f"duplicate JSON object key: {key!r}"
            )
        result[key] = value
    return result


def _decode_canonical_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02RawResponsePairingConfigurationError(
            "configuration must be BOM-free LF-only UTF-8"
        )
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MCoreV02RawResponsePairingConfigurationError(
            "configuration must be one canonical JSON record with one terminal LF"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02RawResponsePairingConfigurationError(
            "configuration is not valid UTF-8"
        ) from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02RawResponsePairingConfigurationError("configuration is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreV02RawResponsePairingConfigurationError(
            f"configuration contains non-finite number {value}"
        )

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02RawResponsePairingConfigurationError(
            "configuration is not valid JSON"
        ) from exc
    if type(document) is not dict:
        raise MCoreV02RawResponsePairingConfigurationError("configuration root must be an object")
    if _canonical_bytes(document) != raw:
        raise MCoreV02RawResponsePairingConfigurationError(
            "configuration bytes are not canonical JSON"
        )
    return document


def _deep_freeze(value: object, *, name: str) -> object:
    if type(value) in _EXACT_MAPPING_TYPES:
        result: dict[str, object] = {}
        for key, item in tuple(value.items()):  # type: ignore[union-attr]
            if type(key) is not str:
                raise TypeError(f"{name} contains a non-string key")
            result[key] = _deep_freeze(item, name=f"{name}.{key}")
        return MappingProxyType(result)
    if type(value) in (list, tuple):
        return tuple(
            _deep_freeze(item, name=f"{name}[{index}]") for index, item in enumerate(value)
        )
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    raise TypeError(f"{name} contains a non-JSON exact type")


def _thaw(value: object) -> object:
    if type(value) in _EXACT_MAPPING_TYPES:
        return {key: _thaw(item) for key, item in value.items()}  # type: ignore[union-attr]
    if type(value) in (list, tuple):
        return [_thaw(item) for item in value]
    return value


def _canonical_configuration_path() -> Path:
    literal_sha = "3f8f341e13827816c6dd36595a1cd00cbf7423e55a70a8cfab6cfda30dba92c0"
    if M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256 != literal_sha:
        raise MCoreV02RawResponsePairingConfigurationError(
            "runtime raw-pairing configuration digest identity drifted"
        )
    if type(PROJECT_ROOT) is not _PATH_TYPE or (
        type(M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_PATH) is not _PATH_TYPE
    ):
        raise MCoreV02RawResponsePairingConfigurationError(
            "repository or configuration path type drifted"
        )
    try:
        root = Path(__file__).resolve(strict=True).parents[3]
        expected = (
            root / "configs" / "mechanisms" / "m_core_v02_raw_response_pairing.json"
        ).resolve(strict=True)
        declared_root = PROJECT_ROOT.resolve(strict=True)
        declared = M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_PATH.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02RawResponsePairingConfigurationError(
            "canonical raw-pairing path cannot be resolved"
        ) from exc
    if declared_root != root or declared != expected or root not in expected.parents:
        raise MCoreV02RawResponsePairingConfigurationError(
            "canonical raw-pairing path identity drifted"
        )
    return expected


def _validate_dependency_bindings(document: Mapping[str, Any]) -> None:
    dependency = document.get("dependency_binding")
    if type(dependency) is not _MAPPING_PROXY_TYPE:
        raise MCoreV02RawResponsePairingConfigurationError(
            "dependency_binding must be exact frozen mappingproxy evidence"
        )
    expected_document_bindings = {
        "bound_execution_config_path": _BOUND_CONFIG_PATH,
        "bound_execution_config_sha256": _BOUND_CONFIG_SHA256,
        "execution_attempt_config_path": _ATTEMPT_CONFIG_PATH,
        "execution_attempt_config_sha256": _ATTEMPT_CONFIG_SHA256,
        "output_coordinates_config_path": _OUTPUT_CONFIG_PATH,
        "output_coordinates_config_sha256": _OUTPUT_CONFIG_SHA256,
        "phase1_roster_config_path": _ROSTER_CONFIG_PATH,
        "phase1_roster_config_sha256": _ROSTER_CONFIG_SHA256,
    }
    if dict(dependency) != expected_document_bindings:
        raise MCoreV02RawResponsePairingConfigurationError("declared dependency identities drifted")
    for relative_path, expected_sha in _DEPENDENCY_BINDINGS:
        try:
            candidate = (PROJECT_ROOT / relative_path).resolve(strict=True)
            if PROJECT_ROOT.resolve(strict=True) not in candidate.parents:
                raise MCoreV02RawResponsePairingConfigurationError(
                    "dependency path escapes the repository"
                )
            observed_sha = _sha256(candidate.read_bytes())
        except OSError as exc:
            raise MCoreV02RawResponsePairingConfigurationError(
                f"dependency path cannot be read: {relative_path!r}"
            ) from exc
        if observed_sha != expected_sha:
            raise MCoreV02RawResponsePairingConfigurationError(
                f"dependency byte identity drifted for {relative_path!r}"
            )
    if (
        bound_execution.M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256 != _BOUND_CONFIG_SHA256
        or execution_attempt.M_CORE_V02_EXECUTION_ATTEMPT_CONFIG_SHA256 != _ATTEMPT_CONFIG_SHA256
        or output_coordinates.M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256 != _OUTPUT_CONFIG_SHA256
        or phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256 != _ROSTER_CONFIG_SHA256
    ):
        raise MCoreV02RawResponsePairingConfigurationError(
            "dependency runtime digest identity drifted"
        )
    bound_execution.load_m_core_v02_bound_execution_contract()
    execution_attempt.load_m_core_v02_execution_attempt_contract()
    output_coordinates.load_m_core_v02_coordinate_contract()
    phase1_roster.load_m_core_phase1_roster_v02_configuration()


def _validate_config_document(document: object) -> Mapping[str, Any]:
    if type(document) is not _MAPPING_PROXY_TYPE:
        raise MCoreV02RawResponsePairingConfigurationError(
            "configuration document must be exact mappingproxy evidence"
        )
    frozen = _deep_freeze(document, name="configuration")
    if _sha256(_canonical_bytes(_thaw(frozen))) != (M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256):
        raise MCoreV02RawResponsePairingConfigurationError(
            "configuration content drifted from its byte identity"
        )
    if (
        frozen.get("status") != M_CORE_V02_RAW_RESPONSE_PAIRING_STATUS
        or frozen.get("execution_authorized") is not False
        or tuple(frozen["axes"]["solver_grid_order"]) != GRID_ORDER
        or tuple(frozen["axes"]["restriction_structure_order"]) != RESTRICTION_STRUCTURE_ORDER
        or tuple(frozen["axes"]["strict_subcritical_operating_point_order"])
        != OPERATING_POINT_ORDER
        or tuple(frozen["axes"]["coordinate_order"]) != COORDINATE_ORDER
        or tuple(frozen["axes"]["active_set_order"]) != ACTIVE_SET_ORDER
        or tuple(frozen["axes"]["horizon_order"]) != HORIZON_ORDER
        or tuple(frozen["axes"]["norm_order"]) != NORM_ORDER
    ):
        raise MCoreV02RawResponsePairingConfigurationError(
            "status, authorization, or frozen axes drifted"
        )
    expected_counts = {
        "base_logical_design_rows": BASE_LOGICAL_ROW_COUNT,
        "base_structural_not_applicable_rows": BASE_STRUCTURAL_NOT_APPLICABLE_COUNT,
        "contextual_structural_not_applicable": CONTEXTUAL_STRUCTURAL_NOT_APPLICABLE_COUNT,
        "coordinate_response_objects": BOUND_RAW_COORDINATE_RESPONSE_COUNT,
        "coordinate_responses_per_raw_pair": COORDINATE_RESPONSES_PER_PAIR,
        "g3_hash_selected_positive_anchors": G3_POSITIVE_ANCHOR_COUNT,
        "g3_logical_zero_alias_anchors": G3_ZERO_ALIAS_ANCHOR_COUNT,
        "g3_reference_support_execution_units": G3_REFERENCE_SUPPORT_EXECUTION_UNIT_COUNT,
        "logical_context_measurement_rows_including_structural_not_applicable": (
            LOGICAL_CONTEXT_MEASUREMENT_ROW_COUNT_INCLUDING_NA
        ),
        "norm_measurement_rows": RAW_RESPONSE_NORM_MEASUREMENT_ROW_COUNT,
        "norm_measurements_per_raw_pair": NORM_MEASUREMENTS_PER_PAIR,
        "raw_response_pairs": RAW_RESPONSE_PAIR_COUNT,
        "standard_grid_count": len(STANDARD_GRID_ORDER),
    }
    if dict(frozen["counts"]) != expected_counts:
        raise MCoreV02RawResponsePairingConfigurationError("frozen count closure drifted")
    if dict(frozen["within_pair_attempt_environment_equality"]) != {
        "allowed_instance_differences": _ATTEMPT_INSTANCE_DIFFERENCE_FIELDS,
        "required_equal_fields": _ATTEMPT_ENVIRONMENT_EQUAL_FIELDS,
    }:
        raise MCoreV02RawResponsePairingConfigurationError(
            "within-pair attempt environment equality policy drifted"
        )
    _validate_dependency_bindings(frozen)
    return frozen  # type: ignore[return-value]


@dataclass(frozen=True, slots=True)
class MCoreV02RawResponsePairingContract:
    path: Path
    sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
        canonical = _canonical_configuration_path()
        if type(self.path) is not _PATH_TYPE or self.path.resolve(strict=True) != canonical:
            raise MCoreV02RawResponsePairingConfigurationError(
                "contract path is not the canonical repository path"
            )
        if (
            _hex64(self.sha256, name="contract.sha256")
            != M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256
        ):
            raise MCoreV02RawResponsePairingConfigurationError("contract SHA-256 drifted")
        frozen = _validate_config_document(self.document)
        object.__setattr__(self, "path", canonical)
        object.__setattr__(self, "document", frozen)


def load_m_core_v02_raw_response_pairing_contract(
    path: Path = M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_PATH,
) -> MCoreV02RawResponsePairingContract:
    canonical = _canonical_configuration_path()
    if type(path) is not _PATH_TYPE:
        raise TypeError("path must be an exact platform Path")
    try:
        supplied = path.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02RawResponsePairingConfigurationError(
            "raw-pairing configuration path cannot be resolved"
        ) from exc
    if supplied != canonical:
        raise MCoreV02RawResponsePairingConfigurationError(
            "only the canonical raw-pairing configuration path is accepted"
        )
    raw = canonical.read_bytes()
    digest = _sha256(raw)
    if digest != M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256:
        raise MCoreV02RawResponsePairingConfigurationError(
            "raw-pairing configuration byte identity drifted"
        )
    frozen = _deep_freeze(_decode_canonical_json(raw), name="configuration")
    if type(frozen) is not _MAPPING_PROXY_TYPE:
        raise AssertionError("JSON object did not freeze to mappingproxy")
    return MCoreV02RawResponsePairingContract(canonical, digest, frozen)


def validate_m_core_v02_raw_response_pairing_contract(contract: object) -> None:
    if type(contract) is not MCoreV02RawResponsePairingContract:
        raise TypeError("contract must be exact MCoreV02RawResponsePairingContract")
    MCoreV02RawResponsePairingContract.__post_init__(contract)


def _plan_payload(plan: RawResponsePairPlan) -> dict[str, object]:
    return {
        field.name: (
            float(getattr(plan, field.name)).hex()
            if field.name == "epsilon"
            else getattr(plan, field.name)
        )
        for field in fields(RawResponsePairPlan)
        if field.name != "semantic_sha256"
    }


@dataclass(frozen=True, slots=True)
class RawResponsePairPlan:
    configuration_sha256: str
    pairing_id: str
    logical_scenario_id: str
    logical_row_content_sha256: str
    logical_parent_pair_id: str
    logical_retained_state: str
    classification_reason: str
    topology_id: str
    perturbation_family: str
    base_state_id: str
    anchor_id: str
    logical_direction_id: str
    logical_event_location_id: str
    logical_recovery_id: str
    event_context_id: str
    epsilon_label: str
    epsilon_milli: int
    epsilon: float
    context_capacity_epsilon_label: str
    context_capacity_epsilon_milli: int
    solver_grid_id: str
    restriction_structure_id: str
    operating_point_id: str
    reference_canonical_scenario_id: str
    reference_execution_unit_id: str
    reference_execution_row_content_sha256: str
    reference_raw_pair_member_role: str
    perturbed_canonical_scenario_id: str
    perturbed_execution_unit_id: str
    perturbed_execution_row_content_sha256: str
    perturbed_raw_pair_member_role: str
    logical_alias_of_canonical_scenario_id: str | None
    zero_alias: bool
    logical_measurement_anchor_eligible: bool
    execution_authorized: bool
    semantic_sha256: str

    def __post_init__(self) -> None:
        if (
            _hex64(self.configuration_sha256, name="plan.configuration_sha256")
            != M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256
        ):
            raise MCoreV02RawResponsePairingValidationError("plan configuration SHA-256 drifted")
        for name in (
            "pairing_id",
            "logical_scenario_id",
            "logical_parent_pair_id",
            "logical_retained_state",
            "classification_reason",
            "topology_id",
            "perturbation_family",
            "base_state_id",
            "anchor_id",
            "logical_direction_id",
            "logical_event_location_id",
            "logical_recovery_id",
            "event_context_id",
            "epsilon_label",
            "context_capacity_epsilon_label",
            "solver_grid_id",
            "restriction_structure_id",
            "operating_point_id",
            "reference_canonical_scenario_id",
            "reference_execution_unit_id",
            "reference_raw_pair_member_role",
            "perturbed_canonical_scenario_id",
            "perturbed_execution_unit_id",
            "perturbed_raw_pair_member_role",
        ):
            _identifier(getattr(self, name), name=f"plan.{name}")
        for name in (
            "logical_row_content_sha256",
            "reference_execution_row_content_sha256",
            "perturbed_execution_row_content_sha256",
            "semantic_sha256",
        ):
            _hex64(getattr(self, name), name=f"plan.{name}")
        if self.topology_id not in output_coordinates.TOPOLOGY_ORDER:
            raise ValueError("plan topology is not one matched topology")
        if self.perturbation_family not in {
            "MOVEMENT_CAPACITY_LOSS",
            "INITIAL_STATE_PERTURBATION",
        }:
            raise ValueError("plan perturbation family drifted")
        if self.solver_grid_id not in GRID_ORDER:
            raise ValueError("plan solver grid drifted")
        if self.restriction_structure_id not in RESTRICTION_STRUCTURE_ORDER:
            raise ValueError("plan restriction structure drifted")
        if self.operating_point_id not in OPERATING_POINT_ORDER:
            raise ValueError("plan operating point must be strict-subcritical U60/U80/U90")
        epsilon_milli = _exact_int(self.epsilon_milli, name="plan.epsilon_milli")
        if (
            type(self.epsilon) is not float
            or not math.isfinite(self.epsilon)
            or self.epsilon < 0.0
            or self.epsilon > 1.0
            or self.epsilon.hex() != (epsilon_milli / 1000.0).hex()
            or self.epsilon_label != f"{epsilon_milli / 1000.0:.3f}"
        ):
            raise ValueError("plan epsilon label, milli, and binary64 value disagree")
        context_milli = _exact_int(
            self.context_capacity_epsilon_milli,
            name="plan.context_capacity_epsilon_milli",
        )
        if self.context_capacity_epsilon_label != f"{context_milli / 1000.0:.3f}":
            raise ValueError("context capacity epsilon label and milli disagree")
        zero_alias = _exact_bool(self.zero_alias, name="plan.zero_alias")
        anchor_eligible = _exact_bool(
            self.logical_measurement_anchor_eligible,
            name="plan.logical_measurement_anchor_eligible",
        )
        if anchor_eligible is not True or self.execution_authorized is not False:
            raise MCoreV02RawResponsePairingValidationError(
                "raw pair plan must be a held logical-measurement anchor"
            )
        if self.perturbed_raw_pair_member_role != "REFERENCE_OR_PERTURBED":
            raise MCoreV02RawResponsePairingValidationError(
                "perturbed execution must be REFERENCE_OR_PERTURBED"
            )
        if self.reference_raw_pair_member_role not in {
            "REFERENCE_OR_PERTURBED",
            "REFERENCE_ONLY",
        }:
            raise MCoreV02RawResponsePairingValidationError(
                "reference execution has an ineligible raw-pair role"
            )
        expected_reference = _reference_canonical_scenario_id_from_plan(self)
        if self.reference_canonical_scenario_id != expected_reference:
            raise MCoreV02RawResponsePairingValidationError(
                "family-specific canonical reference identity drifted"
            )
        if self.reference_execution_unit_id != (
            f"EXECUTION::{self.solver_grid_id}::{self.reference_canonical_scenario_id}"
        ) or self.perturbed_execution_unit_id != (
            f"EXECUTION::{self.solver_grid_id}::{self.perturbed_canonical_scenario_id}"
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "plan reference or perturbed execution grid binding drifted"
            )
        if zero_alias:
            if (
                epsilon_milli != 0
                or self.logical_retained_state != "DEGENERATE"
                or self.logical_alias_of_canonical_scenario_id
                != self.perturbed_canonical_scenario_id
                or self.reference_canonical_scenario_id != self.perturbed_canonical_scenario_id
                or self.reference_execution_unit_id != self.perturbed_execution_unit_id
                or self.reference_execution_row_content_sha256
                != self.perturbed_execution_row_content_sha256
                or self.reference_raw_pair_member_role != self.perturbed_raw_pair_member_role
            ):
                raise MCoreV02RawResponsePairingValidationError(
                    "zero alias lost its logical anchor or identical canonical execution"
                )
        elif (
            epsilon_milli <= 0
            or self.logical_retained_state != "UNRESOLVED"
            or self.logical_alias_of_canonical_scenario_id is not None
            or self.reference_execution_unit_id == self.perturbed_execution_unit_id
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "positive-dose plan became an alias or self-pair"
            )
        if self.solver_grid_id != "G3" and self.reference_raw_pair_member_role != (
            "REFERENCE_OR_PERTURBED"
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "REFERENCE_ONLY support is confined to same-grid G3 references"
            )
        expected_pairing_id = (
            f"RAW_PAIR::{self.logical_scenario_id}::GRID::{self.solver_grid_id}::"
            f"RESTRICTION::{self.restriction_structure_id}::OPERATING::{self.operating_point_id}"
        )
        if self.pairing_id != expected_pairing_id:
            raise MCoreV02RawResponsePairingValidationError("pairing_id drifted")
        if self.semantic_sha256 != _sha256(_canonical_bytes(_plan_payload(self))):
            raise MCoreV02RawResponsePairingValidationError("plan semantic digest drifted")


def _reference_canonical_scenario_id_from_fields(
    *,
    perturbation_family: str,
    topology_id: str,
    base_state_id: str,
    event_context_id: str,
) -> str:
    if perturbation_family == "MOVEMENT_CAPACITY_LOSS":
        return f"CANONICAL::EVENT::ZERO::{topology_id}::{base_state_id}"
    if perturbation_family == "INITIAL_STATE_PERTURBATION":
        return f"CANONICAL::INITIAL::ZERO::{topology_id}::{base_state_id}::{event_context_id}"
    raise ValueError("unknown perturbation family")


def _reference_canonical_scenario_id_from_plan(plan: RawResponsePairPlan) -> str:
    return _reference_canonical_scenario_id_from_fields(
        perturbation_family=plan.perturbation_family,
        topology_id=plan.topology_id,
        base_state_id=plan.base_state_id,
        event_context_id=plan.event_context_id,
    )


def _structural_na_payload(item: ContextualStructuralNotApplicable) -> dict[str, object]:
    return {
        field.name: getattr(item, field.name)
        for field in fields(ContextualStructuralNotApplicable)
        if field.name != "semantic_sha256"
    }


@dataclass(frozen=True, slots=True)
class ContextualStructuralNotApplicable:
    configuration_sha256: str
    context_id: str
    logical_scenario_id: str
    logical_row_content_sha256: str
    logical_parent_pair_id: str
    classification_reason: str
    topology_id: str
    perturbation_family: str
    base_state_id: str
    anchor_id: str
    logical_direction_id: str
    logical_event_location_id: str
    logical_recovery_id: str
    event_context_id: str
    epsilon_label: str
    epsilon_milli: int
    context_capacity_epsilon_label: str
    context_capacity_epsilon_milli: int
    solver_grid_id: str
    restriction_structure_id: str
    operating_point_id: str
    measurement_definition_count: int
    attempt_required: bool
    execution_authorized: bool
    semantic_sha256: str

    def __post_init__(self) -> None:
        if self.configuration_sha256 != M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256:
            raise MCoreV02RawResponsePairingValidationError(
                "structural N/A configuration digest drifted"
            )
        for name in (
            "context_id",
            "logical_scenario_id",
            "logical_parent_pair_id",
            "classification_reason",
            "topology_id",
            "perturbation_family",
            "base_state_id",
            "anchor_id",
            "logical_direction_id",
            "logical_event_location_id",
            "logical_recovery_id",
            "event_context_id",
            "epsilon_label",
            "context_capacity_epsilon_label",
            "solver_grid_id",
            "restriction_structure_id",
            "operating_point_id",
        ):
            _identifier(getattr(self, name), name=f"structural_na.{name}")
        _hex64(self.logical_row_content_sha256, name="structural_na.logical_row_content_sha256")
        _hex64(self.semantic_sha256, name="structural_na.semantic_sha256")
        if (
            self.perturbation_family != "MOVEMENT_CAPACITY_LOSS"
            or self.solver_grid_id not in STANDARD_GRID_ORDER
            or self.restriction_structure_id not in RESTRICTION_STRUCTURE_ORDER
            or self.operating_point_id not in OPERATING_POINT_ORDER
            or _exact_int(self.epsilon_milli, name="structural_na.epsilon_milli") <= 0
            or self.epsilon_label != f"{self.epsilon_milli / 1000.0:.3f}"
            or _exact_int(
                self.context_capacity_epsilon_milli,
                name="structural_na.context_capacity_epsilon_milli",
            )
            != self.epsilon_milli
            or self.context_capacity_epsilon_label != self.epsilon_label
            or self.classification_reason != "POSITIVE_EPSILON_ON_ZERO_BASELINE_MOVEMENT"
            or _exact_int(
                self.measurement_definition_count,
                name="structural_na.measurement_definition_count",
            )
            != NORM_MEASUREMENTS_PER_PAIR
            or self.attempt_required is not False
            or self.execution_authorized is not False
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "structural N/A acquired an execution or left its frozen context"
            )
        expected_id = (
            f"STRUCTURAL_NA::{self.logical_scenario_id}::GRID::{self.solver_grid_id}::"
            f"RESTRICTION::{self.restriction_structure_id}::OPERATING::{self.operating_point_id}"
        )
        if self.context_id != expected_id:
            raise MCoreV02RawResponsePairingValidationError("structural N/A context id drifted")
        if self.semantic_sha256 != _sha256(_canonical_bytes(_structural_na_payload(self))):
            raise MCoreV02RawResponsePairingValidationError(
                "structural N/A semantic digest drifted"
            )


def _catalog_payload(catalog: MCoreV02RawResponsePairingCatalog) -> dict[str, object]:
    return {
        "configuration_sha256": catalog.contract.sha256,
        "raw_pair_plan_semantic_sha256": [item.semantic_sha256 for item in catalog.raw_pair_plans],
        "structural_na_semantic_sha256": [
            item.semantic_sha256 for item in catalog.structural_not_applicable_contexts
        ],
        "measurement_definition_row_sha256": list(catalog.measurement_definition_row_sha256),
    }


@dataclass(frozen=True, slots=True)
class MCoreV02RawResponsePairingCatalog:
    contract: MCoreV02RawResponsePairingContract
    raw_pair_plans: tuple[RawResponsePairPlan, ...]
    structural_not_applicable_contexts: tuple[ContextualStructuralNotApplicable, ...]
    measurement_definition_ids: tuple[str, ...]
    measurement_definition_row_sha256: tuple[str, ...]
    semantic_sha256: str

    def __post_init__(self) -> None:
        validate_m_core_v02_raw_response_pairing_contract(self.contract)
        if type(self.raw_pair_plans) is not tuple or len(self.raw_pair_plans) != (
            RAW_RESPONSE_PAIR_COUNT
        ):
            raise MCoreV02RawResponsePairingValidationError("raw-pair plan count drifted")
        if (
            type(self.structural_not_applicable_contexts) is not tuple
            or len(self.structural_not_applicable_contexts)
            != CONTEXTUAL_STRUCTURAL_NOT_APPLICABLE_COUNT
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "contextual structural N/A count drifted"
            )
        if (
            type(self.measurement_definition_ids) is not tuple
            or len(self.measurement_definition_ids) != NORM_MEASUREMENTS_PER_PAIR
            or type(self.measurement_definition_row_sha256) is not tuple
            or len(self.measurement_definition_row_sha256) != NORM_MEASUREMENTS_PER_PAIR
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "192-measurement definition identity drifted"
            )
        if len(set(self.measurement_definition_ids)) != NORM_MEASUREMENTS_PER_PAIR:
            raise MCoreV02RawResponsePairingValidationError(
                "measurement definition ids are not unique"
            )
        for item in self.raw_pair_plans:
            if type(item) is not RawResponsePairPlan:
                raise TypeError("catalog raw-pair plan must be exact")
        for item in self.structural_not_applicable_contexts:
            if type(item) is not ContextualStructuralNotApplicable:
                raise TypeError("catalog structural N/A must be exact")
        if len({item.pairing_id for item in self.raw_pair_plans}) != len(
            self.raw_pair_plans
        ) or len({item.context_id for item in self.structural_not_applicable_contexts}) != len(
            self.structural_not_applicable_contexts
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "catalog pairing or structural-context ids are not unique"
            )
        for identifier, digest in zip(
            self.measurement_definition_ids,
            self.measurement_definition_row_sha256,
            strict=True,
        ):
            _identifier(identifier, name="measurement_definition_id")
            _hex64(digest, name="measurement_definition_row_sha256")
        if self.semantic_sha256 != _sha256(_canonical_bytes(_catalog_payload(self))):
            raise MCoreV02RawResponsePairingValidationError("catalog semantic digest drifted")


@dataclass(frozen=True, slots=True)
class ValidatedMCoreV02RawResponsePairingSession:
    """Immutable O(1)-lookup receipt for one fully validated catalog boundary."""

    catalog: MCoreV02RawResponsePairingCatalog
    plan_by_pairing_id: Mapping[str, RawResponsePairPlan]
    structural_na_by_context_id: Mapping[str, ContextualStructuralNotApplicable]
    measurement_definition_by_id: Mapping[str, str]
    roster_universe_sha256: str
    validation_receipt_sha256: str
    _validation_seal: object

    def __post_init__(self) -> None:
        if type(self.catalog) is not MCoreV02RawResponsePairingCatalog:
            raise TypeError("session catalog must be exact")
        for name in (
            "plan_by_pairing_id",
            "structural_na_by_context_id",
            "measurement_definition_by_id",
        ):
            if type(getattr(self, name)) is not _MAPPING_PROXY_TYPE:
                raise TypeError(f"session {name} must be an exact mappingproxy")
        if tuple(self.plan_by_pairing_id) != tuple(
            item.pairing_id for item in self.catalog.raw_pair_plans
        ) or any(
            self.plan_by_pairing_id[item.pairing_id] is not item
            for item in self.catalog.raw_pair_plans
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "session plan index does not exactly index the validated catalog"
            )
        if tuple(self.structural_na_by_context_id) != tuple(
            item.context_id for item in self.catalog.structural_not_applicable_contexts
        ) or any(
            self.structural_na_by_context_id[item.context_id] is not item
            for item in self.catalog.structural_not_applicable_contexts
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "session structural N/A index does not exactly index the catalog"
            )
        if tuple(self.measurement_definition_by_id) != (
            self.catalog.measurement_definition_ids
        ) or tuple(self.measurement_definition_by_id.values()) != (
            self.catalog.measurement_definition_row_sha256
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "session measurement-definition index drifted"
            )
        roster_sha = _hex64(
            self.roster_universe_sha256,
            name="session.roster_universe_sha256",
        )
        expected_receipt = _sha256(
            _canonical_bytes(
                {
                    "catalog_semantic_sha256": self.catalog.semantic_sha256,
                    "roster_universe_sha256": roster_sha,
                    "pair_count": len(self.plan_by_pairing_id),
                    "structural_na_count": len(self.structural_na_by_context_id),
                    "measurement_definition_count": len(self.measurement_definition_by_id),
                }
            )
        )
        if self.validation_receipt_sha256 != expected_receipt:
            raise MCoreV02RawResponsePairingValidationError(
                "validated-session receipt digest drifted"
            )
        if self._validation_seal is not _VALIDATED_SESSION_SEAL:
            raise MCoreV02RawResponsePairingValidationError(
                "validated-session construction seal is absent"
            )


def _row_sha256(row: Mapping[str, Any], *, name: str) -> str:
    digest = _hex64(row.get("row_content_sha256"), name=f"{name}.row_content_sha256")
    payload = dict(row)
    del payload["row_content_sha256"]
    if digest != _sha256(_canonical_bytes(payload)):
        raise MCoreV02RawResponsePairingValidationError(f"{name} row content digest is not fresh")
    return digest


def _make_raw_pair_plan(
    logical: Mapping[str, Any],
    reference: Mapping[str, Any],
    perturbed: Mapping[str, Any],
    *,
    solver_grid_id: str,
    restriction_structure_id: str,
    operating_point_id: str,
) -> RawResponsePairPlan:
    family = str(logical["perturbation_family"])
    anchor_id = str(
        logical["event_location_id"]
        if family == "MOVEMENT_CAPACITY_LOSS"
        else logical["direction_id"]
    )
    zero_alias = logical["retained_state"] == "DEGENERATE"
    fields_by_name: dict[str, object] = {
        "configuration_sha256": M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256,
        "pairing_id": (
            f"RAW_PAIR::{logical['scenario_id']}::GRID::{solver_grid_id}::"
            f"RESTRICTION::{restriction_structure_id}::OPERATING::{operating_point_id}"
        ),
        "logical_scenario_id": logical["scenario_id"],
        "logical_row_content_sha256": _hex64(
            logical["row_content_sha256"], name="logical.row_content_sha256"
        ),
        "logical_parent_pair_id": logical["parent_pair_id"],
        "logical_retained_state": logical["retained_state"],
        "classification_reason": logical["classification_reason"],
        "topology_id": logical["topology_id"],
        "perturbation_family": family,
        "base_state_id": logical["base_state_id"],
        "anchor_id": anchor_id,
        "logical_direction_id": logical["direction_id"],
        "logical_event_location_id": logical["event_location_id"],
        "logical_recovery_id": logical["recovery_id"],
        "event_context_id": logical["event_context_id"],
        "epsilon_label": logical["epsilon"],
        "epsilon_milli": logical["epsilon_milli"],
        "epsilon": float(logical["epsilon_milli"]) / 1000.0,
        "context_capacity_epsilon_label": logical["context_capacity_epsilon"],
        "context_capacity_epsilon_milli": logical["context_capacity_epsilon_milli"],
        "solver_grid_id": solver_grid_id,
        "restriction_structure_id": restriction_structure_id,
        "operating_point_id": operating_point_id,
        "reference_canonical_scenario_id": reference["canonical_scenario_id"],
        "reference_execution_unit_id": reference["execution_unit_id"],
        "reference_execution_row_content_sha256": _hex64(
            reference["row_content_sha256"],
            name="reference_execution.row_content_sha256",
        ),
        "reference_raw_pair_member_role": (
            "REFERENCE_ONLY"
            if reference["planned_grid_role"] == "G3_REFERENCE_SUPPORT"
            else "REFERENCE_OR_PERTURBED"
        ),
        "perturbed_canonical_scenario_id": perturbed["canonical_scenario_id"],
        "perturbed_execution_unit_id": perturbed["execution_unit_id"],
        "perturbed_execution_row_content_sha256": _hex64(
            perturbed["row_content_sha256"],
            name="perturbed_execution.row_content_sha256",
        ),
        "perturbed_raw_pair_member_role": "REFERENCE_OR_PERTURBED",
        "logical_alias_of_canonical_scenario_id": logical["alias_of_canonical_scenario_id"],
        "zero_alias": zero_alias,
        "logical_measurement_anchor_eligible": True,
        "execution_authorized": False,
    }
    semantic_sha256 = _sha256(
        _canonical_bytes(
            {
                key: value.hex() if key == "epsilon" else value
                for key, value in fields_by_name.items()
            }
        )
    )
    return RawResponsePairPlan(**fields_by_name, semantic_sha256=semantic_sha256)  # type: ignore[arg-type]


def _make_structural_na_context(
    logical: Mapping[str, Any],
    *,
    solver_grid_id: str,
    restriction_structure_id: str,
    operating_point_id: str,
) -> ContextualStructuralNotApplicable:
    fields_by_name: dict[str, object] = {
        "configuration_sha256": M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256,
        "context_id": (
            f"STRUCTURAL_NA::{logical['scenario_id']}::GRID::{solver_grid_id}::"
            f"RESTRICTION::{restriction_structure_id}::OPERATING::{operating_point_id}"
        ),
        "logical_scenario_id": logical["scenario_id"],
        "logical_row_content_sha256": _hex64(
            logical["row_content_sha256"],
            name="logical_structural_na.row_content_sha256",
        ),
        "logical_parent_pair_id": logical["parent_pair_id"],
        "classification_reason": logical["classification_reason"],
        "topology_id": logical["topology_id"],
        "perturbation_family": logical["perturbation_family"],
        "base_state_id": logical["base_state_id"],
        "anchor_id": logical["event_location_id"],
        "logical_direction_id": logical["direction_id"],
        "logical_event_location_id": logical["event_location_id"],
        "logical_recovery_id": logical["recovery_id"],
        "event_context_id": logical["event_context_id"],
        "epsilon_label": logical["epsilon"],
        "epsilon_milli": logical["epsilon_milli"],
        "context_capacity_epsilon_label": logical["context_capacity_epsilon"],
        "context_capacity_epsilon_milli": logical["context_capacity_epsilon_milli"],
        "solver_grid_id": solver_grid_id,
        "restriction_structure_id": restriction_structure_id,
        "operating_point_id": operating_point_id,
        "measurement_definition_count": NORM_MEASUREMENTS_PER_PAIR,
        "attempt_required": False,
        "execution_authorized": False,
    }
    semantic_sha256 = _sha256(_canonical_bytes(fields_by_name))
    return ContextualStructuralNotApplicable(  # type: ignore[arg-type]
        **fields_by_name,
        semantic_sha256=semantic_sha256,
    )


def _roster_universe_sha256(
    artifacts: Mapping[str, list[dict[str, Any]]],
) -> str:
    artifact_names = (
        "logical_rows.jsonl",
        "canonical_scenarios.jsonl",
        "execution_rows.jsonl",
        "measurement_definitions.jsonl",
        "primary_template.jsonl",
    )
    payload: dict[str, list[str]] = {}
    for artifact_name in artifact_names:
        rows = artifacts[artifact_name]
        payload[artifact_name] = [
            _row_sha256(row, name=f"live_roster.{artifact_name}") for row in rows
        ]
    return _sha256(_canonical_bytes(payload))


def _reconstruct_m_core_v02_raw_response_pairing_catalog_trusted() -> (
    MCoreV02RawResponsePairingCatalog
):
    """Rebuild the ordered universe directly from byte-bound upstream evidence."""

    global _TRUSTED_ROSTER_UNIVERSE_SHA256
    contract = load_m_core_v02_raw_response_pairing_contract()
    _roster_contract, artifacts = phase1_roster.construct_m_core_phase1_roster_v02()
    observed_roster_universe_sha256 = _roster_universe_sha256(artifacts)
    if _TRUSTED_ROSTER_UNIVERSE_SHA256 is None:
        _TRUSTED_ROSTER_UNIVERSE_SHA256 = observed_roster_universe_sha256
    elif _TRUSTED_ROSTER_UNIVERSE_SHA256 != observed_roster_universe_sha256:
        raise MCoreV02RawResponsePairingValidationError(
            "live roster universe drifted after the trusted catalog was reconstructed"
        )
    logical_rows = artifacts["logical_rows.jsonl"]
    execution_rows = artifacts["execution_rows.jsonl"]
    definitions = artifacts["measurement_definitions.jsonl"]
    if len(logical_rows) != BASE_LOGICAL_ROW_COUNT:
        raise MCoreV02RawResponsePairingValidationError("logical roster count drifted")
    execution_by_grid_and_canonical: dict[tuple[str, str], Mapping[str, Any]] = {}
    for row in execution_rows:
        _row_sha256(row, name="execution")
        if row["planned_grid_role"] == "LEGACY_G0_ONLY":
            continue
        key = (row["solver_grid_id"], row["canonical_scenario_id"])
        if key in execution_by_grid_and_canonical:
            raise MCoreV02RawResponsePairingValidationError(
                "duplicate non-legacy execution grid/canonical identity"
            )
        execution_by_grid_and_canonical[key] = row

    raw_pair_plans: list[RawResponsePairPlan] = []
    structural_contexts: list[ContextualStructuralNotApplicable] = []
    for logical in logical_rows:
        _row_sha256(logical, name="logical")
        if logical["retained_state"] == "NOT_APPLICABLE":
            for grid in STANDARD_GRID_ORDER:
                for restriction in RESTRICTION_STRUCTURE_ORDER:
                    for operating in OPERATING_POINT_ORDER:
                        structural_contexts.append(
                            _make_structural_na_context(
                                logical,
                                solver_grid_id=grid,
                                restriction_structure_id=restriction,
                                operating_point_id=operating,
                            )
                        )
            continue
        if logical["retained_state"] not in {"UNRESOLVED", "DEGENERATE"}:
            raise MCoreV02RawResponsePairingValidationError(
                "logical row has an unknown retained state"
            )
        perturbed_id = logical["canonical_scenario_id"]
        if type(perturbed_id) is not str:
            raise MCoreV02RawResponsePairingValidationError(
                "measurement-scheduled logical row lacks a canonical identity"
            )
        reference_id = _reference_canonical_scenario_id_from_fields(
            perturbation_family=logical["perturbation_family"],
            topology_id=logical["topology_id"],
            base_state_id=logical["base_state_id"],
            event_context_id=logical["event_context_id"],
        )
        for grid in GRID_ORDER:
            perturbed = execution_by_grid_and_canonical.get((grid, perturbed_id))
            if perturbed is None:
                if grid == "G3":
                    continue
                raise MCoreV02RawResponsePairingValidationError(
                    "standard-grid logical anchor lacks a canonical execution"
                )
            expected_perturbed_role = (
                "G3_HASH_SELECTED_SENTINEL" if grid == "G3" else "STANDARD_GRID"
            )
            if perturbed["planned_grid_role"] != expected_perturbed_role:
                if grid == "G3" and perturbed["planned_grid_role"] == ("G3_REFERENCE_SUPPORT"):
                    continue
                raise MCoreV02RawResponsePairingValidationError(
                    "perturbed execution has an invalid planned-grid role"
                )
            reference = execution_by_grid_and_canonical.get((grid, reference_id))
            if reference is None:
                raise MCoreV02RawResponsePairingValidationError(
                    "selected logical anchor lacks its same-grid reference execution"
                )
            if reference["planned_grid_role"] not in {
                "STANDARD_GRID",
                "G3_HASH_SELECTED_SENTINEL",
                "G3_REFERENCE_SUPPORT",
            }:
                raise MCoreV02RawResponsePairingValidationError(
                    "reference execution has an invalid planned-grid role"
                )
            if grid != "G3" and reference["planned_grid_role"] != "STANDARD_GRID":
                raise MCoreV02RawResponsePairingValidationError(
                    "support references are confined to G3"
                )
            for restriction in RESTRICTION_STRUCTURE_ORDER:
                for operating in OPERATING_POINT_ORDER:
                    raw_pair_plans.append(
                        _make_raw_pair_plan(
                            logical,
                            reference,
                            perturbed,
                            solver_grid_id=grid,
                            restriction_structure_id=restriction,
                            operating_point_id=operating,
                        )
                    )

    measurement_ids: list[str] = []
    measurement_sha256: list[str] = []
    expected_index = 0
    for coordinate in COORDINATE_ORDER:
        for norm in NORM_ORDER:
            for active_set in ACTIVE_SET_ORDER:
                for horizon in HORIZON_ORDER:
                    row = definitions[expected_index]
                    if (
                        row["definition_index"] != expected_index
                        or row["state_coordinate_id"] != coordinate
                        or row["norm_id"] != norm
                        or row["active_set_id"] != active_set
                        or row["horizon_id"] != horizon
                    ):
                        raise MCoreV02RawResponsePairingValidationError(
                            "192-measurement definition order drifted"
                        )
                    measurement_ids.append(row["measurement_definition_id"])
                    measurement_sha256.append(_row_sha256(row, name="measurement_definition"))
                    expected_index += 1
    g3_plans = [item for item in raw_pair_plans if item.solver_grid_id == "G3"]
    g3_logical = {item.logical_scenario_id: item for item in g3_plans}
    if (
        sum(not item.zero_alias for item in g3_logical.values()) != G3_POSITIVE_ANCHOR_COUNT
        or sum(item.zero_alias for item in g3_logical.values()) != G3_ZERO_ALIAS_ANCHOR_COUNT
        or len(
            {
                item.reference_execution_unit_id
                for item in g3_plans
                if item.reference_raw_pair_member_role == "REFERENCE_ONLY"
            }
        )
        != G3_REFERENCE_SUPPORT_EXECUTION_UNIT_COUNT
        or any(item.perturbed_raw_pair_member_role != "REFERENCE_OR_PERTURBED" for item in g3_plans)
    ):
        raise MCoreV02RawResponsePairingValidationError(
            "G3 selected-anchor or reference-support closure drifted"
        )
    provisional = {
        "configuration_sha256": contract.sha256,
        "raw_pair_plan_semantic_sha256": [item.semantic_sha256 for item in raw_pair_plans],
        "structural_na_semantic_sha256": [item.semantic_sha256 for item in structural_contexts],
        "measurement_definition_row_sha256": measurement_sha256,
    }
    return MCoreV02RawResponsePairingCatalog(
        contract=contract,
        raw_pair_plans=tuple(raw_pair_plans),
        structural_not_applicable_contexts=tuple(structural_contexts),
        measurement_definition_ids=tuple(measurement_ids),
        measurement_definition_row_sha256=tuple(measurement_sha256),
        semantic_sha256=_sha256(_canonical_bytes(provisional)),
    )


_TRUSTED_RECONSTRUCTED_CATALOG: MCoreV02RawResponsePairingCatalog | None = None
_TRUSTED_ROSTER_UNIVERSE_SHA256: str | None = None
_VALIDATED_SESSION_SEAL = object()
_TRUSTED_VALIDATED_SESSION: ValidatedMCoreV02RawResponsePairingSession | None = None


def _trusted_reconstructed_catalog() -> MCoreV02RawResponsePairingCatalog:
    global _TRUSTED_RECONSTRUCTED_CATALOG
    if _TRUSTED_RECONSTRUCTED_CATALOG is None:
        _TRUSTED_RECONSTRUCTED_CATALOG = (
            _reconstruct_m_core_v02_raw_response_pairing_catalog_trusted()
        )
    return _TRUSTED_RECONSTRUCTED_CATALOG


def construct_m_core_v02_raw_response_pairing_catalog() -> MCoreV02RawResponsePairingCatalog:
    """Expand and independently revalidate the complete frozen pairing universe."""

    catalog = _trusted_reconstructed_catalog()
    validate_m_core_v02_raw_response_pairing_catalog(catalog)
    return catalog


def validate_m_core_v02_raw_response_pairing_catalog(
    catalog: object,
) -> None:
    """Validate count closure and every logical/execution roster binding afresh."""

    if type(catalog) is not MCoreV02RawResponsePairingCatalog:
        raise TypeError("catalog must be exact MCoreV02RawResponsePairingCatalog")
    validate_m_core_v02_raw_response_pairing_contract(catalog.contract)
    expected_catalog = _trusted_reconstructed_catalog()
    _roster_contract, live_artifacts = phase1_roster.construct_m_core_phase1_roster_v02()
    live_roster_sha256 = _roster_universe_sha256(live_artifacts)
    if live_roster_sha256 != _TRUSTED_ROSTER_UNIVERSE_SHA256:
        raise MCoreV02RawResponsePairingValidationError(
            "catalog no longer binds the complete fresh ordered roster universe"
        )
    if catalog is expected_catalog:
        return
    MCoreV02RawResponsePairingCatalog.__post_init__(catalog)
    if catalog != expected_catalog:
        raise MCoreV02RawResponsePairingValidationError(
            "catalog is not the complete ordered universe reconstructed from the live roster"
        )


def open_m_core_v02_raw_response_pairing_session(
    catalog: MCoreV02RawResponsePairingCatalog,
) -> ValidatedMCoreV02RawResponsePairingSession:
    """Validate the full receive boundary once and open immutable O(1) indexes."""

    global _TRUSTED_VALIDATED_SESSION
    validate_m_core_v02_raw_response_pairing_catalog(catalog)
    if _TRUSTED_VALIDATED_SESSION is None:
        trusted_catalog = _trusted_reconstructed_catalog()
        plan_index = MappingProxyType(
            {item.pairing_id: item for item in trusted_catalog.raw_pair_plans}
        )
        na_index = MappingProxyType(
            {item.context_id: item for item in trusted_catalog.structural_not_applicable_contexts}
        )
        measurement_index = MappingProxyType(
            dict(
                zip(
                    trusted_catalog.measurement_definition_ids,
                    trusted_catalog.measurement_definition_row_sha256,
                    strict=True,
                )
            )
        )
        roster_sha = _hex64(
            _TRUSTED_ROSTER_UNIVERSE_SHA256,
            name="trusted roster universe SHA-256",
        )
        receipt = _sha256(
            _canonical_bytes(
                {
                    "catalog_semantic_sha256": trusted_catalog.semantic_sha256,
                    "roster_universe_sha256": roster_sha,
                    "pair_count": len(plan_index),
                    "structural_na_count": len(na_index),
                    "measurement_definition_count": len(measurement_index),
                }
            )
        )
        _TRUSTED_VALIDATED_SESSION = ValidatedMCoreV02RawResponsePairingSession(
            catalog=trusted_catalog,
            plan_by_pairing_id=plan_index,
            structural_na_by_context_id=na_index,
            measurement_definition_by_id=measurement_index,
            roster_universe_sha256=roster_sha,
            validation_receipt_sha256=receipt,
            _validation_seal=_VALIDATED_SESSION_SEAL,
        )
    return _TRUSTED_VALIDATED_SESSION


def _validated_session(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
) -> ValidatedMCoreV02RawResponsePairingSession:
    if type(catalog_or_session) is MCoreV02RawResponsePairingCatalog:
        return open_m_core_v02_raw_response_pairing_session(catalog_or_session)
    if type(catalog_or_session) is not ValidatedMCoreV02RawResponsePairingSession:
        raise TypeError("expected a raw-pairing catalog or validated session")
    if catalog_or_session is not _TRUSTED_VALIDATED_SESSION:
        raise MCoreV02RawResponsePairingValidationError(
            "session was not issued by the full catalog receive boundary"
        )
    return catalog_or_session


def resolve_m_core_v02_raw_response_context(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    logical_scenario_id: str,
    *,
    solver_grid_id: str,
    restriction_structure_id: str,
    operating_point_id: str,
) -> RawResponsePairPlan | ContextualStructuralNotApplicable:
    """Resolve one logical design context without inventing an execution."""

    session = _validated_session(catalog_or_session)
    logical_id = _identifier(logical_scenario_id, name="logical_scenario_id")
    grid = _identifier(solver_grid_id, name="solver_grid_id")
    restriction = _identifier(restriction_structure_id, name="restriction_structure_id")
    operating = _identifier(operating_point_id, name="operating_point_id")
    if grid not in GRID_ORDER:
        raise ValueError("legacy or unknown solver grid is forbidden")
    if restriction not in RESTRICTION_STRUCTURE_ORDER:
        raise ValueError("unknown restriction structure")
    if operating not in OPERATING_POINT_ORDER:
        raise ValueError("U100 analytic boundary and unknown operating points are forbidden")
    pair_id = (
        f"RAW_PAIR::{logical_id}::GRID::{grid}::RESTRICTION::{restriction}::OPERATING::{operating}"
    )
    context_id = (
        f"STRUCTURAL_NA::{logical_id}::GRID::{grid}::RESTRICTION::{restriction}::"
        f"OPERATING::{operating}"
    )
    pair_match = session.plan_by_pairing_id.get(pair_id)
    na_match = session.structural_na_by_context_id.get(context_id)
    if (pair_match is None) == (na_match is None):
        raise MCoreV02RawResponsePairingValidationError(
            "logical context is absent, unselected on G3, or ambiguously resolved"
        )
    return pair_match if pair_match is not None else na_match  # type: ignore[return-value]


def _exact_evidence_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is float:
        return left.hex() == right.hex()  # type: ignore[union-attr]
    if type(left) in _EXACT_MAPPING_TYPES:
        left_mapping = left  # type: ignore[assignment]
        right_mapping = right  # type: ignore[assignment]
        return tuple(left_mapping) == tuple(right_mapping) and all(
            _exact_evidence_equal(left_mapping[key], right_mapping[key]) for key in left_mapping
        )
    if type(left) is tuple:
        return len(left) == len(right) and all(  # type: ignore[arg-type]
            _exact_evidence_equal(a, b)
            for a, b in zip(left, right, strict=True)  # type: ignore[arg-type]
        )
    if isinstance(left, np.ndarray):
        return (
            type(right) is np.ndarray
            and left.dtype == right.dtype
            and left.shape == right.shape
            and np.array_equal(left, right)
        )
    return left == right


def _validate_family_cohort_equality(
    reference: bound_execution.BoundQueuedMatchedExecution,
    perturbed: bound_execution.BoundQueuedMatchedExecution,
    family: str,
) -> None:
    reference_semantic = reference.semantic_identity
    perturbed_semantic = perturbed.semantic_identity
    allowed = (
        _CAPACITY_ALLOWED_DIFFERENCES
        if family == "MOVEMENT_CAPACITY_LOSS"
        else _INITIAL_ALLOWED_DIFFERENCES
    )
    semantic_field_names = {
        item.name for item in fields(bound_execution.MCoreV02ExecutionSemanticIdentity)
    }
    if not allowed <= semantic_field_names:
        raise MCoreV02RawResponsePairingValidationError(
            "family whitelist names fields absent from the bound semantic API"
        )
    for item in fields(bound_execution.MCoreV02ExecutionSemanticIdentity):
        if item.name in allowed:
            continue
        if not _exact_evidence_equal(
            getattr(reference_semantic, item.name),
            getattr(perturbed_semantic, item.name),
        ):
            raise MCoreV02RawResponsePairingValidationError(
                f"non-whitelisted cohort field drifted: {item.name}"
            )


def _validate_attempt_environment_equality(
    reference: bound_execution.BoundQueuedMatchedExecution,
    perturbed: bound_execution.BoundQueuedMatchedExecution,
) -> None:
    reference_attempt = reference.attempt_identity
    perturbed_attempt = perturbed.attempt_identity
    attempt_fields = {item.name for item in fields(bound_execution.ExecutionAttemptIdentity)}
    if attempt_fields != set(_ATTEMPT_ENVIRONMENT_EQUAL_FIELDS) | set(
        _ATTEMPT_INSTANCE_DIFFERENCE_FIELDS
    ):
        raise MCoreV02RawResponsePairingValidationError(
            "attempt identity API changed without a frozen pairing policy"
        )
    for field_name in _ATTEMPT_ENVIRONMENT_EQUAL_FIELDS:
        if not _exact_evidence_equal(
            getattr(reference_attempt, field_name),
            getattr(perturbed_attempt, field_name),
        ):
            raise MCoreV02RawResponsePairingValidationError(
                f"within-pair execution environment drifted: {field_name}"
            )


def _validate_execution_side_against_plan(
    execution: bound_execution.BoundQueuedMatchedExecution,
    plan: RawResponsePairPlan,
    *,
    side: str,
) -> None:
    bound_execution.validate_m_core_v02_bound_execution(execution)
    if side not in {"reference", "perturbed"}:
        raise ValueError("side must be reference or perturbed")
    semantic = execution.semantic_identity
    expected_execution_id = getattr(plan, f"{side}_execution_unit_id")
    expected_canonical_id = getattr(plan, f"{side}_canonical_scenario_id")
    expected_row_sha256 = getattr(plan, f"{side}_execution_row_content_sha256")
    expected_role = getattr(plan, f"{side}_raw_pair_member_role")
    if (
        semantic.roster_execution_unit_id != expected_execution_id
        or semantic.roster_canonical_scenario_id != expected_canonical_id
        or semantic.roster_row_content_sha256 != expected_row_sha256
        or semantic.raw_pair_member_role != expected_role
        or execution.raw_pair_member_role != expected_role
        or semantic.solver_grid_id != plan.solver_grid_id
        or semantic.topology_id != plan.topology_id
        or semantic.perturbation_family != plan.perturbation_family
        or semantic.base_state_id != plan.base_state_id
        or semantic.restriction_structure_id != plan.restriction_structure_id
        or semantic.operating_point_id != plan.operating_point_id
    ):
        raise MCoreV02RawResponsePairingValidationError(
            f"{side} bound execution does not realize the planned same-grid cohort"
        )
    if side == "reference":
        if (
            semantic.epsilon_milli != 0
            or semantic.epsilon.hex() != (0.0).hex()
            or semantic.logical_measurement_anchor_eligible
            is not (expected_role == "REFERENCE_OR_PERTURBED")
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "reference member is not the planned canonical zero execution"
            )
    elif (
        semantic.logical_measurement_anchor_eligible is not True
        or execution.logical_measurement_anchor_eligible is not True
    ):
        raise MCoreV02RawResponsePairingValidationError(
            "perturbed member is not a logical measurement anchor"
        )
    elif not plan.zero_alias:
        if (
            semantic.epsilon_milli != plan.epsilon_milli
            or semantic.epsilon.hex() != plan.epsilon.hex()
            or semantic.direction_id != plan.logical_direction_id
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "positive perturbed execution dose or direction drifted"
            )
        if plan.perturbation_family == "MOVEMENT_CAPACITY_LOSS" and (
            semantic.event_location_id != plan.logical_event_location_id
            or semantic.recovery_id != plan.logical_recovery_id
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "positive capacity-event location or recovery drifted"
            )


def _bound_pair_semantic_payload(
    plan: RawResponsePairPlan,
    reference_execution: bound_execution.BoundQueuedMatchedExecution,
    perturbed_execution: bound_execution.BoundQueuedMatchedExecution,
) -> dict[str, object]:
    return {
        "configuration_sha256": M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256,
        "pair_plan_semantic_sha256": plan.semantic_sha256,
        "logical_row_content_sha256": plan.logical_row_content_sha256,
        "reference_bound_semantic_sha256": (reference_execution.semantic_identity.content_sha256),
        "perturbed_bound_semantic_sha256": (perturbed_execution.semantic_identity.content_sha256),
    }


@dataclass(frozen=True, slots=True)
class BoundRawResponsePair:
    plan: RawResponsePairPlan
    reference_execution: bound_execution.BoundQueuedMatchedExecution
    reference_attempt_record: execution_attempt.BoundExecutionAttemptRecord
    reference_retry_parent_chain: tuple[execution_attempt.BoundExecutionAttemptRecord, ...]
    reference_outcome: bound_execution.SoftwareVerificationExecutionOutcome
    perturbed_execution: bound_execution.BoundQueuedMatchedExecution
    perturbed_attempt_record: execution_attempt.BoundExecutionAttemptRecord
    perturbed_retry_parent_chain: tuple[execution_attempt.BoundExecutionAttemptRecord, ...]
    perturbed_outcome: bound_execution.SoftwareVerificationExecutionOutcome
    binding_status: str
    quantity_kind: str
    directional_gain_computed: bool
    semantic_sha256: str
    scientific_result_payload_sha256: str
    attempt_artifact_sha256: str
    execution_authorized: bool

    def __post_init__(self) -> None:
        if type(self.plan) is not RawResponsePairPlan:
            raise TypeError("plan must be exact RawResponsePairPlan")
        RawResponsePairPlan.__post_init__(self.plan)
        _validate_execution_side_against_plan(self.reference_execution, self.plan, side="reference")
        _validate_execution_side_against_plan(self.perturbed_execution, self.plan, side="perturbed")
        reference_outcome = execution_attempt.qualify_m_core_v02_execution_attempt_for_raw_pairing(
            self.reference_execution,
            self.reference_attempt_record,
            retry_parent_chain=self.reference_retry_parent_chain,
        )
        perturbed_outcome = (
            execution_attempt.qualify_m_core_v02_execution_attempt_as_logical_measurement_anchor(
                self.perturbed_execution,
                self.perturbed_attempt_record,
                retry_parent_chain=self.perturbed_retry_parent_chain,
            )
        )
        if reference_outcome is not self.reference_outcome or perturbed_outcome is not (
            self.perturbed_outcome
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "pair outcome is not the qualified SUCCESS evidence from its attempt"
            )
        _validate_family_cohort_equality(
            self.reference_execution,
            self.perturbed_execution,
            self.plan.perturbation_family,
        )
        _validate_attempt_environment_equality(
            self.reference_execution,
            self.perturbed_execution,
        )
        if self.plan.zero_alias:
            if (
                self.reference_execution is not self.perturbed_execution
                or self.reference_attempt_record is not self.perturbed_attempt_record
                or self.reference_outcome is not self.perturbed_outcome
            ):
                raise MCoreV02RawResponsePairingValidationError(
                    "zero alias must self-pair one identical successful outcome"
                )
        elif (
            self.reference_execution is self.perturbed_execution
            or self.reference_attempt_record is self.perturbed_attempt_record
            or self.reference_outcome is self.perturbed_outcome
            or self.reference_execution.semantic_identity.content_sha256
            == self.perturbed_execution.semantic_identity.content_sha256
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "positive-dose raw response cannot self-pair"
            )
        if (
            self.binding_status != BOUND
            or self.quantity_kind != "RAW_REFERENCE_PERTURBATION_PAIR"
            or self.directional_gain_computed is not False
            or self.execution_authorized is not False
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "bound pair status, raw-only boundary, or authorization drifted"
            )
        expected_semantic = _sha256(
            _canonical_bytes(
                _bound_pair_semantic_payload(
                    self.plan,
                    self.reference_execution,
                    self.perturbed_execution,
                )
            )
        )
        if self.semantic_sha256 != expected_semantic:
            raise MCoreV02RawResponsePairingValidationError("bound-pair semantic digest drifted")
        expected_scientific = _sha256(
            _canonical_bytes(
                {
                    "semantic_sha256": expected_semantic,
                    "reference_scientific_result_payload_sha256": (
                        self.reference_outcome.scientific_result_payload_sha256
                    ),
                    "perturbed_scientific_result_payload_sha256": (
                        self.perturbed_outcome.scientific_result_payload_sha256
                    ),
                }
            )
        )
        if self.scientific_result_payload_sha256 != expected_scientific:
            raise MCoreV02RawResponsePairingValidationError(
                "bound-pair host-neutral scientific digest drifted"
            )
        expected_attempt = _sha256(
            _canonical_bytes(
                {
                    "scientific_result_payload_sha256": expected_scientific,
                    "reference_attempt_identity_sha256": (
                        self.reference_execution.attempt_identity.content_sha256
                    ),
                    "reference_attempt_record_artifact_sha256": (
                        self.reference_attempt_record.attempt_artifact_sha256
                    ),
                    "perturbed_attempt_identity_sha256": (
                        self.perturbed_execution.attempt_identity.content_sha256
                    ),
                    "perturbed_attempt_record_artifact_sha256": (
                        self.perturbed_attempt_record.attempt_artifact_sha256
                    ),
                }
            )
        )
        if self.attempt_artifact_sha256 != expected_attempt:
            raise MCoreV02RawResponsePairingValidationError(
                "bound-pair attempt artifact digest drifted"
            )


def bind_m_core_v02_raw_response_pair(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    plan: RawResponsePairPlan,
    *,
    reference_execution: bound_execution.BoundQueuedMatchedExecution,
    reference_attempt_record: execution_attempt.BoundExecutionAttemptRecord,
    perturbed_execution: bound_execution.BoundQueuedMatchedExecution,
    perturbed_attempt_record: execution_attempt.BoundExecutionAttemptRecord,
    reference_retry_parent_chain: tuple[execution_attempt.BoundExecutionAttemptRecord, ...] = (),
    perturbed_retry_parent_chain: tuple[execution_attempt.BoundExecutionAttemptRecord, ...] = (),
) -> BoundRawResponsePair:
    """Bind two successful attempts to one roster-derived raw-response plan."""

    if type(plan) is not RawResponsePairPlan:
        raise TypeError("plan must be exact RawResponsePairPlan")
    session = _validated_session(catalog_or_session)
    canonical_plan = session.plan_by_pairing_id.get(plan.pairing_id)
    if canonical_plan is None or canonical_plan != plan:
        raise MCoreV02RawResponsePairingValidationError(
            "pair plan is not an exact member of the validated catalog"
        )
    reference_outcome = execution_attempt.qualify_m_core_v02_execution_attempt_for_raw_pairing(
        reference_execution,
        reference_attempt_record,
        retry_parent_chain=reference_retry_parent_chain,
    )
    perturbed_outcome = (
        execution_attempt.qualify_m_core_v02_execution_attempt_as_logical_measurement_anchor(
            perturbed_execution,
            perturbed_attempt_record,
            retry_parent_chain=perturbed_retry_parent_chain,
        )
    )
    semantic = _sha256(
        _canonical_bytes(
            _bound_pair_semantic_payload(plan, reference_execution, perturbed_execution)
        )
    )
    scientific = _sha256(
        _canonical_bytes(
            {
                "semantic_sha256": semantic,
                "reference_scientific_result_payload_sha256": (
                    reference_outcome.scientific_result_payload_sha256
                ),
                "perturbed_scientific_result_payload_sha256": (
                    perturbed_outcome.scientific_result_payload_sha256
                ),
            }
        )
    )
    attempt_artifact = _sha256(
        _canonical_bytes(
            {
                "scientific_result_payload_sha256": scientific,
                "reference_attempt_identity_sha256": (
                    reference_execution.attempt_identity.content_sha256
                ),
                "reference_attempt_record_artifact_sha256": (
                    reference_attempt_record.attempt_artifact_sha256
                ),
                "perturbed_attempt_identity_sha256": (
                    perturbed_execution.attempt_identity.content_sha256
                ),
                "perturbed_attempt_record_artifact_sha256": (
                    perturbed_attempt_record.attempt_artifact_sha256
                ),
            }
        )
    )
    return BoundRawResponsePair(
        plan=plan,
        reference_execution=reference_execution,
        reference_attempt_record=reference_attempt_record,
        reference_retry_parent_chain=reference_retry_parent_chain,
        reference_outcome=reference_outcome,
        perturbed_execution=perturbed_execution,
        perturbed_attempt_record=perturbed_attempt_record,
        perturbed_retry_parent_chain=perturbed_retry_parent_chain,
        perturbed_outcome=perturbed_outcome,
        binding_status=BOUND,
        quantity_kind="RAW_REFERENCE_PERTURBATION_PAIR",
        directional_gain_computed=False,
        semantic_sha256=semantic,
        scientific_result_payload_sha256=scientific,
        attempt_artifact_sha256=attempt_artifact,
        execution_authorized=False,
    )


def validate_m_core_v02_bound_raw_response_pair(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    pair: BoundRawResponsePair,
) -> None:
    if type(pair) is not BoundRawResponsePair:
        raise TypeError("pair must be exact BoundRawResponsePair")
    session = _validated_session(catalog_or_session)
    canonical_plan = session.plan_by_pairing_id.get(pair.plan.pairing_id)
    if canonical_plan is None or canonical_plan != pair.plan:
        raise MCoreV02RawResponsePairingValidationError(
            "bound pair plan is not an exact catalog member"
        )
    BoundRawResponsePair.__post_init__(pair)


def _array_payload(array: NDArray[np.float64]) -> dict[str, object]:
    values = np.asarray(array)
    if values.dtype != np.float64 or not values.flags.c_contiguous:
        values = np.ascontiguousarray(values, dtype=np.float64)
    canonical_little_endian = values.astype("<f8", copy=False)
    return {
        "dtype": "IEEE754_BINARY64_LITTLE_ENDIAN",
        "shape": list(values.shape),
        "sha256": _sha256(canonical_little_endian.tobytes(order="C")),
    }


def _block_payload(
    block: output_coordinates.HomogeneousCoordinateBlock,
) -> dict[str, object]:
    return {
        "block_id": block.block_id,
        "times": _array_payload(block.times),
        "values": _array_payload(block.values),
        "reference_scales": _array_payload(block.reference_scales),
        "spatial_weights": _array_payload(block.spatial_weights),
        "trajectory_role": block.trajectory_role,
    }


def _extraction_payload(
    extraction: output_coordinates.CoordinateExtraction,
) -> dict[str, object]:
    disposition = extraction.disposition
    projection = disposition.projection
    payload: dict[str, object] = {
        "coordinate_id": disposition.coordinate_id,
        "active_set_id": disposition.active_set_id,
        "status": disposition.status,
        "reason": disposition.reason,
        "projection": {
            "topology_id": projection.topology_id,
            "perturbation_family": projection.perturbation_family,
            "anchor_id": projection.anchor_id,
            "scenario_status": projection.scenario_status,
            "roads_by_active_set": {
                key: list(value) for key, value in projection.roads_by_active_set.items()
            },
            "configuration_sha256": projection.configuration_sha256,
        },
        "block": None,
        "composite": None,
        "total_remaining_storage": None,
    }
    if extraction.block is not None:
        payload["block"] = _block_payload(extraction.block)
    if extraction.composite is not None:
        payload["composite"] = {
            "coordinate_id": extraction.composite.coordinate_id,
            "blocks": [_block_payload(block) for block in extraction.composite.blocks],
        }
    if extraction.total_remaining_storage is not None:
        payload["total_remaining_storage"] = _array_payload(extraction.total_remaining_storage)
    return payload


def _paired_coordinate_payload(
    response: output_coordinates.PairedCoordinateResponse,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "pairing_id": response.pairing_id,
        "reference_scenario_id": response.reference_scenario_id,
        "perturbed_scenario_id": response.perturbed_scenario_id,
        "reference": _extraction_payload(response.reference),
        "perturbed": _extraction_payload(response.perturbed),
        "block": None,
        "composite": None,
        "runner_binding_status": response.runner_binding_status,
        "execution_authorized": response.execution_authorized,
    }
    if response.block is not None:
        payload["block"] = _block_payload(response.block)
    if response.composite is not None:
        payload["composite"] = {
            "coordinate_id": response.composite.coordinate_id,
            "blocks": [_block_payload(block) for block in response.composite.blocks],
        }
    return payload


def _analysis_prefix_evidence(
    outcome: bound_execution.SoftwareVerificationExecutionOutcome,
    plan: RawResponsePairPlan,
    horizon_id: str,
) -> dict[str, NDArray[np.float64]]:
    expected_times = output_coordinates.horizon_boundary_times(
        plan.solver_grid_id,
        horizon_id,
    )
    count = expected_times.size
    result = outcome.analysis_result
    if (
        result.times.size < count
        or not np.array_equal(result.times[:count], expected_times)
        or len(outcome.analysis_boundary_diagnostics) < count
    ):
        raise MCoreV02RawResponsePairingValidationError(
            "analysis outcome does not contain the exact inclusive horizon prefix"
        )
    diagnostics = outcome.analysis_boundary_diagnostics[:count]
    if any(
        diagnostic.boundary_index != index
        or diagnostic.model_time.hex() != float(expected_times[index]).hex()
        for index, diagnostic in enumerate(diagnostics)
    ):
        raise MCoreV02RawResponsePairingValidationError(
            "D/K/F diagnostics do not follow the inclusive boundary prefix"
        )
    if horizon_id == "H8":
        if (
            count != result.times.size
            or diagnostics[-1] is not outcome.terminal_boundary.diagnostic
            or outcome.terminal_boundary.external_queue_advanced is not False
            or outcome.analysis_cumulative_flow.terminal_dry_run_integrated is not False
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "H8 must include terminal D/K/F without integrating the dry-run boundary"
            )
    density = np.ascontiguousarray(
        np.stack(
            tuple(
                result.link_densities[link_id][:count] for link_id in output_coordinates.LINK_ORDER
            ),
            axis=1,
        ),
        dtype=np.float64,
    )
    demand = np.ascontiguousarray(
        np.stack(tuple(item.demand for item in diagnostics), axis=0),
        dtype=np.float64,
    )
    capacity = np.ascontiguousarray(
        np.stack(
            tuple(item.exogenous_effective_movement_capacity for item in diagnostics),
            axis=0,
        ),
        dtype=np.float64,
    )
    realized_flow = np.ascontiguousarray(
        np.stack(tuple(item.realized_flow for item in diagnostics), axis=0),
        dtype=np.float64,
    )
    queue = np.ascontiguousarray(
        result.queues[
            :count,
            0,
            0,
        ],
        dtype=np.float64,
    ).reshape(count, 1)
    cumulative = outcome.analysis_cumulative_flow
    admitted = np.ascontiguousarray(
        cumulative.cumulative_admitted[:count], dtype=np.float64
    ).reshape(count, 1)
    discharged = np.ascontiguousarray(cumulative.cumulative_discharged[:count], dtype=np.float64)
    if (
        admitted.shape != (count, 1)
        or discharged.shape != (count, 2)
        or not np.array_equal(admitted[:, 0], cumulative.cumulative_admitted[:count])
        or not np.array_equal(discharged, cumulative.cumulative_discharged[:count])
    ):
        raise MCoreV02RawResponsePairingValidationError(
            "cumulative evidence was changed instead of directly sliced"
        )
    return {
        "times": expected_times,
        "density": density,
        "demand": demand,
        "capacity": capacity,
        "realized_flow": realized_flow,
        "queue": queue,
        "cumulative_admitted": admitted,
        "cumulative_discharged": discharged,
    }


def _extract_bound_coordinate(
    outcome: bound_execution.SoftwareVerificationExecutionOutcome,
    plan: RawResponsePairPlan,
    projection: output_coordinates.ActiveRoadProjection,
    *,
    coordinate_id: str,
    active_set_id: str,
    horizon_id: str,
) -> output_coordinates.CoordinateExtraction:
    prefix = _analysis_prefix_evidence(outcome, plan, horizon_id)
    common = {
        "solver_grid_id": plan.solver_grid_id,
        "horizon_id": horizon_id,
        "projection": projection,
        "active_set_id": active_set_id,
    }
    if coordinate_id == "NORMALIZED_DENSITY":
        return output_coordinates.extract_normalized_density(
            prefix["density"],
            prefix["times"],
            **common,
        )
    if coordinate_id == "REMAINING_STORAGE":
        return output_coordinates.extract_remaining_storage(
            prefix["density"],
            prefix["times"],
            **common,
        )
    if coordinate_id == "MOVEMENT_DEMAND_CAPACITY_FLOW":
        return output_coordinates.extract_movement_demand_capacity_flow(
            prefix["demand"],
            prefix["capacity"],
            prefix["realized_flow"],
            prefix["times"],
            **common,
        )
    if coordinate_id == "EXTERNAL_QUEUE_CUMULATIVE_FLOW":
        return output_coordinates.extract_external_queue_cumulative_flow(
            prefix["queue"],
            prefix["cumulative_admitted"],
            prefix["cumulative_discharged"],
            prefix["times"],
            **common,
        )
    raise ValueError("unknown coordinate_id")


def _coordinate_semantic_payload(
    pair: BoundRawResponsePair,
    *,
    coordinate_id: str,
    active_set_id: str,
    horizon_id: str,
) -> dict[str, object]:
    return {
        "configuration_sha256": M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256,
        "bound_pair_semantic_sha256": pair.semantic_sha256,
        "logical_row_content_sha256": pair.plan.logical_row_content_sha256,
        "logical_anchor_id": pair.plan.anchor_id,
        "coordinate_id": coordinate_id,
        "active_set_id": active_set_id,
        "horizon_id": horizon_id,
    }


@dataclass(frozen=True, slots=True)
class BoundRawCoordinateResponse:
    bound_pair: BoundRawResponsePair
    pairing_id: str
    coordinate_id: str
    active_set_id: str
    horizon_id: str
    projection: output_coordinates.ActiveRoadProjection
    reference_extraction: output_coordinates.CoordinateExtraction
    perturbed_extraction: output_coordinates.CoordinateExtraction
    paired_numerator: output_coordinates.PairedCoordinateResponse
    disposition_status: str
    binding_status: str
    quantity_kind: str
    directional_gain_computed: bool
    semantic_sha256: str
    scientific_result_payload_sha256: str
    attempt_artifact_sha256: str
    execution_authorized: bool

    def __post_init__(self) -> None:
        if type(self.bound_pair) is not BoundRawResponsePair:
            raise TypeError("bound_pair must be exact BoundRawResponsePair")
        for name, order in (
            ("coordinate_id", COORDINATE_ORDER),
            ("active_set_id", ACTIVE_SET_ORDER),
            ("horizon_id", HORIZON_ORDER),
        ):
            if _identifier(getattr(self, name), name=name) not in order:
                raise ValueError(f"unknown {name}")
        if type(self.projection) is not output_coordinates.ActiveRoadProjection:
            raise TypeError("projection must be exact ActiveRoadProjection")
        output_coordinates.ActiveRoadProjection.__post_init__(self.projection)
        if (
            self.projection.topology_id != self.bound_pair.plan.topology_id
            or self.projection.perturbation_family != self.bound_pair.plan.perturbation_family
            or self.projection.anchor_id != self.bound_pair.plan.anchor_id
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "coordinate projection lost the logical-row anchor"
            )
        if (
            type(self.reference_extraction) is not output_coordinates.CoordinateExtraction
            or type(self.perturbed_extraction) is not output_coordinates.CoordinateExtraction
            or type(self.paired_numerator) is not output_coordinates.PairedCoordinateResponse
        ):
            raise TypeError("coordinate extractions and paired numerator must be exact")
        output_coordinates.CoordinateExtraction.__post_init__(self.reference_extraction)
        output_coordinates.CoordinateExtraction.__post_init__(self.perturbed_extraction)
        output_coordinates.PairedCoordinateResponse.__post_init__(self.paired_numerator)
        expected_pairing_id = (
            f"{self.bound_pair.plan.pairing_id}::COORDINATE::{self.coordinate_id}::"
            f"ACTIVE::{self.active_set_id}::HORIZON::{self.horizon_id}"
        )
        if (
            self.pairing_id != expected_pairing_id
            or self.paired_numerator.pairing_id != expected_pairing_id
            or self.paired_numerator.reference is not self.reference_extraction
            or self.paired_numerator.perturbed is not self.perturbed_extraction
            or self.paired_numerator.runner_binding_status
            != "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION"
            or self.paired_numerator.execution_authorized is not False
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "paired numerator identity or upstream held status drifted"
            )
        expected_disposition = self.reference_extraction.disposition.status
        if (
            self.perturbed_extraction.disposition.status != expected_disposition
            or self.disposition_status != expected_disposition
            or self.binding_status != BOUND
            or self.quantity_kind != "RAW_COORDINATE_AND_PAIRED_NUMERATOR"
            or self.directional_gain_computed is not False
            or self.execution_authorized is not False
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "coordinate disposition, wrapper status, or raw-only boundary drifted"
            )
        semantic = _sha256(
            _canonical_bytes(
                _coordinate_semantic_payload(
                    self.bound_pair,
                    coordinate_id=self.coordinate_id,
                    active_set_id=self.active_set_id,
                    horizon_id=self.horizon_id,
                )
            )
        )
        if self.semantic_sha256 != semantic:
            raise MCoreV02RawResponsePairingValidationError("coordinate semantic digest drifted")
        scientific = _sha256(
            _canonical_bytes(
                {
                    "semantic_sha256": semantic,
                    "bound_pair_scientific_result_payload_sha256": (
                        self.bound_pair.scientific_result_payload_sha256
                    ),
                    "paired_numerator": _paired_coordinate_payload(self.paired_numerator),
                }
            )
        )
        if self.scientific_result_payload_sha256 != scientific:
            raise MCoreV02RawResponsePairingValidationError(
                "coordinate host-neutral scientific digest drifted"
            )
        attempt_artifact = _sha256(
            _canonical_bytes(
                {
                    "scientific_result_payload_sha256": scientific,
                    "bound_pair_attempt_artifact_sha256": (self.bound_pair.attempt_artifact_sha256),
                }
            )
        )
        if self.attempt_artifact_sha256 != attempt_artifact:
            raise MCoreV02RawResponsePairingValidationError(
                "coordinate attempt artifact digest drifted"
            )


def _construct_bound_coordinate_response_trusted(
    pair: BoundRawResponsePair,
    *,
    coordinate_id: str,
    active_set_id: str,
    horizon_id: str,
    projection: output_coordinates.ActiveRoadProjection,
) -> BoundRawCoordinateResponse:
    reference = _extract_bound_coordinate(
        pair.reference_outcome,
        pair.plan,
        projection,
        coordinate_id=coordinate_id,
        active_set_id=active_set_id,
        horizon_id=horizon_id,
    )
    perturbed = _extract_bound_coordinate(
        pair.perturbed_outcome,
        pair.plan,
        projection,
        coordinate_id=coordinate_id,
        active_set_id=active_set_id,
        horizon_id=horizon_id,
    )
    pairing_id = (
        f"{pair.plan.pairing_id}::COORDINATE::{coordinate_id}::"
        f"ACTIVE::{active_set_id}::HORIZON::{horizon_id}"
    )
    paired = output_coordinates.pair_coordinate_extractions(
        reference,
        perturbed,
        pairing_id=pairing_id,
        reference_scenario_id=pair.plan.reference_canonical_scenario_id,
        perturbed_scenario_id=pair.plan.perturbed_canonical_scenario_id,
    )
    semantic = _sha256(
        _canonical_bytes(
            _coordinate_semantic_payload(
                pair,
                coordinate_id=coordinate_id,
                active_set_id=active_set_id,
                horizon_id=horizon_id,
            )
        )
    )
    scientific = _sha256(
        _canonical_bytes(
            {
                "semantic_sha256": semantic,
                "bound_pair_scientific_result_payload_sha256": (
                    pair.scientific_result_payload_sha256
                ),
                "paired_numerator": _paired_coordinate_payload(paired),
            }
        )
    )
    attempt_artifact = _sha256(
        _canonical_bytes(
            {
                "scientific_result_payload_sha256": scientific,
                "bound_pair_attempt_artifact_sha256": pair.attempt_artifact_sha256,
            }
        )
    )
    return BoundRawCoordinateResponse(
        bound_pair=pair,
        pairing_id=pairing_id,
        coordinate_id=coordinate_id,
        active_set_id=active_set_id,
        horizon_id=horizon_id,
        projection=projection,
        reference_extraction=reference,
        perturbed_extraction=perturbed,
        paired_numerator=paired,
        disposition_status=reference.disposition.status,
        binding_status=BOUND,
        quantity_kind="RAW_COORDINATE_AND_PAIRED_NUMERATOR",
        directional_gain_computed=False,
        semantic_sha256=semantic,
        scientific_result_payload_sha256=scientific,
        attempt_artifact_sha256=attempt_artifact,
        execution_authorized=False,
    )


def construct_m_core_v02_bound_raw_coordinate_response(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    pair: BoundRawResponsePair,
    *,
    coordinate_id: str,
    active_set_id: str,
    horizon_id: str,
) -> BoundRawCoordinateResponse:
    """Extract and pair one raw output coordinate from two bound outcomes."""

    session = _validated_session(catalog_or_session)
    validate_m_core_v02_bound_raw_response_pair(session, pair)
    coordinate = _identifier(coordinate_id, name="coordinate_id")
    active_set = _identifier(active_set_id, name="active_set_id")
    horizon = _identifier(horizon_id, name="horizon_id")
    if coordinate not in COORDINATE_ORDER:
        raise ValueError("unknown coordinate_id")
    if active_set not in ACTIVE_SET_ORDER:
        raise ValueError("unknown active_set_id")
    if horizon not in HORIZON_ORDER:
        raise ValueError("unknown horizon_id")
    projection = output_coordinates.build_scenario_active_sets(
        pair.plan.topology_id,
        pair.plan.perturbation_family,
        pair.plan.anchor_id,
    )
    return _construct_bound_coordinate_response_trusted(
        pair,
        coordinate_id=coordinate,
        active_set_id=active_set,
        horizon_id=horizon,
        projection=projection,
    )


def _retained_coordinate_response_payload(
    response: BoundRawCoordinateResponse,
) -> dict[str, object]:
    return {
        "bound_pair_semantic_sha256": response.bound_pair.semantic_sha256,
        "bound_pair_scientific_result_payload_sha256": (
            response.bound_pair.scientific_result_payload_sha256
        ),
        "bound_pair_attempt_artifact_sha256": (response.bound_pair.attempt_artifact_sha256),
        "pairing_id": response.pairing_id,
        "coordinate_id": response.coordinate_id,
        "active_set_id": response.active_set_id,
        "horizon_id": response.horizon_id,
        "reference_extraction": _extraction_payload(response.reference_extraction),
        "perturbed_extraction": _extraction_payload(response.perturbed_extraction),
        "paired_numerator": _paired_coordinate_payload(response.paired_numerator),
        "disposition_status": response.disposition_status,
        "binding_status": response.binding_status,
        "quantity_kind": response.quantity_kind,
        "directional_gain_computed": response.directional_gain_computed,
        "semantic_sha256": response.semantic_sha256,
        "scientific_result_payload_sha256": (response.scientific_result_payload_sha256),
        "attempt_artifact_sha256": response.attempt_artifact_sha256,
        "execution_authorized": response.execution_authorized,
    }


def _validate_coordinate_response_against_validated_pair(
    response: BoundRawCoordinateResponse,
) -> None:
    if type(response) is not BoundRawCoordinateResponse:
        raise TypeError("response must be exact BoundRawCoordinateResponse")
    BoundRawCoordinateResponse.__post_init__(response)
    projection = output_coordinates.build_scenario_active_sets(
        response.bound_pair.plan.topology_id,
        response.bound_pair.plan.perturbation_family,
        response.bound_pair.plan.anchor_id,
    )
    expected = _construct_bound_coordinate_response_trusted(
        response.bound_pair,
        coordinate_id=response.coordinate_id,
        active_set_id=response.active_set_id,
        horizon_id=response.horizon_id,
        projection=projection,
    )
    if response.bound_pair is not expected.bound_pair or (
        _retained_coordinate_response_payload(response)
        != _retained_coordinate_response_payload(expected)
    ):
        raise MCoreV02RawResponsePairingValidationError(
            "retained raw coordinate was not extracted from its validated bound outcomes"
        )


def validate_m_core_v02_bound_raw_coordinate_response(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    response: BoundRawCoordinateResponse,
) -> None:
    """Re-extract one cell from the two qualified outcomes and compare exactly."""

    if type(response) is not BoundRawCoordinateResponse:
        raise TypeError("response must be exact BoundRawCoordinateResponse")
    session = _validated_session(catalog_or_session)
    validate_m_core_v02_bound_raw_response_pair(session, response.bound_pair)
    _validate_coordinate_response_against_validated_pair(response)


def materialize_m_core_v02_bound_raw_coordinate_responses(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    pair: BoundRawResponsePair,
) -> tuple[BoundRawCoordinateResponse, ...]:
    """Materialize exactly 4 coordinates x 4 active sets x 4 horizons."""

    session = _validated_session(catalog_or_session)
    validate_m_core_v02_bound_raw_response_pair(session, pair)
    projection = output_coordinates.build_scenario_active_sets(
        pair.plan.topology_id,
        pair.plan.perturbation_family,
        pair.plan.anchor_id,
    )
    responses = tuple(
        _construct_bound_coordinate_response_trusted(
            pair,
            coordinate_id=coordinate,
            active_set_id=active_set,
            horizon_id=horizon,
            projection=projection,
        )
        for coordinate in COORDINATE_ORDER
        for active_set in ACTIVE_SET_ORDER
        for horizon in HORIZON_ORDER
    )
    if len(responses) != COORDINATE_RESPONSES_PER_PAIR:
        raise AssertionError("coordinate response count drifted")
    for response in responses:
        _validate_coordinate_response_against_validated_pair(response)
    return responses


def _norm_semantic_payload(
    response: BoundRawCoordinateResponse,
    *,
    norm_id: str,
    measurement_definition_id: str,
    measurement_definition_row_sha256: str,
) -> dict[str, object]:
    return {
        "configuration_sha256": M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256,
        "coordinate_response_semantic_sha256": response.semantic_sha256,
        "measurement_definition_id": measurement_definition_id,
        "measurement_definition_row_sha256": measurement_definition_row_sha256,
        "norm_id": norm_id,
        "quantity_kind": RAW_PAIRED_RESPONSE_NORM_NUMERATOR,
    }


@dataclass(frozen=True, slots=True)
class RawResponseNormMeasurement:
    coordinate_response: BoundRawCoordinateResponse
    measurement_definition_id: str
    measurement_definition_row_sha256: str
    norm_id: str
    measurement_status: str
    value: float | None
    quantity_kind: str
    directional_gain_computed: bool
    semantic_sha256: str
    scientific_result_payload_sha256: str
    attempt_artifact_sha256: str
    execution_authorized: bool

    def __post_init__(self) -> None:
        if type(self.coordinate_response) is not BoundRawCoordinateResponse:
            raise TypeError("coordinate_response must be exact BoundRawCoordinateResponse")
        BoundRawCoordinateResponse.__post_init__(self.coordinate_response)
        _identifier(
            self.measurement_definition_id,
            name="measurement.measurement_definition_id",
        )
        _hex64(
            self.measurement_definition_row_sha256,
            name="measurement.measurement_definition_row_sha256",
        )
        if _identifier(self.norm_id, name="measurement.norm_id") not in NORM_ORDER:
            raise ValueError("unknown measurement norm")
        expected_definition_id = (
            f"MEASUREMENT::{self.coordinate_response.coordinate_id}::{self.norm_id}::"
            f"{self.coordinate_response.active_set_id}::"
            f"{self.coordinate_response.horizon_id}"
        )
        if self.measurement_definition_id != expected_definition_id:
            raise MCoreV02RawResponsePairingValidationError(
                "norm measurement definition does not match its coordinate cell"
            )
        expected_status = self.coordinate_response.disposition_status
        if self.measurement_status != expected_status:
            raise MCoreV02RawResponsePairingValidationError(
                "norm measurement status drifted from its coordinate disposition"
            )
        expected_value = output_coordinates.paired_coordinate_response_norm(
            self.coordinate_response.paired_numerator,
            self.norm_id,
        )
        if expected_value is None:
            if self.value is not None:
                raise MCoreV02RawResponsePairingValidationError(
                    "structural norm measurement acquired numeric evidence"
                )
        elif (
            type(self.value) is not float
            or not math.isfinite(self.value)
            or self.value < 0.0
            or self.value.hex() != float(expected_value).hex()
            or (self.value == 0.0 and self.value.hex() != (0.0).hex())
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "raw paired-response norm value drifted or retained signed negative zero"
            )
        if (
            self.quantity_kind != RAW_PAIRED_RESPONSE_NORM_NUMERATOR
            or self.directional_gain_computed is not False
            or self.execution_authorized is not False
        ):
            raise MCoreV02RawResponsePairingValidationError(
                "norm measurement crossed the raw-numerator claim boundary"
            )
        semantic = _sha256(
            _canonical_bytes(
                _norm_semantic_payload(
                    self.coordinate_response,
                    norm_id=self.norm_id,
                    measurement_definition_id=self.measurement_definition_id,
                    measurement_definition_row_sha256=(self.measurement_definition_row_sha256),
                )
            )
        )
        if self.semantic_sha256 != semantic:
            raise MCoreV02RawResponsePairingValidationError(
                "norm measurement semantic digest drifted"
            )
        scientific = _sha256(
            _canonical_bytes(
                {
                    "semantic_sha256": semantic,
                    "coordinate_scientific_result_payload_sha256": (
                        self.coordinate_response.scientific_result_payload_sha256
                    ),
                    "measurement_status": self.measurement_status,
                    "value_binary64_hex": (None if self.value is None else self.value.hex()),
                }
            )
        )
        if self.scientific_result_payload_sha256 != scientific:
            raise MCoreV02RawResponsePairingValidationError(
                "norm measurement host-neutral scientific digest drifted"
            )
        attempt_artifact = _sha256(
            _canonical_bytes(
                {
                    "scientific_result_payload_sha256": scientific,
                    "coordinate_attempt_artifact_sha256": (
                        self.coordinate_response.attempt_artifact_sha256
                    ),
                }
            )
        )
        if self.attempt_artifact_sha256 != attempt_artifact:
            raise MCoreV02RawResponsePairingValidationError(
                "norm measurement attempt artifact digest drifted"
            )


def _construct_norm_measurement_trusted(
    response: BoundRawCoordinateResponse,
    *,
    norm_id: str,
    measurement_definition_id: str,
    measurement_definition_row_sha256: str,
) -> RawResponseNormMeasurement:
    raw_value = output_coordinates.paired_coordinate_response_norm(
        response.paired_numerator,
        norm_id,
    )
    value = None if raw_value is None else float(raw_value)
    if value == 0.0:
        value = 0.0
    semantic = _sha256(
        _canonical_bytes(
            _norm_semantic_payload(
                response,
                norm_id=norm_id,
                measurement_definition_id=measurement_definition_id,
                measurement_definition_row_sha256=measurement_definition_row_sha256,
            )
        )
    )
    scientific = _sha256(
        _canonical_bytes(
            {
                "semantic_sha256": semantic,
                "coordinate_scientific_result_payload_sha256": (
                    response.scientific_result_payload_sha256
                ),
                "measurement_status": response.disposition_status,
                "value_binary64_hex": None if value is None else value.hex(),
            }
        )
    )
    attempt_artifact = _sha256(
        _canonical_bytes(
            {
                "scientific_result_payload_sha256": scientific,
                "coordinate_attempt_artifact_sha256": response.attempt_artifact_sha256,
            }
        )
    )
    return RawResponseNormMeasurement(
        coordinate_response=response,
        measurement_definition_id=measurement_definition_id,
        measurement_definition_row_sha256=measurement_definition_row_sha256,
        norm_id=norm_id,
        measurement_status=response.disposition_status,
        value=value,
        quantity_kind=RAW_PAIRED_RESPONSE_NORM_NUMERATOR,
        directional_gain_computed=False,
        semantic_sha256=semantic,
        scientific_result_payload_sha256=scientific,
        attempt_artifact_sha256=attempt_artifact,
        execution_authorized=False,
    )


def construct_m_core_v02_raw_response_norm_measurement(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    response: BoundRawCoordinateResponse,
    *,
    norm_id: str,
) -> RawResponseNormMeasurement:
    """Construct one raw paired-numerator norm; never construct a gain."""

    session = _validated_session(catalog_or_session)
    if type(response) is not BoundRawCoordinateResponse:
        raise TypeError("response must be exact BoundRawCoordinateResponse")
    validate_m_core_v02_bound_raw_coordinate_response(session, response)
    norm = _identifier(norm_id, name="norm_id")
    if norm not in NORM_ORDER:
        raise ValueError("unknown norm_id")
    definition_id = (
        f"MEASUREMENT::{response.coordinate_id}::{norm}::"
        f"{response.active_set_id}::{response.horizon_id}"
    )
    row_sha = session.measurement_definition_by_id.get(definition_id)
    if row_sha is None:
        raise MCoreV02RawResponsePairingValidationError(
            "norm measurement does not resolve to one frozen definition"
        )
    return _construct_norm_measurement_trusted(
        response,
        norm_id=norm,
        measurement_definition_id=definition_id,
        measurement_definition_row_sha256=row_sha,
    )


def validate_m_core_v02_raw_response_norm_measurement(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    measurement: RawResponseNormMeasurement,
) -> None:
    """Recompute one norm from a fully re-extracted raw coordinate cell."""

    if type(measurement) is not RawResponseNormMeasurement:
        raise TypeError("measurement must be exact RawResponseNormMeasurement")
    session = _validated_session(catalog_or_session)
    validate_m_core_v02_bound_raw_coordinate_response(
        session,
        measurement.coordinate_response,
    )
    RawResponseNormMeasurement.__post_init__(measurement)
    matches = [
        (definition_id, row_sha)
        for definition_id, row_sha in session.measurement_definition_by_id.items()
        if definition_id == measurement.measurement_definition_id
    ]
    if len(matches) != 1:
        raise MCoreV02RawResponsePairingValidationError(
            "measurement definition is absent from the validated catalog"
        )
    expected = _construct_norm_measurement_trusted(
        measurement.coordinate_response,
        norm_id=measurement.norm_id,
        measurement_definition_id=matches[0][0],
        measurement_definition_row_sha256=matches[0][1],
    )
    for field in fields(RawResponseNormMeasurement):
        if field.name == "coordinate_response":
            if measurement.coordinate_response is not expected.coordinate_response:
                raise MCoreV02RawResponsePairingValidationError(
                    "measurement response object identity drifted"
                )
            continue
        if not _exact_evidence_equal(
            getattr(measurement, field.name),
            getattr(expected, field.name),
        ):
            raise MCoreV02RawResponsePairingValidationError(
                f"retained norm measurement drifted: {field.name}"
            )


def materialize_m_core_v02_raw_response_norm_measurements(
    catalog_or_session: (
        MCoreV02RawResponsePairingCatalog | ValidatedMCoreV02RawResponsePairingSession
    ),
    pair: BoundRawResponsePair,
) -> tuple[RawResponseNormMeasurement, ...]:
    """Materialize exactly the roster's 192 raw numerator norm rows."""

    session = _validated_session(catalog_or_session)
    responses = materialize_m_core_v02_bound_raw_coordinate_responses(session, pair)
    response_by_key = {
        (item.coordinate_id, item.active_set_id, item.horizon_id): item for item in responses
    }
    measurements: list[RawResponseNormMeasurement] = []
    for definition_id, row_sha in session.measurement_definition_by_id.items():
        parts = definition_id.split("::")
        if len(parts) != 5 or parts[0] != "MEASUREMENT":
            raise MCoreV02RawResponsePairingValidationError(
                "measurement definition id structure drifted"
            )
        coordinate_id, norm_id, active_set_id, horizon_id = parts[1:]
        response = response_by_key.get((coordinate_id, active_set_id, horizon_id))
        if response is None:
            raise MCoreV02RawResponsePairingValidationError(
                "measurement definition lacks its coordinate response"
            )
        measurements.append(
            _construct_norm_measurement_trusted(
                response,
                norm_id=norm_id,
                measurement_definition_id=definition_id,
                measurement_definition_row_sha256=row_sha,
            )
        )
    if len(measurements) != NORM_MEASUREMENTS_PER_PAIR:
        raise AssertionError("norm measurement count drifted")
    return tuple(measurements)


__all__ = [
    "ACTIVE_SET_ORDER",
    "BASE_LOGICAL_ROW_COUNT",
    "BASE_STRUCTURAL_NOT_APPLICABLE_COUNT",
    "BOUND",
    "BOUND_RAW_COORDINATE_RESPONSE_COUNT",
    "BoundRawCoordinateResponse",
    "BoundRawResponsePair",
    "CONTEXTUAL_STRUCTURAL_NOT_APPLICABLE_COUNT",
    "COORDINATE_ORDER",
    "COORDINATE_RESPONSES_PER_PAIR",
    "ContextualStructuralNotApplicable",
    "G3_POSITIVE_ANCHOR_COUNT",
    "G3_REFERENCE_SUPPORT_EXECUTION_UNIT_COUNT",
    "G3_ZERO_ALIAS_ANCHOR_COUNT",
    "GRID_ORDER",
    "HORIZON_ORDER",
    "LOGICAL_CONTEXT_MEASUREMENT_ROW_COUNT_INCLUDING_NA",
    "M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_PATH",
    "M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256",
    "M_CORE_V02_RAW_RESPONSE_PAIRING_STATUS",
    "MCoreV02RawResponsePairingCatalog",
    "MCoreV02RawResponsePairingConfigurationError",
    "MCoreV02RawResponsePairingContract",
    "MCoreV02RawResponsePairingValidationError",
    "NORM_MEASUREMENTS_PER_PAIR",
    "NORM_ORDER",
    "OPERATING_POINT_ORDER",
    "RAW_PAIRED_RESPONSE_NORM_NUMERATOR",
    "RAW_RESPONSE_NORM_MEASUREMENT_ROW_COUNT",
    "RAW_RESPONSE_PAIR_COUNT",
    "RESTRICTION_STRUCTURE_ORDER",
    "RawResponseNormMeasurement",
    "RawResponsePairPlan",
    "STANDARD_GRID_ORDER",
    "ValidatedMCoreV02RawResponsePairingSession",
    "bind_m_core_v02_raw_response_pair",
    "construct_m_core_v02_bound_raw_coordinate_response",
    "construct_m_core_v02_raw_response_norm_measurement",
    "construct_m_core_v02_raw_response_pairing_catalog",
    "load_m_core_v02_raw_response_pairing_contract",
    "materialize_m_core_v02_bound_raw_coordinate_responses",
    "materialize_m_core_v02_raw_response_norm_measurements",
    "open_m_core_v02_raw_response_pairing_session",
    "resolve_m_core_v02_raw_response_context",
    "validate_m_core_v02_bound_raw_response_pair",
    "validate_m_core_v02_bound_raw_coordinate_response",
    "validate_m_core_v02_raw_response_pairing_catalog",
    "validate_m_core_v02_raw_response_pairing_contract",
    "validate_m_core_v02_raw_response_norm_measurement",
]
