"""Result-neutral M-Core v0.2 union-aware signal-execution contract.

The frozen policy is a single, constant pass-through phase on the three
union movements at road-network junction B.  Topology projection suppresses
the alpha-conditioned dormant movement with exact positive zero.  The timing
values retained here are unreachable mechanical sentinels, not traffic-signal
timing recommendations.  This module runs no research simulation and supports
no empirical, causal, operational-safety or publication-readiness claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_signal_execution.json"
)
M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256 = (
    "d11c21b35ecba8fd76169d75f006ca04e6b72c79e1070cad63bcb06b3e968b06"
)
M_CORE_MATCHED_UNION_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_matched_union_network_development_v0.2.json"
)
M_CORE_MATCHED_UNION_CONFIG_SHA256 = (
    "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957"
)
M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_output_coordinates.json"
)
M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256 = (
    "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce"
)
M_CORE_PHASE1_ROSTER_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_phase1_roster_development_v0.2.json"
)
M_CORE_PHASE1_ROSTER_CONFIG_SHA256 = (
    "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220"
)

M_CORE_V02_SIGNAL_EXECUTION_STATUS = "RESULT_NEUTRAL_SIGNAL_EXECUTION_CONTRACT_EXECUTION_HELD"
TOPOLOGY_ORDER = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
GRID_ORDER = ("G0", "G1", "G2", "G3")
GRID_DT = MappingProxyType({"G0": 0.1, "G1": 0.05, "G2": 0.025, "G3": 0.0125})
SEGMENT_ORDER = ("PRE_EVENT", "ANALYSIS")
EVENT_ONSET = 2.0
EVENT_ONSET_RIGHT_CONTINUOUS = True
SEGMENT_BOUNDS = MappingProxyType({"PRE_EVENT": (0.0, 2.0), "ANALYSIS": (2.0, 10.0)})
SEGMENT_STEP_COUNT = MappingProxyType(
    {
        "PRE_EVENT": MappingProxyType({"G0": 20, "G1": 40, "G2": 80, "G3": 160}),
        "ANALYSIS": MappingProxyType({"G0": 80, "G1": 160, "G2": 320, "G3": 640}),
    }
)
UNION_MOVEMENT_ORDER = (
    ("TRUNK", "FEEDBACK_RETURN"),
    ("TRUNK", "MATCHED_BYPASS"),
    ("TRUNK", "PRIMARY_EXIT"),
)
ACTION_COORDINATE_ORDER = ("SHARED_BRANCH_SERVICE", "PRIMARY_EXIT_SERVICE")
ACTION_COORDINATE_BY_MOVEMENT_INDEX = (
    "SHARED_BRANCH_SERVICE",
    "SHARED_BRANCH_SERVICE",
    "PRIMARY_EXIT_SERVICE",
)
PHASE_ORDER = ("ALL_MOVEMENTS_PASS_THROUGH",)
INITIAL_PHASE_ID = "ALL_MOVEMENTS_PASS_THROUGH"
CANONICAL_CONFLICT_EDGES: tuple[tuple[int, int], ...] = ()
PASS_THROUGH_UNION_GRANT = (1.0, 1.0, 1.0)
ACTION_GRANT = (1.0, 1.0)
MINIMUM_GREEN_SENTINEL = 0.1
YELLOW_SENTINEL = 0.1
ALL_RED_SENTINEL = 0.1
YELLOW_FACTOR_SENTINEL = 0.0

_ACTIVE_INDICES = MappingProxyType({"MATCHED_RETURN_OFF": (1, 2), "MATCHED_RETURN_ON": (0, 2)})
_DORMANT_INDEX = MappingProxyType({"MATCHED_RETURN_OFF": 0, "MATCHED_RETURN_ON": 1})
_PROJECTED_UNION_GRANT = MappingProxyType(
    {
        "MATCHED_RETURN_OFF": (0.0, 1.0, 1.0),
        "MATCHED_RETURN_ON": (1.0, 0.0, 1.0),
    }
)
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_PATH_TYPE = type(Path("."))
_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)


class MCoreV02SignalConfigurationError(ValueError):
    """The byte-bound signal-execution configuration is invalid."""


class MCoreV02SignalValidationError(ValueError):
    """A signal projection, boundary or execution plan drifted."""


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
            raise MCoreV02SignalConfigurationError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _decode_canonical_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02SignalConfigurationError("configuration must be BOM-free LF-only UTF-8")
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MCoreV02SignalConfigurationError(
            "configuration must be one canonical JSON record with one terminal LF"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02SignalConfigurationError("configuration is not valid UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02SignalConfigurationError("configuration is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreV02SignalConfigurationError(f"configuration contains non-finite number {value}")

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise MCoreV02SignalConfigurationError("configuration is not valid JSON") from exc
    if type(document) is not dict:
        raise MCoreV02SignalConfigurationError("configuration root must be an object")
    if _canonical_bytes(document) != raw:
        raise MCoreV02SignalConfigurationError(
            "configuration bytes are not the unique canonical JSON encoding"
        )
    return document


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
        "execution_clock": {
            "boundary_parent_binding_rule": (
                "each_boundary_binds_topology_specific_parent_plan_sha256_and_"
                "topology_independent_union_controller_sha256"
            ),
            "boundary_record_rule": "inclusive_N_plus_1_absolute_model_time_boundaries",
            "event_application_rule": (
                "capacity_event_is_evaluated_right_continuously_at_analysis_boundary_zero_"
                "t_equals_2"
            ),
            "event_onset": EVENT_ONSET,
            "event_onset_semantics": (
                "right_continuous" if EVENT_ONSET_RIGHT_CONTINUOUS else "not_right_continuous"
            ),
            "segment_order": list(SEGMENT_ORDER),
            "segments": {
                segment: {
                    "end_time": SEGMENT_BOUNDS[segment][1],
                    "start_time": SEGMENT_BOUNDS[segment][0],
                }
                for segment in reversed(SEGMENT_ORDER)
            },
            "solver_dt": {grid: GRID_DT[grid] for grid in GRID_ORDER},
            "step_count_by_segment_and_grid": {
                segment: {grid: SEGMENT_STEP_COUNT[segment][grid] for grid in GRID_ORDER}
                for segment in reversed(SEGMENT_ORDER)
            },
            "traffic_state_pairing_semantics": "RUNNER_CONTRACT_REQUIRED",
        },
        "identity_binding": {
            "matched_union_config_path": (
                "configs/mechanisms/m_core_matched_union_network_development_v0.2.json"
            ),
            "matched_union_config_sha256": M_CORE_MATCHED_UNION_CONFIG_SHA256,
            "output_coordinate_config_path": (
                "configs/mechanisms/m_core_v02_output_coordinates.json"
            ),
            "output_coordinate_config_sha256": M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256,
            "phase1_roster_config_path": (
                "configs/mechanisms/m_core_phase1_roster_development_v0.2.json"
            ),
            "phase1_roster_config_sha256": M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
        },
        "projections": {
            "MATCHED_RETURN_OFF": {
                "active_movement_indices": list(_ACTIVE_INDICES["MATCHED_RETURN_OFF"]),
                "dormant_movement_index": _DORMANT_INDEX["MATCHED_RETURN_OFF"],
                "dormant_movement_rule": (
                    "exact_positive_zero_at_every_execution_boundary_and_event_activation_forbidden"
                ),
                "projected_union_grant": list(_PROJECTED_UNION_GRANT["MATCHED_RETURN_OFF"]),
            },
            "MATCHED_RETURN_ON": {
                "active_movement_indices": list(_ACTIVE_INDICES["MATCHED_RETURN_ON"]),
                "dormant_movement_index": _DORMANT_INDEX["MATCHED_RETURN_ON"],
                "dormant_movement_rule": (
                    "exact_positive_zero_at_every_execution_boundary_and_event_activation_forbidden"
                ),
                "projected_union_grant": list(_PROJECTED_UNION_GRANT["MATCHED_RETURN_ON"]),
            },
        },
        "schema_version": "0.2.0",
        "scientific_scope": {
            "domain": "urban_road_traffic_network_signal_control",
            "network_meaning": "road_transportation_network_only",
            "purpose": "result_neutral_union_aware_signal_execution_software_contract",
        },
        "signal_execution": {
            "action_grant": list(ACTION_GRANT),
            "all_execution_boundary_request_value": None,
            "grant_total_variation": 0.0,
            "pass_through_union_grant": list(PASS_THROUGH_UNION_GRANT),
            "switch_accepted_count": 0,
            "switch_attempted_count": 0,
            "switch_completed_count": 0,
            "time_dependence": "constant_at_every_model_time_boundary",
        },
        "signal_identity": {
            "action_coordinate_by_movement_index": list(ACTION_COORDINATE_BY_MOVEMENT_INDEX),
            "action_coordinate_order": list(ACTION_COORDINATE_ORDER),
            "canonical_conflict_edges": [list(edge) for edge in CANONICAL_CONFLICT_EDGES],
            "executable_phase_order": list(PHASE_ORDER),
            "initial_phase_id": INITIAL_PHASE_ID,
            "movement_order": [list(movement) for movement in UNION_MOVEMENT_ORDER],
            "phase_definitions": [
                {
                    "action_indices": [0, 1],
                    "movement_indices": [0, 1, 2],
                    "phase_id": INITIAL_PHASE_ID,
                }
            ],
            "union_controller_identity_excludes": [
                "contract_sha256",
                "topology_id",
                "topology_projection",
                "projected_union_grants",
            ],
            "union_controller_identity_required_equal_across_matched_topologies": True,
        },
        "status": M_CORE_V02_SIGNAL_EXECUTION_STATUS,
        "timing_sentinels": {
            "all_red": ALL_RED_SENTINEL,
            "minimum_green": MINIMUM_GREEN_SENTINEL,
            "operational_meaning_claimed": False,
            "reachability": "unreachable_mechanical_sentinels_under_single_constant_phase",
            "yellow": YELLOW_SENTINEL,
            "yellow_factor": YELLOW_FACTOR_SENTINEL,
        },
    }


def _validate_json_tree(value: object, *, name: str) -> None:
    if value is None or type(value) in {str, bool, int}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise MCoreV02SignalConfigurationError(f"{name} contains a non-finite float")
        if value == 0.0 and math.copysign(1.0, value) < 0.0:
            raise MCoreV02SignalConfigurationError(f"{name} contains negative zero")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _validate_json_tree(item, name=f"{name}[{index}]")
        return
    if type(value) is dict:
        for index, (key, item) in enumerate(value.items()):
            if type(key) is not str:
                raise MCoreV02SignalConfigurationError(
                    f"{name} key[{index}] must be an exact built-in string"
                )
            _validate_json_tree(item, name=f"{name}.{key}")
        return
    raise MCoreV02SignalConfigurationError(
        f"{name} contains a non-JSON or derived value of type {type(value).__name__}"
    )


def _source_project_root() -> Path:
    """Return the source-derived project root without trusting module globals."""

    return Path(__file__).resolve().parents[3]


def _source_path(relative_path: str) -> Path:
    return (_source_project_root() / Path(relative_path)).resolve(strict=True)


def _validate_exact_runtime_value(value: object, expected: object, *, name: str) -> None:
    """Compare a runtime constant only after recursively validating exact types."""

    if expected is None:
        if value is not None:
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} drifted")
        return
    if type(expected) in {str, bool, int}:
        if type(value) is not type(expected) or value != expected:
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} drifted")
        return
    if type(expected) is float:
        if type(value) is not float or not math.isfinite(value):
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} drifted")
        if value == 0.0 and math.copysign(1.0, value) < 0.0:
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} uses negative zero")
        if value != expected:
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} drifted")
        return
    if type(expected) is _PATH_TYPE:
        if type(value) is not _PATH_TYPE or value.resolve(strict=True) != expected:
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} path drifted")
        return
    if type(expected) is tuple:
        if type(value) is not tuple or len(value) != len(expected):
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} drifted")
        for index, (item, expected_item) in enumerate(zip(value, expected, strict=True)):
            _validate_exact_runtime_value(item, expected_item, name=f"{name}[{index}]")
        return
    if type(expected) is _MAPPING_PROXY_TYPE:
        if type(value) is not _MAPPING_PROXY_TYPE:
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} drifted")
        try:
            items = tuple(value.items())
        except Exception as exc:
            raise MCoreV02SignalConfigurationError(
                f"runtime constant {name} mapping could not be inspected"
            ) from exc
        expected_items = tuple(expected.items())
        if len(items) != len(expected_items):
            raise MCoreV02SignalConfigurationError(f"runtime constant {name} drifted")
        for index, ((key, item), (expected_key, expected_item)) in enumerate(
            zip(items, expected_items, strict=True)
        ):
            _validate_exact_runtime_value(key, expected_key, name=f"{name}.key[{index}]")
            _validate_exact_runtime_value(item, expected_item, name=f"{name}.{expected_key}")
        return
    raise RuntimeError(f"unsupported internal runtime-constant type for {name}")


def _validate_runtime_constants() -> None:
    """Fail closed if any signal-control or clock constant drifted from frozen bytes."""

    root = _source_project_root()
    expected_values: tuple[tuple[str, object, object], ...] = (
        ("PROJECT_ROOT", PROJECT_ROOT, root),
        (
            "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH",
            M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH,
            _source_path("configs/mechanisms/m_core_v02_signal_execution.json"),
        ),
        (
            "M_CORE_MATCHED_UNION_CONFIG_PATH",
            M_CORE_MATCHED_UNION_CONFIG_PATH,
            _source_path("configs/mechanisms/m_core_matched_union_network_development_v0.2.json"),
        ),
        (
            "M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH",
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
            _source_path("configs/mechanisms/m_core_v02_output_coordinates.json"),
        ),
        (
            "M_CORE_PHASE1_ROSTER_CONFIG_PATH",
            M_CORE_PHASE1_ROSTER_CONFIG_PATH,
            _source_path("configs/mechanisms/m_core_phase1_roster_development_v0.2.json"),
        ),
        (
            "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256",
            M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
            "d11c21b35ecba8fd76169d75f006ca04e6b72c79e1070cad63bcb06b3e968b06",
        ),
        (
            "M_CORE_MATCHED_UNION_CONFIG_SHA256",
            M_CORE_MATCHED_UNION_CONFIG_SHA256,
            "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957",
        ),
        (
            "M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256",
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256,
            "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce",
        ),
        (
            "M_CORE_PHASE1_ROSTER_CONFIG_SHA256",
            M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
            "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220",
        ),
        (
            "M_CORE_V02_SIGNAL_EXECUTION_STATUS",
            M_CORE_V02_SIGNAL_EXECUTION_STATUS,
            "RESULT_NEUTRAL_SIGNAL_EXECUTION_CONTRACT_EXECUTION_HELD",
        ),
        ("TOPOLOGY_ORDER", TOPOLOGY_ORDER, ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")),
        ("GRID_ORDER", GRID_ORDER, ("G0", "G1", "G2", "G3")),
        (
            "GRID_DT",
            GRID_DT,
            MappingProxyType({"G0": 0.1, "G1": 0.05, "G2": 0.025, "G3": 0.0125}),
        ),
        ("SEGMENT_ORDER", SEGMENT_ORDER, ("PRE_EVENT", "ANALYSIS")),
        ("EVENT_ONSET", EVENT_ONSET, 2.0),
        ("EVENT_ONSET_RIGHT_CONTINUOUS", EVENT_ONSET_RIGHT_CONTINUOUS, True),
        (
            "SEGMENT_BOUNDS",
            SEGMENT_BOUNDS,
            MappingProxyType({"PRE_EVENT": (0.0, 2.0), "ANALYSIS": (2.0, 10.0)}),
        ),
        (
            "SEGMENT_STEP_COUNT",
            SEGMENT_STEP_COUNT,
            MappingProxyType(
                {
                    "PRE_EVENT": MappingProxyType({"G0": 20, "G1": 40, "G2": 80, "G3": 160}),
                    "ANALYSIS": MappingProxyType({"G0": 80, "G1": 160, "G2": 320, "G3": 640}),
                }
            ),
        ),
        (
            "UNION_MOVEMENT_ORDER",
            UNION_MOVEMENT_ORDER,
            (("TRUNK", "FEEDBACK_RETURN"), ("TRUNK", "MATCHED_BYPASS"), ("TRUNK", "PRIMARY_EXIT")),
        ),
        (
            "ACTION_COORDINATE_ORDER",
            ACTION_COORDINATE_ORDER,
            ("SHARED_BRANCH_SERVICE", "PRIMARY_EXIT_SERVICE"),
        ),
        (
            "ACTION_COORDINATE_BY_MOVEMENT_INDEX",
            ACTION_COORDINATE_BY_MOVEMENT_INDEX,
            ("SHARED_BRANCH_SERVICE", "SHARED_BRANCH_SERVICE", "PRIMARY_EXIT_SERVICE"),
        ),
        ("PHASE_ORDER", PHASE_ORDER, ("ALL_MOVEMENTS_PASS_THROUGH",)),
        ("INITIAL_PHASE_ID", INITIAL_PHASE_ID, "ALL_MOVEMENTS_PASS_THROUGH"),
        ("CANONICAL_CONFLICT_EDGES", CANONICAL_CONFLICT_EDGES, ()),
        ("PASS_THROUGH_UNION_GRANT", PASS_THROUGH_UNION_GRANT, (1.0, 1.0, 1.0)),
        ("ACTION_GRANT", ACTION_GRANT, (1.0, 1.0)),
        ("MINIMUM_GREEN_SENTINEL", MINIMUM_GREEN_SENTINEL, 0.1),
        ("YELLOW_SENTINEL", YELLOW_SENTINEL, 0.1),
        ("ALL_RED_SENTINEL", ALL_RED_SENTINEL, 0.1),
        ("YELLOW_FACTOR_SENTINEL", YELLOW_FACTOR_SENTINEL, 0.0),
        (
            "_ACTIVE_INDICES",
            _ACTIVE_INDICES,
            MappingProxyType({"MATCHED_RETURN_OFF": (1, 2), "MATCHED_RETURN_ON": (0, 2)}),
        ),
        (
            "_DORMANT_INDEX",
            _DORMANT_INDEX,
            MappingProxyType({"MATCHED_RETURN_OFF": 0, "MATCHED_RETURN_ON": 1}),
        ),
        (
            "_PROJECTED_UNION_GRANT",
            _PROJECTED_UNION_GRANT,
            MappingProxyType(
                {
                    "MATCHED_RETURN_OFF": (0.0, 1.0, 1.0),
                    "MATCHED_RETURN_ON": (1.0, 0.0, 1.0),
                }
            ),
        ),
    )
    for name, value, expected in expected_values:
        _validate_exact_runtime_value(value, expected, name=name)


def _validate_document(document: dict[str, Any]) -> dict[str, Any]:
    _validate_runtime_constants()
    _validate_json_tree(document, name="configuration")
    expected = _expected_document()
    if _canonical_bytes(document) != _canonical_bytes(expected):
        raise MCoreV02SignalConfigurationError(
            "signal identity, projection, sentinel or claim boundary drifted"
        )
    return document


def _deep_freeze(value: Any) -> Any:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(item) for item in value)
    return value


def _snapshot_frozen_json_once(value: object, *, name: str) -> Any:
    """Detach one exact frozen-tree observation without trusting Mapping APIs."""

    if type(value) is _MAPPING_PROXY_TYPE:
        try:
            items = tuple(value.items())
        except Exception as exc:
            raise MCoreV02SignalConfigurationError(
                f"{name} mapping could not be inspected"
            ) from exc
        result: dict[str, Any] = {}
        for index, (key, item) in enumerate(items):
            if type(key) is not str:
                raise TypeError(f"{name} key[{index}] must be an exact built-in string")
            if key in result:
                raise MCoreV02SignalConfigurationError(f"{name} contains duplicate keys")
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
        raise TypeError(f"{name} must not be a dynamic or user-defined mapping")
    raise TypeError(f"{name} is not an exact recursively frozen JSON tree")


def _validate_bound_configuration_files() -> None:
    _validate_runtime_constants()
    observed_raw: dict[str, bytes] = {}
    for name, path, expected in (
        (
            "matched union",
            M_CORE_MATCHED_UNION_CONFIG_PATH,
            M_CORE_MATCHED_UNION_CONFIG_SHA256,
        ),
        (
            "output coordinate",
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH,
            M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256,
        ),
        (
            "Phase-1 roster",
            M_CORE_PHASE1_ROSTER_CONFIG_PATH,
            M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
        ),
    ):
        try:
            raw = path.resolve(strict=True).read_bytes()
        except OSError as exc:
            raise MCoreV02SignalConfigurationError(
                f"bound {name} configuration cannot be read"
            ) from exc
        observed = _sha256(raw)
        if observed != expected:
            raise MCoreV02SignalConfigurationError(f"bound {name} configuration digest drifted")
        observed_raw[name] = raw

    output_document = _decode_canonical_json(observed_raw["output coordinate"])
    output_binding = output_document.get("identity_binding")
    expected_output_binding = {
        "matched_union_config_sha256": M_CORE_MATCHED_UNION_CONFIG_SHA256,
        "phase1_roster_config_sha256": M_CORE_PHASE1_ROSTER_CONFIG_SHA256,
    }
    if type(output_binding) is not dict or (
        _canonical_bytes(output_binding) != _canonical_bytes(expected_output_binding)
    ):
        raise MCoreV02SignalConfigurationError(
            "output-coordinate transitive identity binding drifted"
        )
    output_horizons = output_document.get("horizons")
    output_capacity = output_document.get("capacity_input")
    if type(output_horizons) is not dict or type(output_capacity) is not dict:
        raise MCoreV02SignalConfigurationError("output-coordinate clock registry is missing")
    expected_dt = {grid: GRID_DT[grid] for grid in GRID_ORDER}
    expected_h8_counts = {grid: SEGMENT_STEP_COUNT["ANALYSIS"][grid] + 1 for grid in GRID_ORDER}
    sample_counts = output_horizons.get("sample_counts")
    observed_h8_counts = (
        {grid: sample_counts.get(grid, {}).get("H8") for grid in GRID_ORDER}
        if type(sample_counts) is dict
        else None
    )
    if (
        output_horizons.get("solver_dt") != expected_dt
        or output_horizons.get("boundary_time_windows", {}).get("H8")
        != [SEGMENT_BOUNDS["ANALYSIS"][0], SEGMENT_BOUNDS["ANALYSIS"][1]]
        or observed_h8_counts != expected_h8_counts
    ):
        raise MCoreV02SignalConfigurationError(
            "signal and output-coordinate absolute clock registries disagree"
        )
    loss_profile = output_capacity.get("loss_profile")
    if type(loss_profile) is not dict or (
        type(loss_profile.get("event_onset")) is not float
        or loss_profile.get("event_onset") != EVENT_ONSET
        or loss_profile.get("right_continuous") is not EVENT_ONSET_RIGHT_CONTINUOUS
    ):
        raise MCoreV02SignalConfigurationError("output-coordinate event-onset semantics disagree")

    matched_document = json.loads(observed_raw["matched union"].decode("utf-8"))
    roster_document = json.loads(observed_raw["Phase-1 roster"].decode("utf-8"))
    if type(matched_document) is not dict or type(roster_document) is not dict:
        raise MCoreV02SignalConfigurationError("bound upstream configuration root drifted")
    matched_grids = matched_document.get("solver_grids")
    if type(matched_grids) is not list or len(matched_grids) != len(GRID_ORDER):
        raise MCoreV02SignalConfigurationError("matched-union solver-grid registry drifted")
    for index, (row, grid) in enumerate(zip(matched_grids, GRID_ORDER, strict=True)):
        if (
            type(row) is not dict
            or type(row.get("solver_grid_id")) is not str
            or row.get("solver_grid_id") != grid
            or type(row.get("dt")) is not float
            or row.get("dt") != GRID_DT[grid]
        ):
            raise MCoreV02SignalConfigurationError(f"matched-union solver-grid row {index} drifted")
    matched_signal = matched_document.get("signal_identity")
    if type(matched_signal) is not dict or (
        matched_signal.get("movement_order")
        != [list(movement) for movement in UNION_MOVEMENT_ORDER]
        or matched_signal.get("action_coordinate_order") != list(ACTION_COORDINATE_ORDER)
        or matched_signal.get("action_coordinate_by_movement_index")
        != list(ACTION_COORDINATE_BY_MOVEMENT_INDEX)
    ):
        raise MCoreV02SignalConfigurationError("matched-union signal identity drifted")
    fixed_model = roster_document.get("fixed_model_parameters")
    if type(fixed_model) is not dict or fixed_model.get("event_onset") != "2.000":
        raise MCoreV02SignalConfigurationError("Phase-1 roster event onset drifted")


@dataclass(frozen=True, slots=True)
class MCoreV02SignalExecutionContract:
    """Deep-frozen, byte- and semantics-bound signal contract."""

    path: Path
    sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
        _validate_runtime_constants()
        if type(self) is not MCoreV02SignalExecutionContract:
            raise TypeError("contract must have the exact contract type")
        if type(self.path) is not _PATH_TYPE:
            raise TypeError("contract path must be an exact platform pathlib path")
        if type(self.sha256) is not str or not _HEX64.fullmatch(self.sha256):
            raise TypeError("contract sha256 must be exact lowercase hexadecimal")
        resolved = self.path.resolve(strict=True)
        canonical_path = _source_path("configs/mechanisms/m_core_v02_signal_execution.json")
        if resolved != canonical_path:
            raise MCoreV02SignalConfigurationError(
                "configuration path must resolve to the canonical signal record"
            )
        raw = resolved.read_bytes()
        observed = _sha256(raw)
        if observed != self.sha256 or observed != M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256:
            raise MCoreV02SignalConfigurationError(
                "configuration path, bytes and declared digest disagree"
            )
        decoded = _validate_document(_decode_canonical_json(raw))
        supplied = _snapshot_frozen_json_once(self.document, name="contract.document")
        if _canonical_bytes(supplied) != raw:
            raise MCoreV02SignalConfigurationError(
                "contract document is not the byte-derived frozen tree"
            )
        _validate_bound_configuration_files()
        object.__setattr__(self, "path", resolved)
        object.__setattr__(self, "document", _deep_freeze(decoded))

    @property
    def execution_authorized(self) -> bool:
        validate_m_core_v02_signal_execution_contract(self)
        return False

    @property
    def research_simulation_executed(self) -> bool:
        validate_m_core_v02_signal_execution_contract(self)
        return False


def load_m_core_v02_signal_execution_contract(
    path: Path = M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH,
) -> MCoreV02SignalExecutionContract:
    """Load the unique canonical signal-execution record and its bound inputs."""

    _validate_runtime_constants()
    if type(path) is not _PATH_TYPE:
        raise TypeError("configuration path must be an exact platform pathlib path")
    resolved = path.resolve(strict=True)
    canonical_path = _source_path("configs/mechanisms/m_core_v02_signal_execution.json")
    if resolved != canonical_path:
        raise MCoreV02SignalConfigurationError(
            "configuration path must resolve to the canonical signal record"
        )
    raw = resolved.read_bytes()
    digest = _sha256(raw)
    if digest != M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256:
        raise MCoreV02SignalConfigurationError("configuration SHA-256 does not match")
    decoded = _validate_document(_decode_canonical_json(raw))
    _validate_bound_configuration_files()
    return MCoreV02SignalExecutionContract(resolved, digest, _deep_freeze(decoded))


def validate_m_core_v02_signal_execution_contract(
    contract: object,
) -> None:
    """Revalidate a public contract against current bytes on every call."""

    _validate_runtime_constants()
    if type(contract) is not MCoreV02SignalExecutionContract:
        raise TypeError("contract must have the exact contract type")
    if type(contract.path) is not _PATH_TYPE:
        raise TypeError("contract path must be an exact platform pathlib path")
    resolved = contract.path.resolve(strict=True)
    canonical_path = _source_path("configs/mechanisms/m_core_v02_signal_execution.json")
    if resolved != canonical_path:
        raise MCoreV02SignalConfigurationError("contract path drifted from the canonical record")
    _validate_contract_files()
    raw = canonical_path.read_bytes()
    if _sha256(raw) != M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256:
        raise MCoreV02SignalConfigurationError("configuration bytes drifted")
    decoded = _validate_document(_decode_canonical_json(raw))
    if type(contract.sha256) is not str:
        raise TypeError("contract sha256 must be an exact built-in string")
    if contract.sha256 != M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256:
        raise MCoreV02SignalConfigurationError("contract digest drifted")
    supplied = _snapshot_frozen_json_once(contract.document, name="contract.document")
    if _canonical_bytes(supplied) != _canonical_bytes(decoded):
        raise MCoreV02SignalConfigurationError("contract document drifted")
    _validate_bound_configuration_files()


def _exact_identifier(value: object, *, name: str, allowed: tuple[str, ...]) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact built-in string")
    if not value or value != value.strip() or unicodedata.normalize("NFC", value) != value:
        raise ValueError(f"{name} must be a trimmed NFC identifier")
    if value not in allowed:
        raise ValueError(f"unknown {name}: {value!r}")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact bool")
    return value


def _exact_float(value: object, *, name: str, nonnegative: bool = True) -> float:
    if type(value) is not float:
        raise TypeError(f"{name} must be an exact float; bool and integers are forbidden")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        raise ValueError(f"{name} must use exact positive zero")
    if nonnegative and value < 0.0:
        raise ValueError(f"{name} must be nonnegative")
    return value


def _exact_tuple(value: object, *, name: str, length: int | None = None) -> tuple[Any, ...]:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    if length is not None and len(value) != length:
        raise ValueError(f"{name} length drifted")
    return value


def _exact_float_tuple(value: object, *, name: str, length: int) -> tuple[float, ...]:
    items = _exact_tuple(value, name=name, length=length)
    return tuple(_exact_float(item, name=f"{name}[{index}]") for index, item in enumerate(items))


def _projection_payload(topology_id: str) -> dict[str, Any]:
    return {
        "action_grant": list(ACTION_GRANT),
        "active_movement_indices": list(_ACTIVE_INDICES[topology_id]),
        "contract_sha256": M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
        "dormant_event_activation_allowed": False,
        "dormant_movement_index": _DORMANT_INDEX[topology_id],
        "movement_order": [list(item) for item in UNION_MOVEMENT_ORDER],
        "pass_through_union_grant": list(PASS_THROUGH_UNION_GRANT),
        "projected_union_grant": list(_PROJECTED_UNION_GRANT[topology_id]),
        "topology_id": topology_id,
    }


def _projection_digest(topology_id: str) -> str:
    return _sha256(_canonical_bytes(_projection_payload(topology_id)))


@dataclass(frozen=True, slots=True)
class SignalTopologyProjection:
    """Immutable projection of the union pass-through grant to one topology."""

    contract_sha256: str
    topology_id: str
    movement_order: tuple[tuple[str, str], ...]
    active_movement_indices: tuple[int, int]
    dormant_movement_index: int
    pass_through_union_grant: tuple[float, float, float]
    action_grant: tuple[float, float]
    projected_union_grant: tuple[float, float, float]
    dormant_event_activation_allowed: bool
    content_sha256: str

    def __post_init__(self) -> None:
        _validate_projection(self, check_files=True)

    @property
    def execution_authorized(self) -> bool:
        _validate_projection(self, check_files=True)
        return False


def _validate_projection(projection: object, *, check_files: bool) -> None:
    if check_files:
        _validate_contract_files()
    if type(projection) is not SignalTopologyProjection:
        raise TypeError("projection must have the exact SignalTopologyProjection type")
    topology = _exact_identifier(projection.topology_id, name="topology_id", allowed=TOPOLOGY_ORDER)
    if type(projection.contract_sha256) is not str or (
        projection.contract_sha256 != M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256
    ):
        raise MCoreV02SignalValidationError("projection contract digest drifted")
    movements = _exact_tuple(projection.movement_order, name="movement_order", length=3)
    for index, movement in enumerate(movements):
        pair = _exact_tuple(movement, name=f"movement_order[{index}]", length=2)
        for endpoint in pair:
            if type(endpoint) is not str:
                raise TypeError("movement endpoints must be exact built-in strings")
    if movements != UNION_MOVEMENT_ORDER:
        raise MCoreV02SignalValidationError("union movement order drifted")
    active = _exact_tuple(
        projection.active_movement_indices, name="active_movement_indices", length=2
    )
    for index, item in enumerate(active):
        _exact_int(item, name=f"active_movement_indices[{index}]")
    dormant = _exact_int(projection.dormant_movement_index, name="dormant_movement_index")
    raw = _exact_float_tuple(
        projection.pass_through_union_grant,
        name="pass_through_union_grant",
        length=3,
    )
    action = _exact_float_tuple(projection.action_grant, name="action_grant", length=2)
    projected = _exact_float_tuple(
        projection.projected_union_grant, name="projected_union_grant", length=3
    )
    activation = _exact_bool(
        projection.dormant_event_activation_allowed,
        name="dormant_event_activation_allowed",
    )
    if active != _ACTIVE_INDICES[topology] or dormant != _DORMANT_INDEX[topology]:
        raise MCoreV02SignalValidationError("active/dormant topology projection drifted")
    if raw != PASS_THROUGH_UNION_GRANT or action != ACTION_GRANT:
        raise MCoreV02SignalValidationError("constant pass-through grant drifted")
    if projected != _PROJECTED_UNION_GRANT[topology]:
        raise MCoreV02SignalValidationError("projected union grant drifted")
    if projected[dormant] != 0.0 or math.copysign(1.0, projected[dormant]) < 0.0:
        raise MCoreV02SignalValidationError("dormant movement must retain exact positive zero")
    if activation is not False:
        raise MCoreV02SignalValidationError("events may not activate the dormant movement")
    if type(projection.content_sha256) is not str or (
        projection.content_sha256 != _projection_digest(topology)
    ):
        raise MCoreV02SignalValidationError("projection content digest drifted")


def construct_m_core_v02_signal_topology_projection(
    topology_id: str,
) -> SignalTopologyProjection:
    """Construct the fixed OFF or ON projection without running a simulation."""

    _validate_contract_files()
    topology = _exact_identifier(topology_id, name="topology_id", allowed=TOPOLOGY_ORDER)
    return SignalTopologyProjection(
        contract_sha256=M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
        topology_id=topology,
        movement_order=UNION_MOVEMENT_ORDER,
        active_movement_indices=_ACTIVE_INDICES[topology],
        dormant_movement_index=_DORMANT_INDEX[topology],
        pass_through_union_grant=PASS_THROUGH_UNION_GRANT,
        action_grant=ACTION_GRANT,
        projected_union_grant=_PROJECTED_UNION_GRANT[topology],
        dormant_event_activation_allowed=False,
        content_sha256=_projection_digest(topology),
    )


def validate_m_core_v02_signal_topology_projection(projection: object) -> None:
    """Revalidate a public topology projection and all bound bytes."""

    _validate_projection(projection, check_files=True)


def _validate_contract_files() -> None:
    _validate_runtime_constants()
    canonical_path = _source_path("configs/mechanisms/m_core_v02_signal_execution.json")
    raw = canonical_path.read_bytes()
    if _sha256(raw) != M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256:
        raise MCoreV02SignalConfigurationError("signal configuration bytes drifted")
    _validate_document(_decode_canonical_json(raw))
    _validate_bound_configuration_files()


def _plan_boundary_times(grid_id: str, segment_id: str, step_count: int) -> tuple[float, ...]:
    dt = GRID_DT[grid_id]
    start, end = SEGMENT_BOUNDS[segment_id]
    values = [float(start + index * dt) for index in range(step_count + 1)]
    values[0] = start
    values[-1] = end
    return tuple(values)


def _union_controller_payload(
    solver_grid_id: str,
    segment_id: str,
    step_count: int,
    boundary_times: tuple[float, ...],
) -> dict[str, Any]:
    count = step_count + 1
    return {
        "action_coordinate_by_movement_index": list(ACTION_COORDINATE_BY_MOVEMENT_INDEX),
        "action_coordinate_order": list(ACTION_COORDINATE_ORDER),
        "action_grants": [list(ACTION_GRANT) for _ in range(count)],
        "all_red_sentinel": ALL_RED_SENTINEL,
        "boundary_times": list(boundary_times),
        "canonical_conflict_edges": [list(edge) for edge in CANONICAL_CONFLICT_EDGES],
        "event_onset": EVENT_ONSET,
        "event_onset_right_continuous": EVENT_ONSET_RIGHT_CONTINUOUS,
        "grant_total_variations": [0.0] * count,
        "initial_phase_id": INITIAL_PHASE_ID,
        "minimum_green_sentinel": MINIMUM_GREEN_SENTINEL,
        "movement_order": [list(item) for item in UNION_MOVEMENT_ORDER],
        "pass_through_union_grants": [list(PASS_THROUGH_UNION_GRANT) for _ in range(count)],
        "phase_ids": [INITIAL_PHASE_ID] * count,
        "phase_order": list(PHASE_ORDER),
        "requests": [None] * count,
        "segment_end_time": SEGMENT_BOUNDS[segment_id][1],
        "segment_id": segment_id,
        "segment_start_time": SEGMENT_BOUNDS[segment_id][0],
        "solver_grid_id": solver_grid_id,
        "step_count": step_count,
        "switch_accepted_counts": [0] * count,
        "switch_attempted_counts": [0] * count,
        "switch_completed_counts": [0] * count,
        "timing_sentinels_reachable": False,
        "yellow_factor_sentinel": YELLOW_FACTOR_SENTINEL,
        "yellow_sentinel": YELLOW_SENTINEL,
    }


def _union_controller_digest(
    solver_grid_id: str,
    segment_id: str,
    step_count: int,
    boundary_times: tuple[float, ...],
) -> str:
    return _sha256(
        _canonical_bytes(
            _union_controller_payload(
                solver_grid_id,
                segment_id,
                step_count,
                boundary_times,
            )
        )
    )


def _plan_payload(
    topology_id: str,
    solver_grid_id: str,
    segment_id: str,
    step_count: int,
    boundary_times: tuple[float, ...],
    union_controller_sha256: str,
) -> dict[str, Any]:
    count = step_count + 1
    return {
        "contract_sha256": M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
        "projected_union_grants": [list(_PROJECTED_UNION_GRANT[topology_id]) for _ in range(count)],
        "projection_sha256": _projection_digest(topology_id),
        "segment_id": segment_id,
        "solver_grid_id": solver_grid_id,
        "step_count": step_count,
        "topology_id": topology_id,
        "union_controller_sha256": union_controller_sha256,
    }


def _plan_digest(
    topology_id: str,
    solver_grid_id: str,
    segment_id: str,
    step_count: int,
    boundary_times: tuple[float, ...],
    union_controller_sha256: str,
) -> str:
    return _sha256(
        _canonical_bytes(
            _plan_payload(
                topology_id,
                solver_grid_id,
                segment_id,
                step_count,
                boundary_times,
                union_controller_sha256,
            )
        )
    )


@dataclass(frozen=True, slots=True)
class SignalBoundaryExecution:
    """One immutable view of the constant policy at a model-time boundary."""

    contract_sha256: str
    topology_id: str
    solver_grid_id: str
    segment_id: str
    segment_step_count: int
    segment_start_time: float
    segment_end_time: float
    event_onset: float
    event_onset_right_continuous: bool
    parent_plan_sha256: str
    union_controller_sha256: str
    boundary_index: int
    model_time: float
    phase_id: str
    request: None
    pass_through_union_grant: tuple[float, float, float]
    action_grant: tuple[float, float]
    projected_union_grant: tuple[float, float, float]
    switch_attempted_count: int
    switch_accepted_count: int
    switch_completed_count: int
    grant_total_variation: float
    dormant_event_activation_allowed: bool

    def __post_init__(self) -> None:
        _validate_boundary(self, check_files=True)

    @property
    def execution_authorized(self) -> bool:
        _validate_boundary(self, check_files=True)
        return False

    @property
    def research_simulation_executed(self) -> bool:
        _validate_boundary(self, check_files=True)
        return False


def _validate_boundary(boundary: object, *, check_files: bool) -> None:
    if check_files:
        _validate_contract_files()
    if type(boundary) is not SignalBoundaryExecution:
        raise TypeError("boundary must have the exact SignalBoundaryExecution type")
    topology = _exact_identifier(boundary.topology_id, name="topology_id", allowed=TOPOLOGY_ORDER)
    grid = _exact_identifier(boundary.solver_grid_id, name="solver_grid_id", allowed=GRID_ORDER)
    segment = _exact_identifier(boundary.segment_id, name="segment_id", allowed=SEGMENT_ORDER)
    if type(boundary.contract_sha256) is not str:
        raise TypeError("boundary contract digest must be an exact built-in string")
    if boundary.contract_sha256 != M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256:
        raise MCoreV02SignalValidationError("boundary contract digest drifted")
    steps = _exact_int(boundary.segment_step_count, name="segment_step_count", minimum=1)
    if steps != SEGMENT_STEP_COUNT[segment][grid]:
        raise MCoreV02SignalValidationError("boundary segment step count drifted")
    start = _exact_float(boundary.segment_start_time, name="segment_start_time")
    end = _exact_float(boundary.segment_end_time, name="segment_end_time")
    if (start, end) != SEGMENT_BOUNDS[segment]:
        raise MCoreV02SignalValidationError("boundary absolute segment bounds drifted")
    onset = _exact_float(boundary.event_onset, name="event_onset")
    right_continuous = _exact_bool(
        boundary.event_onset_right_continuous,
        name="event_onset_right_continuous",
    )
    if onset != EVENT_ONSET or right_continuous is not EVENT_ONSET_RIGHT_CONTINUOUS:
        raise MCoreV02SignalValidationError("boundary event-onset semantics drifted")
    expected_times = _plan_boundary_times(grid, segment, steps)
    expected_union_digest = _union_controller_digest(grid, segment, steps, expected_times)
    if type(boundary.union_controller_sha256) is not str:
        raise TypeError("union controller digest must be an exact built-in string")
    if boundary.union_controller_sha256 != expected_union_digest:
        raise MCoreV02SignalValidationError("boundary union-controller identity drifted")
    expected_parent_digest = _plan_digest(
        topology,
        grid,
        segment,
        steps,
        expected_times,
        expected_union_digest,
    )
    if type(boundary.parent_plan_sha256) is not str:
        raise TypeError("parent plan digest must be an exact built-in string")
    if boundary.parent_plan_sha256 != expected_parent_digest:
        raise MCoreV02SignalValidationError("boundary parent-plan identity drifted")
    index = _exact_int(boundary.boundary_index, name="boundary_index")
    if index > steps:
        raise MCoreV02SignalValidationError("boundary index exceeds its bound parent plan")
    model_time = _exact_float(boundary.model_time, name="model_time")
    if model_time != expected_times[index]:
        raise MCoreV02SignalValidationError(
            "boundary model time is not on the absolute segment grid"
        )
    phase = _exact_identifier(boundary.phase_id, name="phase_id", allowed=PHASE_ORDER)
    if phase != INITIAL_PHASE_ID:
        raise MCoreV02SignalValidationError("boundary phase drifted")
    if boundary.request is not None:
        raise MCoreV02SignalValidationError("every execution-boundary request must be None")
    if (
        _exact_float_tuple(
            boundary.pass_through_union_grant,
            name="pass_through_union_grant",
            length=3,
        )
        != PASS_THROUGH_UNION_GRANT
    ):
        raise MCoreV02SignalValidationError("boundary union grant drifted")
    if _exact_float_tuple(boundary.action_grant, name="action_grant", length=2) != ACTION_GRANT:
        raise MCoreV02SignalValidationError("boundary action grant drifted")
    if (
        _exact_float_tuple(boundary.projected_union_grant, name="projected_union_grant", length=3)
        != _PROJECTED_UNION_GRANT[topology]
    ):
        raise MCoreV02SignalValidationError("boundary projected grant drifted")
    for name in (
        "switch_attempted_count",
        "switch_accepted_count",
        "switch_completed_count",
    ):
        if _exact_int(getattr(boundary, name), name=name) != 0:
            raise MCoreV02SignalValidationError("switch counts must remain zero")
    if _exact_float(boundary.grant_total_variation, name="grant_total_variation") != 0.0:
        raise MCoreV02SignalValidationError("grant total variation must remain zero")
    if (
        _exact_bool(
            boundary.dormant_event_activation_allowed,
            name="dormant_event_activation_allowed",
        )
        is not False
    ):
        raise MCoreV02SignalValidationError("events may not activate the dormant movement")
    dormant = _DORMANT_INDEX[topology]
    if math.copysign(1.0, boundary.projected_union_grant[dormant]) < 0.0:
        raise MCoreV02SignalValidationError("dormant grant is not exact positive zero")


def validate_m_core_v02_signal_boundary(boundary: object) -> None:
    """Revalidate one materialized boundary view and all bound bytes."""

    _validate_boundary(boundary, check_files=True)


@dataclass(frozen=True, slots=True)
class SignalExecutionPlan:
    """Immutable N+1-boundary materialization of the constant signal policy."""

    contract_sha256: str
    topology_id: str
    solver_grid_id: str
    segment_id: str
    step_count: int
    segment_start_time: float
    segment_end_time: float
    event_onset: float
    event_onset_right_continuous: bool
    projection: SignalTopologyProjection
    movement_order: tuple[tuple[str, str], ...]
    action_coordinate_order: tuple[str, str]
    canonical_conflict_edges: tuple[tuple[int, int], ...]
    phase_order: tuple[str]
    initial_phase_id: str
    boundary_times: tuple[float, ...]
    phase_ids: tuple[str, ...]
    requests: tuple[None, ...]
    pass_through_union_grants: tuple[tuple[float, float, float], ...]
    action_grants: tuple[tuple[float, float], ...]
    projected_union_grants: tuple[tuple[float, float, float], ...]
    switch_attempted_counts: tuple[int, ...]
    switch_accepted_counts: tuple[int, ...]
    switch_completed_counts: tuple[int, ...]
    grant_total_variations: tuple[float, ...]
    minimum_green_sentinel: float
    yellow_sentinel: float
    all_red_sentinel: float
    yellow_factor_sentinel: float
    timing_sentinels_reachable: bool
    union_controller_sha256: str
    content_sha256: str

    def __post_init__(self) -> None:
        _validate_plan(self, check_files=True)

    @property
    def boundary_count(self) -> int:
        _validate_plan(self, check_files=True)
        return self.step_count + 1

    @property
    def execution_authorized(self) -> bool:
        _validate_plan(self, check_files=True)
        return False

    @property
    def research_simulation_executed(self) -> bool:
        _validate_plan(self, check_files=True)
        return False

    def boundary(self, boundary_index: int) -> SignalBoundaryExecution:
        """Return and revalidate one immutable execution-boundary view."""

        _validate_plan(self, check_files=True)
        index = _exact_int(boundary_index, name="boundary_index")
        if index > self.step_count:
            raise IndexError("boundary index exceeds the N+1 execution record")
        return self._materialize_boundary(index)

    def _materialize_boundary(self, index: int) -> SignalBoundaryExecution:
        """Materialize one boundary after the caller has validated this plan."""

        return SignalBoundaryExecution(
            contract_sha256=self.contract_sha256,
            topology_id=self.topology_id,
            solver_grid_id=self.solver_grid_id,
            segment_id=self.segment_id,
            segment_step_count=self.step_count,
            segment_start_time=self.segment_start_time,
            segment_end_time=self.segment_end_time,
            event_onset=self.event_onset,
            event_onset_right_continuous=self.event_onset_right_continuous,
            parent_plan_sha256=self.content_sha256,
            union_controller_sha256=self.union_controller_sha256,
            boundary_index=index,
            model_time=self.boundary_times[index],
            phase_id=self.phase_ids[index],
            request=self.requests[index],
            pass_through_union_grant=self.pass_through_union_grants[index],
            action_grant=self.action_grants[index],
            projected_union_grant=self.projected_union_grants[index],
            switch_attempted_count=self.switch_attempted_counts[index],
            switch_accepted_count=self.switch_accepted_counts[index],
            switch_completed_count=self.switch_completed_counts[index],
            grant_total_variation=self.grant_total_variations[index],
            dormant_event_activation_allowed=(self.projection.dormant_event_activation_allowed),
        )

    def iter_boundaries(self) -> Iterator[SignalBoundaryExecution]:
        """Iterate over all N+1 boundary views after full-plan revalidation."""

        _validate_plan(self, check_files=True)
        for index in range(self.step_count + 1):
            yield self._materialize_boundary(index)


def _validate_repeated_tuple(
    value: object,
    *,
    name: str,
    count: int,
    expected: tuple[Any, ...],
    validate_floats: bool = False,
) -> None:
    rows = _exact_tuple(value, name=name, length=count)
    for index, row in enumerate(rows):
        if validate_floats:
            parsed = _exact_float_tuple(row, name=f"{name}[{index}]", length=len(expected))
        else:
            parsed = _exact_tuple(row, name=f"{name}[{index}]", length=len(expected))
        if parsed != expected:
            raise MCoreV02SignalValidationError(f"{name}[{index}] drifted")


def _validate_zero_integer_series(value: object, *, name: str, count: int) -> None:
    items = _exact_tuple(value, name=name, length=count)
    for index, item in enumerate(items):
        if _exact_int(item, name=f"{name}[{index}]") != 0:
            raise MCoreV02SignalValidationError(f"{name} must remain zero")


def _validate_plan(plan: object, *, check_files: bool) -> None:
    if check_files:
        _validate_contract_files()
    if type(plan) is not SignalExecutionPlan:
        raise TypeError("plan must have the exact SignalExecutionPlan type")
    topology = _exact_identifier(plan.topology_id, name="topology_id", allowed=TOPOLOGY_ORDER)
    grid = _exact_identifier(plan.solver_grid_id, name="solver_grid_id", allowed=GRID_ORDER)
    segment = _exact_identifier(plan.segment_id, name="segment_id", allowed=SEGMENT_ORDER)
    steps = _exact_int(plan.step_count, name="step_count", minimum=1)
    if steps != SEGMENT_STEP_COUNT[segment][grid]:
        raise MCoreV02SignalValidationError("plan step count is not frozen for its segment/grid")
    count = steps + 1
    if type(plan.contract_sha256) is not str or (
        plan.contract_sha256 != M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256
    ):
        raise MCoreV02SignalValidationError("plan contract digest drifted")
    _validate_projection(plan.projection, check_files=False)
    if plan.projection.topology_id != topology:
        raise MCoreV02SignalValidationError("plan/projection topology identity drifted")
    start = _exact_float(plan.segment_start_time, name="segment_start_time")
    end = _exact_float(plan.segment_end_time, name="segment_end_time")
    if (start, end) != SEGMENT_BOUNDS[segment]:
        raise MCoreV02SignalValidationError("plan absolute segment bounds drifted")
    onset = _exact_float(plan.event_onset, name="event_onset")
    right_continuous = _exact_bool(
        plan.event_onset_right_continuous,
        name="event_onset_right_continuous",
    )
    if onset != EVENT_ONSET or right_continuous is not EVENT_ONSET_RIGHT_CONTINUOUS:
        raise MCoreV02SignalValidationError("plan event-onset semantics drifted")
    movements = _exact_tuple(plan.movement_order, name="movement_order", length=3)
    for index, movement in enumerate(movements):
        pair = _exact_tuple(movement, name=f"movement_order[{index}]", length=2)
        if any(type(endpoint) is not str for endpoint in pair):
            raise TypeError("movement order contains a derived string")
    if movements != UNION_MOVEMENT_ORDER:
        raise MCoreV02SignalValidationError("union movement order drifted")
    actions = _exact_tuple(plan.action_coordinate_order, name="action_coordinate_order", length=2)
    if any(type(action) is not str for action in actions):
        raise TypeError("action-coordinate order contains a derived string")
    if actions != ACTION_COORDINATE_ORDER:
        raise MCoreV02SignalValidationError("action-coordinate order drifted")
    conflicts = _exact_tuple(
        plan.canonical_conflict_edges, name="canonical_conflict_edges", length=0
    )
    if conflicts != CANONICAL_CONFLICT_EDGES:
        raise MCoreV02SignalValidationError("executable conflict set must be exactly empty")
    phases = _exact_tuple(plan.phase_order, name="phase_order", length=1)
    if any(type(phase) is not str for phase in phases) or phases != PHASE_ORDER:
        raise MCoreV02SignalValidationError("phase order drifted")
    initial = _exact_identifier(plan.initial_phase_id, name="initial_phase_id", allowed=PHASE_ORDER)
    if initial != INITIAL_PHASE_ID:
        raise MCoreV02SignalValidationError("initial phase drifted")

    times = _exact_tuple(plan.boundary_times, name="boundary_times", length=count)
    parsed_times = tuple(
        _exact_float(item, name=f"boundary_times[{index}]") for index, item in enumerate(times)
    )
    expected_times = _plan_boundary_times(grid, segment, steps)
    if parsed_times != expected_times:
        raise MCoreV02SignalValidationError("model-time boundary grid drifted")
    phase_ids = _exact_tuple(plan.phase_ids, name="phase_ids", length=count)
    for index, phase in enumerate(phase_ids):
        if type(phase) is not str:
            raise TypeError(f"phase_ids[{index}] must be an exact built-in string")
        if phase != INITIAL_PHASE_ID:
            raise MCoreV02SignalValidationError("phase changed under the constant policy")
    requests = _exact_tuple(plan.requests, name="requests", length=count)
    if any(request is not None for request in requests):
        raise MCoreV02SignalValidationError("every execution-boundary request must be None")
    _validate_repeated_tuple(
        plan.pass_through_union_grants,
        name="pass_through_union_grants",
        count=count,
        expected=PASS_THROUGH_UNION_GRANT,
        validate_floats=True,
    )
    _validate_repeated_tuple(
        plan.action_grants,
        name="action_grants",
        count=count,
        expected=ACTION_GRANT,
        validate_floats=True,
    )
    _validate_repeated_tuple(
        plan.projected_union_grants,
        name="projected_union_grants",
        count=count,
        expected=_PROJECTED_UNION_GRANT[topology],
        validate_floats=True,
    )
    _validate_zero_integer_series(
        plan.switch_attempted_counts, name="switch_attempted_counts", count=count
    )
    _validate_zero_integer_series(
        plan.switch_accepted_counts, name="switch_accepted_counts", count=count
    )
    _validate_zero_integer_series(
        plan.switch_completed_counts, name="switch_completed_counts", count=count
    )
    variations = _exact_tuple(
        plan.grant_total_variations, name="grant_total_variations", length=count
    )
    for index, value in enumerate(variations):
        if _exact_float(value, name=f"grant_total_variations[{index}]") != 0.0:
            raise MCoreV02SignalValidationError("grant total variation must remain zero")
    for name, value, expected in (
        ("minimum_green_sentinel", plan.minimum_green_sentinel, MINIMUM_GREEN_SENTINEL),
        ("yellow_sentinel", plan.yellow_sentinel, YELLOW_SENTINEL),
        ("all_red_sentinel", plan.all_red_sentinel, ALL_RED_SENTINEL),
        ("yellow_factor_sentinel", plan.yellow_factor_sentinel, YELLOW_FACTOR_SENTINEL),
    ):
        if _exact_float(value, name=name) != expected:
            raise MCoreV02SignalValidationError(f"{name} drifted")
    if _exact_bool(plan.timing_sentinels_reachable, name="timing_sentinels_reachable") is not False:
        raise MCoreV02SignalValidationError("mechanical timing sentinels must remain unreachable")
    expected_union_digest = _union_controller_digest(grid, segment, steps, expected_times)
    if type(plan.union_controller_sha256) is not str:
        raise TypeError("union controller digest must be an exact built-in string")
    if plan.union_controller_sha256 != expected_union_digest:
        raise MCoreV02SignalValidationError("plan union-controller identity drifted")
    expected_digest = _plan_digest(
        topology,
        grid,
        segment,
        steps,
        expected_times,
        expected_union_digest,
    )
    if type(plan.content_sha256) is not str:
        raise TypeError("plan content digest must be an exact built-in string")
    if plan.content_sha256 != expected_digest:
        raise MCoreV02SignalValidationError("plan content digest drifted")


def construct_m_core_v02_signal_execution_plan(
    topology_id: str,
    solver_grid_id: str,
    segment_id: str,
    step_count: int,
) -> SignalExecutionPlan:
    """Materialize one frozen absolute-time segment on N+1 boundaries.

    ``step_count`` must equal the segment/grid registry.  No traffic state is
    advanced; this is construction-only software evidence.
    """

    _validate_contract_files()
    topology = _exact_identifier(topology_id, name="topology_id", allowed=TOPOLOGY_ORDER)
    grid = _exact_identifier(solver_grid_id, name="solver_grid_id", allowed=GRID_ORDER)
    segment = _exact_identifier(segment_id, name="segment_id", allowed=SEGMENT_ORDER)
    steps = _exact_int(step_count, name="step_count", minimum=1)
    if steps != SEGMENT_STEP_COUNT[segment][grid]:
        raise MCoreV02SignalValidationError(
            "step_count must equal the frozen segment/grid step count"
        )
    projection = construct_m_core_v02_signal_topology_projection(topology)
    count = steps + 1
    times = _plan_boundary_times(grid, segment, steps)
    union_controller_sha256 = _union_controller_digest(grid, segment, steps, times)
    return SignalExecutionPlan(
        contract_sha256=M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256,
        topology_id=topology,
        solver_grid_id=grid,
        segment_id=segment,
        step_count=steps,
        segment_start_time=SEGMENT_BOUNDS[segment][0],
        segment_end_time=SEGMENT_BOUNDS[segment][1],
        event_onset=EVENT_ONSET,
        event_onset_right_continuous=EVENT_ONSET_RIGHT_CONTINUOUS,
        projection=projection,
        movement_order=UNION_MOVEMENT_ORDER,
        action_coordinate_order=ACTION_COORDINATE_ORDER,
        canonical_conflict_edges=CANONICAL_CONFLICT_EDGES,
        phase_order=PHASE_ORDER,
        initial_phase_id=INITIAL_PHASE_ID,
        boundary_times=times,
        phase_ids=(INITIAL_PHASE_ID,) * count,
        requests=(None,) * count,
        pass_through_union_grants=(PASS_THROUGH_UNION_GRANT,) * count,
        action_grants=(ACTION_GRANT,) * count,
        projected_union_grants=(_PROJECTED_UNION_GRANT[topology],) * count,
        switch_attempted_counts=(0,) * count,
        switch_accepted_counts=(0,) * count,
        switch_completed_counts=(0,) * count,
        grant_total_variations=(0.0,) * count,
        minimum_green_sentinel=MINIMUM_GREEN_SENTINEL,
        yellow_sentinel=YELLOW_SENTINEL,
        all_red_sentinel=ALL_RED_SENTINEL,
        yellow_factor_sentinel=YELLOW_FACTOR_SENTINEL,
        timing_sentinels_reachable=False,
        union_controller_sha256=union_controller_sha256,
        content_sha256=_plan_digest(
            topology,
            grid,
            segment,
            steps,
            times,
            union_controller_sha256,
        ),
    )


def validate_m_core_v02_matched_signal_execution_pair(
    return_off: object,
    return_on: object,
) -> None:
    """Prove that OFF and ON use one topology-independent union controller."""

    _validate_contract_files()
    if type(return_off) is not SignalExecutionPlan or type(return_on) is not SignalExecutionPlan:
        raise TypeError("matched signal plans must have exact SignalExecutionPlan types")
    _validate_plan(return_off, check_files=False)
    _validate_plan(return_on, check_files=False)
    if return_off.topology_id != "MATCHED_RETURN_OFF":
        raise MCoreV02SignalValidationError("return_off plan has the wrong topology identity")
    if return_on.topology_id != "MATCHED_RETURN_ON":
        raise MCoreV02SignalValidationError("return_on plan has the wrong topology identity")
    for name in (
        "contract_sha256",
        "solver_grid_id",
        "segment_id",
        "step_count",
        "segment_start_time",
        "segment_end_time",
        "event_onset",
        "event_onset_right_continuous",
        "movement_order",
        "action_coordinate_order",
        "canonical_conflict_edges",
        "phase_order",
        "initial_phase_id",
        "boundary_times",
        "phase_ids",
        "requests",
        "pass_through_union_grants",
        "action_grants",
        "switch_attempted_counts",
        "switch_accepted_counts",
        "switch_completed_counts",
        "grant_total_variations",
        "minimum_green_sentinel",
        "yellow_sentinel",
        "all_red_sentinel",
        "yellow_factor_sentinel",
        "timing_sentinels_reachable",
        "union_controller_sha256",
    ):
        if getattr(return_off, name) != getattr(return_on, name):
            raise MCoreV02SignalValidationError(
                f"matched plans differ in topology-independent controller field {name}"
            )
    if return_off.content_sha256 == return_on.content_sha256:
        raise MCoreV02SignalValidationError(
            "topology-specific plan identities must distinguish OFF and ON projections"
        )


def validate_m_core_v02_signal_execution_plan(plan: object) -> None:
    """Revalidate a public N+1-boundary plan and every bound byte contract."""

    _validate_plan(plan, check_files=True)


__all__ = [
    "ACTION_COORDINATE_BY_MOVEMENT_INDEX",
    "ACTION_COORDINATE_ORDER",
    "ACTION_GRANT",
    "ALL_RED_SENTINEL",
    "CANONICAL_CONFLICT_EDGES",
    "EVENT_ONSET",
    "EVENT_ONSET_RIGHT_CONTINUOUS",
    "GRID_DT",
    "GRID_ORDER",
    "INITIAL_PHASE_ID",
    "M_CORE_PHASE1_ROSTER_CONFIG_PATH",
    "M_CORE_PHASE1_ROSTER_CONFIG_SHA256",
    "M_CORE_MATCHED_UNION_CONFIG_SHA256",
    "M_CORE_V02_OUTPUT_COORDINATES_CONFIG_SHA256",
    "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH",
    "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256",
    "M_CORE_V02_SIGNAL_EXECUTION_STATUS",
    "MCoreV02SignalConfigurationError",
    "MCoreV02SignalExecutionContract",
    "MCoreV02SignalValidationError",
    "MINIMUM_GREEN_SENTINEL",
    "PASS_THROUGH_UNION_GRANT",
    "PHASE_ORDER",
    "SEGMENT_BOUNDS",
    "SEGMENT_ORDER",
    "SEGMENT_STEP_COUNT",
    "SignalBoundaryExecution",
    "SignalExecutionPlan",
    "SignalTopologyProjection",
    "TOPOLOGY_ORDER",
    "UNION_MOVEMENT_ORDER",
    "YELLOW_FACTOR_SENTINEL",
    "YELLOW_SENTINEL",
    "construct_m_core_v02_signal_execution_plan",
    "construct_m_core_v02_signal_topology_projection",
    "load_m_core_v02_signal_execution_contract",
    "validate_m_core_v02_signal_boundary",
    "validate_m_core_v02_signal_execution_contract",
    "validate_m_core_v02_signal_execution_plan",
    "validate_m_core_v02_matched_signal_execution_pair",
    "validate_m_core_v02_signal_topology_projection",
]
