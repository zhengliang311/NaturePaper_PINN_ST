"""Three-junction recirculation and partial-FIFO development experiment.

The fixed six-link network separates a two-boundary upstream spillback path
from the return-flow loop and the C-junction turning-restriction structure.
The experiment uses analytic free-flow steady states and a capacity loss on
the C-junction primary-exit movement.  It is a normalized mechanism model,
not an empirical urban-network or signal-control performance result.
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

LINK_ORDER = (
    "SOURCE",
    "UPSTREAM",
    "DOWNSTREAM",
    "FEEDBACK_RETURN",
    "MATCHED_BYPASS",
    "PRIMARY_EXIT",
)
NODE_ORDER = ("A", "B", "C")
SOURCE_IDS = ("SOURCE",)
SINK_IDS = ("MATCHED_BYPASS", "PRIMARY_EXIT")
CLASS_IDS = ("AGGREGATE_VEHICLE_CLASS",)
TOPOLOGY_ORDER = ("MATCHED_RETURN_OFF", "MATCHED_RETURN_ON")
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
_TURNING_RATIOS = {
    "MATCHED_RETURN_OFF": (0.0, 0.5, 0.5),
    "MATCHED_RETURN_ON": (0.5, 0.0, 0.5),
}
_SOURCE_ARRIVAL_RATE = {
    "MATCHED_RETURN_OFF": 0.4,
    "MATCHED_RETURN_ON": 0.2,
}


@dataclass(frozen=True, slots=True)
class RecirculationFIFOCascadeCase:
    solver_grid_id: str = "G2"
    topology_id: str = "MATCHED_RETURN_OFF"
    restriction_structure_id: str = "PF0_CROSS_FIFO_NONE"
    epsilon: float = 0.0

    def __post_init__(self) -> None:
        if self.solver_grid_id not in _GRID_PARAMETERS:
            raise ValueError("recirculation-FIFO grid must be G2 or G3")
        if self.topology_id not in TOPOLOGY_ORDER:
            raise ValueError("unknown recirculation-FIFO topology_id")
        if self.restriction_structure_id not in RESTRICTION_STRUCTURE_IDS:
            raise ValueError("unknown recirculation-FIFO restriction_structure_id")
        if type(self.epsilon) is not float or self.epsilon not in _DOSES:
            raise ValueError("recirculation-FIFO epsilon must be exact float 0.0 or 0.8")


@dataclass(frozen=True, slots=True)
class RecirculationFIFOCascadeInputs:
    case: RecirculationFIFOCascadeCase
    network: SynchronousNetworkCTM
    initial_densities: Mapping[str, NDArray[np.float64]]
    lane_counts: Mapping[str, int]
    pre_event_arrival_rates: NDArray[np.float64]
    analysis_arrival_rates: NDArray[np.float64]
    source_arrival_rate: float


@dataclass(frozen=True, slots=True)
class RecirculationFIFOCascadeResult:
    inputs: RecirculationFIFOCascadeInputs
    pre_event: queued_network.QueuedNetworkSimulationResult
    analysis: queued_network.QueuedNetworkSimulationResult


def build_recirculation_fifo_inputs(
    case: RecirculationFIFOCascadeCase,
) -> RecirculationFIFOCascadeInputs:
    """Construct the fixed recirculation-network inputs without advancing the CTM."""

    if not isinstance(case, RecirculationFIFOCascadeCase):
        raise TypeError("case must be a RecirculationFIFOCascadeCase")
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
        ("C", "A"),
        ("C", None),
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

    turning_ratios = _TURNING_RATIOS[case.topology_id]
    restriction = partial_fifo.get_m_core_v02_partial_fifo_endpoint_restriction(
        partial_fifo.build_m_core_v02_partial_fifo_sensitivity_companion(),
        structure_id=case.restriction_structure_id,
        topology_id=case.topology_id,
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
            incoming_links=("SOURCE", "FEEDBACK_RETURN"),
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
            turning_ratios=(turning_ratios,),
            priorities=(1.0,),
            movement_capacity_factors=(1.0, 1.0, primary_exit_profile),
            mutual_restriction_intervals=restriction.union_tensor,
        ),
    )
    source_arrival_rate = _SOURCE_ARRIVAL_RATE[case.topology_id]
    network = SynchronousNetworkCTM(
        links=links,
        junctions=junctions,
        dt=dt,
        source_demands={"SOURCE": source_arrival_rate},
        sink_supplies={"MATCHED_BYPASS": 0.5, "PRIMARY_EXIT": 0.5},
        require_acyclic=False,
    )
    steady_flow = {
        "SOURCE": source_arrival_rate,
        "UPSTREAM": 0.4,
        "DOWNSTREAM": 0.4,
        "FEEDBACK_RETURN": 0.2 if case.topology_id == "MATCHED_RETURN_ON" else 0.0,
        "MATCHED_BYPASS": 0.0 if case.topology_id == "MATCHED_RETURN_ON" else 0.2,
        "PRIMARY_EXIT": 0.2,
    }
    initial_densities = {
        link_id: np.full(cell_count, flow / fd.free_flow_speed, dtype=np.float64)
        for link_id, flow in steady_flow.items()
    }
    pre_event_steps = int(round(_PRE_EVENT_END / dt))
    analysis_steps = int(round((ANALYSIS_END - _PRE_EVENT_END) / dt))
    return RecirculationFIFOCascadeInputs(
        case=case,
        network=network,
        initial_densities=initial_densities,
        lane_counts={link_id: 1 for link_id in LINK_ORDER},
        pre_event_arrival_rates=np.full(
            (pre_event_steps, 1, 1), source_arrival_rate, dtype=np.float64
        ),
        analysis_arrival_rates=np.full(
            (analysis_steps, 1, 1), source_arrival_rate, dtype=np.float64
        ),
        source_arrival_rate=source_arrival_rate,
    )


def run_recirculation_fifo_case(
    case: RecirculationFIFOCascadeCase,
) -> RecirculationFIFOCascadeResult:
    """Run the 0--2 and 2--32 segments with continuous density and queue state."""

    inputs = build_recirculation_fifo_inputs(case)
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
    return RecirculationFIFOCascadeResult(
        inputs=inputs,
        pre_event=pre_event,
        analysis=analysis,
    )


__all__ = [
    "ANALYSIS_END",
    "CLASS_IDS",
    "ENDPOINT_WINDOW",
    "LINK_ORDER",
    "MINIMUM_BLOCKING_DURATION",
    "NODE_ORDER",
    "RESTRICTION_STRUCTURE_IDS",
    "RecirculationFIFOCascadeCase",
    "RecirculationFIFOCascadeInputs",
    "RecirculationFIFOCascadeResult",
    "SINK_IDS",
    "SOURCE_IDS",
    "TOPOLOGY_ORDER",
    "build_recirculation_fifo_inputs",
    "run_recirculation_fifo_case",
]
