from __future__ import annotations

import copy
import inspect
from dataclasses import replace

import numpy as np
import pytest

import cascade_pinn.physics.integrated_signal_network as integrated_module
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.integrated_signal_network import (
    IntegratedSignalNetworkResult,
    NetworkSignalPlan,
    run_integrated_signal_network,
)
from cascade_pinn.physics.network import (
    NetworkJunction,
    NetworkLink,
    SynchronousNetworkCTM,
)
from cascade_pinn.physics.signals import (
    SignalConfiguration,
    SignalMovement,
    SignalPhase,
)


def _unchecked_dataclass_copy(instance: object, **changes: object) -> object:
    clone = object.__new__(type(instance))
    for name in instance.__dataclass_fields__:  # type: ignore[attr-defined]
        object.__setattr__(
            clone,
            name,
            changes[name] if name in changes else getattr(instance, name),
        )
    return clone


def _fd() -> TriangularFundamentalDiagram:
    return TriangularFundamentalDiagram(1.0, 1.0, 200.0)


def _link(link_id: str, upstream: str | None, downstream: str | None) -> NetworkLink:
    return NetworkLink(link_id, _fd(), 1.0, 4, upstream, downstream)


def _exclusive_intervals(incoming_count: int) -> np.ndarray:
    intervals = np.zeros((incoming_count, 2, 2, 2), dtype=np.float64)
    intervals[:, 0, 0] = (0.0, 1.0)
    intervals[:, 1, 1] = (0.0, 1.0)
    return intervals


def _cycle_network() -> SynchronousNetworkCTM:
    links = (
        _link("source", None, "a"),
        _link("ab", "a", "b"),
        _link("ba", "b", "a"),
        _link("sink", "b", None),
    )
    return SynchronousNetworkCTM(
        links=links,
        junctions=(
            NetworkJunction(
                node_id="a",
                node_type="priority_merge",
                incoming_links=("source", "ba"),
                outgoing_links=("ab",),
                priorities=(1.0, 1.0),
            ),
            NetworkJunction(
                node_id="b",
                node_type="mutual_restriction_partial_fifo",
                incoming_links=("ab",),
                outgoing_links=("ba", "sink"),
                turning_ratios=((0.25, 0.75),),
                priorities=(1.0,),
                mutual_restriction_intervals=_exclusive_intervals(1),
            ),
        ),
        dt=0.1,
        source_demands={"source": 0.0},
        sink_supplies={"sink": 100.0},
    )


def _cycle_plan(*, steps: int = 6) -> NetworkSignalPlan:
    back = SignalMovement("ab", "ba")
    sink = SignalMovement("ab", "sink")
    # Deliberately reverse the network row-major order.  Identity, not
    # position, must bind the schedule to the node factor vector.
    configuration = SignalConfiguration(
        movements=(sink, back),
        phases=(
            SignalPhase("back", (back,)),
            SignalPhase("sink", (sink,)),
        ),
        conflicts=((back, sink),),
        dt=0.1,
        minimum_green=0.2,
        yellow=0.1,
        all_red=0.1,
        yellow_factor=0.0,
    )
    requests = (None, None, "sink", None, None, None)[:steps]
    incident = tuple({back: 0.8, sink: 0.5} for _ in requests)
    return NetworkSignalPlan("b", configuration, "back", requests, incident)


def _cycle_state() -> dict[str, np.ndarray]:
    return {
        "source": np.zeros(4),
        "ab": np.full(4, 100.0),
        "ba": np.zeros(4),
        "sink": np.zeros(4),
    }


def _zero_factor_cycle_result(
    *,
    jam_source: bool = False,
) -> IntegratedSignalNetworkResult:
    seed = _cycle_plan(steps=1)
    zero_row = {movement: 0.0 for movement in seed.configuration.movements}
    plan = NetworkSignalPlan(
        seed.node_id,
        seed.configuration,
        seed.initial_phase_id,
        (None,),
        (zero_row,),
    )
    state = {link_id: np.zeros(4) for link_id in _cycle_state()}
    if jam_source:
        state["source"] = np.full(4, _fd().jam_density)
    return run_integrated_signal_network(_cycle_network(), state, (plan,))


def _mxn_network(
    ratios: tuple[tuple[float, float], tuple[float, float]] = (
        (0.5, 0.5),
        (0.5, 0.5),
    ),
) -> SynchronousNetworkCTM:
    links = (
        _link("i0", None, "x"),
        _link("i1", None, "x"),
        _link("o0", "x", None),
        _link("o1", "x", None),
    )
    node = NetworkJunction(
        node_id="x",
        node_type="mutual_restriction_partial_fifo",
        incoming_links=("i0", "i1"),
        outgoing_links=("o0", "o1"),
        turning_ratios=ratios,
        priorities=(1.0, 1.0),
        mutual_restriction_intervals=_exclusive_intervals(2),
    )
    return SynchronousNetworkCTM(
        links,
        (node,),
        0.1,
        {"i0": 0.0, "i1": 0.0},
        {"o0": 100.0, "o1": 100.0},
    )


def _configuration(
    movements: tuple[SignalMovement, ...],
    phases: tuple[SignalPhase, ...] | None = None,
    conflicts: tuple[tuple[SignalMovement, SignalMovement], ...] = (),
) -> SignalConfiguration:
    return SignalConfiguration(
        movements=movements,
        phases=phases or (SignalPhase("all", movements),),
        conflicts=conflicts,
        dt=0.1,
        minimum_green=0.1,
        yellow=0.1,
        all_red=0.1,
    )


def _one_step_plan(
    configuration: SignalConfiguration,
    row: dict[SignalMovement, float] | None = None,
    *,
    node_id: str = "x",
) -> NetworkSignalPlan:
    incident = row or {
        movement: 1.0 for movement in configuration.movements
    }
    return NetworkSignalPlan(
        node_id,
        configuration,
        configuration.phases[0].phase_id,
        (None,),
        (incident,),
    )


def _mxn_state() -> dict[str, np.ndarray]:
    return {
        "i0": np.full(4, 100.0),
        "i1": np.full(4, 100.0),
        "o0": np.zeros(4),
        "o1": np.zeros(4),
    }


def test_partial_fifo_signal_incident_and_cycle_run_are_identity_bound() -> None:
    plan = _cycle_plan()
    result = run_integrated_signal_network(
        _cycle_network(),
        _cycle_state(),
        (plan,),
    )

    assert result.movement_order_by_node["b"] == (
        SignalMovement("ab", "ba"),
        SignalMovement("ab", "sink"),
    )
    assert result.positive_movement_order_by_node["b"] == (
        SignalMovement("ab", "sink"),
        SignalMovement("ab", "ba"),
    )
    np.testing.assert_array_equal(result.signal_factor_by_step["b"][0], [1.0, 0.0])
    np.testing.assert_array_equal(result.incident_factor_by_step["b"][0], [0.8, 0.5])
    np.testing.assert_array_equal(result.effective_factor_by_step["b"][0], [0.8, 0.0])
    np.testing.assert_array_equal(result.effective_factor_by_step["b"][4], [0.0, 0.5])
    for step, node_flows in enumerate(result.network_result.node_flow_history):
        np.testing.assert_array_equal(
            node_flows["b"].movement_capacity_factors,
            result.effective_factor_by_step["b"][step],
        )
    assert result.network_binding_verified is True
    assert result.network_result.link_endpoints["ba"] == ("b", "a")
    assert result.network_result.ledger.relative_balance_error <= 1.0e-12
    assert result.effective_factor_by_step["b"].flags.writeable is False


def test_two_planned_nodes_share_one_inferred_integer_step_horizon() -> None:
    links = tuple(
        _link(link_id, upstream, downstream)
        for link_id, upstream, downstream in (
            ("x_in", None, "x"),
            ("x_o0", "x", None),
            ("x_o1", "x", None),
            ("y_in", None, "y"),
            ("y_o0", "y", None),
            ("y_o1", "y", None),
        )
    )
    nodes = tuple(
        NetworkJunction(
            node_id=node_id,
            node_type="mutual_restriction_partial_fifo",
            incoming_links=(f"{node_id}_in",),
            outgoing_links=(f"{node_id}_o0", f"{node_id}_o1"),
            turning_ratios=((0.5, 0.5),),
            priorities=(1.0,),
            mutual_restriction_intervals=_exclusive_intervals(1),
        )
        for node_id in ("x", "y")
    )
    network = SynchronousNetworkCTM(
        links,
        nodes,
        0.1,
        {"x_in": 0.0, "y_in": 0.0},
        {"x_o0": 100.0, "x_o1": 100.0, "y_o0": 100.0, "y_o1": 100.0},
    )
    plans = []
    for node_id, first_factor in (("x", 0.8), ("y", 0.6)):
        movements = (
            SignalMovement(f"{node_id}_in", f"{node_id}_o0"),
            SignalMovement(f"{node_id}_in", f"{node_id}_o1"),
        )
        configuration = _configuration(movements)
        row = {movements[0]: first_factor, movements[1]: 1.0}
        plans.append(
            NetworkSignalPlan(
                node_id,
                configuration,
                "all",
                (None, None),
                (row, row),
            )
        )
    state = {
        link.link_id: np.full(4, 100.0)
        if link.upstream_node is None
        else np.zeros(4)
        for link in links
    }
    result = run_integrated_signal_network(network, state, tuple(plans))
    assert set(result.signal_step_history) == {"x", "y"}
    assert result.network_result.times.shape == (3,)
    np.testing.assert_array_equal(result.effective_factor_by_step["x"][:, 0], [0.8, 0.8])
    np.testing.assert_array_equal(result.effective_factor_by_step["y"][:, 0], [0.6, 0.6])


def test_incident_rows_require_complete_identity_keys() -> None:
    plan = _cycle_plan(steps=1)
    one_movement = plan.configuration.movements[0]
    with pytest.raises(ValueError, match="keys must exactly match"):
        NetworkSignalPlan(
            "b",
            plan.configuration,
            "back",
            (None,),
            ({one_movement: 1.0},),
        )


@pytest.mark.parametrize(
    "movements",
    [
        (
            SignalMovement("i0", "o0"),
            SignalMovement("i0", "o1"),
            SignalMovement("i1", "o0"),
        ),
        (
            SignalMovement("i0", "o0"),
            SignalMovement("i0", "o1"),
            SignalMovement("i1", "o0"),
            SignalMovement("i1", "elsewhere"),
        ),
    ],
)
def test_missing_or_wrong_node_movement_is_rejected(
    movements: tuple[SignalMovement, ...],
) -> None:
    plan = _one_step_plan(_configuration(movements))
    with pytest.raises(ValueError, match="bijection"):
        run_integrated_signal_network(_mxn_network(), _mxn_state(), (plan,))


def test_zero_beta_slot_cannot_masquerade_as_a_signal_movement() -> None:
    network = _mxn_network(((1.0, 0.0), (0.0, 1.0)))
    movements = (
        SignalMovement("i0", "o0"),
        SignalMovement("i1", "o1"),
        SignalMovement("i0", "o1"),  # beta == 0, hence no signal identity
    )
    with pytest.raises(ValueError, match="positive turning-ratio support"):
        run_integrated_signal_network(
            network,
            _mxn_state(),
            (_one_step_plan(_configuration(movements)),),
        )


def test_zero_beta_feedback_link_cannot_masquerade_as_a_cycle_movement() -> None:
    network = _cycle_network()
    nodes = tuple(
        replace(node, turning_ratios=((0.0, 1.0),))
        if node.node_id == "b"
        else node
        for node in network.junctions
    )
    zero_feedback = replace(network, junctions=nodes)
    with pytest.raises(ValueError, match="positive turning-ratio support"):
        run_integrated_signal_network(
            zero_feedback,
            _cycle_state(),
            (_cycle_plan(steps=1),),
        )


def test_all_zero_output_column_is_rejected_without_a_broadcast_identity() -> None:
    network = _mxn_network(((1.0, 0.0), (1.0, 0.0)))
    movements = (SignalMovement("i0", "o0"), SignalMovement("i1", "o0"))
    plan = _one_step_plan(_configuration(movements))
    with pytest.raises(ValueError, match="all-zero turning-ratio output column"):
        run_integrated_signal_network(network, _mxn_state(), (plan,))


def test_shared_output_requires_signal_and_incident_column_constancy() -> None:
    movements = tuple(
        SignalMovement(incoming, outgoing)
        for incoming in ("i0", "i1")
        for outgoing in ("o0", "o1")
    )
    signal_inconsistent = _configuration(
        movements,
        phases=(
            SignalPhase("all", movements),
            # This phase is never requested in the one-step plan.  Static
            # membership validation must still reject its incompatible output
            # signature rather than accepting an accidental finite schedule.
            SignalPhase("unused_split", (movements[0], movements[1])),
        ),
    )
    with pytest.raises(ValueError, match="static phase-membership signatures"):
        run_integrated_signal_network(
            _mxn_network(),
            _mxn_state(),
            (_one_step_plan(signal_inconsistent),),
        )

    all_green = _configuration(movements)
    incident = {movement: 1.0 for movement in movements}
    incident[movements[2]] = 0.5
    with pytest.raises(ValueError, match="incident factors.*column-constant"):
        run_integrated_signal_network(
            _mxn_network(),
            _mxn_state(),
            (_one_step_plan(all_green, incident),),
        )


def test_conflicting_positive_movements_cannot_share_an_output_factor() -> None:
    movements = tuple(
        SignalMovement(incoming, outgoing)
        for incoming in ("i0", "i1")
        for outgoing in ("o0", "o1")
    )
    configuration = _configuration(
        movements,
        phases=(
            SignalPhase("a", (movements[0], movements[1], movements[3])),
            SignalPhase("b", (movements[2], movements[1], movements[3])),
        ),
        conflicts=((movements[0], movements[2]),),
    )
    with pytest.raises(ValueError, match="contains conflicting positive movements"):
        run_integrated_signal_network(
            _mxn_network(),
            _mxn_state(),
            (_one_step_plan(configuration),),
        )


def test_frozen_factor_lookup_rejects_off_grid_and_out_of_plan_times() -> None:
    result = run_integrated_signal_network(
        _cycle_network(),
        _cycle_state(),
        (_cycle_plan(),),
    )
    node = {item.node_id: item for item in result.bound_network.junctions}["b"]
    last_start = float(result.network_result.times[-2])
    np.testing.assert_array_equal(
        node.factors_at(last_start),
        result.effective_factor_by_step["b"][-1],
    )
    with pytest.raises(ValueError, match="step grid"):
        node.factors_at(last_start - 0.05)
    with pytest.raises(ValueError, match="outside the frozen plan"):
        node.factors_at(float(result.network_result.times[-1]))


def test_result_rejects_tampered_factor_binding() -> None:
    result = run_integrated_signal_network(
        _cycle_network(),
        _cycle_state(),
        (_cycle_plan(),),
    )
    changed = dict(result.effective_factor_by_step)
    table = changed["b"].copy()
    table[0, 0] = 0.7
    changed["b"] = table
    with pytest.raises(ValueError, match="effective factor table"):
        replace(result, effective_factor_by_step=changed)


def test_result_revalidates_forged_nested_signal_and_network_records() -> None:
    result = run_integrated_signal_network(
        _cycle_network(),
        _cycle_state(),
        (_cycle_plan(),),
    )
    history = dict(result.signal_step_history)
    forged_factors = history["b"][0].movement_factors.copy()
    forged_factors[:] = 0.0
    forged_step = _unchecked_dataclass_copy(
        history["b"][0],
        movement_factors=forged_factors,
    )
    history["b"] = (forged_step, *history["b"][1:])  # type: ignore[assignment]
    with pytest.raises(ValueError, match="witnessed legal transition"):
        replace(result, signal_step_history=history)

    forged_times = result.network_result.times.copy()
    forged_times[1] += 0.01
    forged_network_result = _unchecked_dataclass_copy(
        result.network_result,
        times=forged_times,
    )
    with pytest.raises(ValueError):
        replace(result, network_result=forged_network_result)


def test_safe_api_has_no_raw_factor_argument_and_rejects_hidden_base_factor() -> None:
    assert "factor" not in inspect.signature(run_integrated_signal_network).parameters
    network = _cycle_network()
    nodes = tuple(
        replace(node, movement_capacity_factors=(0.9, 1.0))
        if node.node_id == "b"
        else node
        for node in network.junctions
    )
    altered = replace(network, junctions=nodes)
    with pytest.raises(ValueError, match="non-identity raw factor"):
        run_integrated_signal_network(altered, _cycle_state(), (_cycle_plan(),))


class _EvilStr(str):
    pass


class _EvilDict(dict):
    pass


def test_plan_rejects_string_subclasses_for_node_and_request_ids() -> None:
    plan = _cycle_plan(steps=1)
    with pytest.raises(TypeError, match="node_id must be an exact string"):
        NetworkSignalPlan(
            _EvilStr("b"),
            plan.configuration,
            "back",
            plan.request_by_step,
            plan.incident_factor_by_step,
        )
    with pytest.raises(TypeError, match="initial_phase_id must be an exact string"):
        NetworkSignalPlan(
            "b",
            plan.configuration,
            _EvilStr("back"),
            plan.request_by_step,
            plan.incident_factor_by_step,
        )
    with pytest.raises(TypeError, match=r"request_by_step\[0\] must be an exact string"):
        NetworkSignalPlan(
            "b",
            plan.configuration,
            "back",
            (_EvilStr("sink"),),
            plan.incident_factor_by_step,
        )


def test_network_and_signal_step_sizes_must_match_exactly() -> None:
    plan = _cycle_plan()
    configuration = replace(
        plan.configuration,
        dt=0.2,
        minimum_green=0.2,
        yellow=0.2,
        all_red=0.2,
    )
    changed = NetworkSignalPlan(
        "b",
        configuration,
        "back",
        plan.request_by_step,
        plan.incident_factor_by_step,
    )
    with pytest.raises(ValueError, match="dt.*must match exactly"):
        run_integrated_signal_network(_cycle_network(), _cycle_state(), (changed,))

def test_integrated_integer_grid_remains_exact_beyond_one_thousand_steps() -> None:
    seed = _cycle_plan(steps=1)
    steps = 1001
    plan = NetworkSignalPlan(
        seed.node_id,
        seed.configuration,
        seed.initial_phase_id,
        (None,) * steps,
        (seed.incident_factor_by_step[0],) * steps,
    )
    result = run_integrated_signal_network(
        _cycle_network(),
        {link_id: np.zeros(4) for link_id in _cycle_state()},
        (plan,),
    )

    assert result.network_result.times.shape == (steps + 1,)
    node = {item.node_id: item for item in result.bound_network.junctions}["b"]
    for step in (24, 45, 900, 1000):
        time = float(result.network_result.times[step])
        np.testing.assert_array_equal(
            node.factors_at(time),
            result.effective_factor_by_step["b"][step],
        )
    with pytest.raises(ValueError, match="exact frozen step grid"):
        node.factors_at(float(result.network_result.times[24]) + 0.05)


@pytest.mark.parametrize("mutation", ["fundamental_diagram", "turning_ratio"])
def test_result_binds_exact_static_road_network_replay_spec(mutation: str) -> None:
    result = run_integrated_signal_network(
        _cycle_network(),
        _cycle_state(),
        (_cycle_plan(),),
    )
    if mutation == "fundamental_diagram":
        changed_link = replace(
            result.bound_network.links[1],
            fd=TriangularFundamentalDiagram(0.9, 1.0, 200.0),
        )
        links = (
            result.bound_network.links[0],
            changed_link,
            *result.bound_network.links[2:],
        )
        changed_network = replace(result.bound_network, links=links)
    else:
        changed_nodes = tuple(
            replace(node, turning_ratios=((0.0, 1.0),))
            if node.node_id == "b"
            else node
            for node in result.bound_network.junctions
        )
        changed_network = replace(result.bound_network, junctions=changed_nodes)

    with pytest.raises(ValueError, match="replay spec.*static physics"):
        replace(result, bound_network=changed_network)


def test_result_binds_frozen_node_and_external_boundary_profiles() -> None:
    result = run_integrated_signal_network(
        _cycle_network(),
        _cycle_state(),
        (_cycle_plan(),),
    )
    changed_nodes = tuple(
        replace(node, movement_capacity_factors=(1.0, 1.0))
        if node.node_id == "b"
        else node
        for node in result.bound_network.junctions
    )
    with pytest.raises(TypeError, match="node factor profiles must be exactly frozen"):
        replace(
            result,
            bound_network=replace(result.bound_network, junctions=changed_nodes),
        )

    with pytest.raises(TypeError, match="source demand profiles must be exactly frozen"):
        replace(
            result,
            bound_network=replace(
                result.bound_network,
                source_demands={"source": 0.0},
            ),
        )


def test_external_profiles_are_materialized_once_before_network_execution() -> None:
    calls = {"source": 0, "sink": 0}

    def source(time: float) -> float:
        calls["source"] += 1
        return 0.1 + 0.01 * time

    def sink(time: float) -> float:
        calls["sink"] += 1
        return 100.0 - 0.01 * time

    network = replace(
        _cycle_network(),
        source_demands={"source": source},
        sink_supplies={"sink": sink},
    )
    plan = _cycle_plan()
    result = run_integrated_signal_network(network, _cycle_state(), (plan,))

    assert calls == {"source": plan.steps, "sink": plan.steps}
    np.testing.assert_array_equal(
        result.network_result.source_demand_history["source"],
        0.1 + 0.01 * result.network_result.times[:-1],
    )
    np.testing.assert_array_equal(
        result.network_result.sink_supply_history["sink"],
        100.0 - 0.01 * result.network_result.times[:-1],
    )


def test_plan_recursively_rejects_forged_nested_movement_identifiers() -> None:
    seed = _cycle_plan(steps=1)
    forged = object.__new__(SignalMovement)
    object.__setattr__(forged, "incoming_link_id", _EvilStr("ab"))
    object.__setattr__(forged, "outgoing_link_id", "ba")
    forged_configuration = _unchecked_dataclass_copy(
        seed.configuration,
        movements=(seed.configuration.movements[0], forged),
    )

    with pytest.raises(TypeError, match="incoming_link_id must be a string"):
        NetworkSignalPlan(
            seed.node_id,
            forged_configuration,  # type: ignore[arg-type]
            seed.initial_phase_id,
            seed.request_by_step,
            seed.incident_factor_by_step,
        )


def test_integrated_boundaries_reject_subclass_dispatch_and_mapping_subclasses() -> None:
    class PlanSubclass(NetworkSignalPlan):
        pass

    class ConfigurationSubclass(SignalConfiguration):
        pass

    seed = _cycle_plan(steps=1)
    plan_subclass = PlanSubclass(
        seed.node_id,
        seed.configuration,
        seed.initial_phase_id,
        seed.request_by_step,
        seed.incident_factor_by_step,
    )
    with pytest.raises(TypeError, match="only exact NetworkSignalPlan"):
        run_integrated_signal_network(
            _cycle_network(),
            _cycle_state(),
            (plan_subclass,),
        )

    configuration_subclass = ConfigurationSubclass(
        seed.configuration.movements,
        seed.configuration.phases,
        seed.configuration.conflicts,
        seed.configuration.dt,
        seed.configuration.minimum_green,
        seed.configuration.yellow,
        seed.configuration.all_red,
        seed.configuration.yellow_factor,
    )
    with pytest.raises(TypeError, match="exact SignalConfiguration"):
        NetworkSignalPlan(
            seed.node_id,
            configuration_subclass,
            seed.initial_phase_id,
            seed.request_by_step,
            seed.incident_factor_by_step,
        )

    result = run_integrated_signal_network(
        _cycle_network(),
        _cycle_state(),
        (seed,),
    )
    valid_step = result.signal_step_history["b"][0]

    class StepSubclass(type(valid_step)):
        pass

    step_subclass = object.__new__(StepSubclass)
    for name in valid_step.__dataclass_fields__:
        object.__setattr__(step_subclass, name, getattr(valid_step, name))
    changed_history = dict(result.signal_step_history)
    changed_history["b"] = (step_subclass,)
    with pytest.raises(TypeError, match="invalid history"):
        replace(result, signal_step_history=changed_history)

    with pytest.raises(TypeError, match="exact dict or mappingproxy"):
        replace(result, signal_step_history=_EvilDict(result.signal_step_history))


def test_integrated_result_witness_is_instance_bound_and_copy_stable() -> None:
    result = _zero_factor_cycle_result()
    other_result = _zero_factor_cycle_result()

    assert result._construction_witness is not other_result._construction_witness
    IntegratedSignalNetworkResult.__post_init__(result)
    assert copy.copy(result) is result
    assert copy.deepcopy(result) is result
    with pytest.raises(ValueError, match="provenance witness.*owned"):
        replace(result)


def test_failed_integrated_construction_consumes_its_fresh_witness() -> None:
    result = _zero_factor_cycle_result()
    constructor_fields = {
        name: getattr(result, name)
        for name, definition in result.__dataclass_fields__.items()
        if definition.init and name != "_construction_witness"
    }
    changed_effective = {
        node_id: values.copy()
        for node_id, values in result.effective_factor_by_step.items()
    }
    changed_effective["b"][0, 0] = 0.123
    witness = integrated_module._issue_result_construction_witness()
    changed_fields = dict(constructor_fields)
    changed_fields["effective_factor_by_step"] = changed_effective

    with pytest.raises(ValueError, match="effective factor table"):
        IntegratedSignalNetworkResult(
            **changed_fields,
            _construction_witness=witness,
        )
    with pytest.raises(ValueError, match="provenance witness.*owned"):
        IntegratedSignalNetworkResult(
            **constructor_fields,
            _construction_witness=witness,
        )


def test_integrated_result_rejects_subclass_with_reused_witness() -> None:
    result = _zero_factor_cycle_result()

    class ResultSubclass(IntegratedSignalNetworkResult):
        pass

    constructor_fields = {
        name: getattr(result, name)
        for name, definition in result.__dataclass_fields__.items()
        if definition.init and name != "_construction_witness"
    }
    with pytest.raises(TypeError, match="exact IntegratedSignalNetworkResult"):
        ResultSubclass(
            **constructor_fields,
            _construction_witness=result._construction_witness,
        )


def test_integrated_result_rejects_coordinated_fd_replacement() -> None:
    result = _zero_factor_cycle_result()
    links = list(result.bound_network.links)
    # This physically distinct FD has the same exact capacity as the original,
    # so the all-zero trajectory cannot distinguish it numerically.
    links[1] = replace(
        links[1],
        fd=TriangularFundamentalDiagram(2.0, 2.0, 100.0),
    )
    changed_network = replace(result.bound_network, links=tuple(links))
    changed_network_result = replace(
        result.network_result,
        network_spec=changed_network.replay_spec,
    )

    with pytest.raises(ValueError, match="provenance witness.*owned"):
        replace(
            result,
            bound_network=changed_network,
            network_result=changed_network_result,
        )


def test_integrated_result_rejects_coordinated_beta_replacement() -> None:
    result = _zero_factor_cycle_result()
    changed_nodes = tuple(
        replace(node, turning_ratios=((0.5, 0.5),))
        if node.node_id == "b"
        else node
        for node in result.bound_network.junctions
    )
    changed_network = replace(result.bound_network, junctions=changed_nodes)
    changed_history = []
    for records in result.network_result.node_flow_history:
        changed_records = dict(records)
        changed_records["b"] = replace(
            changed_records["b"],
            turning_ratios=np.array([[0.5, 0.5]]),
        )
        changed_history.append(changed_records)
    changed_network_result = replace(
        result.network_result,
        network_spec=changed_network.replay_spec,
        node_flow_history=tuple(changed_history),
    )

    with pytest.raises(ValueError, match="provenance witness.*owned"):
        replace(
            result,
            bound_network=changed_network,
            network_result=changed_network_result,
        )


def test_integrated_result_rejects_coordinated_unplanned_factor_replacement() -> None:
    result = _zero_factor_cycle_result()
    node_a = next(
        node for node in result.bound_network.junctions if node.node_id == "a"
    )
    changed_node_a = replace(
        node_a,
        movement_capacity_factors=(
            replace(node_a.movement_capacity_factors[0], values=(0.5,)),
            node_a.movement_capacity_factors[1],
        ),
    )
    changed_network = replace(
        result.bound_network,
        junctions=tuple(
            changed_node_a if node.node_id == "a" else node
            for node in result.bound_network.junctions
        ),
    )
    changed_history = []
    for records in result.network_result.node_flow_history:
        changed_records = dict(records)
        changed_records["a"] = replace(
            changed_records["a"],
            movement_capacity_factors=np.array([0.5, 1.0]),
        )
        changed_history.append(changed_records)
    changed_network_result = replace(
        result.network_result,
        node_flow_history=tuple(changed_history),
    )

    with pytest.raises(ValueError, match="provenance witness.*owned"):
        replace(
            result,
            bound_network=changed_network,
            network_result=changed_network_result,
        )


def test_integrated_result_rejects_coordinated_source_replacement() -> None:
    result = _zero_factor_cycle_result(jam_source=True)
    source_profile = result.bound_network.source_demands["source"]
    changed_network = replace(
        result.bound_network,
        source_demands={"source": replace(source_profile, values=(50.0,))},
    )
    changed_network_result = replace(
        result.network_result,
        source_demand_history={"source": np.array([50.0])},
    )
    np.testing.assert_array_equal(
        changed_network_result.source_inflows["source"],
        [0.0],
    )

    with pytest.raises(ValueError, match="provenance witness.*owned"):
        replace(
            result,
            bound_network=changed_network,
            network_result=changed_network_result,
        )


def test_integrated_result_rejects_coordinated_sink_replacement() -> None:
    result = _zero_factor_cycle_result()
    sink_profile = result.bound_network.sink_supplies["sink"]
    changed_network = replace(
        result.bound_network,
        sink_supplies={"sink": replace(sink_profile, values=(0.0,))},
    )
    changed_network_result = replace(
        result.network_result,
        sink_supply_history={"sink": np.array([0.0])},
    )
    np.testing.assert_array_equal(
        changed_network_result.sink_outflows["sink"],
        [0.0],
    )

    with pytest.raises(ValueError, match="provenance witness.*owned"):
        replace(
            result,
            bound_network=changed_network,
            network_result=changed_network_result,
        )
