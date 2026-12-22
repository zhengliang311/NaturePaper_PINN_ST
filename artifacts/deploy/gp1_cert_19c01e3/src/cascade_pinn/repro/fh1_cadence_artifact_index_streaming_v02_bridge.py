"""Streaming v0.2-plan bridge for the frozen F-H1 artifact-index v0.1 wire.

The path-based v0.1 writer requires an exact v0.1 plan and a corpus cut bound to
that plan's complete canonical manifest file.  A cadence v0.2 plan intentionally
has a different complete-file digest while reusing the lower-layer cut and index
wire formats.  This bridge validates the original v0.2 plan/cut binding, obtains
the v0.2 bundle's sealed v0.1 replay surrogate, and projects a private cut whose
only semantic change is the complete plan-file binding.  It then delegates all
path replay, external sorting, publication, durability, and cleanup to the frozen
v0.1 streaming writer.

The surrogate and projected cut never escape.  The returned value is the original
v0.1 content-only write summary and therefore describes only the published frozen
artifact-index bytes.  This local structural bridge supplies no external anchor,
source authenticity, traffic-event completeness, slot outcome, traffic-signal-
control result, or scientific conclusion.
"""

from __future__ import annotations

import json

from cascade_pinn.evaluation import fh1_cadence_plan_v01 as plan_v01
from cascade_pinn.evaluation import fh1_cadence_plan_v02 as plan_v02
from cascade_pinn.evaluation import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01
from cascade_pinn.repro import fh1_cadence_artifact_index_streaming_v01 as streaming_v01


class FH1CadenceArtifactIndexStreamingV02BridgeError(ValueError):
    """Raised when the original-v0.2/private-v0.1 streaming bridge is not exact."""


def _private_v01_streaming_context(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
) -> tuple[
    plan_v01.FH1CadencePlanBundleV01,
    corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
]:
    if type(plan) is not plan_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(corpus_cut) is not corpus_cut_v01.DiscoveryPollCorpusCutBundleV01:
        raise TypeError("corpus_cut must have exact type DiscoveryPollCorpusCutBundleV01")

    try:
        original_cut = plan_v02.validate_fh1_cadence_plan_corpus_cut_bridge_v02(plan, corpus_cut)
        original_manifest, surrogate, _lineage, _ledger_ids = plan_v02._bundle_parts(plan)
        original_cut_raw = original_cut.manifest.canonical_json_bytes()
        original_index_raw = original_cut.segment_manifest_index_jsonl_bytes
        surrogate_manifest = surrogate.manifest
        shadow_cut = corpus_cut_v01.project_discovery_poll_corpus_cut_plan_binding_v01(
            original_cut,
            expected_current_plan_manifest_file_sha256=(original_manifest.canonical_file_sha256),
            replacement_plan_manifest_file_sha256=(surrogate_manifest.canonical_file_sha256),
        )
    except (
        plan_v02.FH1CadencePlanV02Error,
        plan_v01.FH1CadencePlanV01Error,
        corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
    ) as exc:
        raise FH1CadenceArtifactIndexStreamingV02BridgeError(
            "v0.2 plan, original cut, and private v0.1 projection are not exact"
        ) from exc

    original_payload = json.loads(original_cut_raw)
    shadow_payload = json.loads(shadow_cut.manifest.canonical_json_bytes())
    if set(shadow_payload) != set(original_payload):
        raise FH1CadenceArtifactIndexStreamingV02BridgeError(
            "private shadow cut key set differs from the original cut"
        )
    if shadow_cut.segment_manifest_index_jsonl_bytes != original_index_raw:
        raise FH1CadenceArtifactIndexStreamingV02BridgeError(
            "private shadow cut changed the exact segment-index bytes"
        )
    for field, original_value in original_payload.items():
        if (
            field
            not in {
                "plan_manifest_file_sha256",
                "corpus_cut_manifest_body_sha256",
            }
            and shadow_payload[field] != original_value
        ):
            raise FH1CadenceArtifactIndexStreamingV02BridgeError(
                f"private shadow cut field {field!r} drifted"
            )
    if shadow_payload["plan_manifest_file_sha256"] != (surrogate_manifest.canonical_file_sha256):
        raise FH1CadenceArtifactIndexStreamingV02BridgeError(
            "private shadow cut does not bind the complete v0.1 surrogate plan file"
        )
    if (
        shadow_payload["corpus_cut_manifest_body_sha256"]
        == original_payload["corpus_cut_manifest_body_sha256"]
    ):
        raise FH1CadenceArtifactIndexStreamingV02BridgeError(
            "private shadow and original cut body-hash domains collapsed"
        )
    if shadow_cut.manifest.canonical_file_sha256 == (original_cut.manifest.canonical_file_sha256):
        raise FH1CadenceArtifactIndexStreamingV02BridgeError(
            "private shadow and original cut complete-file digest domains collapsed"
        )
    try:
        plan_v01.validate_fh1_cadence_plan_corpus_cut_bridge_v01(surrogate, shadow_cut)
    except (
        plan_v01.FH1CadencePlanV01Error,
        corpus_cut_v01.DiscoveryPollCorpusCutV01Error,
    ) as exc:
        raise FH1CadenceArtifactIndexStreamingV02BridgeError(
            "private surrogate-to-shadow plan bridge is not intact"
        ) from exc
    return surrogate, shadow_cut


def write_fh1_cadence_artifact_index_v02_bridge_atomic(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    segment_evidence_paths: object,
    receipt_artifact_paths: object,
    *,
    output_path: object,
    scratch_directory: object,
    sort_memory_budget_bytes: int = streaming_v01.DEFAULT_SORT_MEMORY_BUDGET_BYTES,
    merge_fan_in: int = streaming_v01.DEFAULT_MERGE_FAN_IN,
    io_chunk_bytes: int = streaming_v01.DEFAULT_IO_CHUNK_BYTES,
) -> streaming_v01.FH1CadenceArtifactIndexWriteSummaryV01:
    """Publish the frozen v0.1 index after exact original-v0.2 bridge replay."""

    surrogate, shadow_cut = _private_v01_streaming_context(plan, corpus_cut)
    # Deliberately do not normalize v0.1 path, resource, publication, durability,
    # or cleanup exceptions.  Their exact types and retry/ambiguity semantics are
    # part of the existing streaming writer's public contract.
    return streaming_v01.write_fh1_cadence_artifact_index_v01_atomic(
        surrogate,
        shadow_cut,
        segment_evidence_paths,
        receipt_artifact_paths,
        output_path=output_path,
        scratch_directory=scratch_directory,
        sort_memory_budget_bytes=sort_memory_budget_bytes,
        merge_fan_in=merge_fan_in,
        io_chunk_bytes=io_chunk_bytes,
    )


__all__ = [
    "FH1CadenceArtifactIndexStreamingV02BridgeError",
    "write_fh1_cadence_artifact_index_v02_bridge_atomic",
]
