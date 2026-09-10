"""Result-blind M-Core v0.2 operating-point sensitivity contract.

The contract freezes four common external-arrival levels for the matched OFF
and ON road-traffic networks.  It exposes analytical, pass-through-signal
steady states only as software-verification objects.  U60, U80 and U90 are
strictly subcritical; U100 is a critical-boundary analytical fixture and is
never eligible for strictly-subcritical inference.  The arrival-only overlay
is a construction invariant pending a runner-level whitelist validation.  This
module does not authorize a research simulation or support an empirical,
causal, safety, or publication claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import Any

_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH = (
    _REPOSITORY_ROOT / "configs" / "mechanisms" / "m_core_v02_operating_point_sensitivity.json"
)
M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256 = (
    "0af6b35af5b99ee327084b5a4eaa4685077ec293a6a4a458fc6211915459c77c"
)
M_CORE_MATCHED_UNION_CONFIG_PATH = (
    _REPOSITORY_ROOT
    / "configs"
    / "mechanisms"
    / "m_core_matched_union_network_development_v0.2.json"
)
M_CORE_MATCHED_UNION_CONFIG_SHA256 = (
    "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957"
)
M_CORE_PHASE1_ROSTER_CONFIG_PATH = (
    _REPOSITORY_ROOT / "configs" / "mechanisms" / "m_core_phase1_roster_development_v0.2.json"
)
M_CORE_PHASE1_ROSTER_CONFIG_SHA256 = (
    "b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23"
)
M_CORE_V02_BASE_STATES_CONFIG_PATH = (
    _REPOSITORY_ROOT / "configs" / "mechanisms" / "m_core_v02_base_states.json"
)
M_CORE_V02_BASE_STATES_CONFIG_SHA256 = (
    "83483d552ea0cfdd44d9ac0542e820e77ffe9541bc6bae1b18a2c6725ec5db02"
)
M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH = (
    _REPOSITORY_ROOT / "configs" / "mechanisms" / "m_core_v02_output_coordinates.json"
)
M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256 = (
    "95c7497c8e9e6098be2c0382437d9f7521f74c6aa29f1a57b91c846062f5f76b"
)
M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH = (
    _REPOSITORY_ROOT / "configs" / "mechanisms" / "m_core_v02_signal_execution.json"
)
M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256 = (
    "a6eb680b74a58c4213e174556be38eacc52e345e5c5eb166fa9d7538de18336c"
)

M_CORE_V02_OPERATING_POINT_SENSITIVITY_STATUS = (
    "RESULT_BLIND_OPERATING_POINT_SENSITIVITY_CONTRACT_EXECUTION_HELD"
)
OPERATING_POINT_IDS = (
    "U_ON_0_600_DEMAND",
    "U_ON_0_800_DEMAND",
    "U_ON_0_900_DEMAND",
    "U_ON_1_000_BOUNDARY",
)
PRIMARY_OPERATING_POINT_ID = "U_ON_0_800_DEMAND"
TOPOLOGY_IDS = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
LINK_ORDER = (
    "SOURCE",
    "TRUNK",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
SINK_ORDER = ("MATCHED_BYPASS", "PRIMARY_EXIT")
CAPACITY_MARGIN_ORDER = (
    "ON_TRUNK",
    "ON_ACTIVE_BRANCH_MOVEMENT",
    "ON_PRIMARY_EXIT_MOVEMENT",
    "OFF_TRUNK",
    "OFF_ACTIVE_BRANCH_MOVEMENT",
    "OFF_PRIMARY_EXIT_MOVEMENT",
)
BRANCH_FEEDBACK_FRACTION = 0.5
TRUNK_CAPACITY = 0.5
SIGNAL_PLAN_ID = "ALL_MOVEMENTS_PASS_THROUGH"
EXECUTION_OVERLAY_BINDING_STATUS = "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION"

_LEVEL_DEFINITIONS = (
    (
        "U_ON_0_600_DEMAND",
        "SUPPORTING_LOWER_STRICT_SUBCRITICAL",
        "0.150",
        "0.600",
        ("0.350", "0.500"),
    ),
    (
        "U_ON_0_800_DEMAND",
        "PRIMARY_STRICT_SUBCRITICAL",
        "0.200",
        "0.800",
        ("0.180", "0.250"),
    ),
    (
        "U_ON_0_900_DEMAND",
        "SUPPORTING_NEAR_CRITICAL_STRICT_SUBCRITICAL",
        "0.225",
        "0.900",
        ("0.080", "0.125"),
    ),
    (
        "U_ON_1_000_BOUNDARY",
        "CRITICAL_BOUNDARY_ONLY",
        "0.250",
        "1.000",
        None,
    ),
)
_ROLE_BY_ID = MappingProxyType({row[0]: row[1] for row in _LEVEL_DEFINITIONS})
_PATH_TYPE = type(Path())
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")


class MCoreV02OperatingPointConfigurationError(ValueError):
    """The byte-bound operating-point configuration is invalid."""


class MCoreV02OperatingPointValidationError(ValueError):
    """An analytical operating-point object drifted from its contract."""


def _validate_primary_runtime_digest_identity() -> None:
    expected = "0af6b35af5b99ee327084b5a4eaa4685077ec293a6a4a458fc6211915459c77c"
    observed = M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256
    if type(observed) is not str or not _HEX64.fullmatch(observed) or observed != expected:
        raise MCoreV02OperatingPointConfigurationError(
            "runtime main configuration digest identity drifted"
        )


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


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCoreV02OperatingPointConfigurationError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _decode_canonical_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02OperatingPointConfigurationError(
            "configuration must be BOM-free LF-only UTF-8"
        )
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MCoreV02OperatingPointConfigurationError(
            "configuration must be one canonical JSON record with one terminal LF"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02OperatingPointConfigurationError("configuration is not valid UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02OperatingPointConfigurationError("configuration is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreV02OperatingPointConfigurationError(
            f"configuration contains non-finite number {value}"
        )

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise MCoreV02OperatingPointConfigurationError("configuration is not valid JSON") from exc
    if type(document) is not dict:
        raise MCoreV02OperatingPointConfigurationError("configuration root must be an object")
    if _canonical_bytes(document) != raw:
        raise MCoreV02OperatingPointConfigurationError(
            "configuration bytes are not the unique canonical JSON encoding"
        )
    return document


def _canonical_operating_point_configuration_path() -> Path:
    """Resolve the one repository-owned configuration path fail-closed."""

    _validate_primary_runtime_digest_identity()
    if type(_REPOSITORY_ROOT) is not _PATH_TYPE:
        raise MCoreV02OperatingPointConfigurationError("repository root has a non-exact path type")
    if type(M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH) is not _PATH_TYPE:
        raise MCoreV02OperatingPointConfigurationError(
            "canonical configuration path has a non-exact path type"
        )
    try:
        repository_root = Path(__file__).resolve(strict=True).parents[3]
        declared_repository_root = _REPOSITORY_ROOT.resolve(strict=True)
        literal_path = (
            repository_root
            / "configs"
            / "mechanisms"
            / "m_core_v02_operating_point_sensitivity.json"
        )
        expected = literal_path.resolve(strict=True)
        declared = M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02OperatingPointConfigurationError(
            "canonical operating-point configuration path cannot be resolved"
        ) from exc
    if (
        declared_repository_root != repository_root
        or declared != expected
        or repository_root not in expected.parents
    ):
        raise MCoreV02OperatingPointConfigurationError(
            "canonical operating-point configuration path identity drifted"
        )
    return expected


def _float(value: Decimal) -> float:
    return float(value)


def _state_record(
    source_arrival: Decimal,
    *,
    topology_id: str,
) -> dict[str, Any]:
    beta = Decimal("0.5")
    one = Decimal(1)
    zero = Decimal(0)
    if topology_id == "MATCHED_RETURN_ON":
        trunk = source_arrival / (one - beta)
        branch = beta * trunk
        flows = (source_arrival, trunk, branch, zero, source_arrival)
        sink = (zero, source_arrival)
    else:
        branch = beta * source_arrival
        primary = (one - beta) * source_arrival
        flows = (source_arrival, source_arrival, zero, branch, primary)
        sink = (branch, primary)
    return {
        "external_queue": 0.0,
        "free_flow_density_in_link_order": [_float(value) for value in flows],
        "link_flow_in_link_order": [_float(value) for value in flows],
        "sink_discharge_in_sink_order": [_float(value) for value in sink],
        "total_network_mass": _float(sum(flows, Decimal(0))),
    }


def _level_record(
    operating_point_id: str,
    role: str,
    source_arrival_label: str,
    utilization_label: str,
    bracket_labels: tuple[str, str] | None,
) -> dict[str, Any]:
    source_arrival = Decimal(source_arrival_label)
    utilization = Decimal(utilization_label)
    beta = Decimal("0.5")
    capacity = Decimal("0.5")
    one = Decimal(1)
    threshold = one - utilization
    on_trunk = capacity - utilization * capacity
    on_branch = beta * capacity * threshold
    on_primary = (one - beta) * capacity * threshold
    off_trunk = capacity - source_arrival
    off_branch = beta * capacity - beta * source_arrival
    off_primary = (one - beta) * capacity - (one - beta) * source_arrival
    strict = utilization < one
    bracket = None
    if bracket_labels is not None:
        bracket = {
            "lower_existing_epsilon": float(bracket_labels[0]),
            "upper_existing_epsilon": float(bracket_labels[1]),
        }
    return {
        "analytic_states": {
            topology_id: _state_record(source_arrival, topology_id=topology_id)
            for topology_id in TOPOLOGY_IDS
        },
        "boundary_only": not strict,
        "capacity_margin_in_declared_order": [
            _float(on_trunk),
            _float(on_branch),
            _float(on_primary),
            _float(off_trunk),
            _float(off_branch),
            _float(off_primary),
        ],
        "epsilon_bracket": bracket,
        "on_relative_capacity_headroom": _float(threshold),
        "on_utilization": _float(utilization),
        "on_utilization_label": utilization_label,
        "operating_point_id": operating_point_id,
        "role": role,
        "source_arrival_label": source_arrival_label,
        "source_arrival_rate": _float(source_arrival),
        "static_capacity_loss_threshold": _float(threshold),
        "strict_subcritical": strict,
    }


def _expected_document() -> dict[str, Any]:
    return {
        "claim_boundary": {
            "causal_effect_claimed": False,
            "empirical_evidence_claimed": False,
            "field_control_effectiveness_claimed": False,
            "operational_safety_claimed": False,
            "publication_readiness_claimed": False,
            "research_simulation_executed": False,
        },
        "execution_authorized": False,
        "execution_overlay_binding_status": EXECUTION_OVERLAY_BINDING_STATUS,
        "identity_binding": {
            "base_state_config_sha256": M_CORE_V02_BASE_STATES_CONFIG_SHA256,
            "matched_union_config_sha256": M_CORE_MATCHED_UNION_CONFIG_SHA256,
            "output_coordinate_config_sha256": (M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256),
            "phase1_roster_config_sha256": M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
            "signal_execution_config_sha256": M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
        },
        "operating_point_axis": {
            "analytic_model": {
                "branch_feedback_fraction": BRANCH_FEEDBACK_FRACTION,
                "capacity_event_static_threshold_definition": ("epsilon_static_star=1-u_ON"),
                "critical_boundary_fixture_policy": (
                    "U_ON_1_000_BOUNDARY_IS_AN_ANALYTIC_CRITICAL_BOUNDARY_FIXTURE_"
                    "NEVER_A_STRICT_SUBCRITICAL_LEVEL"
                ),
                "free_flow_density_equals_flow_under_unit_speed": True,
                "link_order": list(LINK_ORDER),
                "off_steady_state_flow_formula": "(a,a,0,beta*a,(1-beta)*a)",
                "on_steady_state_flow_formula": ("(a,a/(1-beta),beta*a/(1-beta),0,a)"),
                "primary_exit_fraction": 0.5,
                "sink_order": list(SINK_ORDER),
                "strict_feasibility_domain": ("0<a<(1-beta_branch)*C_trunk"),
                "trunk_capacity": TRUNK_CAPACITY,
            },
            "base_state_interpretation": (
                "FREE_NEAR_CRITICAL_AND_QUEUED_BUT_FEASIBLE_ARE_FIXED_TRANSIENT_"
                "INITIAL_CONDITION_STRATA_NOT_OPERATING_POINT_STEADY_STATES"
            ),
            "capacity_margin_order": list(CAPACITY_MARGIN_ORDER),
            "common_parameter_invariants": {
                "base_state_vectors_unchanged": True,
                "capacity_parameters_unchanged": True,
                "fd_parameters_unchanged": True,
                "matched_change_scope": (
                    "construction_invariant_only_the_common_external_SOURCE_arrival_rate_"
                    "varies_and_is_exactly_equal_between_OFF_and_ON"
                ),
                "runner_arrival_only_whitelist_validated": False,
                "signal_plan_unchanged": True,
                "sink_supply_unchanged": True,
                "source_arrival_equal_between_off_and_on": True,
                "turning_ratios_unchanged": True,
            },
            "external_queue_coupling": {
                "initial_external_queue": 0.0,
                "no_event_analytic_steady_state_queue": 0.0,
                "source_arrival_profile": (
                    "constant_at_the_declared_level_for_every_model_interval"
                ),
                "step_update": ("available_n=Q_n/dt+a;Q_n_plus_1=Q_n+dt*(a-admitted_n)"),
            },
            "level_order": list(OPERATING_POINT_IDS),
            "levels": [_level_record(*row) for row in _LEVEL_DEFINITIONS],
            "primary_operating_point_id": PRIMARY_OPERATING_POINT_ID,
            "signal_plan_id": SIGNAL_PLAN_ID,
            "threshold_interpretation": (
                "epsilon_static_star_is_an_analytic_pre_event_movement_service_"
                "threshold_not_a_cascade_threshold_or_phase_transition"
            ),
        },
        "schema_version": "0.2.0",
        "scientific_scope": {
            "domain": "urban_road_traffic_network_signal_control",
            "network_meaning": "road_transportation_network_only",
            "purpose": (
                "result_blind_strictly_subcritical_ON_operating_point_sensitivity_software_contract"
            ),
        },
        "status": M_CORE_V02_OPERATING_POINT_SENSITIVITY_STATUS,
    }


def _validate_json_tree(value: object, *, name: str) -> None:
    if value is None or type(value) in {str, bool, int}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise MCoreV02OperatingPointConfigurationError(f"{name} contains a non-finite float")
        if value == 0.0 and math.copysign(1.0, value) < 0.0:
            raise MCoreV02OperatingPointConfigurationError(f"{name} contains negative zero")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _validate_json_tree(item, name=f"{name}[{index}]")
        return
    if type(value) is dict:
        for index, (key, item) in enumerate(value.items()):
            if type(key) is not str:
                raise MCoreV02OperatingPointConfigurationError(
                    f"{name} key[{index}] must be an exact built-in string"
                )
            _validate_json_tree(item, name=f"{name}.{key}")
        return
    raise MCoreV02OperatingPointConfigurationError(
        f"{name} contains a non-JSON or derived value of type {type(value).__name__}"
    )


def _typed_json_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        if tuple(left) != tuple(right):
            return False
        return all(
            _typed_json_equal(left[key], right[key])  # type: ignore[index]
            for key in left  # type: ignore[union-attr]
        )
    if type(left) is list:
        if len(left) != len(right):  # type: ignore[arg-type]
            return False
        return all(
            _typed_json_equal(a, b)
            for a, b in zip(left, right, strict=True)  # type: ignore[arg-type]
        )
    return bool(left == right)


def _validate_document(document: object) -> dict[str, Any]:
    if type(document) is not dict:
        raise MCoreV02OperatingPointConfigurationError("configuration root must be an exact object")
    _validate_json_tree(document, name="configuration")
    expected = _expected_document()
    if not _typed_json_equal(document, expected):
        raise MCoreV02OperatingPointConfigurationError(
            "operating-point identities, formulas, levels, bindings, or claims drifted"
        )
    return document


def _deep_freeze(value: Any) -> Any:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(item) for item in value)
    return value


def _snapshot_frozen_json_once(value: object, *, name: str) -> Any:
    """Detach one exact frozen-tree observation and reject dynamic mappings."""

    if type(value) is _MAPPING_PROXY_TYPE:
        try:
            keys = tuple(value.keys())
        except Exception as exc:
            raise MCoreV02OperatingPointConfigurationError(
                f"{name} changed while its keys were observed"
            ) from exc
        result: dict[str, Any] = {}
        seen: set[str] = set()
        for index, key in enumerate(keys):
            if type(key) is not str:
                raise MCoreV02OperatingPointConfigurationError(
                    f"{name} key[{index}] must be an exact built-in string"
                )
            if key in seen:
                raise MCoreV02OperatingPointConfigurationError(f"{name} contains duplicate keys")
            seen.add(key)
        for key in keys:
            try:
                item = value[key]
            except Exception as exc:
                raise MCoreV02OperatingPointConfigurationError(
                    f"{name} changed while its values were observed"
                ) from exc
            result[key] = _snapshot_frozen_json_once(item, name=f"{name}.{key}")
        return result
    if type(value) is tuple:
        return [
            _snapshot_frozen_json_once(item, name=f"{name}[{index}]")
            for index, item in enumerate(value)
        ]
    if value is None or type(value) in {str, bool, int, float}:
        _validate_json_tree(value, name=name)
        return value
    if isinstance(value, Mapping):
        raise MCoreV02OperatingPointConfigurationError(
            f"{name} must not be a dynamic or user-defined mapping"
        )
    raise MCoreV02OperatingPointConfigurationError(
        f"{name} is not an exact recursively frozen JSON tree"
    )


def _decode_bound_json(raw: bytes, *, name: str) -> dict[str, Any]:
    """Decode one byte-bound upstream document with exact JSON leaf types."""

    if raw.startswith(b"\xef\xbb\xbf"):
        raise MCoreV02OperatingPointConfigurationError(f"bound {name} has a UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02OperatingPointConfigurationError(f"bound {name} is not valid UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02OperatingPointConfigurationError(f"bound {name} is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreV02OperatingPointConfigurationError(
            f"bound {name} contains non-finite number {value}"
        )

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02OperatingPointConfigurationError(f"bound {name} is not valid JSON") from exc
    if type(document) is not dict:
        raise MCoreV02OperatingPointConfigurationError(f"bound {name} root must be an exact object")
    _validate_json_tree(document, name=f"bound {name}")
    return document


def _bound_member(document: object, path: tuple[str, ...], *, source: str) -> object:
    current = document
    traversed: list[str] = []
    for key in path:
        traversed.append(key)
        if type(current) is not dict or key not in current:
            dotted = ".".join(traversed)
            raise MCoreV02OperatingPointConfigurationError(
                f"bound {source} lacks exact field {dotted}"
            )
        current = current[key]
    return current


def _require_bound_value(
    document: object,
    path: tuple[str, ...],
    expected: object,
    *,
    source: str,
) -> None:
    observed = _bound_member(document, path, source=source)
    if not _typed_json_equal(observed, expected):
        raise MCoreV02OperatingPointConfigurationError(
            f"bound {source} typed semantic field {'.'.join(path)} drifted"
        )


def _validate_base_states_are_transient_fixtures(base_document: dict[str, Any]) -> None:
    base_states = _bound_member(base_document, ("base_states",), source="base state")
    if type(base_states) is not dict or tuple(base_states) != (
        "FREE",
        "NEAR_CRITICAL",
        "QUEUED_BUT_FEASIBLE",
    ):
        raise MCoreV02OperatingPointConfigurationError("bound base-state identities drifted")
    for state_id, state in base_states.items():
        if type(state) is not dict or set(state) != set(LINK_ORDER):
            raise MCoreV02OperatingPointConfigurationError(
                f"bound base state {state_id} link identity drifted"
            )
        profiles: list[tuple[float, float, float, float]] = []
        for link_id in LINK_ORDER:
            values = state[link_id]
            if (
                type(values) is not list
                or len(values) != 4
                or any(type(value) is not float for value in values)
            ):
                raise MCoreV02OperatingPointConfigurationError(
                    f"bound base state {state_id}.{link_id} is not an exact four-float profile"
                )
            profiles.append(tuple(values))
        if all(len(set(profile)) == 1 for profile in profiles):
            observed = tuple(profile[0] for profile in profiles)
            arrival = observed[0]
            off_fixed_point = (
                arrival,
                arrival,
                0.0,
                BRANCH_FEEDBACK_FRACTION * arrival,
                (1.0 - BRANCH_FEEDBACK_FRACTION) * arrival,
            )
            on_fixed_point = (
                arrival,
                arrival / (1.0 - BRANCH_FEEDBACK_FRACTION),
                BRANCH_FEEDBACK_FRACTION * arrival / (1.0 - BRANCH_FEEDBACK_FRACTION),
                0.0,
                arrival,
            )
            if observed in {off_fixed_point, on_fixed_point}:
                raise MCoreV02OperatingPointConfigurationError(
                    f"bound base state {state_id} was misclassified as a transient fixture"
                )


def _validate_bound_configuration_semantics(
    documents: dict[str, dict[str, Any]],
) -> None:
    matched = documents["matched union"]
    roster = documents["phase-one roster"]
    base = documents["base state"]
    output = documents["output coordinate"]
    signal = documents["signal execution"]

    matched_requirements = (
        (("road_network_identity", "fundamental_diagram", "derived_capacity"), 0.5),
        (("road_network_identity", "fundamental_diagram", "free_flow_speed"), 1.0),
        (("matched_parameterization", "beta_branch"), 0.5),
        (("matched_parameterization", "beta_primary_exit"), 0.5),
        (("matched_parameterization", "branch_nominal_capacity_C"), 0.25),
        (("matched_parameterization", "primary_nominal_capacity_Cp"), 0.25),
        (
            ("matched_parameterization", "topology_order"),
            ["MATCHED_RETURN_OFF", "MATCHED_RETURN_ON"],
        ),
    )
    for path, expected in matched_requirements:
        _require_bound_value(matched, path, expected, source="matched union")
    expected_endpoints = (
        ("MATCHED_RETURN_OFF", 0.0, [0.0, 0.5, 0.5], [0.0, 0.25, 0.25]),
        ("MATCHED_RETURN_ON", 1.0, [0.5, 0.0, 0.5], [0.25, 0.0, 0.25]),
    )
    endpoints = _bound_member(
        matched,
        ("matched_parameterization", "endpoint_rows"),
        source="matched union",
    )
    if type(endpoints) is not list or len(endpoints) != len(expected_endpoints):
        raise MCoreV02OperatingPointConfigurationError("bound matched-union endpoint rows drifted")
    for index, (topology_id, alpha, ratios, capacities) in enumerate(expected_endpoints):
        for field, expected in (
            ("topology_id", topology_id),
            ("alpha", alpha),
            ("turning_ratios_in_B_outgoing_order", ratios),
            ("nominal_movement_capacities_in_B_outgoing_order", capacities),
        ):
            _require_bound_value(
                endpoints[index],
                (field,),
                expected,
                source=f"matched union endpoint[{index}]",
            )

    epsilon_values = [
        "0.000",
        "0.010",
        "0.020",
        "0.040",
        "0.080",
        "0.125",
        "0.180",
        "0.250",
        "0.350",
        "0.500",
        "0.650",
        "0.800",
        "1.000",
    ]
    _require_bound_value(
        roster,
        ("capacity_event_matrix", "epsilon_values"),
        epsilon_values,
        source="phase-one roster",
    )
    for _point_id, _role, _arrival, _utilization, bracket in _LEVEL_DEFINITIONS:
        if bracket is None:
            continue
        lower_index = epsilon_values.index(bracket[0])
        upper_index = epsilon_values.index(bracket[1])
        if upper_index != lower_index + 1:
            raise MCoreV02OperatingPointConfigurationError(
                "bound Phase-1 epsilon bracket adjacency drifted"
            )

    _require_bound_value(
        base,
        ("geometry", "link_order"),
        list(LINK_ORDER),
        source="base state",
    )
    _require_bound_value(
        base,
        ("phase1_roster_binding", "config_sha256"),
        M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
        source="base state",
    )
    _require_bound_value(
        base,
        ("scientific_scope", "purpose"),
        "result_neutral_base_state_and_initial_perturbation_software_contract",
        source="base state",
    )
    _validate_base_states_are_transient_fixtures(base)

    for location, expected in (
        ("FEEDBACK_RETURN", 0.25),
        ("MATCHED_BYPASS", 0.25),
        ("PRIMARY_EXIT", 0.25),
        ("UPSTREAM", 0.5),
    ):
        _require_bound_value(
            output,
            ("capacity_input", "event_location_reference_capacity", location),
            expected,
            source="output coordinate",
        )
    for field, expected in (
        ("matched_union_config_sha256", M_CORE_MATCHED_UNION_CONFIG_SHA256),
        ("phase1_roster_config_sha256", M_CORE_PHASE1_ROSTER_CONFIG_SHA256),
    ):
        _require_bound_value(
            output,
            ("identity_binding", field),
            expected,
            source="output coordinate",
        )
    _require_bound_value(
        output,
        ("coordinates", "MOVEMENT_DEMAND_CAPACITY_FLOW", "block_order"),
        ["DEMAND", "EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY", "REALIZED_FLOW"],
        source="output coordinate",
    )
    _require_bound_value(
        output,
        (
            "coordinates",
            "MOVEMENT_DEMAND_CAPACITY_FLOW",
            "exogenous_effective_movement_capacity_definition",
        ),
        (
            "K_equals_nominal_movement_capacity_times_signal_factor_times_event_factor_"
            "and_excludes_demand_and_endogenous_receiving_supply"
        ),
        source="output coordinate",
    )
    _require_bound_value(
        output,
        (
            "coordinates",
            "MOVEMENT_DEMAND_CAPACITY_FLOW",
            "exogenous_effective_movement_capacity_definition_status",
        ),
        EXECUTION_OVERLAY_BINDING_STATUS,
        source="output coordinate",
    )

    signal_requirements = (
        (("execution_authorized",), False),
        (("signal_identity", "canonical_conflict_edges"), []),
        (("signal_identity", "executable_phase_order"), [SIGNAL_PLAN_ID]),
        (("signal_identity", "initial_phase_id"), SIGNAL_PLAN_ID),
        (
            ("signal_identity", "movement_order"),
            [
                ["TRUNK", "FEEDBACK_RETURN"],
                ["TRUNK", "MATCHED_BYPASS"],
                ["TRUNK", "PRIMARY_EXIT"],
            ],
        ),
        (("signal_execution", "action_grant"), [1.0, 1.0]),
        (("signal_execution", "all_execution_boundary_request_value"), None),
        (("signal_execution", "grant_total_variation"), 0.0),
        (("signal_execution", "pass_through_union_grant"), [1.0, 1.0, 1.0]),
        (("signal_execution", "switch_accepted_count"), 0),
        (("signal_execution", "switch_attempted_count"), 0),
        (("signal_execution", "switch_completed_count"), 0),
        (("signal_execution", "time_dependence"), "constant_at_every_model_time_boundary"),
        (
            ("projections", "MATCHED_RETURN_OFF", "projected_union_grant"),
            [0.0, 1.0, 1.0],
        ),
        (
            ("projections", "MATCHED_RETURN_ON", "projected_union_grant"),
            [1.0, 0.0, 1.0],
        ),
    )
    for path, expected in signal_requirements:
        _require_bound_value(signal, path, expected, source="signal execution")
    for field, expected in (
        ("matched_union_config_sha256", M_CORE_MATCHED_UNION_CONFIG_SHA256),
        ("output_coordinate_config_sha256", M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256),
        ("phase1_roster_config_sha256", M_CORE_PHASE1_ROSTER_CONFIG_SHA256),
    ):
        _require_bound_value(
            signal,
            ("identity_binding", field),
            expected,
            source="signal execution",
        )


def _validate_bound_configuration_files() -> None:
    _validate_primary_runtime_digest_identity()
    bindings = (
        (
            "matched union",
            M_CORE_MATCHED_UNION_CONFIG_PATH,
            M_CORE_MATCHED_UNION_CONFIG_SHA256,
            "configs/mechanisms/m_core_matched_union_network_development_v0.2.json",
        ),
        (
            "phase-one roster",
            M_CORE_PHASE1_ROSTER_CONFIG_PATH,
            M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
            "configs/mechanisms/m_core_phase1_roster_development_v0.2.json",
        ),
        (
            "base state",
            M_CORE_V02_BASE_STATES_CONFIG_PATH,
            M_CORE_V02_BASE_STATES_CONFIG_SHA256,
            "configs/mechanisms/m_core_v02_base_states.json",
        ),
        (
            "output coordinate",
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256,
            "configs/mechanisms/m_core_v02_output_coordinates.json",
        ),
        (
            "signal execution",
            M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH,
            M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
            "configs/mechanisms/m_core_v02_signal_execution.json",
        ),
    )
    documents: dict[str, dict[str, Any]] = {}
    if type(_REPOSITORY_ROOT) is not _PATH_TYPE:
        raise MCoreV02OperatingPointConfigurationError("repository root has a non-exact path type")
    try:
        repository_root = Path(__file__).resolve(strict=True).parents[3]
        declared_repository_root = _REPOSITORY_ROOT.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02OperatingPointConfigurationError(
            "repository root cannot be resolved"
        ) from exc
    if declared_repository_root != repository_root:
        raise MCoreV02OperatingPointConfigurationError(
            "repository root identity drifted from the implementation source"
        )
    for name, path, expected, relative_path in bindings:
        if type(path) is not _PATH_TYPE:
            raise MCoreV02OperatingPointConfigurationError(
                f"bound {name} path must have the exact platform path type"
            )
        try:
            resolved = path.resolve(strict=True)
            canonical = (repository_root / Path(relative_path)).resolve(strict=True)
            if resolved != canonical or repository_root not in resolved.parents:
                raise MCoreV02OperatingPointConfigurationError(
                    f"bound {name} path is not the exact canonical repository path"
                )
            raw = resolved.read_bytes()
        except OSError as exc:
            raise MCoreV02OperatingPointConfigurationError(
                f"bound {name} configuration cannot be read"
            ) from exc
        observed = _sha256(raw)
        if observed != expected:
            raise MCoreV02OperatingPointConfigurationError(
                f"bound {name} configuration digest drifted"
            )
        documents[name] = _decode_bound_json(raw, name=name)
    _validate_bound_configuration_semantics(documents)


@dataclass(frozen=True, slots=True)
class MCoreV02OperatingPointSensitivityContract:
    """Deep-frozen configuration with byte and dependency identity."""

    path: Path
    sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
        if type(self) is not MCoreV02OperatingPointSensitivityContract:
            raise TypeError("contract must have the exact contract type")
        if type(self.path) is not _PATH_TYPE:
            raise TypeError("contract path must be an exact platform pathlib path")
        if type(self.sha256) is not str or not _HEX64.fullmatch(self.sha256):
            raise TypeError("contract sha256 must be exact lowercase hexadecimal")
        try:
            resolved = self.path.resolve(strict=True)
        except OSError as exc:
            raise MCoreV02OperatingPointConfigurationError(
                "configuration path cannot be resolved"
            ) from exc
        if resolved != _canonical_operating_point_configuration_path():
            raise MCoreV02OperatingPointConfigurationError(
                "contract path is not the exact canonical configuration path"
            )
        try:
            raw = resolved.read_bytes()
        except OSError as exc:
            raise MCoreV02OperatingPointConfigurationError(
                "configuration path cannot be read"
            ) from exc
        observed = _sha256(raw)
        if (
            observed != self.sha256
            or observed != M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256
        ):
            raise MCoreV02OperatingPointConfigurationError(
                "configuration path, bytes, and declared digest disagree"
            )
        decoded = _validate_document(_decode_canonical_json(raw))
        supplied = _snapshot_frozen_json_once(
            self.document,
            name="contract.document",
        )
        if not _typed_json_equal(supplied, decoded) or _canonical_bytes(supplied) != raw:
            raise MCoreV02OperatingPointConfigurationError(
                "contract document is not the exact ordered byte-derived frozen tree"
            )
        _validate_bound_configuration_files()
        object.__setattr__(self, "path", resolved)
        object.__setattr__(self, "document", _deep_freeze(decoded))

    @property
    def execution_authorized(self) -> bool:
        validate_m_core_v02_operating_point_sensitivity_contract(self)
        return False

    @property
    def research_simulation_executed(self) -> bool:
        validate_m_core_v02_operating_point_sensitivity_contract(self)
        return False

    @property
    def publication_readiness_claimed(self) -> bool:
        validate_m_core_v02_operating_point_sensitivity_contract(self)
        return False

    @property
    def execution_overlay_binding_status(self) -> str:
        validate_m_core_v02_operating_point_sensitivity_contract(self)
        return EXECUTION_OVERLAY_BINDING_STATUS


def load_m_core_v02_operating_point_sensitivity_contract(
    path: Path = M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH,
) -> MCoreV02OperatingPointSensitivityContract:
    """Load the unique canonical operating-point sensitivity contract."""

    if type(path) is not _PATH_TYPE:
        raise TypeError("configuration path must be an exact platform pathlib path")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise MCoreV02OperatingPointConfigurationError(
            "configuration path cannot be resolved"
        ) from exc
    if resolved != _canonical_operating_point_configuration_path():
        raise MCoreV02OperatingPointConfigurationError(
            "configuration path is not the exact canonical path"
        )
    try:
        raw = resolved.read_bytes()
    except OSError as exc:
        raise MCoreV02OperatingPointConfigurationError("configuration path cannot be read") from exc
    digest = _sha256(raw)
    if digest != M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256:
        raise MCoreV02OperatingPointConfigurationError("configuration SHA-256 does not match")
    decoded = _validate_document(_decode_canonical_json(raw))
    _validate_bound_configuration_files()
    return MCoreV02OperatingPointSensitivityContract(
        resolved,
        digest,
        _deep_freeze(decoded),
    )


def validate_m_core_v02_operating_point_sensitivity_contract(
    contract: object,
) -> None:
    """Revalidate a contract, its bytes, and every bound input."""

    if type(contract) is not MCoreV02OperatingPointSensitivityContract:
        raise TypeError("contract must have the exact contract type")
    canonical = load_m_core_v02_operating_point_sensitivity_contract(
        _canonical_operating_point_configuration_path()
    )
    contract.__post_init__()
    supplied = _snapshot_frozen_json_once(contract.document, name="contract.document")
    canonical_document = _snapshot_frozen_json_once(
        canonical.document,
        name="canonical.document",
    )
    if (
        contract.path != canonical.path
        or contract.sha256 != canonical.sha256
        or not _typed_json_equal(supplied, canonical_document)
    ):
        raise MCoreV02OperatingPointConfigurationError(
            "contract differs from the fully revalidated canonical configuration"
        )


def _exact_identifier(
    value: object,
    *,
    name: str,
    allowed: tuple[str, ...],
) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact built-in string")
    if value not in allowed:
        raise MCoreV02OperatingPointValidationError(f"unknown {name}: {value!r}")
    return value


def _exact_string(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact built-in string")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact built-in bool")
    return value


def _exact_float(value: object, *, name: str) -> float:
    if type(value) is not float:
        raise TypeError(f"{name} must be an exact built-in float")
    if not math.isfinite(value):
        raise MCoreV02OperatingPointValidationError(f"{name} must be finite")
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        raise MCoreV02OperatingPointValidationError(f"{name} must use canonical positive zero")
    return value


def _exact_float_tuple(
    value: object,
    *,
    name: str,
    length: int,
) -> tuple[float, ...]:
    if type(value) is not tuple or len(value) != length:
        raise TypeError(f"{name} must be an exact tuple of length {length}")
    return tuple(_exact_float(item, name=f"{name}[{index}]") for index, item in enumerate(value))


def _state_payload(state: AnalyticOperatingPointSteadyState) -> dict[str, Any]:
    return {
        "contract_sha256": state.contract_sha256,
        "external_queue": state.external_queue,
        "free_flow_density_in_link_order": list(state.free_flow_density_in_link_order),
        "link_flow_in_link_order": list(state.link_flow_in_link_order),
        "link_order": list(state.link_order),
        "operating_point_id": state.operating_point_id,
        "sink_discharge_in_sink_order": list(state.sink_discharge_in_sink_order),
        "sink_order": list(state.sink_order),
        "topology_id": state.topology_id,
        "total_network_mass": state.total_network_mass,
    }


def _state_digest(state: AnalyticOperatingPointSteadyState) -> str:
    return _sha256(_canonical_bytes(_state_payload(state)))


@dataclass(frozen=True, slots=True)
class AnalyticOperatingPointSteadyState:
    """One exact analytical uncongested-or-critical-boundary fixture.

    The ``free_flow_density`` field includes equality at critical density for
    U100.  That endpoint is a boundary fixture, never a strictly-subcritical
    state or a scientific sample.
    """

    operating_point_id: str
    topology_id: str
    link_order: tuple[str, ...]
    link_flow_in_link_order: tuple[float, ...]
    free_flow_density_in_link_order: tuple[float, ...]
    sink_order: tuple[str, ...]
    sink_discharge_in_sink_order: tuple[float, ...]
    external_queue: float
    total_network_mass: float
    contract_sha256: str
    content_digest: str

    def __post_init__(self) -> None:
        _validate_analytic_state(self, check_files=True)

    @property
    def execution_authorized(self) -> bool:
        validate_analytic_operating_point_steady_state(self)
        return False

    @property
    def scientific_sample(self) -> bool:
        validate_analytic_operating_point_steady_state(self)
        return False


def _expected_level_record(operating_point_id: str) -> dict[str, Any]:
    for record in _expected_document()["operating_point_axis"]["levels"]:
        if record["operating_point_id"] == operating_point_id:
            return record
    raise MCoreV02OperatingPointValidationError(
        f"unknown operating_point_id: {operating_point_id!r}"
    )


def _validate_analytic_state(state: object, *, check_files: bool) -> None:
    if type(state) is not AnalyticOperatingPointSteadyState:
        raise TypeError("state must have the exact analytical-state type")
    operating_point_id = _exact_identifier(
        state.operating_point_id,
        name="operating_point_id",
        allowed=OPERATING_POINT_IDS,
    )
    topology_id = _exact_identifier(
        state.topology_id,
        name="topology_id",
        allowed=TOPOLOGY_IDS,
    )
    if type(state.link_order) is not tuple or any(
        type(value) is not str for value in state.link_order
    ):
        raise TypeError("link_order must contain exact strings in an exact tuple")
    if state.link_order != LINK_ORDER:
        raise MCoreV02OperatingPointValidationError("link order drifted")
    if type(state.sink_order) is not tuple or any(
        type(value) is not str for value in state.sink_order
    ):
        raise TypeError("sink_order must contain exact strings in an exact tuple")
    if state.sink_order != SINK_ORDER:
        raise MCoreV02OperatingPointValidationError("sink order drifted")
    flows = _exact_float_tuple(
        state.link_flow_in_link_order,
        name="link_flow_in_link_order",
        length=len(LINK_ORDER),
    )
    densities = _exact_float_tuple(
        state.free_flow_density_in_link_order,
        name="free_flow_density_in_link_order",
        length=len(LINK_ORDER),
    )
    discharges = _exact_float_tuple(
        state.sink_discharge_in_sink_order,
        name="sink_discharge_in_sink_order",
        length=len(SINK_ORDER),
    )
    queue = _exact_float(state.external_queue, name="external_queue")
    total_mass = _exact_float(state.total_network_mass, name="total_network_mass")
    contract_sha = _exact_string(state.contract_sha256, name="contract_sha256")
    content_digest = _exact_string(state.content_digest, name="content_digest")
    if contract_sha != M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256:
        raise MCoreV02OperatingPointValidationError("state contract digest drifted")
    if not _HEX64.fullmatch(content_digest):
        raise MCoreV02OperatingPointValidationError("state content digest is malformed")

    record = _expected_level_record(operating_point_id)["analytic_states"][topology_id]
    expected_flows = tuple(record["link_flow_in_link_order"])
    expected_densities = tuple(record["free_flow_density_in_link_order"])
    expected_discharges = tuple(record["sink_discharge_in_sink_order"])
    if flows != expected_flows or densities != expected_densities:
        raise MCoreV02OperatingPointValidationError("analytical link flow or density drifted")
    if discharges != expected_discharges:
        raise MCoreV02OperatingPointValidationError("analytical sink discharge drifted")
    if queue != record["external_queue"] or total_mass != record["total_network_mass"]:
        raise MCoreV02OperatingPointValidationError("analytical queue or total mass drifted")
    if flows != densities:
        raise MCoreV02OperatingPointValidationError(
            "unit-speed free-flow density must equal link flow"
        )
    decimal_mass = sum((Decimal(str(value)) for value in densities), Decimal(0))
    if decimal_mass != Decimal(str(total_mass)):
        raise MCoreV02OperatingPointValidationError(
            "analytical total network mass is not mechanically reconstructed"
        )
    if Decimal(str(sum(discharges))) != Decimal(
        str(_expected_level_record(operating_point_id)["source_arrival_rate"])
    ):
        raise MCoreV02OperatingPointValidationError(
            "analytical sink discharge does not conserve the common arrival"
        )
    if _state_digest(state) != content_digest:
        raise MCoreV02OperatingPointValidationError("state content digest drifted")
    if check_files:
        _validate_contract_and_bound_files()


def validate_analytic_operating_point_steady_state(state: object) -> None:
    """Revalidate one exact analytical fixture and all contract bindings."""

    _validate_analytic_state(state, check_files=True)


def _construct_analytic_state(
    operating_point_id: str,
    topology_id: str,
) -> AnalyticOperatingPointSteadyState:
    record = _expected_level_record(operating_point_id)["analytic_states"][topology_id]
    provisional = AnalyticOperatingPointSteadyState.__new__(AnalyticOperatingPointSteadyState)
    values = {
        "operating_point_id": operating_point_id,
        "topology_id": topology_id,
        "link_order": LINK_ORDER,
        "link_flow_in_link_order": tuple(record["link_flow_in_link_order"]),
        "free_flow_density_in_link_order": tuple(record["free_flow_density_in_link_order"]),
        "sink_order": SINK_ORDER,
        "sink_discharge_in_sink_order": tuple(record["sink_discharge_in_sink_order"]),
        "external_queue": record["external_queue"],
        "total_network_mass": record["total_network_mass"],
        "contract_sha256": M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256,
    }
    for field, value in values.items():
        object.__setattr__(provisional, field, value)
    object.__setattr__(provisional, "content_digest", _state_digest(provisional))
    provisional.__post_init__()
    return provisional


def _level_payload(level: MCoreV02OperatingPointSensitivity) -> dict[str, Any]:
    return {
        "boundary_only": level.boundary_only,
        "capacity_margin_in_declared_order": list(level.capacity_margin_in_declared_order),
        "capacity_margin_order": list(level.capacity_margin_order),
        "contract_sha256": level.contract_sha256,
        "epsilon_bracket": (None if level.epsilon_bracket is None else list(level.epsilon_bracket)),
        "execution_overlay_binding_status": level.execution_overlay_binding_status,
        "off_state_digest": level.off_state.content_digest,
        "on_relative_capacity_headroom": level.on_relative_capacity_headroom,
        "on_state_digest": level.on_state.content_digest,
        "on_utilization": level.on_utilization,
        "on_utilization_label": level.on_utilization_label,
        "operating_point_id": level.operating_point_id,
        "role": level.role,
        "source_arrival_label": level.source_arrival_label,
        "source_arrival_rate": level.source_arrival_rate,
        "static_capacity_loss_threshold": level.static_capacity_loss_threshold,
        "strict_subcritical": level.strict_subcritical,
    }


def _level_digest(level: MCoreV02OperatingPointSensitivity) -> str:
    return _sha256(_canonical_bytes(_level_payload(level)))


@dataclass(frozen=True, slots=True)
class MCoreV02OperatingPointSensitivity:
    """One exact matched analytical level, including the held U100 boundary fixture."""

    operating_point_id: str
    role: str
    source_arrival_label: str
    source_arrival_rate: float
    on_utilization_label: str
    on_utilization: float
    strict_subcritical: bool
    boundary_only: bool
    execution_overlay_binding_status: str
    on_relative_capacity_headroom: float
    static_capacity_loss_threshold: float
    epsilon_bracket: tuple[float, float] | None
    capacity_margin_order: tuple[str, ...]
    capacity_margin_in_declared_order: tuple[float, ...]
    off_state: AnalyticOperatingPointSteadyState
    on_state: AnalyticOperatingPointSteadyState
    contract_sha256: str
    content_digest: str

    def __post_init__(self) -> None:
        _validate_operating_point(self, check_files=True)

    @property
    def execution_authorized(self) -> bool:
        validate_m_core_v02_operating_point_sensitivity(self)
        return False

    @property
    def empirical_evidence_claimed(self) -> bool:
        validate_m_core_v02_operating_point_sensitivity(self)
        return False

    @property
    def causal_effect_claimed(self) -> bool:
        validate_m_core_v02_operating_point_sensitivity(self)
        return False

    @property
    def publication_readiness_claimed(self) -> bool:
        validate_m_core_v02_operating_point_sensitivity(self)
        return False


def _validate_operating_point(level: object, *, check_files: bool) -> None:
    if type(level) is not MCoreV02OperatingPointSensitivity:
        raise TypeError("level must have the exact operating-point type")
    operating_point_id = _exact_identifier(
        level.operating_point_id,
        name="operating_point_id",
        allowed=OPERATING_POINT_IDS,
    )
    role = _exact_string(level.role, name="role")
    source_label = _exact_string(
        level.source_arrival_label,
        name="source_arrival_label",
    )
    source_arrival = _exact_float(
        level.source_arrival_rate,
        name="source_arrival_rate",
    )
    utilization_label = _exact_string(
        level.on_utilization_label,
        name="on_utilization_label",
    )
    utilization = _exact_float(level.on_utilization, name="on_utilization")
    strict = _exact_bool(level.strict_subcritical, name="strict_subcritical")
    boundary = _exact_bool(level.boundary_only, name="boundary_only")
    overlay_status = _exact_string(
        level.execution_overlay_binding_status,
        name="execution_overlay_binding_status",
    )
    headroom = _exact_float(
        level.on_relative_capacity_headroom,
        name="on_relative_capacity_headroom",
    )
    threshold = _exact_float(
        level.static_capacity_loss_threshold,
        name="static_capacity_loss_threshold",
    )
    if type(level.capacity_margin_order) is not tuple or any(
        type(value) is not str for value in level.capacity_margin_order
    ):
        raise TypeError("capacity_margin_order must be an exact string tuple")
    if level.capacity_margin_order != CAPACITY_MARGIN_ORDER:
        raise MCoreV02OperatingPointValidationError("capacity margin order drifted")
    margins = _exact_float_tuple(
        level.capacity_margin_in_declared_order,
        name="capacity_margin_in_declared_order",
        length=len(CAPACITY_MARGIN_ORDER),
    )
    bracket: tuple[float, float] | None
    if level.epsilon_bracket is None:
        bracket = None
    else:
        bracket = _exact_float_tuple(
            level.epsilon_bracket,
            name="epsilon_bracket",
            length=2,
        )
    if type(level.off_state) is not AnalyticOperatingPointSteadyState:
        raise TypeError("off_state must have the exact analytical-state type")
    if type(level.on_state) is not AnalyticOperatingPointSteadyState:
        raise TypeError("on_state must have the exact analytical-state type")
    _validate_analytic_state(level.off_state, check_files=False)
    _validate_analytic_state(level.on_state, check_files=False)
    contract_sha = _exact_string(level.contract_sha256, name="contract_sha256")
    content_digest = _exact_string(level.content_digest, name="content_digest")
    if contract_sha != M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256:
        raise MCoreV02OperatingPointValidationError("level contract digest drifted")
    if overlay_status != EXECUTION_OVERLAY_BINDING_STATUS:
        raise MCoreV02OperatingPointValidationError("execution overlay binding status drifted")
    if not _HEX64.fullmatch(content_digest):
        raise MCoreV02OperatingPointValidationError("level content digest is malformed")

    record = _expected_level_record(operating_point_id)
    if role != record["role"] or role != _ROLE_BY_ID[operating_point_id]:
        raise MCoreV02OperatingPointValidationError("operating-point role drifted")
    scalar_pairs = (
        (source_label, record["source_arrival_label"], "source arrival label"),
        (source_arrival, record["source_arrival_rate"], "source arrival"),
        (utilization_label, record["on_utilization_label"], "utilization label"),
        (utilization, record["on_utilization"], "utilization"),
        (strict, record["strict_subcritical"], "strict-subcritical status"),
        (boundary, record["boundary_only"], "boundary-only status"),
        (
            headroom,
            record["on_relative_capacity_headroom"],
            "relative headroom",
        ),
        (threshold, record["static_capacity_loss_threshold"], "static threshold"),
    )
    for observed, expected, name in scalar_pairs:
        if type(observed) is not type(expected) or observed != expected:
            raise MCoreV02OperatingPointValidationError(f"{name} drifted")
    if margins != tuple(record["capacity_margin_in_declared_order"]):
        raise MCoreV02OperatingPointValidationError("capacity margins drifted")
    expected_bracket_record = record["epsilon_bracket"]
    expected_bracket = (
        None
        if expected_bracket_record is None
        else (
            expected_bracket_record["lower_existing_epsilon"],
            expected_bracket_record["upper_existing_epsilon"],
        )
    )
    if bracket != expected_bracket:
        raise MCoreV02OperatingPointValidationError("epsilon bracket drifted")
    if level.off_state.operating_point_id != operating_point_id or (
        level.on_state.operating_point_id != operating_point_id
    ):
        raise MCoreV02OperatingPointValidationError(
            "nested states belong to another operating point"
        )
    if level.off_state.topology_id != "MATCHED_RETURN_OFF" or (
        level.on_state.topology_id != "MATCHED_RETURN_ON"
    ):
        raise MCoreV02OperatingPointValidationError(
            "nested analytical topology orientation drifted"
        )

    decimal_source = Decimal(source_label)
    decimal_utilization = Decimal(utilization_label)
    denominator = Decimal("0.25")
    if decimal_source / denominator != decimal_utilization:
        raise MCoreV02OperatingPointValidationError("u_ON != a/((1-beta)*C_trunk)")
    decimal_threshold = Decimal(1) - decimal_utilization
    if Decimal(str(headroom)) != decimal_threshold or Decimal(str(threshold)) != decimal_threshold:
        raise MCoreV02OperatingPointValidationError(
            "capacity headroom or static threshold is not 1-u_ON"
        )
    if strict is not (decimal_utilization < Decimal(1)):
        raise MCoreV02OperatingPointValidationError(
            "strict-subcritical status is not mechanically derived"
        )
    if boundary is not (decimal_utilization == Decimal(1)):
        raise MCoreV02OperatingPointValidationError(
            "boundary-only status is not mechanically derived"
        )
    if strict:
        if bracket is None:
            raise MCoreV02OperatingPointValidationError(
                "strict level lacks its frozen epsilon bracket"
            )
        if not bracket[0] < threshold < bracket[1]:
            raise MCoreV02OperatingPointValidationError(
                "epsilon bracket does not straddle the static threshold"
            )
    elif bracket is not None:
        raise MCoreV02OperatingPointValidationError(
            "critical boundary must not claim a straddling epsilon bracket"
        )
    if _level_digest(level) != content_digest:
        raise MCoreV02OperatingPointValidationError("level content digest drifted")
    if check_files:
        _validate_contract_and_bound_files()


def _validate_contract_and_bound_files() -> None:
    try:
        raw = _canonical_operating_point_configuration_path().read_bytes()
    except OSError as exc:
        raise MCoreV02OperatingPointConfigurationError(
            "operating-point configuration cannot be read"
        ) from exc
    if _sha256(raw) != M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256:
        raise MCoreV02OperatingPointConfigurationError(
            "operating-point configuration digest drifted"
        )
    _validate_document(_decode_canonical_json(raw))
    _validate_bound_configuration_files()


def construct_m_core_v02_operating_point_sensitivity(
    operating_point_id: str,
    *,
    config_path: Path = M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH,
) -> MCoreV02OperatingPointSensitivity:
    """Construct one exact, execution-held analytical sensitivity level."""

    operating_point_id = _exact_identifier(
        operating_point_id,
        name="operating_point_id",
        allowed=OPERATING_POINT_IDS,
    )
    load_m_core_v02_operating_point_sensitivity_contract(config_path)
    record = _expected_level_record(operating_point_id)
    bracket_record = record["epsilon_bracket"]
    bracket = (
        None
        if bracket_record is None
        else (
            bracket_record["lower_existing_epsilon"],
            bracket_record["upper_existing_epsilon"],
        )
    )
    off_state = _construct_analytic_state(
        operating_point_id,
        "MATCHED_RETURN_OFF",
    )
    on_state = _construct_analytic_state(
        operating_point_id,
        "MATCHED_RETURN_ON",
    )
    provisional = MCoreV02OperatingPointSensitivity.__new__(MCoreV02OperatingPointSensitivity)
    values = {
        "operating_point_id": operating_point_id,
        "role": record["role"],
        "source_arrival_label": record["source_arrival_label"],
        "source_arrival_rate": record["source_arrival_rate"],
        "on_utilization_label": record["on_utilization_label"],
        "on_utilization": record["on_utilization"],
        "strict_subcritical": record["strict_subcritical"],
        "boundary_only": record["boundary_only"],
        "execution_overlay_binding_status": EXECUTION_OVERLAY_BINDING_STATUS,
        "on_relative_capacity_headroom": record["on_relative_capacity_headroom"],
        "static_capacity_loss_threshold": record["static_capacity_loss_threshold"],
        "epsilon_bracket": bracket,
        "capacity_margin_order": CAPACITY_MARGIN_ORDER,
        "capacity_margin_in_declared_order": tuple(record["capacity_margin_in_declared_order"]),
        "off_state": off_state,
        "on_state": on_state,
        "contract_sha256": M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256,
    }
    for field, value in values.items():
        object.__setattr__(provisional, field, value)
    object.__setattr__(provisional, "content_digest", _level_digest(provisional))
    provisional.__post_init__()
    return provisional


def validate_m_core_v02_operating_point_sensitivity(level: object) -> None:
    """Revalidate one operating point and all byte-bound dependencies."""

    _validate_operating_point(level, check_files=True)


def common_source_arrival_rate_by_topology(
    level: MCoreV02OperatingPointSensitivity,
) -> Mapping[str, float]:
    """Return the construction-only OFF/ON arrival map.

    This does not establish that an executable runner changes no other field;
    that claim remains held until a runner-level overlay whitelist is bound.
    """

    validate_m_core_v02_operating_point_sensitivity(level)
    return MappingProxyType(
        {
            "MATCHED_RETURN_OFF": level.source_arrival_rate,
            "MATCHED_RETURN_ON": level.source_arrival_rate,
        }
    )


__all__ = [
    "AnalyticOperatingPointSteadyState",
    "BRANCH_FEEDBACK_FRACTION",
    "CAPACITY_MARGIN_ORDER",
    "EXECUTION_OVERLAY_BINDING_STATUS",
    "LINK_ORDER",
    "MCoreV02OperatingPointConfigurationError",
    "MCoreV02OperatingPointSensitivity",
    "MCoreV02OperatingPointSensitivityContract",
    "MCoreV02OperatingPointValidationError",
    "M_CORE_MATCHED_UNION_CONFIG_SHA256",
    "M_CORE_PHASE1_ROSTER_CONFIG_SHA256",
    "M_CORE_V02_BASE_STATES_CONFIG_SHA256",
    "M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_PATH",
    "M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256",
    "M_CORE_V02_OPERATING_POINT_SENSITIVITY_STATUS",
    "M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256",
    "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256",
    "OPERATING_POINT_IDS",
    "PRIMARY_OPERATING_POINT_ID",
    "SIGNAL_PLAN_ID",
    "SINK_ORDER",
    "TOPOLOGY_IDS",
    "TRUNK_CAPACITY",
    "common_source_arrival_rate_by_topology",
    "construct_m_core_v02_operating_point_sensitivity",
    "load_m_core_v02_operating_point_sensitivity_contract",
    "validate_analytic_operating_point_steady_state",
    "validate_m_core_v02_operating_point_sensitivity",
    "validate_m_core_v02_operating_point_sensitivity_contract",
]
