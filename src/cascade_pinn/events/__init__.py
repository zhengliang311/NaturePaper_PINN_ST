"""Topology-aware synthetic event inputs for development verification."""

from .generator import (
    GeneratedEventBundle,
    LocalSupplyLossDesign,
    LocalSupplyLossGenerator,
    canonical_json,
    sha256_json,
    verify_manifest_hash,
)
from .integrated_signal_bridge import (
    LocalSupplyLossSignalPlanBinding,
    bind_local_supply_loss_to_signal_plan,
    verify_binding_record,
)
from .model import (
    AssignmentRole,
    PairingContext,
    SegmentTopology,
    SupplyLossAssignment,
)

__all__ = [
    "AssignmentRole",
    "GeneratedEventBundle",
    "LocalSupplyLossDesign",
    "LocalSupplyLossGenerator",
    "LocalSupplyLossSignalPlanBinding",
    "PairingContext",
    "SegmentTopology",
    "SupplyLossAssignment",
    "bind_local_supply_loss_to_signal_plan",
    "canonical_json",
    "sha256_json",
    "verify_manifest_hash",
    "verify_binding_record",
]
