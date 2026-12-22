"""Pure-Python contracts for a future SUMO road-traffic adapter.

This package contains no TraCI or SUMO imports and performs no simulation.
It only freezes identifiers, simulation clocks, mappings, and vehicle-ledger
invariants that a later runtime adapter must satisfy.
"""

from .ledger import SimulatorSafetyCounters, VehicleLedger, VehicleStepRecord
from .mapping import (
    ControlledLink,
    EntityIdMap,
    EntityKind,
    IdBinding,
    MappingMode,
    RoadNetworkMapping,
    TlsControlledLinkGroup,
    TlsMovementBinding,
    TlsMovementMap,
    TlsMovementRef,
)
from .model import SimulationClock, StepKey

__all__ = [
    "ControlledLink",
    "EntityIdMap",
    "EntityKind",
    "IdBinding",
    "MappingMode",
    "RoadNetworkMapping",
    "SimulationClock",
    "SimulatorSafetyCounters",
    "StepKey",
    "TlsControlledLinkGroup",
    "TlsMovementBinding",
    "TlsMovementMap",
    "TlsMovementRef",
    "VehicleLedger",
    "VehicleStepRecord",
]
