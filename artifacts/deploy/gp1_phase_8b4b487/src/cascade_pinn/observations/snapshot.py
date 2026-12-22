"""Leakage-resistant construction of observations available at issue time."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from .model import (
    DEVELOPMENT_EVIDENCE_STATUS,
    ExpectedObservationSlot,
    FeatureAvailabilitySpec,
    ObservationRecord,
    ObservationTask,
    QCStatus,
    _utc_datetime,
    validate_unique_feature_specs,
)


def _quantile(values: tuple[float, ...], probability: float) -> float | None:
    if not values:
        return None
    ordered = tuple(sorted(values))
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] * (1.0 - fraction) + ordered[upper] * fraction


@dataclass(frozen=True, slots=True)
class DelaySummary:
    count: int
    minimum_seconds: float | None
    median_seconds: float | None
    p95_seconds: float | None
    maximum_seconds: float | None

    @classmethod
    def from_values(cls, values: Iterable[float]) -> DelaySummary:
        normalized = tuple(float(value) for value in values)
        if not normalized:
            return cls(0, None, None, None, None)
        return cls(
            count=len(normalized),
            minimum_seconds=min(normalized),
            median_seconds=_quantile(normalized, 0.5),
            p95_seconds=_quantile(normalized, 0.95),
            maximum_seconds=max(normalized),
        )


@dataclass(frozen=True, slots=True)
class MissingnessAudit:
    expected_count: int
    observed_expected_count: int
    missing_count: int
    missing_fraction: float
    missing_by_feature: tuple[tuple[str, int], ...]
    missing_by_reason: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class ObservationAudit:
    input_record_count: int
    included_version_count: int
    included_logical_observation_count: int
    superseded_before_issue_count: int
    excluded_by_reason: tuple[tuple[str, int], ...]
    measurement_to_received: DelaySummary
    measurement_to_available: DelaySummary
    missingness: MissingnessAudit

    def excluded_count(self, reason: str) -> int:
        return dict(self.excluded_by_reason).get(reason, 0)


@dataclass(frozen=True, slots=True)
class ObservationSnapshot:
    issue_time: datetime
    task: ObservationTask
    records: tuple[ObservationRecord, ...]
    audit: ObservationAudit
    evidence_status: str = DEVELOPMENT_EVIDENCE_STATUS

    def __post_init__(self) -> None:
        if self.evidence_status != DEVELOPMENT_EVIDENCE_STATUS:
            raise ValueError("observation snapshots cannot be labelled as GP3 scientific evidence")


def _record_slot_key(record: ObservationRecord) -> tuple[str, str, str, datetime]:
    return (
        record.sensor_id,
        record.feature_id,
        record.location_id,
        record.measurement_time,
    )


def _exclusion_reason(
    record: ObservationRecord,
    spec: FeatureAvailabilitySpec,
    *,
    issue_time: datetime,
    task: ObservationTask,
    accepted_qc: frozenset[QCStatus],
) -> str | None:
    # The order is deliberate and frozen: it gives mutually exclusive audit
    # counts without ever admitting a record that violates another time clock.
    if record.measurement_time > issue_time:
        return "future_measurement_time"
    if record.event_time is not None and record.event_time > issue_time:
        return "future_event_time"
    if record.revision_sequence > 0 and (
        record.received_time > issue_time or record.available_time > issue_time
    ):
        return "post_issue_revision"
    if record.received_time > issue_time:
        return "not_received_by_issue_time"
    if record.available_time > issue_time:
        return "not_available_by_issue_time"
    if not spec.primary_prediction_allowed:
        return "audit_only_feature"
    if task not in spec.allowed_tasks:
        return "forbidden_for_task"
    if record.qc_status not in accepted_qc:
        return "qc_rejected"
    return None


def _validate_revision_group(records: list[ObservationRecord]) -> None:
    first = records[0]
    invariant = (
        first.sensor_id,
        first.feature_id,
        first.location_id,
        first.measurement_time,
        first.event_time,
        first.unit,
    )
    ordered_by_revision = sorted(records, key=lambda item: item.revision_sequence)
    previous_available: datetime | None = None
    sequences: set[int] = set()
    for record in ordered_by_revision:
        candidate = (
            record.sensor_id,
            record.feature_id,
            record.location_id,
            record.measurement_time,
            record.event_time,
            record.unit,
        )
        if candidate != invariant:
            raise ValueError(
                f"revision group {first.logical_observation_id!r} changes immutable identity fields"
            )
        if record.revision_sequence in sequences:
            raise ValueError(
                f"revision group {first.logical_observation_id!r} has duplicate revision_sequence"
            )
        sequences.add(record.revision_sequence)
        if previous_available is not None and record.available_time <= previous_available:
            raise ValueError(
                f"revision group {first.logical_observation_id!r} must have strictly increasing "
                "available_time by revision_sequence"
            )
        previous_available = record.available_time


def _missingness_audit(
    expected_slots: tuple[ExpectedObservationSlot, ...],
    *,
    records: tuple[ObservationRecord, ...],
    all_records: tuple[ObservationRecord, ...],
    issue_time: datetime,
    registry: dict[str, FeatureAvailabilitySpec] | object,
    task: ObservationTask,
    accepted_qc: frozenset[QCStatus],
) -> MissingnessAudit:
    eligible_expected: list[ExpectedObservationSlot] = []
    seen_expected: set[tuple[str, str, str, datetime]] = set()
    for slot in expected_slots:
        if not isinstance(slot, ExpectedObservationSlot):
            raise TypeError("expected_slots entries must be ExpectedObservationSlot instances")
        if slot.key in seen_expected:
            raise ValueError(f"duplicate expected observation slot: {slot.key!r}")
        seen_expected.add(slot.key)
        if slot.feature_id not in registry:
            raise KeyError(f"expected slot uses unknown feature_id: {slot.feature_id}")
        spec = registry[slot.feature_id]
        if (
            slot.measurement_time <= issue_time
            and spec.primary_prediction_allowed
            and task in spec.allowed_tasks
        ):
            eligible_expected.append(slot)

    observed_keys = {_record_slot_key(record) for record in records}
    all_by_key: dict[tuple[str, str, str, datetime], list[ObservationRecord]] = defaultdict(list)
    for record in all_records:
        all_by_key[_record_slot_key(record)].append(record)

    missing_by_feature: Counter[str] = Counter()
    missing_by_reason: Counter[str] = Counter()
    observed = 0
    for slot in eligible_expected:
        if slot.key in observed_keys:
            observed += 1
            continue
        missing_by_feature[slot.feature_id] += 1
        candidates = all_by_key.get(slot.key, [])
        if not candidates:
            missing_by_reason["no_record"] += 1
            continue
        reasons = {
            _exclusion_reason(
                record,
                registry[record.feature_id],
                issue_time=issue_time,
                task=task,
                accepted_qc=accepted_qc,
            )
            for record in candidates
        }
        priority = (
            "not_received_by_issue_time",
            "not_available_by_issue_time",
            "post_issue_revision",
            "qc_rejected",
            "future_measurement_time",
            "future_event_time",
            "forbidden_for_task",
            "audit_only_feature",
        )
        reason = next((item for item in priority if item in reasons), "no_eligible_version")
        missing_by_reason[reason] += 1

    expected_count = len(eligible_expected)
    missing_count = expected_count - observed
    fraction = 0.0 if expected_count == 0 else missing_count / expected_count
    return MissingnessAudit(
        expected_count=expected_count,
        observed_expected_count=observed,
        missing_count=missing_count,
        missing_fraction=fraction,
        missing_by_feature=tuple(sorted(missing_by_feature.items())),
        missing_by_reason=tuple(sorted(missing_by_reason.items())),
    )


def build_issue_time_snapshot(
    records: Iterable[ObservationRecord],
    feature_specs: Iterable[FeatureAvailabilitySpec],
    *,
    issue_time: datetime,
    task: ObservationTask,
    expected_slots: Iterable[ExpectedObservationSlot] = (),
    accepted_qc: frozenset[QCStatus] = frozenset({QCStatus.PASS}),
) -> ObservationSnapshot:
    """Build the unique record versions lawfully visible at ``issue_time``.

    The function is deliberately non-imputing: missingness is audited and
    returned, never silently filled.  Imputation models belong to the frozen
    split pipeline and must be fitted on train only.
    """

    issue_time = _utc_datetime(issue_time, name="issue_time")
    if not isinstance(task, ObservationTask):
        raise TypeError("task must be exactly one ObservationTask")
    if not isinstance(accepted_qc, frozenset) or not accepted_qc:
        raise ValueError("accepted_qc must be a non-empty frozenset of QCStatus")
    if any(not isinstance(status, QCStatus) for status in accepted_qc):
        raise TypeError("accepted_qc entries must be QCStatus values")

    specs = tuple(feature_specs)
    registry = validate_unique_feature_specs(list(specs))
    all_records = tuple(records)
    record_ids: set[str] = set()
    all_by_logical_id: dict[str, list[ObservationRecord]] = defaultdict(list)
    exclusions: Counter[str] = Counter()
    eligible_by_logical_id: dict[str, list[ObservationRecord]] = defaultdict(list)

    for record in all_records:
        if not isinstance(record, ObservationRecord):
            raise TypeError("records entries must be ObservationRecord instances")
        if record.record_id in record_ids:
            raise ValueError(f"duplicate record_id: {record.record_id}")
        record_ids.add(record.record_id)
        if record.feature_id not in registry:
            raise KeyError(f"record uses unknown feature_id: {record.feature_id}")
        all_by_logical_id[record.logical_observation_id].append(record)

    # Validate the complete source history before applying the issue-time or
    # task filters.  Otherwise a malformed late revision could be excluded
    # before its identity, sequence, or availability-clock violations are
    # detected, silently corrupting the version lineage used in later runs.
    for logical_id in sorted(all_by_logical_id):
        _validate_revision_group(all_by_logical_id[logical_id])

    for record in all_records:
        reason = _exclusion_reason(
            record,
            registry[record.feature_id],
            issue_time=issue_time,
            task=task,
            accepted_qc=accepted_qc,
        )
        if reason is not None:
            exclusions[reason] += 1
            continue
        eligible_by_logical_id[record.logical_observation_id].append(record)

    selected: list[ObservationRecord] = []
    superseded = 0
    for logical_id in sorted(eligible_by_logical_id):
        versions = eligible_by_logical_id[logical_id]
        versions.sort(
            key=lambda item: (item.revision_sequence, item.available_time, item.record_id)
        )
        selected.append(versions[-1])
        superseded += len(versions) - 1

    selected.sort(
        key=lambda item: (
            item.measurement_time,
            item.feature_id,
            item.sensor_id,
            item.location_id,
            item.logical_observation_id,
        )
    )
    selected_slot_keys = [_record_slot_key(record) for record in selected]
    if len(set(selected_slot_keys)) != len(selected_slot_keys):
        duplicates = sorted(
            {key for key in selected_slot_keys if selected_slot_keys.count(key) > 1},
            key=repr,
        )
        raise ValueError(
            f"multiple logical observations occupy the same sensor slot: {duplicates!r}"
        )
    selected_tuple = tuple(selected)
    expected_tuple = tuple(expected_slots)
    missingness = _missingness_audit(
        expected_tuple,
        records=selected_tuple,
        all_records=all_records,
        issue_time=issue_time,
        registry=registry,
        task=task,
        accepted_qc=accepted_qc,
    )
    audit = ObservationAudit(
        input_record_count=len(all_records),
        included_version_count=len(all_records) - sum(exclusions.values()),
        included_logical_observation_count=len(selected_tuple),
        superseded_before_issue_count=superseded,
        excluded_by_reason=tuple(sorted(exclusions.items())),
        measurement_to_received=DelaySummary.from_values(
            record.measurement_to_received_seconds for record in selected_tuple
        ),
        measurement_to_available=DelaySummary.from_values(
            record.measurement_to_available_seconds for record in selected_tuple
        ),
        missingness=missingness,
    )
    return ObservationSnapshot(
        issue_time=issue_time,
        task=task,
        records=selected_tuple,
        audit=audit,
    )
