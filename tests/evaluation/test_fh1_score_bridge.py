from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

import cascade_pinn.evaluation.fh1_score_bridge as score_bridge_module
from cascade_pinn.evaluation.fh1_landmark_risk_set import (
    EligibilityState,
    FH1LandmarkRecord,
    ImmutableIssueTimeRecord,
    IssueTimeCascadeState,
    ProspectiveRulesState,
    ScreenedEvent,
    build_issue_time_snapshot,
    build_landmark_candidate_policy,
    build_landmark_manifest,
    build_screened_event_manifest,
    compose_landmark_record,
    issue_eligibility_assessment,
    issue_issue_time_cascade_assessment,
    issue_prospective_rules_assessment,
)
from cascade_pinn.evaluation.fh1_score_bridge import (
    ARTIFACT_PURPOSE,
    EndpointValidationInput,
    FH1AdmittedEndpointBinding,
    FH1ClusterBrierDiagnostic,
    FH1ScoreBridgeError,
    LandmarkRecordValidationInput,
    LandmarkValidationInput,
    PairedProbabilityValidationInput,
    ProbabilityResultStatus,
    bind_admitted_endpoint,
    build_fh1_score_design,
    build_frozen_algorithmic_repeat_roster,
    build_score_bridge_manifest,
    canonical_probability_binary64_hex,
    issue_paired_probability_record,
    issue_valid_probability,
    materialize_cluster_brier_diagnostic,
    record_failed_probability,
    validate_admitted_endpoint_binding,
    validate_cluster_brier_diagnostic,
    validate_paired_probability_record,
    validate_score_bridge_manifest,
)
from cascade_pinn.evaluation.spillback_endpoint import (
    CandidateEndpointPolicy,
    EndpointState,
    EvidenceFamily,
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

ISSUE_AT = datetime(2026, 8, 30, 1, 0, tzinfo=UTC)
FAMILIES = (
    EvidenceFamily("family-spatial", "chain-camera", "SPATIAL", "1" * 64),
    EvidenceFamily("family-loop", "chain-loop", "LOOP_SENSOR", "2" * 64),
)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _canonical(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def _landmarks(
    specifications: tuple[tuple[str, str, bool], ...],
) -> LandmarkValidationInput:
    policy = build_landmark_candidate_policy(
        policy_id="landmark-policy",
        policy_source_sha256=_digest("landmark-policy"),
    )
    events: list[ScreenedEvent] = []
    records: list[FH1LandmarkRecord] = []
    inputs: list[LandmarkRecordValidationInput] = []
    for event_id, cluster_id, admitted in specifications:
        event = ScreenedEvent(event_id, cluster_id, _digest(f"screen-{event_id}"))
        immutable_record = ImmutableIssueTimeRecord(
            record_id=f"record-{event_id}",
            logical_observation_id=f"logical-{event_id}",
            revision_sequence=0,
            record_sha256=_digest(f"record-{event_id}"),
            measurement_at=ISSUE_AT - timedelta(minutes=4),
            received_at=ISSUE_AT - timedelta(minutes=3),
            available_at=ISSUE_AT - timedelta(minutes=2),
        )
        snapshot = build_issue_time_snapshot(
            event,
            issue_at=ISSUE_AT,
            records=(immutable_record,),
        )
        evidence_ids = (immutable_record.record_id,)
        eligibility = issue_eligibility_assessment(
            snapshot,
            policy,
            state=EligibilityState.ELIGIBLE,
            evidence_record_ids=evidence_ids,
            reason_codes=("ELIGIBLE",),
        )
        issue_state = issue_issue_time_cascade_assessment(
            snapshot,
            policy,
            state=IssueTimeCascadeState.ABSENT,
            evidence_record_ids=evidence_ids,
            reason_codes=("ABSENT_AT_ISSUE",),
        )
        prospective = issue_prospective_rules_assessment(
            snapshot,
            policy,
            state=(ProspectiveRulesState.PASS if admitted else ProspectiveRulesState.FAIL),
            evidence_record_ids=evidence_ids,
            reason_codes=("PROSPECTIVE_RULE",),
        )
        landmark = compose_landmark_record(
            event,
            snapshot,
            policy,
            eligibility_assessment=eligibility,
            issue_time_cascade_assessment=issue_state,
            prospective_rules_assessment=prospective,
        )
        events.append(event)
        records.append(landmark)
        inputs.append(
            LandmarkRecordValidationInput(
                record=landmark,
                screened_event=event,
                snapshot=snapshot,
                policy=policy,
                eligibility_assessment=eligibility,
                issue_time_cascade_assessment=issue_state,
                prospective_rules_assessment=prospective,
            )
        )
    screened_manifest = build_screened_event_manifest(tuple(events))
    landmark_manifest = build_landmark_manifest(screened_manifest, policy, tuple(records))
    return LandmarkValidationInput(
        manifest=landmark_manifest,
        screened_event_manifest=screened_manifest,
        policy=policy,
        record_inputs=tuple(inputs),
    )


def _endpoint_input(
    landmark_validation: LandmarkValidationInput,
    landmark_input: LandmarkRecordValidationInput,
    state: EndpointState,
    *,
    origin_event_id: str | None = None,
    issue_at: datetime = ISSUE_AT,
) -> EndpointValidationInput:
    graph = build_movement_spillback_graph(
        (
            MovementVertex("a", "MOVEMENT", "movement-a", "boundary-a"),
            MovementVertex("b", "MOVEMENT", "movement-b", "boundary-b"),
        ),
        (UpstreamInfluenceArc("a", "b"),),
    )
    origin = issue_event_origin(
        graph,
        event_id=origin_event_id or landmark_input.screened_event.event_id,
        location_id="location-1",
        origin_vertex_ids=("a",),
        evidence_cutoff_at=issue_at - timedelta(minutes=4),
        received_at=issue_at - timedelta(minutes=3),
        available_at=issue_at - timedelta(minutes=2),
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
    if state is EndpointState.YES:
        blocking_by_vertex = {
            "a": (TimeInterval(issue_at, issue_at + timedelta(minutes=10)),),
            "b": (
                TimeInterval(
                    issue_at + timedelta(minutes=1),
                    issue_at + timedelta(minutes=11),
                ),
            ),
        }
        records = tuple(
            VertexFamilyEvidence(
                vertex_id=vertex_id,
                family_id=family.family_id,
                acquisition_chain_id=family.acquisition_chain_id,
                kind=family.kind,
                source_sha256=family.source_sha256,
                coverage_intervals=coverage,
                blocking_intervals=blocking_by_vertex[vertex_id],
            )
            for vertex_id in ("a", "b")
            for family in FAMILIES
        )
    elif state is EndpointState.NO:
        records = tuple(
            VertexFamilyEvidence(
                vertex_id=vertex_id,
                family_id=family.family_id,
                acquisition_chain_id=family.acquisition_chain_id,
                kind=family.kind,
                source_sha256=family.source_sha256,
                coverage_intervals=coverage,
                blocking_intervals=(),
            )
            for vertex_id in ("a", "b")
            for family in FAMILIES
        )
    else:
        records = ()
    evidence = build_spillback_evidence(graph, origin, registry, parameters, records)
    assessment = evaluate_spillback_endpoint(graph, origin, registry, parameters, evidence)
    assert assessment.state is state
    binding = bind_admitted_endpoint(
        landmark_input,
        assessment,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        evidence=evidence,
    )
    return EndpointValidationInput(
        binding=binding,
        landmark_validation=landmark_validation,
        landmark_input=landmark_input,
        assessment=assessment,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        evidence=evidence,
    )


def _design(
    landmarks: LandmarkValidationInput,
    clusters: tuple[tuple[str, str], ...],
    repeats: tuple[str, ...] = ("repeat-1", "repeat-2"),
):
    roster = build_frozen_algorithmic_repeat_roster(
        roster_id="repeat-roster",
        roster_source_sha256=_digest("repeat-roster"),
        repeat_ids=repeats,
    )
    design = build_fh1_score_design(
        design_id="score-design",
        design_source_sha256=_digest("score-design"),
        method_pair_id="method-pair",
        candidate_method_id="candidate",
        comparator_method_id="comparator",
        repeat_roster=roster,
        screened_event_manifest=landmarks.screened_event_manifest,
        landmark_policy=landmarks.policy,
        parent_cluster_city_mapping=clusters,
    )
    return roster, design


def _result(probability: float | None, label: str):
    if probability is None:
        return record_failed_probability(failure_receipt_sha256=_digest(f"failed-{label}"))
    return issue_valid_probability(
        probability_binary64_hex=canonical_probability_binary64_hex(probability),
        prediction_receipt_sha256=_digest(f"prediction-{label}"),
    )


def _issue_paired_for_test(endpoint, design, roster, **kwargs):
    return issue_paired_probability_record(
        endpoint.landmark_validation,
        endpoint.landmark_input,
        endpoint.graph,
        endpoint.origin,
        endpoint.registry,
        endpoint.parameters,
        design,
        roster,
        **kwargs,
    )


def _paired_records(
    endpoint_inputs: tuple[EndpointValidationInput, ...],
    roster,
    design,
    values: dict[tuple[str, str], tuple[float | None, float | None]] | None = None,
):
    records = []
    for endpoint in endpoint_inputs:
        for repeat_id in roster.repeat_ids:
            key = (endpoint.binding.event_id, repeat_id)
            candidate, comparator = (0.5, 0.5) if values is None else values[key]
            candidate_result = _result(candidate, f"candidate-{key}")
            comparator_result = _result(comparator, f"comparator-{key}")
            record = _issue_paired_for_test(
                endpoint,
                design,
                roster,
                repeat_id=repeat_id,
                prediction_issued_at=ISSUE_AT,
                candidate_result=candidate_result,
                comparator_result=comparator_result,
            )
            records.append(
                PairedProbabilityValidationInput(
                    record=record,
                    landmark_validation=endpoint.landmark_validation,
                    landmark_input=endpoint.landmark_input,
                    graph=endpoint.graph,
                    origin=endpoint.origin,
                    registry=endpoint.registry,
                    parameters=endpoint.parameters,
                    score_design=design,
                    repeat_roster=roster,
                    prediction_issued_at=ISSUE_AT,
                    candidate_result=candidate_result,
                    comparator_result=comparator_result,
                )
            )
    return tuple(records)


def _one_event_fixture(state: EndpointState = EndpointState.YES):
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    endpoint = _endpoint_input(landmarks, landmarks.record_inputs[0], state)
    roster, design = _design(landmarks, (("cluster-1", "city-1"),))
    paired = _paired_records((endpoint,), roster, design)
    manifest = build_score_bridge_manifest(
        landmarks,
        design,
        roster,
        (endpoint,),
        paired,
    )
    return landmarks, endpoint, roster, design, paired, manifest


@pytest.mark.parametrize(
    ("value", "expected"),
    [(0.0, "0x0.0p+0"), (0.5, "0x1.0000000000000p-1"), (1.0, "0x1.0000000000000p+0")],
)
def test_probability_binary64_wire_is_exact(value: float, expected: str) -> None:
    assert canonical_probability_binary64_hex(value) == expected
    result = issue_valid_probability(
        probability_binary64_hex=expected,
        prediction_receipt_sha256=_digest(str(value)),
    )
    assert result.probability == value
    assert result.status is ProbabilityResultStatus.VALID


@pytest.mark.parametrize(
    "value",
    ["0x1p-1", "0X1.0000000000000P-1", "nan", "inf", "0x1.0000000000000p+1", "-0x0.0p+0"],
)
def test_noncanonical_or_invalid_probability_fails_closed(value: str) -> None:
    with pytest.raises(FH1ScoreBridgeError):
        issue_valid_probability(
            probability_binary64_hex=value,
            prediction_receipt_sha256=_digest(value),
        )
    with pytest.raises(TypeError):
        canonical_probability_binary64_hex(True)  # type: ignore[arg-type]


def test_repeat_and_design_semantics_are_explicitly_non_authorizing() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    roster, design = _design(landmarks, (("cluster-1", "city-1"),))
    payload = json.loads(design.canonical_json_bytes())
    assert roster.repeat_ids == ("repeat-1", "repeat-2")
    assert payload["repeat_estimand_semantics"] == "RANDOM_ALGORITHMIC_REPEATS"
    assert payload["repeat_estimand_semantics_status"] == "DRAFT_NOT_FROZEN"
    assert payload["ensemble_mean_probability_scoring_permitted"] is False
    assert payload["episode_collapse_rule_status"] == "DRAFT_NOT_FROZEN"
    assert payload["parent_cluster_city_mapping_status"] == "EXTERNAL_BINDING_UNVERIFIED"
    assert set(design.authority_flags.values()) == {False}
    assert "GOVERNANCE_UNKNOWN_RULE_NOT_HARMONIZED" in design.reason_codes
    assert ARTIFACT_PURPOSE in design.canonical_json_bytes().decode("utf-8")


def test_repeat_roster_and_method_pair_are_strict() -> None:
    with pytest.raises(TypeError):
        build_frozen_algorithmic_repeat_roster(
            roster_id="r",
            roster_source_sha256=_digest("r"),
            repeat_ids=["r1"],  # type: ignore[arg-type]
        )
    with pytest.raises(FH1ScoreBridgeError):
        build_frozen_algorithmic_repeat_roster(
            roster_id="r", roster_source_sha256=_digest("r"), repeat_ids=("r1", "r1")
        )
    landmarks = _landmarks((("event-0", "cluster-0", False),))
    roster, _ = _design(landmarks, ())
    with pytest.raises(FH1ScoreBridgeError):
        build_fh1_score_design(
            design_id="d",
            design_source_sha256=_digest("d"),
            method_pair_id="pair",
            candidate_method_id="same",
            comparator_method_id="same",
            repeat_roster=roster,
            screened_event_manifest=landmarks.screened_event_manifest,
            landmark_policy=landmarks.policy,
            parent_cluster_city_mapping=(),
        )


def test_endpoint_binding_recomputes_both_upstream_cores() -> None:
    landmarks, endpoint, *_ = _one_event_fixture()
    assert endpoint.binding.endpoint_state is EndpointState.YES
    assert validate_admitted_endpoint_binding(
        endpoint.binding,
        landmark_input=landmarks.record_inputs[0],
        assessment=endpoint.assessment,
        graph=endpoint.graph,
        origin=endpoint.origin,
        registry=endpoint.registry,
        parameters=endpoint.parameters,
        evidence=endpoint.evidence,
    )
    payload = json.loads(endpoint.binding.canonical_json_bytes())
    assert (
        payload["issue_time_snapshot_sha256"] == landmarks.record_inputs[0].snapshot.snapshot_sha256
    )
    assert payload["landmark_policy_sha256"] == landmarks.policy.policy_sha256


def test_nonadmitted_landmark_cannot_reach_endpoint_scoring() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", False),))
    landmark_input = landmarks.record_inputs[0]
    with pytest.raises(FH1ScoreBridgeError, match="only ADMITTED"):
        _endpoint_input(landmarks, landmark_input, EndpointState.NO)


def test_event_and_issue_time_mismatch_fail_closed() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    with pytest.raises(FH1ScoreBridgeError, match="event ids differ"):
        _endpoint_input(
            landmarks,
            landmarks.record_inputs[0],
            EndpointState.NO,
            origin_event_id="event-other",
        )
    with pytest.raises(FH1ScoreBridgeError, match="issue times differ"):
        _endpoint_input(
            landmarks,
            landmarks.record_inputs[0],
            EndpointState.NO,
            issue_at=ISSUE_AT + timedelta(seconds=1),
        )


def test_full_landmark_recomputation_rejects_self_consistent_tampering() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    landmark = landmarks.record_inputs[0].record
    payload = json.loads(landmark.canonical_json_bytes())
    payload["parent_event_cluster_id"] = "cluster-forged"
    raw = _canonical(payload)
    object.__setattr__(landmark, "_canonical_bytes", raw)
    object.__setattr__(landmark, "_record_sha256", hashlib.sha256(raw).hexdigest())
    assert landmark.parent_event_cluster_id == "cluster-forged"
    with pytest.raises(ValueError, match="deterministic re-evaluation"):
        _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.NO)


def test_full_endpoint_recomputation_rejects_self_consistent_state_tampering() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    endpoint = _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.UNKNOWN)
    payload = json.loads(endpoint.assessment.canonical_json_bytes())
    payload["endpoint_state"] = "NO"
    raw = _canonical(payload)
    object.__setattr__(endpoint.assessment, "_canonical_bytes", raw)
    object.__setattr__(endpoint.assessment, "_assessment_sha256", hashlib.sha256(raw).hexdigest())
    assert endpoint.assessment.state is EndpointState.NO
    with pytest.raises(ValueError, match="deterministic re-evaluation"):
        bind_admitted_endpoint(
            landmarks.record_inputs[0],
            endpoint.assessment,
            graph=endpoint.graph,
            origin=endpoint.origin,
            registry=endpoint.registry,
            parameters=endpoint.parameters,
            evidence=endpoint.evidence,
        )


def test_paired_record_binds_one_information_regime_and_exact_issue_time() -> None:
    landmarks, endpoint, roster, design, paired, _ = _one_event_fixture()
    record = paired[0].record
    payload = json.loads(record.canonical_json_bytes())
    binding = json.loads(endpoint.binding.canonical_json_bytes())
    assert payload["prediction_issued_at"] == binding["issue_at"]
    assert payload["information_regime_sha256"] == binding["information_regime_sha256"]
    expected_issue_time_regime = {
        "endpoint_parameters_sha256": endpoint.parameters.parameters_sha256,
        "graph_sha256": endpoint.graph.graph_sha256,
        "issue_time_snapshot_sha256": landmarks.record_inputs[0].snapshot.snapshot_sha256,
        "landmark_policy_sha256": landmarks.policy.policy_sha256,
        "origin_sha256": endpoint.origin.origin_sha256,
        "registry_sha256": endpoint.registry.registry_sha256,
    }
    assert (
        payload["information_regime_sha256"]
        == hashlib.sha256(_canonical(expected_issue_time_regime)).hexdigest()
    )
    assert "evidence_sha256" not in expected_issue_time_regime
    assert (
        payload["issue_time_snapshot_sha256"] == landmarks.record_inputs[0].snapshot.snapshot_sha256
    )
    candidate = _result(0.4, "candidate-revalidate")
    comparator = _result(0.6, "comparator-revalidate")
    rebuilt = _issue_paired_for_test(
        endpoint,
        design,
        roster,
        repeat_id="repeat-1",
        prediction_issued_at=ISSUE_AT,
        candidate_result=candidate,
        comparator_result=comparator,
    )
    assert validate_paired_probability_record(
        rebuilt,
        landmark_validation=endpoint.landmark_validation,
        landmark_input=endpoint.landmark_input,
        graph=endpoint.graph,
        origin=endpoint.origin,
        registry=endpoint.registry,
        parameters=endpoint.parameters,
        score_design=design,
        repeat_roster=roster,
        repeat_id="repeat-1",
        prediction_issued_at=ISSUE_AT,
        candidate_result=candidate,
        comparator_result=comparator,
    )


def test_prediction_bytes_are_invariant_to_follow_up_endpoint_state() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    endpoints = tuple(
        _endpoint_input(landmarks, landmarks.record_inputs[0], state)
        for state in (EndpointState.YES, EndpointState.NO, EndpointState.UNKNOWN)
    )
    roster, design = _design(landmarks, (("cluster-1", "city-1"),), repeats=("r1",))
    candidate = _result(0.7, "state-invariant-candidate")
    comparator = _result(0.3, "state-invariant-comparator")
    records = tuple(
        _issue_paired_for_test(
            endpoint,
            design,
            roster,
            repeat_id="r1",
            prediction_issued_at=ISSUE_AT,
            candidate_result=candidate,
            comparator_result=comparator,
        )
        for endpoint in endpoints
    )
    assert len({record.canonical_json_bytes() for record in records}) == 1
    wire = json.loads(records[0].canonical_json_bytes())
    forbidden = {
        "endpoint_assessment_sha256",
        "endpoint_binding_sha256",
        "endpoint_state",
        "evidence_sha256",
    }
    assert forbidden.isdisjoint(wire)


def test_manifest_prediction_rows_contain_no_follow_up_outcome_fields() -> None:
    _, _, _, _, _, manifest = _one_event_fixture(EndpointState.YES)
    prediction_row = json.loads(manifest.canonical_json_bytes())["prediction_rows"][0]
    assert {
        "endpoint_assessment_sha256",
        "endpoint_binding_sha256",
        "endpoint_state",
        "evidence_sha256",
    }.isdisjoint(prediction_row)


def test_brier_truth_is_joined_only_from_endpoint_rows() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    endpoint_yes = _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.YES)
    endpoint_no = _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.NO)
    roster, design = _design(landmarks, (("cluster-1", "city-1"),), repeats=("r1",))
    paired = _paired_records(
        (endpoint_yes,),
        roster,
        design,
        {("event-1", "r1"): (0.8, 0.2)},
    )
    yes_manifest = build_score_bridge_manifest(landmarks, design, roster, (endpoint_yes,), paired)
    no_manifest = build_score_bridge_manifest(landmarks, design, roster, (endpoint_no,), paired)
    yes_score = materialize_cluster_brier_diagnostic(
        yes_manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint_yes,),
        paired_probability_inputs=paired,
    )
    no_score = materialize_cluster_brier_diagnostic(
        no_manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint_no,),
        paired_probability_inputs=paired,
    )
    assert float.fromhex(yes_score.cluster_rows[0]["candidate_brier_binary64_hex"]) == (
        pytest.approx(0.04)
    )
    assert float.fromhex(no_score.cluster_rows[0]["candidate_brier_binary64_hex"]) == (
        pytest.approx(0.64)
    )


def test_prediction_time_repeat_and_receipts_fail_closed() -> None:
    _, endpoint, roster, design, *_ = _one_event_fixture()
    candidate = _result(0.2, "candidate")
    comparator = _result(0.8, "comparator")
    with pytest.raises(FH1ScoreBridgeError, match="prediction_issued_at"):
        _issue_paired_for_test(
            endpoint,
            design,
            roster,
            repeat_id="repeat-1",
            prediction_issued_at=ISSUE_AT + timedelta(microseconds=1),
            candidate_result=candidate,
            comparator_result=comparator,
        )
    with pytest.raises(FH1ScoreBridgeError, match="outside the exact roster"):
        _issue_paired_for_test(
            endpoint,
            design,
            roster,
            repeat_id="repeat-x",
            prediction_issued_at=ISSUE_AT,
            candidate_result=candidate,
            comparator_result=comparator,
        )
    with pytest.raises(FH1ScoreBridgeError, match="share one result receipt"):
        _issue_paired_for_test(
            endpoint,
            design,
            roster,
            repeat_id="repeat-1",
            prediction_issued_at=ISSUE_AT,
            candidate_result=candidate,
            comparator_result=candidate,
        )


def test_manifest_requires_exact_admitted_times_repeat_cartesian_product() -> None:
    landmarks, endpoint, roster, design, paired, _ = _one_event_fixture()
    with pytest.raises(FH1ScoreBridgeError, match="exactly cover"):
        build_score_bridge_manifest(
            landmarks,
            design,
            roster,
            (endpoint,),
            paired[:-1],
        )
    with pytest.raises(FH1ScoreBridgeError, match="endpoint bindings must equal"):
        build_score_bridge_manifest(landmarks, design, roster, (), ())
    with pytest.raises(FH1ScoreBridgeError, match="duplicate"):
        build_score_bridge_manifest(
            landmarks,
            design,
            roster,
            (endpoint, endpoint),
            paired,
        )


def test_manifest_revalidates_complete_master_screened_roster() -> None:
    landmarks, endpoint, roster, design, paired, _ = _one_event_fixture()
    wrong_bundle = replace(landmarks, record_inputs=())
    with pytest.raises(ValueError):
        build_score_bridge_manifest(
            wrong_bundle,
            design,
            roster,
            (endpoint,),
            paired,
        )


def test_endpoint_bespoke_landmark_master_is_rejected() -> None:
    main = _landmarks((("event-1", "cluster-1", True), ("event-2", "cluster-2", True)))
    alternate = _landmarks((("event-1", "cluster-1", True), ("event-2", "cluster-2", False)))
    endpoints = (
        _endpoint_input(main, main.record_inputs[0], EndpointState.NO),
        _endpoint_input(main, main.record_inputs[1], EndpointState.NO),
    )
    roster, design = _design(main, (("cluster-1", "city-1"), ("cluster-2", "city-2")))
    paired = _paired_records(endpoints, roster, design)
    bespoke = replace(
        endpoints[0],
        landmark_validation=alternate,
        landmark_input=alternate.record_inputs[0],
    )
    with pytest.raises(FH1ScoreBridgeError, match="different landmark master context"):
        build_score_bridge_manifest(
            main,
            design,
            roster,
            (bespoke, endpoints[1]),
            paired,
        )


def test_manifest_recomputation_counts_are_linear_in_events_and_cells(monkeypatch) -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True), ("event-2", "cluster-2", True)))
    endpoints = (
        _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.NO),
        _endpoint_input(landmarks, landmarks.record_inputs[1], EndpointState.YES),
    )
    roster, design = _design(landmarks, (("cluster-1", "city-1"), ("cluster-2", "city-2")))
    paired = _paired_records(endpoints, roster, design)
    calls = {"landmark_manifest": 0, "endpoint": 0}
    original_landmark = score_bridge_module.validate_landmark_manifest
    original_endpoint = score_bridge_module.validate_spillback_assessment

    def counted_landmark(*args, **kwargs):
        calls["landmark_manifest"] += 1
        return original_landmark(*args, **kwargs)

    def counted_endpoint(*args, **kwargs):
        calls["endpoint"] += 1
        return original_endpoint(*args, **kwargs)

    monkeypatch.setattr(score_bridge_module, "validate_landmark_manifest", counted_landmark)
    monkeypatch.setattr(score_bridge_module, "validate_spillback_assessment", counted_endpoint)
    build_score_bridge_manifest(landmarks, design, roster, endpoints, paired)
    assert calls == {"landmark_manifest": 1, "endpoint": len(endpoints)}


def test_score_design_cannot_be_reused_with_a_different_screened_master() -> None:
    first = _landmarks((("event-1", "cluster-1", True),))
    _, design = _design(first, (("cluster-1", "city-1"),))
    second = _landmarks((("event-2", "cluster-1", True),))
    endpoint = _endpoint_input(second, second.record_inputs[0], EndpointState.NO)
    roster = build_frozen_algorithmic_repeat_roster(
        roster_id="repeat-roster",
        roster_source_sha256=_digest("repeat-roster"),
        repeat_ids=("repeat-1", "repeat-2"),
    )
    with pytest.raises(FH1ScoreBridgeError, match="different landmark master roster"):
        _issue_paired_for_test(
            endpoint,
            design,
            roster,
            repeat_id="repeat-1",
            prediction_issued_at=ISSUE_AT,
            candidate_result=_result(0.2, "master-candidate"),
            comparator_result=_result(0.8, "master-comparator"),
        )


def test_manifest_recomputes_paired_record_and_rejects_method_swap() -> None:
    landmarks, endpoint, roster, design, paired, _ = _one_event_fixture()
    paired_input = paired[0]
    payload = json.loads(paired_input.record.canonical_json_bytes())
    payload["candidate"], payload["comparator"] = payload["comparator"], payload["candidate"]
    raw = _canonical(payload)
    object.__setattr__(paired_input.record, "_canonical_bytes", raw)
    object.__setattr__(paired_input.record, "_record_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(FH1ScoreBridgeError, match="deterministic re-evaluation"):
        build_score_bridge_manifest(
            landmarks,
            design,
            roster,
            (endpoint,),
            paired,
        )


def test_one_attempt_receipt_cannot_impersonate_two_repeats() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    endpoint = _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.NO)
    roster, design = _design(landmarks, (("cluster-1", "city-1"),))
    candidate = _result(0.2, "shared-candidate")
    comparator_results = (_result(0.8, "c1"), _result(0.8, "c2"))
    paired_inputs = []
    for repeat_id, comparator in zip(roster.repeat_ids, comparator_results, strict=True):
        record = _issue_paired_for_test(
            endpoint,
            design,
            roster,
            repeat_id=repeat_id,
            prediction_issued_at=ISSUE_AT,
            candidate_result=candidate,
            comparator_result=comparator,
        )
        paired_inputs.append(
            PairedProbabilityValidationInput(
                record=record,
                landmark_validation=endpoint.landmark_validation,
                landmark_input=endpoint.landmark_input,
                graph=endpoint.graph,
                origin=endpoint.origin,
                registry=endpoint.registry,
                parameters=endpoint.parameters,
                score_design=design,
                repeat_roster=roster,
                prediction_issued_at=ISSUE_AT,
                candidate_result=candidate,
                comparator_result=comparator,
            )
        )
    with pytest.raises(FH1ScoreBridgeError, match="cannot represent multiple"):
        build_score_bridge_manifest(
            landmarks,
            design,
            roster,
            (endpoint,),
            tuple(paired_inputs),
        )


def test_city_mapping_must_exactly_cover_admitted_clusters() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True),))
    endpoint = _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.NO)
    roster, design = _design(landmarks, ())
    with pytest.raises(FH1ScoreBridgeError, match="absent from the design city mapping"):
        _paired_records((endpoint,), roster, design)


def test_zero_admitted_events_are_auditable_but_not_scorable() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", False),))
    roster, design = _design(landmarks, ())
    manifest = build_score_bridge_manifest(landmarks, design, roster, (), ())
    assert manifest.counts["admitted_event_count"] == 0
    assert manifest.counts["paired_prediction_record_count"] == 0
    with pytest.raises(FH1ScoreBridgeError, match="zero admitted"):
        materialize_cluster_brier_diagnostic(
            manifest,
            landmark_input=landmarks,
            score_design=design,
            repeat_roster=roster,
            endpoint_inputs=(),
            paired_probability_inputs=(),
        )


def test_unknown_retains_full_denominator_and_blocks_entire_materializer() -> None:
    landmarks, endpoint, roster, design, paired, manifest = _one_event_fixture(
        EndpointState.UNKNOWN
    )
    assert manifest.counts["admitted_event_count"] == 1
    assert manifest.counts["endpoint_state_counts"] == {"YES": 0, "NO": 0, "UNKNOWN": 1}
    assert manifest.counts["paired_prediction_record_count"] == 2
    assert manifest.brier_materialization_eligible is False
    with pytest.raises(FH1ScoreBridgeError, match="UNKNOWN endpoints retain the denominator"):
        materialize_cluster_brier_diagnostic(
            manifest,
            landmark_input=landmarks,
            score_design=design,
            repeat_roster=roster,
            endpoint_inputs=(endpoint,),
            paired_probability_inputs=paired,
        )


def test_binary_diagnostic_collapses_repeat_event_and_parent_cluster_once() -> None:
    landmarks = _landmarks(
        (
            ("event-1", "cluster-a", True),
            ("event-2", "cluster-a", True),
            ("event-3", "cluster-b", True),
        )
    )
    endpoints = (
        _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.YES),
        _endpoint_input(landmarks, landmarks.record_inputs[1], EndpointState.YES),
        _endpoint_input(landmarks, landmarks.record_inputs[2], EndpointState.NO),
    )
    roster, design = _design(landmarks, (("cluster-a", "city-1"), ("cluster-b", "city-2")))
    values = {
        ("event-1", "repeat-1"): (1.0, 0.0),
        ("event-1", "repeat-2"): (0.0, 0.0),
        ("event-2", "repeat-1"): (1.0, 0.0),
        ("event-2", "repeat-2"): (1.0, 0.0),
        ("event-3", "repeat-1"): (None, 0.0),
        ("event-3", "repeat-2"): (0.0, 0.0),
    }
    paired = _paired_records(endpoints, roster, design, values)
    manifest = build_score_bridge_manifest(
        landmarks,
        design,
        roster,
        endpoints,
        paired,
    )
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=endpoints,
        paired_probability_inputs=paired,
    )
    rows = diagnostic.cluster_rows
    assert len(rows) == 2
    assert float.fromhex(rows[0]["candidate_brier_binary64_hex"]) == 0.25
    assert float.fromhex(rows[1]["candidate_brier_binary64_hex"]) == 0.5
    assert rows[1]["candidate_failure_count"] == 1
    assert rows[1]["candidate_only_failure_count"] == 1
    assert rows[1]["joint_failure_count"] == 0
    assert rows[0]["city_id"] == "city-1"
    summary = diagnostic.summary
    assert float.fromhex(summary["candidate_brier_cluster_equal_binary64_hex"]) == 0.375
    assert float.fromhex(summary["comparator_brier_cluster_equal_binary64_hex"]) == 0.5
    assert float.fromhex(summary["candidate_minus_comparator_cluster_equal_binary64_hex"]) == -0.125
    assert summary["admitted_event_count"] == 3
    assert summary["paired_attempt_count"] == 6
    assert diagnostic.establishes_scientific_evidence_by_itself is False
    assert (
        json.loads(diagnostic.canonical_json_bytes())["aggregation"]["raw_repeat_input_compatible"]
        is False
    )
    assert validate_cluster_brier_diagnostic(
        diagnostic,
        score_bridge_manifest=manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=endpoints,
        paired_probability_inputs=paired,
    )


def test_city_rows_preserve_opposite_directions_and_distinct_equal_city_weighting() -> None:
    landmarks = _landmarks(
        (
            ("event-a", "cluster-a", True),
            ("event-b", "cluster-b", True),
            ("event-c", "cluster-c", True),
            ("event-d", "cluster-d", True),
        )
    )
    endpoints = tuple(
        _endpoint_input(landmarks, landmark, EndpointState.YES)
        for landmark in landmarks.record_inputs
    )
    roster, design = _design(
        landmarks,
        (
            ("cluster-a", "city-1"),
            ("cluster-b", "city-2"),
            ("cluster-c", "city-2"),
            ("cluster-d", "city-2"),
        ),
    )
    values = {
        (event_id, repeat_id): (1.0 if event_id == "event-a" else 0.0, 0.5)
        for event_id in ("event-a", "event-b", "event-c", "event-d")
        for repeat_id in roster.repeat_ids
    }
    paired = _paired_records(endpoints, roster, design, values)
    manifest = build_score_bridge_manifest(landmarks, design, roster, endpoints, paired)
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=endpoints,
        paired_probability_inputs=paired,
    )

    city_rows = diagnostic.city_rows
    assert [row["city_id"] for row in city_rows] == ["city-1", "city-2"]
    assert [row["parent_event_cluster_count"] for row in city_rows] == [1, 3]
    assert [row["candidate_relative_direction"] for row in city_rows] == [
        "BENEFIT",
        "HARM",
    ]
    assert (
        float.fromhex(city_rows[0]["candidate_minus_comparator_parent_cluster_equal_binary64_hex"])
        == -0.25
    )
    assert (
        float.fromhex(city_rows[1]["candidate_minus_comparator_parent_cluster_equal_binary64_hex"])
        == 0.75
    )
    assert all(row["candidate_failure_count"] == 0 for row in city_rows)
    assert all(row["candidate_only_failure_count"] == 0 for row in city_rows)
    assert all(row["comparator_failure_count"] == 0 for row in city_rows)
    assert all(row["comparator_only_failure_count"] == 0 for row in city_rows)
    assert all(row["joint_failure_count"] == 0 for row in city_rows)

    summary = diagnostic.summary
    assert float.fromhex(summary["candidate_brier_cluster_equal_binary64_hex"]) == 0.75
    assert float.fromhex(summary["candidate_brier_cross_city_equal_binary64_hex"]) == 0.5
    assert float.fromhex(summary["candidate_minus_comparator_cluster_equal_binary64_hex"]) == 0.5
    assert (
        float.fromhex(summary["candidate_minus_comparator_cross_city_equal_binary64_hex"]) == 0.25
    )
    assert summary["benefit_city_count"] == 1
    assert summary["harm_city_count"] == 1
    assert summary["tie_city_count"] == 0
    assert summary["opposite_nonzero_city_directions_present"] is True
    payload = json.loads(diagnostic.canonical_json_bytes())
    assert payload["aggregation"]["city_specific_descriptive_rows_primary"] is True
    assert payload["aggregation"]["cross_city_pooling_rule_status"] == "NOT_FROZEN"
    assert payload["aggregation"]["cross_city_inference_authorized"] is False
    assert payload["aggregation"]["pooled_summary_can_override_city_specific_rows"] is False
    assert payload["aggregation"]["reported_loss_label"] == "FAILURE_PENALIZED_BRIER_LOSS"
    assert payload["aggregation"]["valid_prediction_loss"] == "BINARY_BRIER_LOSS"
    assert payload["aggregation"]["failed_prediction_loss"] == "PRESPECIFIED_MAXIMUM_LOSS_ONE"

    payload["city_rows"][0]["candidate_brier_parent_cluster_equal_binary64_hex"] = (0.25).hex()
    payload["city_rows"][0]["candidate_minus_comparator_parent_cluster_equal_binary64_hex"] = (
        0.0
    ).hex()
    payload["city_rows"][0]["candidate_relative_direction"] = "TIE"
    raw = _canonical(payload)
    object.__setattr__(diagnostic, "_canonical_bytes", raw)
    object.__setattr__(diagnostic, "_diagnostic_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(FH1ScoreBridgeError, match="city Brier rows drifted"):
        _ = diagnostic.city_rows


def test_single_city_cross_city_summary_matches_parent_cluster_summary() -> None:
    landmarks, endpoint, roster, design, paired, manifest = _one_event_fixture()
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint,),
        paired_probability_inputs=paired,
    )
    city_row = diagnostic.city_rows[0]
    summary = diagnostic.summary
    assert city_row["city_id"] == "city-1"
    assert city_row["parent_event_cluster_count"] == 1
    assert city_row["admitted_event_count"] == 1
    assert summary["city_count"] == 1
    assert (
        summary["candidate_brier_cross_city_equal_binary64_hex"]
        == summary["candidate_brier_cluster_equal_binary64_hex"]
    )
    assert (
        summary["candidate_minus_comparator_cross_city_equal_binary64_hex"]
        == summary["candidate_minus_comparator_cluster_equal_binary64_hex"]
    )
    assert summary["opposite_nonzero_city_directions_present"] is False


def test_failed_prediction_scores_one_only_after_binary_truth_exists() -> None:
    landmarks, endpoint, roster, design, _, _ = _one_event_fixture(EndpointState.NO)
    paired = _paired_records(
        (endpoint,),
        roster,
        design,
        {
            ("event-1", "repeat-1"): (None, 0.0),
            ("event-1", "repeat-2"): (None, 0.0),
        },
    )
    manifest = build_score_bridge_manifest(landmarks, design, roster, (endpoint,), paired)
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint,),
        paired_probability_inputs=paired,
    )
    assert float.fromhex(diagnostic.cluster_rows[0]["candidate_brier_binary64_hex"]) == 1.0
    assert diagnostic.cluster_rows[0]["candidate_failure_count"] == 2
    assert diagnostic.city_rows[0]["candidate_failure_count"] == 2
    assert diagnostic.city_rows[0]["candidate_only_failure_count"] == 2


def test_joint_failure_keeps_both_failure_counts_and_zero_joint_contrast() -> None:
    landmarks, endpoint, roster, design, _, _ = _one_event_fixture(EndpointState.NO)
    paired = _paired_records(
        (endpoint,),
        roster,
        design,
        {
            ("event-1", "repeat-1"): (None, 0.0),
            ("event-1", "repeat-2"): (None, None),
        },
    )
    manifest = build_score_bridge_manifest(landmarks, design, roster, (endpoint,), paired)
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint,),
        paired_probability_inputs=paired,
    )
    row = diagnostic.cluster_rows[0]
    assert float.fromhex(row["candidate_brier_binary64_hex"]) == 1.0
    assert float.fromhex(row["comparator_brier_binary64_hex"]) == 0.5
    assert row["candidate_failure_count"] == 2
    assert row["comparator_failure_count"] == 1
    assert row["candidate_only_failure_count"] == 1
    assert row["comparator_only_failure_count"] == 0
    assert row["joint_failure_count"] == 1
    assert diagnostic.summary["joint_failure_count"] == 1


def test_repeat_losses_are_averaged_instead_of_ensemble_mean_probability() -> None:
    landmarks, endpoint, roster, design, _, _ = _one_event_fixture(EndpointState.YES)
    paired = _paired_records(
        (endpoint,),
        roster,
        design,
        {
            ("event-1", "repeat-1"): (0.1, 0.5),
            ("event-1", "repeat-2"): (0.9, 0.5),
        },
    )
    manifest = build_score_bridge_manifest(landmarks, design, roster, (endpoint,), paired)
    assert manifest.brier_materialization_eligible is True
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint,),
        paired_probability_inputs=paired,
    )
    observed = float.fromhex(diagnostic.cluster_rows[0]["candidate_brier_binary64_hex"])
    assert observed == pytest.approx(0.41)
    assert observed != pytest.approx((0.5 - 1.0) ** 2)


def test_manifest_is_deterministic_under_input_permutation() -> None:
    landmarks = _landmarks((("event-1", "cluster-1", True), ("event-2", "cluster-2", True)))
    endpoints = (
        _endpoint_input(landmarks, landmarks.record_inputs[0], EndpointState.NO),
        _endpoint_input(landmarks, landmarks.record_inputs[1], EndpointState.YES),
    )
    roster, design = _design(landmarks, (("cluster-1", "city-1"), ("cluster-2", "city-2")))
    paired = _paired_records(endpoints, roster, design)
    first = build_score_bridge_manifest(landmarks, design, roster, endpoints, paired)
    second = build_score_bridge_manifest(
        landmarks,
        design,
        roster,
        tuple(reversed(endpoints)),
        tuple(reversed(paired)),
    )
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert validate_score_bridge_manifest(
        first,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=endpoints,
        paired_probability_inputs=paired,
    )


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("counts", "admitted_event_count"), True),
        (("counts", "endpoint_state_counts", "YES"), 1.0),
        (("brier_materialization", "materialized"), 0),
    ],
)
def test_manifest_rejects_numeric_boolean_aliases_after_digest_recomputation(
    path: tuple[str, ...], replacement: object
) -> None:
    _, _, _, _, _, manifest = _one_event_fixture()
    payload = json.loads(manifest.canonical_json_bytes())
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = replacement
    raw = _canonical(payload)
    object.__setattr__(manifest, "_canonical_bytes", raw)
    object.__setattr__(manifest, "_manifest_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(TypeError, match="must be an exact"):
        _ = manifest.counts


def test_cartesian_roster_cap_is_checked_before_set_materialization(monkeypatch) -> None:
    landmarks, endpoint, roster, design, _, _ = _one_event_fixture()
    monkeypatch.setattr(score_bridge_module, "MAX_PAIRED_RECORDS", 1)
    with pytest.raises(FH1ScoreBridgeError, match="Cartesian roster cap exceeded"):
        build_score_bridge_manifest(
            landmarks,
            design,
            roster,
            (endpoint,),
            (),
        )


def test_manifest_raw_byte_cap_rejects_before_json_parse(monkeypatch) -> None:
    _, _, _, _, _, manifest = _one_event_fixture()
    raw = manifest.canonical_json_bytes()
    monkeypatch.setattr(
        score_bridge_module, "MAX_SCORE_BRIDGE_MANIFEST_CANONICAL_BYTES", len(raw) - 1
    )

    def forbidden_parse(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("oversized manifest reached json.loads")

    monkeypatch.setattr(score_bridge_module.json, "loads", forbidden_parse)
    with pytest.raises(FH1ScoreBridgeError, match="canonical byte cap exceeded"):
        _ = manifest.counts


@pytest.mark.parametrize("mutation", ["missing", "extra", "duplicate"])
def test_manifest_linear_cartesian_closure_rejects_roster_drift(mutation: str) -> None:
    _, _, _, _, _, manifest = _one_event_fixture()
    payload = json.loads(manifest.canonical_json_bytes())
    if mutation == "missing":
        payload["prediction_rows"].pop()
        expected_message = "exact Cartesian roster"
    elif mutation == "extra":
        extra = dict(payload["prediction_rows"][-1])
        extra["repeat_id"] = "repeat-3"
        payload["prediction_rows"].append(extra)
        expected_message = "exact Cartesian roster"
    else:
        payload["prediction_rows"][1] = dict(payload["prediction_rows"][0])
        expected_message = "not unique and canonical"
    raw = _canonical(payload)
    object.__setattr__(manifest, "_canonical_bytes", raw)
    object.__setattr__(manifest, "_manifest_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(FH1ScoreBridgeError, match=expected_message):
        _ = manifest.counts


def test_landmark_master_cap_rejects_before_record_recomputation(monkeypatch) -> None:
    landmarks, endpoint, roster, design, paired, _ = _one_event_fixture()
    monkeypatch.setattr(score_bridge_module, "MAX_LANDMARK_MASTER_EVENTS", 0)

    def forbidden_recomputation(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("oversized master reached landmark-record recomputation")

    monkeypatch.setattr(score_bridge_module, "validate_landmark_record", forbidden_recomputation)
    with pytest.raises(FH1ScoreBridgeError, match="landmark master event cap exceeded"):
        build_score_bridge_manifest(
            landmarks,
            design,
            roster,
            (endpoint,),
            paired,
        )


@pytest.mark.parametrize(
    ("endpoint_inputs", "paired_inputs", "message"),
    [
        ([], (), "endpoint_inputs must be an immutable tuple"),
        ((), [], "paired_probability_inputs must be an immutable tuple"),
    ],
)
def test_bridge_collection_types_fail_before_master_recomputation(
    monkeypatch,
    endpoint_inputs: object,
    paired_inputs: object,
    message: str,
) -> None:
    landmarks, _, roster, design, _, _ = _one_event_fixture()

    def forbidden_recomputation(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("invalid collection reached landmark-record recomputation")

    monkeypatch.setattr(score_bridge_module, "validate_landmark_record", forbidden_recomputation)
    with pytest.raises(TypeError, match=message):
        build_score_bridge_manifest(
            landmarks,
            design,
            roster,
            endpoint_inputs,  # type: ignore[arg-type]
            paired_inputs,  # type: ignore[arg-type]
        )


def test_diagnostic_aggregation_rejects_integer_as_boolean() -> None:
    landmarks, endpoint, roster, design, paired, manifest = _one_event_fixture()
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint,),
        paired_probability_inputs=paired,
    )
    payload = json.loads(diagnostic.canonical_json_bytes())
    payload["aggregation"]["raw_repeat_input_compatible"] = 0
    raw = _canonical(payload)
    object.__setattr__(diagnostic, "_canonical_bytes", raw)
    object.__setattr__(diagnostic, "_diagnostic_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(TypeError, match="must be an exact Boolean"):
        _ = diagnostic.summary


@pytest.mark.parametrize(
    "path",
    [
        ("cluster_rows", 0, "candidate_minus_comparator_binary64_hex"),
        (
            "city_rows",
            0,
            "candidate_minus_comparator_parent_cluster_equal_binary64_hex",
        ),
        ("summary", "candidate_minus_comparator_cross_city_equal_binary64_hex"),
    ],
)
def test_diagnostic_score_fields_reject_negative_zero(path: tuple[str | int, ...]) -> None:
    landmarks, endpoint, roster, design, paired, manifest = _one_event_fixture()
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint,),
        paired_probability_inputs=paired,
    )
    payload = json.loads(diagnostic.canonical_json_bytes())
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = "-0x0.0p+0"
    raw = _canonical(payload)
    object.__setattr__(diagnostic, "_canonical_bytes", raw)
    object.__setattr__(diagnostic, "_diagnostic_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(FH1ScoreBridgeError, match="cannot be negative zero"):
        _ = diagnostic.summary


def test_manifest_and_diagnostic_tampering_fail_with_recomputed_digest() -> None:
    landmarks, endpoint, roster, design, paired, manifest = _one_event_fixture()
    payload = json.loads(manifest.canonical_json_bytes())
    payload["counts"]["admitted_event_count"] = 7
    raw = _canonical(payload)
    object.__setattr__(manifest, "_canonical_bytes", raw)
    object.__setattr__(manifest, "_manifest_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(FH1ScoreBridgeError, match="counts drifted"):
        _ = manifest.counts

    landmarks, endpoint, roster, design, paired, manifest = _one_event_fixture()
    diagnostic = materialize_cluster_brier_diagnostic(
        manifest,
        landmark_input=landmarks,
        score_design=design,
        repeat_roster=roster,
        endpoint_inputs=(endpoint,),
        paired_probability_inputs=paired,
    )
    payload = json.loads(diagnostic.canonical_json_bytes())
    payload["inference"]["p_value"] = 0.01
    raw = _canonical(payload)
    object.__setattr__(diagnostic, "_canonical_bytes", raw)
    object.__setattr__(diagnostic, "_diagnostic_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(FH1ScoreBridgeError, match="cannot carry inference"):
        _ = diagnostic.summary


def test_factory_only_immutability_and_explicit_states() -> None:
    with pytest.raises(TypeError):
        FH1AdmittedEndpointBinding()
    with pytest.raises(TypeError):
        FH1ClusterBrierDiagnostic()
    landmarks, _, _, _, _, manifest = _one_event_fixture()
    with pytest.raises((TypeError, AttributeError)):
        replace(manifest)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        bool(ProbabilityResultStatus.VALID)
    assert set(manifest.authority_flags.values()) == {False}
    assert landmarks.manifest.counts["primary_risk_set_event_count"] == 1
