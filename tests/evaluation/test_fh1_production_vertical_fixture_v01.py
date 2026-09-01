from __future__ import annotations

import ast
import hashlib
import inspect
import json
import math
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

import cascade_pinn.evaluation.fh1_production_vertical_fixture_v01 as fixture_module
from cascade_pinn.evaluation.fh1_event_ascertainment import (
    EventScreeningDecision,
    FrozenLocationUnitKind,
    ParentClusterBasis,
    ParentClusterBasisKind,
    assign_parent_event_cluster,
    build_fh1_source_screened_roster_bridge,
)
from cascade_pinn.evaluation.fh1_landmark_risk_set import (
    IssueTimeCascadeState,
    ProspectiveRulesState,
)
from cascade_pinn.evaluation.fh1_landmark_risk_set_v02 import (
    build_issue_time_snapshot_selection_receipt_v02,
    build_landmark_manifest_v02,
    compose_landmark_record_v02,
    issue_screening_eligibility_assessment_v02,
)
from cascade_pinn.evaluation.fh1_production_vertical_fixture_v01 import (
    FH1ProductionVerticalFixtureInputV01,
    FutureEndpointPlanRowV01,
    IssueTimeRoadNetworkContextV01,
    build_fh1_production_vertical_fixture_v01,
    validate_fh1_production_vertical_fixture_v01,
)
from cascade_pinn.evaluation.fh1_production_vertical_forecast_fixture_v01 import (
    build_issue_time_forecast_plan_v01,
)
from cascade_pinn.evaluation.fh1_score_bridge import (
    ProbabilityResultStatus,
    build_fh1_score_design,
    build_frozen_algorithmic_repeat_roster,
)
from cascade_pinn.evaluation.fh1_score_bridge_v02 import (
    FH1ScoreBridgeV02Error,
    LandmarkRecordValidationInputV02,
    LandmarkValidationInputV02,
    LocationToGraphOriginMappingInputV02,
    PredictionExecutionModeV02,
    build_location_to_graph_origin_mapping_record_raw_v02,
    build_prediction_execution_policy_v02,
)
from cascade_pinn.evaluation.spillback_endpoint import (
    CandidateEndpointPolicy,
    EndpointState,
    EvidenceFamily,
    MovementVertex,
    UpstreamInfluenceArc,
    build_endpoint_parameters,
    build_evidence_family_registry,
    build_movement_spillback_graph,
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
    ASSIGNMENT_POLICY_SHA,
    EVENT_AT,
    MAP_A,
    _foundation,
    _origin,
    _Revision,
    _sha,
    _tau,
)

SCORE_ENVIRONMENT_RAW = b'{"machine_id":"vertical-smoke","role":"score-software-test"}\n'
INFERENCE_ENVIRONMENT_RAW = b'{"machine_id":"vertical-smoke","role":"inference-software-test"}\n'
FORECAST_PLAN_SOURCE_RAW = (
    b'{"fixture_id":"vertical-followup-free-interface-v01",'
    b'"probability_seed_sha256":"0000000000000000000000000000000000000000000000000000000000000000",'
    b'"schema_version":"FH1-PRODUCTION-VERTICAL-FORECAST-SOURCE-v0.1",'
    b'"source_kind":"ISSUE_TIME_SYNTHETIC_TRAFFIC_FORECAST_PARAMETERS"}\n'
)
ANALYSIS_PLAN_RAW = b'{"plan_id":"vertical-two-cluster-software-smoke-v01"}\n'
INFERENCE_SOURCE_RAW = b"fh1-finite-cluster-inference-public-source-test-binding\n"


def _payload(artifact: object) -> dict[str, object]:
    return json.loads(artifact.canonical_json_bytes())  # type: ignore[attr-defined, no-any-return]


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value[:-1] + "+00:00").astimezone(UTC)


def _two_cluster_foundation():
    event_ids = tuple(f"event-{index:02d}" for index in range(1, 8))
    foundation = _foundation(
        {
            event_id: (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=20 + index),
                    location_id=f"directed-link-{event_id}",
                    map_sha=MAP_A,
                ),
            )
            for index, event_id in enumerate(event_ids)
        },
        event_times={
            event_id: EVENT_AT + timedelta(minutes=index)
            for index, event_id in enumerate(event_ids)
        },
    )
    selected_by_id = {
        row.logical_event_id: row for row in foundation.index.versions if row.revision_sequence == 0
    }
    assignment_by_event = []
    for index, event_id in enumerate(event_ids):
        selected = selected_by_id[event_id]
        cluster_id = "parent-cluster-a" if index < 3 else "parent-cluster-b"
        assignment_by_event.append(
            assign_parent_event_cluster(
                foundation.source,
                foundation.census,
                foundation.index,
                logical_event_id=event_id,
                city_id="city-a",
                network_or_map_version_sha256=MAP_A,
                frozen_location_reference_id=f"directed-link-{event_id}",
                location_unit_kind=FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
                parent_event_cluster_id=cluster_id,
                assignment_policy_sha256=ASSIGNMENT_POLICY_SHA,
                cluster_basis=ParentClusterBasis(
                    kind=ParentClusterBasisKind.SAME_OPERATIONAL_EPISODE,
                    basis_reference_id=f"episode-{cluster_id}",
                    selected_source_event_version_sha256=selected.entry_sha256,
                ),
            )
        )
    assignments = tuple(assignment_by_event)
    source_bridge = build_fh1_source_screened_roster_bridge(
        foundation.source,
        foundation.census,
        foundation.index,
        foundation.policy,
        foundation.latest_receipts,
        assignments,
    )
    return replace(foundation, assignments=assignments, source_bridge=source_bridge), event_ids


def _fixture_inputs() -> FH1ProductionVerticalFixtureInputV01:
    foundation, event_ids = _two_cluster_foundation()
    origin_bridge = _origin(foundation, tau0=_tau(120))
    universe = _source_records(foundation)
    landmark_policy = _policy()
    landmark_inputs: list[LandmarkRecordValidationInputV02] = []
    records = []
    for event_id in event_ids:
        event = _event(foundation, event_id)
        eligibility = issue_screening_eligibility_assessment_v02(
            origin_bridge,
            event_id=event_id,
        )
        selection = build_issue_time_snapshot_selection_receipt_v02(
            event,
            eligibility,
            foundation.index,
            universe,
        )
        context = _EligibleContext(
            foundation,
            origin_bridge,
            event,
            eligibility,
            universe,
            selection,
            landmark_policy,
        )
        issue = _issue_assessment(context, IssueTimeCascadeState.ABSENT)
        prospective = _prospective_assessment(context, ProspectiveRulesState.PASS)
        record = compose_landmark_record_v02(
            event,
            origin_bridge,
            landmark_policy,
            screening_eligibility_assessment=eligibility,
            snapshot_selection_receipt=selection,
            issue_time_cascade_assessment=issue,
            prospective_rules_assessment=prospective,
        )
        records.append(record)
        landmark_inputs.append(
            LandmarkRecordValidationInputV02(
                record=record,
                screened_event=event,
                screening_eligibility_assessment=eligibility,
                snapshot_selection_receipt=selection,
                event_source_index=foundation.index,
                record_universe=universe,
                issue_time_cascade_assessment=issue,
                prospective_rules_assessment=prospective,
            )
        )
    landmark_manifest = build_landmark_manifest_v02(
        foundation.source_bridge.screened_event_manifest,
        origin_bridge,
        landmark_policy,
        tuple(records),
    )
    landmark_validation = LandmarkValidationInputV02(
        manifest=landmark_manifest,
        screened_event_manifest=foundation.source_bridge.screened_event_manifest,
        origin_bridge=origin_bridge,
        policy=landmark_policy,
        record_inputs=tuple(landmark_inputs),
    )

    graph = build_movement_spillback_graph(
        (
            MovementVertex("a", "MOVEMENT", "movement-a", "boundary-a"),
            MovementVertex("b", "MOVEMENT", "movement-b", "boundary-b"),
        ),
        (UpstreamInfluenceArc("a", "b"),),
    )
    registry = build_evidence_family_registry(
        (
            EvidenceFamily("family-loop", "chain-loop", "LOOP_SENSOR", "1" * 64),
            EvidenceFamily("family-spatial", "chain-camera", "SPATIAL", "2" * 64),
        )
    )
    parameters = build_endpoint_parameters(
        k=2,
        minimum_duration=timedelta(minutes=5),
        horizon=timedelta(minutes=20),
        policy=CandidateEndpointPolicy("vertical-endpoint-policy"),
        max_search_states=10_000,
    )
    contexts: list[IssueTimeRoadNetworkContextV01] = []
    mapping_inputs: list[LocationToGraphOriginMappingInputV02] = []
    for landmark_input in landmark_inputs:
        eligibility = _payload(landmark_input.screening_eligibility_assessment)
        t0_at = _parse_time(str(eligibility["t0_at"]))
        issue_at = t0_at + timedelta(seconds=120)
        origin = issue_event_origin(
            graph,
            event_id=landmark_input.record.event_id,
            location_id=str(eligibility["origin_frozen_location_reference_id"]),
            origin_vertex_ids=("a",),
            evidence_cutoff_at=t0_at - timedelta(seconds=30),
            received_at=t0_at - timedelta(seconds=20),
            available_at=t0_at,
            issue_at=issue_at,
        )
        contexts.append(
            IssueTimeRoadNetworkContextV01(
                landmark_input=landmark_input,
                graph=graph,
                origin=origin,
                registry=registry,
                parameters=parameters,
            )
        )
        mapping_inputs.append(
            LocationToGraphOriginMappingInputV02(
                landmark_input=landmark_input,
                graph=graph,
                origin=origin,
                mapping_source_sha256=_sha(f"mapping:{eligibility['event_id']}"),
                mapping_observed_at=t0_at - timedelta(seconds=30),
                mapping_received_at=t0_at - timedelta(seconds=20),
                mapping_available_at=t0_at - timedelta(seconds=10),
            )
        )
    mapping_raw = build_location_to_graph_origin_mapping_record_raw_v02(tuple(mapping_inputs))
    repeat_roster = build_frozen_algorithmic_repeat_roster(
        roster_id="vertical-repeat-roster-v01",
        roster_source_sha256=_sha("vertical-repeat-roster-v01"),
        repeat_ids=("repeat-1", "repeat-2"),
    )
    score_design = build_fh1_score_design(
        design_id="vertical-score-design-v01",
        design_source_sha256=_sha("vertical-score-design-v01"),
        method_pair_id="candidate-vs-comparator",
        candidate_method_id="candidate",
        comparator_method_id="comparator",
        repeat_roster=repeat_roster,
        screened_event_manifest=landmark_validation.screened_event_manifest,
        landmark_policy=landmark_validation.policy,
        parent_cluster_city_mapping=(
            ("parent-cluster-a", "city-a"),
            ("parent-cluster-b", "city-a"),
        ),
    )
    execution_policy = build_prediction_execution_policy_v02(
        policy_id="vertical-retrospective-as-of-v01",
        policy_source_sha256=_sha("vertical-retrospective-as-of-v01"),
        execution_mode=PredictionExecutionModeV02.RETROSPECTIVE_AS_OF_RECONSTRUCTION,
        max_execution_latency_us=None,
        max_seal_latency_us=None,
    )
    return FH1ProductionVerticalFixtureInputV01(
        landmark_validation=landmark_validation,
        issue_time_contexts=tuple(contexts),
        repeat_roster=repeat_roster,
        score_design=score_design,
        prediction_execution_policy=execution_policy,
        location_to_graph_origin_mapping_record_raw=mapping_raw,
        score_compute_environment_record_raw=SCORE_ENVIRONMENT_RAW,
        forecast_plan_source_record_raw=FORECAST_PLAN_SOURCE_RAW,
        analysis_plan_record_raw=ANALYSIS_PLAN_RAW,
        inference_source_record_raw=INFERENCE_SOURCE_RAW,
        inference_compute_environment_record_raw=INFERENCE_ENVIRONMENT_RAW,
    )


def _endpoint_plan(*, flipped: bool = False, unknown: bool = False):
    states = [
        EndpointState.YES,
        EndpointState.NO,
        EndpointState.YES,
        EndpointState.NO,
        EndpointState.YES,
        EndpointState.NO,
        EndpointState.YES,
    ]
    if flipped:
        states = [
            EndpointState.NO if state is EndpointState.YES else EndpointState.YES
            for state in states
        ]
    if unknown:
        states[3] = EndpointState.UNKNOWN
    return tuple(
        FutureEndpointPlanRowV01(event_id=f"event-{index:02d}", state=state)
        for index, state in enumerate(states, start=1)
    )


@pytest.fixture(scope="module")
def built_fixture():
    inputs = _fixture_inputs()
    trace: list[str] = []
    endpoint_events: list[str] = []
    monkeypatch = pytest.MonkeyPatch()
    original_seal = fixture_module.issue_sealed_paired_prediction_records_v02
    original_endpoint = fixture_module._endpoint_input_after_seal
    original_manifest = fixture_module.build_score_bridge_manifest_v02
    original_brier = fixture_module.materialize_parent_cluster_brier_v02
    original_inference = fixture_module.evaluate_fh1_parent_cluster_inference_candidates_v01

    def seal(*args, **kwargs):
        trace.append("seal-enter")
        result = original_seal(*args, **kwargs)
        trace.append("seal-return")
        return result

    def endpoint(context, **kwargs):
        assert "seal-return" in trace
        endpoint_events.append(f"endpoint-{len(endpoint_events) + 1}")
        trace.append("endpoint")
        return original_endpoint(context, **kwargs)

    def manifest(*args, **kwargs):
        trace.append("manifest")
        return original_manifest(*args, **kwargs)

    def brier(*args, **kwargs):
        trace.append("brier")
        return original_brier(*args, **kwargs)

    def inference(*args, **kwargs):
        trace.append("inference")
        return original_inference(*args, **kwargs)

    monkeypatch.setattr(fixture_module, "issue_sealed_paired_prediction_records_v02", seal)
    monkeypatch.setattr(fixture_module, "_endpoint_input_after_seal", endpoint)
    monkeypatch.setattr(fixture_module, "build_score_bridge_manifest_v02", manifest)
    monkeypatch.setattr(fixture_module, "materialize_parent_cluster_brier_v02", brier)
    monkeypatch.setattr(
        fixture_module,
        "evaluate_fh1_parent_cluster_inference_candidates_v01",
        inference,
    )
    try:
        artifact = build_fh1_production_vertical_fixture_v01(
            inputs,
            endpoint_plan=_endpoint_plan(),
        )
    finally:
        monkeypatch.undo()
    return inputs, artifact, trace, endpoint_events


def test_strict_phase_order_and_one_endpoint_per_event(built_fixture) -> None:
    _, _, trace, endpoint_events = built_fixture
    assert trace.count("seal-enter") == 1
    assert trace.count("seal-return") == 1
    assert trace.count("endpoint") == 7
    assert trace.count("manifest") == 1
    assert trace.count("brier") == 1
    assert trace.count("inference") == 1
    assert trace.index("seal-return") < trace.index("endpoint")
    assert trace.index("endpoint") < trace.index("manifest")
    assert trace.index("manifest") < trace.index("brier") < trace.index("inference")
    assert endpoint_events == [f"endpoint-{index}" for index in range(1, 8)]


def test_counts_failure_partition_equal_cluster_rows_and_non_authority(built_fixture) -> None:
    inputs, artifact, _, _ = built_fixture
    payload = _payload(artifact)
    assert payload["counts"] == {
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
    rows = artifact.evidence.cluster_rows
    assert [row["event_count"] for row in rows] == [3, 4]
    assert [row["paired_attempt_count"] for row in rows] == [6, 8]
    assert sum(row["candidate_failure_count"] for row in rows) == 2
    assert sum(row["comparator_failure_count"] for row in rows) == 2
    assert sum(row["joint_failure_count"] for row in rows) == 1
    forecast_plan = build_issue_time_forecast_plan_v01(
        event_ids=tuple(f"event-{index:02d}" for index in range(1, 8)),
        repeat_ids=("repeat-1", "repeat-2"),
        plan_source_record_raw=inputs.forecast_plan_source_record_raw,
    )
    endpoint_state = {row.event_id: row.state for row in _endpoint_plan()}
    cluster_by_event = {
        f"event-{index:02d}": ("parent-cluster-a" if index <= 3 else "parent-cluster-b")
        for index in range(1, 8)
    }
    event_losses: dict[str, tuple[float, float]] = {}
    for event_id in forecast_plan.event_ids:
        outcome = 1.0 if endpoint_state[event_id] is EndpointState.YES else 0.0
        candidate_losses: list[float] = []
        comparator_losses: list[float] = []
        for repeat_id in forecast_plan.repeat_ids:
            cell = forecast_plan.cell_for(event_id=event_id, repeat_id=repeat_id)
            for result, losses in (
                (cell.candidate_result, candidate_losses),
                (cell.comparator_result, comparator_losses),
            ):
                losses.append(
                    1.0
                    if result.status is ProbabilityResultStatus.FAILED
                    else (float(result.probability) - outcome) ** 2
                )
        event_losses[event_id] = (
            math.fsum(candidate_losses) / 2,
            math.fsum(comparator_losses) / 2,
        )
    expected_by_cluster: dict[str, tuple[float, float]] = {}
    for cluster_id in ("parent-cluster-a", "parent-cluster-b"):
        selected = [
            losses
            for event_id, losses in event_losses.items()
            if cluster_by_event[event_id] == cluster_id
        ]
        expected_by_cluster[cluster_id] = (
            math.fsum(value[0] for value in selected) / len(selected),
            math.fsum(value[1] for value in selected) / len(selected),
        )
    for row in rows:
        expected_candidate, expected_comparator = expected_by_cluster[
            row["parent_event_cluster_id"]
        ]
        assert float.fromhex(row["candidate_brier_binary64_hex"]) == expected_candidate
        assert float.fromhex(row["comparator_brier_binary64_hex"]) == expected_comparator
    observed_equal_cluster_improvement = (
        math.fsum(
            float.fromhex(row["comparator_brier_binary64_hex"])
            - float.fromhex(row["candidate_brier_binary64_hex"])
            for row in rows
        )
        / 2
    )
    expected_equal_cluster_improvement = (
        math.fsum(comparator - candidate for candidate, comparator in expected_by_cluster.values())
        / 2
    )
    assert observed_equal_cluster_improvement == expected_equal_cluster_improvement
    assert artifact.evidence.authority_flags and set(artifact.authority_flags.values()) == {False}
    inference_payload = _payload(artifact.inference)
    assert inference_payload["unit_accounting"]["inference_cluster_count"] == 2
    assert inference_payload["unit_accounting"]["algorithmic_repeat_count"] == 2
    assert inference_payload["unit_accounting"]["repeats_are_scientific_sample_size"] is False
    assert inference_payload["method_results"]["cr1_student_t"]["status"] == (
        "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET"
    )
    assert (
        inference_payload["method_results"]["restricted_wild_cluster_bootstrap_classical"]["status"]
        == "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET"
    )
    assert inference_payload["method_results"]["sign_test_sensitivity"]["status"] == (
        "NOT_EVALUABLE_MINIMUM_PARENT_CLUSTER_COUNT_UNMET"
    )
    assert payload["interpretation"]["scientific_inference_supported"] is False


def test_future_endpoint_flip_cannot_change_prediction_or_sealed_bytes(built_fixture) -> None:
    inputs, baseline, _, _ = built_fixture
    flipped = build_fh1_production_vertical_fixture_v01(
        inputs,
        endpoint_plan=_endpoint_plan(flipped=True),
    )
    baseline_bytes = tuple(record.canonical_json_bytes() for record in baseline.prediction_records)
    flipped_bytes = tuple(record.canonical_json_bytes() for record in flipped.prediction_records)
    assert baseline_bytes == flipped_bytes
    baseline_plan = build_issue_time_forecast_plan_v01(
        event_ids=tuple(f"event-{index:02d}" for index in range(1, 8)),
        repeat_ids=("repeat-1", "repeat-2"),
        plan_source_record_raw=inputs.forecast_plan_source_record_raw,
    )
    flipped_plan = build_issue_time_forecast_plan_v01(
        event_ids=tuple(f"event-{index:02d}" for index in range(1, 8)),
        repeat_ids=("repeat-1", "repeat-2"),
        plan_source_record_raw=inputs.forecast_plan_source_record_raw,
    )
    baseline_result_bytes = tuple(
        result.canonical_json_bytes()
        for cell in baseline_plan.cells
        for result in (cell.candidate_result, cell.comparator_result)
    )
    flipped_result_bytes = tuple(
        result.canonical_json_bytes()
        for cell in flipped_plan.cells
        for result in (cell.candidate_result, cell.comparator_result)
    )
    assert baseline_result_bytes == flipped_result_bytes
    assert tuple(
        result.receipt_sha256
        for cell in baseline_plan.cells
        for result in (cell.candidate_result, cell.comparator_result)
    ) == tuple(
        result.receipt_sha256
        for cell in flipped_plan.cells
        for result in (cell.candidate_result, cell.comparator_result)
    )
    baseline_rows = baseline.manifest.endpoint_rows
    flipped_rows = flipped.manifest.endpoint_rows
    assert [row["endpoint_state"] for row in baseline_rows] != [
        row["endpoint_state"] for row in flipped_rows
    ]


def test_unknown_endpoint_blocks_brier_and_inference(built_fixture) -> None:
    inputs, _, _, _ = built_fixture
    monkeypatch = pytest.MonkeyPatch()
    inference_called = False

    def forbidden_inference(*_args, **_kwargs):
        nonlocal inference_called
        inference_called = True
        raise AssertionError("UNKNOWN fixture must not reach inference")

    monkeypatch.setattr(
        fixture_module,
        "evaluate_fh1_parent_cluster_inference_candidates_v01",
        forbidden_inference,
    )
    try:
        with pytest.raises(FH1ScoreBridgeV02Error, match="UNKNOWN"):
            build_fh1_production_vertical_fixture_v01(
                inputs,
                endpoint_plan=_endpoint_plan(unknown=True),
            )
    finally:
        monkeypatch.undo()
    assert inference_called is False


def test_canonical_determinism_and_forecast_surface_has_no_future_input(
    built_fixture, monkeypatch
) -> None:
    inputs, baseline, _, _ = built_fixture
    replay_started = False
    evidence_full_replays = {"before_regeneration": 0, "during_regeneration": 0}
    evidence_type = type(baseline.evidence)
    original_evidence_snapshot = evidence_type.validated_canonical_snapshot
    original_build = fixture_module.build_fh1_production_vertical_fixture_v01

    def counted_evidence_snapshot(self):
        phase = "during_regeneration" if replay_started else "before_regeneration"
        evidence_full_replays[phase] += 1
        return original_evidence_snapshot(self)

    def marked_build(*args, **kwargs):
        nonlocal replay_started
        replay_started = True
        return original_build(*args, **kwargs)

    monkeypatch.setattr(evidence_type, "validated_canonical_snapshot", counted_evidence_snapshot)
    monkeypatch.setattr(
        fixture_module,
        "build_fh1_production_vertical_fixture_v01",
        marked_build,
    )
    assert validate_fh1_production_vertical_fixture_v01(
        baseline,
        inputs=inputs,
        endpoint_plan=_endpoint_plan(),
    )
    assert evidence_full_replays["before_regeneration"] == 1
    assert evidence_full_replays["during_regeneration"] >= 1
    monkeypatch.undo()
    source = inspect.getsource(fixture_module.build_fh1_production_vertical_fixture_v01)
    assert source.index("issue_sealed_paired_prediction_records_v02(") < source.index(
        "_endpoint_input_after_seal("
    )
    forecast_module = __import__(
        "cascade_pinn.evaluation.fh1_production_vertical_forecast_fixture_v01",
        fromlist=["*"],
    )
    forecast_tree = ast.parse(inspect.getsource(forecast_module))
    assert all(
        "spillback_endpoint" not in (node.module or "")
        for node in ast.walk(forecast_tree)
        if isinstance(node, ast.ImportFrom)
    )
    forecast_parameters = inspect.signature(
        forecast_module.build_issue_time_forecast_plan_v01
    ).parameters
    assert tuple(forecast_parameters) == (
        "event_ids",
        "repeat_ids",
        "plan_source_record_raw",
    )
    tree = ast.parse(inspect.getsource(fixture_module))
    production_modules = {
        "fh1_finite_cluster_inference",
        "fh1_score_bridge",
        "fh1_score_bridge_v02",
    }
    imported = [
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        and node.module is not None
        and node.module.rsplit(".", 1)[-1] in production_modules
        for alias in node.names
    ]
    assert all(not name.startswith("_") for name in imported)
    local_function_names = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert not any("brier" in name.lower() for name in local_function_names)
    assert "_candidate_method_payload" not in inspect.getsource(fixture_module)
    assert _sha256(baseline.canonical_json_bytes()) == baseline.fixture_sha256


def test_endpoint_plan_exact_state_and_roster_fail_closed() -> None:
    with pytest.raises(TypeError, match="exact FH1ProductionVerticalFixtureInputV01"):
        build_fh1_production_vertical_fixture_v01(
            object(),
            endpoint_plan=_endpoint_plan(),
        )

    events = tuple(f"event-{index:02d}" for index in range(1, 8))
    state_drift = list(_endpoint_plan())
    object.__setattr__(state_drift[0], "state", "YES")
    with pytest.raises(TypeError, match="EndpointState"):
        fixture_module._validated_endpoint_plan_after_seal(tuple(state_drift), event_ids=events)

    duplicate = list(_endpoint_plan())
    object.__setattr__(duplicate[-1], "event_id", duplicate[0].event_id)
    with pytest.raises(fixture_module.FH1ProductionVerticalFixtureV01Error, match="cover"):
        fixture_module._validated_endpoint_plan_after_seal(tuple(duplicate), event_ids=events)


def test_explicit_validator_rejects_replaced_or_tampered_attachments(built_fixture) -> None:
    inputs, baseline, _, _ = built_fixture
    envelope_drift = object.__new__(type(baseline))
    for slot in type(baseline).__slots__:
        object.__setattr__(envelope_drift, slot, getattr(baseline, slot))
    payload = _payload(baseline)
    payload["counts"]["event_count"] = True
    raw = (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )
    object.__setattr__(envelope_drift, "_canonical_bytes", raw)
    object.__setattr__(envelope_drift, "_digest", _sha256(raw))
    with pytest.raises(
        fixture_module.FH1ProductionVerticalFixtureV01Error,
        match="count",
    ):
        envelope_drift.canonical_json_bytes()

    replaced = object.__new__(type(baseline))
    for slot in type(baseline).__slots__:
        object.__setattr__(replaced, slot, getattr(baseline, slot))
    manifest_clone = object.__new__(type(baseline.manifest))
    for slot in type(baseline.manifest).__slots__:
        object.__setattr__(manifest_clone, slot, getattr(baseline.manifest, slot))
    object.__setattr__(replaced, "_manifest", manifest_clone)
    with pytest.raises(
        fixture_module.FH1ProductionVerticalFixtureV01Error,
        match="identity",
    ):
        replaced.canonical_json_bytes()

    tampered = object.__new__(type(baseline))
    for slot in type(baseline).__slots__:
        object.__setattr__(tampered, slot, getattr(baseline, slot))
    records = list(baseline.prediction_records)
    record = object.__new__(type(records[0]))
    for slot in type(records[0]).__slots__:
        object.__setattr__(record, slot, getattr(records[0], slot))
    object.__setattr__(record, "_canonical_bytes", record._canonical_bytes + b" ")
    records[0] = record
    record_tuple = tuple(records)
    object.__setattr__(tampered, "_prediction_records", record_tuple)
    object.__setattr__(
        tampered,
        "_bound_attachments",
        (tampered._manifest, tampered._evidence, tampered._inference, record_tuple),
    )
    with pytest.raises((FH1ScoreBridgeV02Error, ValueError, TypeError)):
        validate_fh1_production_vertical_fixture_v01(
            tampered,
            inputs=inputs,
            endpoint_plan=_endpoint_plan(),
        )

    def clone_slots(value):
        clone = object.__new__(type(value))
        for base in type(value).__mro__:
            slots = base.__dict__.get("__slots__", ())
            if type(slots) is str:
                slots = (slots,)
            for slot in slots:
                if slot not in {"__dict__", "__weakref__"} and hasattr(value, slot):
                    object.__setattr__(clone, slot, getattr(value, slot))
        return clone

    inference_drift = clone_slots(baseline.inference)
    evidence_clone = clone_slots(baseline.evidence)
    drifted_parameters = tuple(
        0.06 if index == 0 else value for index, value in enumerate(inference_drift._parameters)
    )
    drifted_analysis_raw = b'{"plan_id":"synchronized-red-team-drift"}\n'
    drifted_source_raw = b"synchronized-red-team-source-drift\n"
    drifted_environment_raw = (
        b'{"machine_id":"vertical-smoke-drift","role":"inference-software-test"}\n'
    )
    object.__setattr__(inference_drift, "_evidence", evidence_clone)
    object.__setattr__(inference_drift, "_parameters", drifted_parameters)
    object.__setattr__(inference_drift, "_analysis_plan_record_raw", drifted_analysis_raw)
    object.__setattr__(inference_drift, "_inference_source_record_raw", drifted_source_raw)
    object.__setattr__(
        inference_drift,
        "_inference_compute_environment_record_raw",
        drifted_environment_raw,
    )
    snapshot_drift = clone_slots(inference_drift._attachment_snapshot)
    object.__setattr__(snapshot_drift, "evidence", evidence_clone)
    object.__setattr__(snapshot_drift, "parameters", drifted_parameters)
    object.__setattr__(snapshot_drift, "analysis_plan_record_raw", drifted_analysis_raw)
    object.__setattr__(snapshot_drift, "inference_source_record_raw", drifted_source_raw)
    object.__setattr__(
        snapshot_drift,
        "inference_compute_environment_record_raw",
        drifted_environment_raw,
    )
    object.__setattr__(inference_drift, "_attachment_snapshot", snapshot_drift)

    synchronized_drift = clone_slots(baseline)
    object.__setattr__(synchronized_drift, "_evidence", evidence_clone)
    object.__setattr__(synchronized_drift, "_inference", inference_drift)
    object.__setattr__(
        synchronized_drift,
        "_bound_attachments",
        (
            synchronized_drift._manifest,
            evidence_clone,
            inference_drift,
            synchronized_drift._prediction_records,
        ),
    )
    with pytest.raises(ValueError, match="inference|parameter|record|attachment|replay"):
        validate_fh1_production_vertical_fixture_v01(
            synchronized_drift,
            inputs=inputs,
            endpoint_plan=_endpoint_plan(),
        )
