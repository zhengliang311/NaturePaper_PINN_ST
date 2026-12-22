"""Non-authorizing 2/7/2 public-path F-H1 vertical software fixture.

This module is a software integration fixture, not an effect-grid experiment.  It
keeps issue-time prediction construction physically ahead of future endpoint
adjudication and routes every score through the public production factories.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Final

from .fh1_finite_cluster_inference import (
    FH1FiniteClusterInferenceCandidatesV01,
    evaluate_fh1_parent_cluster_inference_candidates_v01,
    validate_fh1_parent_cluster_inference_candidates_v01,
)
from .fh1_production_vertical_forecast_fixture_v01 import (
    ForecastFailureCategoryV01,
    build_issue_time_forecast_plan_v01,
)
from .fh1_score_bridge import FH1ScoreDesign, FrozenAlgorithmicRepeatRoster
from .fh1_score_bridge_v02 import (
    EndpointValidationInputV02,
    FH1ParentClusterBrierEvidenceV02,
    FH1ScoreBridgeManifestV02,
    LandmarkRecordValidationInputV02,
    LandmarkValidationInputV02,
    PairedPredictionIssuanceInputV02,
    PairedPredictionValidationInputV02,
    PredictionExecutionModeV02,
    PredictionExecutionPolicyV02,
    SealedPairedPredictionRecordV02,
    build_score_bridge_manifest_v02,
    issue_sealed_paired_prediction_records_v02,
    materialize_parent_cluster_brier_v02,
)
from .spillback_endpoint import (
    EndpointState,
    EvidenceFamilyRegistry,
    MovementSpillbackGraph,
    SealedEventOrigin,
    SpillbackEndpointParameters,
    TimeInterval,
    VertexFamilyEvidence,
    build_spillback_evidence,
    evaluate_spillback_endpoint,
)

SCHEMA_VERSION: Final = "FH1-PRODUCTION-VERTICAL-FIXTURE-v0.1"
STATUS: Final = "SOFTWARE_SMOKE_ONLY_NON_AUTHORIZING"
PURPOSE: Final = (
    "Exercise the complete public F-H1 scoring and finite-parent-cluster inference path "
    "for a deterministic two-cluster software fixture."
)
_AUTHORITY: Final = MappingProxyType(
    {
        "confirmatory_inference_authorized": False,
        "nature_submission_claim_authorized": False,
        "operating_characteristic_evidence": False,
        "scientific_claim_established": False,
    }
)
_PROVENANCE = object()


class FH1ProductionVerticalFixtureV01Error(ValueError):
    """Raised when the fixed vertical software fixture fails closed."""


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _inference_attachment_digests(inference_raw: bytes) -> tuple[str, str]:
    try:
        payload = json.loads(inference_raw)
        identity = payload["identity"]
        lineage = identity["source_evidence_lineage"]
        evidence_sha256 = identity["fh1_parent_cluster_brier_evidence_sha256"]
        manifest_sha256 = lineage["score_bridge_manifest_v02_sha256"]
    except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ProductionVerticalFixtureV01Error(
            "validated inference lacks exact score-attachment lineage"
        ) from exc
    for name, digest in (
        ("parent-cluster Brier evidence", evidence_sha256),
        ("score-bridge manifest", manifest_sha256),
    ):
        if (
            type(digest) is not str
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            raise FH1ProductionVerticalFixtureV01Error(
                f"validated inference {name} digest is invalid"
            )
    return evidence_sha256, manifest_sha256


def _exact_raw(value: object, *, name: str) -> bytes:
    if type(value) is not bytes:
        raise TypeError(f"{name} must be exact bytes")
    if not value:
        raise FH1ProductionVerticalFixtureV01Error(f"{name} cannot be empty")
    return value


@dataclass(frozen=True, slots=True)
class IssueTimeRoadNetworkContextV01:
    """Road-network context whose interface accepts no follow-up information.

    The chronology and semantics of externally supplied values are not verified here.
    """

    landmark_input: LandmarkRecordValidationInputV02
    graph: MovementSpillbackGraph
    origin: SealedEventOrigin
    registry: EvidenceFamilyRegistry
    parameters: SpillbackEndpointParameters


@dataclass(frozen=True, slots=True)
class FutureEndpointPlanRowV01:
    """Future endpoint state consumed only after paired predictions are sealed."""

    event_id: str
    state: EndpointState

    def __post_init__(self) -> None:
        if type(self.event_id) is not str or not self.event_id:
            raise TypeError("endpoint-plan event_id must be a non-empty exact string")
        if type(self.state) is not EndpointState:
            raise TypeError("endpoint-plan state must have exact EndpointState type")


@dataclass(frozen=True, slots=True)
class FH1ProductionVerticalFixtureInputV01:
    """Complete issue-time and provenance boundary for the 2/7/2 smoke."""

    landmark_validation: LandmarkValidationInputV02
    issue_time_contexts: tuple[IssueTimeRoadNetworkContextV01, ...]
    repeat_roster: FrozenAlgorithmicRepeatRoster
    score_design: FH1ScoreDesign
    prediction_execution_policy: PredictionExecutionPolicyV02
    location_to_graph_origin_mapping_record_raw: bytes
    score_compute_environment_record_raw: bytes
    forecast_plan_source_record_raw: bytes
    analysis_plan_record_raw: bytes
    inference_source_record_raw: bytes
    inference_compute_environment_record_raw: bytes


class FH1ProductionVerticalFixtureV01:
    """Factory-issued integration result; never a scientific result."""

    __slots__ = (
        "_canonical_bytes",
        "_attachment_snapshots",
        "_bound_attachments",
        "_digest",
        "_evidence",
        "_inference",
        "_manifest",
        "_prediction_records",
        "_provenance",
    )

    def __new__(cls, *_args: object, **_kwargs: object) -> FH1ProductionVerticalFixtureV01:
        raise TypeError("FH1ProductionVerticalFixtureV01 is factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("FH1ProductionVerticalFixtureV01 is immutable")

    @property
    def fixture_sha256(self) -> str:
        _validated_fixture_payload(self)
        return self._digest

    @property
    def prediction_records(self) -> tuple[SealedPairedPredictionRecordV02, ...]:
        _validated_fixture_payload(self)
        return self._prediction_records

    @property
    def manifest(self) -> FH1ScoreBridgeManifestV02:
        _validated_fixture_payload(self)
        return self._manifest

    @property
    def evidence(self) -> FH1ParentClusterBrierEvidenceV02:
        _validated_fixture_payload(self)
        return self._evidence

    @property
    def inference(self) -> FH1FiniteClusterInferenceCandidatesV01:
        _validated_fixture_payload(self)
        return self._inference

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_fixture_payload(self)
        return MappingProxyType(dict(_AUTHORITY))

    def canonical_json_bytes(self) -> bytes:
        _validated_fixture_payload(self)
        return bytes(self._canonical_bytes)


def _validated_fixture_payload(artifact: FH1ProductionVerticalFixtureV01) -> dict[str, object]:
    if type(artifact) is not FH1ProductionVerticalFixtureV01:
        raise TypeError("artifact must have exact FH1ProductionVerticalFixtureV01 type")
    try:
        raw = artifact._canonical_bytes
        digest = artifact._digest
        provenance = artifact._provenance
    except AttributeError as exc:
        raise FH1ProductionVerticalFixtureV01Error("fixture is not factory issued") from exc
    if type(raw) is not bytes or type(digest) is not str or provenance is not _PROVENANCE:
        raise FH1ProductionVerticalFixtureV01Error("fixture factory state is invalid")
    if digest != _sha256(raw):
        raise FH1ProductionVerticalFixtureV01Error("fixture digest differs from canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ProductionVerticalFixtureV01Error("fixture canonical JSON is invalid") from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise FH1ProductionVerticalFixtureV01Error("fixture JSON is not canonical")
    if set(payload) != {
        "authority",
        "counts",
        "identities",
        "interpretation",
        "purpose",
        "schema_version",
        "status",
    }:
        raise FH1ProductionVerticalFixtureV01Error("fixture top-level keys drifted")
    if (
        type(payload.get("schema_version")) is not str
        or payload.get("schema_version") != SCHEMA_VERSION
        or type(payload.get("status")) is not str
        or payload.get("status") != STATUS
        or type(payload.get("purpose")) is not str
        or payload.get("purpose") != PURPOSE
    ):
        raise FH1ProductionVerticalFixtureV01Error("fixture envelope drifted")
    authority = payload.get("authority")
    if (
        type(authority) is not dict
        or set(authority) != set(_AUTHORITY)
        or any(type(authority[name]) is not bool for name in _AUTHORITY)
        or any(authority[name] is not False for name in _AUTHORITY)
    ):
        raise FH1ProductionVerticalFixtureV01Error("fixture authority drifted")
    counts = payload.get("counts")
    expected_counts = {
        "endpoint_adjudication_count": 7,
        "event_count": 7,
        "failure_category_counts": {
            "CANDIDATE_ONLY": 1,
            "COMPARATOR_ONLY": 1,
            "JOINT": 1,
            "NONE": 11,
        },
        "paired_attempt_count": 14,
        "parent_event_cluster_count": 2,
        "repeat_count": 2,
    }
    if type(counts) is not dict or set(counts) != set(expected_counts):
        raise FH1ProductionVerticalFixtureV01Error("fixture counts drifted")
    for name, expected in expected_counts.items():
        observed = counts[name]
        if type(expected) is int:
            if type(observed) is not int or observed != expected:
                raise FH1ProductionVerticalFixtureV01Error("fixture count value drifted")
        elif (
            type(observed) is not dict
            or set(observed) != set(expected)
            or any(type(observed[key]) is not int for key in expected)
            or observed != expected
        ):
            raise FH1ProductionVerticalFixtureV01Error("fixture failure counts drifted")
    interpretation = payload.get("interpretation")
    if interpretation != {
        "inference_parent_cluster_count": 2,
        "operating_characteristics_supported": False,
        "reason": "TWO_PARENT_CLUSTERS_SOFTWARE_INTEGRATION_ONLY",
        "scientific_inference_supported": False,
    } or (
        type(interpretation) is not dict
        or type(interpretation.get("inference_parent_cluster_count")) is not int
        or type(interpretation.get("operating_characteristics_supported")) is not bool
        or type(interpretation.get("scientific_inference_supported")) is not bool
        or type(interpretation.get("reason")) is not str
    ):
        raise FH1ProductionVerticalFixtureV01Error("fixture interpretation drifted")
    try:
        attachment_snapshots = artifact._attachment_snapshots
        bound_attachments = artifact._bound_attachments
        manifest = artifact._manifest
        evidence = artifact._evidence
        inference = artifact._inference
        prediction_records = artifact._prediction_records
    except AttributeError as exc:
        raise FH1ProductionVerticalFixtureV01Error("fixture attachment is absent") from exc
    if (
        type(manifest) is not FH1ScoreBridgeManifestV02
        or type(evidence) is not FH1ParentClusterBrierEvidenceV02
        or type(inference) is not FH1FiniteClusterInferenceCandidatesV01
        or type(prediction_records) is not tuple
        or len(prediction_records) != 14
        or any(type(record) is not SealedPairedPredictionRecordV02 for record in prediction_records)
        or type(attachment_snapshots) is not tuple
        or len(attachment_snapshots) != 4
        or type(bound_attachments) is not tuple
        or len(bound_attachments) != 4
    ):
        raise FH1ProductionVerticalFixtureV01Error("fixture attachment type or roster drifted")
    current_attachments = (manifest, evidence, inference, prediction_records)
    if any(
        observed is not expected
        for observed, expected in zip(bound_attachments, current_attachments, strict=True)
    ):
        raise FH1ProductionVerticalFixtureV01Error("fixture attachment identity drifted")
    if (
        any(
            type(digest) is not str
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
            for digest in attachment_snapshots[:2]
        )
        or type(attachment_snapshots[2]) is not bytes
        or type(attachment_snapshots[3]) is not tuple
        or len(attachment_snapshots[3]) != 14
        or any(type(raw) is not bytes for raw in attachment_snapshots[3])
    ):
        raise FH1ProductionVerticalFixtureV01Error("fixture attachment snapshot shape drifted")
    identities = payload.get("identities")
    if type(identities) is not dict:
        raise FH1ProductionVerticalFixtureV01Error("fixture identities are absent")
    if set(identities) != {
        "analysis_plan_record_sha256",
        "forecast_plan_sha256",
        "inference_artifact_sha256",
        "inference_compute_environment_record_sha256",
        "inference_source_record_sha256",
        "parent_cluster_brier_evidence_sha256",
        "score_bridge_manifest_sha256",
        "score_compute_environment_record_sha256",
        "sealed_prediction_record_sha256s",
    }:
        raise FH1ProductionVerticalFixtureV01Error("fixture identity keys drifted")
    for name, value in identities.items():
        if name == "sealed_prediction_record_sha256s":
            continue
        if (
            type(value) is not str
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value)
        ):
            raise FH1ProductionVerticalFixtureV01Error("fixture digest identity drifted")
    expected_attachment_identities = {
        "inference_artifact_sha256": _sha256(attachment_snapshots[2]),
        "parent_cluster_brier_evidence_sha256": attachment_snapshots[1],
        "score_bridge_manifest_sha256": attachment_snapshots[0],
        "sealed_prediction_record_sha256s": [_sha256(raw) for raw in attachment_snapshots[3]],
    }
    if any(identities.get(name) != value for name, value in expected_attachment_identities.items()):
        raise FH1ProductionVerticalFixtureV01Error("fixture attachment identity drifted")
    return payload


@dataclass(frozen=True, slots=True)
class _IssueContextSnapshot:
    context: IssueTimeRoadNetworkContextV01
    event_id: str
    parent_event_cluster_id: str
    issue_at: datetime


def _validated_inputs_unwrapped(
    inputs: FH1ProductionVerticalFixtureInputV01,
) -> tuple[tuple[str, ...], tuple[str, ...], dict[str, _IssueContextSnapshot]]:
    if type(inputs) is not FH1ProductionVerticalFixtureInputV01:
        raise TypeError("inputs must have exact FH1ProductionVerticalFixtureInputV01 type")
    if type(inputs.issue_time_contexts) is not tuple or len(inputs.issue_time_contexts) != 7:
        raise FH1ProductionVerticalFixtureV01Error("fixture requires exactly seven events")
    if any(type(item) is not IssueTimeRoadNetworkContextV01 for item in inputs.issue_time_contexts):
        raise TypeError("issue_time_contexts contain a non-exact context")
    snapshots: list[_IssueContextSnapshot] = []
    for item in inputs.issue_time_contexts:
        try:
            record_payload = json.loads(item.landmark_input.record.canonical_json_bytes())
            origin_payload = json.loads(item.origin.canonical_json_bytes())
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise FH1ProductionVerticalFixtureV01Error(
                "issue-time context canonical JSON is invalid"
            ) from exc
        event_id = record_payload["event_id"]
        parent_event_cluster_id = record_payload["parent_event_cluster_id"]
        recorded_issue_at = datetime.fromisoformat(
            record_payload["origin"]["issue_at"][:-1] + "+00:00"
        ).astimezone(UTC)
        if (
            record_payload["admitted"] is not True
            or type(event_id) is not str
            or type(parent_event_cluster_id) is not str
            or origin_payload["event_id"] != event_id
            or datetime.fromisoformat(origin_payload["issue_at"][:-1] + "+00:00").astimezone(UTC)
            != recorded_issue_at
        ):
            raise FH1ProductionVerticalFixtureV01Error(
                "issue-time context differs from landmark or event origin"
            )
        snapshots.append(
            _IssueContextSnapshot(
                context=item,
                event_id=event_id,
                parent_event_cluster_id=parent_event_cluster_id,
                issue_at=recorded_issue_at,
            )
        )
    events = tuple(sorted(item.event_id for item in snapshots))
    if len(set(events)) != 7:
        raise FH1ProductionVerticalFixtureV01Error("fixture event ids must be unique")
    contexts = {item.event_id: item for item in snapshots}
    cluster_counts: dict[str, int] = {}
    for item in snapshots:
        cluster_counts[item.parent_event_cluster_id] = (
            cluster_counts.get(item.parent_event_cluster_id, 0) + 1
        )
    if sorted(cluster_counts.values()) != [3, 4]:
        raise FH1ProductionVerticalFixtureV01Error("fixture requires unequal 3+4 cluster sizes")
    repeat_payload = json.loads(inputs.repeat_roster.canonical_json_bytes())
    repeat_ids = tuple(repeat_payload["repeat_ids"])
    if len(repeat_ids) != 2:
        raise FH1ProductionVerticalFixtureV01Error("fixture requires exactly two repeats")
    for name, raw in (
        ("location mapping", inputs.location_to_graph_origin_mapping_record_raw),
        ("score environment", inputs.score_compute_environment_record_raw),
        ("forecast plan source", inputs.forecast_plan_source_record_raw),
        ("analysis plan", inputs.analysis_plan_record_raw),
        ("inference source", inputs.inference_source_record_raw),
        ("inference environment", inputs.inference_compute_environment_record_raw),
    ):
        _exact_raw(raw, name=name)
    return events, repeat_ids, contexts


def _validated_inputs(
    inputs: FH1ProductionVerticalFixtureInputV01,
) -> tuple[tuple[str, ...], tuple[str, ...], dict[str, _IssueContextSnapshot]]:
    if type(inputs) is not FH1ProductionVerticalFixtureInputV01:
        raise TypeError("inputs must have exact FH1ProductionVerticalFixtureInputV01 type")
    try:
        return _validated_inputs_unwrapped(inputs)
    except FH1ProductionVerticalFixtureV01Error:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise FH1ProductionVerticalFixtureV01Error(
            "fixture issue-time inputs are malformed"
        ) from exc


def _validated_endpoint_plan_after_seal(
    endpoint_plan: tuple[FutureEndpointPlanRowV01, ...],
    *,
    event_ids: tuple[str, ...],
) -> dict[str, EndpointState]:
    if type(endpoint_plan) is not tuple or len(endpoint_plan) != 7:
        raise FH1ProductionVerticalFixtureV01Error("endpoint plan must exactly cover seven events")
    if any(type(row) is not FutureEndpointPlanRowV01 for row in endpoint_plan):
        raise TypeError("endpoint plan contains a non-exact row")
    if any(type(row.event_id) is not str for row in endpoint_plan):
        raise TypeError("endpoint plan event ids must be exact strings")
    if any(type(row.state) is not EndpointState for row in endpoint_plan):
        raise TypeError("endpoint plan states must have exact EndpointState type")
    if tuple(sorted(row.event_id for row in endpoint_plan)) != event_ids:
        raise FH1ProductionVerticalFixtureV01Error("endpoint plan does not exactly cover events")
    return {row.event_id: row.state for row in endpoint_plan}


def _endpoint_input_after_seal(
    context: IssueTimeRoadNetworkContextV01,
    *,
    state: EndpointState,
    issue_at: datetime,
    mapping_raw: bytes,
    compute_raw: bytes,
) -> EndpointValidationInputV02:
    """Adjudicate one future endpoint; caller invokes this only after batch sealing."""

    coverage = (TimeInterval(issue_at, issue_at + context.parameters.horizon),)
    vertex_ids = tuple(vertex.vertex_id for vertex in context.graph.vertices)
    if state is EndpointState.UNKNOWN:
        records: tuple[VertexFamilyEvidence, ...] = ()
    else:
        records = tuple(
            VertexFamilyEvidence(
                vertex_id=vertex_id,
                family_id=family.family_id,
                acquisition_chain_id=family.acquisition_chain_id,
                kind=family.kind,
                source_sha256=family.source_sha256,
                coverage_intervals=coverage,
                blocking_intervals=(
                    ()
                    if state is EndpointState.NO
                    else (
                        TimeInterval(
                            issue_at + timedelta(minutes=vertex_index),
                            issue_at + timedelta(minutes=vertex_index + 10),
                        ),
                    )
                ),
            )
            for vertex_index, vertex_id in enumerate(vertex_ids)
            for family in context.registry.families
        )
    evidence = build_spillback_evidence(
        context.graph,
        context.origin,
        context.registry,
        context.parameters,
        records,
    )
    assessment = evaluate_spillback_endpoint(
        context.graph,
        context.origin,
        context.registry,
        context.parameters,
        evidence,
    )
    if assessment.state is not state:
        raise FH1ProductionVerticalFixtureV01Error("endpoint fixture did not realize planned state")
    return EndpointValidationInputV02(
        landmark_input=context.landmark_input,
        assessment=assessment,
        graph=context.graph,
        origin=context.origin,
        registry=context.registry,
        parameters=context.parameters,
        evidence=evidence,
        location_to_graph_origin_mapping_record_raw=mapping_raw,
        compute_environment_record_raw=compute_raw,
    )


def build_fh1_production_vertical_fixture_v01(
    inputs: FH1ProductionVerticalFixtureInputV01,
    *,
    endpoint_plan: tuple[FutureEndpointPlanRowV01, ...],
) -> FH1ProductionVerticalFixtureV01:
    """Build the fixed smoke in strict issue-time -> seal -> endpoint order."""

    event_ids, repeat_ids, contexts = _validated_inputs(inputs)
    forecast_plan = build_issue_time_forecast_plan_v01(
        event_ids=event_ids,
        repeat_ids=repeat_ids,
        plan_source_record_raw=inputs.forecast_plan_source_record_raw,
    )

    issuance_inputs: list[PairedPredictionIssuanceInputV02] = []
    for cell in forecast_plan.cells:
        snapshot = contexts[cell.event_id]
        context = snapshot.context
        issue_at = snapshot.issue_at
        issuance_inputs.append(
            PairedPredictionIssuanceInputV02(
                landmark_input=context.landmark_input,
                repeat_id=cell.repeat_id,
                forecast_origin_at=issue_at,
                prediction_executed_at=issue_at + timedelta(seconds=1),
                caller_declared_sealed_at=issue_at + timedelta(seconds=2),
                execution_mode=PredictionExecutionModeV02.RETROSPECTIVE_AS_OF_RECONSTRUCTION,
                graph=context.graph,
                origin=context.origin,
                registry=context.registry,
                parameters=context.parameters,
                candidate_result=cell.candidate_result,
                comparator_result=cell.comparator_result,
            )
        )

    # This single batch call must return before any future endpoint is constructed.
    sealed_records = issue_sealed_paired_prediction_records_v02(
        inputs.landmark_validation,
        inputs.score_design,
        inputs.repeat_roster,
        tuple(issuance_inputs),
        prediction_execution_policy=inputs.prediction_execution_policy,
        compute_environment_record_raw=inputs.score_compute_environment_record_raw,
        location_to_graph_origin_mapping_record_raw=(
            inputs.location_to_graph_origin_mapping_record_raw
        ),
    )
    prediction_inputs = tuple(
        PairedPredictionValidationInputV02(
            landmark_input=item.landmark_input,
            repeat_id=item.repeat_id,
            forecast_origin_at=item.forecast_origin_at,
            prediction_executed_at=item.prediction_executed_at,
            caller_declared_sealed_at=item.caller_declared_sealed_at,
            execution_mode=item.execution_mode,
            graph=item.graph,
            origin=item.origin,
            registry=item.registry,
            parameters=item.parameters,
            candidate_result=item.candidate_result,
            comparator_result=item.comparator_result,
            compute_environment_record_raw=inputs.score_compute_environment_record_raw,
            sealed_record=sealed,
        )
        for item, sealed in zip(issuance_inputs, sealed_records, strict=True)
    )

    endpoint_by_event = _validated_endpoint_plan_after_seal(
        endpoint_plan,
        event_ids=event_ids,
    )
    endpoint_inputs = tuple(
        _endpoint_input_after_seal(
            contexts[event_id].context,
            state=endpoint_by_event[event_id],
            issue_at=contexts[event_id].issue_at,
            mapping_raw=inputs.location_to_graph_origin_mapping_record_raw,
            compute_raw=inputs.score_compute_environment_record_raw,
        )
        for event_id in event_ids
    )
    manifest = build_score_bridge_manifest_v02(
        inputs.landmark_validation,
        inputs.score_design,
        inputs.repeat_roster,
        endpoint_inputs,
        prediction_inputs,
        prediction_execution_policy=inputs.prediction_execution_policy,
        compute_environment_record_raw=inputs.score_compute_environment_record_raw,
        location_to_graph_origin_mapping_record_raw=(
            inputs.location_to_graph_origin_mapping_record_raw
        ),
    )
    evidence = materialize_parent_cluster_brier_v02(
        manifest,
        landmark_validation=inputs.landmark_validation,
        score_design=inputs.score_design,
        repeat_roster=inputs.repeat_roster,
        endpoint_inputs=endpoint_inputs,
        prediction_inputs=prediction_inputs,
        prediction_execution_policy=inputs.prediction_execution_policy,
        compute_environment_record_raw=inputs.score_compute_environment_record_raw,
        location_to_graph_origin_mapping_record_raw=(
            inputs.location_to_graph_origin_mapping_record_raw
        ),
    )
    inference = evaluate_fh1_parent_cluster_inference_candidates_v01(
        evidence,
        minimum_brier_reduction=0.05,
        alpha=0.025,
        minimum_parent_clusters=3,
        maximum_candidate_failure_rate=0.5,
        exact_rademacher_max_clusters=12,
        monte_carlo_draws=9999,
        monte_carlo_seed=419,
        analysis_plan_record_raw=inputs.analysis_plan_record_raw,
        inference_source_record_raw=inputs.inference_source_record_raw,
        inference_compute_environment_record_raw=(inputs.inference_compute_environment_record_raw),
    )

    inference_snapshot = inference.canonical_json_bytes()
    evidence_sha256, manifest_sha256 = _inference_attachment_digests(inference_snapshot)
    prediction_snapshots = tuple(record.canonical_json_bytes() for record in sealed_records)
    attachment_snapshots = (
        manifest_sha256,
        evidence_sha256,
        inference_snapshot,
        prediction_snapshots,
    )
    failure_counts = {category.value: 0 for category in ForecastFailureCategoryV01}
    for cell in forecast_plan.cells:
        failure_counts[cell.failure_category.value] += 1
    payload = {
        "authority": dict(_AUTHORITY),
        "counts": {
            "endpoint_adjudication_count": len(endpoint_inputs),
            "event_count": len(event_ids),
            "failure_category_counts": failure_counts,
            "paired_attempt_count": len(prediction_inputs),
            "parent_event_cluster_count": 2,
            "repeat_count": len(repeat_ids),
        },
        "identities": {
            "analysis_plan_record_sha256": _sha256(inputs.analysis_plan_record_raw),
            "forecast_plan_sha256": forecast_plan.plan_sha256,
            "inference_artifact_sha256": _sha256(inference_snapshot),
            "inference_compute_environment_record_sha256": _sha256(
                inputs.inference_compute_environment_record_raw
            ),
            "inference_source_record_sha256": _sha256(inputs.inference_source_record_raw),
            "parent_cluster_brier_evidence_sha256": evidence_sha256,
            "score_bridge_manifest_sha256": manifest_sha256,
            "score_compute_environment_record_sha256": _sha256(
                inputs.score_compute_environment_record_raw
            ),
            "sealed_prediction_record_sha256s": [_sha256(raw) for raw in prediction_snapshots],
        },
        "interpretation": {
            "inference_parent_cluster_count": 2,
            "operating_characteristics_supported": False,
            "reason": "TWO_PARENT_CLUSTERS_SOFTWARE_INTEGRATION_ONLY",
            "scientific_inference_supported": False,
        },
        "purpose": PURPOSE,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
    }
    raw = _canonical_bytes(payload)
    artifact = object.__new__(FH1ProductionVerticalFixtureV01)
    object.__setattr__(artifact, "_attachment_snapshots", attachment_snapshots)
    object.__setattr__(
        artifact,
        "_bound_attachments",
        (manifest, evidence, inference, sealed_records),
    )
    object.__setattr__(artifact, "_canonical_bytes", raw)
    object.__setattr__(artifact, "_digest", _sha256(raw))
    object.__setattr__(artifact, "_evidence", evidence)
    object.__setattr__(artifact, "_inference", inference)
    object.__setattr__(artifact, "_manifest", manifest)
    object.__setattr__(artifact, "_prediction_records", sealed_records)
    object.__setattr__(artifact, "_provenance", _PROVENANCE)
    _validated_fixture_payload(artifact)
    return artifact


def validate_fh1_production_vertical_fixture_v01(
    artifact: FH1ProductionVerticalFixtureV01,
    *,
    inputs: FH1ProductionVerticalFixtureInputV01,
    endpoint_plan: tuple[FutureEndpointPlanRowV01, ...],
) -> bool:
    """Replay the complete public path and compare the exact top-level identity."""

    _validated_fixture_payload(artifact)
    fresh_prediction_snapshots = tuple(
        record.canonical_json_bytes() for record in artifact._prediction_records
    )
    if fresh_prediction_snapshots != artifact._attachment_snapshots[3]:
        raise FH1ProductionVerticalFixtureV01Error(
            "sealed prediction bytes differ from their call-local snapshots"
        )
    validate_fh1_parent_cluster_inference_candidates_v01(
        artifact._inference,
        evidence=artifact._evidence,
        minimum_brier_reduction=0.05,
        alpha=0.025,
        minimum_parent_clusters=3,
        maximum_candidate_failure_rate=0.5,
        exact_rademacher_max_clusters=12,
        monte_carlo_draws=9999,
        monte_carlo_seed=419,
        analysis_plan_record_raw=inputs.analysis_plan_record_raw,
        inference_source_record_raw=inputs.inference_source_record_raw,
        inference_compute_environment_record_raw=(inputs.inference_compute_environment_record_raw),
    )
    inference_snapshot = artifact._inference.canonical_json_bytes()
    inference_evidence_sha256, inference_manifest_sha256 = _inference_attachment_digests(
        inference_snapshot
    )
    if (
        inference_evidence_sha256 != artifact._attachment_snapshots[1]
        or inference_manifest_sha256 != artifact._attachment_snapshots[0]
    ):
        raise FH1ProductionVerticalFixtureV01Error(
            "validated inference score lineage differs from the stored identities"
        )
    fresh_attachment_snapshots = (
        _sha256(artifact._manifest.canonical_json_bytes()),
        artifact._attachment_snapshots[1],
        inference_snapshot,
        fresh_prediction_snapshots,
    )
    if fresh_attachment_snapshots != artifact._attachment_snapshots:
        raise FH1ProductionVerticalFixtureV01Error(
            "fixture attachment bytes differ from their call-local snapshots"
        )
    regenerated = build_fh1_production_vertical_fixture_v01(
        inputs,
        endpoint_plan=endpoint_plan,
    )
    if artifact._canonical_bytes != regenerated._canonical_bytes:
        raise FH1ProductionVerticalFixtureV01Error(
            "fixture differs from complete deterministic replay"
        )
    if artifact._digest != regenerated._digest:
        raise FH1ProductionVerticalFixtureV01Error("fixture digest differs from replay")
    if artifact._attachment_snapshots != regenerated._attachment_snapshots:
        raise FH1ProductionVerticalFixtureV01Error("fixture attachment differs from replay")
    return True


__all__ = [
    "FH1ProductionVerticalFixtureInputV01",
    "FH1ProductionVerticalFixtureV01",
    "FH1ProductionVerticalFixtureV01Error",
    "FutureEndpointPlanRowV01",
    "IssueTimeRoadNetworkContextV01",
    "PURPOSE",
    "SCHEMA_VERSION",
    "STATUS",
    "build_fh1_production_vertical_fixture_v01",
    "validate_fh1_production_vertical_fixture_v01",
]
