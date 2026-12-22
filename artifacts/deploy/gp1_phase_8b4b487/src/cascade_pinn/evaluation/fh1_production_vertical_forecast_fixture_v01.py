"""Follow-up-free issue-time interface for the F-H1 vertical smoke fixture.

The interface deterministically computes paired urban-traffic forecasts from an
immutable event roster, an immutable algorithmic-repeat roster, and a canonical
source record.  No follow-up observation is accepted by this module.  The
module verifies exact source-byte replay, but it cannot verify the external
chronology or semantic origin of the opaque source fields supplied by the
caller.

This small seven-event, two-repeat fixture is a software integration aid.  It
does not represent an operating-characteristic experiment or scientific
evidence about traffic-system performance.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from .fh1_score_bridge import (
    ProbabilityResult,
    ProbabilityResultStatus,
    canonical_probability_binary64_hex,
    issue_valid_probability,
    record_failed_probability,
)

FORECAST_PLAN_SOURCE_SCHEMA_VERSION: Final = "FH1-PRODUCTION-VERTICAL-FORECAST-SOURCE-v0.1"
FORECAST_PROBABILITY_PREIMAGE_SCHEMA_VERSION: Final = (
    "FH1-ISSUE-TIME-FORECAST-PROBABILITY-PREIMAGE-v0.1"
)
FORECAST_RECEIPT_PREIMAGE_SCHEMA_VERSION: Final = "FH1-ISSUE-TIME-FORECAST-RECEIPT-PREIMAGE-v0.1"
FORECAST_PLAN_SCHEMA_VERSION: Final = "FH1-ISSUE-TIME-FORECAST-PLAN-v0.1"
FORECAST_PLAN_STATUS: Final = "SOFTWARE_SMOKE_ONLY_NON_AUTHORIZING"
FORECAST_PLAN_PURPOSE: Final = (
    "Deterministic paired urban-traffic forecast software fixture; not scientific evidence."
)

SMOKE_EVENT_COUNT: Final = 7
SMOKE_REPEAT_COUNT: Final = 2
SMOKE_CELL_COUNT: Final = SMOKE_EVENT_COUNT * SMOKE_REPEAT_COUNT
MAX_SOURCE_RECORD_BYTES: Final = 16 * 1024
MAX_PLAN_RECORD_BYTES: Final = 256 * 1024

_SAFE_ID: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256: Final = re.compile(r"[0-9a-f]{64}\Z")
_PLAN_PROVENANCE = object()
_CELL_PROVENANCE = object()

_PLAN_AUTHORITY: Final = MappingProxyType(
    {
        "external_source_chronology_verified": False,
        "follow_up_blinding_verified": False,
        "opaque_source_semantics_verified": False,
        "scientific_evidence_established": False,
    }
)
_PLAN_LIMITATIONS: Final = (
    "EXTERNAL_SOURCE_CHRONOLOGY_NOT_VERIFIED",
    "FOLLOW_UP_BLINDING_NOT_EXTERNALLY_VERIFIED",
    "OPAQUE_SOURCE_SEMANTICS_NOT_VERIFIED",
    "SCIENTIFIC_EVIDENCE_NOT_ESTABLISHED",
)
_PLAN_PAYLOAD_KEYS: Final = frozenset(
    {
        "authority",
        "cells",
        "event_ids",
        "limitations",
        "plan_source_sha256",
        "purpose",
        "repeat_ids",
        "schema_version",
        "status",
    }
)


class FH1ProductionVerticalForecastFixtureError(ValueError):
    """Raised when an issue-time forecast fixture fails exact replay."""


class ForecastArmV01(StrEnum):
    """The two paired urban-traffic forecast methods."""

    CANDIDATE = "CANDIDATE"
    COMPARATOR = "COMPARATOR"

    def __bool__(self) -> bool:
        raise TypeError(f"{type(self).__name__} has no implicit truth value")


class ForecastFailureCategoryV01(StrEnum):
    """Mutually exclusive issue-time execution statuses for one paired cell."""

    NONE = "NONE"
    CANDIDATE_ONLY = "CANDIDATE_ONLY"
    COMPARATOR_ONLY = "COMPARATOR_ONLY"
    JOINT = "JOINT"

    def __bool__(self) -> bool:
        raise TypeError(f"{type(self).__name__} has no implicit truth value")


@dataclass(frozen=True, slots=True, init=False)
class IssueTimeForecastCellV01:
    """One paired prediction cell whose interface accepts no follow-up observation."""

    event_id: str
    repeat_id: str
    failure_category: ForecastFailureCategoryV01
    candidate_result: ProbabilityResult
    comparator_result: ProbabilityResult
    _provenance: object = field(repr=False, compare=False)

    def __new__(cls, *_args: object, **_kwargs: object) -> IssueTimeForecastCellV01:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")


@dataclass(frozen=True, slots=True, init=False)
class IssueTimeForecastPlanV01:
    """A canonical follow-up-free forecast plan for fourteen paired cells."""

    event_ids: tuple[str, ...]
    repeat_ids: tuple[str, ...]
    cells: tuple[IssueTimeForecastCellV01, ...]
    plan_source_sha256: str
    plan_sha256: str
    _plan_source_record_raw: bytes = field(repr=False, compare=False)
    _canonical_bytes: bytes = field(repr=False, compare=False)
    _provenance: object = field(repr=False, compare=False)

    def __new__(cls, *_args: object, **_kwargs: object) -> IssueTimeForecastPlanV01:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    @property
    def plan_source_record_raw(self) -> bytes:
        """Return the immutable canonical issue-time source record."""

        _validated_plan(self)
        return bytes(self._plan_source_record_raw)

    def canonical_json_bytes(self) -> bytes:
        """Return canonical plan bytes after a complete deterministic replay."""

        _validated_plan(self)
        return bytes(self._canonical_bytes)

    def cell_for(self, *, event_id: str, repeat_id: str) -> IssueTimeForecastCellV01:
        """Return one exact event-repeat cell from the validated roster."""

        _validated_plan(self)
        event = _identifier(event_id, name="event id")
        repeat = _identifier(repeat_id, name="repeat id")
        for cell in self.cells:
            if cell.event_id == event and cell.repeat_id == repeat:
                return cell
        raise FH1ProductionVerticalForecastFixtureError(
            "event-repeat cell is outside the forecast plan"
        )

    def result_for(
        self,
        *,
        event_id: str,
        repeat_id: str,
        arm: ForecastArmV01,
    ) -> ProbabilityResult:
        """Return one candidate or comparator result without follow-up inputs."""

        if type(arm) is not ForecastArmV01:
            raise TypeError("arm must have exact ForecastArmV01 type")
        cell = self.cell_for(event_id=event_id, repeat_id=repeat_id)
        if arm is ForecastArmV01.CANDIDATE:
            return cell.candidate_result
        return cell.comparator_result


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise FH1ProductionVerticalForecastFixtureError(f"{name} is not a safe identifier")
    return value


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise FH1ProductionVerticalForecastFixtureError(
            f"{name} must be a lowercase SHA-256 digest"
        )
    return value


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


def _reject_nonfinite(value: str) -> None:
    raise FH1ProductionVerticalForecastFixtureError(
        f"plan source contains non-finite JSON number {value!r}"
    )


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise FH1ProductionVerticalForecastFixtureError(
                "plan source contains a duplicate JSON member"
            )
        result[key] = value
    return result


def _validated_source_record(raw: object) -> dict[str, str]:
    if type(raw) is not bytes:
        raise TypeError("plan_source_record_raw must be immutable exact bytes")
    if not raw or len(raw) > MAX_SOURCE_RECORD_BYTES:
        raise FH1ProductionVerticalForecastFixtureError("plan source record is empty or oversized")
    try:
        payload = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_nonfinite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ProductionVerticalForecastFixtureError(
            "plan source record is not valid UTF-8 JSON"
        ) from exc
    expected_keys = {
        "fixture_id",
        "probability_seed_sha256",
        "schema_version",
        "source_kind",
    }
    if type(payload) is not dict or set(payload) != expected_keys:
        raise FH1ProductionVerticalForecastFixtureError(
            "plan source record has an unexpected schema"
        )
    if _canonical_bytes(payload) != raw:
        raise FH1ProductionVerticalForecastFixtureError("plan source record must be canonical JSON")
    if payload["schema_version"] != FORECAST_PLAN_SOURCE_SCHEMA_VERSION:
        raise FH1ProductionVerticalForecastFixtureError("plan source record schema version drifted")
    if payload["source_kind"] != "ISSUE_TIME_SYNTHETIC_TRAFFIC_FORECAST_PARAMETERS":
        raise FH1ProductionVerticalForecastFixtureError("plan source kind drifted")
    return {
        "fixture_id": _identifier(payload["fixture_id"], name="fixture id"),
        "probability_seed_sha256": _digest(
            payload["probability_seed_sha256"], name="probability seed digest"
        ),
        "schema_version": FORECAST_PLAN_SOURCE_SCHEMA_VERSION,
        "source_kind": "ISSUE_TIME_SYNTHETIC_TRAFFIC_FORECAST_PARAMETERS",
    }


def _validated_roster(
    values: object,
    *,
    name: str,
    required_count: int,
) -> tuple[str, ...]:
    if type(values) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    if len(values) != required_count:
        raise FH1ProductionVerticalForecastFixtureError(
            f"{name} must contain exactly {required_count} identifiers"
        )
    checked = tuple(_identifier(value, name=f"{name} item") for value in values)
    if len(set(checked)) != len(checked):
        raise FH1ProductionVerticalForecastFixtureError(f"{name} contains duplicates")
    return tuple(sorted(checked))


def _arm_failed(
    failure_category: ForecastFailureCategoryV01,
    arm: ForecastArmV01,
) -> bool:
    if failure_category is ForecastFailureCategoryV01.JOINT:
        return True
    if failure_category is ForecastFailureCategoryV01.CANDIDATE_ONLY:
        return arm is ForecastArmV01.CANDIDATE
    if failure_category is ForecastFailureCategoryV01.COMPARATOR_ONLY:
        return arm is ForecastArmV01.COMPARATOR
    return False


def _canonical_probability_hex(value: object) -> str:
    if type(value) is not str:
        raise TypeError("probability_binary64_hex must be an exact string or None")
    try:
        probability = float.fromhex(value)
    except ValueError as exc:
        raise FH1ProductionVerticalForecastFixtureError(
            "probability is not canonical binary64 hexadecimal text"
        ) from exc
    if (
        not math.isfinite(probability)
        or probability.hex() != value
        or canonical_probability_binary64_hex(probability) != value
    ):
        raise FH1ProductionVerticalForecastFixtureError(
            "probability is not canonical binary64 probability text"
        )
    return value


def build_issue_time_forecast_receipt_preimage_v01(
    *,
    plan_source_sha256: str,
    event_id: str,
    repeat_id: str,
    arm: ForecastArmV01,
    failure_category: ForecastFailureCategoryV01,
    probability_binary64_hex: str | None,
) -> bytes:
    """Build the public canonical preimage for one prediction receipt digest."""

    source_digest = _digest(plan_source_sha256, name="plan source digest")
    event = _identifier(event_id, name="event id")
    repeat = _identifier(repeat_id, name="repeat id")
    if type(arm) is not ForecastArmV01:
        raise TypeError("arm must have exact ForecastArmV01 type")
    if type(failure_category) is not ForecastFailureCategoryV01:
        raise TypeError("failure_category must have exact ForecastFailureCategoryV01 type")
    failed = _arm_failed(failure_category, arm)
    if failed:
        if probability_binary64_hex is not None:
            raise FH1ProductionVerticalForecastFixtureError(
                "failed prediction receipt cannot carry a probability"
            )
        probability_hex = None
        receipt_kind = "FAILURE"
    else:
        probability_hex = _canonical_probability_hex(probability_binary64_hex)
        receipt_kind = "PREDICTION_OUTPUT"
    return _canonical_bytes(
        {
            "arm": arm.value,
            "event_id": event,
            "failure_category": failure_category.value,
            "plan_source_sha256": source_digest,
            "probability_binary64_hex": probability_hex,
            "receipt_kind": receipt_kind,
            "repeat_id": repeat,
            "schema_version": FORECAST_RECEIPT_PREIMAGE_SCHEMA_VERSION,
        }
    )


def _probability_binary64_hex(
    *,
    probability_seed_sha256: str,
    event_id: str,
    repeat_id: str,
    arm: ForecastArmV01,
) -> str:
    preimage = _canonical_bytes(
        {
            "arm": arm.value,
            "event_id": event_id,
            "probability_seed_sha256": probability_seed_sha256,
            "repeat_id": repeat_id,
            "schema_version": FORECAST_PROBABILITY_PREIMAGE_SCHEMA_VERSION,
        }
    )
    mantissa = int.from_bytes(hashlib.sha256(preimage).digest()[:8], "big") >> 11
    unit_interval = mantissa / float(1 << 53)
    probability = 0.15 + 0.70 * unit_interval
    return canonical_probability_binary64_hex(probability)


def _result_for_cell(
    *,
    plan_source_sha256: str,
    probability_seed_sha256: str,
    event_id: str,
    repeat_id: str,
    arm: ForecastArmV01,
    failure_category: ForecastFailureCategoryV01,
) -> ProbabilityResult:
    failed = _arm_failed(failure_category, arm)
    probability_hex = (
        None
        if failed
        else _probability_binary64_hex(
            probability_seed_sha256=probability_seed_sha256,
            event_id=event_id,
            repeat_id=repeat_id,
            arm=arm,
        )
    )
    receipt_preimage = build_issue_time_forecast_receipt_preimage_v01(
        plan_source_sha256=plan_source_sha256,
        event_id=event_id,
        repeat_id=repeat_id,
        arm=arm,
        failure_category=failure_category,
        probability_binary64_hex=probability_hex,
    )
    receipt_sha256 = _sha256(receipt_preimage)
    if failed:
        return record_failed_probability(failure_receipt_sha256=receipt_sha256)
    assert probability_hex is not None
    return issue_valid_probability(
        probability_binary64_hex=probability_hex,
        prediction_receipt_sha256=receipt_sha256,
    )


def _failure_category(position: int) -> ForecastFailureCategoryV01:
    if position == 0:
        return ForecastFailureCategoryV01.JOINT
    if position == 1:
        return ForecastFailureCategoryV01.CANDIDATE_ONLY
    if position == 2:
        return ForecastFailureCategoryV01.COMPARATOR_ONLY
    return ForecastFailureCategoryV01.NONE


def _new_cell(
    *,
    event_id: str,
    repeat_id: str,
    failure_category: ForecastFailureCategoryV01,
    candidate_result: ProbabilityResult,
    comparator_result: ProbabilityResult,
) -> IssueTimeForecastCellV01:
    result = object.__new__(IssueTimeForecastCellV01)
    object.__setattr__(result, "event_id", event_id)
    object.__setattr__(result, "repeat_id", repeat_id)
    object.__setattr__(result, "failure_category", failure_category)
    object.__setattr__(result, "candidate_result", candidate_result)
    object.__setattr__(result, "comparator_result", comparator_result)
    object.__setattr__(result, "_provenance", _CELL_PROVENANCE)
    return result


def _result_payload(result: ProbabilityResult) -> dict[str, object]:
    if type(result) is not ProbabilityResult:
        raise TypeError("forecast result must have exact ProbabilityResult type")
    raw = result.canonical_json_bytes()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ProductionVerticalForecastFixtureError(
            "probability result bytes are invalid"
        ) from exc
    if type(payload) is not dict or _canonical_bytes(payload) != raw:
        raise FH1ProductionVerticalForecastFixtureError(
            "probability result bytes are not canonical JSON"
        )
    return {
        "probability_binary64_hex": payload["probability_binary64_hex"],
        "receipt_sha256": result.receipt_sha256,
        "result_sha256": result.result_sha256,
        "status": result.status.value,
    }


def _plan_payload(
    *,
    event_ids: tuple[str, ...],
    repeat_ids: tuple[str, ...],
    cells: tuple[IssueTimeForecastCellV01, ...],
    plan_source_sha256: str,
) -> dict[str, object]:
    return {
        "authority": dict(_PLAN_AUTHORITY),
        "cells": [
            {
                "candidate": _result_payload(cell.candidate_result),
                "comparator": _result_payload(cell.comparator_result),
                "event_id": cell.event_id,
                "failure_category": cell.failure_category.value,
                "repeat_id": cell.repeat_id,
            }
            for cell in cells
        ],
        "event_ids": list(event_ids),
        "limitations": list(_PLAN_LIMITATIONS),
        "plan_source_sha256": plan_source_sha256,
        "purpose": FORECAST_PLAN_PURPOSE,
        "repeat_ids": list(repeat_ids),
        "schema_version": FORECAST_PLAN_SCHEMA_VERSION,
        "status": FORECAST_PLAN_STATUS,
    }


def _validated_plan_payload_raw(raw: object) -> dict[str, object]:
    if type(raw) is not bytes:
        raise TypeError("forecast plan canonical bytes must be immutable exact bytes")
    if not raw or len(raw) > MAX_PLAN_RECORD_BYTES:
        raise FH1ProductionVerticalForecastFixtureError(
            "forecast plan canonical bytes are empty or oversized"
        )
    try:
        payload = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_nonfinite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FH1ProductionVerticalForecastFixtureError(
            "forecast plan canonical bytes are invalid JSON"
        ) from exc
    if type(payload) is not dict or set(payload) != _PLAN_PAYLOAD_KEYS:
        raise FH1ProductionVerticalForecastFixtureError(
            "forecast plan canonical bytes have an unexpected schema"
        )
    if _canonical_bytes(payload) != raw:
        raise FH1ProductionVerticalForecastFixtureError(
            "forecast plan bytes are not canonical JSON"
        )
    if payload["schema_version"] != FORECAST_PLAN_SCHEMA_VERSION:
        raise FH1ProductionVerticalForecastFixtureError("forecast plan schema version drifted")
    if type(payload["status"]) is not str or payload["status"] != FORECAST_PLAN_STATUS:
        raise FH1ProductionVerticalForecastFixtureError("forecast plan status drifted")
    if type(payload["purpose"]) is not str or payload["purpose"] != FORECAST_PLAN_PURPOSE:
        raise FH1ProductionVerticalForecastFixtureError("forecast plan purpose drifted")
    authority = payload["authority"]
    if (
        type(authority) is not dict
        or set(authority) != set(_PLAN_AUTHORITY)
        or any(type(value) is not bool for value in authority.values())
        or authority != _PLAN_AUTHORITY
    ):
        raise FH1ProductionVerticalForecastFixtureError("forecast plan authority drifted")
    limitations = payload["limitations"]
    if type(limitations) is not list or limitations != list(_PLAN_LIMITATIONS):
        raise FH1ProductionVerticalForecastFixtureError("forecast plan limitations drifted")
    return payload


def _build_cells(
    *,
    event_ids: tuple[str, ...],
    repeat_ids: tuple[str, ...],
    plan_source_sha256: str,
    probability_seed_sha256: str,
) -> tuple[IssueTimeForecastCellV01, ...]:
    pairs = tuple((event_id, repeat_id) for event_id in event_ids for repeat_id in repeat_ids)
    cells: list[IssueTimeForecastCellV01] = []
    for position, (event_id, repeat_id) in enumerate(pairs):
        failure_category = _failure_category(position)
        cells.append(
            _new_cell(
                event_id=event_id,
                repeat_id=repeat_id,
                failure_category=failure_category,
                candidate_result=_result_for_cell(
                    plan_source_sha256=plan_source_sha256,
                    probability_seed_sha256=probability_seed_sha256,
                    event_id=event_id,
                    repeat_id=repeat_id,
                    arm=ForecastArmV01.CANDIDATE,
                    failure_category=failure_category,
                ),
                comparator_result=_result_for_cell(
                    plan_source_sha256=plan_source_sha256,
                    probability_seed_sha256=probability_seed_sha256,
                    event_id=event_id,
                    repeat_id=repeat_id,
                    arm=ForecastArmV01.COMPARATOR,
                    failure_category=failure_category,
                ),
            )
        )
    return tuple(cells)


def _validated_plan(plan: object) -> dict[str, object]:
    if type(plan) is not IssueTimeForecastPlanV01:
        raise TypeError("plan must have exact IssueTimeForecastPlanV01 type")
    if plan._provenance is not _PLAN_PROVENANCE:
        raise FH1ProductionVerticalForecastFixtureError("forecast plan was not factory-issued")
    event_ids = _validated_roster(
        plan.event_ids,
        name="event_ids",
        required_count=SMOKE_EVENT_COUNT,
    )
    repeat_ids = _validated_roster(
        plan.repeat_ids,
        name="repeat_ids",
        required_count=SMOKE_REPEAT_COUNT,
    )
    if event_ids != plan.event_ids or repeat_ids != plan.repeat_ids:
        raise FH1ProductionVerticalForecastFixtureError("forecast plan roster order drifted")
    source_payload = _validated_source_record(plan._plan_source_record_raw)
    source_sha256 = _sha256(plan._plan_source_record_raw)
    if _digest(plan.plan_source_sha256, name="forecast plan source digest") != source_sha256:
        raise FH1ProductionVerticalForecastFixtureError("forecast plan source binding drifted")
    if type(plan.cells) is not tuple or len(plan.cells) != SMOKE_CELL_COUNT:
        raise FH1ProductionVerticalForecastFixtureError(
            "forecast plan must contain exactly fourteen cells"
        )
    expected_pairs = tuple(
        (event_id, repeat_id) for event_id in event_ids for repeat_id in repeat_ids
    )
    receipts: list[str] = []
    valid_count = 0
    failed_count = 0
    categories: list[ForecastFailureCategoryV01] = []
    for position, (cell, expected_pair) in enumerate(zip(plan.cells, expected_pairs, strict=True)):
        if type(cell) is not IssueTimeForecastCellV01 or cell._provenance is not _CELL_PROVENANCE:
            raise FH1ProductionVerticalForecastFixtureError(
                "forecast plan contains a non-factory cell"
            )
        cell_event_id = _identifier(cell.event_id, name="forecast cell event id")
        cell_repeat_id = _identifier(cell.repeat_id, name="forecast cell repeat id")
        if (cell_event_id, cell_repeat_id) != expected_pair:
            raise FH1ProductionVerticalForecastFixtureError("forecast cell order drifted")
        expected_category = _failure_category(position)
        if (
            type(cell.failure_category) is not ForecastFailureCategoryV01
            or cell.failure_category is not expected_category
        ):
            raise FH1ProductionVerticalForecastFixtureError("forecast failure pattern drifted")
        categories.append(cell.failure_category)
        for arm, result in (
            (ForecastArmV01.CANDIDATE, cell.candidate_result),
            (ForecastArmV01.COMPARATOR, cell.comparator_result),
        ):
            expected_result = _result_for_cell(
                plan_source_sha256=source_sha256,
                probability_seed_sha256=source_payload["probability_seed_sha256"],
                event_id=cell.event_id,
                repeat_id=cell.repeat_id,
                arm=arm,
                failure_category=cell.failure_category,
            )
            if (
                type(result) is not ProbabilityResult
                or result.canonical_json_bytes() != expected_result.canonical_json_bytes()
            ):
                raise FH1ProductionVerticalForecastFixtureError(
                    "forecast probability result drifted"
                )
            receipts.append(result.receipt_sha256)
            if result.status is ProbabilityResultStatus.VALID:
                valid_count += 1
            else:
                failed_count += 1
    if categories.count(ForecastFailureCategoryV01.NONE) != 11:
        raise FH1ProductionVerticalForecastFixtureError("NONE failure-category count drifted")
    for category in (
        ForecastFailureCategoryV01.CANDIDATE_ONLY,
        ForecastFailureCategoryV01.COMPARATOR_ONLY,
        ForecastFailureCategoryV01.JOINT,
    ):
        if categories.count(category) != 1:
            raise FH1ProductionVerticalForecastFixtureError(
                f"{category.value} failure-category count drifted"
            )
    if valid_count != 24 or failed_count != 4 or len(set(receipts)) != 28:
        raise FH1ProductionVerticalForecastFixtureError(
            "forecast result or receipt cardinality drifted"
        )
    payload = _plan_payload(
        event_ids=event_ids,
        repeat_ids=repeat_ids,
        cells=plan.cells,
        plan_source_sha256=source_sha256,
    )
    raw = _canonical_bytes(payload)
    attached_payload = _validated_plan_payload_raw(plan._canonical_bytes)
    if attached_payload != payload or plan._canonical_bytes != raw:
        raise FH1ProductionVerticalForecastFixtureError("forecast plan canonical bytes drifted")
    if _digest(plan.plan_sha256, name="forecast plan digest") != _sha256(raw):
        raise FH1ProductionVerticalForecastFixtureError("forecast plan digest drifted")
    return payload


def build_issue_time_forecast_plan_v01(
    *,
    event_ids: tuple[str, ...],
    repeat_ids: tuple[str, ...],
    plan_source_record_raw: bytes,
) -> IssueTimeForecastPlanV01:
    """Build the deterministic seven-event, two-repeat forecast-interface plan."""

    checked_event_ids = _validated_roster(
        event_ids,
        name="event_ids",
        required_count=SMOKE_EVENT_COUNT,
    )
    checked_repeat_ids = _validated_roster(
        repeat_ids,
        name="repeat_ids",
        required_count=SMOKE_REPEAT_COUNT,
    )
    source_payload = _validated_source_record(plan_source_record_raw)
    source_sha256 = _sha256(plan_source_record_raw)
    cells = _build_cells(
        event_ids=checked_event_ids,
        repeat_ids=checked_repeat_ids,
        plan_source_sha256=source_sha256,
        probability_seed_sha256=source_payload["probability_seed_sha256"],
    )
    payload = _plan_payload(
        event_ids=checked_event_ids,
        repeat_ids=checked_repeat_ids,
        cells=cells,
        plan_source_sha256=source_sha256,
    )
    raw = _canonical_bytes(payload)
    result = object.__new__(IssueTimeForecastPlanV01)
    object.__setattr__(result, "event_ids", checked_event_ids)
    object.__setattr__(result, "repeat_ids", checked_repeat_ids)
    object.__setattr__(result, "cells", cells)
    object.__setattr__(result, "plan_source_sha256", source_sha256)
    object.__setattr__(result, "plan_sha256", _sha256(raw))
    object.__setattr__(result, "_plan_source_record_raw", plan_source_record_raw)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_provenance", _PLAN_PROVENANCE)
    _validated_plan(result)
    return result
