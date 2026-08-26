"""Conservative cell-transmission solver for small directed networks.

This module is deliberately a narrow T1 verification reference, not a general
traffic assignment package.  It supports one-to-one nodes, one-to-many
full-FIFO diverges, many-to-one priority merges, and single-commodity general
many-to-many full-FIFO nodes.  A standalone partial-FIFO solver exists, but
network nodes still fail closed because they require an integrated,
preregistered lane-group and mutual-restriction contract.
"""

from __future__ import annotations

import math

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Callable, Iterable, Mapping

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

_DURATION_ULPS = 2.0
_MAX_DURATION_STEP_ERROR = 0.125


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


def _finite_scalar(
    value: object,
    *,
    name: str,
    nonnegative: bool = False,
) -> float:
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f'{name} must be a real scalar, not boolean')
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a real scalar") from exc
    if not np.isfinite(result):
        raise ValueError(f"{name} must be finite; got {result!r}")
    if nonnegative and result < 0.0:
        raise ValueError(f"{name} must be non-negative; got {result!r}")
    return result


def _runtime_finite_sum(values: Iterable[float], *, name: str) -> float:
    try:
        result = math.fsum(float(value) for value in values)
    except (OverflowError, TypeError, ValueError) as exc:
        raise RuntimeError(f"{name} overflowed or contained a non-finite value") from exc
    if not math.isfinite(result):
        raise RuntimeError(f"{name} must remain finite")
    return result


def _runtime_finite_product(left: float, right: float, *, name: str) -> float:
    try:
        result = float(left) * float(right)
    except OverflowError as exc:
        raise RuntimeError(f"{name} overflowed") from exc
    if not math.isfinite(result):
        raise RuntimeError(f"{name} must remain finite")
    return result


def _identity_sum(values: Iterable[float], *, name: str) -> float:
    try:
        result = math.fsum(float(value) for value in values)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f'{name} is not representable as a finite float') from exc
    if not math.isfinite(result):
        raise ValueError(f'{name} is not representable as a finite float')
    return result


def _identity_product(left: float, right: float, *, name: str) -> float:
    try:
        result = float(left) * float(right)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f'{name} is not representable as a finite float') from exc
    if not math.isfinite(result):
        raise ValueError(f'{name} is not representable as a finite float')
    return result


def _require_identity(
    observed: float,
    expected: float,
    *,
    name: str,
    absolute_tolerance: float = 0.0,
) -> None:
    magnitude = max(abs(observed), abs(expected))
    tolerance = max(
        8.0 * abs(float(np.spacing(magnitude))),
        8.0 * np.finfo(np.float64).eps * magnitude,
        absolute_tolerance,
    )
    if abs(observed - expected) > tolerance:
        raise ValueError(f'{name} is inconsistent with its defining identity')


def _exceeds_local_bound(
    values: NDArray[np.float64],
    bounds: NDArray[np.float64],
    *,
    operations: int = 1,
) -> NDArray[np.bool_]:
    """Return scale-local exceedances beyond bounded binary64 roundoff."""

    magnitude = np.maximum(np.abs(values), np.abs(bounds))
    predecessor = np.nextafter(magnitude, 0.0)
    units = magnitude - predecessor
    units = np.where(
        magnitude == 0.0,
        float(np.nextafter(0.0, np.inf)),
        units,
    )
    coefficient = float(8 * max(1, operations))
    tolerance = np.maximum(
        coefficient * units,
        coefficient * np.finfo(np.float64).eps * magnitude,
    )
    return values - bounds > tolerance

def _readonly(
    values: ArrayLike,
    *,
    name: str = "array",
    nonnegative: bool = False,
) -> NDArray[np.float64]:
    if _contains_boolean(values):
        raise TypeError(f'{name} must not contain booleans')
    result = np.array(values, dtype=np.float64, copy=True)
    if not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must contain only finite values")
    if nonnegative and np.any(result < 0.0):
        raise ValueError(f"{name} must contain only non-negative values")
    immutable = np.frombuffer(result.tobytes(order='C'), dtype=np.float64)
    return immutable.reshape(result.shape)


def _freeze_array_mapping(
    values: Mapping[str, ArrayLike],
    *,
    name: str = "array_mapping",
    nonnegative: bool = False,
) -> Mapping[str, NDArray[np.float64]]:
    return MappingProxyType(
        {
            key: _readonly(
                value,
                name=f"{name}[{key!r}]",
                nonnegative=nonnegative,
            )
            for key, value in values.items()
        }
    )


def _freeze_float_mapping(
    values: Mapping[str, float],
    *,
    name: str = "float_mapping",
) -> Mapping[str, float]:
    return MappingProxyType(
        {
            key: _finite_scalar(value, name=f"{name}[{key!r}]", nonnegative=True)
            for key, value in values.items()
        }
    )



def _freeze_positive_float_mapping(
    values: Mapping[str, float],
    *,
    name: str,
) -> Mapping[str, float]:
    frozen: dict[str, float] = {}
    for raw_key, raw_value in values.items():
        key = _identifier(raw_key, name=f"{name} key")
        frozen[key] = _positive_finite(raw_value, name=f"{name}[{key!r}]")
    return MappingProxyType(frozen)


def _freeze_positive_integer_mapping(
    values: Mapping[str, int],
    *,
    name: str,
) -> Mapping[str, int]:
    frozen: dict[str, int] = {}
    for raw_key, raw_value in values.items():
        key = _identifier(raw_key, name=f"{name} key")
        if isinstance(raw_value, (bool, np.bool_)) or not isinstance(
            raw_value, (int, np.integer)
        ):
            raise TypeError(f"{name}[{key!r}] must be an integer")
        value = int(raw_value)
        if value < 1:
            raise ValueError(f"{name}[{key!r}] must be strictly positive")
        frozen[key] = value
    return MappingProxyType(frozen)


def _freeze_identifier_set(values: Iterable[str], *, name: str) -> frozenset[str]:
    try:
        raw_values = tuple(values)
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable of link identifiers") from exc
    identifiers = tuple(_identifier(value, name=name) for value in raw_values)
    if len(set(identifiers)) != len(identifiers):
        raise ValueError(f"{name} must not contain duplicate identifiers")
    return frozenset(identifiers)


def _node_arity(
    node_type: str,
    incoming_count: int,
    outgoing_count: int,
    *,
    name: str,
) -> int:
    if node_type == "one_to_one":
        valid = incoming_count == outgoing_count == 1
        movement_count = 1
    elif node_type == "full_fifo_diverge":
        valid = incoming_count == 1 and outgoing_count >= 2
        movement_count = outgoing_count
    elif node_type == "priority_merge":
        valid = incoming_count >= 2 and outgoing_count == 1
        movement_count = incoming_count
    elif node_type == "general_full_fifo":
        valid = incoming_count >= 2 and outgoing_count >= 2
        movement_count = incoming_count * outgoing_count
    else:
        raise ValueError(f"{name} has unsupported node_type {node_type!r}")
    if not valid:
        raise ValueError(f"{name} link tuple arity is inconsistent with node_type")
    return movement_count


def _freeze_link_endpoints(
    values: Mapping[str, tuple[str | None, str | None]],
) -> Mapping[str, tuple[str | None, str | None]]:
    frozen: dict[str, tuple[str | None, str | None]] = {}
    for raw_link_id, raw_endpoints in values.items():
        link_id = _identifier(raw_link_id, name="link_endpoints key")
        if not isinstance(raw_endpoints, tuple) or len(raw_endpoints) != 2:
            raise TypeError(
                f"link_endpoints[{link_id!r}] must be an (upstream, downstream) tuple"
            )
        raw_upstream, raw_downstream = raw_endpoints
        upstream = (
            None
            if raw_upstream is None
            else _identifier(raw_upstream, name=f"link_endpoints[{link_id!r}].upstream")
        )
        downstream = (
            None
            if raw_downstream is None
            else _identifier(
                raw_downstream,
                name=f"link_endpoints[{link_id!r}].downstream",
            )
        )
        if upstream is None and downstream is None:
            raise ValueError(f"link_endpoints[{link_id!r}] cannot be external at both ends")
        if upstream is not None and upstream == downstream:
            raise ValueError(f"link_endpoints[{link_id!r}] cannot form a self-loop")
        frozen[link_id] = (upstream, downstream)
    return MappingProxyType(frozen)


def _freeze_node_topology(
    values: Mapping[str, tuple[str, tuple[str, ...], tuple[str, ...]]],
) -> Mapping[str, tuple[str, tuple[str, ...], tuple[str, ...]]]:
    frozen: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {}
    for raw_node_id, raw_specification in values.items():
        node_id = _identifier(raw_node_id, name="node_topology key")
        if not isinstance(raw_specification, tuple) or len(raw_specification) != 3:
            raise TypeError(
                f"node_topology[{node_id!r}] must be a "
                "(node_type, incoming_links, outgoing_links) tuple"
            )
        raw_node_type, raw_incoming, raw_outgoing = raw_specification
        node_type = _identifier(
            raw_node_type,
            name=f"node_topology[{node_id!r}].node_type",
        )
        if not isinstance(raw_incoming, tuple) or not isinstance(raw_outgoing, tuple):
            raise TypeError(
                f"node_topology[{node_id!r}] link collections must be tuples"
            )
        incoming = tuple(
            _identifier(value, name=f"node_topology[{node_id!r}].incoming_links")
            for value in raw_incoming
        )
        outgoing = tuple(
            _identifier(value, name=f"node_topology[{node_id!r}].outgoing_links")
            for value in raw_outgoing
        )
        if len(set(incoming)) != len(incoming) or len(set(outgoing)) != len(outgoing):
            raise ValueError(f"node_topology[{node_id!r}] link tuples contain duplicates")
        if set(incoming) & set(outgoing):
            raise ValueError(
                f"node_topology[{node_id!r}] cannot use a link in both directions"
            )
        _node_arity(
            node_type,
            len(incoming),
            len(outgoing),
            name=f"node_topology[{node_id!r}]",
        )
        frozen[node_id] = (node_type, incoming, outgoing)
    return MappingProxyType(frozen)


def _validate_topology_incidence(
    *,
    link_endpoints: Mapping[str, tuple[str | None, str | None]],
    node_topology: Mapping[str, tuple[str, tuple[str, ...], tuple[str, ...]]],
    source_link_ids: frozenset[str],
    sink_link_ids: frozenset[str],
) -> None:
    link_ids = set(link_endpoints)
    node_ids = set(node_topology)
    inferred_sources = {
        link_id for link_id, (upstream, _) in link_endpoints.items() if upstream is None
    }
    inferred_sinks = {
        link_id for link_id, (_, downstream) in link_endpoints.items() if downstream is None
    }
    if not inferred_sources or not inferred_sinks:
        raise ValueError(
            "result topology requires at least one external source and one external sink"
        )
    if source_link_ids != inferred_sources:
        raise ValueError(
            "source_link_ids must exactly match links with external upstream endpoints"
        )
    if sink_link_ids != inferred_sinks:
        raise ValueError(
            "sink_link_ids must exactly match links with external downstream endpoints"
        )
    for link_id, (upstream, downstream) in link_endpoints.items():
        if upstream is not None and upstream not in node_ids:
            raise ValueError(f"link_endpoints[{link_id!r}] references unknown upstream node")
        if downstream is not None and downstream not in node_ids:
            raise ValueError(f"link_endpoints[{link_id!r}] references unknown downstream node")
    for node_id, (_, incoming, outgoing) in node_topology.items():
        if not set(incoming).issubset(link_ids) or not set(outgoing).issubset(link_ids):
            raise ValueError(f"node_topology[{node_id!r}] references unknown links")
        expected_incoming = {
            link_id
            for link_id, (_, downstream) in link_endpoints.items()
            if downstream == node_id
        }
        expected_outgoing = {
            link_id
            for link_id, (upstream, _) in link_endpoints.items()
            if upstream == node_id
        }
        if set(incoming) != expected_incoming or set(outgoing) != expected_outgoing:
            raise ValueError(
                f"node_topology[{node_id!r}] incidence disagrees with link_endpoints"
            )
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
        dx = length / n_cells
        if not np.isfinite(dx) or dx <= 0.0:
            raise ValueError(
                f"link[{link_id}].dx must be representable as a finite, "
                "strictly positive float"
            )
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
        node_id = _identifier(self.node_id, name="node_id")
        node_type = _identifier(self.node_type, name=f"node[{node_id}].node_type")
        if not isinstance(self.incoming_links, tuple) or not isinstance(
            self.outgoing_links, tuple
        ):
            raise TypeError("incoming_links and outgoing_links must be tuples")
        incoming = tuple(
            _identifier(value, name=f"node[{node_id}].incoming_links")
            for value in self.incoming_links
        )
        outgoing = tuple(
            _identifier(value, name=f"node[{node_id}].outgoing_links")
            for value in self.outgoing_links
        )
        if len(set(incoming)) != len(incoming) or len(set(outgoing)) != len(outgoing):
            raise ValueError(f"node[{node_id}] link tuples must not contain duplicates")
        if set(incoming) & set(outgoing):
            raise ValueError(f"node[{node_id}] cannot use a link in both directions")
        movement_count = _node_arity(
            node_type,
            len(incoming),
            len(outgoing),
            name=f"node[{node_id}]",
        )
        if not isinstance(self.result, (JunctionFlowResult, GeneralJunctionFlowResult)):
            raise TypeError("result must be a validated junction-flow result")
        # Outer records may receive objects forged around a frozen dataclass's
        # constructor, so re-run the nested result's complete value validation.
        self.result.__post_init__()

        raw_incoming = _readonly(
            self.raw_incoming_demands,
            name="raw_incoming_demands",
            nonnegative=True,
        )
        raw_outgoing = _readonly(
            self.raw_outgoing_supplies,
            name="raw_outgoing_supplies",
            nonnegative=True,
        )
        effective_incoming = _readonly(
            self.effective_incoming_demands,
            name="effective_incoming_demands",
            nonnegative=True,
        )
        effective_outgoing = _readonly(
            self.effective_outgoing_supplies,
            name="effective_outgoing_supplies",
            nonnegative=True,
        )
        factors = _readonly(
            self.movement_capacity_factors,
            name="movement_capacity_factors",
            nonnegative=True,
        )
        expected_incoming_shape = (len(incoming),)
        expected_outgoing_shape = (len(outgoing),)
        for field_name, values, expected_shape in (
            ("raw_incoming_demands", raw_incoming, expected_incoming_shape),
            ("effective_incoming_demands", effective_incoming, expected_incoming_shape),
            ("raw_outgoing_supplies", raw_outgoing, expected_outgoing_shape),
            ("effective_outgoing_supplies", effective_outgoing, expected_outgoing_shape),
        ):
            if values.shape != expected_shape:
                raise ValueError(
                    f"{field_name} shape must match the node's corresponding link tuple"
                )
        if factors.shape != (movement_count,):
            raise ValueError(
                "movement_capacity_factors shape must match the node movement count"
            )
        if np.any(factors > 1.0):
            raise ValueError("movement_capacity_factors must lie in [0, 1]")
        if np.any(effective_incoming > raw_incoming):
            raise ValueError("effective incoming demands cannot exceed raw demands")
        if np.any(effective_outgoing > raw_outgoing):
            raise ValueError("effective outgoing supplies cannot exceed raw supplies")

        if node_type == "general_full_fifo":
            if not isinstance(self.result, GeneralJunctionFlowResult):
                raise TypeError("general_full_fifo requires GeneralJunctionFlowResult")
            if self.result.movement_flows.shape != (len(incoming), len(outgoing)):
                raise ValueError("movement_flows shape must match the node topology")
            if not np.array_equal(effective_incoming, raw_incoming) or not np.array_equal(
                effective_outgoing, raw_outgoing
            ):
                raise ValueError("general_full_fifo effective bounds must equal raw bounds")
            if not np.all(factors == 1.0):
                raise ValueError(
                    "general_full_fifo movement_capacity_factors must equal one"
                )
        else:
            if not isinstance(self.result, JunctionFlowResult):
                raise TypeError(f"{node_type} requires JunctionFlowResult")
            if node_type == "full_fifo_diverge":
                if not np.array_equal(effective_incoming, raw_incoming):
                    raise ValueError(
                        "full_fifo_diverge effective demand must equal raw demand"
                    )
                if np.any((factors == 0.0) & (effective_outgoing != 0.0)):
                    raise ValueError(
                        "zero diverge capacity factors require zero effective supply"
                    )
            elif node_type == "priority_merge":
                if not np.array_equal(effective_outgoing, raw_outgoing):
                    raise ValueError(
                        "priority_merge effective supply must equal raw supply"
                    )
                if np.any((factors == 0.0) & (effective_incoming != 0.0)):
                    raise ValueError(
                        "zero merge capacity factors require zero effective demand"
                    )
            else:  # one_to_one
                if factors[0] == 0.0 and (
                    effective_incoming[0] != 0.0 or effective_outgoing[0] != 0.0
                ):
                    raise ValueError(
                        "a zero one_to_one capacity factor requires zero effective bounds"
                    )

        if self.result.incoming_flows.shape != expected_incoming_shape:
            raise ValueError("result incoming flow shape must match incoming_links")
        if self.result.outgoing_flows.shape != expected_outgoing_shape:
            raise ValueError("result outgoing flow shape must match outgoing_links")
        if np.any(
            _exceeds_local_bound(
                self.result.incoming_flows,
                effective_incoming,
                operations=len(outgoing),
            )
        ):
            raise ValueError("result incoming flows exceed effective incoming demands")
        if np.any(
            _exceeds_local_bound(
                self.result.outgoing_flows,
                effective_outgoing,
                operations=len(incoming),
            )
        ):
            raise ValueError("result outgoing flows exceed effective outgoing supplies")

        object.__setattr__(self, "node_id", node_id)
        object.__setattr__(self, "node_type", node_type)
        object.__setattr__(self, "incoming_links", incoming)
        object.__setattr__(self, "outgoing_links", outgoing)
        object.__setattr__(self, "raw_incoming_demands", raw_incoming)
        object.__setattr__(self, "raw_outgoing_supplies", raw_outgoing)
        object.__setattr__(self, "effective_incoming_demands", effective_incoming)
        object.__setattr__(self, "effective_outgoing_supplies", effective_outgoing)
        object.__setattr__(self, "movement_capacity_factors", factors)


def _validate_node_flow_binding(
    record: NetworkNodeFlow,
    *,
    mapping_node_id: str,
    topology: tuple[str, tuple[str, ...], tuple[str, ...]],
    link_fluxes: Mapping[str, NDArray[np.float64]],
) -> None:
    if not isinstance(record, NetworkNodeFlow):
        raise TypeError("node flow mappings must contain only NetworkNodeFlow records")
    record.__post_init__()
    node_type, incoming_links, outgoing_links = topology
    if record.node_id != mapping_node_id:
        raise ValueError("node flow mapping key must exactly match record.node_id")
    if (
        record.node_type != node_type
        or record.incoming_links != incoming_links
        or record.outgoing_links != outgoing_links
    ):
        raise ValueError(
            f"node flow record {mapping_node_id!r} disagrees with node_topology"
        )
    for index, link_id in enumerate(incoming_links):
        if float(record.result.incoming_flows[index]) != float(link_fluxes[link_id][-1]):
            raise ValueError(
                f"node flow {mapping_node_id!r} incoming result disagrees with "
                f"link_fluxes[{link_id!r}] downstream endpoint"
            )
    for index, link_id in enumerate(outgoing_links):
        if float(record.result.outgoing_flows[index]) != float(link_fluxes[link_id][0]):
            raise ValueError(
                f"node flow {mapping_node_id!r} outgoing result disagrees with "
                f"link_fluxes[{link_id!r}] upstream endpoint"
            )

@dataclass(frozen=True, slots=True)
class NetworkFluxResult:
    """All link and boundary flows before an explicit state update."""

    link_fluxes: Mapping[str, NDArray[np.float64]]
    node_flows: Mapping[str, NetworkNodeFlow]
    source_inflows: Mapping[str, float]
    sink_outflows: Mapping[str, float]
    link_endpoints: Mapping[str, tuple[str | None, str | None]]
    node_topology: Mapping[str, tuple[str, tuple[str, ...], tuple[str, ...]]]
    source_link_ids: frozenset[str]
    sink_link_ids: frozenset[str]

    def __post_init__(self) -> None:
        link_fluxes = _freeze_array_mapping(
            self.link_fluxes,
            name="link_fluxes",
            nonnegative=True,
        )
        link_endpoints = _freeze_link_endpoints(self.link_endpoints)
        node_topology = _freeze_node_topology(self.node_topology)
        source_link_ids = _freeze_identifier_set(
            self.source_link_ids,
            name="source_link_ids",
        )
        sink_link_ids = _freeze_identifier_set(
            self.sink_link_ids,
            name="sink_link_ids",
        )
        source_inflows = _freeze_float_mapping(
            self.source_inflows,
            name="source_inflows",
        )
        sink_outflows = _freeze_float_mapping(
            self.sink_outflows,
            name="sink_outflows",
        )
        try:
            node_flows = dict(self.node_flows)
        except (TypeError, ValueError) as exc:
            raise TypeError("node_flows must be a mapping") from exc

        if not link_endpoints or not node_topology:
            raise ValueError("network flow topology mappings must not be empty")
        if set(link_fluxes) != set(link_endpoints):
            raise ValueError("link_fluxes keys must exactly match link_endpoints")
        for link_id, values in link_fluxes.items():
            if values.ndim != 1 or values.size < 2:
                raise ValueError(
                    f"link_fluxes[{link_id!r}] must be a one-dimensional interface array"
                )
        _validate_topology_incidence(
            link_endpoints=link_endpoints,
            node_topology=node_topology,
            source_link_ids=source_link_ids,
            sink_link_ids=sink_link_ids,
        )
        if set(node_flows) != set(node_topology):
            raise ValueError("node_flows keys must exactly match node_topology")
        if set(source_inflows) != source_link_ids:
            raise ValueError("source_inflows keys must exactly match source_link_ids")
        if set(sink_outflows) != sink_link_ids:
            raise ValueError("sink_outflows keys must exactly match sink_link_ids")

        for node_id, record in node_flows.items():
            _validate_node_flow_binding(
                record,
                mapping_node_id=node_id,
                topology=node_topology[node_id],
                link_fluxes=link_fluxes,
            )
        for link_id, value in source_inflows.items():
            if value != float(link_fluxes[link_id][0]):
                raise ValueError(
                    f"source_inflows[{link_id!r}] disagrees with upstream boundary flux"
                )
        for link_id, value in sink_outflows.items():
            if value != float(link_fluxes[link_id][-1]):
                raise ValueError(
                    f"sink_outflows[{link_id!r}] disagrees with downstream boundary flux"
                )

        object.__setattr__(self, "link_fluxes", link_fluxes)
        object.__setattr__(self, "node_flows", MappingProxyType(node_flows))
        object.__setattr__(self, "source_inflows", source_inflows)
        object.__setattr__(self, "sink_outflows", sink_outflows)
        object.__setattr__(self, "link_endpoints", link_endpoints)
        object.__setattr__(self, "node_topology", node_topology)
        object.__setattr__(self, "source_link_ids", source_link_ids)
        object.__setattr__(self, "sink_link_ids", sink_link_ids)

@dataclass(frozen=True, slots=True)
class NetworkStepResult:
    """One conservative network update and its uncumulated mass account."""

    densities: Mapping[str, NDArray[np.float64]]
    flows: NetworkFluxResult
    dt: float
    link_cell_counts: Mapping[str, int]
    link_cell_widths: Mapping[str, float]
    mass_before: float
    inflow_mass: float
    outflow_mass: float
    source_mass: float
    mass_after: float
    balance_residual: float

    def __post_init__(self) -> None:
        if not isinstance(self.flows, NetworkFluxResult):
            raise TypeError("flows must be a NetworkFluxResult")
        # Fail closed if a caller forged a nested frozen result around its
        # constructor, then presented it to this outer accounting record.
        self.flows.__post_init__()
        densities = _freeze_array_mapping(
            self.densities,
            name="densities",
            nonnegative=True,
        )
        dt = _positive_finite(self.dt, name="dt")
        cell_counts = _freeze_positive_integer_mapping(
            self.link_cell_counts,
            name="link_cell_counts",
        )
        cell_widths = _freeze_positive_float_mapping(
            self.link_cell_widths,
            name="link_cell_widths",
        )
        link_keys = set(densities)
        if set(self.flows.link_fluxes) != link_keys:
            raise ValueError("densities and flows.link_fluxes keys must exactly match")
        if set(cell_counts) != link_keys or set(cell_widths) != link_keys:
            raise ValueError(
                "link_cell_counts and link_cell_widths keys must exactly match densities"
            )
        for link_id, density in densities.items():
            if density.ndim != 1 or density.size == 0:
                raise ValueError(
                    f"densities[{link_id!r}] must be a non-empty one-dimensional array"
                )
            if cell_counts[link_id] < 2 or density.size != cell_counts[link_id]:
                raise ValueError(
                    f"densities[{link_id!r}] size must equal a link_cell_counts "
                    "value of at least two"
                )
            flux = self.flows.link_fluxes[link_id]
            if flux.ndim != 1 or flux.size != density.size + 1:
                raise ValueError(
                    f"flows.link_fluxes[{link_id!r}] must be one-dimensional "
                    "with density size plus one"
                )

        scalars: dict[str, float] = {}
        for name in (
            "mass_before",
            "inflow_mass",
            "outflow_mass",
            "source_mass",
            "mass_after",
        ):
            scalars[name] = _finite_scalar(
                getattr(self, name),
                name=name,
                nonnegative=True,
            )
        if scalars["source_mass"] != 0.0:
            raise ValueError("source_mass must equal zero for conservative network steps")
        residual = _finite_scalar(self.balance_residual, name="balance_residual")

        expected_mass_after = _identity_sum(
            (
                _identity_sum(
                    (
                        _identity_product(
                            float(value),
                            cell_widths[link_id],
                            name=f"densities[{link_id!r}] cell mass",
                        )
                        for value in density
                    ),
                    name=f"densities[{link_id!r}] mass",
                )
                for link_id, density in densities.items()
            ),
            name="mass_after density identity",
        )
        expected_inflow_mass = _identity_sum(
            (
                _identity_product(
                    dt,
                    value,
                    name=f"source_inflows[{link_id!r}] mass",
                )
                for link_id, value in self.flows.source_inflows.items()
            ),
            name="inflow_mass boundary identity",
        )
        expected_outflow_mass = _identity_sum(
            (
                _identity_product(
                    dt,
                    value,
                    name=f"sink_outflows[{link_id!r}] mass",
                )
                for link_id, value in self.flows.sink_outflows.items()
            ),
            name="outflow_mass boundary identity",
        )
        for field_name, expected in (
            ("mass_after", expected_mass_after),
            ("inflow_mass", expected_inflow_mass),
            ("outflow_mass", expected_outflow_mass),
        ):
            _require_identity(
                scalars[field_name],
                expected,
                name=field_name,
            )

        expected_residual = _identity_sum(
            (
                scalars["mass_after"],
                -scalars["mass_before"],
                -scalars["inflow_mass"],
                scalars["outflow_mass"],
                -scalars["source_mass"],
            ),
            name="balance_residual identity",
        )
        _require_identity(
            residual,
            expected_residual,
            name="balance_residual",
        )

        object.__setattr__(self, "densities", densities)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "link_cell_counts", cell_counts)
        object.__setattr__(self, "link_cell_widths", cell_widths)
        for name, value in scalars.items():
            object.__setattr__(self, name, value)
        object.__setattr__(self, "balance_residual", residual)

def _validate_mass_ledger_fields(ledger: MassLedger) -> None:
    if not isinstance(ledger, MassLedger):
        raise TypeError("ledger must be a MassLedger")
    _finite_scalar(ledger.initial_mass, name="ledger.initial_mass", nonnegative=True)
    nonnegative_fields = (
        "mass_before",
        "inflow_mass",
        "outflow_mass",
        "source_mass",
        "mass_after",
        "cumulative_inflow_mass",
        "cumulative_outflow_mass",
        "cumulative_source_mass",
    )
    signed_fields = ("time_start", "time_end", "balance_residual", "cumulative_balance_residual")
    for index, record in enumerate(ledger.steps):
        if not isinstance(record, MassBalanceStep):
            raise TypeError(f"ledger.steps[{index}] must be a MassBalanceStep")
        for field_name in nonnegative_fields:
            _finite_scalar(
                getattr(record, field_name),
                name=f"ledger.steps[{index}].{field_name}",
                nonnegative=True,
            )
        for field_name in signed_fields:
            _finite_scalar(
                getattr(record, field_name),
                name=f"ledger.steps[{index}].{field_name}",
            )


def _validate_mass_ledger(
    ledger: MassLedger,
    *,
    times: NDArray[np.float64],
) -> None:
    _validate_mass_ledger_fields(ledger)
    initial_mass = float(ledger.initial_mass)
    try:
        records = tuple(ledger.steps)
    except TypeError as exc:
        raise TypeError(
            'ledger.steps must be an iterable of MassBalanceStep records'
        ) from exc
    horizon = times.size - 1
    if len(records) != horizon:
        raise ValueError('ledger.steps length must equal the simulation horizon')

    previous_mass_after = initial_mass
    cumulative_inflow = 0.0
    cumulative_outflow = 0.0
    cumulative_source = 0.0
    for index, record in enumerate(records):
        if isinstance(record.step, (bool, np.bool_)) or not isinstance(
            record.step,
            (int, np.integer),
        ):
            raise TypeError(f'ledger.steps[{index}].step must be an integer')
        if int(record.step) != index:
            raise ValueError(
                'ledger step indices must equal their chronological positions'
            )
        if record.time_start != float(times[index]) or record.time_end != float(
            times[index + 1]
        ):
            raise ValueError(
                'ledger step times must exactly match the simulation time grid'
            )
        _require_identity(
            record.mass_before,
            previous_mass_after,
            name='ledger mass_before versus preceding mass_after',
        )

        expected_residual = _identity_sum(
            (
                record.mass_after,
                -record.mass_before,
                -record.inflow_mass,
                record.outflow_mass,
                -record.source_mass,
            ),
            name=f'ledger.steps[{index}].balance_residual identity',
        )
        _require_identity(
            record.balance_residual,
            expected_residual,
            name=f'ledger.steps[{index}].balance_residual',
        )

        cumulative_inflow = _identity_sum(
            (cumulative_inflow, record.inflow_mass),
            name=f'ledger.steps[{index}].cumulative_inflow_mass recurrence',
        )
        cumulative_outflow = _identity_sum(
            (cumulative_outflow, record.outflow_mass),
            name=f'ledger.steps[{index}].cumulative_outflow_mass recurrence',
        )
        cumulative_source = _identity_sum(
            (cumulative_source, record.source_mass),
            name=f'ledger.steps[{index}].cumulative_source_mass recurrence',
        )
        _require_identity(
            record.cumulative_inflow_mass,
            cumulative_inflow,
            name=f'ledger.steps[{index}].cumulative_inflow_mass',
        )
        _require_identity(
            record.cumulative_outflow_mass,
            cumulative_outflow,
            name=f'ledger.steps[{index}].cumulative_outflow_mass',
        )
        _require_identity(
            record.cumulative_source_mass,
            cumulative_source,
            name=f'ledger.steps[{index}].cumulative_source_mass',
        )

        expected_cumulative_residual = _identity_sum(
            (
                record.mass_after,
                -initial_mass,
                -cumulative_inflow,
                cumulative_outflow,
                -cumulative_source,
            ),
            name=f'ledger.steps[{index}].cumulative_balance_residual identity',
        )
        _require_identity(
            record.cumulative_balance_residual,
            expected_cumulative_residual,
            name=f'ledger.steps[{index}].cumulative_balance_residual',
        )
        previous_mass_after = record.mass_after


def _validate_boundary_mass_ledger(
    ledger: MassLedger,
    *,
    dt: float,
    source_inflows: Mapping[str, NDArray[np.float64]],
    sink_outflows: Mapping[str, NDArray[np.float64]],
) -> None:
    """Bind boundary mass to configured step duration, not timestamp ULPs."""

    for index, record in enumerate(ledger.steps):
        expected_inflow_mass = _identity_sum(
            (
                _identity_product(
                    dt,
                    float(history[index]),
                    name=(
                        f"source_inflows[{link_id!r}][{index}] configured-dt mass"
                    ),
                )
                for link_id, history in source_inflows.items()
            ),
            name=f"ledger.steps[{index}].inflow_mass boundary identity",
        )
        expected_outflow_mass = _identity_sum(
            (
                _identity_product(
                    dt,
                    float(history[index]),
                    name=(
                        f"sink_outflows[{link_id!r}][{index}] configured-dt mass"
                    ),
                )
                for link_id, history in sink_outflows.items()
            ),
            name=f"ledger.steps[{index}].outflow_mass boundary identity",
        )
        _require_identity(
            record.inflow_mass,
            expected_inflow_mass,
            name=f"ledger.steps[{index}].inflow_mass versus boundary flow history",
        )
        _require_identity(
            record.outflow_mass,
            expected_outflow_mass,
            name=f"ledger.steps[{index}].outflow_mass versus boundary flow history",
        )

@dataclass(frozen=True, slots=True)
class NetworkSimulationResult:
    """Full state/flow histories plus immutable topology and mass evidence."""

    times: NDArray[np.float64]
    link_densities: Mapping[str, NDArray[np.float64]]
    link_fluxes: Mapping[str, NDArray[np.float64]]
    node_flow_history: tuple[Mapping[str, NetworkNodeFlow], ...]
    source_inflows: Mapping[str, NDArray[np.float64]]
    sink_outflows: Mapping[str, NDArray[np.float64]]
    ledger: MassLedger
    dt: float
    link_cell_counts: Mapping[str, int]
    link_cell_widths: Mapping[str, float]
    link_endpoints: Mapping[str, tuple[str | None, str | None]]
    node_topology: Mapping[str, tuple[str, tuple[str, ...], tuple[str, ...]]]
    source_link_ids: frozenset[str]
    sink_link_ids: frozenset[str]

    def __post_init__(self) -> None:
        dt = _positive_finite(self.dt, name="dt")
        times = _readonly(self.times, name="times")
        if times.ndim != 1 or times.size == 0:
            raise ValueError("times must be a non-empty one-dimensional array")
        if times.size > 1 and np.any(times[1:] <= times[:-1]):
            raise ValueError("times must be strictly increasing")
        with np.errstate(over="ignore", invalid="ignore"):
            canonical_times = times[0] + dt * np.arange(times.size, dtype=np.float64)
        if not np.all(np.isfinite(canonical_times)) or not np.array_equal(
            times, canonical_times
        ):
            raise ValueError("times must exactly match the configured dt grid")
        _validate_mass_ledger(self.ledger, times=times)

        link_densities = _freeze_array_mapping(
            self.link_densities,
            name="link_densities",
            nonnegative=True,
        )
        link_fluxes = _freeze_array_mapping(
            self.link_fluxes,
            name="link_fluxes",
            nonnegative=True,
        )
        source_inflows = _freeze_array_mapping(
            self.source_inflows,
            name="source_inflows",
            nonnegative=True,
        )
        sink_outflows = _freeze_array_mapping(
            self.sink_outflows,
            name="sink_outflows",
            nonnegative=True,
        )
        cell_counts = _freeze_positive_integer_mapping(
            self.link_cell_counts,
            name="link_cell_counts",
        )
        cell_widths = _freeze_positive_float_mapping(
            self.link_cell_widths,
            name="link_cell_widths",
        )
        link_endpoints = _freeze_link_endpoints(self.link_endpoints)
        node_topology = _freeze_node_topology(self.node_topology)
        source_link_ids = _freeze_identifier_set(
            self.source_link_ids,
            name="source_link_ids",
        )
        sink_link_ids = _freeze_identifier_set(
            self.sink_link_ids,
            name="sink_link_ids",
        )
        if not link_endpoints or not node_topology:
            raise ValueError("simulation topology mappings must not be empty")
        _validate_topology_incidence(
            link_endpoints=link_endpoints,
            node_topology=node_topology,
            source_link_ids=source_link_ids,
            sink_link_ids=sink_link_ids,
        )

        horizon = times.size - 1
        link_keys = set(link_densities)
        if link_keys != set(link_endpoints):
            raise ValueError("link_densities keys must exactly match link_endpoints")
        if set(link_fluxes) != link_keys:
            raise ValueError("link_densities and link_fluxes keys must exactly match")
        if set(cell_counts) != link_keys or set(cell_widths) != link_keys:
            raise ValueError(
                "link cell metadata keys must exactly match link history keys"
            )
        if set(source_inflows) != source_link_ids:
            raise ValueError("source_inflows keys must exactly match source_link_ids")
        if set(sink_outflows) != sink_link_ids:
            raise ValueError("sink_outflows keys must exactly match sink_link_ids")

        for link_id, history in link_densities.items():
            if history.ndim != 2 or history.shape[0] != times.size:
                raise ValueError(
                    f"link_densities[{link_id!r}] first dimension must equal len(times)"
                )
            if history.shape[1] == 0:
                raise ValueError(
                    f"link_densities[{link_id!r}] must contain at least one cell"
                )
            if cell_counts[link_id] < 2 or history.shape[1] != cell_counts[link_id]:
                raise ValueError(
                    f"link_densities[{link_id!r}] second dimension must equal "
                    "the topology cell count of at least two"
                )
        for link_id, history in link_fluxes.items():
            if history.ndim != 2 or history.shape[0] != horizon:
                raise ValueError(
                    f"link_fluxes[{link_id!r}] first dimension must equal "
                    "the simulation horizon"
                )
            if history.shape[1] != cell_counts[link_id] + 1:
                raise ValueError(
                    f"link_fluxes[{link_id!r}] second dimension must equal "
                    "the topology cell count plus one"
                )
        for mapping_name, histories in (
            ("source_inflows", source_inflows),
            ("sink_outflows", sink_outflows),
        ):
            for link_id, history in histories.items():
                if history.ndim != 1 or history.shape[0] != horizon:
                    raise ValueError(
                        f"{mapping_name}[{link_id!r}] length must equal "
                        "the simulation horizon"
                    )
        for link_id, history in source_inflows.items():
            boundary_flux = link_fluxes[link_id][:, 0]
            if not np.array_equal(history, boundary_flux):
                raise ValueError(
                    f"source_inflows[{link_id!r}] disagrees with upstream "
                    "link flux history"
                )
        for link_id, history in sink_outflows.items():
            boundary_flux = link_fluxes[link_id][:, -1]
            if not np.array_equal(history, boundary_flux):
                raise ValueError(
                    f"sink_outflows[{link_id!r}] disagrees with downstream "
                    "link flux history"
                )

        if len(self.node_flow_history) != horizon:
            raise ValueError("node_flow_history length must equal the simulation horizon")
        frozen_node_history: list[Mapping[str, NetworkNodeFlow]] = []
        for index, step in enumerate(self.node_flow_history):
            try:
                records = dict(step)
            except (TypeError, ValueError) as exc:
                raise TypeError(
                    f"node_flow_history[{index}] must be a mapping"
                ) from exc
            if set(records) != set(node_topology):
                raise ValueError(
                    f"node_flow_history[{index}] mapping keys must be identical to node_topology"
                )
            step_fluxes = {
                link_id: history[index] for link_id, history in link_fluxes.items()
            }
            for node_id, record in records.items():
                _validate_node_flow_binding(
                    record,
                    mapping_node_id=node_id,
                    topology=node_topology[node_id],
                    link_fluxes=step_fluxes,
                )
            frozen_node_history.append(MappingProxyType(records))

        def density_mass(time_index: int) -> float:
            return _identity_sum(
                (
                    _identity_sum(
                        (
                            _identity_product(
                                float(value),
                                cell_widths[link_id],
                                name=(
                                    f"link_densities[{link_id!r}]"
                                    f"[{time_index}] cell mass"
                                ),
                            )
                            for value in history[time_index]
                        ),
                        name=f"link_densities[{link_id!r}][{time_index}] mass",
                    )
                    for link_id, history in link_densities.items()
                ),
                name=f"whole-network density mass at time index {time_index}",
            )

        _require_identity(
            float(self.ledger.initial_mass),
            density_mass(0),
            name="ledger.initial_mass versus density histories",
        )
        _validate_boundary_mass_ledger(
            self.ledger,
            dt=dt,
            source_inflows=source_inflows,
            sink_outflows=sink_outflows,
        )
        for index, record in enumerate(self.ledger.steps):
            _require_identity(
                record.mass_before,
                density_mass(index),
                name=f"ledger.steps[{index}].mass_before versus density histories",
            )
            _require_identity(
                record.mass_after,
                density_mass(index + 1),
                name=f"ledger.steps[{index}].mass_after versus density histories",
            )
            if record.source_mass != 0.0:
                raise ValueError(
                    f"ledger.steps[{index}].source_mass must equal zero"
                )

        object.__setattr__(self, "times", times)
        object.__setattr__(self, "link_densities", link_densities)
        object.__setattr__(self, "link_fluxes", link_fluxes)
        object.__setattr__(self, "node_flow_history", tuple(frozen_node_history))
        object.__setattr__(self, "source_inflows", source_inflows)
        object.__setattr__(self, "sink_outflows", sink_outflows)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "link_cell_counts", cell_counts)
        object.__setattr__(self, "link_cell_widths", cell_widths)
        object.__setattr__(self, "link_endpoints", link_endpoints)
        object.__setattr__(self, "node_topology", node_topology)
        object.__setattr__(self, "source_link_ids", source_link_ids)
        object.__setattr__(self, "sink_link_ids", sink_link_ids)

    @property
    def final_density(self) -> Mapping[str, NDArray[np.float64]]:
        return _freeze_array_mapping(
            {link_id: history[-1] for link_id, history in self.link_densities.items()}
        )

@dataclass(frozen=True, slots=True)
class SynchronousNetworkCTM:
    """Synchronous conservative CTM for a fully specified small network.

    External boundary signals are mandatory and keyed by external source/sink
    link identifiers.  This prevents an omitted boundary from silently behaving
    as an unbounded reservoir.  All link CFL constraints, endpoint incidence,
    source-to-sink reachability, optional acyclicity, state invariants, node
    conservation, and mass balance are checked fail-closed.  Cyclic networks
    remain explicit and synchronous: every interface uses the same pre-step
    state, with no hidden within-step fixed-point iteration.
    """

    links: tuple[NetworkLink, ...]
    junctions: tuple[NetworkJunction, ...]
    dt: float
    source_demands: Mapping[str, FlowSignal]
    sink_supplies: Mapping[str, FlowSignal]
    mass_balance_tolerance: float = 1.0e-12
    require_acyclic: bool = False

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

        if not isinstance(self.require_acyclic, (bool, np.bool_)):
            raise TypeError("require_acyclic must be boolean")
        require_acyclic = bool(self.require_acyclic)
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
                "a network requires at least one external source and one external sink"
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
        if require_acyclic and len(topological_order) != len(node_ids):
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
        object.__setattr__(self, "require_acyclic", require_acyclic)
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

        time = _finite_scalar(time, name="time")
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
                flow = min(
                    float(raw_demands[0]),
                    float(raw_supplies[0]),
                    float(movement_capacity),
                )
                active: list[str] = []
                if flow == raw_demands[0]:
                    active.append("incoming_demand[0]")
                if flow == raw_supplies[0]:
                    active.append("outgoing_supply[0]")
                if flow == movement_capacity:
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

            incoming_total = _runtime_finite_sum(
                result.incoming_flows,
                name=f"node[{node.node_id}] total incoming flow",
            )
            outgoing_total = _runtime_finite_sum(
                result.outgoing_flows,
                name=f"node[{node.node_id}] total outgoing flow",
            )
            flow_scale = max(
                1.0,
                incoming_total,
                outgoing_total,
            )
            flow_threshold = _runtime_finite_product(
                self.mass_balance_tolerance,
                flow_scale,
                name=f"node[{node.node_id}] conservation threshold",
            )
            if abs(result.conservation_residual) > flow_threshold:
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
            link_endpoints={
                link.link_id: (link.upstream_node, link.downstream_node)
                for link in self.links
            },
            node_topology={
                node.node_id: (
                    node.node_type,
                    node.incoming_links,
                    node.outgoing_links,
                )
                for node in self.junctions
            },
            source_link_ids=frozenset(self.source_demands),
            sink_link_ids=frozenset(self.sink_supplies),
        )

    def step(
        self, densities: Mapping[str, ArrayLike], *, time: float = 0.0
    ) -> NetworkStepResult:
        """Advance every link once using one synchronous conservative update."""

        time = _finite_scalar(time, name="time")
        state = self._state(densities)
        flows = self.compute_flows(state, time=time)
        updated: dict[str, NDArray[np.float64]] = {}
        mass_before_terms: list[float] = []
        mass_after_terms: list[float] = []
        for link in self.links:
            density = state[link.link_id]
            interface_flows = flows.link_fluxes[link.link_id]
            update_ratio = self.dt / link.dx
            if not np.isfinite(update_ratio) or update_ratio <= 0.0:
                raise RuntimeError(f"link[{link.link_id}] dt / dx became non-finite")
            with np.errstate(over="ignore", invalid="ignore"):
                next_density = density + update_ratio * (
                    interface_flows[:-1] - interface_flows[1:]
                )
            if not np.all(np.isfinite(next_density)):
                raise RuntimeError(f"link[{link.link_id}] update produced non-finite density")
            tolerance = 256.0 * np.finfo(np.float64).eps * max(1.0, link.fd.jam_density)
            if np.any(next_density < -tolerance) or np.any(
                next_density > link.fd.jam_density + tolerance
            ):
                raise RuntimeError(
                    f"link[{link.link_id}] update left [0, jam_density] despite valid CFL"
                )
            next_density = np.clip(next_density, 0.0, link.fd.jam_density)
            updated[link.link_id] = next_density
            mass_before_terms.append(
                _runtime_finite_sum(
                    (
                        _runtime_finite_product(
                            value,
                            link.dx,
                            name=f"link[{link.link_id}] cell mass before",
                        )
                        for value in density
                    ),
                    name=f"link[{link.link_id}] mass before",
                )
            )
            mass_after_terms.append(
                _runtime_finite_sum(
                    (
                        _runtime_finite_product(
                            value,
                            link.dx,
                            name=f"link[{link.link_id}] cell mass after",
                        )
                        for value in next_density
                    ),
                    name=f"link[{link.link_id}] mass after",
                )
            )

        mass_before = _runtime_finite_sum(mass_before_terms, name="whole-network mass before")
        mass_after = _runtime_finite_sum(mass_after_terms, name="whole-network mass after")
        inflow_mass = _runtime_finite_sum(
            (
                _runtime_finite_product(
                    self.dt,
                    value,
                    name=f"source[{link_id}] inflow mass",
                )
                for link_id, value in flows.source_inflows.items()
            ),
            name="whole-network inflow mass",
        )
        outflow_mass = _runtime_finite_sum(
            (
                _runtime_finite_product(
                    self.dt,
                    value,
                    name=f"sink[{link_id}] outflow mass",
                )
                for link_id, value in flows.sink_outflows.items()
            ),
            name="whole-network outflow mass",
        )
        source_mass = 0.0
        residual = _runtime_finite_sum(
            (mass_after, -mass_before, -inflow_mass, outflow_mass, -source_mass),
            name="whole-network mass-balance residual",
        )
        scale = max(1.0, abs(mass_before), abs(mass_after), inflow_mass, outflow_mass)
        threshold = _runtime_finite_product(
            self.mass_balance_tolerance,
            scale,
            name="whole-network mass-balance threshold",
        )
        if abs(residual) > threshold:
            raise RuntimeError(
                "whole-network mass-balance residual exceeded the configured tolerance"
            )
        return NetworkStepResult(
            densities=updated,
            flows=flows,
            dt=self.dt,
            link_cell_counts={link.link_id: link.n_cells for link in self.links},
            link_cell_widths={link.link_id: link.dx for link in self.links},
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
        start_time = _finite_scalar(start_time, name='start_time')
        if not np.isfinite(start_time):
            raise ValueError("start_time must be finite")
        state = self._state(initial_densities)
        with np.errstate(over="ignore", invalid="ignore"):
            times = start_time + self.dt * np.arange(
                steps + 1,
                dtype=np.float64,
            )
        if not np.all(np.isfinite(times)):
            raise ValueError("simulation time grid must contain only finite values")
        if times.size > 1 and np.any(times[1:] <= times[:-1]):
            raise ValueError("simulation time grid must be strictly increasing")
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

        initial_mass = _runtime_finite_sum(
            (
                _runtime_finite_sum(
                    (
                        _runtime_finite_product(
                            value,
                            link.dx,
                            name=f"link[{link.link_id}] initial cell mass",
                        )
                        for value in state[link.link_id]
                    ),
                    name=f"link[{link.link_id}] initial mass",
                )
                for link in self.links
            ),
            name="whole-network initial mass",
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
            cumulative_inflow = _runtime_finite_sum(
                (cumulative_inflow, result.inflow_mass),
                name="cumulative whole-network inflow mass",
            )
            cumulative_outflow = _runtime_finite_sum(
                (cumulative_outflow, result.outflow_mass),
                name="cumulative whole-network outflow mass",
            )
            cumulative_source = _runtime_finite_sum(
                (cumulative_source, result.source_mass),
                name="cumulative whole-network source mass",
            )
            cumulative_residual = _runtime_finite_sum(
                (
                    result.mass_after,
                    -initial_mass,
                    -cumulative_inflow,
                    cumulative_outflow,
                    -cumulative_source,
                ),
                name="cumulative whole-network mass-balance residual",
            )
            scale = max(
                1.0,
                abs(initial_mass),
                abs(result.mass_after),
                cumulative_inflow,
                cumulative_outflow,
            )
            threshold = _runtime_finite_product(
                self.mass_balance_tolerance,
                scale,
                name="cumulative whole-network mass-balance threshold",
            )
            if abs(cumulative_residual) > threshold:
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
            dt=self.dt,
            link_cell_counts={link.link_id: link.n_cells for link in self.links},
            link_cell_widths={link.link_id: link.dx for link in self.links},
            link_endpoints={
                link.link_id: (link.upstream_node, link.downstream_node)
                for link in self.links
            },
            node_topology={
                node.node_id: (
                    node.node_type,
                    node.incoming_links,
                    node.outgoing_links,
                )
                for node in self.junctions
            },
            source_link_ids=frozenset(self.source_demands),
            sink_link_ids=frozenset(self.sink_supplies),
        )

    def run_for(
        self,
        initial_densities: Mapping[str, ArrayLike],
        *,
        duration: float,
        start_time: float = 0.0,
    ) -> NetworkSimulationResult:
        """Run for a duration that is an integer multiple of ``dt``."""

        duration = _finite_scalar(duration, name='duration', nonnegative=True)
        if not np.isfinite(duration) or duration < 0.0:
            raise ValueError("duration must be finite and non-negative")
        raw_steps = duration / self.dt
        if not np.isfinite(raw_steps):
            raise ValueError('duration/dt ratio must be finite')
        steps = int(round(raw_steps))
        tolerance = min(
            _DURATION_ULPS * abs(float(np.spacing(raw_steps))),
            _MAX_DURATION_STEP_ERROR,
        )
        if abs(raw_steps - steps) > tolerance:
            raise ValueError("duration must be an integer multiple of dt")
        return self.run(initial_densities, steps=steps, start_time=start_time)


@dataclass(frozen=True, slots=True)
class DAGNetworkCTM(SynchronousNetworkCTM):
    """Backward-compatible T1 network that requires an acyclic junction graph."""

    require_acyclic: bool = field(default=True, init=False)
