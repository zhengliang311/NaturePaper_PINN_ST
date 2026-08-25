from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from cascade_pinn.observations import (
    DEVELOPMENT_EVIDENCE_STATUS,
    FeatureAvailabilitySpec,
    FeatureSource,
    ObservationRecord,
    ObservationTask,
    ObservationTaskContract,
    QCStatus,
)


T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def sensor_spec() -> FeatureAvailabilitySpec:
    return FeatureAvailabilitySpec(
        feature_id="speed",
        source=FeatureSource.SENSOR,
        observed_at_definition="detector sample close time",
        available_at_definition="quality-controlled ingestion time",
        revised_at_definition="new version availability time",
        allowed_tasks=frozenset(ObservationTask),
    )


def record(**overrides: object) -> ObservationRecord:
    values: dict[str, object] = {
        "record_id": "r0",
        "logical_observation_id": "o0",
        "sensor_id": "s0",
        "feature_id": "speed",
        "location_id": "link0",
        "value": 12.5,
        "unit": "m/s",
        "measurement_time": T0,
        "event_time": T0,
        "received_time": T0 + timedelta(seconds=2),
        "available_time": T0 + timedelta(seconds=5),
        "qc_status": QCStatus.PASS,
        "metadata": {"source_version": "v1"},
    }
    values.update(overrides)
    return ObservationRecord(**values)  # type: ignore[arg-type]


def test_observation_record_is_frozen_and_metadata_is_read_only() -> None:
    item = record()

    with pytest.raises(FrozenInstanceError):
        item.value = 10.0  # type: ignore[misc]
    with pytest.raises(TypeError):
        item.metadata["source_version"] = "changed"  # type: ignore[index]

    assert item.measurement_to_received_seconds == 2.0
    assert item.measurement_to_available_seconds == 5.0


def test_datetimes_are_normalised_to_utc_but_must_be_timezone_aware() -> None:
    plus_eight = timezone(timedelta(hours=8))
    item = record(
        measurement_time=datetime(2026, 1, 1, 20, 0, tzinfo=plus_eight),
        event_time=datetime(2026, 1, 1, 20, 0, tzinfo=plus_eight),
        received_time=datetime(2026, 1, 1, 20, 0, 2, tzinfo=plus_eight),
        available_time=datetime(2026, 1, 1, 20, 0, 5, tzinfo=plus_eight),
    )
    assert item.measurement_time == T0
    assert item.measurement_time.tzinfo is timezone.utc

    with pytest.raises(ValueError, match="timezone-aware"):
        record(measurement_time=datetime(2026, 1, 1, 12, 0))


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"measurement_time": T0 + timedelta(seconds=3)}, "measurement_time"),
        ({"event_time": T0 + timedelta(seconds=3)}, "event_time"),
        ({"available_time": T0 + timedelta(seconds=1)}, "received_time"),
    ],
)
def test_record_rejects_impossible_source_clock_order(
    overrides: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        record(**overrides)


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), None, [1.0]])
def test_record_rejects_missing_nonfinite_or_mutable_values(bad_value: object) -> None:
    with pytest.raises((TypeError, ValueError)):
        record(value=bad_value)


def test_incident_report_is_never_legal_for_sensor_only_task() -> None:
    with pytest.raises(ValueError, match="sensor-only"):
        FeatureAvailabilitySpec(
            feature_id="reported_location",
            source=FeatureSource.INCIDENT_REPORT,
            observed_at_definition="initial report event time",
            available_at_definition="report ingestion time",
            revised_at_definition="revision ingestion time",
            allowed_tasks=frozenset(
                {ObservationTask.SENSOR_ONLY, ObservationTask.INCIDENT_AWARE}
            ),
        )


@pytest.mark.parametrize("source", [FeatureSource.OUTCOME, FeatureSource.POSTHOC_REVISION])
def test_outcome_and_posthoc_features_are_forced_to_audit_only(source: FeatureSource) -> None:
    with pytest.raises(ValueError, match="audit-only"):
        FeatureAvailabilitySpec(
            feature_id=source.value,
            source=source,
            observed_at_definition="after event",
            available_at_definition="after outcome",
            revised_at_definition="after review",
            allowed_tasks=frozenset({ObservationTask.INCIDENT_AWARE}),
        )


def test_current_contract_refuses_future_time_exceptions() -> None:
    with pytest.raises(ValueError, match="future measurement/event times"):
        FeatureAvailabilitySpec(
            feature_id="future_spat",
            source=FeatureSource.PLANNED_CONTROL,
            observed_at_definition="future execution",
            available_at_definition="plan publication",
            revised_at_definition="plan revision",
            allowed_tasks=frozenset(ObservationTask),
            allow_future_event_time=True,
        )


def test_task_contract_has_exactly_one_primary_task() -> None:
    contract = ObservationTaskContract(
        primary_task=ObservationTask.SENSOR_ONLY,
        supporting_task=ObservationTask.INCIDENT_AWARE,
    )
    assert contract.primary_task is ObservationTask.SENSOR_ONLY

    with pytest.raises(ValueError, match="must differ"):
        ObservationTaskContract(
            primary_task=ObservationTask.SENSOR_ONLY,
            supporting_task=ObservationTask.SENSOR_ONLY,
        )


def test_development_status_constant_is_unambiguous() -> None:
    assert DEVELOPMENT_EVIDENCE_STATUS == "DEVELOPMENT_ONLY_NOT_GP3_EVIDENCE"
    assert sensor_spec().primary_prediction_allowed
