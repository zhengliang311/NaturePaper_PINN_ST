"""Result-neutral nonzero PRE_EVENT source-queue software fixture.

This module is deliberately outside the M-Core execution roster.  It uses a
predeclared source arrival above the fixed source-link fundamental-diagram
capacity to exercise the queue recurrence and the PRE_EVENT-to-ANALYSIS
physical-state handoff.  Its types are not formal executions, execution
attempts, raw-pair members, or scientific outcomes.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.mechanisms import m_core_matched_union_network_v02 as matched_union
from cascade_pinn.mechanisms import m_core_v02_base_states as base_states
from cascade_pinn.mechanisms import m_core_v02_bound_execution as bound_execution
from cascade_pinn.mechanisms import m_core_v02_partial_fifo_sensitivity as partial_fifo
from cascade_pinn.mechanisms import m_core_v02_signal_execution as signal_execution
from cascade_pinn.physics import queued_network
from cascade_pinn.physics.network import SynchronousNetworkCTM

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_pre_event_queue_software_fixture.json"
)
M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_SHA256 = (
    "01c5a76c2f041d9c6572ca59bda11fa9c1360b3fc5d185dcf9be179c8e36c8bd"
)
SOFTWARE_VERIFICATION_ONLY = "SOFTWARE_VERIFICATION_ONLY"
FIXTURE_STATUS = "SOFTWARE_VERIFICATION_ONLY_NONZERO_PRE_EVENT_SOURCE_QUEUE"

LINK_ORDER = bound_execution.LINK_ORDER
SOURCE_ORDER = bound_execution.SOURCE_ORDER
SINK_ORDER = bound_execution.SINK_ORDER
VEHICLE_CLASS_ORDER = bound_execution.VEHICLE_CLASS_ORDER
TOPOLOGY_ID = "MATCHED_RETURN_OFF"
SOLVER_GRID_ID = "G0"
PARTIAL_FIFO_RESTRICTION_ID = "PF0_CROSS_FIFO_NONE"
BASE_STATE_ID = "FREE"
SIGNAL_PLAN_ID = "ALL_MOVEMENTS_PASS_THROUGH"
EVENT_ID = "NO_EVENT"
DT = 0.1
SOURCE_FREE_FLOW_SPEED = 1.0
SOURCE_CONGESTION_WAVE_SPEED = 1.0
SOURCE_JAM_DENSITY = 1.0
SOURCE_CAPACITY = 0.5
PRE_EVENT_ARRIVAL_MULTIPLIER = 1.5
PRE_EVENT_ARRIVAL_RATE = 0.75
ANALYSIS_ARRIVAL_RATE = 0.2
INITIAL_EXTERNAL_QUEUE = 0.0
PRE_EVENT_INTERVAL_COUNT = 20
ANALYSIS_INTERVAL_COUNT = 80
PRE_EVENT_FIRST_QUEUE_LOWER_BOUND = 0.025
PRE_EVENT_TERMINAL_QUEUE_LOWER_BOUND = 0.5

_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_DIRECT_DEPENDENCIES = (
    (
        "cascade_pinn_package_source_path",
        "src/cascade_pinn/__init__.py",
        "cascade_pinn_package_source_sha256",
        "01d03aef3db704b5949935740e973f5e5a97fcf17bb6da325785b3000c50f433",
    ),
    (
        "mechanisms_package_source_path",
        "src/cascade_pinn/mechanisms/__init__.py",
        "mechanisms_package_source_sha256",
        "c6a1c45bd9364923c72ef95a2f2ecb9c3acd905b232a911a63e7477c835a9ad0",
    ),
    (
        "base_state_config_path",
        "configs/mechanisms/m_core_v02_base_states.json",
        "base_state_config_sha256",
        "02bc819a57bb177493c1460df8302ba07f19c3522f6d0781534b05e3832d2f78",
    ),
    (
        "bound_execution_config_path",
        "configs/mechanisms/m_core_v02_bound_execution.json",
        "bound_execution_config_sha256",
        "6b30d14ba1abed49b486cf329f25334238ba96de1158b48fae52d80094a56bf2",
    ),
    (
        "matched_union_config_path",
        "configs/mechanisms/m_core_matched_union_network_development_v0.2.json",
        "matched_union_config_sha256",
        "0a15fe59be1f7626ff6322ef8cc5b6cb262fd67c986d0034f043cf92d79ac957",
    ),
    (
        "operating_point_config_path",
        "configs/mechanisms/m_core_v02_operating_point_sensitivity.json",
        "operating_point_config_sha256",
        "0f1ddcbabb275029d32912feb1036c3ff9d86250e4d3a7141ecad76b7c8607bc",
    ),
    (
        "output_coordinates_config_path",
        "configs/mechanisms/m_core_v02_output_coordinates.json",
        "output_coordinates_config_sha256",
        "eedfd8bedef97b04e366291faaec6de6b68a3c039f16490017e5561ca8799cce",
    ),
    (
        "network_source_path",
        "src/cascade_pinn/physics/network.py",
        "network_source_sha256",
        "84a54d28aa17a25010ec18952782962fb3a0627c1e557eadccad8a484ba9c31e",
    ),
    (
        "phase1_roster_config_path",
        "configs/mechanisms/m_core_phase1_roster_development_v0.2.json",
        "phase1_roster_config_sha256",
        "8107f47ef7e9a2dbb21f1a06d8b00ce36d81793c87e7725376132945dc8fe220",
    ),
    (
        "partial_fifo_config_path",
        "configs/mechanisms/m_core_v02_partial_fifo_sensitivity.json",
        "partial_fifo_config_sha256",
        "37abb293b30d46403c24ea1bd36ae9ed36d63747f52253ec9669ff6ff5891c17",
    ),
    (
        "matched_union_source_path",
        "src/cascade_pinn/mechanisms/m_core_matched_union_network_v02.py",
        "matched_union_source_sha256",
        "f380bd69e810bbf9a7dfa8d30ba6f523c54dbb2c2e3bfce7d61c8b8b1b1be6d2",
    ),
    (
        "phase1_roster_source_path",
        "src/cascade_pinn/mechanisms/m_core_phase1_roster_v02.py",
        "phase1_roster_source_sha256",
        "4ee9679940f352682e6cd4c3bb67c96a4a0bf12505e34ae4fe5fc76e9e4e369d",
    ),
    (
        "base_state_source_path",
        "src/cascade_pinn/mechanisms/m_core_v02_base_states.py",
        "base_state_source_sha256",
        "26015a49c3215f5046c728231da8e5d076da482a2e71208181d49ce9a1adca3c",
    ),
    (
        "bound_execution_source_path",
        "src/cascade_pinn/mechanisms/m_core_v02_bound_execution.py",
        "bound_execution_source_sha256",
        "efe5ba22b5c987275727e34ee544d32e00478f87a5572654b16eec1311805a86",
    ),
    (
        "operating_point_source_path",
        "src/cascade_pinn/mechanisms/m_core_v02_operating_point_sensitivity.py",
        "operating_point_source_sha256",
        "6dcddd05823014f51c25d7b84ff4baca3777998a2dc438e519336328431c1326",
    ),
    (
        "output_coordinates_source_path",
        "src/cascade_pinn/mechanisms/m_core_v02_output_coordinates.py",
        "output_coordinates_source_sha256",
        "11e3e0d8a615d88ab832162a8a37369ef149cc28f188cbd22fa8818997e96719",
    ),
    (
        "partial_fifo_contract_source_path",
        "src/cascade_pinn/mechanisms/m_core_v02_partial_fifo_sensitivity.py",
        "partial_fifo_contract_source_sha256",
        "4ba43facb26cec7908f54ac194cc4d1725b638e4e36ad5b1dbcd05d616f17063",
    ),
    (
        "signal_execution_source_path",
        "src/cascade_pinn/mechanisms/m_core_v02_signal_execution.py",
        "signal_execution_source_sha256",
        "53654ea46b4dd626b9d294838d288a5f3423c17770ebb83e2e2ade449a0d033b",
    ),
    (
        "physics_package_source_path",
        "src/cascade_pinn/physics/__init__.py",
        "physics_package_source_sha256",
        "d6416f26abd68c6e39ae8c8871a2286f11448284482bbeee82e5ff8d0ee5d016",
    ),
    (
        "ctm_source_path",
        "src/cascade_pinn/physics/ctm.py",
        "ctm_source_sha256",
        "d89513c7526ae4e755dbb4b64a85482b95e5b6154b9c43ca954b1674823f2e6b",
    ),
    (
        "external_queue_source_path",
        "src/cascade_pinn/physics/external_queue.py",
        "external_queue_source_sha256",
        "f02605120208efcd615aaa4c2b24218bc4aaf8e995394b296ea7fd8c2271b1df",
    ),
    (
        "fundamental_diagram_source_path",
        "src/cascade_pinn/physics/fundamental_diagram.py",
        "fundamental_diagram_source_sha256",
        "33b28585e591597d38e003907a7da8cbf379a354eeb988eb6686cdf0f4858692",
    ),
    (
        "general_junction_source_path",
        "src/cascade_pinn/physics/general_junction.py",
        "general_junction_source_sha256",
        "2b5be6b283e7b0007b460d6f056eafc5cda4b7b95e7eadc585c3a21f97f402bf",
    ),
    (
        "integrated_signal_network_source_path",
        "src/cascade_pinn/physics/integrated_signal_network.py",
        "integrated_signal_network_source_sha256",
        "a8a6363ef5dd39106e8f81d85a5375c98c86b60c3dbf1e0e3889231a5d966d50",
    ),
    (
        "junctions_source_path",
        "src/cascade_pinn/physics/junctions.py",
        "junctions_source_sha256",
        "8ba87b3502485b59cb516aaaa21ad98799976e77d65508a75c9a43925ead4d64",
    ),
    (
        "matched_signal_projection_source_path",
        "src/cascade_pinn/physics/matched_signal_projection.py",
        "matched_signal_projection_source_sha256",
        "bc7a9758cd89d8fff165ac2689ad8272cff3d07a9621426ff91516871372c17b",
    ),
    (
        "partial_fifo_source_path",
        "src/cascade_pinn/physics/partial_fifo.py",
        "partial_fifo_source_sha256",
        "190feb201b1997c25fa4c6322b09b00f29e07d45e66cc9c79491f82c977fb152",
    ),
    (
        "queued_network_source_path",
        "src/cascade_pinn/physics/queued_network.py",
        "queued_network_source_sha256",
        "fe8efbe6692320f1f499a6afa918db302967e7eb77a6193da41cab6d0b4631f4",
    ),
    (
        "scenarios_source_path",
        "src/cascade_pinn/physics/scenarios.py",
        "scenarios_source_sha256",
        "5d529dfc0a54cfcb70d4f715201380273cc675eb76af18631711860d4ea83ad5",
    ),
    (
        "signals_source_path",
        "src/cascade_pinn/physics/signals.py",
        "signals_source_sha256",
        "8103c5875677b432a9bd23294dd90486365093e6ee6368ae4497c699b0b2931a",
    ),
    (
        "signal_execution_config_path",
        "configs/mechanisms/m_core_v02_signal_execution.json",
        "signal_execution_config_sha256",
        "d11c21b35ecba8fd76169d75f006ca04e6b72c79e1070cad63bcb06b3e968b06",
    ),
)


class MCoreV02PreEventQueueFixtureConfigurationError(ValueError):
    """The byte-bound software-fixture configuration is invalid."""


class MCoreV02PreEventQueueFixtureValidationError(ValueError):
    """The fixture specification or retained traffic evidence is invalid."""


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        + b"\n"
    )


def _dependency_closure_sha256() -> str:
    return _sha256(
        _canonical_bytes(
            [
                {"path": relative_path, "sha256": digest_value}
                for _path_key, relative_path, _digest_key, digest_value in _DIRECT_DEPENDENCIES
            ]
        )
    )


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCoreV02PreEventQueueFixtureConfigurationError(
                f"duplicate configuration key: {key}"
            )
        result[key] = value
    return result


def _decode_canonical_json(raw: bytes) -> dict[str, Any]:
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1 or b"\r" in raw:
        raise MCoreV02PreEventQueueFixtureConfigurationError(
            "configuration must be one canonical JSON record with one terminal LF"
        )
    try:
        document = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MCoreV02PreEventQueueFixtureConfigurationError(
            "configuration is not valid UTF-8 JSON"
        ) from exc
    if type(document) is not dict or _canonical_bytes(document) != raw:
        raise MCoreV02PreEventQueueFixtureConfigurationError(
            "configuration bytes are not canonical JSON"
        )
    return document


def _typed_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        return set(left) == set(right) and all(  # type: ignore[arg-type]
            _typed_equal(left[key], right[key])
            for key in left  # type: ignore[index,union-attr]
        )
    if type(left) is list:
        return len(left) == len(right) and all(  # type: ignore[arg-type]
            _typed_equal(a, b)
            for a, b in zip(left, right, strict=True)  # type: ignore[arg-type]
        )
    if type(left) is float:
        return left.hex() == right.hex()  # type: ignore[union-attr]
    return left == right


def _expected_document() -> dict[str, object]:
    return {
        "analytic_expectations": {
            "pre_event_first_boundary_queue_lower_bound": 0.025,
            "pre_event_terminal_queue_lower_bound": 0.5,
            "proof": (
                "source_admission_is_no_greater_than_source_fundamental_diagram_capacity_"
                "on_every_interval"
            ),
        },
        "claim_boundary": {
            "causal_effect_claimed": False,
            "empirical_evidence_claimed": False,
            "field_control_effectiveness_claimed": False,
            "formal_research_execution_allowed": False,
            "publication_readiness_claimed": False,
            "research_simulation_executed": False,
        },
        "dependency_binding": {
            path_key: path_value
            for path_key, path_value, _digest_key, _digest_value in _DIRECT_DEPENDENCIES
        }
        | {
            digest_key: digest_value
            for _path_key, _path_value, digest_key, digest_value in _DIRECT_DEPENDENCIES
        },
        "dependency_closure_sha256": _dependency_closure_sha256(),
        "execution_authorized": False,
        "fixture": {
            "analysis_arrival_rate": 0.2,
            "analysis_segment": {
                "end_time": 10.0,
                "interval_count": 80,
                "start_time": 2.0,
            },
            "base_state_id": BASE_STATE_ID,
            "event": {
                "active_movement_factor": 1.0,
                "event_id": EVENT_ID,
                "loss": 0.0,
            },
            "fixture_id": "M_CORE_V02_NONZERO_PRE_EVENT_SOURCE_QUEUE",
            "initial_external_queue": 0.0,
            "partial_fifo_restriction_id": PARTIAL_FIFO_RESTRICTION_ID,
            "pre_event_arrival_capacity_multiplier": 1.5,
            "pre_event_arrival_rate": 0.75,
            "pre_event_segment": {
                "end_time": 2.0,
                "interval_count": 20,
                "start_time": 0.0,
            },
            "signal_plan_id": SIGNAL_PLAN_ID,
            "solver_dt": 0.1,
            "solver_grid_id": SOLVER_GRID_ID,
            "source_congestion_wave_speed": 1.0,
            "source_fundamental_diagram_capacity": 0.5,
            "source_free_flow_speed": 1.0,
            "source_jam_density": 1.0,
            "source_link_id": "SOURCE",
            "topology_id": TOPOLOGY_ID,
            "vehicle_class_id": "AGGREGATE_VEHICLE_CLASS",
        },
        "schema_version": "0.2.0",
        "scientific_scope": {
            "domain": "urban_road_traffic_network_signal_control",
            "network_meaning": "road_transportation_network_only",
            "purpose": "result_neutral_nonzero_pre_event_source_queue_software_fixture",
        },
        "status": FIXTURE_STATUS,
    }


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(item) for item in value)
    return value


def _thaw(value: object) -> object:
    if type(value) is _MAPPING_PROXY_TYPE:
        return {key: _thaw(item) for key, item in value.items()}  # type: ignore[union-attr]
    if type(value) is tuple:
        return [_thaw(item) for item in value]
    return value


def _validate_deep_frozen(value: object, *, name: str = "configuration") -> None:
    if type(value) is _MAPPING_PROXY_TYPE:
        for key, item in value.items():  # type: ignore[union-attr]
            if type(key) is not str:
                raise TypeError(f"{name} keys must be exact strings")
            _validate_deep_frozen(item, name=f"{name}.{key}")
        return
    if type(value) is tuple:
        for index, item in enumerate(value):
            _validate_deep_frozen(item, name=f"{name}[{index}]")
        return
    if type(value) not in {str, int, float, bool, type(None)}:
        raise TypeError(f"{name} contains a noncanonical runtime type")


def _validate_document(document: object) -> dict[str, Any]:
    if type(document) is not dict or not _typed_equal(document, _expected_document()):
        raise MCoreV02PreEventQueueFixtureConfigurationError(
            "fixture configuration semantics drifted"
        )
    fixture = document["fixture"]
    if type(fixture) is not dict:
        raise MCoreV02PreEventQueueFixtureConfigurationError("fixture must be an object")
    arrival = fixture["pre_event_arrival_rate"]
    multiplier = fixture["pre_event_arrival_capacity_multiplier"]
    capacity = fixture["source_fundamental_diagram_capacity"]
    free_flow_speed = fixture["source_free_flow_speed"]
    congestion_wave_speed = fixture["source_congestion_wave_speed"]
    jam_density = fixture["source_jam_density"]
    if (
        type(arrival) is not float
        or type(multiplier) is not float
        or type(capacity) is not float
        or type(free_flow_speed) is not float
        or type(congestion_wave_speed) is not float
        or type(jam_density) is not float
        or capacity.hex()
        != (
            congestion_wave_speed * (jam_density / (1.0 + congestion_wave_speed / free_flow_speed))
        ).hex()
        or arrival.hex() != (multiplier * capacity).hex()
        or not capacity < arrival
    ):
        raise MCoreV02PreEventQueueFixtureConfigurationError(
            "pre-event arrival must be the declared analytic overload"
        )
    return document


def _validate_direct_dependencies(document: Mapping[str, object]) -> None:
    bindings = document["dependency_binding"]
    if type(bindings) is not dict:
        raise MCoreV02PreEventQueueFixtureConfigurationError("dependency_binding must be an object")
    for path_key, relative_path, digest_key, expected_digest in _DIRECT_DEPENDENCIES:
        if bindings.get(path_key) != relative_path or bindings.get(digest_key) != expected_digest:
            raise MCoreV02PreEventQueueFixtureConfigurationError(
                f"dependency declaration drifted: {relative_path}"
            )
        path = PROJECT_ROOT / relative_path
        if not path.is_file() or _sha256(path.read_bytes()) != expected_digest:
            raise MCoreV02PreEventQueueFixtureConfigurationError(
                f"bound dependency bytes drifted: {relative_path}"
            )


@dataclass(frozen=True, slots=True)
class MCoreV02PreEventQueueFixtureContract:
    path: Path
    sha256: str
    document: Mapping[str, object]

    def __post_init__(self) -> None:
        if type(self.path) is not type(M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH):
            raise TypeError("contract.path must be an exact platform Path")
        if self.path.resolve() != M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH.resolve():
            raise MCoreV02PreEventQueueFixtureConfigurationError("contract path is not canonical")
        if self.sha256 != M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_SHA256:
            raise MCoreV02PreEventQueueFixtureConfigurationError("contract digest drifted")
        _validate_deep_frozen(self.document)
        if not _typed_equal(_thaw(self.document), _expected_document()):
            raise MCoreV02PreEventQueueFixtureConfigurationError(
                "frozen contract semantics drifted"
            )


def load_m_core_v02_pre_event_queue_fixture_contract(
    config_path: Path = M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH,
) -> MCoreV02PreEventQueueFixtureContract:
    if type(config_path) is not type(M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH):
        raise TypeError("config_path must be an exact platform Path")
    if config_path.resolve() != M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH.resolve():
        raise MCoreV02PreEventQueueFixtureConfigurationError(
            "fixture configuration path is not canonical"
        )
    raw = config_path.read_bytes()
    if _sha256(raw) != M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_SHA256:
        raise MCoreV02PreEventQueueFixtureConfigurationError("fixture configuration digest drifted")
    document = _validate_document(_decode_canonical_json(raw))
    _validate_direct_dependencies(document)
    return MCoreV02PreEventQueueFixtureContract(
        path=config_path,
        sha256=_sha256(raw),
        document=_deep_freeze(document),  # type: ignore[arg-type]
    )


def validate_m_core_v02_pre_event_queue_fixture_contract(contract: object) -> None:
    if type(contract) is not MCoreV02PreEventQueueFixtureContract:
        raise TypeError("contract must be an exact MCoreV02PreEventQueueFixtureContract")
    MCoreV02PreEventQueueFixtureContract.__post_init__(contract)
    canonical = load_m_core_v02_pre_event_queue_fixture_contract(contract.path)
    if not _typed_equal(_thaw(contract.document), _thaw(canonical.document)):
        raise MCoreV02PreEventQueueFixtureConfigurationError(
            "contract does not equal canonical configuration"
        )


def _strict_float(value: object, *, name: str, nonnegative: bool = True) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise TypeError(f"{name} must be an exact finite float")
    if nonnegative and value < 0.0:
        raise ValueError(f"{name} must be non-negative")
    return value


def _hex64(value: object, *, name: str) -> str:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise TypeError(f"{name} must be lowercase SHA-256")
    return value


def _spec_payload() -> dict[str, object]:
    return {
        "configuration_sha256": M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_SHA256,
        "dependency_closure_sha256": _dependency_closure_sha256(),
        "fixture_id": "M_CORE_V02_NONZERO_PRE_EVENT_SOURCE_QUEUE",
        "fixture_scope": SOFTWARE_VERIFICATION_ONLY,
        "topology_id": TOPOLOGY_ID,
        "solver_grid_id": SOLVER_GRID_ID,
        "partial_fifo_restriction_id": PARTIAL_FIFO_RESTRICTION_ID,
        "base_state_id": BASE_STATE_ID,
        "signal_plan_id": SIGNAL_PLAN_ID,
        "event_id": EVENT_ID,
        "dt_binary64_hex": DT.hex(),
        "source_free_flow_speed_binary64_hex": SOURCE_FREE_FLOW_SPEED.hex(),
        "source_congestion_wave_speed_binary64_hex": SOURCE_CONGESTION_WAVE_SPEED.hex(),
        "source_jam_density_binary64_hex": SOURCE_JAM_DENSITY.hex(),
        "source_capacity_binary64_hex": SOURCE_CAPACITY.hex(),
        "pre_event_arrival_binary64_hex": PRE_EVENT_ARRIVAL_RATE.hex(),
        "analysis_arrival_binary64_hex": ANALYSIS_ARRIVAL_RATE.hex(),
        "initial_external_queue_binary64_hex": INITIAL_EXTERNAL_QUEUE.hex(),
        "pre_event_interval_count": PRE_EVENT_INTERVAL_COUNT,
        "analysis_interval_count": ANALYSIS_INTERVAL_COUNT,
        "execution_authorized": False,
        "formal_research_eligible": False,
        "attempt_eligible": False,
        "raw_pair_eligible": False,
        "scientific_sample": False,
    }


@dataclass(frozen=True, slots=True)
class MCoreV02PreEventQueueFixtureSpec:
    contract: MCoreV02PreEventQueueFixtureContract
    dependency_closure_sha256: str
    fixture_id: str
    fixture_scope: str
    topology_id: str
    solver_grid_id: str
    partial_fifo_restriction_id: str
    base_state_id: str
    signal_plan_id: str
    event_id: str
    dt: float
    source_free_flow_speed: float
    source_congestion_wave_speed: float
    source_jam_density: float
    source_capacity: float
    pre_event_arrival_rate: float
    analysis_arrival_rate: float
    initial_external_queue: float
    pre_event_interval_count: int
    analysis_interval_count: int
    execution_authorized: bool
    formal_research_eligible: bool
    attempt_eligible: bool
    raw_pair_eligible: bool
    scientific_sample: bool
    content_sha256: str

    def __post_init__(self) -> None:
        validate_m_core_v02_pre_event_queue_fixture_contract(self.contract)
        if (
            _hex64(
                self.dependency_closure_sha256,
                name="spec.dependency_closure_sha256",
            )
            != _dependency_closure_sha256()
        ):
            raise MCoreV02PreEventQueueFixtureValidationError(
                "fixture spec dependency closure drifted"
            )
        expected = {
            "fixture_id": "M_CORE_V02_NONZERO_PRE_EVENT_SOURCE_QUEUE",
            "fixture_scope": SOFTWARE_VERIFICATION_ONLY,
            "topology_id": TOPOLOGY_ID,
            "solver_grid_id": SOLVER_GRID_ID,
            "partial_fifo_restriction_id": PARTIAL_FIFO_RESTRICTION_ID,
            "base_state_id": BASE_STATE_ID,
            "signal_plan_id": SIGNAL_PLAN_ID,
            "event_id": EVENT_ID,
        }
        for name, value in expected.items():
            if type(getattr(self, name)) is not str or getattr(self, name) != value:
                raise MCoreV02PreEventQueueFixtureValidationError(f"{name} drifted")
        for name, value in (
            ("dt", DT),
            ("source_free_flow_speed", SOURCE_FREE_FLOW_SPEED),
            ("source_congestion_wave_speed", SOURCE_CONGESTION_WAVE_SPEED),
            ("source_jam_density", SOURCE_JAM_DENSITY),
            ("source_capacity", SOURCE_CAPACITY),
            ("pre_event_arrival_rate", PRE_EVENT_ARRIVAL_RATE),
            ("analysis_arrival_rate", ANALYSIS_ARRIVAL_RATE),
            ("initial_external_queue", INITIAL_EXTERNAL_QUEUE),
        ):
            observed = _strict_float(getattr(self, name), name=name)
            if observed.hex() != value.hex():
                raise MCoreV02PreEventQueueFixtureValidationError(f"{name} drifted")
        if self.initial_external_queue.hex() != (0.0).hex():
            raise MCoreV02PreEventQueueFixtureValidationError(
                "initial external queue must be exact positive zero"
            )
        if (
            type(self.pre_event_interval_count) is not int
            or self.pre_event_interval_count != PRE_EVENT_INTERVAL_COUNT
            or type(self.analysis_interval_count) is not int
            or self.analysis_interval_count != ANALYSIS_INTERVAL_COUNT
        ):
            raise MCoreV02PreEventQueueFixtureValidationError("segment interval counts drifted")
        for name in (
            "execution_authorized",
            "formal_research_eligible",
            "attempt_eligible",
            "raw_pair_eligible",
            "scientific_sample",
        ):
            if getattr(self, name) is not False:
                raise MCoreV02PreEventQueueFixtureValidationError(
                    f"fixture-only boundary drifted: {name}"
                )
        expected_digest = _sha256(_canonical_bytes(_spec_payload()))
        if _hex64(self.content_sha256, name="spec.content_sha256") != expected_digest:
            raise MCoreV02PreEventQueueFixtureValidationError("fixture spec digest drifted")


def construct_m_core_v02_pre_event_queue_fixture(
    *,
    config_path: Path = M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH,
) -> MCoreV02PreEventQueueFixtureSpec:
    contract = load_m_core_v02_pre_event_queue_fixture_contract(config_path)
    return MCoreV02PreEventQueueFixtureSpec(
        contract=contract,
        dependency_closure_sha256=_dependency_closure_sha256(),
        fixture_id="M_CORE_V02_NONZERO_PRE_EVENT_SOURCE_QUEUE",
        fixture_scope=SOFTWARE_VERIFICATION_ONLY,
        topology_id=TOPOLOGY_ID,
        solver_grid_id=SOLVER_GRID_ID,
        partial_fifo_restriction_id=PARTIAL_FIFO_RESTRICTION_ID,
        base_state_id=BASE_STATE_ID,
        signal_plan_id=SIGNAL_PLAN_ID,
        event_id=EVENT_ID,
        dt=DT,
        source_free_flow_speed=SOURCE_FREE_FLOW_SPEED,
        source_congestion_wave_speed=SOURCE_CONGESTION_WAVE_SPEED,
        source_jam_density=SOURCE_JAM_DENSITY,
        source_capacity=SOURCE_CAPACITY,
        pre_event_arrival_rate=PRE_EVENT_ARRIVAL_RATE,
        analysis_arrival_rate=ANALYSIS_ARRIVAL_RATE,
        initial_external_queue=INITIAL_EXTERNAL_QUEUE,
        pre_event_interval_count=PRE_EVENT_INTERVAL_COUNT,
        analysis_interval_count=ANALYSIS_INTERVAL_COUNT,
        execution_authorized=False,
        formal_research_eligible=False,
        attempt_eligible=False,
        raw_pair_eligible=False,
        scientific_sample=False,
        content_sha256=_sha256(_canonical_bytes(_spec_payload())),
    )


def validate_m_core_v02_pre_event_queue_fixture(spec: object) -> None:
    if type(spec) is not MCoreV02PreEventQueueFixtureSpec:
        raise TypeError("spec must be an exact MCoreV02PreEventQueueFixtureSpec")
    MCoreV02PreEventQueueFixtureSpec.__post_init__(spec)


@dataclass(frozen=True, slots=True)
class _FixtureComponents:
    network: SynchronousNetworkCTM
    initial_densities: Mapping[str, NDArray[np.float64]]
    lane_counts: Mapping[str, int]
    pre_event_times: NDArray[np.float64]
    analysis_times: NDArray[np.float64]


def _build_fixture_components() -> _FixtureComponents:
    matched_pair = matched_union.build_m_core_matched_union_pair_v02(solver_grid_id=SOLVER_GRID_ID)
    arm = matched_pair.arm_by_topology[TOPOLOGY_ID]
    companion = partial_fifo.build_m_core_v02_partial_fifo_sensitivity_companion()
    restriction = partial_fifo.get_m_core_v02_partial_fifo_endpoint_restriction(
        companion,
        structure_id=PARTIAL_FIFO_RESTRICTION_ID,
        topology_id=TOPOLOGY_ID,
    )
    network = bound_execution._construct_executable_network(
        arm=arm,
        restriction=restriction,
        source_arrival_rate=PRE_EVENT_ARRIVAL_RATE,
        applied_capacity_event_epsilon=0.0,
        event_location_id="UPSTREAM",
        recovery_id="ABRUPT",
    )
    source_link = next(link for link in network.links if link.link_id == SOURCE_ORDER[0])
    for name, observed, expected in (
        ("free-flow speed", source_link.fd.free_flow_speed, SOURCE_FREE_FLOW_SPEED),
        (
            "congestion-wave speed",
            source_link.fd.congestion_wave_speed,
            SOURCE_CONGESTION_WAVE_SPEED,
        ),
        ("jam density", source_link.fd.jam_density, SOURCE_JAM_DENSITY),
        ("capacity", source_link.fd.capacity, SOURCE_CAPACITY),
    ):
        if type(observed) is not float or observed.hex() != expected.hex():
            raise MCoreV02PreEventQueueFixtureValidationError(
                f"canonical SOURCE fundamental-diagram {name} drifted"
            )
    if network.dt.hex() != DT.hex():
        raise MCoreV02PreEventQueueFixtureValidationError("canonical network dt drifted")
    base_state = base_states.construct_m_core_v02_base_state(BASE_STATE_ID, SOLVER_GRID_ID)
    pre_plan = signal_execution.construct_m_core_v02_signal_execution_plan(
        TOPOLOGY_ID,
        SOLVER_GRID_ID,
        "PRE_EVENT",
        PRE_EVENT_INTERVAL_COUNT,
    )
    analysis_plan = signal_execution.construct_m_core_v02_signal_execution_plan(
        TOPOLOGY_ID,
        SOLVER_GRID_ID,
        "ANALYSIS",
        ANALYSIS_INTERVAL_COUNT,
    )
    return _FixtureComponents(
        network=network,
        initial_densities=base_state.densities,
        lane_counts=arm.lane_count_by_link,
        pre_event_times=pre_plan.boundary_times,
        analysis_times=analysis_plan.boundary_times,
    )


def _immutable_array(values: object, *, name: str, ndim: int) -> NDArray[np.float64]:
    if type(values) is not np.ndarray or values.dtype != np.dtype(np.float64):
        raise TypeError(f"{name} must be an exact float64 ndarray")
    if values.ndim != ndim or not np.all(np.isfinite(values)):
        raise ValueError(f"{name} has invalid shape or non-finite values")
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    frozen = np.frombuffer(contiguous.tobytes(order="C"), dtype=np.float64).reshape(
        contiguous.shape
    )
    return frozen


def _validate_evidence_array(values: object, *, name: str, ndim: int) -> NDArray[np.float64]:
    if (
        type(values) is not np.ndarray
        or values.dtype != np.dtype(np.float64)
        or values.ndim != ndim
        or values.flags.writeable
        or not values.flags.c_contiguous
        or not np.all(np.isfinite(values))
    ):
        raise TypeError(f"{name} must be immutable contiguous finite float64 evidence")
    owner: object = values
    seen: set[int] = set()
    while isinstance(owner, np.ndarray):
        if id(owner) in seen:
            raise TypeError(f"{name} has cyclic array backing")
        seen.add(id(owner))
        if owner.base is None:
            break
        owner = owner.base
    if not isinstance(owner, bytes):
        raise TypeError(f"{name} must have immutable bytes backing")
    return values


def _array_sha256(values: NDArray[np.float64]) -> str:
    canonical = np.ascontiguousarray(values, dtype="<f8")
    return _sha256(canonical.tobytes(order="C"))


def _cumulative_from_rates(rates: NDArray[np.float64], *, dt: float) -> NDArray[np.float64]:
    return bound_execution.accumulate_m_core_v02_interval_rates_fsum(rates, dt=dt)


def _validate_queue_recurrence(
    result: queued_network.QueuedNetworkSimulationResult,
    *,
    expected_arrival: float,
    expected_initial_queue: float,
    name: str,
) -> None:
    arrival = result.arrival_rates
    queue = result.queues
    available = result.step_start_available_rates
    admitted = result.admitted_rates
    if not np.all(arrival == expected_arrival):
        raise MCoreV02PreEventQueueFixtureValidationError(f"{name} arrival overlay drifted")
    if float(queue[0, 0, 0]).hex() != expected_initial_queue.hex():
        raise MCoreV02PreEventQueueFixtureValidationError(f"{name} initial queue drifted")
    reconstructed_available = queue[:-1] / DT + arrival
    if not np.array_equal(available, reconstructed_available):
        raise MCoreV02PreEventQueueFixtureValidationError(
            f"{name} availability is not Q/dt plus arrival"
        )
    canonical_next = DT * (available - admitted)
    if not np.array_equal(queue[1:], canonical_next):
        raise MCoreV02PreEventQueueFixtureValidationError(
            f"{name} queue does not follow the canonical update"
        )
    direct_next = queue[:-1] + DT * (arrival - admitted)
    if not np.array_equal(
        result.external_queues.queue_recurrence_roundoff,
        queue[1:] - direct_next,
    ):
        raise MCoreV02PreEventQueueFixtureValidationError(
            f"{name} queue recurrence roundoff evidence drifted"
        )
    if np.any(admitted < 0.0) or np.any(admitted > available):
        raise MCoreV02PreEventQueueFixtureValidationError(
            f"{name} admitted rate left its available interval"
        )
    if np.any(admitted > SOURCE_CAPACITY):
        raise MCoreV02PreEventQueueFixtureValidationError(
            f"{name} source admission exceeded source fundamental-diagram capacity"
        )


def _validate_mass_residuals(
    result: queued_network.QueuedNetworkSimulationResult,
    *,
    name: str,
) -> None:
    ledger = result.augmented_mass_ledger
    tolerance = result.mass_balance_tolerance
    for index, residual in enumerate(ledger.step_residuals):
        scale = max(
            1.0,
            abs(float(ledger.augmented_mass[index])),
            abs(float(ledger.augmented_mass[index + 1])),
        )
        if abs(float(residual)) > tolerance * scale:
            raise MCoreV02PreEventQueueFixtureValidationError(
                f"{name} augmented step mass residual exceeded tolerance"
            )
    for index, residual in enumerate(ledger.cumulative_residuals):
        scale = max(
            1.0, abs(float(ledger.augmented_mass[0])), abs(float(ledger.augmented_mass[index + 1]))
        )
        if abs(float(residual)) > tolerance * scale:
            raise MCoreV02PreEventQueueFixtureValidationError(
                f"{name} augmented cumulative mass residual exceeded tolerance"
            )


def _evidence_payload(
    spec: MCoreV02PreEventQueueFixtureSpec,
    pre_event_result: queued_network.QueuedNetworkSimulationResult,
    analysis_result: queued_network.QueuedNetworkSimulationResult,
    cumulative_admitted: NDArray[np.float64],
    cumulative_discharged: NDArray[np.float64],
    terminal_flow_sha256: str,
) -> dict[str, object]:
    return {
        "fixture_spec_sha256": spec.content_sha256,
        "dependency_closure_sha256": spec.dependency_closure_sha256,
        "pre_event_result_sha256": pre_event_result.ordered_identity_binding_sha256,
        "analysis_result_sha256": analysis_result.ordered_identity_binding_sha256,
        "analysis_cumulative_admitted_sha256": _array_sha256(cumulative_admitted),
        "analysis_cumulative_discharged_sha256": _array_sha256(cumulative_discharged),
        "terminal_flow_sha256": terminal_flow_sha256,
        "terminal_boundary_index": ANALYSIS_INTERVAL_COUNT,
        "terminal_model_time_binary64_hex": (10.0).hex(),
        "density_state_advanced": False,
        "external_queue_advanced": False,
        "cumulative_ledgers_advanced": False,
        "terminal_flux_integrated": False,
        "fixture_scope": SOFTWARE_VERIFICATION_ONLY,
        "status": FIXTURE_STATUS,
        "execution_authorized": False,
        "formal_research_eligible": False,
        "attempt_eligible": False,
        "raw_pair_eligible": False,
        "scientific_sample": False,
    }


@dataclass(frozen=True, slots=True)
class MCoreV02PreEventQueueFixtureEvidence:
    fixture_spec: MCoreV02PreEventQueueFixtureSpec
    dependency_closure_sha256: str
    pre_event_result: queued_network.QueuedNetworkSimulationResult
    analysis_result: queued_network.QueuedNetworkSimulationResult
    analysis_cumulative_admitted: NDArray[np.float64]
    analysis_cumulative_discharged: NDArray[np.float64]
    terminal_flow_sha256: str
    terminal_boundary_index: int
    terminal_model_time: float
    density_state_advanced: bool
    external_queue_advanced: bool
    cumulative_ledgers_advanced: bool
    terminal_flux_integrated: bool
    fixture_scope: str
    status: str
    execution_authorized: bool
    formal_research_eligible: bool
    attempt_eligible: bool
    raw_pair_eligible: bool
    scientific_sample: bool
    content_sha256: str

    def __post_init__(self) -> None:
        _validate_fixture_evidence(self)


def _validate_fixture_evidence(evidence: MCoreV02PreEventQueueFixtureEvidence) -> None:
    validate_m_core_v02_pre_event_queue_fixture(evidence.fixture_spec)
    if (
        _hex64(
            evidence.dependency_closure_sha256,
            name="evidence.dependency_closure_sha256",
        )
        != evidence.fixture_spec.dependency_closure_sha256
    ):
        raise MCoreV02PreEventQueueFixtureValidationError(
            "fixture evidence dependency closure drifted"
        )
    if type(evidence.pre_event_result) is not queued_network.QueuedNetworkSimulationResult:
        raise TypeError("pre_event_result must be exact QueuedNetworkSimulationResult")
    if type(evidence.analysis_result) is not queued_network.QueuedNetworkSimulationResult:
        raise TypeError("analysis_result must be exact QueuedNetworkSimulationResult")
    queued_network.QueuedNetworkSimulationResult.__post_init__(evidence.pre_event_result)
    queued_network.QueuedNetworkSimulationResult.__post_init__(evidence.analysis_result)
    components = _build_fixture_components()
    pre = evidence.pre_event_result
    analysis = evidence.analysis_result
    for result, segment_id in ((pre, "PRE_EVENT"), (analysis, "ANALYSIS")):
        bound_execution.validate_m_core_v02_queued_segment_software_adapter_result(
            canonical_network=components.network,
            lane_counts=components.lane_counts,
            result=result,
            segment_id=segment_id,
        )
    if bound_execution._network_replay_spec_sha256(
        pre.network_result.network_spec
    ) != bound_execution._network_replay_spec_sha256(analysis.network_result.network_spec):
        raise MCoreV02PreEventQueueFixtureValidationError(
            "PRE_EVENT and ANALYSIS replay-specs drifted apart"
        )
    if (
        pre.source_link_ids != SOURCE_ORDER
        or pre.sink_link_ids != SINK_ORDER
        or pre.class_ids != VEHICLE_CLASS_ORDER
        or pre.link_ids != LINK_ORDER
        or analysis.source_link_ids != SOURCE_ORDER
        or analysis.sink_link_ids != SINK_ORDER
        or analysis.class_ids != VEHICLE_CLASS_ORDER
        or analysis.link_ids != LINK_ORDER
    ):
        raise MCoreV02PreEventQueueFixtureValidationError("traffic axes drifted")
    if not np.array_equal(pre.times, components.pre_event_times) or pre.times.size != 21:
        raise MCoreV02PreEventQueueFixtureValidationError("PRE_EVENT must retain 21 N+1 boundaries")
    if not np.array_equal(analysis.times, components.analysis_times) or analysis.times.size != 81:
        raise MCoreV02PreEventQueueFixtureValidationError("ANALYSIS must retain 81 N+1 boundaries")
    if pre.arrival_rates.shape != (20, 1, 1) or analysis.arrival_rates.shape != (80, 1, 1):
        raise MCoreV02PreEventQueueFixtureValidationError(
            "segment arrival evidence must contain exactly N intervals"
        )
    for link_id in LINK_ORDER:
        if _array_sha256(pre.link_densities[link_id][0]) != _array_sha256(
            components.initial_densities[link_id]
        ):
            raise MCoreV02PreEventQueueFixtureValidationError(
                "PRE_EVENT did not start from the fixed FREE state"
            )
        if _array_sha256(pre.link_densities[link_id][-1]) != _array_sha256(
            analysis.link_densities[link_id][0]
        ):
            raise MCoreV02PreEventQueueFixtureValidationError(
                "PRE_EVENT-to-ANALYSIS density handoff drifted"
            )
    _validate_queue_recurrence(
        pre,
        expected_arrival=PRE_EVENT_ARRIVAL_RATE,
        expected_initial_queue=INITIAL_EXTERNAL_QUEUE,
        name="PRE_EVENT",
    )
    pre_terminal_queue = float(pre.queues[-1, 0, 0])
    if float(pre.queues[1, 0, 0]) < PRE_EVENT_FIRST_QUEUE_LOWER_BOUND:
        raise MCoreV02PreEventQueueFixtureValidationError(
            "PRE_EVENT first queue boundary violated the analytic lower bound"
        )
    if pre_terminal_queue < PRE_EVENT_TERMINAL_QUEUE_LOWER_BOUND:
        raise MCoreV02PreEventQueueFixtureValidationError(
            "PRE_EVENT terminal queue violated the analytic lower bound"
        )
    if float(analysis.queues[0, 0, 0]).hex() != pre_terminal_queue.hex():
        raise MCoreV02PreEventQueueFixtureValidationError(
            "PRE_EVENT-to-ANALYSIS external queue handoff drifted"
        )
    _validate_queue_recurrence(
        analysis,
        expected_arrival=ANALYSIS_ARRIVAL_RATE,
        expected_initial_queue=pre_terminal_queue,
        name="ANALYSIS",
    )
    for result, name in ((pre, "PRE_EVENT"), (analysis, "ANALYSIS")):
        for node_flow in result.network_result.node_flow_history:
            expected_a = np.asarray((1.0, 1.0), dtype=np.float64)
            expected_b = np.asarray((0.0, 1.0, 1.0), dtype=np.float64)
            observed_a = node_flow["A"].movement_capacity_factors
            observed_b = node_flow["B"].movement_capacity_factors
            if (
                observed_a.shape != expected_a.shape
                or observed_a.tobytes(order="C") != expected_a.tobytes(order="C")
                or observed_b.shape != expected_b.shape
                or observed_b.tobytes(order="C") != expected_b.tobytes(order="C")
            ):
                raise MCoreV02PreEventQueueFixtureValidationError(
                    f"{name} signal/no-event movement factors drifted"
                )
        _validate_mass_residuals(result, name=name)
    admitted = _validate_evidence_array(
        evidence.analysis_cumulative_admitted,
        name="analysis_cumulative_admitted",
        ndim=1,
    )
    discharged = _validate_evidence_array(
        evidence.analysis_cumulative_discharged,
        name="analysis_cumulative_discharged",
        ndim=2,
    )
    if admitted.shape != (81,) or discharged.shape != (81, 2):
        raise MCoreV02PreEventQueueFixtureValidationError(
            "analysis cumulative evidence must retain N+1 boundaries"
        )
    if admitted[0].hex() != (0.0).hex() or any(
        value.hex() != (0.0).hex() for value in discharged[0]
    ):
        raise MCoreV02PreEventQueueFixtureValidationError(
            "analysis cumulative origins must be exact positive zero"
        )
    expected_admitted = _cumulative_from_rates(
        np.asarray(analysis.admitted_rates[:, 0, :], dtype=np.float64),
        dt=DT,
    )[:, 0]
    expected_discharged = _cumulative_from_rates(
        np.asarray(analysis.sink_discharge_rates[:, :, 0], dtype=np.float64),
        dt=DT,
    )
    if not np.array_equal(admitted, expected_admitted) or not np.array_equal(
        discharged, expected_discharged
    ):
        raise MCoreV02PreEventQueueFixtureValidationError(
            "analysis cumulative evidence was not reset and integrated over N intervals"
        )
    if (
        type(evidence.terminal_boundary_index) is not int
        or evidence.terminal_boundary_index != ANALYSIS_INTERVAL_COUNT
        or _strict_float(evidence.terminal_model_time, name="terminal_model_time").hex()
        != (10.0).hex()
    ):
        raise MCoreV02PreEventQueueFixtureValidationError("terminal N+1 identity drifted")
    for name in (
        "density_state_advanced",
        "external_queue_advanced",
        "cumulative_ledgers_advanced",
        "terminal_flux_integrated",
        "execution_authorized",
        "formal_research_eligible",
        "attempt_eligible",
        "raw_pair_eligible",
        "scientific_sample",
    ):
        if getattr(evidence, name) is not False:
            raise MCoreV02PreEventQueueFixtureValidationError(
                f"terminal or fixture-only boundary drifted: {name}"
            )
    if (
        type(evidence.fixture_scope) is not str
        or evidence.fixture_scope != SOFTWARE_VERIFICATION_ONLY
        or type(evidence.status) is not str
        or evidence.status != FIXTURE_STATUS
    ):
        raise MCoreV02PreEventQueueFixtureValidationError("fixture scope or status drifted")
    final_state = MappingProxyType(
        {link_id: analysis.link_densities[link_id][-1] for link_id in LINK_ORDER}
    )
    final_queue = float(analysis.queues[-1, 0, 0])
    before_density = tuple(_array_sha256(final_state[link_id]) for link_id in LINK_ORDER)
    _, terminal_flow = bound_execution.compute_m_core_v02_terminal_flow_dry_run_core(
        canonical_network=components.network,
        final_densities=final_state,
        final_external_queue=final_queue,
        terminal_arrival_rate=ANALYSIS_ARRIVAL_RATE,
        model_time=10.0,
    )
    after_density = tuple(_array_sha256(final_state[link_id]) for link_id in LINK_ORDER)
    if before_density != after_density:
        raise MCoreV02PreEventQueueFixtureValidationError("terminal dry run advanced density state")
    expected_terminal_sha = bound_execution._network_flux_sha256(terminal_flow)
    if _hex64(evidence.terminal_flow_sha256, name="terminal_flow_sha256") != (
        expected_terminal_sha
    ):
        raise MCoreV02PreEventQueueFixtureValidationError("terminal dry-run flow drifted")
    payload = _evidence_payload(
        evidence.fixture_spec,
        pre,
        analysis,
        admitted,
        discharged,
        expected_terminal_sha,
    )
    expected_content = _sha256(_canonical_bytes(payload))
    if _hex64(evidence.content_sha256, name="evidence.content_sha256") != expected_content:
        raise MCoreV02PreEventQueueFixtureValidationError("fixture evidence digest drifted")


def run_m_core_v02_pre_event_queue_fixture(
    fixture_spec: MCoreV02PreEventQueueFixtureSpec,
) -> MCoreV02PreEventQueueFixtureEvidence:
    """Run the isolated road-traffic software fixture, never a research execution."""

    validate_m_core_v02_pre_event_queue_fixture(fixture_spec)
    components = _build_fixture_components()
    pre_arrivals = np.full((20, 1, 1), PRE_EVENT_ARRIVAL_RATE, dtype=np.float64)
    pre = bound_execution.run_m_core_v02_queued_segment_software_adapter(
        canonical_network=components.network,
        initial_densities=components.initial_densities,
        lane_counts=components.lane_counts,
        initial_external_queue=INITIAL_EXTERNAL_QUEUE,
        arrival_rates=pre_arrivals,
        start_time=0.0,
        segment_id="PRE_EVENT",
    )
    analysis_initial_densities, analysis_initial_queue = (
        bound_execution.extract_m_core_v02_queued_segment_terminal_state(pre)
    )
    analysis_arrivals = np.full((80, 1, 1), ANALYSIS_ARRIVAL_RATE, dtype=np.float64)
    analysis = bound_execution.run_m_core_v02_queued_segment_software_adapter(
        canonical_network=components.network,
        initial_densities=analysis_initial_densities,
        lane_counts=components.lane_counts,
        initial_external_queue=analysis_initial_queue,
        arrival_rates=analysis_arrivals,
        start_time=2.0,
        segment_id="ANALYSIS",
    )
    cumulative_admitted_2d = _cumulative_from_rates(
        np.asarray(analysis.admitted_rates[:, 0, :], dtype=np.float64),
        dt=DT,
    )
    cumulative_admitted = _immutable_array(
        cumulative_admitted_2d[:, 0],
        name="analysis_cumulative_admitted",
        ndim=1,
    )
    cumulative_discharged = _cumulative_from_rates(
        np.asarray(analysis.sink_discharge_rates[:, :, 0], dtype=np.float64),
        dt=DT,
    )
    final_state = MappingProxyType(
        {link_id: analysis.link_densities[link_id][-1] for link_id in LINK_ORDER}
    )
    final_queue = float(analysis.queues[-1, 0, 0])
    _, terminal_flow = bound_execution.compute_m_core_v02_terminal_flow_dry_run_core(
        canonical_network=components.network,
        final_densities=final_state,
        final_external_queue=final_queue,
        terminal_arrival_rate=ANALYSIS_ARRIVAL_RATE,
        model_time=10.0,
    )
    terminal_flow_sha256 = bound_execution._network_flux_sha256(terminal_flow)
    content_sha256 = _sha256(
        _canonical_bytes(
            _evidence_payload(
                fixture_spec,
                pre,
                analysis,
                cumulative_admitted,
                cumulative_discharged,
                terminal_flow_sha256,
            )
        )
    )
    return MCoreV02PreEventQueueFixtureEvidence(
        fixture_spec=fixture_spec,
        dependency_closure_sha256=fixture_spec.dependency_closure_sha256,
        pre_event_result=pre,
        analysis_result=analysis,
        analysis_cumulative_admitted=cumulative_admitted,
        analysis_cumulative_discharged=cumulative_discharged,
        terminal_flow_sha256=terminal_flow_sha256,
        terminal_boundary_index=ANALYSIS_INTERVAL_COUNT,
        terminal_model_time=10.0,
        density_state_advanced=False,
        external_queue_advanced=False,
        cumulative_ledgers_advanced=False,
        terminal_flux_integrated=False,
        fixture_scope=SOFTWARE_VERIFICATION_ONLY,
        status=FIXTURE_STATUS,
        execution_authorized=False,
        formal_research_eligible=False,
        attempt_eligible=False,
        raw_pair_eligible=False,
        scientific_sample=False,
        content_sha256=content_sha256,
    )


def validate_m_core_v02_pre_event_queue_fixture_evidence(evidence: object) -> None:
    if type(evidence) is not MCoreV02PreEventQueueFixtureEvidence:
        raise TypeError("evidence must be exact MCoreV02PreEventQueueFixtureEvidence")
    MCoreV02PreEventQueueFixtureEvidence.__post_init__(evidence)


__all__ = [
    "ANALYSIS_ARRIVAL_RATE",
    "ANALYSIS_INTERVAL_COUNT",
    "DT",
    "EVENT_ID",
    "FIXTURE_STATUS",
    "INITIAL_EXTERNAL_QUEUE",
    "M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_PATH",
    "M_CORE_V02_PRE_EVENT_QUEUE_SOFTWARE_FIXTURE_CONFIG_SHA256",
    "MCoreV02PreEventQueueFixtureConfigurationError",
    "MCoreV02PreEventQueueFixtureContract",
    "MCoreV02PreEventQueueFixtureEvidence",
    "MCoreV02PreEventQueueFixtureSpec",
    "MCoreV02PreEventQueueFixtureValidationError",
    "PRE_EVENT_ARRIVAL_MULTIPLIER",
    "PRE_EVENT_ARRIVAL_RATE",
    "PRE_EVENT_FIRST_QUEUE_LOWER_BOUND",
    "PRE_EVENT_INTERVAL_COUNT",
    "PRE_EVENT_TERMINAL_QUEUE_LOWER_BOUND",
    "SOFTWARE_VERIFICATION_ONLY",
    "SOURCE_CAPACITY",
    "construct_m_core_v02_pre_event_queue_fixture",
    "load_m_core_v02_pre_event_queue_fixture_contract",
    "run_m_core_v02_pre_event_queue_fixture",
    "validate_m_core_v02_pre_event_queue_fixture",
    "validate_m_core_v02_pre_event_queue_fixture_contract",
    "validate_m_core_v02_pre_event_queue_fixture_evidence",
]
