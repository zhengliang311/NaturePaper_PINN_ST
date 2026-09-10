"""Result-neutral M-Core v0.2 base states and initial perturbations.

This module constructs immutable numerical inputs for a synthetic urban road
traffic network.  It does not run a traffic simulation and no object returned
by it authorizes scientific execution or supports an empirical claim.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.mechanisms import m_core_phase1_roster_v02 as phase1_roster

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_V02_BASE_STATES_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_v02_base_states.json"
)
M_CORE_V02_BASE_STATES_CONFIG_SHA256 = (
    "02bc819a57bb177493c1460df8302ba07f19c3522f6d0781534b05e3832d2f78"
)
M_CORE_V02_BASE_STATES_STATUS = "RESULT_NEUTRAL_BASE_STATE_CONTRACT_EXECUTION_HELD"

LINK_ORDER = (
    "SOURCE",
    "TRUNK",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
BASE_STATE_IDS = ("FREE", "NEAR_CRITICAL", "QUEUED_BUT_FEASIBLE")
DIRECTION_IDS = (
    "UPSTREAM_BUMP",
    "DOWNSTREAM_BUMP",
    "MASS_PRESERVING_UPSTREAM_SHIFT",
    "NEAR_SPILLBACK_WAVE_PACKET",
)
GRID_REFINEMENT = MappingProxyType({"G0": 1, "G1": 2, "G2": 4, "G3": 8})
POSITIVE_INITIAL_STATE_EPSILON_LABELS = (
    "0.010",
    "0.020",
    "0.040",
    "0.080",
    "0.120",
    "0.200",
)
MAX_FEASIBLE_DENSITY = 0.85

_BASE_CELLS_PER_LINK = 4
_JAM_DENSITY = 1.0
_LANE_COUNT = 1
_LINK_LENGTH = 1.0
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_EXPECTED_BASES = {
    "FREE": {
        "SOURCE": (0.2, 0.2, 0.2, 0.2),
        "TRUNK": (0.2, 0.2, 0.2, 0.2),
        "FEEDBACK_RETURN": (0.0, 0.0, 0.0, 0.0),
        "MATCHED_BYPASS": (0.0, 0.0, 0.0, 0.0),
        "PRIMARY_EXIT": (0.2, 0.2, 0.2, 0.2),
    },
    "NEAR_CRITICAL": {
        "SOURCE": (0.45, 0.45, 0.45, 0.45),
        "TRUNK": (0.45, 0.45, 0.45, 0.45),
        "FEEDBACK_RETURN": (0.0, 0.0, 0.0, 0.0),
        "MATCHED_BYPASS": (0.0, 0.0, 0.0, 0.0),
        "PRIMARY_EXIT": (0.45, 0.45, 0.45, 0.45),
    },
    "QUEUED_BUT_FEASIBLE": {
        "SOURCE": (0.3, 0.4, 0.6, 0.7),
        "TRUNK": (0.3, 0.4, 0.6, 0.7),
        "FEEDBACK_RETURN": (0.0, 0.0, 0.0, 0.0),
        "MATCHED_BYPASS": (0.0, 0.0, 0.0, 0.0),
        "PRIMARY_EXIT": (0.45, 0.45, 0.45, 0.45),
    },
}
_EXPECTED_DIRECTIONS = {
    "UPSTREAM_BUMP": {
        "SOURCE": (1.0, 1.0, 0.0, 0.0),
        "TRUNK": (0.0, 0.0, 0.0, 0.0),
        "FEEDBACK_RETURN": (0.0, 0.0, 0.0, 0.0),
        "MATCHED_BYPASS": (0.0, 0.0, 0.0, 0.0),
        "PRIMARY_EXIT": (0.0, 0.0, 0.0, 0.0),
    },
    "DOWNSTREAM_BUMP": {
        "SOURCE": (0.0, 0.0, 0.0, 0.0),
        "TRUNK": (0.0, 0.0, 0.0, 0.0),
        "FEEDBACK_RETURN": (0.0, 0.0, 0.0, 0.0),
        "MATCHED_BYPASS": (0.0, 0.0, 0.0, 0.0),
        "PRIMARY_EXIT": (0.0, 0.0, 1.0, 1.0),
    },
    "MASS_PRESERVING_UPSTREAM_SHIFT": {
        "SOURCE": (1.0, 1.0, -1.0, -1.0),
        "TRUNK": (0.0, 0.0, 0.0, 0.0),
        "FEEDBACK_RETURN": (0.0, 0.0, 0.0, 0.0),
        "MATCHED_BYPASS": (0.0, 0.0, 0.0, 0.0),
        "PRIMARY_EXIT": (0.0, 0.0, 0.0, 0.0),
    },
    "NEAR_SPILLBACK_WAVE_PACKET": {
        "SOURCE": (0.0, 0.0, 0.0, 0.0),
        "TRUNK": (0.0, 0.5, 1.0, 0.5),
        "FEEDBACK_RETURN": (0.0, 0.0, 0.0, 0.0),
        "MATCHED_BYPASS": (0.0, 0.0, 0.0, 0.0),
        "PRIMARY_EXIT": (0.0, 0.0, 0.0, 0.0),
    },
}


class MCoreV02BaseStateConfigurationError(ValueError):
    """The byte-bound base-state configuration is invalid."""


class MCoreV02BaseStateConstructionError(ValueError):
    """A requested base state or perturbation violates the frozen contract."""


class MCoreV02BaseStateValidationError(ValueError):
    """A constructed snapshot has drifted from its byte-bound definition."""


@dataclass(frozen=True, slots=True)
class MCoreV02BaseStateConfiguration:
    """Deep-frozen, byte- and semantics-validated configuration."""

    path: Path
    sha256: str
    document: Mapping[str, Any]

    def __post_init__(self) -> None:
        if type(self) is not MCoreV02BaseStateConfiguration:
            raise TypeError("configuration must have the exact contract type")
        if type(self.path) is not type(Path(".")):
            raise TypeError("configuration path must be an exact platform pathlib path")
        if type(self.sha256) is not str or not _HEX64.fullmatch(self.sha256):
            raise TypeError("configuration sha256 must be exact lowercase hexadecimal")
        resolved = self.path.resolve(strict=True)
        raw = resolved.read_bytes()
        observed = _sha256(raw)
        if observed != self.sha256 or observed != M_CORE_V02_BASE_STATES_CONFIG_SHA256:
            raise MCoreV02BaseStateConfigurationError(
                "configuration path, bytes and declared digest disagree"
            )
        decoded = _validate_document(_decode_canonical_json(raw))
        canonical = _deep_freeze(decoded)
        if type(self.document) is not _MAPPING_PROXY_TYPE or not _typed_json_equal(
            self.document,
            canonical,
        ):
            raise MCoreV02BaseStateConfigurationError(
                "configuration document is not the typed byte-derived frozen tree"
            )
        object.__setattr__(self, "path", resolved)
        object.__setattr__(self, "document", canonical)
        _validate_bound_roster(self, phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH)

    @property
    def execution_authorized(self) -> bool:
        """This construction-only contract never authorizes execution."""

        return False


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
            raise MCoreV02BaseStateConfigurationError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _decode_canonical_json(raw: bytes) -> dict[str, Any]:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCoreV02BaseStateConfigurationError("configuration must be BOM-free LF-only UTF-8")
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        raise MCoreV02BaseStateConfigurationError(
            "configuration must be one canonical JSON record with one terminal LF"
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCoreV02BaseStateConfigurationError("configuration is not valid UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCoreV02BaseStateConfigurationError("configuration is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCoreV02BaseStateConfigurationError(
            f"configuration contains non-finite number {value}"
        )

    try:
        document = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCoreV02BaseStateConfigurationError("configuration is not valid JSON") from exc
    if type(document) is not dict:
        raise MCoreV02BaseStateConfigurationError("configuration root must be an exact JSON object")
    if _canonical_bytes(document) != raw:
        raise MCoreV02BaseStateConfigurationError("configuration bytes are not canonical JSON")
    return document


def _exact_dict(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise MCoreV02BaseStateConfigurationError(f"{name} must be an exact object")
    return value


def _exact_list(value: object, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise MCoreV02BaseStateConfigurationError(f"{name} must be an exact array")
    return value


def _exact_string(value: object, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise MCoreV02BaseStateConfigurationError(
            f"{name} must be a non-empty trimmed exact string"
        )
    return value


def _exact_float(value: object, *, name: str) -> float:
    if type(value) is not float:
        raise MCoreV02BaseStateConfigurationError(f"{name} must be an exact float")
    if not math.isfinite(value):
        raise MCoreV02BaseStateConfigurationError(f"{name} must be finite")
    if value == 0.0 and math.copysign(1.0, value) < 0.0:
        raise MCoreV02BaseStateConfigurationError(f"{name} must not be negative zero")
    return value


def _exact_keys(value: dict[str, Any], expected: set[str], *, name: str) -> None:
    if set(value) != expected or any(type(key) is not str for key in value):
        raise MCoreV02BaseStateConfigurationError(f"{name} keys drifted")


def _validate_vector(value: object, expected: tuple[float, ...], *, name: str) -> None:
    vector = _exact_list(value, name=name)
    if len(vector) != _BASE_CELLS_PER_LINK:
        raise MCoreV02BaseStateConfigurationError(f"{name} length drifted")
    parsed = tuple(_exact_float(item, name=f"{name}[{i}]") for i, item in enumerate(vector))
    if parsed != expected:
        raise MCoreV02BaseStateConfigurationError(f"{name} values drifted")


def _validate_state_family(
    value: object,
    expected: Mapping[str, Mapping[str, tuple[float, ...]]],
    *,
    name: str,
) -> None:
    family = _exact_dict(value, name=name)
    _exact_keys(family, set(expected), name=name)
    for member_id, expected_links in expected.items():
        links = _exact_dict(family[member_id], name=f"{name}.{member_id}")
        _exact_keys(links, set(LINK_ORDER), name=f"{name}.{member_id}")
        for link_id in LINK_ORDER:
            _validate_vector(
                links[link_id],
                expected_links[link_id],
                name=f"{name}.{member_id}.{link_id}",
            )


def _validate_document(document: object) -> dict[str, Any]:
    root = _exact_dict(document, name="configuration")
    _exact_keys(
        root,
        {
            "base_states",
            "claim_boundary",
            "direction_templates",
            "execution_authorized",
            "geometry",
            "phase1_roster_binding",
            "schema_version",
            "scientific_scope",
            "status",
        },
        name="configuration",
    )
    if root["schema_version"] != "0.2.0":
        raise MCoreV02BaseStateConfigurationError("schema version drifted")
    if root["status"] != M_CORE_V02_BASE_STATES_STATUS:
        raise MCoreV02BaseStateConfigurationError("configuration status drifted")
    if root["execution_authorized"] is not False:
        raise MCoreV02BaseStateConfigurationError("execution must remain unauthorized")

    scope = _exact_dict(root["scientific_scope"], name="scientific_scope")
    if scope != {
        "domain": "urban_road_traffic_network_signal_control",
        "network_meaning": "road_transportation_network_only",
        "purpose": "result_neutral_base_state_and_initial_perturbation_software_contract",
    }:
        raise MCoreV02BaseStateConfigurationError("scientific scope drifted")
    claims = _exact_dict(root["claim_boundary"], name="claim_boundary")
    _exact_keys(
        claims,
        {
            "causal_effect_claimed",
            "empirical_evidence_claimed",
            "field_control_effectiveness_claimed",
            "publication_readiness_claimed",
            "research_simulation_executed",
        },
        name="claim_boundary",
    )
    if any(value is not False for value in claims.values()):
        raise MCoreV02BaseStateConfigurationError("claim boundary must remain false")

    geometry = _exact_dict(root["geometry"], name="geometry")
    _exact_keys(
        geometry,
        {
            "base_cells_per_link",
            "grid_refinement",
            "jam_density",
            "lane_count_by_link",
            "length_by_link",
            "link_order",
        },
        name="geometry",
    )
    link_order = _exact_list(geometry["link_order"], name="geometry.link_order")
    if tuple(link_order) != LINK_ORDER or any(type(item) is not str for item in link_order):
        raise MCoreV02BaseStateConfigurationError("road-link order drifted")
    if (
        type(geometry["base_cells_per_link"]) is not int
        or geometry["base_cells_per_link"] != _BASE_CELLS_PER_LINK
    ):
        raise MCoreV02BaseStateConfigurationError("base cell count drifted")
    if _exact_float(geometry["jam_density"], name="geometry.jam_density") != _JAM_DENSITY:
        raise MCoreV02BaseStateConfigurationError("jam density drifted")
    refinement = _exact_dict(geometry["grid_refinement"], name="grid_refinement")
    _exact_keys(refinement, set(GRID_REFINEMENT), name="grid_refinement")
    if any(
        type(refinement[key]) is not int or refinement[key] != GRID_REFINEMENT[key]
        for key in GRID_REFINEMENT
    ):
        raise MCoreV02BaseStateConfigurationError("grid refinement drifted")
    lane_counts = _exact_dict(geometry["lane_count_by_link"], name="lane counts")
    lengths = _exact_dict(geometry["length_by_link"], name="link lengths")
    _exact_keys(lane_counts, set(LINK_ORDER), name="lane counts")
    _exact_keys(lengths, set(LINK_ORDER), name="link lengths")
    if any(type(lane_counts[key]) is not int or lane_counts[key] != 1 for key in LINK_ORDER):
        raise MCoreV02BaseStateConfigurationError("lane counts drifted")
    if any(_exact_float(lengths[key], name=f"length[{key}]") != _LINK_LENGTH for key in LINK_ORDER):
        raise MCoreV02BaseStateConfigurationError("road-link lengths drifted")

    _validate_state_family(root["base_states"], _EXPECTED_BASES, name="base_states")
    _validate_state_family(
        root["direction_templates"],
        _EXPECTED_DIRECTIONS,
        name="direction_templates",
    )

    binding = _exact_dict(root["phase1_roster_binding"], name="roster binding")
    if binding != {
        "config_path": "configs/mechanisms/m_core_phase1_roster_development_v0.2.json",
        "config_sha256": phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256,
        "positive_initial_state_epsilon_labels": list(POSITIVE_INITIAL_STATE_EPSILON_LABELS),
    }:
        raise MCoreV02BaseStateConfigurationError("Phase-1 roster binding drifted")
    return root


def _deep_freeze(value: object) -> object:
    if type(value) is dict:
        return MappingProxyType({key: _deep_freeze(item) for key, item in value.items()})
    if type(value) is list:
        return tuple(_deep_freeze(item) for item in value)
    if type(value) in {str, int, float, bool, type(None)}:
        return value
    raise MCoreV02BaseStateConfigurationError(
        f"unsupported configuration value type {type(value).__name__}"
    )


def _typed_json_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is _MAPPING_PROXY_TYPE:
        left_keys = tuple(left.keys())  # type: ignore[union-attr]
        right_keys = tuple(right.keys())  # type: ignore[union-attr]
        if any(type(key) is not str for key in (*left_keys, *right_keys)):
            return False
        if left_keys != right_keys:
            return False
        return all(
            _typed_json_equal(left[key], right[key])  # type: ignore[index]
            for key in left_keys
        )
    if type(left) is tuple:
        return len(left) == len(right) and all(  # type: ignore[arg-type]
            _typed_json_equal(a, b)
            for a, b in zip(left, right, strict=True)  # type: ignore[arg-type]
        )
    if type(left) is float:
        return left.hex() == right.hex()  # type: ignore[union-attr]
    return left == right


def _validate_bound_roster(
    config: MCoreV02BaseStateConfiguration,
    roster_path: str | Path,
) -> tuple[float, ...]:
    roster = phase1_roster.load_m_core_phase1_roster_v02_configuration(roster_path)
    if roster.sha256 != phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256:
        raise MCoreV02BaseStateConfigurationError("Phase-1 roster digest drifted")
    binding = config.document["phase1_roster_binding"]
    if binding["config_sha256"] != roster.sha256:
        raise MCoreV02BaseStateConfigurationError("base-state/roster digest binding drifted")
    initial = roster.document.get("initial_state_matrix")
    if type(initial) is not dict:
        raise MCoreV02BaseStateConfigurationError("roster initial-state matrix is invalid")
    if tuple(initial.get("direction_ids", ())) != DIRECTION_IDS:
        raise MCoreV02BaseStateConfigurationError("roster direction order drifted")
    if tuple(roster.document.get("base_state_ids", ())) != BASE_STATE_IDS:
        raise MCoreV02BaseStateConfigurationError("roster base-state order drifted")
    labels = initial.get("epsilon_values")
    expected = ("0.000", *POSITIVE_INITIAL_STATE_EPSILON_LABELS)
    if (
        type(labels) is not list
        or tuple(labels) != expected
        or any(type(label) is not str for label in labels)
    ):
        raise MCoreV02BaseStateConfigurationError("roster initial-state epsilon set drifted")
    if tuple(binding["positive_initial_state_epsilon_labels"]) != expected[1:]:
        raise MCoreV02BaseStateConfigurationError("positive epsilon binding drifted")
    return tuple(float(label) for label in expected[1:])


def load_m_core_v02_base_states_configuration(
    path: str | Path = M_CORE_V02_BASE_STATES_CONFIG_PATH,
    *,
    roster_path: str | Path = phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> MCoreV02BaseStateConfiguration:
    """Load, byte-check, semantically validate, and deep-freeze the contract."""

    resolved = Path(path).resolve(strict=True)
    raw = resolved.read_bytes()
    digest = _sha256(raw)
    if digest != M_CORE_V02_BASE_STATES_CONFIG_SHA256:
        raise MCoreV02BaseStateConfigurationError("base-state configuration byte identity drifted")
    document = _validate_document(_decode_canonical_json(raw))
    frozen = _deep_freeze(document)
    if type(frozen) is not _MAPPING_PROXY_TYPE:
        raise RuntimeError("deep-freeze did not produce an immutable root")
    config = MCoreV02BaseStateConfiguration(
        path=resolved,
        sha256=digest,
        document=frozen,
    )
    _validate_bound_roster(config, roster_path)
    return config


def _strict_identifier(value: object, *, allowed: tuple[str, ...], name: str) -> str:
    if type(value) is not str or value not in allowed:
        raise MCoreV02BaseStateConstructionError(f"{name} must be one exact frozen identifier")
    return value


def _strict_positive_epsilon(value: object, *, allowed: tuple[float, ...]) -> float:
    if type(value) is not float:
        raise TypeError("epsilon must be an exact built-in float")
    if not math.isfinite(value) or value <= 0.0:
        raise MCoreV02BaseStateConstructionError("epsilon must be finite and strictly positive")
    if value not in allowed:
        raise MCoreV02BaseStateConstructionError(
            "epsilon is outside the bound Phase-1 initial-state roster"
        )
    return value


def _immutable_vector(values: object, *, expected_size: int, name: str) -> NDArray[np.float64]:
    if type(values) is not tuple or len(values) != expected_size:
        raise MCoreV02BaseStateConstructionError(
            f"{name} must be an exact tuple of length {expected_size}"
        )
    parsed: list[float] = []
    for index, value in enumerate(values):
        if type(value) is not float or not math.isfinite(value):
            raise MCoreV02BaseStateConstructionError(
                f"{name}[{index}] must be an exact finite float"
            )
        if value == 0.0 and math.copysign(1.0, value) < 0.0:
            raise MCoreV02BaseStateConstructionError(f"{name}[{index}] must not be negative zero")
        parsed.append(value)
    payload = np.asarray(parsed, dtype=np.float64, order="C").tobytes(order="C")
    result = np.frombuffer(payload, dtype=np.float64)
    if result.shape != (expected_size,):
        raise RuntimeError("immutable vector construction changed shape")
    return result


def _ultimate_base(value: NDArray[np.float64]) -> object:
    base: object = value
    while type(base) is np.ndarray:
        base = base.base
    return base


def _validate_frozen_vectors(
    value: object,
    *,
    cells_per_link: int,
    name: str,
) -> Mapping[str, NDArray[np.float64]]:
    if type(value) is not _MAPPING_PROXY_TYPE:
        raise MCoreV02BaseStateValidationError(f"{name} must be an exact immutable mapping")
    try:
        keys = tuple(value.keys())
    except (KeyError, TypeError) as exc:
        raise MCoreV02BaseStateValidationError(
            f"{name} could not be snapshotted in the fixed road-link order"
        ) from exc
    if any(type(key) is not str for key in keys) or keys != LINK_ORDER:
        raise MCoreV02BaseStateValidationError(f"{name} road-link order drifted")
    try:
        snapshot = {link_id: value[link_id] for link_id in LINK_ORDER}
    except (KeyError, TypeError) as exc:
        raise MCoreV02BaseStateValidationError(
            f"{name} could not be snapshotted in the fixed road-link order"
        ) from exc
    for link_id in LINK_ORDER:
        vector = snapshot[link_id]
        if type(vector) is not np.ndarray:
            raise MCoreV02BaseStateValidationError(f"{name}[{link_id}] must be an exact ndarray")
        if (
            vector.dtype != np.dtype(np.float64)
            or vector.shape != (cells_per_link,)
            or not vector.flags.c_contiguous
            or vector.flags.writeable
            or type(_ultimate_base(vector)) is not bytes
        ):
            raise MCoreV02BaseStateValidationError(
                f"{name}[{link_id}] must be read-only C-float64 bytes-backed data"
            )
        if not np.all(np.isfinite(vector)):
            raise MCoreV02BaseStateValidationError(f"{name}[{link_id}] contains non-finite values")
        zero = vector == 0.0
        if np.any(np.signbit(vector[zero])):
            raise MCoreV02BaseStateValidationError(f"{name}[{link_id}] contains negative zero")
    return MappingProxyType(snapshot)


def _array_hex(value: NDArray[np.float64]) -> str:
    return value.astype("<f8", copy=False).tobytes(order="C").hex()


def _base_content_digest(snapshot: MCoreV02BaseState) -> str:
    return _sha256(
        _canonical_bytes(
            {
                "artifact_role": "RESULT_NEUTRAL_BASE_STATE_INPUT_ONLY",
                "base_state_id": snapshot.base_state_id,
                "configuration_sha256": snapshot.configuration_sha256,
                "densities_float64_le_hex": {
                    link_id: _array_hex(snapshot.densities[link_id]) for link_id in LINK_ORDER
                },
                "dx_hex": snapshot.dx.hex(),
                "link_order": list(LINK_ORDER),
                "phase1_roster_sha256": snapshot.phase1_roster_sha256,
                "solver_grid_id": snapshot.solver_grid_id,
            }
        )
    )


@dataclass(frozen=True, slots=True)
class MCoreV02BaseState:
    """Immutable density input; it is not a simulation or execution permit."""

    base_state_id: str
    solver_grid_id: str
    densities: Mapping[str, NDArray[np.float64]]
    dx: float
    configuration_sha256: str
    phase1_roster_sha256: str
    content_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        if type(self) is not MCoreV02BaseState:
            raise TypeError("base-state snapshots must have the exact contract type")
        base_state_id = _strict_identifier(
            self.base_state_id,
            allowed=BASE_STATE_IDS,
            name="base_state_id",
        )
        grid_id = _strict_identifier(
            self.solver_grid_id,
            allowed=tuple(GRID_REFINEMENT),
            name="solver_grid_id",
        )
        cells = _BASE_CELLS_PER_LINK * GRID_REFINEMENT[grid_id]
        densities = _validate_frozen_vectors(
            self.densities,
            cells_per_link=cells,
            name="densities",
        )
        expected_dx = _LINK_LENGTH / cells
        if type(self.dx) is not float or self.dx.hex() != expected_dx.hex():
            raise MCoreV02BaseStateValidationError("base-state dx drifted")
        if (
            type(self.configuration_sha256) is not str
            or self.configuration_sha256 != M_CORE_V02_BASE_STATES_CONFIG_SHA256
        ):
            raise MCoreV02BaseStateValidationError("base-state configuration digest drifted")
        if (
            type(self.phase1_roster_sha256) is not str
            or self.phase1_roster_sha256 != phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256
        ):
            raise MCoreV02BaseStateValidationError("base-state roster digest drifted")
        refinement = GRID_REFINEMENT[grid_id]
        for link_id in LINK_ORDER:
            expected = np.asarray(
                _replicate_coarse(_EXPECTED_BASES[base_state_id][link_id], refinement),
                dtype=np.float64,
            )
            if not np.array_equal(densities[link_id], expected):
                raise MCoreV02BaseStateValidationError(
                    f"base-state density values drifted on {link_id}"
                )
        object.__setattr__(self, "base_state_id", base_state_id)
        object.__setattr__(self, "solver_grid_id", grid_id)
        object.__setattr__(self, "densities", densities)
        object.__setattr__(self, "content_sha256", _base_content_digest(self))

    @property
    def link_order(self) -> tuple[str, ...]:
        return LINK_ORDER

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def research_simulation_executed(self) -> bool:
        return False


def _perturbation_content_digest(snapshot: MCoreV02InitialStatePerturbation) -> str:
    return _sha256(
        _canonical_bytes(
            {
                "artifact_role": "RESULT_NEUTRAL_INITIAL_STATE_INPUT_ONLY",
                "base_densities_float64_le_hex": {
                    link_id: _array_hex(snapshot.base_densities[link_id]) for link_id in LINK_ORDER
                },
                "base_state_id": snapshot.base_state_id,
                "configuration_sha256": snapshot.configuration_sha256,
                "densities_float64_le_hex": {
                    link_id: _array_hex(snapshot.densities[link_id]) for link_id in LINK_ORDER
                },
                "direction_float64_le_hex": {
                    link_id: _array_hex(snapshot.direction[link_id]) for link_id in LINK_ORDER
                },
                "direction_id": snapshot.direction_id,
                "dx_hex": snapshot.dx.hex(),
                "epsilon_hex": snapshot.epsilon.hex(),
                "input_norm_hex": snapshot.input_norm.hex(),
                "mass_change_hex": snapshot.mass_change.hex(),
                "phase1_roster_sha256": snapshot.phase1_roster_sha256,
                "solver_grid_id": snapshot.solver_grid_id,
            }
        )
    )


@dataclass(frozen=True, slots=True)
class MCoreV02InitialStatePerturbation:
    """Immutable one-sided initial density perturbation input."""

    base_state_id: str
    direction_id: str
    solver_grid_id: str
    epsilon: float
    base_densities: Mapping[str, NDArray[np.float64]]
    direction: Mapping[str, NDArray[np.float64]]
    densities: Mapping[str, NDArray[np.float64]]
    dx: float
    input_norm: float
    mass_change: float
    configuration_sha256: str
    phase1_roster_sha256: str
    content_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        if type(self) is not MCoreV02InitialStatePerturbation:
            raise TypeError("perturbation snapshots must have the exact contract type")
        base_state_id = _strict_identifier(
            self.base_state_id,
            allowed=BASE_STATE_IDS,
            name="base_state_id",
        )
        direction_id = _strict_identifier(
            self.direction_id,
            allowed=DIRECTION_IDS,
            name="direction_id",
        )
        grid_id = _strict_identifier(
            self.solver_grid_id,
            allowed=tuple(GRID_REFINEMENT),
            name="solver_grid_id",
        )
        cells = _BASE_CELLS_PER_LINK * GRID_REFINEMENT[grid_id]
        validated_vectors: dict[str, Mapping[str, NDArray[np.float64]]] = {}
        for name, values in (
            ("base_densities", self.base_densities),
            ("direction", self.direction),
            ("densities", self.densities),
        ):
            validated_vectors[name] = _validate_frozen_vectors(
                values,
                cells_per_link=cells,
                name=name,
            )
        base_densities = validated_vectors["base_densities"]
        direction = validated_vectors["direction"]
        densities = validated_vectors["densities"]
        expected_dx = _LINK_LENGTH / cells
        if type(self.dx) is not float or self.dx.hex() != expected_dx.hex():
            raise MCoreV02BaseStateValidationError("perturbation dx drifted")
        allowed_epsilons = tuple(float(label) for label in POSITIVE_INITIAL_STATE_EPSILON_LABELS)
        try:
            epsilon = _strict_positive_epsilon(self.epsilon, allowed=allowed_epsilons)
        except (TypeError, MCoreV02BaseStateConstructionError) as exc:
            raise MCoreV02BaseStateValidationError("perturbation epsilon is invalid") from exc
        if (
            type(self.input_norm) is not float
            or not math.isfinite(self.input_norm)
            or (self.input_norm == 0.0 and math.copysign(1.0, self.input_norm) < 0.0)
        ):
            raise MCoreV02BaseStateValidationError("perturbation input norm is invalid")
        if self.input_norm <= 0.0:
            raise MCoreV02BaseStateValidationError("perturbation input norm must be positive")
        if (
            type(self.mass_change) is not float
            or not math.isfinite(self.mass_change)
            or (self.mass_change == 0.0 and math.copysign(1.0, self.mass_change) < 0.0)
        ):
            raise MCoreV02BaseStateValidationError("perturbation mass change is invalid")
        if (
            type(self.configuration_sha256) is not str
            or self.configuration_sha256 != M_CORE_V02_BASE_STATES_CONFIG_SHA256
        ):
            raise MCoreV02BaseStateValidationError("perturbation configuration digest drifted")
        if (
            type(self.phase1_roster_sha256) is not str
            or self.phase1_roster_sha256 != phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256
        ):
            raise MCoreV02BaseStateValidationError("perturbation roster digest drifted")
        refinement = GRID_REFINEMENT[grid_id]
        for link_id in LINK_ORDER:
            expected_base = np.asarray(
                _replicate_coarse(_EXPECTED_BASES[base_state_id][link_id], refinement),
                dtype=np.float64,
            )
            expected_direction = np.asarray(
                _replicate_coarse(_EXPECTED_DIRECTIONS[direction_id][link_id], refinement),
                dtype=np.float64,
            )
            if not np.array_equal(base_densities[link_id], expected_base):
                raise MCoreV02BaseStateValidationError(
                    f"perturbation base-state values drifted on {link_id}"
                )
            if not np.array_equal(direction[link_id], expected_direction):
                raise MCoreV02BaseStateValidationError(
                    f"perturbation direction values drifted on {link_id}"
                )
            expected = base_densities[link_id] + epsilon * direction[link_id]
            if not np.array_equal(densities[link_id], expected):
                raise MCoreV02BaseStateValidationError(
                    f"perturbed density identity failed on {link_id}"
                )
        minimum = min(float(np.min(values)) for values in densities.values())
        maximum = max(float(np.max(values)) for values in densities.values())
        if minimum < 0.0 or maximum > MAX_FEASIBLE_DENSITY or maximum >= _JAM_DENSITY:
            raise MCoreV02BaseStateValidationError(
                "perturbed density left the frozen feasible envelope"
            )
        object.__setattr__(self, "base_densities", base_densities)
        object.__setattr__(self, "direction", direction)
        object.__setattr__(self, "densities", densities)
        object.__setattr__(self, "base_state_id", base_state_id)
        object.__setattr__(self, "direction_id", direction_id)
        object.__setattr__(self, "solver_grid_id", grid_id)
        object.__setattr__(self, "epsilon", epsilon)
        expected_norm = initial_state_input_norm(
            base_densities,
            densities,
            direction,
            solver_grid_id=grid_id,
        )
        if self.input_norm.hex() != expected_norm.hex():
            raise MCoreV02BaseStateValidationError(
                "perturbation input norm was not mechanically reconstructed"
            )
        expected_mass_change = _mass_change(
            base_densities,
            densities,
            dx=expected_dx,
        )
        if self.mass_change.hex() != expected_mass_change.hex():
            raise MCoreV02BaseStateValidationError(
                "perturbation mass change was not mechanically reconstructed"
            )
        object.__setattr__(self, "content_sha256", _perturbation_content_digest(self))

    @property
    def link_order(self) -> tuple[str, ...]:
        return LINK_ORDER

    @property
    def one_sided_scheme(self) -> str:
        return "POSITIVE_DIRECTION_ONLY_NOT_A_CENTRAL_DIFFERENCE"

    @property
    def execution_authorized(self) -> bool:
        return False

    @property
    def research_simulation_executed(self) -> bool:
        return False


def _replicate_coarse(values: tuple[float, ...], refinement: int) -> tuple[float, ...]:
    return tuple(value for value in values for _ in range(refinement))


def _frozen_link_vectors(
    coarse: Mapping[str, tuple[float, ...]],
    *,
    refinement: int,
    name: str,
) -> Mapping[str, NDArray[np.float64]]:
    cells = _BASE_CELLS_PER_LINK * refinement
    return MappingProxyType(
        {
            link_id: _immutable_vector(
                _replicate_coarse(coarse[link_id], refinement),
                expected_size=cells,
                name=f"{name}.{link_id}",
            )
            for link_id in LINK_ORDER
        }
    )


def _construct_base_state(
    base_state_id: str,
    solver_grid_id: str,
) -> MCoreV02BaseState:
    refinement = GRID_REFINEMENT[solver_grid_id]
    cells = _BASE_CELLS_PER_LINK * refinement
    densities = _frozen_link_vectors(
        _EXPECTED_BASES[base_state_id],
        refinement=refinement,
        name="base_state",
    )
    return MCoreV02BaseState(
        base_state_id=base_state_id,
        solver_grid_id=solver_grid_id,
        densities=densities,
        dx=_LINK_LENGTH / cells,
        configuration_sha256=M_CORE_V02_BASE_STATES_CONFIG_SHA256,
        phase1_roster_sha256=phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256,
    )


def construct_m_core_v02_base_state(
    base_state_id: str,
    solver_grid_id: str,
    *,
    config_path: str | Path = M_CORE_V02_BASE_STATES_CONFIG_PATH,
    roster_path: str | Path = phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> MCoreV02BaseState:
    """Construct one bound, immutable road-density base state."""

    _strict_identifier(base_state_id, allowed=BASE_STATE_IDS, name="base_state_id")
    _strict_identifier(
        solver_grid_id,
        allowed=tuple(GRID_REFINEMENT),
        name="solver_grid_id",
    )
    load_m_core_v02_base_states_configuration(
        config_path,
        roster_path=roster_path,
    )
    return _construct_base_state(base_state_id, solver_grid_id)


def initial_state_input_norm(
    base_densities: object,
    perturbed_densities: object,
    direction: object,
    *,
    solver_grid_id: str,
) -> float:
    """Mechanically reconstruct the jam-mass-weighted L2 norm on support."""

    grid_id = _strict_identifier(
        solver_grid_id,
        allowed=tuple(GRID_REFINEMENT),
        name="solver_grid_id",
    )
    cells = _BASE_CELLS_PER_LINK * GRID_REFINEMENT[grid_id]
    base = _validate_frozen_vectors(
        base_densities,
        cells_per_link=cells,
        name="base_densities",
    )
    perturbed = _validate_frozen_vectors(
        perturbed_densities,
        cells_per_link=cells,
        name="perturbed_densities",
    )
    template = _validate_frozen_vectors(
        direction,
        cells_per_link=cells,
        name="direction",
    )
    dx = _LINK_LENGTH / cells
    squared_terms: list[float] = []
    weights: list[float] = []
    for link_id in LINK_ORDER:
        delta = perturbed[link_id] - base[link_id]
        support = template[link_id] != 0.0
        if np.any(delta[~support] != 0.0):
            raise MCoreV02BaseStateValidationError(
                "density difference has support outside the frozen direction"
            )
        for value in delta[support]:
            normalized = float(value) / _JAM_DENSITY
            weight = _JAM_DENSITY * dx * _LANE_COUNT
            squared_terms.append(weight * normalized * normalized)
            weights.append(weight)
    if not weights:
        raise MCoreV02BaseStateValidationError("direction support must be non-empty")
    numerator = math.fsum(squared_terms)
    denominator = math.fsum(weights)
    result = math.sqrt(numerator / denominator)
    if not math.isfinite(result) or result <= 0.0:
        raise MCoreV02BaseStateValidationError(
            "mechanically reconstructed input norm is not positive and finite"
        )
    return result


def _mass_change(
    base: Mapping[str, NDArray[np.float64]],
    perturbed: Mapping[str, NDArray[np.float64]],
    *,
    dx: float,
) -> float:
    return float(
        math.fsum(
            float(perturbed[link_id][index] - base[link_id][index]) * dx * _LANE_COUNT
            for link_id in LINK_ORDER
            for index in range(base[link_id].size)
        )
    )


def construct_m_core_v02_initial_state_perturbation(
    base_state_id: str,
    direction_id: str,
    epsilon: float,
    solver_grid_id: str,
    *,
    config_path: str | Path = M_CORE_V02_BASE_STATES_CONFIG_PATH,
    roster_path: str | Path = phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> MCoreV02InitialStatePerturbation:
    """Construct one result-blind, positive-direction initial-state input."""

    base_id = _strict_identifier(base_state_id, allowed=BASE_STATE_IDS, name="base_state_id")
    direction_id = _strict_identifier(
        direction_id,
        allowed=DIRECTION_IDS,
        name="direction_id",
    )
    grid_id = _strict_identifier(
        solver_grid_id,
        allowed=tuple(GRID_REFINEMENT),
        name="solver_grid_id",
    )
    config = load_m_core_v02_base_states_configuration(
        config_path,
        roster_path=roster_path,
    )
    allowed_epsilons = _validate_bound_roster(config, roster_path)
    epsilon = _strict_positive_epsilon(epsilon, allowed=allowed_epsilons)
    base = _construct_base_state(base_id, grid_id)
    refinement = GRID_REFINEMENT[grid_id]
    cells = _BASE_CELLS_PER_LINK * refinement
    direction = _frozen_link_vectors(
        _EXPECTED_DIRECTIONS[direction_id],
        refinement=refinement,
        name="direction",
    )
    perturbed = MappingProxyType(
        {
            link_id: _immutable_vector(
                tuple(
                    float(base.densities[link_id][index])
                    + epsilon * float(direction[link_id][index])
                    for index in range(cells)
                ),
                expected_size=cells,
                name=f"perturbed.{link_id}",
            )
            for link_id in LINK_ORDER
        }
    )
    minimum = min(float(np.min(values)) for values in perturbed.values())
    maximum = max(float(np.max(values)) for values in perturbed.values())
    if minimum < 0.0 or maximum > MAX_FEASIBLE_DENSITY or maximum >= _JAM_DENSITY:
        raise MCoreV02BaseStateConstructionError(
            "initial perturbation left the frozen feasible density envelope"
        )
    for link_id in ("FEEDBACK_RETURN", "MATCHED_BYPASS"):
        if (
            np.any(base.densities[link_id] != 0.0)
            or np.any(direction[link_id] != 0.0)
            or np.any(perturbed[link_id] != 0.0)
        ):
            raise MCoreV02BaseStateConstructionError(
                "return and bypass must retain exact zero initial density and direction"
            )
    norm = initial_state_input_norm(
        base.densities,
        perturbed,
        direction,
        solver_grid_id=grid_id,
    )
    mass_change = _mass_change(base.densities, perturbed, dx=base.dx)
    if direction_id == "MASS_PRESERVING_UPSTREAM_SHIFT":
        tolerance = 64.0 * np.finfo(np.float64).eps
        if abs(mass_change) > tolerance:
            raise MCoreV02BaseStateConstructionError(
                "mass-preserving direction changed total internal mass"
            )
    return MCoreV02InitialStatePerturbation(
        base_state_id=base_id,
        direction_id=direction_id,
        solver_grid_id=grid_id,
        epsilon=epsilon,
        base_densities=base.densities,
        direction=direction,
        densities=perturbed,
        dx=base.dx,
        input_norm=norm,
        mass_change=mass_change,
        configuration_sha256=M_CORE_V02_BASE_STATES_CONFIG_SHA256,
        phase1_roster_sha256=phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256,
    )


def validate_m_core_v02_base_state(
    snapshot: object,
    *,
    config_path: str | Path = M_CORE_V02_BASE_STATES_CONFIG_PATH,
    roster_path: str | Path = phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> None:
    """Reconstruct and compare one base state against the bound contract."""

    if type(snapshot) is not MCoreV02BaseState:
        raise MCoreV02BaseStateValidationError("snapshot must be an exact MCoreV02BaseState")
    snapshot.__post_init__()
    load_m_core_v02_base_states_configuration(config_path, roster_path=roster_path)
    expected = _construct_base_state(snapshot.base_state_id, snapshot.solver_grid_id)
    if snapshot.content_sha256 != expected.content_sha256:
        raise MCoreV02BaseStateValidationError("base-state content drifted")


def validate_m_core_v02_initial_state_perturbation(
    snapshot: object,
    *,
    config_path: str | Path = M_CORE_V02_BASE_STATES_CONFIG_PATH,
    roster_path: str | Path = phase1_roster.M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> None:
    """Reconstruct and compare one perturbation against the bound contract."""

    if type(snapshot) is not MCoreV02InitialStatePerturbation:
        raise MCoreV02BaseStateValidationError(
            "snapshot must be an exact MCoreV02InitialStatePerturbation"
        )
    snapshot.__post_init__()
    expected = construct_m_core_v02_initial_state_perturbation(
        snapshot.base_state_id,
        snapshot.direction_id,
        snapshot.epsilon,
        snapshot.solver_grid_id,
        config_path=config_path,
        roster_path=roster_path,
    )
    if snapshot.content_sha256 != expected.content_sha256:
        raise MCoreV02BaseStateValidationError("initial-state perturbation content drifted")


__all__ = [
    "BASE_STATE_IDS",
    "DIRECTION_IDS",
    "GRID_REFINEMENT",
    "LINK_ORDER",
    "MAX_FEASIBLE_DENSITY",
    "M_CORE_V02_BASE_STATES_CONFIG_PATH",
    "M_CORE_V02_BASE_STATES_CONFIG_SHA256",
    "M_CORE_V02_BASE_STATES_STATUS",
    "MCoreV02BaseState",
    "MCoreV02BaseStateConfiguration",
    "MCoreV02BaseStateConfigurationError",
    "MCoreV02BaseStateConstructionError",
    "MCoreV02BaseStateValidationError",
    "MCoreV02InitialStatePerturbation",
    "POSITIVE_INITIAL_STATE_EPSILON_LABELS",
    "construct_m_core_v02_base_state",
    "construct_m_core_v02_initial_state_perturbation",
    "initial_state_input_norm",
    "load_m_core_v02_base_states_configuration",
    "validate_m_core_v02_base_state",
    "validate_m_core_v02_initial_state_perturbation",
]
