"""Result-neutral finite-amplitude input-norm evidence for M-Core v0.2.

This module reconstructs input contrasts only.  It neither accepts traffic
simulation responses nor constructs response ratios, envelopes, or gains.
Formal research execution remains held by the byte-bound configuration.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from pathlib import Path
from types import MappingProxyType

from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as phase1_roster
from cascade_pinn.mechanisms import m_core_v02_base_states as base_states
from cascade_pinn.mechanisms import m_core_v02_output_coordinates as output_coordinates
from cascade_pinn.mechanisms import m_core_v02_raw_response_pairing as raw_pairing

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_finite_amplitude_input_norms.json"
)
M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256 = (
    "64876d9caa8f1b42f1e2b5ab3ef768818c22cf92320d5ec3c30e6a42ea30d18d"
)
M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_STATUS = (
    "RESULT_NEUTRAL_INPUT_NORM_SOFTWARE_CONTRACT_FORMAL_RESEARCH_HELD"
)

MOVEMENT_CAPACITY_AMPLITUDE = "MOVEMENT_CAPACITY_AMPLITUDE"
INITIAL_STATE_PERTURBATION = "INITIAL_STATE_PERTURBATION"
EVENT_LOCATION_RELOCATION = "EVENT_LOCATION_RELOCATION"
EVENT_RECOVERY_PROFILE = "EVENT_RECOVERY_PROFILE"
BEHAVIOUR_PARAMETER_PERTURBATION = "BEHAVIOUR_PARAMETER_PERTURBATION"
FAMILY_ORDER = (
    MOVEMENT_CAPACITY_AMPLITUDE,
    INITIAL_STATE_PERTURBATION,
    EVENT_LOCATION_RELOCATION,
    EVENT_RECOVERY_PROFILE,
    BEHAVIOUR_PARAMETER_PERTURBATION,
)
NORM_ORDER = ("L1", "L2", "LINFINITY")

APPLICABLE = "APPLICABLE"
DEGENERATE = "DEGENERATE"
STRUCTURAL_NOT_APPLICABLE = "STRUCTURAL_NOT_APPLICABLE"
HELD = "HELD"
DISPOSITION_ORDER = (
    APPLICABLE,
    DEGENERATE,
    STRUCTURAL_NOT_APPLICABLE,
    HELD,
)

CAPACITY_PHYSICAL_VIEW_ID = "H4_PHYSICAL_NOMINAL_CAPACITY_LOSS_RATE"
CAPACITY_PHYSICAL_UNIT_ID = "MODEL_VEHICLES_PER_FROZEN_FREE_FLOW_LINK_TRAVEL_TIME"
CAPACITY_PHYSICAL_FLOOR_ID = "CAPACITY_PHYSICAL_RATE_FLOOR"
CAPACITY_SCALED_VIEW_ID = "H4_DIMENSIONLESS_FRACTIONAL_CAPACITY_LOSS"
CAPACITY_SCALED_UNIT_ID = "DIMENSIONLESS"
CAPACITY_SCALED_FLOOR_ID = "CAPACITY_FRACTIONAL_DIMENSIONLESS_FLOOR"
INITIAL_FIXED_DOMAIN_VIEW_ID = "T0_FIXED_UNION_JAM_STORAGE_NORMALIZED_DENSITY"
INITIAL_FIXED_DOMAIN_UNIT_ID = "DIMENSIONLESS"
INITIAL_FIXED_DOMAIN_FLOOR_ID = "INITIAL_FIXED_DOMAIN_DIMENSIONLESS_FLOOR"
INITIAL_SUPPORT_RMS_DIAGNOSTIC_VIEW_ID = "T0_DIRECTION_SUPPORT_JAM_MASS_RMS"
INITIAL_SUPPORT_RMS_DIAGNOSTIC_ROLE = "DIAGNOSTIC_ONLY_NOT_THE_FIXED_DOMAIN_INPUT_NORM"
UNAVAILABLE_VIEW_ID = "UNAVAILABLE_NOT_NUMERIC"
UNAVAILABLE_UNIT_ID = "UNDEFINED"

CAPACITY_PHYSICAL_FLOOR = 1.0e-12
CAPACITY_SCALED_FLOOR = 1.0e-12
INITIAL_FIXED_DOMAIN_FLOOR = 1.0e-12
FIXED_DOMAIN_JAM_STORAGE = 5.0
H4_START = 2.0
H4_END = 6.0

_GRID_RULE_ANALYTIC_PROFILES = (
    "capacity_location_and_recovery_norms_use_analytic_profiles_not_solver_quadrature"
)
_GRID_RULE_ACTIVITY_SWITCHES = (
    "finite_amplitude_allows_node_constraint_activity_switches_but_does_not_hide_them"
)
_GRID_RULE_FIXED_DOMAIN = (
    "initial_fixed_domain_is_independent_of_direction_support_topology_and_output_active_set"
)

_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_CONFIG_SHA_LITERAL = "64876d9caa8f1b42f1e2b5ab3ef768818c22cf92320d5ec3c30e6a42ea30d18d"
_UPSTREAM_BINDINGS = MappingProxyType(
    {
        "base_states_config_path": "configs/mechanisms/m_core_v02_base_states.json",
        "base_states_config_sha256": (
            "02bc819a57bb177493c1460df8302ba07f19c3522f6d0781534b05e3832d2f78"
        ),
        "output_coordinates_config_path": ("configs/mechanisms/m_core_v02_output_coordinates.json"),
        "output_coordinates_config_sha256": (
            "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce"
        ),
        "phase1_roster_config_path": (
            "configs/mechanisms/m_core_phase1_roster_development_v0.2.json"
        ),
        "phase1_roster_config_sha256": (
            "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220"
        ),
        "raw_response_pairing_config_path": (
            "configs/mechanisms/m_core_v02_raw_response_pairing.json"
        ),
        "raw_response_pairing_config_sha256": (
            "3f8f341e13827816c6dd36595a1cd00cbf7423e55a70a8cfab6cfda30dba92c0"
        ),
    }
)
_REFERENCE_CAPACITY = MappingProxyType(
    {
        "FEEDBACK_RETURN": 0.25,
        "MATCHED_BYPASS": 0.25,
        "PRIMARY_EXIT": 0.25,
        "UPSTREAM": 0.5,
    }
)
_HELD_REASON = MappingProxyType(
    {
        EVENT_LOCATION_RELOCATION: (
            "NO_DIRECT_POSITIVE_DOSE_LOCATION_PAIR_AND_COMMON_OUTPUT_PROJECTION_ARE_BOUND"
        ),
        EVENT_RECOVERY_PROFILE: "NO_DIRECT_POSITIVE_DOSE_RECOVERY_PAIR_IS_BOUND",
        BEHAVIOUR_PARAMETER_PERTURBATION: (
            "NO_RESULT_NEUTRAL_WITHIN_VERSION_BEHAVIOUR_PARAMETER_OR_POLICY_PROBE_METRIC_IS_FROZEN"
        ),
    }
)


class MCoreV02FiniteAmplitudeInputNormConfigurationError(ValueError):
    """The byte-bound input-norm configuration is invalid."""


class MCoreV02FiniteAmplitudeInputNormValidationError(ValueError):
    """Input-norm evidence failed exact reconstruction."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    document: dict[str, object] = {}
    for key, value in pairs:
        if key in document:
            raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
                f"duplicate JSON object key: {key!r}"
            )
        document[key] = value
    return document


def _deep_freeze_json(value: object, *, name: str) -> object:
    if type(value) is dict:
        return MappingProxyType(
            {key: _deep_freeze_json(item, name=f"{name}.{key}") for key, item in value.items()}
        )
    if type(value) is list:
        return tuple(
            _deep_freeze_json(item, name=f"{name}[{index}]") for index, item in enumerate(value)
        )
    if type(value) in (str, int, float, bool) or value is None:
        return value
    raise TypeError(f"{name} contains an unsupported JSON value")


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value.strip() != value:
        raise TypeError(f"{name} must be an exact non-empty canonical string")
    return value


def _hex64(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        raise TypeError(f"{name} must be a lowercase SHA-256 hex digest")
    return value


def _exact_nonnegative_float(value: object, *, name: str) -> float:
    if type(value) is not float or not math.isfinite(value) or value < 0.0:
        raise TypeError(f"{name} must be an exact finite nonnegative float")
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        raise TypeError(f"{name} must use canonical positive zero")
    return value


def _exact_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is float:
        return left.hex() == right.hex()  # type: ignore[union-attr]
    if type(left) in (list, tuple):
        return len(left) == len(right) and all(  # type: ignore[arg-type]
            _exact_equal(a, b)
            for a, b in zip(left, right, strict=True)  # type: ignore[arg-type]
        )
    if type(left) in _EXACT_MAPPING_TYPES:
        return set(left) == set(right) and all(  # type: ignore[arg-type]
            _exact_equal(left[key], right[key])
            for key in left  # type: ignore[index]
        )
    return left == right


def _validate_document(document: dict[str, object]) -> None:
    expected_top_level = {
        "claim_boundary",
        "dependency_binding",
        "disposition_contract",
        "disposition_order",
        "execution_authorized",
        "family_contracts",
        "family_order",
        "grid_and_activity_rules",
        "norm_order",
        "schema_version",
        "scientific_scope",
        "status",
    }
    if set(document) != expected_top_level:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration top-level key set drifted"
        )
    if (
        document["schema_version"] != "0.2.0"
        or document["status"] != M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_STATUS
        or document["execution_authorized"] is not False
        or tuple(document["family_order"]) != FAMILY_ORDER  # type: ignore[arg-type]
        or tuple(document["norm_order"]) != NORM_ORDER  # type: ignore[arg-type]
        or tuple(document["disposition_order"]) != DISPOSITION_ORDER  # type: ignore[arg-type]
    ):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration identity or order drifted"
        )
    if not _exact_equal(document["dependency_binding"], dict(_UPSTREAM_BINDINGS)):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "upstream dependency binding drifted"
        )
    claim = document["claim_boundary"]
    expected_claim = {
        "causal_effect_claimed": False,
        "directional_gain_computed": False,
        "empirical_evidence_claimed": False,
        "formal_research_execution_allowed": False,
        "output_response_accepted": False,
        "publication_readiness_claimed": False,
        "ratio_computed": False,
        "research_simulation_executed": False,
        "supremum_computed": False,
    }
    if not _exact_equal(claim, expected_claim):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "claim boundary must remain entirely false"
        )
    expected_disposition = {
        "APPLICABLE": (
            "positive mechanically reconstructed view-specific norm above its view-specific floor"
        ),
        "DEGENERATE": (
            "exact zero logical alias, or positive mechanically reconstructed "
            "view-specific norm at or below its view-specific floor; reason_id "
            "distinguishes the case and numerical ratios remain forbidden"
        ),
        "HELD": "independent executable contrast and numerical metric are not frozen",
        "STRUCTURAL_NOT_APPLICABLE": (
            "positive dose on a topology-dormant movement; no numerical norm"
        ),
        "failure_or_missing_is_not_degenerate": True,
        "positive_input_with_zero_output_remains_applicable": True,
    }
    if not _exact_equal(document["disposition_contract"], expected_disposition):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError("disposition semantics drifted")
    if not _exact_equal(
        document["scientific_scope"],
        {
            "domain": "urban_road_traffic_network_signal_control",
            "network_meaning": "road_transportation_network_only",
            "purpose": "result_neutral_finite_amplitude_input_contrast_norm_evidence_only",
        },
    ):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError("scientific scope drifted")
    if not _exact_equal(
        document["grid_and_activity_rules"],
        {
            _GRID_RULE_ANALYTIC_PROFILES: True,
            _GRID_RULE_ACTIVITY_SWITCHES: True,
            _GRID_RULE_FIXED_DOMAIN: True,
            "input_norm_scales_and_weights_may_not_be_selected_from_results": True,
            "node_constraint_activity_signature_is_not_an_output_projection_active_set": True,
            "same_semantic_input_norm_must_be_grid_invariant": True,
        },
    ):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError("grid or active-set rule drifted")
    families = document["family_contracts"]
    if type(families) is not dict or set(families) != set(FAMILY_ORDER):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError("family contracts drifted")
    capacity = families[MOVEMENT_CAPACITY_AMPLITUDE]
    initial = families[INITIAL_STATE_PERTURBATION]
    if type(capacity) is not dict or type(initial) is not dict:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "executable family contract is invalid"
        )
    if (
        set(capacity)
        != {
            "analytic_h4_factor",
            "event_location_reference_capacity",
            "event_target_movement_index_by_location",
            "h4_window",
            "movement_order",
            "non_target_event_loss",
            "norm_definition",
            "physical_view",
            "raw_integral_is_an_input_norm",
            "scaled_view",
            "signal_demand_and_receiving_supply_are_excluded",
            "status",
            "views_must_not_be_mixed",
        }
        or set(initial)
        != {
            "event_context_is_identity_only_and_excluded_from_norm",
            "fixed_domain",
            "norm_definition",
            "scaled_floor",
            "scaled_view_id",
            "state_difference_authority",
            "status",
            "support_normalized_rms_role",
        }
        or capacity.get("status") != "EXECUTABLE_INPUT_EVIDENCE_ONLY"
        or capacity.get("views_must_not_be_mixed") is not True
        or capacity.get("raw_integral_is_an_input_norm") is not False
        or not _exact_equal(capacity.get("h4_window"), [H4_START, H4_END])
        or not _exact_equal(
            capacity.get("event_location_reference_capacity"), dict(_REFERENCE_CAPACITY)
        )
        or not _exact_equal(
            capacity.get("movement_order"),
            [list(movement) for movement in output_coordinates.MOVEMENT_ORDER],
        )
        or not _exact_equal(
            capacity.get("event_target_movement_index_by_location"),
            {"FEEDBACK_RETURN": 2, "MATCHED_BYPASS": 3, "PRIMARY_EXIT": 4, "UPSTREAM": 0},
        )
        or capacity.get("non_target_event_loss") != "EXACT_POSITIVE_ZERO"
        or not _exact_equal(
            capacity.get("norm_definition"),
            {
                "L1": "mean_over_h4_of_absolute_fractional_nominal_capacity_loss",
                "L2": "root_mean_square_over_h4_of_fractional_nominal_capacity_loss",
                "LINFINITY": (
                    "essential_supremum_over_h4_of_absolute_fractional_nominal_capacity_loss"
                ),
            },
        )
        or capacity.get("signal_demand_and_receiving_supply_are_excluded") is not True
        or not _exact_equal(
            capacity.get("analytic_h4_factor"),
            {
                "L1": {"ABRUPT": "1/2", "LONG_LINEAR": "7/8", "SHORT_LINEAR": "5/8"},
                "L2": {
                    "ABRUPT": "sqrt(1/2)",
                    "LONG_LINEAR": "sqrt(19/24)",
                    "SHORT_LINEAR": "sqrt(7/12)",
                },
                "LINFINITY": {"ABRUPT": "1", "LONG_LINEAR": "1", "SHORT_LINEAR": "1"},
            },
        )
    ):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError("capacity input contract drifted")
    physical = capacity.get("physical_view")
    scaled = capacity.get("scaled_view")
    if type(physical) is not dict or type(scaled) is not dict:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError("capacity views are invalid")
    if not _exact_equal(
        physical,
        {
            "floor_id": CAPACITY_PHYSICAL_FLOOR_ID,
            "floor_value": CAPACITY_PHYSICAL_FLOOR,
            "unit_id": CAPACITY_PHYSICAL_UNIT_ID,
            "view_id": CAPACITY_PHYSICAL_VIEW_ID,
        },
    ) or not _exact_equal(
        scaled,
        {
            "floor_id": CAPACITY_SCALED_FLOOR_ID,
            "floor_value": CAPACITY_SCALED_FLOOR,
            "unit_id": CAPACITY_SCALED_UNIT_ID,
            "view_id": CAPACITY_SCALED_VIEW_ID,
        },
    ):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError("capacity view identity drifted")
    fixed = initial.get("fixed_domain")
    if (
        initial.get("status") != "EXECUTABLE_INPUT_EVIDENCE_ONLY"
        or initial.get("support_normalized_rms_role") != INITIAL_SUPPORT_RMS_DIAGNOSTIC_ROLE
        or type(fixed) is not dict
        or fixed.get("domain_id") != "MATCHED_UNION_ALL_ROAD_CELLS_FIXED_JAM_STORAGE"
        or fixed.get("link_order") != list(base_states.LINK_ORDER)
        or not _exact_equal(fixed.get("total_jam_storage"), FIXED_DOMAIN_JAM_STORAGE)
        or fixed.get("base_cells_per_link") != 4
        or not _exact_equal(fixed.get("jam_density"), output_coordinates.JAM_DENSITY)
        or not _exact_equal(
            fixed.get("lane_count_by_link"), {link_id: 1 for link_id in base_states.LINK_ORDER}
        )
        or not _exact_equal(
            fixed.get("length_by_link"),
            {link_id: 1.0 for link_id in base_states.LINK_ORDER},
        )
        or initial.get("event_context_is_identity_only_and_excluded_from_norm") is not True
        or initial.get("state_difference_authority")
        != "ACTUAL_BINARY64_PERTURBED_MINUS_BASE_STATE_DELIVERED_TO_TRAFFIC_SOLVER"
        or initial.get("scaled_view_id") != INITIAL_FIXED_DOMAIN_VIEW_ID
        or not _exact_equal(
            initial.get("scaled_floor"),
            {
                "floor_id": INITIAL_FIXED_DOMAIN_FLOOR_ID,
                "unit_id": INITIAL_FIXED_DOMAIN_UNIT_ID,
                "value": INITIAL_FIXED_DOMAIN_FLOOR,
            },
        )
        or not _exact_equal(
            initial.get("norm_definition"),
            {
                "L1": (
                    "sum_fixed_domain_jam_mass_times_abs_delta_rho_over_rho_jam_"
                    "divided_by_total_jam_storage"
                ),
                "L2": (
                    "sqrt_sum_fixed_domain_jam_mass_times_squared_delta_rho_over_rho_"
                    "jam_divided_by_total_jam_storage"
                ),
                "LINFINITY": "max_abs_delta_rho_over_rho_jam_on_fixed_domain",
            },
        )
    ):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "initial fixed-domain contract drifted"
        )
    expected_held = {
        EVENT_LOCATION_RELOCATION: {
            "categorical_id_numeric_encoding_allowed": False,
            "contrast_status": HELD,
            "held_reason": _HELD_REASON[EVENT_LOCATION_RELOCATION],
            "required_invariants": [
                "positive_capacity_dose",
                "recovery_profile",
                "event_timing",
                "behaviour_version",
                "demand",
                "control_context",
                "random_numbers",
            ],
        },
        EVENT_RECOVERY_PROFILE: {
            "categorical_id_numeric_encoding_allowed": False,
            "contrast_status": HELD,
            "held_reason": _HELD_REASON[EVENT_RECOVERY_PROFILE],
            "required_invariants": [
                "positive_capacity_dose",
                "event_location",
                "event_onset",
                "behaviour_version",
                "demand",
                "control_context",
                "random_numbers",
            ],
        },
        BEHAVIOUR_PARAMETER_PERTURBATION: {
            "behaviour_version_is_a_paired_invariant": True,
            "categorical_id_numeric_encoding_allowed": False,
            "contrast_status": HELD,
            "held_reason": _HELD_REASON[BEHAVIOUR_PARAMETER_PERTURBATION],
            "required_coordinate": (
                "COMMON_ACTION_PROBABILITY_FIELD_ON_A_RESULT_NEUTRAL_FROZEN_PROBE_PANEL"
            ),
        },
    }
    for family_id, expected in expected_held.items():
        if not _exact_equal(families[family_id], expected):
            raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
                f"held family contract drifted: {family_id}"
            )


def _validate_upstream_bindings() -> None:
    constants = {
        "base_states_config_sha256": base_states.M_CORE_V02_BASE_STATES_CONFIG_SHA256,
        "output_coordinates_config_sha256": (
            output_coordinates.M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256
        ),
        "phase1_roster_config_sha256": phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256,
        "raw_response_pairing_config_sha256": (
            raw_pairing.M_CORE_V02_RAW_RESPONSE_PAIRING_CONFIG_SHA256
        ),
    }
    for key, observed in constants.items():
        if observed != _UPSTREAM_BINDINGS[key]:
            raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
                f"upstream module constant drifted: {key}"
            )
    for key in (
        "base_states",
        "output_coordinates",
        "phase1_roster",
        "raw_response_pairing",
    ):
        path = (PROJECT_ROOT / _UPSTREAM_BINDINGS[f"{key}_config_path"]).resolve(strict=True)
        observed = _sha256(path.read_bytes())
        if observed != _UPSTREAM_BINDINGS[f"{key}_config_sha256"]:
            raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
                f"upstream configuration bytes drifted: {key}"
            )


@dataclass(frozen=True, slots=True)
class MCoreV02FiniteAmplitudeInputNormContract:
    path: Path
    sha256: str
    document: Mapping[str, object]

    def __post_init__(self) -> None:
        if type(self) is not MCoreV02FiniteAmplitudeInputNormContract:
            raise TypeError("contract must have the exact contract type")
        if self.path != M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH:
            raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
                "contract path is not the canonical exact path"
            )
        if self.sha256 != M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256:
            raise MCoreV02FiniteAmplitudeInputNormConfigurationError("contract SHA-256 drifted")
        if type(self.document) is not _MAPPING_PROXY_TYPE:
            raise TypeError("contract document must be deeply frozen")


def load_m_core_v02_finite_amplitude_input_norm_contract(
    config_path: str | Path = M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH,
) -> MCoreV02FiniteAmplitudeInputNormContract:
    """Load the canonical byte-bound, result-neutral input-norm contract."""

    path = Path(config_path).resolve(strict=True)
    if path != M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration must be loaded from the canonical exact path"
        )
    raw = path.read_bytes()
    if _sha256(raw) != _CONFIG_SHA_LITERAL or _CONFIG_SHA_LITERAL != (
        M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256
    ):
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration bytes or runtime digest identity drifted"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration is not UTF-8"
        ) from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration is not NFC-normalized"
        )
    try:
        document = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration is not valid JSON"
        ) from exc
    if type(document) is not dict:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration root must be an object"
        )
    if _canonical_bytes(document) != raw:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "configuration is not canonical JSON plus one LF"
        )
    _validate_document(document)
    _validate_upstream_bindings()
    return MCoreV02FiniteAmplitudeInputNormContract(
        path,
        _CONFIG_SHA_LITERAL,
        _deep_freeze_json(document, name="document"),  # type: ignore[arg-type]
    )


def validate_m_core_v02_finite_amplitude_input_norm_contract(contract: object) -> None:
    if type(contract) is not MCoreV02FiniteAmplitudeInputNormContract:
        raise TypeError("contract must have the exact contract type")
    MCoreV02FiniteAmplitudeInputNormContract.__post_init__(contract)
    current = load_m_core_v02_finite_amplitude_input_norm_contract(contract.path)
    if current.sha256 != contract.sha256 or current.document != contract.document:
        raise MCoreV02FiniteAmplitudeInputNormConfigurationError(
            "retained contract disagrees with canonical bytes"
        )


def _evidence_digest(type_id: str, payload: Mapping[str, object]) -> str:
    return _sha256(_canonical_bytes({"evidence_type_id": type_id, **dict(payload)}))


def _validate_disposition_value(
    disposition: str,
    value: float | None,
    floor_value: float,
    reason_id: str,
) -> None:
    _identifier(disposition, name="disposition")
    _identifier(reason_id, name="reason_id")
    if disposition == STRUCTURAL_NOT_APPLICABLE:
        if value is not None or reason_id != "POSITIVE_DOSE_ON_TOPOLOGY_DORMANT_MOVEMENT":
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "structural N/A must have no numerical norm"
            )
        return
    if value is None:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "non-structural input evidence requires a numerical norm"
        )
    numeric = _exact_nonnegative_float(value, name="value")
    if disposition == DEGENERATE:
        zero_alias = numeric.hex() == (0.0).hex() and reason_id == "EXACT_ZERO_LOGICAL_ALIAS"
        floored = (
            numeric > 0.0
            and numeric <= floor_value
            and reason_id == ("POSITIVE_MECHANICAL_NORM_AT_OR_BELOW_VIEW_FLOOR")
        )
        if not (zero_alias or floored):
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "degenerate evidence is neither an exact zero alias nor a positive floored norm"
            )
    elif disposition == APPLICABLE:
        if numeric <= floor_value or reason_id != "POSITIVE_MECHANICAL_NORM_ABOVE_VIEW_FLOOR":
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "applicable evidence is inconsistent with its view-specific floor"
            )
    else:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "capacity or initial evidence has an invalid disposition"
        )


def _capacity_payload(
    record: CapacityPhysicalInputNorm | CapacityScaledInputNorm,
) -> dict[str, object]:
    return {
        "configuration_sha256": record.configuration_sha256,
        "contrast_id": record.contrast_id,
        "disposition": record.disposition,
        "epsilon_label": record.epsilon_label,
        "epsilon_milli": record.epsilon_milli,
        "event_location_id": record.event_location_id,
        "execution_authorized": record.execution_authorized,
        "family_id": record.family_id,
        "floor_id": record.floor_id,
        "floor_value_hex": record.floor_value.hex(),
        "norm_id": record.norm_id,
        "reason_id": record.reason_id,
        "recovery_id": record.recovery_id,
        "scientific_sample": record.scientific_sample,
        "solver_grid_id": record.solver_grid_id,
        "source_context_id": record.source_context_id,
        "source_semantic_sha256": record.source_semantic_sha256,
        "unit_id": record.unit_id,
        "value_hex": None if record.value is None else record.value.hex(),
        "view_id": record.view_id,
    }


@dataclass(frozen=True, slots=True)
class CapacityPhysicalInputNorm:
    configuration_sha256: str
    source_context_id: str
    source_semantic_sha256: str
    contrast_id: str
    family_id: str
    event_location_id: str
    recovery_id: str
    epsilon_label: str
    epsilon_milli: int
    solver_grid_id: str
    norm_id: str
    disposition: str
    view_id: str
    unit_id: str
    floor_id: str
    floor_value: float
    value: float | None
    reason_id: str
    scientific_sample: bool
    execution_authorized: bool
    content_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        if type(self) is not CapacityPhysicalInputNorm:
            raise TypeError("physical capacity evidence must have the exact type")
        _validate_capacity_common(self)
        if (
            self.view_id != CAPACITY_PHYSICAL_VIEW_ID
            or self.unit_id != CAPACITY_PHYSICAL_UNIT_ID
            or self.floor_id != CAPACITY_PHYSICAL_FLOOR_ID
            or self.floor_value.hex() != CAPACITY_PHYSICAL_FLOOR.hex()
        ):
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "physical capacity view identity drifted"
            )
        object.__setattr__(
            self,
            "content_sha256",
            _evidence_digest("CAPACITY_PHYSICAL_INPUT_NORM", _capacity_payload(self)),
        )


@dataclass(frozen=True, slots=True)
class CapacityScaledInputNorm:
    configuration_sha256: str
    source_context_id: str
    source_semantic_sha256: str
    contrast_id: str
    family_id: str
    event_location_id: str
    recovery_id: str
    epsilon_label: str
    epsilon_milli: int
    solver_grid_id: str
    norm_id: str
    disposition: str
    view_id: str
    unit_id: str
    floor_id: str
    floor_value: float
    value: float | None
    reason_id: str
    scientific_sample: bool
    execution_authorized: bool
    content_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        if type(self) is not CapacityScaledInputNorm:
            raise TypeError("scaled capacity evidence must have the exact type")
        _validate_capacity_common(self)
        if (
            self.view_id != CAPACITY_SCALED_VIEW_ID
            or self.unit_id != CAPACITY_SCALED_UNIT_ID
            or self.floor_id != CAPACITY_SCALED_FLOOR_ID
            or self.floor_value.hex() != CAPACITY_SCALED_FLOOR.hex()
        ):
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "scaled capacity view identity drifted"
            )
        object.__setattr__(
            self,
            "content_sha256",
            _evidence_digest("CAPACITY_SCALED_INPUT_NORM", _capacity_payload(self)),
        )


def _validate_capacity_common(record: CapacityPhysicalInputNorm | CapacityScaledInputNorm) -> None:
    if record.configuration_sha256 != M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "capacity evidence configuration digest drifted"
        )
    for name in (
        "source_context_id",
        "contrast_id",
        "family_id",
        "event_location_id",
        "recovery_id",
        "epsilon_label",
        "solver_grid_id",
        "norm_id",
        "disposition",
        "view_id",
        "unit_id",
        "floor_id",
        "reason_id",
    ):
        _identifier(getattr(record, name), name=f"capacity.{name}")
    _hex64(record.source_semantic_sha256, name="capacity.source_semantic_sha256")
    if record.family_id != MOVEMENT_CAPACITY_AMPLITUDE:
        raise MCoreV02FiniteAmplitudeInputNormValidationError("capacity family identity drifted")
    if (
        record.event_location_id not in _REFERENCE_CAPACITY
        or record.recovery_id not in ("ABRUPT", "SHORT_LINEAR", "LONG_LINEAR")
        or record.solver_grid_id not in raw_pairing.GRID_ORDER
        or record.norm_id not in NORM_ORDER
    ):
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "capacity location, recovery, grid, or norm identity drifted"
        )
    if type(record.epsilon_milli) is not int or isinstance(record.epsilon_milli, bool):
        raise TypeError("capacity epsilon_milli must be an exact integer")
    if record.epsilon_milli < 0 or record.epsilon_label != f"{record.epsilon_milli / 1000.0:.3f}":
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "capacity epsilon label and milli disagree"
        )
    expected_contrast_id = (
        f"INPUT_CONTRAST::{record.source_context_id}::VIEW::{record.view_id}::"
        f"UNIT::{record.unit_id}::NORM::{record.norm_id}"
    )
    if record.contrast_id != expected_contrast_id:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "capacity contrast slot identity drifted"
        )
    floor_value = _exact_nonnegative_float(record.floor_value, name="capacity.floor_value")
    _validate_disposition_value(record.disposition, record.value, floor_value, record.reason_id)
    if record.scientific_sample is not False or record.execution_authorized is not False:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "input evidence crossed its held claim boundary"
        )


def _initial_payload(record: InitialFixedDomainInputNorm) -> dict[str, object]:
    return {
        "base_state_id": record.base_state_id,
        "configuration_sha256": record.configuration_sha256,
        "context_capacity_epsilon_label": record.context_capacity_epsilon_label,
        "context_capacity_epsilon_milli": record.context_capacity_epsilon_milli,
        "contrast_id": record.contrast_id,
        "diagnostic_role_id": record.diagnostic_role_id,
        "diagnostic_view_id": record.diagnostic_view_id,
        "direction_id": record.direction_id,
        "disposition": record.disposition,
        "epsilon_label": record.epsilon_label,
        "epsilon_milli": record.epsilon_milli,
        "event_context_id": record.event_context_id,
        "execution_authorized": record.execution_authorized,
        "family_id": record.family_id,
        "fixed_domain_id": record.fixed_domain_id,
        "floor_id": record.floor_id,
        "floor_value_hex": record.floor_value.hex(),
        "logical_event_location_id": record.logical_event_location_id,
        "logical_recovery_id": record.logical_recovery_id,
        "norm_id": record.norm_id,
        "operating_point_id": record.operating_point_id,
        "reason_id": record.reason_id,
        "restriction_structure_id": record.restriction_structure_id,
        "scientific_sample": record.scientific_sample,
        "solver_grid_id": record.solver_grid_id,
        "source_context_id": record.source_context_id,
        "source_semantic_sha256": record.source_semantic_sha256,
        "support_rms_l2_diagnostic_hex": record.support_rms_l2_diagnostic.hex(),
        "topology_id": record.topology_id,
        "unit_id": record.unit_id,
        "value_hex": record.value.hex(),
        "view_id": record.view_id,
    }


@dataclass(frozen=True, slots=True)
class InitialFixedDomainInputNorm:
    configuration_sha256: str
    source_context_id: str
    source_semantic_sha256: str
    contrast_id: str
    family_id: str
    topology_id: str
    base_state_id: str
    direction_id: str
    event_context_id: str
    logical_event_location_id: str
    logical_recovery_id: str
    context_capacity_epsilon_label: str
    context_capacity_epsilon_milli: int
    restriction_structure_id: str
    operating_point_id: str
    epsilon_label: str
    epsilon_milli: int
    solver_grid_id: str
    norm_id: str
    disposition: str
    fixed_domain_id: str
    view_id: str
    unit_id: str
    floor_id: str
    floor_value: float
    value: float
    support_rms_l2_diagnostic: float
    diagnostic_view_id: str
    diagnostic_role_id: str
    reason_id: str
    scientific_sample: bool
    execution_authorized: bool
    content_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        if type(self) is not InitialFixedDomainInputNorm:
            raise TypeError("initial evidence must have the exact type")
        if self.configuration_sha256 != M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256:
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "initial evidence configuration digest drifted"
            )
        for name in (
            "source_context_id",
            "contrast_id",
            "family_id",
            "topology_id",
            "base_state_id",
            "direction_id",
            "event_context_id",
            "logical_event_location_id",
            "logical_recovery_id",
            "context_capacity_epsilon_label",
            "restriction_structure_id",
            "operating_point_id",
            "epsilon_label",
            "solver_grid_id",
            "norm_id",
            "disposition",
            "fixed_domain_id",
            "view_id",
            "unit_id",
            "floor_id",
            "diagnostic_view_id",
            "diagnostic_role_id",
            "reason_id",
        ):
            _identifier(getattr(self, name), name=f"initial.{name}")
        _hex64(self.source_semantic_sha256, name="initial.source_semantic_sha256")
        if (
            self.family_id != INITIAL_STATE_PERTURBATION
            or self.topology_id not in output_coordinates.TOPOLOGY_ORDER
            or self.base_state_id not in base_states.BASE_STATE_IDS
            or self.direction_id not in base_states.DIRECTION_IDS
            or self.event_context_id not in ("NO_EVENT", "FIXED_CAPACITY_EVENT_EPSILON_0_500")
            or self.solver_grid_id not in raw_pairing.GRID_ORDER
            or self.restriction_structure_id not in raw_pairing.RESTRICTION_STRUCTURE_ORDER
            or self.operating_point_id not in raw_pairing.OPERATING_POINT_ORDER
            or self.norm_id not in NORM_ORDER
            or self.fixed_domain_id != "MATCHED_UNION_ALL_ROAD_CELLS_FIXED_JAM_STORAGE"
            or self.view_id != INITIAL_FIXED_DOMAIN_VIEW_ID
            or self.unit_id != INITIAL_FIXED_DOMAIN_UNIT_ID
            or self.floor_id != INITIAL_FIXED_DOMAIN_FLOOR_ID
            or self.floor_value.hex() != INITIAL_FIXED_DOMAIN_FLOOR.hex()
            or self.diagnostic_view_id != INITIAL_SUPPORT_RMS_DIAGNOSTIC_VIEW_ID
            or self.diagnostic_role_id != INITIAL_SUPPORT_RMS_DIAGNOSTIC_ROLE
        ):
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "initial view, family, or fixed-domain identity drifted"
            )
        if type(self.epsilon_milli) is not int or isinstance(self.epsilon_milli, bool):
            raise TypeError("initial epsilon_milli must be an exact integer")
        if type(self.context_capacity_epsilon_milli) is not int or isinstance(
            self.context_capacity_epsilon_milli, bool
        ):
            raise TypeError("initial context capacity epsilon_milli must be an exact integer")
        if self.epsilon_milli < 0 or self.epsilon_label != f"{self.epsilon_milli / 1000.0:.3f}":
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "initial epsilon label and milli disagree"
            )
        if (
            self.context_capacity_epsilon_milli < 0
            or self.context_capacity_epsilon_label
            != f"{self.context_capacity_epsilon_milli / 1000.0:.3f}"
        ):
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "initial context capacity epsilon label and milli disagree"
            )
        if self.event_context_id == "NO_EVENT":
            expected_event_identity = ("NO_EVENT", "NO_EVENT", 0)
        else:
            expected_event_identity = (
                self.logical_event_location_id,
                self.logical_recovery_id,
                500,
            )
            if (
                self.logical_event_location_id not in _REFERENCE_CAPACITY
                or self.logical_recovery_id not in ("ABRUPT", "SHORT_LINEAR", "LONG_LINEAR")
            ):
                raise MCoreV02FiniteAmplitudeInputNormValidationError(
                    "initial fixed-event categorical identity drifted"
                )
        if (
            self.logical_event_location_id,
            self.logical_recovery_id,
            self.context_capacity_epsilon_milli,
        ) != expected_event_identity:
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "initial event-context identity disagrees with its frozen capacity context"
            )
        expected_contrast_id = (
            f"INPUT_CONTRAST::{self.source_context_id}::VIEW::{self.view_id}::"
            f"UNIT::{self.unit_id}::NORM::{self.norm_id}"
        )
        if self.contrast_id != expected_contrast_id:
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "initial contrast slot identity drifted"
            )
        value = _exact_nonnegative_float(self.value, name="initial.value")
        diagnostic = _exact_nonnegative_float(
            self.support_rms_l2_diagnostic,
            name="initial.support_rms_l2_diagnostic",
        )
        _validate_disposition_value(self.disposition, value, self.floor_value, self.reason_id)
        if (
            self.disposition == DEGENERATE
            and self.reason_id == "EXACT_ZERO_LOGICAL_ALIAS"
            and diagnostic.hex() != (0.0).hex()
        ):
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "zero initial alias retained a nonzero support diagnostic"
            )
        if self.scientific_sample is not False or self.execution_authorized is not False:
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "initial input evidence crossed its held claim boundary"
            )
        object.__setattr__(
            self,
            "content_sha256",
            _evidence_digest("INITIAL_FIXED_DOMAIN_INPUT_NORM", _initial_payload(self)),
        )


@dataclass(frozen=True, slots=True)
class UnavailableInputNorm:
    configuration_sha256: str
    family_id: str
    norm_id: str
    disposition: str
    view_id: str
    unit_id: str
    value: None
    reason_id: str
    categorical_id_numeric_encoding_allowed: bool
    scientific_sample: bool
    execution_authorized: bool
    content_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        if type(self) is not UnavailableInputNorm:
            raise TypeError("unavailable evidence must have the exact type")
        if self.configuration_sha256 != M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256:
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "unavailable evidence configuration digest drifted"
            )
        if (
            self.family_id not in _HELD_REASON
            or self.norm_id not in NORM_ORDER
            or self.disposition != HELD
            or self.view_id != UNAVAILABLE_VIEW_ID
            or self.unit_id != UNAVAILABLE_UNIT_ID
            or self.value is not None
            or self.reason_id != _HELD_REASON[self.family_id]
            or self.categorical_id_numeric_encoding_allowed is not False
            or self.scientific_sample is not False
            or self.execution_authorized is not False
        ):
            raise MCoreV02FiniteAmplitudeInputNormValidationError(
                "held input family acquired a numerical metric or execution status"
            )
        payload = {
            "categorical_id_numeric_encoding_allowed": False,
            "configuration_sha256": self.configuration_sha256,
            "disposition": self.disposition,
            "execution_authorized": False,
            "family_id": self.family_id,
            "norm_id": self.norm_id,
            "reason_id": self.reason_id,
            "scientific_sample": False,
            "unit_id": self.unit_id,
            "value": None,
            "view_id": self.view_id,
        }
        object.__setattr__(
            self,
            "content_sha256",
            _evidence_digest("UNAVAILABLE_INPUT_NORM", payload),
        )


def _same_dataclass_content(left: object, right: object) -> bool:
    if type(left) is not type(right) or not hasattr(left, "__dataclass_fields__"):
        return False
    return all(
        _exact_equal(getattr(left, item.name), getattr(right, item.name)) for item in fields(left)
    )


def _canonical_raw_context(
    catalog_or_session: (
        raw_pairing.MCoreV02RawResponsePairingCatalog
        | raw_pairing.ValidatedMCoreV02RawResponsePairingSession
    ),
    context: raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable,
) -> raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable:
    if type(context) is raw_pairing.RawResponsePairPlan:
        raw_pairing.RawResponsePairPlan.__post_init__(context)
    elif type(context) is raw_pairing.ContextualStructuralNotApplicable:
        raw_pairing.ContextualStructuralNotApplicable.__post_init__(context)
    else:
        raise TypeError("context must be an exact raw pair plan or structural N/A context")
    canonical = raw_pairing.resolve_m_core_v02_raw_response_context(
        catalog_or_session,
        context.logical_scenario_id,
        solver_grid_id=context.solver_grid_id,
        restriction_structure_id=context.restriction_structure_id,
        operating_point_id=context.operating_point_id,
    )
    if not _same_dataclass_content(context, canonical):
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "input context disagrees with the fully validated raw-pair catalog"
        )
    return canonical


def _norm_id(value: object) -> str:
    norm = _identifier(value, name="norm_id")
    if norm not in NORM_ORDER:
        raise ValueError("unknown norm_id")
    return norm


def _capacity_factor(norm_id: str, recovery_id: str) -> float:
    if recovery_id not in ("ABRUPT", "SHORT_LINEAR", "LONG_LINEAR"):
        raise ValueError("unknown recovery_id")
    if norm_id == "L1":
        return {"ABRUPT": 0.5, "SHORT_LINEAR": 0.625, "LONG_LINEAR": 0.875}[recovery_id]
    if norm_id == "L2":
        return output_coordinates.capacity_h4_rms_factor(recovery_id)
    if norm_id == "LINFINITY":
        return 1.0
    raise ValueError("unknown norm_id")


def _capacity_context_fields(
    context: raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable,
) -> tuple[str, str, str, int, str, str]:
    source_context_id = (
        context.pairing_id
        if type(context) is raw_pairing.RawResponsePairPlan
        else context.context_id
    )
    return (
        source_context_id,
        context.semantic_sha256,
        context.epsilon_label,
        context.epsilon_milli,
        context.logical_event_location_id,
        context.logical_recovery_id,
    )


def _capacity_value_and_disposition(
    context: raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable,
    *,
    norm_id: str,
    physical: bool,
) -> tuple[float | None, str, str]:
    if context.perturbation_family != "MOVEMENT_CAPACITY_LOSS":
        raise ValueError("capacity constructor requires a capacity raw-pair context")
    if type(context) is raw_pairing.ContextualStructuralNotApplicable:
        return None, STRUCTURAL_NOT_APPLICABLE, "POSITIVE_DOSE_ON_TOPOLOGY_DORMANT_MOVEMENT"
    dose = context.epsilon
    if context.zero_alias:
        return 0.0, DEGENERATE, "EXACT_ZERO_LOGICAL_ALIAS"
    factor = _capacity_factor(norm_id, context.logical_recovery_id)
    scaled_value = dose * factor
    value = (
        _REFERENCE_CAPACITY[context.logical_event_location_id] * scaled_value
        if physical
        else scaled_value
    )
    floor_value = CAPACITY_PHYSICAL_FLOOR if physical else CAPACITY_SCALED_FLOOR
    if value <= floor_value:
        return (
            value,
            DEGENERATE,
            "POSITIVE_MECHANICAL_NORM_AT_OR_BELOW_VIEW_FLOOR",
        )
    return value, APPLICABLE, "POSITIVE_MECHANICAL_NORM_ABOVE_VIEW_FLOOR"


def _capacity_record_kwargs(
    context: raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable,
    norm_id: str,
    *,
    physical: bool,
) -> dict[str, object]:
    source_context_id, semantic, epsilon_label, epsilon_milli, location, recovery = (
        _capacity_context_fields(context)
    )
    value, disposition, reason = _capacity_value_and_disposition(
        context,
        norm_id=norm_id,
        physical=physical,
    )
    view_id = CAPACITY_PHYSICAL_VIEW_ID if physical else CAPACITY_SCALED_VIEW_ID
    unit_id = CAPACITY_PHYSICAL_UNIT_ID if physical else CAPACITY_SCALED_UNIT_ID
    return {
        "configuration_sha256": M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256,
        "source_context_id": source_context_id,
        "source_semantic_sha256": semantic,
        "contrast_id": (
            f"INPUT_CONTRAST::{source_context_id}::VIEW::{view_id}::"
            f"UNIT::{unit_id}::NORM::{norm_id}"
        ),
        "family_id": MOVEMENT_CAPACITY_AMPLITUDE,
        "event_location_id": location,
        "recovery_id": recovery,
        "epsilon_label": epsilon_label,
        "epsilon_milli": epsilon_milli,
        "solver_grid_id": context.solver_grid_id,
        "norm_id": norm_id,
        "disposition": disposition,
        "value": value,
        "reason_id": reason,
        "scientific_sample": False,
        "execution_authorized": False,
    }


def construct_m_core_v02_capacity_physical_input_norm(
    catalog_or_session: (
        raw_pairing.MCoreV02RawResponsePairingCatalog
        | raw_pairing.ValidatedMCoreV02RawResponsePairingSession
    ),
    context: raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable,
    norm_id: str,
) -> CapacityPhysicalInputNorm:
    """Reconstruct the physical H4 capacity-loss-rate norm from a canonical context."""

    load_m_core_v02_finite_amplitude_input_norm_contract()
    canonical = _canonical_raw_context(catalog_or_session, context)
    norm = _norm_id(norm_id)
    kwargs = _capacity_record_kwargs(canonical, norm, physical=True)
    return CapacityPhysicalInputNorm(
        **kwargs,  # type: ignore[arg-type]
        view_id=CAPACITY_PHYSICAL_VIEW_ID,
        unit_id=CAPACITY_PHYSICAL_UNIT_ID,
        floor_id=CAPACITY_PHYSICAL_FLOOR_ID,
        floor_value=CAPACITY_PHYSICAL_FLOOR,
    )


def construct_m_core_v02_capacity_scaled_input_norm(
    catalog_or_session: (
        raw_pairing.MCoreV02RawResponsePairingCatalog
        | raw_pairing.ValidatedMCoreV02RawResponsePairingSession
    ),
    context: raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable,
    norm_id: str,
) -> CapacityScaledInputNorm:
    """Reconstruct the dimensionless fractional H4 capacity-loss norm."""

    load_m_core_v02_finite_amplitude_input_norm_contract()
    canonical = _canonical_raw_context(catalog_or_session, context)
    norm = _norm_id(norm_id)
    kwargs = _capacity_record_kwargs(canonical, norm, physical=False)
    return CapacityScaledInputNorm(
        **kwargs,  # type: ignore[arg-type]
        view_id=CAPACITY_SCALED_VIEW_ID,
        unit_id=CAPACITY_SCALED_UNIT_ID,
        floor_id=CAPACITY_SCALED_FLOOR_ID,
        floor_value=CAPACITY_SCALED_FLOOR,
    )


def _fixed_domain_initial_norm(
    base: base_states.MCoreV02BaseState,
    perturbed: base_states.MCoreV02InitialStatePerturbation,
    norm_id: str,
) -> float:
    if base.solver_grid_id != perturbed.solver_grid_id:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "initial base and perturbation grids disagree"
        )
    normalized_values: list[float] = []
    weighted_terms: list[float] = []
    power = 1 if norm_id == "L1" else 2
    for link_id in base_states.LINK_ORDER:
        delta = perturbed.densities[link_id] - base.densities[link_id]
        for item in delta:
            normalized = float(item) / output_coordinates.JAM_DENSITY
            normalized_values.append(abs(normalized))
            if norm_id != "LINFINITY":
                cell_jam_mass = output_coordinates.JAM_DENSITY * base.dx
                weighted_terms.append(cell_jam_mass * abs(normalized) ** power)
    if norm_id == "LINFINITY":
        return max(normalized_values, default=0.0)
    moment = math.fsum(weighted_terms) / FIXED_DOMAIN_JAM_STORAGE
    return moment if norm_id == "L1" else math.sqrt(moment)


def _initial_record_from_plan(
    plan: raw_pairing.RawResponsePairPlan,
    norm_id: str,
) -> InitialFixedDomainInputNorm:
    if plan.perturbation_family != "INITIAL_STATE_PERTURBATION":
        raise ValueError("initial constructor requires an initial-state raw-pair plan")
    if plan.zero_alias:
        value = 0.0
        support_diagnostic = 0.0
        disposition = DEGENERATE
        reason = "EXACT_ZERO_LOGICAL_ALIAS"
    else:
        base = base_states.construct_m_core_v02_base_state(plan.base_state_id, plan.solver_grid_id)
        perturbed = base_states.construct_m_core_v02_initial_state_perturbation(
            plan.base_state_id,
            plan.logical_direction_id,
            plan.epsilon,
            plan.solver_grid_id,
        )
        value = _fixed_domain_initial_norm(base, perturbed, norm_id)
        support_diagnostic = perturbed.input_norm
        if value <= INITIAL_FIXED_DOMAIN_FLOOR:
            disposition = DEGENERATE
            reason = "POSITIVE_MECHANICAL_NORM_AT_OR_BELOW_VIEW_FLOOR"
        else:
            disposition = APPLICABLE
            reason = "POSITIVE_MECHANICAL_NORM_ABOVE_VIEW_FLOOR"
    return InitialFixedDomainInputNorm(
        configuration_sha256=M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256,
        source_context_id=plan.pairing_id,
        source_semantic_sha256=plan.semantic_sha256,
        contrast_id=(
            f"INPUT_CONTRAST::{plan.pairing_id}::VIEW::{INITIAL_FIXED_DOMAIN_VIEW_ID}::"
            f"UNIT::{INITIAL_FIXED_DOMAIN_UNIT_ID}::NORM::{norm_id}"
        ),
        family_id=INITIAL_STATE_PERTURBATION,
        topology_id=plan.topology_id,
        base_state_id=plan.base_state_id,
        direction_id=plan.logical_direction_id,
        event_context_id=plan.event_context_id,
        logical_event_location_id=plan.logical_event_location_id,
        logical_recovery_id=plan.logical_recovery_id,
        context_capacity_epsilon_label=plan.context_capacity_epsilon_label,
        context_capacity_epsilon_milli=plan.context_capacity_epsilon_milli,
        restriction_structure_id=plan.restriction_structure_id,
        operating_point_id=plan.operating_point_id,
        epsilon_label=plan.epsilon_label,
        epsilon_milli=plan.epsilon_milli,
        solver_grid_id=plan.solver_grid_id,
        norm_id=norm_id,
        disposition=disposition,
        fixed_domain_id="MATCHED_UNION_ALL_ROAD_CELLS_FIXED_JAM_STORAGE",
        view_id=INITIAL_FIXED_DOMAIN_VIEW_ID,
        unit_id=INITIAL_FIXED_DOMAIN_UNIT_ID,
        floor_id=INITIAL_FIXED_DOMAIN_FLOOR_ID,
        floor_value=INITIAL_FIXED_DOMAIN_FLOOR,
        value=value,
        support_rms_l2_diagnostic=support_diagnostic,
        diagnostic_view_id=INITIAL_SUPPORT_RMS_DIAGNOSTIC_VIEW_ID,
        diagnostic_role_id=INITIAL_SUPPORT_RMS_DIAGNOSTIC_ROLE,
        reason_id=reason,
        scientific_sample=False,
        execution_authorized=False,
    )


def construct_m_core_v02_initial_fixed_domain_input_norm(
    catalog_or_session: (
        raw_pairing.MCoreV02RawResponsePairingCatalog
        | raw_pairing.ValidatedMCoreV02RawResponsePairingSession
    ),
    plan: raw_pairing.RawResponsePairPlan,
    norm_id: str,
) -> InitialFixedDomainInputNorm:
    """Reconstruct a fixed-union jam-storage-weighted initial-state input norm."""

    load_m_core_v02_finite_amplitude_input_norm_contract()
    canonical = _canonical_raw_context(catalog_or_session, plan)
    if type(canonical) is not raw_pairing.RawResponsePairPlan:
        raise TypeError("initial input context cannot be structural N/A")
    return _initial_record_from_plan(canonical, _norm_id(norm_id))


def construct_m_core_v02_held_input_norm(
    family_id: str,
    norm_id: str,
) -> UnavailableInputNorm:
    """Return a nonnumeric HELD record for an unfrozen independent contrast family."""

    load_m_core_v02_finite_amplitude_input_norm_contract()
    family = _identifier(family_id, name="family_id")
    norm = _norm_id(norm_id)
    if family not in _HELD_REASON:
        raise ValueError("only location, recovery, and behaviour are held families")
    return UnavailableInputNorm(
        configuration_sha256=M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256,
        family_id=family,
        norm_id=norm,
        disposition=HELD,
        view_id=UNAVAILABLE_VIEW_ID,
        unit_id=UNAVAILABLE_UNIT_ID,
        value=None,
        reason_id=_HELD_REASON[family],
        categorical_id_numeric_encoding_allowed=False,
        scientific_sample=False,
        execution_authorized=False,
    )


def _compare_reconstructed(observed: object, expected: object, *, name: str) -> None:
    if type(observed) is not type(expected):
        raise TypeError(f"{name} must have the exact reconstructed evidence type")
    if not _same_dataclass_content(observed, expected):
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            f"{name} disagrees with mechanical reconstruction"
        )


def validate_m_core_v02_capacity_physical_input_norm(
    catalog_or_session: (
        raw_pairing.MCoreV02RawResponsePairingCatalog
        | raw_pairing.ValidatedMCoreV02RawResponsePairingSession
    ),
    context: raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable,
    evidence: CapacityPhysicalInputNorm,
    *,
    expected_norm_id: str,
) -> None:
    if type(evidence) is not CapacityPhysicalInputNorm:
        raise TypeError("evidence must be exact CapacityPhysicalInputNorm")
    norm_id = _norm_id(expected_norm_id)
    if evidence.norm_id != norm_id:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "physical capacity evidence occupied the wrong frozen norm slot"
        )
    expected = construct_m_core_v02_capacity_physical_input_norm(
        catalog_or_session,
        context,
        norm_id,
    )
    _compare_reconstructed(evidence, expected, name="physical capacity evidence")


def validate_m_core_v02_capacity_scaled_input_norm(
    catalog_or_session: (
        raw_pairing.MCoreV02RawResponsePairingCatalog
        | raw_pairing.ValidatedMCoreV02RawResponsePairingSession
    ),
    context: raw_pairing.RawResponsePairPlan | raw_pairing.ContextualStructuralNotApplicable,
    evidence: CapacityScaledInputNorm,
    *,
    expected_norm_id: str,
) -> None:
    if type(evidence) is not CapacityScaledInputNorm:
        raise TypeError("evidence must be exact CapacityScaledInputNorm")
    norm_id = _norm_id(expected_norm_id)
    if evidence.norm_id != norm_id:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "scaled capacity evidence occupied the wrong frozen norm slot"
        )
    expected = construct_m_core_v02_capacity_scaled_input_norm(
        catalog_or_session,
        context,
        norm_id,
    )
    _compare_reconstructed(evidence, expected, name="scaled capacity evidence")


def validate_m_core_v02_initial_fixed_domain_input_norm(
    catalog_or_session: (
        raw_pairing.MCoreV02RawResponsePairingCatalog
        | raw_pairing.ValidatedMCoreV02RawResponsePairingSession
    ),
    plan: raw_pairing.RawResponsePairPlan,
    evidence: InitialFixedDomainInputNorm,
    *,
    expected_norm_id: str,
) -> None:
    if type(evidence) is not InitialFixedDomainInputNorm:
        raise TypeError("evidence must be exact InitialFixedDomainInputNorm")
    norm_id = _norm_id(expected_norm_id)
    if evidence.norm_id != norm_id:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "initial evidence occupied the wrong frozen norm slot"
        )
    expected = construct_m_core_v02_initial_fixed_domain_input_norm(
        catalog_or_session,
        plan,
        norm_id,
    )
    _compare_reconstructed(evidence, expected, name="initial fixed-domain evidence")


def validate_m_core_v02_held_input_norm(
    evidence: UnavailableInputNorm,
    *,
    expected_family_id: str,
    expected_norm_id: str,
) -> None:
    if type(evidence) is not UnavailableInputNorm:
        raise TypeError("evidence must be exact UnavailableInputNorm")
    family_id = _identifier(expected_family_id, name="expected_family_id")
    norm_id = _norm_id(expected_norm_id)
    if evidence.family_id != family_id or evidence.norm_id != norm_id:
        raise MCoreV02FiniteAmplitudeInputNormValidationError(
            "held evidence occupied the wrong frozen family or norm slot"
        )
    expected = construct_m_core_v02_held_input_norm(family_id, norm_id)
    _compare_reconstructed(evidence, expected, name="held input evidence")


__all__ = [
    "APPLICABLE",
    "BEHAVIOUR_PARAMETER_PERTURBATION",
    "CAPACITY_PHYSICAL_VIEW_ID",
    "CAPACITY_SCALED_VIEW_ID",
    "CapacityPhysicalInputNorm",
    "CapacityScaledInputNorm",
    "DEGENERATE",
    "DISPOSITION_ORDER",
    "EVENT_LOCATION_RELOCATION",
    "EVENT_RECOVERY_PROFILE",
    "FAMILY_ORDER",
    "HELD",
    "INITIAL_FIXED_DOMAIN_VIEW_ID",
    "INITIAL_STATE_PERTURBATION",
    "InitialFixedDomainInputNorm",
    "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_PATH",
    "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_CONFIG_SHA256",
    "M_CORE_V02_FINITE_AMPLITUDE_INPUT_NORMS_STATUS",
    "MOVEMENT_CAPACITY_AMPLITUDE",
    "MCoreV02FiniteAmplitudeInputNormConfigurationError",
    "MCoreV02FiniteAmplitudeInputNormContract",
    "MCoreV02FiniteAmplitudeInputNormValidationError",
    "NORM_ORDER",
    "STRUCTURAL_NOT_APPLICABLE",
    "UNAVAILABLE_VIEW_ID",
    "UnavailableInputNorm",
    "construct_m_core_v02_capacity_physical_input_norm",
    "construct_m_core_v02_capacity_scaled_input_norm",
    "construct_m_core_v02_held_input_norm",
    "construct_m_core_v02_initial_fixed_domain_input_norm",
    "load_m_core_v02_finite_amplitude_input_norm_contract",
    "validate_m_core_v02_capacity_physical_input_norm",
    "validate_m_core_v02_capacity_scaled_input_norm",
    "validate_m_core_v02_finite_amplitude_input_norm_contract",
    "validate_m_core_v02_held_input_norm",
    "validate_m_core_v02_initial_fixed_domain_input_norm",
]
