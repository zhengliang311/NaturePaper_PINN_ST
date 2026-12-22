"""Bounded F-H1 cadence reconciliation manifest v0.2.

The codec binds one mechanically generated v0.2 slot-outcome corpus to the
complete original v0.2 plan, receipt-corpus cut, and frozen v0.1 artifact
index.  External-anchor validation remains outside the implemented boundary:
builders accept only absent reports and therefore issue
``INCOMPLETE_EVIDENCE`` manifests while retaining every locally visible
cadence deviation in the bound outcomes and aggregate counts.

Loading establishes only canonical, self-contained manifest structure.
Evidence validation regenerates both the outcome corpus and the manifest and
requires byte equality.  Resource exhaustion is not a validity conclusion;
lower-layer streaming-required conditions and ``MemoryError`` pass through.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from . import fh1_cadence_artifact_index_v01 as artifact_index_v01
from . import fh1_cadence_plan_v01 as plan_v01
from . import fh1_cadence_plan_v02 as plan_v02
from . import fh1_cadence_reconciliation_identity_v02 as identity_v02
from . import fh1_cadence_slot_outcome_v02 as outcome_v02
from . import fh1_cadence_temporal_relation_v02 as temporal_v02
from . import fh1_discovery_poll_corpus_cut_v01 as corpus_cut_v01
from . import fh1_discovery_poll_ledger as receipt_v01
from . import fh1_transport_page_manifest as transport_v01

CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION: Final = (
    "FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2"
)
MAX_CADENCE_RECONCILIATION_MANIFEST_V02_BYTES: Final = 256 * 1024
MAX_EXACT_INTEGER: Final = (1 << 63) - 1

VALIDATED_EXTERNAL_ANCHOR: Final = "VALIDATED_EXTERNAL_ANCHOR"
NOT_SUPPLIED: Final = "NOT_SUPPLIED"
SUPPLIED_NOT_VALIDATED: Final = "SUPPLIED_NOT_VALIDATED"
CONFORMING: Final = "CONFORMING"
NONCONFORMING: Final = "NONCONFORMING"
INCOMPLETE_EVIDENCE: Final = "INCOMPLETE_EVIDENCE"

FH1_CADENCE_ANCHOR_STATES_V02: Final = frozenset(
    {VALIDATED_EXTERNAL_ANCHOR, NOT_SUPPLIED, SUPPLIED_NOT_VALIDATED}
)
FH1_CADENCE_CONFORMANCE_STATES_V02: Final = frozenset(
    {CONFORMING, NONCONFORMING, INCOMPLETE_EVIDENCE}
)

_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_PROVENANCE = object()
_BUNDLE_PROVENANCE = object()

_MANIFEST_KEYS: Final = {
    "schema_version",
    "reconciliation_id",
    "plan_manifest_file_sha256",
    "slots_jsonl_sha256",
    "receipt_schema_version",
    "segment_manifest_schema_version",
    "corpus_cut_manifest_schema_version",
    "segment_manifest_index_schema_version",
    "receipt_corpus_cut_manifest_file_sha256",
    "requested_window_artifact_schema_version",
    "transport_manifest_schema_version",
    "artifact_index_schema_version",
    "slot_outcome_schema_version",
    "reconciliation_manifest_schema_version",
    "anchor_validation_report_schema_version",
    "first_segment_manifest_file_sha256",
    "tail_segment_manifest_file_sha256",
    "segment_count",
    "first_global_receipt_position",
    "last_global_receipt_position",
    "receipt_count",
    "artifact_index_record_count",
    "artifact_index_jsonl_byte_count",
    "artifact_index_jsonl_sha256",
    "anchor_validation_policy_sha256",
    "plan_anchor_status",
    "plan_anchor_validation_report_file_sha256",
    "corpus_cut_anchor_status",
    "corpus_cut_anchor_validation_report_file_sha256",
    "slot_outcome_count",
    "outcomes_jsonl_byte_count",
    "outcomes_jsonl_sha256",
    "first_outcome_file_sha256",
    "tail_outcome_file_sha256",
    "slot_outcome_counts",
    "receipt_status_counts",
    "timing_counts",
    "window_relation_counts",
    "retry_edge_count",
    "cadence_conformance",
    "evidence_ready_at",
    "reconciliation_manifest_body_sha256",
}

_EXACT_SCHEMA_VALUES: Final = {
    "schema_version": CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION,
    "receipt_schema_version": plan_v02.RECEIPT_SCHEMA_VERSION,
    "segment_manifest_schema_version": plan_v02.SEGMENT_MANIFEST_SCHEMA_VERSION,
    "corpus_cut_manifest_schema_version": plan_v02.CORPUS_CUT_MANIFEST_SCHEMA_VERSION,
    "segment_manifest_index_schema_version": plan_v02.SEGMENT_MANIFEST_INDEX_SCHEMA_VERSION,
    "requested_window_artifact_schema_version": plan_v02.REQUESTED_WINDOW_V01_SCHEMA_VERSION,
    "transport_manifest_schema_version": plan_v02.TRANSPORT_MANIFEST_SCHEMA_VERSION,
    "artifact_index_schema_version": plan_v02.CADENCE_ARTIFACT_INDEX_V01_SCHEMA_VERSION,
    "slot_outcome_schema_version": plan_v02.CADENCE_SLOT_OUTCOME_V02_SCHEMA_VERSION,
    "reconciliation_manifest_schema_version": (
        plan_v02.CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION
    ),
    "anchor_validation_report_schema_version": (
        plan_v02.EXTERNAL_ANCHOR_VALIDATION_REPORT_V01_SCHEMA_VERSION
    ),
}


class FH1CadenceReconciliationManifestV02Error(ValueError):
    """Raised when a v0.2 reconciliation manifest or binding is invalid."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _canonical_json_bytes(value: object, *, name: str) -> bytes:
    try:
        raw = (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
    except (TypeError, ValueError, RecursionError) as exc:
        raise FH1CadenceReconciliationManifestV02Error(f"{name} is not finite JSON") from exc
    if len(raw) > MAX_CADENCE_RECONCILIATION_MANIFEST_V02_BYTES:
        raise FH1CadenceReconciliationManifestV02Error(f"{name} exceeds its canonical byte cap")
    return raw


def _canonical_identity_bytes(value: object) -> bytes:
    try:
        raw = (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
    except (TypeError, ValueError, RecursionError) as exc:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation identity preimage is not finite JSON"
        ) from exc
    if len(raw) > identity_v02.MAX_CADENCE_RECONCILIATION_ID_PREIMAGE_BYTES:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation identity preimage exceeds its byte cap"
        )
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise FH1CadenceReconciliationManifestV02Error(
                "reconciliation manifest contains a duplicate key"
            )
        result[key] = value
    return result


def _reject_constant(value: str) -> object:
    raise FH1CadenceReconciliationManifestV02Error(
        f"non-finite JSON constant {value!r} is forbidden"
    )


def _digest(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if _SHA256.fullmatch(value) is None:
        raise FH1CadenceReconciliationManifestV02Error(f"{name} is not a lowercase SHA-256 digest")
    return value


def _optional_digest(value: object, *, name: str) -> str | None:
    if value is None:
        return None
    return _digest(value, name=name)


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int = 0,
    maximum: int = MAX_EXACT_INTEGER,
) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must have exact type int")
    if value < minimum or value > maximum:
        raise FH1CadenceReconciliationManifestV02Error(f"{name} is outside the exact integer range")
    return value


def _enum(value: object, allowed: frozenset[str], *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must have exact type str")
    if value not in allowed:
        raise FH1CadenceReconciliationManifestV02Error(f"{name} has an unsupported state")
    return value


def _timestamp(value: object, *, name: str) -> str:
    try:
        plan_v01._timestamp(value, name=name)
    except plan_v01.FH1CadencePlanV01Error as exc:
        raise FH1CadenceReconciliationManifestV02Error(
            f"{name} is not canonical valid UTC"
        ) from exc
    assert type(value) is str
    return value


def _validated_counts(
    value: object,
    *,
    keys: frozenset[str] | set[str],
    expected_sum: int,
    name: str,
) -> dict[str, int]:
    if type(value) is not dict or set(value) != set(keys):
        raise FH1CadenceReconciliationManifestV02Error(
            f"{name} does not have its exact complete key set"
        )
    checked = {
        key: _exact_int(value[key], name=f"{name}.{key}", maximum=expected_sum) for key in keys
    }
    if sum(checked.values()) != expected_sum:
        raise FH1CadenceReconciliationManifestV02Error(
            f"{name} does not sum to its mechanically bound total"
        )
    return checked


def _identity_for_bindings(
    payload: Mapping[str, Any],
) -> identity_v02.FH1CadenceReconciliationIdentityV02:
    preimage = {
        "schema_version": identity_v02.CADENCE_RECONCILIATION_ID_V02_SCHEMA_VERSION,
        "plan_manifest_file_sha256": payload["plan_manifest_file_sha256"],
        "receipt_corpus_cut_manifest_file_sha256": (
            payload["receipt_corpus_cut_manifest_file_sha256"]
        ),
        "artifact_index_jsonl_sha256": payload["artifact_index_jsonl_sha256"],
        "anchor_validation_policy_sha256": payload["anchor_validation_policy_sha256"],
        "plan_anchor_validation_report_file_sha256": (
            payload["plan_anchor_validation_report_file_sha256"]
        ),
        "corpus_cut_anchor_validation_report_file_sha256": (
            payload["corpus_cut_anchor_validation_report_file_sha256"]
        ),
    }
    preimage_raw = _canonical_identity_bytes(preimage)
    identity = identity_v02.load_fh1_cadence_reconciliation_identity_v02(preimage_raw)
    if type(identity) is not identity_v02.FH1CadenceReconciliationIdentityV02:
        raise FH1CadenceReconciliationManifestV02Error(
            "identity loader returned an unexpected type"
        )
    if (
        identity.canonical_preimage_bytes() != preimage_raw
        or dict(identity.bindings) != preimage
        or identity.reconciliation_id != _sha256(preimage_raw)
    ):
        raise FH1CadenceReconciliationManifestV02Error(
            "identity loader result differs from the local exact preimage"
        )
    return identity


def _validated_manifest_payload_bytes(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("reconciliation manifest bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_CADENCE_RECONCILIATION_MANIFEST_V02_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation manifest must be one bounded LF-terminated JSON object"
        )
    try:
        payload = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, FH1CadenceReconciliationManifestV02Error):
            raise
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation manifest is invalid JSON"
        ) from exc
    if type(payload) is not dict or set(payload) != _MANIFEST_KEYS:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation manifest has an unexpected schema"
        )
    for field, expected in _EXACT_SCHEMA_VALUES.items():
        if payload[field] != expected:
            raise FH1CadenceReconciliationManifestV02Error(
                f"reconciliation manifest {field} differs"
            )

    required_digests = (
        "reconciliation_id",
        "plan_manifest_file_sha256",
        "slots_jsonl_sha256",
        "receipt_corpus_cut_manifest_file_sha256",
        "artifact_index_jsonl_sha256",
        "anchor_validation_policy_sha256",
        "outcomes_jsonl_sha256",
        "first_outcome_file_sha256",
        "tail_outcome_file_sha256",
        "reconciliation_manifest_body_sha256",
    )
    for field in required_digests:
        _digest(payload[field], name=field)

    segment_count = _exact_int(
        payload["segment_count"],
        name="segment count",
        maximum=corpus_cut_v01.MAX_CORPUS_CUT_SEGMENTS,
    )
    receipt_count = _exact_int(
        payload["receipt_count"],
        name="receipt count",
        maximum=corpus_cut_v01.MAX_CORPUS_CUT_RECEIPTS,
    )
    first_segment = _optional_digest(
        payload["first_segment_manifest_file_sha256"],
        name="first segment manifest file digest",
    )
    tail_segment = _optional_digest(
        payload["tail_segment_manifest_file_sha256"],
        name="tail segment manifest file digest",
    )
    first_global = payload["first_global_receipt_position"]
    last_global = payload["last_global_receipt_position"]
    if receipt_count == 0:
        if (
            segment_count != 0
            or first_segment is not None
            or tail_segment is not None
            or first_global is not None
            or last_global is not None
        ):
            raise FH1CadenceReconciliationManifestV02Error(
                "empty receipt corpus has non-empty segment or position endpoints"
            )
    else:
        if segment_count < 1 or segment_count > receipt_count:
            raise FH1CadenceReconciliationManifestV02Error(
                "non-empty receipt corpus has an incoherent segment count"
            )
        if first_segment is None or tail_segment is None:
            raise FH1CadenceReconciliationManifestV02Error(
                "non-empty receipt corpus lacks segment endpoints"
            )
        if (
            _exact_int(first_global, name="first global receipt position") != 0
            or _exact_int(last_global, name="last global receipt position") != receipt_count - 1
        ):
            raise FH1CadenceReconciliationManifestV02Error(
                "non-empty receipt corpus has incoherent global-position endpoints"
            )
        if segment_count == 1 and first_segment != tail_segment:
            raise FH1CadenceReconciliationManifestV02Error(
                "one-segment corpus has different first and tail segment digests"
            )
    if receipt_count > segment_count * receipt_v01.MAX_POLL_RECEIPTS_PER_SEGMENT:
        raise FH1CadenceReconciliationManifestV02Error(
            "receipt count exceeds the declared segment capacity"
        )

    slot_count = _exact_int(
        payload["slot_outcome_count"],
        name="slot outcome count",
        minimum=1,
        maximum=plan_v01.MAX_CADENCE_PLAN_SLOTS,
    )
    artifact_index_record_count = _exact_int(
        payload["artifact_index_record_count"],
        name="artifact-index record count",
        minimum=1,
        maximum=artifact_index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORDS,
    )
    if artifact_index_record_count != slot_count + 2 * receipt_count:
        raise FH1CadenceReconciliationManifestV02Error(
            "artifact-index record count differs from slots plus receipt artifact pairs"
        )
    artifact_index_byte_count = _exact_int(
        payload["artifact_index_jsonl_byte_count"],
        name="artifact-index JSONL byte count",
        minimum=1,
        maximum=artifact_index_v01.MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES,
    )
    outcome_byte_count = _exact_int(
        payload["outcomes_jsonl_byte_count"],
        name="outcome JSONL byte count",
        minimum=1,
        maximum=outcome_v02.MAX_CADENCE_SLOT_OUTCOMES_V02_JSONL_BYTES,
    )
    if not (
        3 * artifact_index_record_count
        <= artifact_index_byte_count
        <= min(
            artifact_index_v01.MAX_CADENCE_ARTIFACT_INDEX_JSONL_BYTES,
            artifact_index_record_count
            * artifact_index_v01.MAX_CADENCE_ARTIFACT_INDEX_RECORD_BYTES,
        )
    ):
        raise FH1CadenceReconciliationManifestV02Error(
            "artifact-index byte count is impossible for its record extent"
        )
    if not (
        3 * slot_count
        <= outcome_byte_count
        <= min(
            outcome_v02.MAX_CADENCE_SLOT_OUTCOMES_V02_JSONL_BYTES,
            slot_count * outcome_v02.MAX_CADENCE_SLOT_OUTCOME_V02_BYTES,
        )
    ):
        raise FH1CadenceReconciliationManifestV02Error(
            "outcome byte count is impossible for its record extent"
        )
    if slot_count == 1 and (
        payload["first_outcome_file_sha256"] != payload["tail_outcome_file_sha256"]
    ):
        raise FH1CadenceReconciliationManifestV02Error(
            "one-outcome corpus has different first and tail outcome digests"
        )

    slot_counts = _validated_counts(
        payload["slot_outcome_counts"],
        keys=set(outcome_v02.FH1_CADENCE_SLOT_OUTCOME_STATES_V02),
        expected_sum=slot_count,
        name="slot outcome counts",
    )
    receipt_lower_bound = (
        slot_counts[outcome_v02.ONE_RECORDED_ATTEMPT]
        + 2 * slot_counts[outcome_v02.MULTIPLE_RECORDED_ATTEMPTS]
        + slot_counts[outcome_v02.UNEXPECTED_ATTEMPT_DURING_SUSPENSION]
    )
    receipt_upper_bound = slot_counts[outcome_v02.ONE_RECORDED_ATTEMPT] + (
        artifact_index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT
        * (
            slot_counts[outcome_v02.MULTIPLE_RECORDED_ATTEMPTS]
            + slot_counts[outcome_v02.UNEXPECTED_ATTEMPT_DURING_SUSPENSION]
        )
    )
    if (
        receipt_count < receipt_lower_bound
        or receipt_count > receipt_upper_bound
        or receipt_count > slot_count * artifact_index_v01.MAX_RETAINED_RECEIPTS_PER_SLOT
    ):
        raise FH1CadenceReconciliationManifestV02Error(
            "receipt count is impossible for the slot-outcome multiplicities"
        )
    _validated_counts(
        payload["receipt_status_counts"],
        keys=set(outcome_v02.FH1_CADENCE_RECEIPT_STATUS_STATES_V02),
        expected_sum=receipt_count,
        name="receipt status counts",
    )
    timing = payload["timing_counts"]
    if type(timing) is not dict or set(timing) != {"start", "completion"}:
        raise FH1CadenceReconciliationManifestV02Error(
            "timing counts do not have the exact nested schema"
        )
    start_counts = _validated_counts(
        timing["start"],
        keys={outcome_v02.EARLY, outcome_v02.ON_TIME, outcome_v02.LATE},
        expected_sum=receipt_count,
        name="start timing counts",
    )
    completion_counts = _validated_counts(
        timing["completion"],
        keys={outcome_v02.ON_TIME, outcome_v02.LATE},
        expected_sum=receipt_count,
        name="completion timing counts",
    )
    window_counts = _validated_counts(
        payload["window_relation_counts"],
        keys=set(outcome_v02.FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02),
        expected_sum=slot_count,
        name="window relation counts",
    )
    no_attempt_assessments = window_counts[temporal_v02.NOT_EVALUABLE_NO_ATTEMPT]
    current_suspension_assessments = window_counts[
        outcome_v02.NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION
    ]
    previous_suspension_assessments = window_counts[
        outcome_v02.NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION
    ]
    missing_adjacent_assessments = window_counts[
        temporal_v02.NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT
    ]
    multiple_window_assessments = window_counts[
        temporal_v02.NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
    ]
    if no_attempt_assessments != slot_counts[outcome_v02.NO_RECORDED_ATTEMPT]:
        raise FH1CadenceReconciliationManifestV02Error(
            "no-attempt window assessments differ from no-attempt slot outcomes"
        )
    if current_suspension_assessments != slot_counts[outcome_v02.PREDECLARED_SUSPENSION]:
        raise FH1CadenceReconciliationManifestV02Error(
            "current-suspension assessments differ from predeclared-suspension outcomes"
        )
    if previous_suspension_assessments > slot_counts[outcome_v02.PREDECLARED_SUSPENSION]:
        raise FH1CadenceReconciliationManifestV02Error(
            "previous-suspension assessments exceed predeclared-suspension outcomes"
        )
    if missing_adjacent_assessments > slot_counts[outcome_v02.NO_RECORDED_ATTEMPT]:
        raise FH1CadenceReconciliationManifestV02Error(
            "missing-adjacent assessments exceed no-attempt slot outcomes"
        )
    multiple_attempt_slots = (
        slot_counts[outcome_v02.MULTIPLE_RECORDED_ATTEMPTS]
        + slot_counts[outcome_v02.UNEXPECTED_ATTEMPT_DURING_SUSPENSION]
    )
    if multiple_window_assessments > min(slot_count, 2 * multiple_attempt_slots):
        raise FH1CadenceReconciliationManifestV02Error(
            "multiple-window assessments exceed their possible adjacent-slot extent"
        )
    genesis_assessments = (
        window_counts[outcome_v02.AS_PLANNED_GENESIS]
        + window_counts[outcome_v02.GENESIS_WINDOW_BOUNDARY_MISMATCH]
    )
    if genesis_assessments > 1:
        raise FH1CadenceReconciliationManifestV02Error(
            "genesis assessments exceed the single slot-zero extent"
        )
    positive_attempt_slots = slot_counts[outcome_v02.ONE_RECORDED_ATTEMPT] + multiple_attempt_slots
    # Partition every positive slot into D (multiple distinct actual windows) or
    # U (one distinct actual window). A multiple-window assessment is emitted by
    # every D and once more exactly when D is followed by U; all other non-genesis
    # positive assessments count transitions into or between U runs. The interval
    # below is the exact integer witness range for the unknown D count.
    adjacent_unique_assessments = positive_attempt_slots - (
        multiple_window_assessments
        + genesis_assessments
        + previous_suspension_assessments
        + missing_adjacent_assessments
    )
    minimum_distinct_multiple_slots = (multiple_window_assessments + 1) // 2
    maximum_distinct_multiple_slots_with_a_unique_slot = min(
        multiple_window_assessments,
        multiple_attempt_slots,
        positive_attempt_slots - adjacent_unique_assessments - 1,
    )
    admits_a_unique_slot = (
        minimum_distinct_multiple_slots <= maximum_distinct_multiple_slots_with_a_unique_slot
    )
    admits_no_unique_slot = (
        multiple_window_assessments == positive_attempt_slots
        and positive_attempt_slots <= multiple_attempt_slots
    )
    if not admits_a_unique_slot and not admits_no_unique_slot:
        raise FH1CadenceReconciliationManifestV02Error(
            "slot and window aggregates admit no linear adjacent-slot realization"
        )
    retry_count = _exact_int(payload["retry_edge_count"], name="retry edge count")
    if receipt_count == 0 and retry_count != 0:
        raise FH1CadenceReconciliationManifestV02Error(
            "empty receipt corpus has a nonzero retry-edge count"
        )
    if retry_count > receipt_count * transport_v01.MAX_RETRIES_PER_ATTEMPT:
        raise FH1CadenceReconciliationManifestV02Error(
            "retry-edge count exceeds the receipt-level retry cap"
        )

    plan_anchor_status = _enum(
        payload["plan_anchor_status"],
        FH1_CADENCE_ANCHOR_STATES_V02,
        name="plan anchor status",
    )
    cut_anchor_status = _enum(
        payload["corpus_cut_anchor_status"],
        FH1_CADENCE_ANCHOR_STATES_V02,
        name="corpus-cut anchor status",
    )
    plan_report = _optional_digest(
        payload["plan_anchor_validation_report_file_sha256"],
        name="plan anchor validation-report file digest",
    )
    cut_report = _optional_digest(
        payload["corpus_cut_anchor_validation_report_file_sha256"],
        name="corpus-cut anchor validation-report file digest",
    )
    if (plan_anchor_status == NOT_SUPPLIED) != (plan_report is None):
        raise FH1CadenceReconciliationManifestV02Error(
            "plan anchor status and validation-report digest disagree"
        )
    if (cut_anchor_status == NOT_SUPPLIED) != (cut_report is None):
        raise FH1CadenceReconciliationManifestV02Error(
            "corpus-cut anchor status and validation-report digest disagree"
        )
    conformance = _enum(
        payload["cadence_conformance"],
        FH1_CADENCE_CONFORMANCE_STATES_V02,
        name="cadence conformance",
    )
    both_validated = (
        plan_anchor_status == VALIDATED_EXTERNAL_ANCHOR
        and cut_anchor_status == VALIDATED_EXTERNAL_ANCHOR
    )
    if both_validated == (conformance == INCOMPLETE_EVIDENCE):
        raise FH1CadenceReconciliationManifestV02Error(
            "anchor completeness and cadence conformance precedence disagree"
        )
    visible_window_deviations = {
        outcome_v02.GENESIS_WINDOW_BOUNDARY_MISMATCH,
        outcome_v02.UNEXPECTED_CONTIGUITY,
        outcome_v02.UNEXPECTED_GAP,
        outcome_v02.UNEXPECTED_OVERLAP,
        outcome_v02.WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION,
        outcome_v02.UNEXPECTED_START_ENDPOINT_REGRESSION,
        outcome_v02.UNEXPECTED_END_ENDPOINT_REGRESSION,
        outcome_v02.UNEXPECTED_BOTH_ENDPOINTS_REGRESSION,
    }
    visible_deviation = any(
        (
            slot_counts[outcome_v02.NO_RECORDED_ATTEMPT],
            slot_counts[outcome_v02.MULTIPLE_RECORDED_ATTEMPTS],
            slot_counts[outcome_v02.UNEXPECTED_ATTEMPT_DURING_SUSPENSION],
            start_counts[outcome_v02.EARLY],
            start_counts[outcome_v02.LATE],
            completion_counts[outcome_v02.LATE],
            *(window_counts[state] for state in visible_window_deviations),
        )
    )
    if both_validated:
        if visible_deviation and conformance != NONCONFORMING:
            raise FH1CadenceReconciliationManifestV02Error(
                "validated-anchor manifest hides a visible cadence deviation"
            )
        if (
            not visible_deviation
            and previous_suspension_assessments == 0
            and conformance != CONFORMING
        ):
            raise FH1CadenceReconciliationManifestV02Error(
                "validated anchors without a visible or hidden deviation require conformance"
            )
    _timestamp(payload["evidence_ready_at"], name="evidence ready time")

    expected_identity = _identity_for_bindings(payload)
    if payload["reconciliation_id"] != expected_identity.reconciliation_id:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation ID differs from its exact v0.2 binding preimage"
        )
    observed_body = payload["reconciliation_manifest_body_sha256"]
    body = dict(payload)
    del body["reconciliation_manifest_body_sha256"]
    if observed_body != _sha256(_canonical_json_bytes(body, name="manifest body")):
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation manifest body digest differs"
        )
    if _canonical_json_bytes(payload, name="reconciliation manifest") != raw:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation manifest is not canonical JSON"
        )
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} objects are factory-issued")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError("factory-issued artifacts are immutable")


class FH1CadenceReconciliationManifestV02(_FactoryArtifact):
    """Factory-issued immutable canonical v0.2 reconciliation manifest."""

    __slots__ = ("_canonical_bytes", "_provenance")

    def canonical_json_bytes(self) -> bytes:
        _manifest_payload(self)
        return bytes(self._canonical_bytes)

    @property
    def canonical_file_sha256(self) -> str:
        return _sha256(self.canonical_json_bytes())

    @property
    def reconciliation_manifest_body_sha256(self) -> str:
        return str(_manifest_payload(self)["reconciliation_manifest_body_sha256"])

    @property
    def reconciliation_id(self) -> str:
        return str(_manifest_payload(self)["reconciliation_id"])

    @property
    def cadence_conformance(self) -> str:
        return str(_manifest_payload(self)["cadence_conformance"])

    @property
    def evidence_ready_at(self) -> str:
        return str(_manifest_payload(self)["evidence_ready_at"])

    @property
    def fields(self) -> Mapping[str, object]:
        return MappingProxyType(dict(_manifest_payload(self)))


def _manifest_payload(manifest: object) -> dict[str, Any]:
    if type(manifest) is not FH1CadenceReconciliationManifestV02:
        raise TypeError("manifest must have exact type FH1CadenceReconciliationManifestV02")
    if getattr(manifest, "_provenance", None) is not _PROVENANCE:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation manifest was not factory-issued"
        )
    raw = getattr(manifest, "_canonical_bytes", None)
    if type(raw) is not bytes:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation manifest sealed bytes are absent"
        )
    return _validated_manifest_payload_bytes(raw)


def _issue_manifest(raw: bytes) -> FH1CadenceReconciliationManifestV02:
    _validated_manifest_payload_bytes(raw)
    manifest = object.__new__(FH1CadenceReconciliationManifestV02)
    object.__setattr__(manifest, "_canonical_bytes", bytes(raw))
    object.__setattr__(manifest, "_provenance", _PROVENANCE)
    _manifest_payload(manifest)
    return manifest


@dataclass(frozen=True, slots=True)
class _OutcomeSummary:
    raw: bytes
    reconciliation_id: str
    plan_manifest_file_sha256: str
    outcome_count: int
    receipt_count: int
    first_file_sha256: str
    tail_file_sha256: str
    slot_outcome_counts: dict[str, int]
    receipt_status_counts: dict[str, int]
    start_timing_counts: dict[str, int]
    completion_timing_counts: dict[str, int]
    window_relation_counts: dict[str, int]
    retry_edge_count: int


def _checked_add(total: int, value: int, *, name: str) -> int:
    result = total + value
    if result > MAX_EXACT_INTEGER:
        raise FH1CadenceReconciliationManifestV02Error(f"{name} exceeds exact integer range")
    return result


def _summarize_outcomes(
    corpus: outcome_v02.FH1CadenceSlotOutcomeCorpusV02,
) -> _OutcomeSummary:
    if type(corpus) is not outcome_v02.FH1CadenceSlotOutcomeCorpusV02:
        raise TypeError("outcome corpus must have exact type FH1CadenceSlotOutcomeCorpusV02")
    raw = corpus.canonical_jsonl_bytes()
    records = tuple(corpus.outcomes)
    lines = raw.splitlines(keepends=True)
    if len(records) != len(lines) or not records:
        raise FH1CadenceReconciliationManifestV02Error(
            "outcome records and exact JSONL extent differ"
        )
    slot_counts = {state: 0 for state in outcome_v02.FH1_CADENCE_SLOT_OUTCOME_STATES_V02}
    receipt_counts = {state: 0 for state in outcome_v02.FH1_CADENCE_RECEIPT_STATUS_STATES_V02}
    start_counts = {outcome_v02.EARLY: 0, outcome_v02.ON_TIME: 0, outcome_v02.LATE: 0}
    completion_counts = {outcome_v02.ON_TIME: 0, outcome_v02.LATE: 0}
    window_counts = {state: 0 for state in outcome_v02.FH1_CADENCE_WINDOW_RELATION_ASSESSMENTS_V02}
    receipt_count = 0
    retry_count = 0
    for record in records:
        slot_counts[str(record["slot_outcome"])] += 1
        window_counts[str(record["window_relation_assessment"])] += 1
        attempts = record["attempts"]
        assert type(attempts) is list
        for attempt in attempts:
            assert type(attempt) is dict
            receipt_count = _checked_add(receipt_count, 1, name="receipt count")
            receipt_counts[str(attempt["receipt_status"])] += 1
            start_counts[str(attempt["start_timing_class"])] += 1
            completion_counts[str(attempt["completion_timing_class"])] += 1
            retry_count = _checked_add(
                retry_count,
                int(attempt["retry_edge_count"]),
                name="retry edge count",
            )
    return _OutcomeSummary(
        raw=raw,
        reconciliation_id=str(records[0]["reconciliation_id"]),
        plan_manifest_file_sha256=str(records[0]["plan_manifest_file_sha256"]),
        outcome_count=len(records),
        receipt_count=receipt_count,
        first_file_sha256=_sha256(lines[0]),
        tail_file_sha256=_sha256(lines[-1]),
        slot_outcome_counts=slot_counts,
        receipt_status_counts=receipt_counts,
        start_timing_counts=start_counts,
        completion_timing_counts=completion_counts,
        window_relation_counts=window_counts,
        retry_edge_count=retry_count,
    )


class FH1CadenceReconciliationBundleV02(_FactoryArtifact):
    """Factory-issued manifest paired with its exact generated outcome corpus."""

    __slots__ = (
        "_manifest",
        "_outcome_corpus",
        "_sealed_manifest_bytes",
        "_sealed_outcomes_jsonl_bytes",
        "_provenance",
    )

    @property
    def manifest(self) -> FH1CadenceReconciliationManifestV02:
        manifest, _ = _bundle_parts(self)
        return manifest

    @property
    def outcome_corpus(self) -> outcome_v02.FH1CadenceSlotOutcomeCorpusV02:
        _, corpus = _bundle_parts(self)
        return corpus

    @property
    def outcomes_jsonl_bytes(self) -> bytes:
        _, corpus = _bundle_parts(self)
        return corpus.canonical_jsonl_bytes()


def _bundle_parts(
    bundle: object,
) -> tuple[
    FH1CadenceReconciliationManifestV02,
    outcome_v02.FH1CadenceSlotOutcomeCorpusV02,
]:
    if type(bundle) is not FH1CadenceReconciliationBundleV02:
        raise TypeError("bundle must have exact type FH1CadenceReconciliationBundleV02")
    if getattr(bundle, "_provenance", None) is not _BUNDLE_PROVENANCE:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation bundle was not factory-issued"
        )
    manifest = getattr(bundle, "_manifest", None)
    corpus = getattr(bundle, "_outcome_corpus", None)
    if type(manifest) is not FH1CadenceReconciliationManifestV02:
        raise FH1CadenceReconciliationManifestV02Error("sealed reconciliation manifest is absent")
    if type(corpus) is not outcome_v02.FH1CadenceSlotOutcomeCorpusV02:
        raise FH1CadenceReconciliationManifestV02Error("sealed outcome corpus is absent")
    sealed_manifest_bytes = getattr(bundle, "_sealed_manifest_bytes", None)
    sealed_outcomes_jsonl_bytes = getattr(bundle, "_sealed_outcomes_jsonl_bytes", None)
    if type(sealed_manifest_bytes) is not bytes:
        raise FH1CadenceReconciliationManifestV02Error(
            "sealed reconciliation manifest bytes are absent"
        )
    if type(sealed_outcomes_jsonl_bytes) is not bytes:
        raise FH1CadenceReconciliationManifestV02Error("sealed outcome corpus bytes are absent")
    if manifest.canonical_json_bytes() != sealed_manifest_bytes:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation manifest differs from the bundle's sealed issuance bytes"
        )
    if corpus.canonical_jsonl_bytes() != sealed_outcomes_jsonl_bytes:
        raise FH1CadenceReconciliationManifestV02Error(
            "outcome corpus differs from the bundle's sealed issuance bytes"
        )
    payload = _manifest_payload(manifest)
    summary = _summarize_outcomes(corpus)
    expected = {
        "reconciliation_id": summary.reconciliation_id,
        "plan_manifest_file_sha256": summary.plan_manifest_file_sha256,
        "slot_outcome_count": summary.outcome_count,
        "receipt_count": summary.receipt_count,
        "outcomes_jsonl_byte_count": len(summary.raw),
        "outcomes_jsonl_sha256": _sha256(summary.raw),
        "first_outcome_file_sha256": summary.first_file_sha256,
        "tail_outcome_file_sha256": summary.tail_file_sha256,
        "slot_outcome_counts": summary.slot_outcome_counts,
        "receipt_status_counts": summary.receipt_status_counts,
        "timing_counts": {
            "start": summary.start_timing_counts,
            "completion": summary.completion_timing_counts,
        },
        "window_relation_counts": summary.window_relation_counts,
        "retry_edge_count": summary.retry_edge_count,
    }
    for field, value in expected.items():
        if payload[field] != value:
            raise FH1CadenceReconciliationManifestV02Error(
                f"sealed outcome corpus differs from manifest field {field}"
            )
    return manifest, corpus


def _issue_bundle(
    manifest: FH1CadenceReconciliationManifestV02,
    corpus: outcome_v02.FH1CadenceSlotOutcomeCorpusV02,
) -> FH1CadenceReconciliationBundleV02:
    sealed_manifest_bytes = manifest.canonical_json_bytes()
    sealed_outcomes_jsonl_bytes = corpus.canonical_jsonl_bytes()
    bundle = object.__new__(FH1CadenceReconciliationBundleV02)
    object.__setattr__(bundle, "_manifest", manifest)
    object.__setattr__(bundle, "_outcome_corpus", corpus)
    object.__setattr__(bundle, "_sealed_manifest_bytes", bytes(sealed_manifest_bytes))
    object.__setattr__(
        bundle,
        "_sealed_outcomes_jsonl_bytes",
        bytes(sealed_outcomes_jsonl_bytes),
    )
    object.__setattr__(bundle, "_provenance", _BUNDLE_PROVENANCE)
    _bundle_parts(bundle)
    return bundle


def load_fh1_cadence_reconciliation_manifest_v02(
    raw: object,
) -> FH1CadenceReconciliationManifestV02:
    """Load canonical self-contained structure without validating referenced evidence."""

    if type(raw) is not bytes:
        raise TypeError("reconciliation manifest bytes must have exact type bytes")
    return _issue_manifest(raw)


def _unsupported_anchor_reports(
    plan_anchor_validation_report: object | None,
    corpus_cut_anchor_validation_report: object | None,
) -> None:
    if plan_anchor_validation_report is not None:
        raise FH1CadenceReconciliationManifestV02Error(
            "plan anchor validation reports are unsupported until a validator exists"
        )
    if corpus_cut_anchor_validation_report is not None:
        raise FH1CadenceReconciliationManifestV02Error(
            "corpus-cut anchor validation reports are unsupported until a validator exists"
        )


def _manifest_bytes_from_snapshot(
    snapshot: outcome_v02._EvidenceSnapshot,
    summary: _OutcomeSummary,
) -> bytes:
    plan_payload = json.loads(snapshot.plan_manifest_bytes)
    cut_payload = json.loads(snapshot.cut_manifest_bytes)
    plan_digest = _sha256(snapshot.plan_manifest_bytes)
    cut_digest = _sha256(snapshot.cut_manifest_bytes)
    index_digest = _sha256(snapshot.artifact_index_bytes)
    slot_count = int(plan_payload["slot_count"])
    receipt_count = int(cut_payload["receipt_count"])
    index_record_count = snapshot.artifact_index_bytes.count(b"\n")
    if _sha256(snapshot.planned_slots_jsonl_bytes) != plan_payload["slots_jsonl_sha256"]:
        raise FH1CadenceReconciliationManifestV02Error(
            "snapshot planned-slot JSONL digest differs from the plan manifest"
        )
    if summary.outcome_count != slot_count:
        raise FH1CadenceReconciliationManifestV02Error(
            "outcome count differs from the complete plan slot count"
        )
    if summary.receipt_count != receipt_count:
        raise FH1CadenceReconciliationManifestV02Error(
            "outcome attempt count differs from the corpus-cut receipt count"
        )
    if index_record_count != slot_count + 2 * receipt_count:
        raise FH1CadenceReconciliationManifestV02Error(
            "artifact-index record count differs from the complete evidence extent"
        )
    if summary.plan_manifest_file_sha256 != plan_digest:
        raise FH1CadenceReconciliationManifestV02Error("outcome corpus binds another plan manifest")
    bindings = {
        "plan_manifest_file_sha256": plan_digest,
        "receipt_corpus_cut_manifest_file_sha256": cut_digest,
        "artifact_index_jsonl_sha256": index_digest,
        "anchor_validation_policy_sha256": plan_payload["anchor_validation_policy_sha256"],
        "plan_anchor_validation_report_file_sha256": None,
        "corpus_cut_anchor_validation_report_file_sha256": None,
    }
    identity = _identity_for_bindings(bindings)
    if summary.reconciliation_id != identity.reconciliation_id:
        raise FH1CadenceReconciliationManifestV02Error(
            "outcome corpus reconciliation ID differs from exact evidence bindings"
        )
    payload: dict[str, Any] = {
        "schema_version": CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION,
        "reconciliation_id": identity.reconciliation_id,
        "plan_manifest_file_sha256": plan_digest,
        "slots_jsonl_sha256": _sha256(snapshot.planned_slots_jsonl_bytes),
        "receipt_schema_version": plan_payload["receipt_schema_version"],
        "segment_manifest_schema_version": plan_payload["segment_manifest_schema_version"],
        "corpus_cut_manifest_schema_version": plan_payload["corpus_cut_manifest_schema_version"],
        "segment_manifest_index_schema_version": plan_payload[
            "segment_manifest_index_schema_version"
        ],
        "receipt_corpus_cut_manifest_file_sha256": cut_digest,
        "requested_window_artifact_schema_version": plan_payload[
            "requested_window_artifact_schema_version"
        ],
        "transport_manifest_schema_version": plan_payload["transport_manifest_schema_version"],
        "artifact_index_schema_version": plan_payload["artifact_index_schema_version"],
        "slot_outcome_schema_version": plan_payload["slot_outcome_schema_version"],
        "reconciliation_manifest_schema_version": plan_payload[
            "reconciliation_manifest_schema_version"
        ],
        "anchor_validation_report_schema_version": plan_payload[
            "anchor_validation_report_schema_version"
        ],
        "first_segment_manifest_file_sha256": cut_payload["first_segment_manifest_file_sha256"],
        "tail_segment_manifest_file_sha256": cut_payload["tail_segment_manifest_file_sha256"],
        "segment_count": int(cut_payload["segment_count"]),
        "first_global_receipt_position": cut_payload["first_global_receipt_position"],
        "last_global_receipt_position": cut_payload["last_global_receipt_position"],
        "receipt_count": receipt_count,
        "artifact_index_record_count": index_record_count,
        "artifact_index_jsonl_byte_count": len(snapshot.artifact_index_bytes),
        "artifact_index_jsonl_sha256": index_digest,
        "anchor_validation_policy_sha256": plan_payload["anchor_validation_policy_sha256"],
        "plan_anchor_status": NOT_SUPPLIED,
        "plan_anchor_validation_report_file_sha256": None,
        "corpus_cut_anchor_status": NOT_SUPPLIED,
        "corpus_cut_anchor_validation_report_file_sha256": None,
        "slot_outcome_count": summary.outcome_count,
        "outcomes_jsonl_byte_count": len(summary.raw),
        "outcomes_jsonl_sha256": _sha256(summary.raw),
        "first_outcome_file_sha256": summary.first_file_sha256,
        "tail_outcome_file_sha256": summary.tail_file_sha256,
        "slot_outcome_counts": summary.slot_outcome_counts,
        "receipt_status_counts": summary.receipt_status_counts,
        "timing_counts": {
            "start": summary.start_timing_counts,
            "completion": summary.completion_timing_counts,
        },
        "window_relation_counts": summary.window_relation_counts,
        "retry_edge_count": summary.retry_edge_count,
        "cadence_conformance": INCOMPLETE_EVIDENCE,
        "evidence_ready_at": cut_payload["corpus_cut_at"],
    }
    payload["reconciliation_manifest_body_sha256"] = _sha256(
        _canonical_json_bytes(payload, name="reconciliation manifest body")
    )
    return _canonical_json_bytes(payload, name="reconciliation manifest")


def _build_bundle(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    artifact_index_jsonl_bytes: object,
    segments: object,
    receipt_artifacts: object,
    *,
    supplied_outcomes_jsonl_bytes: object | None,
    artifact_index_in_memory_budget_bytes: int,
    outcome_in_memory_budget_bytes: int,
    plan_anchor_validation_report: object | None,
    corpus_cut_anchor_validation_report: object | None,
) -> FH1CadenceReconciliationBundleV02:
    _unsupported_anchor_reports(
        plan_anchor_validation_report,
        corpus_cut_anchor_validation_report,
    )
    try:
        before = outcome_v02._snapshot_evidence(
            plan,
            corpus_cut,
            artifact_index_jsonl_bytes,
            segments,
            receipt_artifacts,
        )
        if supplied_outcomes_jsonl_bytes is None:
            outcomes = outcome_v02.build_fh1_cadence_slot_outcomes_v02(
                plan,
                corpus_cut,
                artifact_index_jsonl_bytes,
                segments,
                receipt_artifacts,
                artifact_index_in_memory_budget_bytes=(artifact_index_in_memory_budget_bytes),
                outcome_in_memory_budget_bytes=outcome_in_memory_budget_bytes,
            )
        else:
            outcomes = outcome_v02.validate_fh1_cadence_slot_outcomes_v02(
                supplied_outcomes_jsonl_bytes,
                plan=plan,
                corpus_cut=corpus_cut,
                artifact_index_jsonl_bytes=artifact_index_jsonl_bytes,
                segments=segments,
                receipt_artifacts=receipt_artifacts,
                artifact_index_in_memory_budget_bytes=(artifact_index_in_memory_budget_bytes),
                outcome_in_memory_budget_bytes=outcome_in_memory_budget_bytes,
            )
        if type(outcomes) is not outcome_v02.FH1CadenceSlotOutcomeCorpusV02:
            raise FH1CadenceReconciliationManifestV02Error(
                "outcome replay returned an unexpected type"
            )
        after = outcome_v02._snapshot_evidence(
            plan,
            corpus_cut,
            artifact_index_jsonl_bytes,
            segments,
            receipt_artifacts,
        )
        if after != before:
            raise FH1CadenceReconciliationManifestV02Error(
                "plan, cut, index, segment, or receipt evidence changed during outcome replay"
            )
        summary = _summarize_outcomes(outcomes)
        raw = _manifest_bytes_from_snapshot(before, summary)
        final = outcome_v02._snapshot_evidence(
            plan,
            corpus_cut,
            artifact_index_jsonl_bytes,
            segments,
            receipt_artifacts,
        )
        if final != before:
            raise FH1CadenceReconciliationManifestV02Error(
                "plan, cut, index, segment, or receipt evidence changed during manifest replay"
            )
    except outcome_v02.FH1CadenceSlotOutcomeV02Error as exc:
        raise FH1CadenceReconciliationManifestV02Error(
            "reconciliation does not reproduce one complete evidence binding"
        ) from exc
    manifest = _issue_manifest(raw)
    return _issue_bundle(manifest, outcomes)


def build_fh1_cadence_reconciliation_manifest_v02(
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    artifact_index_jsonl_bytes: object,
    segments: object,
    receipt_artifacts: object,
    *,
    plan_anchor_validation_report: object | None = None,
    corpus_cut_anchor_validation_report: object | None = None,
    artifact_index_in_memory_budget_bytes: int = (
        artifact_index_v01.DEFAULT_IN_MEMORY_BUDGET_BYTES
    ),
    outcome_in_memory_budget_bytes: int = (
        outcome_v02.DEFAULT_SLOT_OUTCOME_V02_IN_MEMORY_BUDGET_BYTES
    ),
) -> FH1CadenceReconciliationBundleV02:
    """Mechanically build outcomes and their current no-anchor manifest."""

    return _build_bundle(
        plan,
        corpus_cut,
        artifact_index_jsonl_bytes,
        segments,
        receipt_artifacts,
        supplied_outcomes_jsonl_bytes=None,
        artifact_index_in_memory_budget_bytes=artifact_index_in_memory_budget_bytes,
        outcome_in_memory_budget_bytes=outcome_in_memory_budget_bytes,
        plan_anchor_validation_report=plan_anchor_validation_report,
        corpus_cut_anchor_validation_report=corpus_cut_anchor_validation_report,
    )


def validate_fh1_cadence_reconciliation_manifest_v02(
    manifest_bytes: object,
    outcomes_jsonl_bytes: object,
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    corpus_cut: corpus_cut_v01.DiscoveryPollCorpusCutBundleV01,
    artifact_index_jsonl_bytes: object,
    segments: object,
    receipt_artifacts: object,
    plan_anchor_validation_report: object | None = None,
    corpus_cut_anchor_validation_report: object | None = None,
    artifact_index_in_memory_budget_bytes: int = (
        artifact_index_v01.DEFAULT_IN_MEMORY_BUDGET_BYTES
    ),
    outcome_in_memory_budget_bytes: int = (
        outcome_v02.DEFAULT_SLOT_OUTCOME_V02_IN_MEMORY_BUDGET_BYTES
    ),
) -> FH1CadenceReconciliationBundleV02:
    """Rebuild exact outcomes and manifest and require both supplied byte strings."""

    supplied_manifest = load_fh1_cadence_reconciliation_manifest_v02(manifest_bytes)
    expected = _build_bundle(
        plan,
        corpus_cut,
        artifact_index_jsonl_bytes,
        segments,
        receipt_artifacts,
        supplied_outcomes_jsonl_bytes=outcomes_jsonl_bytes,
        artifact_index_in_memory_budget_bytes=artifact_index_in_memory_budget_bytes,
        outcome_in_memory_budget_bytes=outcome_in_memory_budget_bytes,
        plan_anchor_validation_report=plan_anchor_validation_report,
        corpus_cut_anchor_validation_report=corpus_cut_anchor_validation_report,
    )
    if supplied_manifest.canonical_json_bytes() != expected.manifest.canonical_json_bytes():
        raise FH1CadenceReconciliationManifestV02Error(
            "supplied reconciliation manifest differs from complete mechanical replay"
        )
    return expected


__all__ = [
    "CADENCE_RECONCILIATION_MANIFEST_V02_SCHEMA_VERSION",
    "CONFORMING",
    "FH1CadenceReconciliationBundleV02",
    "FH1CadenceReconciliationManifestV02",
    "FH1CadenceReconciliationManifestV02Error",
    "FH1_CADENCE_ANCHOR_STATES_V02",
    "FH1_CADENCE_CONFORMANCE_STATES_V02",
    "INCOMPLETE_EVIDENCE",
    "MAX_CADENCE_RECONCILIATION_MANIFEST_V02_BYTES",
    "NONCONFORMING",
    "NOT_SUPPLIED",
    "SUPPLIED_NOT_VALIDATED",
    "VALIDATED_EXTERNAL_ANCHOR",
    "build_fh1_cadence_reconciliation_manifest_v02",
    "load_fh1_cadence_reconciliation_manifest_v02",
    "validate_fh1_cadence_reconciliation_manifest_v02",
]
