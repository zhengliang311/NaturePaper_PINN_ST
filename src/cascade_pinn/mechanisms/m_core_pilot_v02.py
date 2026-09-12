"""Two-segment development experiments for the matched road-traffic network.

The pilot compares return-flow OFF/ON under the existing free initial state,
partial-FIFO structure, constant signal policy and primary-exit capacity loss.
It returns raw trajectories for server-side numerical analysis.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from cascade_pinn.mechanisms import m_core_matched_union_network_v02 as matched
from cascade_pinn.mechanisms import m_core_v02_base_states as base_states
from cascade_pinn.mechanisms import m_core_v02_operating_point_sensitivity as operating_points
from cascade_pinn.mechanisms import m_core_v02_partial_fifo_sensitivity as partial_fifo
from cascade_pinn.mechanisms import m_core_v02_signal_execution as signal
from cascade_pinn.mechanisms.m_core_v02_bound_execution import event_factors_at
from cascade_pinn.physics import queued_network
from cascade_pinn.physics.network import NetworkJunction, SynchronousNetworkCTM

EXECUTION_SCOPE = "DEVELOPMENT_PILOT"
SOURCE_IDS = ("SOURCE",)
SINK_IDS = ("MATCHED_BYPASS", "PRIMARY_EXIT")
CLASS_IDS = ("AGGREGATE_VEHICLE_CLASS",)


@dataclass(frozen=True, slots=True)
class PilotCase:
    topology_id: str = "MATCHED_RETURN_OFF"
    solver_grid_id: str = "G0"
    epsilon: float = 0.0
    operating_point_id: str = "U_ON_0_800_DEMAND"
    event_location_id: str = "PRIMARY_EXIT"
    recovery_id: str = "SHORT_LINEAR"

    def __post_init__(self) -> None:
        if self.topology_id not in signal.TOPOLOGY_ORDER:
            raise ValueError("pilot topology must be MATCHED_RETURN_OFF or MATCHED_RETURN_ON")
        if self.solver_grid_id not in ("G0", "G1", "G2"):
            raise ValueError("pilot grid must be G0, G1 or G2")
        if type(self.epsilon) is not float or self.epsilon not in (0.0, 0.5):
            raise ValueError("initial pilot capacity-loss epsilon must be 0.0 or 0.5")
        if self.event_location_id != "PRIMARY_EXIT" or self.recovery_id != "SHORT_LINEAR":
            raise ValueError("initial pilot uses PRIMARY_EXIT with SHORT_LINEAR recovery")


@dataclass(frozen=True, slots=True)
class PilotInputs:
    case: PilotCase
    network: SynchronousNetworkCTM
    initial_densities: Mapping[str, NDArray[np.float64]]
    lane_counts: Mapping[str, int]
    pre_event_arrival_rates: NDArray[np.float64]
    analysis_arrival_rates: NDArray[np.float64]
    pre_event_signal_plan: signal.SignalExecutionPlan
    analysis_signal_plan: signal.SignalExecutionPlan
    source_arrival_rate: float


@dataclass(frozen=True, slots=True)
class PilotResult:
    inputs: PilotInputs
    pre_event: queued_network.QueuedNetworkSimulationResult
    analysis: queued_network.QueuedNetworkSimulationResult


def _movement_factor(case: PilotCase, index: int, grant: float) -> Callable[[float], float]:
    def factor(model_time: float) -> float:
        return (
            grant
            * event_factors_at(
                model_time,
                epsilon=case.epsilon,
                recovery_id=case.recovery_id,
                event_location_id=case.event_location_id,
            )[index]
        )

    return factor


def build_pilot_inputs(case: PilotCase) -> PilotInputs:
    """Construct numerical inputs without advancing the traffic model."""

    if not isinstance(case, PilotCase):
        raise TypeError("case must be a PilotCase")
    pair = matched.build_m_core_matched_union_pair_v02(solver_grid_id=case.solver_grid_id)
    arm = pair.arm_by_topology[case.topology_id]
    operating = operating_points.construct_m_core_v02_operating_point_sensitivity(
        case.operating_point_id
    )
    if not operating.strict_subcritical or operating.boundary_only:
        raise ValueError("pilot requires a strictly subcritical operating point")
    source_arrival = operating.source_arrival_rate
    base = base_states.construct_m_core_v02_base_state("FREE", case.solver_grid_id)
    restriction = partial_fifo.get_m_core_v02_partial_fifo_endpoint_restriction(
        partial_fifo.build_m_core_v02_partial_fifo_sensitivity_companion(),
        structure_id="PF0_CROSS_FIFO_NONE",
        topology_id=case.topology_id,
    )
    plans = {
        segment: signal.construct_m_core_v02_signal_execution_plan(
            case.topology_id,
            case.solver_grid_id,
            segment,
            signal.SEGMENT_STEP_COUNT[segment][case.solver_grid_id],
        )
        for segment in ("PRE_EVENT", "ANALYSIS")
    }
    grants = plans["ANALYSIS"].projection.projected_union_grant
    original_a, original_b = arm.network.junctions
    node_a = NetworkJunction(
        node_id=original_a.node_id,
        node_type=original_a.node_type,
        incoming_links=original_a.incoming_links,
        outgoing_links=original_a.outgoing_links,
        priorities=original_a.priorities,
        movement_capacity_factors=(_movement_factor(case, 0, 1.0), 1.0),
    )
    node_b = NetworkJunction(
        node_id=original_b.node_id,
        node_type="mutual_restriction_partial_fifo",
        incoming_links=original_b.incoming_links,
        outgoing_links=original_b.outgoing_links,
        priorities=original_b.priorities,
        turning_ratios=(arm.turning_ratios_in_b_order,),
        movement_capacity_factors=tuple(
            0.0 if grant == 0.0 else _movement_factor(case, index + 2, grant)
            for index, grant in enumerate(grants)
        ),
        mutual_restriction_intervals=restriction.structure.union_tensor,
    )
    network = SynchronousNetworkCTM(
        links=arm.network.links,
        junctions=(node_a, node_b),
        dt=arm.network.dt,
        source_demands={"SOURCE": source_arrival},
        sink_supplies=dict(arm.sink_supply_rate_by_link),
        mass_balance_tolerance=arm.network.mass_balance_tolerance,
        require_acyclic=False,
    )
    return PilotInputs(
        case=case,
        network=network,
        initial_densities=base.densities,
        lane_counts=arm.lane_count_by_link,
        pre_event_arrival_rates=np.full(
            (plans["PRE_EVENT"].step_count, 1, 1), source_arrival, dtype=np.float64
        ),
        analysis_arrival_rates=np.full(
            (plans["ANALYSIS"].step_count, 1, 1), source_arrival, dtype=np.float64
        ),
        pre_event_signal_plan=plans["PRE_EVENT"],
        analysis_signal_plan=plans["ANALYSIS"],
        source_arrival_rate=source_arrival,
    )


def run_pilot_case(case: PilotCase) -> PilotResult:
    """Run both segments on a compute server, retaining density and queue state."""

    inputs = build_pilot_inputs(case)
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
        start_time=inputs.pre_event_signal_plan.segment_start_time,
    )
    terminal_densities = {
        link.link_id: pre_event.link_densities[link.link_id][-1].copy()
        for link in inputs.network.links
    }
    analysis = queued_network.run_queued_synchronous_network(
        inputs.network,
        terminal_densities,
        **common,
        initial_queues=pre_event.queues[-1].copy(),
        arrival_rates=inputs.analysis_arrival_rates,
        start_time=inputs.analysis_signal_plan.segment_start_time,
    )
    return PilotResult(inputs=inputs, pre_event=pre_event, analysis=analysis)
