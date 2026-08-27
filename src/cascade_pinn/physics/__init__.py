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
    "CapacityFactor",
    "ClosedBoundary",
    "ConstantCapacityProfile",
    "DAGNetworkCTM",
    "FlowSignal",
    "GeneralJunctionFlowResult",
    "GodunovCTM",
    "IncidentCapacityProfile",
    "InterfaceIncident",
    "IntegratedSignalNetworkResult",
    "JunctionFlowResult",
    "MassBalanceStep",
    "MassLedger",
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
    "cfl_number",
    "compose_capacity_factors",
    "fixed_bottleneck",
    "full_fifo_diverge",
    "general_full_fifo_junction",
    "incident_with_recovery",
    "mutual_restriction_partial_fifo_junction",
    "riemann_flux",
    "priority_merge",
    "run_integrated_signal_network",
    "validate_cfl",
]
