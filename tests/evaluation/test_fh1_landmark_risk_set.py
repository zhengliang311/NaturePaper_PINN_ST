from __future__ import annotations

import hashlib
import inspect
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation.fh1_landmark_risk_set import (
    AssessmentStage,
    AssessmentStatus,
    EligibilityAssessment,
    EligibilityState,
    FH1LandmarkManifest,
    FH1LandmarkRecord,
    ImmutableIssueTimeRecord,
    IssueTimeCascadeAssessment,
    IssueTimeCascadeState,
    LandmarkDisposition,
    LandmarkRiskSetError,
    ProspectiveRulesState,
    ScreenedEvent,
    TechnicalFailureKind,
    build_issue_time_snapshot,
    build_landmark_candidate_policy,
    build_landmark_manifest,
    build_screened_event_manifest,
    compose_landmark_record,
    issue_eligibility_assessment,
    issue_issue_time_cascade_assessment,
    issue_prospective_rules_assessment,
    record_technical_assessment_failure,
    validate_landmark_manifest,
    validate_landmark_record,
)
from cascade_pinn.evaluation.spillback_endpoint import SpillbackEndpointAssessment

ISSUE_AT = datetime(2026, 8, 29, 12, 0, tzinfo=UTC)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _event(event_id: str = "event-1", cluster_id: str = "cluster-1") -> ScreenedEvent:
    return ScreenedEvent(event_id, cluster_id, _digest(f"screen-{event_id}"))


def _record(
    record_id: str = "record-1",
    logical_id: str | None = None,
    *,
    measurement_at: datetime | None = None,
    received_at: datetime | None = None,
    available_at: datetime | None = None,
    event_at: datetime | None = None,
    revision_sequence: int = 0,
) -> ImmutableIssueTimeRecord:
    measurement = measurement_at or ISSUE_AT - timedelta(minutes=4)
    received = received_at or ISSUE_AT - timedelta(minutes=2)
    available = available_at or ISSUE_AT - timedelta(minutes=1)
    return ImmutableIssueTimeRecord(
        record_id=record_id,
        logical_observation_id=logical_id or f"logical-{record_id}",
        revision_sequence=revision_sequence,
        record_sha256=_digest(record_id),
        measurement_at=measurement,
        received_at=received,
        available_at=available,
        event_at=event_at,
    )


def _policy():
    return build_landmark_candidate_policy(
        policy_id="fh1-landmark-candidate",
        policy_source_sha256=_digest("candidate-policy-source"),
    )


def _snapshot(
    event: ScreenedEvent | None = None,
    records: tuple[ImmutableIssueTimeRecord, ...] | None = None,
):
    event = event or _event()
    return build_issue_time_snapshot(
        event,
        issue_at=ISSUE_AT,
        records=records if records is not None else (_record(),),
    )


def _eligibility(snapshot, policy, state: EligibilityState):
    evidence = () if state is EligibilityState.UNKNOWN else (snapshot.records[0].record_id,)
    return issue_eligibility_assessment(
        snapshot,
        policy,
        state=state,
        evidence_record_ids=evidence,
        reason_codes=(f"ELIGIBILITY_{state.value}",),
    )


def _issue_state(snapshot, policy, state: IssueTimeCascadeState):
    evidence = () if state is IssueTimeCascadeState.UNKNOWN else (snapshot.records[0].record_id,)
    return issue_issue_time_cascade_assessment(
        snapshot,
        policy,
        state=state,
        evidence_record_ids=evidence,
        reason_codes=(f"ISSUE_STATE_{state.value}",),
    )


def _prospective(snapshot, policy, state: ProspectiveRulesState):
    evidence = () if state is ProspectiveRulesState.UNKNOWN else (snapshot.records[0].record_id,)
    return issue_prospective_rules_assessment(
        snapshot,
        policy,
        state=state,
        evidence_record_ids=evidence,
        reason_codes=(f"PROSPECTIVE_{state.value}",),
    )


def _eligible_record(
    event: ScreenedEvent,
    snapshot,
    policy,
    issue_state: IssueTimeCascadeState = IssueTimeCascadeState.ABSENT,
    prospective_state: ProspectiveRulesState = ProspectiveRulesState.PASS,
):
    prospective = (
        _prospective(snapshot, policy, prospective_state)
        if issue_state is IssueTimeCascadeState.ABSENT
        else None
    )
    return compose_landmark_record(
        event,
        snapshot,
        policy,
        eligibility_assessment=_eligibility(snapshot, policy, EligibilityState.ELIGIBLE),
        issue_time_cascade_assessment=_issue_state(snapshot, policy, issue_state),
        prospective_rules_assessment=prospective,
    )


def _canonical(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            ensure_ascii=True,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
        + b"\n"
    )


def test_three_scientific_state_types_are_exactly_separated() -> None:
    snapshot = _snapshot()
    policy = _policy()
    assert type(EligibilityState.UNKNOWN) is EligibilityState
    assert type(IssueTimeCascadeState.UNKNOWN) is IssueTimeCascadeState
    assert EligibilityState is not IssueTimeCascadeState

    with pytest.raises(TypeError, match="EligibilityState"):
        issue_eligibility_assessment(
            snapshot,
            policy,
            state=IssueTimeCascadeState.UNKNOWN,  # type: ignore[arg-type]
            evidence_record_ids=(),
            reason_codes=("WRONG_ENUM",),
        )
    with pytest.raises(TypeError, match="IssueTimeCascadeState"):
        issue_issue_time_cascade_assessment(
            snapshot,
            policy,
            state=EligibilityState.UNKNOWN,  # type: ignore[arg-type]
            evidence_record_ids=(),
            reason_codes=("WRONG_ENUM",),
        )


@pytest.mark.parametrize(
    "state",
    [
        EligibilityState.ELIGIBLE,
        IssueTimeCascadeState.ABSENT,
        ProspectiveRulesState.PASS,
        LandmarkDisposition.ADMITTED,
        AssessmentStage.ELIGIBILITY,
        TechnicalFailureKind.MISSING,
        AssessmentStatus.VALID,
    ],
)
def test_scientific_and_technical_states_have_no_implicit_truth_value(state: object) -> None:
    with pytest.raises(TypeError, match="no implicit truth value"):
        bool(state)


def test_snapshot_accepts_all_clocks_exactly_at_issue_time() -> None:
    event = _event()
    record = _record(
        measurement_at=ISSUE_AT,
        received_at=ISSUE_AT,
        available_at=ISSUE_AT,
        event_at=ISSUE_AT,
    )
    snapshot = _snapshot(event, (record,))
    assert snapshot.issue_at == ISSUE_AT
    assert snapshot.records == (record,)


@pytest.mark.parametrize("clock", ["available", "received", "measurement", "event"])
def test_snapshot_rejects_every_post_issue_clock(clock: str) -> None:
    later = ISSUE_AT + timedelta(microseconds=1)
    before = ISSUE_AT - timedelta(minutes=2)
    if clock == "available":
        record = _record(measurement_at=before, received_at=before, available_at=later)
    elif clock == "received":
        record = _record(measurement_at=before, received_at=later, available_at=later)
    elif clock == "measurement":
        record = _record(measurement_at=later, received_at=later, available_at=later)
    else:
        record = _record(
            measurement_at=before,
            received_at=later,
            available_at=later,
            event_at=later,
        )
    with pytest.raises(LandmarkRiskSetError, match="issue"):
        _snapshot(records=(record,))


def test_available_time_controls_even_when_measurement_is_pre_issue() -> None:
    record = _record(
        measurement_at=ISSUE_AT - timedelta(hours=1),
        received_at=ISSUE_AT - timedelta(minutes=1),
        available_at=ISSUE_AT + timedelta(microseconds=1),
    )
    with pytest.raises(LandmarkRiskSetError, match="available by issue_at"):
        _snapshot(records=(record,))


def test_snapshot_rejects_duplicate_logical_observation_versions_and_boolean_revision() -> None:
    first = _record("record-1", "logical-shared", revision_sequence=0)
    second = _record("record-2", "logical-shared", revision_sequence=1)
    with pytest.raises(LandmarkRiskSetError, match="exactly one available version"):
        _snapshot(records=(first, second))
    with pytest.raises(TypeError, match="exact integer"):
        _record(revision_sequence=True)  # type: ignore[arg-type]


def test_duplicate_digests_cannot_masquerade_as_distinct_events_or_records() -> None:
    first_event = _event("event-1")
    second_event = ScreenedEvent(
        "event-2",
        "cluster-2",
        first_event.screening_record_sha256,
    )
    with pytest.raises(LandmarkRiskSetError, match="duplicate screening record digest"):
        build_screened_event_manifest((first_event, second_event))

    first_record = _record("record-1", "logical-1")
    second_record = replace(
        first_record,
        record_id="record-2",
        logical_observation_id="logical-2",
    )
    with pytest.raises(LandmarkRiskSetError, match="duplicate immutable record digest"):
        _snapshot(records=(first_record, second_record))


def test_snapshot_record_order_is_canonical_and_deterministic() -> None:
    event = _event()
    records = (_record("record-z"), _record("record-a"))
    left = _snapshot(event, records)
    right = _snapshot(event, tuple(reversed(records)))
    assert left.snapshot_sha256 == right.snapshot_sha256
    assert left.canonical_json_bytes() == right.canonical_json_bytes()
    assert [record.record_id for record in left.records] == ["record-a", "record-z"]


@pytest.mark.parametrize(
    ("eligibility_state", "expected"),
    [
        (EligibilityState.INELIGIBLE, LandmarkDisposition.SCREENED_INELIGIBLE),
        (
            EligibilityState.UNKNOWN,
            LandmarkDisposition.SCREENED_ELIGIBILITY_UNKNOWN,
        ),
    ],
)
def test_noneligible_states_remain_screening_only(
    eligibility_state: EligibilityState, expected: LandmarkDisposition
) -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    result = compose_landmark_record(
        event,
        snapshot,
        policy,
        eligibility_assessment=_eligibility(snapshot, policy, eligibility_state),
    )
    assert result.disposition is expected
    assert result.admitted is False
    assert result.issue_time_cascade_state is None


@pytest.mark.parametrize(
    ("issue_state", "expected"),
    [
        (
            IssueTimeCascadeState.PRESENT,
            LandmarkDisposition.EXCLUDED_PREVALENT_CASCADE,
        ),
        (IssueTimeCascadeState.ABSENT, LandmarkDisposition.ADMITTED),
        (
            IssueTimeCascadeState.UNKNOWN,
            LandmarkDisposition.LANDMARK_STATE_UNKNOWN_HOLD,
        ),
    ],
)
def test_issue_time_tristate_truth_table(
    issue_state: IssueTimeCascadeState, expected: LandmarkDisposition
) -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    result = _eligible_record(event, snapshot, policy, issue_state=issue_state)
    assert result.disposition is expected
    assert result.admitted is (expected is LandmarkDisposition.ADMITTED)


@pytest.mark.parametrize(
    "issue_state",
    [IssueTimeCascadeState.PRESENT, IssueTimeCascadeState.UNKNOWN],
)
def test_nonabsent_issue_state_forbids_later_prospective_rule_masking(
    issue_state: IssueTimeCascadeState,
) -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    with pytest.raises(LandmarkRiskSetError, match="unless issue-time cascade is ABSENT"):
        compose_landmark_record(
            event,
            snapshot,
            policy,
            eligibility_assessment=_eligibility(snapshot, policy, EligibilityState.ELIGIBLE),
            issue_time_cascade_assessment=_issue_state(snapshot, policy, issue_state),
            prospective_rules_assessment=_prospective(snapshot, policy, ProspectiveRulesState.FAIL),
        )


@pytest.mark.parametrize(
    ("prospective_state", "expected"),
    [
        (
            ProspectiveRulesState.FAIL,
            LandmarkDisposition.OTHER_PROSPECTIVE_RULE_FAILED,
        ),
        (
            ProspectiveRulesState.UNKNOWN,
            LandmarkDisposition.OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD,
        ),
    ],
)
def test_absent_is_not_admitted_without_other_prospective_rule_pass(
    prospective_state: ProspectiveRulesState, expected: LandmarkDisposition
) -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    result = _eligible_record(
        event,
        snapshot,
        policy,
        issue_state=IssueTimeCascadeState.ABSENT,
        prospective_state=prospective_state,
    )
    assert result.disposition is expected
    assert result.admitted is False


def test_missing_and_invalid_assessments_are_technical_not_scientific_unknown() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    eligible = _eligibility(snapshot, policy, EligibilityState.ELIGIBLE)
    missing = compose_landmark_record(
        event,
        snapshot,
        policy,
        eligibility_assessment=eligible,
        issue_time_cascade_assessment=None,
    )
    assert missing.disposition is LandmarkDisposition.TECHNICAL_HOLD
    assert missing.issue_time_cascade_state is None
    assert "ISSUE_TIME_CASCADE_ASSESSMENT_MISSING" in missing.reason_codes

    invalid_receipt = record_technical_assessment_failure(
        snapshot,
        policy,
        stage=AssessmentStage.ISSUE_TIME_CASCADE,
        kind=TechnicalFailureKind.INVALID,
        rejected_artifact_sha256=_digest("rejected-assessment"),
        reason_codes=("INVALID_ISSUE_ASSESSMENT",),
    )
    invalid = compose_landmark_record(
        event,
        snapshot,
        policy,
        eligibility_assessment=eligible,
        issue_time_cascade_assessment=invalid_receipt,
    )
    assert invalid.disposition is LandmarkDisposition.TECHNICAL_HOLD
    assert invalid.issue_time_cascade_state is None

    scientific_unknown = _eligible_record(
        event,
        snapshot,
        policy,
        issue_state=IssueTimeCascadeState.UNKNOWN,
    )
    assert scientific_unknown.disposition is LandmarkDisposition.LANDMARK_STATE_UNKNOWN_HOLD
    assert scientific_unknown.issue_time_cascade_state is IssueTimeCascadeState.UNKNOWN
    assert invalid.canonical_json_bytes() != scientific_unknown.canonical_json_bytes()

    with pytest.raises(LandmarkRiskSetError, match="unless issue-time cascade is ABSENT"):
        compose_landmark_record(
            event,
            snapshot,
            policy,
            eligibility_assessment=eligible,
            issue_time_cascade_assessment=None,
            prospective_rules_assessment=_prospective(snapshot, policy, ProspectiveRulesState.PASS),
        )


def test_issue_time_absent_requires_a_prospective_rule_assessment() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    result = compose_landmark_record(
        event,
        snapshot,
        policy,
        eligibility_assessment=_eligibility(snapshot, policy, EligibilityState.ELIGIBLE),
        issue_time_cascade_assessment=_issue_state(snapshot, policy, IssueTimeCascadeState.ABSENT),
    )
    assert result.disposition is LandmarkDisposition.TECHNICAL_HOLD
    assert result.prospective_rules_state is None
    assert "OTHER_PROSPECTIVE_RULES_ASSESSMENT_MISSING" in result.reason_codes


def test_missing_eligibility_is_retained_as_technical_hold() -> None:
    event = _event()
    snapshot = _snapshot(event)
    result = compose_landmark_record(
        event,
        snapshot,
        _policy(),
        eligibility_assessment=None,
    )
    assert result.disposition is LandmarkDisposition.TECHNICAL_HOLD
    assert result.eligibility_state is None
    assert "ELIGIBILITY_ASSESSMENT_MISSING" in result.reason_codes


def test_follow_up_spillback_assessment_is_rejected_at_landmark_boundary() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    follow_up = object.__new__(SpillbackEndpointAssessment)
    with pytest.raises(TypeError, match="IssueTimeCascadeAssessment"):
        compose_landmark_record(
            event,
            snapshot,
            policy,
            eligibility_assessment=_eligibility(snapshot, policy, EligibilityState.ELIGIBLE),
            issue_time_cascade_assessment=follow_up,  # type: ignore[arg-type]
            prospective_rules_assessment=_prospective(snapshot, policy, ProspectiveRulesState.PASS),
        )

    signature = inspect.signature(compose_landmark_record)
    assert all("follow" not in name and "outcome" not in name for name in signature.parameters)
    assert "SpillbackEndpointAssessment" not in str(signature)


def test_later_objects_cannot_mutate_a_landmark_record() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    result = _eligible_record(event, snapshot, policy)
    before = (result.record_sha256, result.canonical_json_bytes(), result.disposition)
    _ = object.__new__(SpillbackEndpointAssessment)
    after = (result.record_sha256, result.canonical_json_bytes(), result.disposition)
    assert after == before
    with pytest.raises(AttributeError, match="immutable"):
        result._record_sha256 = _digest("later-outcome")  # type: ignore[misc]


def test_assessments_cannot_reference_records_outside_snapshot() -> None:
    snapshot = _snapshot()
    with pytest.raises(LandmarkRiskSetError, match="outside the issue-time snapshot"):
        issue_eligibility_assessment(
            snapshot,
            _policy(),
            state=EligibilityState.ELIGIBLE,
            evidence_record_ids=("future-record",),
            reason_codes=("CLAIMED_ELIGIBLE",),
        )


def test_definite_assessment_requires_evidence_but_unknown_may_be_explicitly_empty() -> None:
    snapshot = _snapshot()
    policy = _policy()
    with pytest.raises(LandmarkRiskSetError, match="requires bound evidence"):
        issue_issue_time_cascade_assessment(
            snapshot,
            policy,
            state=IssueTimeCascadeState.ABSENT,
            evidence_record_ids=(),
            reason_codes=("UNSUPPORTED_ABSENCE",),
        )
    unknown = issue_issue_time_cascade_assessment(
        snapshot,
        policy,
        state=IssueTimeCascadeState.UNKNOWN,
        evidence_record_ids=(),
        reason_codes=("NO_ADEQUATE_EVIDENCE",),
    )
    assert unknown.state is IssueTimeCascadeState.UNKNOWN


def test_cross_snapshot_assessment_binding_is_rejected() -> None:
    event = _event()
    left = _snapshot(event, (_record("record-left"),))
    right = _snapshot(event, (_record("record-right"),))
    policy = _policy()
    eligibility = _eligibility(left, policy, EligibilityState.ELIGIBLE)
    with pytest.raises(LandmarkRiskSetError, match="snapshot binding drifted"):
        compose_landmark_record(
            event,
            right,
            policy,
            eligibility_assessment=eligibility,
            issue_time_cascade_assessment=None,
            prospective_rules_assessment=None,
        )


def test_factory_only_replace_and_tampering_fail_closed() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    result = _eligible_record(event, snapshot, policy)
    with pytest.raises(TypeError, match="factory-issued"):
        FH1LandmarkRecord()
    with pytest.raises(TypeError):
        replace(result, admitted=False)

    object.__setattr__(result, "_canonical_bytes", b"{}\n")
    with pytest.raises(LandmarkRiskSetError, match="digest does not bind"):
        _ = result.disposition


def test_authority_flag_tampering_fails_even_with_recomputed_digest() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    result = _eligible_record(event, snapshot, policy)
    payload = json.loads(result.canonical_json_bytes())
    payload["authority"]["research_use_authorized"] = True
    raw = _canonical(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_record_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(LandmarkRiskSetError, match="authority flags"):
        _ = result.disposition


def test_not_required_eligibility_tampering_fails_closed() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    result = _eligible_record(event, snapshot, policy)
    payload = json.loads(result.canonical_json_bytes())
    payload["eligibility"] = {
        "artifact_sha256": None,
        "state": None,
        "status": AssessmentStatus.NOT_REQUIRED.value,
    }
    payload["issue_time_cascade"] = {
        "artifact_sha256": None,
        "state": None,
        "status": AssessmentStatus.NOT_REQUIRED.value,
    }
    payload["other_prospective_rules"] = {
        "artifact_sha256": None,
        "state": None,
        "status": AssessmentStatus.NOT_REQUIRED.value,
    }
    payload["admitted"] = False
    payload["disposition"] = LandmarkDisposition.TECHNICAL_HOLD.value
    raw = _canonical(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_record_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(LandmarkRiskSetError, match="eligibility is required"):
        _ = result.disposition


def test_consumer_revalidation_recomputes_the_entire_record() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    eligibility = _eligibility(snapshot, policy, EligibilityState.ELIGIBLE)
    issue = _issue_state(snapshot, policy, IssueTimeCascadeState.ABSENT)
    rules = _prospective(snapshot, policy, ProspectiveRulesState.PASS)
    result = compose_landmark_record(
        event,
        snapshot,
        policy,
        eligibility_assessment=eligibility,
        issue_time_cascade_assessment=issue,
        prospective_rules_assessment=rules,
    )
    assert validate_landmark_record(
        result,
        screened_event=event,
        snapshot=snapshot,
        policy=policy,
        eligibility_assessment=eligibility,
        issue_time_cascade_assessment=issue,
        prospective_rules_assessment=rules,
    )


def _manifest_fixture():
    policy = _policy()
    events = (
        _event("event-admit-a", "cluster-shared"),
        _event("event-admit-b", "cluster-shared"),
        _event("event-elig-unknown", "cluster-elig-unknown"),
        _event("event-issue-unknown", "cluster-issue-unknown"),
        _event("event-ineligible", "cluster-ineligible"),
        _event("event-technical", "cluster-technical"),
    )
    screened = build_screened_event_manifest(events)
    snapshots = {event.event_id: _snapshot(event) for event in events}
    records = []
    for event in events:
        snapshot = snapshots[event.event_id]
        if event.event_id.startswith("event-admit"):
            row = _eligible_record(event, snapshot, policy)
        elif event.event_id == "event-elig-unknown":
            row = compose_landmark_record(
                event,
                snapshot,
                policy,
                eligibility_assessment=_eligibility(snapshot, policy, EligibilityState.UNKNOWN),
            )
        elif event.event_id == "event-issue-unknown":
            row = _eligible_record(
                event,
                snapshot,
                policy,
                issue_state=IssueTimeCascadeState.UNKNOWN,
            )
        elif event.event_id == "event-ineligible":
            row = compose_landmark_record(
                event,
                snapshot,
                policy,
                eligibility_assessment=_eligibility(snapshot, policy, EligibilityState.INELIGIBLE),
            )
        else:
            row = compose_landmark_record(
                event,
                snapshot,
                policy,
                eligibility_assessment=None,
            )
        records.append(row)
    return policy, screened, tuple(records)


def test_manifest_exact_accounting_separates_events_clusters_and_unknowns() -> None:
    policy, screened, records = _manifest_fixture()
    manifest = build_landmark_manifest(screened, policy, records)
    counts = manifest.counts
    assert counts["screened_event_count"] == 6
    assert counts["screened_parent_event_cluster_count"] == 5
    assert counts["eligibility_counts"] == {
        "ELIGIBLE": 3,
        "INELIGIBLE": 1,
        "UNKNOWN": 1,
    }
    assert counts["assessment_status_counts_all_screened"]["eligibility"] == {
        "VALID": 5,
        "MISSING": 1,
        "INVALID": 0,
        "NOT_REQUIRED": 0,
    }
    assert counts["assessment_status_counts_all_screened"]["issue_time_cascade"] == {
        "VALID": 3,
        "MISSING": 0,
        "INVALID": 0,
        "NOT_REQUIRED": 3,
    }
    assert counts["assessment_status_counts_all_screened"]["other_prospective_rules"] == {
        "VALID": 2,
        "MISSING": 0,
        "INVALID": 0,
        "NOT_REQUIRED": 4,
    }
    assert counts["eligible_event_count"] == 3
    assert counts["issue_time_cascade_counts_among_eligible"] == {
        "PRESENT": 0,
        "ABSENT": 2,
        "UNKNOWN": 1,
    }
    assert counts["issue_time_assessment_status_counts_among_eligible"] == {
        "VALID": 3,
        "MISSING": 0,
        "INVALID": 0,
        "NOT_REQUIRED": 0,
    }
    assert counts["issue_time_absent_event_count"] == 2
    assert counts["prospective_rules_counts_among_issue_time_absent"] == {
        "PASS": 2,
        "FAIL": 0,
        "UNKNOWN": 0,
    }
    assert counts["prospective_rules_assessment_status_counts_among_issue_time_absent"] == {
        "VALID": 2,
        "MISSING": 0,
        "INVALID": 0,
        "NOT_REQUIRED": 0,
    }
    assert counts["issue_time_unknown_event_count"] == 1
    assert counts["primary_risk_set_event_count"] == 2
    assert counts["primary_risk_set_parent_event_cluster_count"] == 1
    assert counts["technical_hold_event_count"] == 1
    assert sum(counts["disposition_counts"].values()) == 6
    assert all(value is False for value in manifest.authority_flags.values())


def test_manifest_is_deterministic_under_record_and_screening_permutation() -> None:
    policy, screened, records = _manifest_fixture()
    reversed_screened = build_screened_event_manifest(tuple(reversed(screened.events)))
    left = build_landmark_manifest(screened, policy, records)
    right = build_landmark_manifest(reversed_screened, policy, tuple(reversed(records)))
    assert left.manifest_sha256 == right.manifest_sha256
    assert left.canonical_json_bytes() == right.canonical_json_bytes()


def test_manifest_rejects_duplicate_omitted_and_extra_event_rows() -> None:
    policy, screened, records = _manifest_fixture()
    with pytest.raises(LandmarkRiskSetError, match="duplicate event"):
        build_landmark_manifest(screened, policy, (*records[:-1], records[0]))
    with pytest.raises(LandmarkRiskSetError, match="complete screened-event roster"):
        build_landmark_manifest(screened, policy, records[:-1])

    extra_event = _event("event-extra", "cluster-extra")
    extra_snapshot = _snapshot(extra_event)
    extra_record = _eligible_record(extra_event, extra_snapshot, policy)
    with pytest.raises(LandmarkRiskSetError, match="complete screened-event roster"):
        build_landmark_manifest(screened, policy, (*records, extra_record))


def test_manifest_count_tampering_fails_with_recomputed_digest() -> None:
    policy, screened, records = _manifest_fixture()
    manifest = build_landmark_manifest(screened, policy, records)
    payload = json.loads(manifest.canonical_json_bytes())
    payload["counts"]["screened_event_count"] -= 1
    raw = _canonical(payload)
    object.__setattr__(manifest, "_canonical_bytes", raw)
    object.__setattr__(manifest, "_manifest_sha256", hashlib.sha256(raw).hexdigest())
    with pytest.raises(LandmarkRiskSetError, match="count drifted"):
        _ = manifest.counts


def test_manifest_consumer_revalidation_is_order_independent() -> None:
    policy, screened, records = _manifest_fixture()
    manifest = build_landmark_manifest(screened, policy, records)
    assert validate_landmark_manifest(
        manifest,
        screened_event_manifest=screened,
        policy=policy,
        records=tuple(reversed(records)),
    )


def test_policy_and_outputs_are_candidate_unfrozen_and_non_authorizing() -> None:
    event = _event()
    snapshot = _snapshot(event)
    policy = _policy()
    eligibility = _eligibility(snapshot, policy, EligibilityState.ELIGIBLE)
    issue_state = _issue_state(snapshot, policy, IssueTimeCascadeState.ABSENT)
    prospective = _prospective(snapshot, policy, ProspectiveRulesState.PASS)
    result = compose_landmark_record(
        event,
        snapshot,
        policy,
        eligibility_assessment=eligibility,
        issue_time_cascade_assessment=issue_state,
        prospective_rules_assessment=prospective,
    )
    screened = build_screened_event_manifest((event,))
    manifest = build_landmark_manifest(screened, policy, (result,))
    assert policy.frozen is False
    assert all(value is False for value in policy.authority_flags.values())
    assert all(value is False for value in eligibility.authority_flags.values())
    assert all(value is False for value in issue_state.authority_flags.values())
    assert all(value is False for value in prospective.authority_flags.values())
    assert all(value is False for value in result.authority_flags.values())
    assert all(value is False for value in manifest.authority_flags.values())
    assert all(value is False for value in screened.authority_flags.values())
    assert all(value is False for value in snapshot.authority_flags.values())
    assert result.authority_flags["issue_time_origin_binding_verified"] is False
    assert result.authority_flags["latest_available_version_selection_verified"] is False
    assert "ISSUE_TIME_ORIGIN_BINDING_NOT_IMPLEMENTED" in result.reason_codes
    assert "LATEST_AVAILABLE_VERSION_SELECTION_NOT_EXTERNALLY_VERIFIED" in result.reason_codes
    for artifact in (policy, screened, snapshot, manifest):
        assert "OUTCOME_BLINDING_NOT_VERIFIED" in artifact.reason_codes
        assert "SCREENED_EVENT_ROSTER_COMPLETENESS_NOT_EXTERNALLY_VERIFIED" in (
            artifact.reason_codes
        )
    for artifact in (policy, snapshot, result, manifest):
        raw = artifact.canonical_json_bytes()
        assert raw.endswith(b"\n")
        assert b"\r" not in raw
        assert hashlib.sha256(raw).hexdigest() in {
            policy.policy_sha256,
            snapshot.snapshot_sha256,
            result.record_sha256,
            manifest.manifest_sha256,
        }


def test_assessment_classes_are_factory_only() -> None:
    with pytest.raises(TypeError, match="factory-issued"):
        EligibilityAssessment()
    with pytest.raises(TypeError, match="factory-issued"):
        IssueTimeCascadeAssessment()
    with pytest.raises(TypeError, match="factory-issued"):
        FH1LandmarkManifest()
