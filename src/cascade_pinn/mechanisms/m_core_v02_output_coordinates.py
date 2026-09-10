"""Result-neutral M-Core v0.2 road-traffic output-coordinate contract.

This module fixes coordinate identity, support projection, quadrature and
normalization before any research simulation is run.  It deliberately keeps
heterogeneous physical quantities in separate homogeneous blocks.  It does
not authorize execution or make an empirical, causal, field-control or
publication-readiness claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import NDArray

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_output_coordinates.json"
)
M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256 = (
    "95c7497c8e9e6098be2c0382437d9f7521f74c6aa29f1a57b91c846062f5f76b"
)
M_CORE_MATCHED_UNION_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_matched_union_network_development_v0.2.json"
)
M_CORE_MATCHED_UNION_CONFIG_SHA256 = (
    "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957"
)
M_CORE_PHASE1_ROSTER_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_phase1_roster_development_v0.2.json"
)
M_CORE_PHASE1_ROSTER_CONFIG_SHA256 = (
    "b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23"
)

CONTRACT_STATUS = "RESULT_NEUTRAL_OUTPUT_COORDINATE_CONTRACT_EXECUTION_HELD"
APPLICABLE = "APPLICABLE"
STRUCTURAL_NOT_APPLICABLE = "STRUCTURAL_NOT_APPLICABLE"
DEGENERATE = "DEGENERATE"

LINK_ORDER = (
    "SOURCE",
    "TRUNK",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
MOVEMENT_ORDER = (
    ("SOURCE", "TRUNK"),
    ("FEEDBACK_RETURN", "TRUNK"),
    ("TRUNK", "FEEDBACK_RETURN"),
    ("TRUNK", "MATCHED_BYPASS"),
    ("TRUNK", "PRIMARY_EXIT"),
)
MOVEMENT_REFERENCE_SCALES = (0.5, 0.5, 0.25, 0.25, 0.25)
ACTIVE_SET_ORDER = (
    "UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT",
    "DIRECT_EVENT_ROAD",
    "FEEDBACK_LOOP",
    "ALL_ROAD_CELLS",
)
COORDINATE_ORDER = (
    "NORMALIZED_DENSITY",
    "REMAINING_STORAGE",
    "MOVEMENT_DEMAND_CAPACITY_FLOW",
    "EXTERNAL_QUEUE_CUMULATIVE_FLOW",
)
NORM_ORDER = ("L1", "L2", "LINFINITY")
GRID_ORDER = ("G0", "G1", "G2", "G3")
HORIZON_ORDER = ("H1", "H2", "H4", "H8")
TOPOLOGY_ORDER = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
MOVEMENT_BLOCK_ORDER = (
    "DEMAND",
    "EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY",
    "REALIZED_FLOW",
)
EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY_DEFINITION = (
    "K_equals_nominal_movement_capacity_times_signal_factor_times_event_factor_"
    "and_excludes_demand_and_endogenous_receiving_supply"
)
EXTERNAL_BLOCK_ORDER = (
    "EXTERNAL_QUEUE",
    "CUMULATIVE_ADMITTED",
    "CUMULATIVE_DISCHARGED",
)
VEHICLE_CLASS_ORDER = ("AGGREGATE_VEHICLE_CLASS",)

S_JAM = 5.0
JAM_DENSITY = 1.0
G0_DX = 0.25
DENOMINATOR_FLOOR = 1.0e-12
PHYSICAL_INVARIANT_ATOL = 1.0e-14

_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_GRID_REFINEMENT = MappingProxyType({"G0": 1, "G1": 2, "G2": 4, "G3": 8})
_GRID_DT = MappingProxyType({"G0": 0.1, "G1": 0.05, "G2": 0.025, "G3": 0.0125})
_HORIZON_BOUNDS = MappingProxyType(
    {"H1": (2.0, 3.0), "H2": (2.0, 4.0), "H4": (2.0, 6.0), "H8": (2.0, 10.0)}
)
_SAMPLE_COUNTS = MappingProxyType(
    {
        "G0": MappingProxyType({"H1": 11, "H2": 21, "H4": 41, "H8": 81}),
        "G1": MappingProxyType({"H1": 21, "H2": 41, "H4": 81, "H8": 161}),
        "G2": MappingProxyType({"H1": 41, "H2": 81, "H4": 161, "H8": 321}),
        "G3": MappingProxyType({"H1": 81, "H2": 161, "H4": 321, "H8": 641}),
    }
)
_CAPACITY_DIRECT = MappingProxyType(
    {
        "UPSTREAM": "TRUNK",
        "PRIMARY_EXIT": "PRIMARY_EXIT",
        "FEEDBACK_RETURN": "FEEDBACK_RETURN",
        "MATCHED_BYPASS": "MATCHED_BYPASS",
    }
)
_INITIAL_DIRECT = MappingProxyType(
    {
        "UPSTREAM_BUMP": "SOURCE",
        "DOWNSTREAM_BUMP": "PRIMARY_EXIT",
        "MASS_PRESERVING_UPSTREAM_SHIFT": "SOURCE",
        "NEAR_SPILLBACK_WAVE_PACKET": "TRUNK",
    }
)
_CAPACITY_UPSTREAM = MappingProxyType(
    {
        "MATCHED_RETURN_OFF": MappingProxyType(
            {
                "UPSTREAM": ("SOURCE",),
                "PRIMARY_EXIT": ("SOURCE", "TRUNK"),
                "FEEDBACK_RETURN": (),
                "MATCHED_BYPASS": ("SOURCE", "TRUNK"),
            }
        ),
        "MATCHED_RETURN_ON": MappingProxyType(
            {
                "UPSTREAM": ("SOURCE",),
                "PRIMARY_EXIT": ("SOURCE", "TRUNK", "FEEDBACK_RETURN"),
                "FEEDBACK_RETURN": ("SOURCE", "TRUNK"),
                "MATCHED_BYPASS": (),
            }
        ),
    }
)
_INITIAL_UPSTREAM = MappingProxyType(
    {
        "MATCHED_RETURN_OFF": MappingProxyType(
            {
                "UPSTREAM_BUMP": (),
                "DOWNSTREAM_BUMP": ("SOURCE", "TRUNK"),
                "MASS_PRESERVING_UPSTREAM_SHIFT": (),
                "NEAR_SPILLBACK_WAVE_PACKET": ("SOURCE",),
            }
        ),
        "MATCHED_RETURN_ON": MappingProxyType(
            {
                "UPSTREAM_BUMP": (),
                "DOWNSTREAM_BUMP": ("SOURCE", "TRUNK", "FEEDBACK_RETURN"),
                "MASS_PRESERVING_UPSTREAM_SHIFT": (),
                "NEAR_SPILLBACK_WAVE_PACKET": ("SOURCE", "FEEDBACK_RETURN"),
            }
        ),
    }
)
_ZERO_BASELINE_CAPACITY_EVENTS = frozenset(
    {
        ("MATCHED_RETURN_OFF", "FEEDBACK_RETURN"),
        ("MATCHED_RETURN_ON", "MATCHED_BYPASS"),
    }
)
_DORMANT_MOVEMENT_INDEX = MappingProxyType({"MATCHED_RETURN_OFF": 2, "MATCHED_RETURN_ON": 3})
_DORMANT_LINK_ID = MappingProxyType(
    {
        "MATCHED_RETURN_OFF": "FEEDBACK_RETURN",
        "MATCHED_RETURN_ON": "MATCHED_BYPASS",
    }
)
_EVENT_REFERENCE_CAPACITY = MappingProxyType(
    {
        "UPSTREAM": 0.5,
        "PRIMARY_EXIT": 0.25,
        "FEEDBACK_RETURN": 0.25,
        "MATCHED_BYPASS": 0.25,
    }
)
_RECOVERY_END = MappingProxyType({"ABRUPT": 4.0, "SHORT_LINEAR": 5.0, "LONG_LINEAR": 8.0})
_RAW_INTEGRAL_FACTOR = MappingProxyType({"ABRUPT": 2.0, "SHORT_LINEAR": 2.5, "LONG_LINEAR": 4.0})


class MCoreV02CoordinateConfigurationError(ValueError):
    """The byte-bound result-neutral coordinate configuration is invalid."""


class MCoreV02CoordinateValidationError(ValueError):
    """Coordinate identity, shape, ordering or numeric evidence drifted."""


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise TypeError(f"{name} must be a non-empty trimmed exact string")
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise TypeError(f"{name} must be strict UTF-8") from exc
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact bool")
    return value


def _exact_int(value: object, *, name: str, minimum: int | None = None) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} is below its minimum")
    return value


def _exact_float(
    value: object,
    *,
    name: str,
    nonnegative: bool = False,
    positive: bool = False,
) -> float:
    if type(value) is not float:
        raise TypeError(f"{name} must be an exact float")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        raise ValueError(f"{name} must use canonical positive zero")
    if nonnegative and value < 0.0:
        raise ValueError(f"{name} must be nonnegative")
    if positive and value <= 0.0:
        raise ValueError(f"{name} must be positive")
    return value


def _strict_order(value: object, expected: tuple[Any, ...], *, name: str) -> None:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    for index, item in enumerate(value):
        if type(item) is tuple:
            if any(type(part) is not str for part in item):
                raise TypeError(f"{name}[{index}] must contain exact strings")
        elif type(item) is not str:
            raise TypeError(f"{name}[{index}] must be an exact string")
    if value != expected:
        raise MCoreV02CoordinateValidationError(f"{name} identity or order drifted")


def _require_float64_array(
    value: object,
    *,
    name: str,
    ndim: int,
    nonnegative: bool = False,
) -> NDArray[np.float64]:
    if type(value) is not np.ndarray:
        raise TypeError(f"{name} must be an exact numpy.ndarray")
    if value.dtype != np.dtype(np.float64) or value.ndim != ndim:
        raise TypeError(f"{name} must be a {ndim}-D exact float64 array")
    if not value.flags.c_contiguous:
        raise TypeError(f"{name} must be C-contiguous")
    if not np.all(np.isfinite(value)):
        raise ValueError(f"{name} must be finite")
    if np.any((value == 0.0) & np.signbit(value)):
        raise ValueError(f"{name} must use canonical positive zero")
    if nonnegative and np.any(value < 0.0):
        raise ValueError(f"{name} must be nonnegative")
    return value


def _freeze_float64(value: NDArray[np.float64]) -> NDArray[np.float64]:
    payload = value.tobytes(order="C")
    frozen = np.frombuffer(payload, dtype=np.float64).reshape(value.shape)
    frozen.flags.writeable = False
    return frozen


def _has_immutable_bytes_backing(value: NDArray[np.float64]) -> bool:
    base: object = value
    visited: set[int] = set()
    while isinstance(base, np.ndarray):
        if id(base) in visited:
            return False
        visited.add(id(base))
        if base.flags.writeable:
            return False
        base = base.base
    return type(base) is bytes


def _validate_frozen_array(
    value: object, *, name: str, ndim: int, nonnegative: bool = False
) -> NDArray[np.float64]:
    array = _require_float64_array(value, name=name, ndim=ndim, nonnegative=nonnegative)
    if array.flags.writeable or not _has_immutable_bytes_backing(array):
        raise TypeError(f"{name} must be read-only and ultimately bytes-backed")
    return array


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


def _no_duplicate_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if type(key) is not str or key in result:
            raise MCoreV02CoordinateConfigurationError(
                f"duplicate or non-exact JSON object key: {key!r}"
            )
        result[key] = value
    return result


def _decode_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02CoordinateConfigurationError("configuration must be BOM-free LF-only UTF-8")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise MCoreV02CoordinateConfigurationError("configuration must be strict UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02CoordinateConfigurationError("configuration must be NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreV02CoordinateConfigurationError(
            f"configuration contains non-finite number {value}"
        )

    try:
        decoded = json.loads(
            text,
            object_pairs_hook=_no_duplicate_object,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02CoordinateConfigurationError("configuration is not valid JSON") from exc
    if type(decoded) is not dict:
        raise MCoreV02CoordinateConfigurationError(
            "configuration root must be an exact JSON object"
        )
    if raw != _canonical_bytes(decoded):
        raise MCoreV02CoordinateConfigurationError(
            "configuration bytes are not canonical JSON with one terminal LF"
        )
    return decoded


def _validate_json_tree(value: object, *, name: str = "configuration") -> None:
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        _exact_float(value, name=name)
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _validate_json_tree(item, name=f"{name}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            _identifier(key, name=f"{name} key")
            _validate_json_tree(item, name=f"{name}.{key}")
        return
    raise MCoreV02CoordinateConfigurationError(f"{name} contains a non-JSON exact runtime type")


def _deep_freeze(value: Any) -> Any:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(item) for item in value)
    return value


def _snapshot_deep_frozen_json(value: object, *, name: str) -> object:
    """Detach one exact observation of a caller-supplied frozen JSON tree."""

    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        return _exact_float(value, name=name)
    if type(value) is tuple:
        return tuple(
            _snapshot_deep_frozen_json(item, name=f"{name}[{index}]")
            for index, item in enumerate(value)
        )
    if type(value) is _MAPPING_PROXY_TYPE:
        try:
            keys = tuple(value.keys())  # type: ignore[union-attr]
        except (KeyError, TypeError) as exc:
            raise TypeError(f"{name} could not expose one exact key observation") from exc
        if any(type(key) is not str for key in keys):
            raise TypeError(f"{name} keys must be exact strings")
        if len(keys) != len(set(keys)):
            raise TypeError(f"{name} keys must be unique")
        try:
            observed = {key: value[key] for key in keys}  # type: ignore[index]
        except (KeyError, TypeError) as exc:
            raise TypeError(f"{name} could not be snapshotted exactly once") from exc
        return MappingProxyType(
            {
                key: _snapshot_deep_frozen_json(item, name=f"{name}.{key}")
                for key, item in observed.items()
            }
        )
    raise TypeError(f"{name} must be a deeply frozen exact JSON tree")


def _validate_deep_frozen_json(value: object, *, name: str) -> None:
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        _exact_float(value, name=name)
        return
    if type(value) is tuple:
        for index, item in enumerate(value):
            _validate_deep_frozen_json(item, name=f"{name}[{index}]")
        return
    if type(value) is _MAPPING_PROXY_TYPE:
        for key, item in value.items():
            _identifier(key, name=f"{name} key")
            _validate_deep_frozen_json(item, name=f"{name}.{key}")
        return
    raise TypeError(f"{name} must be a deeply frozen exact JSON tree")


def _typed_json_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is _MAPPING_PROXY_TYPE:
        if tuple(left.keys()) != tuple(right.keys()):
            return False
        return all(_typed_json_equal(left[key], right[key]) for key in left)
    if type(left) is tuple:
        return len(left) == len(right) and all(
            _typed_json_equal(a, b) for a, b in zip(left, right, strict=True)
        )
    if type(left) is float:
        return left.hex() == right.hex()
    return left == right


def _validate_configuration_document(document: Mapping[str, Any]) -> None:
    _validate_json_tree(document)
    if document.get("schema_version") != "0.2.0":
        raise MCoreV02CoordinateConfigurationError("schema version drifted")
    if (
        type(document.get("status")) is not str
        or document.get("status") != CONTRACT_STATUS
        or type(document.get("execution_authorized")) is not bool
        or document.get("execution_authorized") is not False
    ):
        raise MCoreV02CoordinateConfigurationError(
            "coordinate contract must remain held and unauthorized"
        )
    scope = document.get("scientific_scope")
    expected_scope = {
        "domain": "urban_road_traffic_network_signal_control",
        "network_meaning": "road_transportation_network_only",
        "purpose": "result_neutral_output_coordinate_software_contract",
    }
    if type(scope) is not dict or not _typed_json_equal(
        _deep_freeze(scope), _deep_freeze(expected_scope)
    ):
        raise MCoreV02CoordinateConfigurationError("road-network scientific scope drifted")
    claims = document.get("claim_boundary")
    expected_claims = {
        "causal_effect_claimed": False,
        "empirical_evidence_claimed": False,
        "field_control_effectiveness_claimed": False,
        "publication_readiness_claimed": False,
        "research_simulation_executed": False,
    }
    if type(claims) is not dict or not _typed_json_equal(
        _deep_freeze(claims), _deep_freeze(expected_claims)
    ):
        raise MCoreV02CoordinateConfigurationError("claim boundary drifted")
    tolerances = document.get("validation_tolerances")
    expected_tolerances = {
        "absolute_comparison": PHYSICAL_INVARIANT_ATOL,
        "applies_to": [
            "movement_block_vs_positive_union_reference_scale",
            "realized_flow_vs_demand",
            "realized_flow_vs_exogenous_effective_movement_capacity",
            "remaining_storage_selected_and_dormant_lower_envelope",
            "remaining_storage_unselected_road_capacity_upper_envelope",
        ],
        "interpretation": "absolute_tolerance_only_no_relative_tolerance",
    }
    if type(tolerances) is not dict or not _typed_json_equal(
        _deep_freeze(tolerances), _deep_freeze(expected_tolerances)
    ):
        raise MCoreV02CoordinateConfigurationError("physical-invariant tolerance drifted")
    geometry = document.get("geometry")
    if type(geometry) is not dict:
        raise MCoreV02CoordinateConfigurationError("geometry must be an exact object")
    if (
        tuple(geometry.get("link_order", ())) != LINK_ORDER
        or geometry.get("G0_total_cell_count") != 20
        or type(geometry.get("G0_total_cell_count")) is not int
        or geometry.get("G0_dx") != G0_DX
        or type(geometry.get("G0_dx")) is not float
        or geometry.get("S_jam") != S_JAM
        or type(geometry.get("S_jam")) is not float
        or geometry.get("jam_density") != JAM_DENSITY
        or type(geometry.get("jam_density")) is not float
        or geometry.get("dormant_link_id_by_topology") != dict(_DORMANT_LINK_ID)
        or geometry.get("dormant_link_state_rule")
        != "density_exact_positive_zero_and_remaining_storage_exact_jam_at_every_boundary"
    ):
        raise MCoreV02CoordinateConfigurationError("common G0 geometry drifted")
    coordinates = document.get("coordinates")
    if type(coordinates) is not dict or tuple(sorted(coordinates)) != tuple(
        sorted(COORDINATE_ORDER)
    ):
        raise MCoreV02CoordinateConfigurationError("coordinate registry drifted")
    movement = coordinates["MOVEMENT_DEMAND_CAPACITY_FLOW"]
    if type(movement) is not dict:
        raise MCoreV02CoordinateConfigurationError("movement coordinate must be an exact object")
    if (
        tuple(tuple(pair) for pair in movement.get("movement_order", ())) != MOVEMENT_ORDER
        or tuple(movement.get("reference_scales", ())) != MOVEMENT_REFERENCE_SCALES
        or tuple(movement.get("block_order", ())) != MOVEMENT_BLOCK_ORDER
        or movement.get("sample_location") != "N_plus_1_step_boundary_records_required"
        or movement.get("dormant_union_movement_index_by_topology") != dict(_DORMANT_MOVEMENT_INDEX)
        or movement.get("exogenous_effective_movement_capacity_definition")
        != EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY_DEFINITION
        or movement.get("exogenous_effective_movement_capacity_definition_status")
        != "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION"
        or tuple(movement.get("raw_physical_invariants", ()))
        != (
            "each_block_is_no_greater_than_its_positive_union_reference_scale",
            "realized_flow_is_no_greater_than_demand",
            "realized_flow_is_no_greater_than_exogenous_effective_movement_capacity",
            "alpha_conditioned_dormant_union_movement_is_exact_positive_zero",
        )
    ):
        raise MCoreV02CoordinateConfigurationError("movement layout drifted")
    external = coordinates["EXTERNAL_QUEUE_CUMULATIVE_FLOW"]
    if type(external) is not dict:
        raise MCoreV02CoordinateConfigurationError("external coordinate must be an exact object")
    expected_external_order = {
        "CUMULATIVE_ADMITTED": ["SOURCE:AGGREGATE_VEHICLE_CLASS"],
        "CUMULATIVE_DISCHARGED": [
            "MATCHED_BYPASS:AGGREGATE_VEHICLE_CLASS",
            "PRIMARY_EXIT:AGGREGATE_VEHICLE_CLASS",
        ],
        "EXTERNAL_QUEUE": ["SOURCE:AGGREGATE_VEHICLE_CLASS"],
    }
    if (
        tuple(external.get("block_order", ())) != EXTERNAL_BLOCK_ORDER
        or type(external.get("coordinate_order")) is not dict
        or not _typed_json_equal(
            _deep_freeze(external["coordinate_order"]),
            _deep_freeze(expected_external_order),
        )
        or external.get("reference_scale") != S_JAM
        or external.get("active_set_rule") != "ALL_ROAD_CELLS_only"
        or external.get("cumulative_origin_rule")
        != ("admitted_and_discharged_are_reset_to_exact_positive_zero_at_event_onset_t_equals_2")
        or external.get("dormant_sink_rule")
        != "MATCHED_RETURN_ON_requires_exact_zero_MATCHED_BYPASS_cumulative_discharge"
    ):
        raise MCoreV02CoordinateConfigurationError("external-state layout drifted")
    active = document.get("active_sets")
    if type(active) is not dict or tuple(active.get("active_set_order", ())) != ACTIVE_SET_ORDER:
        raise MCoreV02CoordinateConfigurationError("active-set registry drifted")
    if tuple(active.get("feedback_loop", ())) != ("TRUNK", "FEEDBACK_RETURN"):
        raise MCoreV02CoordinateConfigurationError("feedback-loop support drifted")
    expected_capacity_truth = {
        "MATCHED_RETURN_OFF": {
            "FEEDBACK_RETURN": [],
            "MATCHED_BYPASS": ["SOURCE", "TRUNK"],
            "PRIMARY_EXIT": ["SOURCE", "TRUNK"],
            "UPSTREAM": ["SOURCE"],
        },
        "MATCHED_RETURN_ON": {
            "FEEDBACK_RETURN": ["SOURCE", "TRUNK"],
            "MATCHED_BYPASS": [],
            "PRIMARY_EXIT": ["SOURCE", "TRUNK", "FEEDBACK_RETURN"],
            "UPSTREAM": ["SOURCE"],
        },
    }
    expected_initial_truth = {
        "MATCHED_RETURN_OFF": {
            "DOWNSTREAM_BUMP": ["SOURCE", "TRUNK"],
            "MASS_PRESERVING_UPSTREAM_SHIFT": [],
            "NEAR_SPILLBACK_WAVE_PACKET": ["SOURCE"],
            "UPSTREAM_BUMP": [],
        },
        "MATCHED_RETURN_ON": {
            "DOWNSTREAM_BUMP": ["SOURCE", "TRUNK", "FEEDBACK_RETURN"],
            "MASS_PRESERVING_UPSTREAM_SHIFT": [],
            "NEAR_SPILLBACK_WAVE_PACKET": ["SOURCE", "FEEDBACK_RETURN"],
            "UPSTREAM_BUMP": [],
        },
    }
    if not _typed_json_equal(
        _deep_freeze(active.get("capacity_upstream_truth_table")),
        _deep_freeze(expected_capacity_truth),
    ) or not _typed_json_equal(
        _deep_freeze(active.get("initial_upstream_truth_table")),
        _deep_freeze(expected_initial_truth),
    ):
        raise MCoreV02CoordinateConfigurationError("active-road truth table drifted")
    aggregation = document.get("aggregation")
    horizons = document.get("horizons")
    if type(aggregation) is not dict or type(horizons) is not dict:
        raise MCoreV02CoordinateConfigurationError("grid or horizon registry missing")
    if aggregation.get("grid_refinement_factor") != dict(_GRID_REFINEMENT):
        raise MCoreV02CoordinateConfigurationError("grid refinement drifted")
    expected_counts = {grid: dict(values) for grid, values in _SAMPLE_COUNTS.items()}
    if horizons.get("sample_counts") != expected_counts:
        raise MCoreV02CoordinateConfigurationError("horizon sample counts drifted")
    capacity = document.get("capacity_input")
    if type(capacity) is not dict or (
        type(capacity.get("denominator_floor")) is not float
        or capacity.get("denominator_floor") != DENOMINATOR_FLOOR
        or capacity.get("scheduled_denominator_horizon") != "H4"
    ):
        raise MCoreV02CoordinateConfigurationError("capacity denominator policy drifted")
    paired = document.get("paired_response")
    expected_paired = {
        "definition": (
            "perturbed_coordinate_trajectory_minus_paired_reference_coordinate_trajectory"
        ),
        "identity_requirements": [
            "coordinate_id",
            "active_set_id",
            "active_road_projection_identity",
            "boundary_times",
            "block_order",
            "reference_scales",
            "spatial_weights",
        ],
        "orientation": "perturbed_minus_reference",
        "pairing_identity_status": "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION",
        "raw_coordinate_norm_as_response_forbidden": True,
    }
    if type(paired) is not dict or not _typed_json_equal(
        _deep_freeze(paired), _deep_freeze(expected_paired)
    ):
        raise MCoreV02CoordinateConfigurationError("paired-response definition drifted")
    binding = document.get("identity_binding")
    expected_binding = {
        "matched_union_config_sha256": M_CORE_MATCHED_UNION_CONFIG_SHA256,
        "phase1_roster_config_sha256": M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
    }
    if type(binding) is not dict or not _typed_json_equal(
        _deep_freeze(binding), _deep_freeze(expected_binding)
    ):
        raise MCoreV02CoordinateConfigurationError("upstream contract identity binding drifted")


def _validate_bound_configuration_files() -> None:
    for path, expected, label in (
        (
            M_CORE_MATCHED_UNION_CONFIG_PATH,
            M_CORE_MATCHED_UNION_CONFIG_SHA256,
            "matched-union network",
        ),
        (M_CORE_PHASE1_ROSTER_CONFIG_PATH, M_CORE_PHASE1_ROSTER_CONFIG_SHA256, "Phase-1 roster"),
    ):
        observed = hashlib.sha256(path.resolve(strict=True).read_bytes()).hexdigest()
        if observed != expected:
            raise MCoreV02CoordinateConfigurationError(
                f"bound {label} configuration SHA-256 drifted"
            )


@dataclass(frozen=True, slots=True)
class MCoreV02CoordinateContract:
    """Immutable byte identity and deeply frozen coordinate document."""

    path: Path
    sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
        if type(self) is not MCoreV02CoordinateContract:
            raise TypeError("configuration must have the exact contract type")
        if type(self.path) is not type(Path(".")):
            raise TypeError("configuration path must be an exact platform pathlib path")
        if (
            type(self.sha256) is not str
            or len(self.sha256) != 64
            or any(char not in "0123456789abcdef" for char in self.sha256)
        ):
            raise TypeError("configuration sha256 must be lowercase hexadecimal SHA-256")
        if type(self.document) is not _MAPPING_PROXY_TYPE:
            raise TypeError("configuration document must be a mappingproxy")
        resolved = self.path.resolve(strict=True)
        raw = resolved.read_bytes()
        observed = hashlib.sha256(raw).hexdigest()
        if observed != self.sha256 or observed != M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256:
            raise MCoreV02CoordinateConfigurationError(
                "configuration path, bytes, digest and declared identity disagree"
            )
        decoded = _decode_json(raw)
        _validate_configuration_document(decoded)
        canonical = _deep_freeze(decoded)
        supplied = _snapshot_deep_frozen_json(
            self.document,
            name="configuration.document",
        )
        if not _typed_json_equal(supplied, canonical):
            raise MCoreV02CoordinateConfigurationError(
                "configuration document is not the typed byte-derived JSON tree"
            )
        object.__setattr__(self, "path", resolved)
        object.__setattr__(self, "document", canonical)
        _validate_bound_configuration_files()


def load_m_core_v02_coordinate_contract(
    path: Path = M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
) -> MCoreV02CoordinateContract:
    """Load the canonical coordinate contract and bind it to its frozen digest."""

    if type(path) is not type(Path(".")):
        raise TypeError("path must be an exact platform pathlib path")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256:
        raise MCoreV02CoordinateConfigurationError("configuration SHA-256 drifted")
    decoded = _decode_json(raw)
    _validate_configuration_document(decoded)
    _validate_bound_configuration_files()
    return MCoreV02CoordinateContract(path.resolve(strict=True), digest, _deep_freeze(decoded))


@dataclass(frozen=True, slots=True)
class ActiveRoadProjection:
    """Ordered active road supports for one matched scenario anchor.

    ``scenario_status`` is the positive-dose classification.  Zero dose has
    higher precedence and is classified separately as ``DEGENERATE``.
    """

    topology_id: str
    perturbation_family: str
    anchor_id: str
    scenario_status: str
    roads_by_active_set: Mapping[str, tuple[str, ...]]
    configuration_sha256: str

    def __post_init__(self) -> None:
        if type(self) is not ActiveRoadProjection:
            raise TypeError("active-road projection must have the exact contract type")
        topology = _identifier(self.topology_id, name="topology_id")
        if topology not in TOPOLOGY_ORDER:
            raise ValueError("unknown matched topology_id")
        family = _identifier(self.perturbation_family, name="perturbation_family")
        if family not in {"MOVEMENT_CAPACITY_LOSS", "INITIAL_STATE_PERTURBATION"}:
            raise ValueError("unknown perturbation_family")
        _identifier(self.anchor_id, name="anchor_id")
        status = _identifier(self.scenario_status, name="scenario_status")
        if status not in {APPLICABLE, STRUCTURAL_NOT_APPLICABLE}:
            raise ValueError("invalid scenario_status")
        if type(self.roads_by_active_set) is not _MAPPING_PROXY_TYPE:
            raise TypeError("roads_by_active_set must be a mappingproxy")
        snapshot = _snapshot_deep_frozen_json(
            self.roads_by_active_set,
            name="roads_by_active_set",
        )
        if type(snapshot) is not _MAPPING_PROXY_TYPE:
            raise TypeError("roads_by_active_set snapshot must be a mappingproxy")
        object.__setattr__(self, "roads_by_active_set", snapshot)
        if (
            type(self.configuration_sha256) is not str
            or self.configuration_sha256 != M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256
        ):
            raise MCoreV02CoordinateValidationError(
                "active-road projection configuration digest drifted"
            )
        if tuple(snapshot.keys()) != ACTIVE_SET_ORDER:
            raise MCoreV02CoordinateValidationError("active-set key order drifted")
        for active_set_id, roads in snapshot.items():
            _identifier(active_set_id, name="active_set_id")
            if type(roads) is not tuple:
                raise TypeError("active road support must be an exact tuple")
            if any(type(road) is not str or road not in LINK_ORDER for road in roads):
                raise TypeError("active road support contains a noncanonical road id")
            if len(set(roads)) != len(roads):
                raise ValueError("active road support contains duplicates")
            indices = tuple(LINK_ORDER.index(road) for road in roads)
            if indices != tuple(sorted(indices)):
                raise MCoreV02CoordinateValidationError(
                    "active road support must follow common link order"
                )
        if family == "MOVEMENT_CAPACITY_LOSS":
            if self.anchor_id not in _CAPACITY_DIRECT:
                raise ValueError("unknown capacity event location")
            expected_direct = _CAPACITY_DIRECT[self.anchor_id]
            expected_upstream = _CAPACITY_UPSTREAM[topology][self.anchor_id]
            expected_status = (
                STRUCTURAL_NOT_APPLICABLE
                if (topology, self.anchor_id) in _ZERO_BASELINE_CAPACITY_EVENTS
                else APPLICABLE
            )
        else:
            if self.anchor_id not in _INITIAL_DIRECT:
                raise ValueError("unknown initial-state direction")
            expected_direct = _INITIAL_DIRECT[self.anchor_id]
            expected_upstream = _INITIAL_UPSTREAM[topology][self.anchor_id]
            expected_status = APPLICABLE
        expected_roads = (
            expected_upstream,
            (expected_direct,),
            ("TRUNK", "FEEDBACK_RETURN"),
            LINK_ORDER,
        )
        if tuple(snapshot.values()) != expected_roads:
            raise MCoreV02CoordinateValidationError(
                "active-road projection content drifted from its scenario anchor"
            )
        if status != expected_status:
            raise MCoreV02CoordinateValidationError(
                "active-road projection scenario status drifted"
            )

    def roads(self, active_set_id: str) -> tuple[str, ...]:
        """Return one immutable ordered road support."""

        ActiveRoadProjection.__post_init__(self)
        active_set_id = _identifier(active_set_id, name="active_set_id")
        if active_set_id not in ACTIVE_SET_ORDER:
            raise ValueError("unknown active_set_id")
        return self.roads_by_active_set[active_set_id]


@dataclass(frozen=True, slots=True)
class CoordinateDisposition:
    """Separates structural absence from a numerically degenerate denominator."""

    coordinate_id: str
    active_set_id: str
    status: str
    reason: str
    projection: ActiveRoadProjection

    def __post_init__(self) -> None:
        if type(self) is not CoordinateDisposition:
            raise TypeError("coordinate disposition must have the exact contract type")
        coordinate = _identifier(self.coordinate_id, name="coordinate_id")
        if coordinate not in COORDINATE_ORDER:
            raise ValueError("unknown coordinate_id")
        active_set = _identifier(self.active_set_id, name="active_set_id")
        if active_set not in ACTIVE_SET_ORDER:
            raise ValueError("unknown active_set_id")
        status = _identifier(self.status, name="status")
        if status not in {
            APPLICABLE,
            STRUCTURAL_NOT_APPLICABLE,
        }:
            raise ValueError("coordinate disposition cannot encode degeneracy")
        reason = _identifier(self.reason, name="reason")
        if type(self.projection) is not ActiveRoadProjection:
            raise TypeError("coordinate disposition requires an exact active-road projection")
        ActiveRoadProjection.__post_init__(self.projection)
        roads = self.projection.roads(active_set)
        if coordinate == "EXTERNAL_QUEUE_CUMULATIVE_FLOW":
            expected_applicable = active_set == "ALL_ROAD_CELLS"
            expected_reason = (
                "external queue and cumulative boundary flows are global boundary coordinates"
                if expected_applicable
                else "external boundary coordinates have no local road-support projection"
            )
        elif coordinate == "MOVEMENT_DEMAND_CAPACITY_FLOW":
            expected_applicable = bool(movement_indices_for_roads(roads))
            expected_reason = (
                "road support selects at least one receiving-road movement"
                if expected_applicable
                else "road support selects no receiving-road movement"
            )
        else:
            expected_applicable = bool(roads)
            expected_reason = (
                "road support contains G0 cells"
                if expected_applicable
                else "road support contains no G0 cells"
            )
        expected_status = APPLICABLE if expected_applicable else STRUCTURAL_NOT_APPLICABLE
        if status != expected_status or reason != expected_reason:
            raise MCoreV02CoordinateValidationError(
                "coordinate disposition is not derived from its active-road projection"
            )


@dataclass(frozen=True, slots=True)
class HomogeneousCoordinateBlock:
    """One homogeneous time-by-coordinate block with fixed physical scaling."""

    block_id: str
    times: NDArray[np.float64]
    values: NDArray[np.float64]
    reference_scales: NDArray[np.float64]
    spatial_weights: NDArray[np.float64]
    trajectory_role: str = "RAW_COORDINATE"

    def __post_init__(self) -> None:
        if type(self) is not HomogeneousCoordinateBlock:
            raise TypeError("homogeneous block must have the exact contract type")
        _identifier(self.block_id, name="block_id")
        role = _identifier(self.trajectory_role, name="trajectory_role")
        if role not in {"RAW_COORDINATE", "PAIRED_RESPONSE"}:
            raise ValueError("unknown homogeneous trajectory_role")
        times = _validate_frozen_array(self.times, name="times", ndim=1)
        values = _validate_frozen_array(self.values, name="values", ndim=2)
        scales = _validate_frozen_array(
            self.reference_scales,
            name="reference_scales",
            ndim=1,
            nonnegative=True,
        )
        weights = _validate_frozen_array(
            self.spatial_weights,
            name="spatial_weights",
            ndim=1,
            nonnegative=True,
        )
        if times.size < 2 or np.any(np.diff(times) <= 0.0):
            raise ValueError("times must be strictly increasing with at least two boundaries")
        if values.shape != (times.size, scales.size) or weights.shape != scales.shape:
            raise MCoreV02CoordinateValidationError("homogeneous block shape drifted")
        if np.any(scales <= 0.0):
            raise ValueError("reference scales must remain strictly positive")
        if np.any(weights <= 0.0):
            raise ValueError("spatial weights must remain strictly positive")


@dataclass(frozen=True, slots=True)
class CompositeCoordinateTrajectory:
    """Three homogeneous blocks combined only after separate normalization."""

    coordinate_id: str
    blocks: tuple[
        HomogeneousCoordinateBlock, HomogeneousCoordinateBlock, HomogeneousCoordinateBlock
    ]

    def __post_init__(self) -> None:
        if type(self) is not CompositeCoordinateTrajectory:
            raise TypeError("composite trajectory must have the exact contract type")
        coordinate = _identifier(self.coordinate_id, name="coordinate_id")
        if coordinate == "MOVEMENT_DEMAND_CAPACITY_FLOW":
            expected = MOVEMENT_BLOCK_ORDER
        elif coordinate == "EXTERNAL_QUEUE_CUMULATIVE_FLOW":
            expected = EXTERNAL_BLOCK_ORDER
        else:
            raise ValueError("only heterogeneous three-block coordinates are composite")
        if type(self.blocks) is not tuple or len(self.blocks) != 3:
            raise TypeError("composite blocks must be an exact three-element tuple")
        if any(type(block) is not HomogeneousCoordinateBlock for block in self.blocks):
            raise TypeError("composite contains a non-exact homogeneous block")
        for block in self.blocks:
            HomogeneousCoordinateBlock.__post_init__(block)
        if tuple(block.block_id for block in self.blocks) != expected:
            raise MCoreV02CoordinateValidationError("composite block order drifted")
        roles = tuple(block.trajectory_role for block in self.blocks)
        if len(set(roles)) != 1:
            raise MCoreV02CoordinateValidationError(
                "composite blocks must share one trajectory role"
            )
        reference_times = self.blocks[0].times
        if any(
            block.times.shape != reference_times.shape
            or not np.array_equal(block.times, reference_times)
            for block in self.blocks[1:]
        ):
            raise MCoreV02CoordinateValidationError(
                "composite blocks must use identical boundary times"
            )


@dataclass(frozen=True, slots=True)
class CoordinateExtraction:
    """A numeric coordinate or an explicit structural N/A without numeric data."""

    disposition: CoordinateDisposition
    block: HomogeneousCoordinateBlock | None = None
    composite: CompositeCoordinateTrajectory | None = None
    total_remaining_storage: NDArray[np.float64] | None = None

    def __post_init__(self) -> None:
        if type(self) is not CoordinateExtraction:
            raise TypeError("coordinate extraction must have the exact contract type")
        if type(self.disposition) is not CoordinateDisposition:
            raise TypeError("disposition must be an exact CoordinateDisposition")
        CoordinateDisposition.__post_init__(self.disposition)
        if self.disposition.status == STRUCTURAL_NOT_APPLICABLE:
            if (
                self.block is not None
                or self.composite is not None
                or self.total_remaining_storage is not None
            ):
                raise ValueError("structural N/A must not carry numeric output")
            return
        present = int(self.block is not None) + int(self.composite is not None)
        if present != 1:
            raise ValueError("applicable extraction must carry exactly one numeric layout")
        if self.block is not None and type(self.block) is not HomogeneousCoordinateBlock:
            raise TypeError("block must be an exact HomogeneousCoordinateBlock")
        if self.composite is not None and type(self.composite) is not CompositeCoordinateTrajectory:
            raise TypeError("composite must be an exact CompositeCoordinateTrajectory")
        if self.block is not None:
            HomogeneousCoordinateBlock.__post_init__(self.block)
        if self.composite is not None:
            CompositeCoordinateTrajectory.__post_init__(self.composite)
        if self.total_remaining_storage is not None:
            _validate_frozen_array(
                self.total_remaining_storage,
                name="total_remaining_storage",
                ndim=1,
                nonnegative=True,
            )
        coordinate = self.disposition.coordinate_id
        if coordinate in {"NORMALIZED_DENSITY", "REMAINING_STORAGE"}:
            if self.block is None or self.block.block_id != coordinate:
                raise MCoreV02CoordinateValidationError(
                    "homogeneous extraction was relabelled or given a composite layout"
                )
        elif self.composite is None or self.composite.coordinate_id != coordinate:
            raise MCoreV02CoordinateValidationError(
                "composite extraction was relabelled or given a homogeneous layout"
            )
        if self.total_remaining_storage is not None and coordinate != "REMAINING_STORAGE":
            raise MCoreV02CoordinateValidationError(
                "total remaining storage belongs only to the storage coordinate"
            )
        if coordinate == "REMAINING_STORAGE" and self.total_remaining_storage is None:
            raise MCoreV02CoordinateValidationError(
                "remaining-storage extraction must retain total internal storage"
            )
        _validate_coordinate_extraction_layout(self)


@dataclass(frozen=True, slots=True)
class PairedCoordinateResponse:
    """Retained raw pair plus its signed perturbed-minus-reference trajectory."""

    pairing_id: str
    reference_scenario_id: str
    perturbed_scenario_id: str
    reference: CoordinateExtraction
    perturbed: CoordinateExtraction
    block: HomogeneousCoordinateBlock | None = None
    composite: CompositeCoordinateTrajectory | None = None
    runner_binding_status: str = "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION"
    execution_authorized: bool = False

    def __post_init__(self) -> None:
        if type(self) is not PairedCoordinateResponse:
            raise TypeError("paired response must have the exact contract type")
        _identifier(self.pairing_id, name="pairing_id")
        _identifier(self.reference_scenario_id, name="reference_scenario_id")
        _identifier(self.perturbed_scenario_id, name="perturbed_scenario_id")
        if (
            type(self.reference) is not CoordinateExtraction
            or type(self.perturbed) is not CoordinateExtraction
        ):
            raise TypeError("paired response requires exact coordinate extractions")
        CoordinateExtraction.__post_init__(self.reference)
        CoordinateExtraction.__post_init__(self.perturbed)
        _validate_pair_identity_and_layout(self.reference, self.perturbed)
        if (
            type(self.runner_binding_status) is not str
            or self.runner_binding_status != "RUNNER_BINDING_REQUIRED_BEFORE_RESEARCH_EXECUTION"
            or type(self.execution_authorized) is not bool
            or self.execution_authorized is not False
        ):
            raise MCoreV02CoordinateValidationError(
                "paired response must remain execution-held until runner evidence is bound"
            )
        if self.reference.disposition.status == STRUCTURAL_NOT_APPLICABLE:
            if self.block is not None or self.composite is not None:
                raise ValueError("structural paired response must not carry numeric output")
            return
        present = int(self.block is not None) + int(self.composite is not None)
        if present != 1:
            raise ValueError("numeric paired response requires exactly one response layout")
        expected_block, expected_composite = _construct_pair_difference(
            self.reference,
            self.perturbed,
        )
        if expected_block is not None:
            if type(self.block) is not HomogeneousCoordinateBlock:
                raise TypeError("paired homogeneous response block has the wrong type")
            _assert_same_block(self.block, expected_block, require_same_values=True)
        else:
            if expected_composite is None:
                raise RuntimeError("paired response reconstruction lost its composite layout")
            if type(self.composite) is not CompositeCoordinateTrajectory:
                raise TypeError("paired composite response has the wrong type")
            CompositeCoordinateTrajectory.__post_init__(self.composite)
            if self.composite.coordinate_id != expected_composite.coordinate_id:
                raise MCoreV02CoordinateValidationError("paired response coordinate id drifted")
            for observed, expected in zip(
                self.composite.blocks,
                expected_composite.blocks,
                strict=True,
            ):
                _assert_same_block(observed, expected, require_same_values=True)


@dataclass(frozen=True, slots=True)
class DirectionalRatio:
    """Scheduled directional ratio result with an explicit nonnumeric status."""

    status: str
    value: float | None
    numerator: float | None
    denominator: float | None
    input_horizon_id: str | None
    reason: str

    def __post_init__(self) -> None:
        if type(self) is not DirectionalRatio:
            raise TypeError("directional ratio must have the exact contract type")
        status = _identifier(self.status, name="status")
        if status not in {APPLICABLE, STRUCTURAL_NOT_APPLICABLE, DEGENERATE}:
            raise ValueError("unknown directional-ratio status")
        reason = _identifier(self.reason, name="reason")
        expected_reason = {
            STRUCTURAL_NOT_APPLICABLE: "coordinate or scenario is structurally not applicable",
            DEGENERATE: "scheduled H4 input norm is at or below the denominator floor",
            APPLICABLE: "numeric ratio uses the fixed H4 input denominator",
        }[status]
        if reason != expected_reason:
            raise MCoreV02CoordinateValidationError("directional-ratio reason drifted")
        if status == STRUCTURAL_NOT_APPLICABLE:
            if (
                self.value is not None
                or self.numerator is not None
                or self.denominator is not None
                or self.input_horizon_id is not None
            ):
                raise ValueError("structural N/A ratio must not contain numeric evidence")
            return
        if self.denominator is None:
            raise ValueError("applicable or degenerate ratio requires a denominator")
        if self.numerator is None:
            raise ValueError("applicable or degenerate ratio requires a numerator")
        _exact_float(self.numerator, name="numerator", nonnegative=True)
        _exact_float(self.denominator, name="denominator", nonnegative=True)
        horizon = _identifier(self.input_horizon_id, name="input_horizon_id")
        if horizon != "H4":
            raise ValueError("scheduled ratio denominator must use H4")
        if status == DEGENERATE:
            if self.value is not None:
                raise ValueError("degenerate denominator must not produce a numeric ratio")
            if self.denominator > DENOMINATOR_FLOOR:
                raise ValueError("degenerate status requires a denominator at or below the floor")
        elif self.value is None:
            raise ValueError("applicable ratio requires a numeric value")
        else:
            _exact_float(self.value, name="value", nonnegative=True)
            if self.denominator <= DENOMINATOR_FLOOR:
                raise ValueError("applicable status requires a denominator above the floor")
            if self.value != self.numerator / self.denominator:
                raise MCoreV02CoordinateValidationError(
                    "directional-ratio value is not numerator divided by denominator"
                )


def build_scenario_active_sets(
    topology_id: str,
    perturbation_family: str,
    anchor_id: str,
    *,
    configuration: MCoreV02CoordinateContract | None = None,
) -> ActiveRoadProjection:
    """Build all four active road sets from the fixed matched-arm truth tables.

    Initial-state active sets are always anchored by the direction template,
    including rows whose context also contains a fixed capacity event.
    """

    if configuration is None:
        configuration = load_m_core_v02_coordinate_contract()
    if type(configuration) is not MCoreV02CoordinateContract:
        raise TypeError("configuration must be an exact MCoreV02CoordinateContract")
    MCoreV02CoordinateContract.__post_init__(configuration)
    topology = _identifier(topology_id, name="topology_id")
    family = _identifier(perturbation_family, name="perturbation_family")
    anchor = _identifier(anchor_id, name="anchor_id")
    if topology not in TOPOLOGY_ORDER:
        raise ValueError("unknown matched topology_id")
    if family == "MOVEMENT_CAPACITY_LOSS":
        if anchor not in _CAPACITY_DIRECT:
            raise ValueError("unknown capacity event location")
        direct = _CAPACITY_DIRECT[anchor]
        upstream = _CAPACITY_UPSTREAM[topology][anchor]
        scenario_status = (
            STRUCTURAL_NOT_APPLICABLE
            if (topology, anchor) in _ZERO_BASELINE_CAPACITY_EVENTS
            else APPLICABLE
        )
    elif family == "INITIAL_STATE_PERTURBATION":
        if anchor not in _INITIAL_DIRECT:
            raise ValueError("unknown initial-state direction")
        direct = _INITIAL_DIRECT[anchor]
        upstream = _INITIAL_UPSTREAM[topology][anchor]
        scenario_status = APPLICABLE
    else:
        raise ValueError("unknown perturbation_family")
    roads = MappingProxyType(
        {
            "UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT": upstream,
            "DIRECT_EVENT_ROAD": (direct,),
            "FEEDBACK_LOOP": ("TRUNK", "FEEDBACK_RETURN"),
            "ALL_ROAD_CELLS": LINK_ORDER,
        }
    )
    return ActiveRoadProjection(
        topology,
        family,
        anchor,
        scenario_status,
        roads,
        configuration.sha256,
    )


def movement_indices_for_roads(active_roads: tuple[str, ...]) -> tuple[int, ...]:
    """Project road support to movements by the receiving (downstream) road."""

    if type(active_roads) is not tuple:
        raise TypeError("active_roads must be an exact tuple")
    for road in active_roads:
        if type(road) is not str or road not in LINK_ORDER:
            raise TypeError("active_roads contains a noncanonical road id")
    if len(set(active_roads)) != len(active_roads):
        raise ValueError("active_roads contains duplicates")
    indices = tuple(LINK_ORDER.index(road) for road in active_roads)
    if indices != tuple(sorted(indices)):
        raise MCoreV02CoordinateValidationError("active_roads must follow common link order")
    return tuple(
        index
        for index, (_sending, receiving) in enumerate(MOVEMENT_ORDER)
        if receiving in active_roads
    )


def classify_scenario_dose(projection: ActiveRoadProjection, epsilon: float) -> str:
    """Apply zero-dose precedence before positive-dose structural N/A."""

    if type(projection) is not ActiveRoadProjection:
        raise TypeError("projection must be an exact ActiveRoadProjection")
    ActiveRoadProjection.__post_init__(projection)
    dose = _exact_float(epsilon, name="epsilon", nonnegative=True)
    if dose > 1.0:
        raise ValueError("epsilon must not exceed one")
    if dose == 0.0:
        return DEGENERATE
    return projection.scenario_status


def coordinate_applicability(
    projection: ActiveRoadProjection,
    coordinate_id: str,
    active_set_id: str,
) -> CoordinateDisposition:
    """Classify structural applicability without inspecting numerical outcomes."""

    if type(projection) is not ActiveRoadProjection:
        raise TypeError("projection must be an exact ActiveRoadProjection")
    ActiveRoadProjection.__post_init__(projection)
    coordinate = _identifier(coordinate_id, name="coordinate_id")
    active_set = _identifier(active_set_id, name="active_set_id")
    if coordinate not in COORDINATE_ORDER or active_set not in ACTIVE_SET_ORDER:
        raise ValueError("unknown coordinate or active-set identity")
    roads = projection.roads(active_set)
    if coordinate == "EXTERNAL_QUEUE_CUMULATIVE_FLOW":
        applicable = active_set == "ALL_ROAD_CELLS"
        reason = (
            "external queue and cumulative boundary flows are global boundary coordinates"
            if applicable
            else "external boundary coordinates have no local road-support projection"
        )
    elif coordinate == "MOVEMENT_DEMAND_CAPACITY_FLOW":
        applicable = bool(movement_indices_for_roads(roads))
        reason = (
            "road support selects at least one receiving-road movement"
            if applicable
            else "road support selects no receiving-road movement"
        )
    else:
        applicable = bool(roads)
        reason = (
            "road support contains G0 cells" if applicable else "road support contains no G0 cells"
        )
    return CoordinateDisposition(
        coordinate,
        active_set,
        APPLICABLE if applicable else STRUCTURAL_NOT_APPLICABLE,
        reason,
        projection,
    )


def horizon_boundary_times(solver_grid_id: str, horizon_id: str) -> NDArray[np.float64]:
    """Return the exact inclusive step-boundary grid for one output horizon."""

    grid = _identifier(solver_grid_id, name="solver_grid_id")
    horizon = _identifier(horizon_id, name="horizon_id")
    if grid not in GRID_ORDER or horizon not in HORIZON_ORDER:
        raise ValueError("unknown grid or horizon identity")
    start, stop = _HORIZON_BOUNDS[horizon]
    count = _SAMPLE_COUNTS[grid][horizon]
    values = np.linspace(start, stop, count, endpoint=True, dtype=np.float64)
    values[0] = start
    values[-1] = stop
    expected_step = _GRID_DT[grid]
    if not np.allclose(np.diff(values), expected_step, rtol=0.0, atol=1.0e-14):
        raise RuntimeError("internal horizon grid is inconsistent with fixed solver dt")
    return _freeze_float64(values)


def _validate_grid_horizon_ids(solver_grid_id: str, horizon_id: str) -> None:
    grid = _identifier(solver_grid_id, name="solver_grid_id")
    horizon = _identifier(horizon_id, name="horizon_id")
    if grid not in GRID_ORDER or horizon not in HORIZON_ORDER:
        raise ValueError("unknown grid or horizon identity")


def trapezoid_time_weights(times: NDArray[np.float64]) -> NDArray[np.float64]:
    """Return raw trapezoidal integration weights with half-weight endpoints."""

    times = _require_float64_array(times, name="times", ndim=1)
    if times.size < 2 or np.any(np.diff(times) <= 0.0):
        raise ValueError("times must be strictly increasing with at least two boundaries")
    differences = np.diff(times)
    weights = np.empty(times.size, dtype=np.float64)
    weights[0] = differences[0] / 2.0
    weights[-1] = differences[-1] / 2.0
    if times.size > 2:
        weights[1:-1] = (differences[:-1] + differences[1:]) / 2.0
    return _freeze_float64(weights)


def _validate_expected_boundary_times(
    times: object, *, solver_grid_id: str, horizon_id: str
) -> NDArray[np.float64]:
    supplied = _require_float64_array(times, name="boundary_times", ndim=1)
    expected = horizon_boundary_times(solver_grid_id, horizon_id)
    if supplied.shape != expected.shape or not np.array_equal(supplied, expected):
        raise MCoreV02CoordinateValidationError(
            "boundary times must contain every N+1 solver boundary including the final boundary"
        )
    return supplied


def _identify_contract_boundary_times(times: NDArray[np.float64]) -> tuple[str, str]:
    matches: list[tuple[str, str]] = []
    for grid in GRID_ORDER:
        for horizon in HORIZON_ORDER:
            expected = horizon_boundary_times(grid, horizon)
            if times.shape == expected.shape and np.array_equal(times, expected):
                matches.append((grid, horizon))
    if len(matches) != 1:
        raise MCoreV02CoordinateValidationError(
            "coordinate block times do not match exactly one frozen grid/horizon boundary set"
        )
    return matches[0]


def _validate_coordinate_extraction_layout(extraction: CoordinateExtraction) -> None:
    """Reconstruct the raw-coordinate layout even for direct dataclass construction."""

    disposition = extraction.disposition
    roads = disposition.projection.roads(disposition.active_set_id)
    coordinate = disposition.coordinate_id
    if extraction.block is not None:
        blocks = (extraction.block,)
    elif extraction.composite is not None:
        blocks = extraction.composite.blocks
    else:
        raise RuntimeError("applicable coordinate extraction lost its numeric layout")
    _identify_contract_boundary_times(blocks[0].times)
    for block in blocks:
        if block.trajectory_role != "RAW_COORDINATE":
            raise MCoreV02CoordinateValidationError(
                "coordinate extraction must retain raw-coordinate blocks"
            )
        if np.any(block.values < 0.0):
            raise ValueError("raw coordinate extraction values must be nonnegative")

    dormant_link = _DORMANT_LINK_ID[disposition.projection.topology_id]
    if coordinate in {"NORMALIZED_DENSITY", "REMAINING_STORAGE"}:
        block = blocks[0]
        expected_columns = 4 * len(roads)
        if block.values.shape[1] != expected_columns:
            raise MCoreV02CoordinateValidationError(
                "road-cell coordinate count drifted from the active-road support"
            )
        if not np.array_equal(block.reference_scales, np.ones(expected_columns)):
            raise MCoreV02CoordinateValidationError("road-cell reference scales drifted")
        expected_weight = G0_DX if coordinate == "NORMALIZED_DENSITY" else 1.0
        if not np.array_equal(
            block.spatial_weights,
            np.full(expected_columns, expected_weight, dtype=np.float64),
        ):
            raise MCoreV02CoordinateValidationError("road-cell spatial weights drifted")
        upper = 1.0 if coordinate == "NORMALIZED_DENSITY" else G0_DX / S_JAM
        if np.any(block.values > upper):
            raise ValueError("road-cell coordinate exceeds its frozen physical range")
        if coordinate == "REMAINING_STORAGE":
            total = extraction.total_remaining_storage
            if total is None or total.shape != (block.times.size,) or np.any(total > S_JAM):
                raise MCoreV02CoordinateValidationError(
                    "total internal remaining-storage evidence drifted"
                )
            selected_total = np.sum(block.values, axis=1, dtype=np.float64) * S_JAM
            tolerance = PHYSICAL_INVARIANT_ATOL
            dormant_unselected_storage = 4.0 * G0_DX if dormant_link not in roads else 0.0
            unselected_storage_capacity = (len(LINK_ORDER) - len(roads)) * 4.0 * G0_DX
            minimum_total = selected_total + dormant_unselected_storage
            maximum_total = selected_total + unselected_storage_capacity
            if np.any(minimum_total > total + tolerance):
                raise MCoreV02CoordinateValidationError(
                    "retained network storage is below the selected and dormant-road minimum"
                )
            if np.any(total > maximum_total + tolerance):
                raise MCoreV02CoordinateValidationError(
                    "retained network storage exceeds the realizable unselected-road capacity"
                )
        if dormant_link in roads:
            start = roads.index(dormant_link) * 4
            dormant_values = block.values[:, start : start + 4]
            expected_dormant = 0.0 if coordinate == "NORMALIZED_DENSITY" else G0_DX / S_JAM
            if np.any(dormant_values != expected_dormant):
                raise MCoreV02CoordinateValidationError(
                    "alpha-conditioned dormant road state drifted"
                )
        return

    if coordinate == "MOVEMENT_DEMAND_CAPACITY_FLOW":
        selected_indices = movement_indices_for_roads(roads)
        expected_scales = np.asarray(
            tuple(MOVEMENT_REFERENCE_SCALES[index] for index in selected_indices),
            dtype=np.float64,
        )
        expected_weights = expected_scales / np.sum(expected_scales)
        for block in blocks:
            if block.values.shape[1] != len(selected_indices):
                raise MCoreV02CoordinateValidationError(
                    "movement coordinate count drifted from receiving-road projection"
                )
            if not np.array_equal(block.reference_scales, expected_scales) or not np.array_equal(
                block.spatial_weights,
                expected_weights,
            ):
                raise MCoreV02CoordinateValidationError(
                    "movement scales or normalized spatial weights drifted"
                )
            if np.any(block.values > expected_scales[np.newaxis, :] + PHYSICAL_INVARIANT_ATOL):
                raise MCoreV02CoordinateValidationError(
                    "movement coordinate exceeds its frozen nominal scale"
                )
        demand, exogenous_movement_capacity, flow = (block.values for block in blocks)
        if np.any(flow > demand + PHYSICAL_INVARIANT_ATOL) or np.any(
            flow > exogenous_movement_capacity + PHYSICAL_INVARIANT_ATOL
        ):
            raise MCoreV02CoordinateValidationError(
                "realized movement flow exceeds demand or exogenous effective movement capacity"
            )
        dormant = _DORMANT_MOVEMENT_INDEX[disposition.projection.topology_id]
        if dormant in selected_indices:
            local_column = selected_indices.index(dormant)
            if any(np.any(block.values[:, local_column] != 0.0) for block in blocks):
                raise MCoreV02CoordinateValidationError(
                    "alpha-conditioned dormant union movement must remain exactly zero"
                )
        return

    if coordinate != "EXTERNAL_QUEUE_CUMULATIVE_FLOW":
        raise RuntimeError("unknown coordinate reached extraction layout validation")
    expected_shapes = (
        (blocks[0].times.size, 1),
        (blocks[0].times.size, 1),
        (blocks[0].times.size, 2),
    )
    expected_weights = ((1.0,), (1.0,), (0.5, 0.5))
    for block, shape, weights in zip(blocks, expected_shapes, expected_weights, strict=True):
        if block.values.shape != shape:
            raise MCoreV02CoordinateValidationError("external coordinate shape drifted")
        if not np.array_equal(block.reference_scales, np.full(shape[1], S_JAM)):
            raise MCoreV02CoordinateValidationError("external reference scale drifted")
        if not np.array_equal(block.spatial_weights, np.asarray(weights, dtype=np.float64)):
            raise MCoreV02CoordinateValidationError("external spatial weights drifted")
    admitted = blocks[1].values
    discharged = blocks[2].values
    if np.any(admitted[0] != 0.0) or np.any(discharged[0] != 0.0):
        raise MCoreV02CoordinateValidationError(
            "cumulative boundary flows must start at exact event-onset positive zero"
        )
    if np.any(np.diff(admitted, axis=0) < 0.0) or np.any(np.diff(discharged, axis=0) < 0.0):
        raise ValueError("cumulative boundary flows must be nondecreasing")
    if disposition.projection.topology_id == "MATCHED_RETURN_ON" and np.any(
        discharged[:, 0] != 0.0
    ):
        raise MCoreV02CoordinateValidationError(
            "dormant matched-bypass sink discharge must remain exactly zero in the ON topology"
        )


def _validate_link_order(link_order: tuple[str, ...]) -> None:
    _strict_order(link_order, LINK_ORDER, name="link_order")


def _validate_movement_order(movement_order: tuple[tuple[str, str], ...]) -> None:
    _strict_order(movement_order, MOVEMENT_ORDER, name="movement_order")


def _validate_density_shape(
    density: object, *, solver_grid_id: str, boundary_count: int
) -> NDArray[np.float64]:
    grid = _identifier(solver_grid_id, name="solver_grid_id")
    if grid not in GRID_ORDER:
        raise ValueError("unknown solver_grid_id")
    array = _require_float64_array(density, name="density", ndim=3, nonnegative=True)
    expected_shape = (boundary_count, len(LINK_ORDER), 4 * _GRID_REFINEMENT[grid])
    if array.shape != expected_shape:
        raise MCoreV02CoordinateValidationError(
            f"density shape must equal {expected_shape!r} in common link order"
        )
    if np.any(array > JAM_DENSITY):
        raise ValueError("density exceeds fixed jam density")
    return array


def _validate_dormant_link_density(
    density: NDArray[np.float64],
    projection: ActiveRoadProjection,
) -> None:
    dormant_link = _DORMANT_LINK_ID[projection.topology_id]
    dormant_index = LINK_ORDER.index(dormant_link)
    if np.any(density[:, dormant_index, :] != 0.0):
        raise MCoreV02CoordinateValidationError(
            "alpha-conditioned dormant road density must remain exactly zero"
        )


def aggregate_density_to_g0(
    density: NDArray[np.float64], solver_grid_id: str
) -> NDArray[np.float64]:
    """Conservatively average a native grid to four G0 cells per road link."""

    grid = _identifier(solver_grid_id, name="solver_grid_id")
    if grid not in GRID_ORDER:
        raise ValueError("unknown solver_grid_id")
    array = _require_float64_array(density, name="density", ndim=3, nonnegative=True)
    factor = _GRID_REFINEMENT[grid]
    if array.shape[1:] != (len(LINK_ORDER), 4 * factor):
        raise MCoreV02CoordinateValidationError("native density grid shape drifted")
    if np.any(array > JAM_DENSITY):
        raise ValueError("density exceeds fixed jam density")
    grouped = array.reshape(array.shape[0], len(LINK_ORDER), 4, factor)
    result = np.mean(grouped, axis=3, dtype=np.float64)
    return _freeze_float64(np.ascontiguousarray(result, dtype=np.float64))


def aggregate_storage_to_g0(
    native_cell_storage_mass: NDArray[np.float64], solver_grid_id: str
) -> NDArray[np.float64]:
    """Conservatively sum native cell storage mass into four G0 cells."""

    grid = _identifier(solver_grid_id, name="solver_grid_id")
    if grid not in GRID_ORDER:
        raise ValueError("unknown solver_grid_id")
    array = _require_float64_array(
        native_cell_storage_mass,
        name="native_cell_storage_mass",
        ndim=3,
        nonnegative=True,
    )
    factor = _GRID_REFINEMENT[grid]
    if array.shape[1:] != (len(LINK_ORDER), 4 * factor):
        raise MCoreV02CoordinateValidationError("native storage grid shape drifted")
    grouped = array.reshape(array.shape[0], len(LINK_ORDER), 4, factor)
    result = np.sum(grouped, axis=3, dtype=np.float64)
    return _freeze_float64(np.ascontiguousarray(result, dtype=np.float64))


def _make_block(
    block_id: str,
    times: NDArray[np.float64],
    values: NDArray[np.float64],
    reference_scales: NDArray[np.float64],
    spatial_weights: NDArray[np.float64],
    *,
    trajectory_role: str = "RAW_COORDINATE",
) -> HomogeneousCoordinateBlock:
    _identifier(block_id, name="block_id")
    role = _identifier(trajectory_role, name="trajectory_role")
    checked_times = _require_float64_array(times, name="times", ndim=1)
    checked_values = _require_float64_array(values, name="values", ndim=2)
    checked_scales = _require_float64_array(
        reference_scales,
        name="reference_scales",
        ndim=1,
        nonnegative=True,
    )
    checked_weights = _require_float64_array(
        spatial_weights,
        name="spatial_weights",
        ndim=1,
        nonnegative=True,
    )
    return HomogeneousCoordinateBlock(
        block_id,
        _freeze_float64(checked_times),
        _freeze_float64(checked_values),
        _freeze_float64(checked_scales),
        _freeze_float64(checked_weights),
        role,
    )


def make_homogeneous_coordinate_block(
    block_id: str,
    times: NDArray[np.float64],
    values: NDArray[np.float64],
    reference_scales: NDArray[np.float64],
    spatial_weights: NDArray[np.float64],
    *,
    trajectory_role: str = "RAW_COORDINATE",
) -> HomogeneousCoordinateBlock:
    """Strict public factory for immutable homogeneous coordinate blocks."""

    return _make_block(
        block_id,
        times,
        values,
        reference_scales,
        spatial_weights,
        trajectory_role=trajectory_role,
    )


def _projection_identity(projection: ActiveRoadProjection) -> tuple[object, ...]:
    ActiveRoadProjection.__post_init__(projection)
    return (
        projection.topology_id,
        projection.perturbation_family,
        projection.anchor_id,
        projection.scenario_status,
        tuple(projection.roads_by_active_set.items()),
        projection.configuration_sha256,
    )


def _assert_same_block(
    observed: HomogeneousCoordinateBlock,
    expected: HomogeneousCoordinateBlock,
    *,
    require_same_values: bool,
) -> None:
    if (
        type(observed) is not HomogeneousCoordinateBlock
        or type(expected) is not HomogeneousCoordinateBlock
    ):
        raise TypeError("paired block comparison requires exact homogeneous blocks")
    HomogeneousCoordinateBlock.__post_init__(observed)
    HomogeneousCoordinateBlock.__post_init__(expected)
    if (
        observed.block_id != expected.block_id
        or observed.trajectory_role != expected.trajectory_role
        or not np.array_equal(observed.times, expected.times)
        or not np.array_equal(observed.reference_scales, expected.reference_scales)
        or not np.array_equal(observed.spatial_weights, expected.spatial_weights)
        or (require_same_values and not np.array_equal(observed.values, expected.values))
    ):
        raise MCoreV02CoordinateValidationError(
            "paired block identity, layout, scaling or values drifted"
        )


def _validate_pair_identity_and_layout(
    reference: CoordinateExtraction,
    perturbed: CoordinateExtraction,
) -> None:
    left = reference.disposition
    right = perturbed.disposition
    if (
        left.coordinate_id != right.coordinate_id
        or left.active_set_id != right.active_set_id
        or left.status != right.status
        or left.reason != right.reason
        or _projection_identity(left.projection) != _projection_identity(right.projection)
    ):
        raise MCoreV02CoordinateValidationError(
            "reference and perturbed trajectories do not share one coordinate projection"
        )
    if left.status == STRUCTURAL_NOT_APPLICABLE:
        return
    if reference.block is not None and perturbed.block is not None:
        _assert_same_block(reference.block, perturbed.block, require_same_values=False)
        return
    if reference.composite is not None and perturbed.composite is not None:
        if reference.composite.coordinate_id != perturbed.composite.coordinate_id:
            raise MCoreV02CoordinateValidationError("paired composite coordinate id drifted")
        for left_block, right_block in zip(
            reference.composite.blocks,
            perturbed.composite.blocks,
            strict=True,
        ):
            _assert_same_block(left_block, right_block, require_same_values=False)
        return
    raise MCoreV02CoordinateValidationError(
        "reference and perturbed trajectories use different numeric layouts"
    )


def _difference_block(
    reference: HomogeneousCoordinateBlock,
    perturbed: HomogeneousCoordinateBlock,
) -> HomogeneousCoordinateBlock:
    _assert_same_block(reference, perturbed, require_same_values=False)
    if reference.trajectory_role != "RAW_COORDINATE":
        raise MCoreV02CoordinateValidationError(
            "paired response must be derived directly from raw coordinate trajectories"
        )
    try:
        with np.errstate(over="raise", invalid="raise"):
            values = np.ascontiguousarray(perturbed.values - reference.values, dtype=np.float64)
    except FloatingPointError as exc:
        raise ValueError("paired coordinate subtraction produced a non-finite response") from exc
    if not np.all(np.isfinite(values)):
        raise ValueError("paired coordinate subtraction produced a non-finite response")
    values[values == 0.0] = 0.0
    return _make_block(
        reference.block_id,
        reference.times,
        values,
        reference.reference_scales,
        reference.spatial_weights,
        trajectory_role="PAIRED_RESPONSE",
    )


def _construct_pair_difference(
    reference: CoordinateExtraction,
    perturbed: CoordinateExtraction,
) -> tuple[HomogeneousCoordinateBlock | None, CompositeCoordinateTrajectory | None]:
    _validate_pair_identity_and_layout(reference, perturbed)
    if reference.disposition.status == STRUCTURAL_NOT_APPLICABLE:
        return None, None
    if reference.block is not None and perturbed.block is not None:
        return _difference_block(reference.block, perturbed.block), None
    if reference.composite is None or perturbed.composite is None:
        raise RuntimeError("validated paired composite layout disappeared")
    blocks = tuple(
        _difference_block(left, right)
        for left, right in zip(
            reference.composite.blocks,
            perturbed.composite.blocks,
            strict=True,
        )
    )
    return None, CompositeCoordinateTrajectory(reference.composite.coordinate_id, blocks)


def pair_coordinate_extractions(
    reference: CoordinateExtraction,
    perturbed: CoordinateExtraction,
    *,
    pairing_id: str,
    reference_scenario_id: str,
    perturbed_scenario_id: str,
) -> PairedCoordinateResponse:
    """Construct the only norm-eligible output: perturbed minus paired reference."""

    _identifier(pairing_id, name="pairing_id")
    _identifier(reference_scenario_id, name="reference_scenario_id")
    _identifier(perturbed_scenario_id, name="perturbed_scenario_id")
    if type(reference) is not CoordinateExtraction or type(perturbed) is not CoordinateExtraction:
        raise TypeError("pair construction requires exact coordinate extractions")
    block, composite = _construct_pair_difference(reference, perturbed)
    return PairedCoordinateResponse(
        pairing_id,
        reference_scenario_id,
        perturbed_scenario_id,
        reference,
        perturbed,
        block,
        composite,
    )


def paired_coordinate_response_norm(
    response: PairedCoordinateResponse,
    norm_id: str,
) -> float | None:
    """Return a paired-response norm, or ``None`` for structural absence."""

    if type(response) is not PairedCoordinateResponse:
        raise TypeError("response must be an exact PairedCoordinateResponse")
    norm = _identifier(norm_id, name="norm_id")
    if norm not in NORM_ORDER:
        raise ValueError("unknown norm_id")
    PairedCoordinateResponse.__post_init__(response)
    if response.reference.disposition.status == STRUCTURAL_NOT_APPLICABLE:
        return None
    if response.block is not None:
        return _weighted_time_space_block_norm(response.block, norm)
    if response.composite is None:
        raise RuntimeError("validated paired response lost its numeric layout")
    return _composite_equal_block_norm(response.composite, norm)


def _paired_response_output_horizon(response: PairedCoordinateResponse) -> str:
    if response.block is not None:
        response_block = response.block
    elif response.composite is not None:
        response_block = response.composite.blocks[0]
    else:
        raise MCoreV02CoordinateValidationError(
            "explicit paired response does not retain numeric boundary times"
        )
    _grid, horizon = _identify_contract_boundary_times(response_block.times)
    return horizon


def _paired_response_is_exact_zero(response: PairedCoordinateResponse) -> bool:
    if response.block is not None:
        blocks = (response.block,)
    elif response.composite is not None:
        blocks = response.composite.blocks
    else:
        return False
    return all(np.all(block.values == 0.0) for block in blocks)


def _structural_extraction(disposition: CoordinateDisposition) -> CoordinateExtraction:
    return CoordinateExtraction(disposition)


def _road_indices(roads: tuple[str, ...]) -> tuple[int, ...]:
    return tuple(LINK_ORDER.index(road) for road in roads)


def extract_normalized_density(
    density: NDArray[np.float64] | None,
    boundary_times: NDArray[np.float64] | None,
    *,
    solver_grid_id: str,
    horizon_id: str,
    projection: ActiveRoadProjection,
    active_set_id: str,
    link_order: tuple[str, ...] = LINK_ORDER,
) -> CoordinateExtraction:
    """Extract ``rho/rho_jam`` on the common G0 road-cell ordering."""

    _validate_link_order(link_order)
    _validate_grid_horizon_ids(solver_grid_id, horizon_id)
    disposition = coordinate_applicability(projection, "NORMALIZED_DENSITY", active_set_id)
    if disposition.status == STRUCTURAL_NOT_APPLICABLE:
        return _structural_extraction(disposition)
    times = _validate_expected_boundary_times(
        boundary_times, solver_grid_id=solver_grid_id, horizon_id=horizon_id
    )
    native = _validate_density_shape(
        density, solver_grid_id=solver_grid_id, boundary_count=times.size
    )
    _validate_dormant_link_density(native, projection)
    g0 = aggregate_density_to_g0(native, solver_grid_id)
    roads = projection.roads(active_set_id)
    selected = g0[:, _road_indices(roads), :].reshape(times.size, -1)
    values = np.ascontiguousarray(selected / JAM_DENSITY, dtype=np.float64)
    coordinate_count = values.shape[1]
    block = _make_block(
        "NORMALIZED_DENSITY",
        times,
        values,
        np.ones(coordinate_count, dtype=np.float64),
        np.full(coordinate_count, G0_DX, dtype=np.float64),
    )
    return CoordinateExtraction(disposition, block=block)


def extract_remaining_storage(
    density: NDArray[np.float64] | None,
    boundary_times: NDArray[np.float64] | None,
    *,
    solver_grid_id: str,
    horizon_id: str,
    projection: ActiveRoadProjection,
    active_set_id: str,
    link_order: tuple[str, ...] = LINK_ORDER,
) -> CoordinateExtraction:
    """Extract cell storage mass divided by total jam storage.

    Each resulting coordinate already contains ``dx * lane``.  Its spatial
    weight is therefore exactly one; applying another cell-length weight is
    forbidden by construction.
    """

    _validate_link_order(link_order)
    _validate_grid_horizon_ids(solver_grid_id, horizon_id)
    disposition = coordinate_applicability(projection, "REMAINING_STORAGE", active_set_id)
    if disposition.status == STRUCTURAL_NOT_APPLICABLE:
        return _structural_extraction(disposition)
    times = _validate_expected_boundary_times(
        boundary_times, solver_grid_id=solver_grid_id, horizon_id=horizon_id
    )
    native = _validate_density_shape(
        density, solver_grid_id=solver_grid_id, boundary_count=times.size
    )
    _validate_dormant_link_density(native, projection)
    factor = _GRID_REFINEMENT[solver_grid_id]
    native_dx = G0_DX / factor
    native_storage = np.ascontiguousarray((JAM_DENSITY - native) * native_dx, dtype=np.float64)
    g0_storage = aggregate_storage_to_g0(native_storage, solver_grid_id)
    full_total = np.sum(g0_storage, axis=(1, 2), dtype=np.float64)
    roads = projection.roads(active_set_id)
    selected = g0_storage[:, _road_indices(roads), :].reshape(times.size, -1)
    values = np.ascontiguousarray(selected / S_JAM, dtype=np.float64)
    coordinate_count = values.shape[1]
    block = _make_block(
        "REMAINING_STORAGE",
        times,
        values,
        np.ones(coordinate_count, dtype=np.float64),
        np.ones(coordinate_count, dtype=np.float64),
    )
    return CoordinateExtraction(
        disposition,
        block=block,
        total_remaining_storage=_freeze_float64(full_total),
    )


def _validate_movement_trajectory(
    value: object, *, name: str, boundary_count: int
) -> NDArray[np.float64]:
    array = _require_float64_array(value, name=name, ndim=2, nonnegative=True)
    if array.shape != (boundary_count, len(MOVEMENT_ORDER)):
        raise MCoreV02CoordinateValidationError(
            f"{name} must contain N+1 boundary records in fixed five-movement order"
        )
    return array


def extract_movement_demand_capacity_flow(
    demand: NDArray[np.float64] | None,
    exogenous_effective_movement_capacity: NDArray[np.float64] | None,
    realized_flow: NDArray[np.float64] | None,
    boundary_times: NDArray[np.float64] | None,
    *,
    solver_grid_id: str,
    horizon_id: str,
    projection: ActiveRoadProjection,
    active_set_id: str,
    movement_order: tuple[tuple[str, str], ...] = MOVEMENT_ORDER,
) -> CoordinateExtraction:
    """Extract D/K/F blocks at every solver boundary, including the last one.

    K is the nominal movement capacity multiplied by the signal factor and the
    event factor.  It excludes both movement demand and endogenous receiving
    supply, and remains runner-binding-required until those exogenous factors
    are provided by a validated execution contract.
    """

    _validate_movement_order(movement_order)
    _validate_grid_horizon_ids(solver_grid_id, horizon_id)
    disposition = coordinate_applicability(
        projection, "MOVEMENT_DEMAND_CAPACITY_FLOW", active_set_id
    )
    if disposition.status == STRUCTURAL_NOT_APPLICABLE:
        return _structural_extraction(disposition)
    times = _validate_expected_boundary_times(
        boundary_times, solver_grid_id=solver_grid_id, horizon_id=horizon_id
    )
    trajectories = (
        _validate_movement_trajectory(demand, name="demand", boundary_count=times.size),
        _validate_movement_trajectory(
            exogenous_effective_movement_capacity,
            name="exogenous_effective_movement_capacity",
            boundary_count=times.size,
        ),
        _validate_movement_trajectory(
            realized_flow, name="realized_flow", boundary_count=times.size
        ),
    )
    nominal_scales = np.asarray(MOVEMENT_REFERENCE_SCALES, dtype=np.float64)
    if any(
        np.any(trajectory > nominal_scales[np.newaxis, :] + PHYSICAL_INVARIANT_ATOL)
        for trajectory in trajectories
    ):
        raise MCoreV02CoordinateValidationError(
            "movement demand, exogenous effective movement capacity or flow "
            "exceeds its frozen nominal scale"
        )
    demand_values, exogenous_capacity_values, flow_values = trajectories
    if np.any(flow_values > demand_values + PHYSICAL_INVARIANT_ATOL) or np.any(
        flow_values > exogenous_capacity_values + PHYSICAL_INVARIANT_ATOL
    ):
        raise MCoreV02CoordinateValidationError(
            "realized movement flow exceeds demand or exogenous effective movement capacity"
        )
    dormant_index = _DORMANT_MOVEMENT_INDEX[projection.topology_id]
    if any(np.any(trajectory[:, dormant_index] != 0.0) for trajectory in trajectories):
        raise MCoreV02CoordinateValidationError(
            "alpha-conditioned dormant union movement must remain exactly zero"
        )
    selected_indices = movement_indices_for_roads(projection.roads(active_set_id))
    scales = np.asarray(
        tuple(MOVEMENT_REFERENCE_SCALES[index] for index in selected_indices),
        dtype=np.float64,
    )
    weights = np.ascontiguousarray(scales / np.sum(scales), dtype=np.float64)
    blocks = tuple(
        _make_block(
            block_id,
            times,
            np.ascontiguousarray(trajectory[:, selected_indices], dtype=np.float64),
            scales,
            weights,
        )
        for block_id, trajectory in zip(MOVEMENT_BLOCK_ORDER, trajectories, strict=True)
    )
    composite = CompositeCoordinateTrajectory("MOVEMENT_DEMAND_CAPACITY_FLOW", blocks)
    return CoordinateExtraction(disposition, composite=composite)


def _validate_external_trajectory(
    value: object, *, name: str, shape: tuple[int, int]
) -> NDArray[np.float64]:
    array = _require_float64_array(value, name=name, ndim=2, nonnegative=True)
    if array.shape != shape:
        raise MCoreV02CoordinateValidationError(
            f"{name} shape or fixed aggregate-class/boundary order drifted"
        )
    return array


def extract_external_queue_cumulative_flow(
    external_queue: NDArray[np.float64] | None,
    cumulative_admitted: NDArray[np.float64] | None,
    cumulative_discharged: NDArray[np.float64] | None,
    boundary_times: NDArray[np.float64] | None,
    *,
    solver_grid_id: str,
    horizon_id: str,
    projection: ActiveRoadProjection,
    active_set_id: str,
    source_order: tuple[str, ...] = ("SOURCE",),
    sink_order: tuple[str, ...] = ("MATCHED_BYPASS", "PRIMARY_EXIT"),
) -> CoordinateExtraction:
    """Extract global queue/admission/discharge blocks on ``ALL_ROAD_CELLS``."""

    _strict_order(source_order, ("SOURCE",), name="source_order")
    _strict_order(
        sink_order,
        ("MATCHED_BYPASS", "PRIMARY_EXIT"),
        name="sink_order",
    )
    _validate_grid_horizon_ids(solver_grid_id, horizon_id)
    disposition = coordinate_applicability(
        projection, "EXTERNAL_QUEUE_CUMULATIVE_FLOW", active_set_id
    )
    if disposition.status == STRUCTURAL_NOT_APPLICABLE:
        return _structural_extraction(disposition)
    times = _validate_expected_boundary_times(
        boundary_times, solver_grid_id=solver_grid_id, horizon_id=horizon_id
    )
    queue = _validate_external_trajectory(
        external_queue,
        name="external_queue",
        shape=(times.size, 1),
    )
    admitted = _validate_external_trajectory(
        cumulative_admitted,
        name="cumulative_admitted",
        shape=(times.size, 1),
    )
    discharged = _validate_external_trajectory(
        cumulative_discharged,
        name="cumulative_discharged",
        shape=(times.size, 2),
    )
    if np.any(np.diff(admitted, axis=0) < 0.0) or np.any(np.diff(discharged, axis=0) < 0.0):
        raise ValueError("cumulative boundary flows must be nondecreasing")
    if np.any(admitted[0] != 0.0) or np.any(discharged[0] != 0.0):
        raise MCoreV02CoordinateValidationError(
            "cumulative boundary flows must start at exact event-onset positive zero"
        )
    if projection.topology_id == "MATCHED_RETURN_ON" and np.any(discharged[:, 0] != 0.0):
        raise MCoreV02CoordinateValidationError(
            "dormant matched-bypass sink discharge must remain exactly zero in the ON topology"
        )
    scale_one = np.asarray([S_JAM], dtype=np.float64)
    scale_two = np.asarray([S_JAM, S_JAM], dtype=np.float64)
    blocks = (
        _make_block(
            "EXTERNAL_QUEUE",
            times,
            queue,
            scale_one,
            np.asarray([1.0], dtype=np.float64),
        ),
        _make_block(
            "CUMULATIVE_ADMITTED",
            times,
            admitted,
            scale_one,
            np.asarray([1.0], dtype=np.float64),
        ),
        _make_block(
            "CUMULATIVE_DISCHARGED",
            times,
            discharged,
            scale_two,
            np.asarray([0.5, 0.5], dtype=np.float64),
        ),
    )
    composite = CompositeCoordinateTrajectory("EXTERNAL_QUEUE_CUMULATIVE_FLOW", blocks)
    return CoordinateExtraction(disposition, composite=composite)


def _weighted_time_space_block_norm(block: HomogeneousCoordinateBlock, norm_id: str) -> float:
    """Compute a time-mean, scale-normalized paired-response block norm.

    Spatial weights are used exactly as stored.  Density uses physical
    ``dx*lane`` weights, storage uses unit-count weights because ``dx*lane`` is
    already in each storage coordinate, and movement/external block weights
    are normalized within each block.
    """

    if type(block) is not HomogeneousCoordinateBlock:
        raise TypeError(
            "block must be a HomogeneousCoordinateBlock; flat heterogeneous vectors are forbidden"
        )
    HomogeneousCoordinateBlock.__post_init__(block)
    if block.trajectory_role != "PAIRED_RESPONSE":
        raise MCoreV02CoordinateValidationError(
            "raw coordinate trajectories cannot be used as response norms"
        )
    norm = _identifier(norm_id, name="norm_id")
    if norm not in NORM_ORDER:
        raise ValueError("unknown norm_id")
    normalized = np.abs(block.values / block.reference_scales[np.newaxis, :])
    if norm == "LINFINITY":
        return float(np.max(normalized))
    power = 1 if norm == "L1" else 2
    spatial_moment = np.sum(
        block.spatial_weights[np.newaxis, :] * normalized**power,
        axis=1,
        dtype=np.float64,
    )
    time_weights = trapezoid_time_weights(block.times)
    duration = block.times[-1] - block.times[0]
    moment = float(np.dot(time_weights, spatial_moment) / duration)
    if moment < 0.0 and abs(moment) <= 1.0e-15:
        moment = 0.0
    if moment < 0.0 or not math.isfinite(moment):
        raise RuntimeError("computed block moment is invalid")
    return moment if power == 1 else math.sqrt(moment)


def _composite_equal_block_norm(composite: CompositeCoordinateTrajectory, norm_id: str) -> float:
    """Combine three separately normalized blocks with equal block weights."""

    if type(composite) is not CompositeCoordinateTrajectory:
        raise TypeError(
            "composite must be a CompositeCoordinateTrajectory; "
            "flat heterogeneous vectors are forbidden"
        )
    CompositeCoordinateTrajectory.__post_init__(composite)
    if any(block.trajectory_role != "PAIRED_RESPONSE" for block in composite.blocks):
        raise MCoreV02CoordinateValidationError(
            "raw coordinate trajectories cannot be used as response norms"
        )
    norm = _identifier(norm_id, name="norm_id")
    if norm not in NORM_ORDER:
        raise ValueError("unknown norm_id")
    block_norms = tuple(_weighted_time_space_block_norm(block, norm) for block in composite.blocks)
    if norm == "LINFINITY":
        return max(block_norms)
    power = 1 if norm == "L1" else 2
    moment = math.fsum(value**power for value in block_norms) / 3.0
    return moment if power == 1 else math.sqrt(moment)


def capacity_loss_profile(
    epsilon: float,
    recovery_id: str,
    boundary_times: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Evaluate the fixed right-continuous fractional capacity-loss profile."""

    dose = _exact_float(epsilon, name="epsilon", nonnegative=True)
    if dose > 1.0:
        raise ValueError("epsilon must not exceed one")
    recovery = _identifier(recovery_id, name="recovery_id")
    if recovery not in _RECOVERY_END:
        raise ValueError("unknown recovery_id")
    times = _require_float64_array(boundary_times, name="boundary_times", ndim=1)
    if times.size == 0 or np.any(np.diff(times) <= 0.0):
        raise ValueError("boundary_times must be nonempty and strictly increasing")
    result = np.zeros(times.shape, dtype=np.float64)
    plateau = (times >= 2.0) & (times < 4.0)
    result[plateau] = dose
    if recovery != "ABRUPT":
        end = _RECOVERY_END[recovery]
        ramp = (times >= 4.0) & (times < end)
        result[ramp] = dose * (end - times[ramp]) / (end - 4.0)
    return _freeze_float64(result)


def capacity_h4_rms_factor(recovery_id: str) -> float:
    """Return the exact analytic H4 RMS factor of the unit loss profile."""

    recovery = _identifier(recovery_id, name="recovery_id")
    if recovery == "ABRUPT":
        return math.sqrt(1.0 / 2.0)
    if recovery == "SHORT_LINEAR":
        return math.sqrt(7.0 / 12.0)
    if recovery == "LONG_LINEAR":
        return math.sqrt(19.0 / 24.0)
    raise ValueError("unknown recovery_id")


def capacity_raw_integral(epsilon: float, recovery_id: str, event_location_id: str) -> float:
    """Return the full-support raw physical capacity-loss integral."""

    dose = _exact_float(epsilon, name="epsilon", nonnegative=True)
    if dose > 1.0:
        raise ValueError("epsilon must not exceed one")
    recovery = _identifier(recovery_id, name="recovery_id")
    event = _identifier(event_location_id, name="event_location_id")
    if recovery not in _RAW_INTEGRAL_FACTOR or event not in _EVENT_REFERENCE_CAPACITY:
        raise ValueError("unknown recovery or capacity event identity")
    return _EVENT_REFERENCE_CAPACITY[event] * dose * _RAW_INTEGRAL_FACTOR[recovery]


def capacity_input_norm(
    epsilon: float,
    recovery_id: str,
    event_location_id: str,
    norm_id: str,
    *,
    horizon_id: str = "H4",
) -> float:
    """Return the scheduled physical input norm; its horizon is fixed to H4."""

    dose = _exact_float(epsilon, name="epsilon", nonnegative=True)
    if dose > 1.0:
        raise ValueError("epsilon must not exceed one")
    recovery = _identifier(recovery_id, name="recovery_id")
    event = _identifier(event_location_id, name="event_location_id")
    norm = _identifier(norm_id, name="norm_id")
    horizon = _identifier(horizon_id, name="horizon_id")
    if horizon != "H4":
        raise MCoreV02CoordinateValidationError(
            "all scheduled output horizons must use the H4 input denominator"
        )
    if recovery not in _RECOVERY_END or event not in _EVENT_REFERENCE_CAPACITY:
        raise ValueError("unknown recovery or capacity event identity")
    if norm == "L1":
        factor = {"ABRUPT": 0.5, "SHORT_LINEAR": 0.625, "LONG_LINEAR": 0.875}[recovery]
    elif norm == "L2":
        factor = capacity_h4_rms_factor(recovery)
    elif norm == "LINFINITY":
        factor = 1.0
    else:
        raise ValueError("unknown norm_id")
    return _EVENT_REFERENCE_CAPACITY[event] * dose * factor


def _scheduled_directional_ratio(
    output_norm: float | None,
    input_norm: float | None,
    *,
    applicability_status: str = APPLICABLE,
    denominator_floor: float = DENOMINATOR_FLOOR,
) -> DirectionalRatio:
    """Form a ratio only for applicable rows with a nondegenerate denominator."""

    status = _identifier(applicability_status, name="applicability_status")
    floor = _exact_float(denominator_floor, name="denominator_floor", positive=True)
    if floor != DENOMINATOR_FLOOR:
        raise MCoreV02CoordinateValidationError("denominator floor drifted")
    if status == STRUCTURAL_NOT_APPLICABLE:
        if output_norm is not None or input_norm is not None:
            raise ValueError("structural N/A must not receive numeric norms")
        return DirectionalRatio(
            STRUCTURAL_NOT_APPLICABLE,
            None,
            None,
            None,
            None,
            "coordinate or scenario is structurally not applicable",
        )
    if status != APPLICABLE:
        raise ValueError("applicability_status must be APPLICABLE or structural N/A")
    denominator = _exact_float(input_norm, name="input_norm", nonnegative=True)
    numerator = _exact_float(output_norm, name="output_norm", nonnegative=True)
    if denominator <= floor:
        return DirectionalRatio(
            DEGENERATE,
            None,
            numerator,
            denominator,
            "H4",
            "scheduled H4 input norm is at or below the denominator floor",
        )
    ratio = numerator / denominator
    if not math.isfinite(ratio):
        raise ValueError("directional ratio is non-finite")
    return DirectionalRatio(
        APPLICABLE,
        ratio,
        numerator,
        denominator,
        "H4",
        "numeric ratio uses the fixed H4 input denominator",
    )


def scheduled_capacity_directional_ratio(
    response: PairedCoordinateResponse | None,
    *,
    projection: ActiveRoadProjection,
    epsilon: float,
    recovery_id: str,
    event_location_id: str,
    norm_id: str,
    output_horizon_id: str,
) -> DirectionalRatio:
    """Form a capacity-response ratio only from a mechanically retained raw pair."""

    horizon = _identifier(output_horizon_id, name="output_horizon_id")
    if horizon not in HORIZON_ORDER:
        raise ValueError("unknown output_horizon_id")
    if type(projection) is not ActiveRoadProjection:
        raise TypeError("projection must be an exact ActiveRoadProjection")
    ActiveRoadProjection.__post_init__(projection)
    dose = _exact_float(epsilon, name="epsilon", nonnegative=True)
    if dose > 1.0:
        raise ValueError("epsilon must not exceed one")
    recovery = _identifier(recovery_id, name="recovery_id")
    event = _identifier(event_location_id, name="event_location_id")
    norm = _identifier(norm_id, name="norm_id")
    if recovery not in _RECOVERY_END or event not in _EVENT_REFERENCE_CAPACITY:
        raise ValueError("unknown recovery or capacity event identity")
    if norm not in NORM_ORDER:
        raise ValueError("unknown norm_id")
    if projection.perturbation_family != "MOVEMENT_CAPACITY_LOSS" or projection.anchor_id != event:
        raise MCoreV02CoordinateValidationError(
            "capacity-ratio event identity disagrees with its active-road projection"
        )
    scenario_status = classify_scenario_dose(projection, dose)
    if scenario_status == DEGENERATE:
        if response is not None:
            if type(response) is not PairedCoordinateResponse:
                raise TypeError("response must be an exact PairedCoordinateResponse")
            PairedCoordinateResponse.__post_init__(response)
            if _projection_identity(
                response.reference.disposition.projection
            ) != _projection_identity(projection):
                raise MCoreV02CoordinateValidationError(
                    "zero-dose paired response projection identity drifted"
                )
            if _paired_response_output_horizon(response) != horizon:
                raise MCoreV02CoordinateValidationError(
                    "declared output horizon disagrees with paired response boundary times"
                )
            if not _paired_response_is_exact_zero(response):
                raise MCoreV02CoordinateValidationError(
                    "zero-dose alias must have an elementwise exact zero paired response"
                )
        return _scheduled_directional_ratio(0.0, 0.0, applicability_status=APPLICABLE)
    if scenario_status == STRUCTURAL_NOT_APPLICABLE:
        if response is not None:
            raise ValueError("positive-dose structural N/A must not carry paired trajectories")
        return _scheduled_directional_ratio(
            None,
            None,
            applicability_status=STRUCTURAL_NOT_APPLICABLE,
        )
    if type(response) is not PairedCoordinateResponse:
        raise TypeError("positive applicable scenario requires an exact PairedCoordinateResponse")
    PairedCoordinateResponse.__post_init__(response)
    if _projection_identity(response.reference.disposition.projection) != _projection_identity(
        projection
    ):
        raise MCoreV02CoordinateValidationError(
            "paired response projection disagrees with the capacity-ratio scenario"
        )
    if response.reference.disposition.status == STRUCTURAL_NOT_APPLICABLE:
        return _scheduled_directional_ratio(
            None,
            None,
            applicability_status=STRUCTURAL_NOT_APPLICABLE,
        )
    if _paired_response_output_horizon(response) != horizon:
        raise MCoreV02CoordinateValidationError(
            "declared output horizon disagrees with paired response boundary times"
        )
    output_norm = paired_coordinate_response_norm(response, norm)
    if output_norm is None:
        raise RuntimeError("applicable paired response unexpectedly produced no norm")
    denominator = capacity_input_norm(
        dose,
        recovery,
        event,
        norm,
        horizon_id="H4",
    )
    return _scheduled_directional_ratio(
        output_norm,
        denominator,
        applicability_status=APPLICABLE,
    )


__all__ = [
    "ACTIVE_SET_ORDER",
    "APPLICABLE",
    "CONTRACT_STATUS",
    "COORDINATE_ORDER",
    "DEGENERATE",
    "DENOMINATOR_FLOOR",
    "EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY_DEFINITION",
    "EXTERNAL_BLOCK_ORDER",
    "GRID_ORDER",
    "HORIZON_ORDER",
    "JAM_DENSITY",
    "LINK_ORDER",
    "M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH",
    "M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256",
    "MOVEMENT_BLOCK_ORDER",
    "MOVEMENT_ORDER",
    "MOVEMENT_REFERENCE_SCALES",
    "NORM_ORDER",
    "S_JAM",
    "STRUCTURAL_NOT_APPLICABLE",
    "VEHICLE_CLASS_ORDER",
    "ActiveRoadProjection",
    "CompositeCoordinateTrajectory",
    "CoordinateDisposition",
    "CoordinateExtraction",
    "DirectionalRatio",
    "HomogeneousCoordinateBlock",
    "PairedCoordinateResponse",
    "MCoreV02CoordinateConfigurationError",
    "MCoreV02CoordinateContract",
    "MCoreV02CoordinateValidationError",
    "aggregate_density_to_g0",
    "aggregate_storage_to_g0",
    "build_scenario_active_sets",
    "capacity_h4_rms_factor",
    "capacity_input_norm",
    "capacity_loss_profile",
    "capacity_raw_integral",
    "classify_scenario_dose",
    "coordinate_applicability",
    "extract_external_queue_cumulative_flow",
    "extract_movement_demand_capacity_flow",
    "extract_normalized_density",
    "extract_remaining_storage",
    "horizon_boundary_times",
    "load_m_core_v02_coordinate_contract",
    "make_homogeneous_coordinate_block",
    "movement_indices_for_roads",
    "pair_coordinate_extractions",
    "paired_coordinate_response_norm",
    "scheduled_capacity_directional_ratio",
    "trapezoid_time_weights",
]
