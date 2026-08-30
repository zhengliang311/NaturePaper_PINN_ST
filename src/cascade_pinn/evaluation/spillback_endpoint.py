"""Fail-closed, movement-level F-H1 spillback endpoint evaluator.

This module is deliberately narrower than an endpoint adjudication system.  It
derives a three-state follow-up endpoint from immutable, internally bound
records.  It does not construct the issue-time risk set, verify acquisition
provenance or independence, freeze the candidate policy, or authorize a
scientific claim.

Graph direction is part of the wire semantics: every explicit arc points from
a downstream obstructed traffic state to an immediately upstream discharge
traffic state.  Vertices remain movement/link traffic-state identities even
when several vertices map to the same physical boundary.  No boundary quotient
graph is ever constructed.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import re
from collections import defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final

GRAPH_SCHEMA_VERSION: Final = "FH1-MOVEMENT-UPSTREAM-GRAPH-v0.1"
ORIGIN_SCHEMA_VERSION: Final = "FH1-SEALED-EVENT-ORIGIN-v0.1"
REGISTRY_SCHEMA_VERSION: Final = "FH1-EVIDENCE-FAMILY-REGISTRY-v0.1"
PARAMETERS_SCHEMA_VERSION: Final = "FH1-ENDPOINT-PARAMETERS-v0.1"
EVIDENCE_SCHEMA_VERSION: Final = "FH1-VERTEX-INTERVAL-EVIDENCE-v0.1"
ASSESSMENT_SCHEMA_VERSION: Final = "FH1-SPILLBACK-ASSESSMENT-v0.1"

ARC_SEMANTICS: Final = "DOWNSTREAM_OBSTRUCTION_TO_IMMEDIATELY_UPSTREAM_DISCHARGE"
CANDIDATE_POLICY_STATUS: Final = "DRAFT_CANDIDATE_NOT_FROZEN"
SPATIAL_EVIDENCE_KIND: Final = "SPATIAL"

MAX_GRAPH_VERTICES: Final = 2_048
MAX_GRAPH_ARCS: Final = 8_192
MAX_ORIGIN_VERTICES: Final = 128
MAX_EVIDENCE_FAMILIES: Final = 256
MAX_EVIDENCE_RECORDS: Final = 16_384
MAX_INTERVALS_PER_SERIES: Final = 2_048
MAX_TOTAL_INTERVALS: Final = 131_072
MAX_FAMILY_COMBINATION_CHECKS: Final = 200_000
MAX_SEARCH_STATES: Final = 1_000_000
MAX_K: Final = 64
MAX_HORIZON: Final = timedelta(days=31)

_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_PROHIBITED_DERIVED_KIND_PARTS = (
    "AMPLIFICATION",
    "CANDIDATE",
    "CTM",
    "MECHANISM",
    "MODEL",
    "PINN",
    "PREDICT",
    "SIMULAT",
    "VIABILITY",
)
_PERSISTENT_REASON_CODES: Final = (
    "ACQUISITION_CHAIN_INDEPENDENCE_NOT_EXTERNALLY_VERIFIED",
    "EXTERNAL_EVIDENCE_PROVENANCE_NOT_VERIFIED",
    "POLICY_DRAFT_CANDIDATE_NOT_FROZEN",
)
_AUTHORITY_FLAGS: Final = MappingProxyType(
    {
        "external_evidence_verified": False,
        "formal_endpoint_adjudication": False,
        "research_use_authorized": False,
        "scientific_claim_established": False,
    }
)

_GRAPH_PROVENANCE = object()
_ORIGIN_PROVENANCE = object()
_REGISTRY_PROVENANCE = object()
_PARAMETERS_PROVENANCE = object()
_EVIDENCE_PROVENANCE = object()
_PATH_PROVENANCE = object()
_ASSESSMENT_PROVENANCE = object()


class SpillbackEndpointError(ValueError):
    """Raised when an F-H1 record or binding fails closed."""


class EndpointState(StrEnum):
    """Internally derived endpoint state; never an authorization state."""

    YES = "YES"
    NO = "NO"
    UNKNOWN = "UNKNOWN"

    def __bool__(self) -> bool:
        raise TypeError("EndpointState requires an explicit YES/NO/UNKNOWN comparison")


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SAFE_ID.fullmatch(value) is None:
        raise SpillbackEndpointError(
            f"{name} must use 1-128 conservative ASCII identifier characters"
        )
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str:
        raise TypeError(f"{name} must be an exact string")
    if _SHA256.fullmatch(value) is None:
        raise SpillbackEndpointError(f"{name} must be a lowercase SHA-256 hex digest")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise TypeError(f"{name} must be an exact Boolean")
    return value


def _exact_int(
    value: object,
    *,
    name: str,
    minimum: int,
    maximum: int,
) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must be an exact integer")
    if not minimum <= value <= maximum:
        raise SpillbackEndpointError(f"{name} must lie in [{minimum}, {maximum}]")
    return value


def _aware_utc(value: object, *, name: str) -> datetime:
    if type(value) is not datetime:
        raise TypeError(f"{name} must be an exact datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise SpillbackEndpointError(f"{name} must be timezone-aware")
    return value.astimezone(UTC)


def _time_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object, *, name: str) -> datetime:
    if type(value) is not str or not value.endswith("Z"):
        raise SpillbackEndpointError(f"{name} is not a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(f"{value[:-1]}+00:00")
    except ValueError as exc:
        raise SpillbackEndpointError(f"{name} is not a canonical UTC timestamp") from exc
    if _time_text(parsed) != value:
        raise SpillbackEndpointError(f"{name} is not a canonical UTC timestamp")
    return parsed


def _duration_microseconds(value: object, *, name: str) -> int:
    if type(value) is not timedelta:
        raise TypeError(f"{name} must be an exact timedelta")
    microseconds = value.days * 86_400_000_000 + value.seconds * 1_000_000 + value.microseconds
    if microseconds <= 0:
        raise SpillbackEndpointError(f"{name} must be strictly positive")
    return microseconds


def _timedelta_from_microseconds(value: object, *, name: str) -> timedelta:
    microseconds = _exact_int(
        value,
        name=name,
        minimum=1,
        maximum=int(MAX_HORIZON.total_seconds() * 1_000_000),
    )
    return timedelta(microseconds=microseconds)


def _canonical_bytes(payload: object) -> bytes:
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


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _exact_keys(payload: object, expected: set[str], *, name: str) -> dict[str, Any]:
    if type(payload) is not dict or set(payload) != expected:
        raise SpillbackEndpointError(f"{name} has an unexpected schema")
    return payload


def _strict_internal_payload(
    artifact: object,
    *,
    exact_type: type,
    provenance: object,
    digest_slot: str,
    name: str,
) -> dict[str, Any]:
    if type(artifact) is not exact_type:
        raise TypeError(f"{name} must have exact type {exact_type.__name__}")
    if getattr(artifact, "_provenance", None) is not provenance:
        raise SpillbackEndpointError(f"{name} was not factory-issued")
    raw = getattr(artifact, "_canonical_bytes", None)
    digest = getattr(artifact, digest_slot, None)
    if type(raw) is not bytes or type(digest) is not str:
        raise SpillbackEndpointError(f"{name} sealed fields are incomplete")
    if _sha256(raw) != digest:
        raise SpillbackEndpointError(f"{name} digest does not bind its canonical bytes")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SpillbackEndpointError(f"{name} canonical bytes are invalid") from exc
    if _canonical_bytes(payload) != raw:
        raise SpillbackEndpointError(f"{name} bytes are not canonical JSON")
    if type(payload) is not dict:
        raise SpillbackEndpointError(f"{name} payload must be an object")
    return payload


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


@dataclass(frozen=True, slots=True)
class MovementVertex:
    """One movement/link traffic-state identity and its physical boundary label."""

    vertex_id: str
    traffic_state_kind: str
    traffic_state_id: str
    physical_boundary_id: str

    def __post_init__(self) -> None:
        _identifier(self.vertex_id, name="vertex_id")
        kind = _identifier(self.traffic_state_kind, name="traffic_state_kind")
        if kind not in {"LINK", "MOVEMENT"}:
            raise SpillbackEndpointError("traffic_state_kind must be LINK or MOVEMENT")
        _identifier(self.traffic_state_id, name="traffic_state_id")
        _identifier(self.physical_boundary_id, name="physical_boundary_id")


@dataclass(frozen=True, slots=True)
class UpstreamInfluenceArc:
    """Explicit downstream-obstruction -> immediate-upstream-discharge arc."""

    downstream_obstruction_vertex_id: str
    immediately_upstream_discharge_vertex_id: str

    def __post_init__(self) -> None:
        downstream = _identifier(
            self.downstream_obstruction_vertex_id,
            name="downstream_obstruction_vertex_id",
        )
        upstream = _identifier(
            self.immediately_upstream_discharge_vertex_id,
            name="immediately_upstream_discharge_vertex_id",
        )
        if downstream == upstream:
            raise SpillbackEndpointError("self influence arcs are forbidden")


@dataclass(frozen=True, slots=True)
class TimeInterval:
    """Non-empty UTC interval, interpreted as half-open for conflict checks."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        start = _aware_utc(self.start, name="interval.start")
        end = _aware_utc(self.end, name="interval.end")
        if not start < end:
            raise SpillbackEndpointError("interval.start must precede interval.end")
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)


@dataclass(frozen=True, slots=True)
class EvidenceFamily:
    """Global identity for one raw acquisition family."""

    family_id: str
    acquisition_chain_id: str
    kind: str
    source_sha256: str

    def __post_init__(self) -> None:
        _identifier(self.family_id, name="family_id")
        _identifier(self.acquisition_chain_id, name="acquisition_chain_id")
        kind = _identifier(self.kind, name="evidence kind")
        upper_kind = kind.upper()
        if any(part in upper_kind for part in _PROHIBITED_DERIVED_KIND_PARTS):
            raise SpillbackEndpointError(
                "model/PINN/mechanism/amplification/viability-derived evidence is forbidden"
            )
        _sha256_hex(self.source_sha256, name="source_sha256")


def _validate_interval_series(
    intervals: object,
    *,
    name: str,
) -> tuple[TimeInterval, ...]:
    if type(intervals) is not tuple:
        raise TypeError(f"{name} must be an immutable tuple")
    if len(intervals) > MAX_INTERVALS_PER_SERIES:
        raise SpillbackEndpointError(f"{name} exceeds the interval cap")
    previous_end: datetime | None = None
    result: list[TimeInterval] = []
    for index, interval in enumerate(intervals):
        if type(interval) is not TimeInterval:
            raise TypeError(f"{name}[{index}] must be an exact TimeInterval")
        TimeInterval.__post_init__(interval)
        if previous_end is not None and interval.start < previous_end:
            raise SpillbackEndpointError(f"{name} must be sorted and non-overlapping")
        snapshot = TimeInterval(interval.start, interval.end)
        if result and snapshot.start == result[-1].end:
            result[-1] = TimeInterval(result[-1].start, snapshot.end)
        else:
            result.append(snapshot)
        previous_end = snapshot.end
    return tuple(result)


def _series_covers(
    intervals: Iterable[TimeInterval],
    start: datetime,
    end: datetime,
) -> bool:
    cursor = start
    for interval in intervals:
        if interval.end <= cursor:
            continue
        if interval.start > cursor:
            return False
        if interval.end > cursor:
            cursor = interval.end
        if cursor >= end:
            return True
    return cursor >= end


@dataclass(frozen=True, slots=True)
class VertexFamilyEvidence:
    """Coverage and positive blocking intervals for one vertex/family pair.

    Family identity is repeated deliberately and must equal the global registry;
    this makes registry drift detectable at the evidence boundary.
    """

    vertex_id: str
    family_id: str
    acquisition_chain_id: str
    kind: str
    source_sha256: str
    coverage_intervals: tuple[TimeInterval, ...]
    blocking_intervals: tuple[TimeInterval, ...]

    def __post_init__(self) -> None:
        _identifier(self.vertex_id, name="evidence.vertex_id")
        _identifier(self.family_id, name="evidence.family_id")
        _identifier(self.acquisition_chain_id, name="evidence.acquisition_chain_id")
        kind = _identifier(self.kind, name="evidence.kind")
        if any(part in kind.upper() for part in _PROHIBITED_DERIVED_KIND_PARTS):
            raise SpillbackEndpointError("derived endpoint evidence kinds are forbidden")
        _sha256_hex(self.source_sha256, name="evidence.source_sha256")
        coverage = _validate_interval_series(
            self.coverage_intervals,
            name="coverage_intervals",
        )
        blocking = _validate_interval_series(
            self.blocking_intervals,
            name="blocking_intervals",
        )
        for interval in blocking:
            if not _series_covers(coverage, interval.start, interval.end):
                raise SpillbackEndpointError(
                    "every blocking interval must be contained in that family's coverage"
                )
        object.__setattr__(self, "coverage_intervals", coverage)
        object.__setattr__(self, "blocking_intervals", blocking)


@dataclass(frozen=True, slots=True)
class CandidateEndpointPolicy:
    """Explicit, necessarily unfrozen F-H1 candidate policy."""

    policy_id: str
    status: str = CANDIDATE_POLICY_STATUS
    candidate: bool = True
    frozen: bool = False
    minimum_distinct_acquisition_chains: int = 2
    spatial_evidence_required: bool = True

    def __post_init__(self) -> None:
        _identifier(self.policy_id, name="policy_id")
        if type(self.status) is not str or self.status != CANDIDATE_POLICY_STATUS:
            raise SpillbackEndpointError("only the draft candidate, unfrozen policy is accepted")
        if _exact_bool(self.candidate, name="policy.candidate") is not True:
            raise SpillbackEndpointError("policy must remain candidate")
        if _exact_bool(self.frozen, name="policy.frozen") is not False:
            raise SpillbackEndpointError("policy must remain unfrozen")
        _exact_int(
            self.minimum_distinct_acquisition_chains,
            name="minimum_distinct_acquisition_chains",
            minimum=2,
            maximum=8,
        )
        if (
            _exact_bool(
                self.spatial_evidence_required,
                name="policy.spatial_evidence_required",
            )
            is not True
        ):
            raise SpillbackEndpointError("a spatial evidence family is required")


def _vertex_payload(vertex: MovementVertex) -> dict[str, str]:
    if type(vertex) is not MovementVertex:
        raise TypeError("vertices must contain exact MovementVertex instances")
    MovementVertex.__post_init__(vertex)
    return {
        "physical_boundary_id": vertex.physical_boundary_id,
        "traffic_state_id": vertex.traffic_state_id,
        "traffic_state_kind": vertex.traffic_state_kind,
        "vertex_id": vertex.vertex_id,
    }


def _arc_payload(arc: UpstreamInfluenceArc) -> dict[str, str]:
    if type(arc) is not UpstreamInfluenceArc:
        raise TypeError("arcs must contain exact UpstreamInfluenceArc instances")
    UpstreamInfluenceArc.__post_init__(arc)
    return {
        "downstream_obstruction_vertex_id": arc.downstream_obstruction_vertex_id,
        "immediately_upstream_discharge_vertex_id": (arc.immediately_upstream_discharge_vertex_id),
    }


class MovementSpillbackGraph(_FactoryArtifact):
    """Factory-issued movement/link graph; physical labels never become vertices."""

    __slots__ = ("_canonical_bytes", "_graph_sha256", "_provenance")

    @property
    def graph_sha256(self) -> str:
        _validated_graph_payload(self)
        return self._graph_sha256

    @property
    def vertices(self) -> tuple[MovementVertex, ...]:
        payload = _validated_graph_payload(self)
        return tuple(
            MovementVertex(
                row["vertex_id"],
                row["traffic_state_kind"],
                row["traffic_state_id"],
                row["physical_boundary_id"],
            )
            for row in payload["vertices"]
        )

    @property
    def arcs(self) -> tuple[UpstreamInfluenceArc, ...]:
        payload = _validated_graph_payload(self)
        return tuple(
            UpstreamInfluenceArc(
                row["downstream_obstruction_vertex_id"],
                row["immediately_upstream_discharge_vertex_id"],
            )
            for row in payload["arcs"]
        )

    def canonical_json_bytes(self) -> bytes:
        _validated_graph_payload(self)
        return bytes(self._canonical_bytes)


def _validated_graph_payload(graph: MovementSpillbackGraph) -> dict[str, Any]:
    payload = _strict_internal_payload(
        graph,
        exact_type=MovementSpillbackGraph,
        provenance=_GRAPH_PROVENANCE,
        digest_slot="_graph_sha256",
        name="graph",
    )
    _exact_keys(payload, {"arc_semantics", "arcs", "schema_version", "vertices"}, name="graph")
    if payload["schema_version"] != GRAPH_SCHEMA_VERSION:
        raise SpillbackEndpointError("unsupported graph schema")
    if payload["arc_semantics"] != ARC_SEMANTICS:
        raise SpillbackEndpointError("graph arc semantics drifted")
    vertices = payload["vertices"]
    arcs = payload["arcs"]
    if type(vertices) is not list or not vertices or len(vertices) > MAX_GRAPH_VERTICES:
        raise SpillbackEndpointError("graph vertex roster must be non-empty and bounded")
    if type(arcs) is not list or len(arcs) > MAX_GRAPH_ARCS:
        raise SpillbackEndpointError("graph arc roster must be bounded")
    rebuilt_vertices: list[dict[str, str]] = []
    for row in vertices:
        row = _exact_keys(
            row,
            {"physical_boundary_id", "traffic_state_id", "traffic_state_kind", "vertex_id"},
            name="graph vertex",
        )
        rebuilt_vertices.append(
            _vertex_payload(
                MovementVertex(
                    row["vertex_id"],
                    row["traffic_state_kind"],
                    row["traffic_state_id"],
                    row["physical_boundary_id"],
                )
            )
        )
    if rebuilt_vertices != sorted(rebuilt_vertices, key=lambda row: row["vertex_id"]):
        raise SpillbackEndpointError("graph vertices are not in canonical order")
    vertex_ids = [row["vertex_id"] for row in rebuilt_vertices]
    identities = [(row["traffic_state_kind"], row["traffic_state_id"]) for row in rebuilt_vertices]
    if len(set(vertex_ids)) != len(vertex_ids) or len(set(identities)) != len(identities):
        raise SpillbackEndpointError("graph vertex ids and traffic-state identities must be unique")
    known = set(vertex_ids)
    rebuilt_arcs: list[dict[str, str]] = []
    for row in arcs:
        row = _exact_keys(
            row,
            {
                "downstream_obstruction_vertex_id",
                "immediately_upstream_discharge_vertex_id",
            },
            name="graph arc",
        )
        rebuilt = _arc_payload(
            UpstreamInfluenceArc(
                row["downstream_obstruction_vertex_id"],
                row["immediately_upstream_discharge_vertex_id"],
            )
        )
        if set(rebuilt.values()) - known:
            raise SpillbackEndpointError("graph arc references an unknown vertex")
        rebuilt_arcs.append(rebuilt)

    def arc_key(row: dict[str, str]) -> tuple[str, str]:
        return (
            row["downstream_obstruction_vertex_id"],
            row["immediately_upstream_discharge_vertex_id"],
        )

    if rebuilt_arcs != sorted(rebuilt_arcs, key=arc_key):
        raise SpillbackEndpointError("graph arcs are not in canonical order")
    if len({arc_key(row) for row in rebuilt_arcs}) != len(rebuilt_arcs):
        raise SpillbackEndpointError("graph arcs must be unique")
    return payload


def build_movement_spillback_graph(
    vertices: tuple[MovementVertex, ...],
    arcs: tuple[UpstreamInfluenceArc, ...],
) -> MovementSpillbackGraph:
    """Build the explicit upstream-influence graph without boundary quotienting."""

    if type(vertices) is not tuple or type(arcs) is not tuple:
        raise TypeError("vertices and arcs must be immutable tuples")
    if not vertices or len(vertices) > MAX_GRAPH_VERTICES:
        raise SpillbackEndpointError("graph vertex roster must be non-empty and bounded")
    if len(arcs) > MAX_GRAPH_ARCS:
        raise SpillbackEndpointError("graph arc roster exceeds the cap")
    vertex_rows = [_vertex_payload(vertex) for vertex in vertices]
    arc_rows = [_arc_payload(arc) for arc in arcs]
    vertex_ids = [row["vertex_id"] for row in vertex_rows]
    identities = [(row["traffic_state_kind"], row["traffic_state_id"]) for row in vertex_rows]
    if len(set(vertex_ids)) != len(vertex_ids):
        raise SpillbackEndpointError("duplicate graph vertex id")
    if len(set(identities)) != len(identities):
        raise SpillbackEndpointError("duplicate movement/link traffic-state identity")
    known = set(vertex_ids)
    arc_keys = [
        (
            row["downstream_obstruction_vertex_id"],
            row["immediately_upstream_discharge_vertex_id"],
        )
        for row in arc_rows
    ]
    if len(set(arc_keys)) != len(arc_keys):
        raise SpillbackEndpointError("duplicate graph arc")
    if any(downstream not in known or upstream not in known for downstream, upstream in arc_keys):
        raise SpillbackEndpointError("graph arc references an unknown vertex")
    payload = {
        "arc_semantics": ARC_SEMANTICS,
        "arcs": sorted(
            arc_rows,
            key=lambda row: (
                row["downstream_obstruction_vertex_id"],
                row["immediately_upstream_discharge_vertex_id"],
            ),
        ),
        "schema_version": GRAPH_SCHEMA_VERSION,
        "vertices": sorted(vertex_rows, key=lambda row: row["vertex_id"]),
    }
    graph = object.__new__(MovementSpillbackGraph)
    raw = _canonical_bytes(payload)
    object.__setattr__(graph, "_canonical_bytes", raw)
    object.__setattr__(graph, "_graph_sha256", _sha256(raw))
    object.__setattr__(graph, "_provenance", _GRAPH_PROVENANCE)
    _validated_graph_payload(graph)
    return graph


class SealedEventOrigin(_FactoryArtifact):
    """Factory-issued event/location/origin snapshot bound to one graph."""

    __slots__ = ("_canonical_bytes", "_origin_sha256", "_provenance")

    @property
    def origin_sha256(self) -> str:
        _validated_origin_payload(self)
        return self._origin_sha256

    @property
    def event_id(self) -> str:
        return str(_validated_origin_payload(self)["event_id"])

    @property
    def location_id(self) -> str:
        return str(_validated_origin_payload(self)["location_id"])

    @property
    def origin_vertex_ids(self) -> tuple[str, ...]:
        return tuple(_validated_origin_payload(self)["origin_vertex_ids"])

    @property
    def graph_sha256(self) -> str:
        return str(_validated_origin_payload(self)["graph_sha256"])

    @property
    def evidence_cutoff_at(self) -> datetime:
        return _parse_time(
            _validated_origin_payload(self)["evidence_cutoff_at"],
            name="origin.evidence_cutoff_at",
        )

    @property
    def received_at(self) -> datetime:
        return _parse_time(
            _validated_origin_payload(self)["received_at"],
            name="origin.received_at",
        )

    @property
    def available_at(self) -> datetime:
        return _parse_time(
            _validated_origin_payload(self)["available_at"],
            name="origin.available_at",
        )

    @property
    def issue_at(self) -> datetime:
        return _parse_time(
            _validated_origin_payload(self)["issue_at"],
            name="origin.issue_at",
        )

    def canonical_json_bytes(self) -> bytes:
        _validated_origin_payload(self)
        return bytes(self._canonical_bytes)


def _validated_origin_payload(origin: SealedEventOrigin) -> dict[str, Any]:
    payload = _strict_internal_payload(
        origin,
        exact_type=SealedEventOrigin,
        provenance=_ORIGIN_PROVENANCE,
        digest_slot="_origin_sha256",
        name="event origin",
    )
    _exact_keys(
        payload,
        {
            "available_at",
            "event_id",
            "evidence_cutoff_at",
            "graph_sha256",
            "issue_at",
            "location_id",
            "origin_vertex_ids",
            "received_at",
            "schema_version",
        },
        name="event origin",
    )
    if payload["schema_version"] != ORIGIN_SCHEMA_VERSION:
        raise SpillbackEndpointError("unsupported event-origin schema")
    _identifier(payload["event_id"], name="origin.event_id")
    _identifier(payload["location_id"], name="origin.location_id")
    _sha256_hex(payload["graph_sha256"], name="origin.graph_sha256")
    origins = payload["origin_vertex_ids"]
    if type(origins) is not list or not origins or len(origins) > MAX_ORIGIN_VERTICES:
        raise SpillbackEndpointError("origin vertices must be a non-empty bounded array")
    checked_origins = [_identifier(value, name="origin vertex id") for value in origins]
    if checked_origins != sorted(checked_origins) or len(set(checked_origins)) != len(
        checked_origins
    ):
        raise SpillbackEndpointError("origin vertex ids must be unique and canonical")
    times = [
        _parse_time(payload[field], name=f"origin.{field}")
        for field in ("evidence_cutoff_at", "received_at", "available_at", "issue_at")
    ]
    if times != sorted(times):
        raise SpillbackEndpointError(
            "origin clocks must satisfy evidence_cutoff <= received <= available <= issue"
        )
    return payload


def issue_event_origin(
    graph: MovementSpillbackGraph,
    *,
    event_id: str,
    location_id: str,
    origin_vertex_ids: tuple[str, ...],
    evidence_cutoff_at: datetime,
    received_at: datetime,
    available_at: datetime,
    issue_at: datetime,
) -> SealedEventOrigin:
    """Issue the only accepted event origin after binding all four clocks."""

    graph_payload = _validated_graph_payload(graph)
    event_id = _identifier(event_id, name="event_id")
    location_id = _identifier(location_id, name="location_id")
    if type(origin_vertex_ids) is not tuple:
        raise TypeError("origin_vertex_ids must be an immutable tuple")
    if not origin_vertex_ids or len(origin_vertex_ids) > MAX_ORIGIN_VERTICES:
        raise SpillbackEndpointError("origin vertices must be non-empty and bounded")
    checked_origins = tuple(
        _identifier(value, name="origin vertex id") for value in origin_vertex_ids
    )
    if len(set(checked_origins)) != len(checked_origins):
        raise SpillbackEndpointError("duplicate origin vertex id")
    known = {row["vertex_id"] for row in graph_payload["vertices"]}
    if set(checked_origins) - known:
        raise SpillbackEndpointError("event origin references an unknown graph vertex")
    clocks = tuple(
        _aware_utc(value, name=name)
        for value, name in (
            (evidence_cutoff_at, "evidence_cutoff_at"),
            (received_at, "received_at"),
            (available_at, "available_at"),
            (issue_at, "issue_at"),
        )
    )
    if clocks != tuple(sorted(clocks)):
        raise SpillbackEndpointError(
            "origin clocks must satisfy evidence_cutoff <= received <= available <= issue"
        )
    payload = {
        "available_at": _time_text(clocks[2]),
        "event_id": event_id,
        "evidence_cutoff_at": _time_text(clocks[0]),
        "graph_sha256": graph._graph_sha256,
        "issue_at": _time_text(clocks[3]),
        "location_id": location_id,
        "origin_vertex_ids": sorted(checked_origins),
        "received_at": _time_text(clocks[1]),
        "schema_version": ORIGIN_SCHEMA_VERSION,
    }
    origin = object.__new__(SealedEventOrigin)
    raw = _canonical_bytes(payload)
    object.__setattr__(origin, "_canonical_bytes", raw)
    object.__setattr__(origin, "_origin_sha256", _sha256(raw))
    object.__setattr__(origin, "_provenance", _ORIGIN_PROVENANCE)
    _validated_origin_payload(origin)
    return origin


def _family_payload(family: EvidenceFamily) -> dict[str, str]:
    if type(family) is not EvidenceFamily:
        raise TypeError("families must contain exact EvidenceFamily instances")
    EvidenceFamily.__post_init__(family)
    return {
        "acquisition_chain_id": family.acquisition_chain_id,
        "family_id": family.family_id,
        "kind": family.kind,
        "source_sha256": family.source_sha256,
    }


class EvidenceFamilyRegistry(_FactoryArtifact):
    """Single global family-id identity registry for one assessment."""

    __slots__ = ("_canonical_bytes", "_provenance", "_registry_sha256")

    @property
    def registry_sha256(self) -> str:
        _validated_registry_payload(self)
        return self._registry_sha256

    @property
    def families(self) -> tuple[EvidenceFamily, ...]:
        payload = _validated_registry_payload(self)
        return tuple(
            EvidenceFamily(
                row["family_id"],
                row["acquisition_chain_id"],
                row["kind"],
                row["source_sha256"],
            )
            for row in payload["families"]
        )

    def canonical_json_bytes(self) -> bytes:
        _validated_registry_payload(self)
        return bytes(self._canonical_bytes)


def _validated_registry_payload(registry: EvidenceFamilyRegistry) -> dict[str, Any]:
    payload = _strict_internal_payload(
        registry,
        exact_type=EvidenceFamilyRegistry,
        provenance=_REGISTRY_PROVENANCE,
        digest_slot="_registry_sha256",
        name="evidence-family registry",
    )
    _exact_keys(payload, {"families", "schema_version"}, name="evidence-family registry")
    if payload["schema_version"] != REGISTRY_SCHEMA_VERSION:
        raise SpillbackEndpointError("unsupported evidence-family registry schema")
    families = payload["families"]
    if type(families) is not list or not families or len(families) > MAX_EVIDENCE_FAMILIES:
        raise SpillbackEndpointError("evidence-family registry must be non-empty and bounded")
    rebuilt: list[dict[str, str]] = []
    for row in families:
        row = _exact_keys(
            row,
            {"acquisition_chain_id", "family_id", "kind", "source_sha256"},
            name="evidence family",
        )
        rebuilt.append(
            _family_payload(
                EvidenceFamily(
                    row["family_id"],
                    row["acquisition_chain_id"],
                    row["kind"],
                    row["source_sha256"],
                )
            )
        )
    if rebuilt != sorted(rebuilt, key=lambda row: row["family_id"]):
        raise SpillbackEndpointError("evidence-family registry is not in canonical order")
    family_ids = [row["family_id"] for row in rebuilt]
    if len(set(family_ids)) != len(family_ids):
        raise SpillbackEndpointError("duplicate evidence family id")
    source_chain: dict[str, str] = {}
    for row in rebuilt:
        previous_chain = source_chain.setdefault(row["source_sha256"], row["acquisition_chain_id"])
        if previous_chain != row["acquisition_chain_id"]:
            raise SpillbackEndpointError(
                "one source digest cannot establish distinct acquisition chains"
            )
    return payload


def build_evidence_family_registry(
    families: tuple[EvidenceFamily, ...],
) -> EvidenceFamilyRegistry:
    if type(families) is not tuple:
        raise TypeError("families must be an immutable tuple")
    if not families or len(families) > MAX_EVIDENCE_FAMILIES:
        raise SpillbackEndpointError("evidence-family registry must be non-empty and bounded")
    rows = [_family_payload(family) for family in families]
    ids = [row["family_id"] for row in rows]
    if len(set(ids)) != len(ids):
        raise SpillbackEndpointError("duplicate evidence family id or registry identity drift")
    source_chain: dict[str, str] = {}
    for row in rows:
        previous_chain = source_chain.setdefault(row["source_sha256"], row["acquisition_chain_id"])
        if previous_chain != row["acquisition_chain_id"]:
            raise SpillbackEndpointError(
                "one source digest cannot establish distinct acquisition chains"
            )
    payload = {
        "families": sorted(rows, key=lambda row: row["family_id"]),
        "schema_version": REGISTRY_SCHEMA_VERSION,
    }
    registry = object.__new__(EvidenceFamilyRegistry)
    raw = _canonical_bytes(payload)
    object.__setattr__(registry, "_canonical_bytes", raw)
    object.__setattr__(registry, "_registry_sha256", _sha256(raw))
    object.__setattr__(registry, "_provenance", _REGISTRY_PROVENANCE)
    _validated_registry_payload(registry)
    return registry


class SpillbackEndpointParameters(_FactoryArtifact):
    """Canonical K/D/H, candidate policy, and bounded-search contract."""

    __slots__ = ("_canonical_bytes", "_parameters_sha256", "_provenance")

    @property
    def parameters_sha256(self) -> str:
        _validated_parameters_payload(self)
        return self._parameters_sha256

    @property
    def k(self) -> int:
        return int(_validated_parameters_payload(self)["k_distinct_boundaries"])

    @property
    def minimum_duration(self) -> timedelta:
        return _timedelta_from_microseconds(
            _validated_parameters_payload(self)["minimum_duration_microseconds"],
            name="minimum_duration_microseconds",
        )

    @property
    def horizon(self) -> timedelta:
        return _timedelta_from_microseconds(
            _validated_parameters_payload(self)["horizon_microseconds"],
            name="horizon_microseconds",
        )

    @property
    def max_search_states(self) -> int:
        return int(_validated_parameters_payload(self)["max_search_states"])

    @property
    def policy(self) -> CandidateEndpointPolicy:
        row = _validated_parameters_payload(self)["policy"]
        return CandidateEndpointPolicy(
            policy_id=row["policy_id"],
            status=row["status"],
            candidate=row["candidate"],
            frozen=row["frozen"],
            minimum_distinct_acquisition_chains=row["minimum_distinct_acquisition_chains"],
            spatial_evidence_required=row["spatial_evidence_required"],
        )

    def canonical_json_bytes(self) -> bytes:
        _validated_parameters_payload(self)
        return bytes(self._canonical_bytes)


def _validated_parameters_payload(parameters: SpillbackEndpointParameters) -> dict[str, Any]:
    payload = _strict_internal_payload(
        parameters,
        exact_type=SpillbackEndpointParameters,
        provenance=_PARAMETERS_PROVENANCE,
        digest_slot="_parameters_sha256",
        name="endpoint parameters",
    )
    _exact_keys(
        payload,
        {
            "horizon_microseconds",
            "k_distinct_boundaries",
            "max_search_states",
            "minimum_duration_microseconds",
            "policy",
            "schema_version",
        },
        name="endpoint parameters",
    )
    if payload["schema_version"] != PARAMETERS_SCHEMA_VERSION:
        raise SpillbackEndpointError("unsupported endpoint-parameters schema")
    k = _exact_int(
        payload["k_distinct_boundaries"],
        name="k_distinct_boundaries",
        minimum=2,
        maximum=MAX_K,
    )
    minimum = _timedelta_from_microseconds(
        payload["minimum_duration_microseconds"],
        name="minimum_duration_microseconds",
    )
    horizon = _timedelta_from_microseconds(
        payload["horizon_microseconds"],
        name="horizon_microseconds",
    )
    if minimum > horizon:
        raise SpillbackEndpointError("minimum duration cannot exceed the horizon")
    _exact_int(
        payload["max_search_states"],
        name="max_search_states",
        minimum=1,
        maximum=MAX_SEARCH_STATES,
    )
    policy = _exact_keys(
        payload["policy"],
        {
            "candidate",
            "frozen",
            "minimum_distinct_acquisition_chains",
            "policy_id",
            "spatial_evidence_required",
            "status",
        },
        name="candidate endpoint policy",
    )
    CandidateEndpointPolicy(
        policy_id=policy["policy_id"],
        status=policy["status"],
        candidate=policy["candidate"],
        frozen=policy["frozen"],
        minimum_distinct_acquisition_chains=policy["minimum_distinct_acquisition_chains"],
        spatial_evidence_required=policy["spatial_evidence_required"],
    )
    if k < 2:
        raise SpillbackEndpointError("F-H1 requires at least two physical boundaries")
    return payload


def build_endpoint_parameters(
    *,
    k: int,
    minimum_duration: timedelta,
    horizon: timedelta,
    policy: CandidateEndpointPolicy,
    max_search_states: int,
) -> SpillbackEndpointParameters:
    """Bind all candidate endpoint parameters; none are implicit or frozen."""

    k = _exact_int(k, name="k", minimum=2, maximum=MAX_K)
    minimum_us = _duration_microseconds(minimum_duration, name="minimum_duration")
    horizon_us = _duration_microseconds(horizon, name="horizon")
    if horizon > MAX_HORIZON:
        raise SpillbackEndpointError("horizon exceeds the safety cap")
    if minimum_duration > horizon:
        raise SpillbackEndpointError("minimum duration cannot exceed the horizon")
    max_search_states = _exact_int(
        max_search_states,
        name="max_search_states",
        minimum=1,
        maximum=MAX_SEARCH_STATES,
    )
    if type(policy) is not CandidateEndpointPolicy:
        raise TypeError("policy must be an exact CandidateEndpointPolicy")
    CandidateEndpointPolicy.__post_init__(policy)
    payload = {
        "horizon_microseconds": horizon_us,
        "k_distinct_boundaries": k,
        "max_search_states": max_search_states,
        "minimum_duration_microseconds": minimum_us,
        "policy": {
            "candidate": policy.candidate,
            "frozen": policy.frozen,
            "minimum_distinct_acquisition_chains": (policy.minimum_distinct_acquisition_chains),
            "policy_id": policy.policy_id,
            "spatial_evidence_required": policy.spatial_evidence_required,
            "status": policy.status,
        },
        "schema_version": PARAMETERS_SCHEMA_VERSION,
    }
    parameters = object.__new__(SpillbackEndpointParameters)
    raw = _canonical_bytes(payload)
    object.__setattr__(parameters, "_canonical_bytes", raw)
    object.__setattr__(parameters, "_parameters_sha256", _sha256(raw))
    object.__setattr__(parameters, "_provenance", _PARAMETERS_PROVENANCE)
    _validated_parameters_payload(parameters)
    return parameters


def _interval_payload(interval: TimeInterval) -> dict[str, str]:
    if type(interval) is not TimeInterval:
        raise TypeError("evidence intervals must be exact TimeInterval instances")
    TimeInterval.__post_init__(interval)
    return {"end": _time_text(interval.end), "start": _time_text(interval.start)}


def _evidence_payload(record: VertexFamilyEvidence) -> dict[str, Any]:
    if type(record) is not VertexFamilyEvidence:
        raise TypeError("evidence must contain exact VertexFamilyEvidence instances")
    VertexFamilyEvidence.__post_init__(record)
    return {
        "acquisition_chain_id": record.acquisition_chain_id,
        "blocking_intervals": [
            _interval_payload(interval) for interval in record.blocking_intervals
        ],
        "coverage_intervals": [
            _interval_payload(interval) for interval in record.coverage_intervals
        ],
        "family_id": record.family_id,
        "kind": record.kind,
        "source_sha256": record.source_sha256,
        "vertex_id": record.vertex_id,
    }


def _record_from_payload(row: object) -> VertexFamilyEvidence:
    row = _exact_keys(
        row,
        {
            "acquisition_chain_id",
            "blocking_intervals",
            "coverage_intervals",
            "family_id",
            "kind",
            "source_sha256",
            "vertex_id",
        },
        name="vertex-family evidence",
    )

    def intervals(field: str) -> tuple[TimeInterval, ...]:
        values = row[field]
        if type(values) is not list or len(values) > MAX_INTERVALS_PER_SERIES:
            raise SpillbackEndpointError(f"evidence {field} must be a bounded array")
        result: list[TimeInterval] = []
        for item in values:
            item = _exact_keys(item, {"end", "start"}, name=f"evidence {field} interval")
            result.append(
                TimeInterval(
                    _parse_time(item["start"], name=f"evidence {field}.start"),
                    _parse_time(item["end"], name=f"evidence {field}.end"),
                )
            )
        return tuple(result)

    return VertexFamilyEvidence(
        vertex_id=row["vertex_id"],
        family_id=row["family_id"],
        acquisition_chain_id=row["acquisition_chain_id"],
        kind=row["kind"],
        source_sha256=row["source_sha256"],
        coverage_intervals=intervals("coverage_intervals"),
        blocking_intervals=intervals("blocking_intervals"),
    )


class SpillbackEvidence(_FactoryArtifact):
    """Canonical evidence roster bound to graph, origin, registry and parameters."""

    __slots__ = ("_canonical_bytes", "_evidence_sha256", "_provenance")

    @property
    def evidence_sha256(self) -> str:
        _validated_evidence_payload(self)
        return self._evidence_sha256

    @property
    def records(self) -> tuple[VertexFamilyEvidence, ...]:
        payload = _validated_evidence_payload(self)
        return tuple(_record_from_payload(row) for row in payload["records"])

    def canonical_json_bytes(self) -> bytes:
        _validated_evidence_payload(self)
        return bytes(self._canonical_bytes)


def _validated_evidence_payload(evidence: SpillbackEvidence) -> dict[str, Any]:
    payload = _strict_internal_payload(
        evidence,
        exact_type=SpillbackEvidence,
        provenance=_EVIDENCE_PROVENANCE,
        digest_slot="_evidence_sha256",
        name="spillback evidence",
    )
    _exact_keys(
        payload,
        {
            "graph_sha256",
            "origin_sha256",
            "parameters_sha256",
            "records",
            "registry_sha256",
            "schema_version",
        },
        name="spillback evidence",
    )
    if payload["schema_version"] != EVIDENCE_SCHEMA_VERSION:
        raise SpillbackEndpointError("unsupported spillback-evidence schema")
    for field in (
        "graph_sha256",
        "origin_sha256",
        "parameters_sha256",
        "registry_sha256",
    ):
        _sha256_hex(payload[field], name=f"evidence.{field}")
    rows = payload["records"]
    if type(rows) is not list or len(rows) > MAX_EVIDENCE_RECORDS:
        raise SpillbackEndpointError("evidence record roster must be a bounded array")
    rebuilt = [_evidence_payload(_record_from_payload(row)) for row in rows]

    def key(row: dict[str, Any]) -> tuple[str, str]:
        return (row["vertex_id"], row["family_id"])

    if rows != rebuilt:
        raise SpillbackEndpointError("evidence intervals are not canonically normalized")
    if rebuilt != sorted(rebuilt, key=key):
        raise SpillbackEndpointError("evidence records are not in canonical order")
    if len({key(row) for row in rebuilt}) != len(rebuilt):
        raise SpillbackEndpointError("duplicate vertex/family evidence record")
    if (
        sum(len(row["coverage_intervals"]) + len(row["blocking_intervals"]) for row in rebuilt)
        > MAX_TOTAL_INTERVALS
    ):
        raise SpillbackEndpointError("evidence total interval cap exceeded")
    return payload


def _cross_validate_bindings(
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    evidence: SpillbackEvidence | None = None,
) -> tuple[
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    dict[str, Any],
    dict[str, Any] | None,
]:
    graph_payload = _validated_graph_payload(graph)
    origin_payload = _validated_origin_payload(origin)
    registry_payload = _validated_registry_payload(registry)
    parameters_payload = _validated_parameters_payload(parameters)
    if origin_payload["graph_sha256"] != graph._graph_sha256:
        raise SpillbackEndpointError("event origin is bound to a different graph")
    known_vertices = {row["vertex_id"] for row in graph_payload["vertices"]}
    if set(origin_payload["origin_vertex_ids"]) - known_vertices:
        raise SpillbackEndpointError("event origin references an unknown graph vertex")
    evidence_payload: dict[str, Any] | None = None
    if evidence is not None:
        evidence_payload = _validated_evidence_payload(evidence)
        expected = {
            "graph_sha256": graph._graph_sha256,
            "origin_sha256": origin._origin_sha256,
            "parameters_sha256": parameters._parameters_sha256,
            "registry_sha256": registry._registry_sha256,
        }
        for field, digest in expected.items():
            if evidence_payload[field] != digest:
                raise SpillbackEndpointError(f"evidence {field} binding drifted")
        family_by_id = {row["family_id"]: row for row in registry_payload["families"]}
        for row in evidence_payload["records"]:
            if row["vertex_id"] not in known_vertices:
                raise SpillbackEndpointError("evidence references an unknown graph vertex")
            registered = family_by_id.get(row["family_id"])
            if registered is None:
                raise SpillbackEndpointError("evidence references an unknown family")
            identity_fields = (
                "acquisition_chain_id",
                "kind",
                "source_sha256",
            )
            if any(row[field] != registered[field] for field in identity_fields):
                raise SpillbackEndpointError("evidence-family registry identity drift")
    return (
        graph_payload,
        origin_payload,
        registry_payload,
        parameters_payload,
        evidence_payload,
    )


def build_spillback_evidence(
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    records: tuple[VertexFamilyEvidence, ...],
) -> SpillbackEvidence:
    """Bind a sparse per-vertex evidence roster to every upstream artifact."""

    if type(records) is not tuple:
        raise TypeError("records must be an immutable tuple")
    if len(records) > MAX_EVIDENCE_RECORDS:
        raise SpillbackEndpointError("evidence record cap exceeded")
    graph_payload, _, registry_payload, _, _ = _cross_validate_bindings(
        graph,
        origin,
        registry,
        parameters,
    )
    rows = [_evidence_payload(record) for record in records]

    def key(row: dict[str, Any]) -> tuple[str, str]:
        return (row["vertex_id"], row["family_id"])

    if len({key(row) for row in rows}) != len(rows):
        raise SpillbackEndpointError("duplicate vertex/family evidence record")
    if (
        sum(len(row["coverage_intervals"]) + len(row["blocking_intervals"]) for row in rows)
        > MAX_TOTAL_INTERVALS
    ):
        raise SpillbackEndpointError("evidence total interval cap exceeded")
    known_vertices = {row["vertex_id"] for row in graph_payload["vertices"]}
    family_by_id = {row["family_id"]: row for row in registry_payload["families"]}
    for row in rows:
        if row["vertex_id"] not in known_vertices:
            raise SpillbackEndpointError("evidence references an unknown graph vertex")
        registered = family_by_id.get(row["family_id"])
        if registered is None:
            raise SpillbackEndpointError("evidence references an unknown family")
        if any(
            row[field] != registered[field]
            for field in ("acquisition_chain_id", "kind", "source_sha256")
        ):
            raise SpillbackEndpointError("evidence-family registry identity drift")
    payload = {
        "graph_sha256": graph._graph_sha256,
        "origin_sha256": origin._origin_sha256,
        "parameters_sha256": parameters._parameters_sha256,
        "records": sorted(rows, key=key),
        "registry_sha256": registry._registry_sha256,
        "schema_version": EVIDENCE_SCHEMA_VERSION,
    }
    evidence = object.__new__(SpillbackEvidence)
    raw = _canonical_bytes(payload)
    object.__setattr__(evidence, "_canonical_bytes", raw)
    object.__setattr__(evidence, "_evidence_sha256", _sha256(raw))
    object.__setattr__(evidence, "_provenance", _EVIDENCE_PROVENANCE)
    _cross_validate_bindings(graph, origin, registry, parameters, evidence)
    return evidence


@dataclass(frozen=True, slots=True)
class _Passage:
    vertex_id: str
    physical_boundary_id: str
    start: datetime
    end: datetime
    family_ids: tuple[str, ...]
    acquisition_chain_ids: tuple[str, ...]


def _is_spatial(kind: str) -> bool:
    return kind == SPATIAL_EVIDENCE_KIND


def _intersect_two_series(
    left: tuple[TimeInterval, ...],
    right: tuple[TimeInterval, ...],
) -> tuple[TimeInterval, ...]:
    result: list[TimeInterval] = []
    left_index = 0
    right_index = 0
    while left_index < len(left) and right_index < len(right):
        left_interval = left[left_index]
        right_interval = right[right_index]
        start = max(left_interval.start, right_interval.start)
        end = min(left_interval.end, right_interval.end)
        if start < end:
            if result and start == result[-1].end:
                result[-1] = TimeInterval(result[-1].start, end)
            else:
                result.append(TimeInterval(start, end))
        if left_interval.end <= right_interval.end:
            left_index += 1
        else:
            right_index += 1
    return tuple(result)


def _intersect_many_series(
    series: tuple[tuple[TimeInterval, ...], ...],
) -> tuple[TimeInterval, ...]:
    if not series:
        return ()
    result = series[0]
    for candidate in series[1:]:
        result = _intersect_two_series(result, candidate)
        if not result:
            break
    return result


def _derive_passages(
    *,
    records_by_vertex: dict[str, tuple[VertexFamilyEvidence, ...]],
    boundary_by_vertex: dict[str, str],
    issue_at: datetime,
    window_end: datetime,
    minimum_duration: timedelta,
    minimum_chains: int,
) -> tuple[dict[str, tuple[_Passage, ...]], bool, int]:
    result: dict[str, tuple[_Passage, ...]] = {}
    combination_checks = 0
    complete = True
    for vertex_id in sorted(boundary_by_vertex):
        records = records_by_vertex.get(vertex_id, ())
        if not _records_are_pairwise_conflict_free(
            records,
            window_start=issue_at,
            window_end=window_end,
        ):
            result[vertex_id] = ()
            continue
        best_by_interval: dict[tuple[datetime, datetime], _Passage] = {}
        for combination in itertools.combinations(records, minimum_chains):
            combination_checks += 1
            if combination_checks > MAX_FAMILY_COMBINATION_CHECKS:
                complete = False
                break
            chains = tuple(record.acquisition_chain_id for record in combination)
            if len(set(chains)) != minimum_chains:
                continue
            if not any(_is_spatial(record.kind) for record in combination):
                continue
            intersections = _intersect_many_series(
                tuple(record.blocking_intervals for record in combination)
            )
            family_ids = tuple(record.family_id for record in combination)
            for interval in intersections:
                # Do not clip to the follow-up window: the qualifying conservative
                # cross-family interval itself must be fully contained.
                if not issue_at <= interval.start or not interval.end <= window_end:
                    continue
                if interval.end - interval.start < minimum_duration:
                    continue
                if any(
                    not _series_covers(
                        record.coverage_intervals,
                        issue_at,
                        interval.end,
                    )
                    for record in combination
                ):
                    continue
                passage = _Passage(
                    vertex_id=vertex_id,
                    physical_boundary_id=boundary_by_vertex[vertex_id],
                    start=interval.start,
                    end=interval.end,
                    family_ids=family_ids,
                    acquisition_chain_ids=chains,
                )
                key = (interval.start, interval.end)
                existing = best_by_interval.get(key)
                if existing is None or (
                    passage.family_ids,
                    passage.acquisition_chain_ids,
                ) < (existing.family_ids, existing.acquisition_chain_ids):
                    best_by_interval[key] = passage
        ordered = sorted(
            best_by_interval.values(),
            key=lambda value: (
                value.start,
                value.end,
                value.family_ids,
                value.acquisition_chain_ids,
            ),
        )
        # First passage is a property of the vertex evidence, not a selectable
        # path attribute.  Retaining later qualifying intervals would permit a
        # search to cherry-pick chronology.  A single deterministic witness for
        # the earliest qualifying start therefore represents this vertex.
        result[vertex_id] = () if not ordered else (ordered[0],)
        if not complete:
            break
    return result, complete, combination_checks


def _reachable_vertices(
    adjacency: dict[str, tuple[str, ...]],
    origins: tuple[str, ...],
) -> tuple[str, ...]:
    seen: set[str] = set()
    queue: deque[str] = deque(sorted(origins))
    while queue:
        vertex = queue.popleft()
        if vertex in seen:
            continue
        seen.add(vertex)
        queue.extend(adjacency.get(vertex, ()))
    return tuple(sorted(seen))


def _find_path(
    *,
    adjacency: dict[str, tuple[str, ...]],
    passages_by_vertex: dict[str, tuple[_Passage, ...]],
    origins: tuple[str, ...],
    k: int,
    max_search_states: int,
) -> tuple[tuple[_Passage, ...] | None, int, bool]:
    stack: list[tuple[_Passage, ...]] = []
    for origin in reversed(sorted(origins)):
        for passage in reversed(passages_by_vertex.get(origin, ())):
            stack.append((passage,))
    states_examined = 0
    while stack:
        if states_examined >= max_search_states:
            return None, states_examined, False
        path = stack.pop()
        states_examined += 1
        if len(path) >= k:
            return path, states_examined, False
        last = path[-1]
        used_vertices = {passage.vertex_id for passage in path}
        used_boundaries = {passage.physical_boundary_id for passage in path}
        extensions: list[_Passage] = []
        for next_vertex in adjacency.get(last.vertex_id, ()):
            if next_vertex in used_vertices:
                continue
            for passage in passages_by_vertex.get(next_vertex, ()):
                if passage.physical_boundary_id in used_boundaries:
                    continue
                if passage.start <= last.start:
                    continue
                extensions.append(passage)
        extensions.sort(
            key=lambda passage: (
                passage.vertex_id,
                passage.start,
                passage.end,
                passage.family_ids,
            )
        )
        for passage in reversed(extensions):
            stack.append((*path, passage))
    return None, states_examined, True


def _clip_intervals(
    intervals: tuple[TimeInterval, ...],
    start: datetime,
    end: datetime,
) -> tuple[TimeInterval, ...]:
    result = []
    for interval in intervals:
        clipped_start = max(interval.start, start)
        clipped_end = min(interval.end, end)
        if clipped_start < clipped_end:
            result.append(TimeInterval(clipped_start, clipped_end))
    return tuple(result)


def _records_conflict(
    left: VertexFamilyEvidence,
    right: VertexFamilyEvidence,
    window_start: datetime,
    window_end: datetime,
) -> bool:
    left_coverage = _clip_intervals(left.coverage_intervals, window_start, window_end)
    right_coverage = _clip_intervals(right.coverage_intervals, window_start, window_end)
    left_blocking = _clip_intervals(left.blocking_intervals, window_start, window_end)
    right_blocking = _clip_intervals(right.blocking_intervals, window_start, window_end)

    def blocking_supported(
        blocking: tuple[TimeInterval, ...],
        other_coverage: tuple[TimeInterval, ...],
        other_blocking: tuple[TimeInterval, ...],
    ) -> bool:
        for block in blocking:
            overlaps = _intersect_two_series((block,), other_coverage)
            for overlap in overlaps:
                if not _series_covers(other_blocking, overlap.start, overlap.end):
                    return False
        return True

    return not (
        blocking_supported(left_blocking, right_coverage, right_blocking)
        and blocking_supported(right_blocking, left_coverage, left_blocking)
    )


def _records_are_pairwise_conflict_free(
    records: tuple[VertexFamilyEvidence, ...],
    *,
    window_start: datetime,
    window_end: datetime,
) -> bool:
    return all(
        not _records_conflict(left, right, window_start, window_end)
        for left_index, left in enumerate(records)
        for right in records[left_index + 1 :]
    )


def _has_full_conflict_free_coverage(
    records: tuple[VertexFamilyEvidence, ...],
    *,
    window_start: datetime,
    window_end: datetime,
    minimum_chains: int,
) -> bool:
    full = tuple(
        record
        for record in records
        if _series_covers(record.coverage_intervals, window_start, window_end)
    )
    if len({record.acquisition_chain_id for record in full}) < minimum_chains:
        return False
    if not any(_is_spatial(record.kind) for record in full):
        return False
    return _records_are_pairwise_conflict_free(
        records,
        window_start=window_start,
        window_end=window_end,
    )


def _restrict_to_physical_boundary_first_passages(
    passages_by_vertex: dict[str, tuple[_Passage, ...]],
    *,
    records_by_vertex: dict[str, tuple[VertexFamilyEvidence, ...]],
    boundary_by_vertex: dict[str, str],
    issue_at: datetime,
    minimum_chains: int,
) -> dict[str, tuple[_Passage, ...]]:
    vertices_by_boundary: dict[str, list[str]] = defaultdict(list)
    for vertex_id, boundary_id in boundary_by_vertex.items():
        vertices_by_boundary[boundary_id].append(vertex_id)

    result = {vertex_id: () for vertex_id in boundary_by_vertex}
    for boundary_id in sorted(vertices_by_boundary):
        vertices = tuple(sorted(vertices_by_boundary[boundary_id]))
        candidates = tuple(
            passage for vertex_id in vertices for passage in passages_by_vertex.get(vertex_id, ())
        )
        if not candidates:
            continue
        earliest_start = min(passage.start for passage in candidates)
        if earliest_start > issue_at and any(
            not _has_full_conflict_free_coverage(
                records_by_vertex.get(vertex_id, ()),
                window_start=issue_at,
                window_end=earliest_start,
                minimum_chains=minimum_chains,
            )
            for vertex_id in vertices
        ):
            continue
        for passage in candidates:
            if passage.start == earliest_start:
                result[passage.vertex_id] = (passage,)
    return result


def _passage_payload(passage: _Passage) -> dict[str, Any]:
    return {
        "acquisition_chain_ids": list(passage.acquisition_chain_ids),
        "end": _time_text(passage.end),
        "family_ids": list(passage.family_ids),
        "first_passage_at": _time_text(passage.start),
        "physical_boundary_id": passage.physical_boundary_id,
        "vertex_id": passage.vertex_id,
    }


class QualifyingSpillbackPath(_FactoryArtifact):
    """Factory-only witness for an internally established existential path."""

    __slots__ = ("_canonical_bytes", "_path_sha256", "_provenance")

    @property
    def path_sha256(self) -> str:
        _validated_path_payload(self)
        return self._path_sha256

    @property
    def vertex_ids(self) -> tuple[str, ...]:
        return tuple(row["vertex_id"] for row in _validated_path_payload(self)["passages"])

    @property
    def physical_boundary_ids(self) -> tuple[str, ...]:
        return tuple(
            row["physical_boundary_id"] for row in _validated_path_payload(self)["passages"]
        )

    @property
    def first_passage_times(self) -> tuple[datetime, ...]:
        return tuple(
            _parse_time(row["first_passage_at"], name="path first passage")
            for row in _validated_path_payload(self)["passages"]
        )

    @property
    def qualifying_intervals(self) -> tuple[TimeInterval, ...]:
        return tuple(
            TimeInterval(
                _parse_time(row["first_passage_at"], name="path interval start"),
                _parse_time(row["end"], name="path interval end"),
            )
            for row in _validated_path_payload(self)["passages"]
        )

    def canonical_json_bytes(self) -> bytes:
        _validated_path_payload(self)
        return bytes(self._canonical_bytes)


def _validated_path_payload(path: QualifyingSpillbackPath) -> dict[str, Any]:
    payload = _strict_internal_payload(
        path,
        exact_type=QualifyingSpillbackPath,
        provenance=_PATH_PROVENANCE,
        digest_slot="_path_sha256",
        name="qualifying path",
    )
    _exact_keys(
        payload,
        {
            "evidence_sha256",
            "graph_sha256",
            "origin_sha256",
            "parameters_sha256",
            "passages",
            "registry_sha256",
            "schema_version",
        },
        name="qualifying path",
    )
    if payload["schema_version"] != ASSESSMENT_SCHEMA_VERSION:
        raise SpillbackEndpointError("unsupported qualifying-path schema")
    for field in (
        "evidence_sha256",
        "graph_sha256",
        "origin_sha256",
        "parameters_sha256",
        "registry_sha256",
    ):
        _sha256_hex(payload[field], name=f"path.{field}")
    passages = payload["passages"]
    if type(passages) is not list or len(passages) < 2 or len(passages) > MAX_K:
        raise SpillbackEndpointError("qualifying path passage roster is invalid")
    vertices: list[str] = []
    boundaries: list[str] = []
    starts: list[datetime] = []
    for row in passages:
        row = _exact_keys(
            row,
            {
                "acquisition_chain_ids",
                "end",
                "family_ids",
                "first_passage_at",
                "physical_boundary_id",
                "vertex_id",
            },
            name="qualifying passage",
        )
        vertices.append(_identifier(row["vertex_id"], name="path.vertex_id"))
        boundaries.append(
            _identifier(row["physical_boundary_id"], name="path.physical_boundary_id")
        )
        start = _parse_time(row["first_passage_at"], name="path.first_passage_at")
        end = _parse_time(row["end"], name="path.end")
        if not start < end:
            raise SpillbackEndpointError("qualifying path interval is empty")
        starts.append(start)
        family_ids = row["family_ids"]
        chains = row["acquisition_chain_ids"]
        if type(family_ids) is not list or type(chains) is not list:
            raise SpillbackEndpointError("path evidence identities must be arrays")
        if len(family_ids) < 2 or len(family_ids) != len(chains):
            raise SpillbackEndpointError("path evidence-family witness is incomplete")
        checked_families = [_identifier(value, name="path family id") for value in family_ids]
        checked_chains = [_identifier(value, name="path chain id") for value in chains]
        if len(set(checked_families)) != len(checked_families):
            raise SpillbackEndpointError("path family ids must be unique")
        if len(set(checked_chains)) != len(checked_chains):
            raise SpillbackEndpointError("path chains must be distinct")
    if len(set(vertices)) != len(vertices):
        raise SpillbackEndpointError("qualifying path must be vertex-simple")
    if len(set(boundaries)) != len(boundaries):
        raise SpillbackEndpointError("qualifying path cannot repeat a physical boundary")
    if any(later <= earlier for earlier, later in itertools.pairwise(starts)):
        raise SpillbackEndpointError("qualifying path first-passage times must strictly increase")
    return payload


def _issue_path(
    path: tuple[_Passage, ...],
    *,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    evidence: SpillbackEvidence,
) -> QualifyingSpillbackPath:
    payload = {
        "evidence_sha256": evidence._evidence_sha256,
        "graph_sha256": graph._graph_sha256,
        "origin_sha256": origin._origin_sha256,
        "parameters_sha256": parameters._parameters_sha256,
        "passages": [_passage_payload(passage) for passage in path],
        "registry_sha256": registry._registry_sha256,
        # This nested witness shares the assessment wire generation deliberately.
        "schema_version": ASSESSMENT_SCHEMA_VERSION,
    }
    result = object.__new__(QualifyingSpillbackPath)
    raw = _canonical_bytes(payload)
    object.__setattr__(result, "_canonical_bytes", raw)
    object.__setattr__(result, "_path_sha256", _sha256(raw))
    object.__setattr__(result, "_provenance", _PATH_PROVENANCE)
    _validated_path_payload(result)
    return result


class SpillbackEndpointAssessment(_FactoryArtifact):
    """Factory-only, non-authorizing YES/NO/UNKNOWN endpoint assessment."""

    __slots__ = (
        "_assessment_sha256",
        "_canonical_bytes",
        "_path",
        "_provenance",
    )

    @property
    def assessment_sha256(self) -> str:
        _validated_assessment_payload(self)
        return self._assessment_sha256

    @property
    def state(self) -> EndpointState:
        return EndpointState(_validated_assessment_payload(self)["endpoint_state"])

    @property
    def qualifying_path(self) -> QualifyingSpillbackPath | None:
        payload = _validated_assessment_payload(self)
        if payload["qualifying_path_sha256"] is None:
            return None
        path = self._path
        if type(path) is not QualifyingSpillbackPath:
            raise SpillbackEndpointError("assessment qualifying-path witness is absent")
        _validated_path_payload(path)
        if path._path_sha256 != payload["qualifying_path_sha256"]:
            raise SpillbackEndpointError("assessment qualifying-path binding drifted")
        return path

    @property
    def reason_codes(self) -> tuple[str, ...]:
        return tuple(_validated_assessment_payload(self)["reason_codes"])

    @property
    def search_exhaustive(self) -> bool:
        return bool(_validated_assessment_payload(self)["search"]["exhaustive"])

    @property
    def search_states_examined(self) -> int:
        return int(_validated_assessment_payload(self)["search"]["states_examined"])

    @property
    def authority_flags(self) -> MappingProxyType[str, bool]:
        _validated_assessment_payload(self)
        return MappingProxyType(dict(_AUTHORITY_FLAGS))

    @property
    def external_evidence_verified(self) -> bool:
        return False

    @property
    def formal_endpoint_adjudication(self) -> bool:
        return False

    @property
    def research_use_authorized(self) -> bool:
        return False

    @property
    def scientific_claim_established(self) -> bool:
        return False

    def canonical_json_bytes(self) -> bytes:
        _validated_assessment_payload(self)
        return bytes(self._canonical_bytes)


def _validated_assessment_payload(assessment: SpillbackEndpointAssessment) -> dict[str, Any]:
    payload = _strict_internal_payload(
        assessment,
        exact_type=SpillbackEndpointAssessment,
        provenance=_ASSESSMENT_PROVENANCE,
        digest_slot="_assessment_sha256",
        name="spillback assessment",
    )
    _exact_keys(
        payload,
        {
            "authority",
            "endpoint_state",
            "evidence_sha256",
            "graph_sha256",
            "origin_sha256",
            "parameters_sha256",
            "qualifying_path_sha256",
            "reachable_vertex_ids",
            "reason_codes",
            "registry_sha256",
            "schema_version",
            "search",
        },
        name="spillback assessment",
    )
    if payload["schema_version"] != ASSESSMENT_SCHEMA_VERSION:
        raise SpillbackEndpointError("unsupported spillback-assessment schema")
    try:
        state = EndpointState(payload["endpoint_state"])
    except (TypeError, ValueError) as exc:
        raise SpillbackEndpointError("invalid endpoint state") from exc
    for field in (
        "evidence_sha256",
        "graph_sha256",
        "origin_sha256",
        "parameters_sha256",
        "registry_sha256",
    ):
        _sha256_hex(payload[field], name=f"assessment.{field}")
    path_sha = payload["qualifying_path_sha256"]
    if path_sha is not None:
        _sha256_hex(path_sha, name="assessment.qualifying_path_sha256")
    if (state is EndpointState.YES) != (path_sha is not None):
        raise SpillbackEndpointError("YES and qualifying-path presence must agree")
    reachable = payload["reachable_vertex_ids"]
    if type(reachable) is not list:
        raise SpillbackEndpointError("assessment reachable vertices must be an array")
    checked_reachable = [_identifier(value, name="reachable vertex id") for value in reachable]
    if checked_reachable != sorted(checked_reachable) or len(set(checked_reachable)) != len(
        checked_reachable
    ):
        raise SpillbackEndpointError("assessment reachable vertices are not canonical")
    authority = _exact_keys(payload["authority"], set(_AUTHORITY_FLAGS), name="authority flags")
    if authority != dict(_AUTHORITY_FLAGS) or any(
        type(value) is not bool for value in authority.values()
    ):
        raise SpillbackEndpointError("assessment authority flags must all remain false")
    reasons = payload["reason_codes"]
    if type(reasons) is not list:
        raise SpillbackEndpointError("assessment reason codes must be an array")
    checked_reasons = [_identifier(value, name="assessment reason code") for value in reasons]
    if checked_reasons != sorted(set(checked_reasons)):
        raise SpillbackEndpointError("assessment reason codes must be sorted and unique")
    if not set(_PERSISTENT_REASON_CODES).issubset(checked_reasons):
        raise SpillbackEndpointError("persistent non-authority reason codes are missing")
    search = _exact_keys(
        payload["search"],
        {
            "family_combination_checks",
            "family_intersections_complete",
            "max_search_states",
            "states_examined",
            "exhaustive",
        },
        name="assessment search",
    )
    max_states = _exact_int(
        search["max_search_states"],
        name="assessment max_search_states",
        minimum=1,
        maximum=MAX_SEARCH_STATES,
    )
    examined = _exact_int(
        search["states_examined"],
        name="assessment states_examined",
        minimum=0,
        maximum=max_states,
    )
    _exact_int(
        search["family_combination_checks"],
        name="assessment family combination checks",
        minimum=0,
        maximum=MAX_FAMILY_COMBINATION_CHECKS + 1,
    )
    exhaustive = _exact_bool(search["exhaustive"], name="assessment search exhaustive")
    intersections_complete = _exact_bool(
        search["family_intersections_complete"],
        name="assessment family intersections complete",
    )
    if state is EndpointState.NO and (not exhaustive or not intersections_complete):
        raise SpillbackEndpointError("NO requires exhaustive path and interval search")
    if examined > max_states:
        raise SpillbackEndpointError("assessment search accounting exceeds its cap")
    return payload


def _issue_assessment(
    *,
    state: EndpointState,
    path: QualifyingSpillbackPath | None,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    evidence: SpillbackEvidence,
    reachable_vertex_ids: tuple[str, ...],
    reason_codes: tuple[str, ...],
    family_combination_checks: int,
    family_intersections_complete: bool,
    states_examined: int,
    search_exhaustive: bool,
) -> SpillbackEndpointAssessment:
    payload = {
        "authority": dict(_AUTHORITY_FLAGS),
        "endpoint_state": state.value,
        "evidence_sha256": evidence._evidence_sha256,
        "graph_sha256": graph._graph_sha256,
        "origin_sha256": origin._origin_sha256,
        "parameters_sha256": parameters._parameters_sha256,
        "qualifying_path_sha256": None if path is None else path._path_sha256,
        "reachable_vertex_ids": list(reachable_vertex_ids),
        "reason_codes": sorted({*_PERSISTENT_REASON_CODES, *reason_codes}),
        "registry_sha256": registry._registry_sha256,
        "schema_version": ASSESSMENT_SCHEMA_VERSION,
        "search": {
            "exhaustive": search_exhaustive,
            "family_combination_checks": family_combination_checks,
            "family_intersections_complete": family_intersections_complete,
            "max_search_states": parameters.max_search_states,
            "states_examined": states_examined,
        },
    }
    assessment = object.__new__(SpillbackEndpointAssessment)
    raw = _canonical_bytes(payload)
    object.__setattr__(assessment, "_assessment_sha256", _sha256(raw))
    object.__setattr__(assessment, "_canonical_bytes", raw)
    object.__setattr__(assessment, "_path", path)
    object.__setattr__(assessment, "_provenance", _ASSESSMENT_PROVENANCE)
    _validated_assessment_payload(assessment)
    return assessment


def evaluate_spillback_endpoint(
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    evidence: SpillbackEvidence,
) -> SpillbackEndpointAssessment:
    """Derive a non-authorizing follow-up endpoint; never a landmark risk set.

    YES is existential.  NO is emitted only after exhaustive bounded path search
    and complete conflict-free, independent-chain full-window coverage of every
    origin-reachable vertex.  Every other case remains UNKNOWN.
    """

    (
        graph_payload,
        origin_payload,
        _,
        parameters_payload,
        evidence_payload,
    ) = _cross_validate_bindings(graph, origin, registry, parameters, evidence)
    assert evidence_payload is not None
    issue_at = _parse_time(origin_payload["issue_at"], name="origin.issue_at")
    horizon = timedelta(microseconds=parameters_payload["horizon_microseconds"])
    minimum_duration = timedelta(microseconds=parameters_payload["minimum_duration_microseconds"])
    window_end = issue_at + horizon
    policy = parameters_payload["policy"]
    minimum_chains = policy["minimum_distinct_acquisition_chains"]
    boundary_by_vertex = {
        row["vertex_id"]: row["physical_boundary_id"] for row in graph_payload["vertices"]
    }
    adjacency_lists: dict[str, list[str]] = defaultdict(list)
    for row in graph_payload["arcs"]:
        adjacency_lists[row["downstream_obstruction_vertex_id"]].append(
            row["immediately_upstream_discharge_vertex_id"]
        )
    adjacency = {
        vertex: tuple(sorted(neighbours)) for vertex, neighbours in adjacency_lists.items()
    }
    origins = tuple(origin_payload["origin_vertex_ids"])
    reachable = _reachable_vertices(adjacency, origins)
    reachable_boundaries = {vertex_id: boundary_by_vertex[vertex_id] for vertex_id in reachable}
    records_by_vertex_lists: dict[str, list[VertexFamilyEvidence]] = defaultdict(list)
    for row in evidence_payload["records"]:
        record = _record_from_payload(row)
        records_by_vertex_lists[record.vertex_id].append(record)
    records_by_vertex = {
        vertex: tuple(sorted(records, key=lambda record: record.family_id))
        for vertex, records in records_by_vertex_lists.items()
    }
    passages_by_vertex, intersections_complete, combination_checks = _derive_passages(
        records_by_vertex=records_by_vertex,
        boundary_by_vertex=reachable_boundaries,
        issue_at=issue_at,
        window_end=window_end,
        minimum_duration=minimum_duration,
        minimum_chains=minimum_chains,
    )
    passages_by_vertex = _restrict_to_physical_boundary_first_passages(
        passages_by_vertex,
        records_by_vertex=records_by_vertex,
        boundary_by_vertex=reachable_boundaries,
        issue_at=issue_at,
        minimum_chains=minimum_chains,
    )
    if intersections_complete:
        found, states_examined, path_search_complete = _find_path(
            adjacency=adjacency,
            passages_by_vertex=passages_by_vertex,
            origins=origins,
            k=parameters_payload["k_distinct_boundaries"],
            max_search_states=parameters_payload["max_search_states"],
        )
    else:
        found = None
        states_examined = 0
        path_search_complete = False
    if found is not None:
        path = _issue_path(
            found,
            graph=graph,
            origin=origin,
            registry=registry,
            parameters=parameters,
            evidence=evidence,
        )
        return _issue_assessment(
            state=EndpointState.YES,
            path=path,
            graph=graph,
            origin=origin,
            registry=registry,
            parameters=parameters,
            evidence=evidence,
            reachable_vertex_ids=reachable,
            reason_codes=("QUALIFYING_PATH_FOUND_INTERNAL_RECORDS_ONLY",),
            family_combination_checks=combination_checks,
            family_intersections_complete=intersections_complete,
            states_examined=states_examined,
            search_exhaustive=path_search_complete,
        )
    search_complete = intersections_complete and path_search_complete
    if search_complete:
        full_negative_domain = all(
            _has_full_conflict_free_coverage(
                records_by_vertex.get(vertex, ()),
                window_start=issue_at,
                window_end=window_end,
                minimum_chains=minimum_chains,
            )
            for vertex in reachable
        )
    else:
        full_negative_domain = False
    if full_negative_domain:
        state = EndpointState.NO
        reasons = ("EXHAUSTIVE_SEARCH_FULL_REACHABLE_DOMAIN_COVERAGE",)
    else:
        state = EndpointState.UNKNOWN
        if not intersections_complete:
            reasons = ("FAMILY_INTERSECTION_SEARCH_CAP_EXHAUSTED",)
        elif not path_search_complete:
            reasons = ("PATH_SEARCH_CAP_EXHAUSTED",)
        else:
            reasons = ("INCOMPLETE_OR_CONFLICTING_REACHABLE_DOMAIN_EVIDENCE",)
    return _issue_assessment(
        state=state,
        path=None,
        graph=graph,
        origin=origin,
        registry=registry,
        parameters=parameters,
        evidence=evidence,
        reachable_vertex_ids=reachable,
        reason_codes=reasons,
        family_combination_checks=combination_checks,
        family_intersections_complete=intersections_complete,
        states_examined=states_examined,
        search_exhaustive=search_complete,
    )


def validate_spillback_assessment(
    assessment: SpillbackEndpointAssessment,
    *,
    graph: MovementSpillbackGraph,
    origin: SealedEventOrigin,
    registry: EvidenceFamilyRegistry,
    parameters: SpillbackEndpointParameters,
    evidence: SpillbackEvidence,
) -> bool:
    """Recompute and compare a sealed assessment at a consumer boundary."""

    _cross_validate_bindings(graph, origin, registry, parameters, evidence)
    supplied = _validated_assessment_payload(assessment)
    expected_bindings = {
        "evidence_sha256": evidence._evidence_sha256,
        "graph_sha256": graph._graph_sha256,
        "origin_sha256": origin._origin_sha256,
        "parameters_sha256": parameters._parameters_sha256,
        "registry_sha256": registry._registry_sha256,
    }
    if any(supplied[field] != digest for field, digest in expected_bindings.items()):
        raise SpillbackEndpointError("assessment input binding drifted")
    regenerated = evaluate_spillback_endpoint(graph, origin, registry, parameters, evidence)
    if assessment._canonical_bytes != regenerated._canonical_bytes:
        raise SpillbackEndpointError("assessment differs from deterministic re-evaluation")
    if assessment._assessment_sha256 != regenerated._assessment_sha256:
        raise SpillbackEndpointError("assessment digest differs from deterministic re-evaluation")
    if supplied["qualifying_path_sha256"] is not None:
        supplied_path = assessment.qualifying_path
        regenerated_path = regenerated.qualifying_path
        if supplied_path is None or regenerated_path is None:
            raise SpillbackEndpointError("assessment path witness is incomplete")
        if supplied_path._canonical_bytes != regenerated_path._canonical_bytes:
            raise SpillbackEndpointError("assessment path differs from deterministic re-evaluation")
    return True


__all__ = [
    "ARC_SEMANTICS",
    "ASSESSMENT_SCHEMA_VERSION",
    "CANDIDATE_POLICY_STATUS",
    "CandidateEndpointPolicy",
    "EndpointState",
    "EvidenceFamily",
    "EvidenceFamilyRegistry",
    "MAX_EVIDENCE_FAMILIES",
    "MAX_EVIDENCE_RECORDS",
    "MAX_GRAPH_ARCS",
    "MAX_GRAPH_VERTICES",
    "MAX_INTERVALS_PER_SERIES",
    "MAX_K",
    "MAX_SEARCH_STATES",
    "MovementSpillbackGraph",
    "MovementVertex",
    "QualifyingSpillbackPath",
    "SPATIAL_EVIDENCE_KIND",
    "SealedEventOrigin",
    "SpillbackEndpointAssessment",
    "SpillbackEndpointError",
    "SpillbackEndpointParameters",
    "SpillbackEvidence",
    "TimeInterval",
    "UpstreamInfluenceArc",
    "VertexFamilyEvidence",
    "build_endpoint_parameters",
    "build_evidence_family_registry",
    "build_movement_spillback_graph",
    "build_spillback_evidence",
    "evaluate_spillback_endpoint",
    "issue_event_origin",
    "validate_spillback_assessment",
]
