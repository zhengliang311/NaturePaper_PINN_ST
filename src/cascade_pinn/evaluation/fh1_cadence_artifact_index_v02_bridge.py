"""Bounded v0.2-plan bridge for the frozen F-H1 artifact-index v0.1 wire.

The cadence v0.2 delta changes the complete plan-manifest file digest but reuses
the planned-slot, requested-window, corpus-cut, receipt, segment, transport, and
artifact-index wire formats unchanged.  The existing artifact-index v0.1 codec
therefore cannot be called with the original v0.2-bound corpus cut: its exact
v0.1 plan type and complete-file digest bridge would correctly reject that pair.

This module first validates the original v0.2 plan and original corpus cut, then
uses the v0.2 plan bundle's already sealed and fully replayed v0.1 surrogate to
construct a private shadow cut.  The shadow cut differs semantically only in the
complete plan-manifest file digest (and consequently its own body/full-file
digests).  Its segment index and every other manifest field must remain exact.
The shadow is used only to invoke the public bounded v0.1 artifact-index codec;
it is never returned or made an external evidence binding.

This remains metadata-only, bounded local replay.  It does not validate an
external anchor, raw-response or parser-input preimages, source-specific traffic
semantics, requested-window execution, event completeness, slot outcomes, or any
traffic-signal-control or resilience result.
"""

from __future__ import annotations

import json

from . import fh1_cadence_artifact_index_v01 as artifact_index_v01
from . import fh1_cadence_plan_v01 as plan_v01
from . import fh1_cadence_plan_v02 as plan_v02
from . import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01


class FH1CadenceArtifactIndexV02BridgeError(ValueError):
    """Raised when the original-v0.2/private-v0.1 bridge is not exact."""


def _private_v01_replay_context(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    segments: object,
) -> tuple[
    plan_v01.FH1CadencePlanBundleV01,
    corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
]:
    """Return a validated surrogate and private shadow cut for one call only."""

    if type(plan) is not plan_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")
    if type(segments) is not tuple:
        raise TypeError("segments must be an exact tuple")

    try:
        original_cut = plan_v02.validate_fh1_cadence_plan_corpus_cut_bridge_v02(plan, corpus_cut)
        corpus_cut_v01.validate_discovery_poll_corpus_cut_v01(
            segments,
            original_cut.segment_manifest_index_jsonl_bytes,
            expected_manifest=original_cut.manifest,
        )
        original_plan_manifest, surrogate, _lineage, _ledger_ids = plan_v02._bundle_parts(plan)
        original_cut_raw = original_cut.manifest.canonical_json_bytes()
        original_index_raw = original_cut.segment_manifest_index_jsonl_bytes
    except (
        plan_v02.FH1CadencePlanV02Error,
        corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
    ) as exc:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "original v0.2 plan, corpus cut, and segment corpus do not form an exact replay context"
        ) from exc

    original_cut_payload = json.loads(original_cut_raw)
    try:
        surrogate_manifest = surrogate.manifest
        surrogate_plan_digest = surrogate_manifest.canonical_file_sha256
    except (plan_v01.FH1CadencePlanV01Error, TypeError) as exc:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "sealed v0.1 plan surrogate is not intact"
        ) from exc

    if original_cut_payload["plan_manifest_file_sha256"] != (
        original_plan_manifest.canonical_file_sha256
    ):
        raise FH1CadenceArtifactIndexV02BridgeError(
            "original cut no longer binds the complete v0.2 plan file"
        )
    if surrogate_plan_digest == original_plan_manifest.canonical_file_sha256:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "v0.1 surrogate and v0.2 original plan digest domains collapsed"
        )

    try:
        shadow_cut = corpus_cut_v01.build_discovery_poll_corpus_cut_v01(
            segments,
            plan_id=original_cut_payload["plan_id"],
            plan_manifest_file_sha256=surrogate_plan_digest,
            ledger_id=original_cut_payload["ledger_id"],
            source_id=original_cut_payload["source_id"],
            city_id=original_cut_payload["city_id"],
            source_registration_sha256=original_cut_payload["source_registration_sha256"],
            query_sha256=original_cut_payload["query_sha256"],
            poll_interval_sha256=original_cut_payload["poll_interval_sha256"],
            corpus_cut_at=original_cut_payload["corpus_cut_at"],
        )
        shadow_cut_raw = shadow_cut.manifest.canonical_json_bytes()
        shadow_index_raw = shadow_cut.segment_manifest_index_jsonl_bytes
    except corpus_cut_v01.DiscoveryPollCorpusCutV01Error as exc:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "private v0.1 shadow cut cannot be constructed mechanically"
        ) from exc

    shadow_payload = json.loads(shadow_cut_raw)
    if set(shadow_payload) != set(original_cut_payload):
        raise FH1CadenceArtifactIndexV02BridgeError(
            "private shadow cut key set differs from the original cut"
        )
    if shadow_index_raw != original_index_raw:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "private shadow cut changed the exact segment-index bytes"
        )
    allowed_changed_fields = {
        "plan_manifest_file_sha256",
        "corpus_cut_manifest_body_sha256",
    }
    for field, original_value in original_cut_payload.items():
        if field not in allowed_changed_fields and shadow_payload[field] != original_value:
            raise FH1CadenceArtifactIndexV02BridgeError(
                f"private shadow cut field {field!r} drifted"
            )
    if shadow_payload["plan_manifest_file_sha256"] != surrogate_plan_digest:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "private shadow cut does not bind the complete v0.1 surrogate plan file"
        )
    if (
        shadow_payload["corpus_cut_manifest_body_sha256"]
        == original_cut_payload["corpus_cut_manifest_body_sha256"]
    ):
        raise FH1CadenceArtifactIndexV02BridgeError(
            "private shadow and original cut body-hash domains collapsed"
        )
    if shadow_cut.manifest.canonical_file_sha256 == (original_cut.manifest.canonical_file_sha256):
        raise FH1CadenceArtifactIndexV02BridgeError(
            "private shadow and original cut complete-file digest domains collapsed"
        )

    # Revalidate the shadow through the public v0.1 plan bridge.  Neither the
    # surrogate nor the shadow escapes this private call context.
    try:
        plan_v01.validate_fh1_cadence_plan_corpus_cut_bridge_v01(surrogate, shadow_cut)
    except (
        plan_v01.FH1CadencePlanV01Error,
        corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
    ) as exc:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "private v0.1 surrogate-to-shadow bridge is not intact"
        ) from exc
    return surrogate, shadow_cut


def build_fh1_cadence_artifact_index_v02_bridge(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    segments: object,
    receipt_artifacts: object,
    *,
    in_memory_budget_bytes: int = artifact_index_v01.DEFAULT_IN_MEMORY_BUDGET_BYTES,
) -> artifact_index_v01.FH1CadenceArtifactIndexV01:
    """Build the frozen v0.1 index under an exact original v0.2 plan binding."""

    surrogate, shadow_cut = _private_v01_replay_context(plan, corpus_cut, segments)
    try:
        artifact = artifact_index_v01.build_fh1_cadence_artifact_index_v01(
            surrogate,
            shadow_cut,
            segments,
            receipt_artifacts,
            in_memory_budget_bytes=in_memory_budget_bytes,
        )
    except artifact_index_v01.FH1CadenceArtifactIndexV01Error as exc:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "receipt artifacts do not reproduce the v0.2-bound artifact index"
        ) from exc
    if type(artifact) is not artifact_index_v01.FH1CadenceArtifactIndexV01:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "v0.1 artifact-index builder returned an unexpected type"
        )
    return artifact


def validate_fh1_cadence_artifact_index_v02_bridge(
    artifact_index_jsonl_bytes: object,
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    segments: object,
    receipt_artifacts: object,
    in_memory_budget_bytes: int = artifact_index_v01.DEFAULT_IN_MEMORY_BUDGET_BYTES,
) -> artifact_index_v01.FH1CadenceArtifactIndexV01:
    """Require byte-identical bounded replay under the original v0.2 binding."""

    surrogate, shadow_cut = _private_v01_replay_context(plan, corpus_cut, segments)
    try:
        artifact = artifact_index_v01.validate_fh1_cadence_artifact_index_v01(
            artifact_index_jsonl_bytes,
            plan=surrogate,
            corpus_cut=shadow_cut,
            segments=segments,
            receipt_artifacts=receipt_artifacts,
            in_memory_budget_bytes=in_memory_budget_bytes,
        )
    except artifact_index_v01.FH1CadenceArtifactIndexV01Error as exc:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "supplied artifact index does not reproduce the v0.2-bound evidence"
        ) from exc
    if type(artifact) is not artifact_index_v01.FH1CadenceArtifactIndexV01:
        raise FH1CadenceArtifactIndexV02BridgeError(
            "v0.1 artifact-index validator returned an unexpected type"
        )
    return artifact


__all__ = [
    "FH1CadenceArtifactIndexV02BridgeError",
    "build_fh1_cadence_artifact_index_v02_bridge",
    "validate_fh1_cadence_artifact_index_v02_bridge",
]
