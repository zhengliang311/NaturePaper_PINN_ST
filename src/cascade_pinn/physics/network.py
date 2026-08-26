"""Conservative cell-transmission solver for small directed acyclic networks.

This module is deliberately a narrow T1 verification reference, not a general
traffic assignment package.  It supports one-to-one nodes, one-to-many
full-FIFO diverges, many-to-one priority merges, and single-commodity general
many-to-many full-FIFO nodes.  Partial FIFO fails closed because it requires an
additional, preregistered lane-group and mutual-restriction model.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Callable, Mapping

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .ctm import MassBalanceStep, MassLedger
from .fundamental_diagram import TriangularFundamentalDiagram, validate_cfl
from .general_junction import (
    GeneralJunctionFlowResult,
    general_full_fifo_junction,
)
from .junctions import JunctionFlowResult, full_fifo_diverge, priority_merge

FlowSignal = float | Callable[[float], float]
CapacityFactor = float | Callable[[float], float]

_NODE_TYPES = frozenset(
    {"one_to_one", "full_fifo_diverge", "priority_merge", "general_full_fifo"}
)


def _identifier(value: object, *, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{name} must be a non-empty, whitespace-trimmed string")
    return value


def _contains_boolean(values: object) -> bool:
    try:
        objects = np.asarray(values, dtype=object)
    except (TypeError, ValueError):
        return isinstance(values, (bool, np.bool_))
    return any(isinstance(value, (bool, np.bool_)) for value in objects.flat)


def _positive_finite(value: object, *, name: str) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a real scalar, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a real scalar") from exc
    if not np.isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and strictly positive; got {result!r}")
    return result


def _evaluate_flow(signal: FlowSignal, time: float, *, name: str) -> float:
    value = signal(time) if callable(signal) else signal
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must evaluate to a real scalar, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must evaluate to a real scalar") from exc
    if not np.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must evaluate to a finite non-negative flow; got {result!r}")
    return result


def _evaluate_factor(signal: CapacityFactor, time: float, *, name: str) -> float:
    value = signal(time) if callable(signal) else signal
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must evaluate to a real scalar, not boolean")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must evaluate to a real scalar") from exc
    if not np.isfinite(result) or result < 0.0 or result > 1.0:
        raise ValueError(f"{name} must evaluate in [0, 1]; got {result!r}")
    return result


def _readonly(values: ArrayLike) -> NDArray[np.float64]:
    result = np.array(values, dtype=np.float64, copy=True)
    result.setflags(write=False)
    return result


def _freeze_array_mapping(
    values: Mapping[str, ArrayLike],
) -> Mapping[str, NDArray[np.float64]]:
    return MappingProxyType({key: _readonly(value) for key, value in values.items()})


def _freeze_float_mapping(values: Mapping[str, float]) -> Mapping[str, float]:
    return MappingProxyType({key: float(value) for key, value in values.items()})


@dataclass(frozen=True, slots=True)
class NetworkLink:
    """One directed, uniform, multi-cell CTM link.

    ``None`` at the upstream endpoint denotes an external source reservoir;
    ``None`` at the downstream endpoint denotes an external sink reservoir.
    A link with both endpoints external is rejected because it is not part of a
    network junction verification problem.
    """

    link_id: str
    fd: TriangularFundamentalDiagram
    length: float
    n_cells: int
    upstream_node: str | None
    downstream_node: str | None

    def __post_init__(self) -> None:
        link_id = _identifier(self.link_id, name="link_id")
        if not isinstance(self.fd, TriangularFundamentalDiagram):
            raise TypeError("fd must be a TriangularFundamentalDiagram")
        length = _positive_finite(self.length, name=f"link[{link_id}].length")
        if isinstance(self.n_cells, (bool, np.bool_)) or not isinstance(
            self.n_cells, (int, np.integer)
        ):
            raise TypeError(f"link[{link_id}].n_cells must be an integer")
        n_cells = int(self.n_cells)
        if n_cells < 2:
            raise ValueError(f"link[{link_id}].n_cells must be at least two")
        upstream = (
            None
            if self.upstream_node is None
            else _identifier(self.upstream_node, name=f"link[{link_id}].upstream_node")
        )
        downstream = (
            None
            if self.downstream_node is None
            else _identifier(self.downstream_node, name=f"link[{link_id}].downstream_node")
        )
        if upstream is None and downstream is None:
            raise ValueError(f"link[{link_id}] cannot have two external endpoints")
        if upstream is not None and upstream == downstream:
            raise ValueError(f"link[{link_id}] forms a self-loop at node {upstream!r}")
        object.__setattr__(self, "link_id", link_id)
        object.__setattr__(self, "length", length)
        object.__setattr__(self, "n_cells", n_cells)
        object.__setattr__(self, "upstream_node", upstream)
        object.__setattr__(self, "downstream_node", downstream)

    @property
    def dx(self) -> float:
        return self.length / self.n_cells


@dataclass(frozen=True, slots=True)
class NetworkJunction:
    """A supported junction and its fixed behavioural parameters.

    Capacity factors are indexed by movements: outgoing links at a diverge,
    incoming links at a merge, and the sole movement at a one-to-one node.  A
    general full-FIFO node currently requires implicit all-one factors because
    movement-specific signal constraints need a separate phase-conflict model.
    Other factors may be constants or deterministic functions of simulation time.
    ``fifo_mode`` exists only to make unsupported partial FIFO fail explicitly.
    """

    node_id: str
    node_type: str
    incoming_links: tuple[str, ...]
    outgoing_links: tuple[str, ...]
    turning_ratios: (
        tuple[float, ...] | tuple[tuple[float, ...], ...] | None
    ) = None
    priorities: tuple[float, ...] | None = None
    movement_capacity_factors: tuple[CapacityFactor, ...] = ()
    fifo_mode: str = "full"

    def __post_init__(self) -> None:
        node_id = _identifier(self.node_id, name="node_id")
        node_type = _identifier(self.node_type, name=f"node[{node_id}].node_type")
        incoming = tuple(
            _identifier(item, name=f"node[{node_id}].incoming_links")
            for item in self.incoming_links
        )
        outgoing = tuple(
            _identifier(item, name=f"node[{node_id}].outgoing_links")
            for item in self.outgoing_links
        )
        if len(set(incoming)) != len(incoming) or len(set(outgoing)) != len(outgoing):
            raise ValueError(f"node[{node_id}] link lists must not contain duplicates")
        if set(incoming) & set(outgoing):
            raise ValueError(f"node[{node_id}] cannot use a link as both incoming and outgoing")
        if self.fifo_mode != "full":
            if self.fifo_mode == "partial":
                raise NotImplementedError(
                    f"node[{node_id}] partial FIFO requires a preregistered lane-group "
                    "and mutual-restriction model"
                )
            raise ValueError(f"node[{node_id}].fifo_mode must be 'full' or explicit 'partial'")
        if node_type not in _NODE_TYPES:
            if node_type in {"partial_fifo_diverge", "general_mxn"}:
                raise NotImplementedError(
                    f"node type {node_type!r} is ambiguous or outside the T1 scope; "
                    "use 'general_full_fifo' for the implemented MxN contract"
                )
            raise ValueError(f"unsupported node_type {node_type!r}")

        ratios: tuple[float, ...] | tuple[tuple[float, ...], ...] | None
        priorities: tuple[float, ...] | None
        movement_count: int
        if node_type == "one_to_one":
            if len(incoming) != 1 or len(outgoing) != 1:
                raise ValueError(
                    "one_to_one nodes require exactly one incoming and one outgoing link"
                )
            if self.turning_ratios is not None or self.priorities is not None:
                raise ValueError("one_to_one nodes do not accept turning_ratios or priorities")
            ratios = None
            priorities = None
            movement_count = 1
        elif node_type == "full_fifo_diverge":
            if len(incoming) != 1 or len(outgoing) < 2:
                raise ValueError(
                    "full_fifo_diverge nodes require one incoming and >=2 outgoing links"
                )
            if self.turning_ratios is None:
                raise ValueError("full_fifo_diverge nodes require turning_ratios")
            if self.priorities is not None:
                raise ValueError("full_fifo_diverge nodes do not accept priorities")
            if _contains_boolean(self.turning_ratios):
                raise TypeError("turning_ratios must not contain booleans")
            ratio_array = np.asarray(self.turning_ratios, dtype=np.float64)
            if ratio_array.shape != (len(outgoing),):
                raise ValueError("turning_ratios must have one value per outgoing link")
            if not np.all(np.isfinite(ratio_array)) or np.any(ratio_array < 0.0):
                raise ValueError("turning_ratios must be finite and non-negative")
            ratio_sum = float(np.sum(ratio_array, dtype=np.float64))
            if not np.isclose(ratio_sum, 1.0, rtol=1e-12, atol=1e-12):
                raise ValueError(f"turning_ratios must sum to one; got {ratio_sum:.16g}")
            ratios = tuple(float(item) for item in ratio_array / ratio_sum)
            priorities = None
            movement_count = len(outgoing)
        elif node_type == "general_full_fifo":
            if len(incoming) < 2 or len(outgoing) < 2:
                raise ValueError(
                    "general_full_fifo nodes require >=2 incoming and >=2 outgoing links"
                )
            if self.turning_ratios is None or self.priorities is None:
                raise ValueError(
                    "general_full_fifo nodes require turning_ratios and priorities"
                )
            if _contains_boolean(self.turning_ratios):
                raise TypeError("turning_ratios must not contain booleans")
            ratio_array = np.asarray(self.turning_ratios, dtype=np.float64)
            if ratio_array.shape != (len(incoming), len(outgoing)):
                raise ValueError(
                    "general_full_fifo turning_ratios must have one row per incoming "
                    "and one column per outgoing link"
                )
            if not np.all(np.isfinite(ratio_array)) or np.any(ratio_array < 0.0):
                raise ValueError("turning_ratios must be finite and non-negative")
            row_sums = np.sum(ratio_array, axis=1, dtype=np.float64)
            if not np.allclose(row_sums, 1.0, rtol=1e-12, atol=1e-12):
                raise ValueError("each general_full_fifo turning-ratio row must sum to one")
            ratio_array = ratio_array / row_sums[:, None]
            ratios = tuple(tuple(float(value) for value in row) for row in ratio_array)
            if _contains_boolean(self.priorities):
                raise TypeError("priorities must not contain booleans")
            priority_array = np.asarray(self.priorities, dtype=np.float64)
            if priority_array.shape != (len(incoming),):
                raise ValueError("priorities must have one value per incoming link")
            if not np.all(np.isfinite(priority_array)) or np.any(priority_array <= 0.0):
                raise ValueError("priorities must be finite and strictly positive")
            priorities = tuple(float(item) for item in priority_array)
            movement_count = len(incoming) * len(outgoing)
            if self.movement_capacity_factors:
                raise NotImplementedError(
                    "general_full_fifo movement capacity factors require a separate "
                    "phase-conflict signal contract"
                )
        else:  # priority_merge
            if len(incoming) < 2 or len(outgoing) != 1:
                raise ValueError("priority_merge nodes require >=2 incoming and one outgoing link")
            if self.priorities is None:
                raise ValueError("priority_merge nodes require priorities")
            if self.turning_ratios is not None:
                raise ValueError("priority_merge nodes do not accept turning_ratios")
            if _contains_boolean(self.priorities):
                raise TypeError("priorities must not contain booleans")
            priority_array = np.asarray(self.priorities, dtype=np.float64)
            if priority_array.shape != (len(incoming),):
                raise ValueError("priorities must have one value per incoming link")
            if not np.all(np.isfinite(priority_array)) or np.any(priority_array <= 0.0):
                raise ValueError("priorities must be finite and strictly positive")
            ratios = None
            priorities = tuple(float(item) for item in priority_array)
            movement_count = len(incoming)

        factors: tuple[CapacityFactor, ...]
        if self.movement_capacity_factors:
            factors = tuple(self.movement_capacity_factors)
            if len(factors) != movement_count:
                raise ValueError(
                    f"node[{node_id}] requires {movement_count} movement capacity factors"
                )
        else:
            factors = (1.0,) * movement_count
        for index, factor in enumerate(factors):
            if not callable(factor):
                _evaluate_factor(factor, 0.0, name=f"node[{node_id}].factor[{index}]")

        object.__setattr__(self, "node_id", node_id)
        object.__setattr__(self, "node_type", node_type)
        object.__setattr__(self, "incoming_links", incoming)
        object.__setattr__(self, "outgoing_links", outgoing)
        object.__setattr__(self, "turning_ratios", ratios)
        object.__setattr__(self, "priorities", priorities)
        object.__setattr__(self, "movement_capacity_factors", factors)

    def factors_at(self, time: float) -> NDArray[np.float64]:
        """Evaluate and validate all movement factors at one simulation time."""

        return np.asarray(
            [
                _evaluate_factor(
                    factor,
                    time,
                    name=f"node[{self.node_id}].factor[{index}]",
                )
                for index, factor in enumerate(self.movement_capacity_factors)
            ],
            dtype=np.float64,
        )


@dataclass(frozen=True, slots=True)
class NetworkNodeFlow:
    """Auditable node-flow record for one time step."""

    node_id: str
    node_type: str
    incoming_links: tuple[str, ...]
    outgoing_links: tuple[str, ...]
    raw_incoming_demands: NDArray[np.float64]
    raw_outgoing_supplies: NDArray[np.float64]
    effective_incoming_demands: NDArray[np.float64]
    effective_outgoing_supplies: NDArray[np.float64]
    movement_capacity_factors: NDArray[np.float64]
    result: JunctionFlowResult | GeneralJunctionFlowResult

    def __post_init__(self) -> None:
        object.__setattr__(self, "raw_incoming_demands", _readonly(self.raw_incoming_demands))
        object.__setattr__(self, "raw_outgoing_supplies", _readonly(self.raw_outgoing_supplies))
        object.__setattr__(
            self, "effective_incoming_demands", _readonly(self.effective_incoming_demands)
        )
        object.__setattr__(
            self, "effective_outgoing_supplies", _readonly(self.effective_outgoing_supplies)
        )
        object.__setattr__(
            self, "movement_capacity_factors", _readonly(self.movement_capacity_factors)
        )


@dataclass(frozen=True, slots=True)
class NetworkFluxResult:
    """All link and boundary flows before an explicit state update."""

    link_fluxes: Mapping[str, NDArray[np.float64]]
    node_flows: Mapping[str, NetworkNodeFlow]
    source_inflows: Mapping[str, float]
    sink_outflows: Mapping[str, float]

    def __post_init__(self) -> None:
        object.__setattr__(self, "link_fluxes", _freeze_array_mapping(self.link_fluxes))
        object.__setattr__(self, "node_flows", MappingProxyType(dict(self.node_flows)))
        object.__setattr__(self, "source_inflows", _freeze_float_mapping(self.source_inflows))
        object.__setattr__(self, "sink_outflows", _freeze_float_mapping(self.sink_outflows))


@dataclass(frozen=True, slots=True)
class NetworkStepResult:
    """One conservative network update and its uncumulated mass account."""

    densities: Mapping[str, NDArray[np.float64]]
    flows: NetworkFluxResult
    mass_before: float
    inflow_mass: float
    outflow_mass: float
    source_mass: float
    mass_after: float
    balance_residual: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "densities", _freeze_array_mapping(self.densities))


@dataclass(frozen=True, slots=True)
class NetworkSimulationResult:
    """Full state/flow histories plus the immutable whole-network mass ledger."""

    times: NDArray[np.float64]
    link_densities: Mapping[str, NDArray[np.float64]]
    link_fluxes: Mapping[str, NDArray[np.float64]]
    node_flow_history: tuple[Mapping[str, NetworkNodeFlow], ...]
    source_inflows: Mapping[str, NDArray[np.float64]]
    sink_outflows: Mapping[str, NDArray[np.float64]]
    ledger: MassLedger

    def __post_init__(self) -> None:
        object.__setattr__(self, "times", _readonly(self.times))
        object.__setattr__(self, "link_densities", _freeze_array_mapping(self.link_densities))
        object.__setattr__(self, "link_fluxes", _freeze_array_mapping(self.link_fluxes))
        object.__setattr__(
            self,
            "node_flow_history",
            tuple(MappingProxyType(dict(step)) for step in self.node_flow_history),
        )
        object.__setattr__(self, "source_inflows", _freeze_array_mapping(self.source_inflows))
        object.__setattr__(self, "sink_outflows", _freeze_array_mapping(self.sink_outflows))

    @property
    def final_density(self) -> Mapping[str, NDArray[np.float64]]:
        return _freeze_array_mapping(
            {link_id: history[-1] for link_id, history in self.link_densities.items()}
        )


@dataclass(frozen=True, slots=True)
class DAGNetworkCTM:
    """Synchronous conservative CTM for a fully specified small DAG.

    External boundary signals are mandatory and keyed by external source/sink
    link identifiers.  This prevents an omitted boundary from silently behaving
    as an unbounded reservoir.  All link CFL constraints, endpoint incidence,
    source-to-sink reachability, state invariants, node conservation, and mass
    balance are checked fail-closed.
    """

    links: tuple[NetworkLink, ...]
    junctions: tuple[NetworkJunction, ...]
    dt: float
    source_demands: Mapping[str, FlowSignal]
    sink_supplies: Mapping[str, FlowSignal]
    mass_balance_tolerance: float = 1.0e-12

    def __post_init__(self) -> None:
        links = tuple(self.links)
        junctions = tuple(self.junctions)
        if not links:
            raise ValueError("links must contain at least one NetworkLink")
        if not junctions:
            raise ValueError("junctions must contain at least one NetworkJunction")
        if any(not isinstance(link, NetworkLink) for link in links):
            raise TypeError("links must contain only NetworkLink objects")
        if any(not isinstance(node, NetworkJunction) for node in junctions):
            raise TypeError("junctions must contain only NetworkJunction objects")
        link_ids = [link.link_id for link in links]
        node_ids = [node.node_id for node in junctions]
        if len(set(link_ids)) != len(link_ids):
            raise ValueError("link_id values must be unique")
        if len(set(node_ids)) != len(node_ids):
            raise ValueError("node_id values must be unique")

        dt = _positive_finite(self.dt, name="dt")
        tolerance = _positive_finite(
            self.mass_balance_tolerance, name="mass_balance_tolerance"
        )
        link_by_id = {link.link_id: link for link in links}
        node_by_id = {node.node_id: node for node in junctions}
        for link in links:
            validate_cfl(link.fd, dt=dt, dx=link.dx)
            for endpoint_name, endpoint in (
                ("upstream_node", link.upstream_node),
                ("downstream_node", link.downstream_node),
            ):
                if endpoint is not None and endpoint not in node_by_id:
                    raise ValueError(
                        f"link[{link.link_id}].{endpoint_name} references unknown node {endpoint!r}"
                    )

        for node in junctions:
            unknown = (set(node.incoming_links) | set(node.outgoing_links)) - set(link_by_id)
            if unknown:
                raise ValueError(
                    f"node[{node.node_id}] references unknown links {sorted(unknown)!r}"
                )
            expected_incoming = {
                link.link_id for link in links if link.downstream_node == node.node_id
            }
            expected_outgoing = {
                link.link_id for link in links if link.upstream_node == node.node_id
            }
            if set(node.incoming_links) != expected_incoming:
                raise ValueError(
                    f"node[{node.node_id}] incoming link incidence disagrees with link endpoints"
                )
            if set(node.outgoing_links) != expected_outgoing:
                raise ValueError(
                    f"node[{node.node_id}] outgoing link incidence disagrees with link endpoints"
                )

        source_links = {link.link_id for link in links if link.upstream_node is None}
        sink_links = {link.link_id for link in links if link.downstream_node is None}
        if not source_links or not sink_links:
            raise ValueError(
                "a DAG network requires at least one external source and one external sink"
            )
        source_demands = dict(self.source_demands)
        sink_supplies = dict(self.sink_supplies)
        if set(source_demands) != source_links:
            raise ValueError(
                "source_demands keys must exactly match external source links: "
                f"expected {sorted(source_links)!r}"
            )
        if set(sink_supplies) != sink_links:
            raise ValueError(
                "sink_supplies keys must exactly match external sink links: "
                f"expected {sorted(sink_links)!r}"
            )
        for link_id, signal in source_demands.items():
            if not callable(signal):
                _evaluate_flow(signal, 0.0, name=f"source_demands[{link_id!r}]")
        for link_id, signal in sink_supplies.items():
            if not callable(signal):
                _evaluate_flow(signal, 0.0, name=f"sink_supplies[{link_id!r}]")

        adjacency = {node_id: set() for node_id in node_ids}
        reverse = {node_id: set() for node_id in node_ids}
        indegree = {node_id: 0 for node_id in node_ids}
        for link in links:
            if link.upstream_node is not None and link.downstream_node is not None:
                if link.downstream_node not in adjacency[link.upstream_node]:
                    adjacency[link.upstream_node].add(link.downstream_node)
                    reverse[link.downstream_node].add(link.upstream_node)
                    indegree[link.downstream_node] += 1
        ready = sorted(node_id for node_id, degree in indegree.items() if degree == 0)
        topological_order: list[str] = []
        while ready:
            node_id = ready.pop(0)
            topological_order.append(node_id)
            for successor in sorted(adjacency[node_id]):
                indegree[successor] -= 1
                if indegree[successor] == 0:
                    ready.append(successor)
                    ready.sort()
        if len(topological_order) != len(node_ids):
            raise ValueError("network junction graph must be directed and acyclic")

        source_nodes = {
            link.downstream_node for link in links if link.upstream_node is None
        } - {None}
        sink_nodes = {link.upstream_node for link in links if link.downstream_node is None} - {None}

        def reachable(starts: set[str], graph: Mapping[str, set[str]]) -> set[str]:
            visited: set[str] = set()
            pending = list(starts)
            while pending:
                current = pending.pop()
                if current in visited:
                    continue
                visited.add(current)
                pending.extend(graph[current] - visited)
            return visited

        from_source = reachable(set(source_nodes), adjacency)
        to_sink = reachable(set(sink_nodes), reverse)
        if from_source != set(node_ids) or to_sink != set(node_ids):
            raise ValueError("every junction must lie on a directed external source-to-sink path")

        object.__setattr__(self, "links", links)
        object.__setattr__(self, "junctions", junctions)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "mass_balance_tolerance", tolerance)
        object.__setattr__(self, "source_demands", MappingProxyType(source_demands))
        object.__setattr__(self, "sink_supplies", MappingProxyType(sink_supplies))

    @property
    def link_ids(self) -> tuple[str, ...]:
        return tuple(link.link_id for link in self.links)

    @property
    def node_ids(self) -> tuple[str, ...]:
        return tuple(node.node_id for node in self.junctions)

    def _link_by_id(self) -> dict[str, NetworkLink]:
        return {link.link_id: link for link in self.links}

    def _state(self, densities: Mapping[str, ArrayLike]) -> dict[str, NDArray[np.float64]]:
        if not isinstance(densities, Mapping):
            raise TypeError("densities must be a mapping keyed by link_id")
        if set(densities) != set(self.link_ids):
            raise ValueError(f"densities keys must exactly match {sorted(self.link_ids)!r}")
        state: dict[str, NDArray[np.float64]] = {}
        for link in self.links:
            original = np.asarray(densities[link.link_id])
            if _contains_boolean(densities[link.link_id]):
                raise TypeError(f"density[{link.link_id!r}] must not contain booleans")
            values = np.asarray(densities[link.link_id], dtype=np.float64)
            if values.shape == ():
                values = np.full(link.n_cells, float(values), dtype=np.float64)
            if values.shape != (link.n_cells,):
                raise ValueError(
                    f"density[{link.link_id!r}] must have shape ({link.n_cells},); "
                    f"got {values.shape}"
                )
            state[link.link_id] = np.asarray(link.fd._density_array(values), dtype=np.float64)
        return state

    def compute_flows(
        self, densities: Mapping[str, ArrayLike], *, time: float = 0.0
    ) -> NetworkFluxResult:
        """Compute all internal, junction, and external boundary flows."""

        time = float(time)
        if not np.isfinite(time):
            raise ValueError("time must be finite")
        state = self._state(densities)
        link_by_id = self._link_by_id()
        fluxes: dict[str, NDArray[np.float64]] = {}
        for link in self.links:
            values = np.full(link.n_cells + 1, np.nan, dtype=np.float64)
            values[1:-1] = np.minimum(
                np.asarray(link.fd.demand(state[link.link_id][:-1]), dtype=np.float64),
                np.asarray(link.fd.supply(state[link.link_id][1:]), dtype=np.float64),
            )
            fluxes[link.link_id] = values

        source_inflows: dict[str, float] = {}
        sink_outflows: dict[str, float] = {}
        for link in self.links:
            density = state[link.link_id]
            if link.upstream_node is None:
                demand = _evaluate_flow(
                    self.source_demands[link.link_id],
                    time,
                    name=f"source_demands[{link.link_id!r}]",
                )
                flow = min(demand, float(link.fd.supply(density[0])))
                fluxes[link.link_id][0] = flow
                source_inflows[link.link_id] = flow
            if link.downstream_node is None:
                supply = _evaluate_flow(
                    self.sink_supplies[link.link_id],
                    time,
                    name=f"sink_supplies[{link.link_id!r}]",
                )
                flow = min(float(link.fd.demand(density[-1])), supply)
                fluxes[link.link_id][-1] = flow
                sink_outflows[link.link_id] = flow

        node_flows: dict[str, NetworkNodeFlow] = {}
        for node in self.junctions:
            incoming_links = [link_by_id[link_id] for link_id in node.incoming_links]
            outgoing_links = [link_by_id[link_id] for link_id in node.outgoing_links]
            raw_demands = np.asarray(
                [
                    link.fd.demand(state[link.link_id][-1])
                    for link in incoming_links
                ],
                dtype=np.float64,
            )
            raw_supplies = np.asarray(
                [
                    link.fd.supply(state[link.link_id][0])
                    for link in outgoing_links
                ],
                dtype=np.float64,
            )
            factors = node.factors_at(time)

            if node.node_type == "one_to_one":
                nominal = min(incoming_links[0].fd.capacity, outgoing_links[0].fd.capacity)
                movement_capacity = factors[0] * nominal
                effective_demands = np.array(
                    [min(raw_demands[0], movement_capacity)], dtype=np.float64
                )
                effective_supplies = np.array(
                    [min(raw_supplies[0], movement_capacity)], dtype=np.float64
                )
                flow = min(float(effective_demands[0]), float(effective_supplies[0]))
                active: list[str] = []
                if np.isclose(flow, raw_demands[0], rtol=1e-12, atol=1e-12):
                    active.append("incoming_demand[0]")
                if np.isclose(flow, raw_supplies[0], rtol=1e-12, atol=1e-12):
                    active.append("outgoing_supply[0]")
                if np.isclose(flow, movement_capacity, rtol=1e-12, atol=1e-12):
                    active.append("movement_capacity[0]")
                result = JunctionFlowResult(
                    incoming_flows=np.array([flow]),
                    outgoing_flows=np.array([flow]),
                    residual=0.0,
                    active_constraints=tuple(active),
                )
            elif node.node_type == "full_fifo_diverge":
                ratios = np.asarray(node.turning_ratios, dtype=np.float64)
                nominal_capacities = np.asarray(
                    [
                        min(ratio * incoming_links[0].fd.capacity, outgoing.fd.capacity)
                        for ratio, outgoing in zip(ratios, outgoing_links, strict=True)
                    ],
                    dtype=np.float64,
                )
                movement_capacities = factors * nominal_capacities
                effective_demands = raw_demands.copy()
                effective_supplies = np.minimum(raw_supplies, movement_capacities)
                result = full_fifo_diverge(
                    float(effective_demands[0]), ratios, effective_supplies
                )
            elif node.node_type == "general_full_fifo":
                effective_demands = raw_demands.copy()
                effective_supplies = raw_supplies.copy()
                result = general_full_fifo_junction(
                    effective_demands,
                    np.asarray(node.turning_ratios, dtype=np.float64),
                    np.asarray(node.priorities, dtype=np.float64),
                    effective_supplies,
                )
            else:  # priority_merge
                nominal_capacities = np.asarray(
                    [
                        min(incoming.fd.capacity, outgoing_links[0].fd.capacity)
                        for incoming in incoming_links
                    ],
                    dtype=np.float64,
                )
                movement_capacities = factors * nominal_capacities
                effective_demands = np.minimum(raw_demands, movement_capacities)
                effective_supplies = raw_supplies.copy()
                result = priority_merge(
                    effective_demands,
                    np.asarray(node.priorities, dtype=np.float64),
                    float(effective_supplies[0]),
                )

            flow_scale = max(
                1.0,
                float(np.sum(result.incoming_flows, dtype=np.float64)),
                float(np.sum(result.outgoing_flows, dtype=np.float64)),
            )
            if abs(result.conservation_residual) > self.mass_balance_tolerance * flow_scale:
                raise RuntimeError(f"node[{node.node_id}] violated node-flow conservation")
            tolerance = 256.0 * np.finfo(np.float64).eps * max(
                1.0,
                *(link.fd.capacity for link in incoming_links),
                *(link.fd.capacity for link in outgoing_links),
            )
            if np.any(result.incoming_flows > raw_demands + tolerance):
                raise RuntimeError(f"node[{node.node_id}] flow exceeded incoming demand")
            if np.any(result.outgoing_flows > raw_supplies + tolerance):
                raise RuntimeError(f"node[{node.node_id}] flow exceeded outgoing supply")

            for link_id, flow in zip(
                node.incoming_links, result.incoming_flows, strict=True
            ):
                fluxes[link_id][-1] = flow
            for link_id, flow in zip(
                node.outgoing_links, result.outgoing_flows, strict=True
            ):
                fluxes[link_id][0] = flow
            node_flows[node.node_id] = NetworkNodeFlow(
                node_id=node.node_id,
                node_type=node.node_type,
                incoming_links=node.incoming_links,
                outgoing_links=node.outgoing_links,
                raw_incoming_demands=raw_demands,
                raw_outgoing_supplies=raw_supplies,
                effective_incoming_demands=effective_demands,
                effective_outgoing_supplies=effective_supplies,
                movement_capacity_factors=factors,
                result=result,
            )

        for link_id, values in fluxes.items():
            if not np.all(np.isfinite(values)) or np.any(values < 0.0):
                raise RuntimeError(f"link[{link_id}] has an unset or invalid interface flow")
        return NetworkFluxResult(
            link_fluxes=fluxes,
            node_flows=node_flows,
            source_inflows=source_inflows,
            sink_outflows=sink_outflows,
        )

    def step(
        self, densities: Mapping[str, ArrayLike], *, time: float = 0.0
    ) -> NetworkStepResult:
        """Advance every link once using one synchronous conservative update."""

        state = self._state(densities)
        flows = self.compute_flows(state, time=time)
        updated: dict[str, NDArray[np.float64]] = {}
        mass_before = 0.0
        mass_after = 0.0
        for link in self.links:
            density = state[link.link_id]
            interface_flows = flows.link_fluxes[link.link_id]
            next_density = density + (self.dt / link.dx) * (
                interface_flows[:-1] - interface_flows[1:]
            )
            tolerance = 256.0 * np.finfo(np.float64).eps * max(1.0, link.fd.jam_density)
            if np.any(next_density < -tolerance) or np.any(
                next_density > link.fd.jam_density + tolerance
            ):
                raise RuntimeError(
                    f"link[{link.link_id}] update left [0, jam_density] despite valid CFL"
                )
            next_density = np.clip(next_density, 0.0, link.fd.jam_density)
            updated[link.link_id] = next_density
            mass_before += float(np.sum(density, dtype=np.float64) * link.dx)
            mass_after += float(np.sum(next_density, dtype=np.float64) * link.dx)

        inflow_mass = self.dt * float(sum(flows.source_inflows.values()))
        outflow_mass = self.dt * float(sum(flows.sink_outflows.values()))
        source_mass = 0.0
        residual = mass_after - mass_before - inflow_mass + outflow_mass - source_mass
        scale = max(1.0, abs(mass_before), abs(mass_after), inflow_mass, outflow_mass)
        if abs(residual) > self.mass_balance_tolerance * scale:
            raise RuntimeError(
                "whole-network mass-balance residual exceeded the configured tolerance"
            )
        return NetworkStepResult(
            densities=updated,
            flows=flows,
            mass_before=mass_before,
            inflow_mass=inflow_mass,
            outflow_mass=outflow_mass,
            source_mass=source_mass,
            mass_after=mass_after,
            balance_residual=float(residual),
        )

    def run(
        self,
        initial_densities: Mapping[str, ArrayLike],
        *,
        steps: int,
        start_time: float = 0.0,
    ) -> NetworkSimulationResult:
        """Run an integer number of steps and retain all auditable histories."""

        if isinstance(steps, (bool, np.bool_)) or not isinstance(steps, (int, np.integer)):
            raise TypeError("steps must be an integer")
        steps = int(steps)
        if steps < 0:
            raise ValueError("steps must be non-negative")
        start_time = float(start_time)
        if not np.isfinite(start_time):
            raise ValueError("start_time must be finite")
        state = self._state(initial_densities)
        times = start_time + self.dt * np.arange(steps + 1, dtype=np.float64)
        density_history = {
            link.link_id: np.empty((steps + 1, link.n_cells), dtype=np.float64)
            for link in self.links
        }
        flux_history = {
            link.link_id: np.empty((steps, link.n_cells + 1), dtype=np.float64)
            for link in self.links
        }
        source_history = {
            link_id: np.empty(steps, dtype=np.float64) for link_id in self.source_demands
        }
        sink_history = {
            link_id: np.empty(steps, dtype=np.float64) for link_id in self.sink_supplies
        }
        for link_id, density in state.items():
            density_history[link_id][0] = density

        initial_mass = sum(
            float(np.sum(state[link.link_id], dtype=np.float64) * link.dx)
            for link in self.links
        )
        cumulative_inflow = 0.0
        cumulative_outflow = 0.0
        cumulative_source = 0.0
        records: list[MassBalanceStep] = []
        node_flow_history: list[Mapping[str, NetworkNodeFlow]] = []
        for index in range(steps):
            result = self.step(state, time=float(times[index]))
            state = {link_id: values.copy() for link_id, values in result.densities.items()}
            for link_id in self.link_ids:
                density_history[link_id][index + 1] = state[link_id]
                flux_history[link_id][index] = result.flows.link_fluxes[link_id]
            for link_id, value in result.flows.source_inflows.items():
                source_history[link_id][index] = value
            for link_id, value in result.flows.sink_outflows.items():
                sink_history[link_id][index] = value
            node_flow_history.append(result.flows.node_flows)
            cumulative_inflow += result.inflow_mass
            cumulative_outflow += result.outflow_mass
            cumulative_source += result.source_mass
            cumulative_residual = (
                result.mass_after
                - initial_mass
                - cumulative_inflow
                + cumulative_outflow
                - cumulative_source
            )
            scale = max(
                1.0,
                abs(initial_mass),
                abs(result.mass_after),
                cumulative_inflow,
                cumulative_outflow,
            )
            if abs(cumulative_residual) > self.mass_balance_tolerance * scale:
                raise RuntimeError("cumulative whole-network mass balance exceeded tolerance")
            records.append(
                MassBalanceStep(
                    step=index,
                    time_start=float(times[index]),
                    time_end=float(times[index + 1]),
                    mass_before=result.mass_before,
                    inflow_mass=result.inflow_mass,
                    outflow_mass=result.outflow_mass,
                    source_mass=result.source_mass,
                    mass_after=result.mass_after,
                    balance_residual=result.balance_residual,
                    cumulative_inflow_mass=cumulative_inflow,
                    cumulative_outflow_mass=cumulative_outflow,
                    cumulative_source_mass=cumulative_source,
                    cumulative_balance_residual=float(cumulative_residual),
                )
            )

        return NetworkSimulationResult(
            times=times,
            link_densities=density_history,
            link_fluxes=flux_history,
            node_flow_history=tuple(node_flow_history),
            source_inflows=source_history,
            sink_outflows=sink_history,
            ledger=MassLedger(initial_mass=initial_mass, steps=tuple(records)),
        )

    def run_for(
        self,
        initial_densities: Mapping[str, ArrayLike],
        *,
        duration: float,
        start_time: float = 0.0,
    ) -> NetworkSimulationResult:
        """Run for a duration that is an integer multiple of ``dt``."""

        duration = float(duration)
        if not np.isfinite(duration) or duration < 0.0:
            raise ValueError("duration must be finite and non-negative")
        raw_steps = duration / self.dt
        steps = int(round(raw_steps))
        tolerance = 64.0 * np.finfo(np.float64).eps * max(1.0, abs(raw_steps))
        if abs(raw_steps - steps) > tolerance:
            raise ValueError("duration must be an integer multiple of dt")
        return self.run(initial_densities, steps=steps, start_time=start_time)
