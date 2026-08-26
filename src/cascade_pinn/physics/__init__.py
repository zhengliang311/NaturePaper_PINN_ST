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
    NetworkLink,
    NetworkNodeFlow,
    NetworkSimulationResult,
    NetworkStepResult,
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
    "JunctionFlowResult",
    "MassBalanceStep",
    "MassLedger",
    "NetworkFluxResult",
    "NetworkJunction",
    "NetworkLink",
    "NetworkNodeFlow",
    "NetworkSimulationResult",
    "NetworkStepResult",
    "OpenBoundary",
    "RiemannProblem",
    "SimulationResult",
    "StepResult",
    "TriangularFundamentalDiagram",
    "cfl_number",
    "fixed_bottleneck",
    "full_fifo_diverge",
    "general_full_fifo_junction",
    "incident_with_recovery",
    "riemann_flux",
    "priority_merge",
    "validate_cfl",
]
