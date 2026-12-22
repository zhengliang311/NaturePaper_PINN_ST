"""Step-coupled external queues for a road-network CTM.

The coupling in this module supports one or more external sources, exactly one
aggregate conserved vehicle class, and one or more external sinks.  At every
source boundary it computes ``Q / dt + arrival`` before advancing the network,
supplies that value as the source-link demand, uses the realised source inflow
as admission, and then applies the canonical non-negative full-drain queue
update.

This is a software verification primitive.  It neither allocates aggregate
flow among several vehicle classes nor infers a total-delay estimand.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np
from numpy.typing import NDArray

from .ctm import MassBalanceStep, MassLedger
from .external_queue import (
    AugmentedMassLedger,
    ExternalQueueTrajectory,
    evolve_external_queues,
    reconstruct_augmented_mass_ledger,
)
from .fundamental_diagram import TriangularFundamentalDiagram
from .general_junction import GeneralJunctionFlowResult
from .junctions import JunctionFlowResult
from .network import (
    NetworkJunction,
    NetworkJunctionReplaySpec,
    NetworkLink,
    NetworkNodeFlow,
    NetworkReplaySpec,
    NetworkSimulationResult,
    NetworkStepResult,
    SynchronousNetworkCTM,
)
from .partial_fifo import PartialFIFOFlowResult

_MAPPING_PROXY_TYPE = type(MappingProxyType({}))
_EXACT_MAPPING_TYPES = (dict, _MAPPING_PROXY_TYPE)
_EXACT_NUMPY_REAL_TYPES = frozenset(
    {
        np.dtype(code).type
        for code in (
            "i1",
            "i2",
            "i4",
            "i8",
            "u1",
            "u2",
            "u4",
            "u8",
            "f2",
            "f4",
            "f8",
            np.dtype(np.longdouble).str,
        )
    }
)


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact built-in string")
    if not value or value != value.strip():
        raise ValueError(f"{name} must be non-empty and whitespace-trimmed")
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{name} must be representable as strict UTF-8") from exc
    return value


def _ordered_identifiers(values: object, *, name: str) -> tuple[str, ...]:
    if type(values) is not tuple:
        raise TypeError(f"{name} must be an exact tuple of identifiers")
    identifiers = tuple(
        _identifier(value, name=f"{name}[{index}]") for index, value in enumerate(values)
    )
    if not identifiers:
        raise ValueError(f"{name} must not be empty")
    if len(set(identifiers)) != len(identifiers):
        raise ValueError(f"{name} must contain unique identifiers")
    return identifiers


def _strict_real(value: object, *, name: str) -> float:
    """Convert only explicit Python or official NumPy real scalar types."""

    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be real, not boolean")
    if type(value) not in (int, float) and type(value) not in _EXACT_NUMPY_REAL_TYPES:
        raise TypeError(f"{name} must be a built-in int/float or NumPy integer/floating scalar")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _strict_binary64(value: object, *, name: str, nonnegative: bool) -> float:
    if isinstance(value, (bool, np.bool_)) or type(value) not in (float, np.float64):
        raise TypeError(f"{name} must be an exact binary64 scalar")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    if nonnegative and result < 0.0:
        raise ValueError(f"{name} must be non-negative")
    return result


def _strict_float64_array(
    values: object,
    *,
    name: str,
    ndim: int,
    nonnegative: bool,
) -> NDArray[np.float64]:
    if type(values) is not np.ndarray:
        raise TypeError(f"{name} must be an exact NumPy ndarray")
    if values.dtype != np.dtype(np.float64):
        raise TypeError(f"{name} must have float64 dtype without coercion")
    if values.ndim != ndim:
        raise ValueError(f"{name} must be {ndim}-dimensional")
    result = np.array(values, dtype=np.float64, order="C", copy=True)
    if not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must contain only finite values")
    if nonnegative and np.any(result < 0.0):
        raise ValueError(f"{name} must contain only non-negative values")
    return _readonly(result)


def _readonly(values: NDArray[np.float64]) -> NDArray[np.float64]:
    contiguous = np.ascontiguousarray(values, dtype=np.float64)
    return np.frombuffer(contiguous.tobytes(order="C"), dtype=np.float64).reshape(contiguous.shape)


def _strict_ordered_array_mapping(
    values: object,
    *,
    name: str,
    identifiers: tuple[str, ...],
    expected_shapes: Mapping[str, tuple[int, ...]],
    nonnegative: bool,
) -> Mapping[str, NDArray[np.float64]]:
    if type(values) not in _EXACT_MAPPING_TYPES:
        raise TypeError(f"{name} must be an exact dict or mappingproxy")
    keys = tuple(values.keys())  # type: ignore[union-attr]
    for index, key in enumerate(keys):
        _identifier(key, name=f"{name} key[{index}]")
    if keys != identifiers:
        raise ValueError(f"{name} keys and order must exactly match link_ids")
    frozen: dict[str, NDArray[np.float64]] = {}
    for identifier in identifiers:
        value = values[identifier]  # type: ignore[index]
        array = _strict_float64_array(
            value,
            name=f"{name}[{identifier!r}]",
            ndim=len(expected_shapes[identifier]),
            nonnegative=nonnegative,
        )
        if array.shape != expected_shapes[identifier]:
            raise ValueError(
                f"{name}[{identifier!r}] must have shape {expected_shapes[identifier]!r}"
            )
        frozen[identifier] = array
    return MappingProxyType(frozen)


def _strict_lane_counts(
    values: object,
    *,
    link_ids: tuple[str, ...],
) -> Mapping[str, int]:
    if type(values) not in _EXACT_MAPPING_TYPES:
        raise TypeError("lane_counts must be an exact dict or mappingproxy")
    keys = tuple(values.keys())  # type: ignore[union-attr]
    for index, key in enumerate(keys):
        _identifier(key, name=f"lane_counts key[{index}]")
    if keys != link_ids:
        raise ValueError("lane_counts keys and order must exactly match link_ids")
    frozen: dict[str, int] = {}
    for link_id in link_ids:
        raw = values[link_id]  # type: ignore[index]
        if type(raw) is not int:
            raise TypeError(f"lane_counts[{link_id!r}] must be an exact built-in integer")
        if raw <= 0:
            raise ValueError(f"lane_counts[{link_id!r}] must be strictly positive")
        if raw != 1:
            raise ValueError(
                f"lane_counts[{link_id!r}] must equal one because the current "
                "single-lane CTM ledger and boundary flows have no lane scaling"
            )
        frozen[link_id] = raw
    return MappingProxyType(frozen)


def _strict_boundary_mapping_keys(
    values: Mapping[object, object],
    *,
    name: str,
    expected: tuple[str, ...],
) -> None:
    keys = tuple(values.keys())
    for index, key in enumerate(keys):
        _identifier(key, name=f"{name} key[{index}]")
    if len(keys) != len(expected) or set(keys) != set(expected):
        raise ValueError(f"{name} keys must exactly match the corresponding external links")


def _require_exact_ordered_mapping_keys(
    values: object,
    *,
    name: str,
    expected: tuple[str, ...],
) -> None:
    if type(values) not in _EXACT_MAPPING_TYPES:
        raise TypeError(f"{name} must be an exact dict or mappingproxy")
    keys = tuple(values.keys())  # type: ignore[union-attr]
    for index, key in enumerate(keys):
        _identifier(key, name=f"{name} key[{index}]")
    if keys != expected:
        raise ValueError(f"{name} keys and order must exactly match canonical identity")


def _require_exact_identifier_frozenset(
    values: object,
    *,
    name: str,
    expected: tuple[str, ...],
) -> None:
    if type(values) is not frozenset:
        raise TypeError(f"{name} must be an exact frozenset")
    for value in values:
        _identifier(value, name=f"{name} member")
    if values != frozenset(expected):
        raise ValueError(f"{name} must exactly match canonical identity")


def _has_immutable_bytes_backing(values: NDArray[np.float64]) -> bool:
    base: object = values
    seen: set[int] = set()
    while type(base) is np.ndarray:
        if id(base) in seen:
            return False
        seen.add(id(base))
        base = base.base
    return type(base) is bytes


def _require_evidence_array(values: object, *, name: str) -> NDArray[np.float64]:
    if (
        type(values) is not np.ndarray
        or values.dtype != np.dtype(np.float64)
        or values.flags.writeable
        or not values.flags.c_contiguous
        or not _has_immutable_bytes_backing(values)
    ):
        raise TypeError(f"{name} must be immutable exact C-contiguous float64 evidence")
    if not np.all(np.isfinite(values)):
        raise ValueError(f"{name} must contain only finite values")
    return values


def _require_exact_float(value: object, *, name: str) -> float:
    if type(value) is not float:
        raise TypeError(f"{name} must be an exact built-in float")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    return value


def _require_exact_float_tuple_tree(value: object, *, name: str) -> None:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    for index, item in enumerate(value):
        if type(item) is tuple:
            _require_exact_float_tuple_tree(item, name=f"{name}[{index}]")
        else:
            _require_exact_float(item, name=f"{name}[{index}]")


def _require_identifier_tuple(value: object, *, name: str) -> tuple[str, ...]:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    return tuple(_identifier(item, name=f"{name}[{index}]") for index, item in enumerate(value))


def _strict_flow_value(value: object, *, name: str, upper: float | None = None) -> float:
    result = _strict_real(value, name=name)
    if result < 0.0:
        raise ValueError(f"{name} must be non-negative")
    if upper is not None and result > upper:
        raise ValueError(f"{name} must be no greater than {upper:g}")
    return result


def _strict_signal(
    signal: object,
    *,
    name: str,
    upper: float | None = None,
) -> float | Callable[[float], float]:
    if callable(signal):

        def checked(time: float, *, _signal: object = signal) -> float:
            value = _signal(time)  # type: ignore[operator]
            return _strict_flow_value(value, name=f"{name}({time.hex()})", upper=upper)

        return checked
    return _strict_flow_value(signal, name=name, upper=upper)


def _validate_numeric_structure(values: object, *, name: str) -> None:
    """Reject conversion-bearing containers before a legacy constructor sees them."""

    if type(values) is tuple:
        for index, value in enumerate(values):
            _validate_numeric_structure(value, name=f"{name}[{index}]")
        return
    if type(values) is np.ndarray:
        if values.dtype != np.dtype(np.float64):
            raise TypeError(f"{name} must have float64 dtype without coercion")
        if not np.all(np.isfinite(values)):
            raise ValueError(f"{name} must contain only finite values")
        return
    _strict_real(values, name=name)


def _safe_static_network(
    network: object,
) -> tuple[
    tuple[NetworkLink, ...],
    tuple[NetworkJunction, ...],
    Mapping[str, float | Callable[[float], float]],
]:
    """Defensively validate and clone the static part of a strict solver."""

    if type(network) is not SynchronousNetworkCTM:
        raise TypeError("network must be an exact SynchronousNetworkCTM")
    if type(network.links) is not tuple or type(network.junctions) is not tuple:
        raise TypeError("network links and junctions must be exact tuples")
    if (
        type(network.source_demands) not in _EXACT_MAPPING_TYPES
        or type(network.sink_supplies) not in _EXACT_MAPPING_TYPES
    ):
        raise TypeError("network boundary signals must be exact dicts or mappingproxies")
    _strict_binary64(network.dt, name="network.dt", nonnegative=True)
    _strict_binary64(
        network.mass_balance_tolerance,
        name="network.mass_balance_tolerance",
        nonnegative=True,
    )
    if type(network.require_acyclic) is not bool:
        raise TypeError("network.require_acyclic must be an exact boolean")

    links: list[NetworkLink] = []
    for index, link in enumerate(network.links):
        if type(link) is not NetworkLink:
            raise TypeError(f"network.links[{index}] must be an exact NetworkLink")
        if type(link.fd) is not TriangularFundamentalDiagram:
            raise TypeError(f"network.links[{index}].fd must be exact")
        _identifier(link.link_id, name=f"network.links[{index}].link_id")
        for endpoint_name, endpoint in (
            ("upstream_node", link.upstream_node),
            ("downstream_node", link.downstream_node),
        ):
            if endpoint is not None:
                _identifier(
                    endpoint,
                    name=f"network.links[{index}].{endpoint_name}",
                )
        for field_name, value in (
            ("length", link.length),
            ("free_flow_speed", link.fd.free_flow_speed),
            ("congestion_wave_speed", link.fd.congestion_wave_speed),
            ("jam_density", link.fd.jam_density),
        ):
            checked = _strict_real(value, name=f"link[{link.link_id}].{field_name}")
            if checked <= 0.0:
                raise ValueError(f"link[{link.link_id}].{field_name} must be positive")
        if type(link.n_cells) is not int:
            raise TypeError(f"link[{link.link_id}].n_cells must be an exact integer")
        links.append(
            NetworkLink(
                link_id=link.link_id,
                fd=TriangularFundamentalDiagram(
                    link.fd.free_flow_speed,
                    link.fd.congestion_wave_speed,
                    link.fd.jam_density,
                ),
                length=link.length,
                n_cells=link.n_cells,
                upstream_node=link.upstream_node,
                downstream_node=link.downstream_node,
            )
        )

    junctions: list[NetworkJunction] = []
    for index, node in enumerate(network.junctions):
        if type(node) is not NetworkJunction:
            raise TypeError(f"network.junctions[{index}] must be an exact NetworkJunction")
        _identifier(node.node_id, name=f"network.junctions[{index}].node_id")
        for axis_name, identifiers in (
            ("incoming_links", node.incoming_links),
            ("outgoing_links", node.outgoing_links),
        ):
            if type(identifiers) is not tuple:
                raise TypeError(f"network.junctions[{index}].{axis_name} must be an exact tuple")
            for identifier_index, identifier in enumerate(identifiers):
                _identifier(
                    identifier,
                    name=(f"network.junctions[{index}].{axis_name}[{identifier_index}]"),
                )
        checked_factors = tuple(
            _strict_signal(
                factor,
                name=f"node[{node.node_id}].movement_capacity_factors[{factor_index}]",
                upper=1.0,
            )
            for factor_index, factor in enumerate(node.movement_capacity_factors)
        )
        for field_name, values in (
            ("turning_ratios", node.turning_ratios),
            ("priorities", node.priorities),
            ("mutual_restriction_intervals", node.mutual_restriction_intervals),
        ):
            if values is not None:
                _validate_numeric_structure(
                    values,
                    name=f"node[{node.node_id}].{field_name}",
                )
        factor_argument = () if node.node_type == "general_full_fifo" else checked_factors
        junctions.append(
            NetworkJunction(
                node_id=node.node_id,
                node_type=node.node_type,
                incoming_links=node.incoming_links,
                outgoing_links=node.outgoing_links,
                turning_ratios=node.turning_ratios,
                priorities=node.priorities,
                movement_capacity_factors=factor_argument,
                fifo_mode=node.fifo_mode,
                mutual_restriction_intervals=node.mutual_restriction_intervals,
            )
        )

    expected_source_ids = tuple(link.link_id for link in links if link.upstream_node is None)
    expected_sink_ids = tuple(link.link_id for link in links if link.downstream_node is None)
    _strict_boundary_mapping_keys(
        network.source_demands,
        name="source_demands",
        expected=expected_source_ids,
    )
    _strict_boundary_mapping_keys(
        network.sink_supplies,
        name="sink_supplies",
        expected=expected_sink_ids,
    )

    # The original source demand is intentionally not evaluated, but a constant
    # textual/hostile value is still rejected at this scientific-input boundary.
    for link_id, signal in network.source_demands.items():
        if not callable(signal):
            _strict_flow_value(signal, name=f"source_demands[{link_id!r}]")
    sink_supplies = MappingProxyType(
        {
            link_id: _strict_signal(
                signal,
                name=f"sink_supplies[{link_id!r}]",
            )
            for link_id, signal in network.sink_supplies.items()
        }
    )

    # This invokes no callable signal and detects forged incidence or CFL state.
    SynchronousNetworkCTM.__post_init__(network)
    return tuple(links), tuple(junctions), sink_supplies


def _finite_sum(values: tuple[float, ...], *, name: str) -> float:
    try:
        result = math.fsum(values)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{name} must remain finite") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must remain finite")
    return result


def _reconstruct_network_mass(
    *,
    network_spec: NetworkReplaySpec,
    link_densities: Mapping[str, NDArray[np.float64]],
    lane_counts: Mapping[str, int],
) -> NDArray[np.float64]:
    horizon = next(iter(link_densities.values())).shape[0]
    masses = np.empty(horizon, dtype=np.float64)
    for boundary in range(horizon):
        link_terms: list[float] = []
        for link in network_spec.links:
            cell_terms = tuple(
                float(density) * link.dx * lane_counts[link.link_id]
                for density in link_densities[link.link_id][boundary]
            )
            if not all(math.isfinite(value) for value in cell_terms):
                raise ValueError("independently reconstructed cell mass must remain finite")
            link_terms.append(
                _finite_sum(
                    cell_terms,
                    name=f"link[{link.link_id}] independently reconstructed mass",
                )
            )
        masses[boundary] = _finite_sum(
            tuple(link_terms),
            name=f"independently reconstructed network mass[{boundary}]",
        )
    return _readonly(masses)


def _solver_mass_history(ledger: MassLedger) -> NDArray[np.float64]:
    return _readonly(
        np.asarray(
            (float(ledger.initial_mass),)
            + tuple(float(record.mass_after) for record in ledger.steps),
            dtype=np.float64,
        )
    )


def _build_solver_ledger(
    steps: tuple[NetworkStepResult, ...],
    *,
    times: NDArray[np.float64],
) -> MassLedger:
    initial_mass = float(steps[0].mass_before)
    cumulative_inflow = 0.0
    cumulative_outflow = 0.0
    cumulative_source = 0.0
    records: list[MassBalanceStep] = []
    for index, result in enumerate(steps):
        cumulative_inflow = _finite_sum(
            (cumulative_inflow, float(result.inflow_mass)),
            name="solver cumulative inflow mass",
        )
        cumulative_outflow = _finite_sum(
            (cumulative_outflow, float(result.outflow_mass)),
            name="solver cumulative outflow mass",
        )
        cumulative_source = _finite_sum(
            (cumulative_source, float(result.source_mass)),
            name="solver cumulative source mass",
        )
        cumulative_residual = _finite_sum(
            (
                float(result.mass_after),
                -initial_mass,
                -cumulative_inflow,
                cumulative_outflow,
                -cumulative_source,
            ),
            name="solver cumulative balance residual",
        )
        records.append(
            MassBalanceStep(
                step=index,
                time_start=float(times[index]),
                time_end=float(times[index + 1]),
                mass_before=float(result.mass_before),
                inflow_mass=float(result.inflow_mass),
                outflow_mass=float(result.outflow_mass),
                source_mass=float(result.source_mass),
                mass_after=float(result.mass_after),
                balance_residual=float(result.balance_residual),
                cumulative_inflow_mass=cumulative_inflow,
                cumulative_outflow_mass=cumulative_outflow,
                cumulative_source_mass=cumulative_source,
                cumulative_balance_residual=cumulative_residual,
            )
        )
    return MassLedger(initial_mass=initial_mass, steps=tuple(records))


def _update_digest(digest: hashlib._Hash, label: str, payload: bytes) -> None:  # type: ignore[name-defined]
    for token in (label.encode("utf-8", errors="strict"), payload):
        digest.update(len(token).to_bytes(8, byteorder="big", signed=False))
        digest.update(token)


def _digest_identifier_tuple(
    digest: hashlib._Hash,  # type: ignore[name-defined]
    label: str,
    values: tuple[str, ...],
) -> None:
    _update_digest(digest, f"{label}.count", str(len(values)).encode("ascii"))
    for index, value in enumerate(values):
        _update_digest(digest, f"{label}[{index}]", value.encode("utf-8"))


def _digest_array(
    digest: hashlib._Hash,  # type: ignore[name-defined]
    label: str,
    values: NDArray[np.float64],
) -> None:
    _update_digest(digest, f"{label}.shape", repr(values.shape).encode("ascii"))
    _update_digest(digest, f"{label}.float64-c", values.tobytes(order="C"))


def _digest_network_spec(
    digest: hashlib._Hash,  # type: ignore[name-defined]
    spec: NetworkReplaySpec,
) -> None:
    _update_digest(digest, "network_spec.links.count", str(len(spec.links)).encode("ascii"))
    for index, link in enumerate(spec.links):
        prefix = f"network_spec.links[{index}]"
        _update_digest(digest, f"{prefix}.link_id", link.link_id.encode("utf-8"))
        for endpoint_name, endpoint in (
            ("upstream_node", link.upstream_node),
            ("downstream_node", link.downstream_node),
        ):
            payload = b"NONE" if endpoint is None else endpoint.encode("utf-8")
            _update_digest(digest, f"{prefix}.{endpoint_name}", payload)
        for name, value in (
            ("length", link.length),
            ("free_flow_speed", link.fd.free_flow_speed),
            ("congestion_wave_speed", link.fd.congestion_wave_speed),
            ("jam_density", link.fd.jam_density),
        ):
            _update_digest(digest, f"{prefix}.{name}", float(value).hex().encode("ascii"))
        _update_digest(digest, f"{prefix}.n_cells", str(link.n_cells).encode("ascii"))
    _update_digest(
        digest,
        "network_spec.junctions.count",
        str(len(spec.junctions)).encode("ascii"),
    )
    for index, node in enumerate(spec.junctions):
        prefix = f"network_spec.junctions[{index}]"
        _update_digest(digest, f"{prefix}.node_id", node.node_id.encode("utf-8"))
        _update_digest(digest, f"{prefix}.node_type", node.node_type.encode("ascii"))
        _digest_identifier_tuple(digest, f"{prefix}.incoming", node.incoming_links)
        _digest_identifier_tuple(digest, f"{prefix}.outgoing", node.outgoing_links)
        for field_name, values in (
            ("turning_ratios", node.turning_ratios),
            ("priorities", node.priorities),
        ):
            if values is None:
                _update_digest(digest, f"{prefix}.{field_name}", b"NONE")
            else:
                _digest_array(
                    digest,
                    f"{prefix}.{field_name}",
                    np.asarray(values, dtype=np.float64),
                )
        if node.mutual_restriction_intervals is not None:
            _digest_array(
                digest,
                f"{prefix}.mutual_restriction_intervals",
                node.mutual_restriction_intervals,
            )


def _network_evidence_digest(result: NetworkSimulationResult) -> str:
    digest = hashlib.sha256()
    _update_digest(digest, "namespace", b"MCORE02_QUEUED_NETWORK_EVIDENCE_V01")
    _digest_network_spec(digest, result.network_spec)
    _digest_array(digest, "times", result.times)
    link_ids = tuple(link.link_id for link in result.network_spec.links)
    source_ids = tuple(link_id for link_id in link_ids if link_id in result.source_link_ids)
    sink_ids = tuple(link_id for link_id in link_ids if link_id in result.sink_link_ids)
    for link_id in link_ids:
        _digest_array(digest, f"link_densities.{link_id}", result.link_densities[link_id])
        _digest_array(digest, f"link_fluxes.{link_id}", result.link_fluxes[link_id])
    for source_id in source_ids:
        _digest_array(
            digest,
            f"source_demand_history.{source_id}",
            result.source_demand_history[source_id],
        )
        _digest_array(
            digest,
            f"source_inflows.{source_id}",
            result.source_inflows[source_id],
        )
    for sink_id in sink_ids:
        _digest_array(
            digest,
            f"sink_supply_history.{sink_id}",
            result.sink_supply_history[sink_id],
        )
        _digest_array(digest, f"sink_outflows.{sink_id}", result.sink_outflows[sink_id])
    ordered_node_ids = tuple(node.node_id for node in result.network_spec.junctions)
    for step_index, node_mapping in enumerate(result.node_flow_history):
        if tuple(node_mapping) != ordered_node_ids:
            raise ValueError("node_flow_history mapping order must match network replay-spec order")
        for node_id in ordered_node_ids:
            record = node_mapping[node_id]
            prefix = f"node_flow_history[{step_index}].{node_id}"
            _update_digest(digest, f"{prefix}.node_id", record.node_id.encode("utf-8"))
            _update_digest(
                digest,
                f"{prefix}.node_type",
                record.node_type.encode("ascii"),
            )
            _digest_identifier_tuple(
                digest,
                f"{prefix}.incoming_links",
                record.incoming_links,
            )
            _digest_identifier_tuple(
                digest,
                f"{prefix}.outgoing_links",
                record.outgoing_links,
            )
            for field_name in (
                "raw_incoming_demands",
                "raw_outgoing_supplies",
                "effective_incoming_demands",
                "effective_outgoing_supplies",
                "movement_capacity_factors",
            ):
                _digest_array(
                    digest,
                    f"{prefix}.{field_name}",
                    getattr(record, field_name),
                )
            for field_name in (
                "turning_ratios",
                "priorities",
                "mutual_restriction_intervals",
            ):
                values = getattr(record, field_name)
                if values is None:
                    _update_digest(digest, f"{prefix}.{field_name}", b"NONE")
                else:
                    _digest_array(digest, f"{prefix}.{field_name}", values)

            flow_result = record.result
            result_prefix = f"{prefix}.result"
            _update_digest(
                digest,
                f"{result_prefix}.exact_type",
                type(flow_result).__name__.encode("ascii"),
            )
            if type(flow_result) not in (
                JunctionFlowResult,
                GeneralJunctionFlowResult,
                PartialFIFOFlowResult,
            ):
                raise TypeError("node result must have an exact supported flow-result type")
            if type(flow_result) in (GeneralJunctionFlowResult, PartialFIFOFlowResult):
                _digest_array(
                    digest,
                    f"{result_prefix}.movement_flows",
                    flow_result.movement_flows,
                )
                _update_digest(
                    digest,
                    f"{result_prefix}.iterations",
                    str(flow_result.iterations).encode("ascii"),
                )
            _digest_array(
                digest,
                f"{result_prefix}.incoming_flows",
                flow_result.incoming_flows,
            )
            _digest_array(
                digest,
                f"{result_prefix}.outgoing_flows",
                flow_result.outgoing_flows,
            )
            _update_digest(
                digest,
                f"{result_prefix}.residual",
                float(flow_result.residual).hex().encode("ascii"),
            )
            _digest_identifier_tuple(
                digest,
                f"{result_prefix}.active_constraints",
                flow_result.active_constraints,
            )
    ledger_values = np.asarray(
        [
            [
                record.mass_before,
                record.inflow_mass,
                record.outflow_mass,
                record.source_mass,
                record.mass_after,
                record.balance_residual,
                record.cumulative_inflow_mass,
                record.cumulative_outflow_mass,
                record.cumulative_source_mass,
                record.cumulative_balance_residual,
            ]
            for record in result.ledger.steps
        ],
        dtype=np.float64,
    )
    _update_digest(
        digest,
        "solver_ledger.initial_mass",
        float(result.ledger.initial_mass).hex().encode("ascii"),
    )
    _digest_array(digest, "solver_ledger.steps", ledger_values)
    return digest.hexdigest()


def _result_binding(
    *,
    source_link_ids: tuple[str, ...],
    sink_link_ids: tuple[str, ...],
    class_ids: tuple[str, ...],
    link_ids: tuple[str, ...],
    lane_counts: Mapping[str, int],
    mass_balance_tolerance: float,
    require_acyclic: bool,
    network_result: NetworkSimulationResult,
    external_queues: ExternalQueueTrajectory,
    augmented_mass_ledger: AugmentedMassLedger,
    reconstructed_network_mass: NDArray[np.float64],
    solver_independent_mass_difference: NDArray[np.float64],
) -> str:
    digest = hashlib.sha256()
    _update_digest(digest, "namespace", b"MCORE02_QUEUED_NETWORK_RESULT_V01")
    for name, values in (
        ("source_link_ids", source_link_ids),
        ("sink_link_ids", sink_link_ids),
        ("class_ids", class_ids),
        ("link_ids", link_ids),
    ):
        _digest_identifier_tuple(digest, name, values)
    for link_id in link_ids:
        _update_digest(
            digest,
            f"lane_counts.{link_id}",
            str(lane_counts[link_id]).encode("ascii"),
        )
    _update_digest(
        digest,
        "mass_balance_tolerance",
        mass_balance_tolerance.hex().encode("ascii"),
    )
    _update_digest(
        digest,
        "require_acyclic",
        b"true" if require_acyclic else b"false",
    )
    _update_digest(
        digest,
        "network_evidence_sha256",
        _network_evidence_digest(network_result).encode("ascii"),
    )
    _update_digest(
        digest,
        "external_queue_binding_sha256",
        external_queues.ordered_axis_binding_sha256.encode("ascii"),
    )
    _update_digest(
        digest,
        "augmented_mass_binding_sha256",
        augmented_mass_ledger.ordered_axis_binding_sha256.encode("ascii"),
    )
    _digest_array(digest, "reconstructed_network_mass", reconstructed_network_mass)
    _digest_array(
        digest,
        "solver_independent_mass_difference",
        solver_independent_mass_difference,
    )
    return digest.hexdigest()


def _validate_residuals(
    *,
    network_result: NetworkSimulationResult,
    reconstructed_network_mass: NDArray[np.float64],
    augmented: AugmentedMassLedger,
    tolerance: float,
) -> None:
    solver_mass = _solver_mass_history(network_result.ledger)
    differences = reconstructed_network_mass - solver_mass
    for boundary, difference in enumerate(differences):
        scale = max(
            1.0,
            abs(float(reconstructed_network_mass[boundary])),
            abs(float(solver_mass[boundary])),
        )
        if abs(float(difference)) > tolerance * scale:
            raise ValueError(
                "independent density*dx*lane_count mass disagrees with the solver "
                f"ledger at boundary {boundary}"
            )

    queue = augmented.external_queues
    cumulative_arrival = 0.0
    cumulative_sink = 0.0
    for step in range(queue.step_count):
        arrival_mass = queue.dt * float(np.sum(queue.arrival_rates[step], dtype=np.float64))
        sink_mass = queue.dt * float(np.sum(augmented.sink_discharge_rates[step], dtype=np.float64))
        cumulative_arrival = _finite_sum(
            (cumulative_arrival, arrival_mass),
            name="cumulative external arrival mass",
        )
        cumulative_sink = _finite_sum(
            (cumulative_sink, sink_mass),
            name="cumulative external sink mass",
        )
        step_scale = max(
            1.0,
            abs(float(augmented.augmented_mass[step])),
            abs(float(augmented.augmented_mass[step + 1])),
            abs(arrival_mass),
            abs(sink_mass),
        )
        if abs(float(augmented.step_residuals[step])) > tolerance * step_scale:
            raise ValueError(f"augmented mass ledger failed at step {step}")
        cumulative_scale = max(
            1.0,
            abs(float(augmented.augmented_mass[0])),
            abs(float(augmented.augmented_mass[step + 1])),
            abs(cumulative_arrival),
            abs(cumulative_sink),
        )
        if abs(float(augmented.cumulative_residuals[step])) > tolerance * cumulative_scale:
            raise ValueError(f"augmented cumulative mass ledger failed at step {step}")


def _preflight_network_result_evidence(result: NetworkSimulationResult) -> None:
    """Reject noncanonical nested runtime types before legacy replay conversion."""

    _require_evidence_array(result.times, name="network_result.times")
    _require_exact_float(result.dt, name="network_result.dt")
    spec = result.network_spec
    if type(spec) is not NetworkReplaySpec:
        raise TypeError("network_result.network_spec must be exact")
    if type(spec.links) is not tuple or type(spec.junctions) is not tuple:
        raise TypeError("network replay-spec axes must be exact tuples")
    for link_index, link in enumerate(spec.links):
        if type(link) is not NetworkLink or type(link.fd) is not TriangularFundamentalDiagram:
            raise TypeError("network replay-spec links and FDs must have exact runtime types")
        _identifier(link.link_id, name=f"network_spec.links[{link_index}].link_id")
        for endpoint_name, endpoint in (
            ("upstream_node", link.upstream_node),
            ("downstream_node", link.downstream_node),
        ):
            if endpoint is not None:
                _identifier(endpoint, name=f"network_spec.links[{link_index}].{endpoint_name}")
        _require_exact_float(link.length, name=f"network_spec.links[{link_index}].length")
        if type(link.n_cells) is not int:
            raise TypeError(f"network_spec.links[{link_index}].n_cells must be an exact integer")
        for field_name in (
            "free_flow_speed",
            "congestion_wave_speed",
            "jam_density",
        ):
            _require_exact_float(
                getattr(link.fd, field_name),
                name=f"network_spec.links[{link_index}].fd.{field_name}",
            )
    for node_index, node in enumerate(spec.junctions):
        if type(node) is not NetworkJunctionReplaySpec:
            raise TypeError("network replay-spec junctions must have exact runtime types")
        _identifier(node.node_id, name=f"network_spec.junctions[{node_index}].node_id")
        _identifier(node.node_type, name=f"network_spec.junctions[{node_index}].node_type")
        _require_identifier_tuple(
            node.incoming_links,
            name=f"network_spec.junctions[{node_index}].incoming_links",
        )
        _require_identifier_tuple(
            node.outgoing_links,
            name=f"network_spec.junctions[{node_index}].outgoing_links",
        )
        for field_name in ("turning_ratios", "priorities"):
            values = getattr(node, field_name)
            if values is not None:
                _require_exact_float_tuple_tree(
                    values,
                    name=f"network_spec.junctions[{node_index}].{field_name}",
                )
        if node.mutual_restriction_intervals is not None:
            _require_evidence_array(
                node.mutual_restriction_intervals,
                name=(f"network_spec.junctions[{node_index}].mutual_restriction_intervals"),
            )

    for mapping_name in (
        "link_densities",
        "link_fluxes",
        "source_inflows",
        "sink_outflows",
        "source_demand_history",
        "sink_supply_history",
    ):
        mapping = getattr(result, mapping_name)
        for identifier, values in mapping.items():
            _require_evidence_array(
                values,
                name=f"network_result.{mapping_name}[{identifier!r}]",
            )

    for mapping_name in ("link_cell_counts", "link_cell_widths", "link_endpoints"):
        if type(getattr(result, mapping_name)) is not _MAPPING_PROXY_TYPE:
            raise TypeError(f"network_result.{mapping_name} must be an exact mappingproxy")
    for link_id, value in result.link_cell_counts.items():
        if type(value) is not int:
            raise TypeError(f"link_cell_counts[{link_id!r}] must be an exact integer")
    for link_id, value in result.link_cell_widths.items():
        _require_exact_float(value, name=f"link_cell_widths[{link_id!r}]")
    for link_id, endpoints in result.link_endpoints.items():
        if type(endpoints) is not tuple or len(endpoints) != 2:
            raise TypeError(f"link_endpoints[{link_id!r}] must be an exact pair")
        for endpoint in endpoints:
            if endpoint is not None:
                _identifier(endpoint, name=f"link_endpoints[{link_id!r}]")
    if type(result.node_topology) is not _MAPPING_PROXY_TYPE:
        raise TypeError("network_result.node_topology must be an exact mappingproxy")
    for node_id, topology in result.node_topology.items():
        if type(topology) is not tuple or len(topology) != 3:
            raise TypeError(f"node_topology[{node_id!r}] must be an exact triple")
        _identifier(topology[0], name=f"node_topology[{node_id!r}].node_type")
        _require_identifier_tuple(
            topology[1],
            name=f"node_topology[{node_id!r}].incoming_links",
        )
        _require_identifier_tuple(
            topology[2],
            name=f"node_topology[{node_id!r}].outgoing_links",
        )

    if type(result.node_flow_history) is not tuple:
        raise TypeError("network_result.node_flow_history must be an exact tuple")
    for step_index, node_mapping in enumerate(result.node_flow_history):
        for node_id, record in node_mapping.items():
            if type(record) is not NetworkNodeFlow:
                raise TypeError("node-flow evidence must have an exact runtime type")
            _identifier(record.node_id, name=f"node_flow_history[{step_index}].node_id")
            _identifier(record.node_type, name=f"node_flow_history[{step_index}].node_type")
            _require_identifier_tuple(
                record.incoming_links,
                name=f"node_flow_history[{step_index}].incoming_links",
            )
            _require_identifier_tuple(
                record.outgoing_links,
                name=f"node_flow_history[{step_index}].outgoing_links",
            )
            for field_name in (
                "raw_incoming_demands",
                "raw_outgoing_supplies",
                "effective_incoming_demands",
                "effective_outgoing_supplies",
                "movement_capacity_factors",
            ):
                _require_evidence_array(
                    getattr(record, field_name),
                    name=f"node_flow_history[{step_index}].{node_id}.{field_name}",
                )
            for field_name in (
                "turning_ratios",
                "priorities",
                "mutual_restriction_intervals",
            ):
                values = getattr(record, field_name)
                if values is not None:
                    _require_evidence_array(
                        values,
                        name=f"node_flow_history[{step_index}].{node_id}.{field_name}",
                    )
            flow_result = record.result
            if type(flow_result) not in (
                JunctionFlowResult,
                GeneralJunctionFlowResult,
                PartialFIFOFlowResult,
            ):
                raise TypeError("node flow result must have an exact supported runtime type")
            for field_name in ("incoming_flows", "outgoing_flows"):
                _require_evidence_array(
                    getattr(flow_result, field_name),
                    name=f"node_flow_history[{step_index}].{node_id}.result.{field_name}",
                )
            if type(flow_result) in (GeneralJunctionFlowResult, PartialFIFOFlowResult):
                _require_evidence_array(
                    flow_result.movement_flows,
                    name=f"node_flow_history[{step_index}].{node_id}.result.movement_flows",
                )
                if type(flow_result.iterations) is not int:
                    raise TypeError("node flow iterations must be an exact integer")
            _require_exact_float(
                flow_result.residual,
                name=f"node_flow_history[{step_index}].{node_id}.result.residual",
            )
            _require_identifier_tuple(
                flow_result.active_constraints,
                name=f"node_flow_history[{step_index}].{node_id}.result.active_constraints",
            )

    if type(result.ledger) is not MassLedger or type(result.ledger.steps) is not tuple:
        raise TypeError("network mass ledger must have exact runtime types")
    _require_exact_float(result.ledger.initial_mass, name="network ledger initial_mass")
    scalar_fields = tuple(name for name in MassBalanceStep.__dataclass_fields__ if name != "step")
    for step_index, record in enumerate(result.ledger.steps):
        if type(record) is not MassBalanceStep or type(record.step) is not int:
            raise TypeError(f"network ledger step[{step_index}] must have exact runtime types")
        for field_name in scalar_fields:
            _require_exact_float(
                getattr(record, field_name),
                name=f"network ledger step[{step_index}].{field_name}",
            )


def _snapshot_exact_mapping_once(value: object, *, name: str) -> Mapping[str, object]:
    """Detach one exact mappingproxy observation from a caller-controlled backing."""

    if type(value) is not _MAPPING_PROXY_TYPE:
        raise TypeError(f"{name} must be an exact mappingproxy")
    keys = tuple(value.keys())  # type: ignore[union-attr]
    if any(type(key) is not str for key in keys):
        raise TypeError(f"{name} keys must be exact built-in strings")
    if len(keys) != len(set(keys)):
        raise TypeError(f"{name} keys must be unique in one canonical observation")
    try:
        snapshot = {key: value[key] for key in keys}  # type: ignore[index]
    except (KeyError, TypeError) as exc:
        raise TypeError(f"{name} could not be snapshotted exactly once") from exc
    return MappingProxyType(snapshot)


def _snapshot_network_result_evidence(
    result: NetworkSimulationResult,
) -> NetworkSimulationResult:
    """Build and validate a detached nested result before legacy replay checks."""

    if type(result) is not NetworkSimulationResult:
        raise TypeError("network_result must be an exact NetworkSimulationResult")
    mapping_fields = (
        "link_densities",
        "link_fluxes",
        "source_inflows",
        "sink_outflows",
        "source_demand_history",
        "sink_supply_history",
        "link_cell_counts",
        "link_cell_widths",
        "link_endpoints",
        "node_topology",
    )
    snapshots = {
        field_name: _snapshot_exact_mapping_once(
            getattr(result, field_name),
            name=f"network_result.{field_name}",
        )
        for field_name in mapping_fields
    }
    if type(result.node_flow_history) is not tuple:
        raise TypeError("network_result.node_flow_history must be an exact tuple")
    node_history = tuple(
        _snapshot_exact_mapping_once(
            mapping,
            name=f"network_result.node_flow_history[{step_index}]",
        )
        for step_index, mapping in enumerate(result.node_flow_history)
    )
    detached = object.__new__(NetworkSimulationResult)
    for field_name in NetworkSimulationResult.__dataclass_fields__:
        if field_name in snapshots:
            value = snapshots[field_name]
        elif field_name == "node_flow_history":
            value = node_history
        else:
            value = getattr(result, field_name)
        object.__setattr__(detached, field_name, value)
    _preflight_network_result_evidence(detached)
    pre_revalidation_digest = _network_evidence_digest(detached)
    NetworkSimulationResult.__post_init__(detached)
    if _network_evidence_digest(detached) != pre_revalidation_digest:
        raise ValueError("network evidence changed during nested semantic revalidation")
    return detached


def _require_acyclic_network_spec(spec: NetworkReplaySpec) -> None:
    """Recompute the directed junction graph implied by retained link endpoints."""

    node_ids = tuple(node.node_id for node in spec.junctions)
    adjacency = {node_id: set() for node_id in node_ids}
    indegree = {node_id: 0 for node_id in node_ids}
    for link in spec.links:
        upstream = link.upstream_node
        downstream = link.downstream_node
        if upstream is None or downstream is None:
            continue
        if downstream not in adjacency[upstream]:
            adjacency[upstream].add(downstream)
            indegree[downstream] += 1
    ready = sorted(node_id for node_id, degree in indegree.items() if degree == 0)
    visited = 0
    while ready:
        node_id = ready.pop(0)
        visited += 1
        for successor in sorted(adjacency[node_id]):
            indegree[successor] -= 1
            if indegree[successor] == 0:
                ready.append(successor)
                ready.sort()
    if visited != len(node_ids):
        raise ValueError("require_acyclic=True disagrees with the retained cyclic road network")


@dataclass(frozen=True, slots=True)
class QueuedNetworkSimulationResult:
    """Tamper-evident coupled network and external-source queue history."""

    source_link_ids: tuple[str, ...]
    sink_link_ids: tuple[str, ...]
    class_ids: tuple[str, ...]
    link_ids: tuple[str, ...]
    lane_counts: Mapping[str, int]
    mass_balance_tolerance: float
    require_acyclic: bool
    network_result: NetworkSimulationResult
    external_queues: ExternalQueueTrajectory
    reconstructed_network_mass: NDArray[np.float64]
    augmented_mass_ledger: AugmentedMassLedger
    solver_independent_mass_difference: NDArray[np.float64]
    ordered_identity_binding_sha256: str

    def __post_init__(self) -> None:
        sources = _ordered_identifiers(self.source_link_ids, name="source_link_ids")
        sinks = _ordered_identifiers(self.sink_link_ids, name="sink_link_ids")
        classes = _ordered_identifiers(self.class_ids, name="class_ids")
        links = _ordered_identifiers(self.link_ids, name="link_ids")
        if len(classes) != 1:
            raise ValueError("queued network supports exactly one aggregate vehicle class")
        lanes = _strict_lane_counts(self.lane_counts, link_ids=links)
        tolerance = _strict_binary64(
            self.mass_balance_tolerance,
            name="mass_balance_tolerance",
            nonnegative=True,
        )
        if tolerance <= 0.0:
            raise ValueError("mass_balance_tolerance must be strictly positive")
        if type(self.require_acyclic) is not bool:
            raise TypeError("require_acyclic must be an exact boolean")
        if type(self.network_result) is not NetworkSimulationResult:
            raise TypeError("network_result must be an exact NetworkSimulationResult")
        network_result = _snapshot_network_result_evidence(self.network_result)
        object.__setattr__(self, "network_result", network_result)
        if type(network_result.network_spec) is not NetworkReplaySpec:
            raise TypeError("network_result.network_spec must be an exact NetworkReplaySpec")
        raw_spec = network_result.network_spec
        if type(raw_spec.links) is not tuple or type(raw_spec.junctions) is not tuple:
            raise TypeError("network replay-spec links and junctions must be exact tuples")
        raw_spec_link_ids = tuple(
            _identifier(link.link_id, name=f"network_spec.links[{index}].link_id")
            for index, link in enumerate(raw_spec.links)
        )
        raw_spec_source_ids = tuple(
            link.link_id for link in raw_spec.links if link.upstream_node is None
        )
        raw_spec_sink_ids = tuple(
            link.link_id for link in raw_spec.links if link.downstream_node is None
        )
        raw_spec_node_ids = tuple(
            _identifier(node.node_id, name=f"network_spec.junctions[{index}].node_id")
            for index, node in enumerate(raw_spec.junctions)
        )
        if raw_spec_link_ids != links:
            raise ValueError("network replay-spec link order disagrees with link_ids")
        if sources != raw_spec_source_ids:
            raise ValueError("source_link_ids must exactly match network replay-spec order")
        if sinks != raw_spec_sink_ids:
            raise ValueError("sink_link_ids must exactly match network replay-spec order")
        if self.require_acyclic:
            _require_acyclic_network_spec(raw_spec)
        for mapping_name, mapping, expected_order in (
            ("link_densities", self.network_result.link_densities, links),
            ("link_fluxes", self.network_result.link_fluxes, links),
            ("link_cell_counts", self.network_result.link_cell_counts, links),
            ("link_cell_widths", self.network_result.link_cell_widths, links),
            ("link_endpoints", self.network_result.link_endpoints, links),
            ("source_inflows", self.network_result.source_inflows, raw_spec_source_ids),
            (
                "source_demand_history",
                self.network_result.source_demand_history,
                raw_spec_source_ids,
            ),
            ("sink_outflows", self.network_result.sink_outflows, raw_spec_sink_ids),
            (
                "sink_supply_history",
                self.network_result.sink_supply_history,
                raw_spec_sink_ids,
            ),
            ("node_topology", self.network_result.node_topology, raw_spec_node_ids),
        ):
            _require_exact_ordered_mapping_keys(
                mapping,
                name=f"network_result.{mapping_name}",
                expected=expected_order,
            )
        _require_exact_identifier_frozenset(
            self.network_result.source_link_ids,
            name="network_result.source_link_ids",
            expected=raw_spec_source_ids,
        )
        _require_exact_identifier_frozenset(
            self.network_result.sink_link_ids,
            name="network_result.sink_link_ids",
            expected=raw_spec_sink_ids,
        )
        if type(self.network_result.node_flow_history) is not tuple:
            raise TypeError("network_result.node_flow_history must be an exact tuple")
        for step_index, node_mapping in enumerate(self.network_result.node_flow_history):
            _require_exact_ordered_mapping_keys(
                node_mapping,
                name=f"network_result.node_flow_history[{step_index}]",
                expected=raw_spec_node_ids,
            )
        if type(self.external_queues) is not ExternalQueueTrajectory:
            raise TypeError("external_queues must be an exact ExternalQueueTrajectory")
        ExternalQueueTrajectory.__post_init__(self.external_queues)
        if type(self.augmented_mass_ledger) is not AugmentedMassLedger:
            raise TypeError("augmented_mass_ledger must be an exact AugmentedMassLedger")
        AugmentedMassLedger.__post_init__(self.augmented_mass_ledger)

        expected_links = tuple(link.link_id for link in self.network_result.network_spec.links)
        expected_sources = tuple(
            link_id for link_id in expected_links if link_id in self.network_result.source_link_ids
        )
        expected_sinks = tuple(
            link_id for link_id in expected_links if link_id in self.network_result.sink_link_ids
        )
        if links != expected_links:
            raise ValueError("link_ids must exactly match network replay-spec order")
        if sources != expected_sources:
            raise ValueError("source_link_ids must exactly match network replay-spec order")
        if sinks != expected_sinks:
            raise ValueError("sink_link_ids must exactly match network replay-spec order")
        if self.external_queues.source_ids != sources:
            raise ValueError("external queue source identity disagrees with network source")
        if self.external_queues.class_ids != classes:
            raise ValueError("external queue class identity disagrees with class_ids")
        if self.augmented_mass_ledger.external_queues is not self.external_queues:
            raise ValueError("augmented ledger must retain this exact external queue evidence")
        if self.augmented_mass_ledger.sink_ids != sinks:
            raise ValueError("augmented ledger sink order disagrees with sink_link_ids")

        horizon = self.external_queues.step_count
        if self.network_result.times.size != horizon + 1:
            raise ValueError("network and external-queue horizons must match")
        if self.network_result.dt != self.external_queues.dt:
            raise ValueError("network and external-queue dt must match exactly")
        for source_index, source_id in enumerate(sources):
            available = self.external_queues.step_start_available_rates[:, source_index, 0]
            admitted = self.external_queues.admitted_rates[:, source_index, 0]
            if not np.array_equal(
                self.network_result.source_demand_history[source_id],
                available,
            ):
                raise ValueError("network source demand must equal Q/dt + arrival at every step")
            if not np.array_equal(self.network_result.source_inflows[source_id], admitted):
                raise ValueError("external queue admission must equal realised source inflow")
        expected_sink_history = np.stack(
            [self.network_result.sink_outflows[sink_id] for sink_id in sinks], axis=1
        )[:, :, None]
        if not np.array_equal(
            self.augmented_mass_ledger.sink_discharge_rates,
            expected_sink_history,
        ):
            raise ValueError("augmented sink history disagrees with realised network outflow")

        reconstructed = _strict_float64_array(
            self.reconstructed_network_mass,
            name="reconstructed_network_mass",
            ndim=1,
            nonnegative=True,
        )
        expected_reconstructed = _reconstruct_network_mass(
            network_spec=self.network_result.network_spec,
            link_densities=self.network_result.link_densities,
            lane_counts=lanes,
        )
        if not np.array_equal(reconstructed, expected_reconstructed):
            raise ValueError("reconstructed_network_mass disagrees with density*dx*lane_count")
        if not np.array_equal(
            self.augmented_mass_ledger.reconstructed_network_mass,
            reconstructed,
        ):
            raise ValueError("augmented ledger must retain the independent network mass")
        difference = _strict_float64_array(
            self.solver_independent_mass_difference,
            name="solver_independent_mass_difference",
            ndim=1,
            nonnegative=False,
        )
        expected_difference = _readonly(
            reconstructed - _solver_mass_history(self.network_result.ledger)
        )
        if not np.array_equal(difference, expected_difference):
            raise ValueError("solver/independent mass difference was forged")
        _validate_residuals(
            network_result=self.network_result,
            reconstructed_network_mass=reconstructed,
            augmented=self.augmented_mass_ledger,
            tolerance=tolerance,
        )

        binding = self.ordered_identity_binding_sha256
        if (
            type(binding) is not str
            or len(binding) != 64
            or any(char not in "0123456789abcdef" for char in binding)
        ):
            raise ValueError("ordered_identity_binding_sha256 must be lowercase SHA-256")
        expected_binding = _result_binding(
            source_link_ids=sources,
            sink_link_ids=sinks,
            class_ids=classes,
            link_ids=links,
            lane_counts=lanes,
            mass_balance_tolerance=tolerance,
            require_acyclic=self.require_acyclic,
            network_result=self.network_result,
            external_queues=self.external_queues,
            augmented_mass_ledger=self.augmented_mass_ledger,
            reconstructed_network_mass=reconstructed,
            solver_independent_mass_difference=difference,
        )
        if binding != expected_binding:
            raise ValueError(
                "ordered_identity_binding_sha256 disagrees with identities and evidence"
            )

        object.__setattr__(self, "source_link_ids", sources)
        object.__setattr__(self, "sink_link_ids", sinks)
        object.__setattr__(self, "class_ids", classes)
        object.__setattr__(self, "link_ids", links)
        object.__setattr__(self, "lane_counts", lanes)
        object.__setattr__(self, "mass_balance_tolerance", tolerance)
        object.__setattr__(self, "require_acyclic", self.require_acyclic)
        object.__setattr__(self, "reconstructed_network_mass", reconstructed)
        object.__setattr__(self, "solver_independent_mass_difference", difference)
        object.__setattr__(self, "ordered_identity_binding_sha256", binding)

    @property
    def times(self) -> NDArray[np.float64]:
        return self.network_result.times

    @property
    def link_densities(self) -> Mapping[str, NDArray[np.float64]]:
        return self.network_result.link_densities

    @property
    def arrival_rates(self) -> NDArray[np.float64]:
        return self.external_queues.arrival_rates

    @property
    def step_start_available_rates(self) -> NDArray[np.float64]:
        return self.external_queues.step_start_available_rates

    @property
    def admitted_rates(self) -> NDArray[np.float64]:
        return self.external_queues.admitted_rates

    @property
    def queues(self) -> NDArray[np.float64]:
        return self.external_queues.queues

    @property
    def sink_discharge_rates(self) -> NDArray[np.float64]:
        return self.augmented_mass_ledger.sink_discharge_rates

    @property
    def solver_mass_ledger(self) -> MassLedger:
        return self.network_result.ledger


def run_queued_synchronous_network(
    network: object,
    initial_densities: object,
    *,
    source_link_ids: object,
    sink_link_ids: object,
    class_ids: object,
    lane_counts: object,
    initial_queues: object,
    arrival_rates: object,
    start_time: object = 0.0,
) -> QueuedNetworkSimulationResult:
    """Advance a single-class CTM with explicitly step-coupled source queues.

    For ``S`` source links, ``arrival_rates`` must have exact shape
    ``(steps, S, 1)`` and ``initial_queues`` exact shape ``(S, 1)``.  Source
    axes follow ``source_link_ids`` exactly; the conserved-class axis remains
    restricted to one aggregate vehicle class.
    """

    sources = _ordered_identifiers(source_link_ids, name="source_link_ids")
    sinks = _ordered_identifiers(sink_link_ids, name="sink_link_ids")
    classes = _ordered_identifiers(class_ids, name="class_ids")
    if len(classes) != 1:
        raise ValueError("queued network supports exactly one aggregate vehicle class")
    source_count = len(sources)
    start = _strict_binary64(start_time, name="start_time", nonnegative=False)
    initial_queue = _strict_float64_array(
        initial_queues,
        name="initial_queues",
        ndim=2,
        nonnegative=True,
    )
    arrivals = _strict_float64_array(
        arrival_rates,
        name="arrival_rates",
        ndim=3,
        nonnegative=True,
    )
    if initial_queue.shape != (source_count, 1):
        raise ValueError("initial_queues must have exact shape (sources, 1)")
    if arrivals.shape[1:] != (source_count, 1) or arrivals.shape[0] < 1:
        raise ValueError(
            "arrival_rates must have exact nonempty shape (steps, sources, 1)"
        )

    links, junctions, strict_sink_supplies = _safe_static_network(network)
    link_ids = tuple(link.link_id for link in links)
    expected_sources = tuple(link.link_id for link in links if link.upstream_node is None)
    expected_sinks = tuple(link.link_id for link in links if link.downstream_node is None)
    if sources != expected_sources:
        raise ValueError("source_link_ids must exactly match network link order")
    if sinks != expected_sinks:
        raise ValueError("sink_link_ids must exactly match network link order")
    lanes = _strict_lane_counts(lane_counts, link_ids=link_ids)
    shapes = {link.link_id: (link.n_cells,) for link in links}
    state = _strict_ordered_array_mapping(
        initial_densities,
        name="initial_densities",
        identifiers=link_ids,
        expected_shapes=shapes,
        nonnegative=True,
    )
    for link in links:
        if np.any(state[link.link_id] > link.fd.jam_density):
            raise ValueError(f"initial_densities[{link.link_id!r}] exceed jam_density")

    dt = float(network.dt)
    steps_count = int(arrivals.shape[0])
    with np.errstate(over="ignore", invalid="ignore"):
        times = start + dt * np.arange(steps_count + 1, dtype=np.float64)
    if not np.all(np.isfinite(times)) or np.any(times[1:] <= times[:-1]):
        raise ValueError("queued-network time grid must remain finite and increasing")
    times = _readonly(times)

    density_history = {
        link.link_id: np.empty((steps_count + 1, link.n_cells), dtype=np.float64) for link in links
    }
    flux_history = {
        link.link_id: np.empty((steps_count, link.n_cells + 1), dtype=np.float64) for link in links
    }
    source_history = {
        source_id: np.empty(steps_count, dtype=np.float64) for source_id in sources
    }
    sink_history = {sink_id: np.empty(steps_count, dtype=np.float64) for sink_id in sinks}
    source_demand_history = {
        source_id: np.empty(steps_count, dtype=np.float64) for source_id in sources
    }
    sink_supply_history = {sink_id: np.empty(steps_count, dtype=np.float64) for sink_id in sinks}
    for link_id in link_ids:
        density_history[link_id][0] = state[link_id]

    queue_history = np.empty((steps_count + 1, source_count, 1), dtype=np.float64)
    queue_history[0] = initial_queue
    available_history = np.empty_like(arrivals)
    admitted_history = np.empty_like(arrivals)
    step_results: list[NetworkStepResult] = []
    node_history: list[Mapping[str, object]] = []

    for step in range(steps_count):
        if source_count == 1:
            with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
                available = queue_history[step, 0, 0] / dt + arrivals[step, 0, 0]
            if not math.isfinite(float(available)) or available < 0.0:
                raise ValueError(
                    "step-start source availability must remain finite and non-negative"
                )
            available_history[step, 0, 0] = available
            stepping_network = SynchronousNetworkCTM(
                links=links,
                junctions=junctions,
                dt=dt,
                source_demands={sources[0]: float(available)},
                sink_supplies=strict_sink_supplies,
                mass_balance_tolerance=float(network.mass_balance_tolerance),
                require_acyclic=bool(network.require_acyclic),
            )
            result = stepping_network.step(state, time=float(times[step]))
            admitted = float(result.flows.source_inflows[sources[0]])
            if admitted < 0.0 or admitted > float(available):
                raise RuntimeError("realised source inflow left the available-flow interval")
            admitted_history[step, 0, 0] = admitted
            with np.errstate(over="ignore", invalid="ignore"):
                next_queue = dt * (float(available) - admitted)
            if not math.isfinite(next_queue) or next_queue < 0.0:
                raise RuntimeError("canonical external-queue update became invalid")
            queue_history[step + 1, 0, 0] = next_queue
        else:
            with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
                available_by_source = (
                    queue_history[step, :, 0] / dt + arrivals[step, :, 0]
                )
            if not np.all(np.isfinite(available_by_source)) or np.any(
                available_by_source < 0.0
            ):
                raise ValueError(
                    "step-start source availability must remain finite and non-negative"
                )
            available_history[step, :, 0] = available_by_source
            stepping_network = SynchronousNetworkCTM(
                links=links,
                junctions=junctions,
                dt=dt,
                source_demands={
                    source_id: float(available_by_source[source_index])
                    for source_index, source_id in enumerate(sources)
                },
                sink_supplies=strict_sink_supplies,
                mass_balance_tolerance=float(network.mass_balance_tolerance),
                require_acyclic=bool(network.require_acyclic),
            )
            result = stepping_network.step(state, time=float(times[step]))
            admitted_by_source = np.array(
                [result.flows.source_inflows[source_id] for source_id in sources],
                dtype=np.float64,
            )
            if np.any(admitted_by_source < 0.0) or np.any(
                admitted_by_source > available_by_source
            ):
                raise RuntimeError("realised source inflow left the available-flow interval")
            admitted_history[step, :, 0] = admitted_by_source
            with np.errstate(over="ignore", invalid="ignore"):
                next_queues = dt * (available_by_source - admitted_by_source)
            if not np.all(np.isfinite(next_queues)) or np.any(next_queues < 0.0):
                raise RuntimeError("canonical external-queue update became invalid")
            queue_history[step + 1, :, 0] = next_queues

        state = MappingProxyType({link_id: result.densities[link_id] for link_id in link_ids})
        for link_id in link_ids:
            density_history[link_id][step + 1] = result.densities[link_id]
            flux_history[link_id][step] = result.flows.link_fluxes[link_id]
        for source_id in sources:
            source_history[source_id][step] = result.flows.source_inflows[source_id]
            source_demand_history[source_id][step] = result.flows.raw_source_demands[source_id]
        for sink_id in sinks:
            sink_history[sink_id][step] = result.flows.sink_outflows[sink_id]
            sink_supply_history[sink_id][step] = result.flows.raw_sink_supplies[sink_id]
        step_results.append(result)
        node_history.append(result.flows.node_flows)

    steps_tuple = tuple(step_results)
    solver_ledger = _build_solver_ledger(steps_tuple, times=times)
    network_result = NetworkSimulationResult(
        times=times,
        link_densities=density_history,
        link_fluxes=flux_history,
        node_flow_history=tuple(node_history),
        source_inflows=source_history,
        sink_outflows=sink_history,
        source_demand_history=source_demand_history,
        sink_supply_history=sink_supply_history,
        ledger=solver_ledger,
        network_spec=steps_tuple[0].network_spec,
        dt=dt,
        link_cell_counts={link.link_id: link.n_cells for link in links},
        link_cell_widths={link.link_id: link.dx for link in links},
        link_endpoints={link.link_id: (link.upstream_node, link.downstream_node) for link in links},
        node_topology={
            node.node_id: (node.node_type, node.incoming_links, node.outgoing_links)
            for node in junctions
        },
        source_link_ids=frozenset(sources),
        sink_link_ids=frozenset(sinks),
    )
    external = evolve_external_queues(
        source_ids=sources,
        class_ids=classes,
        initial_queues=initial_queue,
        arrival_rates=arrivals,
        admitted_rates=_readonly(admitted_history),
        dt=dt,
    )
    reconstructed = _reconstruct_network_mass(
        network_spec=network_result.network_spec,
        link_densities=network_result.link_densities,
        lane_counts=lanes,
    )
    sink_discharge = np.stack([network_result.sink_outflows[sink_id] for sink_id in sinks], axis=1)[
        :, :, None
    ]
    augmented = reconstruct_augmented_mass_ledger(
        external_queues=external,
        sink_ids=sinks,
        reconstructed_network_mass=reconstructed,
        sink_discharge_rates=np.asarray(sink_discharge, dtype=np.float64),
    )
    difference = _readonly(reconstructed - _solver_mass_history(solver_ledger))
    tolerance = float(network.mass_balance_tolerance)
    binding = _result_binding(
        source_link_ids=sources,
        sink_link_ids=sinks,
        class_ids=classes,
        link_ids=link_ids,
        lane_counts=lanes,
        mass_balance_tolerance=tolerance,
        require_acyclic=bool(network.require_acyclic),
        network_result=network_result,
        external_queues=external,
        augmented_mass_ledger=augmented,
        reconstructed_network_mass=reconstructed,
        solver_independent_mass_difference=difference,
    )
    return QueuedNetworkSimulationResult(
        source_link_ids=sources,
        sink_link_ids=sinks,
        class_ids=classes,
        link_ids=link_ids,
        lane_counts=lanes,
        mass_balance_tolerance=tolerance,
        require_acyclic=bool(network.require_acyclic),
        network_result=network_result,
        external_queues=external,
        reconstructed_network_mass=reconstructed,
        augmented_mass_ledger=augmented,
        solver_independent_mass_difference=difference,
        ordered_identity_binding_sha256=binding,
    )


__all__ = [
    "QueuedNetworkSimulationResult",
    "run_queued_synchronous_network",
]
