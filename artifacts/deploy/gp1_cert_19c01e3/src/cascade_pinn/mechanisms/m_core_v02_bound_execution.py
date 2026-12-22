"""Execution-held binding for the M-Core v0.2 queued road-network model.

The objects in this module bind a canonical roster execution unit to the
matched fixed-union road network, the step-coupled external queue, the frozen
signal clock, output coordinates, partial-FIFO sensitivity structure,
operating point, and initial-condition contracts.  Construction makes the
network mechanically callable for software verification, but never authorizes
a research execution or makes an empirical, causal, operational, or
publication claim.

Analysis-boundary diagnostics expose the five ordered movement quantities
``D/K/F``.  Here ``K`` is strictly exogenous: nominal movement capacity times
signal factor times event factor.  Demand and endogenous receiving supply are
excluded.  The terminal ``N+1`` diagnostic reconstructs the source availability
from final queue state and calls ``compute_flows`` only; it advances no density,
queue, or cumulative ledger and is never integrated as an interval.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from dataclasses import fields as dataclass_fields
from pathlib import Path
from types import MappingProxyType
from typing import Any, ClassVar

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.mechanisms import m_core_matched_union_network_v02 as matched_union
from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as phase1_roster
from cascade_pinn.mechanisms import m_core_v02_base_states as base_states
from cascade_pinn.mechanisms import m_core_v02_operating_point_sensitivity as operating_points
from cascade_pinn.mechanisms import m_core_v02_output_coordinates as output_coordinates
from cascade_pinn.mechanisms import m_core_v02_partial_fifo_sensitivity as partial_fifo_contract
from cascade_pinn.mechanisms import m_core_v02_signal_execution as signal_execution
from cascade_pinn.physics import queued_network
from cascade_pinn.physics.network import (
    NetworkFluxResult,
    NetworkJunction,
    NetworkJunctionReplaySpec,
    NetworkLink,
    NetworkReplaySpec,
    SynchronousNetworkCTM,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_bound_execution.json"
)
M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256 = (
    "6b30d14ba1abed49b486cf329f25334238ba96de1158b48fae52d80094a56bf2"
)
M_CORE_V02_BOUND_EXECUTION_STATUS = (
    "RESULT_NEUTRAL_BOUND_QUEUED_MATCHED_EXECUTION_CONTRACT_EXECUTION_HELD"
)
SOFTWARE_VERIFICATION_FIXTURE = "SOFTWARE_VERIFICATION_FIXTURE"
PRE_RESULT_IDENTITY_PHASE = "PRE_RESULT"
PRE_RESULT_ATTEMPT_DIGEST_FIELDS = (
    "execution_scope",
    "semantic_sha256",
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
    "shard_id",
    "scheduled_repeat_id",
    "attempt_id",
)
_FORBIDDEN_POST_RESULT_IDENTITY_FIELDS = frozenset(
    {"host_completion_receipt_sha256", "runtime_receipt_sha256"}
)
MOVEMENT_PHYSICAL_INVARIANT_ATOL = 1.0e-14

LINK_ORDER = (
    "SOURCE",
    "TRUNK",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
SOURCE_ORDER = ("SOURCE",)
SINK_ORDER = ("MATCHED_BYPASS", "PRIMARY_EXIT")
VEHICLE_CLASS_ORDER = ("AGGREGATE_VEHICLE_CLASS",)
MOVEMENT_ORDER = (
    ("SOURCE", "TRUNK"),
    ("FEEDBACK_RETURN", "TRUNK"),
    ("TRUNK", "FEEDBACK_RETURN"),
    ("TRUNK", "MATCHED_BYPASS"),
    ("TRUNK", "PRIMARY_EXIT"),
)
MOVEMENT_BLOCK_ORDER = (
    "DEMAND",
    "EXOGENOUS_EFFECTIVE_MOVEMENT_CAPACITY",
    "REALIZED_FLOW",
)
EVENT_LOCATION_BY_MOVEMENT_INDEX = (
    "UPSTREAM",
    None,
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
TOPOLOGY_ORDER = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
PERTURBATION_FAMILIES = ("MOVEMENT_CAPACITY_LOSS", "INITIAL_STATE_PERTURBATION")
RECOVERY_IDS = ("ABRUPT", "SHORT_LINEAR", "LONG_LINEAR")
PRE_EVENT_STATE_POLICY = MappingProxyType(
    {
        "MOVEMENT_CAPACITY_LOSS": (
            "REFERENCE_AND_PERTURBED_MUST_HAVE_BITWISE_IDENTICAL_WITHIN_TOPOLOGY_"
            "PRE_EVENT_T2_TERMINAL_AND_MAY_REUSE_ONE_TERMINAL_OBJECT"
        ),
        "INITIAL_STATE_PERTURBATION": (
            "REFERENCE_AND_PERTURBED_MUST_RUN_PRE_EVENT_SEPARATELY_FROM_THEIR_T0_STATES"
        ),
    }
)
STRICT_SUBCRITICAL_OPERATING_POINT_ORDER = (
    "U_ON_0_600_DEMAND",
    "U_ON_0_800_DEMAND",
    "U_ON_0_900_DEMAND",
)
PRIMARY_OPERATING_POINT_ID = "U_ON_0_800_DEMAND"
SUPPORTING_OPERATING_POINT_IDS = (
    "U_ON_0_600_DEMAND",
    "U_ON_0_900_DEMAND",
)
CANONICAL_MATCHED_ROSTER_EXECUTION_COUNT = 2973
LEGACY_EXECUTION_COUNT_EXCLUDED = 26
MATCHED_PARTIAL_FIFO_EXECUTION_COUNT = 8919
OPERATING_POINT_EXPANDED_EXECUTION_COUNT = 26757
PRIMARY_OPERATING_POINT_SEMANTIC_EXECUTION_COUNT = 8919
SUPPORTING_OPERATING_POINT_SEMANTIC_EXECUTION_COUNT = 17838
MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT = 26613
MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT_PER_OPERATING_POINT = 8871
PRIMARY_OPERATING_POINT_MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT = 8871
SUPPORTING_OPERATING_POINTS_MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT = 17742
REFERENCE_SUPPORT_ONLY_SEMANTIC_EXECUTION_COUNT = 144
G3_REFERENCE_SUPPORT_ROSTER_COUNT = 16
G3_REFERENCE_SUPPORT_EXPANDED_COUNT = 144
RAW_PAIR_MEMBER_ROLES = (
    "REFERENCE_OR_PERTURBED",
    "REFERENCE_ONLY",
    "INELIGIBLE",
)
RAW_PAIR_MEMBER_ROLE_BY_PLANNED_GRID_ROLE = MappingProxyType(
    {
        "STANDARD_GRID": ("REFERENCE_OR_PERTURBED", True),
        "G3_HASH_SELECTED_SENTINEL": ("REFERENCE_OR_PERTURBED", True),
        "G3_REFERENCE_SUPPORT": ("REFERENCE_ONLY", False),
        "LEGACY_G0_ONLY": ("INELIGIBLE", False),
    }
)

_EXPECTED_CONFIG_SHA256 = "6b30d14ba1abed49b486cf329f25334238ba96de1158b48fae52d80094a56bf2"
_PATH_TYPE = type(Path("."))
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_EXPECTED_QUEUED_RUNNER = queued_network.run_queued_synchronous_network
_EXPECTED_COMPUTE_FLOWS = SynchronousNetworkCTM.compute_flows
_DIRECT_BINDINGS = (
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
        "network_source_path",
        "src/cascade_pinn/physics/network.py",
        "network_source_sha256",
        "84a54d28aa17a25010ec18952782962fb3a0627c1e557eadccad8a484ba9c31e",
    ),
    (
        "operating_point_config_path",
        "configs/mechanisms/m_core_v02_operating_point_sensitivity.json",
        "operating_point_config_sha256",
        "0f1ddcbabb275029d32912feb1036c3ff9d86250e4d3a7141ecad76b7c8607bc",
    ),
    (
        "output_coordinate_config_path",
        "configs/mechanisms/m_core_v02_output_coordinates.json",
        "output_coordinate_config_sha256",
        "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce",
    ),
    (
        "partial_fifo_config_path",
        "configs/mechanisms/m_core_v02_partial_fifo_sensitivity.json",
        "partial_fifo_config_sha256",
        "37abb293b30d46403c24ea1bd36ae9ed36d63747f52253ec9669ff6ff5891c17",
    ),
    (
        "partial_fifo_source_path",
        "src/cascade_pinn/physics/partial_fifo.py",
        "partial_fifo_source_sha256",
        "190feb201b1997c25fa4c6322b09b00f29e07d45e66cc9c79491f82c977fb152",
    ),
    (
        "phase1_roster_config_path",
        "configs/mechanisms/m_core_phase1_roster_development_v0.2.json",
        "phase1_roster_config_sha256",
        "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220",
    ),
    (
        "queued_network_source_path",
        "src/cascade_pinn/physics/queued_network.py",
        "queued_network_source_sha256",
        "fe8efbe6692320f1f499a6afa918db302967e7eb77a6193da41cab6d0b4631f4",
    ),
    (
        "signal_execution_config_path",
        "configs/mechanisms/m_core_v02_signal_execution.json",
        "signal_execution_config_sha256",
        "d11c21b35ecba8fd76169d75f006ca04e6b72c79e1070cad63bcb06b3e968b06",
    ),
)
_EXPECTED_MODULE_IDENTITIES = (
    (
        base_states,
        "M_CORE_V02_BASE_STATES_CONFIG_SHA256",
        "02bc819a57bb177493c1460df8302ba07f19c3522f6d0781534b05e3832d2f78",
    ),
    (
        matched_union,
        "M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256",
        "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957",
    ),
    (
        operating_points,
        "M_CORE_V02_OPERATING_POINT_SENSITIVITY_CONFIG_SHA256",
        "0f1ddcbabb275029d32912feb1036c3ff9d86250e4d3a7141ecad76b7c8607bc",
    ),
    (
        output_coordinates,
        "M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256",
        "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce",
    ),
    (
        partial_fifo_contract,
        "M_CORE_V02_PARTIAL_FIFO_SENSITIVITY_CONFIG_SHA256",
        "37abb293b30d46403c24ea1bd36ae9ed36d63747f52253ec9669ff6ff5891c17",
    ),
    (
        phase1_roster,
        "M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256",
        "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220",
    ),
    (
        signal_execution,
        "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256",
        "d11c21b35ecba8fd76169d75f006ca04e6b72c79e1070cad63bcb06b3e968b06",
    ),
)


class MCoreV02BoundExecutionConfigurationError(ValueError):
    """The byte-bound execution configuration is invalid."""


class MCoreV02BoundExecutionValidationError(ValueError):
    """A bound software-verification execution object is inconsistent."""


class MCoreV02FormalExecutionHeld(RuntimeError):
    """Formal research execution remains held by this contract."""


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact built-in string")
    if not value or value != value.strip():
        raise ValueError(f"{name} must be non-empty and whitespace-trimmed")
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{name} must be strict UTF-8") from exc
    return value


def _hex64(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        raise TypeError(f"{name} must be lowercase hexadecimal SHA-256")
    return value


def _exact_float(value: object, *, name: str, nonnegative: bool = True) -> float:
    if type(value) is not float:
        raise TypeError(f"{name} must be an exact built-in binary64 float")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if nonnegative and value < 0.0:
        raise ValueError(f"{name} must be non-negative")
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        raise ValueError(f"{name} must not be negative zero")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact built-in integer")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCoreV02BoundExecutionConfigurationError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _decode_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02BoundExecutionConfigurationError(
            "bound-execution configuration must be BOM-free LF-only UTF-8"
        )
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise MCoreV02BoundExecutionConfigurationError(
            "bound-execution configuration is not UTF-8"
        ) from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02BoundExecutionConfigurationError(
            "bound-execution configuration is not NFC-normalized"
        )

    def reject_constant(value: str) -> None:
        raise MCoreV02BoundExecutionConfigurationError(f"non-finite JSON value {value}")

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02BoundExecutionConfigurationError(
            "bound-execution configuration is not valid JSON"
        ) from exc
    if type(document) is not dict:
        raise MCoreV02BoundExecutionConfigurationError("configuration root must be an object")
    return document


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(item) for item in value)
    return value


def _typed_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) in (dict, _MAPPING_PROXY_TYPE):
        left_items = tuple(left.items())  # type: ignore[union-attr]
        right_items = tuple(right.items())  # type: ignore[union-attr]
        return len(left_items) == len(right_items) and all(
            type(left_key) is str
            and type(right_key) is str
            and left_key == right_key
            and _typed_equal(left_value, right_value)
            for (left_key, left_value), (right_key, right_value) in zip(
                left_items, right_items, strict=True
            )
        )
    if type(left) in (list, tuple):
        return len(left) == len(right) and all(  # type: ignore[arg-type]
            _typed_equal(a, b)
            for a, b in zip(left, right, strict=True)  # type: ignore[arg-type]
        )
    if type(left) is float:
        return left.hex() == right.hex()  # type: ignore[union-attr]
    if type(left) in (str, int, bool) or left is None:
        return left == right
    return False


def _exact_scalar_tree_equal(left: object, right: object) -> bool:
    """Compare an immutable scalar/tuple tree without erasing binary64 identity."""

    if type(left) is not type(right):
        return False
    if type(left) is tuple:
        return len(left) == len(right) and all(  # type: ignore[arg-type]
            _exact_scalar_tree_equal(a, b)
            for a, b in zip(left, right, strict=True)  # type: ignore[arg-type]
        )
    if type(left) is float:
        return left.hex() == right.hex()  # type: ignore[union-attr]
    if left is None or type(left) in (str, int, bool):
        return left == right
    return False


def _snapshot_frozen_json(value: object, *, name: str) -> object:
    if type(value) is _MAPPING_PROXY_TYPE:
        items = tuple(value.items())  # type: ignore[union-attr]
        result: dict[str, object] = {}
        for index, (key, item) in enumerate(items):
            if type(key) is not str:
                raise TypeError(f"{name} key[{index}] must be an exact string")
            if key in result:
                raise ValueError(f"{name} contains a duplicate key")
            result[key] = _snapshot_frozen_json(item, name=f"{name}.{key}")
        return MappingProxyType(result)
    if type(value) is tuple:
        return tuple(
            _snapshot_frozen_json(item, name=f"{name}[{index}]") for index, item in enumerate(value)
        )
    if value is None or type(value) in (str, int, bool):
        return value
    if type(value) is float:
        return _exact_float(value, name=name, nonnegative=False)
    raise TypeError(f"{name} is not deeply frozen exact JSON")


def _canonical_config_path() -> Path:
    expected = (
        Path(__file__).resolve().parents[3]
        / "configs"
        / "mechanisms"
        / ("m_core_v02_bound_execution.json")
    )
    if type(M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH) is not _PATH_TYPE:
        raise MCoreV02BoundExecutionConfigurationError("runtime config path type drifted")
    if str(M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH) != str(expected):
        raise MCoreV02BoundExecutionConfigurationError("runtime config path drifted")
    return expected


def _contains_forbidden_post_result_identity_field(value: object) -> bool:
    if type(value) is str:
        return value in _FORBIDDEN_POST_RESULT_IDENTITY_FIELDS
    if type(value) is dict:
        return any(
            key in _FORBIDDEN_POST_RESULT_IDENTITY_FIELDS
            or _contains_forbidden_post_result_identity_field(item)
            for key, item in value.items()
        )
    if type(value) is list:
        return any(_contains_forbidden_post_result_identity_field(item) for item in value)
    return False


def _validate_document(document: object) -> dict[str, Any]:
    if type(document) is not dict:
        raise MCoreV02BoundExecutionConfigurationError("configuration root must be exact dict")
    if _contains_forbidden_post_result_identity_field(document):
        raise MCoreV02BoundExecutionConfigurationError(
            "post-result receipt fields are forbidden in the pre-result identity contract"
        )
    expected_root_keys = {
        "attempt_identity",
        "capacity_event",
        "claim_boundary",
        "dependency_closure_and_runtime",
        "execution_authorized",
        "external_queue",
        "formal_execution_holds",
        "identity_binding",
        "movement_diagnostic",
        "operating_point_matrix",
        "operating_point_overlay",
        "partial_fifo_binding",
        "pre_event_pairing",
        "schema_version",
        "scientific_scope",
        "segments",
        "semantic_identity",
        "status",
        "terminal_boundary",
        "trajectory_accumulation",
    }
    if set(document) != expected_root_keys:
        raise MCoreV02BoundExecutionConfigurationError("configuration root keys drifted")
    if (
        type(document["schema_version"]) is not str
        or document["schema_version"] != "0.2.0"
        or type(document["status"]) is not str
        or document["status"] != M_CORE_V02_BOUND_EXECUTION_STATUS
        or type(document["execution_authorized"]) is not bool
        or document["execution_authorized"] is not False
    ):
        raise MCoreV02BoundExecutionConfigurationError("status or authorization drifted")
    scope = document["scientific_scope"]
    if type(scope) is not dict or scope != {
        "domain": "urban_road_traffic_network_signal_control",
        "network_meaning": "road_transportation_network_only",
        "purpose": "result_neutral_bound_queued_matched_execution_software_contract",
    }:
        raise MCoreV02BoundExecutionConfigurationError("scientific scope drifted")
    claim_boundary = document["claim_boundary"]
    if type(claim_boundary) is not dict or claim_boundary != {
        "causal_effect_claimed": False,
        "empirical_evidence_claimed": False,
        "field_control_effectiveness_claimed": False,
        "operational_safety_claimed": False,
        "publication_readiness_claimed": False,
        "research_simulation_executed": False,
    }:
        raise MCoreV02BoundExecutionConfigurationError("claim boundary drifted")
    segments = document["segments"]
    if type(segments) is not dict or not _typed_equal(
        segments,
        {
            "ANALYSIS": {"end_time": 10.0, "start_time": 2.0},
            "PRE_EVENT": {"end_time": 2.0, "start_time": 0.0},
            "boundary_rule": ("each_segment_contains_N_plus_1_absolute_model_time_boundaries"),
            "order": ["PRE_EVENT", "ANALYSIS"],
        },
    ):
        raise MCoreV02BoundExecutionConfigurationError("segment clocks or order drifted")
    pairing = document["pre_event_pairing"]
    if type(pairing) is not dict or pairing != {
        "INITIAL_STATE_PERTURBATION": PRE_EVENT_STATE_POLICY["INITIAL_STATE_PERTURBATION"],
        "MOVEMENT_CAPACITY_LOSS": PRE_EVENT_STATE_POLICY["MOVEMENT_CAPACITY_LOSS"],
    }:
        raise MCoreV02BoundExecutionConfigurationError("PRE_EVENT pairing semantics drifted")
    accumulation = document["trajectory_accumulation"]
    if type(accumulation) is not dict or not _typed_equal(
        accumulation,
        {
            "analysis_cumulative_admitted_and_discharged_initial_value": 0.0,
            "analysis_cumulative_reset_time": 2.0,
            "summation": "math_fsum_of_dt_times_each_interval_rate",
            "integrated_interval_count": "N",
            "pre_event_totals_subtracted": False,
            "terminal_dry_run_integrated": False,
            "analysis_initial_density_rule": "exact_PRE_EVENT_final_link_densities",
            "analysis_initial_external_queue_rule": (
                "exact_PRE_EVENT_final_external_queue_including_nonzero_queue"
            ),
            "only_analysis_coordinate_cumulatives_reset_at_t2": True,
            "physical_external_queue_reset_at_t2": False,
        },
    ):
        raise MCoreV02BoundExecutionConfigurationError(
            "trajectory handoff or accumulation semantics drifted"
        )
    binding = document["identity_binding"]
    if type(binding) is not dict:
        raise MCoreV02BoundExecutionConfigurationError("identity_binding must be exact dict")
    expected_binding_keys = {item for row in _DIRECT_BINDINGS for item in (row[0], row[2])}
    if set(binding) != expected_binding_keys:
        raise MCoreV02BoundExecutionConfigurationError("identity binding keys drifted")
    for path_key, relative_path, sha_key, digest in _DIRECT_BINDINGS:
        if (
            type(binding[path_key]) is not str
            or binding[path_key] != relative_path
            or type(binding[sha_key]) is not str
            or binding[sha_key] != digest
        ):
            raise MCoreV02BoundExecutionConfigurationError(
                f"identity binding for {relative_path!r} drifted"
            )
    movement = document["movement_diagnostic"]
    if type(movement) is not dict:
        raise MCoreV02BoundExecutionConfigurationError("movement_diagnostic must be exact dict")
    if tuple(tuple(row) for row in movement.get("movement_order", ())) != MOVEMENT_ORDER:
        raise MCoreV02BoundExecutionConfigurationError("movement order drifted")
    if tuple(movement.get("block_order", ())) != MOVEMENT_BLOCK_ORDER:
        raise MCoreV02BoundExecutionConfigurationError("movement block order drifted")
    if (
        type(movement.get("physical_invariant_absolute_tolerance")) is not float
        or movement["physical_invariant_absolute_tolerance"].hex()
        != MOVEMENT_PHYSICAL_INVARIANT_ATOL.hex()
        or movement.get("dormant_union_movement_index_by_topology")
        != {"MATCHED_RETURN_OFF": 2, "MATCHED_RETURN_ON": 3}
        or tuple(movement.get("dormant_movement_positive_zero_blocks", ())) != MOVEMENT_BLOCK_ORDER
    ):
        raise MCoreV02BoundExecutionConfigurationError(
            "movement physical-invariant binding drifted"
        )
    if tuple(movement.get("event_location_by_movement_index", ())) != ():
        raise MCoreV02BoundExecutionConfigurationError(
            "event-location identity belongs under capacity_event only"
        )
    demand_source = tuple(movement.get("demand_source", ()))
    if demand_source != (
        "node_A.raw_incoming_demands[0]",
        "node_A.raw_incoming_demands[1]",
        "node_B.raw_incoming_demands[0]_times_beta_0",
        "node_B.raw_incoming_demands[0]_times_beta_1",
        "node_B.raw_incoming_demands[0]_times_beta_2",
    ):
        raise MCoreV02BoundExecutionConfigurationError("movement demand sources drifted")
    if movement.get("exogenous_effective_movement_capacity_definition") != (
        "nominal_movement_capacity_times_signal_factor_times_event_factor"
    ) or tuple(movement.get("exogenous_effective_movement_capacity_excludes", ())) != (
        "demand",
        "endogenous_receiving_supply",
    ):
        raise MCoreV02BoundExecutionConfigurationError("exogenous K definition drifted")
    nominal = movement.get("nominal_capacity_by_topology")
    if type(nominal) is not dict or nominal != {
        "MATCHED_RETURN_OFF": [0.5, 0.5, 0.0, 0.25, 0.25],
        "MATCHED_RETURN_ON": [0.5, 0.5, 0.25, 0.0, 0.25],
    }:
        raise MCoreV02BoundExecutionConfigurationError("nominal movement capacities drifted")
    if tuple(movement.get("signal_factor_source", ())) != (
        "unity",
        "unity",
        "projected_union_grant_0",
        "projected_union_grant_1",
        "projected_union_grant_2",
    ) or tuple(movement.get("event_factor_source", ())) != (
        "event_factor_for_UPSTREAM",
        "exact_unity_no_direct_event",
        "event_factor_for_FEEDBACK_RETURN",
        "event_factor_for_MATCHED_BYPASS",
        "event_factor_for_PRIMARY_EXIT",
    ):
        raise MCoreV02BoundExecutionConfigurationError("movement factor sources drifted")
    if tuple(movement.get("realized_flow_source", ())) != (
        "node_A_incoming_flow_0",
        "node_A_incoming_flow_1",
        "node_B_movement_flow_0_0",
        "node_B_movement_flow_0_1",
        "node_B_movement_flow_0_2",
    ):
        raise MCoreV02BoundExecutionConfigurationError("realized flow sources drifted")
    event = document["capacity_event"]
    if type(event) is not dict or not _typed_equal(
        event,
        {
            "event_factor_definition": "one_minus_capacity_loss",
            "event_location_by_movement_index": list(EVENT_LOCATION_BY_MOVEMENT_INDEX),
            "event_onset": 2.0,
            "event_onset_semantics": "right_continuous",
            "loss_schedule": {
                "ABRUPT": {
                    "at_or_after_4": "0",
                    "from_2_inclusive_to_4_exclusive": "epsilon",
                },
                "LONG_LINEAR": {
                    "at_or_after_8": "0",
                    "from_2_inclusive_to_4_exclusive": "epsilon",
                    "from_4_inclusive_to_8_exclusive": ("epsilon_times_(8_minus_t)_over_4"),
                },
                "SHORT_LINEAR": {
                    "at_or_after_5": "0",
                    "from_2_inclusive_to_4_exclusive": "epsilon",
                    "from_4_inclusive_to_5_exclusive": "epsilon_times_(5_minus_t)",
                },
            },
            "no_event_loss": 0.0,
        },
    ):
        raise MCoreV02BoundExecutionConfigurationError("event-to-movement mapping drifted")
    queue = document["external_queue"]
    if type(queue) is not dict or not _typed_equal(
        queue,
        {
            "class_order": list(VEHICLE_CLASS_ORDER),
            "initial_queue": 0.0,
            "source_order": list(SOURCE_ORDER),
            "step_start_available_rate": "Q_n_over_dt_plus_arrival_n",
            "update": "Q_n_plus_1_equals_Q_n_plus_dt_times_arrival_n_minus_admitted_n",
        },
    ):
        raise MCoreV02BoundExecutionConfigurationError("vehicle-class identity drifted")
    partial = document["partial_fifo_binding"]
    if (
        type(partial) is not dict
        or tuple(partial.get("executable_tensor_shape", ())) != (1, 3, 3, 2)
        or partial.get("active_tensor_allowed_in_executable_node") is not False
        or partial.get("same_structure_off_on_full_union_tensor_bitwise_identical") is not True
    ):
        raise MCoreV02BoundExecutionConfigurationError("partial-FIFO binding drifted")
    terminal = document["terminal_boundary"]
    if type(terminal) is not dict or terminal.get("allowed_segment") != "ANALYSIS":
        raise MCoreV02BoundExecutionConfigurationError("terminal segment scope drifted")
    if (
        terminal.get("flow_operation") != "compute_flows_only"
        or terminal.get("boundary_index") != "N"
        or terminal.get("model_time") != "segment_end_time"
        or tuple(terminal.get("required_inputs", ()))
        != ("final_density", "final_external_queue", "terminal_arrival_rate")
        or terminal.get("source_available_rate")
        != "final_external_queue_over_dt_plus_terminal_arrival_rate"
        or terminal.get("density_state_advance") is not False
        or terminal.get("external_queue_advance") is not False
        or terminal.get("cumulative_ledgers_advance") is not False
        or terminal.get("terminal_flux_integrated_into_interval_totals") is not False
    ):
        raise MCoreV02BoundExecutionConfigurationError("terminal dry-run semantics drifted")
    attempt = document["attempt_identity"]
    expected_roster_fields = (
        "implementation_id",
        "source_snapshot_id",
        "source_archive_sha256",
        "host_role",
        "runtime_stack_id",
        "thread_environment_id",
        "shard_id",
        "scheduled_repeat_id",
        "attempt_id",
        "admission_receipt_sha256",
    )
    if (
        type(attempt) is not dict
        or attempt.get("allowed_execution_scope") != SOFTWARE_VERIFICATION_FIXTURE
        or attempt.get("formal_research_execution_allowed") is not False
        or attempt.get("identity_phase") != PRE_RESULT_IDENTITY_PHASE
        or attempt.get("host_identity_receipt_phase") != "PRE_ADMISSION"
        or tuple(attempt.get("roster_unbound_fields_fully_bound", ())) != expected_roster_fields
        or tuple(attempt.get("attempt_digest_includes", ())) != PRE_RESULT_ATTEMPT_DIGEST_FIELDS
    ):
        raise MCoreV02BoundExecutionConfigurationError("attempt identity semantics drifted")
    if (
        attempt.get("receiver_write_policy") != "EXCLUSIVE_CREATE_NO_OVERWRITE"
        or attempt.get("result_artifact_digest_excluded_until_an_outcome_exists") is not True
        or attempt.get("runtime_repeats_are_scientific_samples") is not False
        or attempt.get("result_digest_layers")
        != {
            "attempt_artifact_sha256": ("semantic_plus_attempt_plus_scientific_result_binding"),
            "scientific_result_payload_sha256": (
                "semantic_plus_ordered_numerical_result_excluding_attempt"
            ),
            "semantic_sha256": "scientific_execution_inputs_excluding_attempt_and_result",
        }
    ):
        raise MCoreV02BoundExecutionConfigurationError("three-layer result identity drifted")
    holds = document["formal_execution_holds"]
    if type(holds) is not dict or holds != {
        "cross_runtime_equivalence_threshold": "UNFROZEN_EXECUTION_HELD",
        "g3_reference_support": "CLOSED_WITH_16_ADDITIONAL_ZERO_REFERENCE_SUPPORT_ROWS",
        "legacy_execution_rows_allowed": False,
        "operating_point_matrix": "CLOSED_26757_SEMANTIC_EXECUTIONS_U100_ANALYTIC_ONLY",
        "result_receiver": "EXCLUSIVE_CREATE_NO_OVERWRITE_REQUIRED",
        "shard_assignment_and_attempt_receipts": "REQUIRED_BEFORE_FORMAL_EXECUTION",
        "formal_execution_authorized": False,
    }:
        raise MCoreV02BoundExecutionConfigurationError("formal execution holds drifted")
    dependency = document["dependency_closure_and_runtime"]
    if type(dependency) is not dict or dependency != {
        "declared_source_sha256_scope": "DIRECT_SOURCES_ONLY_NOT_A_COMPLETE_DEPENDENCY_CLOSURE",
        (
            "complete_source_archive_and_dependency_closure_manifest_sha256_required_"
            "in_attempt_identity"
        ): True,
        "same_semantic_identity_across_hosts_and_runtimes_required": True,
        "different_host_or_runtime_requires_distinct_attempt_identity": True,
        "host_or_runtime_attempts_are_scientific_repeats": False,
        "cross_runtime_equivalence_threshold_status": "UNFROZEN_EXECUTION_HELD",
    }:
        raise MCoreV02BoundExecutionConfigurationError("dependency/runtime semantics drifted")
    operating = document["operating_point_overlay"]
    if type(operating) is not dict or operating != {
        "critical_boundary_U_ON_1_000_BOUNDARY_allowed_in_strict_subcritical_research_path": False,
        "must_remain_identical": [
            "network_topology",
            "base_state_vectors",
            "sink_supplies",
            "fundamental_diagram",
            "turning_ratios",
            "nominal_capacities",
            "signal_plan",
            "partial_fifo_union_tensor",
        ],
        "off_on_source_arrival_must_be_exactly_equal": True,
        "only_mutable_scientific_input": "common_SOURCE_arrival_rate_on_every_interval",
        "epsilon_static_star_scope": (
            "ON_ACTIVE_BRANCH_OR_PRIMARY_EXIT_ANALYTIC_PRE_EVENT_SERVICE_ONLY_NOT_A_"
            "GENERIC_CAPACITY_OR_CASCADE_THRESHOLD"
        ),
        "other_topology_or_event_location_threshold_policy": (
            "DERIVE_FROM_LOCAL_D_AND_K_OR_NOT_APPLICABLE"
        ),
        "formal_operating_point_expansion_status": (
            "FROZEN_U60_U80_U90_INPUT_MATRIX_EXECUTION_HELD_NO_RESULT_BASED_SELECTION"
        ),
    }:
        raise MCoreV02BoundExecutionConfigurationError("operating-point overlay drifted")
    operating_matrix = document["operating_point_matrix"]
    if type(operating_matrix) is not dict or operating_matrix != {
        "analytic_boundary_excluded_operating_point_id": "U_ON_1_000_BOUNDARY",
        "canonical_matched_roster_execution_count": CANONICAL_MATCHED_ROSTER_EXECUTION_COUNT,
        "execution_authorized": False,
        "expansion_order": (
            "roster_execution_order_then_restriction_structure_order_then_operating_point_order"
        ),
        "g3_reference_support_expanded_count": G3_REFERENCE_SUPPORT_EXPANDED_COUNT,
        "g3_reference_support_roster_count": G3_REFERENCE_SUPPORT_ROSTER_COUNT,
        "legacy_execution_count_excluded": LEGACY_EXECUTION_COUNT_EXCLUDED,
        "matched_partial_fifo_execution_count": MATCHED_PARTIAL_FIFO_EXECUTION_COUNT,
        "measurement_scheduled_semantic_execution_count": (
            MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
        ),
        "measurement_scheduled_semantic_execution_count_per_operating_point": (
            MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT_PER_OPERATING_POINT
        ),
        "operating_point_expanded_execution_count": OPERATING_POINT_EXPANDED_EXECUTION_COUNT,
        "primary_operating_point_measurement_scheduled_semantic_execution_count": (
            PRIMARY_OPERATING_POINT_MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
        ),
        "primary_operating_point_semantic_execution_count": (
            PRIMARY_OPERATING_POINT_SEMANTIC_EXECUTION_COUNT
        ),
        "primary_operating_point_id": PRIMARY_OPERATING_POINT_ID,
        "reference_support_excluded_from_measurement_and_pooling": True,
        "reference_support_only_semantic_execution_count": (
            REFERENCE_SUPPORT_ONLY_SEMANTIC_EXECUTION_COUNT
        ),
        "restriction_structure_order": list(partial_fifo_contract.RESTRICTION_STRUCTURE_IDS),
        "status": "FROZEN_RESULT_NEUTRAL_OPERATING_POINT_EXECUTION_MATRIX_EXECUTION_HELD",
        "strict_subcritical_operating_point_order": list(STRICT_SUBCRITICAL_OPERATING_POINT_ORDER),
        "supporting_operating_point_semantic_execution_count": (
            SUPPORTING_OPERATING_POINT_SEMANTIC_EXECUTION_COUNT
        ),
        "supporting_operating_points_measurement_scheduled_semantic_execution_count": (
            SUPPORTING_OPERATING_POINTS_MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
        ),
        "supporting_operating_point_ids": list(SUPPORTING_OPERATING_POINT_IDS),
        "execution_semantics_are_scientific_samples": False,
        "runtime_attempts_are_scientific_samples": False,
    }:
        raise MCoreV02BoundExecutionConfigurationError("operating-point matrix drifted")
    semantic = document["semantic_identity"]
    if (
        type(semantic) is not dict
        or tuple(semantic.get("excluded", ()))
        != (
            "execution_scope",
            "implementation_id",
            "source_snapshot_id",
            "attempt_id",
            "source_archive_sha256",
            "host_role",
            "runtime_stack_id",
            "runtime_stack_sha256",
            "dependency_closure_manifest_sha256",
            "host_identity_receipt_sha256",
            "admission_receipt_sha256",
            "thread_environment_id",
            "shard_id",
            "scheduled_repeat_id",
            "results",
            "errors",
        )
        or tuple(semantic.get("included", ()))
        != (
            "bound_contract_sha256",
            "declared_direct_upstream_configuration_and_physics_source_sha256",
            "topology_id",
            "solver_grid_id",
            "perturbation_family",
            "base_state_id",
            "direction_id",
            "epsilon",
            "applied_capacity_event_epsilon",
            "event_location_id",
            "recovery_id",
            "event_context_id",
            "restriction_structure_id",
            "operating_point_id",
            "roster_execution_unit_id",
            "roster_parent_pair_id",
            "roster_canonical_scenario_id",
            "roster_row_content_sha256",
            "raw_pair_member_role",
            "logical_measurement_anchor_eligible",
            "scientific_execution_id",
            "pre_event_signal_plan_sha256",
            "analysis_signal_plan_sha256",
            "pre_event_union_controller_sha256",
            "analysis_union_controller_sha256",
            "source_arrival_label",
            "source_arrival_milli",
            "source_arrival_binary64_hex",
            "pre_event_arrival_interval_array_sha256",
            "analysis_arrival_interval_array_sha256",
            "initial_state_content_sha256",
        )
    ):
        raise MCoreV02BoundExecutionConfigurationError("semantic identity declaration drifted")
    return document


def _validate_runtime_identities() -> None:
    if (
        type(M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256) is not str
        or M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256 != _EXPECTED_CONFIG_SHA256
    ):
        raise MCoreV02BoundExecutionConfigurationError("bound config digest runtime drifted")
    if type(M_CORE_V02_BOUND_EXECUTION_STATUS) is not str or (
        M_CORE_V02_BOUND_EXECUTION_STATUS
        != "RESULT_NEUTRAL_BOUND_QUEUED_MATCHED_EXECUTION_CONTRACT_EXECUTION_HELD"
    ):
        raise MCoreV02BoundExecutionConfigurationError("bound status runtime drifted")
    canonical_root = Path(__file__).resolve().parents[3]
    if type(PROJECT_ROOT) is not _PATH_TYPE or str(PROJECT_ROOT) != str(canonical_root):
        raise MCoreV02BoundExecutionConfigurationError("project-root runtime identity drifted")
    for module, name, expected in _EXPECTED_MODULE_IDENTITIES:
        observed = getattr(module, name, None)
        if type(observed) is not str or observed != expected:
            raise MCoreV02BoundExecutionConfigurationError(
                f"upstream runtime identity {module.__name__}.{name} drifted"
            )
    if output_coordinates.LINK_ORDER != LINK_ORDER:
        raise MCoreV02BoundExecutionConfigurationError("output link order runtime drifted")
    if output_coordinates.MOVEMENT_ORDER != MOVEMENT_ORDER:
        raise MCoreV02BoundExecutionConfigurationError("output movement order runtime drifted")
    if output_coordinates.MOVEMENT_BLOCK_ORDER != MOVEMENT_BLOCK_ORDER:
        raise MCoreV02BoundExecutionConfigurationError("output block order runtime drifted")
    if output_coordinates.VEHICLE_CLASS_ORDER != VEHICLE_CLASS_ORDER:
        raise MCoreV02BoundExecutionConfigurationError("vehicle class runtime drifted")
    if (
        type(output_coordinates.PHYSICAL_INVARIANT_ATOL) is not float
        or output_coordinates.PHYSICAL_INVARIANT_ATOL.hex()
        != MOVEMENT_PHYSICAL_INVARIANT_ATOL.hex()
    ):
        raise MCoreV02BoundExecutionConfigurationError(
            "output physical-invariant tolerance runtime drifted"
        )
    if signal_execution.SEGMENT_ORDER != ("PRE_EVENT", "ANALYSIS"):
        raise MCoreV02BoundExecutionConfigurationError("signal segment order runtime drifted")
    if signal_execution.EVENT_ONSET != 2.0 or (
        signal_execution.EVENT_ONSET_RIGHT_CONTINUOUS is not True
    ):
        raise MCoreV02BoundExecutionConfigurationError("event onset runtime drifted")
    if partial_fifo_contract.OUTGOING_LINK_ORDER != (
        "FEEDBACK_RETURN",
        "MATCHED_BYPASS",
        "PRIMARY_EXIT",
    ):
        raise MCoreV02BoundExecutionConfigurationError("partial-FIFO output order drifted")
    if partial_fifo_contract.RESTRICTION_STRUCTURE_IDS != (
        "PF0_CROSS_FIFO_NONE",
        "PF1_NESTED_TWO_STRIP",
        "PF2_ACTIVE_PAIR_FULL_FIFO",
    ):
        raise MCoreV02BoundExecutionConfigurationError(
            "partial-FIFO restriction structure order drifted"
        )
    if (
        operating_points.OPERATING_POINT_IDS
        != (*STRICT_SUBCRITICAL_OPERATING_POINT_ORDER, "U_ON_1_000_BOUNDARY")
        or operating_points.PRIMARY_OPERATING_POINT_ID != PRIMARY_OPERATING_POINT_ID
    ):
        raise MCoreV02BoundExecutionConfigurationError(
            "operating-point order or primary identity runtime drifted"
        )
    if base_states.LINK_ORDER != LINK_ORDER or operating_points.LINK_ORDER != LINK_ORDER:
        raise MCoreV02BoundExecutionConfigurationError("upstream link order runtime drifted")
    if (
        queued_network.run_queued_synchronous_network is not _EXPECTED_QUEUED_RUNNER
        or queued_network.run_queued_synchronous_network.__name__
        != "run_queued_synchronous_network"
        or SynchronousNetworkCTM.compute_flows is not _EXPECTED_COMPUTE_FLOWS
    ):
        raise MCoreV02BoundExecutionConfigurationError("queued runner runtime identity drifted")


def _validate_direct_files(document: Mapping[str, Any]) -> Mapping[str, str]:
    binding = document["identity_binding"]
    if type(binding) is not _MAPPING_PROXY_TYPE:
        raise MCoreV02BoundExecutionConfigurationError(
            "frozen identity_binding must be exact mappingproxy"
        )
    digests: dict[str, str] = {}
    for path_key, relative_path, sha_key, expected_digest in _DIRECT_BINDINGS:
        if binding[path_key] != relative_path or binding[sha_key] != expected_digest:
            raise MCoreV02BoundExecutionConfigurationError("frozen direct binding drifted")
        path = Path(__file__).resolve().parents[3].joinpath(*relative_path.split("/"))
        if path.resolve() != path or not path.is_file():
            raise MCoreV02BoundExecutionConfigurationError(
                f"bound direct file path {relative_path!r} is unavailable or non-canonical"
            )
        observed = _sha256(path.read_bytes())
        if observed != expected_digest:
            raise MCoreV02BoundExecutionConfigurationError(
                f"bound direct file {relative_path!r} byte identity drifted"
            )
        digests[relative_path] = observed
    return MappingProxyType(digests)


@dataclass(frozen=True, slots=True)
class MCoreV02BoundExecutionContract:
    path: Path
    sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
        canonical = _canonical_config_path()
        if type(self.path) is not _PATH_TYPE or str(self.path) != str(canonical):
            raise MCoreV02BoundExecutionConfigurationError(
                "contract path must be the exact canonical path"
            )
        digest = _hex64(self.sha256, name="contract.sha256")
        raw = canonical.read_bytes()
        if _sha256(raw) != digest or digest != _EXPECTED_CONFIG_SHA256:
            raise MCoreV02BoundExecutionConfigurationError(
                "contract path, bytes, digest and declared identity disagree"
            )
        decoded = _validate_document(_decode_json(raw))
        expected = _deep_freeze(decoded)
        observed = _snapshot_frozen_json(self.document, name="contract.document")
        if not _typed_equal(observed, expected):
            raise MCoreV02BoundExecutionConfigurationError(
                "contract document is not the typed byte-derived frozen JSON tree"
            )
        object.__setattr__(self, "path", canonical)
        object.__setattr__(self, "sha256", digest)
        object.__setattr__(self, "document", expected)


def load_m_core_v02_bound_execution_contract(
    path: Path = M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH,
) -> MCoreV02BoundExecutionContract:
    """Load only the canonical bound-execution configuration path."""

    _validate_runtime_identities()
    canonical = _canonical_config_path()
    if type(path) is not _PATH_TYPE or str(path) != str(canonical):
        raise MCoreV02BoundExecutionConfigurationError(
            "only the exact canonical bound-execution config path is accepted"
        )
    raw = canonical.read_bytes()
    digest = _sha256(raw)
    if digest != _EXPECTED_CONFIG_SHA256:
        raise MCoreV02BoundExecutionConfigurationError("bound config byte identity drifted")
    document = _validate_document(_decode_json(raw))
    frozen = _deep_freeze(document)
    if type(frozen) is not _MAPPING_PROXY_TYPE:
        raise AssertionError("configuration deep freeze failed")
    contract = MCoreV02BoundExecutionContract(canonical, digest, frozen)
    _validate_direct_files(contract.document)
    return contract


def validate_m_core_v02_bound_execution_contract(contract: object) -> None:
    if type(contract) is not MCoreV02BoundExecutionContract:
        raise TypeError("contract must be an exact MCoreV02BoundExecutionContract")
    MCoreV02BoundExecutionContract.__post_init__(contract)
    _validate_runtime_identities()
    _validate_direct_files(contract.document)


def capacity_loss_at(
    model_time: float,
    *,
    epsilon: float,
    recovery_id: str,
    event_location_id: str,
) -> float:
    """Return the frozen right-continuous fractional capacity loss."""

    time = _exact_float(model_time, name="model_time", nonnegative=False)
    dose = _exact_float(epsilon, name="epsilon")
    recovery = _identifier(recovery_id, name="recovery_id")
    location = _identifier(event_location_id, name="event_location_id")
    if dose > 1.0:
        raise ValueError("epsilon must lie in [0, 1]")
    if location == "NO_EVENT":
        if dose != 0.0 or recovery != "NO_EVENT":
            raise ValueError("NO_EVENT requires zero epsilon and NO_EVENT recovery")
        return 0.0
    if location not in {item for item in EVENT_LOCATION_BY_MOVEMENT_INDEX if item is not None}:
        raise ValueError("unknown capacity event location")
    if recovery not in RECOVERY_IDS:
        raise ValueError("unknown recovery_id")
    if time < 2.0:
        return 0.0
    if time < 4.0:
        return dose
    if recovery == "ABRUPT":
        return 0.0
    if recovery == "SHORT_LINEAR":
        return dose * (5.0 - time) if time < 5.0 else 0.0
    return dose * (8.0 - time) / 4.0 if time < 8.0 else 0.0


def event_factors_at(
    model_time: float,
    *,
    epsilon: float,
    recovery_id: str,
    event_location_id: str,
) -> tuple[float, float, float, float, float]:
    """Map one event loss to the exact five-movement axis."""

    loss = capacity_loss_at(
        model_time,
        epsilon=epsilon,
        recovery_id=recovery_id,
        event_location_id=event_location_id,
    )
    factors = tuple(
        1.0 - loss if location == event_location_id else 1.0
        for location in EVENT_LOCATION_BY_MOVEMENT_INDEX
    )
    if any(type(value) is not float or value < 0.0 or value > 1.0 for value in factors):
        raise AssertionError("event factor construction left [0, 1]")
    return factors  # type: ignore[return-value]


def _readonly(values: object, *, name: str, ndim: int) -> NDArray[np.float64]:
    if type(values) is not np.ndarray or values.dtype != np.dtype(np.float64):
        raise TypeError(f"{name} must be an exact float64 ndarray")
    if values.ndim != ndim or not np.all(np.isfinite(values)):
        raise ValueError(f"{name} has invalid rank or non-finite values")
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    return np.frombuffer(contiguous.tobytes(order="C"), dtype=np.float64).reshape(contiguous.shape)


def _has_bytes_backing(values: NDArray[np.float64]) -> bool:
    base: object = values
    seen: set[int] = set()
    while type(base) is np.ndarray:
        if id(base) in seen:
            return False
        seen.add(id(base))
        base = base.base
    return type(base) is bytes


def _evidence_array(values: object, *, name: str, ndim: int) -> NDArray[np.float64]:
    if (
        type(values) is not np.ndarray
        or values.dtype != np.dtype(np.float64)
        or values.ndim != ndim
        or values.flags.writeable
        or not values.flags.c_contiguous
        or not _has_bytes_backing(values)
        or not np.all(np.isfinite(values))
    ):
        raise TypeError(f"{name} must be immutable bytes-backed C-contiguous float64 evidence")
    if np.any((values == 0.0) & np.signbit(values)):
        raise ValueError(f"{name} must use exact positive zero (canonical), not negative zero")
    return values


def _array_sha256(values: NDArray[np.float64]) -> str:
    return _sha256(
        _canonical_bytes(
            {
                "dtype": "float64",
                "shape": list(values.shape),
                "values_hex": [float(value).hex() for value in values.flat],
            }
        )
    )


def _freeze_density_mapping(
    values: object,
    *,
    name: str,
    cells_per_link: int,
    require_evidence: bool,
) -> Mapping[str, NDArray[np.float64]]:
    if type(values) not in _EXACT_MAPPING_TYPES:
        raise TypeError(f"{name} must be an exact dict or mappingproxy")
    keys = tuple(values.keys())  # type: ignore[union-attr]
    if any(type(key) is not str for key in keys) or keys != LINK_ORDER:
        raise ValueError(f"{name} keys and order must equal LINK_ORDER")
    result: dict[str, NDArray[np.float64]] = {}
    for link_id in LINK_ORDER:
        value = values[link_id]  # type: ignore[index]
        array = (
            _evidence_array(value, name=f"{name}[{link_id}]", ndim=1)
            if require_evidence
            else _readonly(value, name=f"{name}[{link_id}]", ndim=1)
        )
        if array.shape != (cells_per_link,) or np.any(array < 0.0) or np.any(array > 1.0):
            raise ValueError(f"{name}[{link_id}] shape or density range drifted")
        result[link_id] = _readonly(np.asarray(array), name=f"{name}[{link_id}]", ndim=1)
    return MappingProxyType(result)


def _density_sha256(values: Mapping[str, NDArray[np.float64]]) -> str:
    return _sha256(
        _canonical_bytes(
            {
                "link_order": list(LINK_ORDER),
                "densities_hex": {
                    link_id: [float(value).hex() for value in values[link_id]]
                    for link_id in LINK_ORDER
                },
            }
        )
    )


@dataclass(frozen=True, slots=True)
class MCoreV02ExecutionSemanticIdentity:
    contract_sha256: str
    direct_upstream_sha256: Mapping[str, str]
    topology_id: str
    solver_grid_id: str
    perturbation_family: str
    base_state_id: str
    direction_id: str
    epsilon_label: str
    epsilon_milli: int
    epsilon: float
    applied_capacity_event_epsilon: float
    event_location_id: str
    recovery_id: str
    event_context_id: str
    restriction_structure_id: str
    operating_point_id: str
    roster_execution_unit_id: str
    roster_parent_pair_id: str
    roster_canonical_scenario_id: str
    roster_row_content_sha256: str
    raw_pair_member_role: str
    logical_measurement_anchor_eligible: bool
    scientific_execution_id: str
    pre_event_signal_plan_sha256: str
    analysis_signal_plan_sha256: str
    pre_event_union_controller_sha256: str
    analysis_union_controller_sha256: str
    source_arrival_label: str
    source_arrival_milli: int
    source_arrival_binary64_hex: str
    pre_event_arrival_interval_array_sha256: str
    analysis_arrival_interval_array_sha256: str
    initial_state_content_sha256: str
    content_sha256: str

    def __post_init__(self) -> None:
        _hex64(self.contract_sha256, name="semantic.contract_sha256")
        if self.contract_sha256 != _EXPECTED_CONFIG_SHA256:
            raise ValueError("semantic contract SHA drifted")
        if type(self.direct_upstream_sha256) not in _EXACT_MAPPING_TYPES:
            raise TypeError("direct_upstream_sha256 must be exact dict or mappingproxy")
        items = tuple(self.direct_upstream_sha256.items())
        expected_paths = tuple(row[1] for row in _DIRECT_BINDINGS)
        if tuple(key for key, _value in items) != expected_paths:
            raise ValueError("direct upstream path order or identity drifted")
        frozen_digests: dict[str, str] = {}
        expected_digest_by_path = {row[1]: row[3] for row in _DIRECT_BINDINGS}
        for index, (path, digest) in enumerate(items):
            _identifier(path, name=f"direct_upstream_sha256 key[{index}]")
            parsed_digest = _hex64(digest, name=f"direct_upstream_sha256[{path}]")
            if parsed_digest != expected_digest_by_path[path]:
                raise ValueError(f"direct upstream digest for {path!r} drifted")
            frozen_digests[path] = parsed_digest
        topology = _identifier(self.topology_id, name="semantic.topology_id")
        if topology not in TOPOLOGY_ORDER:
            raise ValueError("unknown topology_id")
        grid = _identifier(self.solver_grid_id, name="semantic.solver_grid_id")
        if grid not in signal_execution.GRID_ORDER:
            raise ValueError("unknown solver_grid_id")
        family = _identifier(self.perturbation_family, name="semantic.perturbation_family")
        if family not in PERTURBATION_FAMILIES:
            raise ValueError("unknown perturbation_family")
        base_id = _identifier(self.base_state_id, name="semantic.base_state_id")
        if base_id not in base_states.BASE_STATE_IDS:
            raise ValueError("unknown base_state_id")
        _identifier(self.direction_id, name="semantic.direction_id")
        label = _identifier(self.epsilon_label, name="semantic.epsilon_label")
        milli = _exact_int(self.epsilon_milli, name="semantic.epsilon_milli")
        epsilon = _exact_float(self.epsilon, name="semantic.epsilon")
        if label != f"{milli / 1000.0:.3f}" or epsilon.hex() != (milli / 1000.0).hex():
            raise ValueError("epsilon label, milli companion and binary64 value disagree")
        applied = _exact_float(
            self.applied_capacity_event_epsilon,
            name="semantic.applied_capacity_event_epsilon",
        )
        if applied > 1.0:
            raise ValueError("applied capacity epsilon must lie in [0, 1]")
        for field_name in (
            "event_location_id",
            "recovery_id",
            "event_context_id",
            "restriction_structure_id",
            "operating_point_id",
            "roster_execution_unit_id",
            "roster_parent_pair_id",
            "roster_canonical_scenario_id",
            "raw_pair_member_role",
            "scientific_execution_id",
            "source_arrival_label",
            "source_arrival_binary64_hex",
        ):
            _identifier(getattr(self, field_name), name=f"semantic.{field_name}")
        if self.raw_pair_member_role not in RAW_PAIR_MEMBER_ROLES[:2]:
            raise ValueError("bound semantic raw-pair role must be reference-capable")
        if type(self.logical_measurement_anchor_eligible) is not bool:
            raise TypeError("logical_measurement_anchor_eligible must be exact bool")
        for field_name in (
            "roster_row_content_sha256",
            "pre_event_signal_plan_sha256",
            "analysis_signal_plan_sha256",
            "pre_event_union_controller_sha256",
            "analysis_union_controller_sha256",
            "pre_event_arrival_interval_array_sha256",
            "analysis_arrival_interval_array_sha256",
            "initial_state_content_sha256",
            "content_sha256",
        ):
            _hex64(getattr(self, field_name), name=f"semantic.{field_name}")
        arrival_milli = _exact_int(self.source_arrival_milli, name="source_arrival_milli")
        expected_arrival = arrival_milli / 1000.0
        if (
            self.source_arrival_label != f"{expected_arrival:.3f}"
            or self.source_arrival_binary64_hex != expected_arrival.hex()
        ):
            raise ValueError("source arrival label, milli and binary64 hex disagree")
        frozen = MappingProxyType(frozen_digests)
        object.__setattr__(self, "direct_upstream_sha256", frozen)
        if self.content_sha256 != _semantic_digest(self):
            raise ValueError("semantic content SHA disagrees with bound inputs")


def _semantic_payload(identity: MCoreV02ExecutionSemanticIdentity) -> dict[str, object]:
    return {
        "contract_sha256": identity.contract_sha256,
        "direct_upstream_sha256": dict(identity.direct_upstream_sha256),
        "topology_id": identity.topology_id,
        "solver_grid_id": identity.solver_grid_id,
        "perturbation_family": identity.perturbation_family,
        "base_state_id": identity.base_state_id,
        "direction_id": identity.direction_id,
        "epsilon_label": identity.epsilon_label,
        "epsilon_milli": identity.epsilon_milli,
        "epsilon_binary64_hex": identity.epsilon.hex(),
        "applied_capacity_event_epsilon_binary64_hex": (
            identity.applied_capacity_event_epsilon.hex()
        ),
        "event_location_id": identity.event_location_id,
        "recovery_id": identity.recovery_id,
        "event_context_id": identity.event_context_id,
        "restriction_structure_id": identity.restriction_structure_id,
        "operating_point_id": identity.operating_point_id,
        "roster_execution_unit_id": identity.roster_execution_unit_id,
        "roster_parent_pair_id": identity.roster_parent_pair_id,
        "roster_canonical_scenario_id": identity.roster_canonical_scenario_id,
        "roster_row_content_sha256": identity.roster_row_content_sha256,
        "raw_pair_member_role": identity.raw_pair_member_role,
        "logical_measurement_anchor_eligible": identity.logical_measurement_anchor_eligible,
        "scientific_execution_id": identity.scientific_execution_id,
        "pre_event_signal_plan_sha256": identity.pre_event_signal_plan_sha256,
        "analysis_signal_plan_sha256": identity.analysis_signal_plan_sha256,
        "pre_event_union_controller_sha256": identity.pre_event_union_controller_sha256,
        "analysis_union_controller_sha256": identity.analysis_union_controller_sha256,
        "source_arrival_label": identity.source_arrival_label,
        "source_arrival_milli": identity.source_arrival_milli,
        "source_arrival_binary64_hex": identity.source_arrival_binary64_hex,
        "pre_event_arrival_interval_array_sha256": (
            identity.pre_event_arrival_interval_array_sha256
        ),
        "analysis_arrival_interval_array_sha256": (identity.analysis_arrival_interval_array_sha256),
        "initial_state_content_sha256": identity.initial_state_content_sha256,
    }


def _semantic_digest(identity: MCoreV02ExecutionSemanticIdentity) -> str:
    return _sha256(_canonical_bytes(_semantic_payload(identity)))


@dataclass(frozen=True, slots=True)
class ExecutionAttemptIdentity:
    """Pre-result execution-context identity; no completion evidence is admitted."""

    identity_phase: ClassVar[str] = PRE_RESULT_IDENTITY_PHASE
    execution_scope: str
    semantic_sha256: str
    implementation_id: str
    source_snapshot_id: str
    source_archive_sha256: str
    host_role: str
    runtime_stack_id: str
    runtime_stack_sha256: str
    dependency_closure_manifest_sha256: str
    host_identity_receipt_sha256: str
    admission_receipt_sha256: str
    thread_environment_id: str
    shard_id: str
    scheduled_repeat_id: str
    attempt_id: str
    content_sha256: str

    def __post_init__(self) -> None:
        if type(self).identity_phase != PRE_RESULT_IDENTITY_PHASE:
            raise TypeError("attempt identity phase must remain PRE_RESULT")
        if tuple(field.name for field in dataclass_fields(type(self))) != (
            *PRE_RESULT_ATTEMPT_DIGEST_FIELDS,
            "content_sha256",
        ):
            raise TypeError("attempt identity admits a field outside the pre-result schema")
        scope = _identifier(self.execution_scope, name="attempt.execution_scope")
        if scope != SOFTWARE_VERIFICATION_FIXTURE:
            raise MCoreV02FormalExecutionHeld(
                "formal research execution remains held; only the software fixture scope exists"
            )
        _hex64(self.semantic_sha256, name="attempt.semantic_sha256")
        for field_name in (
            "implementation_id",
            "source_snapshot_id",
            "host_role",
            "runtime_stack_id",
            "thread_environment_id",
            "shard_id",
            "scheduled_repeat_id",
            "attempt_id",
        ):
            _identifier(getattr(self, field_name), name=f"attempt.{field_name}")
        _hex64(self.source_archive_sha256, name="attempt.source_archive_sha256")
        _hex64(self.runtime_stack_sha256, name="attempt.runtime_stack_sha256")
        _hex64(
            self.dependency_closure_manifest_sha256,
            name="attempt.dependency_closure_manifest_sha256",
        )
        _hex64(self.host_identity_receipt_sha256, name="attempt.host_identity_receipt_sha256")
        _hex64(self.admission_receipt_sha256, name="attempt.admission_receipt_sha256")
        _hex64(self.content_sha256, name="attempt.content_sha256")
        if self.content_sha256 != _attempt_digest(self):
            raise ValueError("attempt content SHA disagrees with attempt identity")


def _attempt_payload(identity: ExecutionAttemptIdentity) -> dict[str, str]:
    payload = {
        "execution_scope": identity.execution_scope,
        "semantic_sha256": identity.semantic_sha256,
        "implementation_id": identity.implementation_id,
        "source_snapshot_id": identity.source_snapshot_id,
        "source_archive_sha256": identity.source_archive_sha256,
        "host_role": identity.host_role,
        "runtime_stack_id": identity.runtime_stack_id,
        "runtime_stack_sha256": identity.runtime_stack_sha256,
        "dependency_closure_manifest_sha256": identity.dependency_closure_manifest_sha256,
        "host_identity_receipt_sha256": identity.host_identity_receipt_sha256,
        "admission_receipt_sha256": identity.admission_receipt_sha256,
        "thread_environment_id": identity.thread_environment_id,
        "shard_id": identity.shard_id,
        "scheduled_repeat_id": identity.scheduled_repeat_id,
        "attempt_id": identity.attempt_id,
    }
    if tuple(payload) != PRE_RESULT_ATTEMPT_DIGEST_FIELDS:
        raise TypeError("attempt payload admits a field outside the pre-result schema")
    return payload


def _attempt_digest(identity: ExecutionAttemptIdentity) -> str:
    return _sha256(_canonical_bytes(_attempt_payload(identity)))


def _attempt_digest_from_fields(fields: Mapping[str, str]) -> str:
    return _sha256(_canonical_bytes(dict(fields)))


def construct_m_core_v02_software_verification_attempt_identity(
    semantic_identity: MCoreV02ExecutionSemanticIdentity,
    *,
    implementation_id: str,
    source_snapshot_id: str,
    source_archive_sha256: str,
    host_role: str,
    runtime_stack_id: str,
    runtime_stack_sha256: str,
    dependency_closure_manifest_sha256: str,
    host_identity_receipt_sha256: str,
    admission_receipt_sha256: str,
    thread_environment_id: str,
    shard_id: str,
    scheduled_repeat_id: str,
    attempt_id: str,
    execution_scope: str = SOFTWARE_VERIFICATION_FIXTURE,
) -> ExecutionAttemptIdentity:
    if type(semantic_identity) is not MCoreV02ExecutionSemanticIdentity:
        raise TypeError("semantic_identity must be exact")
    MCoreV02ExecutionSemanticIdentity.__post_init__(semantic_identity)
    fields = {
        "execution_scope": execution_scope,
        "semantic_sha256": semantic_identity.content_sha256,
        "implementation_id": implementation_id,
        "source_snapshot_id": source_snapshot_id,
        "source_archive_sha256": source_archive_sha256,
        "host_role": host_role,
        "runtime_stack_id": runtime_stack_id,
        "runtime_stack_sha256": runtime_stack_sha256,
        "dependency_closure_manifest_sha256": dependency_closure_manifest_sha256,
        "host_identity_receipt_sha256": host_identity_receipt_sha256,
        "admission_receipt_sha256": admission_receipt_sha256,
        "thread_environment_id": thread_environment_id,
        "shard_id": shard_id,
        "scheduled_repeat_id": scheduled_repeat_id,
        "attempt_id": attempt_id,
    }
    return ExecutionAttemptIdentity(
        **fields,
        content_sha256=_attempt_digest_from_fields(fields),
    )


def _roster_execution_row(execution_unit_id: object) -> Mapping[str, Any]:
    identifier = _identifier(execution_unit_id, name="roster_execution_unit_id")
    _configuration, artifacts = phase1_roster.construct_m_core_phase1_roster_v02()
    matches = tuple(
        row
        for row in artifacts["execution_rows.jsonl"]
        if type(row.get("execution_unit_id")) is str and row["execution_unit_id"] == identifier
    )
    if len(matches) != 1:
        raise MCoreV02BoundExecutionValidationError(
            "roster_execution_unit_id must identify exactly one current execution row"
        )
    row = matches[0]
    if row.get("topology_id") not in TOPOLOGY_ORDER or row.get("canonical_scenario_id") is None:
        raise MCoreV02BoundExecutionValidationError(
            "legacy DAG/CYCLE and noncanonical roster rows are forbidden"
        )
    if row.get("row_kind") != "SCIENTIFIC_EXECUTION_UNIT":
        raise MCoreV02BoundExecutionValidationError("roster row kind drifted")
    if any(
        row.get(field) is not None
        for field in (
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
    ):
        raise MCoreV02BoundExecutionValidationError(
            "canonical roster row already contains an execution attempt binding"
        )
    if row.get("execution_authorized") is not False:
        raise MCoreV02BoundExecutionValidationError("roster unexpectedly authorizes execution")
    return MappingProxyType(dict(row))


def _raw_pair_eligibility_from_roster_row(row: Mapping[str, Any]) -> tuple[str, bool]:
    planned_grid_role = row.get("planned_grid_role")
    if type(planned_grid_role) is not str or planned_grid_role not in (
        RAW_PAIR_MEMBER_ROLE_BY_PLANNED_GRID_ROLE
    ):
        raise MCoreV02BoundExecutionValidationError("roster planned_grid_role drifted")
    raw_pair_member_role, logical_anchor = RAW_PAIR_MEMBER_ROLE_BY_PLANNED_GRID_ROLE[
        planned_grid_role
    ]
    if raw_pair_member_role == "INELIGIBLE":
        raise MCoreV02BoundExecutionValidationError(
            "legacy roster rows are ineligible for bound raw-response pairing"
        )
    return raw_pair_member_role, logical_anchor


def _validate_semantic_roster_binding(
    identity: MCoreV02ExecutionSemanticIdentity,
) -> Mapping[str, Any]:
    """Rebind every roster-owned semantic field to the current canonical row."""

    row = _roster_execution_row(identity.roster_execution_unit_id)
    raw_pair_member_role, logical_anchor = _raw_pair_eligibility_from_roster_row(row)
    expected_exact = {
        "topology_id": row["topology_id"],
        "solver_grid_id": row["solver_grid_id"],
        "perturbation_family": row["perturbation_family"],
        "base_state_id": row["base_state_id"],
        "direction_id": row["direction_id"],
        "epsilon_label": row["epsilon"],
        "epsilon_milli": row["epsilon_milli"],
        "event_location_id": row["event_location_id"],
        "recovery_id": row["recovery_id"],
        "event_context_id": row["event_context_id"],
        "roster_execution_unit_id": row["execution_unit_id"],
        "roster_parent_pair_id": row["parent_pair_id"],
        "roster_canonical_scenario_id": row["canonical_scenario_id"],
        "roster_row_content_sha256": row["row_content_sha256"],
        "raw_pair_member_role": raw_pair_member_role,
        "logical_measurement_anchor_eligible": logical_anchor,
    }
    for field_name, expected in expected_exact.items():
        observed = getattr(identity, field_name)
        if type(observed) is not type(expected) or observed != expected:
            raise MCoreV02BoundExecutionValidationError(
                f"semantic {field_name} disagrees with the current canonical roster row"
            )
    expected_epsilon = row["epsilon_milli"] / 1000.0
    if type(expected_epsilon) is not float or identity.epsilon.hex() != expected_epsilon.hex():
        raise MCoreV02BoundExecutionValidationError(
            "semantic epsilon disagrees with the current canonical roster row"
        )
    context_label = row["context_capacity_epsilon"]
    context_milli = row["context_capacity_epsilon_milli"]
    if (
        type(context_label) is not str
        or type(context_milli) is not int
        or context_label != f"{context_milli / 1000.0:.3f}"
    ):
        raise MCoreV02BoundExecutionValidationError(
            "canonical roster context-capacity encoding drifted"
        )
    expected_applied = (
        expected_epsilon
        if row["perturbation_family"] == "MOVEMENT_CAPACITY_LOSS"
        else context_milli / 1000.0
    )
    if identity.applied_capacity_event_epsilon.hex() != expected_applied.hex():
        raise MCoreV02BoundExecutionValidationError(
            "semantic applied capacity event disagrees with the current canonical roster row"
        )
    capacity_loss_at(
        2.0,
        epsilon=expected_applied,
        recovery_id=row["recovery_id"],
        event_location_id=row["event_location_id"],
    )
    expected_scientific_id = (
        f"SCIENTIFIC::{row['execution_unit_id']}::RESTRICTION::"
        f"{identity.restriction_structure_id}::OPERATING::{identity.operating_point_id}"
    )
    if identity.scientific_execution_id != expected_scientific_id:
        raise MCoreV02BoundExecutionValidationError(
            "scientific execution identity is not the roster/restriction/operating composite"
        )
    return row


def _string_tuple_sha256(values: tuple[str, ...], *, name: str) -> str:
    if type(values) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    identifiers = tuple(
        _identifier(value, name=f"{name}[{index}]") for index, value in enumerate(values)
    )
    return _sha256(_canonical_bytes(list(identifiers)))


def _current_operating_matrix_axes() -> tuple[
    tuple[str, ...],
    tuple[str, ...],
    tuple[str, ...],
]:
    _configuration, artifacts = phase1_roster.construct_m_core_phase1_roster_v02()
    rows = artifacts["execution_rows.jsonl"]
    canonical_rows = tuple(
        row
        for row in rows
        if row.get("topology_id") in TOPOLOGY_ORDER
        and type(row.get("canonical_scenario_id")) is str
    )
    legacy_rows = tuple(
        row
        for row in rows
        if not (
            row.get("topology_id") in TOPOLOGY_ORDER
            and type(row.get("canonical_scenario_id")) is str
        )
    )
    if (
        len(canonical_rows) != CANONICAL_MATCHED_ROSTER_EXECUTION_COUNT
        or len(legacy_rows) != LEGACY_EXECUTION_COUNT_EXCLUDED
        or any(row.get("planned_grid_role") != "LEGACY_G0_ONLY" for row in legacy_rows)
    ):
        raise MCoreV02BoundExecutionValidationError(
            "canonical/legacy roster partition disagrees with the frozen matrix"
        )
    canonical_ids = tuple(row["execution_unit_id"] for row in canonical_rows)
    legacy_ids = tuple(row["execution_unit_id"] for row in legacy_rows)
    g3_support_ids = tuple(
        row["execution_unit_id"]
        for row in canonical_rows
        if row.get("planned_grid_role") == "G3_REFERENCE_SUPPORT"
    )
    if (
        len(set(canonical_ids)) != len(canonical_ids)
        or len(set(legacy_ids)) != len(legacy_ids)
        or len(g3_support_ids) != G3_REFERENCE_SUPPORT_ROSTER_COUNT
    ):
        raise MCoreV02BoundExecutionValidationError(
            "roster execution identities or G3 reference-support closure drifted"
        )
    return canonical_ids, legacy_ids, g3_support_ids


def _operating_matrix_payload(
    *,
    canonical_roster_execution_unit_ids: tuple[str, ...],
    legacy_execution_unit_ids: tuple[str, ...],
    matched_partial_fifo_execution_keys: tuple[str, ...],
    scientific_execution_ids: tuple[str, ...],
    measurement_scheduled_scientific_execution_ids: tuple[str, ...],
    primary_scientific_execution_ids: tuple[str, ...],
    supporting_scientific_execution_ids: tuple[str, ...],
    g3_reference_support_scientific_execution_ids: tuple[str, ...],
) -> dict[str, object]:
    axes = {
        "canonical_roster_execution_unit_ids_sha256": _string_tuple_sha256(
            canonical_roster_execution_unit_ids,
            name="canonical_roster_execution_unit_ids",
        ),
        "legacy_execution_unit_ids_sha256": _string_tuple_sha256(
            legacy_execution_unit_ids,
            name="legacy_execution_unit_ids",
        ),
        "matched_partial_fifo_execution_keys_sha256": _string_tuple_sha256(
            matched_partial_fifo_execution_keys,
            name="matched_partial_fifo_execution_keys",
        ),
        "scientific_execution_ids_sha256": _string_tuple_sha256(
            scientific_execution_ids,
            name="scientific_execution_ids",
        ),
        "measurement_scheduled_scientific_execution_ids_sha256": _string_tuple_sha256(
            measurement_scheduled_scientific_execution_ids,
            name="measurement_scheduled_scientific_execution_ids",
        ),
        "primary_scientific_execution_ids_sha256": _string_tuple_sha256(
            primary_scientific_execution_ids,
            name="primary_scientific_execution_ids",
        ),
        "supporting_scientific_execution_ids_sha256": _string_tuple_sha256(
            supporting_scientific_execution_ids,
            name="supporting_scientific_execution_ids",
        ),
        "g3_reference_support_scientific_execution_ids_sha256": _string_tuple_sha256(
            g3_reference_support_scientific_execution_ids,
            name="g3_reference_support_scientific_execution_ids",
        ),
    }
    return {
        "contract_sha256": _EXPECTED_CONFIG_SHA256,
        "status": "FROZEN_RESULT_NEUTRAL_OPERATING_POINT_EXECUTION_MATRIX_EXECUTION_HELD",
        "restriction_structure_order": list(partial_fifo_contract.RESTRICTION_STRUCTURE_IDS),
        "strict_subcritical_operating_point_order": list(STRICT_SUBCRITICAL_OPERATING_POINT_ORDER),
        "primary_operating_point_id": PRIMARY_OPERATING_POINT_ID,
        "supporting_operating_point_ids": list(SUPPORTING_OPERATING_POINT_IDS),
        "analytic_boundary_excluded_operating_point_id": "U_ON_1_000_BOUNDARY",
        "counts": {
            "canonical_matched_roster": len(canonical_roster_execution_unit_ids),
            "legacy_excluded": len(legacy_execution_unit_ids),
            "matched_partial_fifo": len(matched_partial_fifo_execution_keys),
            "operating_point_expanded": len(scientific_execution_ids),
            "measurement_scheduled_semantic_execution": len(
                measurement_scheduled_scientific_execution_ids
            ),
            "primary_operating_point_semantic_execution": len(primary_scientific_execution_ids),
            "supporting_operating_point_semantic_execution": len(
                supporting_scientific_execution_ids
            ),
            "reference_support_only_semantic_execution": len(
                g3_reference_support_scientific_execution_ids
            ),
        },
        "axis_sha256": axes,
        "reference_support_excluded_from_measurement_and_pooling": True,
        "execution_semantics_are_scientific_samples": False,
        "runtime_attempts_are_scientific_samples": False,
        "execution_authorized": False,
    }


@dataclass(frozen=True, slots=True)
class MCoreV02OperatingPointExecutionMatrix:
    canonical_roster_execution_unit_ids: tuple[str, ...]
    legacy_execution_unit_ids: tuple[str, ...]
    matched_partial_fifo_execution_keys: tuple[str, ...]
    scientific_execution_ids: tuple[str, ...]
    measurement_scheduled_scientific_execution_ids: tuple[str, ...]
    primary_scientific_execution_ids: tuple[str, ...]
    supporting_scientific_execution_ids: tuple[str, ...]
    g3_reference_support_scientific_execution_ids: tuple[str, ...]
    reference_support_excluded_from_measurement_and_pooling: bool
    execution_semantics_are_scientific_samples: bool
    runtime_attempts_are_scientific_samples: bool
    content_sha256: str
    execution_authorized: bool

    def __post_init__(self) -> None:
        if type(self) is not MCoreV02OperatingPointExecutionMatrix:
            raise TypeError("operating matrix must have the exact contract type")
        canonical_ids, legacy_ids, g3_support_ids = _current_operating_matrix_axes()
        restrictions = partial_fifo_contract.RESTRICTION_STRUCTURE_IDS
        matched_pf = tuple(
            f"MATCHED_PF::{execution_id}::RESTRICTION::{restriction_id}"
            for execution_id in canonical_ids
            for restriction_id in restrictions
        )
        scientific = tuple(
            f"SCIENTIFIC::{execution_id}::RESTRICTION::{restriction_id}::"
            f"OPERATING::{operating_point_id}"
            for execution_id in canonical_ids
            for restriction_id in restrictions
            for operating_point_id in STRICT_SUBCRITICAL_OPERATING_POINT_ORDER
        )
        primary_suffix = f"::OPERATING::{PRIMARY_OPERATING_POINT_ID}"
        primary = tuple(item for item in scientific if item.endswith(primary_suffix))
        supporting_suffixes = tuple(
            f"::OPERATING::{operating_point_id}"
            for operating_point_id in SUPPORTING_OPERATING_POINT_IDS
        )
        supporting = tuple(item for item in scientific if item.endswith(supporting_suffixes))
        g3_support_set = frozenset(g3_support_ids)
        g3_expanded = tuple(
            f"SCIENTIFIC::{execution_id}::RESTRICTION::{restriction_id}::"
            f"OPERATING::{operating_point_id}"
            for execution_id in canonical_ids
            if execution_id in g3_support_set
            for restriction_id in restrictions
            for operating_point_id in STRICT_SUBCRITICAL_OPERATING_POINT_ORDER
        )
        g3_expanded_set = frozenset(g3_expanded)
        measurement_scheduled = tuple(item for item in scientific if item not in g3_expanded_set)
        expected_axes = (
            (self.canonical_roster_execution_unit_ids, canonical_ids),
            (self.legacy_execution_unit_ids, legacy_ids),
            (self.matched_partial_fifo_execution_keys, matched_pf),
            (self.scientific_execution_ids, scientific),
            (
                self.measurement_scheduled_scientific_execution_ids,
                measurement_scheduled,
            ),
            (self.primary_scientific_execution_ids, primary),
            (self.supporting_scientific_execution_ids, supporting),
            (self.g3_reference_support_scientific_execution_ids, g3_expanded),
        )
        for observed, expected in expected_axes:
            if type(observed) is not tuple or observed != expected:
                raise MCoreV02BoundExecutionValidationError(
                    "operating-point execution matrix axis drifted"
                )
        if (
            len(matched_pf) != MATCHED_PARTIAL_FIFO_EXECUTION_COUNT
            or len(scientific) != OPERATING_POINT_EXPANDED_EXECUTION_COUNT
            or len(primary) != PRIMARY_OPERATING_POINT_SEMANTIC_EXECUTION_COUNT
            or len(supporting) != SUPPORTING_OPERATING_POINT_SEMANTIC_EXECUTION_COUNT
            or len(g3_expanded) != G3_REFERENCE_SUPPORT_EXPANDED_COUNT
            or len(g3_expanded) != REFERENCE_SUPPORT_ONLY_SEMANTIC_EXECUTION_COUNT
            or len(measurement_scheduled) != MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
            or len(tuple(item for item in measurement_scheduled if item.endswith(primary_suffix)))
            != PRIMARY_OPERATING_POINT_MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
            or len(
                tuple(item for item in measurement_scheduled if item.endswith(supporting_suffixes))
            )
            != SUPPORTING_OPERATING_POINTS_MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT
            or len(set(scientific)) != len(scientific)
        ):
            raise MCoreV02BoundExecutionValidationError(
                "operating-point execution matrix counts or uniqueness drifted"
            )
        if self.execution_authorized is not False:
            raise ValueError("operating-point matrix must remain execution-held")
        if (
            self.reference_support_excluded_from_measurement_and_pooling is not True
            or self.execution_semantics_are_scientific_samples is not False
            or self.runtime_attempts_are_scientific_samples is not False
        ):
            raise ValueError("operating matrix sample/reference-support semantics drifted")
        digest = _hex64(self.content_sha256, name="operating_matrix.content_sha256")
        payload = _operating_matrix_payload(
            canonical_roster_execution_unit_ids=canonical_ids,
            legacy_execution_unit_ids=legacy_ids,
            matched_partial_fifo_execution_keys=matched_pf,
            scientific_execution_ids=scientific,
            measurement_scheduled_scientific_execution_ids=measurement_scheduled,
            primary_scientific_execution_ids=primary,
            supporting_scientific_execution_ids=supporting,
            g3_reference_support_scientific_execution_ids=g3_expanded,
        )
        if digest != _sha256(_canonical_bytes(payload)):
            raise MCoreV02BoundExecutionValidationError(
                "operating-point execution matrix digest drifted"
            )


def construct_m_core_v02_operating_point_execution_matrix(
    *,
    config_path: Path = M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH,
) -> MCoreV02OperatingPointExecutionMatrix:
    """Freeze the U60/U80/U90 expansion without running the road-traffic model."""

    load_m_core_v02_bound_execution_contract(config_path)
    if (
        operating_points.OPERATING_POINT_IDS
        != (*STRICT_SUBCRITICAL_OPERATING_POINT_ORDER, "U_ON_1_000_BOUNDARY")
        or operating_points.PRIMARY_OPERATING_POINT_ID != PRIMARY_OPERATING_POINT_ID
    ):
        raise MCoreV02BoundExecutionValidationError(
            "operating-point upstream order or primary identity drifted"
        )
    for operating_point_id in STRICT_SUBCRITICAL_OPERATING_POINT_ORDER:
        level = operating_points.construct_m_core_v02_operating_point_sensitivity(
            operating_point_id
        )
        if level.strict_subcritical is not True or level.boundary_only is not False:
            raise MCoreV02BoundExecutionValidationError(
                "strict-subcritical operating-point eligibility drifted"
            )
    analytic_boundary = operating_points.construct_m_core_v02_operating_point_sensitivity(
        "U_ON_1_000_BOUNDARY"
    )
    if (
        analytic_boundary.strict_subcritical is not False
        or analytic_boundary.boundary_only is not True
    ):
        raise MCoreV02BoundExecutionValidationError("U100 analytic-boundary status drifted")
    canonical_ids, legacy_ids, g3_support_ids = _current_operating_matrix_axes()
    restrictions = partial_fifo_contract.RESTRICTION_STRUCTURE_IDS
    matched_pf = tuple(
        f"MATCHED_PF::{execution_id}::RESTRICTION::{restriction_id}"
        for execution_id in canonical_ids
        for restriction_id in restrictions
    )
    scientific = tuple(
        f"SCIENTIFIC::{execution_id}::RESTRICTION::{restriction_id}::"
        f"OPERATING::{operating_point_id}"
        for execution_id in canonical_ids
        for restriction_id in restrictions
        for operating_point_id in STRICT_SUBCRITICAL_OPERATING_POINT_ORDER
    )
    primary = tuple(
        item for item in scientific if item.endswith(f"::OPERATING::{PRIMARY_OPERATING_POINT_ID}")
    )
    supporting = tuple(
        item
        for item in scientific
        if item.endswith(
            tuple(f"::OPERATING::{item_id}" for item_id in SUPPORTING_OPERATING_POINT_IDS)
        )
    )
    g3_support_set = frozenset(g3_support_ids)
    g3_expanded = tuple(
        f"SCIENTIFIC::{execution_id}::RESTRICTION::{restriction_id}::"
        f"OPERATING::{operating_point_id}"
        for execution_id in canonical_ids
        if execution_id in g3_support_set
        for restriction_id in restrictions
        for operating_point_id in STRICT_SUBCRITICAL_OPERATING_POINT_ORDER
    )
    g3_expanded_set = frozenset(g3_expanded)
    measurement_scheduled = tuple(item for item in scientific if item not in g3_expanded_set)
    payload = _operating_matrix_payload(
        canonical_roster_execution_unit_ids=canonical_ids,
        legacy_execution_unit_ids=legacy_ids,
        matched_partial_fifo_execution_keys=matched_pf,
        scientific_execution_ids=scientific,
        measurement_scheduled_scientific_execution_ids=measurement_scheduled,
        primary_scientific_execution_ids=primary,
        supporting_scientific_execution_ids=supporting,
        g3_reference_support_scientific_execution_ids=g3_expanded,
    )
    return MCoreV02OperatingPointExecutionMatrix(
        canonical_roster_execution_unit_ids=canonical_ids,
        legacy_execution_unit_ids=legacy_ids,
        matched_partial_fifo_execution_keys=matched_pf,
        scientific_execution_ids=scientific,
        measurement_scheduled_scientific_execution_ids=measurement_scheduled,
        primary_scientific_execution_ids=primary,
        supporting_scientific_execution_ids=supporting,
        g3_reference_support_scientific_execution_ids=g3_expanded,
        reference_support_excluded_from_measurement_and_pooling=True,
        execution_semantics_are_scientific_samples=False,
        runtime_attempts_are_scientific_samples=False,
        content_sha256=_sha256(_canonical_bytes(payload)),
        execution_authorized=False,
    )


def validate_m_core_v02_operating_point_execution_matrix(matrix: object) -> None:
    if type(matrix) is not MCoreV02OperatingPointExecutionMatrix:
        raise TypeError("matrix must be an exact MCoreV02OperatingPointExecutionMatrix")
    MCoreV02OperatingPointExecutionMatrix.__post_init__(matrix)


def _semantic_digest_from_fields(fields: Mapping[str, object]) -> str:
    payload = {
        "contract_sha256": fields["contract_sha256"],
        "direct_upstream_sha256": dict(fields["direct_upstream_sha256"]),  # type: ignore[arg-type]
        "topology_id": fields["topology_id"],
        "solver_grid_id": fields["solver_grid_id"],
        "perturbation_family": fields["perturbation_family"],
        "base_state_id": fields["base_state_id"],
        "direction_id": fields["direction_id"],
        "epsilon_label": fields["epsilon_label"],
        "epsilon_milli": fields["epsilon_milli"],
        "epsilon_binary64_hex": fields["epsilon"].hex(),  # type: ignore[union-attr]
        "applied_capacity_event_epsilon_binary64_hex": fields[
            "applied_capacity_event_epsilon"
        ].hex(),  # type: ignore[union-attr]
        "event_location_id": fields["event_location_id"],
        "recovery_id": fields["recovery_id"],
        "event_context_id": fields["event_context_id"],
        "restriction_structure_id": fields["restriction_structure_id"],
        "operating_point_id": fields["operating_point_id"],
        "roster_execution_unit_id": fields["roster_execution_unit_id"],
        "roster_parent_pair_id": fields["roster_parent_pair_id"],
        "roster_canonical_scenario_id": fields["roster_canonical_scenario_id"],
        "roster_row_content_sha256": fields["roster_row_content_sha256"],
        "raw_pair_member_role": fields["raw_pair_member_role"],
        "logical_measurement_anchor_eligible": fields["logical_measurement_anchor_eligible"],
        "scientific_execution_id": fields["scientific_execution_id"],
        "pre_event_signal_plan_sha256": fields["pre_event_signal_plan_sha256"],
        "analysis_signal_plan_sha256": fields["analysis_signal_plan_sha256"],
        "pre_event_union_controller_sha256": fields["pre_event_union_controller_sha256"],
        "analysis_union_controller_sha256": fields["analysis_union_controller_sha256"],
        "source_arrival_label": fields["source_arrival_label"],
        "source_arrival_milli": fields["source_arrival_milli"],
        "source_arrival_binary64_hex": fields["source_arrival_binary64_hex"],
        "pre_event_arrival_interval_array_sha256": fields[
            "pre_event_arrival_interval_array_sha256"
        ],
        "analysis_arrival_interval_array_sha256": fields["analysis_arrival_interval_array_sha256"],
        "initial_state_content_sha256": fields["initial_state_content_sha256"],
    }
    return _sha256(_canonical_bytes(payload))


def _event_factor_callable(
    movement_index: int,
    *,
    epsilon: float,
    recovery_id: str,
    event_location_id: str,
) -> Callable[[float], float]:
    index = _exact_int(movement_index, name="movement_index")
    if index >= len(MOVEMENT_ORDER):
        raise ValueError("movement_index is outside the five-movement axis")

    def factor(model_time: float) -> float:
        if type(model_time) is not float:
            raise TypeError("model_time supplied by the network must be exact float")
        return event_factors_at(
            model_time,
            epsilon=epsilon,
            recovery_id=recovery_id,
            event_location_id=event_location_id,
        )[index]

    return factor


def _copy_link(link: NetworkLink) -> NetworkLink:
    if type(link) is not NetworkLink:
        raise TypeError("matched network links must be exact NetworkLink values")
    return NetworkLink(
        link_id=link.link_id,
        fd=link.fd,
        length=link.length,
        n_cells=link.n_cells,
        upstream_node=link.upstream_node,
        downstream_node=link.downstream_node,
    )


def _construct_executable_network(
    *,
    arm: matched_union.MatchedUnionArm,
    restriction: partial_fifo_contract.PartialFIFOEndpointRestriction,
    source_arrival_rate: float,
    applied_capacity_event_epsilon: float,
    event_location_id: str,
    recovery_id: str,
) -> SynchronousNetworkCTM:
    original = arm.network
    if type(original) is not SynchronousNetworkCTM:
        raise TypeError("matched arm network must be exact")
    if len(original.junctions) != 2:
        raise MCoreV02BoundExecutionValidationError("matched network junction count drifted")
    original_a, original_b = original.junctions
    if original_a.node_id != "A" or original_b.node_id != "B":
        raise MCoreV02BoundExecutionValidationError("matched junction order drifted")
    links = tuple(_copy_link(link) for link in original.links)
    node_a = NetworkJunction(
        node_id=original_a.node_id,
        node_type=original_a.node_type,
        incoming_links=original_a.incoming_links,
        outgoing_links=original_a.outgoing_links,
        priorities=original_a.priorities,
        movement_capacity_factors=(
            _event_factor_callable(
                0,
                epsilon=applied_capacity_event_epsilon,
                recovery_id=recovery_id,
                event_location_id=event_location_id,
            ),
            1.0,
        ),
    )
    projected_grants = signal_execution.construct_m_core_v02_signal_topology_projection(
        arm.topology_id
    ).projected_union_grant
    b_factors: list[Callable[[float], float] | float] = []
    for union_index, grant in enumerate(projected_grants):
        event_callable = _event_factor_callable(
            union_index + 2,
            epsilon=applied_capacity_event_epsilon,
            recovery_id=recovery_id,
            event_location_id=event_location_id,
        )
        if grant == 0.0:
            b_factors.append(0.0)
        else:

            def combined(
                model_time: float,
                *,
                _grant: float = grant,
                _event: Callable[[float], float] = event_callable,
            ) -> float:
                return _grant * _event(model_time)

            b_factors.append(combined)
    tensor = restriction.structure.union_tensor
    if (
        type(tensor) is not np.ndarray
        or tensor.dtype != np.dtype(np.float64)
        or tensor.shape != (1, 3, 3, 2)
        or tensor.flags.writeable
        or not _has_bytes_backing(tensor)
    ):
        raise MCoreV02BoundExecutionValidationError(
            "executable partial-FIFO node requires the immutable full union tensor"
        )
    node_b = NetworkJunction(
        node_id=original_b.node_id,
        node_type="mutual_restriction_partial_fifo",
        incoming_links=original_b.incoming_links,
        outgoing_links=original_b.outgoing_links,
        turning_ratios=(arm.turning_ratios_in_b_order,),
        priorities=original_b.priorities,
        movement_capacity_factors=tuple(b_factors),
        mutual_restriction_intervals=tensor,
    )
    network = SynchronousNetworkCTM(
        links=links,
        junctions=(node_a, node_b),
        dt=original.dt,
        source_demands={"SOURCE": source_arrival_rate},
        sink_supplies={sink_id: arm.sink_supply_rate_by_link[sink_id] for sink_id in SINK_ORDER},
        mass_balance_tolerance=original.mass_balance_tolerance,
        require_acyclic=False,
    )
    return network


def _network_with_source_available(
    network: SynchronousNetworkCTM, source_available_rate: float
) -> SynchronousNetworkCTM:
    if type(network) is not SynchronousNetworkCTM:
        raise TypeError("network must be exact SynchronousNetworkCTM")
    available = _exact_float(source_available_rate, name="source_available_rate")
    return SynchronousNetworkCTM(
        links=network.links,
        junctions=network.junctions,
        dt=network.dt,
        source_demands={"SOURCE": available},
        sink_supplies={sink_id: network.sink_supplies[sink_id] for sink_id in SINK_ORDER},
        mass_balance_tolerance=network.mass_balance_tolerance,
        require_acyclic=network.require_acyclic,
    )


def _float_tuple_tree_payload(values: object, *, name: str) -> object:
    if values is None:
        return None
    if type(values) is float:
        return _exact_float(values, name=name, nonnegative=False).hex()
    if type(values) is tuple:
        return [
            _float_tuple_tree_payload(value, name=f"{name}[{index}]")
            for index, value in enumerate(values)
        ]
    raise TypeError(f"{name} must be an exact float/tuple tree or None")


def _network_replay_spec_sha256(spec: object) -> str:
    if type(spec) is not NetworkReplaySpec:
        raise TypeError("network replay spec must have exact NetworkReplaySpec type")
    NetworkReplaySpec.__post_init__(spec)
    links: list[dict[str, object]] = []
    for index, link in enumerate(spec.links):
        if type(link) is not NetworkLink or type(link.fd) is not type(spec.links[0].fd):
            raise TypeError("network replay links and FDs must have exact canonical types")
        links.append(
            {
                "link_id": _identifier(link.link_id, name=f"replay.links[{index}].link_id"),
                "fd": {
                    "free_flow_speed": link.fd.free_flow_speed.hex(),
                    "congestion_wave_speed": link.fd.congestion_wave_speed.hex(),
                    "jam_density": link.fd.jam_density.hex(),
                },
                "length": link.length.hex(),
                "n_cells": _exact_int(link.n_cells, name=f"replay.links[{index}].n_cells"),
                "upstream_node": link.upstream_node,
                "downstream_node": link.downstream_node,
            }
        )
    junctions: list[dict[str, object]] = []
    for index, node in enumerate(spec.junctions):
        if type(node) is not NetworkJunctionReplaySpec:
            raise TypeError("network replay junctions must have exact replay-spec type")
        intervals: object
        if node.mutual_restriction_intervals is None:
            intervals = None
        else:
            tensor = _evidence_array(
                node.mutual_restriction_intervals,
                name=f"replay.junctions[{index}].mutual_restriction_intervals",
                ndim=4,
            )
            intervals = {
                "shape": list(tensor.shape),
                "sha256": _array_sha256(tensor),
            }
        junctions.append(
            {
                "node_id": _identifier(node.node_id, name=f"replay.junctions[{index}].node_id"),
                "node_type": _identifier(
                    node.node_type,
                    name=f"replay.junctions[{index}].node_type",
                ),
                "incoming_links": list(node.incoming_links),
                "outgoing_links": list(node.outgoing_links),
                "turning_ratios": _float_tuple_tree_payload(
                    node.turning_ratios,
                    name=f"replay.junctions[{index}].turning_ratios",
                ),
                "priorities": _float_tuple_tree_payload(
                    node.priorities,
                    name=f"replay.junctions[{index}].priorities",
                ),
                "mutual_restriction_intervals": intervals,
            }
        )
    return _sha256(_canonical_bytes({"links": links, "junctions": junctions}))


def validate_m_core_v02_queued_segment_software_adapter_result(
    *,
    canonical_network: SynchronousNetworkCTM,
    lane_counts: Mapping[str, int],
    result: queued_network.QueuedNetworkSimulationResult,
    segment_id: str,
) -> None:
    """Bind one queued segment to its exact M-Core numerical inputs.

    This is a roster-independent software-validation adapter.  It confers no
    execution authority and deliberately validates both the replay structure
    and the physical binary64 parameters needed to interpret a source queue.
    """

    if type(segment_id) is not str or not segment_id:
        raise TypeError("segment_id must be an exact non-empty string")
    if type(canonical_network) is not SynchronousNetworkCTM:
        raise TypeError("canonical_network must be exact SynchronousNetworkCTM")
    SynchronousNetworkCTM.__post_init__(canonical_network)
    if type(result) is not queued_network.QueuedNetworkSimulationResult:
        raise TypeError("result must be exact QueuedNetworkSimulationResult")
    queued_network.QueuedNetworkSimulationResult.__post_init__(result)
    expected_spec = canonical_network.replay_spec
    observed_spec = result.network_result.network_spec
    if _network_replay_spec_sha256(observed_spec) != _network_replay_spec_sha256(expected_spec):
        raise MCoreV02BoundExecutionValidationError(
            f"{segment_id} result network replay-spec disagrees with the canonical network"
        )
    if (
        result.network_result.dt.hex() != canonical_network.dt.hex()
        or result.mass_balance_tolerance.hex() != canonical_network.mass_balance_tolerance.hex()
        or result.require_acyclic is not canonical_network.require_acyclic
        or tuple(result.lane_counts.items()) != tuple(lane_counts.items())
    ):
        raise MCoreV02BoundExecutionValidationError(
            f"{segment_id} result dt, lane counts, tolerance, or acyclicity drifted"
        )
    expected_source = next(link for link in expected_spec.links if link.link_id == SOURCE_ORDER[0])
    observed_source = next(link for link in observed_spec.links if link.link_id == SOURCE_ORDER[0])
    expected_fd = expected_source.fd
    observed_fd = observed_source.fd
    for parameter_name, observed, expected in (
        ("free-flow speed", observed_fd.free_flow_speed, expected_fd.free_flow_speed),
        (
            "congestion-wave speed",
            observed_fd.congestion_wave_speed,
            expected_fd.congestion_wave_speed,
        ),
        ("jam density", observed_fd.jam_density, expected_fd.jam_density),
        ("capacity", observed_fd.capacity, expected_fd.capacity),
    ):
        if (
            type(observed) is not float
            or type(expected) is not float
            or observed.hex() != expected.hex()
        ):
            raise MCoreV02BoundExecutionValidationError(
                f"{segment_id} SOURCE fundamental-diagram {parameter_name} drifted"
            )
    observed_source_history = result.network_result.source_demand_history[SOURCE_ORDER[0]]
    expected_source_history = result.external_queues.step_start_available_rates[:, 0, 0]
    if not np.array_equal(observed_source_history, expected_source_history):
        raise MCoreV02BoundExecutionValidationError(
            f"{segment_id} source demand history drifted from Q/dt plus arrival"
        )
    for sink_id in SINK_ORDER:
        sink_supply = canonical_network.sink_supplies[sink_id]
        if type(sink_supply) is not float:
            raise TypeError("canonical M-Core sink supplies must be exact constant floats")
        observed_history = result.network_result.sink_supply_history[sink_id]
        if any(
            type(value) is not np.float64 or float(value).hex() != sink_supply.hex()
            for value in observed_history
        ):
            raise MCoreV02BoundExecutionValidationError(
                f"{segment_id} sink supply history for {sink_id} drifted"
            )


def run_m_core_v02_queued_segment_software_adapter(
    *,
    canonical_network: SynchronousNetworkCTM,
    initial_densities: Mapping[str, NDArray[np.float64]],
    lane_counts: Mapping[str, int],
    initial_external_queue: float,
    arrival_rates: NDArray[np.float64],
    start_time: float,
    segment_id: str,
) -> queued_network.QueuedNetworkSimulationResult:
    """Run one local M-Core queued segment without any roster semantics."""

    queue = _exact_float(initial_external_queue, name="initial_external_queue")
    start = _exact_float(start_time, name="start_time")
    result = queued_network.run_queued_synchronous_network(
        canonical_network,
        initial_densities,
        source_link_ids=SOURCE_ORDER,
        sink_link_ids=SINK_ORDER,
        class_ids=VEHICLE_CLASS_ORDER,
        lane_counts=lane_counts,
        initial_queues=np.asarray([[queue]], dtype=np.float64),
        arrival_rates=arrival_rates,
        start_time=start,
    )
    validate_m_core_v02_queued_segment_software_adapter_result(
        canonical_network=canonical_network,
        lane_counts=lane_counts,
        result=result,
        segment_id=segment_id,
    )
    return result


def extract_m_core_v02_queued_segment_terminal_state(
    result: queued_network.QueuedNetworkSimulationResult,
) -> tuple[Mapping[str, NDArray[np.float64]], float]:
    """Extract the exact terminal density and external queue without resetting either."""

    if type(result) is not queued_network.QueuedNetworkSimulationResult:
        raise TypeError("result must be exact QueuedNetworkSimulationResult")
    queued_network.QueuedNetworkSimulationResult.__post_init__(result)
    if result.link_ids != LINK_ORDER or result.queues.shape[1:] != (1, 1):
        raise MCoreV02BoundExecutionValidationError("queued terminal axes drifted")
    densities = MappingProxyType(
        {link_id: result.link_densities[link_id][-1] for link_id in LINK_ORDER}
    )
    queue = float(result.queues[-1, 0, 0])
    _exact_float(queue, name="terminal_external_queue")
    return densities, queue


def compute_m_core_v02_terminal_flow_dry_run_core(
    *,
    canonical_network: SynchronousNetworkCTM,
    final_densities: Mapping[str, NDArray[np.float64]],
    final_external_queue: float,
    terminal_arrival_rate: float,
    model_time: float,
) -> tuple[float, NetworkFluxResult]:
    """Compute one boundary flow without advancing density, queue, or ledgers."""

    if type(canonical_network) is not SynchronousNetworkCTM:
        raise TypeError("canonical_network must be exact SynchronousNetworkCTM")
    SynchronousNetworkCTM.__post_init__(canonical_network)
    queue = _exact_float(final_external_queue, name="final_external_queue")
    arrival = _exact_float(terminal_arrival_rate, name="terminal_arrival_rate")
    time = _exact_float(model_time, name="model_time")
    available = queue / canonical_network.dt + arrival
    if not math.isfinite(available) or available < 0.0:
        raise ValueError("terminal source availability became invalid")
    available = float(available)
    before = tuple(_array_sha256(final_densities[link_id]) for link_id in LINK_ORDER)
    flow_network = _network_with_source_available(canonical_network, available)
    flows = flow_network.compute_flows(final_densities, time=time)
    after = tuple(_array_sha256(final_densities[link_id]) for link_id in LINK_ORDER)
    if after != before:
        raise MCoreV02BoundExecutionValidationError("terminal dry-run advanced density state")
    return available, flows


def _validate_queued_result_network_binding(
    execution: BoundQueuedMatchedExecution,
    result: queued_network.QueuedNetworkSimulationResult,
    *,
    segment_id: str,
) -> None:
    validate_m_core_v02_queued_segment_software_adapter_result(
        canonical_network=execution.network,
        lane_counts=execution.lane_counts,
        result=result,
        segment_id=segment_id,
    )


def _validate_network_binding(execution: BoundQueuedMatchedExecution) -> None:
    network = execution.network
    semantic = execution.semantic_identity
    if type(network) is not SynchronousNetworkCTM:
        raise TypeError("bound network must be exact SynchronousNetworkCTM")
    SynchronousNetworkCTM.__post_init__(network)
    original = execution.matched_arm.network
    if type(original) is not SynchronousNetworkCTM:
        raise TypeError("matched-arm network must be exact SynchronousNetworkCTM")
    SynchronousNetworkCTM.__post_init__(original)
    if network.link_ids != LINK_ORDER or network.node_ids != ("A", "B"):
        raise MCoreV02BoundExecutionValidationError("bound union topology order drifted")
    if type(network.links) is not tuple or type(network.junctions) is not tuple:
        raise TypeError("bound network axes must be exact tuples")
    if len(network.links) != len(original.links):
        raise MCoreV02BoundExecutionValidationError("bound link roster drifted")
    for index, (observed_link, expected_link) in enumerate(
        zip(network.links, original.links, strict=True)
    ):
        if type(observed_link) is not NetworkLink or type(expected_link) is not NetworkLink:
            raise TypeError("bound and matched links must be exact NetworkLink objects")
        if type(observed_link.fd) is not type(expected_link.fd):
            raise TypeError("bound link fundamental diagram must retain its exact type")
        if (
            observed_link.link_id != expected_link.link_id
            or observed_link.length.hex() != expected_link.length.hex()
            or type(observed_link.n_cells) is not int
            or observed_link.n_cells != expected_link.n_cells
            or observed_link.upstream_node != expected_link.upstream_node
            or observed_link.downstream_node != expected_link.downstream_node
            or observed_link.fd.free_flow_speed.hex() != expected_link.fd.free_flow_speed.hex()
            or observed_link.fd.congestion_wave_speed.hex()
            != expected_link.fd.congestion_wave_speed.hex()
            or observed_link.fd.jam_density.hex() != expected_link.fd.jam_density.hex()
        ):
            raise MCoreV02BoundExecutionValidationError(
                f"bound link[{index}] geometry, endpoints, grid, or FD drifted"
            )
    if network.dt.hex() != signal_execution.GRID_DT[semantic.solver_grid_id].hex():
        raise MCoreV02BoundExecutionValidationError("bound network dt drifted")
    if (
        network.dt.hex() != original.dt.hex()
        or network.mass_balance_tolerance.hex() != original.mass_balance_tolerance.hex()
        or type(network.require_acyclic) is not bool
        or network.require_acyclic is not original.require_acyclic
    ):
        raise MCoreV02BoundExecutionValidationError(
            "bound network dt, tolerance, or acyclicity drifted from the matched arm"
        )
    if tuple(network.source_demands) != SOURCE_ORDER or tuple(network.sink_supplies) != SINK_ORDER:
        raise MCoreV02BoundExecutionValidationError("bound external boundary axes drifted")
    source = network.source_demands["SOURCE"]
    if type(source) is not float or source.hex() != execution.source_arrival_rate.hex():
        raise MCoreV02BoundExecutionValidationError("source arrival overlay drifted")
    for sink_id in SINK_ORDER:
        observed = network.sink_supplies[sink_id]
        expected = execution.matched_arm.sink_supply_rate_by_link[sink_id]
        if type(observed) is not float or observed.hex() != expected.hex():
            raise MCoreV02BoundExecutionValidationError("sink supply changed under overlay")
    node_a, node_b = network.junctions
    original_a, original_b = original.junctions
    if any(type(node) is not NetworkJunction for node in (node_a, node_b, original_a, original_b)):
        raise TypeError("bound and matched junctions must have exact NetworkJunction type")
    if (
        node_a.node_id != original_a.node_id
        or node_a.node_id != "A"
        or node_a.node_type != original_a.node_type
        or node_a.node_type != "priority_merge"
        or node_a.incoming_links != original_a.incoming_links
        or node_a.incoming_links != ("SOURCE", "FEEDBACK_RETURN")
        or node_a.outgoing_links != original_a.outgoing_links
        or node_a.outgoing_links != ("TRUNK",)
        or not _exact_scalar_tree_equal(node_a.turning_ratios, original_a.turning_ratios)
        or not _exact_scalar_tree_equal(node_a.priorities, original_a.priorities)
        or node_a.fifo_mode != original_a.fifo_mode
        or node_a.mutual_restriction_intervals is not None
        or node_b.node_id != original_b.node_id
        or node_b.node_id != "B"
        or node_b.node_type != "mutual_restriction_partial_fifo"
        or node_b.incoming_links != original_b.incoming_links
        or node_b.incoming_links != ("TRUNK",)
        or node_b.outgoing_links != original_b.outgoing_links
        or node_b.outgoing_links != ("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT")
        or not _exact_scalar_tree_equal(
            node_b.turning_ratios,
            (execution.matched_arm.turning_ratios_in_b_order,),
        )
        or not _exact_scalar_tree_equal(node_b.turning_ratios, original_b.turning_ratios)
        or not _exact_scalar_tree_equal(node_b.priorities, original_b.priorities)
        or node_b.fifo_mode != "partial"
    ):
        raise MCoreV02BoundExecutionValidationError("bound node topology or routing drifted")
    tensor = node_b.mutual_restriction_intervals
    union_tensor = execution.partial_fifo_restriction.structure.union_tensor
    if (
        type(tensor) is not np.ndarray
        or tensor.dtype != np.dtype(np.float64)
        or tensor.shape != (1, 3, 3, 2)
        or tensor.flags.writeable
        or not tensor.flags.c_contiguous
        or not _has_bytes_backing(tensor)
        or type(union_tensor) is not np.ndarray
        or tensor.dtype != union_tensor.dtype
        or tensor.shape != union_tensor.shape
        or tensor.tobytes(order="C") != union_tensor.tobytes(order="C")
    ):
        raise MCoreV02BoundExecutionValidationError(
            "node B does not bind the complete frozen union restriction tensor"
        )
    projected = execution.analysis_signal_plan.projection.projected_union_grant
    sample_times = (
        *execution.pre_event_signal_plan.boundary_times[:-1],
        *execution.analysis_signal_plan.boundary_times,
    )
    for model_time in sample_times:
        event = event_factors_at(
            model_time,
            epsilon=semantic.applied_capacity_event_epsilon,
            recovery_id=semantic.recovery_id,
            event_location_id=semantic.event_location_id,
        )
        observed_a = node_a.factors_at(model_time)
        observed_b = node_b.factors_at(model_time)
        expected_a = np.asarray((event[0], 1.0), dtype=np.float64)
        expected_b = np.asarray(
            tuple(projected[index] * event[index + 2] for index in range(3)),
            dtype=np.float64,
        )
        if not np.array_equal(observed_a, expected_a) or not np.array_equal(observed_b, expected_b):
            raise MCoreV02BoundExecutionValidationError(
                "network factors disagree with frozen signal-times-event schedule"
            )
        if event[1] != 1.0 or any(
            event[index] != 1.0
            for index, location in enumerate(EVENT_LOCATION_BY_MOVEMENT_INDEX)
            if location != semantic.event_location_id
        ):
            raise MCoreV02BoundExecutionValidationError(
                "a non-target movement acquired a non-unity event factor"
            )


@dataclass(frozen=True, slots=True)
class BoundQueuedMatchedExecution:
    contract: MCoreV02BoundExecutionContract
    semantic_identity: MCoreV02ExecutionSemanticIdentity
    attempt_identity: ExecutionAttemptIdentity
    matched_pair: matched_union.MatchedUnionPair
    matched_arm: matched_union.MatchedUnionArm
    pre_event_signal_plan: signal_execution.SignalExecutionPlan
    analysis_signal_plan: signal_execution.SignalExecutionPlan
    partial_fifo_companion: partial_fifo_contract.MCoreV02PartialFIFOSensitivityCompanion
    partial_fifo_restriction: partial_fifo_contract.PartialFIFOEndpointRestriction
    operating_point: operating_points.MCoreV02OperatingPointSensitivity
    base_state: base_states.MCoreV02BaseState
    initial_state_perturbation: base_states.MCoreV02InitialStatePerturbation | None
    raw_pair_member_role: str
    logical_measurement_anchor_eligible: bool
    network: SynchronousNetworkCTM
    initial_densities: Mapping[str, NDArray[np.float64]]
    initial_external_queue: float
    source_arrival_rate: float
    pre_event_arrival_rates: NDArray[np.float64]
    analysis_arrival_rates: NDArray[np.float64]
    source_link_ids: tuple[str, ...]
    sink_link_ids: tuple[str, ...]
    vehicle_class_ids: tuple[str, ...]
    lane_counts: Mapping[str, int]
    queued_runner_id: str
    pre_event_state_policy: str
    arrival_only_overlay_verified: bool
    strict_subcritical_eligible: bool
    execution_scope: str
    execution_authorized: bool

    def __post_init__(self) -> None:
        validate_m_core_v02_bound_execution_contract(self.contract)
        if type(self.semantic_identity) is not MCoreV02ExecutionSemanticIdentity:
            raise TypeError("semantic_identity must be exact")
        MCoreV02ExecutionSemanticIdentity.__post_init__(self.semantic_identity)
        roster_row = _validate_semantic_roster_binding(self.semantic_identity)
        expected_raw_pair_role, expected_logical_anchor = _raw_pair_eligibility_from_roster_row(
            roster_row
        )
        if (
            type(self.raw_pair_member_role) is not str
            or self.raw_pair_member_role != expected_raw_pair_role
            or self.raw_pair_member_role != self.semantic_identity.raw_pair_member_role
            or type(self.logical_measurement_anchor_eligible) is not bool
            or self.logical_measurement_anchor_eligible is not expected_logical_anchor
            or self.logical_measurement_anchor_eligible
            is not self.semantic_identity.logical_measurement_anchor_eligible
        ):
            raise MCoreV02BoundExecutionValidationError(
                "bound raw-pair role or logical measurement-anchor eligibility drifted"
            )
        if type(self.attempt_identity) is not ExecutionAttemptIdentity:
            raise TypeError("attempt_identity must be exact")
        ExecutionAttemptIdentity.__post_init__(self.attempt_identity)
        if self.attempt_identity.semantic_sha256 != self.semantic_identity.content_sha256:
            raise ValueError("attempt does not bind this semantic identity")
        if type(self.matched_pair) is not matched_union.MatchedUnionPair:
            raise TypeError("matched_pair must be exact")
        matched_union.validate_m_core_matched_union_pair_v02(self.matched_pair)
        if type(self.matched_arm) is not matched_union.MatchedUnionArm:
            raise TypeError("matched_arm must be exact")
        if (
            self.matched_pair.arm_by_topology[self.semantic_identity.topology_id]
            is not self.matched_arm
        ):
            raise ValueError("matched arm does not belong to the bound pair and topology")
        if (
            type(self.pre_event_signal_plan) is not signal_execution.SignalExecutionPlan
            or type(self.analysis_signal_plan) is not signal_execution.SignalExecutionPlan
        ):
            raise TypeError("signal plans must be exact")
        signal_execution.validate_m_core_v02_signal_execution_plan(self.pre_event_signal_plan)
        signal_execution.validate_m_core_v02_signal_execution_plan(self.analysis_signal_plan)
        if (
            self.pre_event_signal_plan.segment_id != "PRE_EVENT"
            or self.analysis_signal_plan.segment_id != "ANALYSIS"
            or self.pre_event_signal_plan.topology_id != self.semantic_identity.topology_id
            or self.analysis_signal_plan.topology_id != self.semantic_identity.topology_id
            or self.pre_event_signal_plan.solver_grid_id != self.semantic_identity.solver_grid_id
            or self.analysis_signal_plan.solver_grid_id != self.semantic_identity.solver_grid_id
            or self.pre_event_signal_plan.content_sha256
            != self.semantic_identity.pre_event_signal_plan_sha256
            or self.analysis_signal_plan.content_sha256
            != self.semantic_identity.analysis_signal_plan_sha256
            or self.pre_event_signal_plan.union_controller_sha256
            != self.semantic_identity.pre_event_union_controller_sha256
            or self.analysis_signal_plan.union_controller_sha256
            != self.semantic_identity.analysis_union_controller_sha256
        ):
            raise ValueError("signal plan identity or segment binding drifted")
        if type(self.partial_fifo_companion) is not (
            partial_fifo_contract.MCoreV02PartialFIFOSensitivityCompanion
        ):
            raise TypeError("partial_fifo_companion must be exact")
        partial_fifo_contract.validate_m_core_v02_partial_fifo_sensitivity_companion(
            self.partial_fifo_companion
        )
        if type(self.partial_fifo_restriction) is not (
            partial_fifo_contract.PartialFIFOEndpointRestriction
        ):
            raise TypeError("partial_fifo_restriction must be exact")
        expected_restriction = (
            partial_fifo_contract.get_m_core_v02_partial_fifo_endpoint_restriction(
                self.partial_fifo_companion,
                structure_id=self.semantic_identity.restriction_structure_id,
                topology_id=self.semantic_identity.topology_id,
            )
        )
        if self.partial_fifo_restriction is not expected_restriction:
            raise ValueError("partial-FIFO endpoint restriction drifted")
        if type(self.operating_point) is not operating_points.MCoreV02OperatingPointSensitivity:
            raise TypeError("operating_point must be exact")
        operating_points.validate_m_core_v02_operating_point_sensitivity(self.operating_point)
        if (
            self.operating_point.operating_point_id != self.semantic_identity.operating_point_id
            or self.operating_point.strict_subcritical is not True
            or self.operating_point.boundary_only is not False
        ):
            raise ValueError("bound execution requires a predeclared strict-subcritical level")
        expected_arrival = self.operating_point.source_arrival_rate
        expected_arrival_milli = int(round(expected_arrival * 1000.0))
        if (
            type(expected_arrival) is not float
            or type(self.operating_point.source_arrival_label) is not str
            or self.semantic_identity.source_arrival_label
            != self.operating_point.source_arrival_label
            or self.semantic_identity.source_arrival_milli != expected_arrival_milli
            or self.semantic_identity.source_arrival_binary64_hex != expected_arrival.hex()
        ):
            raise ValueError("semantic SOURCE arrival disagrees with the frozen operating point")
        if type(self.base_state) is not base_states.MCoreV02BaseState:
            raise TypeError("base_state must be exact")
        base_states.validate_m_core_v02_base_state(self.base_state)
        if (
            self.base_state.base_state_id != self.semantic_identity.base_state_id
            or self.base_state.solver_grid_id != self.semantic_identity.solver_grid_id
        ):
            raise ValueError("base-state identity drifted")
        if self.initial_state_perturbation is not None:
            if type(self.initial_state_perturbation) is not (
                base_states.MCoreV02InitialStatePerturbation
            ):
                raise TypeError("initial_state_perturbation must be exact or None")
            base_states.validate_m_core_v02_initial_state_perturbation(
                self.initial_state_perturbation
            )
        if self.semantic_identity.perturbation_family == "MOVEMENT_CAPACITY_LOSS":
            if self.initial_state_perturbation is not None:
                raise ValueError("capacity-event executions must start from the exact base state")
        elif self.semantic_identity.epsilon_milli == 0:
            if self.initial_state_perturbation is not None:
                raise ValueError("zero initial-state parents must start from the exact base state")
        else:
            perturbation = self.initial_state_perturbation
            if perturbation is None or (
                perturbation.base_state_id != roster_row["base_state_id"]
                or perturbation.direction_id != roster_row["direction_id"]
                or perturbation.solver_grid_id != roster_row["solver_grid_id"]
                or perturbation.epsilon.hex() != self.semantic_identity.epsilon.hex()
            ):
                raise ValueError(
                    "initial-state perturbation does not bind the roster direction at t=0"
                )
        cells = 4 * base_states.GRID_REFINEMENT[self.semantic_identity.solver_grid_id]
        frozen_densities = _freeze_density_mapping(
            self.initial_densities,
            name="initial_densities",
            cells_per_link=cells,
            require_evidence=True,
        )
        expected_initial_object_sha = (
            self.initial_state_perturbation.content_sha256
            if self.initial_state_perturbation is not None
            else self.base_state.content_sha256
        )
        expected_initial_densities = (
            self.initial_state_perturbation.densities
            if self.initial_state_perturbation is not None
            else self.base_state.densities
        )
        if (
            expected_initial_object_sha != self.semantic_identity.initial_state_content_sha256
            or _density_sha256(frozen_densities) != _density_sha256(expected_initial_densities)
        ):
            raise ValueError("initial densities disagree with semantic state identity")
        initial_queue = _exact_float(self.initial_external_queue, name="initial_external_queue")
        if initial_queue != 0.0:
            raise ValueError("M-Core execution begins PRE_EVENT with zero external queue")
        arrival = _exact_float(self.source_arrival_rate, name="source_arrival_rate")
        if arrival.hex() != expected_arrival.hex():
            raise ValueError("execution SOURCE arrival disagrees with the frozen operating point")
        pre_arrivals = _evidence_array(
            self.pre_event_arrival_rates,
            name="pre_event_arrival_rates",
            ndim=3,
        )
        analysis_arrivals = _evidence_array(
            self.analysis_arrival_rates,
            name="analysis_arrival_rates",
            ndim=3,
        )
        if pre_arrivals.shape != (self.pre_event_signal_plan.step_count, 1, 1) or (
            analysis_arrivals.shape != (self.analysis_signal_plan.step_count, 1, 1)
        ):
            raise ValueError("arrival arrays must contain exactly N interval values")
        if not np.all(pre_arrivals == arrival) or not np.all(analysis_arrivals == arrival):
            raise ValueError("arrival arrays must be the constant declared operating level")
        if (
            _array_sha256(pre_arrivals)
            != self.semantic_identity.pre_event_arrival_interval_array_sha256
            or _array_sha256(analysis_arrivals)
            != self.semantic_identity.analysis_arrival_interval_array_sha256
        ):
            raise ValueError("arrival interval-array identity drifted")
        if type(self.source_link_ids) is not tuple or self.source_link_ids != SOURCE_ORDER:
            raise ValueError("source_link_ids drifted")
        if type(self.sink_link_ids) is not tuple or self.sink_link_ids != SINK_ORDER:
            raise ValueError("sink_link_ids drifted")
        if type(self.vehicle_class_ids) is not tuple or (
            self.vehicle_class_ids != VEHICLE_CLASS_ORDER
        ):
            raise ValueError("vehicle_class_ids drifted")
        if type(self.lane_counts) not in _EXACT_MAPPING_TYPES:
            raise TypeError("lane_counts must be exact dict or mappingproxy")
        lanes = tuple(self.lane_counts.items())
        if tuple(key for key, _value in lanes) != LINK_ORDER or any(
            type(value) is not int or value != 1 for _key, value in lanes
        ):
            raise ValueError("lane_counts identity drifted")
        if type(self.queued_runner_id) is not str or (
            self.queued_runner_id != "run_queued_synchronous_network"
        ):
            raise ValueError("queued runner identity drifted")
        expected_policy = PRE_EVENT_STATE_POLICY[self.semantic_identity.perturbation_family]
        if (
            type(self.pre_event_state_policy) is not str
            or self.pre_event_state_policy != expected_policy
        ):
            raise ValueError("PRE_EVENT pairing policy drifted")
        if self.arrival_only_overlay_verified is not True:
            raise ValueError("arrival-only overlay must be exactly verified")
        if self.strict_subcritical_eligible is not True:
            raise ValueError("strict-subcritical eligibility must be exact true")
        if (
            type(self.execution_scope) is not str
            or self.execution_scope != SOFTWARE_VERIFICATION_FIXTURE
        ):
            raise MCoreV02FormalExecutionHeld("only software-verification fixture scope exists")
        if self.execution_authorized is not False:
            raise ValueError("bound execution must remain unauthorized")
        object.__setattr__(self, "initial_densities", frozen_densities)
        object.__setattr__(self, "pre_event_arrival_rates", pre_arrivals)
        object.__setattr__(self, "analysis_arrival_rates", analysis_arrivals)
        object.__setattr__(self, "lane_counts", MappingProxyType(dict(lanes)))
        _validate_network_binding(self)


def construct_m_core_v02_bound_execution(
    roster_execution_unit_id: str,
    *,
    restriction_structure_id: str,
    operating_point_id: str,
    implementation_id: str,
    source_snapshot_id: str,
    source_archive_sha256: str,
    host_role: str,
    runtime_stack_id: str,
    runtime_stack_sha256: str,
    dependency_closure_manifest_sha256: str,
    host_identity_receipt_sha256: str,
    admission_receipt_sha256: str,
    thread_environment_id: str,
    shard_id: str,
    scheduled_repeat_id: str,
    attempt_id: str,
    execution_scope: str = SOFTWARE_VERIFICATION_FIXTURE,
    config_path: Path = M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH,
) -> BoundQueuedMatchedExecution:
    """Bind one canonical roster scenario without advancing the traffic model."""

    if type(execution_scope) is not str or execution_scope != SOFTWARE_VERIFICATION_FIXTURE:
        raise MCoreV02FormalExecutionHeld(
            "formal research execution is held; this constructor is a software fixture only"
        )
    contract = load_m_core_v02_bound_execution_contract(config_path)
    direct_digests = _validate_direct_files(contract.document)
    row = _roster_execution_row(roster_execution_unit_id)
    topology_id = row["topology_id"]
    solver_grid_id = row["solver_grid_id"]
    perturbation_family = row["perturbation_family"]
    if type(topology_id) is not str or topology_id not in TOPOLOGY_ORDER:
        raise MCoreV02BoundExecutionValidationError("roster topology is not matched OFF/ON")
    if type(solver_grid_id) is not str or solver_grid_id not in signal_execution.GRID_ORDER:
        raise MCoreV02BoundExecutionValidationError("roster solver grid drifted")
    if type(perturbation_family) is not str or perturbation_family not in PERTURBATION_FAMILIES:
        raise MCoreV02BoundExecutionValidationError("roster perturbation family drifted")
    matched_pair = matched_union.build_m_core_matched_union_pair_v02(solver_grid_id=solver_grid_id)
    matched_union.validate_m_core_matched_union_pair_v02(matched_pair)
    arm = matched_pair.arm_by_topology[topology_id]
    pre_steps = signal_execution.SEGMENT_STEP_COUNT["PRE_EVENT"][solver_grid_id]
    analysis_steps = signal_execution.SEGMENT_STEP_COUNT["ANALYSIS"][solver_grid_id]
    pre_plan = signal_execution.construct_m_core_v02_signal_execution_plan(
        topology_id, solver_grid_id, "PRE_EVENT", pre_steps
    )
    analysis_plan = signal_execution.construct_m_core_v02_signal_execution_plan(
        topology_id, solver_grid_id, "ANALYSIS", analysis_steps
    )
    partial_companion = partial_fifo_contract.build_m_core_v02_partial_fifo_sensitivity_companion()
    restriction = partial_fifo_contract.get_m_core_v02_partial_fifo_endpoint_restriction(
        partial_companion,
        structure_id=restriction_structure_id,
        topology_id=topology_id,
    )
    operating = operating_points.construct_m_core_v02_operating_point_sensitivity(
        operating_point_id
    )
    if operating.strict_subcritical is not True or operating.boundary_only is not False:
        raise MCoreV02FormalExecutionHeld(
            "U_ON_1_000_BOUNDARY is analytic-only and cannot enter this strict-subcritical path"
        )
    base_state = base_states.construct_m_core_v02_base_state(row["base_state_id"], solver_grid_id)
    epsilon_label = row["epsilon"]
    epsilon_milli = row["epsilon_milli"]
    if type(epsilon_label) is not str or type(epsilon_milli) is not int:
        raise MCoreV02BoundExecutionValidationError("roster epsilon encoding drifted")
    epsilon = epsilon_milli / 1000.0
    initial_perturbation: base_states.MCoreV02InitialStatePerturbation | None = None
    if perturbation_family == "INITIAL_STATE_PERTURBATION" and epsilon_milli > 0:
        initial_perturbation = base_states.construct_m_core_v02_initial_state_perturbation(
            row["base_state_id"],
            row["direction_id"],
            epsilon,
            solver_grid_id,
        )
        initial_densities = initial_perturbation.densities
        initial_content_sha256 = initial_perturbation.content_sha256
    else:
        initial_densities = base_state.densities
        initial_content_sha256 = base_state.content_sha256
    if perturbation_family == "MOVEMENT_CAPACITY_LOSS":
        applied_event_epsilon = epsilon
    else:
        context_label = row["context_capacity_epsilon"]
        if type(context_label) is not str:
            raise MCoreV02BoundExecutionValidationError("context capacity epsilon drifted")
        applied_event_epsilon = row["context_capacity_epsilon_milli"] / 1000.0
    event_location_id = row["event_location_id"]
    recovery_id = row["recovery_id"]
    if type(event_location_id) is not str or type(recovery_id) is not str:
        raise MCoreV02BoundExecutionValidationError("roster event identity drifted")
    capacity_loss_at(
        2.0,
        epsilon=applied_event_epsilon,
        recovery_id=recovery_id,
        event_location_id=event_location_id,
    )
    if applied_event_epsilon > 0.0:
        dormant = {
            "MATCHED_RETURN_OFF": "FEEDBACK_RETURN",
            "MATCHED_RETURN_ON": "MATCHED_BYPASS",
        }[topology_id]
        if event_location_id == dormant:
            raise MCoreV02BoundExecutionValidationError(
                "positive event activation on the dormant union movement is forbidden"
            )
    source_arrival = operating.source_arrival_rate
    if type(source_arrival) is not float:
        raise MCoreV02BoundExecutionValidationError("operating arrival must be exact float")
    common_arrivals = operating_points.common_source_arrival_rate_by_topology(operating)
    if (
        type(common_arrivals) is not _MAPPING_PROXY_TYPE
        or tuple(common_arrivals) != TOPOLOGY_ORDER
        or any(
            type(common_arrivals[topology]) is not float
            or common_arrivals[topology].hex() != source_arrival.hex()
            for topology in TOPOLOGY_ORDER
        )
    ):
        raise MCoreV02BoundExecutionValidationError(
            "operating-point SOURCE arrival is not exactly common across OFF and ON"
        )
    source_label = operating.source_arrival_label
    if type(source_label) is not str or len(source_label) != 5:
        raise MCoreV02BoundExecutionValidationError("source arrival label drifted")
    source_milli = int(round(source_arrival * 1000.0))
    pre_arrivals = _readonly(
        np.full((pre_steps, 1, 1), source_arrival, dtype=np.float64),
        name="pre_event_arrival_rates",
        ndim=3,
    )
    analysis_arrivals = _readonly(
        np.full((analysis_steps, 1, 1), source_arrival, dtype=np.float64),
        name="analysis_arrival_rates",
        ndim=3,
    )
    network = _construct_executable_network(
        arm=arm,
        restriction=restriction,
        source_arrival_rate=source_arrival,
        applied_capacity_event_epsilon=applied_event_epsilon,
        event_location_id=event_location_id,
        recovery_id=recovery_id,
    )
    scientific_execution_id = (
        f"SCIENTIFIC::{row['execution_unit_id']}::RESTRICTION::{restriction_structure_id}::"
        f"OPERATING::{operating_point_id}"
    )
    raw_pair_member_role, logical_measurement_anchor_eligible = (
        _raw_pair_eligibility_from_roster_row(row)
    )
    semantic_fields: dict[str, object] = {
        "contract_sha256": contract.sha256,
        "direct_upstream_sha256": direct_digests,
        "topology_id": topology_id,
        "solver_grid_id": solver_grid_id,
        "perturbation_family": perturbation_family,
        "base_state_id": row["base_state_id"],
        "direction_id": row["direction_id"],
        "epsilon_label": epsilon_label,
        "epsilon_milli": epsilon_milli,
        "epsilon": epsilon,
        "applied_capacity_event_epsilon": applied_event_epsilon,
        "event_location_id": event_location_id,
        "recovery_id": recovery_id,
        "event_context_id": row["event_context_id"],
        "restriction_structure_id": restriction_structure_id,
        "operating_point_id": operating_point_id,
        "roster_execution_unit_id": row["execution_unit_id"],
        "roster_parent_pair_id": row["parent_pair_id"],
        "roster_canonical_scenario_id": row["canonical_scenario_id"],
        "roster_row_content_sha256": row["row_content_sha256"],
        "raw_pair_member_role": raw_pair_member_role,
        "logical_measurement_anchor_eligible": logical_measurement_anchor_eligible,
        "scientific_execution_id": scientific_execution_id,
        "pre_event_signal_plan_sha256": pre_plan.content_sha256,
        "analysis_signal_plan_sha256": analysis_plan.content_sha256,
        "pre_event_union_controller_sha256": pre_plan.union_controller_sha256,
        "analysis_union_controller_sha256": analysis_plan.union_controller_sha256,
        "source_arrival_label": source_label,
        "source_arrival_milli": source_milli,
        "source_arrival_binary64_hex": source_arrival.hex(),
        "pre_event_arrival_interval_array_sha256": _array_sha256(pre_arrivals),
        "analysis_arrival_interval_array_sha256": _array_sha256(analysis_arrivals),
        "initial_state_content_sha256": initial_content_sha256,
    }
    semantic = MCoreV02ExecutionSemanticIdentity(
        **semantic_fields,
        content_sha256=_semantic_digest_from_fields(semantic_fields),
    )
    attempt = construct_m_core_v02_software_verification_attempt_identity(
        semantic,
        implementation_id=implementation_id,
        source_snapshot_id=source_snapshot_id,
        source_archive_sha256=source_archive_sha256,
        host_role=host_role,
        runtime_stack_id=runtime_stack_id,
        runtime_stack_sha256=runtime_stack_sha256,
        dependency_closure_manifest_sha256=dependency_closure_manifest_sha256,
        host_identity_receipt_sha256=host_identity_receipt_sha256,
        admission_receipt_sha256=admission_receipt_sha256,
        thread_environment_id=thread_environment_id,
        shard_id=shard_id,
        scheduled_repeat_id=scheduled_repeat_id,
        attempt_id=attempt_id,
        execution_scope=execution_scope,
    )
    execution = BoundQueuedMatchedExecution(
        contract=contract,
        semantic_identity=semantic,
        attempt_identity=attempt,
        matched_pair=matched_pair,
        matched_arm=arm,
        pre_event_signal_plan=pre_plan,
        analysis_signal_plan=analysis_plan,
        partial_fifo_companion=partial_companion,
        partial_fifo_restriction=restriction,
        operating_point=operating,
        base_state=base_state,
        initial_state_perturbation=initial_perturbation,
        raw_pair_member_role=raw_pair_member_role,
        logical_measurement_anchor_eligible=logical_measurement_anchor_eligible,
        network=network,
        initial_densities=initial_densities,
        initial_external_queue=0.0,
        source_arrival_rate=source_arrival,
        pre_event_arrival_rates=pre_arrivals,
        analysis_arrival_rates=analysis_arrivals,
        source_link_ids=SOURCE_ORDER,
        sink_link_ids=SINK_ORDER,
        vehicle_class_ids=VEHICLE_CLASS_ORDER,
        lane_counts=arm.lane_count_by_link,
        queued_runner_id="run_queued_synchronous_network",
        pre_event_state_policy=PRE_EVENT_STATE_POLICY[perturbation_family],
        arrival_only_overlay_verified=True,
        strict_subcritical_eligible=True,
        execution_scope=SOFTWARE_VERIFICATION_FIXTURE,
        execution_authorized=False,
    )
    return execution


def validate_m_core_v02_bound_execution(execution: object) -> None:
    if type(execution) is not BoundQueuedMatchedExecution:
        raise TypeError("execution must be an exact BoundQueuedMatchedExecution")
    BoundQueuedMatchedExecution.__post_init__(execution)


def _validate_pre_event_result_binding(
    execution: BoundQueuedMatchedExecution,
    result: queued_network.QueuedNetworkSimulationResult,
) -> None:
    if type(result) is not queued_network.QueuedNetworkSimulationResult:
        raise TypeError("pre_event_result must be an exact QueuedNetworkSimulationResult")
    queued_network.QueuedNetworkSimulationResult.__post_init__(result)
    _validate_queued_result_network_binding(execution, result, segment_id="PRE_EVENT")
    plan = execution.pre_event_signal_plan
    if result.source_link_ids != SOURCE_ORDER or result.sink_link_ids != SINK_ORDER:
        raise MCoreV02BoundExecutionValidationError("PRE_EVENT external axes drifted")
    if result.class_ids != VEHICLE_CLASS_ORDER or result.link_ids != LINK_ORDER:
        raise MCoreV02BoundExecutionValidationError("PRE_EVENT class or link identity drifted")
    if not np.array_equal(result.times, np.asarray(plan.boundary_times, dtype=np.float64)):
        raise MCoreV02BoundExecutionValidationError("PRE_EVENT absolute boundary clock drifted")
    if not np.array_equal(result.arrival_rates, execution.pre_event_arrival_rates):
        raise MCoreV02BoundExecutionValidationError("PRE_EVENT arrival overlay drifted")
    for link_id in LINK_ORDER:
        if _array_sha256(result.link_densities[link_id][0]) != _array_sha256(
            execution.initial_densities[link_id]
        ):
            raise MCoreV02BoundExecutionValidationError(
                "PRE_EVENT result does not start from the bound t=0 state"
            )
    if float(result.queues[0, 0, 0]).hex() != execution.initial_external_queue.hex():
        raise MCoreV02BoundExecutionValidationError("PRE_EVENT initial queue drifted")
    # Replay validates physical flows.  This extra provenance check binds the
    # observed factor witnesses to the frozen signal-times-event schedule.
    for boundary_index, node_flows in enumerate(result.network_result.node_flow_history):
        model_time = float(result.times[boundary_index])
        expected_event = event_factors_at(
            model_time,
            epsilon=execution.semantic_identity.applied_capacity_event_epsilon,
            recovery_id=execution.semantic_identity.recovery_id,
            event_location_id=execution.semantic_identity.event_location_id,
        )
        node_a = node_flows["A"]
        node_b = node_flows["B"]
        expected_a = np.asarray((expected_event[0], 1.0), dtype=np.float64)
        projected = execution.pre_event_signal_plan.projected_union_grants[boundary_index]
        expected_b = np.asarray(
            tuple(projected[index] * expected_event[index + 2] for index in range(3)),
            dtype=np.float64,
        )
        if not np.array_equal(node_a.movement_capacity_factors, expected_a) or (
            not np.array_equal(node_b.movement_capacity_factors, expected_b)
        ):
            raise MCoreV02BoundExecutionValidationError(
                "PRE_EVENT observed factor witnesses disagree with frozen schedule"
            )


@dataclass(frozen=True, slots=True)
class AnalysisInitialStateBinding:
    semantic_sha256: str
    attempt_sha256: str
    pre_event_result_binding_sha256: str
    analysis_initial_densities: Mapping[str, NDArray[np.float64]]
    analysis_initial_external_queue: float
    analysis_cumulative_admitted_initial: float
    analysis_cumulative_discharged_initial: NDArray[np.float64]
    content_sha256: str

    def __post_init__(self) -> None:
        for field_name in (
            "semantic_sha256",
            "attempt_sha256",
            "pre_event_result_binding_sha256",
            "content_sha256",
        ):
            _hex64(getattr(self, field_name), name=f"analysis_initial.{field_name}")
        queue = _exact_float(
            self.analysis_initial_external_queue,
            name="analysis_initial_external_queue",
        )
        admitted = _exact_float(
            self.analysis_cumulative_admitted_initial,
            name="analysis_cumulative_admitted_initial",
        )
        if admitted.hex() != (0.0).hex():
            raise ValueError("analysis cumulative admitted coordinate must reset to positive zero")
        discharged = _evidence_array(
            self.analysis_cumulative_discharged_initial,
            name="analysis_cumulative_discharged_initial",
            ndim=1,
        )
        if discharged.shape != (2,) or any(
            float(value).hex() != (0.0).hex() for value in discharged
        ):
            raise ValueError(
                "analysis cumulative discharged coordinates must reset to positive zero"
            )
        if type(self.analysis_initial_densities) is not _MAPPING_PROXY_TYPE:
            raise TypeError("analysis_initial_densities must be exact mappingproxy evidence")
        if tuple(self.analysis_initial_densities) != LINK_ORDER:
            raise ValueError("analysis_initial_densities keys and order must equal LINK_ORDER")
        first_density = _evidence_array(
            self.analysis_initial_densities[LINK_ORDER[0]],
            name=f"analysis_initial_densities[{LINK_ORDER[0]}]",
            ndim=1,
        )
        cells_per_link = first_density.size
        if cells_per_link not in {
            4 * refinement for refinement in base_states.GRID_REFINEMENT.values()
        }:
            raise ValueError("analysis initial density grid is not a frozen M-Core grid")
        densities = _freeze_density_mapping(
            self.analysis_initial_densities,
            name="analysis_initial_densities",
            cells_per_link=cells_per_link,
            require_evidence=True,
        )
        expected = _analysis_initial_binding_digest(
            semantic_sha256=self.semantic_sha256,
            pre_event_result_binding_sha256=self.pre_event_result_binding_sha256,
            densities=densities,
            queue=queue,
        )
        if self.content_sha256 != expected:
            raise ValueError("analysis initial-state binding digest drifted")
        object.__setattr__(self, "analysis_initial_densities", densities)
        object.__setattr__(self, "analysis_cumulative_discharged_initial", discharged)


def _analysis_initial_binding_digest(
    *,
    semantic_sha256: str,
    pre_event_result_binding_sha256: str,
    densities: Mapping[str, NDArray[np.float64]],
    queue: float,
) -> str:
    return _sha256(
        _canonical_bytes(
            {
                "semantic_sha256": semantic_sha256,
                "pre_event_result_binding_sha256": pre_event_result_binding_sha256,
                "analysis_initial_density_sha256": _density_sha256(densities),
                "analysis_initial_external_queue_binary64_hex": queue.hex(),
                "analysis_cumulative_admitted_initial_binary64_hex": (0.0).hex(),
                "analysis_cumulative_discharged_initial_binary64_hex": [
                    (0.0).hex(),
                    (0.0).hex(),
                ],
            }
        )
    )


def bind_m_core_v02_analysis_initial_state(
    execution: BoundQueuedMatchedExecution,
    pre_event_result: queued_network.QueuedNetworkSimulationResult,
) -> AnalysisInitialStateBinding:
    """Carry the exact PRE_EVENT terminal state and queue into ANALYSIS.

    Only the analysis cumulative *coordinates* reset to zero.  In particular,
    a nonzero physical external queue is preserved byte-for-byte as a float64
    value and is never cleared at ``t=2``.
    """

    validate_m_core_v02_bound_execution(execution)
    _validate_pre_event_result_binding(execution, pre_event_result)
    terminal_densities, queue = extract_m_core_v02_queued_segment_terminal_state(pre_event_result)
    cells = 4 * base_states.GRID_REFINEMENT[execution.semantic_identity.solver_grid_id]
    densities = _freeze_density_mapping(
        terminal_densities,
        name="pre_event_final_densities",
        cells_per_link=cells,
        require_evidence=True,
    )
    discharged = _readonly(
        np.zeros(2, dtype=np.float64),
        name="analysis_cumulative_discharged_initial",
        ndim=1,
    )
    digest = _analysis_initial_binding_digest(
        semantic_sha256=execution.semantic_identity.content_sha256,
        pre_event_result_binding_sha256=pre_event_result.ordered_identity_binding_sha256,
        densities=densities,
        queue=queue,
    )
    return AnalysisInitialStateBinding(
        semantic_sha256=execution.semantic_identity.content_sha256,
        attempt_sha256=execution.attempt_identity.content_sha256,
        pre_event_result_binding_sha256=pre_event_result.ordered_identity_binding_sha256,
        analysis_initial_densities=densities,
        analysis_initial_external_queue=queue,
        analysis_cumulative_admitted_initial=0.0,
        analysis_cumulative_discharged_initial=discharged,
        content_sha256=digest,
    )


def _validate_pre_to_analysis_initial_binding(
    execution: BoundQueuedMatchedExecution,
    pre_event_result: queued_network.QueuedNetworkSimulationResult,
    analysis_initial_state: AnalysisInitialStateBinding,
) -> None:
    """Validate the direct PRE_EVENT-to-ANALYSIS physical-state handoff."""

    _validate_pre_event_result_binding(execution, pre_event_result)
    if type(analysis_initial_state) is not AnalysisInitialStateBinding:
        raise TypeError("analysis_initial_state must be exact AnalysisInitialStateBinding")
    AnalysisInitialStateBinding.__post_init__(analysis_initial_state)
    if (
        analysis_initial_state.semantic_sha256 != execution.semantic_identity.content_sha256
        or analysis_initial_state.attempt_sha256 != execution.attempt_identity.content_sha256
    ):
        raise ValueError("analysis initial state belongs to a different execution")
    if (
        analysis_initial_state.pre_event_result_binding_sha256
        != pre_event_result.ordered_identity_binding_sha256
    ):
        raise ValueError("analysis initial state does not bind this PRE_EVENT result")
    for link_id in LINK_ORDER:
        if _array_sha256(
            analysis_initial_state.analysis_initial_densities[link_id]
        ) != _array_sha256(pre_event_result.network_result.final_density[link_id]):
            raise ValueError(
                "analysis initial densities do not equal this PRE_EVENT terminal state"
            )
    if (
        analysis_initial_state.analysis_initial_external_queue.hex()
        != float(pre_event_result.queues[-1, 0, 0]).hex()
    ):
        raise ValueError("analysis initial queue does not equal this PRE_EVENT terminal queue")


def run_m_core_v02_pre_event_software_fixture(
    execution: BoundQueuedMatchedExecution,
) -> queued_network.QueuedNetworkSimulationResult:
    """Run only the held object's PRE_EVENT segment as a local software fixture."""

    validate_m_core_v02_bound_execution(execution)
    if execution.execution_scope != SOFTWARE_VERIFICATION_FIXTURE:
        raise MCoreV02FormalExecutionHeld("formal PRE_EVENT execution remains held")
    result = run_m_core_v02_queued_segment_software_adapter(
        canonical_network=execution.network,
        initial_densities=execution.initial_densities,
        lane_counts=execution.lane_counts,
        initial_external_queue=execution.initial_external_queue,
        arrival_rates=execution.pre_event_arrival_rates,
        start_time=0.0,
        segment_id="PRE_EVENT",
    )
    _validate_pre_event_result_binding(execution, result)
    return result


def _validate_analysis_result_binding(
    execution: BoundQueuedMatchedExecution,
    initial: AnalysisInitialStateBinding,
    result: queued_network.QueuedNetworkSimulationResult,
) -> None:
    if type(initial) is not AnalysisInitialStateBinding:
        raise TypeError("analysis_initial_state must be exact AnalysisInitialStateBinding")
    AnalysisInitialStateBinding.__post_init__(initial)
    if (
        initial.semantic_sha256 != execution.semantic_identity.content_sha256
        or initial.attempt_sha256 != execution.attempt_identity.content_sha256
    ):
        raise ValueError("analysis initial state belongs to a different execution")
    if type(result) is not queued_network.QueuedNetworkSimulationResult:
        raise TypeError("analysis_result must be exact QueuedNetworkSimulationResult")
    queued_network.QueuedNetworkSimulationResult.__post_init__(result)
    _validate_queued_result_network_binding(execution, result, segment_id="ANALYSIS")
    plan = execution.analysis_signal_plan
    if result.source_link_ids != SOURCE_ORDER or result.sink_link_ids != SINK_ORDER:
        raise MCoreV02BoundExecutionValidationError("ANALYSIS external axes drifted")
    if result.class_ids != VEHICLE_CLASS_ORDER or result.link_ids != LINK_ORDER:
        raise MCoreV02BoundExecutionValidationError("ANALYSIS class or link identity drifted")
    if not np.array_equal(result.times, np.asarray(plan.boundary_times, dtype=np.float64)):
        raise MCoreV02BoundExecutionValidationError("ANALYSIS absolute boundary clock drifted")
    if not np.array_equal(result.arrival_rates, execution.analysis_arrival_rates):
        raise MCoreV02BoundExecutionValidationError("ANALYSIS arrival overlay drifted")
    for link_id in LINK_ORDER:
        if _array_sha256(result.link_densities[link_id][0]) != _array_sha256(
            initial.analysis_initial_densities[link_id]
        ):
            raise MCoreV02BoundExecutionValidationError(
                "ANALYSIS does not inherit exact PRE_EVENT final densities"
            )
    if float(result.queues[0, 0, 0]).hex() != initial.analysis_initial_external_queue.hex():
        raise MCoreV02BoundExecutionValidationError(
            "ANALYSIS does not inherit the exact PRE_EVENT final external queue"
        )
    for boundary_index, node_flows in enumerate(result.network_result.node_flow_history):
        model_time = float(result.times[boundary_index])
        expected_event = event_factors_at(
            model_time,
            epsilon=execution.semantic_identity.applied_capacity_event_epsilon,
            recovery_id=execution.semantic_identity.recovery_id,
            event_location_id=execution.semantic_identity.event_location_id,
        )
        expected_a = np.asarray((expected_event[0], 1.0), dtype=np.float64)
        projected = plan.projected_union_grants[boundary_index]
        expected_b = np.asarray(
            tuple(projected[index] * expected_event[index + 2] for index in range(3)),
            dtype=np.float64,
        )
        if not np.array_equal(
            node_flows["A"].movement_capacity_factors, expected_a
        ) or not np.array_equal(node_flows["B"].movement_capacity_factors, expected_b):
            raise MCoreV02BoundExecutionValidationError(
                "ANALYSIS observed factors disagree with frozen right-continuous schedule"
            )


def run_m_core_v02_analysis_software_fixture(
    execution: BoundQueuedMatchedExecution,
    pre_event_result: queued_network.QueuedNetworkSimulationResult,
    analysis_initial_state: AnalysisInitialStateBinding,
) -> queued_network.QueuedNetworkSimulationResult:
    """Run ANALYSIS only after directly validating its supplied PRE_EVENT handoff."""

    validate_m_core_v02_bound_execution(execution)
    _validate_pre_to_analysis_initial_binding(
        execution,
        pre_event_result,
        analysis_initial_state,
    )
    result = run_m_core_v02_queued_segment_software_adapter(
        canonical_network=execution.network,
        initial_densities=analysis_initial_state.analysis_initial_densities,
        lane_counts=execution.lane_counts,
        initial_external_queue=analysis_initial_state.analysis_initial_external_queue,
        arrival_rates=execution.analysis_arrival_rates,
        start_time=2.0,
        segment_id="ANALYSIS",
    )
    _validate_analysis_result_binding(execution, analysis_initial_state, result)
    return result


@dataclass(frozen=True, slots=True)
class AnalysisCumulativeFlowEvidence:
    semantic_sha256: str
    interval_count: int
    dt: float
    cumulative_admitted: NDArray[np.float64]
    cumulative_discharged: NDArray[np.float64]
    terminal_dry_run_integrated: bool
    content_sha256: str

    def __post_init__(self) -> None:
        _hex64(self.semantic_sha256, name="cumulative.semantic_sha256")
        count = _exact_int(self.interval_count, name="cumulative.interval_count", minimum=1)
        dt = _exact_float(self.dt, name="cumulative.dt")
        admitted = _evidence_array(
            self.cumulative_admitted,
            name="cumulative_admitted",
            ndim=1,
        )
        discharged = _evidence_array(
            self.cumulative_discharged,
            name="cumulative_discharged",
            ndim=2,
        )
        if admitted.shape != (count + 1,) or discharged.shape != (count + 1, 2):
            raise ValueError("cumulative arrays must expose exactly N+1 boundaries")
        if float(admitted[0]).hex() != (0.0).hex() or any(
            float(value).hex() != (0.0).hex() for value in discharged[0]
        ):
            raise ValueError("analysis cumulative arrays must start from positive zero")
        if np.any(np.diff(admitted) < 0.0) or np.any(np.diff(discharged, axis=0) < 0.0):
            raise ValueError("cumulative flow evidence must be nondecreasing")
        if self.terminal_dry_run_integrated is not False:
            raise ValueError("terminal dry-run flow must never be integrated")
        expected = _sha256(
            _canonical_bytes(
                {
                    "semantic_sha256": self.semantic_sha256,
                    "interval_count": count,
                    "dt_binary64_hex": dt.hex(),
                    "cumulative_admitted_sha256": _array_sha256(admitted),
                    "cumulative_discharged_sha256": _array_sha256(discharged),
                    "terminal_dry_run_integrated": False,
                }
            )
        )
        if self.content_sha256 != expected:
            raise ValueError("cumulative flow evidence digest drifted")
        object.__setattr__(self, "cumulative_admitted", admitted)
        object.__setattr__(self, "cumulative_discharged", discharged)


def accumulate_m_core_v02_interval_rates_fsum(
    interval_rates: NDArray[np.float64],
    *,
    dt: float,
) -> NDArray[np.float64]:
    """Return exact binary64 ``N+1`` prefixes using one shared ``math.fsum`` rule."""

    rates = _readonly(interval_rates, name="interval_rates", ndim=2)
    time_step = _exact_float(dt, name="dt")
    if time_step <= 0.0 or np.any(rates < 0.0):
        raise ValueError("dt must be positive and interval rates must be non-negative")
    cumulative = np.empty((rates.shape[0] + 1, rates.shape[1]), dtype=np.float64)
    cumulative[0] = 0.0
    for boundary in range(1, rates.shape[0] + 1):
        for component in range(rates.shape[1]):
            cumulative[boundary, component] = math.fsum(
                time_step * float(rate) for rate in rates[:boundary, component]
            )
    return _readonly(cumulative, name="cumulative_interval_rates", ndim=2)


def accumulate_m_core_v02_analysis_cumulative_flows(
    execution: BoundQueuedMatchedExecution,
    admitted_interval_rates: NDArray[np.float64],
    sink_discharge_interval_rates: NDArray[np.float64],
) -> AnalysisCumulativeFlowEvidence:
    """Accumulate exactly N analysis intervals with ``math.fsum``."""

    validate_m_core_v02_bound_execution(execution)
    admitted_rates = _readonly(
        admitted_interval_rates,
        name="admitted_interval_rates",
        ndim=1,
    )
    discharged_rates = _readonly(
        sink_discharge_interval_rates,
        name="sink_discharge_interval_rates",
        ndim=2,
    )
    count = execution.analysis_signal_plan.step_count
    if admitted_rates.shape != (count,) or discharged_rates.shape != (count, 2):
        raise ValueError("analysis accumulation accepts exactly N interval rates, not N+1")
    if np.any(admitted_rates < 0.0) or np.any(discharged_rates < 0.0):
        raise ValueError("interval rates must be non-negative")
    dt = execution.network.dt
    admitted_prefixes = accumulate_m_core_v02_interval_rates_fsum(
        np.ascontiguousarray(admitted_rates[:, None], dtype=np.float64),
        dt=dt,
    )
    frozen_admitted = _readonly(
        np.ascontiguousarray(admitted_prefixes[:, 0], dtype=np.float64),
        name="cumulative_admitted",
        ndim=1,
    )
    frozen_discharged = accumulate_m_core_v02_interval_rates_fsum(
        discharged_rates,
        dt=dt,
    )
    payload = {
        "semantic_sha256": execution.semantic_identity.content_sha256,
        "interval_count": count,
        "dt_binary64_hex": dt.hex(),
        "cumulative_admitted_sha256": _array_sha256(frozen_admitted),
        "cumulative_discharged_sha256": _array_sha256(frozen_discharged),
        "terminal_dry_run_integrated": False,
    }
    return AnalysisCumulativeFlowEvidence(
        semantic_sha256=execution.semantic_identity.content_sha256,
        interval_count=count,
        dt=dt,
        cumulative_admitted=frozen_admitted,
        cumulative_discharged=frozen_discharged,
        terminal_dry_run_integrated=False,
        content_sha256=_sha256(_canonical_bytes(payload)),
    )


def _network_flux_sha256(flows: NetworkFluxResult) -> str:
    if type(flows) is not NetworkFluxResult:
        raise TypeError("flows must be exact NetworkFluxResult")
    NetworkFluxResult.__post_init__(flows)
    node_payload: dict[str, object] = {}
    for node_id in ("A", "B"):
        node = flows.node_flows[node_id]
        result = node.result
        node_payload[node_id] = {
            "node_type": node.node_type,
            "raw_incoming_demands": [float(value).hex() for value in node.raw_incoming_demands],
            "raw_outgoing_supplies": [float(value).hex() for value in node.raw_outgoing_supplies],
            "effective_incoming_demands": [
                float(value).hex() for value in node.effective_incoming_demands
            ],
            "effective_outgoing_supplies": [
                float(value).hex() for value in node.effective_outgoing_supplies
            ],
            "movement_capacity_factors": [
                float(value).hex() for value in node.movement_capacity_factors
            ],
            "movement_flows": [
                float(value).hex()
                for value in np.asarray(result.movement_flows, dtype=np.float64).flat
            ]
            if hasattr(result, "movement_flows")
            else None,
            "incoming_flows": [float(value).hex() for value in result.incoming_flows],
            "outgoing_flows": [float(value).hex() for value in result.outgoing_flows],
        }
    return _sha256(
        _canonical_bytes(
            {
                "time_binary64_hex": flows.time.hex(),
                "link_fluxes": {
                    link_id: [float(value).hex() for value in flows.link_fluxes[link_id]]
                    for link_id in LINK_ORDER
                },
                "source_inflows": {key: value.hex() for key, value in flows.source_inflows.items()},
                "sink_outflows": {key: value.hex() for key, value in flows.sink_outflows.items()},
                "raw_source_demands": {
                    key: value.hex() for key, value in flows.raw_source_demands.items()
                },
                "raw_sink_supplies": {
                    key: value.hex() for key, value in flows.raw_sink_supplies.items()
                },
                "node_flows": node_payload,
            }
        )
    )


def _movement_diagnostic_payload(
    *,
    semantic_sha256: str,
    state_sha256: str,
    boundary_index: int,
    model_time: float,
    external_queue: float,
    terminal_arrival_rate: float,
    source_available_rate: float,
    signal_factors: NDArray[np.float64],
    event_factors: NDArray[np.float64],
    nominal_capacity: NDArray[np.float64],
    demand: NDArray[np.float64],
    capacity: NDArray[np.float64],
    realized_flow: NDArray[np.float64],
    network_flux_sha256: str,
) -> dict[str, object]:
    return {
        "semantic_sha256": semantic_sha256,
        "state_sha256": state_sha256,
        "boundary_index": boundary_index,
        "model_time_binary64_hex": model_time.hex(),
        "external_queue_binary64_hex": external_queue.hex(),
        "terminal_arrival_rate_binary64_hex": terminal_arrival_rate.hex(),
        "source_available_rate_binary64_hex": source_available_rate.hex(),
        "movement_order": [list(pair) for pair in MOVEMENT_ORDER],
        "signal_factors_sha256": _array_sha256(signal_factors),
        "event_factors_sha256": _array_sha256(event_factors),
        "nominal_capacity_sha256": _array_sha256(nominal_capacity),
        "demand_sha256": _array_sha256(demand),
        "exogenous_effective_movement_capacity_sha256": _array_sha256(capacity),
        "realized_flow_sha256": _array_sha256(realized_flow),
        "network_flux_sha256": network_flux_sha256,
        "integrated_into_interval_totals": False,
    }


@dataclass(frozen=True, slots=True)
class MovementBoundaryDiagnostic:
    semantic_sha256: str
    attempt_sha256: str
    state_sha256: str
    boundary_index: int
    model_time: float
    external_queue: float
    terminal_arrival_rate: float
    source_available_rate: float
    movement_order: tuple[tuple[str, str], ...]
    signal_factors: NDArray[np.float64]
    event_factors: NDArray[np.float64]
    nominal_movement_capacity: NDArray[np.float64]
    demand: NDArray[np.float64]
    exogenous_effective_movement_capacity: NDArray[np.float64]
    realized_flow: NDArray[np.float64]
    network_flows: NetworkFluxResult
    network_flux_sha256: str
    integrated_into_interval_totals: bool
    scientific_result_payload_sha256: str
    attempt_artifact_sha256: str

    def __post_init__(self) -> None:
        for name in (
            "semantic_sha256",
            "attempt_sha256",
            "state_sha256",
            "network_flux_sha256",
            "scientific_result_payload_sha256",
            "attempt_artifact_sha256",
        ):
            _hex64(getattr(self, name), name=f"diagnostic.{name}")
        index = _exact_int(self.boundary_index, name="diagnostic.boundary_index")
        model_time = _exact_float(self.model_time, name="diagnostic.model_time")
        queue = _exact_float(self.external_queue, name="diagnostic.external_queue")
        arrival = _exact_float(
            self.terminal_arrival_rate,
            name="diagnostic.terminal_arrival_rate",
        )
        available = _exact_float(
            self.source_available_rate,
            name="diagnostic.source_available_rate",
        )
        if type(self.movement_order) is not tuple or self.movement_order != MOVEMENT_ORDER:
            raise ValueError("diagnostic movement order drifted")
        arrays: dict[str, NDArray[np.float64]] = {}
        for name in (
            "signal_factors",
            "event_factors",
            "nominal_movement_capacity",
            "demand",
            "exogenous_effective_movement_capacity",
            "realized_flow",
        ):
            array = _evidence_array(getattr(self, name), name=f"diagnostic.{name}", ndim=1)
            if array.shape != (5,) or np.any(array < 0.0):
                raise ValueError(f"diagnostic.{name} shape or range drifted")
            arrays[name] = array
        if not np.array_equal(
            arrays["exogenous_effective_movement_capacity"],
            arrays["nominal_movement_capacity"]
            * arrays["signal_factors"]
            * arrays["event_factors"],
        ):
            raise ValueError("K is not exactly nominal times signal times event")
        if np.any(arrays["signal_factors"] > 1.0) or np.any(arrays["event_factors"] > 1.0):
            raise ValueError("diagnostic signal and event factors must lie in [0, 1]")
        nominal_off = np.asarray((0.5, 0.5, 0.0, 0.25, 0.25), dtype=np.float64)
        nominal_on = np.asarray((0.5, 0.5, 0.25, 0.0, 0.25), dtype=np.float64)
        if np.array_equal(arrays["nominal_movement_capacity"], nominal_off):
            dormant_index = 2
        elif np.array_equal(arrays["nominal_movement_capacity"], nominal_on):
            dormant_index = 3
        else:
            raise ValueError("diagnostic nominal movement capacities drifted")
        if np.any(arrays["realized_flow"] > arrays["demand"] + MOVEMENT_PHYSICAL_INVARIANT_ATOL):
            raise ValueError("realized movement flow exceeds demand")
        if np.any(
            arrays["realized_flow"]
            > arrays["exogenous_effective_movement_capacity"] + MOVEMENT_PHYSICAL_INVARIANT_ATOL
        ):
            raise ValueError("realized movement flow exceeds exogenous effective movement capacity")
        for block_name in (
            "demand",
            "exogenous_effective_movement_capacity",
            "realized_flow",
        ):
            if float(arrays[block_name][dormant_index]).hex() != (0.0).hex():
                raise ValueError("alpha-conditioned dormant movement must be exact positive zero")
        if (
            float(arrays["nominal_movement_capacity"][dormant_index]).hex() != (0.0).hex()
            or float(arrays["signal_factors"][dormant_index]).hex() != (0.0).hex()
        ):
            raise ValueError("dormant nominal capacity and signal factor must be positive zero")
        if arrays["event_factors"][1] != 1.0:
            raise ValueError("FEEDBACK_RETURN-to-TRUNK has no direct event and must remain unity")
        if self.integrated_into_interval_totals is not False:
            raise ValueError("boundary diagnostic must not itself be integrated")
        if type(self.network_flows) is not NetworkFluxResult:
            raise TypeError("network_flows must be exact NetworkFluxResult")
        NetworkFluxResult.__post_init__(self.network_flows)
        if _network_flux_sha256(self.network_flows) != self.network_flux_sha256:
            raise ValueError("network flux evidence digest drifted")
        payload = _movement_diagnostic_payload(
            semantic_sha256=self.semantic_sha256,
            state_sha256=self.state_sha256,
            boundary_index=index,
            model_time=model_time,
            external_queue=queue,
            terminal_arrival_rate=arrival,
            source_available_rate=available,
            signal_factors=arrays["signal_factors"],
            event_factors=arrays["event_factors"],
            nominal_capacity=arrays["nominal_movement_capacity"],
            demand=arrays["demand"],
            capacity=arrays["exogenous_effective_movement_capacity"],
            realized_flow=arrays["realized_flow"],
            network_flux_sha256=self.network_flux_sha256,
        )
        scientific = _sha256(_canonical_bytes(payload))
        if scientific != self.scientific_result_payload_sha256:
            raise ValueError("scientific result payload digest drifted")
        attempt_artifact = _sha256(
            _canonical_bytes(
                {
                    "semantic_sha256": self.semantic_sha256,
                    "attempt_sha256": self.attempt_sha256,
                    "scientific_result_payload_sha256": scientific,
                }
            )
        )
        if attempt_artifact != self.attempt_artifact_sha256:
            raise ValueError("attempt artifact digest drifted")


def _compute_analysis_boundary_diagnostic(
    execution: BoundQueuedMatchedExecution,
    densities: Mapping[str, NDArray[np.float64]],
    *,
    external_queue: float,
    boundary_index: int,
    terminal_arrival_rate: float,
    validate_execution: bool,
) -> MovementBoundaryDiagnostic:
    """Compute one ANALYSIS boundary D/K/F record without state advancement."""

    if type(validate_execution) is not bool:
        raise TypeError("validate_execution must be exact bool")
    if validate_execution:
        validate_m_core_v02_bound_execution(execution)
    index = _exact_int(boundary_index, name="boundary_index")
    plan = execution.analysis_signal_plan
    if index > plan.step_count:
        raise ValueError("boundary_index must lie in the ANALYSIS N+1 boundary range")
    queue = _exact_float(external_queue, name="external_queue")
    arrival = _exact_float(terminal_arrival_rate, name="terminal_arrival_rate")
    if arrival.hex() != execution.source_arrival_rate.hex():
        raise ValueError("boundary arrival must equal the bound constant operating level")
    model_time = plan.boundary_times[index]
    if type(model_time) is not float:
        raise TypeError("signal plan boundary time must be exact float")
    cells = 4 * base_states.GRID_REFINEMENT[execution.semantic_identity.solver_grid_id]
    state = _freeze_density_mapping(
        densities,
        name="boundary_densities",
        cells_per_link=cells,
        require_evidence=True,
    )
    available, flows = compute_m_core_v02_terminal_flow_dry_run_core(
        canonical_network=execution.network,
        final_densities=state,
        final_external_queue=queue,
        terminal_arrival_rate=arrival,
        model_time=model_time,
    )
    node_a = flows.node_flows["A"]
    node_b = flows.node_flows["B"]
    ratios = np.asarray(execution.matched_arm.turning_ratios_in_b_order, dtype=np.float64)
    demand = _readonly(
        np.asarray(
            (
                node_a.raw_incoming_demands[0],
                node_a.raw_incoming_demands[1],
                *(node_b.raw_incoming_demands[0] * ratios),
            ),
            dtype=np.float64,
        ),
        name="movement_demand",
        ndim=1,
    )
    nominal = _readonly(
        np.asarray(
            {
                "MATCHED_RETURN_OFF": (0.5, 0.5, 0.0, 0.25, 0.25),
                "MATCHED_RETURN_ON": (0.5, 0.5, 0.25, 0.0, 0.25),
            }[execution.semantic_identity.topology_id],
            dtype=np.float64,
        ),
        name="nominal_movement_capacity",
        ndim=1,
    )
    projected = plan.projected_union_grants[index]
    signal = _readonly(
        np.asarray((1.0, 1.0, *projected), dtype=np.float64),
        name="signal_factors",
        ndim=1,
    )
    event = _readonly(
        np.asarray(
            event_factors_at(
                model_time,
                epsilon=execution.semantic_identity.applied_capacity_event_epsilon,
                recovery_id=execution.semantic_identity.recovery_id,
                event_location_id=execution.semantic_identity.event_location_id,
            ),
            dtype=np.float64,
        ),
        name="event_factors",
        ndim=1,
    )
    capacity = _readonly(
        nominal * signal * event,
        name="exogenous_effective_movement_capacity",
        ndim=1,
    )
    movement_flows = np.asarray(node_b.result.movement_flows, dtype=np.float64)
    realized = _readonly(
        np.asarray(
            (
                node_a.result.incoming_flows[0],
                node_a.result.incoming_flows[1],
                movement_flows[0, 0],
                movement_flows[0, 1],
                movement_flows[0, 2],
            ),
            dtype=np.float64,
        ),
        name="realized_flow",
        ndim=1,
    )
    observed_factors = np.concatenate(
        (node_a.movement_capacity_factors, node_b.movement_capacity_factors)
    )
    if not np.array_equal(observed_factors, signal * event):
        raise MCoreV02BoundExecutionValidationError(
            "observed node factors do not match the frozen signal-times-event schedule"
        )
    state_sha = _density_sha256(state)
    flow_sha = _network_flux_sha256(flows)
    payload = _movement_diagnostic_payload(
        semantic_sha256=execution.semantic_identity.content_sha256,
        state_sha256=state_sha,
        boundary_index=index,
        model_time=model_time,
        external_queue=queue,
        terminal_arrival_rate=arrival,
        source_available_rate=available,
        signal_factors=signal,
        event_factors=event,
        nominal_capacity=nominal,
        demand=demand,
        capacity=capacity,
        realized_flow=realized,
        network_flux_sha256=flow_sha,
    )
    scientific_sha = _sha256(_canonical_bytes(payload))
    attempt_sha = _sha256(
        _canonical_bytes(
            {
                "semantic_sha256": execution.semantic_identity.content_sha256,
                "attempt_sha256": execution.attempt_identity.content_sha256,
                "scientific_result_payload_sha256": scientific_sha,
            }
        )
    )
    return MovementBoundaryDiagnostic(
        semantic_sha256=execution.semantic_identity.content_sha256,
        attempt_sha256=execution.attempt_identity.content_sha256,
        state_sha256=state_sha,
        boundary_index=index,
        model_time=model_time,
        external_queue=queue,
        terminal_arrival_rate=arrival,
        source_available_rate=available,
        movement_order=MOVEMENT_ORDER,
        signal_factors=signal,
        event_factors=event,
        nominal_movement_capacity=nominal,
        demand=demand,
        exogenous_effective_movement_capacity=capacity,
        realized_flow=realized,
        network_flows=flows,
        network_flux_sha256=flow_sha,
        integrated_into_interval_totals=False,
        scientific_result_payload_sha256=scientific_sha,
        attempt_artifact_sha256=attempt_sha,
    )


def compute_m_core_v02_analysis_boundary_diagnostic(
    execution: BoundQueuedMatchedExecution,
    densities: Mapping[str, NDArray[np.float64]],
    *,
    external_queue: float,
    boundary_index: int,
    terminal_arrival_rate: float,
) -> MovementBoundaryDiagnostic:
    """Compute one ANALYSIS boundary D/K/F record without state advancement."""

    return _compute_analysis_boundary_diagnostic(
        execution,
        densities,
        external_queue=external_queue,
        boundary_index=boundary_index,
        terminal_arrival_rate=terminal_arrival_rate,
        validate_execution=True,
    )


@dataclass(frozen=True, slots=True)
class TerminalBoundaryDryRun:
    segment_id: str
    boundary_index: int
    model_time: float
    final_densities: Mapping[str, NDArray[np.float64]]
    final_external_queue: float
    terminal_arrival_rate: float
    diagnostic: MovementBoundaryDiagnostic
    density_state_advanced: bool
    external_queue_advanced: bool
    cumulative_ledgers_advanced: bool
    terminal_flux_integrated: bool
    scientific_result_payload_sha256: str
    attempt_artifact_sha256: str

    def __post_init__(self) -> None:
        if type(self.segment_id) is not str or self.segment_id != "ANALYSIS":
            raise ValueError("terminal dry-run is defined only for ANALYSIS")
        index = _exact_int(self.boundary_index, name="terminal.boundary_index")
        model_time = _exact_float(self.model_time, name="terminal.model_time")
        queue = _exact_float(self.final_external_queue, name="terminal.final_external_queue")
        arrival = _exact_float(self.terminal_arrival_rate, name="terminal.arrival_rate")
        if type(self.diagnostic) is not MovementBoundaryDiagnostic:
            raise TypeError("terminal diagnostic must be exact MovementBoundaryDiagnostic")
        MovementBoundaryDiagnostic.__post_init__(self.diagnostic)
        if (
            self.diagnostic.boundary_index != index
            or self.diagnostic.model_time.hex() != model_time.hex()
            or self.diagnostic.external_queue.hex() != queue.hex()
            or self.diagnostic.terminal_arrival_rate.hex() != arrival.hex()
        ):
            raise ValueError("terminal wrapper and movement diagnostic disagree")
        if type(self.final_densities) is not _MAPPING_PROXY_TYPE:
            raise TypeError("terminal final_densities must be exact mappingproxy")
        if tuple(self.final_densities) != LINK_ORDER:
            raise ValueError("terminal final_densities keys and order must equal LINK_ORDER")
        first_density = _evidence_array(
            self.final_densities[LINK_ORDER[0]],
            name=f"terminal.final_densities[{LINK_ORDER[0]}]",
            ndim=1,
        )
        cells_per_link = first_density.size
        if cells_per_link not in {
            4 * refinement for refinement in base_states.GRID_REFINEMENT.values()
        }:
            raise ValueError("terminal density grid is not a frozen M-Core grid")
        densities = _freeze_density_mapping(
            self.final_densities,
            name="terminal.final_densities",
            cells_per_link=cells_per_link,
            require_evidence=True,
        )
        if _density_sha256(densities) != self.diagnostic.state_sha256:
            raise ValueError("terminal density state binding drifted")
        if any(
            value is not False
            for value in (
                self.density_state_advanced,
                self.external_queue_advanced,
                self.cumulative_ledgers_advanced,
                self.terminal_flux_integrated,
            )
        ):
            raise ValueError("terminal dry-run must advance and integrate nothing")
        if (
            self.scientific_result_payload_sha256
            != self.diagnostic.scientific_result_payload_sha256
            or self.attempt_artifact_sha256 != self.diagnostic.attempt_artifact_sha256
        ):
            raise ValueError("terminal result identities drifted")
        object.__setattr__(self, "final_densities", densities)


def compute_m_core_v02_terminal_boundary_dry_run(
    execution: BoundQueuedMatchedExecution,
    final_densities: Mapping[str, NDArray[np.float64]],
    *,
    final_external_queue: float,
    terminal_arrival_rate: float,
) -> TerminalBoundaryDryRun:
    """Compute the ANALYSIS ``t_N=10`` flux without calling ``step``."""

    validate_m_core_v02_bound_execution(execution)
    cells = 4 * base_states.GRID_REFINEMENT[execution.semantic_identity.solver_grid_id]
    state = _freeze_density_mapping(
        final_densities,
        name="final_densities",
        cells_per_link=cells,
        require_evidence=True,
    )
    diagnostic = compute_m_core_v02_analysis_boundary_diagnostic(
        execution,
        state,
        external_queue=final_external_queue,
        boundary_index=execution.analysis_signal_plan.step_count,
        terminal_arrival_rate=terminal_arrival_rate,
    )
    if diagnostic.model_time != 10.0:
        raise MCoreV02BoundExecutionValidationError("ANALYSIS terminal time must equal 10")
    return TerminalBoundaryDryRun(
        segment_id="ANALYSIS",
        boundary_index=execution.analysis_signal_plan.step_count,
        model_time=diagnostic.model_time,
        final_densities=state,
        final_external_queue=final_external_queue,
        terminal_arrival_rate=terminal_arrival_rate,
        diagnostic=diagnostic,
        density_state_advanced=False,
        external_queue_advanced=False,
        cumulative_ledgers_advanced=False,
        terminal_flux_integrated=False,
        scientific_result_payload_sha256=diagnostic.scientific_result_payload_sha256,
        attempt_artifact_sha256=diagnostic.attempt_artifact_sha256,
    )


def _outcome_scientific_payload(
    *,
    semantic_sha256: str,
    pre_event_result_sha256: str,
    analysis_initial_sha256: str,
    analysis_result_sha256: str,
    cumulative_sha256: str,
    diagnostics: tuple[MovementBoundaryDiagnostic, ...],
) -> dict[str, object]:
    return {
        "semantic_sha256": semantic_sha256,
        "pre_event_result_binding_sha256": pre_event_result_sha256,
        "analysis_initial_state_binding_sha256": analysis_initial_sha256,
        "analysis_result_binding_sha256": analysis_result_sha256,
        "analysis_cumulative_flow_sha256": cumulative_sha256,
        "analysis_boundary_scientific_result_payload_sha256": [
            item.scientific_result_payload_sha256 for item in diagnostics
        ],
    }


@dataclass(frozen=True, slots=True)
class SoftwareVerificationExecutionOutcome:
    semantic_sha256: str
    attempt_sha256: str
    pre_event_result: queued_network.QueuedNetworkSimulationResult
    analysis_initial_state: AnalysisInitialStateBinding
    analysis_result: queued_network.QueuedNetworkSimulationResult
    analysis_cumulative_flow: AnalysisCumulativeFlowEvidence
    analysis_boundary_diagnostics: tuple[MovementBoundaryDiagnostic, ...]
    terminal_boundary: TerminalBoundaryDryRun
    scientific_result_payload_sha256: str
    attempt_artifact_sha256: str
    execution_scope: str
    execution_authorized: bool

    def __post_init__(self) -> None:
        _hex64(self.semantic_sha256, name="outcome.semantic_sha256")
        _hex64(self.attempt_sha256, name="outcome.attempt_sha256")
        if type(self.pre_event_result) is not queued_network.QueuedNetworkSimulationResult:
            raise TypeError("outcome PRE_EVENT result must be exact")
        if type(self.analysis_initial_state) is not AnalysisInitialStateBinding:
            raise TypeError("outcome analysis initial-state binding must be exact")
        AnalysisInitialStateBinding.__post_init__(self.analysis_initial_state)
        if (
            self.analysis_initial_state.semantic_sha256 != self.semantic_sha256
            or self.analysis_initial_state.attempt_sha256 != self.attempt_sha256
        ):
            raise ValueError("outcome analysis initial state identity drifted")
        if type(self.analysis_result) is not queued_network.QueuedNetworkSimulationResult:
            raise TypeError("outcome ANALYSIS result must be exact")
        if type(self.analysis_cumulative_flow) is not AnalysisCumulativeFlowEvidence:
            raise TypeError("outcome cumulative flow must be exact")
        AnalysisCumulativeFlowEvidence.__post_init__(self.analysis_cumulative_flow)
        if self.analysis_cumulative_flow.semantic_sha256 != self.semantic_sha256:
            raise ValueError("outcome cumulative flow semantic identity drifted")
        if type(self.analysis_boundary_diagnostics) is not tuple:
            raise TypeError("analysis_boundary_diagnostics must be an exact tuple")
        diagnostics = self.analysis_boundary_diagnostics
        if len(diagnostics) != self.analysis_result.times.size:
            raise ValueError("analysis diagnostics must contain exactly N+1 boundaries")
        for index, diagnostic in enumerate(diagnostics):
            if type(diagnostic) is not MovementBoundaryDiagnostic:
                raise TypeError("analysis boundary diagnostics must be exact")
            MovementBoundaryDiagnostic.__post_init__(diagnostic)
            if (
                diagnostic.semantic_sha256 != self.semantic_sha256
                or diagnostic.attempt_sha256 != self.attempt_sha256
            ):
                raise ValueError("outcome boundary diagnostic identity drifted")
            if diagnostic.boundary_index != index or diagnostic.model_time != float(
                self.analysis_result.times[index]
            ):
                raise ValueError("analysis diagnostic clock or order drifted")
        if type(self.terminal_boundary) is not TerminalBoundaryDryRun:
            raise TypeError("terminal_boundary must be exact")
        TerminalBoundaryDryRun.__post_init__(self.terminal_boundary)
        if diagnostics[-1] is not self.terminal_boundary.diagnostic:
            raise ValueError("last N+1 diagnostic must be the terminal dry-run")
        payload = _outcome_scientific_payload(
            semantic_sha256=self.semantic_sha256,
            pre_event_result_sha256=self.pre_event_result.ordered_identity_binding_sha256,
            analysis_initial_sha256=self.analysis_initial_state.content_sha256,
            analysis_result_sha256=self.analysis_result.ordered_identity_binding_sha256,
            cumulative_sha256=self.analysis_cumulative_flow.content_sha256,
            diagnostics=diagnostics,
        )
        scientific = _sha256(_canonical_bytes(payload))
        if (
            type(self.scientific_result_payload_sha256) is not str
            or scientific != self.scientific_result_payload_sha256
        ):
            raise ValueError("outcome scientific result payload digest drifted")
        attempt_artifact = _sha256(
            _canonical_bytes(
                {
                    "semantic_sha256": self.semantic_sha256,
                    "attempt_sha256": self.attempt_sha256,
                    "scientific_result_payload_sha256": scientific,
                }
            )
        )
        if (
            type(self.attempt_artifact_sha256) is not str
            or attempt_artifact != self.attempt_artifact_sha256
        ):
            raise ValueError("outcome attempt artifact digest drifted")
        if type(self.execution_scope) is not str or (
            self.execution_scope != SOFTWARE_VERIFICATION_FIXTURE
        ):
            raise MCoreV02FormalExecutionHeld("outcome scope must remain software fixture")
        if self.execution_authorized is not False:
            raise ValueError("software-verification outcome cannot authorize research execution")


def assemble_m_core_v02_software_verification_outcome(
    execution: BoundQueuedMatchedExecution,
    *,
    pre_event_result: queued_network.QueuedNetworkSimulationResult,
    analysis_initial_state: AnalysisInitialStateBinding,
    analysis_result: queued_network.QueuedNetworkSimulationResult,
    analysis_cumulative_flow: AnalysisCumulativeFlowEvidence,
    analysis_boundary_diagnostics: tuple[MovementBoundaryDiagnostic, ...],
    terminal_boundary: TerminalBoundaryDryRun,
) -> SoftwareVerificationExecutionOutcome:
    """Assemble and fully cross-validate one successful software-fixture outcome."""

    validate_m_core_v02_bound_execution(execution)
    if type(pre_event_result) is not queued_network.QueuedNetworkSimulationResult:
        raise TypeError("pre_event_result must be an exact QueuedNetworkSimulationResult")
    queued_network.QueuedNetworkSimulationResult.__post_init__(pre_event_result)
    if type(analysis_initial_state) is not AnalysisInitialStateBinding:
        raise TypeError("analysis_initial_state must be an exact AnalysisInitialStateBinding")
    AnalysisInitialStateBinding.__post_init__(analysis_initial_state)
    if type(analysis_result) is not queued_network.QueuedNetworkSimulationResult:
        raise TypeError("analysis_result must be an exact QueuedNetworkSimulationResult")
    queued_network.QueuedNetworkSimulationResult.__post_init__(analysis_result)
    if type(analysis_cumulative_flow) is not AnalysisCumulativeFlowEvidence:
        raise TypeError("analysis_cumulative_flow must be exact AnalysisCumulativeFlowEvidence")
    AnalysisCumulativeFlowEvidence.__post_init__(analysis_cumulative_flow)
    if type(analysis_boundary_diagnostics) is not tuple:
        raise TypeError("analysis_boundary_diagnostics must be an exact tuple")
    for diagnostic in analysis_boundary_diagnostics:
        if type(diagnostic) is not MovementBoundaryDiagnostic:
            raise TypeError("analysis boundary diagnostics must be exact")
        MovementBoundaryDiagnostic.__post_init__(diagnostic)
    if type(terminal_boundary) is not TerminalBoundaryDryRun:
        raise TypeError("terminal_boundary must be exact TerminalBoundaryDryRun")
    TerminalBoundaryDryRun.__post_init__(terminal_boundary)
    payload = _outcome_scientific_payload(
        semantic_sha256=execution.semantic_identity.content_sha256,
        pre_event_result_sha256=pre_event_result.ordered_identity_binding_sha256,
        analysis_initial_sha256=analysis_initial_state.content_sha256,
        analysis_result_sha256=analysis_result.ordered_identity_binding_sha256,
        cumulative_sha256=analysis_cumulative_flow.content_sha256,
        diagnostics=analysis_boundary_diagnostics,
    )
    scientific = _sha256(_canonical_bytes(payload))
    attempt_artifact = _sha256(
        _canonical_bytes(
            {
                "semantic_sha256": execution.semantic_identity.content_sha256,
                "attempt_sha256": execution.attempt_identity.content_sha256,
                "scientific_result_payload_sha256": scientific,
            }
        )
    )
    outcome = SoftwareVerificationExecutionOutcome(
        semantic_sha256=execution.semantic_identity.content_sha256,
        attempt_sha256=execution.attempt_identity.content_sha256,
        pre_event_result=pre_event_result,
        analysis_initial_state=analysis_initial_state,
        analysis_result=analysis_result,
        analysis_cumulative_flow=analysis_cumulative_flow,
        analysis_boundary_diagnostics=analysis_boundary_diagnostics,
        terminal_boundary=terminal_boundary,
        scientific_result_payload_sha256=scientific,
        attempt_artifact_sha256=attempt_artifact,
        execution_scope=SOFTWARE_VERIFICATION_FIXTURE,
        execution_authorized=False,
    )
    validate_m_core_v02_software_verification_outcome(execution, outcome)
    return outcome


def run_m_core_v02_two_segment_software_fixture(
    execution: BoundQueuedMatchedExecution,
) -> SoftwareVerificationExecutionOutcome:
    """Run PRE_EVENT and ANALYSIS with exact state/queue handoff.

    This entry point is deliberately named and identity-bound as a software
    verification fixture.  It is not a research-campaign dispatcher.
    """

    validate_m_core_v02_bound_execution(execution)
    pre_result = run_m_core_v02_pre_event_software_fixture(execution)
    analysis_initial = bind_m_core_v02_analysis_initial_state(execution, pre_result)
    analysis_result = run_m_core_v02_analysis_software_fixture(
        execution,
        pre_result,
        analysis_initial,
    )
    cumulative = accumulate_m_core_v02_analysis_cumulative_flows(
        execution,
        np.asarray(analysis_result.admitted_rates[:, 0, 0], dtype=np.float64),
        np.asarray(analysis_result.sink_discharge_rates[:, :, 0], dtype=np.float64),
    )
    diagnostics: list[MovementBoundaryDiagnostic] = []
    for boundary_index in range(execution.analysis_signal_plan.step_count):
        state = MappingProxyType(
            {
                link_id: analysis_result.link_densities[link_id][boundary_index]
                for link_id in LINK_ORDER
            }
        )
        diagnostic = _compute_analysis_boundary_diagnostic(
            execution,
            state,
            external_queue=float(analysis_result.queues[boundary_index, 0, 0]),
            boundary_index=boundary_index,
            terminal_arrival_rate=execution.source_arrival_rate,
            validate_execution=False,
        )
        observed_a = analysis_result.network_result.node_flow_history[boundary_index]["A"]
        observed_b = analysis_result.network_result.node_flow_history[boundary_index]["B"]
        observed_realized = np.asarray(
            (
                observed_a.result.incoming_flows[0],
                observed_a.result.incoming_flows[1],
                observed_b.result.movement_flows[0, 0],
                observed_b.result.movement_flows[0, 1],
                observed_b.result.movement_flows[0, 2],
            ),
            dtype=np.float64,
        )
        if not np.array_equal(diagnostic.realized_flow, observed_realized):
            raise MCoreV02BoundExecutionValidationError(
                "analysis D/K/F dry reconstruction disagrees with the actual interval flow"
            )
        diagnostics.append(diagnostic)
    final_state = MappingProxyType(
        {link_id: analysis_result.link_densities[link_id][-1] for link_id in LINK_ORDER}
    )
    terminal = compute_m_core_v02_terminal_boundary_dry_run(
        execution,
        final_state,
        final_external_queue=float(analysis_result.queues[-1, 0, 0]),
        terminal_arrival_rate=execution.source_arrival_rate,
    )
    diagnostics.append(terminal.diagnostic)
    diagnostics_tuple = tuple(diagnostics)
    return assemble_m_core_v02_software_verification_outcome(
        execution,
        pre_event_result=pre_result,
        analysis_initial_state=analysis_initial,
        analysis_result=analysis_result,
        analysis_cumulative_flow=cumulative,
        analysis_boundary_diagnostics=diagnostics_tuple,
        terminal_boundary=terminal,
    )


def validate_m_core_v02_software_verification_outcome(
    execution: BoundQueuedMatchedExecution,
    outcome: SoftwareVerificationExecutionOutcome,
) -> None:
    validate_m_core_v02_bound_execution(execution)
    if type(outcome) is not SoftwareVerificationExecutionOutcome:
        raise TypeError("outcome must be exact SoftwareVerificationExecutionOutcome")
    SoftwareVerificationExecutionOutcome.__post_init__(outcome)
    if (
        outcome.semantic_sha256 != execution.semantic_identity.content_sha256
        or outcome.attempt_sha256 != execution.attempt_identity.content_sha256
    ):
        raise ValueError("outcome belongs to another semantic or attempt identity")
    _validate_pre_to_analysis_initial_binding(
        execution,
        outcome.pre_event_result,
        outcome.analysis_initial_state,
    )
    _validate_analysis_result_binding(
        execution,
        outcome.analysis_initial_state,
        outcome.analysis_result,
    )
    expected_cumulative = accumulate_m_core_v02_analysis_cumulative_flows(
        execution,
        np.asarray(outcome.analysis_result.admitted_rates[:, 0, 0], dtype=np.float64),
        np.asarray(outcome.analysis_result.sink_discharge_rates[:, :, 0], dtype=np.float64),
    )
    if (
        outcome.analysis_cumulative_flow.content_sha256 != expected_cumulative.content_sha256
        or not np.array_equal(
            outcome.analysis_cumulative_flow.cumulative_admitted,
            expected_cumulative.cumulative_admitted,
        )
        or not np.array_equal(
            outcome.analysis_cumulative_flow.cumulative_discharged,
            expected_cumulative.cumulative_discharged,
        )
    ):
        raise ValueError("analysis cumulative evidence disagrees with interval trajectories")
    count = execution.analysis_signal_plan.step_count
    for boundary_index, observed in enumerate(outcome.analysis_boundary_diagnostics):
        state = MappingProxyType(
            {
                link_id: outcome.analysis_result.link_densities[link_id][boundary_index]
                for link_id in LINK_ORDER
            }
        )
        expected = _compute_analysis_boundary_diagnostic(
            execution,
            state,
            external_queue=float(outcome.analysis_result.queues[boundary_index, 0, 0]),
            boundary_index=boundary_index,
            terminal_arrival_rate=execution.source_arrival_rate,
            validate_execution=False,
        )
        if (
            observed.scientific_result_payload_sha256 != expected.scientific_result_payload_sha256
            or observed.attempt_artifact_sha256 != expected.attempt_artifact_sha256
            or observed.network_flux_sha256 != expected.network_flux_sha256
        ):
            raise ValueError(
                f"analysis boundary diagnostic[{boundary_index}] disagrees with trajectory"
            )
    final_state = outcome.analysis_result.network_result.final_density
    if (
        any(
            _array_sha256(outcome.terminal_boundary.final_densities[link_id])
            != _array_sha256(final_state[link_id])
            for link_id in LINK_ORDER
        )
        or outcome.terminal_boundary.final_external_queue.hex()
        != float(outcome.analysis_result.queues[count, 0, 0]).hex()
    ):
        raise ValueError("terminal dry-run does not bind the ANALYSIS final density and queue")


def validate_m_core_v02_arrival_only_overlay(
    lower: BoundQueuedMatchedExecution,
    upper: BoundQueuedMatchedExecution,
) -> None:
    """Verify that two operating-point variants differ only in SOURCE arrival."""

    validate_m_core_v02_bound_execution(lower)
    validate_m_core_v02_bound_execution(upper)
    left = lower.semantic_identity
    right = upper.semantic_identity
    invariant_fields = (
        "contract_sha256",
        "topology_id",
        "solver_grid_id",
        "perturbation_family",
        "base_state_id",
        "direction_id",
        "epsilon_label",
        "epsilon_milli",
        "epsilon",
        "applied_capacity_event_epsilon",
        "event_location_id",
        "recovery_id",
        "event_context_id",
        "restriction_structure_id",
        "roster_execution_unit_id",
        "roster_parent_pair_id",
        "roster_canonical_scenario_id",
        "roster_row_content_sha256",
        "pre_event_signal_plan_sha256",
        "analysis_signal_plan_sha256",
        "pre_event_union_controller_sha256",
        "analysis_union_controller_sha256",
        "initial_state_content_sha256",
    )
    for field_name in invariant_fields:
        left_value = getattr(left, field_name)
        right_value = getattr(right, field_name)
        if type(left_value) is not type(right_value):
            raise TypeError(f"overlay field {field_name} changed runtime type")
        if type(left_value) is float:
            equal = left_value.hex() == right_value.hex()
        else:
            equal = left_value == right_value
        if not equal:
            raise ValueError(f"operating overlay changed forbidden field {field_name}")
    if left.operating_point_id == right.operating_point_id:
        raise ValueError("arrival-only overlay validation requires two distinct levels")
    if lower.source_arrival_rate.hex() == upper.source_arrival_rate.hex():
        raise ValueError("distinct operating levels unexpectedly share one arrival rate")
    for link_left, link_right in zip(lower.network.links, upper.network.links, strict=True):
        if (
            link_left.link_id != link_right.link_id
            or link_left.length != link_right.length
            or link_left.n_cells != link_right.n_cells
            or link_left.upstream_node != link_right.upstream_node
            or link_left.downstream_node != link_right.downstream_node
            or link_left.fd != link_right.fd
        ):
            raise ValueError("operating overlay changed network or FD identity")
    for node_left, node_right in zip(lower.network.junctions, upper.network.junctions, strict=True):
        if (
            node_left.node_id != node_right.node_id
            or node_left.node_type != node_right.node_type
            or node_left.incoming_links != node_right.incoming_links
            or node_left.outgoing_links != node_right.outgoing_links
            or node_left.turning_ratios != node_right.turning_ratios
            or node_left.priorities != node_right.priorities
        ):
            raise ValueError("operating overlay changed junction identity")
        left_tensor = node_left.mutual_restriction_intervals
        right_tensor = node_right.mutual_restriction_intervals
        if (left_tensor is None) is not (right_tensor is None):
            raise ValueError("operating overlay changed partial-FIFO tensor presence")
        if left_tensor is not None and not np.array_equal(left_tensor, right_tensor):
            raise ValueError("operating overlay changed partial-FIFO union tensor")
        for time in (0.0, 2.0, 4.0, 5.0, 8.0, 10.0):
            if not np.array_equal(node_left.factors_at(time), node_right.factors_at(time)):
                raise ValueError("operating overlay changed signal or event factors")
    for sink_id in SINK_ORDER:
        if lower.network.sink_supplies[sink_id] != upper.network.sink_supplies[sink_id]:
            raise ValueError("operating overlay changed sink supply")


def analytic_pre_event_static_threshold_if_applicable(
    execution: BoundQueuedMatchedExecution,
) -> float | None:
    """Expose epsilon* only for its narrow ON active-service interpretation."""

    validate_m_core_v02_bound_execution(execution)
    semantic = execution.semantic_identity
    if (
        semantic.topology_id == "MATCHED_RETURN_ON"
        and semantic.perturbation_family == "MOVEMENT_CAPACITY_LOSS"
        and semantic.event_location_id in {"FEEDBACK_RETURN", "PRIMARY_EXIT"}
    ):
        return execution.operating_point.static_capacity_loss_threshold
    return None


__all__ = [
    "AnalysisCumulativeFlowEvidence",
    "AnalysisInitialStateBinding",
    "BoundQueuedMatchedExecution",
    "CANONICAL_MATCHED_ROSTER_EXECUTION_COUNT",
    "EVENT_LOCATION_BY_MOVEMENT_INDEX",
    "ExecutionAttemptIdentity",
    "LINK_ORDER",
    "M_CORE_V02_BOUND_EXECUTION_CONFIG_PATH",
    "M_CORE_V02_BOUND_EXECUTION_CONFIG_SHA256",
    "M_CORE_V02_BOUND_EXECUTION_STATUS",
    "PRE_RESULT_ATTEMPT_DIGEST_FIELDS",
    "PRE_RESULT_IDENTITY_PHASE",
    "MCoreV02BoundExecutionConfigurationError",
    "MCoreV02BoundExecutionContract",
    "MCoreV02BoundExecutionValidationError",
    "MCoreV02ExecutionSemanticIdentity",
    "MCoreV02FormalExecutionHeld",
    "MCoreV02OperatingPointExecutionMatrix",
    "MOVEMENT_BLOCK_ORDER",
    "MOVEMENT_PHYSICAL_INVARIANT_ATOL",
    "MOVEMENT_ORDER",
    "MovementBoundaryDiagnostic",
    "MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT",
    "MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT_PER_OPERATING_POINT",
    "OPERATING_POINT_EXPANDED_EXECUTION_COUNT",
    "PRE_EVENT_STATE_POLICY",
    "PRIMARY_OPERATING_POINT_MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT",
    "PRIMARY_OPERATING_POINT_SEMANTIC_EXECUTION_COUNT",
    "PRIMARY_OPERATING_POINT_ID",
    "RAW_PAIR_MEMBER_ROLES",
    "RAW_PAIR_MEMBER_ROLE_BY_PLANNED_GRID_ROLE",
    "REFERENCE_SUPPORT_ONLY_SEMANTIC_EXECUTION_COUNT",
    "SOFTWARE_VERIFICATION_FIXTURE",
    "STRICT_SUBCRITICAL_OPERATING_POINT_ORDER",
    "SUPPORTING_OPERATING_POINTS_MEASUREMENT_SCHEDULED_SEMANTIC_EXECUTION_COUNT",
    "SUPPORTING_OPERATING_POINT_SEMANTIC_EXECUTION_COUNT",
    "SUPPORTING_OPERATING_POINT_IDS",
    "SoftwareVerificationExecutionOutcome",
    "TerminalBoundaryDryRun",
    "VEHICLE_CLASS_ORDER",
    "accumulate_m_core_v02_analysis_cumulative_flows",
    "accumulate_m_core_v02_interval_rates_fsum",
    "analytic_pre_event_static_threshold_if_applicable",
    "assemble_m_core_v02_software_verification_outcome",
    "bind_m_core_v02_analysis_initial_state",
    "capacity_loss_at",
    "compute_m_core_v02_analysis_boundary_diagnostic",
    "compute_m_core_v02_terminal_boundary_dry_run",
    "compute_m_core_v02_terminal_flow_dry_run_core",
    "construct_m_core_v02_bound_execution",
    "construct_m_core_v02_operating_point_execution_matrix",
    "construct_m_core_v02_software_verification_attempt_identity",
    "event_factors_at",
    "extract_m_core_v02_queued_segment_terminal_state",
    "load_m_core_v02_bound_execution_contract",
    "run_m_core_v02_analysis_software_fixture",
    "run_m_core_v02_pre_event_software_fixture",
    "run_m_core_v02_queued_segment_software_adapter",
    "run_m_core_v02_two_segment_software_fixture",
    "validate_m_core_v02_arrival_only_overlay",
    "validate_m_core_v02_bound_execution",
    "validate_m_core_v02_bound_execution_contract",
    "validate_m_core_v02_operating_point_execution_matrix",
    "validate_m_core_v02_queued_segment_software_adapter_result",
    "validate_m_core_v02_software_verification_outcome",
]
