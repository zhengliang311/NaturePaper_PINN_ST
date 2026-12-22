"""Result-neutral matched-union road-network contract for M-Core v0.2.

The contract constructs the same five-link union road network for the matched
return-OFF and return-ON arms.  Only the predeclared routing allocation
``alpha`` changes the return/bypass turning fractions and their paired nominal
movement capacities.  Both arms use :class:`SynchronousNetworkCTM` with
``require_acyclic=False``; topology labels are derived independently from the
nominal positive-capacity *movement* graph, not from the union link endpoints.

This is result-informed, uncalibrated software development.  The module does
not run a traffic simulation, authorize an execution campaign, estimate a
causal effect, or support an empirical, field-control, or publication claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from cascade_pinn.physics.fundamental_diagram import (
    TriangularFundamentalDiagram,
    cfl_number,
)
from cascade_pinn.physics.matched_signal_projection import (
    MatchedEndpointSignalProjection,
    MatchedUnionSignalIdentity,
    UnionActiveSignalProjection,
    project_matched_off_on_signal_grants,
    project_union_signal_grants,
)
from cascade_pinn.physics.network import (
    NetworkJunction,
    NetworkLink,
    SynchronousNetworkCTM,
)
from cascade_pinn.physics.signals import SignalMovement, SignalPhase

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_matched_union_network_development_v0.2.json"
)
M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256 = (
    "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957"
)

_STATUS = "RESULT_INFORMED_UNCALIBRATED_DEVELOPMENT_EXECUTION_HELD"
_TOPOLOGY_ORDER = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
_LINK_ORDER = (
    "SOURCE",
    "TRUNK",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
_NODE_ORDER = ("A", "B")
_SOURCE_ORDER = ("SOURCE",)
_SINK_ORDER = ("MATCHED_BYPASS", "PRIMARY_EXIT")
_ACTION_ORDER = ("SHARED_BRANCH_SERVICE", "PRIMARY_EXIT_SERVICE")
_COMPLETE_MOVEMENT_ORDER = (
    SignalMovement("SOURCE", "TRUNK"),
    SignalMovement("FEEDBACK_RETURN", "TRUNK"),
    SignalMovement("TRUNK", "FEEDBACK_RETURN"),
    SignalMovement("TRUNK", "MATCHED_BYPASS"),
    SignalMovement("TRUNK", "PRIMARY_EXIT"),
)
_UNRESOLVED_HOLDS = (
    "BASE_STATE_DENSITY_VECTORS",
    "INITIAL_STATE_DIRECTION_VECTORS",
    "COMPOSITE_OUTPUT_COORDINATE_LAYOUTS",
    "SIGNAL_CONFLICT_PHASE_TIMING_REQUEST_STREAM_AND_PER_STEP_GRANTS",
    "QUEUED_NETWORK_RUNNER_BINDING",
    "PARTIAL_FIFO_RESTRICTION_SENSITIVITY_COMPANION",
    "SUBCRITICAL_ON_OPERATING_POINT_SENSITIVITY_COMPANION",
    "BALANCED_SHARDS_AND_CROSS_RUNTIME_SENTINELS",
    "SOURCE_ARCHIVE_RUNTIME_HOST_AND_ATTEMPT_BINDING",
)
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_EXACT_NUMPY_REAL_TYPES = frozenset(
    {
        np.dtype(code).type
        for code in (
            "i1",
            "i2",
            "i4",
            "i8",
            "u1",
            "u2",
            "u4",
            "u8",
            "f2",
            "f4",
            "f8",
            np.dtype(np.longdouble).str,
        )
    }
)


class MCoreMatchedUnionConfigurationError(ValueError):
    """The byte-bound matched-union development configuration is invalid."""


class MCoreMatchedUnionValidationError(ValueError):
    """A constructed matched-union pair violates its machine contract."""


class MCoreMatchedUnionExecutionHeld(RuntimeError):
    """A construction-only union network was used as an executable model."""


def _execution_held_signal_factor(_time: float) -> float:
    raise MCoreMatchedUnionExecutionHeld(
        "matched-union signal timing and per-step grants are unresolved; "
        "the construction network is not executable"
    )


@dataclass(frozen=True, slots=True)
class MCoreMatchedUnionConfiguration:
    """Immutable byte identity and deeply frozen JSON document."""

    path: Path
    sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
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
        raw = self.path.read_bytes()
        observed_sha256 = hashlib.sha256(raw).hexdigest()
        if (
            observed_sha256 != self.sha256
            or observed_sha256 != M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256
        ):
            raise MCoreMatchedUnionConfigurationError(
                "configuration path, bytes, digest and declared identity disagree"
            )
        decoded = _decode_json(raw, name="matched-union configuration")
        validate_m_core_matched_union_configuration_document_v02(decoded)
        canonical = _deep_freeze(decoded)
        _validate_deep_frozen_json(self.document, name="configuration.document")
        if not _typed_json_equal(self.document, canonical):
            raise MCoreMatchedUnionConfigurationError(
                "configuration document is not the typed byte-derived JSON tree"
            )
        object.__setattr__(self, "document", canonical)


@dataclass(frozen=True, slots=True)
class MovementGraphAudit:
    """Independently reconstructed road-link movement graph."""

    topology_id: str
    graph_kind: str
    edge_order: tuple[tuple[str, str], ...]
    is_acyclic: bool
    on_exact_cycle_witness_present: bool

    def __post_init__(self) -> None:
        _identifier(self.topology_id, name="topology_id")
        if self.topology_id not in _TOPOLOGY_ORDER:
            raise ValueError("unknown matched topology_id")
        if self.graph_kind not in {"NOMINAL_ALPHA_CONDITIONED", "EFFECTIVE_TIME_VARYING"}:
            raise ValueError("unknown movement graph kind")
        if type(self.edge_order) is not tuple:
            raise TypeError("edge_order must be an exact tuple")
        for index, edge in enumerate(self.edge_order):
            if type(edge) is not tuple or len(edge) != 2:
                raise TypeError(f"edge_order[{index}] must be an exact movement pair")
            _identifier(edge[0], name=f"edge_order[{index}][0]")
            _identifier(edge[1], name=f"edge_order[{index}][1]")
        if len(set(self.edge_order)) != len(self.edge_order):
            raise ValueError("edge_order must not contain duplicate movements")
        if type(self.is_acyclic) is not bool:
            raise TypeError("is_acyclic must be an exact bool")
        if type(self.on_exact_cycle_witness_present) is not bool:
            raise TypeError("on_exact_cycle_witness_present must be an exact bool")


@dataclass(frozen=True, slots=True)
class MatchedUnionArm:
    """One endpoint arm on the shared fixed union road network."""

    topology_id: str
    alpha: float
    network: SynchronousNetworkCTM
    signal_projection: UnionActiveSignalProjection
    turning_ratios_in_b_order: tuple[float, float, float]
    nominal_capacities_in_b_order: tuple[float, float, float]
    lane_count_by_link: Mapping[str, int]
    source_arrival_rate_by_link: Mapping[str, float]
    sink_supply_rate_by_link: Mapping[str, float]

    def __post_init__(self) -> None:
        topology_id = _identifier(self.topology_id, name="topology_id")
        if topology_id not in _TOPOLOGY_ORDER:
            raise ValueError("unknown matched topology_id")
        alpha = _strict_real(self.alpha, name="alpha")
        if alpha not in (0.0, 1.0):
            raise ValueError("matched endpoint alpha must equal zero or one")
        if type(self.network) is not SynchronousNetworkCTM:
            raise TypeError("network must be an exact SynchronousNetworkCTM")
        if type(self.signal_projection) is not UnionActiveSignalProjection:
            raise TypeError("signal_projection must be exact")
        turning = _strict_float_tuple(
            self.turning_ratios_in_b_order,
            name="turning_ratios_in_b_order",
            length=3,
        )
        capacities = _strict_float_tuple(
            self.nominal_capacities_in_b_order,
            name="nominal_capacities_in_b_order",
            length=3,
        )
        lane_counts = _freeze_int_mapping(
            self.lane_count_by_link,
            name="lane_count_by_link",
            keys=_LINK_ORDER,
        )
        arrivals = _freeze_float_mapping(
            self.source_arrival_rate_by_link,
            name="source_arrival_rate_by_link",
            keys=_SOURCE_ORDER,
        )
        supplies = _freeze_float_mapping(
            self.sink_supply_rate_by_link,
            name="sink_supply_rate_by_link",
            keys=_SINK_ORDER,
        )
        object.__setattr__(self, "topology_id", topology_id)
        object.__setattr__(self, "alpha", alpha)
        object.__setattr__(self, "turning_ratios_in_b_order", turning)
        object.__setattr__(self, "nominal_capacities_in_b_order", capacities)
        object.__setattr__(self, "lane_count_by_link", lane_counts)
        object.__setattr__(self, "source_arrival_rate_by_link", arrivals)
        object.__setattr__(self, "sink_supply_rate_by_link", supplies)


@dataclass(frozen=True, slots=True)
class MatchedUnionPair:
    """OFF/ON construction sharing one byte-bound union identity."""

    configuration: MCoreMatchedUnionConfiguration
    solver_grid_id: str
    signal_identity: MatchedUnionSignalIdentity
    endpoint_projection: MatchedEndpointSignalProjection
    arms: tuple[MatchedUnionArm, MatchedUnionArm]
    unresolved_execution_holds: tuple[str, ...]

    def __post_init__(self) -> None:
        if type(self.configuration) is not MCoreMatchedUnionConfiguration:
            raise TypeError("configuration must be exact")
        MCoreMatchedUnionConfiguration.__post_init__(self.configuration)
        grid_id = _identifier(self.solver_grid_id, name="solver_grid_id")
        if type(self.signal_identity) is not MatchedUnionSignalIdentity:
            raise TypeError("signal_identity must be exact")
        if type(self.endpoint_projection) is not MatchedEndpointSignalProjection:
            raise TypeError("endpoint_projection must be exact")
        if type(self.arms) is not tuple or len(self.arms) != 2:
            raise TypeError("arms must be an exact two-item tuple")
        if any(type(arm) is not MatchedUnionArm for arm in self.arms):
            raise TypeError("arms must contain exact MatchedUnionArm values")
        if type(self.unresolved_execution_holds) is not tuple:
            raise TypeError("unresolved_execution_holds must be an exact tuple")
        holds = tuple(
            _identifier(value, name="unresolved_execution_holds")
            for value in self.unresolved_execution_holds
        )
        if len(set(holds)) != len(holds):
            raise ValueError("unresolved_execution_holds must be unique")
        object.__setattr__(self, "solver_grid_id", grid_id)
        object.__setattr__(self, "unresolved_execution_holds", holds)

    @property
    def arm_by_topology(self) -> Mapping[str, MatchedUnionArm]:
        return MappingProxyType({arm.topology_id: arm for arm in self.arms})


@dataclass(frozen=True, slots=True)
class MatchedUnionValidation:
    """Positive construction result; never an execution authorization."""

    configuration_sha256: str
    solver_grid_id: str
    off_nominal_graph: MovementGraphAudit
    on_nominal_graph: MovementGraphAudit
    fixed_union_identity_verified: bool
    matched_endpoint_parameterization_verified: bool
    execution_authorized: bool
    unresolved_execution_holds: tuple[str, ...]

    def __post_init__(self) -> None:
        if (
            type(self.configuration_sha256) is not str
            or len(self.configuration_sha256) != 64
            or any(char not in "0123456789abcdef" for char in self.configuration_sha256)
        ):
            raise TypeError("configuration_sha256 must be lowercase hexadecimal SHA-256")
        if self.configuration_sha256 != M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256:
            raise ValueError("configuration_sha256 is not the matched-union byte identity")
        grid_id = _identifier(self.solver_grid_id, name="solver_grid_id")
        if grid_id not in {"G0", "G1", "G2", "G3"}:
            raise ValueError("solver_grid_id is not a frozen grid")
        if (
            type(self.off_nominal_graph) is not MovementGraphAudit
            or type(self.on_nominal_graph) is not MovementGraphAudit
        ):
            raise TypeError("nominal graph audits must be exact")
        MovementGraphAudit.__post_init__(self.off_nominal_graph)
        MovementGraphAudit.__post_init__(self.on_nominal_graph)
        if (
            self.off_nominal_graph.topology_id != "MATCHED_RETURN_OFF"
            or self.off_nominal_graph.graph_kind != "NOMINAL_ALPHA_CONDITIONED"
            or self.off_nominal_graph.edge_order
            != (
                ("SOURCE", "TRUNK"),
                ("FEEDBACK_RETURN", "TRUNK"),
                ("TRUNK", "MATCHED_BYPASS"),
                ("TRUNK", "PRIMARY_EXIT"),
            )
            or self.off_nominal_graph.is_acyclic is not True
            or self.off_nominal_graph.on_exact_cycle_witness_present is not False
        ):
            raise ValueError("OFF nominal graph audit is not the frozen verified result")
        if (
            self.on_nominal_graph.topology_id != "MATCHED_RETURN_ON"
            or self.on_nominal_graph.graph_kind != "NOMINAL_ALPHA_CONDITIONED"
            or self.on_nominal_graph.edge_order
            != (
                ("SOURCE", "TRUNK"),
                ("FEEDBACK_RETURN", "TRUNK"),
                ("TRUNK", "FEEDBACK_RETURN"),
                ("TRUNK", "PRIMARY_EXIT"),
            )
            or self.on_nominal_graph.is_acyclic is not False
            or self.on_nominal_graph.on_exact_cycle_witness_present is not True
        ):
            raise ValueError("ON nominal graph audit is not the frozen verified result")
        if self.fixed_union_identity_verified is not True:
            raise ValueError("fixed_union_identity_verified must be exact true")
        if self.matched_endpoint_parameterization_verified is not True:
            raise ValueError("matched_endpoint_parameterization_verified must be exact true")
        if self.execution_authorized is not False:
            raise ValueError("execution_authorized must remain exact false")
        if type(self.unresolved_execution_holds) is not tuple:
            raise TypeError("unresolved_execution_holds must be an exact tuple")
        holds = tuple(
            _identifier(value, name="unresolved_execution_holds")
            for value in self.unresolved_execution_holds
        )
        if holds != _UNRESOLVED_HOLDS:
            raise ValueError("unresolved_execution_holds drifted")


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact built-in string")
    if not value or value != value.strip():
        raise ValueError(f"{name} must be a non-empty trimmed string")
    return value


def _strict_real(value: object, *, name: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be real, not boolean")
    if type(value) not in (int, float) and type(value) not in _EXACT_NUMPY_REAL_TYPES:
        raise TypeError(f"{name} must be a built-in or exact NumPy real scalar")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _json_number(value: object, *, name: str) -> float:
    if type(value) is not float:
        raise MCoreMatchedUnionConfigurationError(
            f"{name} must be an exact JSON floating-point number, not integer, boolean, or text"
        )
    result = float(value)
    if not math.isfinite(result):
        raise MCoreMatchedUnionConfigurationError(f"{name} must be finite")
    if result == 0.0 and math.copysign(1.0, result) < 0.0:
        raise MCoreMatchedUnionConfigurationError(f"{name} must not use negative zero")
    return result


def _json_integer(value: object, *, name: str) -> int:
    if type(value) is not int:
        raise MCoreMatchedUnionConfigurationError(f"{name} must be an exact JSON integer")
    return value


def _exact_dict(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise MCoreMatchedUnionConfigurationError(f"{name} must be an exact JSON object")
    return value


def _exact_list(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise MCoreMatchedUnionConfigurationError(f"{name} must be an exact JSON array")
    return value


def _json_string(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise MCoreMatchedUnionConfigurationError(
            f"{name} must be a non-empty trimmed exact JSON string"
        )
    return value


def _require_keys(value: dict[str, Any], expected: Sequence[str], *, name: str) -> None:
    if set(value) != set(expected):
        raise MCoreMatchedUnionConfigurationError(
            f"{name} keys drifted; expected={tuple(expected)!r}, observed={tuple(value)!r}"
        )


def _string_list(
    value: object,
    *,
    name: str,
    expected: tuple[str, ...] | None = None,
) -> tuple[str, ...]:
    rows = _exact_list(value, name=name)
    result = tuple(_json_string(item, name=f"{name}[{index}]") for index, item in enumerate(rows))
    if len(set(result)) != len(result):
        raise MCoreMatchedUnionConfigurationError(f"{name} contains duplicates")
    if expected is not None and result != expected:
        raise MCoreMatchedUnionConfigurationError(f"{name} order or identity drifted")
    return result


def _movement_rows(value: object, *, name: str) -> tuple[tuple[str, str], ...]:
    rows = _exact_list(value, name=name)
    result: list[tuple[str, str]] = []
    for index, row in enumerate(rows):
        items = _exact_list(row, name=f"{name}[{index}]")
        if len(items) != 2:
            raise MCoreMatchedUnionConfigurationError(f"{name}[{index}] must have length two")
        result.append(
            (
                _json_string(items[0], name=f"{name}[{index}][0]"),
                _json_string(items[1], name=f"{name}[{index}][1]"),
            )
        )
    if len(set(result)) != len(result):
        raise MCoreMatchedUnionConfigurationError(f"{name} contains duplicates")
    return tuple(result)


def _number_vector(value: object, *, name: str, length: int) -> tuple[float, ...]:
    rows = _exact_list(value, name=name)
    if len(rows) != length:
        raise MCoreMatchedUnionConfigurationError(f"{name} length drifted")
    return tuple(_json_number(item, name=f"{name}[{index}]") for index, item in enumerate(rows))


def _numeric_tensor(value: object, *, name: str) -> object:
    if type(value) is list:
        return tuple(
            _numeric_tensor(item, name=f"{name}[{index}]") for index, item in enumerate(value)
        )
    return _json_number(value, name=name)


def _no_duplicate_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCoreMatchedUnionConfigurationError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _decode_json(raw: bytes, *, name: str) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreMatchedUnionConfigurationError(f"{name} must be BOM-free LF-only UTF-8")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreMatchedUnionConfigurationError(f"{name} is not UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreMatchedUnionConfigurationError(f"{name} is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreMatchedUnionConfigurationError(f"{name} contains {value}")

    try:
        decoded = json.loads(
            text,
            object_pairs_hook=_no_duplicate_object,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreMatchedUnionConfigurationError(f"{name} is not valid JSON") from exc
    return _exact_dict(decoded, name=name)


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(item) for item in value)
    return value


def _deep_thaw(value: object) -> object:
    if type(value) in _EXACT_MAPPING_TYPES:
        return {key: _deep_thaw(item) for key, item in value.items()}  # type: ignore[union-attr]
    if type(value) is tuple:
        return [_deep_thaw(item) for item in value]
    return value


def _validate_json_tree_types(value: object, *, name: str) -> None:
    if type(value) is dict:
        for index, (key, item) in enumerate(value.items()):
            if type(key) is not str:
                raise MCoreMatchedUnionConfigurationError(
                    f"{name} key[{index}] must be an exact JSON string"
                )
            _validate_json_tree_types(item, name=f"{name}.{key}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _validate_json_tree_types(item, name=f"{name}[{index}]")
        return
    if value is None or type(value) in (str, int, bool):
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise MCoreMatchedUnionConfigurationError(f"{name} must be finite")
        if value == 0.0 and math.copysign(1.0, value) < 0.0:
            raise MCoreMatchedUnionConfigurationError(f"{name} must not use negative zero")
        return
    raise MCoreMatchedUnionConfigurationError(
        f"{name} contains a non-exact JSON runtime type {type(value).__name__!r}"
    )


def _validate_deep_frozen_json(value: object, *, name: str) -> None:
    if type(value) is _MAPPING_PROXY_TYPE:
        for index, (key, item) in enumerate(value.items()):  # type: ignore[union-attr]
            if type(key) is not str:
                raise MCoreMatchedUnionConfigurationError(
                    f"{name} key[{index}] must be an exact string"
                )
            _validate_deep_frozen_json(item, name=f"{name}.{key}")
        return
    if type(value) is tuple:
        for index, item in enumerate(value):
            _validate_deep_frozen_json(item, name=f"{name}[{index}]")
        return
    if value is None or type(value) in (str, int, bool):
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise MCoreMatchedUnionConfigurationError(f"{name} must be finite")
        if value == 0.0 and math.copysign(1.0, value) < 0.0:
            raise MCoreMatchedUnionConfigurationError(f"{name} must not use negative zero")
        return
    raise MCoreMatchedUnionConfigurationError(f"{name} is not a deeply frozen exact JSON value")


def _typed_json_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) in (dict, _MAPPING_PROXY_TYPE):
        left_items = tuple(left.items())  # type: ignore[union-attr]
        right_items = tuple(right.items())  # type: ignore[union-attr]
        return len(left_items) == len(right_items) and all(
            left_key == right_key and _typed_json_equal(left_value, right_value)
            for (left_key, left_value), (right_key, right_value) in zip(
                left_items,
                right_items,
                strict=True,
            )
        )
    if type(left) in (list, tuple):
        return len(left) == len(right) and all(  # type: ignore[arg-type]
            _typed_json_equal(left_item, right_item)
            for left_item, right_item in zip(left, right, strict=True)  # type: ignore[arg-type]
        )
    if type(left) is float:
        return left.hex() == right.hex()  # type: ignore[union-attr]
    return bool(left == right)


def validate_m_core_matched_union_configuration_document_v02(
    document: object,
) -> None:
    """Validate all executable values without relying on the file digest."""

    _validate_json_tree_types(document, name="configuration root")
    root = _exact_dict(document, name="configuration root")
    _require_keys(
        root,
        (
            "schema_version",
            "document_id",
            "status",
            "execution_authorized",
            "scientific_scope",
            "numeric_convention",
            "road_network_identity",
            "solver_grids",
            "solver_contract",
            "external_boundaries",
            "matched_parameterization",
            "signal_identity",
            "topology_audit",
            "matched_initial_state_constraints",
            "unresolved_execution_holds",
            "claim_boundary",
        ),
        name="configuration root",
    )
    if (
        root["schema_version"] != "0.2.0"
        or root["document_id"] != "M-CORE-MATCHED-UNION-ROAD-NETWORK-DEVELOPMENT-v0.2"
        or root["status"] != _STATUS
        or root["execution_authorized"] is not False
    ):
        raise MCoreMatchedUnionConfigurationError("identity, status, or execution hold drifted")

    scope = _exact_dict(root["scientific_scope"], name="scientific_scope")
    _require_keys(
        scope,
        (
            "domain",
            "network_meaning",
            "purpose",
            "result_informed_development",
            "physical_calibration_available",
            "empirical_evidence_claimed",
            "causal_effect_claimed",
            "field_control_effectiveness_claimed",
            "publication_readiness_claimed",
            "computer_network_interpretation_allowed",
        ),
        name="scientific_scope",
    )
    if (
        scope["domain"] != "urban_road_traffic_network_signal_control"
        or scope["network_meaning"] != "road_transportation_network_only"
        or scope["purpose"] != "result_neutral_machine_construction_and_software_validation_only"
        or scope["result_informed_development"] is not True
        or any(
            scope[field] is not False
            for field in (
                "physical_calibration_available",
                "empirical_evidence_claimed",
                "causal_effect_claimed",
                "field_control_effectiveness_claimed",
                "publication_readiness_claimed",
                "computer_network_interpretation_allowed",
            )
        )
    ):
        raise MCoreMatchedUnionConfigurationError("scientific claim boundary drifted")

    convention = _exact_dict(root["numeric_convention"], name="numeric_convention")
    _require_keys(
        convention,
        (
            "model_time_unit",
            "model_distance_unit",
            "density_unit",
            "flow_unit",
            "normalization_rationale",
            "parameter_selection_used_observed_v0_2_outcomes",
            "parameter_selection_guarantees_amplification_or_cycle_effect",
        ),
        name="numeric_convention",
    )
    for field in (
        "model_time_unit",
        "model_distance_unit",
        "density_unit",
        "flow_unit",
        "normalization_rationale",
    ):
        _json_string(convention[field], name=f"numeric_convention.{field}")
    if (
        convention["parameter_selection_used_observed_v0_2_outcomes"] is not False
        or convention["parameter_selection_guarantees_amplification_or_cycle_effect"] is not False
    ):
        raise MCoreMatchedUnionConfigurationError("result-neutral parameter boundary drifted")

    road = _exact_dict(root["road_network_identity"], name="road_network_identity")
    _require_keys(
        road,
        (
            "link_order",
            "node_order",
            "source_link_order",
            "sink_link_order",
            "links",
            "fundamental_diagram",
            "junction_A",
            "junction_B",
        ),
        name="road_network_identity",
    )
    _string_list(road["link_order"], name="link_order", expected=_LINK_ORDER)
    _string_list(road["node_order"], name="node_order", expected=_NODE_ORDER)
    _string_list(road["source_link_order"], name="source_link_order", expected=_SOURCE_ORDER)
    _string_list(road["sink_link_order"], name="sink_link_order", expected=_SINK_ORDER)
    link_rows = _exact_list(road["links"], name="links")
    expected_links = (
        ("SOURCE", None, "A"),
        ("TRUNK", "A", "B"),
        ("FEEDBACK_RETURN", "B", "A"),
        ("MATCHED_BYPASS", "B", None),
        ("PRIMARY_EXIT", "B", None),
    )
    if len(link_rows) != len(expected_links):
        raise MCoreMatchedUnionConfigurationError("link count drifted")
    for index, (row_value, expected) in enumerate(zip(link_rows, expected_links, strict=True)):
        row = _exact_dict(row_value, name=f"links[{index}]")
        _require_keys(
            row,
            ("link_id", "upstream_node_id", "downstream_node_id", "length", "lane_count"),
            name=f"links[{index}]",
        )
        if (row["link_id"], row["upstream_node_id"], row["downstream_node_id"]) != expected:
            raise MCoreMatchedUnionConfigurationError("fixed union link identity drifted")
        if _json_number(row["length"], name="link.length") != 1.0:
            raise MCoreMatchedUnionConfigurationError("normalized link length drifted")
        if _json_integer(row["lane_count"], name="link.lane_count") != 1:
            raise MCoreMatchedUnionConfigurationError("synthetic lane_count must equal one")

    fd = _exact_dict(road["fundamental_diagram"], name="fundamental_diagram")
    _require_keys(
        fd,
        (
            "type",
            "free_flow_speed",
            "congestion_wave_speed",
            "jam_density",
            "derived_critical_density",
            "derived_capacity",
        ),
        name="fundamental_diagram",
    )
    if fd["type"] != "triangular":
        raise MCoreMatchedUnionConfigurationError("fundamental diagram type drifted")
    fd_values = tuple(
        _json_number(fd[field], name=f"fundamental_diagram.{field}")
        for field in (
            "free_flow_speed",
            "congestion_wave_speed",
            "jam_density",
            "derived_critical_density",
            "derived_capacity",
        )
    )
    if fd_values != (1.0, 1.0, 1.0, 0.5, 0.5):
        raise MCoreMatchedUnionConfigurationError("normalized FD values drifted")

    node_a = _exact_dict(road["junction_A"], name="junction_A")
    _require_keys(
        node_a,
        (
            "node_id",
            "node_type",
            "incoming_link_order",
            "outgoing_link_order",
            "input_priorities",
            "priority_rationale",
        ),
        name="junction_A",
    )
    if node_a["node_id"] != "A" or node_a["node_type"] != "priority_merge":
        raise MCoreMatchedUnionConfigurationError("junction A identity drifted")
    _string_list(
        node_a["incoming_link_order"],
        name="junction_A.incoming_link_order",
        expected=("SOURCE", "FEEDBACK_RETURN"),
    )
    _string_list(
        node_a["outgoing_link_order"],
        name="junction_A.outgoing_link_order",
        expected=("TRUNK",),
    )
    if _number_vector(node_a["input_priorities"], name="junction_A.priorities", length=2) != (
        1.0,
        1.0,
    ):
        raise MCoreMatchedUnionConfigurationError("junction A priorities drifted")
    _json_string(node_a["priority_rationale"], name="junction_A.priority_rationale")

    node_b = _exact_dict(road["junction_B"], name="junction_B")
    _require_keys(
        node_b,
        (
            "node_id",
            "node_type",
            "incoming_link_order",
            "outgoing_link_order",
            "input_priorities",
            "mutual_restriction_intervals",
            "restriction_rationale",
            "lane_count_interpretation",
            "partial_fifo_sensitivity_companion_status",
        ),
        name="junction_B",
    )
    if node_b["node_id"] != "B" or node_b["node_type"] != "mutual_restriction_partial_fifo":
        raise MCoreMatchedUnionConfigurationError("junction B identity drifted")
    _string_list(node_b["incoming_link_order"], name="junction_B.incoming", expected=("TRUNK",))
    _string_list(
        node_b["outgoing_link_order"],
        name="junction_B.outgoing",
        expected=("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT"),
    )
    if _number_vector(node_b["input_priorities"], name="junction_B.priorities", length=1) != (1.0,):
        raise MCoreMatchedUnionConfigurationError("junction B priority drifted")
    eta = _numeric_tensor(node_b["mutual_restriction_intervals"], name="junction_B.eta")
    expected_eta = (
        (
            ((0.0, 1.0), (0.0, 0.0), (0.0, 0.0)),
            ((0.0, 0.0), (0.0, 1.0), (0.0, 0.0)),
            ((0.0, 0.0), (0.0, 0.0), (0.0, 1.0)),
        ),
    )
    if eta != expected_eta:
        raise MCoreMatchedUnionConfigurationError("partial-FIFO interval tensor drifted")
    _json_string(node_b["restriction_rationale"], name="junction_B.restriction_rationale")
    if (
        _json_string(
            node_b["lane_count_interpretation"],
            name="junction_B.lane_count_interpretation",
        )
        != "effective_jam_storage_multiplier_not_observed_physical_lane_count"
        or _json_string(
            node_b["partial_fifo_sensitivity_companion_status"],
            name="junction_B.partial_fifo_sensitivity_companion_status",
        )
        != "NOT_YET_FROZEN_EXECUTION_HELD"
    ):
        raise MCoreMatchedUnionConfigurationError("partial-FIFO interpretation hold drifted")

    grids = _exact_list(root["solver_grids"], name="solver_grids")
    expected_grids = (
        ("G0", 4, 0.1, 0.25, 0.4),
        ("G1", 8, 0.05, 0.125, 0.4),
        ("G2", 16, 0.025, 0.0625, 0.4),
        ("G3", 32, 0.0125, 0.03125, 0.4),
    )
    if len(grids) != len(expected_grids):
        raise MCoreMatchedUnionConfigurationError("solver grid count drifted")
    for index, (row_value, expected) in enumerate(zip(grids, expected_grids, strict=True)):
        row = _exact_dict(row_value, name=f"solver_grids[{index}]")
        _require_keys(
            row,
            ("solver_grid_id", "cells_per_link", "dt", "derived_dx", "derived_cfl"),
            name=f"solver_grids[{index}]",
        )
        observed = (
            row["solver_grid_id"],
            _json_integer(row["cells_per_link"], name="cells_per_link"),
            _json_number(row["dt"], name="dt"),
            _json_number(row["derived_dx"], name="derived_dx"),
            _json_number(row["derived_cfl"], name="derived_cfl"),
        )
        if observed != expected:
            raise MCoreMatchedUnionConfigurationError("solver grid values drifted")

    solver = _exact_dict(root["solver_contract"], name="solver_contract")
    _require_keys(
        solver,
        ("model", "require_acyclic", "mass_balance_tolerance", "execution_interface"),
        name="solver_contract",
    )
    if (
        solver["model"] != "SynchronousNetworkCTM"
        or solver["require_acyclic"] is not False
        or _json_number(solver["mass_balance_tolerance"], name="mass_balance_tolerance") != 1.0e-12
        or _json_string(
            solver["execution_interface"],
            name="solver_contract.execution_interface",
        )
        != "construction_only_with_fail_closed_signal_factors_until_all_declared_holds_are_closed"
    ):
        raise MCoreMatchedUnionConfigurationError("synchronous solver contract drifted")

    boundary = _exact_dict(root["external_boundaries"], name="external_boundaries")
    _require_keys(
        boundary,
        (
            "source_arrival_rate_by_link",
            "initial_external_queue_by_source_and_class",
            "sink_supply_rate_by_link",
            "source_arrival_rationale",
            "sink_supply_rationale",
        ),
        name="external_boundaries",
    )
    arrivals = _exact_dict(boundary["source_arrival_rate_by_link"], name="source arrivals")
    queues = _exact_dict(
        boundary["initial_external_queue_by_source_and_class"], name="initial queues"
    )
    supplies = _exact_dict(boundary["sink_supply_rate_by_link"], name="sink supplies")
    if (
        set(arrivals) != {"SOURCE"}
        or _json_number(arrivals["SOURCE"], name="SOURCE arrival") != 0.25
    ):
        raise MCoreMatchedUnionConfigurationError("source arrival drifted")
    if set(queues) != {"SOURCE"}:
        raise MCoreMatchedUnionConfigurationError("initial queue source identity drifted")
    source_queue = _exact_dict(queues["SOURCE"], name="SOURCE initial queue")
    if (
        set(source_queue) != {"AGGREGATE_VEHICLE_CLASS"}
        or _json_number(source_queue["AGGREGATE_VEHICLE_CLASS"], name="initial queue") != 0.0
    ):
        raise MCoreMatchedUnionConfigurationError("initial external queue drifted")
    if set(supplies) != set(_SINK_ORDER) or tuple(
        _json_number(supplies[key], name=f"sink supply {key}") for key in _SINK_ORDER
    ) != (0.5, 0.5):
        raise MCoreMatchedUnionConfigurationError("sink supply identity drifted")
    _json_string(boundary["source_arrival_rationale"], name="source arrival rationale")
    _json_string(boundary["sink_supply_rationale"], name="sink supply rationale")

    matched = _exact_dict(root["matched_parameterization"], name="matched_parameterization")
    _require_keys(
        matched,
        (
            "topology_order",
            "beta_branch",
            "beta_primary_exit",
            "branch_nominal_capacity_C",
            "primary_nominal_capacity_Cp",
            "capacity_definition",
            "off_nominal_trunk_load_fraction_of_capacity",
            "on_nominal_trunk_load_fraction_of_capacity",
            "on_nominal_load_identity",
            "operating_point_sensitivity_companion_status",
            "single_operating_point_supports_mechanism_claim",
            "endpoint_rows",
            "interpretation",
        ),
        name="matched_parameterization",
    )
    _string_list(matched["topology_order"], name="topology_order", expected=_TOPOLOGY_ORDER)
    if tuple(
        _json_number(matched[field], name=f"matched_parameterization.{field}")
        for field in (
            "beta_branch",
            "beta_primary_exit",
            "branch_nominal_capacity_C",
            "primary_nominal_capacity_Cp",
        )
    ) != (0.5, 0.5, 0.25, 0.25):
        raise MCoreMatchedUnionConfigurationError("matched branch values drifted")
    if matched["capacity_definition"] != "beta_times_common_trunk_fd_capacity":
        raise MCoreMatchedUnionConfigurationError("capacity definition drifted")
    if (
        _json_number(
            matched["off_nominal_trunk_load_fraction_of_capacity"],
            name="off nominal trunk load fraction",
        )
        != 0.5
        or _json_number(
            matched["on_nominal_trunk_load_fraction_of_capacity"],
            name="on nominal trunk load fraction",
        )
        != 1.0
        or _json_string(
            matched["on_nominal_load_identity"],
            name="on nominal load identity",
        )
        != "q_trunk=q_source/(1-beta_branch)=0.5"
        or _json_string(
            matched["operating_point_sensitivity_companion_status"],
            name="operating point sensitivity status",
        )
        != "NOT_YET_FROZEN_EXECUTION_HELD"
        or matched["single_operating_point_supports_mechanism_claim"] is not False
    ):
        raise MCoreMatchedUnionConfigurationError(
            "nominal load identity or sensitivity hold drifted"
        )
    endpoint_rows = _exact_list(matched["endpoint_rows"], name="endpoint_rows")
    expected_endpoint_rows = (
        ("MATCHED_RETURN_OFF", 0.0, (0.0, 0.5, 0.5), (0.0, 0.25, 0.25)),
        ("MATCHED_RETURN_ON", 1.0, (0.5, 0.0, 0.5), (0.25, 0.0, 0.25)),
    )
    if len(endpoint_rows) != 2:
        raise MCoreMatchedUnionConfigurationError("endpoint row count drifted")
    for index, (value, expected) in enumerate(
        zip(endpoint_rows, expected_endpoint_rows, strict=True)
    ):
        row = _exact_dict(value, name=f"endpoint_rows[{index}]")
        _require_keys(
            row,
            (
                "topology_id",
                "alpha",
                "turning_ratios_in_B_outgoing_order",
                "nominal_movement_capacities_in_B_outgoing_order",
            ),
            name=f"endpoint_rows[{index}]",
        )
        observed = (
            row["topology_id"],
            _json_number(row["alpha"], name="alpha"),
            _number_vector(row["turning_ratios_in_B_outgoing_order"], name="turning", length=3),
            _number_vector(
                row["nominal_movement_capacities_in_B_outgoing_order"],
                name="nominal capacities",
                length=3,
            ),
        )
        if observed != expected:
            raise MCoreMatchedUnionConfigurationError("matched endpoint row drifted")
    _json_string(matched["interpretation"], name="matched interpretation")

    signal = _exact_dict(root["signal_identity"], name="signal_identity")
    _require_keys(
        signal,
        (
            "identity_scope",
            "movement_order",
            "projection_phase_membership_order",
            "canonical_conflict_edges",
            "minimum_green",
            "yellow",
            "all_red",
            "request_stream",
            "per_step_action_grants",
            "action_coordinate_order",
            "action_coordinate_by_movement_index",
            "branch_action_coordinate",
            "construction_probe_signal_grant_by_action",
            "return_movement_index",
            "bypass_movement_index",
        ),
        name="signal_identity",
    )
    if _movement_rows(signal["movement_order"], name="signal movement_order") != tuple(
        (movement.incoming_link_id, movement.outgoing_link_id)
        for movement in _COMPLETE_MOVEMENT_ORDER[2:]
    ):
        raise MCoreMatchedUnionConfigurationError("signal movement order drifted")
    if (
        signal["identity_scope"]
        != "static_union_to_active_projection_identity_only_not_an_executable_signal_plan"
    ):
        raise MCoreMatchedUnionConfigurationError("static signal identity scope drifted")
    phases = _exact_list(
        signal["projection_phase_membership_order"],
        name="projection_phase_membership_order",
    )
    if len(phases) != 2:
        raise MCoreMatchedUnionConfigurationError("signal phase count drifted")
    observed_phases: list[tuple[str, tuple[int, ...]]] = []
    for index, value in enumerate(phases):
        phase = _exact_dict(value, name=f"projection_phase_membership_order[{index}]")
        _require_keys(
            phase,
            ("phase_id", "movement_indices"),
            name=f"projection_phase_membership_order[{index}]",
        )
        observed_phases.append(
            (
                _json_string(phase["phase_id"], name="phase_id"),
                tuple(
                    _json_integer(item, name="movement index")
                    for item in _exact_list(phase["movement_indices"], name="movement_indices")
                ),
            )
        )
    if tuple(observed_phases) != (
        ("STATIC_BRANCH_MEMBERSHIP", (0, 1)),
        ("STATIC_PRIMARY_MEMBERSHIP", (2,)),
    ):
        raise MCoreMatchedUnionConfigurationError("signal phase identity drifted")
    if any(
        signal[field] is not None
        for field in (
            "canonical_conflict_edges",
            "minimum_green",
            "yellow",
            "all_red",
            "request_stream",
            "per_step_action_grants",
        )
    ):
        raise MCoreMatchedUnionConfigurationError(
            "executable signal conflicts, timing, requests and grants must remain unresolved"
        )
    _string_list(signal["action_coordinate_order"], name="action order", expected=_ACTION_ORDER)
    action_map_rows = _exact_list(
        signal["action_coordinate_by_movement_index"],
        name="action_coordinate_by_movement_index",
    )
    action_map = tuple(
        _json_string(value, name=f"action map[{index}]")
        for index, value in enumerate(action_map_rows)
    )
    if action_map != (
        "SHARED_BRANCH_SERVICE",
        "SHARED_BRANCH_SERVICE",
        "PRIMARY_EXIT_SERVICE",
    ):
        raise MCoreMatchedUnionConfigurationError("signal action map drifted")
    grants = _exact_dict(
        signal["construction_probe_signal_grant_by_action"],
        name="construction probe signal grants",
    )
    if set(grants) != set(_ACTION_ORDER) or tuple(
        _json_number(grants[key], name=f"signal grant {key}") for key in _ACTION_ORDER
    ) != (1.0, 1.0):
        raise MCoreMatchedUnionConfigurationError("construction probe signal grants drifted")
    if (
        signal["branch_action_coordinate"] != "SHARED_BRANCH_SERVICE"
        or _json_integer(signal["return_movement_index"], name="return movement index") != 0
        or _json_integer(signal["bypass_movement_index"], name="bypass movement index") != 1
    ):
        raise MCoreMatchedUnionConfigurationError("return/bypass signal identity drifted")

    audit = _exact_dict(root["topology_audit"], name="topology_audit")
    _require_keys(
        audit,
        (
            "nominal_positive_capacity_definition",
            "effective_event_graph_definition",
            "nominal_off_expected_edge_order",
            "nominal_on_expected_edge_order",
            "on_exact_cycle_witness",
            "full_return_loss_may_remove_effective_cycle_without_changing_nominal_identity",
        ),
        name="topology_audit",
    )
    if audit[
        "nominal_positive_capacity_definition"
    ] != "positive_turning_ratio_and_positive_alpha_conditioned_nominal_capacity" or audit[
        "effective_event_graph_definition"
    ] != (
        "nominal_positive_capacity_movement_and_positive_time_varying_"
        "signal_factor_and_positive_time_varying_event_factor"
    ):
        raise MCoreMatchedUnionConfigurationError("topology graph definition drifted")
    off_edges = _movement_rows(audit["nominal_off_expected_edge_order"], name="OFF edges")
    on_edges = _movement_rows(audit["nominal_on_expected_edge_order"], name="ON edges")
    if off_edges != (
        ("SOURCE", "TRUNK"),
        ("FEEDBACK_RETURN", "TRUNK"),
        ("TRUNK", "MATCHED_BYPASS"),
        ("TRUNK", "PRIMARY_EXIT"),
    ) or on_edges != (
        ("SOURCE", "TRUNK"),
        ("FEEDBACK_RETURN", "TRUNK"),
        ("TRUNK", "FEEDBACK_RETURN"),
        ("TRUNK", "PRIMARY_EXIT"),
    ):
        raise MCoreMatchedUnionConfigurationError("nominal graph edge order drifted")
    witness_rows = _exact_list(audit["on_exact_cycle_witness"], name="on_exact_cycle_witness")
    witness = tuple(
        _json_string(value, name=f"on_exact_cycle_witness[{index}]")
        for index, value in enumerate(witness_rows)
    )
    if witness != ("TRUNK", "FEEDBACK_RETURN", "TRUNK"):
        raise MCoreMatchedUnionConfigurationError("ON exact cycle witness drifted")
    if (
        audit["full_return_loss_may_remove_effective_cycle_without_changing_nominal_identity"]
        is not True
    ):
        raise MCoreMatchedUnionConfigurationError("effective-cycle interpretation drifted")

    initial = _exact_dict(
        root["matched_initial_state_constraints"], name="matched_initial_state_constraints"
    )
    _require_keys(
        initial,
        (
            "return_and_bypass_density_must_be_exact_zero_at_start",
            "other_link_cell_densities_identical_between_arms",
            "initial_state_direction_support_on_return_or_bypass_forbidden",
            "base_state_density_vectors",
            "initial_state_direction_vectors",
        ),
        name="matched_initial_state_constraints",
    )
    if (
        any(
            initial[field] is not True
            for field in (
                "return_and_bypass_density_must_be_exact_zero_at_start",
                "other_link_cell_densities_identical_between_arms",
                "initial_state_direction_support_on_return_or_bypass_forbidden",
            )
        )
        or initial["base_state_density_vectors"] is not None
        or initial["initial_state_direction_vectors"] is not None
    ):
        raise MCoreMatchedUnionConfigurationError("initial-state hold or invariant drifted")
    _string_list(
        root["unresolved_execution_holds"],
        name="unresolved_execution_holds",
        expected=_UNRESOLVED_HOLDS,
    )
    _json_string(root["claim_boundary"], name="claim_boundary")


def load_m_core_matched_union_configuration_v02(
    path: str | Path = M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_PATH,
) -> MCoreMatchedUnionConfiguration:
    """Load the exact byte-bound development contract and deeply freeze it."""

    resolved = Path(path).resolve()
    raw = resolved.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256:
        raise MCoreMatchedUnionConfigurationError(
            "matched-union configuration byte identity drifted"
        )
    document = _decode_json(raw, name="matched-union configuration")
    validate_m_core_matched_union_configuration_document_v02(document)
    frozen = _deep_freeze(document)
    if type(frozen) is not _MAPPING_PROXY_TYPE:
        raise AssertionError("deep freeze did not produce a mappingproxy")
    return MCoreMatchedUnionConfiguration(resolved, digest, frozen)


def _strict_float_tuple(value: object, *, name: str, length: int) -> tuple[float, ...]:
    if type(value) is not tuple or len(value) != length:
        raise TypeError(f"{name} must be an exact tuple of length {length}")
    result = tuple(_strict_real(item, name=f"{name}[{index}]") for index, item in enumerate(value))
    if any(item < 0.0 for item in result):
        raise ValueError(f"{name} must be non-negative")
    return result


def _freeze_float_mapping(
    value: object,
    *,
    name: str,
    keys: tuple[str, ...],
) -> Mapping[str, float]:
    if type(value) not in _EXACT_MAPPING_TYPES:
        raise TypeError(f"{name} must be an exact dict or mappingproxy")
    for index, key in enumerate(value.keys()):  # type: ignore[union-attr]
        _identifier(key, name=f"{name} key[{index}]")
    snapshot = dict(value)  # type: ignore[arg-type]
    if tuple(snapshot) != keys:
        raise ValueError(f"{name} key order and identity must equal {keys!r}")
    result: dict[str, float] = {}
    for key in keys:
        number = _strict_real(snapshot[key], name=f"{name}[{key!r}]")
        if number < 0.0:
            raise ValueError(f"{name} must be non-negative")
        result[key] = number
    return MappingProxyType(result)


def _freeze_int_mapping(
    value: object,
    *,
    name: str,
    keys: tuple[str, ...],
) -> Mapping[str, int]:
    if type(value) not in _EXACT_MAPPING_TYPES:
        raise TypeError(f"{name} must be an exact dict or mappingproxy")
    for index, key in enumerate(value.keys()):  # type: ignore[union-attr]
        _identifier(key, name=f"{name} key[{index}]")
    snapshot = dict(value)  # type: ignore[arg-type]
    if tuple(snapshot) != keys:
        raise ValueError(f"{name} key order and identity must equal {keys!r}")
    result: dict[str, int] = {}
    for key in keys:
        raw = snapshot[key]
        if isinstance(raw, (bool, np.bool_)) or type(raw) not in (int, np.int64, np.int32):
            raise TypeError(f"{name}[{key!r}] must be an exact integer")
        parsed = int(raw)
        if parsed < 1:
            raise ValueError(f"{name}[{key!r}] must be positive")
        result[key] = parsed
    return MappingProxyType(result)


def _document_mapping(value: object, *, name: str) -> Mapping[str, Any]:
    if type(value) not in _EXACT_MAPPING_TYPES:
        raise MCoreMatchedUnionValidationError(f"{name} must be an exact frozen mapping")
    return value  # type: ignore[return-value]


def _grid_record(document: Mapping[str, Any], grid_id: str) -> Mapping[str, Any]:
    grids = tuple(document["solver_grids"])
    matches = tuple(row for row in grids if row["solver_grid_id"] == grid_id)
    if len(matches) != 1:
        raise MCoreMatchedUnionValidationError(f"unknown or duplicate solver grid {grid_id!r}")
    return _document_mapping(matches[0], name="solver grid")


def _signal_identity(document: Mapping[str, Any]) -> MatchedUnionSignalIdentity:
    signal = _document_mapping(document["signal_identity"], name="signal_identity")
    movements = tuple(SignalMovement(*tuple(row)) for row in signal["movement_order"])
    phases = tuple(
        SignalPhase(
            row["phase_id"],
            tuple(movements[int(index)] for index in row["movement_indices"]),
        )
        for row in signal["projection_phase_membership_order"]
    )
    action_order = tuple(signal["action_coordinate_order"])
    action_map = tuple(signal["action_coordinate_by_movement_index"])
    return MatchedUnionSignalIdentity(
        movement_order=movements,
        phases=phases,
        action_coordinate_order=action_order,
        action_coordinate_by_movement=action_map,
        return_movement=movements[int(signal["return_movement_index"])],
        bypass_movement=movements[int(signal["bypass_movement_index"])],
        branch_action_coordinate=signal["branch_action_coordinate"],
    )


def _construct_pair(
    configuration: MCoreMatchedUnionConfiguration,
    solver_grid_id: str,
) -> MatchedUnionPair:
    document = configuration.document
    grid = _grid_record(document, solver_grid_id)
    road = _document_mapping(document["road_network_identity"], name="road_network_identity")
    fd_row = _document_mapping(road["fundamental_diagram"], name="fundamental_diagram")
    fd = TriangularFundamentalDiagram(
        fd_row["free_flow_speed"],
        fd_row["congestion_wave_speed"],
        fd_row["jam_density"],
    )
    n_cells = int(grid["cells_per_link"])
    links = tuple(
        NetworkLink(
            link_id=row["link_id"],
            fd=fd,
            length=row["length"],
            n_cells=n_cells,
            upstream_node=row["upstream_node_id"],
            downstream_node=row["downstream_node_id"],
        )
        for row in road["links"]
    )
    node_a_row = _document_mapping(road["junction_A"], name="junction_A")
    node_a = NetworkJunction(
        node_id=node_a_row["node_id"],
        node_type=node_a_row["node_type"],
        incoming_links=tuple(node_a_row["incoming_link_order"]),
        outgoing_links=tuple(node_a_row["outgoing_link_order"]),
        priorities=tuple(node_a_row["input_priorities"]),
    )
    identity = _signal_identity(document)
    matched = _document_mapping(document["matched_parameterization"], name="matched")
    endpoint_rows = tuple(matched["endpoint_rows"])
    off_row = _document_mapping(endpoint_rows[0], name="OFF endpoint")
    on_row = _document_mapping(endpoint_rows[1], name="ON endpoint")
    signal = _document_mapping(document["signal_identity"], name="signal_identity")
    endpoint_projection = project_matched_off_on_signal_grants(
        identity,
        off_turning_ratios=tuple(off_row["turning_ratios_in_B_outgoing_order"]),
        off_nominal_capacities=tuple(off_row["nominal_movement_capacities_in_B_outgoing_order"]),
        on_turning_ratios=tuple(on_row["turning_ratios_in_B_outgoing_order"]),
        on_nominal_capacities=tuple(on_row["nominal_movement_capacities_in_B_outgoing_order"]),
        signal_grant_by_action=dict(signal["construction_probe_signal_grant_by_action"]),
    )
    node_b_row = _document_mapping(road["junction_B"], name="junction_B")
    boundary = _document_mapping(document["external_boundaries"], name="external_boundaries")
    solver = _document_mapping(document["solver_contract"], name="solver_contract")
    lane_counts = {row["link_id"]: int(row["lane_count"]) for row in road["links"]}
    arrivals = dict(boundary["source_arrival_rate_by_link"])
    supplies = dict(boundary["sink_supply_rate_by_link"])
    arms: list[MatchedUnionArm] = []
    for endpoint_row, projection in (
        (off_row, endpoint_projection.return_off),
        (on_row, endpoint_projection.return_on),
    ):
        turning = tuple(endpoint_row["turning_ratios_in_B_outgoing_order"])
        capacities = tuple(endpoint_row["nominal_movement_capacities_in_B_outgoing_order"])
        node_b = NetworkJunction(
            node_id=node_b_row["node_id"],
            node_type=node_b_row["node_type"],
            incoming_links=tuple(node_b_row["incoming_link_order"]),
            outgoing_links=tuple(node_b_row["outgoing_link_order"]),
            turning_ratios=(turning,),
            priorities=tuple(node_b_row["input_priorities"]),
            movement_capacity_factors=(_execution_held_signal_factor,) * 3,
            mutual_restriction_intervals=np.asarray(
                node_b_row["mutual_restriction_intervals"], dtype=np.float64
            ),
        )
        network = SynchronousNetworkCTM(
            links=links,
            junctions=(node_a, node_b),
            dt=grid["dt"],
            source_demands=arrivals,
            sink_supplies=supplies,
            mass_balance_tolerance=solver["mass_balance_tolerance"],
            require_acyclic=False,
        )
        arms.append(
            MatchedUnionArm(
                topology_id=endpoint_row["topology_id"],
                alpha=endpoint_row["alpha"],
                network=network,
                signal_projection=projection,
                turning_ratios_in_b_order=turning,
                nominal_capacities_in_b_order=capacities,
                lane_count_by_link=lane_counts,
                source_arrival_rate_by_link=arrivals,
                sink_supply_rate_by_link=supplies,
            )
        )
    return MatchedUnionPair(
        configuration=configuration,
        solver_grid_id=solver_grid_id,
        signal_identity=identity,
        endpoint_projection=endpoint_projection,
        arms=(arms[0], arms[1]),
        unresolved_execution_holds=tuple(document["unresolved_execution_holds"]),
    )


def _array_tree(value: object) -> object:
    if isinstance(value, np.ndarray):
        return value.tolist()
    if type(value) in _EXACT_MAPPING_TYPES:
        return {key: _array_tree(item) for key, item in value.items()}  # type: ignore[union-attr]
    if type(value) is tuple:
        return tuple(_array_tree(item) for item in value)
    return value


def _movement_tuple(movement: SignalMovement) -> tuple[str, str]:
    return movement.incoming_link_id, movement.outgoing_link_id


def _validate_movement_runtime(movement: object, *, name: str) -> SignalMovement:
    if type(movement) is not SignalMovement:
        raise MCoreMatchedUnionValidationError(f"{name} must be an exact SignalMovement")
    incoming = _identifier(movement.incoming_link_id, name=f"{name}.incoming_link_id")
    outgoing = _identifier(movement.outgoing_link_id, name=f"{name}.outgoing_link_id")
    if incoming == outgoing:
        raise MCoreMatchedUnionValidationError(f"{name} must connect distinct road links")
    return movement


def _projection_signature(projection: UnionActiveSignalProjection) -> object:
    return (
        tuple(float(value) for value in projection.turning_ratios),
        tuple(float(value) for value in projection.nominal_capacities),
        tuple(projection.signal_grant_by_action.items()),
        tuple(float(value) for value in projection.union_factors),
        tuple(_movement_tuple(value) for value in projection.active_movement_order),
        projection.active_union_indices,
        projection.union_to_active_index,
        tuple(float(value) for value in projection.active_factors),
    )


def _has_immutable_bytes_backing(values: NDArray[np.float64]) -> bool:
    base: object = values
    seen: set[int] = set()
    while type(base) is np.ndarray:
        if id(base) in seen:
            return False
        seen.add(id(base))
        base = base.base
    return type(base) is bytes


def _validate_signal_identity_runtime(identity: object) -> None:
    if type(identity) is not MatchedUnionSignalIdentity:
        raise MCoreMatchedUnionValidationError("signal identity must be exact")
    if type(identity.movement_order) is not tuple or any(
        type(value) is not SignalMovement for value in identity.movement_order
    ):
        raise MCoreMatchedUnionValidationError("union movement identities must be exact")
    for index, movement in enumerate(identity.movement_order):
        _validate_movement_runtime(movement, name=f"movement_order[{index}]")
    if type(identity.phases) is not tuple or any(
        type(value) is not SignalPhase for value in identity.phases
    ):
        raise MCoreMatchedUnionValidationError("static membership groups must be exact")
    for phase_index, phase in enumerate(identity.phases):
        _identifier(phase.phase_id, name="static membership identifier")
        if type(phase.movements) is not tuple or any(
            type(value) is not SignalMovement for value in phase.movements
        ):
            raise MCoreMatchedUnionValidationError("static membership movements must be exact")
        for movement_index, movement in enumerate(phase.movements):
            _validate_movement_runtime(
                movement,
                name=f"phases[{phase_index}].movements[{movement_index}]",
            )
    if (
        type(identity.action_coordinate_order) is not tuple
        or type(identity.action_coordinate_by_movement) is not tuple
    ):
        raise MCoreMatchedUnionValidationError("signal action axes must be exact tuples")
    for value in (
        *identity.action_coordinate_order,
        *identity.action_coordinate_by_movement,
        identity.branch_action_coordinate,
    ):
        _identifier(value, name="signal action coordinate")
    if (
        type(identity.return_movement) is not SignalMovement
        or type(identity.bypass_movement) is not SignalMovement
    ):
        raise MCoreMatchedUnionValidationError("return/bypass movement identities must be exact")
    _validate_movement_runtime(identity.return_movement, name="return_movement")
    _validate_movement_runtime(identity.bypass_movement, name="bypass_movement")
    expected_movements = _COMPLETE_MOVEMENT_ORDER[2:]
    expected_phases = (
        ("STATIC_BRANCH_MEMBERSHIP", expected_movements[:2]),
        ("STATIC_PRIMARY_MEMBERSHIP", expected_movements[2:]),
    )
    observed_phases = tuple(
        (phase.phase_id, tuple(_movement_tuple(value) for value in phase.movements))
        for phase in identity.phases
    )
    if tuple(_movement_tuple(value) for value in identity.movement_order) != tuple(
        _movement_tuple(value) for value in expected_movements
    ) or observed_phases != tuple(
        (phase_id, tuple(_movement_tuple(value) for value in movements))
        for phase_id, movements in expected_phases
    ):
        raise MCoreMatchedUnionValidationError(
            "signal movement and static phase-membership identity drifted"
        )
    if (
        identity.action_coordinate_order != _ACTION_ORDER
        or identity.action_coordinate_by_movement
        != (
            "SHARED_BRANCH_SERVICE",
            "SHARED_BRANCH_SERVICE",
            "PRIMARY_EXIT_SERVICE",
        )
        or _movement_tuple(identity.return_movement) != _movement_tuple(expected_movements[0])
        or _movement_tuple(identity.bypass_movement) != _movement_tuple(expected_movements[1])
        or identity.branch_action_coordinate != "SHARED_BRANCH_SERVICE"
    ):
        raise MCoreMatchedUnionValidationError("signal action, return and bypass identity drifted")


def _validate_projection_runtime(projection: object) -> None:
    if type(projection) is not UnionActiveSignalProjection:
        raise MCoreMatchedUnionValidationError("signal projection must be exact")
    _validate_signal_identity_runtime(projection.identity)
    for field_name in (
        "turning_ratios",
        "nominal_capacities",
        "union_factors",
        "active_factors",
    ):
        values = getattr(projection, field_name)
        if (
            type(values) is not np.ndarray
            or values.dtype != np.dtype(np.float64)
            or values.ndim != 1
            or values.flags.writeable
            or not values.flags.c_contiguous
            or not _has_immutable_bytes_backing(values)
            or not np.all(np.isfinite(values))
        ):
            raise MCoreMatchedUnionValidationError(
                f"signal projection {field_name} is not an immutable float64 vector"
            )
    if type(projection.signal_grant_by_action) is not _MAPPING_PROXY_TYPE:
        raise MCoreMatchedUnionValidationError("signal grant mapping must be an exact mappingproxy")
    for key, value in projection.signal_grant_by_action.items():
        _identifier(key, name="signal grant key")
        if type(value) is not float:
            raise MCoreMatchedUnionValidationError("signal grant values must be exact floats")
    if type(projection.active_movement_order) is not tuple or any(
        type(value) is not SignalMovement for value in projection.active_movement_order
    ):
        raise MCoreMatchedUnionValidationError("active movement order must be exact")
    for index, movement in enumerate(projection.active_movement_order):
        _validate_movement_runtime(movement, name=f"active_movement_order[{index}]")
    if (
        type(projection.active_union_indices) is not tuple
        or type(projection.union_to_active_index) is not tuple
    ):
        raise MCoreMatchedUnionValidationError("projection index maps must be exact tuples")
    if any(type(value) is not int for value in projection.active_union_indices) or any(
        value is not None and type(value) is not int for value in projection.union_to_active_index
    ):
        raise MCoreMatchedUnionValidationError("projection indices must be exact integers")


def _validate_arm_runtime(arm: object) -> None:
    if type(arm) is not MatchedUnionArm:
        raise MCoreMatchedUnionValidationError("matched arms must be exact")
    topology_id = _identifier(arm.topology_id, name="arm.topology_id")
    if topology_id not in _TOPOLOGY_ORDER:
        raise MCoreMatchedUnionValidationError("arm topology_id is not a matched endpoint")
    if type(arm.alpha) is not float:
        raise MCoreMatchedUnionValidationError("arm alpha must be an exact float")
    if (
        type(arm.turning_ratios_in_b_order) is not tuple
        or type(arm.nominal_capacities_in_b_order) is not tuple
    ):
        raise MCoreMatchedUnionValidationError("arm movement vectors must be exact tuples")
    if any(type(value) is not float for value in arm.turning_ratios_in_b_order) or any(
        type(value) is not float for value in arm.nominal_capacities_in_b_order
    ):
        raise MCoreMatchedUnionValidationError("arm movement-vector values must be exact floats")
    expected_endpoint = {
        "MATCHED_RETURN_OFF": (0.0, (0.0, 0.5, 0.5), (0.0, 0.25, 0.25)),
        "MATCHED_RETURN_ON": (1.0, (0.5, 0.0, 0.5), (0.25, 0.0, 0.25)),
    }[topology_id]
    expected_alpha, expected_turning, expected_capacities = expected_endpoint
    if arm.alpha.hex() != expected_alpha.hex():
        raise MCoreMatchedUnionValidationError(
            "arm topology_id and canonical endpoint alpha disagree"
        )
    if tuple(value.hex() for value in arm.turning_ratios_in_b_order) != tuple(
        value.hex() for value in expected_turning
    ) or tuple(value.hex() for value in arm.nominal_capacities_in_b_order) != tuple(
        value.hex() for value in expected_capacities
    ):
        raise MCoreMatchedUnionValidationError(
            "arm topology_id and endpoint turning/capacity vectors disagree"
        )
    _validate_projection_runtime(arm.signal_projection)
    if type(arm.network) is not SynchronousNetworkCTM:
        raise MCoreMatchedUnionValidationError("arm network must be exact")
    network = arm.network
    if type(network.links) is not tuple or type(network.junctions) is not tuple:
        raise MCoreMatchedUnionValidationError("network links and junctions must be exact tuples")
    expected_links = (
        ("SOURCE", None, "A"),
        ("TRUNK", "A", "B"),
        ("FEEDBACK_RETURN", "B", "A"),
        ("MATCHED_BYPASS", "B", None),
        ("PRIMARY_EXIT", "B", None),
    )
    if (
        tuple((link.link_id, link.upstream_node, link.downstream_node) for link in network.links)
        != expected_links
    ):
        raise MCoreMatchedUnionValidationError("network link order and endpoint identities drifted")
    for link in network.links:
        if type(link) is not NetworkLink or type(link.fd) is not TriangularFundamentalDiagram:
            raise MCoreMatchedUnionValidationError(
                "network link and FD runtime types must be exact"
            )
        _identifier(link.link_id, name="network link_id")
        for endpoint in (link.upstream_node, link.downstream_node):
            if endpoint is not None:
                _identifier(endpoint, name="network link endpoint")
        if (
            type(link.length) is not float
            or type(link.n_cells) is not int
            or type(link.fd.free_flow_speed) is not float
            or type(link.fd.congestion_wave_speed) is not float
            or type(link.fd.jam_density) is not float
        ):
            raise MCoreMatchedUnionValidationError("network link numerical types must be exact")
        if (
            link.length.hex() != (1.0).hex()
            or link.fd.free_flow_speed.hex() != (1.0).hex()
            or link.fd.congestion_wave_speed.hex() != (1.0).hex()
            or link.fd.jam_density.hex() != (1.0).hex()
        ):
            raise MCoreMatchedUnionValidationError(
                "network link geometry or fundamental diagram drifted"
            )
    cell_counts = tuple(link.n_cells for link in network.links)
    if len(set(cell_counts)) != 1 or cell_counts[0] not in {4, 8, 16, 32}:
        raise MCoreMatchedUnionValidationError("network solver-grid cell counts drifted")
    for node in network.junctions:
        if type(node) is not NetworkJunction:
            raise MCoreMatchedUnionValidationError("network junction runtime types must be exact")
        _identifier(node.node_id, name="network node_id")
        _identifier(node.node_type, name="network node_type")
        _identifier(node.fifo_mode, name="network junction fifo_mode")
        if type(node.incoming_links) is not tuple or type(node.outgoing_links) is not tuple:
            raise MCoreMatchedUnionValidationError("junction link axes must be exact tuples")
        for identifier in (*node.incoming_links, *node.outgoing_links):
            _identifier(identifier, name="junction link identity")
        if node.turning_ratios is not None:
            if type(node.turning_ratios) is not tuple or any(
                type(row) is not tuple or any(type(value) is not float for value in row)
                for row in node.turning_ratios
            ):
                raise MCoreMatchedUnionValidationError(
                    "partial-FIFO turning ratios must be exact nested float tuples"
                )
        if node.priorities is not None and (
            type(node.priorities) is not tuple
            or any(type(value) is not float for value in node.priorities)
        ):
            raise MCoreMatchedUnionValidationError("junction priorities must be exact floats")
        if type(node.movement_capacity_factors) is not tuple:
            raise MCoreMatchedUnionValidationError("movement factors must be an exact tuple")
        intervals = node.mutual_restriction_intervals
        if intervals is not None and (
            type(intervals) is not np.ndarray
            or intervals.dtype != np.dtype(np.float64)
            or intervals.shape != (1, 3, 3, 2)
            or intervals.flags.writeable
            or not intervals.flags.c_contiguous
            or not _has_immutable_bytes_backing(intervals)
            or not np.all(np.isfinite(intervals))
        ):
            raise MCoreMatchedUnionValidationError(
                "partial-FIFO restriction tensor must be immutable exact float64 evidence"
            )
    if len(network.junctions) != 2:
        raise MCoreMatchedUnionValidationError("matched network must contain exactly two nodes")
    merge, diverge = network.junctions
    if (
        merge.node_id != "A"
        or merge.node_type != "priority_merge"
        or merge.incoming_links != ("SOURCE", "FEEDBACK_RETURN")
        or merge.outgoing_links != ("TRUNK",)
        or merge.turning_ratios is not None
        or merge.priorities != (1.0, 1.0)
        or merge.movement_capacity_factors != (1.0, 1.0)
        or merge.mutual_restriction_intervals is not None
        or diverge.node_id != "B"
        or diverge.node_type != "mutual_restriction_partial_fifo"
        or diverge.incoming_links != ("TRUNK",)
        or diverge.outgoing_links != ("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT")
        or diverge.priorities != (1.0,)
    ):
        raise MCoreMatchedUnionValidationError(
            "matched junction identities, classes, axes or priorities drifted"
        )
    if merge.fifo_mode != "full" or diverge.fifo_mode != "partial":
        raise MCoreMatchedUnionValidationError(
            "matched merge/diverge FIFO modes must remain full/partial"
        )
    if any(type(value) is not float for value in merge.movement_capacity_factors):
        raise MCoreMatchedUnionValidationError("merge factors must be exact static floats")
    if any(
        value is not _execution_held_signal_factor for value in diverge.movement_capacity_factors
    ):
        raise MCoreMatchedUnionValidationError(
            "construction-network branch factors must remain fail-closed execution holds"
        )
    if diverge.turning_ratios is None or tuple(
        value.hex() for value in diverge.turning_ratios[0]
    ) != tuple(value.hex() for value in expected_turning):
        raise MCoreMatchedUnionValidationError(
            "diverge turning ratios disagree with the matched endpoint"
        )
    expected_intervals = np.zeros((1, 3, 3, 2), dtype=np.float64)
    expected_intervals[0, np.arange(3), np.arange(3), 1] = 1.0
    if (
        diverge.mutual_restriction_intervals is None
        or not np.array_equal(
            diverge.mutual_restriction_intervals,
            expected_intervals,
        )
        or np.any(
            (diverge.mutual_restriction_intervals == 0.0)
            & np.signbit(diverge.mutual_restriction_intervals)
        )
    ):
        raise MCoreMatchedUnionValidationError("partial-FIFO restriction intervals drifted")
    projection = arm.signal_projection
    if tuple(float(value).hex() for value in projection.turning_ratios) != tuple(
        value.hex() for value in expected_turning
    ) or tuple(float(value).hex() for value in projection.nominal_capacities) != tuple(
        value.hex() for value in expected_capacities
    ):
        raise MCoreMatchedUnionValidationError(
            "signal projection disagrees with the matched endpoint"
        )
    dormant_index = 0 if topology_id == "MATCHED_RETURN_OFF" else 1
    expected_union_factors = (
        (0.0, 1.0, 1.0) if topology_id == "MATCHED_RETURN_OFF" else (1.0, 0.0, 1.0)
    )
    expected_active_indices = (1, 2) if topology_id == "MATCHED_RETURN_OFF" else (0, 2)
    expected_union_to_active = (None, 0, 1) if topology_id == "MATCHED_RETURN_OFF" else (0, None, 1)
    if (
        tuple(projection.signal_grant_by_action.keys()) != _ACTION_ORDER
        or any(
            type(projection.signal_grant_by_action[key]) is not float
            or projection.signal_grant_by_action[key].hex() != (1.0).hex()
            for key in _ACTION_ORDER
        )
        or tuple(float(value).hex() for value in projection.union_factors)
        != tuple(value.hex() for value in expected_union_factors)
        or tuple(_movement_tuple(value) for value in projection.active_movement_order)
        != tuple(
            _movement_tuple(_COMPLETE_MOVEMENT_ORDER[2 + index])
            for index in expected_active_indices
        )
        or projection.active_union_indices != expected_active_indices
        or projection.union_to_active_index != expected_union_to_active
        or tuple(float(value).hex() for value in projection.active_factors)
        != ((1.0).hex(), (1.0).hex())
        or not (
            projection.union_factors[dormant_index] == 0.0
            and not np.signbit(projection.union_factors[dormant_index])
        )
    ):
        raise MCoreMatchedUnionValidationError(
            "signal projection derived active/dormant state drifted"
        )
    if (
        type(network.dt) is not float
        or type(network.mass_balance_tolerance) is not float
        or type(network.require_acyclic) is not bool
    ):
        raise MCoreMatchedUnionValidationError("network solver scalar types must be exact")
    expected_dt = {4: 0.1, 8: 0.05, 16: 0.025, 32: 0.0125}[cell_counts[0]]
    if (
        network.dt.hex() != expected_dt.hex()
        or network.mass_balance_tolerance.hex() != (1e-12).hex()
        or network.require_acyclic is not False
    ):
        raise MCoreMatchedUnionValidationError("network solver-grid contract drifted")
    for mapping_name in (
        "source_demands",
        "sink_supplies",
        "lane_count_by_link",
        "source_arrival_rate_by_link",
        "sink_supply_rate_by_link",
    ):
        mapping = (
            getattr(network, mapping_name)
            if hasattr(network, mapping_name)
            else getattr(arm, mapping_name)
        )
        if type(mapping) is not _MAPPING_PROXY_TYPE:
            raise MCoreMatchedUnionValidationError(f"{mapping_name} must be an exact mappingproxy")
        for key in mapping:
            _identifier(key, name=f"{mapping_name} key")
    expected_float_mappings = (
        (network.source_demands, (("SOURCE", 0.25),)),
        (
            network.sink_supplies,
            (("MATCHED_BYPASS", 0.5), ("PRIMARY_EXIT", 0.5)),
        ),
        (arm.source_arrival_rate_by_link, (("SOURCE", 0.25),)),
        (
            arm.sink_supply_rate_by_link,
            (("MATCHED_BYPASS", 0.5), ("PRIMARY_EXIT", 0.5)),
        ),
    )
    for mapping, expected in expected_float_mappings:
        if tuple(mapping.keys()) != tuple(key for key, _ in expected) or any(
            type(mapping[key]) is not float or mapping[key].hex() != value.hex()
            for key, value in expected
        ):
            raise MCoreMatchedUnionValidationError(
                "external traffic boundary identity or value drifted"
            )
    if tuple(arm.lane_count_by_link.keys()) != _LINK_ORDER or any(
        type(arm.lane_count_by_link[link_id]) is not int or arm.lane_count_by_link[link_id] != 1
        for link_id in _LINK_ORDER
    ):
        raise MCoreMatchedUnionValidationError("effective lane-count identity drifted")


def _validate_pair_runtime_without_repair(pair: object) -> None:
    if type(pair) is not MatchedUnionPair:
        raise TypeError("pair must be an exact MatchedUnionPair")
    if type(pair.configuration) is not MCoreMatchedUnionConfiguration:
        raise MCoreMatchedUnionValidationError("configuration must be exact")
    MCoreMatchedUnionConfiguration.__post_init__(pair.configuration)
    _identifier(pair.solver_grid_id, name="solver_grid_id")
    _validate_signal_identity_runtime(pair.signal_identity)
    if type(pair.endpoint_projection) is not MatchedEndpointSignalProjection:
        raise MCoreMatchedUnionValidationError("endpoint projection must be exact")
    _validate_projection_runtime(pair.endpoint_projection.return_off)
    _validate_projection_runtime(pair.endpoint_projection.return_on)
    if type(pair.arms) is not tuple or len(pair.arms) != 2:
        raise MCoreMatchedUnionValidationError("arms must be an exact two-item tuple")
    for arm in pair.arms:
        _validate_arm_runtime(arm)
    if type(pair.unresolved_execution_holds) is not tuple:
        raise MCoreMatchedUnionValidationError("execution holds must be an exact tuple")
    for value in pair.unresolved_execution_holds:
        _identifier(value, name="unresolved_execution_holds")


def _pair_signature(pair: MatchedUnionPair) -> object:
    identity = pair.signal_identity
    arms: list[object] = []
    for arm in pair.arms:
        network = arm.network
        links = tuple(
            (
                link.link_id,
                link.fd.free_flow_speed,
                link.fd.congestion_wave_speed,
                link.fd.jam_density,
                link.length,
                link.n_cells,
                link.upstream_node,
                link.downstream_node,
            )
            for link in network.links
        )
        junctions = tuple(
            (
                node.node_id,
                node.node_type,
                node.fifo_mode,
                node.incoming_links,
                node.outgoing_links,
                _array_tree(node.turning_ratios),
                _array_tree(node.priorities),
                tuple(
                    "EXECUTION_HELD_SIGNAL_FACTOR"
                    if value is _execution_held_signal_factor
                    else float(value)
                    for value in node.movement_capacity_factors
                ),
                _array_tree(node.mutual_restriction_intervals),
            )
            for node in network.junctions
        )
        projection = arm.signal_projection
        arms.append(
            (
                arm.topology_id,
                arm.alpha,
                links,
                junctions,
                network.dt,
                tuple(network.source_demands.items()),
                tuple(network.sink_supplies.items()),
                network.mass_balance_tolerance,
                network.require_acyclic,
                _projection_signature(projection),
                arm.turning_ratios_in_b_order,
                arm.nominal_capacities_in_b_order,
                tuple(arm.lane_count_by_link.items()),
                tuple(arm.source_arrival_rate_by_link.items()),
                tuple(arm.sink_supply_rate_by_link.items()),
            )
        )
    return (
        pair.configuration.sha256,
        _deep_thaw(pair.configuration.document),
        pair.solver_grid_id,
        tuple(_movement_tuple(value) for value in identity.movement_order),
        tuple(
            (phase.phase_id, tuple(_movement_tuple(value) for value in phase.movements))
            for phase in identity.phases
        ),
        identity.action_coordinate_order,
        identity.action_coordinate_by_movement,
        _movement_tuple(identity.return_movement),
        _movement_tuple(identity.bypass_movement),
        identity.branch_action_coordinate,
        (
            _projection_signature(pair.endpoint_projection.return_off),
            _projection_signature(pair.endpoint_projection.return_on),
        ),
        tuple(arms),
        pair.unresolved_execution_holds,
    )


def _cycle_present(edges: tuple[tuple[str, str], ...]) -> bool:
    adjacency = {link_id: set() for link_id in _LINK_ORDER}
    for incoming, outgoing in edges:
        adjacency[incoming].add(outgoing)
    white = set(adjacency)
    gray: set[str] = set()

    def visit(node: str) -> bool:
        if node in gray:
            return True
        if node not in white:
            return False
        white.remove(node)
        gray.add(node)
        for successor in sorted(adjacency[node]):
            if visit(successor):
                return True
        gray.remove(node)
        return False

    return any(visit(node) for node in tuple(sorted(white)))


def _witness_present(edges: tuple[tuple[str, str], ...]) -> bool:
    return ("TRUNK", "FEEDBACK_RETURN") in edges and ("FEEDBACK_RETURN", "TRUNK") in edges


def _nominal_capacities_from_network(arm: MatchedUnionArm) -> tuple[float, float, float]:
    link_by_id = {link.link_id: link for link in arm.network.links}
    node_b = arm.network.junctions[1]
    ratios = np.asarray(node_b.turning_ratios, dtype=np.float64)[0]
    incoming_capacity = link_by_id[node_b.incoming_links[0]].fd.capacity
    return tuple(
        min(float(ratio) * incoming_capacity, link_by_id[outgoing].fd.capacity)
        for ratio, outgoing in zip(ratios, node_b.outgoing_links, strict=True)
    )


def audit_nominal_movement_graph_v02(arm: MatchedUnionArm) -> MovementGraphAudit:
    """Reconstruct the nominal graph from network ratios and FD capacities."""

    _validate_arm_runtime(arm)
    network = arm.network
    node_a, node_b = network.junctions
    if (
        node_a.node_type != "priority_merge"
        or node_b.node_type != "mutual_restriction_partial_fifo"
    ):
        raise MCoreMatchedUnionValidationError("junction classes drifted")
    edges: list[tuple[str, str]] = []
    for index, incoming in enumerate(node_a.incoming_links):
        factor = node_a.movement_capacity_factors[index]
        if callable(factor):
            raise MCoreMatchedUnionValidationError("nominal merge factor cannot be callable")
        if float(factor) > 0.0:
            edges.append((incoming, node_a.outgoing_links[0]))
    capacities = _nominal_capacities_from_network(arm)
    ratios = np.asarray(node_b.turning_ratios, dtype=np.float64)[0]
    for index, outgoing in enumerate(node_b.outgoing_links):
        if float(ratios[index]) > 0.0 and capacities[index] > 0.0:
            edges.append((node_b.incoming_links[0], outgoing))
    edge_order = tuple(edges)
    return MovementGraphAudit(
        topology_id=arm.topology_id,
        graph_kind="NOMINAL_ALPHA_CONDITIONED",
        edge_order=edge_order,
        is_acyclic=not _cycle_present(edge_order),
        on_exact_cycle_witness_present=_witness_present(edge_order),
    )


def audit_effective_movement_graph_v02(
    arm: MatchedUnionArm,
    *,
    signal_grant_by_action: Mapping[str, float],
    event_factor_by_movement: Mapping[SignalMovement, float],
) -> MovementGraphAudit:
    """Build a separate effective graph after signal and event factors.

    The function never changes the nominal topology label.  A full event loss
    on ``TRUNK -> FEEDBACK_RETURN`` can therefore make the ON effective graph
    acyclic while its nominal graph remains cyclic.
    """

    nominal = audit_nominal_movement_graph_v02(arm)
    if type(event_factor_by_movement) not in _EXACT_MAPPING_TYPES:
        raise TypeError("event_factor_by_movement must be an exact dict or mappingproxy")
    for index, movement in enumerate(event_factor_by_movement.keys()):
        if type(movement) is not SignalMovement:
            raise TypeError(
                f"event_factor_by_movement key[{index}] must be an exact SignalMovement"
            )
        movement.__post_init__()
    event_snapshot = dict(event_factor_by_movement)
    if tuple(event_snapshot) != _COMPLETE_MOVEMENT_ORDER:
        raise ValueError("event factors must follow the complete fixed movement order")
    event_factors: dict[SignalMovement, float] = {}
    for movement in _COMPLETE_MOVEMENT_ORDER:
        factor = _strict_real(
            event_snapshot[movement],
            name=f"event_factor_by_movement[{movement!r}]",
        )
        if factor == 0.0 and np.signbit(factor):
            raise ValueError("event factors must use canonical positive zero")
        if factor < 0.0 or factor > 1.0:
            raise ValueError("event factors must lie in [0, 1]")
        event_factors[movement] = factor
    projection = project_union_signal_grants(
        arm.signal_projection.identity,
        turning_ratios=arm.turning_ratios_in_b_order,
        nominal_capacities=arm.nominal_capacities_in_b_order,
        signal_grant_by_action=signal_grant_by_action,
    )
    signal_by_movement = {movement: 1.0 for movement in _COMPLETE_MOVEMENT_ORDER[:2]}
    signal_by_movement.update(projection.active_factor_by_movement)
    edges = tuple(
        edge
        for edge in nominal.edge_order
        if event_factors[SignalMovement(*edge)] > 0.0
        and signal_by_movement[SignalMovement(*edge)] > 0.0
    )
    return MovementGraphAudit(
        topology_id=arm.topology_id,
        graph_kind="EFFECTIVE_TIME_VARYING",
        edge_order=edges,
        is_acyclic=not _cycle_present(edges),
        on_exact_cycle_witness_present=_witness_present(edges),
    )


def validate_matched_initial_densities_v02(
    pair: MatchedUnionPair,
    *,
    off_densities: Mapping[str, ArrayLike],
    on_densities: Mapping[str, ArrayLike],
) -> Mapping[str, NDArray[np.float64]]:
    """Validate pairing constraints without selecting any base-state values."""

    validate_m_core_matched_union_pair_v02(pair)
    if (
        type(off_densities) not in _EXACT_MAPPING_TYPES
        or type(on_densities) not in _EXACT_MAPPING_TYPES
    ):
        raise TypeError("initial densities must be exact dict or mappingproxy values")
    off = dict(off_densities)
    on = dict(on_densities)
    for side, mapping in (("OFF", off_densities), ("ON", on_densities)):
        for index, key in enumerate(mapping.keys()):
            _identifier(key, name=f"{side} initial-density key[{index}]")
    if tuple(off) != _LINK_ORDER or tuple(on) != _LINK_ORDER:
        raise ValueError("initial-density keys must follow the fixed union link order")
    n_cells = pair.arms[0].network.links[0].n_cells
    frozen: dict[str, NDArray[np.float64]] = {}
    for link_id in _LINK_ORDER:
        values: list[NDArray[np.float64]] = []
        for side, mapping in (("OFF", off), ("ON", on)):
            try:
                objects = np.asarray(mapping[link_id], dtype=object)
            except (TypeError, ValueError) as exc:
                raise TypeError(f"{side} density[{link_id!r}] must be a vector") from exc
            if objects.shape != (n_cells,):
                raise ValueError(f"{side} density[{link_id!r}] shape drifted")
            numeric = np.fromiter(
                (
                    _strict_real(value, name=f"{side} density[{link_id!r}][{index}]")
                    for index, value in enumerate(objects.flat)
                ),
                dtype=np.float64,
                count=n_cells,
            )
            if np.any(numeric < 0.0) or np.any(numeric > 1.0):
                raise ValueError("initial density must lie in the normalized FD domain [0, 1]")
            if np.any((numeric == 0.0) & np.signbit(numeric)):
                raise ValueError("initial density must use canonical positive zero")
            values.append(numeric)
        if not np.array_equal(values[0], values[1]):
            raise ValueError("every link-cell initial density must be identical between arms")
        if link_id in {"FEEDBACK_RETURN", "MATCHED_BYPASS"} and np.any(values[0] != 0.0):
            raise ValueError("return and bypass links must start with exact zero density")
        contiguous = np.ascontiguousarray(values[0], dtype=np.float64)
        frozen[link_id] = np.frombuffer(contiguous.tobytes(), dtype=np.float64)
    return MappingProxyType(frozen)


def validate_m_core_matched_union_pair_v02(
    pair: MatchedUnionPair,
) -> MatchedUnionValidation:
    """Independently rebuild and validate the complete matched pair."""

    _validate_pair_runtime_without_repair(pair)
    observed_signature = _pair_signature(pair)
    canonical = load_m_core_matched_union_configuration_v02(pair.configuration.path)
    if pair.configuration.sha256 != canonical.sha256 or not _typed_json_equal(
        pair.configuration.document,
        canonical.document,
    ):
        raise MCoreMatchedUnionValidationError("configuration identity or document drifted")
    expected = _construct_pair(canonical, pair.solver_grid_id)
    if not _typed_json_equal(observed_signature, _pair_signature(expected)):
        raise MCoreMatchedUnionValidationError("constructed pair differs from independent rebuild")
    if tuple(arm.topology_id for arm in pair.arms) != _TOPOLOGY_ORDER:
        raise MCoreMatchedUnionValidationError("matched arm order drifted")
    if pair.signal_identity is not pair.endpoint_projection.return_off.identity or (
        pair.signal_identity is not pair.endpoint_projection.return_on.identity
    ):
        raise MCoreMatchedUnionValidationError("OFF/ON signal identity is not shared exactly")
    if pair.arms[0].signal_projection is not pair.endpoint_projection.return_off or (
        pair.arms[1].signal_projection is not pair.endpoint_projection.return_on
    ):
        raise MCoreMatchedUnionValidationError(
            "arm projections must be the exact endpoint projection objects"
        )
    if pair.arms[0].network.links is not pair.arms[1].network.links:
        raise MCoreMatchedUnionValidationError("OFF/ON must share the exact union link tuple")
    if pair.arms[0].network.junctions[0] is not pair.arms[1].network.junctions[0]:
        raise MCoreMatchedUnionValidationError("OFF/ON must share the exact merge object")
    if any(arm.network.require_acyclic for arm in pair.arms):
        raise MCoreMatchedUnionValidationError("both union arms require synchronous cyclic support")

    for arm in pair.arms:
        grid = _grid_record(pair.configuration.document, pair.solver_grid_id)
        for link in arm.network.links:
            if cfl_number(link.fd, dt=arm.network.dt, dx=link.dx) != grid["derived_cfl"]:
                raise MCoreMatchedUnionValidationError("grid CFL identity drifted")
        if set(arm.lane_count_by_link.values()) != {1}:
            raise MCoreMatchedUnionValidationError("all synthetic lane counts must equal one")
        links = {link.link_id: link for link in arm.network.links}
        left = links["FEEDBACK_RETURN"]
        right = links["MATCHED_BYPASS"]
        if (
            left.length != right.length
            or left.n_cells != right.n_cells
            or left.fd.free_flow_speed != right.fd.free_flow_speed
            or left.fd.congestion_wave_speed != right.fd.congestion_wave_speed
            or left.fd.jam_density != right.fd.jam_density
            or arm.lane_count_by_link[left.link_id] != arm.lane_count_by_link[right.link_id]
        ):
            raise MCoreMatchedUnionValidationError("return/bypass twin geometry or storage drifted")
        derived = _nominal_capacities_from_network(arm)
        if derived != arm.nominal_capacities_in_b_order:
            raise MCoreMatchedUnionValidationError("nominal movement capacities are not FD-derived")
        if math.fsum(arm.turning_ratios_in_b_order) != 1.0:
            raise MCoreMatchedUnionValidationError("turning ratios must sum exactly to one")

    off, on = pair.arms
    if not (
        off.alpha == 0.0
        and on.alpha == 1.0
        and off.turning_ratios_in_b_order == (0.0, 0.5, 0.5)
        and on.turning_ratios_in_b_order == (0.5, 0.0, 0.5)
        and off.nominal_capacities_in_b_order == (0.0, 0.25, 0.25)
        and on.nominal_capacities_in_b_order == (0.25, 0.0, 0.25)
    ):
        raise MCoreMatchedUnionValidationError("alpha endpoint equations drifted")
    off_graph = audit_nominal_movement_graph_v02(off)
    on_graph = audit_nominal_movement_graph_v02(on)
    audit = _document_mapping(pair.configuration.document["topology_audit"], name="topology_audit")
    if off_graph.edge_order != tuple(
        tuple(row) for row in audit["nominal_off_expected_edge_order"]
    ):
        raise MCoreMatchedUnionValidationError("OFF nominal movement graph drifted")
    if not off_graph.is_acyclic or off_graph.on_exact_cycle_witness_present:
        raise MCoreMatchedUnionValidationError("OFF nominal graph must be acyclic")
    if on_graph.edge_order != tuple(tuple(row) for row in audit["nominal_on_expected_edge_order"]):
        raise MCoreMatchedUnionValidationError("ON nominal movement graph drifted")
    if on_graph.is_acyclic or not on_graph.on_exact_cycle_witness_present:
        raise MCoreMatchedUnionValidationError(
            "ON nominal graph lacks exact TRUNK-return-TRUNK witness"
        )
    if pair.unresolved_execution_holds != _UNRESOLVED_HOLDS:
        raise MCoreMatchedUnionValidationError("execution holds drifted")
    return MatchedUnionValidation(
        configuration_sha256=pair.configuration.sha256,
        solver_grid_id=pair.solver_grid_id,
        off_nominal_graph=off_graph,
        on_nominal_graph=on_graph,
        fixed_union_identity_verified=True,
        matched_endpoint_parameterization_verified=True,
        execution_authorized=False,
        unresolved_execution_holds=pair.unresolved_execution_holds,
    )


def build_m_core_matched_union_pair_v02(
    configuration: MCoreMatchedUnionConfiguration | None = None,
    *,
    solver_grid_id: str = "G0",
) -> MatchedUnionPair:
    """Construct and validate one grid-specific OFF/ON pair without running it."""

    if configuration is None:
        configuration = load_m_core_matched_union_configuration_v02()
    if type(configuration) is not MCoreMatchedUnionConfiguration:
        raise TypeError("configuration must be an exact MCoreMatchedUnionConfiguration")
    MCoreMatchedUnionConfiguration.__post_init__(configuration)
    grid_id = _identifier(solver_grid_id, name="solver_grid_id")
    pair = _construct_pair(configuration, grid_id)
    validate_m_core_matched_union_pair_v02(pair)
    return pair


__all__ = [
    "M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_PATH",
    "M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256",
    "MCoreMatchedUnionConfiguration",
    "MCoreMatchedUnionConfigurationError",
    "MCoreMatchedUnionExecutionHeld",
    "MCoreMatchedUnionValidationError",
    "MatchedUnionArm",
    "MatchedUnionPair",
    "MatchedUnionValidation",
    "MovementGraphAudit",
    "audit_effective_movement_graph_v02",
    "audit_nominal_movement_graph_v02",
    "build_m_core_matched_union_pair_v02",
    "load_m_core_matched_union_configuration_v02",
    "validate_m_core_matched_union_configuration_document_v02",
    "validate_m_core_matched_union_pair_v02",
    "validate_matched_initial_densities_v02",
]
