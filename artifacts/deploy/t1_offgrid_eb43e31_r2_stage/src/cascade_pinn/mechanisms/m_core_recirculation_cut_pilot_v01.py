"""Matched independent-feed control for the recirculation mechanism pilot.

The seven-link acyclic road network cuts the return-flow loop at its midpoint:
the upstream half becomes an independent source into junction A, while the
downstream half discharges from junction C to an independent sink.  Their
combined length, discretisation and analytic steady-state mass equal the
original return link.  The construction therefore preserves the pre-event
operating point while removing dynamic recirculation across the cut.

This is a normalized mechanism control, not an empirical urban-network or
traffic-signal-control performance result.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.mechanisms import m_core_v02_partial_fifo_sensitivity as partial_fifo
from cascade_pinn.physics import queued_network
from cascade_pinn.physics.fundamental_diagram import TriangularFundamentalDiagram
from cascade_pinn.physics.network import NetworkJunction, NetworkLink, SynchronousNetworkCTM
from cascade_pinn.physics.scenarios import IncidentCapacityProfile

DESIGN_ID = "M_CORE_RECIRCULATION_CUT_PILOT_V01"
TOPOLOGY_ID = "MATCHED_RETURN_CUT_INDEPENDENT"
TOPOLOGY_ORDER = (TOPOLOGY_ID,)
LINK_ORDER = (
    "SOURCE",
    "INDEPENDENT_FEED",
    "UPSTREAM",
    "DOWNSTREAM",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
NODE_ORDER = ("A", "B", "C")
SOURCE_IDS = ("SOURCE", "INDEPENDENT_FEED")
SINK_IDS = ("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT")
CLASS_IDS = ("AGGREGATE_VEHICLE_CLASS",)
RESTRICTION_STRUCTURE_IDS = partial_fifo.RESTRICTION_STRUCTURE_IDS
MINIMUM_BLOCKING_DURATION = 0.25
ENDPOINT_WINDOW = (2.0, 20.0)
ANALYSIS_END = 32.0

_GRID_PARAMETERS = {
    "G2": (16, 0.025),
    "G3": (32, 0.0125),
}
_DOSES = (0.0, 0.8)
_PRE_EVENT_END = ENDPOINT_WINDOW[0]
_SOURCE_ARRIVAL_RATE = 0.2
_TURNING_RATIOS = (0.5, 0.0, 0.5)


@dataclass(frozen=True, slots=True)
class RecirculationCutCase:
    solver_grid_id: str = "G2"
    topology_id: str = TOPOLOGY_ID
    restriction_structure_id: str = "PF0_CROSS_FIFO_NONE"
    epsilon: float = 0.0

    def __post_init__(self) -> None:
        if self.solver_grid_id not in _GRID_PARAMETERS:
            raise ValueError("recirculation-cut grid must be G2 or G3")
        if self.topology_id != TOPOLOGY_ID:
            raise ValueError("unknown recirculation-cut topology_id")
        if self.restriction_structure_id not in RESTRICTION_STRUCTURE_IDS:
            raise ValueError("unknown recirculation-cut restriction_structure_id")
        if type(self.epsilon) is not float or self.epsilon not in _DOSES:
            raise ValueError("recirculation-cut epsilon must be exact float 0.0 or 0.8")


@dataclass(frozen=True, slots=True)
class RecirculationCutInputs:
    case: RecirculationCutCase
    network: SynchronousNetworkCTM
    initial_densities: Mapping[str, NDArray[np.float64]]
    lane_counts: Mapping[str, int]
    pre_event_arrival_rates: NDArray[np.float64]
    analysis_arrival_rates: NDArray[np.float64]
    source_arrival_rates: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class RecirculationCutResult:
    inputs: RecirculationCutInputs
    pre_event: queued_network.QueuedNetworkSimulationResult
    analysis: queued_network.QueuedNetworkSimulationResult


def build_recirculation_cut_inputs(case: RecirculationCutCase) -> RecirculationCutInputs:
    """Construct the fixed midpoint-cut control without advancing the CTM."""

    if not isinstance(case, RecirculationCutCase):
        raise TypeError("case must be a RecirculationCutCase")
    cell_count, dt = _GRID_PARAMETERS[case.solver_grid_id]
    half_cell_count = cell_count // 2
    fd = TriangularFundamentalDiagram(
        free_flow_speed=1.0,
        congestion_wave_speed=1.0,
        jam_density=1.0,
    )
    endpoints = (
        (None, "A"),
        (None, "A"),
        ("A", "B"),
        ("B", "C"),
        ("C", None),
        ("C", None),
        ("C", None),
    )
    lengths = (1.0, 0.5, 1.0, 1.0, 0.5, 1.0, 1.0)
    cell_counts = (
        cell_count,
        half_cell_count,
        cell_count,
        cell_count,
        half_cell_count,
        cell_count,
        cell_count,
    )
    links = tuple(
        NetworkLink(
            link_id=link_id,
            fd=fd,
            length=length,
            n_cells=n_cells,
            upstream_node=upstream,
            downstream_node=downstream,
        )
        for link_id, (upstream, downstream), length, n_cells in zip(
            LINK_ORDER,
            endpoints,
            lengths,
            cell_counts,
            strict=True,
        )
    )

    restriction = partial_fifo.get_m_core_v02_partial_fifo_endpoint_restriction(
        partial_fifo.build_m_core_v02_partial_fifo_sensitivity_companion(),
        structure_id=case.restriction_structure_id,
        topology_id="MATCHED_RETURN_ON",
    )
    primary_exit_profile = IncidentCapacityProfile(
        onset=2.0,
        clearance=4.0,
        recovery_end=8.0,
        reduced_multiplier=1.0 - case.epsilon,
    )
    junctions = (
        NetworkJunction(
            node_id="A",
            node_type="priority_merge",
            incoming_links=("SOURCE", "INDEPENDENT_FEED"),
            outgoing_links=("UPSTREAM",),
            priorities=(1.0, 1.0),
        ),
        NetworkJunction(
            node_id="B",
            node_type="one_to_one",
            incoming_links=("UPSTREAM",),
            outgoing_links=("DOWNSTREAM",),
        ),
        NetworkJunction(
            node_id="C",
            node_type="mutual_restriction_partial_fifo",
            incoming_links=("DOWNSTREAM",),
            outgoing_links=("FEEDBACK_RETURN", "MATCHED_BYPASS", "PRIMARY_EXIT"),
            turning_ratios=(_TURNING_RATIOS,),
            priorities=(1.0,),
            movement_capacity_factors=(1.0, 1.0, primary_exit_profile),
            mutual_restriction_intervals=restriction.union_tensor,
        ),
    )
    source_arrival_rates = {
        "SOURCE": _SOURCE_ARRIVAL_RATE,
        "INDEPENDENT_FEED": _SOURCE_ARRIVAL_RATE,
    }
    network = SynchronousNetworkCTM(
        links=links,
        junctions=junctions,
        dt=dt,
        source_demands=source_arrival_rates,
        sink_supplies={sink_id: 0.5 for sink_id in SINK_IDS},
        require_acyclic=True,
    )
    steady_densities = {
        "SOURCE": 0.2,
        "INDEPENDENT_FEED": 0.2,
        "UPSTREAM": 0.4,
        "DOWNSTREAM": 0.4,
        "FEEDBACK_RETURN": 0.2,
        "MATCHED_BYPASS": 0.0,
        "PRIMARY_EXIT": 0.2,
    }
    initial_densities = {
        link.link_id: np.full(
            link.n_cells,
            steady_densities[link.link_id] / fd.free_flow_speed,
            dtype=np.float64,
        )
        for link in links
    }
    pre_event_steps = int(round(_PRE_EVENT_END / dt))
    analysis_steps = int(round((ANALYSIS_END - _PRE_EVENT_END) / dt))
    source_axis = np.asarray(
        [source_arrival_rates[source_id] for source_id in SOURCE_IDS],
        dtype=np.float64,
    )
    return RecirculationCutInputs(
        case=case,
        network=network,
        initial_densities=initial_densities,
        lane_counts={link_id: 1 for link_id in LINK_ORDER},
        pre_event_arrival_rates=np.broadcast_to(
            source_axis[None, :, None],
            (pre_event_steps, len(SOURCE_IDS), 1),
        ).copy(),
        analysis_arrival_rates=np.broadcast_to(
            source_axis[None, :, None],
            (analysis_steps, len(SOURCE_IDS), 1),
        ).copy(),
        source_arrival_rates=source_arrival_rates,
    )


def run_recirculation_cut_case(case: RecirculationCutCase) -> RecirculationCutResult:
    """Run the 0--2 and 2--32 segments with continuous density and queue state."""

    inputs = build_recirculation_cut_inputs(case)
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
        initial_queues=np.zeros((len(SOURCE_IDS), 1), dtype=np.float64),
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
    return RecirculationCutResult(inputs=inputs, pre_event=pre_event, analysis=analysis)


__all__ = [
    "ANALYSIS_END",
    "CLASS_IDS",
    "DESIGN_ID",
    "ENDPOINT_WINDOW",
    "LINK_ORDER",
    "MINIMUM_BLOCKING_DURATION",
    "NODE_ORDER",
    "RESTRICTION_STRUCTURE_IDS",
    "RecirculationCutCase",
    "RecirculationCutInputs",
    "RecirculationCutResult",
    "SINK_IDS",
    "SOURCE_IDS",
    "TOPOLOGY_ID",
    "TOPOLOGY_ORDER",
    "build_recirculation_cut_inputs",
    "run_recirculation_cut_case",
]
