from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

import pytest

from cascade_pinn.evaluation.fh1_event_ascertainment import EventScreeningDecision
from cascade_pinn.evaluation.fh1_landmark_risk_set import (
    EligibilityState,
    ImmutableIssueTimeRecord,
    IssueTimeCascadeState,
    ProspectiveRulesState,
    build_issue_time_snapshot,
    build_landmark_candidate_policy,
    issue_eligibility_assessment,
    issue_issue_time_cascade_assessment,
    issue_prospective_rules_assessment,
)
from cascade_pinn.evaluation.fh1_landmark_risk_set_v02 import (
    FH1LandmarkManifestV02,
    FH1LandmarkRecordV02,
    IssueTimeSnapshotSelectionReceiptV02,
    LandmarkDispositionV02,
    LandmarkRiskSetV02Error,
    ScreeningEligibilityAssessmentV02,
    build_issue_time_snapshot_selection_receipt_v02,
    build_landmark_manifest_v02,
    compose_landmark_record_v02,
    issue_screening_eligibility_assessment_v02,
    validate_issue_time_snapshot_selection_receipt_v02,
    validate_landmark_manifest_v02,
    validate_landmark_record_v02,
    validate_screening_eligibility_assessment_v02,
)
from cascade_pinn.evaluation.fh1_origin_landmark_bridge import (
    OriginLandmarkBridgeError,
    OriginStatus,
)
from tests.evaluation.test_fh1_origin_landmark_bridge import (
    EVENT_AT,
    MAP_A,
    MAP_B,
    _foundation,
    _origin,
    _Revision,
    _sha,
    _tau,
)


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


def _payload(artifact: object) -> dict[str, object]:
    return json.loads(artifact.canonical_json_bytes())  # type: ignore[attr-defined, no-any-return]


def _tamper_and_rehash(
    artifact: object,
    *,
    digest_slot: str,
    mutate: Callable[[dict[str, object]], None],
) -> None:
    payload = _payload(artifact)
    mutate(payload)
    raw = _canonical(payload)
    object.__setattr__(artifact, "_canonical_bytes", raw)
    object.__setattr__(artifact, digest_slot, hashlib.sha256(raw).hexdigest())


def _source_records(foundation: object) -> tuple[ImmutableIssueTimeRecord, ...]:
    return tuple(
        ImmutableIssueTimeRecord(
            record_id=version.source_event_version_id,
            logical_observation_id=version.logical_event_id,
            revision_sequence=version.revision_sequence,
            record_sha256=version.event_record_sha256,
            measurement_at=version.event_at,
            received_at=version.received_at,
            available_at=version.available_at,
            event_at=version.event_at,
        )
        for version in foundation.index.versions  # type: ignore[attr-defined]
    )


def _observation(
    logical_id: str,
    sequence: int,
    available_at: datetime,
) -> ImmutableIssueTimeRecord:
    return ImmutableIssueTimeRecord(
        record_id=f"record-{logical_id}-{sequence}",
        logical_observation_id=logical_id,
        revision_sequence=sequence,
        record_sha256=_sha(f"observation:{logical_id}:{sequence}"),
        measurement_at=available_at - timedelta(minutes=2),
        received_at=available_at - timedelta(minutes=1),
        available_at=available_at,
        event_at=available_at - timedelta(minutes=2),
    )


def _event(foundation: object, event_id: str = "event-1"):
    return next(
        event
        for event in foundation.source_bridge.screened_event_manifest.events  # type: ignore[attr-defined]
        if event.event_id == event_id
    )


def _policy():
    return build_landmark_candidate_policy(
        policy_id="landmark-policy-v02",
        policy_source_sha256=_sha("landmark-policy-source"),
    )


_DISPOSITION_REASONS = {
    LandmarkDispositionV02.ADMITTED: ("ELIGIBLE_FOUND_SNAPSHOT_SELECTED_CASCADE_ABSENT_RULES_PASS"),
    LandmarkDispositionV02.EXCLUDED_PREVALENT_CASCADE: "ISSUE_TIME_CASCADE_PRESENT",
    LandmarkDispositionV02.LANDMARK_STATE_UNKNOWN_HOLD: (
        "ISSUE_TIME_CASCADE_SCIENTIFIC_UNKNOWN_HOLD"
    ),
    LandmarkDispositionV02.ORIGIN_UNKNOWN_HOLD: "ORIGIN_SCIENTIFIC_UNKNOWN_HOLD",
    LandmarkDispositionV02.OTHER_PROSPECTIVE_RULE_FAILED: ("OTHER_PROSPECTIVE_RULE_FAILED"),
    LandmarkDispositionV02.OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD: (
        "OTHER_PROSPECTIVE_RULE_SCIENTIFIC_UNKNOWN_HOLD"
    ),
    LandmarkDispositionV02.SCREENED_ELIGIBILITY_UNKNOWN: (
        "SCREENING_ELIGIBILITY_SCIENTIFIC_UNKNOWN"
    ),
    LandmarkDispositionV02.SCREENED_INELIGIBLE: "SCREENED_INELIGIBLE",
    LandmarkDispositionV02.TECHNICAL_HOLD: "TECHNICAL_INPUT_MISSING_OR_INVALID_HOLD",
}


def _assert_disposition_reason(
    record: FH1LandmarkRecordV02,
    disposition: LandmarkDispositionV02,
) -> None:
    reasons = record.reason_codes
    assert _DISPOSITION_REASONS[disposition] in reasons
    assert all(len(reason) > 1 for reason in reasons)


@dataclass(frozen=True)
class _EligibleContext:
    foundation: object
    origin_bridge: object
    event: object
    eligibility: ScreeningEligibilityAssessmentV02
    universe: tuple[ImmutableIssueTimeRecord, ...]
    selection: IssueTimeSnapshotSelectionReceiptV02
    policy: object


def _eligible_context() -> _EligibleContext:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=1),
                    location_id="directed-link-origin",
                    map_sha=MAP_A,
                ),
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=4),
                    location_id="directed-link-later",
                    map_sha=MAP_B,
                ),
            )
        }
    )
    origin_bridge = _origin(foundation, tau0=_tau(120))
    event = _event(foundation)
    eligibility = issue_screening_eligibility_assessment_v02(origin_bridge, event_id="event-1")
    universe = (
        *_source_records(foundation),
        _observation("sensor-a", 0, EVENT_AT + timedelta(minutes=1, seconds=30)),
        _observation("sensor-a", 1, EVENT_AT + timedelta(minutes=2, seconds=30)),
        _observation("sensor-a", 2, EVENT_AT + timedelta(minutes=3, seconds=30)),
        _observation("sensor-b", 0, EVENT_AT + timedelta(minutes=2)),
    )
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


@pytest.mark.parametrize(
    ("as_of_decision", "expected"),
    [
        (EventScreeningDecision.ELIGIBLE, EligibilityState.ELIGIBLE),
        (EventScreeningDecision.INELIGIBLE, EligibilityState.INELIGIBLE),
        (EventScreeningDecision.UNKNOWN, EligibilityState.UNKNOWN),
    ],
)
def test_found_origin_eligibility_uses_as_of_issue_not_census_latest(
    as_of_decision: EventScreeningDecision,
    expected: EligibilityState,
) -> None:
    latest = _Revision(
        as_of_decision,
        EVENT_AT + timedelta(minutes=2),
        location_id=(
            "directed-link-latest" if as_of_decision is EventScreeningDecision.ELIGIBLE else None
        ),
        map_sha=MAP_B,
    )
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=1),
                    location_id="directed-link-origin",
                ),
                latest,
            )
        }
    )
    bridge = _origin(foundation, tau0=_tau(120))
    assessment = issue_screening_eligibility_assessment_v02(bridge, event_id="event-1")
    assert assessment.foundation_origin_status is OriginStatus.FOUND
    assert assessment.state is expected
    assert validate_screening_eligibility_assessment_v02(assessment, origin_bridge=bridge)


@pytest.mark.parametrize("census_decision", tuple(EventScreeningDecision))
def test_scientific_origin_hold_is_not_relabelled_by_census_latest(
    census_decision: EventScreeningDecision,
) -> None:
    revisions = [
        _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=1)),
        _Revision(
            EventScreeningDecision.ELIGIBLE,
            EVENT_AT + timedelta(minutes=2),
            location_id="directed-link-qualifying",
        ),
    ]
    if census_decision is not EventScreeningDecision.ELIGIBLE:
        revisions.append(_Revision(census_decision, EVENT_AT + timedelta(minutes=3)))
    foundation = _foundation({"event-1": tuple(revisions)})
    bridge = _origin(foundation)
    assessment = issue_screening_eligibility_assessment_v02(bridge, event_id="event-1")
    assessment_payload = _payload(assessment)
    assert assessment.foundation_origin_status is OriginStatus.SCIENTIFIC_UNKNOWN_HOLD
    assert assessment.state is EligibilityState.ELIGIBLE
    assert assessment_payload["eligibility_basis"] == ("QUALIFYING_VERSION_WITH_ORIGIN_UNRESOLVED")
    assert assessment_payload["census_screening_decision"] == census_decision.value

    record = compose_landmark_record_v02(
        _event(foundation),
        bridge,
        _policy(),
        screening_eligibility_assessment=assessment,
    )
    assert record.disposition is LandmarkDispositionV02.ORIGIN_UNKNOWN_HOLD
    _assert_disposition_reason(record, LandmarkDispositionV02.ORIGIN_UNKNOWN_HOLD)


def test_origin_bridge_rejects_self_consistent_rehashed_as_of_state_rewrite() -> None:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=1),
                    location_id="directed-link-origin",
                ),
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=2),
                    location_id="directed-link-as-of",
                ),
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=4),
                    location_id="directed-link-census",
                ),
            )
        }
    )
    bridge = _origin(foundation, tau0=_tau(120))

    def mutate(payload: dict[str, object]) -> None:
        rows = payload["rows"]
        counts = payload["counts"]
        assert isinstance(rows, list) and isinstance(rows[0], dict)
        assert isinstance(counts, dict)
        rows[0]["as_of_issue_decision"] = EventScreeningDecision.UNKNOWN.value
        rows[0]["as_of_issue_eligibility_state"] = EligibilityState.UNKNOWN.value
        decision_counts = rows[0]["per_version_decision_counts"]
        assert isinstance(decision_counts, dict)
        decision_counts[EventScreeningDecision.ELIGIBLE.value] = 2
        decision_counts[EventScreeningDecision.UNKNOWN.value] = 1
        state_counts = counts["as_of_issue_eligibility_state_counts"]
        assert isinstance(state_counts, dict)
        state_counts[EligibilityState.ELIGIBLE.value] = 0
        state_counts[EligibilityState.UNKNOWN.value] = 1

    _tamper_and_rehash(bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(OriginLandmarkBridgeError, match="factory-bound dependency replay"):
        _ = bridge.rows


def test_snapshot_selection_chooses_latest_preissue_and_audits_every_partition() -> None:
    context = _eligible_context()
    assert context.selection.counts == {
        "universe": 6,
        "selected": 3,
        "postissue": 2,
        "superseded_preissue": 1,
    }
    selected_ids = {record.record_id for record in context.selection.snapshot.records}
    assert selected_ids == {
        "version-event-1-0",
        "record-sensor-a-1",
        "record-sensor-b-0",
    }
    assert "version-event-1-1" not in selected_ids
    assert "record-sensor-a-2" not in selected_ids
    assert context.selection.snapshot_sha256 == context.selection.snapshot.snapshot_sha256
    assert validate_issue_time_snapshot_selection_receipt_v02(
        context.selection,
        screened_event=context.event,
        eligibility_assessment=context.eligibility,
        event_source_index=context.foundation.index,
        record_universe=context.universe,
    )


def test_snapshot_selection_is_deterministic_under_universe_permutation() -> None:
    context = _eligible_context()
    second = build_issue_time_snapshot_selection_receipt_v02(
        context.event,
        context.eligibility,
        context.foundation.index,
        tuple(reversed(context.universe)),
    )
    assert context.selection.canonical_json_bytes() == second.canonical_json_bytes()
    assert (
        context.selection.snapshot.canonical_json_bytes() == second.snapshot.canonical_json_bytes()
    )


def test_observation_universe_must_exactly_cover_all_indexed_source_revisions() -> None:
    context = _eligible_context()
    missing_postissue_source = tuple(
        record for record in context.universe if record.record_id != "version-event-1-1"
    )
    with pytest.raises(LandmarkRiskSetV02Error, match="exactly cover indexed"):
        build_issue_time_snapshot_selection_receipt_v02(
            context.event,
            context.eligibility,
            context.foundation.index,
            missing_postissue_source,
        )


def test_source_index_lineage_rejects_changed_raw_record_digest() -> None:
    context = _eligible_context()
    changed = tuple(
        replace(record, record_sha256=_sha("changed-source-bytes"))
        if record.record_id == "version-event-1-0"
        else record
        for record in context.universe
    )
    with pytest.raises(LandmarkRiskSetV02Error, match="exactly cover indexed"):
        build_issue_time_snapshot_selection_receipt_v02(
            context.event,
            context.eligibility,
            context.foundation.index,
            changed,
        )


def test_universe_rejects_duplicate_and_noncontiguous_observation_revisions() -> None:
    context = _eligible_context()
    duplicate = context.universe + (context.universe[0],)
    with pytest.raises(LandmarkRiskSetV02Error, match="duplicate record ids"):
        build_issue_time_snapshot_selection_receipt_v02(
            context.event,
            context.eligibility,
            context.foundation.index,
            duplicate,
        )

    source_only = _source_records(context.foundation)
    gap = source_only + (
        _observation("sensor-gap", 0, EVENT_AT + timedelta(minutes=1)),
        _observation("sensor-gap", 2, EVENT_AT + timedelta(minutes=2)),
    )
    with pytest.raises(LandmarkRiskSetV02Error, match="contiguous revisions"):
        build_issue_time_snapshot_selection_receipt_v02(
            context.event,
            context.eligibility,
            context.foundation.index,
            gap,
        )


@pytest.mark.parametrize(
    "decision", [EventScreeningDecision.INELIGIBLE, EventScreeningDecision.UNKNOWN]
)
def test_noneligible_event_cannot_receive_a_snapshot(
    decision: EventScreeningDecision,
) -> None:
    foundation = _foundation({"event-1": (_Revision(decision, EVENT_AT + timedelta(minutes=1)),)})
    bridge = _origin(foundation)
    eligibility = issue_screening_eligibility_assessment_v02(bridge, event_id="event-1")
    with pytest.raises(LandmarkRiskSetV02Error, match="only for as-of-issue ELIGIBLE plus FOUND"):
        build_issue_time_snapshot_selection_receipt_v02(
            _event(foundation),
            eligibility,
            foundation.index,
            _source_records(foundation),
        )


def test_rehashed_eligibility_state_tamper_is_rejected() -> None:
    context = _eligible_context()
    assessment = context.eligibility

    def mutate(payload: dict[str, object]) -> None:
        payload["state"] = EligibilityState.INELIGIBLE.value

    _tamper_and_rehash(assessment, digest_slot="_assessment_sha256", mutate=mutate)
    with pytest.raises(LandmarkRiskSetV02Error, match="FOUND eligibility must use as-of-issue"):
        _ = assessment.state


def test_eligibility_rejects_self_consistent_rehashed_as_of_state_rewrite() -> None:
    assessment = _eligible_context().eligibility

    def mutate(payload: dict[str, object]) -> None:
        payload["as_of_issue_decision"] = EventScreeningDecision.UNKNOWN.value
        payload["as_of_issue_eligibility_state"] = EligibilityState.UNKNOWN.value
        payload["state"] = EligibilityState.UNKNOWN.value

    _tamper_and_rehash(assessment, digest_slot="_assessment_sha256", mutate=mutate)
    with pytest.raises(LandmarkRiskSetV02Error, match="factory-bound bridge replay"):
        _ = assessment.state


def test_rehashed_snapshot_count_and_hash_tampering_is_rejected() -> None:
    context = _eligible_context()

    def mutate_count(payload: dict[str, object]) -> None:
        payload["selected_record_count"] = 4

    _tamper_and_rehash(
        context.selection,
        digest_slot="_receipt_sha256",
        mutate=mutate_count,
    )
    with pytest.raises(LandmarkRiskSetV02Error, match="selected_record_count drifted"):
        _ = context.selection.counts

    context = _eligible_context()

    def mutate_hash(payload: dict[str, object]) -> None:
        payload["universe_records_sha256"] = _sha("changed-universe")

    _tamper_and_rehash(
        context.selection,
        digest_slot="_receipt_sha256",
        mutate=mutate_hash,
    )
    with pytest.raises(LandmarkRiskSetV02Error, match="universe_records_sha256 drifted"):
        _ = context.selection.receipt_sha256


def test_selection_rejects_synchronized_source_raw_digest_and_snapshot_rewrite() -> None:
    context = _eligible_context()
    selection = context.selection
    issue_at = selection.issue_at
    original_snapshot = selection.snapshot
    forged_record_sha256 = _sha("forged-source-event-raw-record")
    tampered_snapshot = build_issue_time_snapshot(
        context.event,
        issue_at=issue_at,
        records=tuple(
            replace(record, record_sha256=forged_record_sha256)
            if record.record_id == "version-event-1-0"
            else record
            for record in original_snapshot.records
        ),
    )
    payload = _payload(selection)
    rows = payload["universe_records"]
    assert isinstance(rows, list)
    focal_rows = [
        row for row in rows if isinstance(row, dict) and row["record_id"] == "version-event-1-0"
    ]
    assert len(focal_rows) == 1
    focal_rows[0]["record_sha256"] = forged_record_sha256

    grouped: dict[str, list[dict[str, object]]] = {}
    postissue: list[dict[str, object]] = []
    checked_rows: list[dict[str, object]] = []
    for value in rows:
        assert isinstance(value, dict)
        row = value
        checked_rows.append(row)
        available_at = row["available_at"]
        assert isinstance(available_at, str) and available_at.endswith("Z")
        if datetime.fromisoformat(available_at[:-1] + "+00:00") > issue_at:
            postissue.append(row)
        else:
            logical_id = row["logical_observation_id"]
            assert isinstance(logical_id, str)
            grouped.setdefault(logical_id, []).append(row)
    selected = [group[-1] for group in grouped.values()]
    superseded = [row for group in grouped.values() for row in group[:-1]]

    def key(row: dict[str, object]) -> tuple[str, int, str]:
        return (
            str(row["logical_observation_id"]),
            int(row["revision_sequence"]),
            str(row["record_id"]),
        )

    partitions = {
        "universe": sorted(checked_rows, key=key),
        "selected": sorted(selected, key=key),
        "postissue": sorted(postissue, key=key),
        "superseded_preissue": sorted(superseded, key=key),
    }
    for name, partition in partitions.items():
        payload[f"{name}_record_count"] = len(partition)
        payload[f"{name}_records_sha256"] = hashlib.sha256(_canonical(partition)).hexdigest()
    payload["snapshot_sha256"] = tampered_snapshot.snapshot_sha256
    raw = _canonical(payload)
    object.__setattr__(selection, "_canonical_bytes", raw)
    object.__setattr__(selection, "_receipt_sha256", hashlib.sha256(raw).hexdigest())
    object.__setattr__(selection, "_snapshot", tampered_snapshot)

    with pytest.raises(
        LandmarkRiskSetV02Error,
        match="exactly cover indexed source-event revisions",
    ):
        _ = selection.snapshot


@pytest.mark.parametrize(
    "field",
    [
        "as_of_issue_source_event_version_sha256",
        "first_qualifying_source_event_version_sha256",
    ],
)
def test_compose_rejects_rehashed_selection_source_lineage_tamper(field: str) -> None:
    context = _eligible_context()
    issue = _issue_assessment(context, IssueTimeCascadeState.ABSENT)
    prospective = _prospective_assessment(context, ProspectiveRulesState.PASS)

    def mutate(payload: dict[str, object]) -> None:
        payload[field] = _sha(f"foreign-{field}")

    _tamper_and_rehash(
        context.selection,
        digest_slot="_receipt_sha256",
        mutate=mutate,
    )
    with pytest.raises(LandmarkRiskSetV02Error, match="binding|lineage|dependenc"):
        compose_landmark_record_v02(
            context.event,
            context.origin_bridge,
            context.policy,
            screening_eligibility_assessment=context.eligibility,
            snapshot_selection_receipt=context.selection,
            issue_time_cascade_assessment=issue,
            prospective_rules_assessment=prospective,
        )


def _issue_assessment(context: _EligibleContext, state: IssueTimeCascadeState):
    evidence = (
        ()
        if state is IssueTimeCascadeState.UNKNOWN
        else (context.selection.snapshot.records[0].record_id,)
    )
    return issue_issue_time_cascade_assessment(
        context.selection.snapshot,
        context.policy,
        state=state,
        evidence_record_ids=evidence,
        reason_codes=(f"ISSUE_{state.value}",),
    )


def _prospective_assessment(context: _EligibleContext, state: ProspectiveRulesState):
    evidence = (
        ()
        if state is ProspectiveRulesState.UNKNOWN
        else (context.selection.snapshot.records[0].record_id,)
    )
    return issue_prospective_rules_assessment(
        context.selection.snapshot,
        context.policy,
        state=state,
        evidence_record_ids=evidence,
        reason_codes=(f"PROSPECTIVE_{state.value}",),
    )


@pytest.mark.parametrize(
    ("issue_state", "prospective_state", "expected"),
    [
        (
            IssueTimeCascadeState.ABSENT,
            ProspectiveRulesState.PASS,
            LandmarkDispositionV02.ADMITTED,
        ),
        (
            IssueTimeCascadeState.ABSENT,
            ProspectiveRulesState.FAIL,
            LandmarkDispositionV02.OTHER_PROSPECTIVE_RULE_FAILED,
        ),
        (
            IssueTimeCascadeState.ABSENT,
            ProspectiveRulesState.UNKNOWN,
            LandmarkDispositionV02.OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD,
        ),
        (
            IssueTimeCascadeState.PRESENT,
            None,
            LandmarkDispositionV02.EXCLUDED_PREVALENT_CASCADE,
        ),
        (
            IssueTimeCascadeState.UNKNOWN,
            None,
            LandmarkDispositionV02.LANDMARK_STATE_UNKNOWN_HOLD,
        ),
    ],
)
def test_landmark_record_exact_state_machine(
    issue_state: IssueTimeCascadeState,
    prospective_state: ProspectiveRulesState | None,
    expected: LandmarkDispositionV02,
) -> None:
    context = _eligible_context()
    issue = _issue_assessment(context, issue_state)
    prospective = (
        None if prospective_state is None else _prospective_assessment(context, prospective_state)
    )
    record = compose_landmark_record_v02(
        context.event,
        context.origin_bridge,
        context.policy,
        screening_eligibility_assessment=context.eligibility,
        snapshot_selection_receipt=context.selection,
        issue_time_cascade_assessment=issue,
        prospective_rules_assessment=prospective,
    )
    assert record.disposition is expected
    assert record.admitted is (expected is LandmarkDispositionV02.ADMITTED)
    _assert_disposition_reason(record, expected)
    assert validate_landmark_record_v02(
        record,
        screened_event=context.event,
        origin_bridge=context.origin_bridge,
        policy=context.policy,
        screening_eligibility_assessment=context.eligibility,
        snapshot_selection_receipt=context.selection,
        issue_time_cascade_assessment=issue,
        prospective_rules_assessment=prospective,
    )


def test_missing_required_snapshot_is_technical_hold() -> None:
    context = _eligible_context()
    record = compose_landmark_record_v02(
        context.event,
        context.origin_bridge,
        context.policy,
        screening_eligibility_assessment=context.eligibility,
    )
    assert record.disposition is LandmarkDispositionV02.TECHNICAL_HOLD
    assert record.admitted is False
    _assert_disposition_reason(record, LandmarkDispositionV02.TECHNICAL_HOLD)


def test_record_preserves_scientific_reason_codes_from_v01_assessments() -> None:
    context = _eligible_context()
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
    _assert_disposition_reason(record, LandmarkDispositionV02.ADMITTED)
    assert "ISSUE_ABSENT" in record.reason_codes
    assert "PROSPECTIVE_PASS" in record.reason_codes


@pytest.mark.parametrize(
    ("decision", "expected"),
    [
        (
            EventScreeningDecision.INELIGIBLE,
            LandmarkDispositionV02.SCREENED_INELIGIBLE,
        ),
        (
            EventScreeningDecision.UNKNOWN,
            LandmarkDispositionV02.SCREENED_ELIGIBILITY_UNKNOWN,
        ),
    ],
)
def test_noneligible_landmark_record_has_no_snapshot_or_downstream_stages(
    decision: EventScreeningDecision,
    expected: LandmarkDispositionV02,
) -> None:
    foundation = _foundation({"event-1": (_Revision(decision, EVENT_AT + timedelta(minutes=1)),)})
    bridge = _origin(foundation)
    eligibility = issue_screening_eligibility_assessment_v02(bridge, event_id="event-1")
    record = compose_landmark_record_v02(
        _event(foundation),
        bridge,
        _policy(),
        screening_eligibility_assessment=eligibility,
    )
    assert record.disposition is expected
    assert record.issue_at is None
    _assert_disposition_reason(record, expected)


def test_unresolved_origin_is_origin_unknown_hold() -> None:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=1)),
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=2),
                    location_id="directed-link-1",
                ),
            )
        }
    )
    bridge = _origin(foundation)
    eligibility = issue_screening_eligibility_assessment_v02(bridge, event_id="event-1")
    record = compose_landmark_record_v02(
        _event(foundation),
        bridge,
        _policy(),
        screening_eligibility_assessment=eligibility,
    )
    assert eligibility.state is EligibilityState.ELIGIBLE
    assert record.disposition is LandmarkDispositionV02.ORIGIN_UNKNOWN_HOLD
    _assert_disposition_reason(record, LandmarkDispositionV02.ORIGIN_UNKNOWN_HOLD)


def test_raw_v01_eligibility_and_snapshot_are_rejected() -> None:
    context = _eligible_context()
    snapshot = context.selection.snapshot
    v01_eligibility = issue_eligibility_assessment(
        snapshot,
        context.policy,
        state=EligibilityState.ELIGIBLE,
        evidence_record_ids=(snapshot.records[0].record_id,),
        reason_codes=("V01_ELIGIBLE",),
    )
    with pytest.raises(TypeError, match="ScreeningEligibilityAssessmentV02"):
        compose_landmark_record_v02(
            context.event,
            context.origin_bridge,
            context.policy,
            screening_eligibility_assessment=v01_eligibility,  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError, match="IssueTimeSnapshotSelectionReceiptV02"):
        compose_landmark_record_v02(
            context.event,
            context.origin_bridge,
            context.policy,
            screening_eligibility_assessment=context.eligibility,
            snapshot_selection_receipt=snapshot,  # type: ignore[arg-type]
        )


def test_rehashed_landmark_disposition_tamper_is_rejected() -> None:
    context = _eligible_context()
    record = compose_landmark_record_v02(
        context.event,
        context.origin_bridge,
        context.policy,
        screening_eligibility_assessment=context.eligibility,
    )

    def mutate(payload: dict[str, object]) -> None:
        payload["disposition"] = LandmarkDispositionV02.ADMITTED.value
        payload["admitted"] = True

    _tamper_and_rehash(record, digest_slot="_record_sha256", mutate=mutate)
    with pytest.raises(LandmarkRiskSetV02Error, match="disposition drifted"):
        _ = record.disposition


def test_record_rejects_self_consistent_rehashed_internal_state_rewrite() -> None:
    context = _eligible_context()
    absent = _issue_assessment(context, IssueTimeCascadeState.ABSENT)
    passing = _prospective_assessment(context, ProspectiveRulesState.PASS)
    admitted = compose_landmark_record_v02(
        context.event,
        context.origin_bridge,
        context.policy,
        screening_eligibility_assessment=context.eligibility,
        snapshot_selection_receipt=context.selection,
        issue_time_cascade_assessment=absent,
        prospective_rules_assessment=passing,
    )
    present = _issue_assessment(context, IssueTimeCascadeState.PRESENT)
    excluded = compose_landmark_record_v02(
        context.event,
        context.origin_bridge,
        context.policy,
        screening_eligibility_assessment=context.eligibility,
        snapshot_selection_receipt=context.selection,
        issue_time_cascade_assessment=present,
    )
    excluded_payload = _payload(excluded)

    def mutate(payload: dict[str, object]) -> None:
        for field in (
            "admitted",
            "disposition",
            "issue_time_cascade",
            "other_prospective_rules",
            "reason_codes",
        ):
            payload[field] = excluded_payload[field]

    _tamper_and_rehash(admitted, digest_slot="_record_sha256", mutate=mutate)
    with pytest.raises(LandmarkRiskSetV02Error, match="factory-bound dependency replay"):
        _ = admitted.disposition
    with pytest.raises(LandmarkRiskSetV02Error, match="factory-bound dependency replay"):
        build_landmark_manifest_v02(
            context.foundation.source_bridge.screened_event_manifest,
            context.origin_bridge,
            context.policy,
            (admitted,),
        )


def _noneligible_manifest_context():
    foundation = _foundation(
        {
            "event-i": (
                _Revision(EventScreeningDecision.INELIGIBLE, EVENT_AT + timedelta(minutes=1)),
            ),
            "event-u": (
                _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=2)),
            ),
        }
    )
    bridge = _origin(foundation)
    policy = _policy()
    records = []
    for event in foundation.source_bridge.screened_event_manifest.events:
        eligibility = issue_screening_eligibility_assessment_v02(bridge, event_id=event.event_id)
        records.append(
            compose_landmark_record_v02(
                event,
                bridge,
                policy,
                screening_eligibility_assessment=eligibility,
            )
        )
    return foundation, bridge, policy, tuple(records)


def test_manifest_exact_cover_counts_replay_and_input_order_determinism() -> None:
    foundation, bridge, policy, records = _noneligible_manifest_context()
    screened_manifest = foundation.source_bridge.screened_event_manifest
    first = build_landmark_manifest_v02(screened_manifest, bridge, policy, records)
    second = build_landmark_manifest_v02(
        screened_manifest, bridge, policy, tuple(reversed(records))
    )
    assert first.event_ids == ("event-i", "event-u")
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    disposition_counts = first.counts["disposition_counts"]
    assert disposition_counts[LandmarkDispositionV02.SCREENED_ELIGIBILITY_UNKNOWN.value] == 1
    assert disposition_counts[LandmarkDispositionV02.SCREENED_INELIGIBLE.value] == 1
    for record in records:
        _assert_disposition_reason(record, record.disposition)
    assert validate_landmark_manifest_v02(
        first,
        screened_event_manifest=screened_manifest,
        origin_bridge=bridge,
        policy=policy,
        records=records,
    )


@pytest.mark.parametrize("mode", ["missing", "duplicate", "extra"])
def test_manifest_records_must_exactly_cover_screened_and_origin_rosters(mode: str) -> None:
    foundation, bridge, policy, records = _noneligible_manifest_context()
    if mode == "missing":
        supplied = records[:-1]
    elif mode == "duplicate":
        supplied = (records[0], records[0])
    else:
        supplied = records + (records[0],)
    with pytest.raises(LandmarkRiskSetV02Error, match="exactly cover|duplicate"):
        build_landmark_manifest_v02(
            foundation.source_bridge.screened_event_manifest,
            bridge,
            policy,
            supplied,
        )


def test_rehashed_manifest_count_tamper_is_rejected() -> None:
    foundation, bridge, policy, records = _noneligible_manifest_context()
    manifest = build_landmark_manifest_v02(
        foundation.source_bridge.screened_event_manifest,
        bridge,
        policy,
        records,
    )

    def mutate(payload: dict[str, object]) -> None:
        counts = payload["counts"]
        assert isinstance(counts, dict)
        counts["event_count"] = 3

    _tamper_and_rehash(manifest, digest_slot="_manifest_sha256", mutate=mutate)
    with pytest.raises(LandmarkRiskSetV02Error, match="count"):
        _ = manifest.counts


def test_manifest_rejects_self_consistent_rehashed_rows_and_counts_rewrite() -> None:
    foundation, bridge, policy, records = _noneligible_manifest_context()
    manifest = build_landmark_manifest_v02(
        foundation.source_bridge.screened_event_manifest,
        bridge,
        policy,
        records,
    )

    def mutate(payload: dict[str, object]) -> None:
        rows = payload["rows"]
        counts = payload["counts"]
        assert isinstance(rows, list) and len(rows) == 2
        assert isinstance(rows[0], dict) and isinstance(rows[1], dict)
        assert isinstance(counts, dict)
        source = rows[1]
        target = rows[0]
        for field in (
            "admitted",
            "disposition",
            "eligibility_state",
            "eligibility_status",
            "foundation_origin_status",
            "issue_at",
            "issue_time_cascade_state",
            "issue_time_cascade_status",
            "origin_status",
            "prospective_rules_state",
            "prospective_rules_status",
            "snapshot_selection_status",
        ):
            target[field] = source[field]
        target["landmark_record_sha256"] = _sha("rewritten-event-i-record")

        disposition_counts = counts["disposition_counts"]
        eligibility_counts = counts["eligibility_state_counts"]
        assert isinstance(disposition_counts, dict)
        assert isinstance(eligibility_counts, dict)
        disposition_counts[LandmarkDispositionV02.SCREENED_INELIGIBLE.value] = 0
        disposition_counts[LandmarkDispositionV02.SCREENED_ELIGIBILITY_UNKNOWN.value] = 2
        eligibility_counts[EligibilityState.INELIGIBLE.value] = 0
        eligibility_counts[EligibilityState.UNKNOWN.value] = 2

    _tamper_and_rehash(manifest, digest_slot="_manifest_sha256", mutate=mutate)
    with pytest.raises(LandmarkRiskSetV02Error, match="factory-bound dependency replay"):
        _ = manifest.counts


@pytest.mark.parametrize(
    "artifact_type",
    [
        ScreeningEligibilityAssessmentV02,
        IssueTimeSnapshotSelectionReceiptV02,
        FH1LandmarkRecordV02,
        FH1LandmarkManifestV02,
    ],
)
def test_v02_artifacts_are_factory_only_and_non_authorizing(artifact_type: type) -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        artifact_type()
    context = _eligible_context()
    assert all(value is False for value in context.eligibility.authority_flags.values())
    assert all(value is False for value in context.selection.authority_flags.values())
