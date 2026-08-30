from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone

import pytest

from cascade_pinn.evaluation.fh1_event_ascertainment import (
    REQUIRED_CRITERIA,
    CriterionAssessment,
    CriterionAssessmentInput,
    CriterionReason,
    CriterionState,
    EventAscertainmentError,
    EventCensusSpec,
    EventClassificationReceipt,
    EventClassifierPolicy,
    EventIntrinsicEvidenceKind,
    EventScreeningDecision,
    EventSourceIndex,
    EventSourceRegistration,
    FH1SourceScreenedRosterBridge,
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
    canonical_frozen_location_evidence_bytes,
    issue_event_classification_receipt,
    register_event_source,
    validate_fh1_source_screened_roster_bridge,
)
from cascade_pinn.evaluation.fh1_landmark_risk_set import (
    ScreenedEvent,
    ScreenedEventManifest,
    build_screened_event_manifest,
)

CENSUS_START = datetime(2026, 8, 1, tzinfo=UTC)
CENSUS_END = datetime(2026, 8, 15, tzinfo=UTC)
EVIDENCE_CUTOFF = datetime(2026, 8, 20, tzinfo=UTC)
EVENT_AT = datetime(2026, 8, 10, 8, 0, tzinfo=UTC)
CITY_ID = "city-a"
MAP_SHA = hashlib.sha256(b"network-map-v1").hexdigest()
ASSIGNMENT_POLICY_SHA = hashlib.sha256(b"cluster-policy-v1").hexdigest()


def _sha(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def _canonical(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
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


def _refresh_screening_row_and_manifest(bridge_payload: dict[str, object], row_index: int) -> None:
    rows = bridge_payload["rows"]
    assert isinstance(rows, list)
    row = rows[row_index]
    assert isinstance(row, dict)
    envelope = dict(row)
    envelope.pop("screening_record_sha256")
    row["screening_record_sha256"] = _sha(_canonical(envelope))
    manifest = build_screened_event_manifest(
        tuple(
            ScreenedEvent(
                event_id=value["logical_event_id"],
                parent_event_cluster_id=value["parent_event_cluster_id"],
                screening_record_sha256=value["screening_record_sha256"],
            )
            for value in rows
        )
    )
    bridge_payload["screened_event_manifest_sha256"] = manifest.manifest_sha256


def _source(source_id: str = "source-a") -> EventSourceRegistration:
    return register_event_source(
        source_id=source_id,
        registry_id="public-registry",
        registry_record_sha256=_sha(f"registry-{source_id}"),
        source_metadata_sha256=_sha(f"metadata-{source_id}"),
        source_snapshot_manifest_sha256=_sha(f"snapshot-{source_id}"),
        observed_at=EVIDENCE_CUTOFF,
    )


def _version_input(
    logical_event_id: str,
    *,
    source_id: str = "source-a",
    revision_sequence: int = 0,
    source_event_version_id: str | None = None,
    raw: bytes | None = None,
    event_at: datetime | None = None,
    received_at: datetime | None = None,
    available_at: datetime | None = None,
) -> SourceEventVersionInput:
    event_time = event_at or EVENT_AT
    received = received_at or event_time + timedelta(minutes=revision_sequence + 1)
    available = available_at or event_time + timedelta(minutes=revision_sequence + 2)
    raw_bytes = raw or f"sensitive-source-record:{logical_event_id}:r{revision_sequence}".encode()
    version = SourceEventVersion(
        source_id=source_id,
        source_event_version_id=(
            source_event_version_id or f"version-{logical_event_id}-{revision_sequence}"
        ),
        logical_event_id=logical_event_id,
        revision_sequence=revision_sequence,
        event_record_sha256=_sha(raw_bytes),
        event_at=event_time,
        received_at=received,
        available_at=available,
    )
    return SourceEventVersionInput(version, raw_bytes)


@dataclass(frozen=True)
class _Chain:
    source: EventSourceRegistration
    census: EventCensusSpec
    index: EventSourceIndex
    policy: EventClassifierPolicy


def _chain(version_inputs: tuple[SourceEventVersionInput, ...]) -> _Chain:
    source = _source()
    logical_count = len({item.version.logical_event_id for item in version_inputs})
    census = build_event_census_spec(
        source,
        census_id="census-a",
        census_protocol_sha256=_sha("census-protocol"),
        census_start_at_inclusive=CENSUS_START,
        census_end_at_exclusive=CENSUS_END,
        evidence_cutoff_at=EVIDENCE_CUTOFF,
        expected_logical_event_count=logical_count,
        expected_source_version_count=len(version_inputs),
        expected_source_page_count=1,
        raw_source_query_receipt_bytes=b"private-query-receipt",
        raw_page_coverage_manifest_bytes=b"private-page-coverage",
    )
    index = build_event_source_index(source, census, version_inputs)
    policy = build_event_classifier_policy(
        source,
        census,
        index,
        policy_id="classifier-policy-a",
        policy_source_sha256=_sha("classifier-policy-source"),
    )
    return _Chain(source, census, index, policy)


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


def _location_envelope(
    version: SourceEventVersion,
    *,
    city_id: str = CITY_ID,
    map_sha: str = MAP_SHA,
    location_id: str = "road-link-17",
    unit: FrozenLocationUnitKind = FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
) -> bytes:
    return _canonical(
        {
            "available_at": _time_text(version.available_at),
            "city_id": city_id,
            "evidence_kind": EventIntrinsicEvidenceKind.EVENT_LOCATION.value,
            "frozen_location_reference_id": location_id,
            "location_unit_kind": unit.value,
            "network_or_map_version_sha256": map_sha,
            "selected_source_event_version_sha256": version.entry_sha256,
        }
    )


def _criterion_input(
    criterion_id: str,
    state: CriterionState,
    version: SourceEventVersion,
    *,
    raw: bytes | None = None,
) -> CriterionAssessmentInput:
    if state is CriterionState.UNKNOWN and raw is None:
        return CriterionAssessmentInput(
            CriterionAssessment(
                criterion_id,
                CriterionState.UNKNOWN,
                CriterionReason.INTRINSIC_EVIDENCE_MISSING,
            )
        )
    evidence = raw or f"intrinsic:{criterion_id}:{state.value}".encode()
    reason = {
        CriterionState.PRESENT: CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION,
        CriterionState.ABSENT: CriterionReason.INTRINSIC_EVIDENCE_REFUTES_CRITERION,
        CriterionState.UNKNOWN: CriterionReason.INTRINSIC_EVIDENCE_INSUFFICIENT,
    }[state]
    return CriterionAssessmentInput(
        CriterionAssessment(
            criterion_id,
            state,
            reason,
            _EVIDENCE_KIND[criterion_id],
            version.entry_sha256,
            _sha(evidence),
        ),
        evidence,
    )


def _criterion_roster(
    version: SourceEventVersion,
    *,
    decision: EventScreeningDecision,
    absent_criterion: str = "PRIMARY_EVENT_CLASS_ALLOWED",
    city_id: str = CITY_ID,
    map_sha: str = MAP_SHA,
    location_id: str = "road-link-17",
    unit: FrozenLocationUnitKind = FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
) -> tuple[CriterionAssessmentInput, ...]:
    if decision is EventScreeningDecision.ELIGIBLE:
        location_raw = _location_envelope(
            version,
            city_id=city_id,
            map_sha=map_sha,
            location_id=location_id,
            unit=unit,
        )
        return tuple(
            _criterion_input(
                criterion,
                CriterionState.PRESENT,
                version,
                raw=location_raw if criterion in _SPATIAL else None,
            )
            for criterion in REQUIRED_CRITERIA
        )
    if decision is EventScreeningDecision.INELIGIBLE:
        return tuple(
            _criterion_input(
                criterion,
                CriterionState.ABSENT if criterion == absent_criterion else CriterionState.UNKNOWN,
                version,
            )
            for criterion in REQUIRED_CRITERIA
        )
    return tuple(
        _criterion_input(criterion, CriterionState.UNKNOWN, version)
        for criterion in REQUIRED_CRITERIA
    )


def _receipt(
    chain: _Chain,
    logical_event_id: str,
    decision: EventScreeningDecision,
    *,
    city_id: str = CITY_ID,
    map_sha: str = MAP_SHA,
    absent_criterion: str = "PRIMARY_EVENT_CLASS_ALLOWED",
    location_id: str = "road-link-17",
    unit: FrozenLocationUnitKind = FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
) -> EventClassificationReceipt:
    version = next(
        value
        for value in reversed(chain.index.versions)
        if value.logical_event_id == logical_event_id
    )
    eligible = decision is EventScreeningDecision.ELIGIBLE
    return issue_event_classification_receipt(
        chain.source,
        chain.census,
        chain.index,
        chain.policy,
        logical_event_id=logical_event_id,
        city_id=city_id,
        network_or_map_version_sha256=map_sha,
        criterion_inputs=_criterion_roster(
            version,
            decision=decision,
            absent_criterion=absent_criterion,
            city_id=city_id,
            map_sha=map_sha,
            location_id=location_id,
            unit=unit,
        ),
        frozen_location_reference_id=location_id if eligible else None,
        location_unit_kind=unit if eligible else None,
    )


def _assignment(
    chain: _Chain,
    logical_event_id: str,
    *,
    parent_cluster_id: str | None = None,
    city_id: str = CITY_ID,
    map_sha: str = MAP_SHA,
    location_id: str | None = None,
    unit: FrozenLocationUnitKind | None = None,
    basis_reference_id: str | None = None,
) -> ParentEventClusterAssignment:
    version = next(
        value
        for value in reversed(chain.index.versions)
        if value.logical_event_id == logical_event_id
    )
    basis = ParentClusterBasis(
        ParentClusterBasisKind.SAME_OPERATIONAL_EPISODE,
        basis_reference_id or f"basis-{logical_event_id}",
        version.entry_sha256,
    )
    return assign_parent_event_cluster(
        chain.source,
        chain.census,
        chain.index,
        logical_event_id=logical_event_id,
        city_id=city_id,
        network_or_map_version_sha256=map_sha,
        frozen_location_reference_id=location_id,
        location_unit_kind=unit,
        parent_event_cluster_id=parent_cluster_id or f"cluster-{logical_event_id}",
        assignment_policy_sha256=ASSIGNMENT_POLICY_SHA,
        cluster_basis=basis,
    )


@dataclass(frozen=True)
class _Complete:
    chain: _Chain
    receipts: tuple[EventClassificationReceipt, ...]
    assignments: tuple[ParentEventClusterAssignment, ...]
    bridge: FH1SourceScreenedRosterBridge


def _complete_three_state_bridge() -> _Complete:
    chain = _chain(
        tuple(_version_input(event_id) for event_id in ("event-e", "event-i", "event-u"))
    )
    receipts = (
        _receipt(chain, "event-e", EventScreeningDecision.ELIGIBLE),
        _receipt(chain, "event-i", EventScreeningDecision.INELIGIBLE),
        _receipt(chain, "event-u", EventScreeningDecision.UNKNOWN),
    )
    assignments = (
        _assignment(
            chain,
            "event-e",
            location_id="road-link-17",
            unit=FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
        ),
        _assignment(chain, "event-i"),
        _assignment(chain, "event-u"),
    )
    bridge = build_fh1_source_screened_roster_bridge(
        chain.source,
        chain.census,
        chain.index,
        chain.policy,
        receipts,
        assignments,
    )
    return _Complete(chain, receipts, assignments, bridge)


def test_three_decisions_exactly_cover_index_and_replay_native_screened_manifest() -> None:
    complete = _complete_three_state_bridge()
    bridge_payload = _payload(complete.bridge)
    assert bridge_payload["decision_counts"] == {
        "ELIGIBLE": 1,
        "INELIGIBLE": 1,
        "UNKNOWN": 1,
    }
    assert [row["logical_event_id"] for row in bridge_payload["rows"]] == [
        "event-e",
        "event-i",
        "event-u",
    ]
    manifest = complete.bridge.screened_event_manifest
    assert type(manifest) is ScreenedEventManifest
    assert manifest.event_count == 3
    assert {event.event_id for event in manifest.events} == set(
        complete.chain.index.logical_event_ids
    )
    assert manifest.manifest_sha256 == complete.bridge.screened_event_manifest_sha256
    assert validate_fh1_source_screened_roster_bridge(
        complete.bridge,
        source=complete.chain.source,
        census=complete.chain.census,
        index=complete.chain.index,
        policy=complete.chain.policy,
        receipts=complete.receipts,
        assignments=complete.assignments,
    )


def test_source_bytes_are_rehashed_but_never_serialized() -> None:
    raw = b"secret raw event record: plate-like-sensitive-value"
    version_input = _version_input("event-1", raw=raw)
    chain = _chain((version_input,))
    index_raw = chain.index.canonical_json_bytes()
    census_raw = chain.census.canonical_json_bytes()
    assert raw not in index_raw
    assert b"raw_record_bytes" not in index_raw
    assert b"private-query-receipt" not in census_raw
    assert b"private-page-coverage" not in census_raw
    assert _sha(raw).encode() in index_raw

    forged = SourceEventVersionInput(
        replace(version_input.version, event_record_sha256=_sha("caller-forged")),
        raw,
    )
    source = _source()
    census = build_event_census_spec(
        source,
        census_id="census-a",
        census_protocol_sha256=_sha("protocol"),
        census_start_at_inclusive=CENSUS_START,
        census_end_at_exclusive=CENSUS_END,
        evidence_cutoff_at=EVIDENCE_CUTOFF,
        expected_logical_event_count=1,
        expected_source_version_count=1,
        expected_source_page_count=1,
        raw_source_query_receipt_bytes=b"query",
        raw_page_coverage_manifest_bytes=b"pages",
    )
    with pytest.raises(EventAscertainmentError, match="exact raw record bytes"):
        build_event_source_index(source, census, (forged,))


def test_criterion_evidence_bytes_are_rehashed_but_never_serialized() -> None:
    chain = _chain((_version_input("event-1"),))
    receipt = _receipt(chain, "event-1", EventScreeningDecision.ELIGIBLE)
    raw = receipt.canonical_json_bytes()
    assert b"intrinsic:ABRUPT:PRESENT" not in raw
    assert b"raw_evidence_extract_bytes" not in raw
    assert _sha(b"intrinsic:ABRUPT:PRESENT").encode() in raw

    version = chain.index.versions[0]
    assessment = CriterionAssessment(
        "ABRUPT",
        CriterionState.PRESENT,
        CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION,
        EventIntrinsicEvidenceKind.EVENT_ONSET_TIME,
        version.entry_sha256,
        _sha("caller-forged-extract"),
    )
    with pytest.raises(EventAscertainmentError, match="does not match exact bytes"):
        CriterionAssessmentInput(assessment, b"actual-extract")


def test_permutation_is_deterministic_at_index_and_bridge() -> None:
    inputs = tuple(_version_input(event_id) for event_id in ("event-z", "event-a", "event-m"))
    left = _chain(inputs)
    right = _chain(tuple(reversed(inputs)))
    assert left.index.canonical_json_bytes() == right.index.canonical_json_bytes()
    assert left.index.index_sha256 == right.index.index_sha256

    decisions = {
        "event-a": EventScreeningDecision.ELIGIBLE,
        "event-m": EventScreeningDecision.UNKNOWN,
        "event-z": EventScreeningDecision.INELIGIBLE,
    }
    receipts = tuple(_receipt(left, event_id, decisions[event_id]) for event_id in decisions)
    assignments = tuple(
        _assignment(
            left,
            event_id,
            location_id="road-link-17"
            if decisions[event_id] is EventScreeningDecision.ELIGIBLE
            else None,
            unit=(
                FrozenLocationUnitKind.DIRECTED_ROAD_LINK
                if decisions[event_id] is EventScreeningDecision.ELIGIBLE
                else None
            ),
        )
        for event_id in decisions
    )
    first = build_fh1_source_screened_roster_bridge(
        left.source, left.census, left.index, left.policy, receipts, assignments
    )
    second = build_fh1_source_screened_roster_bridge(
        left.source,
        left.census,
        left.index,
        left.policy,
        tuple(reversed(receipts)),
        tuple(reversed(assignments)),
    )
    assert first.canonical_json_bytes() == second.canonical_json_bytes()
    assert first.bridge_sha256 == second.bridge_sha256


@pytest.mark.parametrize("state", list(CriterionState) + list(EventScreeningDecision))
def test_scientific_states_have_no_implicit_truth_value(state: object) -> None:
    with pytest.raises(TypeError, match="no implicit truth value"):
        bool(state)


@pytest.mark.parametrize("absent_criterion", REQUIRED_CRITERIA)
def test_any_absent_required_criterion_is_ineligible(absent_criterion: str) -> None:
    chain = _chain((_version_input("event-1"),))
    receipt = _receipt(
        chain,
        "event-1",
        EventScreeningDecision.INELIGIBLE,
        absent_criterion=absent_criterion,
    )
    assert receipt.decision is EventScreeningDecision.INELIGIBLE


@pytest.mark.parametrize(
    "event_description",
    ["planned-construction", "demand-surge", "pure-signal-failure"],
)
def test_non_primary_event_classes_are_ineligible(event_description: str) -> None:
    chain = _chain((_version_input("event-1", raw=event_description.encode()),))
    receipt = _receipt(
        chain,
        "event-1",
        EventScreeningDecision.INELIGIBLE,
        absent_criterion=(
            "UNPLANNED"
            if event_description == "planned-construction"
            else "PRIMARY_EVENT_CLASS_ALLOWED"
        ),
    )
    assert receipt.decision is EventScreeningDecision.INELIGIBLE


def test_crash_without_capacity_loss_remains_unknown() -> None:
    chain = _chain((_version_input("event-crash", raw=b"unplanned crash report"),))
    version = chain.index.versions[0]
    states = {
        "ABRUPT": CriterionState.PRESENT,
        "PRIMARY_EVENT_CLASS_ALLOWED": CriterionState.PRESENT,
        "ROAD_SUPPLY_LOSS": CriterionState.UNKNOWN,
        "UNPLANNED": CriterionState.PRESENT,
    }
    inputs = tuple(
        _criterion_input(criterion, states.get(criterion, CriterionState.UNKNOWN), version)
        for criterion in REQUIRED_CRITERIA
    )
    receipt = issue_event_classification_receipt(
        chain.source,
        chain.census,
        chain.index,
        chain.policy,
        logical_event_id="event-crash",
        city_id=CITY_ID,
        network_or_map_version_sha256=MAP_SHA,
        criterion_inputs=inputs,
    )
    assert receipt.decision is EventScreeningDecision.UNKNOWN


def test_parser_or_technical_failure_cannot_be_encoded_as_unknown() -> None:
    with pytest.raises(TypeError, match="CriterionState"):
        CriterionAssessment(
            "ROAD_SUPPLY_LOSS",
            "PARSER_FAILURE",  # type: ignore[arg-type]
            CriterionReason.INTRINSIC_EVIDENCE_MISSING,
        )


@pytest.mark.parametrize(
    "bad_kind",
    ["ENDPOINT", "SPILLBACK", "MODEL_OUTPUT", "PINN_OUTPUT", "FUTURE_QUEUE", "POST_CUTOFF"],
)
def test_future_outcome_and_model_evidence_kinds_are_unrepresentable(bad_kind: str) -> None:
    with pytest.raises(EventAscertainmentError, match="forbidden"):
        CriterionAssessment(
            "ROAD_SUPPLY_LOSS",
            CriterionState.PRESENT,
            CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION,
            bad_kind,  # type: ignore[arg-type]
            _sha("version"),
            _sha("extract"),
        )


def test_unknown_unlisted_evidence_kind_fails_closed() -> None:
    with pytest.raises(TypeError, match="allowlisted"):
        CriterionAssessment(
            "ROAD_SUPPLY_LOSS",
            CriterionState.PRESENT,
            CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION,
            "SPEED",  # type: ignore[arg-type]
            _sha("version"),
            _sha("extract"),
        )


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        (CriterionState.PRESENT, CriterionReason.INTRINSIC_EVIDENCE_REFUTES_CRITERION),
        (CriterionState.ABSENT, CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION),
        (CriterionState.UNKNOWN, CriterionReason.INTRINSIC_EVIDENCE_SATISFIES_CRITERION),
    ],
)
def test_criterion_reasons_are_state_compatible(
    state: CriterionState, reason: CriterionReason
) -> None:
    with pytest.raises(EventAscertainmentError, match="reason is incompatible"):
        CriterionAssessment("ROAD_SUPPLY_LOSS", state, reason)


def test_evidence_free_unknown_must_mean_missing() -> None:
    with pytest.raises(EventAscertainmentError, match="evidence-free UNKNOWN"):
        CriterionAssessment(
            "ROAD_SUPPLY_LOSS",
            CriterionState.UNKNOWN,
            CriterionReason.INTRINSIC_EVIDENCE_INSUFFICIENT,
        )


def test_evidence_bound_unknown_cannot_claim_missing() -> None:
    with pytest.raises(EventAscertainmentError, match="evidence-bound UNKNOWN"):
        CriterionAssessment(
            "ROAD_SUPPLY_LOSS",
            CriterionState.UNKNOWN,
            CriterionReason.INTRINSIC_EVIDENCE_MISSING,
            EventIntrinsicEvidenceKind.SUPPLY_LOSS,
            _sha("version"),
            _sha("extract"),
        )


def test_public_location_envelope_matches_the_committed_canonical_bytes() -> None:
    chain = _chain((_version_input("event-1"),))
    expected = _location_envelope(chain.index.versions[0])
    actual = canonical_frozen_location_evidence_bytes(
        chain.index,
        logical_event_id="event-1",
        city_id=CITY_ID,
        frozen_location_reference_id="road-link-17",
        location_unit_kind=FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
        network_or_map_version_sha256=MAP_SHA,
    )
    assert actual == expected


def test_location_envelope_is_bound_to_city_map_location_unit_and_latest_version() -> None:
    chain = _chain((_version_input("event-1"),))
    version = chain.index.versions[0]
    correct = _location_envelope(version)
    for changed in (
        _location_envelope(version, city_id="city-b"),
        _location_envelope(version, map_sha=_sha("map-v2")),
        _location_envelope(version, location_id="road-link-18"),
        _location_envelope(version, unit=FrozenLocationUnitKind.SIGNAL_MOVEMENT),
    ):
        assert changed != correct


def test_spatial_evidence_must_equal_canonical_location_envelope() -> None:
    chain = _chain((_version_input("event-1"),))
    version = chain.index.versions[0]
    correct = _location_envelope(version)
    inputs = tuple(
        _criterion_input(
            criterion,
            CriterionState.PRESENT,
            version,
            raw=(correct + b"tampered" if criterion in _SPATIAL else None),
        )
        for criterion in REQUIRED_CRITERIA
    )
    with pytest.raises(EventAscertainmentError, match="canonical frozen-location envelope"):
        issue_event_classification_receipt(
            chain.source,
            chain.census,
            chain.index,
            chain.policy,
            logical_event_id="event-1",
            city_id=CITY_ID,
            network_or_map_version_sha256=MAP_SHA,
            criterion_inputs=inputs,
            frozen_location_reference_id="road-link-17",
            location_unit_kind=FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
        )


@pytest.mark.parametrize(
    "decision",
    [EventScreeningDecision.INELIGIBLE, EventScreeningDecision.UNKNOWN],
)
def test_noneligible_receipt_cannot_attach_unsubstantiated_location(
    decision: EventScreeningDecision,
) -> None:
    chain = _chain((_version_input("event-1"),))
    version = chain.index.versions[0]
    with pytest.raises(EventAscertainmentError, match="three PRESENT"):
        issue_event_classification_receipt(
            chain.source,
            chain.census,
            chain.index,
            chain.policy,
            logical_event_id="event-1",
            city_id=CITY_ID,
            network_or_map_version_sha256=MAP_SHA,
            criterion_inputs=_criterion_roster(version, decision=decision),
            frozen_location_reference_id="road-link-17",
            location_unit_kind=FrozenLocationUnitKind.DIRECTED_ROAD_LINK,
        )


def test_present_spatial_criterion_without_frozen_location_fails_closed() -> None:
    chain = _chain((_version_input("event-1"),))
    version = chain.index.versions[0]
    inputs = tuple(
        _criterion_input(
            criterion,
            CriterionState.PRESENT if criterion == "LOCALIZED" else CriterionState.UNKNOWN,
            version,
        )
        for criterion in REQUIRED_CRITERIA
    )
    with pytest.raises(EventAscertainmentError, match="PRESENT spatial criterion"):
        issue_event_classification_receipt(
            chain.source,
            chain.census,
            chain.index,
            chain.policy,
            logical_event_id="event-1",
            city_id=CITY_ID,
            network_or_map_version_sha256=MAP_SHA,
            criterion_inputs=inputs,
        )


def test_criterion_evidence_must_use_latest_available_revision() -> None:
    revisions = (
        _version_input("event-1", revision_sequence=0),
        _version_input("event-1", revision_sequence=1),
    )
    chain = _chain(revisions)
    stale = chain.index.versions[0]
    inputs = tuple(
        _criterion_input(
            criterion,
            CriterionState.PRESENT if criterion == "ABRUPT" else CriterionState.UNKNOWN,
            stale,
        )
        for criterion in REQUIRED_CRITERIA
    )
    with pytest.raises(EventAscertainmentError, match="selected latest-available revision"):
        issue_event_classification_receipt(
            chain.source,
            chain.census,
            chain.index,
            chain.policy,
            logical_event_id="event-1",
            city_id=CITY_ID,
            network_or_map_version_sha256=MAP_SHA,
            criterion_inputs=inputs,
        )


def test_revisions_of_one_logical_event_cannot_split_into_multiple_screened_events() -> None:
    chain = _chain(
        (
            _version_input("event-1", revision_sequence=0),
            _version_input("event-1", revision_sequence=1),
        )
    )
    receipt = _receipt(chain, "event-1", EventScreeningDecision.UNKNOWN)
    assignment = _assignment(chain, "event-1")
    bridge = build_fh1_source_screened_roster_bridge(
        chain.source,
        chain.census,
        chain.index,
        chain.policy,
        (receipt,),
        (assignment,),
    )
    assert chain.index.logical_event_count == 1
    assert bridge.screened_event_manifest.event_count == 1
    assert bridge.screened_event_manifest.events[0].event_id == "event-1"


def test_duplicate_source_version_id_fails() -> None:
    inputs = (
        _version_input("event-a", source_event_version_id="shared-version"),
        _version_input("event-b", source_event_version_id="shared-version"),
    )
    with pytest.raises(EventAscertainmentError, match="duplicate source-event version id"):
        _chain(inputs)


def test_duplicate_raw_record_digest_fails() -> None:
    inputs = (
        _version_input("event-a", raw=b"same exact raw record"),
        _version_input("event-b", raw=b"same exact raw record"),
    )
    with pytest.raises(EventAscertainmentError, match="duplicate raw event-record digest"):
        _chain(inputs)


def test_duplicate_or_gapped_revision_sequence_fails() -> None:
    duplicate = (
        _version_input(
            "event-1",
            revision_sequence=0,
            source_event_version_id="v0a",
            raw=b"revision-zero-a",
        ),
        _version_input(
            "event-1",
            revision_sequence=0,
            source_event_version_id="v0b",
            raw=b"revision-zero-b",
        ),
    )
    with pytest.raises(EventAscertainmentError, match="contiguous revisions"):
        _chain(duplicate)
    gap = (
        _version_input("event-1", revision_sequence=0),
        _version_input("event-1", revision_sequence=2),
    )
    with pytest.raises(EventAscertainmentError, match="contiguous revisions"):
        _chain(gap)


def test_event_at_is_immutable_across_revisions() -> None:
    inputs = (
        _version_input("event-1", revision_sequence=0),
        _version_input(
            "event-1",
            revision_sequence=1,
            event_at=EVENT_AT + timedelta(seconds=1),
        ),
    )
    with pytest.raises(EventAscertainmentError, match="event_at must remain immutable"):
        _chain(inputs)


@pytest.mark.parametrize("clock", ["received", "available"])
def test_revision_clocks_are_strictly_increasing(clock: str) -> None:
    first = _version_input("event-1", revision_sequence=0)
    if clock == "received":
        second = _version_input(
            "event-1",
            revision_sequence=1,
            received_at=first.version.received_at,
        )
    else:
        second = _version_input(
            "event-1",
            revision_sequence=1,
            available_at=first.version.available_at,
        )
    with pytest.raises(EventAscertainmentError, match=f"strictly increasing {clock}_at"):
        _chain((first, second))


def test_post_cutoff_revision_is_not_silently_ignored() -> None:
    inputs = (
        _version_input("event-1", revision_sequence=0),
        _version_input(
            "event-1",
            revision_sequence=1,
            received_at=EVIDENCE_CUTOFF,
            available_at=EVIDENCE_CUTOFF + timedelta(microseconds=1),
        ),
    )
    with pytest.raises(EventAscertainmentError, match="post-cutoff"):
        _chain(inputs)


def test_declared_source_census_counts_must_close_exactly() -> None:
    source = _source()
    census = build_event_census_spec(
        source,
        census_id="census-a",
        census_protocol_sha256=_sha("protocol"),
        census_start_at_inclusive=CENSUS_START,
        census_end_at_exclusive=CENSUS_END,
        evidence_cutoff_at=EVIDENCE_CUTOFF,
        expected_logical_event_count=2,
        expected_source_version_count=2,
        expected_source_page_count=1,
        raw_source_query_receipt_bytes=b"query",
        raw_page_coverage_manifest_bytes=b"pages",
    )
    with pytest.raises(EventAscertainmentError, match="declared source census"):
        build_event_source_index(source, census, (_version_input("event-1"),))


def test_source_and_census_bindings_cannot_be_mixed() -> None:
    chain = _chain((_version_input("event-1"),))
    foreign = _source("source-b")
    foreign_input = _version_input("event-1", source_id="source-b")
    with pytest.raises(EventAscertainmentError, match="census source-registration binding"):
        build_event_source_index(foreign, chain.census, (foreign_input,))
    with pytest.raises(EventAscertainmentError, match="census source.*binding"):
        build_event_classifier_policy(
            foreign,
            chain.census,
            chain.index,
            policy_id="foreign-policy",
            policy_source_sha256=_sha("foreign-policy"),
        )


def test_classifier_policy_cannot_be_reused_with_a_foreign_index() -> None:
    local = _chain((_version_input("event-local"),))
    foreign = _chain((_version_input("event-foreign"),))
    version = local.index.versions[0]
    with pytest.raises(EventAscertainmentError, match="policy .* binding drifted"):
        issue_event_classification_receipt(
            local.source,
            local.census,
            local.index,
            foreign.policy,
            logical_event_id="event-local",
            city_id=CITY_ID,
            network_or_map_version_sha256=MAP_SHA,
            criterion_inputs=_criterion_roster(version, decision=EventScreeningDecision.UNKNOWN),
        )


@pytest.mark.parametrize("mode", ["missing", "duplicate", "extra"])
def test_bridge_receipts_must_exactly_cover_every_indexed_event(mode: str) -> None:
    complete = _complete_three_state_bridge()
    if mode == "missing":
        receipts = complete.receipts[:-1]
    elif mode == "duplicate":
        receipts = (complete.receipts[0], complete.receipts[0], complete.receipts[1])
    else:
        receipts = complete.receipts + (complete.receipts[0],)
    with pytest.raises(EventAscertainmentError, match="exactly cover|duplicate"):
        build_fh1_source_screened_roster_bridge(
            complete.chain.source,
            complete.chain.census,
            complete.chain.index,
            complete.chain.policy,
            receipts,
            complete.assignments,
        )


@pytest.mark.parametrize("mode", ["missing", "duplicate", "extra"])
def test_bridge_assignments_must_exactly_cover_every_indexed_event(mode: str) -> None:
    complete = _complete_three_state_bridge()
    if mode == "missing":
        assignments = complete.assignments[:-1]
    elif mode == "duplicate":
        assignments = (
            complete.assignments[0],
            complete.assignments[0],
            complete.assignments[1],
        )
    else:
        assignments = complete.assignments + (complete.assignments[0],)
    with pytest.raises(EventAscertainmentError, match="exactly cover|duplicate"):
        build_fh1_source_screened_roster_bridge(
            complete.chain.source,
            complete.chain.census,
            complete.chain.index,
            complete.chain.policy,
            complete.receipts,
            assignments,
        )


def test_classification_and_cluster_identity_disagreement_fails() -> None:
    chain = _chain((_version_input("event-1"),))
    receipt = _receipt(chain, "event-1", EventScreeningDecision.UNKNOWN, city_id="city-a")
    assignment = _assignment(chain, "event-1", city_id="city-b")
    with pytest.raises(EventAscertainmentError, match="identity bindings disagree"):
        build_fh1_source_screened_roster_bridge(
            chain.source,
            chain.census,
            chain.index,
            chain.policy,
            (receipt,),
            (assignment,),
        )


def test_parent_cluster_cannot_span_cities() -> None:
    chain = _chain((_version_input("event-a"), _version_input("event-b")))
    receipts = (
        _receipt(chain, "event-a", EventScreeningDecision.UNKNOWN, city_id="city-a"),
        _receipt(chain, "event-b", EventScreeningDecision.UNKNOWN, city_id="city-b"),
    )
    assignments = (
        _assignment(
            chain,
            "event-a",
            parent_cluster_id="shared-cluster",
            city_id="city-a",
            basis_reference_id="same-episode",
        ),
        _assignment(
            chain,
            "event-b",
            parent_cluster_id="shared-cluster",
            city_id="city-b",
            basis_reference_id="same-episode",
        ),
    )
    with pytest.raises(EventAscertainmentError, match="cannot span frozen cities"):
        build_fh1_source_screened_roster_bridge(
            chain.source,
            chain.census,
            chain.index,
            chain.policy,
            receipts,
            assignments,
        )


def test_parent_cluster_cannot_span_network_map_versions() -> None:
    map_b = _sha("network-map-v2")
    chain = _chain((_version_input("event-a"), _version_input("event-b")))
    receipts = (
        _receipt(chain, "event-a", EventScreeningDecision.UNKNOWN, map_sha=MAP_SHA),
        _receipt(chain, "event-b", EventScreeningDecision.UNKNOWN, map_sha=map_b),
    )
    assignments = (
        _assignment(
            chain,
            "event-a",
            parent_cluster_id="shared-cluster",
            map_sha=MAP_SHA,
            basis_reference_id="same-episode",
        ),
        _assignment(
            chain,
            "event-b",
            parent_cluster_id="shared-cluster",
            map_sha=map_b,
            basis_reference_id="same-episode",
        ),
    )
    with pytest.raises(EventAscertainmentError, match="cannot span network/map versions"):
        build_fh1_source_screened_roster_bridge(
            chain.source,
            chain.census,
            chain.index,
            chain.policy,
            receipts,
            assignments,
        )


def test_one_cluster_basis_reference_cannot_be_split_across_clusters() -> None:
    chain = _chain((_version_input("event-a"), _version_input("event-b")))
    receipts = tuple(
        _receipt(chain, event_id, EventScreeningDecision.UNKNOWN)
        for event_id in ("event-a", "event-b")
    )
    assignments = (
        _assignment(
            chain,
            "event-a",
            parent_cluster_id="cluster-a",
            basis_reference_id="same-episode",
        ),
        _assignment(
            chain,
            "event-b",
            parent_cluster_id="cluster-b",
            basis_reference_id="same-episode",
        ),
    )
    with pytest.raises(EventAscertainmentError, match="cannot be split"):
        build_fh1_source_screened_roster_bridge(
            chain.source,
            chain.census,
            chain.index,
            chain.policy,
            receipts,
            assignments,
        )


def test_cluster_assignment_is_structurally_independent_of_classification() -> None:
    chain = _chain((_version_input("event-1"),))
    before = _assignment(chain, "event-1")
    unknown = _receipt(chain, "event-1", EventScreeningDecision.UNKNOWN)
    ineligible = _receipt(chain, "event-1", EventScreeningDecision.INELIGIBLE)
    after = _assignment(chain, "event-1")
    assert before.assignment_sha256 == after.assignment_sha256
    assignment_payload = _payload(before)
    assert "decision" not in assignment_payload
    assert "classification_receipt_sha256" not in assignment_payload
    assert "policy_sha256" not in assignment_payload
    assert unknown.receipt_sha256 != ineligible.receipt_sha256


def test_screening_record_digest_binds_complete_envelope() -> None:
    complete = _complete_three_state_bridge()
    for row in _payload(complete.bridge)["rows"]:
        envelope = dict(row)
        digest = envelope.pop("screening_record_sha256")
        assert digest == _sha(_canonical(envelope))


def test_all_artifacts_remain_non_authorizing() -> None:
    complete = _complete_three_state_bridge()
    artifacts = (
        complete.chain.source,
        complete.chain.census,
        complete.chain.index,
        complete.chain.policy,
        *complete.receipts,
        *complete.assignments,
        complete.bridge,
    )
    for artifact in artifacts:
        assert artifact.authority_flags
        assert all(value is False for value in artifact.authority_flags.values())
        assert "RESEARCH_AND_CONFIRMATORY_USE_NOT_AUTHORIZED" in artifact.reason_codes
        assert "SOURCE_CENSUS_COMPLETENESS_NOT_INDEPENDENTLY_VERIFIED" in artifact.reason_codes


def test_registry_registration_never_authorizes_import_or_research() -> None:
    source = _source()
    assert source.authority_flags["event_source_import_authorized"] is False
    assert source.authority_flags["research_use_authorized"] is False
    assert "PUBLIC_REGISTRY_METADATA_IS_NOT_IMPORT_AUTHORIZATION" in source.reason_codes


def test_issue_time_origin_is_not_silently_inferred_from_source_event_at() -> None:
    complete = _complete_three_state_bridge()
    raw = complete.bridge.canonical_json_bytes()
    assert b'"t0"' not in raw
    assert b'"source_event_at_for_census_only"' in raw
    assert "ISSUE_TIME_ORIGIN_NOT_BOUND" in complete.bridge.reason_codes


@pytest.mark.parametrize(
    "artifact_type",
    [
        EventSourceRegistration,
        EventCensusSpec,
        EventSourceIndex,
        EventClassifierPolicy,
        EventClassificationReceipt,
        ParentEventClusterAssignment,
        FH1SourceScreenedRosterBridge,
    ],
)
def test_artifacts_are_factory_only(artifact_type: type) -> None:
    with pytest.raises(TypeError, match="factory-issued only"):
        artifact_type()


def test_artifacts_are_immutable() -> None:
    source = _source()
    with pytest.raises(AttributeError, match="immutable"):
        source.source_id = "changed"  # type: ignore[misc]


def test_rehashed_authority_tamper_is_rejected() -> None:
    source = _source()

    def mutate(payload: dict[str, object]) -> None:
        authority = payload["authority"]
        assert isinstance(authority, dict)
        authority["research_use_authorized"] = True

    _tamper_and_rehash(source, digest_slot="_registration_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="authority flags must remain false"):
        _ = source.source_id


def test_rehashed_receipt_location_tamper_is_rejected() -> None:
    chain = _chain((_version_input("event-1"),))
    receipt = _receipt(chain, "event-1", EventScreeningDecision.ELIGIBLE)

    def mutate(payload: dict[str, object]) -> None:
        payload["frozen_location_reference_id"] = "road-link-99"

    _tamper_and_rehash(receipt, digest_slot="_receipt_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="canonical frozen-location envelope"):
        _ = receipt.decision


def test_rehashed_receipt_decision_tamper_is_rejected() -> None:
    chain = _chain((_version_input("event-1"),))
    receipt = _receipt(chain, "event-1", EventScreeningDecision.UNKNOWN)

    def mutate(payload: dict[str, object]) -> None:
        payload["decision"] = "INELIGIBLE"

    _tamper_and_rehash(receipt, digest_slot="_receipt_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="exact rule"):
        _ = receipt.decision


def test_rehashed_nonspatial_receipt_evidence_cannot_cite_stale_revision() -> None:
    chain = _chain((_version_input("event-1"),))
    receipt = _receipt(chain, "event-1", EventScreeningDecision.ELIGIBLE)

    def mutate(payload: dict[str, object]) -> None:
        criteria = payload["criteria"]
        assert isinstance(criteria, list)
        abrupt = next(row for row in criteria if row["criterion_id"] == "ABRUPT")
        abrupt["source_event_version_sha256"] = _sha("stale-source-revision")

    _tamper_and_rehash(receipt, digest_slot="_receipt_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="selected latest revision"):
        _ = receipt.decision


def test_rehashed_receipt_aggregate_evidence_cap_is_replayed() -> None:
    chain = _chain((_version_input("event-1"),))
    receipt = _receipt(chain, "event-1", EventScreeningDecision.ELIGIBLE)

    def mutate(payload: dict[str, object]) -> None:
        criteria = payload["criteria"]
        assert isinstance(criteria, list)
        for row in criteria:
            row["evidence_extract_byte_count"] = 64 * 1024 * 1024

    _tamper_and_rehash(receipt, digest_slot="_receipt_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="aggregate classification evidence"):
        _ = receipt.decision


def test_rehashed_bridge_row_tamper_is_rejected() -> None:
    complete = _complete_three_state_bridge()

    def mutate(payload: dict[str, object]) -> None:
        rows = payload["rows"]
        assert isinstance(rows, list)
        rows[0]["classification_decision"] = "UNKNOWN"

    _tamper_and_rehash(complete.bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="screening-record digest"):
        _ = complete.bridge.bridge_sha256


def test_rehashed_post_cutoff_cluster_basis_tamper_is_rejected() -> None:
    chain = _chain((_version_input("event-1"),))
    version = chain.index.versions[0]
    basis = ParentClusterBasis(
        ParentClusterBasisKind.OVERLAPPING_EVENT_INTERVAL_AND_SHARED_DIRECTED_CORRIDOR,
        "overlap-basis-1",
        version.entry_sha256,
        shared_directed_corridor_reference_id="directed-corridor-1",
        overlap_interval_start_at=EVENT_AT,
        overlap_interval_end_at=EVENT_AT + timedelta(hours=1),
    )
    assignment = assign_parent_event_cluster(
        chain.source,
        chain.census,
        chain.index,
        logical_event_id="event-1",
        city_id=CITY_ID,
        network_or_map_version_sha256=MAP_SHA,
        parent_event_cluster_id="cluster-1",
        assignment_policy_sha256=ASSIGNMENT_POLICY_SHA,
        cluster_basis=basis,
    )

    def mutate(payload: dict[str, object]) -> None:
        cluster_basis = payload["cluster_basis"]
        assert isinstance(cluster_basis, dict)
        cluster_basis["overlap_interval_end_at"] = _time_text(
            EVIDENCE_CUTOFF + timedelta(microseconds=1)
        )
        payload["cluster_basis_sha256"] = _sha(_canonical(cluster_basis))

    _tamper_and_rehash(assignment, digest_slot="_assignment_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="post-cutoff clustering basis"):
        _ = assignment.assignment_sha256


def test_rehashed_assignment_source_event_after_cutoff_is_rejected() -> None:
    chain = _chain((_version_input("event-1"),))
    assignment = _assignment(chain, "event-1")

    def mutate(payload: dict[str, object]) -> None:
        payload["source_event_at_for_census_only"] = _time_text(
            EVIDENCE_CUTOFF + timedelta(microseconds=1)
        )

    _tamper_and_rehash(assignment, digest_slot="_assignment_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="event_at follows evidence cutoff"):
        _ = assignment.assignment_sha256


def test_rehashed_per_row_assignment_policy_drift_is_rejected() -> None:
    complete = _complete_three_state_bridge()

    def mutate(payload: dict[str, object]) -> None:
        rows = payload["rows"]
        assert isinstance(rows, list)
        rows[0]["assignment_policy_sha256"] = _sha("different-assignment-policy")
        _refresh_screening_row_and_manifest(payload, 0)

    _tamper_and_rehash(complete.bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(
        EventAscertainmentError, match="bridge binding drifted|one assignment policy"
    ):
        _ = complete.bridge.bridge_sha256


def test_rehashed_per_row_source_binding_drift_is_rejected() -> None:
    complete = _complete_three_state_bridge()

    def mutate(payload: dict[str, object]) -> None:
        rows = payload["rows"]
        assert isinstance(rows, list)
        rows[0]["source_registration_sha256"] = _sha("foreign-source-registration")
        _refresh_screening_row_and_manifest(payload, 0)

    _tamper_and_rehash(complete.bridge, digest_slot="_bridge_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="bridge binding drifted"):
        _ = complete.bridge.bridge_sha256


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("expected_source_page_count", 2),
        ("census_start_at_inclusive", _time_text(CENSUS_START - timedelta(days=1))),
        ("source_query_receipt_sha256", _sha("different-query-receipt")),
    ],
)
def test_rehashed_index_cannot_drift_from_bound_census(field: str, replacement: object) -> None:
    chain = _chain((_version_input("event-1"),))

    def mutate(payload: dict[str, object]) -> None:
        payload[field] = replacement

    _tamper_and_rehash(chain.index, digest_slot="_index_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="source/census/index chain binding"):
        build_event_classifier_policy(
            chain.source,
            chain.census,
            chain.index,
            policy_id="replacement-policy",
            policy_source_sha256=_sha("replacement-policy-source"),
        )


def test_rehashed_policy_cutoff_cannot_seed_final_bridge() -> None:
    complete = _complete_three_state_bridge()

    def mutate(payload: dict[str, object]) -> None:
        payload["evidence_cutoff_at"] = _time_text(EVIDENCE_CUTOFF - timedelta(days=1))

    _tamper_and_rehash(complete.chain.policy, digest_slot="_policy_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="policy.*binding drifted"):
        build_fh1_source_screened_roster_bridge(
            complete.chain.source,
            complete.chain.census,
            complete.chain.index,
            complete.chain.policy,
            complete.receipts,
            complete.assignments,
        )


def test_rehashed_census_logical_count_cannot_exceed_version_count() -> None:
    chain = _chain((_version_input("event-1"),))

    def mutate(payload: dict[str, object]) -> None:
        payload["expected_logical_event_count"] = 2

    _tamper_and_rehash(chain.census, digest_slot="_census_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="logical-event count cannot exceed"):
        _ = chain.census.evidence_cutoff_at


def test_rehashed_selected_revision_boolean_is_not_an_integer() -> None:
    chain = _chain((_version_input("event-1"),))

    def mutate(payload: dict[str, object]) -> None:
        selected = payload["selected_versions"]
        assert isinstance(selected, list)
        selected[0]["selected_revision_sequence"] = False

    _tamper_and_rehash(chain.index, digest_slot="_index_sha256", mutate=mutate)
    with pytest.raises(TypeError, match="selected revision sequence must be an exact integer"):
        _ = chain.index.logical_event_ids


def test_noncanonical_json_is_rejected_even_when_outer_digest_is_recomputed() -> None:
    source = _source()
    raw = source.canonical_json_bytes().rstrip(b"\n") + b" \n"
    object.__setattr__(source, "_canonical_bytes", raw)
    object.__setattr__(source, "_registration_sha256", _sha(raw))
    with pytest.raises(EventAscertainmentError, match="not canonical JSON"):
        _ = source.registration_sha256


def test_canonical_utc_is_required_at_construction_and_replay() -> None:
    offset = timezone(timedelta(hours=8))
    with pytest.raises(EventAscertainmentError, match="timezone-aware UTC"):
        register_event_source(
            source_id="source-a",
            registry_id="registry-a",
            registry_record_sha256=_sha("registry"),
            source_metadata_sha256=_sha("metadata"),
            source_snapshot_manifest_sha256=_sha("snapshot"),
            observed_at=EVIDENCE_CUTOFF.astimezone(offset),
        )

    source = _source()

    def mutate(payload: dict[str, object]) -> None:
        payload["observed_at"] = "2026-08-20T00:00:00+00:00"

    _tamper_and_rehash(source, digest_slot="_registration_sha256", mutate=mutate)
    with pytest.raises(EventAscertainmentError, match="canonical UTC timestamp"):
        _ = source.registration_sha256


def test_empty_raw_inputs_and_zero_census_counts_fail_before_artifact_creation() -> None:
    version = _version_input("event-1").version
    with pytest.raises(EventAscertainmentError, match="empty or exceeds"):
        SourceEventVersionInput(version, b"")
    source = _source()
    with pytest.raises(EventAscertainmentError, match="counts must be positive"):
        build_event_census_spec(
            source,
            census_id="census-a",
            census_protocol_sha256=_sha("protocol"),
            census_start_at_inclusive=CENSUS_START,
            census_end_at_exclusive=CENSUS_END,
            evidence_cutoff_at=EVIDENCE_CUTOFF,
            expected_logical_event_count=0,
            expected_source_version_count=0,
            expected_source_page_count=0,
            raw_source_query_receipt_bytes=b"query",
            raw_page_coverage_manifest_bytes=b"pages",
        )
