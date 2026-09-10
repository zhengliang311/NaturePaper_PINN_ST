"""Reference traffic-physics models and deterministic verification scenarios."""

from .ctm import (
    ClosedBoundary,
    GodunovCTM,
    MassBalanceStep,
    MassLedger,
    OpenBoundary,
    SimulationResult,
    StepResult,
)
from .external_queue import (
    AugmentedMassLedger,
    ExternalQueueTrajectory,
    evolve_external_queues,
    reconstruct_augmented_mass_ledger,
)
from .fundamental_diagram import (
    TriangularFundamentalDiagram,
    cfl_number,
    validate_cfl,
)
from .general_junction import (
    GeneralJunctionFlowResult,
    general_full_fifo_junction,
)
from .integrated_signal_network import (
    IntegratedSignalNetworkResult,
    NetworkSignalPlan,
    run_integrated_signal_network,
)
from .junctions import (
    JunctionFlowResult,
    full_fifo_diverge,
    priority_merge,
)
from .matched_signal_projection import (
    MatchedEndpointSignalProjection,
    MatchedUnionSignalIdentity,
    UnionActiveSignalProjection,
    project_matched_off_on_signal_grants,
    project_union_signal_grants,
)
from .network import (
    CapacityFactor,
    DAGNetworkCTM,
    FlowSignal,
    NetworkFluxResult,
    NetworkJunction,
    NetworkJunctionReplaySpec,
    NetworkLink,
    NetworkNodeFlow,
    NetworkReplaySpec,
    NetworkSimulationResult,
    NetworkStepResult,
    SynchronousNetworkCTM,
)
from .partial_fifo import (
    PartialFIFOFlowResult,
    mutual_restriction_partial_fifo_junction,
)
from .queued_network import QueuedNetworkSimulationResult, run_queued_synchronous_network
from .scenarios import (
    ConstantCapacityProfile,
    IncidentCapacityProfile,
    InterfaceIncident,
    RiemannProblem,
    fixed_bottleneck,
    incident_with_recovery,
    riemann_flux,
)
from .signals import (
    SignalConfiguration,
    SignalControllerState,
    SignalMovement,
    SignalPhase,
    SignalStepResult,
    compose_capacity_factors,
)

__all__ = [
    "AugmentedMassLedger",
    "CapacityFactor",
    "ClosedBoundary",
    "ConstantCapacityProfile",
    "DAGNetworkCTM",
    "ExternalQueueTrajectory",
    "FlowSignal",
    "GeneralJunctionFlowResult",
    "GodunovCTM",
    "IncidentCapacityProfile",
    "InterfaceIncident",
    "IntegratedSignalNetworkResult",
    "JunctionFlowResult",
    "MassBalanceStep",
    "MassLedger",
    "MatchedEndpointSignalProjection",
    "MatchedUnionSignalIdentity",
    "NetworkFluxResult",
    "NetworkJunction",
    "NetworkJunctionReplaySpec",
    "NetworkLink",
    "NetworkNodeFlow",
    "NetworkReplaySpec",
    "NetworkSignalPlan",
    "NetworkSimulationResult",
    "NetworkStepResult",
    "OpenBoundary",
    "PartialFIFOFlowResult",
    "QueuedNetworkSimulationResult",
    "SignalConfiguration",
    "SignalControllerState",
    "SignalMovement",
    "SignalPhase",
    "SignalStepResult",
    "SynchronousNetworkCTM",
    "RiemannProblem",
    "SimulationResult",
    "StepResult",
    "TriangularFundamentalDiagram",
    "UnionActiveSignalProjection",
    "cfl_number",
    "compose_capacity_factors",
    "evolve_external_queues",
    "fixed_bottleneck",
    "full_fifo_diverge",
    "general_full_fifo_junction",
    "incident_with_recovery",
    "mutual_restriction_partial_fifo_junction",
    "riemann_flux",
    "priority_merge",
    "project_matched_off_on_signal_grants",
    "project_union_signal_grants",
    "reconstruct_augmented_mass_ledger",
    "run_integrated_signal_network",
    "run_queued_synchronous_network",
    "validate_cfl",
]
