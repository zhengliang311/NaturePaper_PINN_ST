"""Safe, identity-bound integration of signal schedules and a network CTM.

This is a software-validation adapter.  It binds topology-valued signal
movements to one ``mutual_restriction_partial_fifo`` junction, composes a
frozen incident schedule with the guarded signal state machine, and runs the
network on the same integer step grid.  It does not attach physical time
units, calibrate a city, establish causality, or provide a controller API.

Only movements with a strictly positive turning ratio have signal identity.
The signal configuration must cover that support exactly.  A zero-turning-
ratio matrix slot is never accepted as a signal movement; its executable
factor is merely broadcast from the same output column because the current
partial-FIFO node adapter exposes output-supply rather than per-movement caps.
An all-zero output column is rejected because no identity-bearing movement can
authorize such a broadcast.
"""

from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Mapping

import numpy as np
from numpy.typing import NDArray

from .network import (
    DAGNetworkCTM,
    NetworkJunction,
    NetworkJunctionReplaySpec,
    NetworkLink,
    NetworkReplaySpec,
    NetworkSimulationResult,
    SynchronousNetworkCTM,
)
from .signals import (
    SignalConfiguration,
    SignalMovement,
    SignalPhase,
    SignalStepResult,
)


def _create_result_construction_guard():
    """Create instance-bound, process-local internal-adapter witnesses.

    This guards ordinary API misuse; it is not a security boundary against
    reflection or deliberate calls to private module symbols.
    """

    capability = object()

    class _Witness:
        __slots__ = ("_owner",)

        def __init__(self, key: object) -> None:
            if key is not capability:
                raise TypeError(
                    "integrated-result witness was not issued by the "
                    "process-local provenance guard"
                )
            object.__setattr__(self, "_owner", None)

        def _bind(self, key: object, owner: object) -> bool:
            if key is not capability:
                return False
            if self._owner is None:
                object.__setattr__(self, "_owner", owner)
                return True
            return self._owner is owner

        def __setattr__(self, _name: str, _value: object) -> None:
            raise AttributeError("integrated-result witnesses are immutable")

        def __copy__(self) -> object:
            return self

        def __deepcopy__(self, memo: dict[int, object]) -> object:
            memo[id(self)] = self
            return self

    def issue_witness() -> object:
        return _Witness(capability)

    def claim_witness(witness: object, owner: object) -> bool:
        if type(witness) is not _Witness:
            return False
        return witness._bind(capability, owner)

    return issue_witness, claim_witness


(
    _issue_result_construction_witness,
    _claim_result_construction_witness,
) = _create_result_construction_guard()
_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if not value or value != value.strip():
        raise ValueError(f"{name} must be a non-empty, whitespace-trimmed string")
    return value


def _factor(value: object, *, name: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a real factor, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a real factor") from exc
    if not np.isfinite(result) or result < 0.0 or result > 1.0:
        raise ValueError(f"{name} must be finite and in [0, 1]")
    return result


def _readonly(values: object) -> NDArray[np.float64]:
    array = np.ascontiguousarray(values, dtype=np.float64)
    frozen = np.frombuffer(array.tobytes(), dtype=np.float64).reshape(array.shape)
    frozen.setflags(write=False)
    return frozen


def _exact_mapping_snapshot(values: object, *, name: str) -> dict[object, object]:
    if type(values) not in _EXACT_MAPPING_TYPES:
        raise TypeError(f"{name} must be an exact dict or mappingproxy")
    return dict(values)  # type: ignore[arg-type]


def _revalidate_signal_movement(value: object, *, name: str) -> SignalMovement:
    if type(value) is not SignalMovement:
        raise TypeError(f"{name} must be an exact SignalMovement")
    SignalMovement.__post_init__(value)
    return value


def _revalidate_signal_configuration(
    configuration: object,
) -> SignalConfiguration:
    if type(configuration) is not SignalConfiguration:
        raise TypeError("configuration must be an exact SignalConfiguration")
    if type(configuration.movements) is not tuple:
        raise TypeError("configuration.movements must be an exact tuple")
    for index, movement in enumerate(configuration.movements):
        _revalidate_signal_movement(
            movement,
            name=f"configuration.movements[{index}]",
        )
    if type(configuration.phases) is not tuple:
        raise TypeError("configuration.phases must be an exact tuple")
    for phase_index, phase in enumerate(configuration.phases):
        if type(phase) is not SignalPhase:
            raise TypeError(
                f"configuration.phases[{phase_index}] must be an exact SignalPhase"
            )
        if type(phase.movements) is not tuple:
            raise TypeError(
                f"configuration.phases[{phase_index}].movements must be an exact tuple"
            )
        for movement_index, movement in enumerate(phase.movements):
            _revalidate_signal_movement(
                movement,
                name=(
                    f"configuration.phases[{phase_index}]"
                    f".movements[{movement_index}]"
                ),
            )
        SignalPhase.__post_init__(phase)
    if type(configuration.conflicts) is not tuple:
        raise TypeError("configuration.conflicts must be an exact tuple")
    for edge_index, edge in enumerate(configuration.conflicts):
        if type(edge) is not tuple or len(edge) != 2:
            raise TypeError(
                f"configuration.conflicts[{edge_index}] must be an exact pair"
            )
        for endpoint_index, movement in enumerate(edge):
            _revalidate_signal_movement(
                movement,
                name=(
                    f"configuration.conflicts[{edge_index}]"
                    f"[{endpoint_index}]"
                ),
            )
    SignalConfiguration.__post_init__(configuration)
    for index, movement in enumerate(configuration.movements):
        _revalidate_signal_movement(
            movement,
            name=f"canonical configuration.movements[{index}]",
        )
    return configuration


def _profile_value(signal: object, time: float, *, name: str) -> float:
    value = signal(time) if callable(signal) else signal
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must evaluate to a real scalar, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must evaluate to a real scalar") from exc
    if not np.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must evaluate to a finite non-negative value")
    return result


def _validated_replay_spec(network: object) -> NetworkReplaySpec:
    if type(network) not in (SynchronousNetworkCTM, DAGNetworkCTM):
        raise TypeError(
            "bound network must be an exact SynchronousNetworkCTM or DAGNetworkCTM"
        )
    if type(network.links) is not tuple or type(network.junctions) is not tuple:
        raise TypeError("bound network link and junction collections must be exact tuples")
    for index, link in enumerate(network.links):
        if type(link) is not NetworkLink:
            raise TypeError(f"bound network links[{index}] must be an exact NetworkLink")
        NetworkLink.__post_init__(link)
    for index, node in enumerate(network.junctions):
        if type(node) is not NetworkJunction:
            raise TypeError(
                f"bound network junctions[{index}] must be an exact NetworkJunction"
            )
        NetworkJunction.__post_init__(node)
    SynchronousNetworkCTM.__post_init__(network)
    replay_spec = network.replay_spec
    if type(replay_spec) is not NetworkReplaySpec:
        raise TypeError("bound network replay_spec must be exact")
    NetworkReplaySpec.__post_init__(replay_spec)
    return replay_spec


def _optional_array_signature(values: object | None) -> object:
    if values is None:
        return None
    array = np.ascontiguousarray(values, dtype=np.float64)
    return (array.shape, array.tobytes())


def _replay_spec_signature(spec: NetworkReplaySpec) -> tuple[object, ...]:
    if type(spec) is not NetworkReplaySpec:
        raise TypeError("network_result.network_spec must be exact")
    NetworkReplaySpec.__post_init__(spec)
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
        for link in spec.links
    )
    junctions = tuple(
        (
            junction.node_id,
            junction.node_type,
            junction.incoming_links,
            junction.outgoing_links,
            junction.turning_ratios,
            junction.priorities,
            _optional_array_signature(junction.mutual_restriction_intervals),
        )
        for junction in spec.junctions
    )
    return (links, junctions)


def _validate_bound_profiles(
    network: SynchronousNetworkCTM,
    result: NetworkSimulationResult,
) -> None:
    step_times = tuple(float(value) for value in result.times[:-1])
    if set(network.source_demands) != set(result.source_demand_history):
        raise ValueError("bound source demand keys differ from result history")
    if set(network.sink_supplies) != set(result.sink_supply_history):
        raise ValueError("bound sink supply keys differ from result history")
    for mapping_name, profiles, histories in (
        ("source demand", network.source_demands, result.source_demand_history),
        ("sink supply", network.sink_supplies, result.sink_supply_history),
    ):
        for link_id, profile in profiles.items():
            if type(profile) is not _FrozenBoundaryFlow:
                raise TypeError(f"bound {mapping_name} profiles must be exactly frozen")
            _FrozenBoundaryFlow.__post_init__(profile)
            if profile.dt != network.dt or profile.time_grid != step_times:
                raise ValueError(f"bound {mapping_name} profile grid differs")
            if not np.array_equal(
                np.asarray(profile.values, dtype=np.float64),
                histories[link_id],
            ):
                raise ValueError(
                    f"bound {mapping_name} profile[{link_id!r}] differs "
                    "from result history"
                )
    for node in network.junctions:
        if len(node.movement_capacity_factors) == 0:
            raise ValueError("bound nodes must contain materialized factor profiles")
        factor_columns: list[tuple[float, ...]] = []
        for factor in node.movement_capacity_factors:
            if type(factor) is not _FrozenStepFactor:
                raise TypeError("bound node factor profiles must be exactly frozen")
            _FrozenStepFactor.__post_init__(factor)
            if factor.dt != network.dt or factor.time_grid != step_times:
                raise ValueError("bound node factor profile grid differs")
            factor_columns.append(factor.values)
        factor_table = np.asarray(factor_columns, dtype=np.float64).T
        observed = np.asarray(
            [
                result.node_flow_history[step][
                    node.node_id
                ].movement_capacity_factors
                for step in range(len(step_times))
            ],
            dtype=np.float64,
        )
        if not np.array_equal(factor_table, observed):
            raise ValueError(
                f"bound node factor profile[{node.node_id!r}] differs "
                "from result history"
            )


def _same_signal_step(left: SignalStepResult, right: SignalStepResult) -> bool:
    return (
        left.time_start == right.time_start
        and left.time_end == right.time_end
        and left.mode == right.mode
        and left.active_phase == right.active_phase
        and left.target_phase == right.target_phase
        and left.movement_order == right.movement_order
        and np.array_equal(left.movement_factors, right.movement_factors)
        and left.next_state.configuration is right.next_state.configuration
        and left.next_state.mode == right.next_state.mode
        and left.next_state.active_phase == right.next_state.active_phase
        and left.next_state.target_phase == right.next_state.target_phase
        and left.next_state.pending_phase == right.next_state.pending_phase
        and left.next_state.elapsed_steps == right.next_state.elapsed_steps
        and left.next_state.step_index == right.next_state.step_index
    )


@dataclass(frozen=True, slots=True)
class NetworkSignalPlan:
    """One topology-keyed, integer-step signal and incident plan.

    Each incident row is a mapping whose keys must equal the configuration's
    exact ``SignalMovement`` value set.  The mappings are rebuilt with the
    configuration's canonical movement objects, preventing a positional
    numeric matrix from silently migrating factors between turns.
    """

    node_id: str
    configuration: SignalConfiguration
    initial_phase_id: str
    request_by_step: tuple[str | None, ...]
    incident_factor_by_step: tuple[Mapping[SignalMovement, float], ...]

    def __post_init__(self) -> None:
        node_id = _identifier(self.node_id, name="node_id")
        configuration = _revalidate_signal_configuration(self.configuration)
        if not configuration.topology_keyed:
            raise TypeError("configuration must use structured SignalMovement keys")
        movements = configuration.movements

        initial_phase_id = _identifier(
            self.initial_phase_id,
            name="initial_phase_id",
        )
        if initial_phase_id not in self.configuration.phase_by_id:
            raise ValueError(f"unknown initial phase {initial_phase_id!r}")
        if type(self.request_by_step) is not tuple:
            raise TypeError("request_by_step must be a tuple")
        if not self.request_by_step:
            raise ValueError("request_by_step must contain at least one step")
        requests: list[str | None] = []
        for index, request in enumerate(self.request_by_step):
            if request is None:
                requests.append(None)
                continue
            request_id = _identifier(request, name=f"request_by_step[{index}]")
            if request_id not in self.configuration.phase_by_id:
                raise ValueError(f"unknown requested phase {request_id!r}")
            requests.append(request_id)

        if type(self.incident_factor_by_step) is not tuple:
            raise TypeError("incident_factor_by_step must be a tuple of mappings")
        if len(self.incident_factor_by_step) != len(requests):
            raise ValueError(
                "incident_factor_by_step and request_by_step must have equal length"
            )
        movement_set = set(movements)
        frozen_rows: list[Mapping[SignalMovement, float]] = []
        for step, row in enumerate(self.incident_factor_by_step):
            snapshot = _exact_mapping_snapshot(
                row,
                name=f"incident_factor_by_step[{step}]",
            )
            for key_index, key in enumerate(snapshot):
                _revalidate_signal_movement(
                    key,
                    name=f"incident_factor_by_step[{step}] key[{key_index}]",
                )
            if set(snapshot) != movement_set:
                raise ValueError(
                    f"incident_factor_by_step[{step}] keys must exactly match "
                    "configuration.movements"
                )
            canonical = {
                movement: _factor(
                    snapshot[movement],
                    name=f"incident_factor_by_step[{step}][{movement!r}]",
                )
                for movement in movements
            }
            frozen_rows.append(MappingProxyType(canonical))

        object.__setattr__(self, "configuration", configuration)
        object.__setattr__(self, "node_id", node_id)
        object.__setattr__(self, "initial_phase_id", initial_phase_id)
        object.__setattr__(self, "request_by_step", tuple(requests))
        object.__setattr__(self, "incident_factor_by_step", tuple(frozen_rows))

    @property
    def steps(self) -> int:
        return len(self.request_by_step)

    @property
    def incident_matrix(self) -> NDArray[np.float64]:
        """Frozen rows in the configuration's identity-bearing order."""

        return _readonly(
            [
                [row[movement] for movement in self.configuration.movements]
                for row in self.incident_factor_by_step
            ]
        )


@dataclass(frozen=True, slots=True)
class _FrozenStepFactor:
    """Callable view of one column in an immutable integer-step table."""

    values: tuple[float, ...]
    dt: float
    time_grid: tuple[float, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.values) is not tuple or not self.values:
            raise TypeError("frozen factor values must be a non-empty exact tuple")
        values = tuple(
            _factor(value, name=f"frozen factor values[{index}]")
            for index, value in enumerate(self.values)
        )
        if isinstance(self.dt, (bool, np.bool_)):
            raise TypeError("frozen factor dt must be real, not boolean")
        try:
            dt = float(self.dt)
        except (TypeError, ValueError) as exc:
            raise TypeError("frozen factor dt must be real") from exc
        if not np.isfinite(dt) or dt <= 0.0:
            raise ValueError("frozen factor dt must be finite and strictly positive")
        time_values = dt * np.arange(len(values), dtype=np.float64)
        if not np.all(np.isfinite(time_values)) or (
            time_values.size > 1 and np.any(time_values[1:] <= time_values[:-1])
        ):
            raise ValueError("frozen factor time grid must be finite and increasing")
        object.__setattr__(self, "values", values)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(
            self,
            "time_grid",
            tuple(float(value) for value in time_values),
        )

    def __call__(self, time: float) -> float:
        if isinstance(time, (bool, np.bool_)):
            raise TypeError("factor lookup time must be real, not boolean")
        try:
            value = float(time)
        except (TypeError, ValueError) as exc:
            raise TypeError("factor lookup time must be real") from exc
        if not np.isfinite(value) or value < 0.0:
            raise ValueError("factor lookup time must be finite and non-negative")
        if value < self.time_grid[0] or value > self.time_grid[-1]:
            raise ValueError("factor lookup time lies outside the frozen plan")
        step = bisect_left(self.time_grid, value)
        if step >= len(self.time_grid) or self.time_grid[step] != value:
            raise ValueError("factor lookup time must lie on the exact frozen step grid")
        return self.values[step]


@dataclass(frozen=True, slots=True)
class _FrozenBoundaryFlow:
    """Exact finite-grid materialization of one external boundary profile."""

    values: tuple[float, ...]
    dt: float
    time_grid: tuple[float, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if type(self.values) is not tuple or not self.values:
            raise TypeError("frozen boundary values must be a non-empty exact tuple")
        values = tuple(
            _profile_value(
                value,
                0.0,
                name=f"frozen boundary values[{index}]",
            )
            for index, value in enumerate(self.values)
        )
        if isinstance(self.dt, (bool, np.bool_)):
            raise TypeError("frozen boundary dt must be real, not boolean")
        try:
            dt = float(self.dt)
        except (TypeError, ValueError) as exc:
            raise TypeError("frozen boundary dt must be real") from exc
        if not np.isfinite(dt) or dt <= 0.0:
            raise ValueError("frozen boundary dt must be finite and strictly positive")
        time_values = dt * np.arange(len(values), dtype=np.float64)
        if not np.all(np.isfinite(time_values)) or (
            time_values.size > 1 and np.any(time_values[1:] <= time_values[:-1])
        ):
            raise ValueError("frozen boundary time grid must be finite and increasing")
        object.__setattr__(self, "values", values)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(
            self,
            "time_grid",
            tuple(float(value) for value in time_values),
        )

    def __call__(self, time: float) -> float:
        if isinstance(time, (bool, np.bool_)):
            raise TypeError("boundary lookup time must be real, not boolean")
        try:
            value = float(time)
        except (TypeError, ValueError) as exc:
            raise TypeError("boundary lookup time must be real") from exc
        if not np.isfinite(value) or value < 0.0:
            raise ValueError("boundary lookup time must be finite and non-negative")
        if value < self.time_grid[0] or value > self.time_grid[-1]:
            raise ValueError("boundary lookup time lies outside the frozen plan")
        step = bisect_left(self.time_grid, value)
        if step >= len(self.time_grid) or self.time_grid[step] != value:
            raise ValueError("boundary lookup time must lie on the exact frozen step grid")
        return self.values[step]


def _node_by_id(network: SynchronousNetworkCTM) -> dict[str, NetworkJunction]:
    return {node.node_id: node for node in network.junctions}


def _positive_support(
    node: NetworkJunction,
) -> tuple[
    tuple[SignalMovement, ...],
    tuple[SignalMovement, ...],
    NDArray[np.float64],
]:
    if node.turning_ratios is None:
        raise ValueError(f"node[{node.node_id}] has no turning-ratio matrix")
    ratios = np.asarray(node.turning_ratios, dtype=np.float64)
    full_order = tuple(
        SignalMovement(incoming, outgoing)
        for incoming in node.incoming_links
        for outgoing in node.outgoing_links
    )
    positive_order = tuple(
        full_order[i * len(node.outgoing_links) + j]
        for i in range(len(node.incoming_links))
        for j in range(len(node.outgoing_links))
        if ratios[i, j] > 0.0
    )
    return full_order, positive_order, ratios


def _validate_base_factors_are_identity(node: NetworkJunction) -> None:
    for index, factor in enumerate(node.movement_capacity_factors):
        if callable(factor):
            raise ValueError(
                f"node[{node.node_id}] already has a raw callable factor at index "
                f"{index}; integrated plans require identity base factors"
            )
        if _factor(factor, name=f"node[{node.node_id}].base_factor[{index}]") != 1.0:
            raise ValueError(
                f"node[{node.node_id}] already has a non-identity raw factor; "
                "use incident_factor_by_step instead"
            )


def _schedule_for_plan(
    node: NetworkJunction,
    plan: NetworkSignalPlan,
) -> tuple[
    tuple[SignalStepResult, ...],
    tuple[SignalMovement, ...],
    tuple[SignalMovement, ...],
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.float64],
]:
    if type(node) is not NetworkJunction:
        raise TypeError("scheduled node must be an exact NetworkJunction")
    NetworkJunction.__post_init__(node)
    if type(plan) is not NetworkSignalPlan:
        raise TypeError("scheduled plan must be an exact NetworkSignalPlan")
    NetworkSignalPlan.__post_init__(plan)
    full_order, positive_order, ratios = _positive_support(node)
    configured = tuple(plan.configuration.movements)
    if len(configured) != len(positive_order) or set(configured) != set(positive_order):
        raise ValueError(
            f"node[{node.node_id}] configuration movements must be a bijection "
            "with the strictly-positive turning-ratio support"
        )
    for movement in configured:
        if (
            movement.incoming_link_id not in node.incoming_links
            or movement.outgoing_link_id not in node.outgoing_links
        ):
            raise ValueError(
                f"node[{node.node_id}] signal movement is not incident to that node"
            )
    positive_by_output = {
        outgoing: tuple(
            SignalMovement(incoming, outgoing)
            for i, incoming in enumerate(node.incoming_links)
            if ratios[i, j] > 0.0
        )
        for j, outgoing in enumerate(node.outgoing_links)
    }
    if any(not movements for movements in positive_by_output.values()):
        raise ValueError(
            f"node[{node.node_id}] has an all-zero turning-ratio output column; "
            "there is no positive movement identity from which to broadcast"
        )

    conflict_edges = plan.configuration.conflict_edges
    for outgoing, movements in positive_by_output.items():
        if any(
            frozenset((left, right)) in conflict_edges
            for left_index, left in enumerate(movements)
            for right in movements[left_index + 1 :]
        ):
            raise ValueError(
                f"node[{node.node_id}] output[{outgoing}] contains conflicting "
                "positive movements that an output-supply factor cannot represent"
            )
        membership_signatures = tuple(
            tuple(movement in phase.movements for phase in plan.configuration.phases)
            for movement in movements
        )
        if any(
            signature != membership_signatures[0]
            for signature in membership_signatures[1:]
        ):
            raise ValueError(
                f"node[{node.node_id}] output[{outgoing}] positive movements "
                "must have identical static phase-membership signatures"
            )

    state = plan.configuration.initial_state(plan.initial_phase_id)
    history: list[SignalStepResult] = []
    signal_config = np.empty((plan.steps, len(configured)), dtype=np.float64)
    for step, request in enumerate(plan.request_by_step):
        result = state.step(request)
        history.append(result)
        signal_config[step] = result.movement_factors
        state = result.next_state
    incident_config = np.asarray(plan.incident_matrix, dtype=np.float64)

    config_index = {
        movement: index for index, movement in enumerate(plan.configuration.movements)
    }
    full_signal = np.empty((plan.steps, len(full_order)), dtype=np.float64)
    full_incident = np.empty_like(full_signal)
    full_effective = np.empty_like(full_signal)
    outgoing_count = len(node.outgoing_links)
    for step in range(plan.steps):
        composed_by_movement = {
            movement: float(signal_config[step, index])
            * float(incident_config[step, index])
            for movement, index in config_index.items()
        }
        for j, outgoing in enumerate(node.outgoing_links):
            movements = positive_by_output[outgoing]
            indices = tuple(config_index[movement] for movement in movements)
            signal_values = tuple(float(signal_config[step, index]) for index in indices)
            incident_values = tuple(
                float(incident_config[step, index]) for index in indices
            )
            if any(value != signal_values[0] for value in signal_values[1:]):
                raise ValueError(
                    f"node[{node.node_id}] signal factors for output[{outgoing}] "
                    f"are not column-constant at step {step}"
                )
            if any(value != incident_values[0] for value in incident_values[1:]):
                raise ValueError(
                    f"node[{node.node_id}] incident factors for output[{outgoing}] "
                    f"are not column-constant at step {step}"
                )
            signal_value = signal_values[0]
            incident_value = incident_values[0]
            effective_value = signal_value * incident_value
            if signal_value > 0.0 and incident_value > 0.0 and effective_value == 0.0:
                raise ValueError(
                    f"node[{node.node_id}] positive factor composition underflows "
                    f"for output[{outgoing}] at step {step}"
                )
            if any(
                composed_by_movement[movement] != effective_value
                for movement in movements
            ):
                raise RuntimeError("capacity-factor composition lost movement identity")
            for i in range(len(node.incoming_links)):
                flat_index = i * outgoing_count + j
                full_signal[step, flat_index] = signal_value
                full_incident[step, flat_index] = incident_value
                full_effective[step, flat_index] = effective_value

        factor_by_movement = {
            movement: float(signal_config[step, index])
            for movement, index in config_index.items()
        }
        if any(
            factor_by_movement[left] > 0.0
            and factor_by_movement[right] > 0.0
            for left, right in plan.configuration.conflicts
        ):
            raise RuntimeError("guarded signal history contains a conflicting grant")

    return (
        tuple(history),
        full_order,
        configured,
        _readonly(full_signal),
        _readonly(full_incident),
        _readonly(full_effective),
    )


@dataclass(frozen=True, slots=True)
class IntegratedSignalNetworkResult:
    """Auditable binding between guarded signal steps and network node flows.

    Each internal adapter construction receives a fresh process-local witness
    claimed by this exact result before field validation. It catches ordinary
    constructor and dataclass-replacement misuse. It is not a security boundary
    against reflection or deliberate calls to private module symbols.
    """

    bound_network: SynchronousNetworkCTM
    network_result: NetworkSimulationResult
    plans: tuple[NetworkSignalPlan, ...]
    signal_step_history: Mapping[str, tuple[SignalStepResult, ...]]
    movement_order_by_node: Mapping[str, tuple[SignalMovement, ...]]
    positive_movement_order_by_node: Mapping[str, tuple[SignalMovement, ...]]
    signal_factor_by_step: Mapping[str, NDArray[np.float64]]
    incident_factor_by_step: Mapping[str, NDArray[np.float64]]
    effective_factor_by_step: Mapping[str, NDArray[np.float64]]
    network_binding_verified: bool = field(default=True, init=False)
    _construction_witness: object | None = field(
        default=None,
        repr=False,
        compare=False,
        kw_only=True,
    )

    def __post_init__(self) -> None:
        provenance_owned = _claim_result_construction_witness(
            self._construction_witness,
            self,
        )
        if type(self) is not IntegratedSignalNetworkResult:
            raise TypeError("result must be an exact IntegratedSignalNetworkResult")
        if self.network_binding_verified is not True:
            raise ValueError("network_binding_verified must be the literal True value")
        expected_replay_spec = _validated_replay_spec(self.bound_network)
        if type(self.network_result) is not NetworkSimulationResult:
            raise TypeError("network_result must be an exact NetworkSimulationResult")
        # Invoke the base implementation explicitly so a subclass cannot
        # suppress nested road-traffic evidence validation.
        NetworkSimulationResult.__post_init__(self.network_result)
        if _replay_spec_signature(expected_replay_spec) != _replay_spec_signature(
            self.network_result.network_spec
        ):
            raise ValueError(
                "network_result replay spec differs from bound_network static physics"
            )
        if type(self.plans) is not tuple or not self.plans:
            raise ValueError("plans must be a non-empty exact tuple")
        if any(type(plan) is not NetworkSignalPlan for plan in self.plans):
            raise TypeError("plans must contain only exact NetworkSignalPlan values")
        for plan in self.plans:
            NetworkSignalPlan.__post_init__(plan)
        plan_by_node = {plan.node_id: plan for plan in self.plans}
        if len(plan_by_node) != len(self.plans):
            raise ValueError("plans must have unique node_id values")
        expected_keys = set(plan_by_node)
        signal_step_history = _exact_mapping_snapshot(
            self.signal_step_history,
            name="signal_step_history",
        )
        movement_order_by_node = _exact_mapping_snapshot(
            self.movement_order_by_node,
            name="movement_order_by_node",
        )
        positive_movement_order_by_node = _exact_mapping_snapshot(
            self.positive_movement_order_by_node,
            name="positive_movement_order_by_node",
        )
        signal_factor_by_step = _exact_mapping_snapshot(
            self.signal_factor_by_step,
            name="signal_factor_by_step",
        )
        incident_factor_by_step = _exact_mapping_snapshot(
            self.incident_factor_by_step,
            name="incident_factor_by_step",
        )
        effective_factor_by_step = _exact_mapping_snapshot(
            self.effective_factor_by_step,
            name="effective_factor_by_step",
        )
        mappings = (
            signal_step_history,
            movement_order_by_node,
            positive_movement_order_by_node,
            signal_factor_by_step,
            incident_factor_by_step,
            effective_factor_by_step,
        )
        if any(set(item) != expected_keys for item in mappings):
            raise ValueError("integrated histories and tables must match plan node ids")

        steps = self.plans[0].steps
        if any(plan.steps != steps for plan in self.plans):
            raise ValueError("all plans must have an equal number of steps")
        if self.bound_network.dt != self.network_result.dt:
            raise ValueError("bound network and result dt values must match exactly")
        expected_link_endpoints = {
            link.link_id: (link.upstream_node, link.downstream_node)
            for link in self.bound_network.links
        }
        expected_node_topology = {
            node.node_id: (node.node_type, node.incoming_links, node.outgoing_links)
            for node in self.bound_network.junctions
        }
        expected_cell_counts = {
            link.link_id: link.n_cells for link in self.bound_network.links
        }
        expected_cell_widths = {
            link.link_id: link.dx for link in self.bound_network.links
        }
        expected_sources = frozenset(self.bound_network.source_demands)
        expected_sinks = frozenset(self.bound_network.sink_supplies)
        if dict(self.network_result.link_endpoints) != expected_link_endpoints:
            raise ValueError("network result link topology differs from bound_network")
        if dict(self.network_result.node_topology) != expected_node_topology:
            raise ValueError("network result node topology differs from bound_network")
        if dict(self.network_result.link_cell_counts) != expected_cell_counts:
            raise ValueError("network result cell counts differ from bound_network")
        if dict(self.network_result.link_cell_widths) != expected_cell_widths:
            raise ValueError("network result cell widths differ from bound_network")
        if self.network_result.source_link_ids != expected_sources:
            raise ValueError("network result sources differ from bound_network")
        if self.network_result.sink_link_ids != expected_sinks:
            raise ValueError("network result sinks differ from bound_network")
        if self.network_result.times.shape != (steps + 1,):
            raise ValueError("network result time grid does not match the plan length")
        expected_times = self.bound_network.dt * np.arange(
            steps + 1,
            dtype=np.float64,
        )
        if not np.array_equal(self.network_result.times, expected_times):
            raise ValueError("network result must start at zero on the signal step grid")
        if len(self.network_result.node_flow_history) != steps:
            raise ValueError("network node-flow history does not match the plan length")
        if len(self.network_result.ledger.steps) != steps:
            raise ValueError("network mass ledger does not match the plan length")
        _validate_bound_profiles(self.bound_network, self.network_result)

        bound_nodes = _node_by_id(self.bound_network)
        frozen_history: dict[str, tuple[SignalStepResult, ...]] = {}
        frozen_full_order: dict[str, tuple[SignalMovement, ...]] = {}
        frozen_positive_order: dict[str, tuple[SignalMovement, ...]] = {}
        frozen_signal: dict[str, NDArray[np.float64]] = {}
        frozen_incident: dict[str, NDArray[np.float64]] = {}
        frozen_effective: dict[str, NDArray[np.float64]] = {}
        for node_id, plan in plan_by_node.items():
            node = bound_nodes.get(node_id)
            if node is None:
                raise ValueError(f"planned node {node_id!r} is absent from bound_network")
            expected = _schedule_for_plan(node, plan)
            (
                expected_history,
                expected_full_order,
                expected_positive_order,
                expected_signal,
                expected_incident,
                expected_effective,
            ) = expected
            history_value = signal_step_history[node_id]
            if type(history_value) is not tuple:
                raise TypeError("each signal step history must be an exact tuple")
            history = history_value
            if len(history) != steps or any(
                type(item) is not SignalStepResult for item in history
            ):
                raise TypeError("signal_step_history contains an invalid history")
            for item in history:
                SignalStepResult.__post_init__(item)
            if any(
                not _same_signal_step(actual, wanted)
                for actual, wanted in zip(history, expected_history, strict=True)
            ):
                raise ValueError("signal_step_history is not the witnessed plan history")
            full_order_value = movement_order_by_node[node_id]
            positive_order_value = positive_movement_order_by_node[node_id]
            if type(full_order_value) is not tuple or type(positive_order_value) is not tuple:
                raise TypeError("movement order records must be exact tuples")
            for index, movement in enumerate(full_order_value):
                _revalidate_signal_movement(
                    movement,
                    name=f"movement_order_by_node[{node_id!r}][{index}]",
                )
            for index, movement in enumerate(positive_order_value):
                _revalidate_signal_movement(
                    movement,
                    name=(
                        f"positive_movement_order_by_node[{node_id!r}]"
                        f"[{index}]"
                    ),
                )
            if full_order_value != expected_full_order:
                raise ValueError("movement_order_by_node lost row-major network identity")
            if positive_order_value != expected_positive_order:
                raise ValueError(
                    "positive_movement_order_by_node lost configuration identity"
                )
            signal = np.asarray(signal_factor_by_step[node_id], dtype=np.float64)
            incident = np.asarray(
                incident_factor_by_step[node_id],
                dtype=np.float64,
            )
            effective = np.asarray(
                effective_factor_by_step[node_id],
                dtype=np.float64,
            )
            if not np.array_equal(signal, expected_signal):
                raise ValueError("signal factor table is not bound to signal history")
            if not np.array_equal(incident, expected_incident):
                raise ValueError("incident factor table is not bound to movement identities")
            if not np.array_equal(effective, expected_effective):
                raise ValueError("effective factor table is not signal times incident")
            if not np.array_equal(effective, signal * incident):
                raise ValueError("effective factor table was clipped or otherwise altered")
            if len(node.movement_capacity_factors) != effective.shape[1]:
                raise ValueError("bound planned node factor count differs from schedule")
            for factor_index, factor_callable in enumerate(
                node.movement_capacity_factors
            ):
                if type(factor_callable) is not _FrozenStepFactor:
                    raise TypeError(
                        "bound planned node factors must be exact frozen step factors"
                    )
                _FrozenStepFactor.__post_init__(factor_callable)
                expected_values = tuple(
                    float(value) for value in effective[:, factor_index]
                )
                if factor_callable.values != expected_values:
                    raise ValueError(
                        "bound planned node frozen factors differ from effective table"
                    )
                if factor_callable.dt != self.bound_network.dt:
                    raise ValueError("bound planned node frozen factor dt differs")
                expected_factor_times = tuple(
                    float(value) for value in self.network_result.times[:-1]
                )
                if factor_callable.time_grid != expected_factor_times:
                    raise ValueError(
                        "bound planned node frozen factor time grid differs"
                    )

            for step in range(steps):
                flow_by_node = self.network_result.node_flow_history[step]
                if node_id not in flow_by_node:
                    raise ValueError("planned node is absent from network node-flow history")
                flow = flow_by_node[node_id]
                if flow.node_type != "mutual_restriction_partial_fifo":
                    raise ValueError("planned node-flow history changed node type")
                if (
                    flow.incoming_links != node.incoming_links
                    or flow.outgoing_links != node.outgoing_links
                ):
                    raise ValueError("planned node-flow history changed topology")
                if not np.array_equal(
                    flow.movement_capacity_factors,
                    expected_effective[step],
                ):
                    raise ValueError(
                        "network node-flow factors are not bound to effective schedule"
                    )
                signal_step = history[step]
                ledger_step = self.network_result.ledger.steps[step]
                if (
                    ledger_step.step != step
                    or ledger_step.time_start != signal_step.time_start
                    or ledger_step.time_end != signal_step.time_end
                ):
                    raise ValueError("signal interval and network mass-ledger interval differ")

            frozen_history[node_id] = history
            frozen_full_order[node_id] = expected_full_order
            frozen_positive_order[node_id] = expected_positive_order
            frozen_signal[node_id] = _readonly(signal)
            frozen_incident[node_id] = _readonly(incident)
            frozen_effective[node_id] = _readonly(effective)

        tolerance = self.bound_network.mass_balance_tolerance
        for record in self.network_result.ledger.steps:
            step_scale = max(
                1.0,
                abs(record.mass_before),
                abs(record.mass_after),
                record.inflow_mass,
                record.outflow_mass,
            )
            if abs(record.balance_residual) > tolerance * step_scale:
                raise ValueError("network mass-ledger step exceeds configured tolerance")
            cumulative_scale = max(
                1.0,
                abs(self.network_result.ledger.initial_mass),
                abs(record.mass_after),
                record.cumulative_inflow_mass,
                record.cumulative_outflow_mass,
            )
            if abs(record.cumulative_balance_residual) > tolerance * cumulative_scale:
                raise ValueError("network cumulative mass ledger exceeds tolerance")

        object.__setattr__(self, "signal_step_history", MappingProxyType(frozen_history))
        object.__setattr__(
            self,
            "movement_order_by_node",
            MappingProxyType(frozen_full_order),
        )
        object.__setattr__(
            self,
            "positive_movement_order_by_node",
            MappingProxyType(frozen_positive_order),
        )
        object.__setattr__(self, "signal_factor_by_step", MappingProxyType(frozen_signal))
        object.__setattr__(
            self,
            "incident_factor_by_step",
            MappingProxyType(frozen_incident),
        )
        object.__setattr__(
            self,
            "effective_factor_by_step",
            MappingProxyType(frozen_effective),
        )
        if not provenance_owned:
            raise ValueError(
                "integrated-result provenance witness is not owned by this "
                "exact process-local internal adapter result"
            )

    def __copy__(self) -> IntegratedSignalNetworkResult:
        """Return this immutable, instance-bound numerical evidence object."""

        return self

    def __deepcopy__(self, memo: dict[int, object]) -> IntegratedSignalNetworkResult:
        memo[id(self)] = self
        return self


def run_integrated_signal_network(
    base_network: SynchronousNetworkCTM,
    initial_densities: Mapping[str, object],
    plans: tuple[NetworkSignalPlan, ...],
) -> IntegratedSignalNetworkResult:
    """Run one or more safe signal plans from model time zero.

    ``steps`` is inferred from the equal plan lengths.  The public API accepts
    no raw factor vector and exposes no nonzero ``start_time`` argument.
    """

    _validated_replay_spec(base_network)
    if type(plans) is not tuple or not plans:
        raise ValueError("plans must be a non-empty exact tuple")
    if any(type(plan) is not NetworkSignalPlan for plan in plans):
        raise TypeError("plans must contain only exact NetworkSignalPlan values")
    for plan in plans:
        NetworkSignalPlan.__post_init__(plan)
    if len({plan.node_id for plan in plans}) != len(plans):
        raise ValueError("plans must have unique node_id values")
    steps = plans[0].steps
    if any(plan.steps != steps for plan in plans):
        raise ValueError("all plans must have an equal number of steps")
    step_times = tuple(
        float(value)
        for value in base_network.dt * np.arange(steps, dtype=np.float64)
    )
    frozen_source_demands = {
        link_id: _FrozenBoundaryFlow(
            tuple(
                _profile_value(
                    signal,
                    time,
                    name=f"source_demands[{link_id!r}] at step {step}",
                )
                for step, time in enumerate(step_times)
            ),
            base_network.dt,
        )
        for link_id, signal in base_network.source_demands.items()
    }
    frozen_sink_supplies = {
        link_id: _FrozenBoundaryFlow(
            tuple(
                _profile_value(
                    signal,
                    time,
                    name=f"sink_supplies[{link_id!r}] at step {step}",
                )
                for step, time in enumerate(step_times)
            ),
            base_network.dt,
        )
        for link_id, signal in base_network.sink_supplies.items()
    }

    node_lookup = _node_by_id(base_network)
    schedule_by_node: dict[
        str,
        tuple[
            tuple[SignalStepResult, ...],
            tuple[SignalMovement, ...],
            tuple[SignalMovement, ...],
            NDArray[np.float64],
            NDArray[np.float64],
            NDArray[np.float64],
        ],
    ] = {}
    for plan in plans:
        node = node_lookup.get(plan.node_id)
        if node is None:
            raise ValueError(f"planned node {plan.node_id!r} is absent from base_network")
        if node.node_type != "mutual_restriction_partial_fifo":
            raise NotImplementedError(
                "integrated signal plans currently require "
                "mutual_restriction_partial_fifo nodes"
            )
        if base_network.dt != plan.configuration.dt:
            raise ValueError("network dt and signal configuration dt must match exactly")
        _validate_base_factors_are_identity(node)
        schedule_by_node[plan.node_id] = _schedule_for_plan(node, plan)

    replacements: list[NetworkJunction] = []
    for node in base_network.junctions:
        schedule = schedule_by_node.get(node.node_id)
        if schedule is None:
            sampled = np.asarray(
                [
                    NetworkJunction.factors_at(node, time)
                    for time in step_times
                ],
                dtype=np.float64,
            )
            factor_callables = tuple(
                _FrozenStepFactor(
                    tuple(float(value) for value in sampled[:, index]),
                    base_network.dt,
                )
                for index in range(sampled.shape[1])
            )
            replacements.append(
                replace(node, movement_capacity_factors=factor_callables)
            )
            continue
        effective = schedule[5]
        factor_callables = tuple(
            _FrozenStepFactor(
                tuple(float(value) for value in effective[:, index]),
                base_network.dt,
            )
            for index in range(effective.shape[1])
        )
        replacements.append(
            replace(node, movement_capacity_factors=factor_callables)
        )

    bound_network = replace(
        base_network,
        junctions=tuple(replacements),
        source_demands=frozen_source_demands,
        sink_supplies=frozen_sink_supplies,
    )
    network_result = bound_network.run(
        initial_densities,
        steps=steps,
        start_time=0.0,
    )
    return IntegratedSignalNetworkResult(
        bound_network=bound_network,
        network_result=network_result,
        plans=plans,
        signal_step_history={
            node_id: schedule[0] for node_id, schedule in schedule_by_node.items()
        },
        movement_order_by_node={
            node_id: schedule[1] for node_id, schedule in schedule_by_node.items()
        },
        positive_movement_order_by_node={
            node_id: schedule[2] for node_id, schedule in schedule_by_node.items()
        },
        signal_factor_by_step={
            node_id: schedule[3] for node_id, schedule in schedule_by_node.items()
        },
        incident_factor_by_step={
            node_id: schedule[4] for node_id, schedule in schedule_by_node.items()
        },
        effective_factor_by_step={
            node_id: schedule[5] for node_id, schedule in schedule_by_node.items()
        },
        _construction_witness=_issue_result_construction_witness(),
    )
