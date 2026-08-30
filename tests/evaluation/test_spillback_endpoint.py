from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from cascade_pinn.evaluation.spillback_endpoint import (
    MAX_EVIDENCE_FAMILIES,
    MAX_GRAPH_VERTICES,
    CandidateEndpointPolicy,
    EndpointState,
    EvidenceFamily,
    MovementVertex,
    SealedEventOrigin,
    SpillbackEndpointAssessment,
    SpillbackEndpointError,
    TimeInterval,
    UpstreamInfluenceArc,
    VertexFamilyEvidence,
    build_endpoint_parameters,
    build_evidence_family_registry,
    build_movement_spillback_graph,
    build_spillback_evidence,
    evaluate_spillback_endpoint,
    issue_event_origin,
    validate_spillback_assessment,
)

ISSUE = datetime(2026, 8, 30, 1, 0, tzinfo=UTC)
FAMILIES = (
    EvidenceFamily("family-spatial", "chain-camera", "SPATIAL", "1" * 64),
    EvidenceFamily("family-loop", "chain-loop", "LOOP_SENSOR", "2" * 64),
)


def _minutes(value: float) -> timedelta:
    return timedelta(minutes=value)


def _interval(start: timedelta, end: timedelta) -> TimeInterval:
    return TimeInterval(ISSUE + start, ISSUE + end)


def _graph(
    vertex_boundaries: tuple[tuple[str, str], ...],
    arcs: tuple[tuple[str, str], ...],
):
    return build_movement_spillback_graph(
        tuple(
            MovementVertex(vertex_id, "MOVEMENT", f"movement-{vertex_id}", boundary)
            for vertex_id, boundary in vertex_boundaries
        ),
        tuple(UpstreamInfluenceArc(downstream, upstream) for downstream, upstream in arcs),
    )


def _context(
    vertex_boundaries: tuple[tuple[str, str], ...],
    arcs: tuple[tuple[str, str], ...],
    *,
    origins: tuple[str, ...] = ("a",),
    k: int = 2,
    duration: timedelta = timedelta(minutes=5),
    horizon: timedelta = timedelta(minutes=20),
    max_search_states: int = 10_000,
    families: tuple[EvidenceFamily, ...] = FAMILIES,
):
    graph = _graph(vertex_boundaries, arcs)
    origin = issue_event_origin(
        graph,
        event_id="event-001",
        location_id="location-001",
        origin_vertex_ids=origins,
        evidence_cutoff_at=ISSUE - timedelta(minutes=4),
        received_at=ISSUE - timedelta(minutes=3),
        available_at=ISSUE - timedelta(minutes=2),
        issue_at=ISSUE,
    )
    registry = build_evidence_family_registry(families)
    parameters = build_endpoint_parameters(
        k=k,
        minimum_duration=duration,
        horizon=horizon,
        policy=CandidateEndpointPolicy("candidate-policy-001"),
        max_search_states=max_search_states,
    )
    return graph, origin, registry, parameters


def _records(
    vertex_ids: tuple[str, ...],
    blocks: dict[str, tuple[TimeInterval, ...]],
    *,
    families: tuple[EvidenceFamily, ...] = FAMILIES,
    coverage: tuple[TimeInterval, ...] | None = None,
) -> tuple[VertexFamilyEvidence, ...]:
    if coverage is None:
        coverage = (_interval(timedelta(minutes=-1), timedelta(minutes=21)),)
    return tuple(
        VertexFamilyEvidence(
            vertex_id=vertex_id,
            family_id=family.family_id,
            acquisition_chain_id=family.acquisition_chain_id,
            kind=family.kind,
            source_sha256=family.source_sha256,
            coverage_intervals=coverage,
            blocking_intervals=blocks.get(vertex_id, ()),
        )
        for vertex_id in vertex_ids
        for family in families
    )


def _assess(context, records: tuple[VertexFamilyEvidence, ...]):
    graph, origin, registry, parameters = context
    evidence = build_spillback_evidence(graph, origin, registry, parameters, records)
    assessment = evaluate_spillback_endpoint(
        graph,
        origin,
        registry,
        parameters,
        evidence,
    )
    return assessment, evidence


def test_cycle_is_allowed_and_path_is_vertex_simple() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b"), ("c", "boundary-c")),
        (("a", "b"), ("b", "c"), ("c", "a")),
        k=3,
    )
    blocks = {
        "a": (_interval(_minutes(0), _minutes(5)),),
        "b": (_interval(_minutes(6), _minutes(11)),),
        "c": (_interval(_minutes(12), _minutes(17)),),
    }
    assessment, _ = _assess(context, _records(("a", "b", "c"), blocks))
    assert assessment.state is EndpointState.YES
    assert assessment.qualifying_path is not None
    assert assessment.qualifying_path.vertex_ids == ("a", "b", "c")
    assert assessment.qualifying_path.physical_boundary_ids == (
        "boundary-a",
        "boundary-b",
        "boundary-c",
    )


def test_merge_diverge_path_uses_one_explicit_continuous_branch() -> None:
    context = _context(
        (
            ("a", "boundary-a"),
            ("b", "boundary-b"),
            ("c", "boundary-c"),
            ("d", "boundary-d"),
        ),
        (("a", "b"), ("a", "c"), ("b", "d"), ("c", "d")),
        k=3,
    )
    blocks = {
        "a": (_interval(_minutes(0), _minutes(5)),),
        "c": (_interval(_minutes(6), _minutes(11)),),
        "d": (_interval(_minutes(12), _minutes(17)),),
    }
    assessment, _ = _assess(context, _records(("a", "b", "c", "d"), blocks))
    assert assessment.state is EndpointState.YES
    assert assessment.qualifying_path is not None
    assert assessment.qualifying_path.vertex_ids == ("a", "c", "d")


def test_diverge_branches_cannot_be_spliced_into_one_path() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b"), ("c", "boundary-c")),
        (("a", "b"), ("a", "c")),
        k=3,
    )
    blocks = {
        "a": (_interval(_minutes(0), _minutes(5)),),
        "b": (_interval(_minutes(6), _minutes(11)),),
        "c": (_interval(_minutes(12), _minutes(17)),),
    }
    assessment, _ = _assess(context, _records(("a", "b", "c"), blocks))
    assert assessment.state is EndpointState.NO
    assert assessment.qualifying_path is None


def test_shared_physical_boundary_is_not_a_quotient_node_or_repeat_count() -> None:
    context = _context(
        (("a", "shared-boundary"), ("b", "shared-boundary"), ("c", "boundary-c")),
        (("a", "b"), ("b", "c")),
        k=2,
    )
    blocks = {
        "a": (_interval(_minutes(0), _minutes(5)),),
        "b": (_interval(_minutes(6), _minutes(11)),),
        "c": (_interval(_minutes(12), _minutes(17)),),
    }
    assessment, _ = _assess(context, _records(("a", "b", "c"), blocks))
    assert assessment.state is EndpointState.NO

    disconnected = _context(
        (("a", "shared-boundary"), ("b", "shared-boundary")),
        (),
        k=2,
    )
    disconnected_assessment, _ = _assess(
        disconnected,
        _records(
            ("a", "b"),
            {
                "a": (_interval(_minutes(0), _minutes(5)),),
                "b": (_interval(_minutes(6), _minutes(11)),),
            },
        ),
    )
    assert disconnected_assessment.state is EndpointState.NO


def test_arc_direction_is_not_reversed() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
        origins=("b",),
    )
    blocks = {
        "b": (_interval(_minutes(0), _minutes(5)),),
        "a": (_interval(_minutes(6), _minutes(11)),),
    }
    assessment, _ = _assess(context, _records(("a", "b"), blocks))
    assert assessment.state is EndpointState.NO


def test_equal_first_passage_times_do_not_qualify() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    same = (_interval(_minutes(1), _minutes(6)),)
    assessment, _ = _assess(context, _records(("a", "b"), {"a": same, "b": same}))
    assert assessment.state is EndpointState.NO


def test_later_interval_cannot_be_cherry_picked_over_vertex_first_passage() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    assessment, _ = _assess(
        context,
        _records(
            ("a", "b"),
            {
                "a": (_interval(_minutes(0), _minutes(5)),),
                "b": (
                    _interval(_minutes(0), _minutes(5)),
                    _interval(_minutes(7), _minutes(12)),
                ),
            },
        ),
    )
    assert assessment.state is EndpointState.NO


def test_exact_duration_and_closed_window_edges_qualify() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    assessment, _ = _assess(
        context,
        _records(
            ("a", "b"),
            {
                "a": (_interval(_minutes(0), _minutes(5)),),
                "b": (_interval(_minutes(15), _minutes(20)),),
            },
        ),
    )
    assert assessment.state is EndpointState.YES
    assert assessment.search_exhaustive is False


def test_touching_interval_segments_are_one_continuous_obstruction() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    segmented, segmented_evidence = _assess(
        context,
        _records(
            ("a", "b"),
            {
                "a": (
                    _interval(_minutes(0), _minutes(3)),
                    _interval(_minutes(3), _minutes(6)),
                ),
                "b": (
                    _interval(_minutes(7), _minutes(10)),
                    _interval(_minutes(10), _minutes(13)),
                ),
            },
        ),
    )
    continuous, continuous_evidence = _assess(
        context,
        _records(
            ("a", "b"),
            {
                "a": (_interval(_minutes(0), _minutes(6)),),
                "b": (_interval(_minutes(7), _minutes(13)),),
            },
        ),
    )
    assert segmented.state is EndpointState.YES
    assert continuous.state is EndpointState.YES
    assert segmented_evidence.evidence_sha256 == continuous_evidence.evidence_sha256
    assert segmented.assessment_sha256 == continuous.assessment_sha256


@pytest.mark.parametrize(
    "bad_blocks",
    (
        {
            "a": (
                TimeInterval(
                    ISSUE,
                    ISSUE + timedelta(minutes=5) - timedelta(microseconds=1),
                ),
            ),
            "b": (_interval(_minutes(15), _minutes(20)),),
        },
        {
            "a": (_interval(_minutes(0), _minutes(5)),),
            "b": (
                TimeInterval(
                    ISSUE + timedelta(minutes=15),
                    ISSUE + timedelta(minutes=20, microseconds=1),
                ),
            ),
        },
        {
            "a": (
                TimeInterval(
                    ISSUE - timedelta(microseconds=1),
                    ISSUE + timedelta(minutes=5),
                ),
            ),
            "b": (_interval(_minutes(15), _minutes(20)),),
        },
    ),
)
def test_short_or_not_fully_window_contained_interval_does_not_qualify(
    bad_blocks: dict[str, tuple[TimeInterval, ...]],
) -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    coverage = (
        TimeInterval(
            ISSUE - timedelta(minutes=1),
            ISSUE + timedelta(minutes=21),
        ),
    )
    assessment, _ = _assess(
        context,
        _records(("a", "b"), bad_blocks, coverage=coverage),
    )
    assert assessment.state is EndpointState.NO


def test_two_family_ids_on_one_acquisition_chain_are_not_independent() -> None:
    clones = (
        EvidenceFamily("family-spatial-clone", "same-chain", "SPATIAL", "3" * 64),
        EvidenceFamily("family-loop-clone", "same-chain", "LOOP_SENSOR", "4" * 64),
    )
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
        families=clones,
    )
    blocks = {
        "a": (_interval(_minutes(0), _minutes(5)),),
        "b": (_interval(_minutes(6), _minutes(11)),),
    }
    assessment, _ = _assess(
        context,
        _records(("a", "b"), blocks, families=clones),
    )
    assert assessment.state is EndpointState.UNKNOWN


def test_one_source_digest_cannot_impersonate_two_acquisition_chains() -> None:
    same_source = "8" * 64
    with pytest.raises(SpillbackEndpointError, match="one source digest"):
        build_evidence_family_registry(
            (
                EvidenceFamily("family-a", "chain-a", "SPATIAL", same_source),
                EvidenceFamily("family-b", "chain-b", "LOOP_SENSOR", same_source),
            )
        )


@pytest.mark.parametrize(
    "kind",
    ("MODEL_DERIVED", "PINN", "MECHANISM_SCORE", "AMPLIFICATION", "VIABILITY"),
)
def test_model_and_mechanism_derived_evidence_kinds_are_rejected(kind: str) -> None:
    with pytest.raises(SpillbackEndpointError, match="derived"):
        EvidenceFamily("family-bad", "chain-bad", kind, "5" * 64)


def test_only_exact_spatial_kind_satisfies_spatial_requirement() -> None:
    nonspatial = (
        EvidenceFamily("family-not-spatial", "chain-a", "NOT_SPATIAL", "6" * 64),
        EvidenceFamily("family-loop-2", "chain-b", "LOOP_SENSOR", "7" * 64),
    )
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
        families=nonspatial,
    )
    blocks = {
        "a": (_interval(_minutes(0), _minutes(5)),),
        "b": (_interval(_minutes(6), _minutes(11)),),
    }
    assessment, _ = _assess(
        context,
        _records(("a", "b"), blocks, families=nonspatial),
    )
    assert assessment.state is EndpointState.UNKNOWN


def test_incomplete_reachable_domain_is_unknown() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    assessment, _ = _assess(context, _records(("a",), {}))
    assert assessment.state is EndpointState.UNKNOWN
    assert "INCOMPLETE_OR_CONFLICTING_REACHABLE_DOMAIN_EVIDENCE" in assessment.reason_codes


def test_full_conflict_free_reachable_domain_can_establish_no() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b"), ("c", "boundary-c")),
        (("a", "b"), ("b", "c")),
        k=3,
    )
    assessment, _ = _assess(context, _records(("a", "b", "c"), {}))
    assert assessment.state is EndpointState.NO
    assert assessment.search_exhaustive is True
    assert assessment.qualifying_path is None


def test_conflicting_family_evidence_prevents_no() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    records = list(_records(("a", "b"), {}))
    records[0] = replace(
        records[0],
        blocking_intervals=(_interval(_minutes(1), _minutes(6)),),
    )
    assessment, _ = _assess(context, tuple(records))
    assert assessment.state is EndpointState.UNKNOWN


def test_yes_cannot_ignore_a_third_contemporaneous_conflicting_family() -> None:
    families = (
        *FAMILIES,
        EvidenceFamily("family-floating", "chain-floating", "FLOATING_CAR", "9" * 64),
    )
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
        families=families,
    )
    blocks = {
        "a": (_interval(_minutes(1), _minutes(6)),),
        "b": (_interval(_minutes(7), _minutes(12)),),
    }
    records = list(_records(("a", "b"), blocks, families=families))
    records = [
        replace(record, blocking_intervals=()) if record.family_id == "family-floating" else record
        for record in records
    ]
    assessment, _ = _assess(context, tuple(records))
    assert assessment.state is EndpointState.UNKNOWN


def test_first_passage_requires_continuous_coverage_from_issue_time() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    late_coverage = (_interval(_minutes(10), _minutes(20)),)
    assessment, _ = _assess(
        context,
        _records(
            ("a", "b"),
            {
                "a": (_interval(_minutes(10), _minutes(15)),),
                "b": (_interval(_minutes(15), _minutes(20)),),
            },
            coverage=late_coverage,
        ),
    )
    assert assessment.state is EndpointState.UNKNOWN


def test_first_passage_is_aggregated_at_the_physical_boundary() -> None:
    context = _context(
        (
            ("a", "boundary-a"),
            ("b-early", "boundary-b"),
            ("b-late", "boundary-b"),
        ),
        (("a", "b-early"), ("a", "b-late")),
    )
    assessment, _ = _assess(
        context,
        _records(
            ("a", "b-early", "b-late"),
            {
                "a": (_interval(_minutes(5), _minutes(10)),),
                "b-early": (_interval(_minutes(0), _minutes(5)),),
                "b-late": (_interval(_minutes(6), _minutes(11)),),
            },
        ),
    )
    assert assessment.state is EndpointState.NO


def test_boundary_first_passage_is_unknown_when_a_sibling_movement_is_uncovered() -> None:
    context = _context(
        (
            ("a", "boundary-a"),
            ("b-observed", "boundary-b"),
            ("b-uncovered", "boundary-b"),
        ),
        (("a", "b-observed"), ("a", "b-uncovered")),
    )
    assessment, _ = _assess(
        context,
        _records(
            ("a", "b-observed"),
            {
                "a": (_interval(_minutes(0), _minutes(5)),),
                "b-observed": (_interval(_minutes(6), _minutes(11)),),
            },
        ),
    )
    assert assessment.state is EndpointState.UNKNOWN


def test_bounded_search_exhaustion_is_unknown_even_when_path_exists() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
        max_search_states=1,
    )
    blocks = {
        "a": (_interval(_minutes(0), _minutes(5)),),
        "b": (_interval(_minutes(6), _minutes(11)),),
    }
    assessment, _ = _assess(context, _records(("a", "b"), blocks))
    assert assessment.state is EndpointState.UNKNOWN
    assert assessment.search_exhaustive is False
    assert "PATH_SEARCH_CAP_EXHAUSTED" in assessment.reason_codes


def test_event_origin_is_graph_bound_and_paths_must_start_there() -> None:
    first = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    other_graph = _graph(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("b", "a"),),
    )
    _, origin, registry, parameters = first
    with pytest.raises(SpillbackEndpointError, match="different graph"):
        build_spillback_evidence(other_graph, origin, registry, parameters, ())

    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b"), ("c", "boundary-c")),
        (("a", "b"),),
        origins=("c",),
    )
    blocks = {
        "a": (_interval(_minutes(0), _minutes(5)),),
        "b": (_interval(_minutes(6), _minutes(11)),),
    }
    assessment, _ = _assess(context, _records(("a", "b", "c"), blocks))
    assert assessment.state is EndpointState.NO


def test_origin_clocks_are_strict_aware_and_ordered() -> None:
    graph = _graph((("a", "boundary-a"),), ())
    with pytest.raises(SpillbackEndpointError, match="timezone-aware"):
        issue_event_origin(
            graph,
            event_id="event",
            location_id="location",
            origin_vertex_ids=("a",),
            evidence_cutoff_at=datetime(2026, 1, 1),
            received_at=ISSUE,
            available_at=ISSUE,
            issue_at=ISSUE,
        )
    with pytest.raises(SpillbackEndpointError, match="clocks"):
        issue_event_origin(
            graph,
            event_id="event",
            location_id="location",
            origin_vertex_ids=("a",),
            evidence_cutoff_at=ISSUE,
            received_at=ISSUE - timedelta(seconds=1),
            available_at=ISSUE,
            issue_at=ISSUE,
        )


def test_registry_identity_drift_and_unknown_references_are_rejected() -> None:
    context = _context((("a", "boundary-a"),), ())
    graph, origin, registry, parameters = context
    drift = VertexFamilyEvidence(
        "a",
        FAMILIES[0].family_id,
        "different-chain",
        FAMILIES[0].kind,
        FAMILIES[0].source_sha256,
        (_interval(_minutes(0), _minutes(20)),),
        (),
    )
    with pytest.raises(SpillbackEndpointError, match="identity drift"):
        build_spillback_evidence(graph, origin, registry, parameters, (drift,))
    unknown = replace(drift, vertex_id="unknown", acquisition_chain_id="chain-camera")
    with pytest.raises(SpillbackEndpointError, match="unknown graph vertex"):
        build_spillback_evidence(graph, origin, registry, parameters, (unknown,))


def test_strict_types_duplicates_intervals_and_mutable_containers_fail() -> None:
    vertex = MovementVertex("a", "MOVEMENT", "movement-a", "boundary-a")
    with pytest.raises(TypeError, match="immutable tuples"):
        build_movement_spillback_graph([vertex], ())  # type: ignore[arg-type]
    with pytest.raises(SpillbackEndpointError, match="duplicate graph vertex"):
        build_movement_spillback_graph((vertex, vertex), ())
    with pytest.raises(TypeError, match="exact integer"):
        build_endpoint_parameters(
            k=True,  # type: ignore[arg-type]
            minimum_duration=timedelta(minutes=5),
            horizon=timedelta(minutes=20),
            policy=CandidateEndpointPolicy("policy"),
            max_search_states=10,
        )
    first = _interval(_minutes(2), _minutes(4))
    second = _interval(_minutes(1), _minutes(3))
    with pytest.raises(SpillbackEndpointError, match="sorted and non-overlapping"):
        VertexFamilyEvidence(
            "a",
            FAMILIES[0].family_id,
            FAMILIES[0].acquisition_chain_id,
            FAMILIES[0].kind,
            FAMILIES[0].source_sha256,
            (first, second),
            (),
        )


def test_graph_registry_evidence_and_assessment_order_are_digest_deterministic() -> None:
    vertices = (
        MovementVertex("a", "MOVEMENT", "movement-a", "boundary-a"),
        MovementVertex("b", "MOVEMENT", "movement-b", "boundary-b"),
    )
    arcs = (UpstreamInfluenceArc("a", "b"),)
    graph_one = build_movement_spillback_graph(vertices, arcs)
    graph_two = build_movement_spillback_graph(tuple(reversed(vertices)), tuple(reversed(arcs)))
    assert graph_one.graph_sha256 == graph_two.graph_sha256
    assert graph_one.canonical_json_bytes() == graph_two.canonical_json_bytes()

    context_one = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    graph, origin, registry, parameters = context_one
    registry_reversed = build_evidence_family_registry(tuple(reversed(FAMILIES)))
    assert registry.registry_sha256 == registry_reversed.registry_sha256
    records = _records(
        ("a", "b"),
        {
            "a": (_interval(_minutes(0), _minutes(5)),),
            "b": (_interval(_minutes(6), _minutes(11)),),
        },
    )
    evidence_one = build_spillback_evidence(graph, origin, registry, parameters, records)
    evidence_two = build_spillback_evidence(
        graph,
        origin,
        registry_reversed,
        parameters,
        tuple(reversed(records)),
    )
    assert evidence_one.evidence_sha256 == evidence_two.evidence_sha256
    assessment_one = evaluate_spillback_endpoint(graph, origin, registry, parameters, evidence_one)
    assessment_two = evaluate_spillback_endpoint(
        graph, origin, registry_reversed, parameters, evidence_two
    )
    assert assessment_one.assessment_sha256 == assessment_two.assessment_sha256
    assert assessment_one.canonical_json_bytes() == assessment_two.canonical_json_bytes()
    assert hashlib.sha256(assessment_one.canonical_json_bytes()).hexdigest() == (
        assessment_one.assessment_sha256
    )


def test_factory_only_results_replace_forgery_and_consumer_revalidation() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    assessment, evidence = _assess(
        context,
        _records(
            ("a", "b"),
            {
                "a": (_interval(_minutes(0), _minutes(5)),),
                "b": (_interval(_minutes(6), _minutes(11)),),
            },
        ),
    )
    graph, origin, registry, parameters = context
    with pytest.raises(TypeError, match="factory-issued"):
        SealedEventOrigin()
    with pytest.raises(TypeError, match="factory-issued"):
        SpillbackEndpointAssessment()
    with pytest.raises(TypeError):
        replace(assessment)
    assert validate_spillback_assessment(
        assessment,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        evidence=evidence,
    )

    forged = object.__new__(SpillbackEndpointAssessment)
    for slot in SpillbackEndpointAssessment.__slots__:
        object.__setattr__(forged, slot, getattr(assessment, slot))
    object.__setattr__(forged, "_path", None)
    with pytest.raises(SpillbackEndpointError, match="path"):
        validate_spillback_assessment(
            forged,
            graph=graph,
            origin=origin,
            registry=registry,
            parameters=parameters,
            evidence=evidence,
        )


def test_all_authority_claim_flags_stay_false_with_persistent_reasons() -> None:
    context = _context(
        (("a", "boundary-a"), ("b", "boundary-b")),
        (("a", "b"),),
    )
    assessment, _ = _assess(context, _records(("a", "b"), {}))
    assert dict(assessment.authority_flags) == {
        "external_evidence_verified": False,
        "formal_endpoint_adjudication": False,
        "research_use_authorized": False,
        "scientific_claim_established": False,
    }
    assert assessment.external_evidence_verified is False
    assert assessment.formal_endpoint_adjudication is False
    assert assessment.research_use_authorized is False
    assert assessment.scientific_claim_established is False
    assert {
        "ACQUISITION_CHAIN_INDEPENDENCE_NOT_EXTERNALLY_VERIFIED",
        "EXTERNAL_EVIDENCE_PROVENANCE_NOT_VERIFIED",
        "POLICY_DRAFT_CANDIDATE_NOT_FROZEN",
    }.issubset(assessment.reason_codes)
    with pytest.raises(TypeError):
        assessment.authority_flags["scientific_claim_established"] = True  # type: ignore[index]


@pytest.mark.parametrize("state", tuple(EndpointState))
def test_endpoint_state_forbids_implicit_boolean_coercion(state: EndpointState) -> None:
    with pytest.raises(TypeError, match="explicit YES/NO/UNKNOWN"):
        bool(state)


def test_structural_caps_fail_closed() -> None:
    vertices = tuple(
        MovementVertex(
            f"v-{index}",
            "LINK",
            f"link-{index}",
            f"boundary-{index}",
        )
        for index in range(MAX_GRAPH_VERTICES + 1)
    )
    with pytest.raises(SpillbackEndpointError, match="bounded"):
        build_movement_spillback_graph(vertices, ())

    families = tuple(
        EvidenceFamily(
            f"family-{index}",
            f"chain-{index}",
            "SPATIAL" if index == 0 else "LOOP_SENSOR",
            f"{index:064x}",
        )
        for index in range(MAX_EVIDENCE_FAMILIES + 1)
    )
    with pytest.raises(SpillbackEndpointError, match="bounded"):
        build_evidence_family_registry(families)
