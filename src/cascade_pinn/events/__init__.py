"""Topology-aware synthetic event inputs for development verification."""

from .generator import (
    GeneratedEventBundle,
    LocalSupplyLossDesign,
    LocalSupplyLossGenerator,
    canonical_json,
    sha256_json,
    verify_manifest_hash,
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
    "PairingContext",
    "SegmentTopology",
    "SupplyLossAssignment",
    "canonical_json",
    "sha256_json",
    "verify_manifest_hash",
]
