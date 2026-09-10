"""Result-neutral M-Core v0.2 Phase-1 road-traffic roster bundle.

The module enumerates design rows only.  It never runs a traffic simulation
and cannot authorize execution.  Runtime repeats, solver grids, doses, and
measurement definitions are explicitly not treated as scientific samples.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH = (
    PROJECT_ROOT / "configs" / "mechanisms" / "m_core_phase1_roster_development_v0.2.json"
)
M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256 = (
    "b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23"
)
ROSTER_STATUS = "DESIGN_ROSTER_COMPLETE_EXECUTION_HELD"

_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_ARTIFACT_FILENAMES = (
    "logical_rows.jsonl",
    "canonical_scenarios.jsonl",
    "execution_rows.jsonl",
    "measurement_definitions.jsonl",
    "primary_template.jsonl",
)
_COMMON_REQUIRED_FIELDS = (
    "scenario_id",
    "parent_pair_id",
    "topology_id",
    "base_state_id",
    "perturbation_family",
    "direction_id",
    "epsilon",
    "event_location_id",
    "recovery_id",
    "behaviour_id",
    "solver_grid_id",
    "horizon_id",
    "active_set_id",
    "state_coordinate_id",
    "norm_id",
    "counterexample_role",
    "seed",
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
_UNBOUND_EXECUTION_FIELDS = (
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


class MCorePhase1RosterConfigurationError(ValueError):
    """The byte-bound v0.2 Phase-1 roster configuration is invalid."""


class MCorePhase1RosterValidationError(ValueError):
    """A roster bundle is incomplete, noncanonical, or semantically altered."""


class MCorePhase1RosterWriteError(RuntimeError):
    """A target roster artifact already exists or could not be published."""


@dataclass(frozen=True, slots=True)
class MCorePhase1RosterConfiguration:
    """Validated result-informed development roster configuration."""

    path: Path
    sha256: str
    document: Mapping[str, Any]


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


def _no_duplicate_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MCorePhase1RosterValidationError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _decode_json(raw: bytes, *, name: str) -> Any:
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCorePhase1RosterValidationError(f"{name} must be BOM-free LF-only UTF-8")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MCorePhase1RosterValidationError(f"{name} is not UTF-8") from exc
    if unicodedata.normalize("NFC", text) != text:
        raise MCorePhase1RosterValidationError(f"{name} is not NFC-normalized")

    def reject_constant(value: str) -> None:
        raise MCorePhase1RosterValidationError(f"{name} contains non-finite number {value}")

    try:
        return json.loads(
            text,
            object_pairs_hook=_no_duplicate_object,
            parse_constant=reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise MCorePhase1RosterValidationError(f"{name} is not valid JSON") from exc


def _exact_dict(value: Any, *, name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise MCorePhase1RosterConfigurationError(f"{name} must be an exact JSON object")
    return value


def _exact_list(value: Any, *, name: str) -> list[Any]:
    if type(value) is not list:
        raise MCorePhase1RosterConfigurationError(f"{name} must be an exact JSON array")
    return value


def _exact_string(value: Any, *, name: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise MCorePhase1RosterConfigurationError(
            f"{name} must be a non-empty trimmed exact string"
        )
    return value


def _exact_integer(value: Any, *, name: str) -> int:
    if type(value) is not int:
        raise MCorePhase1RosterConfigurationError(f"{name} must be an exact integer")
    return value


def _exact_unique_string_list(value: Any, *, name: str, length: int) -> list[str]:
    rows = _exact_list(value, name=name)
    if len(rows) != length:
        raise MCorePhase1RosterConfigurationError(f"{name} length drifted")
    parsed = [_exact_string(item, name=f"{name}[{index}]") for index, item in enumerate(rows)]
    if len(set(parsed)) != len(parsed):
        raise MCorePhase1RosterConfigurationError(f"{name} contains duplicates")
    return parsed


def _validate_configuration(document: Mapping[str, Any]) -> None:
    if document.get("schema_version") != "0.2.0":
        raise MCorePhase1RosterConfigurationError("schema version drifted")
    if document.get("status") != ROSTER_STATUS or document.get("execution_authorized") is not False:
        raise MCorePhase1RosterConfigurationError("roster must remain held and unauthorized")
    canonicalization = _exact_dict(document.get("canonicalization"), name="canonicalization")
    if canonicalization.get("scope") != "emitted_manifest_and_jsonl_rows":
        raise MCorePhase1RosterConfigurationError("canonicalization scope drifted")
    scope = _exact_dict(document.get("scientific_scope"), name="scientific_scope")
    if scope.get("network_meaning") != "road_transportation_network_only":
        raise MCorePhase1RosterConfigurationError("network domain drifted")
    forbidden = (
        "empirical_evidence_claimed",
        "causal_effect_claimed",
        "field_control_effectiveness_claimed",
        "publication_readiness_claimed",
        "computer_network_interpretation_allowed",
    )
    if any(scope.get(key) is not False for key in forbidden):
        raise MCorePhase1RosterConfigurationError("scientific claim boundary drifted")
    required_fields = _exact_list(document.get("required_roster_fields"), name="required fields")
    if tuple(required_fields) != _COMMON_REQUIRED_FIELDS or any(
        type(field) is not str for field in required_fields
    ):
        raise MCorePhase1RosterConfigurationError("required roster fields drifted")
    common = _exact_dict(document.get("common_fixed_coordinates"), name="common coordinates")
    if (
        common.get("behaviour_id") != "B0_FIXED_ROUTE_ONLY"
        or type(common.get("seed")) is not int
        or common["seed"] != 0
    ):
        raise MCorePhase1RosterConfigurationError("fixed Phase-1 coordinates drifted")
    unbound = _exact_list(common.get("unbound_execution_fields"), name="unbound fields")
    if tuple(unbound) != _UNBOUND_EXECUTION_FIELDS or any(
        type(field) is not str for field in unbound
    ):
        raise MCorePhase1RosterConfigurationError("unbound execution field registry drifted")
    topologies = _exact_list(document.get("matched_topologies"), name="matched topologies")
    if len(topologies) != 2:
        raise MCorePhase1RosterConfigurationError("matched topology count drifted")
    for index, value in enumerate(topologies):
        record = _exact_dict(value, name=f"matched topologies[{index}]")
        _exact_string(record.get("topology_id"), name=f"topology[{index}].topology_id")
        _epsilon_milli(record.get("alpha"))
        _exact_string(
            record.get("zero_baseline_event_location_id"),
            name=f"topology[{index}].zero_baseline_event_location_id",
        )
    _exact_unique_string_list(document.get("base_state_ids"), name="base states", length=3)
    capacity = _exact_dict(document.get("capacity_event_matrix"), name="capacity matrix")
    _exact_string(capacity.get("perturbation_family"), name="capacity perturbation family")
    _exact_string(capacity.get("direction_id"), name="capacity direction")
    _exact_unique_string_list(
        capacity.get("event_location_ids"), name="capacity event locations", length=4
    )
    _exact_unique_string_list(capacity.get("recovery_ids"), name="capacity recoveries", length=3)
    capacity_epsilons = _exact_unique_string_list(
        capacity.get("epsilon_values"), name="capacity epsilon values", length=13
    )
    for epsilon in capacity_epsilons:
        _epsilon_milli(epsilon)
    initial = _exact_dict(document.get("initial_state_matrix"), name="initial matrix")
    _exact_string(initial.get("perturbation_family"), name="initial perturbation family")
    _exact_unique_string_list(initial.get("direction_ids"), name="initial directions", length=4)
    initial_epsilons = _exact_unique_string_list(
        initial.get("epsilon_values"), name="initial epsilon values", length=7
    )
    for epsilon in initial_epsilons:
        _epsilon_milli(epsilon)
    contexts = _exact_list(initial.get("event_contexts"), name="initial event contexts")
    if len(contexts) != 2:
        raise MCorePhase1RosterConfigurationError("initial event-context count drifted")
    for index, value in enumerate(contexts):
        context = _exact_dict(value, name=f"initial event contexts[{index}]")
        for field in ("event_context_id", "event_location_id", "recovery_id"):
            _exact_string(context.get(field), name=f"initial context[{index}].{field}")
        _epsilon_milli(context.get("context_capacity_epsilon"))
    grids = _exact_list(document.get("solver_grids"), name="solver grids")
    if len(grids) != 4:
        raise MCorePhase1RosterConfigurationError("solver-grid count drifted")
    for index, value in enumerate(grids):
        grid = _exact_dict(value, name=f"solver grids[{index}]")
        _exact_string(grid.get("solver_grid_id"), name=f"solver grid[{index}].id")
        cells = _exact_integer(grid.get("cells_per_link"), name=f"solver grid[{index}].cells")
        if cells <= 0:
            raise MCorePhase1RosterConfigurationError("solver cells must be positive")
        _exact_string(grid.get("dt"), name=f"solver grid[{index}].dt")
        _exact_string(grid.get("cfl"), name=f"solver grid[{index}].cfl")
    counts = _exact_dict(document.get("expected_counts"), name="expected_counts")
    expected_counts = {
        "logical_rows": 1272,
        "logical_not_applicable_rows": 216,
        "logical_degenerate_alias_rows": 120,
        "logical_unresolved_rows": 936,
        "canonical_scenarios": 954,
        "standard_grid_execution_rows": 2862,
        "g3_execution_rows": 95,
        "legacy_execution_rows": 26,
        "execution_rows": 2983,
        "measurement_definitions": 192,
        "primary_template_rows": 2983,
        "maximum_full_sensitivity_keys": 572736,
    }
    for key, expected in expected_counts.items():
        if type(counts.get(key)) is not int or counts[key] != expected:
            raise MCorePhase1RosterConfigurationError(f"expected count {key} drifted")
    g3 = _exact_dict(document.get("g3_selection"), name="g3_selection")
    selection_count = _exact_integer(g3.get("selection_count"), name="G3 selection count")
    domain_separator = _exact_string(g3.get("domain_separator"), name="G3 domain separator")
    if (
        selection_count != 95
        or domain_separator != "MCORE02|PHASE1|G3|"
        or g3.get("candidate_selected_field_semantics")
        != "canonical_scenario_is_selected_for_a_G3_execution_not_current_row_uses_G3"
    ):
        raise MCorePhase1RosterConfigurationError("G3 selection rule drifted")
    legacy = _exact_dict(document.get("legacy_context"), name="legacy context")
    _exact_unique_string_list(legacy.get("topology_ids"), name="legacy topologies", length=2)
    for field in (
        "counterexample_role",
        "base_state_id",
        "perturbation_family",
        "direction_id",
        "event_location_id",
        "recovery_id",
        "solver_grid_id",
    ):
        _exact_string(legacy.get(field), name=f"legacy {field}")
    legacy_epsilons = _exact_unique_string_list(
        legacy.get("epsilon_values"), name="legacy epsilon values", length=13
    )
    for epsilon in legacy_epsilons:
        _epsilon_milli(epsilon)
    cube = _exact_dict(document.get("measurement_cube"), name="measurement_cube")
    _exact_unique_string_list(cube.get("state_coordinate_ids"), name="state coordinates", length=4)
    _exact_unique_string_list(cube.get("norm_ids"), name="norms", length=3)
    _exact_unique_string_list(cube.get("active_set_ids"), name="active sets", length=4)
    _exact_unique_string_list(cube.get("horizon_ids"), name="horizons", length=4)
    primary = _exact_dict(cube.get("primary"), name="primary measurement")
    if primary != {
        "state_coordinate_id": "NORMALIZED_DENSITY",
        "norm_id": "L2",
        "active_set_id": "UPSTREAM_CAUSAL_CONE_EXCLUDING_DIRECT",
        "horizon_id": "H4",
    }:
        raise MCorePhase1RosterConfigurationError("primary measurement drifted")


def load_m_core_phase1_roster_v02_configuration(
    path: str | Path = M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> MCorePhase1RosterConfiguration:
    """Load the exact result-neutral roster configuration and fail closed."""

    resolved = Path(path).resolve(strict=True)
    raw = resolved.read_bytes()
    digest = _sha256(raw)
    if digest != M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256:
        raise MCorePhase1RosterConfigurationError("v0.2 roster configuration byte identity drifted")
    try:
        document = _decode_json(raw, name="roster configuration")
    except MCorePhase1RosterValidationError as exc:
        raise MCorePhase1RosterConfigurationError(str(exc)) from exc
    document = _exact_dict(document, name="configuration root")
    _validate_configuration(document)
    return MCorePhase1RosterConfiguration(resolved, digest, document)


def _epsilon_milli(value: object) -> int:
    if type(value) is not str or re.fullmatch(r"(?:0|1)\.\d{3}", value) is None:
        raise MCorePhase1RosterConfigurationError(
            "epsilon labels must be exact three-place decimal strings"
        )
    whole, fractional = value.split(".")
    result = int(whole) * 1000 + int(fractional)
    if result < 0 or result > 1000:
        raise MCorePhase1RosterConfigurationError("epsilon lies outside [0,1]")
    return result


def _epsilon_token(value: str) -> str:
    return f"{_epsilon_milli(value):04d}"


def _sealed_row(row: Mapping[str, Any]) -> dict[str, Any]:
    result = dict(row)
    if "row_content_sha256" in result:
        raise MCorePhase1RosterConfigurationError("row is already sealed")
    result["row_content_sha256"] = _sha256(_canonical_bytes(result))
    return result


def _primary_coordinates(document: Mapping[str, Any]) -> dict[str, str]:
    cube = _exact_dict(document["measurement_cube"], name="measurement_cube")
    primary = _exact_dict(cube["primary"], name="primary measurement")
    return {
        "horizon_id": _exact_string(primary["horizon_id"], name="primary horizon"),
        "active_set_id": _exact_string(primary["active_set_id"], name="primary active set"),
        "state_coordinate_id": _exact_string(
            primary["state_coordinate_id"], name="primary state coordinate"
        ),
        "norm_id": _exact_string(primary["norm_id"], name="primary norm"),
    }


def _common_row_fields(
    document: Mapping[str, Any],
    *,
    scenario_id: str,
    parent_pair_id: str,
    topology_id: str,
    base_state_id: str,
    perturbation_family: str,
    direction_id: str,
    epsilon: str,
    event_location_id: str,
    recovery_id: str,
    counterexample_role: str | None = None,
    solver_grid_id: str | None = None,
) -> dict[str, Any]:
    common = _exact_dict(document["common_fixed_coordinates"], name="common coordinates")
    result: dict[str, Any] = {
        "scenario_id": scenario_id,
        "parent_pair_id": parent_pair_id,
        "topology_id": topology_id,
        "base_state_id": base_state_id,
        "perturbation_family": perturbation_family,
        "direction_id": direction_id,
        "epsilon": epsilon,
        "event_location_id": event_location_id,
        "recovery_id": recovery_id,
        "behaviour_id": common["behaviour_id"],
        "solver_grid_id": solver_grid_id,
        **_primary_coordinates(document),
        "counterexample_role": (
            common["counterexample_role"] if counterexample_role is None else counterexample_role
        ),
        "seed": common["seed"],
    }
    result.update({field: None for field in _UNBOUND_EXECUTION_FIELDS})
    if tuple(field for field in _COMMON_REQUIRED_FIELDS if field not in result):
        raise AssertionError("internal common roster field omission")
    return result


def _logical_row(
    common: Mapping[str, Any],
    *,
    event_context_id: str,
    context_capacity_epsilon: str,
    retained_state: str,
    classification_reason: str,
    canonical_scenario_id: str | None,
    alias_parent_id: str | None,
) -> dict[str, Any]:
    return _sealed_row(
        {
            "row_schema_version": "0.2.0-logical",
            "row_kind": "LOGICAL_DESIGN_ROW",
            **common,
            "epsilon_milli": _epsilon_milli(common["epsilon"]),
            "event_context_id": event_context_id,
            "context_capacity_epsilon": context_capacity_epsilon,
            "context_capacity_epsilon_milli": _epsilon_milli(context_capacity_epsilon),
            "retained_state": retained_state,
            "classification_reason": classification_reason,
            "canonical_scenario_id": canonical_scenario_id,
            "alias_of_canonical_scenario_id": alias_parent_id,
            "execution_authorized": False,
            "is_scientific_sample": False,
            "eligible_for_pooling": False,
        }
    )


def _canonical_row(
    common: Mapping[str, Any],
    *,
    event_context_id: str,
    context_capacity_epsilon: str,
    canonical_role: str,
    logical_alias_count: int,
) -> dict[str, Any]:
    return _sealed_row(
        {
            "row_schema_version": "0.2.0-canonical-scenario",
            "row_kind": "CANONICAL_SCENARIO",
            **common,
            "epsilon_milli": _epsilon_milli(common["epsilon"]),
            "event_context_id": event_context_id,
            "context_capacity_epsilon": context_capacity_epsilon,
            "context_capacity_epsilon_milli": _epsilon_milli(context_capacity_epsilon),
            "retained_state": "UNRESOLVED",
            "canonical_role": canonical_role,
            "logical_alias_count": logical_alias_count,
            "execution_authorized": False,
            "is_scientific_sample": False,
            "eligible_for_pooling": False,
        }
    )


def _capacity_rows(
    document: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    logical: list[dict[str, Any]] = []
    canonical_by_id: dict[str, dict[str, Any]] = {}
    matrix = _exact_dict(document["capacity_event_matrix"], name="capacity event matrix")
    topologies = _exact_list(document["matched_topologies"], name="matched topologies")
    base_states = _exact_list(document["base_state_ids"], name="base states")
    locations = _exact_list(matrix["event_location_ids"], name="event locations")
    recoveries = _exact_list(matrix["recovery_ids"], name="recoveries")
    epsilons = _exact_list(matrix["epsilon_values"], name="capacity epsilon values")
    family = _exact_string(matrix["perturbation_family"], name="capacity perturbation family")
    direction = _exact_string(matrix["direction_id"], name="capacity direction")
    for topology_record_value in topologies:
        topology_record = _exact_dict(topology_record_value, name="matched topology")
        topology = _exact_string(topology_record["topology_id"], name="topology id")
        dormant = _exact_string(
            topology_record["zero_baseline_event_location_id"], name="dormant location"
        )
        for base_state_value in base_states:
            base_state = _exact_string(base_state_value, name="base state")
            zero_canonical_id = f"CANONICAL::EVENT::ZERO::{topology}::{base_state}"
            zero_pair_id = f"PAIR::EVENT::ZERO::{base_state}"
            if zero_canonical_id not in canonical_by_id:
                zero_common = _common_row_fields(
                    document,
                    scenario_id=zero_canonical_id,
                    parent_pair_id=zero_pair_id,
                    topology_id=topology,
                    base_state_id=base_state,
                    perturbation_family=family,
                    direction_id="CANONICAL_NO_CAPACITY_EVENT",
                    epsilon="0.000",
                    event_location_id="NO_EVENT",
                    recovery_id="NO_EVENT",
                )
                canonical_by_id[zero_canonical_id] = _canonical_row(
                    zero_common,
                    event_context_id="NO_EVENT",
                    context_capacity_epsilon="0.000",
                    canonical_role="ZERO_CAPACITY_EVENT_PARENT",
                    logical_alias_count=12,
                )
            for location_value in locations:
                location = _exact_string(location_value, name="event location")
                for recovery_value in recoveries:
                    recovery = _exact_string(recovery_value, name="recovery")
                    for epsilon_value in epsilons:
                        epsilon = _exact_string(epsilon_value, name="capacity epsilon")
                        token = _epsilon_token(epsilon)
                        scenario_id = (
                            f"LOGICAL::EVENT::{topology}::{base_state}::{location}::"
                            f"{recovery}::E{token}"
                        )
                        pair_id = f"PAIR::EVENT::{base_state}::{location}::{recovery}::E{token}"
                        common = _common_row_fields(
                            document,
                            scenario_id=scenario_id,
                            parent_pair_id=pair_id,
                            topology_id=topology,
                            base_state_id=base_state,
                            perturbation_family=family,
                            direction_id=direction,
                            epsilon=epsilon,
                            event_location_id=location,
                            recovery_id=recovery,
                        )
                        if _epsilon_milli(epsilon) == 0:
                            retained_state = "DEGENERATE"
                            reason = "ZERO_EPSILON_ALIAS_PRECEDES_ZERO_BASELINE_RULE"
                            canonical_id: str | None = zero_canonical_id
                            alias_parent: str | None = zero_canonical_id
                        elif location == dormant:
                            retained_state = "NOT_APPLICABLE"
                            reason = "POSITIVE_EPSILON_ON_ZERO_BASELINE_MOVEMENT"
                            canonical_id = None
                            alias_parent = None
                        else:
                            retained_state = "UNRESOLVED"
                            reason = "POSITIVE_CAPACITY_LOSS_EXECUTION_HELD"
                            canonical_id = scenario_id.replace("LOGICAL::", "CANONICAL::", 1)
                            alias_parent = None
                            canonical_common = dict(common)
                            canonical_common["scenario_id"] = canonical_id
                            canonical_by_id[canonical_id] = _canonical_row(
                                canonical_common,
                                event_context_id="SCHEDULED_CAPACITY_EVENT",
                                context_capacity_epsilon=epsilon,
                                canonical_role="POSITIVE_CAPACITY_EVENT",
                                logical_alias_count=0,
                            )
                        logical.append(
                            _logical_row(
                                common,
                                event_context_id="SCHEDULED_CAPACITY_EVENT",
                                context_capacity_epsilon=epsilon,
                                retained_state=retained_state,
                                classification_reason=reason,
                                canonical_scenario_id=canonical_id,
                                alias_parent_id=alias_parent,
                            )
                        )
    return logical, list(canonical_by_id.values())


def _initial_state_rows(
    document: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    logical: list[dict[str, Any]] = []
    canonical_by_id: dict[str, dict[str, Any]] = {}
    matrix = _exact_dict(document["initial_state_matrix"], name="initial state matrix")
    topologies = _exact_list(document["matched_topologies"], name="matched topologies")
    base_states = _exact_list(document["base_state_ids"], name="base states")
    directions = _exact_list(matrix["direction_ids"], name="initial directions")
    epsilons = _exact_list(matrix["epsilon_values"], name="initial epsilon values")
    contexts = _exact_list(matrix["event_contexts"], name="initial event contexts")
    family = _exact_string(matrix["perturbation_family"], name="initial perturbation family")
    for topology_record_value in topologies:
        topology_record = _exact_dict(topology_record_value, name="matched topology")
        topology = _exact_string(topology_record["topology_id"], name="topology id")
        for base_state_value in base_states:
            base_state = _exact_string(base_state_value, name="base state")
            for context_value in contexts:
                context = _exact_dict(context_value, name="initial event context")
                context_id = _exact_string(context["event_context_id"], name="event context")
                event_location = _exact_string(
                    context["event_location_id"], name="context event location"
                )
                recovery = _exact_string(context["recovery_id"], name="context recovery")
                context_epsilon = _exact_string(
                    context["context_capacity_epsilon"], name="context capacity epsilon"
                )
                zero_canonical_id = (
                    f"CANONICAL::INITIAL::ZERO::{topology}::{base_state}::{context_id}"
                )
                zero_pair_id = f"PAIR::INITIAL::ZERO::{base_state}::{context_id}"
                zero_common = _common_row_fields(
                    document,
                    scenario_id=zero_canonical_id,
                    parent_pair_id=zero_pair_id,
                    topology_id=topology,
                    base_state_id=base_state,
                    perturbation_family=family,
                    direction_id="CANONICAL_NO_INITIAL_STATE_PERTURBATION",
                    epsilon="0.000",
                    event_location_id=event_location,
                    recovery_id=recovery,
                )
                canonical_by_id[zero_canonical_id] = _canonical_row(
                    zero_common,
                    event_context_id=context_id,
                    context_capacity_epsilon=context_epsilon,
                    canonical_role="ZERO_INITIAL_STATE_PARENT",
                    logical_alias_count=4,
                )
                for direction_value in directions:
                    direction = _exact_string(direction_value, name="initial direction")
                    for epsilon_value in epsilons:
                        epsilon = _exact_string(epsilon_value, name="initial epsilon")
                        token = _epsilon_token(epsilon)
                        scenario_id = (
                            f"LOGICAL::INITIAL::{topology}::{base_state}::{direction}::"
                            f"{context_id}::E{token}"
                        )
                        pair_id = (
                            f"PAIR::INITIAL::{base_state}::{direction}::{context_id}::E{token}"
                        )
                        common = _common_row_fields(
                            document,
                            scenario_id=scenario_id,
                            parent_pair_id=pair_id,
                            topology_id=topology,
                            base_state_id=base_state,
                            perturbation_family=family,
                            direction_id=direction,
                            epsilon=epsilon,
                            event_location_id=event_location,
                            recovery_id=recovery,
                        )
                        if _epsilon_milli(epsilon) == 0:
                            retained_state = "DEGENERATE"
                            reason = "ZERO_INITIAL_AMPLITUDE_ALIAS"
                            canonical_id = zero_canonical_id
                            alias_parent: str | None = zero_canonical_id
                        else:
                            retained_state = "UNRESOLVED"
                            reason = "POSITIVE_INITIAL_STATE_PERTURBATION_EXECUTION_HELD"
                            canonical_id = scenario_id.replace("LOGICAL::", "CANONICAL::", 1)
                            alias_parent = None
                            canonical_common = dict(common)
                            canonical_common["scenario_id"] = canonical_id
                            canonical_by_id[canonical_id] = _canonical_row(
                                canonical_common,
                                event_context_id=context_id,
                                context_capacity_epsilon=context_epsilon,
                                canonical_role="POSITIVE_INITIAL_STATE_PERTURBATION",
                                logical_alias_count=0,
                            )
                        logical.append(
                            _logical_row(
                                common,
                                event_context_id=context_id,
                                context_capacity_epsilon=context_epsilon,
                                retained_state=retained_state,
                                classification_reason=reason,
                                canonical_scenario_id=canonical_id,
                                alias_parent_id=alias_parent,
                            )
                        )
    return logical, list(canonical_by_id.values())


def _measurement_definition_rows(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    cube = _exact_dict(document["measurement_cube"], name="measurement cube")
    primary = _exact_dict(cube["primary"], name="primary measurement")
    rows: list[dict[str, Any]] = []
    for state_value in _exact_list(cube["state_coordinate_ids"], name="state coordinates"):
        state = _exact_string(state_value, name="state coordinate")
        for norm_value in _exact_list(cube["norm_ids"], name="norms"):
            norm = _exact_string(norm_value, name="norm")
            for active_value in _exact_list(cube["active_set_ids"], name="active sets"):
                active = _exact_string(active_value, name="active set")
                for horizon_value in _exact_list(cube["horizon_ids"], name="horizons"):
                    horizon = _exact_string(horizon_value, name="horizon")
                    is_primary = {
                        "state_coordinate_id": state,
                        "norm_id": norm,
                        "active_set_id": active,
                        "horizon_id": horizon,
                    } == primary
                    rows.append(
                        _sealed_row(
                            {
                                "row_schema_version": "0.2.0-measurement-definition",
                                "row_kind": "MEASUREMENT_DEFINITION",
                                "measurement_definition_id": (
                                    f"MEASUREMENT::{state}::{norm}::{active}::{horizon}"
                                ),
                                "definition_index": len(rows),
                                "state_coordinate_id": state,
                                "norm_id": norm,
                                "active_set_id": active,
                                "horizon_id": horizon,
                                "analysis_role": "PRIMARY" if is_primary else "SENSITIVITY",
                                "is_primary": is_primary,
                                "definitions_are_scientific_samples": False,
                                "eligible_for_pooling": False,
                                "execution_authorized": False,
                            }
                        )
                    )
    return rows


def _rank_g3_scenario_ids(
    scenario_ids: Sequence[str],
    *,
    domain_separator: str = "MCORE02|PHASE1|G3|",
    digest_function: Callable[[bytes], bytes] | None = None,
) -> list[tuple[str, str, int]]:
    """Rank exact canonical IDs with full SHA-256 bytes and an ASCII ID tie-break."""

    if type(domain_separator) is not str:
        raise TypeError("domain_separator must be an exact string")
    try:
        domain_separator.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError("domain_separator must be strict ASCII") from exc
    if type(scenario_ids) not in {list, tuple}:
        raise TypeError("scenario_ids must be an exact list or tuple")
    if any(type(value) is not str or not value for value in scenario_ids):
        raise TypeError("scenario_ids must contain non-empty exact strings")
    if len(set(scenario_ids)) != len(scenario_ids):
        raise ValueError("scenario_ids must be unique")
    hasher = digest_function
    ranked: list[tuple[bytes, bytes, str]] = []
    for scenario_id in scenario_ids:
        try:
            identifier_bytes = scenario_id.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError("G3 scenario IDs must be strict ASCII") from exc
        message = domain_separator.encode("ascii") + identifier_bytes
        digest = hashlib.sha256(message).digest() if hasher is None else hasher(message)
        if type(digest) is not bytes or len(digest) != 32:
            raise ValueError("G3 digest function must return exactly 32 bytes")
        ranked.append((digest, identifier_bytes, scenario_id))
    ranked.sort(key=lambda item: (item[0], item[1]))
    return [
        (scenario_id, digest.hex(), index)
        for index, (digest, _identifier_bytes, scenario_id) in enumerate(ranked, start=1)
    ]


def _execution_row_from_canonical(
    canonical: Mapping[str, Any],
    *,
    solver_grid_id: str,
    g3_digest: str,
    g3_rank: int,
    g3_candidate_selected: bool,
) -> dict[str, Any]:
    common = {key: canonical[key] for key in _COMMON_REQUIRED_FIELDS}
    common["solver_grid_id"] = solver_grid_id
    execution_id = f"EXECUTION::{solver_grid_id}::{canonical['scenario_id']}"
    return _sealed_row(
        {
            "row_schema_version": "0.2.0-execution",
            "row_kind": "SCIENTIFIC_EXECUTION_UNIT",
            **common,
            "execution_unit_id": execution_id,
            "canonical_scenario_id": canonical["scenario_id"],
            "canonical_role": canonical["canonical_role"],
            "epsilon_milli": canonical["epsilon_milli"],
            "event_context_id": canonical["event_context_id"],
            "context_capacity_epsilon": canonical["context_capacity_epsilon"],
            "context_capacity_epsilon_milli": canonical["context_capacity_epsilon_milli"],
            "retained_state": "UNRESOLVED",
            "execution_state": "HELD_NOT_ATTEMPTED",
            "planned_grid_role": (
                "G3_HASH_SELECTED_SENTINEL" if solver_grid_id == "G3" else "STANDARD_GRID"
            ),
            "g3_candidate_sha256": g3_digest,
            "g3_candidate_rank": g3_rank,
            "g3_candidate_selected": g3_candidate_selected,
            "execution_authorized": False,
            "is_scientific_sample": False,
            "eligible_for_pooling": False,
            "runtime_repeat_is_scientific_sample": False,
        }
    )


def _legacy_execution_rows(document: Mapping[str, Any]) -> list[dict[str, Any]]:
    legacy = _exact_dict(document["legacy_context"], name="legacy context")
    rows: list[dict[str, Any]] = []
    for topology_value in _exact_list(legacy["topology_ids"], name="legacy topologies"):
        topology = _exact_string(topology_value, name="legacy topology")
        for epsilon_value in _exact_list(legacy["epsilon_values"], name="legacy epsilons"):
            epsilon = _exact_string(epsilon_value, name="legacy epsilon")
            token = _epsilon_token(epsilon)
            scenario_id = f"LEGACY::{topology}::E{token}"
            common = _common_row_fields(
                document,
                scenario_id=scenario_id,
                parent_pair_id=f"PAIR::LEGACY::E{token}",
                topology_id=topology,
                base_state_id=_exact_string(legacy["base_state_id"], name="legacy base state"),
                perturbation_family=_exact_string(
                    legacy["perturbation_family"], name="legacy perturbation family"
                ),
                direction_id=_exact_string(legacy["direction_id"], name="legacy direction"),
                epsilon=epsilon,
                event_location_id=_exact_string(
                    legacy["event_location_id"], name="legacy event location"
                ),
                recovery_id=_exact_string(legacy["recovery_id"], name="legacy recovery"),
                counterexample_role=_exact_string(
                    legacy["counterexample_role"], name="legacy counterexample role"
                ),
                solver_grid_id=_exact_string(legacy["solver_grid_id"], name="legacy solver grid"),
            )
            rows.append(
                _sealed_row(
                    {
                        "row_schema_version": "0.2.0-execution",
                        "row_kind": "SCIENTIFIC_EXECUTION_UNIT",
                        **common,
                        "execution_unit_id": f"EXECUTION::G0::{scenario_id}",
                        "canonical_scenario_id": None,
                        "canonical_role": "LEGACY_DESCRIPTIVE_CONTEXT",
                        "epsilon_milli": _epsilon_milli(epsilon),
                        "event_context_id": "LEGACY_SCHEDULED_CAPACITY_EVENT",
                        "context_capacity_epsilon": epsilon,
                        "context_capacity_epsilon_milli": _epsilon_milli(epsilon),
                        "retained_state": "UNRESOLVED",
                        "execution_state": "HELD_NOT_ATTEMPTED",
                        "planned_grid_role": "LEGACY_G0_ONLY",
                        "g3_candidate_sha256": None,
                        "g3_candidate_rank": None,
                        "g3_candidate_selected": False,
                        "execution_authorized": False,
                        "is_scientific_sample": False,
                        "eligible_for_pooling": False,
                        "runtime_repeat_is_scientific_sample": False,
                    }
                )
            )
    return rows


def _execution_rows(
    document: Mapping[str, Any], canonical_rows: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    scenario_ids = [
        _exact_string(row["scenario_id"], name="canonical scenario id") for row in canonical_rows
    ]
    g3_config = _exact_dict(document["g3_selection"], name="g3 selection")
    ranking = _rank_g3_scenario_ids(
        scenario_ids,
        domain_separator=_exact_string(g3_config["domain_separator"], name="G3 domain separator"),
    )
    rank_by_id = {scenario_id: (digest, rank) for scenario_id, digest, rank in ranking}
    selected_count = _exact_integer(g3_config["selection_count"], name="G3 selection count")
    rows: list[dict[str, Any]] = []
    for grid in ("G0", "G1", "G2"):
        for canonical in canonical_rows:
            canonical_id = _exact_string(canonical["scenario_id"], name="canonical scenario id")
            digest, rank = rank_by_id[canonical_id]
            rows.append(
                _execution_row_from_canonical(
                    canonical,
                    solver_grid_id=grid,
                    g3_digest=digest,
                    g3_rank=rank,
                    g3_candidate_selected=rank <= selected_count,
                )
            )
    for canonical in canonical_rows:
        canonical_id = _exact_string(canonical["scenario_id"], name="canonical scenario id")
        digest, rank = rank_by_id[canonical_id]
        if rank <= selected_count:
            rows.append(
                _execution_row_from_canonical(
                    canonical,
                    solver_grid_id="G3",
                    g3_digest=digest,
                    g3_rank=rank,
                    g3_candidate_selected=True,
                )
            )
    rows.extend(_legacy_execution_rows(document))
    return rows


def _primary_template_rows(
    execution_rows: Sequence[Mapping[str, Any]],
    measurement_definitions: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    primary_matches = [row for row in measurement_definitions if row["is_primary"] is True]
    if len(primary_matches) != 1:
        raise MCorePhase1RosterConfigurationError(
            "measurement catalog must contain exactly one primary definition"
        )
    definition_id = _exact_string(
        primary_matches[0]["measurement_definition_id"], name="primary definition id"
    )
    rows: list[dict[str, Any]] = []
    for execution in execution_rows:
        common = {key: execution[key] for key in _COMMON_REQUIRED_FIELDS}
        rows.append(
            _sealed_row(
                {
                    "row_schema_version": "0.2.0-primary-template",
                    "row_kind": "RESULT_NEUTRAL_PRIMARY_TEMPLATE",
                    **common,
                    "execution_unit_id": execution["execution_unit_id"],
                    "canonical_scenario_id": execution["canonical_scenario_id"],
                    "measurement_definition_id": definition_id,
                    "epsilon_milli": execution["epsilon_milli"],
                    "event_context_id": execution["event_context_id"],
                    "context_capacity_epsilon": execution["context_capacity_epsilon"],
                    "context_capacity_epsilon_milli": execution["context_capacity_epsilon_milli"],
                    "retained_state": "UNRESOLVED",
                    "measurement_status": "UNRESOLVED",
                    "measurement_value": None,
                    "measurement_numerator": None,
                    "mechanically_reconstructed_input_norm": None,
                    "result_artifact_sha256": None,
                    "error": None,
                    "execution_authorized": False,
                    "is_primary": True,
                    "is_scientific_sample": False,
                    "eligible_for_pooling": False,
                }
            )
        )
    return rows


def _assert_common_fields(rows: Sequence[Mapping[str, Any]], *, name: str) -> None:
    for index, row in enumerate(rows):
        missing = [field for field in _COMMON_REQUIRED_FIELDS if field not in row]
        if missing:
            raise MCorePhase1RosterConfigurationError(
                f"{name}[{index}] omits required fields {missing!r}"
            )
        if row["execution_authorized"] is not False:
            raise MCorePhase1RosterConfigurationError(f"{name}[{index}] authorizes execution")
        if type(row["seed"]) is not int or row["seed"] != 0:
            raise MCorePhase1RosterConfigurationError(f"{name}[{index}] seed drifted")
        if any(row[field] is not None for field in _UNBOUND_EXECUTION_FIELDS):
            raise MCorePhase1RosterConfigurationError(
                f"{name}[{index}] contains a premature execution binding"
            )


def _assert_generated_semantics(
    document: Mapping[str, Any], artifacts: Mapping[str, Sequence[Mapping[str, Any]]]
) -> None:
    counts = _exact_dict(document["expected_counts"], name="expected counts")
    logical = artifacts["logical_rows.jsonl"]
    canonical = artifacts["canonical_scenarios.jsonl"]
    executions = artifacts["execution_rows.jsonl"]
    definitions = artifacts["measurement_definitions.jsonl"]
    primary = artifacts["primary_template.jsonl"]
    observed_sizes = {
        "logical_rows": len(logical),
        "canonical_scenarios": len(canonical),
        "execution_rows": len(executions),
        "measurement_definitions": len(definitions),
        "primary_template_rows": len(primary),
    }
    for key, observed in observed_sizes.items():
        if observed != counts[key]:
            raise MCorePhase1RosterConfigurationError(f"generated {key} count drifted")
    _assert_common_fields(logical, name="logical row")
    _assert_common_fields(canonical, name="canonical scenario")
    _assert_common_fields(executions, name="execution row")
    _assert_common_fields(primary, name="primary template")
    states = {state: 0 for state in ("DEGENERATE", "NOT_APPLICABLE", "UNRESOLVED")}
    for row in logical:
        state = row["retained_state"]
        if type(state) is not str or state not in states:
            raise MCorePhase1RosterConfigurationError("logical retained-state domain drifted")
        states[state] += 1
    if states != {
        "DEGENERATE": counts["logical_degenerate_alias_rows"],
        "NOT_APPLICABLE": counts["logical_not_applicable_rows"],
        "UNRESOLVED": counts["logical_unresolved_rows"],
    }:
        raise MCorePhase1RosterConfigurationError("logical retained-state counts drifted")
    canonical_ids = [row["scenario_id"] for row in canonical]
    if len(set(canonical_ids)) != len(canonical_ids):
        raise MCorePhase1RosterConfigurationError("canonical scenario IDs are not unique")
    logical_ids = [row["scenario_id"] for row in logical]
    if len(set(logical_ids)) != len(logical_ids):
        raise MCorePhase1RosterConfigurationError("logical scenario IDs are not unique")
    canonical_set = set(canonical_ids)
    for row in logical:
        state = row["retained_state"]
        parent = row["alias_of_canonical_scenario_id"]
        canonical_id = row["canonical_scenario_id"]
        if state == "DEGENERATE":
            if type(parent) is not str or parent not in canonical_set or canonical_id != parent:
                raise MCorePhase1RosterConfigurationError("degenerate alias parent drifted")
        elif state == "NOT_APPLICABLE":
            if parent is not None or canonical_id is not None:
                raise MCorePhase1RosterConfigurationError("N/A row acquired an execution parent")
        elif parent is not None or canonical_id not in canonical_set:
            raise MCorePhase1RosterConfigurationError("positive row canonical binding drifted")
    execution_ids = [row["execution_unit_id"] for row in executions]
    if len(set(execution_ids)) != len(execution_ids):
        raise MCorePhase1RosterConfigurationError("execution unit IDs are not unique")
    grid_counts = {
        grid: sum(row["solver_grid_id"] == grid for row in executions)
        for grid in ("G0", "G1", "G2", "G3")
    }
    if grid_counts != {"G0": 980, "G1": 954, "G2": 954, "G3": 95}:
        raise MCorePhase1RosterConfigurationError("execution grid counts drifted")
    g3_rows = [row for row in executions if row["solver_grid_id"] == "G3"]
    if {row["g3_candidate_rank"] for row in g3_rows} != set(range(1, 96)):
        raise MCorePhase1RosterConfigurationError("G3 selected rank set drifted")
    if any(row["g3_candidate_selected"] is not True for row in g3_rows):
        raise MCorePhase1RosterConfigurationError("a G3 row is not hash-selected")
    for row in executions:
        if row["canonical_scenario_id"] is None:
            if (
                row["g3_candidate_sha256"] is not None
                or row["g3_candidate_rank"] is not None
                or row["g3_candidate_selected"] is not False
            ):
                raise MCorePhase1RosterConfigurationError(
                    "legacy row acquired G3 candidate membership"
                )
            continue
        rank = row["g3_candidate_rank"]
        selected = row["g3_candidate_selected"]
        if type(rank) is not int or type(selected) is not bool or selected is not (rank <= 95):
            raise MCorePhase1RosterConfigurationError("G3 candidate-selected semantics drifted")
    if sum(row["is_primary"] is True for row in definitions) != 1:
        raise MCorePhase1RosterConfigurationError("primary definition count drifted")
    if any(row["measurement_status"] != "UNRESOLVED" for row in primary):
        raise MCorePhase1RosterConfigurationError("primary template contains an outcome")


def construct_m_core_phase1_roster_v02(
    config_path: str | Path = M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> tuple[MCorePhase1RosterConfiguration, dict[str, list[dict[str, Any]]]]:
    """Construct the complete result-neutral roster in memory."""

    config = load_m_core_phase1_roster_v02_configuration(config_path)
    capacity_logical, capacity_canonical = _capacity_rows(config.document)
    initial_logical, initial_canonical = _initial_state_rows(config.document)
    logical_rows = [*capacity_logical, *initial_logical]
    canonical_rows = [*capacity_canonical, *initial_canonical]
    measurement_rows = _measurement_definition_rows(config.document)
    execution_rows = _execution_rows(config.document, canonical_rows)
    primary_rows = _primary_template_rows(execution_rows, measurement_rows)
    artifacts = {
        "logical_rows.jsonl": logical_rows,
        "canonical_scenarios.jsonl": canonical_rows,
        "execution_rows.jsonl": execution_rows,
        "measurement_definitions.jsonl": measurement_rows,
        "primary_template.jsonl": primary_rows,
    }
    _assert_generated_semantics(config.document, artifacts)
    return config, artifacts


def _jsonl_bytes(rows: Sequence[Mapping[str, Any]]) -> bytes:
    return b"".join(_canonical_bytes(row) for row in rows)


def _manifest_for(
    config: MCorePhase1RosterConfiguration,
    artifacts: Mapping[str, Sequence[Mapping[str, Any]]],
    artifact_bytes: Mapping[str, bytes],
) -> dict[str, Any]:
    records = [
        {
            "filename": filename,
            "row_count": len(artifacts[filename]),
            "byte_count": len(artifact_bytes[filename]),
            "sha256": _sha256(artifact_bytes[filename]),
        }
        for filename in _ARTIFACT_FILENAMES
    ]
    execution_rows = artifacts["execution_rows.jsonl"]
    selected = [
        {
            "canonical_scenario_id": row["canonical_scenario_id"],
            "g3_candidate_rank": row["g3_candidate_rank"],
            "g3_candidate_sha256": row["g3_candidate_sha256"],
        }
        for row in execution_rows
        if row["solver_grid_id"] == "G3"
    ]
    selected.sort(key=lambda row: row["g3_candidate_rank"])
    manifest = {
        "manifest_schema_version": "0.2.0",
        "document_id": "M-CORE-PHASE1-ROSTER-BUNDLE-v0.2",
        "status": ROSTER_STATUS,
        "execution_authorized": False,
        "configuration": {
            "project_relative_path": (
                "configs/mechanisms/m_core_phase1_roster_development_v0.2.json"
            ),
            "sha256": config.sha256,
        },
        "artifacts": records,
        "artifact_order": list(_ARTIFACT_FILENAMES),
        "bundle_content_sha256": _sha256(_canonical_bytes(records)),
        "expected_counts": dict(config.document["expected_counts"]),
        "g3_selection": {
            "domain_separator": config.document["g3_selection"]["domain_separator"],
            "candidate_selected_field_semantics": config.document["g3_selection"][
                "candidate_selected_field_semantics"
            ],
            "candidate_count": len(artifacts["canonical_scenarios.jsonl"]),
            "selection_count": len(selected),
            "selected_in_rank_order": selected,
        },
        "primary_measurement": dict(config.document["measurement_cube"]["primary"]),
        "claim_boundaries": {
            "simulation_execution_claimed": False,
            "empirical_evidence_claimed": False,
            "causal_effect_claimed": False,
            "publication_readiness_claimed": False,
            "rows_are_scientific_samples": False,
            "runtime_results_may_be_pooled": False,
        },
        "source_runtime_binding": {
            "all_execution_binding_fields_are_null": True,
            "execution_remains_held": True,
        },
        "integrity": {
            "canonical_jsonl_required": True,
            "row_self_hash_preimage": "canonical_row_without_row_content_sha256_with_terminal_LF",
            "self_hash_role": "accidental_corruption_detection_only",
            "external_authenticity_provided": False,
            "validator_reconstructs_expected_rows_from_byte_bound_configuration": True,
        },
    }
    manifest["manifest_content_sha256"] = _sha256(_canonical_bytes(manifest))
    return manifest


def _expected_bundle(
    config_path: str | Path,
) -> tuple[dict[str, Any], dict[str, bytes], dict[str, list[dict[str, Any]]]]:
    config, artifacts = construct_m_core_phase1_roster_v02(config_path)
    artifact_bytes = {
        filename: _jsonl_bytes(artifacts[filename]) for filename in _ARTIFACT_FILENAMES
    }
    manifest = _manifest_for(config, artifacts, artifact_bytes)
    return manifest, artifact_bytes, artifacts


def _validate_row_self_hash(row: Any, *, name: str) -> dict[str, Any]:
    if type(row) is not dict:
        raise MCorePhase1RosterValidationError(f"{name} must be an exact JSON object")
    observed = row.get("row_content_sha256")
    if type(observed) is not str or _HEX64.fullmatch(observed) is None:
        raise MCorePhase1RosterValidationError(f"{name} has an invalid row self-hash")
    body = dict(row)
    del body["row_content_sha256"]
    if observed != _sha256(_canonical_bytes(body)):
        raise MCorePhase1RosterValidationError(f"{name} row self-hash mismatch")
    return row


def _parse_canonical_jsonl(raw: bytes, *, name: str) -> list[dict[str, Any]]:
    if not raw or not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
        raise MCorePhase1RosterValidationError(
            f"{name} must be nonempty with exactly one terminal LF"
        )
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        raise MCorePhase1RosterValidationError(f"{name} must be BOM-free LF-only UTF-8")
    rows: list[dict[str, Any]] = []
    for index, line in enumerate(raw.splitlines(keepends=True)):
        if line == b"\n" or not line.endswith(b"\n"):
            raise MCorePhase1RosterValidationError(f"{name}[{index}] is blank or unterminated")
        row = _decode_json(line[:-1], name=f"{name}[{index}]")
        row = _validate_row_self_hash(row, name=f"{name}[{index}]")
        if line != _canonical_bytes(row):
            raise MCorePhase1RosterValidationError(f"{name}[{index}] is not canonical JSON")
        rows.append(row)
    return rows


def _parse_canonical_manifest(raw: bytes) -> dict[str, Any]:
    if not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
        raise MCorePhase1RosterValidationError("manifest must have exactly one terminal LF")
    value = _decode_json(raw, name="manifest")
    if type(value) is not dict or raw != _canonical_bytes(value):
        raise MCorePhase1RosterValidationError("manifest is not a canonical JSON object")
    observed = value.get("manifest_content_sha256")
    if type(observed) is not str or _HEX64.fullmatch(observed) is None:
        raise MCorePhase1RosterValidationError("manifest self-hash is invalid")
    body = dict(value)
    del body["manifest_content_sha256"]
    if observed != _sha256(_canonical_bytes(body)):
        raise MCorePhase1RosterValidationError("manifest self-hash mismatch")
    return value


def build_m_core_phase1_roster_bundle_v02(
    output_directory: str | Path,
    config_path: str | Path = M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> dict[str, Any]:
    """Publish a new roster bundle without overwriting any existing artifact."""

    target = Path(output_directory).resolve()
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise MCorePhase1RosterWriteError("output directory must be absent or empty")
    target.mkdir(parents=True, exist_ok=True)
    manifest, artifact_bytes, _artifacts = _expected_bundle(config_path)
    payloads = {
        **artifact_bytes,
        "manifest.json": _canonical_bytes(manifest),
    }
    if any((target / name).exists() for name in payloads):
        raise MCorePhase1RosterWriteError("a target roster artifact already exists")
    try:
        for name in (*_ARTIFACT_FILENAMES, "manifest.json"):
            with (target / name).open("xb") as stream:
                stream.write(payloads[name])
    except OSError as exc:
        raise MCorePhase1RosterWriteError("roster bundle publication failed") from exc
    return manifest


def validate_m_core_phase1_roster_bundle_v02(
    bundle_directory: str | Path,
    config_path: str | Path = M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH,
) -> dict[str, Any]:
    """Strictly parse and independently reconstruct every expected roster byte."""

    root = Path(bundle_directory).resolve(strict=True)
    if not root.is_dir():
        raise MCorePhase1RosterValidationError("bundle path must be a directory")
    observed_names = {path.name for path in root.iterdir()}
    expected_names = {*_ARTIFACT_FILENAMES, "manifest.json"}
    if observed_names != expected_names:
        raise MCorePhase1RosterValidationError("bundle file roster drifted")
    observed_manifest_raw = (root / "manifest.json").read_bytes()
    observed_manifest = _parse_canonical_manifest(observed_manifest_raw)
    observed_artifact_bytes: dict[str, bytes] = {}
    for filename in _ARTIFACT_FILENAMES:
        raw = (root / filename).read_bytes()
        _parse_canonical_jsonl(raw, name=filename)
        observed_artifact_bytes[filename] = raw
    expected_manifest, expected_artifact_bytes, _expected_artifacts = _expected_bundle(config_path)
    for filename in _ARTIFACT_FILENAMES:
        if observed_artifact_bytes[filename] != expected_artifact_bytes[filename]:
            raise MCorePhase1RosterValidationError(
                f"{filename} differs from the independently reconstructed roster"
            )
    if observed_manifest_raw != _canonical_bytes(expected_manifest):
        raise MCorePhase1RosterValidationError(
            "manifest differs from the independently reconstructed manifest"
        )
    return observed_manifest


__all__ = [
    "M_CORE_PHASE1_ROSTER_V02_CONFIG_PATH",
    "M_CORE_PHASE1_ROSTER_V02_CONFIG_SHA256",
    "MCorePhase1RosterConfiguration",
    "MCorePhase1RosterConfigurationError",
    "MCorePhase1RosterValidationError",
    "MCorePhase1RosterWriteError",
    "ROSTER_STATUS",
    "build_m_core_phase1_roster_bundle_v02",
    "construct_m_core_phase1_roster_v02",
    "load_m_core_phase1_roster_v02_configuration",
    "validate_m_core_phase1_roster_bundle_v02",
]
