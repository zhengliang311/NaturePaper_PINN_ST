"""Three-junction serial road-traffic cascade development experiment.

The deliberately small A--B--C network isolates how a capacity loss at one
one-to-one movement can activate physical receiving constraints across
successive upstream junction boundaries.  It is a deterministic endpoint
calibration model, not an urban-network performance claim.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.physics import queued_network
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import NetworkJunction, NetworkLink, SynchronousNetworkCTM
from cascade_pinn.physics.scenarios import IncidentCapacityProfile

LINK_ORDER = ("SOURCE", "UPSTREAM", "DOWNSTREAM", "EXIT")
NODE_ORDER = ("A", "B", "C")
SOURCE_IDS = ("SOURCE",)
SINK_IDS = ("EXIT",)
CLASS_IDS = ("AGGREGATE_VEHICLE_CLASS",)
MINIMUM_BLOCKING_DURATION = 0.25

_GRID_PARAMETERS = {
    "G2": (16, 0.025),
    "G3": (32, 0.0125),
}
_EVENT_NODE = {
    "UPSTREAM_ENTRY": "A",
    "MIDDLE_TRANSFER": "B",
    "DOWNSTREAM_EXIT": "C",
}
_DOWNSTREAM_DOSES = (0.0, 0.25, 0.5, 0.8)
_PRE_EVENT_END = 2.0
_ANALYSIS_END = 20.0
_SOURCE_ARRIVAL_RATE = 0.4
_SINK_SUPPLY_RATE = 0.5
_INITIAL_DENSITY = 0.4


@dataclass(frozen=True, slots=True)
class SerialCascadeCase:
    solver_grid_id: str = "G2"
    event_site_id: str = "DOWNSTREAM_EXIT"
    epsilon: float = 0.0

    def __post_init__(self) -> None:
        if self.solver_grid_id not in _GRID_PARAMETERS:
            raise ValueError("serial-cascade grid must be G2 or G3")
        if self.event_site_id not in _EVENT_NODE:
            raise ValueError("unknown serial-cascade event_site_id")
        allowed_doses = _DOWNSTREAM_DOSES if self.event_site_id == "DOWNSTREAM_EXIT" else (0.8,)
        if type(self.epsilon) is not float or self.epsilon not in allowed_doses:
            raise ValueError(
                f"serial-cascade epsilon must be an exact float in {allowed_doses} "
                f"for {self.event_site_id}"
            )


@dataclass(frozen=True, slots=True)
class SerialCascadeInputs:
    case: SerialCascadeCase
    network: SynchronousNetworkCTM
    initial_densities: Mapping[str, NDArray[np.float64]]
    lane_counts: Mapping[str, int]
    pre_event_arrival_rates: NDArray[np.float64]
    analysis_arrival_rates: NDArray[np.float64]
    source_arrival_rate: float


@dataclass(frozen=True, slots=True)
class SerialCascadeResult:
    inputs: SerialCascadeInputs
    pre_event: queued_network.QueuedNetworkSimulationResult
    analysis: queued_network.QueuedNetworkSimulationResult


def build_serial_cascade_inputs(case: SerialCascadeCase) -> SerialCascadeInputs:
    """Construct the fixed serial-network inputs without advancing the CTM."""

    if not isinstance(case, SerialCascadeCase):
        raise TypeError("case must be a SerialCascadeCase")
    cell_count, dt = _GRID_PARAMETERS[case.solver_grid_id]
    fd = TriangularFundamentalDiagram(
        free_flow_speed=1.0,
        congestion_wave_speed=1.0,
        jam_density=1.0,
    )
    endpoints = (
        (None, "A"),
        ("A", "B"),
        ("B", "C"),
        ("C", None),
    )
    links = tuple(
        NetworkLink(
            link_id=link_id,
            fd=fd,
            length=1.0,
            n_cells=cell_count,
            upstream_node=upstream,
            downstream_node=downstream,
        )
        for link_id, (upstream, downstream) in zip(LINK_ORDER, endpoints, strict=True)
    )
    incident_profile = IncidentCapacityProfile(
        onset=2.0,
        clearance=4.0,
        recovery_end=8.0,
        reduced_multiplier=1.0 - case.epsilon,
    )
    junction_links = (
        ("SOURCE", "UPSTREAM"),
        ("UPSTREAM", "DOWNSTREAM"),
        ("DOWNSTREAM", "EXIT"),
    )
    event_node = _EVENT_NODE[case.event_site_id]
    junctions = tuple(
        NetworkJunction(
            node_id=node_id,
            node_type="one_to_one",
            incoming_links=(incoming,),
            outgoing_links=(outgoing,),
            movement_capacity_factors=(incident_profile if node_id == event_node else 1.0,),
        )
        for node_id, (incoming, outgoing) in zip(NODE_ORDER, junction_links, strict=True)
    )
    network = SynchronousNetworkCTM(
        links=links,
        junctions=junctions,
        dt=dt,
        source_demands={"SOURCE": _SOURCE_ARRIVAL_RATE},
        sink_supplies={"EXIT": _SINK_SUPPLY_RATE},
        require_acyclic=True,
    )
    initial_densities = {
        link_id: np.full(cell_count, _INITIAL_DENSITY, dtype=np.float64) for link_id in LINK_ORDER
    }
    pre_event_steps = int(round(_PRE_EVENT_END / dt))
    analysis_steps = int(round((_ANALYSIS_END - _PRE_EVENT_END) / dt))
    return SerialCascadeInputs(
        case=case,
        network=network,
        initial_densities=initial_densities,
        lane_counts={link_id: 1 for link_id in LINK_ORDER},
        pre_event_arrival_rates=np.full(
            (pre_event_steps, 1, 1), _SOURCE_ARRIVAL_RATE, dtype=np.float64
        ),
        analysis_arrival_rates=np.full(
            (analysis_steps, 1, 1), _SOURCE_ARRIVAL_RATE, dtype=np.float64
        ),
        source_arrival_rate=_SOURCE_ARRIVAL_RATE,
    )


def run_serial_cascade_case(case: SerialCascadeCase) -> SerialCascadeResult:
    """Run the 0--2 and 2--20 segments with continuous density and queue state."""

    inputs = build_serial_cascade_inputs(case)
    common = {
        "source_link_ids": SOURCE_IDS,
        "sink_link_ids": SINK_IDS,
        "class_ids": CLASS_IDS,
        "lane_counts": inputs.lane_counts,
    }
    pre_event = queued_network.run_queued_synchronous_network(
        inputs.network,
        inputs.initial_densities,
        **common,
        initial_queues=np.zeros((1, 1), dtype=np.float64),
        arrival_rates=inputs.pre_event_arrival_rates,
        start_time=0.0,
    )
    terminal_densities = {
        link_id: pre_event.link_densities[link_id][-1].copy() for link_id in LINK_ORDER
    }
    analysis = queued_network.run_queued_synchronous_network(
        inputs.network,
        terminal_densities,
        **common,
        initial_queues=pre_event.queues[-1].copy(),
        arrival_rates=inputs.analysis_arrival_rates,
        start_time=_PRE_EVENT_END,
    )
    return SerialCascadeResult(inputs=inputs, pre_event=pre_event, analysis=analysis)
