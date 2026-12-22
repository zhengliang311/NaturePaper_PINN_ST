"""Immutable issue-time observation contracts.

The objects in this module encode information availability, not scientific
validity.  They are development infrastructure and cannot, by themselves,
constitute GP3 evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from types import MappingProxyType
from typing import Mapping, TypeAlias


DEVELOPMENT_EVIDENCE_STATUS = "DEVELOPMENT_ONLY_NOT_GP3_EVIDENCE"


def _nonempty_text(value: str, *, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _utc_datetime(value: datetime, *, name: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


class ObservationTask(str, Enum):
    """The two mutually exclusive GP3 information tasks."""

    SENSOR_ONLY = "sensor_only_detection_localisation"
    INCIDENT_AWARE = "incident_aware_prognosis"


class FeatureSource(str, Enum):
    """Information class used to enforce task-specific visibility."""

    SENSOR = "sensor"
    STATIC_CONTEXT = "static_context"
    INCIDENT_REPORT = "incident_report"
    PLANNED_CONTROL = "planned_control"
    OUTCOME = "outcome"
    POSTHOC_REVISION = "posthoc_revision"


class QCStatus(str, Enum):
    """Quality-control state attached to a single record version."""

    PASS = "pass"
    SUSPECT = "suspect"
    FAIL = "fail"
    NOT_ASSESSED = "not_assessed"


ScalarValue: TypeAlias = bool | int | float | str


def _immutable_metadata(value: Mapping[str, str] | None) -> Mapping[str, str]:
    if value is None:
        return MappingProxyType({})
    if not isinstance(value, Mapping):
        raise TypeError("metadata must be a mapping or None")
    normalized: dict[str, str] = {}
    for key, item in value.items():
        normalized[_nonempty_text(key, name="metadata key")] = _nonempty_text(
            item, name="metadata value"
        )
    return MappingProxyType(dict(sorted(normalized.items())))


@dataclass(frozen=True, slots=True)
class ObservationRecord:
    """One immutable, versioned observation as seen by a source system.

    ``logical_observation_id`` is stable across revisions.  Every correction
    is represented by a new record with a larger ``revision_sequence`` and
    its own availability clock.  This lets a snapshot retain the last version
    genuinely available at issue time while ignoring later corrections.
    """

    record_id: str
    logical_observation_id: str
    sensor_id: str
    feature_id: str
    location_id: str
    value: ScalarValue
    unit: str
    measurement_time: datetime
    event_time: datetime | None
    received_time: datetime
    available_time: datetime
    qc_status: QCStatus = QCStatus.PASS
    revision_sequence: int = 0
    metadata: Mapping[str, str] | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "record_id",
            "logical_observation_id",
            "sensor_id",
            "feature_id",
            "location_id",
            "unit",
        ):
            object.__setattr__(
                self,
                field_name,
                _nonempty_text(getattr(self, field_name), name=field_name),
            )

        if isinstance(self.value, float):
            if self.value != self.value or self.value in (float("inf"), float("-inf")):
                raise ValueError("value must be finite")
        elif not isinstance(self.value, (bool, int, str)):
            raise TypeError("value must be an immutable scalar (bool, int, float, or str)")
        if isinstance(self.value, str):
            object.__setattr__(self, "value", _nonempty_text(self.value, name="value"))

        measurement_time = _utc_datetime(self.measurement_time, name="measurement_time")
        event_time = (
            None if self.event_time is None else _utc_datetime(self.event_time, name="event_time")
        )
        received_time = _utc_datetime(self.received_time, name="received_time")
        available_time = _utc_datetime(self.available_time, name="available_time")
        if measurement_time > received_time:
            raise ValueError("measurement_time must not be after received_time")
        if event_time is not None and event_time > received_time:
            raise ValueError("event_time must not be after received_time")
        if received_time > available_time:
            raise ValueError("received_time must not be after available_time")
        if not isinstance(self.qc_status, QCStatus):
            raise TypeError("qc_status must be a QCStatus")
        if isinstance(self.revision_sequence, bool) or not isinstance(self.revision_sequence, int):
            raise TypeError("revision_sequence must be an integer")
        if self.revision_sequence < 0:
            raise ValueError("revision_sequence must be non-negative")

        object.__setattr__(self, "measurement_time", measurement_time)
        object.__setattr__(self, "event_time", event_time)
        object.__setattr__(self, "received_time", received_time)
        object.__setattr__(self, "available_time", available_time)
        object.__setattr__(self, "metadata", _immutable_metadata(self.metadata))

    @property
    def measurement_to_available_seconds(self) -> float:
        return (self.available_time - self.measurement_time).total_seconds()

    @property
    def measurement_to_received_seconds(self) -> float:
        return (self.received_time - self.measurement_time).total_seconds()


@dataclass(frozen=True, slots=True)
class FeatureAvailabilitySpec:
    """Frozen semantics and task permissions for one feature.

    Actual eligibility is always decided from each record's ``available_time``
    in addition to these semantic declarations.  A permissive declaration can
    never override the issue-time clock.
    """

    feature_id: str
    source: FeatureSource
    observed_at_definition: str
    available_at_definition: str
    revised_at_definition: str
    allowed_tasks: frozenset[ObservationTask]
    primary_prediction_allowed: bool = True
    allow_future_measurement_time: bool = False
    allow_future_event_time: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "feature_id", _nonempty_text(self.feature_id, name="feature_id"))
        if not isinstance(self.source, FeatureSource):
            raise TypeError("source must be a FeatureSource")
        for field_name in (
            "observed_at_definition",
            "available_at_definition",
            "revised_at_definition",
        ):
            object.__setattr__(
                self,
                field_name,
                _nonempty_text(getattr(self, field_name), name=field_name),
            )
        try:
            tasks = frozenset(self.allowed_tasks)
        except TypeError as exc:
            raise TypeError("allowed_tasks must be an iterable of ObservationTask") from exc
        if any(not isinstance(task, ObservationTask) for task in tasks):
            raise TypeError("allowed_tasks entries must be ObservationTask values")

        if self.source is FeatureSource.INCIDENT_REPORT and ObservationTask.SENSOR_ONLY in tasks:
            raise ValueError("incident-report features are forbidden in the sensor-only task")
        post_outcome_sources = {FeatureSource.OUTCOME, FeatureSource.POSTHOC_REVISION}
        if self.source in post_outcome_sources and (self.primary_prediction_allowed or tasks):
            raise ValueError("outcome/posthoc features must be audit-only and allowed in no task")
        if self.primary_prediction_allowed and not tasks:
            raise ValueError("a primary-prediction feature must allow at least one task")
        if self.allow_future_measurement_time or self.allow_future_event_time:
            raise ValueError(
                "future measurement/event times are prohibited in the current GP3 contract; "
                "known plans require a separate frozen planned-value representation"
            )
        object.__setattr__(self, "allowed_tasks", tasks)


@dataclass(frozen=True, slots=True)
class ObservationTaskContract:
    """A single frozen primary task and, optionally, the other as support."""

    primary_task: ObservationTask
    supporting_task: ObservationTask | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.primary_task, ObservationTask):
            raise TypeError("primary_task must be one ObservationTask")
        if self.supporting_task is not None:
            if not isinstance(self.supporting_task, ObservationTask):
                raise TypeError("supporting_task must be an ObservationTask or None")
            if self.supporting_task is self.primary_task:
                raise ValueError("supporting_task must differ from the unique primary_task")


@dataclass(frozen=True, slots=True)
class ExpectedObservationSlot:
    """One preregistered sensor-feature-time slot used for missingness audits."""

    sensor_id: str
    feature_id: str
    location_id: str
    measurement_time: datetime

    def __post_init__(self) -> None:
        for field_name in ("sensor_id", "feature_id", "location_id"):
            object.__setattr__(
                self,
                field_name,
                _nonempty_text(getattr(self, field_name), name=field_name),
            )
        object.__setattr__(
            self,
            "measurement_time",
            _utc_datetime(self.measurement_time, name="measurement_time"),
        )

    @property
    def key(self) -> tuple[str, str, str, datetime]:
        return (self.sensor_id, self.feature_id, self.location_id, self.measurement_time)


def validate_unique_feature_specs(
    specs: tuple[FeatureAvailabilitySpec, ...] | list[FeatureAvailabilitySpec],
) -> Mapping[str, FeatureAvailabilitySpec]:
    """Return a read-only feature registry after rejecting duplicate ids."""

    registry: dict[str, FeatureAvailabilitySpec] = {}
    for spec in specs:
        if not isinstance(spec, FeatureAvailabilitySpec):
            raise TypeError("all feature specs must be FeatureAvailabilitySpec instances")
        if spec.feature_id in registry:
            raise ValueError(f"duplicate feature specification: {spec.feature_id}")
        registry[spec.feature_id] = spec
    if not registry:
        raise ValueError("at least one feature specification is required")
    return MappingProxyType(dict(sorted(registry.items())))
