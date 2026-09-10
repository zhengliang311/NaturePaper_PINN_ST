from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

from cascade_pinn.mechanisms import m_core_v02_signal_execution as signal


def _raw_document() -> dict:
    return json.loads(signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH.read_text("utf-8"))


def _canonical_bytes(document: object) -> bytes:
    return (
        json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def test_configuration_is_canonical_byte_bound_deep_frozen_and_unauthorized() -> None:
    raw = signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH.read_bytes()
    document = json.loads(raw)
    contract = signal.load_m_core_v02_signal_execution_contract()

    assert raw == _canonical_bytes(document)
    assert hashlib.sha256(raw).hexdigest() == (signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256)
    assert contract.sha256 == signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256
    assert contract.document["status"] == signal.M_CORE_V02_SIGNAL_EXECUTION_STATUS
    assert contract.document["execution_authorized"] is False
    assert contract.execution_authorized is False
    assert contract.research_simulation_executed is False
    assert contract.document["scientific_scope"]["network_meaning"] == (
        "road_transportation_network_only"
    )
    clock = contract.document["execution_clock"]
    assert clock["segment_order"] == ("PRE_EVENT", "ANALYSIS")
    assert clock["segments"]["PRE_EVENT"] == MappingProxyType({"end_time": 2.0, "start_time": 0.0})
    assert clock["segments"]["ANALYSIS"] == MappingProxyType({"end_time": 10.0, "start_time": 2.0})
    assert clock["event_onset"] == 2.0
    assert clock["event_onset_semantics"] == "right_continuous"
    assert clock["traffic_state_pairing_semantics"] == "RUNNER_CONTRACT_REQUIRED"
    assert "within_topology_paired_pre_event_terminal_state_shared" not in clock
    assert "state" not in clock["event_application_rule"]
    assert "share" not in clock["event_application_rule"]
    assert "initial_state" not in raw.decode("utf-8")
    assert all(value is False for value in contract.document["claim_boundary"].values())
    with pytest.raises(TypeError):
        contract.document["status"] = "EXECUTE"
    with pytest.raises(TypeError):
        contract.document["projections"]["MATCHED_RETURN_OFF"]["projected_union_grant"][0] = 1.0


def test_configuration_binds_current_matched_output_and_roster_bytes() -> None:
    contract = signal.load_m_core_v02_signal_execution_contract()
    binding = contract.document["identity_binding"]

    assert (
        binding["matched_union_config_sha256"]
        == hashlib.sha256(signal.M_CORE_MATCHED_UNION_CONFIG_PATH.read_bytes()).hexdigest()
    )
    assert (
        binding["output_coordinate_config_sha256"]
        == hashlib.sha256(signal.M_CORE_V02_OUTPUT_COORDINATES_CONFIG_PATH.read_bytes()).hexdigest()
    )
    assert (
        binding["phase1_roster_config_sha256"]
        == hashlib.sha256(signal.M_CORE_PHASE1_ROSTER_CONFIG_PATH.read_bytes()).hexdigest()
    )
    assert binding["matched_union_config_path"] == (
        "configs/mechanisms/m_core_matched_union_network_development_v0.2.json"
    )
    assert binding["output_coordinate_config_path"] == (
        "configs/mechanisms/m_core_v02_output_coordinates.json"
    )
    assert binding["phase1_roster_config_path"] == (
        "configs/mechanisms/m_core_phase1_roster_development_v0.2.json"
    )
    signal.validate_m_core_v02_signal_execution_contract(contract)


class _DynamicMapping(Mapping[str, object]):
    def __init__(self, source: Mapping[str, object]) -> None:
        self.source = source

    def __getitem__(self, key: str) -> object:
        return self.source[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.source)

    def __len__(self) -> int:
        return len(self.source)


class _HostileMapping(Mapping[str, object]):
    def __init__(self, source: Mapping[str, object]) -> None:
        self.source = source

    def __getitem__(self, key: str) -> object:
        return self.source[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.source)

    def __len__(self) -> int:
        raise AssertionError("hostile mapping length must be normalized")


def test_direct_contract_rejects_dynamic_mapping_and_forged_digest() -> None:
    contract = signal.load_m_core_v02_signal_execution_contract()
    with pytest.raises(TypeError, match="dynamic or user-defined mapping"):
        signal.MCoreV02SignalExecutionContract(
            contract.path,
            contract.sha256,
            _DynamicMapping(contract.document),
        )
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="digest disagree"):
        replace(contract, sha256="0" * 64)


def test_direct_contract_detaches_exact_mappingproxy_backing() -> None:
    contract = signal.load_m_core_v02_signal_execution_contract()
    backing = {key: value for key, value in contract.document.items()}
    detached = signal.MCoreV02SignalExecutionContract(
        contract.path,
        contract.sha256,
        MappingProxyType(backing),
    )
    backing["status"] = "MUTATED_AFTER_CONSTRUCTION"

    assert detached.document["status"] == signal.M_CORE_V02_SIGNAL_EXECUTION_STATUS
    signal.validate_m_core_v02_signal_execution_contract(detached)


def test_hostile_mappingproxy_backing_fails_closed_at_public_boundaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    contract = signal.load_m_core_v02_signal_execution_contract()
    hostile_document = MappingProxyType(_HostileMapping(contract.document))
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="could not be inspected"):
        signal.MCoreV02SignalExecutionContract(
            contract.path,
            contract.sha256,
            hostile_document,
        )

    object.__setattr__(contract, "document", hostile_document)
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="could not be inspected"):
        signal.validate_m_core_v02_signal_execution_contract(contract)

    monkeypatch.setattr(
        signal,
        "GRID_DT",
        MappingProxyType(_HostileMapping(signal.GRID_DT)),
    )
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="could not be inspected"):
        signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", "G0", "PRE_EVENT", 20
        )


def test_contract_rejects_identical_bytes_at_noncanonical_path(tmp_path: Path) -> None:
    contract = signal.load_m_core_v02_signal_execution_contract()
    copied = tmp_path / "spliced-signal.json"
    copied.write_bytes(signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH.read_bytes())

    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="canonical signal record"):
        signal.load_m_core_v02_signal_execution_contract(copied)
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="canonical signal record"):
        signal.MCoreV02SignalExecutionContract(
            copied,
            contract.sha256,
            contract.document,
        )


def test_public_contract_validator_rejects_path_splice_and_canonical_path_global_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contract = signal.load_m_core_v02_signal_execution_contract()
    copied = tmp_path / "spliced-signal.json"
    copied.write_bytes(signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH.read_bytes())
    object.__setattr__(contract, "path", copied)
    with pytest.raises(signal.MCoreV02SignalConfigurationError):
        signal.validate_m_core_v02_signal_execution_contract(contract)

    contract = signal.load_m_core_v02_signal_execution_contract()
    monkeypatch.setattr(signal, "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_PATH", copied)
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="runtime constant"):
        signal.validate_m_core_v02_signal_execution_contract(contract)


@pytest.mark.parametrize(
    "mutator",
    [
        lambda document: document["claim_boundary"].__setitem__("causal_effect_claimed", True),
        lambda document: document["signal_execution"].__setitem__(
            "all_execution_boundary_request_value", "CALL"
        ),
        lambda document: document["signal_execution"].__setitem__("grant_total_variation", -0.0),
        lambda document: document["signal_identity"].__setitem__(
            "canonical_conflict_edges", [[0, 1]]
        ),
        lambda document: document["projections"]["MATCHED_RETURN_OFF"].__setitem__(
            "projected_union_grant", [1.0, 1.0, 1.0]
        ),
        lambda document: document["identity_binding"].__setitem__(
            "output_coordinate_config_sha256", "0" * 64
        ),
        lambda document: document["identity_binding"].__setitem__(
            "phase1_roster_config_path", "spliced/roster.json"
        ),
        lambda document: document["execution_clock"].__setitem__("event_onset", 0.0),
        lambda document: document["execution_clock"]["segments"]["ANALYSIS"].__setitem__(
            "start_time", 0.0
        ),
        lambda document: document["signal_identity"].__setitem__(
            "union_controller_identity_required_equal_across_matched_topologies", False
        ),
    ],
)
def test_configuration_semantic_tampering_fails_against_frozen_document(
    mutator,
) -> None:
    document = _raw_document()
    mutator(document)

    with pytest.raises(signal.MCoreV02SignalConfigurationError):
        signal._validate_document(document)


def test_noncanonical_and_duplicate_key_configuration_bytes_fail() -> None:
    pretty_raw = (json.dumps(_raw_document(), indent=2) + "\n").encode()
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="canonical JSON"):
        signal._decode_canonical_json(pretty_raw)

    duplicate_raw = b'{"schema_version":"0.2.0","schema_version":"0.2.0"}\n'
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="duplicate"):
        signal._decode_canonical_json(duplicate_raw)

    document = _raw_document()
    reordered = {key: document[key] for key in reversed(tuple(document))}
    reordered_raw = (
        json.dumps(reordered, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n"
    ).encode("utf-8")
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="canonical JSON"):
        signal._decode_canonical_json(reordered_raw)


@pytest.mark.parametrize(
    "topology,active,dormant,projected",
    [
        ("MATCHED_RETURN_OFF", (1, 2), 0, (0.0, 1.0, 1.0)),
        ("MATCHED_RETURN_ON", (0, 2), 1, (1.0, 0.0, 1.0)),
    ],
)
def test_union_projection_is_exact_and_dormant_is_positive_zero(
    topology: str,
    active: tuple[int, int],
    dormant: int,
    projected: tuple[float, float, float],
) -> None:
    projection = signal.construct_m_core_v02_signal_topology_projection(topology)

    assert projection.movement_order == (
        ("TRUNK", "FEEDBACK_RETURN"),
        ("TRUNK", "MATCHED_BYPASS"),
        ("TRUNK", "PRIMARY_EXIT"),
    )
    assert projection.active_movement_indices == active
    assert projection.dormant_movement_index == dormant
    assert projection.pass_through_union_grant == (1.0, 1.0, 1.0)
    assert projection.action_grant == (1.0, 1.0)
    assert projection.projected_union_grant == projected
    assert projection.dormant_event_activation_allowed is False
    assert projection.execution_authorized is False
    assert math.copysign(1.0, projected[dormant]) == 1.0
    signal.validate_m_core_v02_signal_topology_projection(projection)


class _DerivedString(str):
    pass


class _HostileDerivedString(str):
    calls = 0

    def __eq__(self, other: object) -> bool:
        type(self).calls += 1
        raise AssertionError("hostile equality must not be invoked")

    def __ne__(self, other: object) -> bool:
        type(self).calls += 1
        raise AssertionError("hostile inequality must not be invoked")

    def __hash__(self) -> int:
        type(self).calls += 1
        raise AssertionError("hostile hashing must not be invoked")


@pytest.mark.parametrize(
    "field,value,exception",
    [
        ("topology_id", _DerivedString("MATCHED_RETURN_OFF"), TypeError),
        ("active_movement_indices", (2, 1), signal.MCoreV02SignalValidationError),
        ("dormant_movement_index", True, TypeError),
        ("pass_through_union_grant", (True, 1.0, 1.0), TypeError),
        ("projected_union_grant", (-0.0, 1.0, 1.0), ValueError),
        ("dormant_event_activation_allowed", True, signal.MCoreV02SignalValidationError),
        ("content_sha256", "0" * 64, signal.MCoreV02SignalValidationError),
    ],
)
def test_malicious_direct_projection_construction_fails(
    field: str, value: object, exception: type[Exception]
) -> None:
    projection = signal.construct_m_core_v02_signal_topology_projection("MATCHED_RETURN_OFF")
    with pytest.raises(exception):
        replace(projection, **{field: value})


def test_movement_reordering_in_direct_projection_fails() -> None:
    projection = signal.construct_m_core_v02_signal_topology_projection("MATCHED_RETURN_ON")
    with pytest.raises(signal.MCoreV02SignalValidationError, match="movement order"):
        replace(projection, movement_order=tuple(reversed(projection.movement_order)))


@pytest.mark.parametrize("grid_id", signal.GRID_ORDER)
@pytest.mark.parametrize("topology", signal.TOPOLOGY_ORDER)
@pytest.mark.parametrize("segment_id", signal.SEGMENT_ORDER)
def test_g0_through_g3_n_plus_one_boundary_plans_are_constant_and_held(
    grid_id: str, topology: str, segment_id: str
) -> None:
    steps = signal.SEGMENT_STEP_COUNT[segment_id][grid_id]
    start, end = signal.SEGMENT_BOUNDS[segment_id]
    plan = signal.construct_m_core_v02_signal_execution_plan(topology, grid_id, segment_id, steps)
    expected_times = tuple(
        float(start + index * signal.GRID_DT[grid_id]) for index in range(steps + 1)
    )
    expected_times = (start, *expected_times[1:-1], end)

    assert plan.segment_id == segment_id
    assert plan.step_count == steps
    assert plan.segment_start_time == start
    assert plan.segment_end_time == end
    assert plan.event_onset == 2.0
    assert plan.event_onset_right_continuous is True
    assert plan.boundary_count == steps + 1
    assert plan.boundary_times == expected_times
    assert plan.canonical_conflict_edges == ()
    assert plan.phase_order == ("ALL_MOVEMENTS_PASS_THROUGH",)
    assert plan.initial_phase_id == "ALL_MOVEMENTS_PASS_THROUGH"
    assert plan.phase_ids == ("ALL_MOVEMENTS_PASS_THROUGH",) * (steps + 1)
    assert plan.requests == (None,) * (steps + 1)
    assert plan.pass_through_union_grants == ((1.0, 1.0, 1.0),) * (steps + 1)
    assert plan.action_grants == ((1.0, 1.0),) * (steps + 1)
    assert plan.projected_union_grants == (plan.projection.projected_union_grant,) * (steps + 1)
    assert plan.switch_attempted_counts == (0,) * (steps + 1)
    assert plan.switch_accepted_counts == (0,) * (steps + 1)
    assert plan.switch_completed_counts == (0,) * (steps + 1)
    assert plan.grant_total_variations == (0.0,) * (steps + 1)
    assert plan.minimum_green_sentinel == 0.1
    assert plan.yellow_sentinel == 0.1
    assert plan.all_red_sentinel == 0.1
    assert plan.yellow_factor_sentinel == 0.0
    assert plan.timing_sentinels_reachable is False
    assert plan.execution_authorized is False
    assert plan.research_simulation_executed is False
    signal.validate_m_core_v02_signal_execution_plan(plan)


def test_pre_event_and_analysis_use_absolute_clock_and_share_only_the_t2_boundary() -> None:
    from cascade_pinn.mechanisms.m_core_v02_output_coordinates import horizon_boundary_times

    for grid_id in signal.GRID_ORDER:
        pre_steps = signal.SEGMENT_STEP_COUNT["PRE_EVENT"][grid_id]
        analysis_steps = signal.SEGMENT_STEP_COUNT["ANALYSIS"][grid_id]
        pre = signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", grid_id, "PRE_EVENT", pre_steps
        )
        analysis = signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", grid_id, "ANALYSIS", analysis_steps
        )

        assert pre.boundary_times[0] == 0.0
        assert pre.boundary_times[-1] == 2.0
        assert analysis.boundary_times[0] == 2.0
        assert analysis.boundary_times[-1] == 10.0
        assert pre.boundary_times[-1] == analysis.boundary_times[0] == signal.EVENT_ONSET
        assert analysis.boundary_times == tuple(horizon_boundary_times(grid_id, "H8"))


def test_wrong_segment_step_count_and_derived_segment_are_rejected() -> None:
    with pytest.raises(signal.MCoreV02SignalValidationError, match="frozen segment/grid"):
        signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", "G0", "ANALYSIS", 79
        )
    with pytest.raises(TypeError, match="exact built-in string"):
        signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", "G0", _DerivedString("ANALYSIS"), 80
        )


def test_matched_plans_share_union_controller_identity_but_not_projection_identity() -> None:
    off = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_OFF", "G2", "ANALYSIS", 320
    )
    on = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_ON", "G2", "ANALYSIS", 320
    )

    assert off.union_controller_sha256 == on.union_controller_sha256
    assert off.content_sha256 != on.content_sha256
    assert off.projected_union_grants != on.projected_union_grants
    signal.validate_m_core_v02_matched_signal_execution_pair(off, on)

    wrong_grid = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_ON", "G1", "ANALYSIS", 160
    )
    with pytest.raises(signal.MCoreV02SignalValidationError, match="solver_grid_id"):
        signal.validate_m_core_v02_matched_signal_execution_pair(off, wrong_grid)
    with pytest.raises(signal.MCoreV02SignalValidationError, match="wrong topology"):
        signal.validate_m_core_v02_matched_signal_execution_pair(on, off)


def test_union_controller_payload_excludes_full_contract_and_projection_identity() -> None:
    plan = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_OFF", "G0", "ANALYSIS", 80
    )
    payload = signal._union_controller_payload(
        plan.solver_grid_id,
        plan.segment_id,
        plan.step_count,
        plan.boundary_times,
    )

    assert "contract_sha256" not in payload
    assert not any("topology" in key or "projection" in key for key in payload)
    assert "projected_union_grants" not in payload


def test_projection_only_counterfactual_changes_outer_not_union_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_OFF", "G0", "ANALYSIS", 80
    )
    baseline_union = plan.union_controller_sha256
    baseline_outer = plan.content_sha256
    monkeypatch.setattr(
        signal,
        "_PROJECTED_UNION_GRANT",
        MappingProxyType(
            {
                "MATCHED_RETURN_OFF": (0.0, 0.5, 1.0),
                "MATCHED_RETURN_ON": (0.5, 0.0, 1.0),
            }
        ),
    )

    counterfactual_union = signal._union_controller_digest(
        plan.solver_grid_id,
        plan.segment_id,
        plan.step_count,
        plan.boundary_times,
    )
    counterfactual_outer = signal._plan_digest(
        plan.topology_id,
        plan.solver_grid_id,
        plan.segment_id,
        plan.step_count,
        plan.boundary_times,
        counterfactual_union,
    )
    assert counterfactual_union == baseline_union
    assert counterfactual_outer != baseline_outer
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="runtime constant"):
        signal.validate_m_core_v02_signal_execution_plan(plan)


def test_full_contract_counterfactual_changes_outer_not_union_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_ON", "G0", "PRE_EVENT", 20
    )
    baseline_union = plan.union_controller_sha256
    baseline_outer = plan.content_sha256
    monkeypatch.setattr(signal, "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256", "f" * 64)

    counterfactual_union = signal._union_controller_digest(
        plan.solver_grid_id,
        plan.segment_id,
        plan.step_count,
        plan.boundary_times,
    )
    counterfactual_outer = signal._plan_digest(
        plan.topology_id,
        plan.solver_grid_id,
        plan.segment_id,
        plan.step_count,
        plan.boundary_times,
        counterfactual_union,
    )
    assert counterfactual_union == baseline_union
    assert counterfactual_outer != baseline_outer


def test_boundary_views_preserve_none_request_zero_switches_and_grants() -> None:
    plan = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_ON", "G0", "PRE_EVENT", 20
    )
    boundaries = tuple(plan.iter_boundaries())

    assert len(boundaries) == 21
    for index, boundary in enumerate(boundaries):
        assert boundary.boundary_index == index
        assert boundary.model_time == plan.boundary_times[index]
        assert boundary.segment_id == "PRE_EVENT"
        assert boundary.segment_step_count == 20
        assert boundary.segment_start_time == 0.0
        assert boundary.segment_end_time == 2.0
        assert boundary.event_onset == 2.0
        assert boundary.event_onset_right_continuous is True
        assert boundary.parent_plan_sha256 == plan.content_sha256
        assert boundary.union_controller_sha256 == plan.union_controller_sha256
        assert boundary.request is None
        assert boundary.phase_id == "ALL_MOVEMENTS_PASS_THROUGH"
        assert boundary.pass_through_union_grant == (1.0, 1.0, 1.0)
        assert boundary.action_grant == (1.0, 1.0)
        assert boundary.projected_union_grant == (1.0, 0.0, 1.0)
        assert boundary.switch_attempted_count == 0
        assert boundary.switch_accepted_count == 0
        assert boundary.switch_completed_count == 0
        assert boundary.grant_total_variation == 0.0
        assert boundary.dormant_event_activation_allowed is False
        assert boundary.execution_authorized is False
        assert boundary.research_simulation_executed is False
        signal.validate_m_core_v02_signal_boundary(boundary)
    with pytest.raises(IndexError):
        plan.boundary(21)


@pytest.mark.parametrize(
    "field,transform,exception",
    [
        (
            "step_count",
            lambda plan: 19,
            signal.MCoreV02SignalValidationError,
        ),
        (
            "segment_id",
            lambda plan: "ANALYSIS",
            signal.MCoreV02SignalValidationError,
        ),
        (
            "segment_start_time",
            lambda plan: 0.1,
            signal.MCoreV02SignalValidationError,
        ),
        (
            "event_onset",
            lambda plan: 0.0,
            signal.MCoreV02SignalValidationError,
        ),
        (
            "event_onset_right_continuous",
            lambda plan: False,
            signal.MCoreV02SignalValidationError,
        ),
        (
            "movement_order",
            lambda plan: tuple(reversed(plan.movement_order)),
            signal.MCoreV02SignalValidationError,
        ),
        (
            "canonical_conflict_edges",
            lambda plan: ((0, 1),),
            ValueError,
        ),
        (
            "phase_ids",
            lambda plan: (_DerivedString(plan.phase_ids[0]),) + plan.phase_ids[1:],
            TypeError,
        ),
        (
            "requests",
            lambda plan: ("REQUEST",) + plan.requests[1:],
            signal.MCoreV02SignalValidationError,
        ),
        (
            "switch_attempted_counts",
            lambda plan: (1,) + plan.switch_attempted_counts[1:],
            signal.MCoreV02SignalValidationError,
        ),
        (
            "switch_accepted_counts",
            lambda plan: (True,) + plan.switch_accepted_counts[1:],
            TypeError,
        ),
        (
            "grant_total_variations",
            lambda plan: (0.1,) + plan.grant_total_variations[1:],
            signal.MCoreV02SignalValidationError,
        ),
        (
            "grant_total_variations",
            lambda plan: (False,) + plan.grant_total_variations[1:],
            TypeError,
        ),
        (
            "boundary_times",
            lambda plan: (-0.0,) + plan.boundary_times[1:],
            ValueError,
        ),
        (
            "action_grants",
            lambda plan: ((1.0, 0.5),) + plan.action_grants[1:],
            signal.MCoreV02SignalValidationError,
        ),
        (
            "projected_union_grants",
            lambda plan: ((1.0, 1.0, 1.0),) + plan.projected_union_grants[1:],
            signal.MCoreV02SignalValidationError,
        ),
        (
            "minimum_green_sentinel",
            lambda plan: True,
            TypeError,
        ),
        (
            "timing_sentinels_reachable",
            lambda plan: True,
            signal.MCoreV02SignalValidationError,
        ),
        (
            "union_controller_sha256",
            lambda plan: "0" * 64,
            signal.MCoreV02SignalValidationError,
        ),
        (
            "content_sha256",
            lambda plan: "0" * 64,
            signal.MCoreV02SignalValidationError,
        ),
    ],
)
def test_malicious_direct_plan_construction_fails(
    field: str, transform, exception: type[Exception]
) -> None:
    plan = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_OFF", "G0", "PRE_EVENT", 20
    )
    with pytest.raises(exception):
        replace(plan, **{field: transform(plan)})


def test_direct_plan_rejects_list_backing_and_bool_step_count() -> None:
    plan = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_OFF", "G1", "PRE_EVENT", 40
    )
    with pytest.raises(TypeError, match="exact tuple"):
        replace(plan, requests=list(plan.requests))
    with pytest.raises(TypeError, match="exact integer"):
        signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", "G1", "PRE_EVENT", True
        )


def test_numpy_scalars_nan_and_infinity_are_rejected() -> None:
    plan = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_OFF", "G0", "PRE_EVENT", 20
    )
    with pytest.raises(TypeError, match="exact integer"):
        signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", "G0", "PRE_EVENT", np.int64(20)
        )
    with pytest.raises(TypeError, match="exact float"):
        replace(plan, minimum_green_sentinel=np.float64(0.1))
    with pytest.raises(ValueError, match="finite"):
        replace(plan, boundary_times=(float("nan"),) + plan.boundary_times[1:])
    with pytest.raises(ValueError, match="finite"):
        replace(plan, boundary_times=plan.boundary_times[:-1] + (float("inf"),))


def test_malicious_direct_boundary_construction_fails() -> None:
    boundary = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_OFF", "G0", "PRE_EVENT", 20
    ).boundary(1)
    with pytest.raises(signal.MCoreV02SignalValidationError, match="request"):
        replace(boundary, request="REQUEST")
    with pytest.raises(TypeError, match="exact float"):
        replace(boundary, action_grant=(True, 1.0))
    with pytest.raises(ValueError, match="positive zero"):
        replace(boundary, grant_total_variation=-0.0)
    with pytest.raises(signal.MCoreV02SignalValidationError, match="switch counts"):
        replace(boundary, switch_completed_count=1)
    with pytest.raises(signal.MCoreV02SignalValidationError, match="model time"):
        replace(boundary, model_time=0.3)
    with pytest.raises(signal.MCoreV02SignalValidationError, match="parent-plan"):
        replace(boundary, parent_plan_sha256="0" * 64)
    with pytest.raises(signal.MCoreV02SignalValidationError, match="union-controller"):
        replace(boundary, union_controller_sha256="0" * 64)
    with pytest.raises(TypeError, match="exact integer"):
        replace(boundary, segment_step_count=True)
    with pytest.raises(signal.MCoreV02SignalValidationError, match="exceeds its bound"):
        replace(boundary, boundary_index=21, model_time=2.1)


def test_digest_type_checks_precede_hostile_string_comparison() -> None:
    boundary = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_OFF", "G0", "PRE_EVENT", 20
    ).boundary(0)
    _HostileDerivedString.calls = 0
    with pytest.raises(TypeError, match="exact built-in string"):
        replace(
            boundary,
            contract_sha256=_HostileDerivedString(signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256),
        )
    assert _HostileDerivedString.calls == 0

    contract = signal.load_m_core_v02_signal_execution_contract()
    object.__setattr__(
        contract,
        "sha256",
        _HostileDerivedString(signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256),
    )
    _HostileDerivedString.calls = 0
    with pytest.raises(TypeError, match="exact built-in string"):
        signal.validate_m_core_v02_signal_execution_contract(contract)
    assert _HostileDerivedString.calls == 0


def test_public_validation_detects_frozen_object_bypass_tampering() -> None:
    projection = signal.construct_m_core_v02_signal_topology_projection("MATCHED_RETURN_OFF")
    object.__setattr__(projection, "projected_union_grant", (1.0, 1.0, 1.0))
    with pytest.raises(signal.MCoreV02SignalValidationError, match="projected"):
        _ = projection.execution_authorized

    plan = signal.construct_m_core_v02_signal_execution_plan(
        "MATCHED_RETURN_ON", "G3", "PRE_EVENT", 160
    )
    object.__setattr__(plan, "requests", ("REQUEST",) + (None,) * 160)
    with pytest.raises(signal.MCoreV02SignalValidationError, match="request"):
        _ = plan.boundary_count


def test_unknown_and_derived_public_identifiers_are_rejected() -> None:
    with pytest.raises(ValueError, match="unknown topology_id"):
        signal.construct_m_core_v02_signal_topology_projection("UNKNOWN")
    with pytest.raises(TypeError, match="exact built-in string"):
        signal.construct_m_core_v02_signal_topology_projection(_DerivedString("MATCHED_RETURN_OFF"))
    with pytest.raises(TypeError, match="exact built-in string"):
        signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", _DerivedString("G0"), "PRE_EVENT", 20
        )


@pytest.mark.parametrize(
    "name,drifted",
    [
        ("PASS_THROUGH_UNION_GRANT", (0.5, 1.0, 1.0)),
        ("ACTION_GRANT", (0.5, 1.0)),
        (
            "GRID_DT",
            MappingProxyType({"G0": 0.2, "G1": 0.05, "G2": 0.025, "G3": 0.0125}),
        ),
        (
            "SEGMENT_BOUNDS",
            MappingProxyType({"PRE_EVENT": (0.0, 2.0), "ANALYSIS": (0.0, 8.0)}),
        ),
        (
            "SEGMENT_STEP_COUNT",
            MappingProxyType(
                {
                    "PRE_EVENT": MappingProxyType({"G0": 20, "G1": 40, "G2": 80, "G3": 160}),
                    "ANALYSIS": MappingProxyType({"G0": 79, "G1": 160, "G2": 320, "G3": 640}),
                }
            ),
        ),
        (
            "_ACTIVE_INDICES",
            MappingProxyType({"MATCHED_RETURN_OFF": (0, 2), "MATCHED_RETURN_ON": (1, 2)}),
        ),
        (
            "_DORMANT_INDEX",
            MappingProxyType({"MATCHED_RETURN_OFF": 1, "MATCHED_RETURN_ON": 0}),
        ),
        (
            "_PROJECTED_UNION_GRANT",
            MappingProxyType(
                {
                    "MATCHED_RETURN_OFF": (1.0, 0.0, 1.0),
                    "MATCHED_RETURN_ON": (0.0, 1.0, 1.0),
                }
            ),
        ),
        ("EVENT_ONSET", 0.0),
        ("EVENT_ONSET_RIGHT_CONTINUOUS", False),
        (
            "M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256",
            _DerivedString(signal.M_CORE_V02_SIGNAL_EXECUTION_CONFIG_SHA256),
        ),
    ],
)
def test_runtime_constant_drift_fails_before_plan_construction(
    monkeypatch: pytest.MonkeyPatch, name: str, drifted: object
) -> None:
    monkeypatch.setattr(signal, name, drifted)
    with pytest.raises(signal.MCoreV02SignalConfigurationError, match="runtime constant"):
        signal.construct_m_core_v02_signal_execution_plan(
            "MATCHED_RETURN_OFF", "G0", "PRE_EVENT", 20
        )


def test_bound_file_digest_drift_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    drifted = tmp_path / "matched.json"
    drifted.write_bytes(b"{}\n")
    monkeypatch.setattr(signal, "M_CORE_MATCHED_UNION_CONFIG_PATH", drifted)

    with pytest.raises(signal.MCoreV02SignalConfigurationError):
        signal.construct_m_core_v02_signal_topology_projection("MATCHED_RETURN_OFF")
