"""Conservative cell-transmission solver for small directed networks.

This module is deliberately a narrow T1 verification reference, not a general
traffic assignment package.  It supports one-to-one nodes, one-to-many
full-FIFO diverges, many-to-one priority merges, single-commodity general
many-to-many full-FIFO nodes, and explicitly parameterised mutual-restriction
partial-FIFO nodes.  Capacity factors remain a narrow deterministic movement-
capacity adapter; they are not a complete phase/conflict-safe SPaT model.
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
from .partial_fifo import (
    PartialFIFOFlowResult,
    mutual_restriction_partial_fifo_junction,
)

FlowSignal = float | Callable[[float], float]
CapacityFactor = float | Callable[[float], float]

_NODE_TYPES = frozenset(
    {
        "one_to_one",
        "full_fifo_diverge",
        "priority_merge",
        "general_full_fifo",
        "mutual_restriction_partial_fifo",
    }
)

_DURATION_ULPS = 2.0
_MAX_DURATION_STEP_ERROR = 0.125


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value.strip() or value != value.strip():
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


def _freeze_mutual_restriction_intervals(
    values: ArrayLike,
    *,
    incoming_count: int,
    outgoing_count: int,
    name: str = "mutual_restriction_intervals",
) -> NDArray[np.float64]:
    """Freeze ``eta[input, blocker, affected] = [left, right]``."""

    if _contains_boolean(values):
        raise TypeError(f"{name} must contain real values, not booleans")
    try:
        intervals = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise TypeError(f"{name} must be a rectangular real-valued tensor") from exc
    expected = (incoming_count, outgoing_count, outgoing_count, 2)
    if intervals.shape != expected:
        raise ValueError(f"{name} must have shape {expected}; got {intervals.shape}")
    if not np.all(np.isfinite(intervals)):
        raise ValueError(f"{name} endpoints must be finite")
    left = intervals[..., 0]
    right = intervals[..., 1]
    if np.any(left < 0.0) or np.any(right > 1.0) or np.any(left > right):
        raise ValueError(
            f"{name} intervals must satisfy 0 <= left <= right <= 1"
        )
    diagonal = np.arange(outgoing_count)
    diagonal_intervals = intervals[:, diagonal, diagonal, :]
    if not (
        np.all(diagonal_intervals[..., 0] == 0.0)
        and np.all(diagonal_intervals[..., 1] == 1.0)
    ):
        raise ValueError(f"{name} diagonal intervals must equal [0, 1]")
    return _readonly(intervals, name=name)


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
    elif node_type == "mutual_restriction_partial_fifo":
        valid = incoming_count >= 1 and outgoing_count >= 2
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
    incoming links at a merge, row-major input-output pairs at a mutual-
    restriction node, and the sole movement at a one-to-one node.  A general
    full-FIFO node still requires implicit all-one factors.  The partial-FIFO
    adapter accepts movement factors as deterministic output-capacity modifiers;
    for multiple inputs, factors for a common output must agree because the
    frozen node solver exposes output supplies rather than per-movement caps.
    These factors are not a complete SPaT phase/conflict model.  ``fifo_mode`` is
    retained for compatibility, but the explicit partial-FIFO ``node_type`` is
    authoritative.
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
    mutual_restriction_intervals: ArrayLike | None = None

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
        fifo_mode = _identifier(self.fifo_mode, name=f"node[{node_id}].fifo_mode")
        if fifo_mode not in {"full", "partial"}:
            raise ValueError(f"node[{node_id}].fifo_mode must be 'full' or 'partial'")
        if node_type not in _NODE_TYPES:
            if node_type in {"partial_fifo_diverge", "general_mxn"}:
                raise NotImplementedError(
                    f"node type {node_type!r} is ambiguous or outside the T1 scope; "
                    "use 'general_full_fifo' or "
                    "'mutual_restriction_partial_fifo' explicitly"
                )
            raise ValueError(f"unsupported node_type {node_type!r}")
        if node_type == "mutual_restriction_partial_fifo":
            fifo_mode = "partial"
        elif fifo_mode == "partial":
            raise NotImplementedError(
                f"node[{node_id}] partial FIFO requires explicit node_type "
                "'mutual_restriction_partial_fifo' and a frozen mutual-restriction tensor"
            )
        if (
            node_type != "mutual_restriction_partial_fifo"
            and self.mutual_restriction_intervals is not None
        ):
            raise ValueError(
                "mutual_restriction_intervals are only valid for "
                "mutual_restriction_partial_fifo nodes"
            )

        ratios: tuple[float, ...] | tuple[tuple[float, ...], ...] | None
        priorities: tuple[float, ...] | None
        intervals: NDArray[np.float64] | None = None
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
        elif node_type == "mutual_restriction_partial_fifo":
            if len(incoming) < 1 or len(outgoing) < 2:
                raise ValueError(
                    "mutual_restriction_partial_fifo nodes require >=1 incoming "
                    "and >=2 outgoing links"
                )
            if self.turning_ratios is None or self.priorities is None:
                raise ValueError(
                    "mutual_restriction_partial_fifo nodes require turning_ratios "
                    "and priorities"
                )
            if self.mutual_restriction_intervals is None:
                raise ValueError(
                    "mutual_restriction_partial_fifo nodes require "
                    "mutual_restriction_intervals"
                )
            if _contains_boolean(self.turning_ratios):
                raise TypeError("turning_ratios must not contain booleans")
            ratio_array = np.asarray(self.turning_ratios, dtype=np.float64)
            expected_ratio_shape = (len(incoming), len(outgoing))
            if ratio_array.shape != expected_ratio_shape:
                raise ValueError(
                    "mutual_restriction_partial_fifo turning_ratios must have "
                    f"shape {expected_ratio_shape}"
                )
            if not np.all(np.isfinite(ratio_array)) or np.any(ratio_array < 0.0):
                raise ValueError("turning_ratios must be finite and non-negative")
            row_sums = np.sum(ratio_array, axis=1, dtype=np.float64)
            if not np.all(np.isfinite(row_sums)) or not np.allclose(
                row_sums,
                1.0,
                rtol=1e-12,
                atol=1e-12,
            ):
                raise ValueError(
                    "each mutual_restriction_partial_fifo turning-ratio row "
                    "must sum to one"
                )
            ratio_array = ratio_array / row_sums[:, None]
            ratios = tuple(
                tuple(float(value) for value in row) for row in ratio_array
            )
            if _contains_boolean(self.priorities):
                raise TypeError("priorities must not contain booleans")
            priority_array = np.asarray(self.priorities, dtype=np.float64)
            if priority_array.shape != (len(incoming),):
                raise ValueError("priorities must have one value per incoming link")
            if not np.all(np.isfinite(priority_array)) or np.any(priority_array <= 0.0):
                raise ValueError("priorities must be finite and strictly positive")
            priorities = tuple(float(item) for item in priority_array)
            intervals = _freeze_mutual_restriction_intervals(
                self.mutual_restriction_intervals,
                incoming_count=len(incoming),
                outgoing_count=len(outgoing),
                name=f"node[{node_id}].mutual_restriction_intervals",
            )
            movement_count = len(incoming) * len(outgoing)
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
        if (
            node_type == "mutual_restriction_partial_fifo"
            and all(not callable(factor) for factor in factors)
        ):
            factor_matrix = np.asarray(factors, dtype=np.float64).reshape(
                len(incoming),
                len(outgoing),
            )
            if factor_matrix.shape[0] > 1 and not np.all(
                factor_matrix == factor_matrix[0:1, :]
            ):
                raise ValueError(
                    f"node[{node_id}] partial-FIFO factors for a common output "
                    "must agree across inputs; input-specific movement caps are not "
                    "representable by the current output-supply node contract"
                )

        object.__setattr__(self, "node_id", node_id)
        object.__setattr__(self, "node_type", node_type)
        object.__setattr__(self, "incoming_links", incoming)
        object.__setattr__(self, "outgoing_links", outgoing)
        object.__setattr__(self, "turning_ratios", ratios)
        object.__setattr__(self, "priorities", priorities)
        object.__setattr__(self, "movement_capacity_factors", factors)
        object.__setattr__(self, "fifo_mode", fifo_mode)
        object.__setattr__(self, "mutual_restriction_intervals", intervals)

    def factors_at(self, time: float) -> NDArray[np.float64]:
        """Evaluate factors, requiring output-consistency for partial MxN nodes."""

        factors = np.asarray(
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
        if self.node_type == "mutual_restriction_partial_fifo":
            matrix = factors.reshape(len(self.incoming_links), len(self.outgoing_links))
            if matrix.shape[0] > 1 and not np.all(matrix == matrix[0:1, :]):
                raise ValueError(
                    f"node[{self.node_id}] partial-FIFO factors for a common output "
                    "must agree across inputs; input-specific movement caps are not "
                    "representable by the current output-supply node contract"
                )
        return factors

@dataclass(frozen=True, slots=True)
class NetworkJunctionReplaySpec:
    """Callable-free static junction contract used by result replay."""

    node_id: str
    node_type: str
    incoming_links: tuple[str, ...]
    outgoing_links: tuple[str, ...]
    turning_ratios: (
        tuple[float, ...] | tuple[tuple[float, ...], ...] | None
    ) = None
    priorities: tuple[float, ...] | None = None
    mutual_restriction_intervals: ArrayLike | None = None

    def __post_init__(self) -> None:
        candidate = NetworkJunction(
            node_id=self.node_id,
            node_type=self.node_type,
            incoming_links=self.incoming_links,
            outgoing_links=self.outgoing_links,
            turning_ratios=self.turning_ratios,
            priorities=self.priorities,
            mutual_restriction_intervals=self.mutual_restriction_intervals,
        )
        object.__setattr__(self, "node_id", candidate.node_id)
        object.__setattr__(self, "node_type", candidate.node_type)
        object.__setattr__(self, "incoming_links", candidate.incoming_links)
        object.__setattr__(self, "outgoing_links", candidate.outgoing_links)
        object.__setattr__(self, "turning_ratios", candidate.turning_ratios)
        object.__setattr__(self, "priorities", candidate.priorities)
        object.__setattr__(
            self,
            "mutual_restriction_intervals",
            candidate.mutual_restriction_intervals,
        )


@dataclass(frozen=True, slots=True)
class NetworkReplaySpec:
    """Immutable, callable-free network physics needed for pure result replay.

    Per-step movement factors are deliberately treated as observed exogenous
    witnesses: replay proves that their recorded physical consequences are
    correct, but not that they came from an authorised signal controller.  The
    integrated signal/network contract must independently bind that provenance.
    Coordinated replacement of both the declared spec and every witness creates
    a different claimed experiment; repository-level hashes/attestation, rather
    than an in-memory dataclass, bind experiment identity.
    """

    links: tuple[NetworkLink, ...]
    junctions: tuple[NetworkJunctionReplaySpec, ...]

    def __post_init__(self) -> None:
        raw_links = tuple(self.links)
        raw_junctions = tuple(self.junctions)
        if not raw_links or not raw_junctions:
            raise ValueError("network replay spec requires links and junctions")

        links: list[NetworkLink] = []
        for index, link in enumerate(raw_links):
            if type(link) is not NetworkLink:
                raise TypeError(
                    f"network replay spec links[{index}] must be an exact NetworkLink"
                )
            if type(link.fd) is not TriangularFundamentalDiagram:
                raise TypeError(
                    f"network replay spec link[{link.link_id!r}] FD must be exact"
                )
            fd = TriangularFundamentalDiagram(
                link.fd.free_flow_speed,
                link.fd.congestion_wave_speed,
                link.fd.jam_density,
            )
            links.append(
                NetworkLink(
                    link_id=link.link_id,
                    fd=fd,
                    length=link.length,
                    n_cells=link.n_cells,
                    upstream_node=link.upstream_node,
                    downstream_node=link.downstream_node,
                )
            )

        junctions: list[NetworkJunctionReplaySpec] = []
        for index, junction in enumerate(raw_junctions):
            if type(junction) is not NetworkJunctionReplaySpec:
                raise TypeError(
                    "network replay spec junctions"
                    f"[{index}] must be an exact NetworkJunctionReplaySpec"
                )
            junctions.append(
                NetworkJunctionReplaySpec(
                    node_id=junction.node_id,
                    node_type=junction.node_type,
                    incoming_links=junction.incoming_links,
                    outgoing_links=junction.outgoing_links,
                    turning_ratios=junction.turning_ratios,
                    priorities=junction.priorities,
                    mutual_restriction_intervals=(
                        junction.mutual_restriction_intervals
                    ),
                )
            )

        link_ids = tuple(link.link_id for link in links)
        node_ids = tuple(junction.node_id for junction in junctions)
        if len(set(link_ids)) != len(link_ids):
            raise ValueError("network replay spec link identifiers must be unique")
        if len(set(node_ids)) != len(node_ids):
            raise ValueError("network replay spec node identifiers must be unique")
        link_endpoints = {
            link.link_id: (link.upstream_node, link.downstream_node)
            for link in links
        }
        node_topology = {
            junction.node_id: (
                junction.node_type,
                junction.incoming_links,
                junction.outgoing_links,
            )
            for junction in junctions
        }
        source_link_ids = frozenset(
            link.link_id for link in links if link.upstream_node is None
        )
        sink_link_ids = frozenset(
            link.link_id for link in links if link.downstream_node is None
        )
        _validate_topology_incidence(
            link_endpoints=link_endpoints,
            node_topology=node_topology,
            source_link_ids=source_link_ids,
            sink_link_ids=sink_link_ids,
        )
        object.__setattr__(self, "links", tuple(links))
        object.__setattr__(self, "junctions", tuple(junctions))

    @property
    def link_by_id(self) -> Mapping[str, NetworkLink]:
        return MappingProxyType({link.link_id: link for link in self.links})

    @property
    def link_endpoints(self) -> Mapping[str, tuple[str | None, str | None]]:
        return MappingProxyType(
            {
                link.link_id: (link.upstream_node, link.downstream_node)
                for link in self.links
            }
        )

    @property
    def node_topology(
        self,
    ) -> Mapping[str, tuple[str, tuple[str, ...], tuple[str, ...]]]:
        return MappingProxyType(
            {
                junction.node_id: (
                    junction.node_type,
                    junction.incoming_links,
                    junction.outgoing_links,
                )
                for junction in self.junctions
            }
        )

    @property
    def source_link_ids(self) -> frozenset[str]:
        return frozenset(
            link.link_id for link in self.links if link.upstream_node is None
        )

    @property
    def sink_link_ids(self) -> frozenset[str]:
        return frozenset(
            link.link_id for link in self.links if link.downstream_node is None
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
    result: JunctionFlowResult | GeneralJunctionFlowResult | PartialFIFOFlowResult
    turning_ratios: ArrayLike | None = None
    priorities: ArrayLike | None = None
    mutual_restriction_intervals: ArrayLike | None = None

    def __post_init__(self) -> None:
        if type(self) is not NetworkNodeFlow:
            raise TypeError("node-flow evidence must be an exact NetworkNodeFlow")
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
        result_type = type(self.result)
        if result_type is JunctionFlowResult:
            JunctionFlowResult.__post_init__(self.result)
        elif result_type is GeneralJunctionFlowResult:
            GeneralJunctionFlowResult.__post_init__(self.result)
        elif result_type is PartialFIFOFlowResult:
            PartialFIFOFlowResult.__post_init__(self.result)
        else:
            raise TypeError("result must be an exact junction-flow result")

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

        ratios: NDArray[np.float64] | None = None
        priorities: NDArray[np.float64] | None = None
        intervals: NDArray[np.float64] | None = None
        if node_type == "mutual_restriction_partial_fifo":
            if type(self.result) is not PartialFIFOFlowResult:
                raise TypeError(
                    "mutual_restriction_partial_fifo requires PartialFIFOFlowResult"
                )
            if (
                self.turning_ratios is None
                or self.priorities is None
                or self.mutual_restriction_intervals is None
            ):
                raise ValueError(
                    "partial-FIFO node-flow records require frozen turning ratios, "
                    "priorities, and mutual-restriction intervals"
                )
            ratios = _readonly(
                self.turning_ratios,
                name="turning_ratios",
                nonnegative=True,
            )
            expected_ratio_shape = (len(incoming), len(outgoing))
            if ratios.shape != expected_ratio_shape:
                raise ValueError(
                    f"turning_ratios shape must equal {expected_ratio_shape}"
                )
            row_sums = np.sum(ratios, axis=1, dtype=np.float64)
            if not np.all(np.isfinite(row_sums)) or not np.allclose(
                row_sums,
                1.0,
                rtol=1e-12,
                atol=1e-12,
            ):
                raise ValueError("each partial-FIFO turning-ratio row must sum to one")
            ratios = _readonly(
                ratios / row_sums[:, None],
                name="turning_ratios",
                nonnegative=True,
            )
            priorities = _readonly(
                self.priorities,
                name="priorities",
                nonnegative=True,
            )
            if priorities.shape != (len(incoming),) or np.any(priorities <= 0.0):
                raise ValueError(
                    "partial-FIFO priorities must have one strictly positive value "
                    "per incoming link"
                )
            intervals = _freeze_mutual_restriction_intervals(
                self.mutual_restriction_intervals,
                incoming_count=len(incoming),
                outgoing_count=len(outgoing),
            )
            if self.result.movement_flows.shape != expected_ratio_shape:
                raise ValueError("movement_flows shape must match the node topology")
            if not np.array_equal(effective_incoming, raw_incoming):
                raise ValueError("partial-FIFO effective demand must equal raw demand")
            factor_matrix = factors.reshape(expected_ratio_shape)
            if factor_matrix.shape[0] > 1 and not np.all(
                factor_matrix == factor_matrix[0:1, :]
            ):
                raise ValueError(
                    "partial-FIFO factors for a common output must agree across inputs"
                )
            if np.any(
                (factor_matrix[0] == 0.0) & (effective_outgoing != 0.0)
            ):
                raise ValueError(
                    "zero partial-FIFO output factors require zero effective supply"
                )
            expected_result = mutual_restriction_partial_fifo_junction(
                effective_incoming,
                ratios,
                priorities,
                effective_outgoing,
                intervals,
            )
            for field_name in (
                "movement_flows",
                "incoming_flows",
                "outgoing_flows",
            ):
                if not np.array_equal(
                    getattr(self.result, field_name),
                    getattr(expected_result, field_name),
                ):
                    raise ValueError(
                        f"partial-FIFO result {field_name} disagrees with its "
                        "frozen node inputs"
                    )
            if (
                self.result.residual != expected_result.residual
                or self.result.active_constraints != expected_result.active_constraints
                or self.result.iterations != expected_result.iterations
            ):
                raise ValueError(
                    "partial-FIFO result metadata disagrees with its frozen node inputs"
                )
        elif node_type == "general_full_fifo":
            if type(self.result) is not GeneralJunctionFlowResult:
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
            if type(self.result) is not JunctionFlowResult:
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

        if node_type != "mutual_restriction_partial_fifo" and any(
            value is not None
            for value in (
                self.turning_ratios,
                self.priorities,
                self.mutual_restriction_intervals,
            )
        ):
            raise ValueError(
                "partial-FIFO behavioural metadata is invalid for other node types"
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
        object.__setattr__(self, "turning_ratios", ratios)
        object.__setattr__(self, "priorities", priorities)
        object.__setattr__(self, "mutual_restriction_intervals", intervals)


def _validate_node_flow_binding(
    record: NetworkNodeFlow,
    *,
    mapping_node_id: str,
    topology: tuple[str, tuple[str, ...], tuple[str, ...]],
    link_fluxes: Mapping[str, NDArray[np.float64]],
) -> None:
    if type(record) is not NetworkNodeFlow:
        raise TypeError("node flow mappings must contain exact NetworkNodeFlow records")
    NetworkNodeFlow.__post_init__(record)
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
def _require_node_replay_match(
    observed: NetworkNodeFlow,
    expected: NetworkNodeFlow,
    *,
    node_id: str,
) -> None:
    """Require exact equality with a deterministic node-solver replay."""

    scalar_fields = (
        "node_id",
        "node_type",
        "incoming_links",
        "outgoing_links",
    )
    for field_name in scalar_fields:
        if getattr(observed, field_name) != getattr(expected, field_name):
            raise ValueError(
                f"node flow {node_id!r} {field_name} disagrees with replay spec"
            )
    array_fields = (
        "raw_incoming_demands",
        "raw_outgoing_supplies",
        "effective_incoming_demands",
        "effective_outgoing_supplies",
        "movement_capacity_factors",
    )
    for field_name in array_fields:
        if not np.array_equal(
            getattr(observed, field_name),
            getattr(expected, field_name),
        ):
            raise ValueError(
                f"node flow {node_id!r} {field_name} disagrees with physics replay"
            )
    for field_name in (
        "turning_ratios",
        "priorities",
        "mutual_restriction_intervals",
    ):
        observed_value = getattr(observed, field_name)
        expected_value = getattr(expected, field_name)
        if observed_value is None or expected_value is None:
            if observed_value is not expected_value:
                raise ValueError(
                    f"node flow {node_id!r} {field_name} disagrees with replay spec"
                )
        elif not np.array_equal(observed_value, expected_value):
            raise ValueError(
                f"node flow {node_id!r} {field_name} disagrees with replay spec"
            )

    if type(observed.result) is not type(expected.result):
        raise ValueError(f"node flow {node_id!r} result type disagrees with replay")
    result_array_fields = ["incoming_flows", "outgoing_flows"]
    if hasattr(expected.result, "movement_flows"):
        result_array_fields.insert(0, "movement_flows")
    for field_name in result_array_fields:
        if not np.array_equal(
            getattr(observed.result, field_name),
            getattr(expected.result, field_name),
        ):
            raise ValueError(
                f"node flow {node_id!r} result.{field_name} disagrees with replay"
            )
    for field_name in ("residual", "active_constraints"):
        if getattr(observed.result, field_name) != getattr(expected.result, field_name):
            raise ValueError(
                f"node flow {node_id!r} result.{field_name} disagrees with replay"
            )
    if hasattr(expected.result, "iterations") and (
        observed.result.iterations != expected.result.iterations  # type: ignore[union-attr]
    ):
        raise ValueError(
            f"node flow {node_id!r} result.iterations disagrees with replay"
        )


def _expected_node_flow(
    junction: NetworkJunctionReplaySpec,
    *,
    link_by_id: Mapping[str, NetworkLink],
    state: Mapping[str, NDArray[np.float64]],
    factors: ArrayLike,
) -> NetworkNodeFlow:
    incoming_links = [link_by_id[link_id] for link_id in junction.incoming_links]
    outgoing_links = [link_by_id[link_id] for link_id in junction.outgoing_links]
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
    factor_values = _readonly(
        factors,
        name=f"node[{junction.node_id}].replay_factors",
        nonnegative=True,
    )
    movement_count = _node_arity(
        junction.node_type,
        len(incoming_links),
        len(outgoing_links),
        name=f"node[{junction.node_id}]",
    )
    if factor_values.shape != (movement_count,) or np.any(factor_values > 1.0):
        raise ValueError(
            f"node[{junction.node_id}] replay factors must have shape "
            f"({movement_count},) and lie in [0, 1]"
        )

    if junction.node_type == "one_to_one":
        nominal = min(incoming_links[0].fd.capacity, outgoing_links[0].fd.capacity)
        movement_capacity = factor_values[0] * nominal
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
        result: JunctionFlowResult | GeneralJunctionFlowResult | PartialFIFOFlowResult
        result = JunctionFlowResult(
            incoming_flows=np.array([flow]),
            outgoing_flows=np.array([flow]),
            residual=0.0,
            active_constraints=tuple(active),
        )
    elif junction.node_type == "full_fifo_diverge":
        ratios = np.asarray(junction.turning_ratios, dtype=np.float64)
        nominal_capacities = np.asarray(
            [
                min(ratio * incoming_links[0].fd.capacity, outgoing.fd.capacity)
                for ratio, outgoing in zip(ratios, outgoing_links, strict=True)
            ],
            dtype=np.float64,
        )
        movement_capacities = factor_values * nominal_capacities
        effective_demands = raw_demands.copy()
        effective_supplies = np.minimum(raw_supplies, movement_capacities)
        result = full_fifo_diverge(
            float(effective_demands[0]), ratios, effective_supplies
        )
    elif junction.node_type == "general_full_fifo":
        effective_demands = raw_demands.copy()
        effective_supplies = raw_supplies.copy()
        result = general_full_fifo_junction(
            effective_demands,
            np.asarray(junction.turning_ratios, dtype=np.float64),
            np.asarray(junction.priorities, dtype=np.float64),
            effective_supplies,
        )
    elif junction.node_type == "mutual_restriction_partial_fifo":
        ratios = np.asarray(junction.turning_ratios, dtype=np.float64)
        factor_matrix = factor_values.reshape(
            len(incoming_links), len(outgoing_links)
        )
        if factor_matrix.shape[0] > 1 and not np.all(
            factor_matrix == factor_matrix[0:1, :]
        ):
            raise ValueError(
                f"node[{junction.node_id}] replay factors for a common partial-FIFO "
                "output must agree across inputs"
            )
        output_factors = factor_matrix[0]
        nominal_output_capacities = np.asarray(
            [
                min(
                    _runtime_finite_sum(
                        (
                            ratios[input_index, output_index]
                            * incoming.fd.capacity
                            for input_index, incoming in enumerate(incoming_links)
                        ),
                        name=(
                            f"node[{junction.node_id}] output[{output_index}] "
                            "replay nominal capacity"
                        ),
                    ),
                    outgoing.fd.capacity,
                )
                for output_index, outgoing in enumerate(outgoing_links)
            ],
            dtype=np.float64,
        )
        movement_capacities = output_factors * nominal_output_capacities
        if np.any(
            (output_factors > 0.0)
            & (nominal_output_capacities > 0.0)
            & (movement_capacities == 0.0)
        ):
            raise ValueError(
                f"node[{junction.node_id}] positive replay capacity underflows"
            )
        effective_demands = raw_demands.copy()
        effective_supplies = np.minimum(raw_supplies, movement_capacities)
        result = mutual_restriction_partial_fifo_junction(
            effective_demands,
            ratios,
            np.asarray(junction.priorities, dtype=np.float64),
            effective_supplies,
            np.asarray(junction.mutual_restriction_intervals, dtype=np.float64),
        )
    else:  # priority_merge
        nominal_capacities = np.asarray(
            [
                min(incoming.fd.capacity, outgoing_links[0].fd.capacity)
                for incoming in incoming_links
            ],
            dtype=np.float64,
        )
        movement_capacities = factor_values * nominal_capacities
        effective_demands = np.minimum(raw_demands, movement_capacities)
        effective_supplies = raw_supplies.copy()
        result = priority_merge(
            effective_demands,
            np.asarray(junction.priorities, dtype=np.float64),
            float(effective_supplies[0]),
        )

    return NetworkNodeFlow(
        node_id=junction.node_id,
        node_type=junction.node_type,
        incoming_links=junction.incoming_links,
        outgoing_links=junction.outgoing_links,
        raw_incoming_demands=raw_demands,
        raw_outgoing_supplies=raw_supplies,
        effective_incoming_demands=effective_demands,
        effective_outgoing_supplies=effective_supplies,
        movement_capacity_factors=factor_values,
        result=result,
        turning_ratios=(
            junction.turning_ratios
            if junction.node_type == "mutual_restriction_partial_fifo"
            else None
        ),
        priorities=(
            junction.priorities
            if junction.node_type == "mutual_restriction_partial_fifo"
            else None
        ),
        mutual_restriction_intervals=(
            junction.mutual_restriction_intervals
            if junction.node_type == "mutual_restriction_partial_fifo"
            else None
        ),
    )


def _freeze_replay_state(
    spec: NetworkReplaySpec,
    values: Mapping[str, ArrayLike],
    *,
    name: str,
) -> Mapping[str, NDArray[np.float64]]:
    if not isinstance(values, Mapping):
        raise TypeError(f"{name} must be a mapping")
    link_by_id = spec.link_by_id
    if set(values) != set(link_by_id):
        raise ValueError(f"{name} keys must exactly match the replay spec links")
    frozen: dict[str, NDArray[np.float64]] = {}
    for link_id, link in link_by_id.items():
        density = _readonly(values[link_id], name=f"{name}[{link_id!r}]")
        if density.shape != (link.n_cells,):
            raise ValueError(
                f"{name}[{link_id!r}] must have shape ({link.n_cells},)"
            )
        # The FD check is the authoritative strict [0, jam_density] domain check.
        link.fd._density_array(density)
        frozen[link_id] = density
    return MappingProxyType(frozen)


def _replay_network_fluxes(
    spec: NetworkReplaySpec,
    *,
    state: Mapping[str, ArrayLike],
    raw_source_demands: Mapping[str, float],
    raw_sink_supplies: Mapping[str, float],
    node_flows: Mapping[str, NetworkNodeFlow],
    observed_link_fluxes: Mapping[str, ArrayLike],
) -> Mapping[str, NDArray[np.float64]]:
    """Purely replay every Godunov interface and node endpoint flux."""

    canonical_state = _freeze_replay_state(spec, state, name="replay_state")
    source_demands = _freeze_float_mapping(
        raw_source_demands, name="raw_source_demands"
    )
    sink_supplies = _freeze_float_mapping(
        raw_sink_supplies, name="raw_sink_supplies"
    )
    if set(source_demands) != spec.source_link_ids:
        raise ValueError("raw_source_demands keys must match replay source links")
    if set(sink_supplies) != spec.sink_link_ids:
        raise ValueError("raw_sink_supplies keys must match replay sink links")
    try:
        records = dict(node_flows)
    except (TypeError, ValueError) as exc:
        raise TypeError("node_flows must be a mapping for physics replay") from exc
    if set(records) != {junction.node_id for junction in spec.junctions}:
        raise ValueError("node_flows keys must exactly match replay junctions")

    expected_fluxes: dict[str, NDArray[np.float64]] = {}
    link_by_id = spec.link_by_id
    for link in spec.links:
        density = canonical_state[link.link_id]
        flux = np.full(link.n_cells + 1, np.nan, dtype=np.float64)
        flux[1:-1] = np.minimum(
            np.asarray(link.fd.demand(density[:-1]), dtype=np.float64),
            np.asarray(link.fd.supply(density[1:]), dtype=np.float64),
        )
        if link.upstream_node is None:
            flux[0] = min(
                source_demands[link.link_id],
                float(link.fd.supply(density[0])),
            )
        if link.downstream_node is None:
            flux[-1] = min(
                float(link.fd.demand(density[-1])),
                sink_supplies[link.link_id],
            )
        expected_fluxes[link.link_id] = flux

    for junction in spec.junctions:
        observed = records[junction.node_id]
        if type(observed) is not NetworkNodeFlow:
            raise TypeError("node flow replay requires exact NetworkNodeFlow records")
        NetworkNodeFlow.__post_init__(observed)
        expected = _expected_node_flow(
            junction,
            link_by_id=link_by_id,
            state=canonical_state,
            factors=observed.movement_capacity_factors,
        )
        _require_node_replay_match(observed, expected, node_id=junction.node_id)
        for link_id, flow in zip(
            junction.incoming_links,
            expected.result.incoming_flows,
            strict=True,
        ):
            expected_fluxes[link_id][-1] = flow
        for link_id, flow in zip(
            junction.outgoing_links,
            expected.result.outgoing_flows,
            strict=True,
        ):
            expected_fluxes[link_id][0] = flow

    observed_fluxes = _freeze_array_mapping(
        observed_link_fluxes,
        name="observed_link_fluxes",
        nonnegative=True,
    )
    if set(observed_fluxes) != set(expected_fluxes):
        raise ValueError("observed link flux keys must match the replay spec")
    frozen_expected: dict[str, NDArray[np.float64]] = {}
    for link_id, expected in expected_fluxes.items():
        if not np.all(np.isfinite(expected)) or np.any(expected < 0.0):
            raise ValueError(f"replay left link[{link_id!r}] flux unset or invalid")
        if not np.array_equal(observed_fluxes[link_id], expected):
            raise ValueError(
                f"link_fluxes[{link_id!r}] disagrees with Godunov/network replay"
            )
        frozen_expected[link_id] = _readonly(
            expected,
            name=f"replayed_link_fluxes[{link_id!r}]",
            nonnegative=True,
        )
    return MappingProxyType(frozen_expected)


def _replay_density_update(
    spec: NetworkReplaySpec,
    *,
    state: Mapping[str, ArrayLike],
    link_fluxes: Mapping[str, ArrayLike],
    dt: float,
) -> Mapping[str, NDArray[np.float64]]:
    """Apply the exact synchronous update without hidden clipping/projection."""

    canonical_state = _freeze_replay_state(spec, state, name="update_state")
    canonical_fluxes = _freeze_array_mapping(
        link_fluxes,
        name="update_link_fluxes",
        nonnegative=True,
    )
    dt = _positive_finite(dt, name="replay dt")
    if set(canonical_fluxes) != set(canonical_state):
        raise ValueError("update link flux keys must match replay state keys")
    updated: dict[str, NDArray[np.float64]] = {}
    for link in spec.links:
        validate_cfl(link.fd, dt=dt, dx=link.dx)
        density = canonical_state[link.link_id]
        flux = canonical_fluxes[link.link_id]
        if flux.shape != (link.n_cells + 1,):
            raise ValueError(
                f"update_link_fluxes[{link.link_id!r}] has the wrong shape"
            )
        with np.errstate(over="ignore", invalid="ignore"):
            next_density = density + (dt / link.dx) * (flux[:-1] - flux[1:])
        if not np.all(np.isfinite(next_density)):
            raise ValueError(
                f"link[{link.link_id!r}] replay update produced non-finite density"
            )
        if np.any(next_density < 0.0) or np.any(next_density > link.fd.jam_density):
            raise ValueError(
                f"link[{link.link_id!r}] replay update left [0, jam_density]"
            )
        updated[link.link_id] = _readonly(
            next_density,
            name=f"updated_density[{link.link_id!r}]",
            nonnegative=True,
        )
    return MappingProxyType(updated)


@dataclass(frozen=True, slots=True)
class NetworkFluxResult:
    """Nested flow witness; standalone physics evidence requires its parent state/spec."""

    link_fluxes: Mapping[str, NDArray[np.float64]]
    node_flows: Mapping[str, NetworkNodeFlow]
    source_inflows: Mapping[str, float]
    sink_outflows: Mapping[str, float]
    time: float
    raw_source_demands: Mapping[str, float]
    raw_sink_supplies: Mapping[str, float]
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
        time = _finite_scalar(self.time, name="time")
        raw_source_demands = _freeze_float_mapping(
            self.raw_source_demands,
            name="raw_source_demands",
        )
        raw_sink_supplies = _freeze_float_mapping(
            self.raw_sink_supplies,
            name="raw_sink_supplies",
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
        if set(raw_source_demands) != source_link_ids:
            raise ValueError("raw_source_demands keys must exactly match source_link_ids")
        if set(raw_sink_supplies) != sink_link_ids:
            raise ValueError("raw_sink_supplies keys must exactly match sink_link_ids")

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
            if value > raw_source_demands[link_id]:
                raise ValueError(
                    f"source_inflows[{link_id!r}] exceeds its raw boundary demand"
                )
        for link_id, value in sink_outflows.items():
            if value != float(link_fluxes[link_id][-1]):
                raise ValueError(
                    f"sink_outflows[{link_id!r}] disagrees with downstream boundary flux"
                )
            if value > raw_sink_supplies[link_id]:
                raise ValueError(
                    f"sink_outflows[{link_id!r}] exceeds its raw boundary supply"
                )

        object.__setattr__(self, "link_fluxes", link_fluxes)
        object.__setattr__(self, "node_flows", MappingProxyType(node_flows))
        object.__setattr__(self, "source_inflows", source_inflows)
        object.__setattr__(self, "sink_outflows", sink_outflows)
        object.__setattr__(self, "time", time)
        object.__setattr__(self, "raw_source_demands", raw_source_demands)
        object.__setattr__(self, "raw_sink_supplies", raw_sink_supplies)
        object.__setattr__(self, "link_endpoints", link_endpoints)
        object.__setattr__(self, "node_topology", node_topology)
        object.__setattr__(self, "source_link_ids", source_link_ids)
        object.__setattr__(self, "sink_link_ids", sink_link_ids)

@dataclass(frozen=True, slots=True)
class NetworkStepResult:
    """One replayable conservative network update and its mass account."""

    pre_densities: Mapping[str, NDArray[np.float64]]
    densities: Mapping[str, NDArray[np.float64]]
    flows: NetworkFluxResult
    network_spec: NetworkReplaySpec
    time: float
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
        if type(self.network_spec) is not NetworkReplaySpec:
            raise TypeError("network_spec must be an exact NetworkReplaySpec")
        self.network_spec.__post_init__()
        if type(self.flows) is not NetworkFluxResult:
            raise TypeError("flows must be an exact NetworkFluxResult")
        # Fail closed if a caller forged a nested frozen result around its
        # constructor, then presented it to this outer accounting record.
        NetworkFluxResult.__post_init__(self.flows)
        pre_densities = _freeze_array_mapping(
            self.pre_densities,
            name="pre_densities",
            nonnegative=True,
        )
        densities = _freeze_array_mapping(
            self.densities,
            name="densities",
            nonnegative=True,
        )
        dt = _positive_finite(self.dt, name="dt")
        time = _finite_scalar(self.time, name="time")
        if time != self.flows.time:
            raise ValueError("step time must exactly equal flows.time")
        cell_counts = _freeze_positive_integer_mapping(
            self.link_cell_counts,
            name="link_cell_counts",
        )
        cell_widths = _freeze_positive_float_mapping(
            self.link_cell_widths,
            name="link_cell_widths",
        )
        link_keys = set(densities)
        if set(pre_densities) != link_keys:
            raise ValueError("pre_densities and densities keys must exactly match")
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
            if pre_densities[link_id].shape != density.shape:
                raise ValueError(
                    f"pre_densities[{link_id!r}] shape must equal post density shape"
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

        expected_counts = {
            link.link_id: link.n_cells for link in self.network_spec.links
        }
        expected_widths = {
            link.link_id: link.dx for link in self.network_spec.links
        }
        if dict(cell_counts) != expected_counts:
            raise ValueError("link_cell_counts disagree with network_spec")
        if dict(cell_widths) != expected_widths:
            raise ValueError("link_cell_widths disagree with network_spec")
        if dict(self.flows.link_endpoints) != dict(self.network_spec.link_endpoints):
            raise ValueError("flows.link_endpoints disagree with network_spec")
        if dict(self.flows.node_topology) != dict(self.network_spec.node_topology):
            raise ValueError("flows.node_topology disagree with network_spec")
        if self.flows.source_link_ids != self.network_spec.source_link_ids:
            raise ValueError("flows source links disagree with network_spec")
        if self.flows.sink_link_ids != self.network_spec.sink_link_ids:
            raise ValueError("flows sink links disagree with network_spec")
        replayed_fluxes = _replay_network_fluxes(
            self.network_spec,
            state=pre_densities,
            raw_source_demands=self.flows.raw_source_demands,
            raw_sink_supplies=self.flows.raw_sink_supplies,
            node_flows=self.flows.node_flows,
            observed_link_fluxes=self.flows.link_fluxes,
        )
        replayed_densities = _replay_density_update(
            self.network_spec,
            state=pre_densities,
            link_fluxes=replayed_fluxes,
            dt=dt,
        )
        for link_id, expected_density in replayed_densities.items():
            if not np.array_equal(densities[link_id], expected_density):
                raise ValueError(
                    f"densities[{link_id!r}] disagrees with synchronous CTM replay"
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

        expected_mass_before = _identity_sum(
            (
                _identity_sum(
                    (
                        _identity_product(
                            float(value),
                            cell_widths[link_id],
                            name=f"pre_densities[{link_id!r}] cell mass",
                        )
                        for value in density
                    ),
                    name=f"pre_densities[{link_id!r}] mass",
                )
                for link_id, density in pre_densities.items()
            ),
            name="mass_before density identity",
        )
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
            ("mass_before", expected_mass_before),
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

        object.__setattr__(self, "pre_densities", pre_densities)
        object.__setattr__(self, "densities", densities)
        object.__setattr__(self, "time", time)
        object.__setattr__(self, "dt", dt)
        object.__setattr__(self, "link_cell_counts", cell_counts)
        object.__setattr__(self, "link_cell_widths", cell_widths)
        for name, value in scalars.items():
            object.__setattr__(self, name, value)
        object.__setattr__(self, "balance_residual", residual)


def _validate_mass_ledger_exact_types(ledger: MassLedger) -> None:
    if type(ledger) is not MassLedger:
        raise TypeError("ledger must be an exact MassLedger")
    if type(ledger.steps) is not tuple:
        raise TypeError("ledger.steps must be an exact tuple")
    for index, record in enumerate(ledger.steps):
        if type(record) is not MassBalanceStep:
            raise TypeError(
                f"ledger.steps[{index}] must be an exact MassBalanceStep"
            )


def _canonicalize_mass_ledger_scalars(ledger: MassLedger) -> None:
    initial_mass = _finite_scalar(
        ledger.initial_mass,
        name="ledger.initial_mass",
        nonnegative=True,
    )
    object.__setattr__(ledger, "initial_mass", initial_mass)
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
    signed_fields = (
        "time_start",
        "time_end",
        "balance_residual",
        "cumulative_balance_residual",
    )
    for index, record in enumerate(ledger.steps):
        if isinstance(record.step, (bool, np.bool_)) or not isinstance(
            record.step,
            (int, np.integer),
        ):
            raise TypeError(f"ledger.steps[{index}].step must be an integer")
        object.__setattr__(record, "step", int(record.step))
        for field_name in nonnegative_fields:
            value = _finite_scalar(
                getattr(record, field_name),
                name=f"ledger.steps[{index}].{field_name}",
                nonnegative=True,
            )
            object.__setattr__(record, field_name, value)
        for field_name in signed_fields:
            value = _finite_scalar(
                getattr(record, field_name),
                name=f"ledger.steps[{index}].{field_name}",
            )
            object.__setattr__(record, field_name, value)

def _validate_mass_ledger_fields(ledger: MassLedger) -> None:
    _validate_mass_ledger_exact_types(ledger)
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
    signed_fields = (
        "time_start",
        "time_end",
        "balance_residual",
        "cumulative_balance_residual",
    )
    for index, record in enumerate(ledger.steps):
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
    _validate_mass_ledger_exact_types(ledger)
    _canonicalize_mass_ledger_scalars(ledger)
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

    for record in records:
        MassBalanceStep.__post_init__(record)
    MassLedger.__post_init__(ledger)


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
    source_demand_history: Mapping[str, NDArray[np.float64]]
    sink_supply_history: Mapping[str, NDArray[np.float64]]
    ledger: MassLedger
    network_spec: NetworkReplaySpec
    dt: float
    link_cell_counts: Mapping[str, int]
    link_cell_widths: Mapping[str, float]
    link_endpoints: Mapping[str, tuple[str | None, str | None]]
    node_topology: Mapping[str, tuple[str, tuple[str, ...], tuple[str, ...]]]
    source_link_ids: frozenset[str]
    sink_link_ids: frozenset[str]

    def __post_init__(self) -> None:
        if type(self.network_spec) is not NetworkReplaySpec:
            raise TypeError("network_spec must be an exact NetworkReplaySpec")
        self.network_spec.__post_init__()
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
        source_demand_history = _freeze_array_mapping(
            self.source_demand_history,
            name="source_demand_history",
            nonnegative=True,
        )
        sink_supply_history = _freeze_array_mapping(
            self.sink_supply_history,
            name="sink_supply_history",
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
        expected_counts = {
            link.link_id: link.n_cells for link in self.network_spec.links
        }
        expected_widths = {
            link.link_id: link.dx for link in self.network_spec.links
        }
        if dict(link_endpoints) != dict(self.network_spec.link_endpoints):
            raise ValueError("link_endpoints disagree with network_spec")
        if dict(node_topology) != dict(self.network_spec.node_topology):
            raise ValueError("node_topology disagrees with network_spec")
        if source_link_ids != self.network_spec.source_link_ids:
            raise ValueError("source_link_ids disagree with network_spec")
        if sink_link_ids != self.network_spec.sink_link_ids:
            raise ValueError("sink_link_ids disagree with network_spec")
        if dict(cell_counts) != expected_counts:
            raise ValueError("link_cell_counts disagree with network_spec")
        if dict(cell_widths) != expected_widths:
            raise ValueError("link_cell_widths disagree with network_spec")
        for link in self.network_spec.links:
            validate_cfl(link.fd, dt=dt, dx=link.dx)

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
        if set(source_demand_history) != source_link_ids:
            raise ValueError(
                "source_demand_history keys must exactly match source_link_ids"
            )
        if set(sink_supply_history) != sink_link_ids:
            raise ValueError(
                "sink_supply_history keys must exactly match sink_link_ids"
            )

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
            self.network_spec.link_by_id[link_id].fd._density_array(history)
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
            ("source_demand_history", source_demand_history),
            ("sink_supply_history", sink_supply_history),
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

        for index, records in enumerate(frozen_node_history):
            pre_state = {
                link_id: history[index]
                for link_id, history in link_densities.items()
            }
            observed_fluxes = {
                link_id: history[index]
                for link_id, history in link_fluxes.items()
            }
            replayed_fluxes = _replay_network_fluxes(
                self.network_spec,
                state=pre_state,
                raw_source_demands={
                    link_id: float(history[index])
                    for link_id, history in source_demand_history.items()
                },
                raw_sink_supplies={
                    link_id: float(history[index])
                    for link_id, history in sink_supply_history.items()
                },
                node_flows=records,
                observed_link_fluxes=observed_fluxes,
            )
            replayed_densities = _replay_density_update(
                self.network_spec,
                state=pre_state,
                link_fluxes=replayed_fluxes,
                dt=dt,
            )
            for link_id, expected_density in replayed_densities.items():
                if not np.array_equal(
                    link_densities[link_id][index + 1], expected_density
                ):
                    raise ValueError(
                        f"link_densities[{link_id!r}][{index + 1}] disagrees "
                        "with synchronous CTM replay"
                    )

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
        object.__setattr__(self, "source_demand_history", source_demand_history)
        object.__setattr__(self, "sink_supply_history", sink_supply_history)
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

    @property
    def replay_spec(self) -> NetworkReplaySpec:
        """Return the immutable callable-free physics contract for result replay."""

        return NetworkReplaySpec(
            links=self.links,
            junctions=tuple(
                NetworkJunctionReplaySpec(
                    node_id=node.node_id,
                    node_type=node.node_type,
                    incoming_links=node.incoming_links,
                    outgoing_links=node.outgoing_links,
                    turning_ratios=node.turning_ratios,
                    priorities=node.priorities,
                    mutual_restriction_intervals=node.mutual_restriction_intervals,
                )
                for node in self.junctions
            ),
        )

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
        raw_source_demands: dict[str, float] = {}
        raw_sink_supplies: dict[str, float] = {}
        for link in self.links:
            density = state[link.link_id]
            if link.upstream_node is None:
                demand = _evaluate_flow(
                    self.source_demands[link.link_id],
                    time,
                    name=f"source_demands[{link.link_id!r}]",
                )
                raw_source_demands[link.link_id] = demand
                flow = min(demand, float(link.fd.supply(density[0])))
                fluxes[link.link_id][0] = flow
                source_inflows[link.link_id] = flow
            if link.downstream_node is None:
                supply = _evaluate_flow(
                    self.sink_supplies[link.link_id],
                    time,
                    name=f"sink_supplies[{link.link_id!r}]",
                )
                raw_sink_supplies[link.link_id] = supply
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
            elif node.node_type == "mutual_restriction_partial_fifo":
                ratios = np.asarray(node.turning_ratios, dtype=np.float64)
                factor_matrix = factors.reshape(
                    len(incoming_links),
                    len(outgoing_links),
                )
                output_factors = factor_matrix[0]
                nominal_output_capacities = np.asarray(
                    [
                        min(
                            _runtime_finite_sum(
                                (
                                    ratios[input_index, output_index]
                                    * incoming.fd.capacity
                                    for input_index, incoming in enumerate(
                                        incoming_links
                                    )
                                ),
                                name=(
                                    f"node[{node.node_id}] output[{output_index}] "
                                    "oriented nominal capacity"
                                ),
                            ),
                            outgoing.fd.capacity,
                        )
                        for output_index, outgoing in enumerate(outgoing_links)
                    ],
                    dtype=np.float64,
                )
                movement_capacities = output_factors * nominal_output_capacities
                if np.any(
                    (output_factors > 0.0)
                    & (nominal_output_capacities > 0.0)
                    & (movement_capacities == 0.0)
                ):
                    raise ValueError(
                        f"node[{node.node_id}] positive partial-FIFO output capacity "
                        "underflows in float64"
                    )
                effective_demands = raw_demands.copy()
                effective_supplies = np.minimum(raw_supplies, movement_capacities)
                result = mutual_restriction_partial_fifo_junction(
                    effective_demands,
                    ratios,
                    np.asarray(node.priorities, dtype=np.float64),
                    effective_supplies,
                    np.asarray(
                        node.mutual_restriction_intervals,
                        dtype=np.float64,
                    ),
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
                turning_ratios=(
                    node.turning_ratios
                    if node.node_type == "mutual_restriction_partial_fifo"
                    else None
                ),
                priorities=(
                    node.priorities
                    if node.node_type == "mutual_restriction_partial_fifo"
                    else None
                ),
                mutual_restriction_intervals=(
                    node.mutual_restriction_intervals
                    if node.node_type == "mutual_restriction_partial_fifo"
                    else None
                ),
            )

        for link_id, values in fluxes.items():
            if not np.all(np.isfinite(values)) or np.any(values < 0.0):
                raise RuntimeError(f"link[{link_id}] has an unset or invalid interface flow")
        return NetworkFluxResult(
            link_fluxes=fluxes,
            node_flows=node_flows,
            source_inflows=source_inflows,
            sink_outflows=sink_outflows,
            time=time,
            raw_source_demands=raw_source_demands,
            raw_sink_supplies=raw_sink_supplies,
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
            if np.any(next_density < 0.0) or np.any(
                next_density > link.fd.jam_density
            ):
                raise RuntimeError(
                    f"link[{link.link_id}] update left [0, jam_density] despite valid CFL"
                )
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
            pre_densities=state,
            densities=updated,
            flows=flows,
            network_spec=self.replay_spec,
            time=time,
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
        source_demand_history = {
            link_id: np.empty(steps, dtype=np.float64) for link_id in self.source_demands
        }
        sink_supply_history = {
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
            for link_id, value in result.flows.raw_source_demands.items():
                source_demand_history[link_id][index] = value
            for link_id, value in result.flows.raw_sink_supplies.items():
                sink_supply_history[link_id][index] = value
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
            source_demand_history=source_demand_history,
            sink_supply_history=sink_supply_history,
            ledger=MassLedger(initial_mass=initial_mass, steps=tuple(records)),
            network_spec=self.replay_spec,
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
