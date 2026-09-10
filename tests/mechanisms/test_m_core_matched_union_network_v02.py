from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pytest

import cascade_pinn.mechanisms.m_core_matched_union_network_v02 as matched_union_module
from cascade_pinn.mechanisms.m_core_matched_union_network_v02 import (
    M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_PATH,
    M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256,
    MCoreMatchedUnionConfiguration,
    MCoreMatchedUnionConfigurationError,
    MCoreMatchedUnionExecutionHeld,
    MCoreMatchedUnionValidationError,
    audit_effective_movement_graph_v02,
    audit_nominal_movement_graph_v02,
    build_m_core_matched_union_pair_v02,
    load_m_core_matched_union_configuration_v02,
    validate_m_core_matched_union_configuration_document_v02,
    validate_m_core_matched_union_pair_v02,
    validate_matched_initial_densities_v02,
)
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.matched_signal_projection import (
    project_matched_off_on_signal_grants,
)
from cascade_pinn.physics.network import NetworkLink, SynchronousNetworkCTM
from cascade_pinn.physics.signals import SignalMovement

TOPOLOGIES = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
LINKS = (
    "SOURCE",
    "TRUNK",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
COMPLETE_MOVEMENTS = (
    SignalMovement("SOURCE", "TRUNK"),
    SignalMovement("FEEDBACK_RETURN", "TRUNK"),
    SignalMovement("TRUNK", "FEEDBACK_RETURN"),
    SignalMovement("TRUNK", "MATCHED_BYPASS"),
    SignalMovement("TRUNK", "PRIMARY_EXIT"),
)
PROBE_GRANTS = {
    "SHARED_BRANCH_SERVICE": 1.0,
    "PRIMARY_EXIT_SERVICE": 1.0,
}


def _mutable_document() -> dict[str, object]:
    return json.loads(M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_PATH.read_text(encoding="utf-8"))


def _event_factors(*values: float) -> dict[SignalMovement, float]:
    if not values:
        values = (1.0,) * len(COMPLETE_MOVEMENTS)
    return dict(zip(COMPLETE_MOVEMENTS, values, strict=True))


def test_configuration_has_exact_byte_identity_and_is_deeply_immutable() -> None:
    raw = M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_PATH.read_bytes()
    config = load_m_core_matched_union_configuration_v02()

    assert hashlib.sha256(raw).hexdigest() == M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256
    assert config.sha256 == M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256
    assert config.document["execution_authorized"] is False
    assert config.document["scientific_scope"]["result_informed_development"] is True
    with pytest.raises(TypeError):
        config.document["execution_authorized"] = True  # type: ignore[index]
    with pytest.raises(TypeError):
        config.document["road_network_identity"]["links"][0]["lane_count"] = 2  # type: ignore[index]


class _StringSubclass(str):
    pass


class _HostileFloat:
    def __init__(self) -> None:
        self.called = False

    def __float__(self) -> float:
        self.called = True
        raise AssertionError("hostile conversion must not run")


def test_configuration_object_rejects_shallow_freeze_and_typed_document_forgery() -> None:
    config = load_m_core_matched_union_configuration_v02()
    shallow = MappingProxyType(_mutable_document())
    with pytest.raises(MCoreMatchedUnionConfigurationError, match="deeply frozen"):
        MCoreMatchedUnionConfiguration(config.path, config.sha256, shallow)

    forged = _mutable_document()
    forged["status"] = _StringSubclass(str(forged["status"]))
    deep_forged = matched_union_module._deep_freeze(forged)
    with pytest.raises(MCoreMatchedUnionConfigurationError, match="deeply frozen exact"):
        MCoreMatchedUnionConfiguration(config.path, config.sha256, deep_forged)


def test_configuration_replaces_caller_owned_mapping_backing() -> None:
    canonical = load_m_core_matched_union_configuration_v02()
    external_backing = dict(canonical.document)
    isolated = MCoreMatchedUnionConfiguration(
        canonical.path,
        canonical.sha256,
        MappingProxyType(external_backing),
    )

    external_backing["execution_authorized"] = True

    assert isolated.document["execution_authorized"] is False
    validate_m_core_matched_union_pair_v02(build_m_core_matched_union_pair_v02(isolated))


def test_pair_builder_preflights_reflection_forged_configuration_before_construction() -> None:
    config = load_m_core_matched_union_configuration_v02()
    hostile = _HostileFloat()
    forged = _mutable_document()
    forged["road_network_identity"]["fundamental_diagram"]["free_flow_speed"] = hostile  # type: ignore[index]
    object.__setattr__(config, "document", matched_union_module._deep_freeze(forged))

    with pytest.raises(MCoreMatchedUnionConfigurationError, match="deeply frozen exact"):
        build_m_core_matched_union_pair_v02(config)
    assert hostile.called is False


def test_semantic_configuration_validator_rejects_negative_zero() -> None:
    document = _mutable_document()
    document["matched_parameterization"]["endpoint_rows"][0]["alpha"] = -0.0  # type: ignore[index]

    with pytest.raises(MCoreMatchedUnionConfigurationError, match="negative zero"):
        validate_m_core_matched_union_configuration_document_v02(document)


def test_configuration_exposes_dynamic_signal_execution_as_an_explicit_hold() -> None:
    signal = load_m_core_matched_union_configuration_v02().document["signal_identity"]

    assert signal["identity_scope"] == (
        "static_union_to_active_projection_identity_only_not_an_executable_signal_plan"
    )
    assert tuple(row["phase_id"] for row in signal["projection_phase_membership_order"]) == (
        "STATIC_BRANCH_MEMBERSHIP",
        "STATIC_PRIMARY_MEMBERSHIP",
    )
    for field in (
        "canonical_conflict_edges",
        "minimum_green",
        "yellow",
        "all_red",
        "request_stream",
        "per_step_action_grants",
    ):
        assert signal[field] is None
    holds = load_m_core_matched_union_configuration_v02().document["unresolved_execution_holds"]
    assert "SIGNAL_CONFLICT_PHASE_TIMING_REQUEST_STREAM_AND_PER_STEP_GRANTS" in holds


@pytest.mark.parametrize(
    "mutate",
    [
        lambda document: document["scientific_scope"].__setitem__("causal_effect_claimed", True),
        lambda document: document["road_network_identity"]["links"][2].__setitem__("length", 1.01),
        lambda document: document["road_network_identity"]["links"][2].__setitem__("length", 1),
        lambda document: document["road_network_identity"]["links"][3].__setitem__(
            "lane_count", 1.0
        ),
        lambda document: document["road_network_identity"]["junction_A"].__setitem__(
            "input_priorities", [1.0, 2.0]
        ),
        lambda document: document["road_network_identity"]["junction_B"].__setitem__(
            "mutual_restriction_intervals", [[[[0.0, 1.0]]]]
        ),
        lambda document: document["solver_contract"].__setitem__("require_acyclic", True),
        lambda document: document["matched_parameterization"]["endpoint_rows"][0].__setitem__(
            "alpha", False
        ),
        lambda document: document["signal_identity"].__setitem__("canonical_conflict_edges", []),
        lambda document: document["signal_identity"].__setitem__("minimum_green", 0.2),
        lambda document: document["unresolved_execution_holds"].pop(),
    ],
)
def test_semantic_configuration_mutations_fail_closed(mutate: object) -> None:
    document = _mutable_document()
    mutate(document)  # type: ignore[operator]

    with pytest.raises(MCoreMatchedUnionConfigurationError):
        validate_m_core_matched_union_configuration_document_v02(document)


def test_byte_level_mutation_is_rejected_before_construction(tmp_path: Path) -> None:
    raw = M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_PATH.read_bytes()
    mutated = raw.replace(b'"execution_authorized": false', b'"execution_authorized": true')
    path = tmp_path / "mutated.json"
    path.write_bytes(mutated)

    with pytest.raises(MCoreMatchedUnionConfigurationError, match="byte identity drifted"):
        load_m_core_matched_union_configuration_v02(path)


def test_duplicate_json_key_is_rejected_even_under_a_matching_test_digest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_PATH.read_bytes()
    duplicate = raw.replace(
        b'{\n  "schema_version": "0.2.0",',
        b'{\n  "schema_version": "0.2.0",\n  "schema_version": "0.2.0",',
        1,
    )
    path = tmp_path / "duplicate.json"
    path.write_bytes(duplicate)
    monkeypatch.setattr(
        matched_union_module,
        "M_CORE_MATCHED_UNION_NETWORK_V02_CONFIG_SHA256",
        hashlib.sha256(duplicate).hexdigest(),
    )

    with pytest.raises(MCoreMatchedUnionConfigurationError, match="duplicate JSON key"):
        load_m_core_matched_union_configuration_v02(path)


@pytest.mark.parametrize(
    ("grid_id", "cells", "dt", "dx", "cfl"),
    [
        ("G0", 4, 0.1, 0.25, 0.4),
        ("G1", 8, 0.05, 0.125, 0.4),
        ("G2", 16, 0.025, 0.0625, 0.4),
        ("G3", 32, 0.0125, 0.03125, 0.4),
    ],
)
def test_all_solver_grids_build_the_same_union_identity(
    grid_id: str,
    cells: int,
    dt: float,
    dx: float,
    cfl: float,
) -> None:
    pair = build_m_core_matched_union_pair_v02(solver_grid_id=grid_id)
    validation = validate_m_core_matched_union_pair_v02(pair)

    assert validation.execution_authorized is False
    assert tuple(arm.topology_id for arm in pair.arms) == TOPOLOGIES
    assert pair.arms[0].network.links is pair.arms[1].network.links
    assert pair.arms[0].network.junctions[0] is pair.arms[1].network.junctions[0]
    for arm in pair.arms:
        assert type(arm.network) is SynchronousNetworkCTM
        assert arm.network.require_acyclic is False
        assert arm.network.link_ids == LINKS
        assert arm.network.node_ids == ("A", "B")
        assert arm.network.dt == dt
        assert arm.network.source_demands == {"SOURCE": 0.25}
        assert arm.network.sink_supplies == {
            "MATCHED_BYPASS": 0.5,
            "PRIMARY_EXIT": 0.5,
        }
        assert arm.lane_count_by_link == dict.fromkeys(LINKS, 1)
        assert all(link.n_cells == cells and link.dx == dx for link in arm.network.links)
        assert all(
            link.fd.maximum_wave_speed * arm.network.dt / link.dx == cfl
            for link in arm.network.links
        )


def test_union_links_junctions_and_twin_storage_are_exactly_matched() -> None:
    pair = build_m_core_matched_union_pair_v02()
    off, on = pair.arms
    endpoints = tuple(
        (link.link_id, link.upstream_node, link.downstream_node) for link in off.network.links
    )
    assert endpoints == (
        ("SOURCE", None, "A"),
        ("TRUNK", "A", "B"),
        ("FEEDBACK_RETURN", "B", "A"),
        ("MATCHED_BYPASS", "B", None),
        ("PRIMARY_EXIT", "B", None),
    )
    node_a = off.network.junctions[0]
    assert node_a.node_type == "priority_merge"
    assert node_a.incoming_links == ("SOURCE", "FEEDBACK_RETURN")
    assert node_a.outgoing_links == ("TRUNK",)
    assert node_a.priorities == (1.0, 1.0)
    for arm in (off, on):
        node_b = arm.network.junctions[1]
        assert node_b.node_type == "mutual_restriction_partial_fifo"
        assert node_b.incoming_links == ("TRUNK",)
        assert node_b.outgoing_links == (
            "FEEDBACK_RETURN",
            "MATCHED_BYPASS",
            "PRIMARY_EXIT",
        )
        assert np.asarray(node_b.mutual_restriction_intervals).shape == (1, 3, 3, 2)
    link_by_id = {link.link_id: link for link in off.network.links}
    returned = link_by_id["FEEDBACK_RETURN"]
    bypass = link_by_id["MATCHED_BYPASS"]
    assert (
        returned.length,
        returned.n_cells,
        returned.fd.jam_density,
        off.lane_count_by_link[returned.link_id],
    ) == (
        bypass.length,
        bypass.n_cells,
        bypass.fd.jam_density,
        off.lane_count_by_link[bypass.link_id],
    )
    assert off.network.links is on.network.links


def test_alpha_endpoints_conserve_branch_fraction_capacity_and_primary_row() -> None:
    pair = build_m_core_matched_union_pair_v02()
    off, on = pair.arms

    assert (off.alpha, on.alpha) == (0.0, 1.0)
    assert off.turning_ratios_in_b_order == (0.0, 0.5, 0.5)
    assert on.turning_ratios_in_b_order == (0.5, 0.0, 0.5)
    assert off.nominal_capacities_in_b_order == (0.0, 0.25, 0.25)
    assert on.nominal_capacities_in_b_order == (0.25, 0.0, 0.25)
    assert off.turning_ratios_in_b_order[1] == on.turning_ratios_in_b_order[0]
    assert off.nominal_capacities_in_b_order[1] == on.nominal_capacities_in_b_order[0]
    assert off.turning_ratios_in_b_order[2] == on.turning_ratios_in_b_order[2]
    assert off.nominal_capacities_in_b_order[2] == on.nominal_capacities_in_b_order[2]


def test_static_signal_projection_uses_one_shared_branch_coordinate_without_broadcast() -> None:
    pair = build_m_core_matched_union_pair_v02()
    identity = pair.signal_identity
    off, on = pair.arms

    assert pair.endpoint_projection.endpoint_identity_verified is True
    assert (
        identity.phase_membership_signature[identity.return_movement]
        == (identity.phase_membership_signature[identity.bypass_movement])
    )
    assert identity.action_coordinate_map[identity.return_movement] == "SHARED_BRANCH_SERVICE"
    assert identity.action_coordinate_map[identity.bypass_movement] == "SHARED_BRANCH_SERVICE"
    np.testing.assert_array_equal(off.signal_projection.union_factors, [0.0, 1.0, 1.0])
    np.testing.assert_array_equal(on.signal_projection.union_factors, [1.0, 0.0, 1.0])
    assert off.signal_projection.active_union_indices == (1, 2)
    assert on.signal_projection.active_union_indices == (0, 2)
    assert all(callable(value) for value in off.network.junctions[1].movement_capacity_factors)
    assert all(callable(value) for value in on.network.junctions[1].movement_capacity_factors)


def test_nominal_graph_audit_proves_off_dag_and_exact_on_cycle() -> None:
    pair = build_m_core_matched_union_pair_v02()
    off_graph = audit_nominal_movement_graph_v02(pair.arms[0])
    on_graph = audit_nominal_movement_graph_v02(pair.arms[1])

    assert off_graph.edge_order == (
        ("SOURCE", "TRUNK"),
        ("FEEDBACK_RETURN", "TRUNK"),
        ("TRUNK", "MATCHED_BYPASS"),
        ("TRUNK", "PRIMARY_EXIT"),
    )
    assert off_graph.is_acyclic is True
    assert off_graph.on_exact_cycle_witness_present is False
    assert on_graph.edge_order == (
        ("SOURCE", "TRUNK"),
        ("FEEDBACK_RETURN", "TRUNK"),
        ("TRUNK", "FEEDBACK_RETURN"),
        ("TRUNK", "PRIMARY_EXIT"),
    )
    assert on_graph.is_acyclic is False
    assert on_graph.on_exact_cycle_witness_present is True


def test_full_return_loss_removes_only_effective_cycle_not_nominal_identity() -> None:
    pair = build_m_core_matched_union_pair_v02()
    on = pair.arms[1]
    nominal = audit_nominal_movement_graph_v02(on)
    event = _event_factors(1.0, 1.0, 0.0, 1.0, 1.0)
    effective = audit_effective_movement_graph_v02(
        on,
        signal_grant_by_action=PROBE_GRANTS,
        event_factor_by_movement=event,
    )

    assert nominal.is_acyclic is False
    assert nominal.on_exact_cycle_witness_present is True
    assert effective.graph_kind == "EFFECTIVE_TIME_VARYING"
    assert effective.is_acyclic is True
    assert effective.on_exact_cycle_witness_present is False
    assert ("TRUNK", "FEEDBACK_RETURN") not in effective.edge_order
    assert audit_nominal_movement_graph_v02(on) == nominal


def test_dynamic_signal_factor_is_projected_to_active_solver_columns() -> None:
    pair = build_m_core_matched_union_pair_v02()
    branch_red = {
        "SHARED_BRANCH_SERVICE": 0.0,
        "PRIMARY_EXIT_SERVICE": 1.0,
    }
    for arm in pair.arms:
        effective = audit_effective_movement_graph_v02(
            arm,
            signal_grant_by_action=branch_red,
            event_factor_by_movement=_event_factors(),
        )
        assert ("TRUNK", "FEEDBACK_RETURN") not in effective.edge_order
        assert ("TRUNK", "MATCHED_BYPASS") not in effective.edge_order
        assert ("TRUNK", "PRIMARY_EXIT") in effective.edge_order
        assert effective.is_acyclic is True


def test_positive_event_factor_cannot_create_a_dormant_nominal_movement() -> None:
    pair = build_m_core_matched_union_pair_v02()
    off_effective = audit_effective_movement_graph_v02(
        pair.arms[0],
        signal_grant_by_action=PROBE_GRANTS,
        event_factor_by_movement=_event_factors(),
    )
    on_effective = audit_effective_movement_graph_v02(
        pair.arms[1],
        signal_grant_by_action=PROBE_GRANTS,
        event_factor_by_movement=_event_factors(),
    )

    assert ("TRUNK", "FEEDBACK_RETURN") not in off_effective.edge_order
    assert ("TRUNK", "MATCHED_BYPASS") not in on_effective.edge_order


@pytest.mark.parametrize("bad", [True, "1.0", b"1.0", np.nan, np.inf, -0.0, -0.1, 1.1])
def test_effective_graph_rejects_implicit_or_invalid_event_factors(bad: object) -> None:
    pair = build_m_core_matched_union_pair_v02()
    event: dict[SignalMovement, object] = _event_factors()
    event[COMPLETE_MOVEMENTS[2]] = bad

    with pytest.raises((TypeError, ValueError)):
        audit_effective_movement_graph_v02(
            pair.arms[1],
            signal_grant_by_action=PROBE_GRANTS,
            event_factor_by_movement=event,  # type: ignore[arg-type]
        )


def test_effective_graph_rejects_reordered_or_incomplete_movement_roster() -> None:
    pair = build_m_core_matched_union_pair_v02()
    reordered = dict(reversed(tuple(_event_factors().items())))
    incomplete = _event_factors()
    incomplete.pop(COMPLETE_MOVEMENTS[-1])

    for values in (reordered, incomplete):
        with pytest.raises(ValueError, match="complete fixed movement order"):
            audit_effective_movement_graph_v02(
                pair.arms[1],
                signal_grant_by_action=PROBE_GRANTS,
                event_factor_by_movement=values,
            )


class _SignalMovementKeyAlias:
    def __init__(self, target: SignalMovement) -> None:
        self.target = target

    def __hash__(self) -> int:
        return hash(self.target)

    def __eq__(self, other: object) -> bool:
        return other == self.target


def test_effective_graph_rejects_value_equal_movement_key_proxies() -> None:
    pair = build_m_core_matched_union_pair_v02()
    hostile = {_SignalMovementKeyAlias(movement): 1.0 for movement in COMPLETE_MOVEMENTS}

    with pytest.raises(TypeError, match="exact SignalMovement"):
        audit_effective_movement_graph_v02(
            pair.arms[1],
            signal_grant_by_action=PROBE_GRANTS,
            event_factor_by_movement=hostile,  # type: ignore[arg-type]
        )


def test_initial_density_validator_accepts_only_matched_zero_twin_states() -> None:
    pair = build_m_core_matched_union_pair_v02()
    n_cells = pair.arms[0].network.links[0].n_cells
    base = {
        "SOURCE": np.full(n_cells, 0.1),
        "TRUNK": np.full(n_cells, 0.2),
        "FEEDBACK_RETURN": np.zeros(n_cells),
        "MATCHED_BYPASS": np.zeros(n_cells),
        "PRIMARY_EXIT": np.full(n_cells, 0.05),
    }
    result = validate_matched_initial_densities_v02(
        pair,
        off_densities=base,
        on_densities=copy.deepcopy(base),
    )

    assert tuple(result) == LINKS
    assert all(values.flags.writeable is False for values in result.values())


def test_initial_density_validator_rejects_negative_zero() -> None:
    pair = build_m_core_matched_union_pair_v02()
    n_cells = pair.arms[0].network.links[0].n_cells
    off = {
        "SOURCE": np.full(n_cells, 0.1),
        "TRUNK": np.full(n_cells, 0.2),
        "FEEDBACK_RETURN": np.zeros(n_cells),
        "MATCHED_BYPASS": np.zeros(n_cells),
        "PRIMARY_EXIT": np.full(n_cells, 0.05),
    }
    off["SOURCE"][0] = -0.0

    with pytest.raises(ValueError, match="canonical positive zero"):
        validate_matched_initial_densities_v02(
            pair,
            off_densities=off,
            on_densities=copy.deepcopy(off),
        )


def test_initial_density_validator_rejects_string_subclass_keys() -> None:
    pair = build_m_core_matched_union_pair_v02()
    n_cells = pair.arms[0].network.links[0].n_cells
    canonical = {
        "SOURCE": np.full(n_cells, 0.1),
        "TRUNK": np.full(n_cells, 0.2),
        "FEEDBACK_RETURN": np.zeros(n_cells),
        "MATCHED_BYPASS": np.zeros(n_cells),
        "PRIMARY_EXIT": np.full(n_cells, 0.05),
    }
    hostile = {
        (_StringSubclass(key) if key == "SOURCE" else key): value
        for key, value in canonical.items()
    }

    with pytest.raises(TypeError, match="exact built-in string"):
        validate_matched_initial_densities_v02(
            pair,
            off_densities=hostile,
            on_densities=copy.deepcopy(hostile),
        )


@pytest.mark.parametrize("failure", ["twin_nonzero", "arm_mismatch", "text", "order"])
def test_initial_density_pairing_mutations_fail_closed(failure: str) -> None:
    pair = build_m_core_matched_union_pair_v02()
    n_cells = pair.arms[0].network.links[0].n_cells
    off: dict[str, object] = {
        "SOURCE": np.full(n_cells, 0.1),
        "TRUNK": np.full(n_cells, 0.2),
        "FEEDBACK_RETURN": np.zeros(n_cells),
        "MATCHED_BYPASS": np.zeros(n_cells),
        "PRIMARY_EXIT": np.full(n_cells, 0.05),
    }
    on = copy.deepcopy(off)
    if failure == "twin_nonzero":
        off["FEEDBACK_RETURN"] = np.full(n_cells, 0.01)
        on["FEEDBACK_RETURN"] = np.full(n_cells, 0.01)
    elif failure == "arm_mismatch":
        on["TRUNK"] = np.full(n_cells, 0.21)
    elif failure == "text":
        off["SOURCE"] = ["0.1"] * n_cells
    else:
        on = dict(reversed(tuple(on.items())))

    with pytest.raises((TypeError, ValueError)):
        validate_matched_initial_densities_v02(
            pair,
            off_densities=off,
            on_densities=on,
        )


def test_independent_pair_validator_rejects_forged_alpha() -> None:
    pair = build_m_core_matched_union_pair_v02()
    object.__setattr__(pair.arms[0], "alpha", 1.0)

    with pytest.raises(MCoreMatchedUnionValidationError, match="endpoint alpha"):
        validate_m_core_matched_union_pair_v02(pair)


@pytest.mark.parametrize(
    ("field_name", "forged_value", "message"),
    [
        ("topology_id", "MATCHED_RETURN_OFF", "topology_id and canonical endpoint alpha"),
        ("alpha", 0.0, "topology_id and canonical endpoint alpha"),
        ("alpha", -0.0, "topology_id and canonical endpoint alpha"),
        (
            "turning_ratios_in_b_order",
            (0.0, 0.5, 0.5),
            "endpoint turning/capacity vectors",
        ),
    ],
)
def test_public_graph_audits_reject_reflection_mislabeled_endpoint(
    field_name: str,
    forged_value: object,
    message: str,
) -> None:
    pair = build_m_core_matched_union_pair_v02()
    arm = pair.arms[1]
    object.__setattr__(arm, field_name, forged_value)

    with pytest.raises(MCoreMatchedUnionValidationError, match=message):
        audit_nominal_movement_graph_v02(arm)
    with pytest.raises(MCoreMatchedUnionValidationError, match=message):
        audit_effective_movement_graph_v02(
            arm,
            signal_grant_by_action=PROBE_GRANTS,
            event_factor_by_movement=_event_factors(),
        )


@pytest.mark.parametrize(
    ("field_name", "value_factory"),
    [
        ("movement_order", lambda identity: tuple(reversed(identity.movement_order))),
        ("phases", lambda identity: tuple(reversed(identity.phases))),
        (
            "action_coordinate_order",
            lambda identity: tuple(reversed(identity.action_coordinate_order)),
        ),
        ("bypass_movement", lambda identity: identity.movement_order[2]),
    ],
)
def test_public_effective_graph_audit_rejects_alternate_signal_identity(
    field_name: str,
    value_factory: object,
) -> None:
    pair = build_m_core_matched_union_pair_v02()
    arm = pair.arms[0]
    identity = arm.signal_projection.identity
    replacement = value_factory(identity)  # type: ignore[operator]
    object.__setattr__(identity, field_name, replacement)

    with pytest.raises(MCoreMatchedUnionValidationError, match="signal .*identity drifted"):
        audit_effective_movement_graph_v02(
            arm,
            signal_grant_by_action=PROBE_GRANTS,
            event_factor_by_movement=_event_factors(),
        )


def test_public_graph_audit_rejects_nested_movement_identifier_subclass() -> None:
    pair = build_m_core_matched_union_pair_v02()
    arm = pair.arms[0]
    phase = arm.signal_projection.identity.phases[0]
    forged_movement = SignalMovement("TRUNK", "FEEDBACK_RETURN")
    object.__setattr__(forged_movement, "incoming_link_id", _StringSubclass("TRUNK"))
    object.__setattr__(phase, "movements", (forged_movement, phase.movements[1]))

    with pytest.raises(TypeError, match="exact built-in string"):
        audit_nominal_movement_graph_v02(arm)


@pytest.mark.parametrize("topology_index", [0, 1])
def test_public_graph_audits_reject_reordered_diverge_movement_axis(
    topology_index: int,
) -> None:
    pair = build_m_core_matched_union_pair_v02()
    arm = pair.arms[topology_index]
    diverge = arm.network.junctions[1]
    object.__setattr__(
        diverge,
        "outgoing_links",
        ("MATCHED_BYPASS", "FEEDBACK_RETURN", "PRIMARY_EXIT"),
    )

    with pytest.raises(MCoreMatchedUnionValidationError, match="junction .*axes"):
        audit_nominal_movement_graph_v02(arm)
    with pytest.raises(MCoreMatchedUnionValidationError, match="junction .*axes"):
        audit_effective_movement_graph_v02(
            arm,
            signal_grant_by_action=PROBE_GRANTS,
            event_factor_by_movement=_event_factors(),
        )


@pytest.mark.parametrize("field_name", ["union_factors", "active_factors", "grants"])
def test_public_graph_audits_reject_internally_inconsistent_projection_state(
    field_name: str,
) -> None:
    pair = build_m_core_matched_union_pair_v02()
    arm = pair.arms[0]
    projection = arm.signal_projection
    if field_name == "union_factors":
        forged = np.frombuffer(np.array([1.0, 1.0, 1.0], dtype=np.float64).tobytes())
        object.__setattr__(projection, "union_factors", forged)
    elif field_name == "active_factors":
        forged = np.frombuffer(np.array([0.0, 0.0], dtype=np.float64).tobytes())
        object.__setattr__(projection, "active_factors", forged)
    else:
        object.__setattr__(
            projection,
            "signal_grant_by_action",
            MappingProxyType(
                {
                    "SHARED_BRANCH_SERVICE": 0.0,
                    "PRIMARY_EXIT_SERVICE": 0.0,
                }
            ),
        )

    with pytest.raises(MCoreMatchedUnionValidationError, match="derived active/dormant"):
        audit_nominal_movement_graph_v02(arm)
    with pytest.raises(MCoreMatchedUnionValidationError, match="derived active/dormant"):
        audit_effective_movement_graph_v02(
            arm,
            signal_grant_by_action=PROBE_GRANTS,
            event_factor_by_movement=_event_factors(),
        )


def test_independent_pair_validator_rejects_boundary_or_lane_forgery() -> None:
    pair = build_m_core_matched_union_pair_v02()
    forged_arm = replace(
        pair.arms[0],
        lane_count_by_link=MappingProxyType(
            {
                "SOURCE": 1,
                "TRUNK": 1,
                "FEEDBACK_RETURN": 2,
                "MATCHED_BYPASS": 1,
                "PRIMARY_EXIT": 1,
            }
        ),
    )
    forged_pair = replace(pair, arms=(forged_arm, pair.arms[1]))

    with pytest.raises(MCoreMatchedUnionValidationError, match="lane-count identity"):
        validate_m_core_matched_union_pair_v02(forged_pair)


@pytest.mark.parametrize(
    ("node_index", "forged_mode"),
    [(0, "partial"), (1, "full"), (1, "EVIL")],
)
def test_independent_pair_validator_rejects_forged_fifo_mode(
    node_index: int,
    forged_mode: str,
) -> None:
    pair = build_m_core_matched_union_pair_v02()
    object.__setattr__(pair.arms[0].network.junctions[node_index], "fifo_mode", forged_mode)

    with pytest.raises(MCoreMatchedUnionValidationError, match="FIFO modes"):
        validate_m_core_matched_union_pair_v02(pair)


def test_validator_rejects_derived_projection_tamper_without_repairing_it() -> None:
    pair = build_m_core_matched_union_pair_v02()
    forged = np.frombuffer(np.array([1.0, 1.0, 1.0], dtype=np.float64).tobytes(), dtype=np.float64)
    object.__setattr__(pair.arms[0].signal_projection, "union_factors", forged)

    with pytest.raises(MCoreMatchedUnionValidationError, match="derived active/dormant"):
        validate_m_core_matched_union_pair_v02(pair)
    np.testing.assert_array_equal(pair.arms[0].signal_projection.union_factors, [1.0, 1.0, 1.0])


def test_validator_rejects_projection_with_readonly_view_of_writable_base() -> None:
    pair = build_m_core_matched_union_pair_v02()
    writable_base = np.array([0.0, 1.0, 1.0], dtype=np.float64)
    forged_view = writable_base.view()
    forged_view.setflags(write=False)
    object.__setattr__(pair.arms[0].signal_projection, "union_factors", forged_view)

    with pytest.raises(MCoreMatchedUnionValidationError, match="immutable float64 vector"):
        validate_m_core_matched_union_pair_v02(pair)


def test_validator_rejects_mutable_partial_fifo_restriction_evidence() -> None:
    pair = build_m_core_matched_union_pair_v02()
    arm = pair.arms[0]
    original_node = arm.network.junctions[1]
    forged_node = object.__new__(type(original_node))
    for field_name in original_node.__dataclass_fields__:
        object.__setattr__(forged_node, field_name, getattr(original_node, field_name))
    writable = np.array(original_node.mutual_restriction_intervals, dtype=np.float64, copy=True)
    object.__setattr__(forged_node, "mutual_restriction_intervals", writable)
    forged_network = object.__new__(type(arm.network))
    for field_name in arm.network.__dataclass_fields__:
        object.__setattr__(forged_network, field_name, getattr(arm.network, field_name))
    object.__setattr__(
        forged_network,
        "junctions",
        (arm.network.junctions[0], forged_node),
    )
    forged_arm = replace(arm, network=forged_network)
    forged_pair = replace(pair, arms=(forged_arm, pair.arms[1]))

    with pytest.raises(MCoreMatchedUnionValidationError, match="restriction tensor"):
        validate_m_core_matched_union_pair_v02(forged_pair)


def test_validator_binds_endpoint_projection_to_arm_projections() -> None:
    pair = build_m_core_matched_union_pair_v02()
    alternate = project_matched_off_on_signal_grants(
        pair.signal_identity,
        off_turning_ratios=(0.0, 0.5, 0.5),
        off_nominal_capacities=(0.0, 0.25, 0.25),
        on_turning_ratios=(0.5, 0.0, 0.5),
        on_nominal_capacities=(0.25, 0.0, 0.25),
        signal_grant_by_action={
            "SHARED_BRANCH_SERVICE": 0.25,
            "PRIMARY_EXIT_SERVICE": 0.75,
        },
    )
    forged_pair = replace(pair, endpoint_projection=alternate)

    with pytest.raises(MCoreMatchedUnionValidationError, match="independent rebuild"):
        validate_m_core_matched_union_pair_v02(forged_pair)


class _HostileFundamentalDiagram(TriangularFundamentalDiagram):
    def demand(self, density: object) -> object:
        return np.zeros_like(density, dtype=np.float64)


def test_validator_rejects_nested_network_runtime_subclasses() -> None:
    pair = build_m_core_matched_union_pair_v02()
    arm = pair.arms[0]
    original = arm.network.links[0]
    hostile_fd = _HostileFundamentalDiagram(
        original.fd.free_flow_speed,
        original.fd.congestion_wave_speed,
        original.fd.jam_density,
    )
    hostile_link = NetworkLink(
        link_id=original.link_id,
        fd=hostile_fd,
        length=original.length,
        n_cells=original.n_cells,
        upstream_node=original.upstream_node,
        downstream_node=original.downstream_node,
    )
    hostile_network = SynchronousNetworkCTM(
        links=(hostile_link, *arm.network.links[1:]),
        junctions=arm.network.junctions,
        dt=arm.network.dt,
        source_demands=arm.network.source_demands,
        sink_supplies=arm.network.sink_supplies,
        mass_balance_tolerance=arm.network.mass_balance_tolerance,
        require_acyclic=arm.network.require_acyclic,
    )
    forged_arm = replace(arm, network=hostile_network)
    forged_pair = replace(pair, arms=(forged_arm, pair.arms[1]))

    with pytest.raises(MCoreMatchedUnionValidationError, match="runtime types must be exact"):
        validate_m_core_matched_union_pair_v02(forged_pair)


def test_validation_result_cannot_be_relabelled_as_execution_authority() -> None:
    validation = validate_m_core_matched_union_pair_v02(build_m_core_matched_union_pair_v02())

    with pytest.raises(ValueError, match="execution_authorized"):
        replace(validation, execution_authorized=True)
    with pytest.raises(ValueError, match="fixed_union_identity_verified"):
        replace(validation, fixed_union_identity_verified=False)


def test_pair_builder_rejects_unknown_or_non_string_grid_identity() -> None:
    with pytest.raises(MCoreMatchedUnionValidationError, match="unknown"):
        build_m_core_matched_union_pair_v02(solver_grid_id="G9")
    with pytest.raises(TypeError, match="exact built-in string"):
        build_m_core_matched_union_pair_v02(solver_grid_id=True)  # type: ignore[arg-type]


def test_no_public_builder_or_validator_runs_a_network_step() -> None:
    pair = build_m_core_matched_union_pair_v02()

    assert not hasattr(pair, "network_result")
    assert not hasattr(pair, "link_densities")
    assert all(not hasattr(arm, "result") for arm in pair.arms)
    assert validate_m_core_matched_union_pair_v02(pair).execution_authorized is False
    for arm in pair.arms:
        zero = {
            link.link_id: np.zeros(link.n_cells, dtype=np.float64) for link in arm.network.links
        }
        with pytest.raises(MCoreMatchedUnionExecutionHeld, match="not executable"):
            arm.network.step(zero, time=0.0)
