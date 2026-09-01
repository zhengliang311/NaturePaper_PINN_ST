from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

import pytest

import cascade_pinn.evaluation.fh1_score_bridge_v02 as score_bridge_v02
from cascade_pinn.evaluation.fh1_event_ascertainment import EventScreeningDecision
from cascade_pinn.evaluation.fh1_landmark_risk_set import (
    ImmutableIssueTimeRecord,
    IssueTimeCascadeState,
    ProspectiveRulesState,
)
from cascade_pinn.evaluation.fh1_landmark_risk_set_v02 import (
    build_issue_time_snapshot_selection_receipt_v02,
    build_landmark_manifest_v02,
    compose_landmark_record_v02,
    issue_screening_eligibility_assessment_v02,
)
from cascade_pinn.evaluation.fh1_score_bridge import (
    FH1ScoreDesign,
    ProbabilityResult,
    build_fh1_score_design,
    build_frozen_algorithmic_repeat_roster,
    canonical_probability_binary64_hex,
    issue_valid_probability,
    record_failed_probability,
)
from cascade_pinn.evaluation.fh1_score_bridge_v02 import (
    EndpointValidationInputV02,
    FH1ScoreBridgeV02Error,
    LandmarkRecordValidationInputV02,
    LandmarkValidationInputV02,
    LocationToGraphOriginMappingInputV02,
    PairedPredictionIssuanceInputV02,
    PairedPredictionValidationInputV02,
    PredictionExecutionModeV02,
    PredictionExecutionPolicyV02,
    build_location_to_graph_origin_mapping_record_raw_v02,
    build_prediction_execution_policy_v02,
    build_score_bridge_manifest_v02,
    issue_sealed_paired_prediction_record_v02,
    issue_sealed_paired_prediction_records_v02,
    materialize_parent_cluster_brier_v02,
    validate_parent_cluster_brier_v02,
    validate_score_bridge_manifest_v02,
)
from cascade_pinn.evaluation.spillback_endpoint import (
    CandidateEndpointPolicy,
    EndpointState,
    EvidenceFamily,
    MovementSpillbackGraph,
    MovementVertex,
    TimeInterval,
    UpstreamInfluenceArc,
    VertexFamilyEvidence,
    build_endpoint_parameters,
    build_evidence_family_registry,
    build_movement_spillback_graph,
    build_spillback_evidence,
    evaluate_spillback_endpoint,
    issue_event_origin,
)
from tests.evaluation.test_fh1_landmark_risk_set_v02 import (
    _EligibleContext,
    _event,
    _issue_assessment,
    _policy,
    _prospective_assessment,
    _source_records,
)
from tests.evaluation.test_fh1_origin_landmark_bridge import (
    EVENT_AT,
    MAP_A,
    _foundation,
    _origin,
    _Revision,
    _tau,
)

COMPUTE_ENVIRONMENT_RAW = b'{"accelerator":"none","machine_id":"cpu-fixture","runtime":"test"}\n'
FAMILIES = (
    EvidenceFamily("family-spatial", "chain-camera", "SPATIAL", "1" * 64),
    EvidenceFamily("family-loop", "chain-loop", "LOOP_SENSOR", "2" * 64),
)


def _sha(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _payload(artifact: object) -> dict[str, object]:
    return json.loads(artifact.canonical_json_bytes())  # type: ignore[attr-defined, no-any-return]


def _canonical(value: object) -> bytes:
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


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(UTC)


def _result(value: float | None, label: str):
    if value is None:
        return record_failed_probability(failure_receipt_sha256=_sha(f"failed:{label}"))
    return issue_valid_probability(
        probability_binary64_hex=canonical_probability_binary64_hex(value),
        prediction_receipt_sha256=_sha(f"valid:{label}"),
    )


def _minimal_context() -> _EligibleContext:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=1),
                    location_id="directed-link-origin",
                    map_sha=MAP_A,
                ),
            )
        }
    )
    origin_bridge = _origin(foundation, tau0=_tau(120))
    event = _event(foundation)
    eligibility = issue_screening_eligibility_assessment_v02(
        origin_bridge,
        event_id="event-1",
    )
    universe = _source_records(foundation)
    selection = build_issue_time_snapshot_selection_receipt_v02(
        event,
        eligibility,
        foundation.index,
        universe,
    )
    return _EligibleContext(
        foundation,
        origin_bridge,
        event,
        eligibility,
        universe,
        selection,
        _policy(),
    )


@dataclass(frozen=True)
class _OneEventFixture:
    landmark_validation: LandmarkValidationInputV02
    landmark_input: LandmarkRecordValidationInputV02
    endpoint: EndpointValidationInputV02
    predictions: tuple[PairedPredictionValidationInputV02, ...]
    repeat_roster: object
    score_design: object
    prediction_execution_policy: PredictionExecutionPolicyV02
    mapping_raw: bytes
    manifest: object


def _endpoint_components(
    landmark_input: LandmarkRecordValidationInputV02,
    state: EndpointState,
):
    eligibility = _payload(landmark_input.screening_eligibility_assessment)
    issue_at = landmark_input.record.issue_at
    assert issue_at is not None
    t0_at = _parse_time(str(eligibility["t0_at"]))
    graph = build_movement_spillback_graph(
        (
            MovementVertex("a", "MOVEMENT", "movement-a", "boundary-a"),
            MovementVertex("b", "MOVEMENT", "movement-b", "boundary-b"),
        ),
        (UpstreamInfluenceArc("a", "b"),),
    )
    mapping_observed_at = t0_at - timedelta(seconds=30)
    mapping_received_at = t0_at - timedelta(seconds=20)
    mapping_available_at = t0_at - timedelta(seconds=10)
    origin = issue_event_origin(
        graph,
        event_id=landmark_input.record.event_id,
        location_id=str(eligibility["origin_frozen_location_reference_id"]),
        origin_vertex_ids=("a",),
        evidence_cutoff_at=mapping_observed_at,
        received_at=mapping_received_at,
        available_at=t0_at,
        issue_at=issue_at,
    )
    registry = build_evidence_family_registry(FAMILIES)
    parameters = build_endpoint_parameters(
        k=2,
        minimum_duration=timedelta(minutes=5),
        horizon=timedelta(minutes=20),
        policy=CandidateEndpointPolicy("endpoint-policy"),
        max_search_states=10_000,
    )
    coverage = (TimeInterval(issue_at, issue_at + timedelta(minutes=20)),)
    blocking = {
        "a": (TimeInterval(issue_at, issue_at + timedelta(minutes=10)),),
        "b": (
            TimeInterval(
                issue_at + timedelta(minutes=1),
                issue_at + timedelta(minutes=11),
            ),
        ),
    }
    if state is EndpointState.UNKNOWN:
        records = ()
    else:
        records = tuple(
            VertexFamilyEvidence(
                vertex_id=vertex_id,
                family_id=family.family_id,
                acquisition_chain_id=family.acquisition_chain_id,
                kind=family.kind,
                source_sha256=family.source_sha256,
                coverage_intervals=coverage,
                blocking_intervals=(blocking[vertex_id] if state is EndpointState.YES else ()),
            )
            for vertex_id in ("a", "b")
            for family in FAMILIES
        )
    evidence = build_spillback_evidence(graph, origin, registry, parameters, records)
    assessment = evaluate_spillback_endpoint(
        graph,
        origin,
        registry,
        parameters,
        evidence,
    )
    assert assessment.state is state
    mapping_input = LocationToGraphOriginMappingInputV02(
        landmark_input=landmark_input,
        graph=graph,
        origin=origin,
        mapping_source_sha256=_sha("mapping-source"),
        mapping_observed_at=mapping_observed_at,
        mapping_received_at=mapping_received_at,
        mapping_available_at=mapping_available_at,
    )
    return graph, origin, registry, parameters, evidence, assessment, mapping_input


def _one_event_fixture(
    state: EndpointState = EndpointState.YES,
    *,
    values: tuple[tuple[float | None, float | None], ...] = (
        (None, 0.2),
        (0.8, None),
        (None, None),
    ),
) -> _OneEventFixture:
    context = _minimal_context()
    issue = _issue_assessment(context, IssueTimeCascadeState.ABSENT)
    prospective = _prospective_assessment(context, ProspectiveRulesState.PASS)
    record = compose_landmark_record_v02(
        context.event,
        context.origin_bridge,
        context.policy,
        screening_eligibility_assessment=context.eligibility,
        snapshot_selection_receipt=context.selection,
        issue_time_cascade_assessment=issue,
        prospective_rules_assessment=prospective,
    )
    landmark_input = LandmarkRecordValidationInputV02(
        record=record,
        screened_event=context.event,
        screening_eligibility_assessment=context.eligibility,
        snapshot_selection_receipt=context.selection,
        event_source_index=context.foundation.index,
        record_universe=context.universe,
        issue_time_cascade_assessment=issue,
        prospective_rules_assessment=prospective,
    )
    landmark_manifest = build_landmark_manifest_v02(
        context.foundation.source_bridge.screened_event_manifest,
        context.origin_bridge,
        context.policy,
        (record,),
    )
    landmark_validation = LandmarkValidationInputV02(
        manifest=landmark_manifest,
        screened_event_manifest=context.foundation.source_bridge.screened_event_manifest,
        origin_bridge=context.origin_bridge,
        policy=context.policy,
        record_inputs=(landmark_input,),
    )
    graph, origin, registry, parameters, evidence, assessment, mapping_input = _endpoint_components(
        landmark_input, state
    )
    mapping_raw = build_location_to_graph_origin_mapping_record_raw_v02((mapping_input,))
    endpoint = EndpointValidationInputV02(
        landmark_input=landmark_input,
        assessment=assessment,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        evidence=evidence,
        location_to_graph_origin_mapping_record_raw=mapping_raw,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
    )
    repeat_ids = tuple(f"repeat-{index + 1}" for index in range(len(values)))
    repeat_roster = build_frozen_algorithmic_repeat_roster(
        roster_id="repeat-roster-v02",
        roster_source_sha256=_sha("repeat-roster-v02"),
        repeat_ids=repeat_ids,
    )
    eligibility = _payload(context.eligibility)
    score_design = build_fh1_score_design(
        design_id="score-design-v02",
        design_source_sha256=_sha("score-design-v02"),
        method_pair_id="candidate-vs-comparator",
        candidate_method_id="candidate",
        comparator_method_id="comparator",
        repeat_roster=repeat_roster,
        screened_event_manifest=landmark_validation.screened_event_manifest,
        landmark_policy=landmark_validation.policy,
        parent_cluster_city_mapping=(
            (record.parent_event_cluster_id, str(eligibility["origin_city_id"])),
        ),
    )
    prediction_execution_policy = build_prediction_execution_policy_v02(
        policy_id="retrospective-as-of-v02",
        policy_source_sha256=_sha("retrospective-as-of-v02"),
        execution_mode=PredictionExecutionModeV02.RETROSPECTIVE_AS_OF_RECONSTRUCTION,
        max_execution_latency_us=None,
        max_seal_latency_us=None,
    )
    result_pairs = tuple(
        (
            _result(pair[0], f"candidate:{repeat_id}"),
            _result(pair[1], f"comparator:{repeat_id}"),
        )
        for repeat_id, pair in zip(repeat_ids, values, strict=True)
    )
    issuance_inputs = tuple(
        PairedPredictionIssuanceInputV02(
            landmark_input=landmark_input,
            repeat_id=repeat_id,
            forecast_origin_at=record.issue_at,
            prediction_executed_at=record.issue_at + timedelta(seconds=1),
            caller_declared_sealed_at=record.issue_at + timedelta(seconds=2),
            execution_mode=(PredictionExecutionModeV02.RETROSPECTIVE_AS_OF_RECONSTRUCTION),
            graph=graph,
            origin=origin,
            registry=registry,
            parameters=parameters,
            candidate_result=result_pair[0],
            comparator_result=result_pair[1],
        )
        for repeat_id, result_pair in zip(repeat_ids, result_pairs, strict=True)
    )
    sealed_records = issue_sealed_paired_prediction_records_v02(
        landmark_validation,
        score_design,
        repeat_roster,
        issuance_inputs,
        prediction_execution_policy=prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=mapping_raw,
    )
    predictions = tuple(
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
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            sealed_record=sealed_record,
        )
        for item, sealed_record in zip(issuance_inputs, sealed_records, strict=True)
    )
    manifest = build_score_bridge_manifest_v02(
        landmark_validation,
        score_design,
        repeat_roster,
        (endpoint,),
        predictions,
        prediction_execution_policy=prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=mapping_raw,
    )
    return _OneEventFixture(
        landmark_validation,
        landmark_input,
        endpoint,
        predictions,
        repeat_roster,
        score_design,
        prediction_execution_policy,
        mapping_raw,
        manifest,
    )


@pytest.fixture(scope="module")
def one_event_fixture() -> _OneEventFixture:
    return _one_event_fixture()


def test_v02_happy_path_replays_mapping_environment_and_parent_cluster_brier(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    assert validate_score_bridge_manifest_v02(
        fixture.manifest,
        landmark_validation=fixture.landmark_validation,
        score_design=fixture.score_design,
        repeat_roster=fixture.repeat_roster,
        endpoint_inputs=(fixture.endpoint,),
        prediction_inputs=fixture.predictions,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    manifest_payload = _payload(fixture.manifest)
    assert manifest_payload["counts"]["repeat_count"] == 3  # type: ignore[index]
    assert (
        manifest_payload["prediction_execution_policy"]["policy"][  # type: ignore[index]
            "execution_mode"
        ]
        == PredictionExecutionModeV02.RETROSPECTIVE_AS_OF_RECONSTRUCTION.value
    )
    assert (
        manifest_payload["prediction_execution_policy"]["policy"][  # type: ignore[index]
            "max_execution_latency_us"
        ]
        is None
    )
    assert manifest_payload["endpoint_rows"][0][  # type: ignore[index]
        "compute_environment_record_sha256"
    ] == _sha256_bytes(COMPUTE_ENVIRONMENT_RAW)
    evidence = materialize_parent_cluster_brier_v02(
        fixture.manifest,
        landmark_validation=fixture.landmark_validation,
        score_design=fixture.score_design,
        repeat_roster=fixture.repeat_roster,
        endpoint_inputs=(fixture.endpoint,),
        prediction_inputs=fixture.predictions,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert validate_parent_cluster_brier_v02(
        evidence,
        manifest=fixture.manifest,
        landmark_validation=fixture.landmark_validation,
        score_design=fixture.score_design,
        repeat_roster=fixture.repeat_roster,
        endpoint_inputs=(fixture.endpoint,),
        prediction_inputs=fixture.predictions,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    row = evidence.cluster_rows[0]
    assert row["event_count"] == 1
    assert row["paired_attempt_count"] == 3
    assert row["candidate_failure_count"] == 2
    assert row["candidate_only_failure_count"] == 1
    assert row["comparator_failure_count"] == 2
    assert row["comparator_only_failure_count"] == 1
    assert row["joint_failure_count"] == 1
    assert float.fromhex(row["candidate_brier_binary64_hex"]) == pytest.approx(0.68)
    assert float.fromhex(row["comparator_brier_binary64_hex"]) == pytest.approx(0.88)
    assert set(evidence.authority_flags.values()) == {False}


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def test_unknown_is_retained_for_audit_and_blocks_complete_case_brier() -> None:
    fixture = _one_event_fixture(EndpointState.UNKNOWN)
    payload = _payload(fixture.manifest)
    assert payload["counts"]["endpoint_state_counts"]["UNKNOWN"] == 1  # type: ignore[index]
    with pytest.raises(FH1ScoreBridgeV02Error, match="UNKNOWN"):
        materialize_parent_cluster_brier_v02(
            fixture.manifest,
            landmark_validation=fixture.landmark_validation,
            score_design=fixture.score_design,
            repeat_roster=fixture.repeat_roster,
            endpoint_inputs=(fixture.endpoint,),
            prediction_inputs=fixture.predictions,
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )


def _rebuild_manifest(
    fixture: _OneEventFixture,
    *,
    endpoint: EndpointValidationInputV02 | None = None,
    endpoints: tuple[EndpointValidationInputV02, ...] | None = None,
    predictions: tuple[PairedPredictionValidationInputV02, ...] | None = None,
    compute_environment_raw: bytes = COMPUTE_ENVIRONMENT_RAW,
    mapping_raw: bytes | None = None,
    prediction_execution_policy: PredictionExecutionPolicyV02 | None = None,
):
    selected_endpoints = (
        endpoints
        if endpoints is not None
        else (fixture.endpoint if endpoint is None else endpoint,)
    )
    return build_score_bridge_manifest_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        selected_endpoints,
        fixture.predictions if predictions is None else predictions,
        prediction_execution_policy=(
            fixture.prediction_execution_policy
            if prediction_execution_policy is None
            else prediction_execution_policy
        ),
        compute_environment_record_raw=compute_environment_raw,
        location_to_graph_origin_mapping_record_raw=(
            fixture.mapping_raw if mapping_raw is None else mapping_raw
        ),
    )


def _issuance_input(
    prediction: PairedPredictionValidationInputV02,
    *,
    caller_declared_sealed_at: datetime | None = None,
) -> PairedPredictionIssuanceInputV02:
    return PairedPredictionIssuanceInputV02(
        landmark_input=prediction.landmark_input,
        repeat_id=prediction.repeat_id,
        forecast_origin_at=prediction.forecast_origin_at,
        prediction_executed_at=prediction.prediction_executed_at,
        caller_declared_sealed_at=(
            prediction.caller_declared_sealed_at
            if caller_declared_sealed_at is None
            else caller_declared_sealed_at
        ),
        execution_mode=prediction.execution_mode,
        graph=prediction.graph,
        origin=prediction.origin,
        registry=prediction.registry,
        parameters=prediction.parameters,
        candidate_result=prediction.candidate_result,
        comparator_result=prediction.comparator_result,
    )


def _tampered_seal(seal: object, mutate) -> object:
    cloned = object.__new__(type(seal))
    for slot in (
        "_candidate_result",
        "_canonical_bytes",
        "_comparator_result",
        "_prediction_execution_policy",
        "_provenance",
        "_record_sha256",
    ):
        object.__setattr__(cloned, slot, getattr(seal, slot))
    payload = json.loads(seal.canonical_json_bytes())  # type: ignore[attr-defined]
    mutate(payload)
    raw = _canonical(payload)
    object.__setattr__(cloned, "_canonical_bytes", raw)
    object.__setattr__(cloned, "_record_sha256", _sha256_bytes(raw))
    return cloned


def test_seal_rejects_arm_swap_and_cross_repeat_substitution(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    first, second, third = fixture.predictions
    swapped_inputs = (
        replace(
            first,
            candidate_result=first.comparator_result,
            comparator_result=first.candidate_result,
        ),
        second,
        third,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="sealed paired prediction differs"):
        _rebuild_manifest(fixture, predictions=swapped_inputs)
    cross_repeat = (
        replace(first, sealed_record=second.sealed_record),
        second,
        third,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="sealed paired prediction differs"):
        _rebuild_manifest(fixture, predictions=cross_repeat)
    different_seal_clock = (
        replace(
            first,
            caller_declared_sealed_at=(first.caller_declared_sealed_at + timedelta(seconds=1)),
        ),
        second,
        third,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="sealed paired prediction differs"):
        _rebuild_manifest(fixture, predictions=different_seal_clock)


def test_pre_issue_execution_or_seal_is_structurally_rejected(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    prediction = fixture.predictions[0]
    with pytest.raises(FH1ScoreBridgeV02Error, match="issue <= executed"):
        issue_sealed_paired_prediction_record_v02(
            fixture.landmark_validation,
            prediction.landmark_input,
            prediction.graph,
            prediction.origin,
            prediction.registry,
            prediction.parameters,
            fixture.score_design,
            fixture.repeat_roster,
            prediction_execution_policy=fixture.prediction_execution_policy,
            repeat_id=prediction.repeat_id,
            forecast_origin_at=prediction.forecast_origin_at,
            prediction_executed_at=(prediction.forecast_origin_at - timedelta(microseconds=1)),
            caller_declared_sealed_at=(prediction.forecast_origin_at - timedelta(microseconds=1)),
            execution_mode=prediction.execution_mode,
            candidate_result=prediction.candidate_result,
            comparator_result=prediction.comparator_result,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )


def test_batch_preflight_rejects_duplicate_cell_and_reused_receipt(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    first = _issuance_input(fixture.predictions[0])
    with pytest.raises(FH1ScoreBridgeV02Error, match="duplicate event-repeat"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (first, first),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    second = _issuance_input(fixture.predictions[1])
    reused = replace(second, candidate_result=first.candidate_result)
    with pytest.raises(FH1ScoreBridgeV02Error, match="receipt is reused"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (first, reused),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )


def test_batch_duplicate_key_rejects_before_any_dependency_or_probability_callback(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    first = _issuance_input(fixture.predictions[0])
    clones = {
        field: _clone_slotted_factory_artifact(getattr(first, field))
        for field in ("graph", "origin", "registry", "parameters")
    }
    object.__setattr__(clones["graph"], "_canonical_bytes", b"x" * (2 * 1024 * 1024))
    second = replace(first, **clones)
    watched = {
        id(getattr(value, field))
        for value in (first, second)
        for field in ("graph", "origin", "registry", "parameters")
    }
    dependency_calls = 0
    probability_calls = 0

    for artifact_type in {
        type(first.graph),
        type(first.origin),
        type(first.registry),
        type(first.parameters),
    }:
        original_getter = artifact_type.canonical_json_bytes

        def counted_dependency_getter(artifact, _original=original_getter):
            nonlocal dependency_calls
            if id(artifact) in watched:
                dependency_calls += 1
            return _original(artifact)

        monkeypatch.setattr(
            artifact_type,
            "canonical_json_bytes",
            counted_dependency_getter,
        )
    original_probability_getter = ProbabilityResult.canonical_json_bytes

    def counted_probability_getter(result):
        nonlocal probability_calls
        probability_calls += 1
        return original_probability_getter(result)

    monkeypatch.setattr(
        ProbabilityResult,
        "canonical_json_bytes",
        counted_probability_getter,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="duplicate event-repeat"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (first, second),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    assert dependency_calls == 0
    assert probability_calls == 0


def test_batch_outside_master_rejects_before_dependency_or_probability_callbacks(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    source = _issuance_input(fixture.predictions[0])
    inputs = []
    watched: set[int] = set()
    for _ in range(2):
        landmark_clone = replace(source.landmark_input)
        clones = {
            field: _clone_slotted_factory_artifact(getattr(source, field))
            for field in ("graph", "origin", "registry", "parameters")
        }
        object.__setattr__(clones["graph"], "_canonical_bytes", b"x" * (2 * 1024 * 1024))
        watched.update(id(value) for value in clones.values())
        inputs.append(replace(source, landmark_input=landmark_clone, **clones))
    dependency_calls = 0
    probability_calls = 0
    master_calls = 0
    original_master = score_bridge_v02._validated_master
    original_public_payload = score_bridge_v02._public_payload
    original_probability_getter = ProbabilityResult.canonical_json_bytes

    def counted_master(value):
        nonlocal master_calls
        master_calls += 1
        return original_master(value)

    def counted_public_payload(artifact, *, exact_type, name):
        nonlocal dependency_calls
        if id(artifact) in watched:
            dependency_calls += 1
        return original_public_payload(artifact, exact_type=exact_type, name=name)

    def counted_probability_getter(result):
        nonlocal probability_calls
        probability_calls += 1
        return original_probability_getter(result)

    monkeypatch.setattr(score_bridge_v02, "_validated_master", counted_master)
    monkeypatch.setattr(score_bridge_v02, "_public_payload", counted_public_payload)
    monkeypatch.setattr(
        ProbabilityResult,
        "canonical_json_bytes",
        counted_probability_getter,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="outside the exact master"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            tuple(inputs),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    assert master_calls == 1
    assert dependency_calls == 0
    assert probability_calls == 0


def test_batch_master_replay_input_mutation_is_rejected_by_entrance_snapshot(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    issuance_input = _issuance_input(fixture.predictions[0])
    original_landmark = issuance_input.landmark_input
    landmark_clone = replace(original_landmark)
    original_master = score_bridge_v02._validated_master

    def mutate_input(value):
        master = original_master(value)
        object.__setattr__(issuance_input, "landmark_input", landmark_clone)
        return master

    monkeypatch.setattr(score_bridge_v02, "_validated_master", mutate_input)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="input field identity drifted"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (issuance_input,),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(issuance_input, "landmark_input", original_landmark)


def test_batch_master_replay_dependency_mutation_is_rejected_by_entrance_snapshot(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    issuance_input = _issuance_input(fixture.predictions[0])
    graph = issuance_input.graph
    original_raw = graph._canonical_bytes
    original_digest = graph._graph_sha256
    original_master = score_bridge_v02._validated_master

    def mutate_dependency(value):
        master = original_master(value)
        object.__setattr__(graph, "_canonical_bytes", b"{}\n")
        object.__setattr__(graph, "_graph_sha256", _sha("master-mutated-graph"))
        return master

    monkeypatch.setattr(score_bridge_v02, "_validated_master", mutate_dependency)
    try:
        with pytest.raises(
            ValueError,
            match="digest|drifted after official validation|batch entrance",
        ):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (issuance_input,),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(graph, "_canonical_bytes", original_raw)
        object.__setattr__(graph, "_graph_sha256", original_digest)


@pytest.mark.parametrize(
    ("target_name", "digest_slot"),
    (
        ("candidate", "_result_sha256"),
        ("score_design", "_design_sha256"),
        ("repeat_roster", "_roster_sha256"),
        ("prediction_execution_policy", "_policy_sha256"),
    ),
)
def test_batch_master_callback_cannot_rebase_later_caller_artifacts(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
    target_name: str,
    digest_slot: str,
) -> None:
    fixture = one_event_fixture
    issuance_inputs = tuple(_issuance_input(value) for value in fixture.predictions)
    targets = {
        "candidate": issuance_inputs[0].candidate_result,
        "score_design": fixture.score_design,
        "repeat_roster": fixture.repeat_roster,
        "prediction_execution_policy": fixture.prediction_execution_policy,
    }
    target = targets[target_name]
    original_raw = target._canonical_bytes
    original_digest = object.__getattribute__(target, digest_slot)
    original_master = score_bridge_v02._validated_master
    drifted_raw = b"{}\n"

    def mutate_after_master(value):
        master = original_master(value)
        object.__setattr__(target, "_canonical_bytes", drifted_raw)
        object.__setattr__(target, digest_slot, _sha256_bytes(drifted_raw))
        return master

    monkeypatch.setattr(score_bridge_v02, "_validated_master", mutate_after_master)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="batch entrance"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                issuance_inputs,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(target, "_canonical_bytes", original_raw)
        object.__setattr__(target, digest_slot, original_digest)


def test_batch_policy_callback_cannot_mutate_validated_master(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    record = fixture.landmark_validation.record_inputs[0].record
    original_raw = record._canonical_bytes
    original_digest = record._record_sha256
    original_policy_validator = score_bridge_v02._validated_prediction_execution_policy_v02
    drifted_raw = b"{}\n"

    def mutate_master_from_policy(policy):
        payload = original_policy_validator(policy)
        object.__setattr__(record, "_canonical_bytes", drifted_raw)
        object.__setattr__(record, "_record_sha256", _sha256_bytes(drifted_raw))
        return payload

    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_prediction_execution_policy_v02",
        mutate_master_from_policy,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="batch entrance"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                tuple(_issuance_input(value) for value in fixture.predictions),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(record, "_canonical_bytes", original_raw)
        object.__setattr__(record, "_record_sha256", original_digest)


def test_batch_policy_official_validator_runs_once_and_node_cap_precedes_callbacks(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    original_policy_validator = score_bridge_v02._validated_prediction_execution_policy_v02
    policy_calls = 0

    def counted_policy(policy):
        nonlocal policy_calls
        policy_calls += 1
        return original_policy_validator(policy)

    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_prediction_execution_policy_v02",
        counted_policy,
    )
    issue_sealed_paired_prediction_records_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        tuple(_issuance_input(value) for value in fixture.predictions),
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert policy_calls == 1

    monkeypatch.setattr(score_bridge_v02, "MAX_BATCH_ENTRANCE_LEDGER_NODES", 1)
    master_called = False

    def forbidden_master(_value):
        nonlocal master_called
        master_called = True
        raise AssertionError("node-cap rejection must precede master callbacks")

    monkeypatch.setattr(score_bridge_v02, "_validated_master", forbidden_master)
    with pytest.raises(FH1ScoreBridgeV02Error, match="node cap"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            tuple(_issuance_input(value) for value in fixture.predictions),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    assert master_called is False


def test_batch_visit_budget_counts_repeated_identity_before_official_callbacks(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    repeated = _issuance_input(fixture.predictions[0])
    issuance_inputs = (repeated,) * 100
    monkeypatch.setattr(score_bridge_v02, "MAX_BATCH_ENTRANCE_LEDGER_VISITS", 80)
    master_called = False

    def forbidden_master(_value):
        nonlocal master_called
        master_called = True
        raise AssertionError("visit-budget rejection must precede master callbacks")

    monkeypatch.setattr(score_bridge_v02, "_validated_master", forbidden_master)
    with pytest.raises(FH1ScoreBridgeV02Error, match="software visit budget"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            issuance_inputs,
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    assert master_called is False


def test_batch_ledger_declared_visit_budget_dominates_legal_structural_caps() -> None:
    required = (
        score_bridge_v02.MAX_BATCH_ENTRANCE_LEDGER_EDGES
        + 10 * score_bridge_v02.MAX_LANDMARK_EVENTS
        + 7 * score_bridge_v02.MAX_PREDICTION_CELLS
        + 1024
    )
    assert score_bridge_v02.MAX_BATCH_ENTRANCE_LEDGER_VISITS >= required
    assert score_bridge_v02.MAX_BATCH_ENTRANCE_LEDGER_EDGES >= (
        score_bridge_v02.MAX_BATCH_ENTRANCE_LEDGER_NODES
        + score_bridge_v02.MAX_LANDMARK_EVENTS
        + score_bridge_v02.MAX_PREDICTION_CELLS
    )
    assert score_bridge_v02.MAX_ORIGIN_SOURCE_VERSIONS == 100_000
    assert score_bridge_v02.MAX_ORIGIN_SOURCE_VERSIONS > score_bridge_v02.MAX_LANDMARK_EVENTS
    assert score_bridge_v02.MAX_ORIGIN_LOGICAL_EVENTS == score_bridge_v02.MAX_LANDMARK_EVENTS
    assert score_bridge_v02.MAX_ISSUE_TIME_UNIVERSE_RECORDS == 100_000


def test_batch_ledger_edge_budget_counts_repeated_references_and_caches_tuple(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repeated = (object(),) * 5
    monkeypatch.setattr(score_bridge_v02, "MAX_BATCH_ENTRANCE_LEDGER_EDGES", 4)
    with pytest.raises(FH1ScoreBridgeV02Error, match="software edge budget"):
        score_bridge_v02._BatchEntranceLedger().claim_tuple(
            repeated,
            maximum=5,
            name="repeated-reference roster",
        )

    monkeypatch.setattr(score_bridge_v02, "MAX_BATCH_ENTRANCE_LEDGER_EDGES", 5)
    ledger = score_bridge_v02._BatchEntranceLedger()
    assert ledger.claim_tuple(repeated, maximum=5, name="repeated-reference roster") is True
    observed_edges = ledger._edges
    assert ledger.claim_tuple(repeated, maximum=5, name="repeated-reference roster") is False
    assert ledger._edges == observed_edges == 5


def test_batch_manifest_record_tuple_edge_budget_rejects_before_master_callback(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    manifest = fixture.landmark_validation.manifest
    original_records = manifest._records
    object.__setattr__(manifest, "_records", original_records * 100)
    monkeypatch.setattr(score_bridge_v02, "MAX_BATCH_ENTRANCE_LEDGER_EDGES", 10)
    master_called = False

    def forbidden_master(_value):
        nonlocal master_called
        master_called = True
        raise AssertionError("manifest-record edge rejection must precede master callbacks")

    monkeypatch.setattr(score_bridge_v02, "_validated_master", forbidden_master)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="software edge budget"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                tuple(_issuance_input(value) for value in fixture.predictions),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
        assert master_called is False
    finally:
        object.__setattr__(manifest, "_records", original_records)


def test_batch_shared_record_universe_is_not_rescanned_and_budget_rejects_pre_callback(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    source_input = fixture.landmark_validation.record_inputs[0]
    shared_universe = source_input.record_universe
    cloned_inputs = tuple(replace(source_input) for _ in range(100))
    drifted_master = replace(fixture.landmark_validation, record_inputs=cloned_inputs)
    original_capture = score_bridge_v02._BatchEntranceLedger.capture
    universe_record_visits = 0

    def counted_capture(self, value, **kwargs):
        nonlocal universe_record_visits
        if type(value) is ImmutableIssueTimeRecord:
            universe_record_visits += 1
        return original_capture(self, value, **kwargs)

    monkeypatch.setattr(score_bridge_v02._BatchEntranceLedger, "capture", counted_capture)
    monkeypatch.setattr(score_bridge_v02, "MAX_BATCH_ENTRANCE_LEDGER_VISITS", 160)
    master_called = False

    def forbidden_master(_value):
        nonlocal master_called
        master_called = True
        raise AssertionError("shared-universe budget rejection must precede callbacks")

    monkeypatch.setattr(score_bridge_v02, "_validated_master", forbidden_master)
    with pytest.raises(FH1ScoreBridgeV02Error, match="software visit budget"):
        issue_sealed_paired_prediction_records_v02(
            drifted_master,
            fixture.score_design,
            fixture.repeat_roster,
            (_issuance_input(fixture.predictions[0]),),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    assert universe_record_visits == len(shared_universe)
    assert master_called is False


@pytest.mark.parametrize("invalid_target", ("score_design", "repeat_roster"))
def test_batch_invalid_design_or_roster_rejects_before_dependency_and_probability_callbacks(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
    invalid_target: str,
) -> None:
    fixture = one_event_fixture
    design = _clone_slotted_factory_artifact(fixture.score_design)
    roster = _clone_slotted_factory_artifact(fixture.repeat_roster)
    target = design if invalid_target == "score_design" else roster
    digest_slot = "_design_sha256" if invalid_target == "score_design" else "_roster_sha256"
    invalid_payload = json.loads(target._canonical_bytes)
    if invalid_target == "score_design":
        invalid_payload["landmark_policy_sha256"] = "0" * 64
    else:
        invalid_payload["roster_id"] = "mismatched-roster"
    invalid_raw = _canonical(invalid_payload)
    object.__setattr__(target, "_canonical_bytes", invalid_raw)
    object.__setattr__(target, digest_slot, _sha256_bytes(invalid_raw))
    dependency_calls = 0
    probability_calls = 0
    design_calls = 0
    roster_calls = 0
    original_dependency_getter = MovementSpillbackGraph.canonical_json_bytes
    original_probability_getter = ProbabilityResult.canonical_json_bytes
    design_type = type(design)
    roster_type = type(roster)
    original_design_getter = design_type.canonical_json_bytes
    original_roster_getter = roster_type.canonical_json_bytes

    def counted_dependency(value):
        nonlocal dependency_calls
        dependency_calls += 1
        return original_dependency_getter(value)

    def counted_probability(value):
        nonlocal probability_calls
        probability_calls += 1
        return original_probability_getter(value)

    def counted_design(value):
        nonlocal design_calls
        design_calls += 1
        return original_design_getter(value)

    def counted_roster(value):
        nonlocal roster_calls
        roster_calls += 1
        return original_roster_getter(value)

    monkeypatch.setattr(MovementSpillbackGraph, "canonical_json_bytes", counted_dependency)
    monkeypatch.setattr(ProbabilityResult, "canonical_json_bytes", counted_probability)
    monkeypatch.setattr(design_type, "canonical_json_bytes", counted_design)
    monkeypatch.setattr(roster_type, "canonical_json_bytes", counted_roster)
    with pytest.raises((ValueError, KeyError, TypeError), match="different|bound"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            design,
            roster,
            tuple(_issuance_input(value) for value in fixture.predictions),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    assert dependency_calls == 0
    assert probability_calls == 0
    assert design_calls == 1
    assert roster_calls == 1


def test_batch_reused_design_consumes_validated_payload_not_property_callback(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    original_master = score_bridge_v02._validated_master
    policy_type = type(fixture.landmark_validation.policy)
    screened_manifest_type = type(fixture.landmark_validation.screened_event_manifest)

    def forbidden_property(_self):
        raise AssertionError("validated payload must replace the property callback")

    def install_forbidden_properties(value):
        master = original_master(value)
        monkeypatch.setattr(
            FH1ScoreDesign,
            "parent_cluster_city_mapping",
            property(forbidden_property),
        )
        monkeypatch.setattr(
            policy_type,
            "policy_sha256",
            property(forbidden_property),
        )
        monkeypatch.setattr(
            screened_manifest_type,
            "manifest_sha256",
            property(forbidden_property),
        )
        return master

    monkeypatch.setattr(score_bridge_v02, "_validated_master", install_forbidden_properties)
    issued = issue_sealed_paired_prediction_records_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        tuple(_issuance_input(value) for value in fixture.predictions),
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert len(issued) == len(fixture.predictions)


def test_validated_master_consumes_manifest_payload_not_event_ids_property(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    manifest_type = type(fixture.landmark_validation.manifest)

    def forbidden_event_ids(_self):
        raise AssertionError("validated manifest payload must replace event_ids property callback")

    monkeypatch.setattr(manifest_type, "event_ids", property(forbidden_event_ids))
    master = score_bridge_v02._validated_master(fixture.landmark_validation)
    assert len(master.records) == 1


def test_batch_seal_reuses_only_call_local_validated_payloads(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    expected_bytes = tuple(
        prediction.sealed_record.canonical_json_bytes() for prediction in fixture.predictions
    )
    issuance_inputs = tuple(_issuance_input(prediction) for prediction in fixture.predictions)
    original_public_payload = score_bridge_v02._public_payload
    original_compute_binding = score_bridge_v02._compute_environment_binding
    original_mapping_validation = score_bridge_v02._validated_location_mapping_bundle
    counts = {
        "probability": 0,
        "graph": 0,
        "origin": 0,
        "registry": 0,
        "parameters": 0,
        "compute": 0,
        "mapping": 0,
    }
    dependency_types = {
        score_bridge_v02.MovementSpillbackGraph: "graph",
        score_bridge_v02.SealedEventOrigin: "origin",
        score_bridge_v02.EvidenceFamilyRegistry: "registry",
        score_bridge_v02.SpillbackEndpointParameters: "parameters",
    }
    dependency_identities = {
        name: {id(getattr(value, name)) for value in issuance_inputs}
        for name in ("graph", "origin", "registry", "parameters")
    }

    def counted_public_payload(artifact, *, exact_type, name):
        if type(artifact) is ProbabilityResult:
            counts["probability"] += 1
        elif type(artifact) in dependency_types:
            dependency_name = dependency_types[type(artifact)]
            if id(artifact) in dependency_identities[dependency_name]:
                counts[dependency_name] += 1
        return original_public_payload(artifact, exact_type=exact_type, name=name)

    def counted_compute_binding(raw):
        counts["compute"] += 1
        return original_compute_binding(raw)

    def counted_mapping_validation(raw):
        counts["mapping"] += 1
        return original_mapping_validation(raw)

    monkeypatch.setattr(score_bridge_v02, "_public_payload", counted_public_payload)
    monkeypatch.setattr(
        score_bridge_v02,
        "_compute_environment_binding",
        counted_compute_binding,
    )
    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_location_mapping_bundle",
        counted_mapping_validation,
    )
    issued = issue_sealed_paired_prediction_records_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        issuance_inputs,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )

    expected_once = {
        "probability": 6,
        "graph": len({id(value.graph) for value in issuance_inputs}),
        "origin": len({id(value.origin) for value in issuance_inputs}),
        "registry": len({id(value.registry) for value in issuance_inputs}),
        "parameters": len({id(value.parameters) for value in issuance_inputs}),
        "compute": 1,
        "mapping": 1,
    }
    assert counts == expected_once
    issued_again = issue_sealed_paired_prediction_records_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        tuple(_issuance_input(prediction) for prediction in fixture.predictions),
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert counts == {name: count * 2 for name, count in expected_once.items()}
    assert tuple(record.canonical_json_bytes() for record in issued) == expected_bytes
    assert tuple(record.canonical_json_bytes() for record in issued_again) == expected_bytes
    assert tuple(record.record_sha256 for record in issued) == (
        "feb6341bd27766540a61aee2d50964bc7cdea2d5b071f0a3bd4181e609c6b44a",
        "d53d8b7d91ab9916cd1ec5f2a371d3214d8a1dab4720c0440476b07ad190f13f",
        "94c34dc9bcbdcc2e80258d8f67454f7e5909edbd1627c4f11353f5d2e201a855",
    )


def test_manifest_build_reuses_only_call_local_validated_payloads(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    original_public_payload = score_bridge_v02._public_payload
    original_compute_binding = score_bridge_v02._compute_environment_binding
    original_mapping_validation = score_bridge_v02._validated_location_mapping_bundle
    counts = {"probability": 0, "compute": 0, "mapping": 0}

    def counted_public_payload(artifact, *, exact_type, name):
        if type(artifact) is ProbabilityResult:
            counts["probability"] += 1
        return original_public_payload(artifact, exact_type=exact_type, name=name)

    def counted_compute_binding(raw):
        counts["compute"] += 1
        return original_compute_binding(raw)

    def counted_mapping_validation(raw):
        counts["mapping"] += 1
        return original_mapping_validation(raw)

    monkeypatch.setattr(score_bridge_v02, "_public_payload", counted_public_payload)
    monkeypatch.setattr(
        score_bridge_v02,
        "_compute_environment_binding",
        counted_compute_binding,
    )
    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_location_mapping_bundle",
        counted_mapping_validation,
    )
    manifest = build_score_bridge_manifest_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        (fixture.endpoint,),
        fixture.predictions,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )

    assert counts == {"probability": 12, "compute": 1, "mapping": 1}
    assert manifest.canonical_json_bytes() == fixture.manifest.canonical_json_bytes()
    assert manifest.manifest_sha256 == (
        "e362325c08ec800df13dded6d856c5289130f02d1951043af3802044d52c36fa"
    )


def test_manifest_endpoint_dependencies_use_one_official_replay_per_public_call(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    endpoint = fixture.endpoint
    targets = {
        endpoint.graph,
        endpoint.origin,
        endpoint.registry,
        endpoint.parameters,
        endpoint.evidence,
        endpoint.assessment,
    }
    original_validate = score_bridge_v02.validate_spillback_assessment
    official_calls = 0
    canonical_calls = {id(target): 0 for target in targets}

    def counted_validate(*args, **kwargs):
        nonlocal official_calls
        official_calls += 1
        return original_validate(*args, **kwargs)

    monkeypatch.setattr(score_bridge_v02, "validate_spillback_assessment", counted_validate)
    for target_type in {type(target) for target in targets}:
        original = target_type.canonical_json_bytes

        def counted_canonical(self, _original=original):
            if self in targets:
                canonical_calls[id(self)] += 1
            return _original(self)

        monkeypatch.setattr(target_type, "canonical_json_bytes", counted_canonical)

    first = build_score_bridge_manifest_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        (endpoint,),
        fixture.predictions,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert official_calls == 1
    assert set(canonical_calls.values()) == {0}

    second = build_score_bridge_manifest_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        (endpoint,),
        fixture.predictions,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert official_calls == 2
    assert set(canonical_calls.values()) == {0}
    assert first._canonical_bytes == second._canonical_bytes


def test_manifest_rejects_dependency_mutation_after_official_endpoint_replay(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    graph = fixture.endpoint.graph
    original_digest = graph._graph_sha256
    original_validate = score_bridge_v02.validate_spillback_assessment

    def mutate_after_validation(*args, **kwargs):
        result = original_validate(*args, **kwargs)
        object.__setattr__(graph, "_graph_sha256", "0" * 64)
        return result

    monkeypatch.setattr(
        score_bridge_v02,
        "validate_spillback_assessment",
        mutate_after_validation,
    )
    try:
        with pytest.raises(
            FH1ScoreBridgeV02Error,
            match="drifted after official validation|batch entrance",
        ):
            build_score_bridge_manifest_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (fixture.endpoint,),
                fixture.predictions,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(graph, "_graph_sha256", original_digest)


def test_manifest_defers_invalid_large_dependency_bytes_to_official_validator(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    graph = fixture.endpoint.graph
    original_raw = graph._canonical_bytes
    original_digest = graph._graph_sha256
    invalid_raw = b"{" + (b" " * (1024 * 1024))
    official_calls = 0
    original_validate = score_bridge_v02.validate_spillback_assessment

    def counted_validate(*args, **kwargs):
        nonlocal official_calls
        official_calls += 1
        return original_validate(*args, **kwargs)

    object.__setattr__(graph, "_canonical_bytes", invalid_raw)
    object.__setattr__(graph, "_graph_sha256", hashlib.sha256(invalid_raw).hexdigest())
    monkeypatch.setattr(score_bridge_v02, "validate_spillback_assessment", counted_validate)
    try:
        with pytest.raises(ValueError, match="canonical bytes are invalid"):
            build_score_bridge_manifest_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (fixture.endpoint,),
                fixture.predictions,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
        assert official_calls == 1
    finally:
        object.__setattr__(graph, "_canonical_bytes", original_raw)
        object.__setattr__(graph, "_graph_sha256", original_digest)


def test_manifest_final_dependency_sweep_rejects_late_registry_mutation(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    registry = fixture.endpoint.registry
    original_digest = registry._registry_sha256
    original_validator = score_bridge_v02._validated_score_bridge_manifest_v02

    def mutate_after_local_manifest_validation(*args, **kwargs):
        payload = original_validator(*args, **kwargs)
        object.__setattr__(registry, "_registry_sha256", "0" * 64)
        return payload

    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_score_bridge_manifest_v02",
        mutate_after_local_manifest_validation,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="drifted after official validation"):
            build_score_bridge_manifest_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (fixture.endpoint,),
                fixture.predictions,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(registry, "_registry_sha256", original_digest)


def _replace_probability_result_state(target: ProbabilityResult, source: ProbabilityResult) -> None:
    object.__setattr__(target, "_canonical_bytes", source._canonical_bytes)
    object.__setattr__(target, "_result_sha256", source._result_sha256)


def test_batch_and_single_seal_reject_call_local_probability_toctou(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    target = fixture.predictions[0].candidate_result
    replacement = fixture.predictions[1].candidate_result
    original_raw = target._canonical_bytes
    original_digest = target._result_sha256
    original_public_payload = score_bridge_v02._public_payload
    target_calls = 0

    def mutate_after_first_validation(artifact, *, exact_type, name):
        nonlocal target_calls
        payload, raw = original_public_payload(artifact, exact_type=exact_type, name=name)
        if artifact is target:
            target_calls += 1
            if target_calls == 1:
                _replace_probability_result_state(target, replacement)
        return payload, raw

    monkeypatch.setattr(
        score_bridge_v02,
        "_public_payload",
        mutate_after_first_validation,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="attachment drifted"):
            issue_sealed_paired_prediction_record_v02(
                fixture.landmark_validation,
                fixture.predictions[0].landmark_input,
                fixture.predictions[0].graph,
                fixture.predictions[0].origin,
                fixture.predictions[0].registry,
                fixture.predictions[0].parameters,
                fixture.score_design,
                fixture.repeat_roster,
                prediction_execution_policy=fixture.prediction_execution_policy,
                repeat_id=fixture.predictions[0].repeat_id,
                forecast_origin_at=fixture.predictions[0].forecast_origin_at,
                prediction_executed_at=fixture.predictions[0].prediction_executed_at,
                caller_declared_sealed_at=(fixture.predictions[0].caller_declared_sealed_at),
                execution_mode=fixture.predictions[0].execution_mode,
                candidate_result=target,
                comparator_result=fixture.predictions[0].comparator_result,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(target, "_canonical_bytes", original_raw)
        object.__setattr__(target, "_result_sha256", original_digest)

    target_calls = 0
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="attachment drifted"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                tuple(_issuance_input(prediction) for prediction in fixture.predictions),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(target, "_canonical_bytes", original_raw)
        object.__setattr__(target, "_result_sha256", original_digest)

    monkeypatch.setattr(score_bridge_v02, "_public_payload", original_public_payload)
    recovered = issue_sealed_paired_prediction_records_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        tuple(_issuance_input(prediction) for prediction in fixture.predictions),
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert len(recovered) == len(fixture.predictions)


def test_batch_rechecks_final_sealed_receipt_attachments(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    target = fixture.predictions[0].candidate_result
    replacement = fixture.predictions[1].candidate_result
    original_raw = target._canonical_bytes
    original_digest = target._result_sha256
    original_seal = score_bridge_v02._seal_paired_prediction_payload
    seal_calls = 0

    def mutate_earlier_attachment_after_last_seal(*args, **kwargs):
        nonlocal seal_calls
        record = original_seal(*args, **kwargs)
        seal_calls += 1
        if seal_calls == len(fixture.predictions):
            _replace_probability_result_state(target, replacement)
        return record

    monkeypatch.setattr(
        score_bridge_v02,
        "_seal_paired_prediction_payload",
        mutate_earlier_attachment_after_last_seal,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="drifted after official validation"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                tuple(_issuance_input(prediction) for prediction in fixture.predictions),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(target, "_canonical_bytes", original_raw)
        object.__setattr__(target, "_result_sha256", original_digest)


def _clone_probability_result(source: ProbabilityResult) -> ProbabilityResult:
    clone = object.__new__(ProbabilityResult)
    for slot in ("_canonical_bytes", "_provenance", "_result_sha256"):
        object.__setattr__(clone, slot, object.__getattribute__(source, slot))
    return clone


def _clone_prediction_execution_policy(
    source: PredictionExecutionPolicyV02,
) -> PredictionExecutionPolicyV02:
    clone = object.__new__(PredictionExecutionPolicyV02)
    for slot in ("_canonical_bytes", "_policy_sha256", "_provenance"):
        object.__setattr__(clone, slot, object.__getattribute__(source, slot))
    return clone


def _clone_graph(source):
    clone = object.__new__(type(source))
    for slot in ("_canonical_bytes", "_graph_sha256", "_provenance"):
        object.__setattr__(clone, slot, object.__getattribute__(source, slot))
    return clone


def _clone_slotted_factory_artifact(source):
    clone = object.__new__(type(source))
    for slot in type(source).__slots__:
        object.__setattr__(clone, slot, object.__getattribute__(source, slot))
    return clone


@pytest.mark.parametrize("field", ("graph", "origin", "registry", "parameters"))
def test_batch_accepts_canonical_equal_dependency_clone(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
) -> None:
    fixture = one_event_fixture
    inputs = list(_issuance_input(value) for value in fixture.predictions)
    original = getattr(inputs[0], field)
    clone = _clone_slotted_factory_artifact(original)
    inputs[0] = replace(inputs[0], **{field: clone})
    artifact_type = type(original)
    original_getter = artifact_type.canonical_json_bytes
    clone_calls = 0

    def counted_getter(artifact):
        nonlocal clone_calls
        if artifact is clone:
            clone_calls += 1
        return original_getter(artifact)

    monkeypatch.setattr(artifact_type, "canonical_json_bytes", counted_getter)
    issued = issue_sealed_paired_prediction_records_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        tuple(inputs),
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert clone_calls == 1
    assert tuple(record.canonical_json_bytes() for record in issued) == tuple(
        prediction.sealed_record.canonical_json_bytes() for prediction in fixture.predictions
    )


def test_batch_dependency_capture_defers_invalid_json_to_official_validator(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    graph = fixture.predictions[0].graph
    original_raw = graph._canonical_bytes
    original_digest = graph._graph_sha256
    original_getter = type(graph).canonical_json_bytes
    calls = 0

    def counted_getter(artifact):
        nonlocal calls
        if artifact is graph:
            calls += 1
        return original_getter(artifact)

    monkeypatch.setattr(type(graph), "canonical_json_bytes", counted_getter)
    object.__setattr__(graph, "_canonical_bytes", b"{")
    object.__setattr__(graph, "_graph_sha256", _sha("intentionally-invalid-graph"))
    try:
        with pytest.raises(ValueError, match="digest|drifted|invalid"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                tuple(_issuance_input(value) for value in fixture.predictions),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
        assert calls == 1
    finally:
        object.__setattr__(graph, "_canonical_bytes", original_raw)
        object.__setattr__(graph, "_graph_sha256", original_digest)


def test_batch_rejects_dependency_mutation_during_first_official_validation(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    graph = fixture.predictions[0].graph
    original_raw = graph._canonical_bytes
    original_digest = graph._graph_sha256
    original_getter = type(graph).canonical_json_bytes

    def mutate_after_getter(artifact):
        raw = original_getter(artifact)
        if artifact is graph:
            object.__setattr__(graph, "_canonical_bytes", b"{}\n")
            object.__setattr__(graph, "_graph_sha256", _sha("mutated-graph"))
        return raw

    monkeypatch.setattr(type(graph), "canonical_json_bytes", mutate_after_getter)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="drifted after official validation"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                tuple(_issuance_input(value) for value in fixture.predictions),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(graph, "_canonical_bytes", original_raw)
        object.__setattr__(graph, "_graph_sha256", original_digest)


def test_batch_rejects_dependency_mutated_by_early_probability_callback(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    registry = fixture.predictions[0].registry
    trigger = fixture.predictions[0].candidate_result
    original_raw = registry._canonical_bytes
    original_digest = registry._registry_sha256
    original_getter = ProbabilityResult.canonical_json_bytes

    def mutate_registry(result):
        raw = original_getter(result)
        if result is trigger:
            object.__setattr__(registry, "_canonical_bytes", b"{}\n")
            object.__setattr__(registry, "_registry_sha256", _sha("mutated-registry"))
        return raw

    monkeypatch.setattr(ProbabilityResult, "canonical_json_bytes", mutate_registry)
    try:
        with pytest.raises(
            FH1ScoreBridgeV02Error,
            match="drifted after official validation|batch entrance",
        ):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                tuple(_issuance_input(value) for value in fixture.predictions),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(registry, "_canonical_bytes", original_raw)
        object.__setattr__(registry, "_registry_sha256", original_digest)


def test_batch_final_dependency_sweep_rejects_late_mutation(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    graph = fixture.predictions[0].graph
    original_raw = graph._canonical_bytes
    original_digest = graph._graph_sha256
    original_sweep = score_bridge_v02._sealed_prediction_state_sweep_without_callbacks
    sweep_calls = 0

    def mutate_after_last_record(*args, **kwargs):
        nonlocal sweep_calls
        payload = original_sweep(*args, **kwargs)
        sweep_calls += 1
        if sweep_calls == len(fixture.predictions):
            object.__setattr__(graph, "_canonical_bytes", b"{}\n")
            object.__setattr__(graph, "_graph_sha256", _sha("late-mutated-graph"))
        return payload

    monkeypatch.setattr(
        score_bridge_v02,
        "_sealed_prediction_state_sweep_without_callbacks",
        mutate_after_last_record,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="drifted after official validation"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                tuple(_issuance_input(value) for value in fixture.predictions),
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(graph, "_canonical_bytes", original_raw)
        object.__setattr__(graph, "_graph_sha256", original_digest)


@pytest.mark.parametrize("field", ("graph", "origin", "registry", "parameters"))
def test_manifest_accepts_canonical_equal_prediction_dependency_clone(
    one_event_fixture: _OneEventFixture,
    field: str,
) -> None:
    fixture = one_event_fixture
    first = fixture.predictions[0]
    clone = _clone_slotted_factory_artifact(getattr(first, field))
    predictions = (replace(first, **{field: clone}), *fixture.predictions[1:])
    manifest = build_score_bridge_manifest_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        (fixture.endpoint,),
        predictions,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert manifest._canonical_bytes == fixture.manifest._canonical_bytes


def test_manifest_accepts_distinct_factory_results_with_equal_canonical_bytes(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    first = fixture.predictions[0]
    candidate_clone = _clone_probability_result(first.candidate_result)
    comparator_clone = _clone_probability_result(first.comparator_result)
    manifest = build_score_bridge_manifest_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        (fixture.endpoint,),
        (
            replace(
                first,
                candidate_result=candidate_clone,
                comparator_result=comparator_clone,
            ),
            *fixture.predictions[1:],
        ),
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert manifest.canonical_json_bytes() == fixture.manifest.canonical_json_bytes()


def test_manifest_accepts_distinct_equal_canonical_execution_policy(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    policy_clone = _clone_prediction_execution_policy(fixture.prediction_execution_policy)
    manifest = build_score_bridge_manifest_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        (fixture.endpoint,),
        fixture.predictions,
        prediction_execution_policy=policy_clone,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert manifest.canonical_json_bytes() == fixture.manifest.canonical_json_bytes()


def test_manifest_rechecks_top_level_policy_after_probability_callbacks(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    policy_clone = _clone_prediction_execution_policy(fixture.prediction_execution_policy)
    original_digest = policy_clone._policy_sha256
    original_getter = ProbabilityResult.canonical_json_bytes
    mutated = False

    def mutate_top_policy(result):
        nonlocal mutated
        raw = original_getter(result)
        if not mutated:
            mutated = True
            object.__setattr__(policy_clone, "_policy_sha256", "0" * 64)
        return raw

    monkeypatch.setattr(ProbabilityResult, "canonical_json_bytes", mutate_top_policy)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="sealed bytes or digest drifted"):
            build_score_bridge_manifest_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (fixture.endpoint,),
                fixture.predictions,
                prediction_execution_policy=policy_clone,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(policy_clone, "_policy_sha256", original_digest)


def test_manifest_snapshots_prediction_identity_before_artifact_callbacks(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    predictions = tuple(replace(value) for value in fixture.predictions)
    first = predictions[0]
    original_graph = first.graph
    graph_clone = _clone_graph(original_graph)
    original_getter = FH1ScoreDesign.canonical_json_bytes

    def replace_graph_after_design_validation(design):
        raw = original_getter(design)
        object.__setattr__(first, "graph", graph_clone)
        return raw

    monkeypatch.setattr(
        FH1ScoreDesign,
        "canonical_json_bytes",
        replace_graph_after_design_validation,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="input field identity drifted"):
            build_score_bridge_manifest_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (fixture.endpoint,),
                predictions,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(first, "graph", original_graph)


def test_manifest_sealed_record_wrong_type_and_uninitialized_are_controlled(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    first = fixture.predictions[0]

    class WrongRecord:
        def __getattr__(self, _name: str) -> object:
            raise AssertionError("wrong-type record attributes must not be inspected")

    with pytest.raises(TypeError, match="sealed paired prediction v0.2 must have exact type"):
        build_score_bridge_manifest_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (fixture.endpoint,),
            (
                replace(first, sealed_record=WrongRecord()),  # type: ignore[arg-type]
                *fixture.predictions[1:],
            ),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    uninitialized = object.__new__(type(first.sealed_record))
    with pytest.raises(FH1ScoreBridgeV02Error, match="was not factory-issued"):
        build_score_bridge_manifest_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (fixture.endpoint,),
            (
                replace(first, sealed_record=uninitialized),
                *fixture.predictions[1:],
            ),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )


def test_manifest_final_sweep_reports_deleted_record_slot_as_controlled_error(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    record = fixture.predictions[0].sealed_record
    candidate = record._candidate_result
    original_validator = score_bridge_v02._validated_score_bridge_manifest_v02

    def delete_slot_after_manifest_validation(*args, **kwargs):
        payload = original_validator(*args, **kwargs)
        object.__delattr__(record, "_candidate_result")
        return payload

    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_score_bridge_manifest_v02",
        delete_slot_after_manifest_validation,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="state disappeared"):
            build_score_bridge_manifest_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (fixture.endpoint,),
                fixture.predictions,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(record, "_candidate_result", candidate)


def test_prediction_input_snapshot_reports_deleted_slot_as_controlled_error(
    one_event_fixture: _OneEventFixture,
) -> None:
    value = replace(one_event_fixture.predictions[0])
    candidate = value.candidate_result
    snapshot = score_bridge_v02._capture_exact_input_identity(
        value,
        exact_type=PairedPredictionValidationInputV02,
        field_names=score_bridge_v02._PREDICTION_VALIDATION_INPUT_FIELDS,
    )
    object.__delattr__(value, "candidate_result")
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="input field disappeared"):
            score_bridge_v02._sweep_exact_input_identity(snapshot)
    finally:
        object.__setattr__(value, "candidate_result", candidate)


def test_probability_snapshot_slot_deletion_is_always_controlled(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = one_event_fixture.predictions[0].candidate_result
    final_clone = _clone_probability_result(source)
    final_memo = score_bridge_v02._PublicPayloadMemo()
    final_memo.get(
        final_clone,
        exact_type=ProbabilityResult,
        name="final probability result",
    )
    final_raw = final_clone._canonical_bytes
    object.__delattr__(final_clone, "_canonical_bytes")
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="state disappeared"):
            final_memo._unchanged_without_callback(
                final_clone,
                exact_type=ProbabilityResult,
                digest_slot="_result_sha256",
                name="final probability result",
            )
    finally:
        object.__setattr__(final_clone, "_canonical_bytes", final_raw)

    getter_clone = _clone_probability_result(source)
    getter_digest = getter_clone._result_sha256
    original_getter = ProbabilityResult.canonical_json_bytes

    def delete_digest_after_getter(result):
        raw = original_getter(result)
        if result is getter_clone:
            object.__delattr__(getter_clone, "_result_sha256")
        return raw

    monkeypatch.setattr(ProbabilityResult, "canonical_json_bytes", delete_digest_after_getter)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="state disappeared"):
            score_bridge_v02._PublicPayloadMemo().get(
                getter_clone,
                exact_type=ProbabilityResult,
                name="getter probability result",
            )
    finally:
        object.__setattr__(getter_clone, "_result_sha256", getter_digest)


def test_batch_snapshots_all_inputs_before_first_probability_callback(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    issuance_inputs = tuple(_issuance_input(value) for value in fixture.predictions)
    later = issuance_inputs[1]
    original_candidate = later.candidate_result
    candidate_clone = _clone_probability_result(original_candidate)
    first_result = issuance_inputs[0].candidate_result
    original_getter = ProbabilityResult.canonical_json_bytes
    mutated = False

    def mutate_later_input(result):
        nonlocal mutated
        raw = original_getter(result)
        if result is first_result and not mutated:
            mutated = True
            object.__setattr__(later, "candidate_result", candidate_clone)
        return raw

    monkeypatch.setattr(ProbabilityResult, "canonical_json_bytes", mutate_later_input)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="input field identity drifted"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                issuance_inputs,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(later, "candidate_result", original_candidate)


def test_batch_probability_is_officially_validated_once_per_object(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    issuance_inputs = tuple(_issuance_input(value) for value in fixture.predictions)
    candidate = issuance_inputs[0].candidate_result
    original_getter = ProbabilityResult.canonical_json_bytes
    candidate_calls = 0

    def counted_getter(result):
        nonlocal candidate_calls
        raw = original_getter(result)
        if result is candidate:
            candidate_calls += 1
        return raw

    monkeypatch.setattr(
        ProbabilityResult,
        "canonical_json_bytes",
        counted_getter,
    )
    issue_sealed_paired_prediction_records_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        issuance_inputs,
        prediction_execution_policy=fixture.prediction_execution_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )
    assert candidate_calls == 1


def test_manifest_does_not_adopt_input_replacement_from_sealed_getter(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    predictions = tuple(replace(value) for value in fixture.predictions)
    first = predictions[0]
    original_candidate = first.candidate_result
    candidate_clone = _clone_probability_result(original_candidate)
    comparator = first.comparator_result
    original_getter = ProbabilityResult.canonical_json_bytes
    mutated = False

    def replace_input_from_comparator_getter(result):
        nonlocal mutated
        raw = original_getter(result)
        if result is comparator and not mutated:
            mutated = True
            object.__setattr__(first, "candidate_result", candidate_clone)
        return raw

    monkeypatch.setattr(
        ProbabilityResult,
        "canonical_json_bytes",
        replace_input_from_comparator_getter,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="input field identity drifted"):
            build_score_bridge_manifest_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (fixture.endpoint,),
                predictions,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(first, "candidate_result", original_candidate)


def test_call_local_payload_memo_preserves_wrong_type_contract() -> None:
    memo = score_bridge_v02._PublicPayloadMemo()
    with pytest.raises(TypeError, match="must have exact type ProbabilityResult"):
        memo.get(
            object(),
            exact_type=ProbabilityResult,
            name="wrong probability result",
        )

    uninitialized = object.__new__(ProbabilityResult)
    with pytest.raises(ValueError, match="not factory-issued"):
        memo.get(
            uninitialized,
            exact_type=ProbabilityResult,
            name="uninitialized probability result",
        )


def test_single_seal_final_sweep_catches_late_comparator_getter_mutation(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    prediction = fixture.predictions[0]
    target = prediction.candidate_result
    replacement = fixture.predictions[1].candidate_result
    original_raw = target._canonical_bytes
    original_digest = target._result_sha256
    original_getter = ProbabilityResult.canonical_json_bytes
    comparator_calls = 0

    def late_mutating_getter(result):
        nonlocal comparator_calls
        raw = original_getter(result)
        if result is prediction.comparator_result:
            comparator_calls += 1
            if comparator_calls == 2:
                _replace_probability_result_state(target, replacement)
        return raw

    monkeypatch.setattr(ProbabilityResult, "canonical_json_bytes", late_mutating_getter)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="drifted after official validation"):
            issue_sealed_paired_prediction_record_v02(
                fixture.landmark_validation,
                prediction.landmark_input,
                prediction.graph,
                prediction.origin,
                prediction.registry,
                prediction.parameters,
                fixture.score_design,
                fixture.repeat_roster,
                prediction_execution_policy=fixture.prediction_execution_policy,
                repeat_id=prediction.repeat_id,
                forecast_origin_at=prediction.forecast_origin_at,
                prediction_executed_at=prediction.prediction_executed_at,
                caller_declared_sealed_at=prediction.caller_declared_sealed_at,
                execution_mode=prediction.execution_mode,
                candidate_result=target,
                comparator_result=prediction.comparator_result,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(target, "_canonical_bytes", original_raw)
        object.__setattr__(target, "_result_sha256", original_digest)


def test_batch_rejects_equal_raw_distinct_identity_input_replacement(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    issuance_inputs = tuple(_issuance_input(prediction) for prediction in fixture.predictions)
    first = issuance_inputs[0]
    original_candidate = first.candidate_result
    clone = _clone_probability_result(original_candidate)
    original_mapping_context = score_bridge_v02._validated_location_mapping_context

    def replace_after_preflight(raw):
        context = original_mapping_context(raw)
        object.__setattr__(first, "candidate_result", clone)
        return context

    monkeypatch.setattr(
        score_bridge_v02,
        "_validated_location_mapping_context",
        replace_after_preflight,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="input field identity drifted"):
            issue_sealed_paired_prediction_records_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                issuance_inputs,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(first, "candidate_result", original_candidate)


def test_manifest_final_sweep_catches_late_arm_mutation(
    one_event_fixture: _OneEventFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixture = one_event_fixture
    prediction = fixture.predictions[0]
    target = prediction.candidate_result
    replacement = fixture.predictions[1].candidate_result
    original_raw = target._canonical_bytes
    original_digest = target._result_sha256
    original_getter = ProbabilityResult.canonical_json_bytes
    comparator_calls = 0

    def late_mutating_getter(result):
        nonlocal comparator_calls
        raw = original_getter(result)
        if result is prediction.comparator_result:
            comparator_calls += 1
            if comparator_calls == 2:
                _replace_probability_result_state(target, replacement)
        return raw

    monkeypatch.setattr(ProbabilityResult, "canonical_json_bytes", late_mutating_getter)
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="drifted after official validation"):
            build_score_bridge_manifest_v02(
                fixture.landmark_validation,
                fixture.score_design,
                fixture.repeat_roster,
                (fixture.endpoint,),
                fixture.predictions,
                prediction_execution_policy=fixture.prediction_execution_policy,
                compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
                location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
            )
    finally:
        object.__setattr__(target, "_canonical_bytes", original_raw)
        object.__setattr__(target, "_result_sha256", original_digest)


def test_compute_and_mapping_contexts_reject_bytes_subclasses(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture

    class BytesSubclass(bytes):
        pass

    with pytest.raises(TypeError, match="exact bytes"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            tuple(_issuance_input(prediction) for prediction in fixture.predictions),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=BytesSubclass(COMPUTE_ENVIRONMENT_RAW),
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    with pytest.raises(TypeError, match="exact bytes"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            tuple(_issuance_input(prediction) for prediction in fixture.predictions),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=BytesSubclass(fixture.mapping_raw),
        )
    with pytest.raises(TypeError, match="exact bytes"):
        build_score_bridge_manifest_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (
                replace(
                    fixture.endpoint,
                    compute_environment_record_raw=BytesSubclass(COMPUTE_ENVIRONMENT_RAW),
                ),
            ),
            fixture.predictions,
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
    with pytest.raises(TypeError, match="exact bytes"):
        build_score_bridge_manifest_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (
                replace(
                    fixture.endpoint,
                    location_to_graph_origin_mapping_record_raw=BytesSubclass(fixture.mapping_raw),
                ),
            ),
            fixture.predictions,
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )


def test_rehashed_seal_method_result_and_information_regime_tamper_fail_closed(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    original = fixture.predictions[0].sealed_record

    def swap_methods(payload: dict[str, object]) -> None:
        candidate = payload["candidate"]
        comparator = payload["comparator"]
        assert isinstance(candidate, dict) and isinstance(comparator, dict)
        candidate["method_id"], comparator["method_id"] = (
            comparator["method_id"],
            candidate["method_id"],
        )

    method_tamper = _tampered_seal(original, swap_methods)
    with pytest.raises(FH1ScoreBridgeV02Error, match="dependency replay"):
        _rebuild_manifest(
            fixture,
            predictions=(
                replace(fixture.predictions[0], sealed_record=method_tamper),  # type: ignore[arg-type]
                *fixture.predictions[1:],
            ),
        )

    def alter_execution_policy_and_rehash(payload: dict[str, object]) -> None:
        binding = payload["prediction_execution_policy"]
        assert isinstance(binding, dict)
        policy = binding["policy"]
        assert isinstance(policy, dict)
        policy["policy_id"] = "retrospective-as-of-rehashed-forgery"
        binding["policy_sha256"] = _sha256_bytes(_canonical(policy))

    policy_tamper = _tampered_seal(original, alter_execution_policy_and_rehash)
    with pytest.raises(FH1ScoreBridgeV02Error, match="factory attachment"):
        _rebuild_manifest(
            fixture,
            predictions=(
                replace(fixture.predictions[0], sealed_record=policy_tamper),  # type: ignore[arg-type]
                *fixture.predictions[1:],
            ),
        )

    def alter_result(payload: dict[str, object]) -> None:
        candidate = payload["candidate"]
        assert isinstance(candidate, dict)
        result = candidate["probability_result"]
        assert isinstance(result, dict)
        result["receipt_sha256"] = _sha("forged-result-receipt")
        candidate["probability_result_sha256"] = _sha256_bytes(_canonical(result))

    result_tamper = _tampered_seal(original, alter_result)
    with pytest.raises(FH1ScoreBridgeV02Error, match="factory attachment"):
        _ = result_tamper.record_sha256  # type: ignore[attr-defined]

    def alter_regime(payload: dict[str, object]) -> None:
        regime = payload["information_regime"]
        assert isinstance(regime, dict)
        regime["graph_sha256"] = _sha("forged-graph")
        payload["information_regime_sha256"] = _sha256_bytes(_canonical(regime))

    regime_tamper = _tampered_seal(original, alter_regime)
    with pytest.raises(FH1ScoreBridgeV02Error, match="dependency replay"):
        _rebuild_manifest(
            fixture,
            predictions=(
                replace(fixture.predictions[0], sealed_record=regime_tamper),  # type: ignore[arg-type]
                *fixture.predictions[1:],
            ),
        )


def test_unused_mapping_registry_row_is_rejected_before_master_replay(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    bundle = json.loads(fixture.mapping_raw)
    row = dict(bundle["registry_rows"][0])
    row["frozen_location_reference_id"] = "unused-frozen-location"
    row["location_id"] = "unused-frozen-location"
    row_base = {key: value for key, value in row.items() if key != "registry_row_sha256"}
    row["registry_row_sha256"] = _sha256_bytes(_canonical(row_base))
    bundle["registry_rows"].append(row)
    bundle["registry_rows"].sort(
        key=lambda value: (
            value["origin_city_id"],
            value["frozen_location_reference_id"],
            value["location_unit_kind"],
            value["network_or_map_version_sha256"],
            value["graph_sha256"],
        )
    )
    bundle["registry_sha256"] = _sha256_bytes(_canonical(bundle["registry_rows"]))
    tampered_raw = _canonical(bundle)
    with pytest.raises(FH1ScoreBridgeV02Error, match="receipt-referenced research use set"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (_issuance_input(fixture.predictions[0]),),
            prediction_execution_policy=fixture.prediction_execution_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=tampered_raw,
        )


def test_mixed_compute_environment_is_rejected(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    foreign_environment = b'{"machine_id":"foreign-cpu"}\n'
    endpoint = replace(
        fixture.endpoint,
        compute_environment_record_raw=foreign_environment,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="single compute environment"):
        _rebuild_manifest(fixture, endpoint=endpoint)

    prediction = replace(
        fixture.predictions[0],
        compute_environment_record_raw=foreign_environment,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="single compute environment"):
        _rebuild_manifest(
            fixture,
            predictions=(prediction, *fixture.predictions[1:]),
        )


def test_endpoint_and_prediction_rosters_require_exact_cover(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    with pytest.raises(FH1ScoreBridgeV02Error, match="exactly cover admitted events"):
        _rebuild_manifest(fixture, endpoints=())
    with pytest.raises(FH1ScoreBridgeV02Error, match="exactly cover admitted events"):
        _rebuild_manifest(
            fixture,
            endpoints=(fixture.endpoint, fixture.endpoint),
        )
    with pytest.raises(FH1ScoreBridgeV02Error, match="admitted-event by repeat roster"):
        _rebuild_manifest(fixture, predictions=fixture.predictions[:-1])


def test_manifest_rejects_mixed_execution_mode_and_different_policy(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    mixed_mode = (
        replace(
            fixture.predictions[0],
            execution_mode=PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME,
        ),
        *fixture.predictions[1:],
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="single execution policy"):
        _rebuild_manifest(fixture, predictions=mixed_mode)

    different_policy = build_prediction_execution_policy_v02(
        policy_id="retrospective-as-of-foreign",
        policy_source_sha256=_sha("retrospective-as-of-foreign"),
        execution_mode=PredictionExecutionModeV02.RETROSPECTIVE_AS_OF_RECONSTRUCTION,
        max_execution_latency_us=None,
        max_seal_latency_us=None,
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="sealed paired prediction differs"):
        _rebuild_manifest(
            fixture,
            prediction_execution_policy=different_policy,
        )


def test_live_execution_policy_enforces_all_clock_boundaries(
    one_event_fixture: _OneEventFixture,
) -> None:
    fixture = one_event_fixture
    live_policy = build_prediction_execution_policy_v02(
        policy_id="live-issue-time-v02",
        policy_source_sha256=_sha("live-issue-time-v02"),
        execution_mode=PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME,
        max_execution_latency_us=500_000,
        max_seal_latency_us=1_000_000,
    )
    base = _issuance_input(fixture.predictions[0])
    information_cutoff = fixture.predictions[0].forecast_origin_at
    on_boundary = replace(
        base,
        execution_mode=PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME,
        prediction_executed_at=information_cutoff + timedelta(microseconds=500_000),
        caller_declared_sealed_at=information_cutoff + timedelta(microseconds=1_000_000),
    )
    boundary_record = issue_sealed_paired_prediction_records_v02(
        fixture.landmark_validation,
        fixture.score_design,
        fixture.repeat_roster,
        (on_boundary,),
        prediction_execution_policy=live_policy,
        compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
        location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
    )[0]
    boundary_payload = _payload(boundary_record)
    assert boundary_payload["prediction_executed_at"] == (  # type: ignore[index]
        information_cutoff + timedelta(microseconds=500_000)
    ).isoformat(timespec="microseconds").replace("+00:00", "Z")

    too_late = replace(
        base,
        execution_mode=PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME,
        prediction_executed_at=information_cutoff + timedelta(microseconds=500_001),
        caller_declared_sealed_at=information_cutoff + timedelta(microseconds=800_000),
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="execution exceeds"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (too_late,),
            prediction_execution_policy=live_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )

    seal_too_late = replace(
        base,
        execution_mode=PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME,
        prediction_executed_at=information_cutoff + timedelta(microseconds=500_000),
        caller_declared_sealed_at=information_cutoff + timedelta(microseconds=1_000_001),
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="seal exceeds"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (seal_too_late,),
            prediction_execution_policy=live_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )

    executed_after_seal = replace(
        base,
        execution_mode=PredictionExecutionModeV02.PROSPECTIVE_LIVE_ISSUE_TIME,
        prediction_executed_at=information_cutoff + timedelta(microseconds=500_000),
        caller_declared_sealed_at=information_cutoff + timedelta(microseconds=499_999),
    )
    with pytest.raises(FH1ScoreBridgeV02Error, match="issue <= executed"):
        issue_sealed_paired_prediction_records_v02(
            fixture.landmark_validation,
            fixture.score_design,
            fixture.repeat_roster,
            (executed_after_seal,),
            prediction_execution_policy=live_policy,
            compute_environment_record_raw=COMPUTE_ENVIRONMENT_RAW,
            location_to_graph_origin_mapping_record_raw=fixture.mapping_raw,
        )
