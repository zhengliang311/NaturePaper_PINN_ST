from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation.fh1_event_ascertainment import (
    REQUIRED_CRITERIA,
    CriterionAssessment,
    CriterionAssessmentInput,
    CriterionReason,
    CriterionState,
    EventClassificationReceipt,
    EventIntrinsicEvidenceKind,
    EventScreeningDecision,
    FrozenLocationUnitKind,
    ParentClusterBasis,
    ParentClusterBasisKind,
    ParentEventClusterAssignment,
    SourceEventVersion,
    SourceEventVersionInput,
    assign_parent_event_cluster,
    build_event_census_spec,
    build_event_classifier_policy,
    build_event_source_index,
    build_fh1_source_screened_roster_bridge,
    issue_event_classification_receipt,
    register_event_source,
)
from cascade_pinn.evaluation.fh1_landmark_risk_set import EligibilityState
from cascade_pinn.evaluation.fh1_origin_landmark_bridge import (
    CandidateTau0Spec,
    FH1OriginEligibilityBridge,
    OriginLandmarkBridgeError,
    OriginStatus,
    PerVersionQualificationReceipt,
    VersionCriterionAssessment,
    VersionCriterionInput,
    build_candidate_tau0_spec,
    build_fh1_origin_eligibility_bridge,
    canonical_directed_location_evidence_bytes,
    issue_per_version_qualification_receipt,
    validate_fh1_origin_eligibility_bridge,
)

CENSUS_START = datetime(2026, 8, 1, tzinfo=UTC)
CENSUS_END = datetime(2026, 8, 15, tzinfo=UTC)
CUTOFF = datetime(2026, 8, 20, tzinfo=UTC)
EVENT_AT = datetime(2026, 8, 10, 8, 0, tzinfo=UTC)
CITY_ID = "city-a"
MAP_A = hashlib.sha256(b"network-map-a").hexdigest()
MAP_B = hashlib.sha256(b"network-map-b").hexdigest()
ASSIGNMENT_POLICY_SHA = hashlib.sha256(b"cluster-policy").hexdigest()


def _sha(value: bytes | str) -> str:
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(raw).hexdigest()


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


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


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
    object.__setattr__(artifact, digest_slot, _sha(raw))


@dataclass(frozen=True)
class _Revision:
    decision: EventScreeningDecision
    available_at: datetime
    location_id: str | None = None
    map_sha: str = MAP_A


@dataclass(frozen=True)
class _Foundation:
    source: object
    census: object
    index: object
    policy: object
    latest_receipts: tuple[EventClassificationReceipt, ...]
    assignments: tuple[ParentEventClusterAssignment, ...]
    source_bridge: object
    per_version_receipts: tuple[PerVersionQualificationReceipt, ...]


_EVIDENCE_KIND = {
    "ABRUPT": EventIntrinsicEvidenceKind.EVENT_ONSET_TIME,
    "LOCALIZED": EventIntrinsicEvidenceKind.EVENT_LOCATION,
    "PRIMARY_EVENT_CLASS_ALLOWED": EventIntrinsicEvidenceKind.EVENT_TYPE,
    "ROAD_SUPPLY_LOSS": EventIntrinsicEvidenceKind.SUPPLY_LOSS,
    "SPATIALLY_IDENTIFIABLE": EventIntrinsicEvidenceKind.EVENT_LOCATION,
    "UNIQUE_FROZEN_LOCATION": EventIntrinsicEvidenceKind.EVENT_LOCATION,
    "UNPLANNED": EventIntrinsicEvidenceKind.EVENT_TYPE,
}
_SPATIAL = {"LOCALIZED", "SPATIALLY_IDENTIFIABLE", "UNIQUE_FROZEN_LOCATION"}


def _state_for(decision: EventScreeningDecision, criterion_id: str) -> CriterionState:
    if decision is EventScreeningDecision.ELIGIBLE:
        return CriterionState.PRESENT
    if (
        decision is EventScreeningDecision.INELIGIBLE
        and criterion_id == "PRIMARY_EVENT_CLASS_ALLOWED"
    ):
        return CriterionState.ABSENT
    return CriterionState.UNKNOWN


def _raw_criterion_rows(
    index: object,
    *,
    logical_event_id: str,
    version: SourceEventVersion,
    revision: _Revision,
) -> dict[str, bytes | None]:
    location_raw = None
    if revision.decision is EventScreeningDecision.ELIGIBLE:
        assert revision.location_id is not None
        location_raw = canonical_directed_location_evidence_bytes(
            index,  # type: ignore[arg-type]
            logical_event_id=logical_event_id,
            source_event_version_sha256=version.entry_sha256,
            city_id=CITY_ID,
            frozen_location_reference_id=revision.location_id,
            location_unit_kind=FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
            network_or_map_version_sha256=revision.map_sha,
        )
    rows: dict[str, bytes | None] = {}
    for criterion in REQUIRED_CRITERIA:
        state = _state_for(revision.decision, criterion)
        if state is CriterionState.UNKNOWN:
            rows[criterion] = None
        elif criterion in _SPATIAL:
            rows[criterion] = location_raw
        else:
            rows[criterion] = (
                f"intrinsic:{logical_event_id}:{version.revision_sequence}:"
                f"{criterion}:{state.value}"
            ).encode()
    return rows


def _reason(state: CriterionState) -> CriterionReason:
    return {
        CriterionState.PRESENT: CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION,
        CriterionState.ABSENT: CriterionReason.INTRINSIC_EVIDENCE_REFUTES_CRITERION,
        CriterionState.UNKNOWN: CriterionReason.INTRINSIC_EVIDENCE_MISSING,
    }[state]


def _version_criterion_inputs(
    index: object,
    *,
    logical_event_id: str,
    version: SourceEventVersion,
    revision: _Revision,
) -> tuple[VersionCriterionInput, ...]:
    raw_rows = _raw_criterion_rows(
        index,
        logical_event_id=logical_event_id,
        version=version,
        revision=revision,
    )
    values = []
    for criterion in REQUIRED_CRITERIA:
        state = _state_for(revision.decision, criterion)
        raw = raw_rows[criterion]
        values.append(
            VersionCriterionInput(
                VersionCriterionAssessment(
                    criterion,
                    state,
                    _reason(state),
                    None if raw is None else _EVIDENCE_KIND[criterion],
                    None if raw is None else _sha(raw),
                ),
                raw,
            )
        )
    return tuple(values)


def _latest_criterion_inputs(
    index: object,
    *,
    logical_event_id: str,
    version: SourceEventVersion,
    revision: _Revision,
) -> tuple[CriterionAssessmentInput, ...]:
    raw_rows = _raw_criterion_rows(
        index,
        logical_event_id=logical_event_id,
        version=version,
        revision=revision,
    )
    values = []
    for criterion in REQUIRED_CRITERIA:
        state = _state_for(revision.decision, criterion)
        raw = raw_rows[criterion]
        values.append(
            CriterionAssessmentInput(
                CriterionAssessment(
                    criterion,
                    state,
                    _reason(state),
                    None if raw is None else _EVIDENCE_KIND[criterion],
                    None if raw is None else version.entry_sha256,
                    None if raw is None else _sha(raw),
                ),
                raw,
            )
        )
    return tuple(values)


def _foundation(
    events: dict[str, tuple[_Revision, ...]],
    *,
    census_start: datetime = CENSUS_START,
    census_end: datetime = CENSUS_END,
    cutoff: datetime = CUTOFF,
    event_times: dict[str, datetime] | None = None,
) -> _Foundation:
    source = register_event_source(
        source_id="source-a",
        registry_id="registry-a",
        registry_record_sha256=_sha("registry"),
        source_metadata_sha256=_sha("metadata"),
        source_snapshot_manifest_sha256=_sha("source-snapshot"),
        observed_at=cutoff,
    )
    version_inputs: list[SourceEventVersionInput] = []
    revision_by_key: dict[tuple[str, int], _Revision] = {}
    for event_offset, (event_id, revisions) in enumerate(sorted(events.items())):
        event_time = (
            event_times[event_id]
            if event_times is not None
            else EVENT_AT + timedelta(minutes=event_offset)
        )
        for sequence, revision in enumerate(revisions):
            raw = f"sensitive:{event_id}:revision:{sequence}".encode()
            version_inputs.append(
                SourceEventVersionInput(
                    SourceEventVersion(
                        source_id="source-a",
                        source_event_version_id=f"version-{event_id}-{sequence}",
                        logical_event_id=event_id,
                        revision_sequence=sequence,
                        event_record_sha256=_sha(raw),
                        event_at=event_time,
                        received_at=revision.available_at - timedelta(seconds=30),
                        available_at=revision.available_at,
                    ),
                    raw,
                )
            )
            revision_by_key[(event_id, sequence)] = revision
    version_tuple = tuple(version_inputs)
    census = build_event_census_spec(
        source,
        census_id="census-a",
        census_protocol_sha256=_sha("census-protocol"),
        census_start_at_inclusive=census_start,
        census_end_at_exclusive=census_end,
        evidence_cutoff_at=cutoff,
        expected_logical_event_count=len(events),
        expected_source_version_count=len(version_tuple),
        expected_source_page_count=1,
        raw_source_query_receipt_bytes=b"private-query-receipt",
        raw_page_coverage_manifest_bytes=b"private-page-manifest",
    )
    index = build_event_source_index(source, census, version_tuple)
    policy = build_event_classifier_policy(
        source,
        census,
        index,
        policy_id="classifier-a",
        policy_source_sha256=_sha("classifier-source"),
    )
    versions_by_event: dict[str, list[SourceEventVersion]] = {}
    for version in index.versions:
        versions_by_event.setdefault(version.logical_event_id, []).append(version)

    per_version_receipts: list[PerVersionQualificationReceipt] = []
    latest_receipts: list[EventClassificationReceipt] = []
    assignments: list[ParentEventClusterAssignment] = []
    for event_id in sorted(events):
        versions = versions_by_event[event_id]
        for version in versions:
            revision = revision_by_key[(event_id, version.revision_sequence)]
            eligible = revision.decision is EventScreeningDecision.ELIGIBLE
            per_version_receipts.append(
                issue_per_version_qualification_receipt(
                    source,
                    census,
                    index,
                    policy,
                    logical_event_id=event_id,
                    source_event_version_sha256=version.entry_sha256,
                    city_id=CITY_ID,
                    network_or_map_version_sha256=revision.map_sha,
                    criterion_inputs=_version_criterion_inputs(
                        index,
                        logical_event_id=event_id,
                        version=version,
                        revision=revision,
                    ),
                    frozen_location_reference_id=revision.location_id if eligible else None,
                    location_unit_kind=(
                        FrozenLocationUnitKind.DIRECTED_ROAD_LINK if eligible else None
                    ),
                )
            )
        latest_version = versions[-1]
        latest_revision = revision_by_key[(event_id, latest_version.revision_sequence)]
        latest_eligible = latest_revision.decision is EventScreeningDecision.ELIGIBLE
        latest_receipts.append(
            issue_event_classification_receipt(
                source,
                census,
                index,
                policy,
                logical_event_id=event_id,
                city_id=CITY_ID,
                network_or_map_version_sha256=latest_revision.map_sha,
                criterion_inputs=_latest_criterion_inputs(
                    index,
                    logical_event_id=event_id,
                    version=latest_version,
                    revision=latest_revision,
                ),
                frozen_location_reference_id=(
                    latest_revision.location_id if latest_eligible else None
                ),
                location_unit_kind=(
                    FrozenLocationUnitKind.DIRECTED_ROAD_LINK if latest_eligible else None
                ),
            )
        )
        basis = ParentClusterBasis(
            ParentClusterBasisKind.SAME_OPERATIONAL_EPISODE,
            f"basis-{event_id}",
            latest_version.entry_sha256,
        )
        assignments.append(
            assign_parent_event_cluster(
                source,
                census,
                index,
                logical_event_id=event_id,
                city_id=CITY_ID,
                network_or_map_version_sha256=latest_revision.map_sha,
                frozen_location_reference_id=(
                    latest_revision.location_id if latest_eligible else None
                ),
                location_unit_kind=(
                    FrozenLocationUnitKind.DIRECTED_ROAD_LINK if latest_eligible else None
                ),
                parent_event_cluster_id=f"cluster-{event_id}",
                assignment_policy_sha256=ASSIGNMENT_POLICY_SHA,
                cluster_basis=basis,
            )
        )
    latest_tuple = tuple(latest_receipts)
    assignment_tuple = tuple(assignments)
    source_bridge = build_fh1_source_screened_roster_bridge(
        source,
        census,
        index,
        policy,
        latest_tuple,
        assignment_tuple,
    )
    return _Foundation(
        source,
        census,
        index,
        policy,
        latest_tuple,
        assignment_tuple,
        source_bridge,
        tuple(per_version_receipts),
    )


def _tau(seconds: int = 60) -> CandidateTau0Spec:
    return build_candidate_tau0_spec(
        tau0_id=f"tau0-{seconds}",
        tau0_seconds=seconds,
        tau0_source_sha256=_sha(f"tau0-source-{seconds}"),
    )


def _origin(
    foundation: _Foundation,
    *,
    tau0: CandidateTau0Spec | None = None,
    latest_receipts: tuple[EventClassificationReceipt, ...] | None = None,
    per_version_receipts: tuple[PerVersionQualificationReceipt, ...] | None = None,
) -> FH1OriginEligibilityBridge:
    return build_fh1_origin_eligibility_bridge(
        foundation.source,  # type: ignore[arg-type]
        foundation.census,  # type: ignore[arg-type]
        foundation.index,  # type: ignore[arg-type]
        foundation.policy,  # type: ignore[arg-type]
        foundation.source_bridge,  # type: ignore[arg-type]
        foundation.latest_receipts if latest_receipts is None else latest_receipts,
        (foundation.per_version_receipts if per_version_receipts is None else per_version_receipts),
        tau0 or _tau(),
    )


def _row(bridge: FH1OriginEligibilityBridge, event_id: str = "event-1") -> dict[str, object]:
    return next(dict(row) for row in bridge.rows if row["event_id"] == event_id)


def test_revision_zero_ineligible_then_revision_one_eligible_sets_t0_at_revision_one() -> None:
    revisions = (
        _Revision(EventScreeningDecision.INELIGIBLE, EVENT_AT + timedelta(minutes=1)),
        _Revision(
            EventScreeningDecision.ELIGIBLE,
            EVENT_AT + timedelta(minutes=2),
            location_id="road-link-new",
        ),
    )
    foundation = _foundation({"event-1": revisions})
    bridge = _origin(foundation)
    row = _row(bridge)
    assert row["origin_status"] == OriginStatus.FOUND.value
    assert row["first_qualifying_revision_sequence"] == 1
    assert row["t0_at"] == _time_text(revisions[1].available_at)
    assert row["t0_clock_semantics"] == "FIRST_QUALIFYING_VERSION_AVAILABLE_AT"
    assert row["issue_at"] == _time_text(revisions[1].available_at + timedelta(seconds=60))
    assert row["as_of_issue_revision_sequence"] == 1
    assert row["as_of_issue_eligibility_state"] == EligibilityState.ELIGIBLE.value
    assert validate_fh1_origin_eligibility_bridge(
        bridge,
        source=foundation.source,  # type: ignore[arg-type]
        census=foundation.census,  # type: ignore[arg-type]
        index=foundation.index,  # type: ignore[arg-type]
        classifier_policy=foundation.policy,  # type: ignore[arg-type]
        source_screened_roster_bridge=foundation.source_bridge,  # type: ignore[arg-type]
        latest_classification_receipts=foundation.latest_receipts,
        per_version_receipts=foundation.per_version_receipts,
        tau0_spec=_tau(),
    )


def test_earlier_scientific_unknown_then_eligible_is_origin_hold() -> None:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=1)),
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=2),
                    location_id="road-link-1",
                ),
            )
        }
    )
    row = _row(_origin(foundation))
    assert row["origin_status"] == OriginStatus.SCIENTIFIC_UNKNOWN_HOLD.value
    assert row["t0_at"] is None
    assert row["issue_at"] is None
    assert row["as_of_issue_eligibility_state"] is None


def test_later_unknown_and_census_retraction_do_not_rewrite_origin_or_as_of_issue() -> None:
    revisions = (
        _Revision(
            EventScreeningDecision.ELIGIBLE,
            EVENT_AT + timedelta(minutes=1),
            location_id="road-link-origin",
            map_sha=MAP_A,
        ),
        _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=2)),
        _Revision(EventScreeningDecision.INELIGIBLE, EVENT_AT + timedelta(minutes=4)),
    )
    foundation = _foundation({"event-1": revisions})
    row = _row(_origin(foundation, tau0=_tau(120)))
    assert row["origin_status"] == OriginStatus.FOUND.value
    assert row["t0_at"] == _time_text(revisions[0].available_at)
    assert row["first_qualifying_revision_sequence"] == 0
    assert row["census_screening_decision"] == EventScreeningDecision.INELIGIBLE.value
    assert row["as_of_issue_revision_sequence"] == 1
    assert row["as_of_issue_decision"] == EventScreeningDecision.UNKNOWN.value
    assert row["as_of_issue_eligibility_state"] == EligibilityState.UNKNOWN.value
    assert (
        row["latest_version_qualification_receipt_sha256"]
        != row["as_of_issue_qualification_receipt_sha256"]
    )


def test_later_location_and_map_refinement_cannot_replace_origin_identity() -> None:
    revisions = (
        _Revision(
            EventScreeningDecision.ELIGIBLE,
            EVENT_AT + timedelta(minutes=1),
            location_id="road-link-origin",
            map_sha=MAP_A,
        ),
        _Revision(
            EventScreeningDecision.ELIGIBLE,
            EVENT_AT + timedelta(minutes=2),
            location_id="road-link-refined",
            map_sha=MAP_B,
        ),
    )
    foundation = _foundation({"event-1": revisions})
    row = _row(_origin(foundation, tau0=_tau(180)))
    assert row["origin_frozen_location_reference_id"] == "road-link-origin"
    assert row["origin_network_or_map_version_sha256"] == MAP_A
    assert row["screening_frozen_location_reference_id"] == "road-link-refined"
    assert row["screening_network_or_map_version_sha256"] == MAP_B
    assert row["as_of_issue_revision_sequence"] == 1


@pytest.mark.parametrize(
    ("as_of_decision", "expected_state"),
    [
        (EventScreeningDecision.ELIGIBLE, EligibilityState.ELIGIBLE),
        (EventScreeningDecision.INELIGIBLE, EligibilityState.INELIGIBLE),
        (EventScreeningDecision.UNKNOWN, EligibilityState.UNKNOWN),
    ],
)
def test_found_origin_transfers_all_three_as_of_issue_eligibility_states(
    as_of_decision: EventScreeningDecision,
    expected_state: EligibilityState,
) -> None:
    second = _Revision(
        as_of_decision,
        EVENT_AT + timedelta(minutes=2),
        location_id=(
            "road-link-refined" if as_of_decision is EventScreeningDecision.ELIGIBLE else None
        ),
        map_sha=MAP_B,
    )
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=1),
                    location_id="road-link-origin",
                ),
                second,
            )
        }
    )
    row = _row(_origin(foundation, tau0=_tau(120)))
    assert row["origin_status"] == OriginStatus.FOUND.value
    assert row["first_qualifying_revision_sequence"] == 0
    assert row["as_of_issue_revision_sequence"] == 1
    assert row["as_of_issue_decision"] == as_of_decision.value
    assert row["as_of_issue_eligibility_state"] == expected_state.value


@pytest.mark.parametrize(
    "decisions",
    [
        (EventScreeningDecision.INELIGIBLE,),
        (EventScreeningDecision.UNKNOWN,),
        (
            EventScreeningDecision.INELIGIBLE,
            EventScreeningDecision.UNKNOWN,
            EventScreeningDecision.INELIGIBLE,
        ),
    ],
)
def test_no_eligible_version_makes_origin_not_required(
    decisions: tuple[EventScreeningDecision, ...],
) -> None:
    foundation = _foundation(
        {
            "event-1": tuple(
                _Revision(decision, EVENT_AT + timedelta(minutes=sequence + 1))
                for sequence, decision in enumerate(decisions)
            )
        }
    )
    row = _row(_origin(foundation))
    assert row["origin_status"] == OriginStatus.NOT_REQUIRED.value
    for key, value in row.items():
        if key.startswith("first_qualifying_") or key.startswith("as_of_issue_"):
            assert value is None
    assert row["t0_at"] is None
    assert row["issue_at"] is None


def test_input_order_is_deterministic_for_latest_and_per_version_receipts() -> None:
    foundation = _foundation(
        {
            "event-a": (
                _Revision(EventScreeningDecision.INELIGIBLE, EVENT_AT + timedelta(minutes=1)),
                _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=2)),
            ),
            "event-b": (
                _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=3)),
                _Revision(EventScreeningDecision.INELIGIBLE, EVENT_AT + timedelta(minutes=4)),
            ),
        }
    )
    first = _origin(foundation)
    second = _origin(
        foundation,
        latest_receipts=tuple(reversed(foundation.latest_receipts)),
        per_version_receipts=tuple(reversed(foundation.per_version_receipts)),
    )
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert first.bridge_sha256 == second.bridge_sha256


def test_intermediate_receipt_roster_commitment_rejects_rehashed_evidence_rewrite() -> None:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=1),
                    location_id="road-link-first-as-of",
                ),
                _Revision(
                    EventScreeningDecision.INELIGIBLE,
                    EVENT_AT + timedelta(minutes=3),
                ),
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=4),
                    location_id="road-link-latest",
                ),
            )
        }
    )
    bridge = _origin(foundation)
    original_bridge_payload = _payload(bridge)
    roster_sha = original_bridge_payload["per_version_receipt_roster_sha256"]
    assert isinstance(roster_sha, str)
    assert len(roster_sha) == 64
    assert roster_sha == roster_sha.lower()
    assert all(character in "0123456789abcdef" for character in roster_sha)

    intermediate = foundation.per_version_receipts[1]
    original_receipt_payload = _payload(intermediate)
    original_decision = original_receipt_payload["decision"]
    criteria = original_receipt_payload["criteria"]
    assert isinstance(criteria, list)
    target = next(
        row
        for row in criteria
        if isinstance(row, dict) and row["criterion_id"] == "PRIMARY_EVENT_CLASS_ALLOWED"
    )
    original_state = target["state"]

    def mutate(payload: dict[str, object]) -> None:
        criterion_rows = payload["criteria"]
        assert isinstance(criterion_rows, list)
        criterion = next(
            row
            for row in criterion_rows
            if isinstance(row, dict) and row["criterion_id"] == "PRIMARY_EVENT_CLASS_ALLOWED"
        )
        assert criterion["evidence_extract_sha256"] is not None
        criterion["evidence_extract_sha256"] = _sha("rewritten-intermediate-evidence")

    _tamper_and_rehash(intermediate, digest_slot="_receipt_sha256", mutate=mutate)
    tampered_receipt_payload = _payload(intermediate)
    assert tampered_receipt_payload["decision"] == original_decision
    tampered_criteria = tampered_receipt_payload["criteria"]
    assert isinstance(tampered_criteria, list)
    tampered_target = next(
        row
        for row in tampered_criteria
        if isinstance(row, dict) and row["criterion_id"] == "PRIMARY_EVENT_CLASS_ALLOWED"
    )
    assert tampered_target["state"] == original_state

    replacement = (
        foundation.per_version_receipts[0],
        intermediate,
        foundation.per_version_receipts[2],
    )
    replayed_payload = _payload(_origin(foundation, per_version_receipts=replacement))
    changed_fields = {
        field
        for field in original_bridge_payload
        if original_bridge_payload[field] != replayed_payload[field]
    }
    assert changed_fields == {"per_version_receipt_roster_sha256"}
    object.__setattr__(bridge, "_per_version_receipts", replacement)

    with pytest.raises(OriginLandmarkBridgeError, match="factory-bound dependency replay"):
        _ = bridge.rows


@pytest.mark.parametrize("invalid", [True, 1.0, "60"])
def test_tau0_rejects_boolean_float_and_string(invalid: object) -> None:
    with pytest.raises(TypeError, match="exact integer"):
        build_candidate_tau0_spec(
            tau0_id="tau0-invalid",
            tau0_seconds=invalid,  # type: ignore[arg-type]
            tau0_source_sha256=_sha("tau0-source"),
        )


@pytest.mark.parametrize("invalid", [-1, 0, 7 * 24 * 60 * 60 + 1])
def test_tau0_rejects_zero_negative_and_above_cap(invalid: int) -> None:
    with pytest.raises(OriginLandmarkBridgeError, match="outside its allowed bounds"):
        _tau(invalid)


def test_issue_time_after_evidence_cutoff_is_rejected() -> None:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    CUTOFF - timedelta(seconds=30),
                    location_id="road-link-1",
                ),
            )
        }
    )
    with pytest.raises(OriginLandmarkBridgeError, match="follows the frozen evidence cutoff"):
        _origin(foundation, tau0=_tau(60))


def test_t0_plus_tau0_datetime_overflow_is_rejected() -> None:
    maximum = datetime.max.replace(tzinfo=UTC)
    census_start = maximum - timedelta(days=3)
    event_at = maximum - timedelta(days=2)
    census_end = maximum - timedelta(days=1)
    available_at = maximum - timedelta(seconds=1)
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    available_at,
                    location_id="road-link-1",
                ),
            )
        },
        census_start=census_start,
        census_end=census_end,
        cutoff=maximum,
        event_times={"event-1": event_at},
    )
    with pytest.raises(OriginLandmarkBridgeError, match="supported datetime range"):
        _origin(foundation, tau0=_tau(2))


@pytest.mark.parametrize("mode", ["missing", "duplicate", "extra"])
def test_latest_classification_receipts_require_exact_cover(mode: str) -> None:
    foundation = _foundation(
        {
            "event-a": (
                _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=1)),
            ),
            "event-b": (
                _Revision(EventScreeningDecision.INELIGIBLE, EVENT_AT + timedelta(minutes=2)),
            ),
        }
    )
    if mode == "missing":
        latest = foundation.latest_receipts[:-1]
    elif mode == "duplicate":
        latest = (foundation.latest_receipts[0], foundation.latest_receipts[0])
    else:
        latest = foundation.latest_receipts + (foundation.latest_receipts[0],)
    with pytest.raises(OriginLandmarkBridgeError, match="exactly cover|duplicate latest"):
        _origin(foundation, latest_receipts=latest)


@pytest.mark.parametrize("mode", ["missing", "duplicate", "extra"])
def test_per_version_receipts_require_exact_revision_cover(mode: str) -> None:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=1)),
                _Revision(EventScreeningDecision.INELIGIBLE, EVENT_AT + timedelta(minutes=2)),
            )
        }
    )
    receipts = foundation.per_version_receipts
    if mode == "missing":
        supplied = receipts[:-1]
    elif mode == "duplicate":
        supplied = (receipts[0], receipts[0])
    else:
        supplied = receipts + (receipts[0],)
    with pytest.raises(OriginLandmarkBridgeError, match="exactly cover|duplicate per-version"):
        _origin(foundation, per_version_receipts=supplied)


def test_latest_per_version_receipt_must_exactly_replay_latest_classification() -> None:
    revision = _Revision(EventScreeningDecision.INELIGIBLE, EVENT_AT + timedelta(minutes=1))
    foundation = _foundation({"event-1": (revision,)})
    version = foundation.index.versions[0]  # type: ignore[attr-defined]
    inconsistent = issue_per_version_qualification_receipt(
        foundation.source,  # type: ignore[arg-type]
        foundation.census,  # type: ignore[arg-type]
        foundation.index,  # type: ignore[arg-type]
        foundation.policy,  # type: ignore[arg-type]
        logical_event_id="event-1",
        source_event_version_sha256=version.entry_sha256,
        city_id=CITY_ID,
        network_or_map_version_sha256=MAP_A,
        criterion_inputs=_version_criterion_inputs(
            foundation.index,
            logical_event_id="event-1",
            version=version,
            revision=_Revision(EventScreeningDecision.UNKNOWN, revision.available_at),
        ),
    )
    with pytest.raises(OriginLandmarkBridgeError, match="does not replay latest classification"):
        _origin(foundation, per_version_receipts=(inconsistent,))


def test_version_evidence_digest_is_recomputed_and_raw_bytes_are_not_serialized() -> None:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=1),
                    location_id="road-link-1",
                ),
            )
        }
    )
    receipt = foundation.per_version_receipts[0]
    raw = receipt.canonical_json_bytes()
    evidence = b"intrinsic:event-1:0:ABRUPT:PRESENT"
    assert evidence not in raw
    assert b"raw_evidence_extract_bytes" not in raw
    assert _sha(evidence).encode() in raw

    assessment = VersionCriterionAssessment(
        "ABRUPT",
        CriterionState.PRESENT,
        CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION,
        EventIntrinsicEvidenceKind.EVENT_ONSET_TIME,
        _sha("forged-extract"),
    )
    with pytest.raises(OriginLandmarkBridgeError, match="does not match exact evidence bytes"):
        VersionCriterionInput(assessment, b"actual-extract")


def test_origin_artifacts_remain_non_authorizing_and_disconnected_from_v01() -> None:
    foundation = _foundation(
        {"event-1": (_Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=1)),)}
    )
    tau0 = _tau()
    bridge = _origin(foundation, tau0=tau0)
    for artifact in (*foundation.per_version_receipts, tau0, bridge):
        assert artifact.authority_flags
        assert all(value is False for value in artifact.authority_flags.values())
    payload = _payload(bridge)
    assert payload["landmark_v0_1_connected"] is False
    assert "LANDMARK_V0_1_NOT_CONNECTED_SUCCESSOR_REQUIRED" in payload["reason_codes"]


def test_origin_status_has_no_implicit_truth_value() -> None:
    with pytest.raises(TypeError, match="no implicit truth value"):
        bool(OriginStatus.FOUND)


@pytest.mark.parametrize(
    "artifact_type",
    [CandidateTau0Spec, PerVersionQualificationReceipt, FH1OriginEligibilityBridge],
)
def test_origin_artifacts_are_factory_only(artifact_type: type) -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        artifact_type()


def test_rehashed_tau0_authority_tamper_is_rejected() -> None:
    tau0 = _tau()

    def mutate(payload: dict[str, object]) -> None:
        authority = payload["authority"]
        assert isinstance(authority, dict)
        authority["research_use_authorized"] = True

    _tamper_and_rehash(tau0, digest_slot="_tau0_sha256", mutate=mutate)
    with pytest.raises(OriginLandmarkBridgeError, match="authority flags must remain false"):
        _ = tau0.tau0_seconds


def test_rehashed_receipt_decision_tamper_is_rejected() -> None:
    foundation = _foundation(
        {"event-1": (_Revision(EventScreeningDecision.UNKNOWN, EVENT_AT + timedelta(minutes=1)),)}
    )
    receipt = foundation.per_version_receipts[0]

    def mutate(payload: dict[str, object]) -> None:
        payload["decision"] = EventScreeningDecision.ELIGIBLE.value

    _tamper_and_rehash(receipt, digest_slot="_receipt_sha256", mutate=mutate)
    with pytest.raises(OriginLandmarkBridgeError, match="exact conjunction"):
        _ = receipt.decision


def _found_bridge() -> FH1OriginEligibilityBridge:
    foundation = _foundation(
        {
            "event-1": (
                _Revision(
                    EventScreeningDecision.ELIGIBLE,
                    EVENT_AT + timedelta(minutes=1),
                    location_id="road-link-1",
                ),
            )
        }
    )
    return _origin(foundation)


def test_rehashed_bridge_authority_tamper_is_rejected() -> None:
    bridge = _found_bridge()

    def mutate(payload: dict[str, object]) -> None:
        authority = payload["authority"]
        assert isinstance(authority, dict)
        authority["scientific_claim_established"] = True

    _tamper_and_rehash(bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(OriginLandmarkBridgeError, match="authority flags must remain false"):
        _ = bridge.bridge_sha256


def test_rehashed_bridge_clock_tamper_is_rejected() -> None:
    bridge = _found_bridge()

    def mutate(payload: dict[str, object]) -> None:
        rows = payload["rows"]
        assert isinstance(rows, list)
        issue = datetime.fromisoformat(rows[0]["issue_at"].replace("Z", "+00:00"))
        rows[0]["issue_at"] = _time_text(issue + timedelta(seconds=1))

    _tamper_and_rehash(bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(OriginLandmarkBridgeError, match="not t0 plus"):
        _ = bridge.bridge_sha256


def test_rehashed_bridge_noncanonical_utc_tamper_is_rejected() -> None:
    bridge = _found_bridge()

    def mutate(payload: dict[str, object]) -> None:
        rows = payload["rows"]
        assert isinstance(rows, list)
        rows[0]["t0_at"] = rows[0]["t0_at"].replace("Z", "+00:00")

    _tamper_and_rehash(bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(OriginLandmarkBridgeError, match="canonical UTC timestamp"):
        _ = bridge.bridge_sha256


def test_rehashed_bridge_count_tamper_is_rejected() -> None:
    bridge = _found_bridge()

    def mutate(payload: dict[str, object]) -> None:
        payload["per_version_receipt_count"] = 2

    _tamper_and_rehash(bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(OriginLandmarkBridgeError, match="accounting identity"):
        _ = bridge.bridge_sha256


def test_rehashed_bridge_hash_tamper_is_rejected() -> None:
    bridge = _found_bridge()

    def mutate(payload: dict[str, object]) -> None:
        rows = payload["rows"]
        assert isinstance(rows, list)
        rows[0]["tau0_sha256"] = _sha("foreign-tau0")

    _tamper_and_rehash(bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(OriginLandmarkBridgeError, match="tau0 binding drifted"):
        _ = bridge.bridge_sha256
