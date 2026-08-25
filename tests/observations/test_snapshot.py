from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from cascade_pinn.observations import (
    DEVELOPMENT_EVIDENCE_STATUS,
    ExpectedObservationSlot,
    FeatureAvailabilitySpec,
    FeatureSource,
    ObservationRecord,
    ObservationTask,
    QCStatus,
    build_issue_time_snapshot,
)


BASE = datetime(2026, 3, 1, 0, 0, tzinfo=timezone.utc)
ISSUE = BASE + timedelta(minutes=10)


def spec(
    feature_id: str,
    source: FeatureSource,
    tasks: frozenset[ObservationTask],
    *,
    primary: bool = True,
) -> FeatureAvailabilitySpec:
    return FeatureAvailabilitySpec(
        feature_id=feature_id,
        source=source,
        observed_at_definition="source event timestamp",
        available_at_definition="first lawful model-access timestamp",
        revised_at_definition="version-specific lawful access timestamp",
        allowed_tasks=tasks,
        primary_prediction_allowed=primary,
    )


SPECS = (
    spec("speed", FeatureSource.SENSOR, frozenset(ObservationTask)),
    spec(
        "initial_location",
        FeatureSource.INCIDENT_REPORT,
        frozenset({ObservationTask.INCIDENT_AWARE}),
    ),
    spec("clearance_outcome", FeatureSource.OUTCOME, frozenset(), primary=False),
)


def observation(
    record_id: str,
    logical_id: str,
    *,
    feature_id: str = "speed",
    value: float | str = 20.0,
    measurement_minute: int = 5,
    event_minute: int | None = 5,
    received_minute: int = 6,
    available_minute: int = 7,
    revision_sequence: int = 0,
    qc_status: QCStatus = QCStatus.PASS,
) -> ObservationRecord:
    return ObservationRecord(
        record_id=record_id,
        logical_observation_id=logical_id,
        sensor_id="detector-1" if feature_id == "speed" else "incident-log",
        feature_id=feature_id,
        location_id="link-1",
        value=value,
        unit="m/s" if feature_id == "speed" else "category",
        measurement_time=BASE + timedelta(minutes=measurement_minute),
        event_time=None if event_minute is None else BASE + timedelta(minutes=event_minute),
        received_time=BASE + timedelta(minutes=received_minute),
        available_time=BASE + timedelta(minutes=available_minute),
        revision_sequence=revision_sequence,
        qc_status=qc_status,
    )


def test_snapshot_uses_latest_revision_available_at_issue_and_not_future_revision() -> None:
    records = (
        observation("r0", "o0", value=20.0, available_minute=6),
        observation("r1", "o0", value=18.0, available_minute=8, revision_sequence=1),
        observation(
            "r2",
            "o0",
            value=999.0,
            received_minute=11,
            available_minute=12,
            revision_sequence=2,
        ),
    )
    snapshot = build_issue_time_snapshot(
        records,
        SPECS,
        issue_time=ISSUE,
        task=ObservationTask.SENSOR_ONLY,
    )

    assert tuple(record.value for record in snapshot.records) == (18.0,)
    assert snapshot.audit.superseded_before_issue_count == 1
    assert snapshot.audit.excluded_count("post_issue_revision") == 1
    assert snapshot.evidence_status == DEVELOPMENT_EVIDENCE_STATUS


def test_appending_a_post_issue_revision_cannot_change_model_visible_records() -> None:
    early = observation("r0", "o0", value=20.0, available_minute=6)
    future_revision = observation(
        "r1",
        "o0",
        value=-999.0,
        received_minute=12,
        available_minute=13,
        revision_sequence=1,
    )
    base = build_issue_time_snapshot(
        (early,), SPECS, issue_time=ISSUE, task=ObservationTask.SENSOR_ONLY
    )
    with_future = build_issue_time_snapshot(
        (early, future_revision),
        SPECS,
        issue_time=ISSUE,
        task=ObservationTask.SENSOR_ONLY,
    )
    assert with_future.records == base.records


def test_all_four_clocks_are_checked_at_issue_time() -> None:
    # Chronology makes a future measurement/event also future received.  The
    # frozen reason ordering proves neither future timestamp slips through.
    records = (
        observation(
            "future-measurement",
            "o1",
            measurement_minute=11,
            event_minute=None,
            received_minute=12,
            available_minute=13,
        ),
        observation(
            "future-event",
            "o2",
            measurement_minute=5,
            event_minute=11,
            received_minute=12,
            available_minute=13,
        ),
        observation(
            "not-received",
            "o3",
            received_minute=11,
            available_minute=12,
        ),
        observation(
            "not-available",
            "o4",
            received_minute=9,
            available_minute=11,
        ),
        observation(
            "at-cutoff",
            "o5",
            received_minute=10,
            available_minute=10,
        ),
    )
    snapshot = build_issue_time_snapshot(
        records, SPECS, issue_time=ISSUE, task=ObservationTask.SENSOR_ONLY
    )
    assert tuple(record.record_id for record in snapshot.records) == ("at-cutoff",)
    assert snapshot.audit.excluded_count("future_measurement_time") == 1
    assert snapshot.audit.excluded_count("future_event_time") == 1
    assert snapshot.audit.excluded_count("not_received_by_issue_time") == 1
    assert snapshot.audit.excluded_count("not_available_by_issue_time") == 1


def test_sensor_only_and_incident_aware_information_sets_are_distinct() -> None:
    speed = observation("speed", "speed")
    report = observation(
        "report",
        "report",
        feature_id="initial_location",
        value="link-1",
    )
    sensor_only = build_issue_time_snapshot(
        (speed, report), SPECS, issue_time=ISSUE, task=ObservationTask.SENSOR_ONLY
    )
    incident_aware = build_issue_time_snapshot(
        (speed, report), SPECS, issue_time=ISSUE, task=ObservationTask.INCIDENT_AWARE
    )

    assert tuple(record.feature_id for record in sensor_only.records) == ("speed",)
    assert sensor_only.audit.excluded_count("forbidden_for_task") == 1
    assert {record.feature_id for record in incident_aware.records} == {
        "speed",
        "initial_location",
    }


def test_outcome_and_failed_qc_are_never_model_visible() -> None:
    outcome = observation(
        "outcome",
        "outcome",
        feature_id="clearance_outcome",
        value="cleared",
    )
    failed = observation("failed", "failed", qc_status=QCStatus.FAIL)
    snapshot = build_issue_time_snapshot(
        (outcome, failed), SPECS, issue_time=ISSUE, task=ObservationTask.INCIDENT_AWARE
    )
    assert snapshot.records == ()
    assert snapshot.audit.excluded_count("audit_only_feature") == 1
    assert snapshot.audit.excluded_count("qc_rejected") == 1


def test_delay_and_expected_slot_missingness_are_audited_without_imputation() -> None:
    present = observation("present", "present", received_minute=6, available_minute=8)
    late = observation(
        "late",
        "late",
        measurement_minute=6,
        event_minute=6,
        received_minute=9,
        available_minute=11,
    )
    expected = (
        ExpectedObservationSlot("detector-1", "speed", "link-1", BASE + timedelta(minutes=5)),
        ExpectedObservationSlot("detector-1", "speed", "link-1", BASE + timedelta(minutes=6)),
        ExpectedObservationSlot("detector-2", "speed", "link-2", BASE + timedelta(minutes=7)),
    )
    snapshot = build_issue_time_snapshot(
        (present, late),
        SPECS,
        issue_time=ISSUE,
        task=ObservationTask.SENSOR_ONLY,
        expected_slots=expected,
    )

    audit = snapshot.audit
    assert audit.measurement_to_received.median_seconds == 60.0
    assert audit.measurement_to_available.median_seconds == 180.0
    assert audit.missingness.expected_count == 3
    assert audit.missingness.observed_expected_count == 1
    assert audit.missingness.missing_count == 2
    assert audit.missingness.missing_fraction == pytest.approx(2 / 3)
    assert dict(audit.missingness.missing_by_feature) == {"speed": 2}
    assert dict(audit.missingness.missing_by_reason) == {
        "no_record": 1,
        "not_available_by_issue_time": 1,
    }
    assert len(snapshot.records) == 1  # no silent fill


def test_unknown_features_duplicate_records_and_duplicate_slots_fail_closed() -> None:
    unknown = observation("unknown", "unknown", feature_id="unregistered")
    with pytest.raises(KeyError, match="unknown feature_id"):
        build_issue_time_snapshot(
            (unknown,), SPECS, issue_time=ISSUE, task=ObservationTask.SENSOR_ONLY
        )

    duplicate = observation("dup", "one")
    with pytest.raises(ValueError, match="duplicate record_id"):
        build_issue_time_snapshot(
            (duplicate, observation("dup", "two")),
            SPECS,
            issue_time=ISSUE,
            task=ObservationTask.SENSOR_ONLY,
        )

    slot = ExpectedObservationSlot(
        "detector-1", "speed", "link-1", BASE + timedelta(minutes=5)
    )
    with pytest.raises(ValueError, match="duplicate expected observation slot"):
        build_issue_time_snapshot(
            (),
            SPECS,
            issue_time=ISSUE,
            task=ObservationTask.SENSOR_ONLY,
            expected_slots=(slot, slot),
        )


def test_revision_identity_fields_cannot_change() -> None:
    first = observation("r0", "same", value=20.0, available_minute=6)
    changed_sensor = ObservationRecord(
        record_id="r1",
        logical_observation_id="same",
        sensor_id="other-detector",
        feature_id="speed",
        location_id="link-1",
        value=19.0,
        unit="m/s",
        measurement_time=BASE + timedelta(minutes=5),
        event_time=BASE + timedelta(minutes=5),
        received_time=BASE + timedelta(minutes=7),
        available_time=BASE + timedelta(minutes=8),
        revision_sequence=1,
    )
    with pytest.raises(ValueError, match="changes immutable identity"):
        build_issue_time_snapshot(
            (first, changed_sensor),
            SPECS,
            issue_time=ISSUE,
            task=ObservationTask.SENSOR_ONLY,
        )


def test_post_issue_revision_cannot_hide_an_identity_change() -> None:
    first = observation("r0", "same", value=20.0, available_minute=6)
    future_changed_sensor = ObservationRecord(
        record_id="r1",
        logical_observation_id="same",
        sensor_id="other-detector",
        feature_id="speed",
        location_id="link-1",
        value=19.0,
        unit="m/s",
        measurement_time=BASE + timedelta(minutes=5),
        event_time=BASE + timedelta(minutes=5),
        received_time=BASE + timedelta(minutes=11),
        available_time=BASE + timedelta(minutes=12),
        revision_sequence=1,
    )

    with pytest.raises(ValueError, match="changes immutable identity"):
        build_issue_time_snapshot(
            (first, future_changed_sensor),
            SPECS,
            issue_time=ISSUE,
            task=ObservationTask.SENSOR_ONLY,
        )


def test_post_issue_revision_cannot_hide_a_duplicate_sequence() -> None:
    first = observation("r0", "same", value=20.0, available_minute=6)
    future_duplicate = observation(
        "r1",
        "same",
        value=19.0,
        received_minute=11,
        available_minute=12,
        revision_sequence=0,
    )

    with pytest.raises(ValueError, match="duplicate revision_sequence"):
        build_issue_time_snapshot(
            (first, future_duplicate),
            SPECS,
            issue_time=ISSUE,
            task=ObservationTask.SENSOR_ONLY,
        )


def test_post_issue_revisions_cannot_hide_availability_time_regression() -> None:
    first = observation("r0", "same", value=20.0, available_minute=6)
    future_first = observation(
        "r1",
        "same",
        value=19.0,
        received_minute=11,
        available_minute=13,
        revision_sequence=1,
    )
    future_regression = observation(
        "r2",
        "same",
        value=18.0,
        received_minute=11,
        available_minute=12,
        revision_sequence=2,
    )

    with pytest.raises(ValueError, match="strictly increasing available_time"):
        build_issue_time_snapshot(
            (first, future_first, future_regression),
            SPECS,
            issue_time=ISSUE,
            task=ObservationTask.SENSOR_ONLY,
        )
