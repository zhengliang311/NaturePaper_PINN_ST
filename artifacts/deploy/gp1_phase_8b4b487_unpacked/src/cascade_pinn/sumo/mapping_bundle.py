"""Fail-closed T2 compiled-road-network and event-baseline evidence binding.

The bundle is built from concrete compiled ``.net.xml`` bytes.  The existing
netconvert structural validator is rerun during construction, so no caller-
supplied movement table or compiled-network digest is trusted.  This module
does not import TraCI and cannot start or advance a SUMO simulation.
"""

from __future__ import annotations

import hashlib
import json
import math
import struct
import unicodedata
from dataclasses import dataclass, field
from numbers import Integral, Real
from xml.etree import ElementTree

from .netconvert_validation import validate_compiled_network_xml


BASELINE_STATE_BINDING_SCHEMA_VERSION = "2.0.0"
MAPPING_SCHEMA_VERSION = "T2-MAPPING-BINDING-v1.0.0"
MAPPING_NORMALIZATION = (
    "exact_UTF-8_identifiers_sorted_records_no_path_aliases_and_"
    "integer_link_indices"
)
COMPILED_NETWORK_NORMALIZATION = "NET_ROOT_ELEMENTTREE_UTF8_LF_v1"
EVENT_LANE_IDS = ("u_c_0", "u_c_1")
PASSENGER_CLASS = "passenger"

MAPPING_PREIMAGE_FIELD_ORDER = (
    "baseline_state_binding_schema_version",
    "mapping_schema_version",
    "mapping_normalization",
    "compiled_network_sha256",
    "verified_full_12_movement_via_records",
    "derived_via_to_affected_lane_pairs",
    "road_lane_model_to_sumo_mapping_records",
)
BASELINE_PREIMAGE_FIELD_ORDER = (
    *MAPPING_PREIMAGE_FIELD_ORDER,
    "event_lane_baseline_records",
)

_MAPPING_DOMAINS = frozenset({"road", "lane", "movement", "tls"})
_ROAD_LANE_COUNTS = {
    "u_w": 2,
    "u_c": 2,
    "u_e": 1,
    "l_w": 2,
    "l_c": 2,
    "l_e": 1,
    "x1_down": 1,
    "x1_up": 1,
    "x2_down": 1,
    "x2_up": 1,
}
_EXPECTED_LANE_IDS = frozenset(
    f"{road_id}_{lane_index}"
    for road_id, lane_count in _ROAD_LANE_COUNTS.items()
    for lane_index in range(lane_count)
)
_EXPECTED_TLS_IDS = frozenset({"U1", "L1", "U2", "L2"})
_SEVERITY_AFFECTED_LANES = {
    "PARTIAL_ONE_OF_TWO_LANES": ("u_c_1",),
    "FULL_TWO_OF_TWO_LANES": ("u_c_0", "u_c_1"),
}
_SEVERITY_ENTRY_MOVEMENTS = {
    "PARTIAL_ONE_OF_TWO_LANES": ("U1_ST",),
    "FULL_TWO_OF_TWO_LANES": ("U1_MERGE", "U1_ST"),
}


def _identifier(value: object, *, name: str) -> str:
    if type(value) is not str or not value:
        raise ValueError(f"{name} must be a nonempty exact str")
    if unicodedata.normalize("NFC", value) != value:
        raise ValueError(f"{name} must already be Unicode NFC normalized")
    if any(
        character.isspace()
        or unicodedata.category(character).startswith("C")
        for character in value
    ):
        raise ValueError(f"{name} must not contain whitespace or controls")
    if "/" in value or "\\" in value:
        raise ValueError(f"{name} must not be a path or path alias")
    return value


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise ValueError(f"{name} must be lowercase SHA-256 hexadecimal")
    if any(character not in "0123456789abcdef" for character in value):
        raise ValueError(f"{name} must be lowercase SHA-256 hexadecimal")
    return value


def _strict_nonnegative_int(value: object, *, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be an integer, not bool")
    result = int(value)
    if result < 0:
        raise ValueError(f"{name} must be nonnegative")
    return result


def _strict_positive_float(value: object, *, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a real scalar, not bool")
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and strictly positive")
    return result


def _class_tuple(value: object, *, name: str) -> tuple[str, ...]:
    if type(value) is not tuple:
        raise TypeError(f"{name} must be an exact tuple")
    result = tuple(_identifier(item, name=f"{name} item") for item in value)
    if len(set(result)) != len(result):
        raise ValueError(f"{name} must not contain duplicates")
    return tuple(sorted(result))


def _canonical_json_bytes(payload: object) -> bytes:
    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _digest(payload: object) -> str:
    return hashlib.sha256(_canonical_json_bytes(payload)).hexdigest()


def _binary64_hex(value: float) -> str:
    return struct.pack(">d", value).hex()


@dataclass(frozen=True, slots=True, order=True)
class MovementViaRecord:
    """One verified model movement and exact compiled SUMO controlled link."""

    movement_id: str
    tls_id: str
    from_lane_id: str
    to_lane_id: str
    exact_via_lane_id: str
    tls_link_index: int

    def __post_init__(self) -> None:
        for field_name in (
            "movement_id",
            "tls_id",
            "from_lane_id",
            "to_lane_id",
            "exact_via_lane_id",
        ):
            object.__setattr__(
                self,
                field_name,
                _identifier(getattr(self, field_name), name=field_name),
            )
        object.__setattr__(
            self,
            "tls_link_index",
            _strict_nonnegative_int(
                self.tls_link_index,
                name="tls_link_index",
            ),
        )

    def payload(self) -> dict[str, object]:
        return {
            "exact_via_lane_id": self.exact_via_lane_id,
            "from_lane_id": self.from_lane_id,
            "movement_id": self.movement_id,
            "tls_id": self.tls_id,
            "tls_link_index": self.tls_link_index,
            "to_lane_id": self.to_lane_id,
        }


@dataclass(frozen=True, slots=True, order=True)
class ViaAffectedLanePair:
    """A severity-specific exact-via to affected-lane derivation."""

    severity_id: str
    entry_movement_id: str
    exact_via_lane_id: str
    affected_lane_id: str

    def __post_init__(self) -> None:
        for field_name in (
            "severity_id",
            "entry_movement_id",
            "exact_via_lane_id",
            "affected_lane_id",
        ):
            object.__setattr__(
                self,
                field_name,
                _identifier(getattr(self, field_name), name=field_name),
            )

    def payload(self) -> dict[str, str]:
        return {
            "affected_lane_id": self.affected_lane_id,
            "entry_movement_id": self.entry_movement_id,
            "exact_via_lane_id": self.exact_via_lane_id,
            "severity_id": self.severity_id,
        }


@dataclass(frozen=True, slots=True, order=True)
class ModelSumoMappingRecord:
    """One semantic road-traffic model identifier to SUMO identifier row."""

    mapping_domain: str
    model_identifier: str
    sumo_identifier: str

    def __post_init__(self) -> None:
        domain = _identifier(self.mapping_domain, name="mapping_domain")
        if domain not in _MAPPING_DOMAINS:
            raise ValueError("mapping_domain is not road, lane, movement, or tls")
        object.__setattr__(self, "mapping_domain", domain)
        object.__setattr__(
            self,
            "model_identifier",
            _identifier(self.model_identifier, name="model_identifier"),
        )
        object.__setattr__(
            self,
            "sumo_identifier",
            _identifier(self.sumo_identifier, name="sumo_identifier"),
        )

    def payload(self) -> dict[str, str]:
        return {
            "mapping_domain": self.mapping_domain,
            "model_identifier": self.model_identifier,
            "sumo_identifier": self.sumo_identifier,
        }


@dataclass(frozen=True, slots=True, order=True)
class EventLaneBaselineRecord:
    """Concrete pre-step permission and maximum speed for one event lane."""

    lane_id: str
    allowed_classes: tuple[str, ...]
    disallowed_classes: tuple[str, ...]
    max_speed_mps: float

    def __post_init__(self) -> None:
        lane_id = _identifier(self.lane_id, name="lane_id")
        allowed = _class_tuple(self.allowed_classes, name="allowed_classes")
        disallowed = _class_tuple(
            self.disallowed_classes,
            name="disallowed_classes",
        )
        if set(allowed).intersection(disallowed):
            raise ValueError("allowed and disallowed classes must not overlap")
        passenger_allowed = (
            PASSENGER_CLASS not in disallowed
            and (not allowed or PASSENGER_CLASS in allowed)
        )
        if not passenger_allowed:
            raise ValueError("event-lane baseline must effectively allow passenger")
        speed = _strict_positive_float(self.max_speed_mps, name="max_speed_mps")
        object.__setattr__(self, "lane_id", lane_id)
        object.__setattr__(self, "allowed_classes", allowed)
        object.__setattr__(self, "disallowed_classes", disallowed)
        object.__setattr__(self, "max_speed_mps", speed)

    @property
    def max_speed_ieee754_hex(self) -> str:
        return _binary64_hex(self.max_speed_mps)

    def payload(self) -> dict[str, object]:
        return {
            "allowed_classes": list(self.allowed_classes),
            "disallowed_classes": list(self.disallowed_classes),
            "lane_id": self.lane_id,
            "max_speed_ieee754_hex": self.max_speed_ieee754_hex,
            "max_speed_mps": self.max_speed_mps,
        }

_FROZEN_MOVEMENT_RECORDS = tuple(
    sorted(
        (
            MovementViaRecord("U1_ST", "U1", "u_w_1", "u_c_1", ":U1_2_0", 0),
            MovementViaRecord(
                "U1_DIV",
                "U1",
                "u_w_0",
                "x1_down_0",
                ":U1_1_0",
                1,
            ),
            MovementViaRecord(
                "U1_MERGE",
                "U1",
                "x1_up_0",
                "u_c_0",
                ":U1_0_0",
                2,
            ),
            MovementViaRecord("L1_ST", "L1", "l_w_0", "l_c_0", ":L1_1_0", 0),
            MovementViaRecord(
                "L1_DIV",
                "L1",
                "l_w_1",
                "x1_up_0",
                ":L1_2_0",
                1,
            ),
            MovementViaRecord(
                "L1_MERGE",
                "L1",
                "x1_down_0",
                "l_c_1",
                ":L1_0_0",
                2,
            ),
            MovementViaRecord("U2_ST", "U2", "u_c_1", "u_e_0", ":U2_2_0", 0),
            MovementViaRecord(
                "U2_DIV",
                "U2",
                "u_c_0",
                "x2_down_0",
                ":U2_1_0",
                1,
            ),
            MovementViaRecord(
                "U2_MERGE",
                "U2",
                "x2_up_0",
                "u_e_0",
                ":U2_0_0",
                2,
            ),
            MovementViaRecord("L2_ST", "L2", "l_c_0", "l_e_0", ":L2_1_0", 0),
            MovementViaRecord(
                "L2_DIV",
                "L2",
                "l_c_1",
                "x2_up_0",
                ":L2_2_0",
                1,
            ),
            MovementViaRecord(
                "L2_MERGE",
                "L2",
                "x2_down_0",
                "l_e_0",
                ":L2_0_0",
                2,
            ),
        ),
        key=lambda row: row.movement_id,
    )
)


def _mapping_rows() -> tuple[ModelSumoMappingRecord, ...]:
    road_rows = (
        ("UPPER_CORRIDOR_WEST_ROAD", "u_w"),
        ("UPPER_CORRIDOR_EVENT_ROAD", "u_c"),
        ("UPPER_CORRIDOR_EAST_ROAD", "u_e"),
        ("LOWER_CORRIDOR_WEST_ROAD", "l_w"),
        ("LOWER_CORRIDOR_CENTRAL_ROAD", "l_c"),
        ("LOWER_CORRIDOR_EAST_ROAD", "l_e"),
        ("CROSS_SECTION_1_DOWN_ROAD", "x1_down"),
        ("CROSS_SECTION_1_UP_ROAD", "x1_up"),
        ("CROSS_SECTION_2_DOWN_ROAD", "x2_down"),
        ("CROSS_SECTION_2_UP_ROAD", "x2_up"),
    )
    lane_rows = (
        ("UPPER_WEST_DIVERSION_LANE", "u_w_0"),
        ("UPPER_WEST_STRAIGHT_LANE", "u_w_1"),
        ("UPPER_EVENT_MERGE_DIVERSION_LANE", "u_c_0"),
        ("UPPER_EVENT_STRAIGHT_LANE", "u_c_1"),
        ("UPPER_EAST_SHARED_EXIT_LANE", "u_e_0"),
        ("LOWER_WEST_STRAIGHT_LANE", "l_w_0"),
        ("LOWER_WEST_DIVERSION_LANE", "l_w_1"),
        ("LOWER_CENTRAL_STRAIGHT_LANE", "l_c_0"),
        ("LOWER_CENTRAL_MERGE_DIVERSION_LANE", "l_c_1"),
        ("LOWER_EAST_SHARED_EXIT_LANE", "l_e_0"),
        ("CROSS_SECTION_1_DOWN_LANE", "x1_down_0"),
        ("CROSS_SECTION_1_UP_LANE", "x1_up_0"),
        ("CROSS_SECTION_2_DOWN_LANE", "x2_down_0"),
        ("CROSS_SECTION_2_UP_LANE", "x2_up_0"),
    )
    tls_rows = (
        ("UPPER_UPSTREAM_SIGNAL", "U1"),
        ("LOWER_UPSTREAM_SIGNAL", "L1"),
        ("UPPER_DOWNSTREAM_SIGNAL", "U2"),
        ("LOWER_DOWNSTREAM_SIGNAL", "L2"),
    )
    result = [
        ModelSumoMappingRecord("road", model_id, sumo_id)
        for model_id, sumo_id in road_rows
    ]
    result.extend(
        ModelSumoMappingRecord("lane", model_id, sumo_id)
        for model_id, sumo_id in lane_rows
    )
    result.extend(
        ModelSumoMappingRecord(
            "movement",
            record.movement_id,
            f"{record.tls_id}[{record.tls_link_index}]",
        )
        for record in _FROZEN_MOVEMENT_RECORDS
    )
    result.extend(
        ModelSumoMappingRecord("tls", model_id, sumo_id)
        for model_id, sumo_id in tls_rows
    )
    return tuple(
        sorted(
            result,
            key=lambda row: (row.mapping_domain, row.model_identifier),
        )
    )


_FROZEN_MODEL_SUMO_MAPPING_RECORDS = _mapping_rows()


def _assert_model_mapping_resolves(
    network_xml: bytes,
    movements: tuple[MovementViaRecord, ...],
) -> None:
    try:
        root = ElementTree.fromstring(network_xml)
    except ElementTree.ParseError as error:
        raise ValueError("compiled network XML cannot be resolved") from error
    roads = {
        row.attrib.get("id")
        for row in root.findall("edge")
        if not row.attrib.get("id", "").startswith(":")
        and row.attrib.get("function") != "internal"
    }
    lanes = {
        lane.attrib.get("id")
        for edge in root.findall("edge")
        if not edge.attrib.get("id", "").startswith(":")
        and edge.attrib.get("function") != "internal"
        for lane in edge.findall("lane")
    }
    tls_ids = {row.attrib.get("id") for row in root.findall("tlLogic")}
    movement_refs = {
        f"{row.tls_id}[{row.tls_link_index}]" for row in movements
    }
    if roads != set(_ROAD_LANE_COUNTS):
        raise ValueError("road mapping does not resolve to the exact compiled roads")
    if lanes != set(_EXPECTED_LANE_IDS):
        raise ValueError("lane mapping does not resolve to the exact compiled lanes")
    if tls_ids != set(_EXPECTED_TLS_IDS):
        raise ValueError("TLS mapping does not resolve to the exact compiled signals")

    observed_by_domain = {
        "road": roads,
        "lane": lanes,
        "movement": movement_refs,
        "tls": tls_ids,
    }
    for domain in _MAPPING_DOMAINS:
        mapped = {
            row.sumo_identifier
            for row in _FROZEN_MODEL_SUMO_MAPPING_RECORDS
            if row.mapping_domain == domain
        }
        if mapped != observed_by_domain[domain]:
            raise ValueError(f"{domain} model-to-SUMO mapping is incomplete or extra")

def _rebuild_movement_record(value: object) -> MovementViaRecord:
    if type(value) is not MovementViaRecord:
        raise TypeError("movement records must be exact MovementViaRecord values")
    return MovementViaRecord(
        value.movement_id,
        value.tls_id,
        value.from_lane_id,
        value.to_lane_id,
        value.exact_via_lane_id,
        value.tls_link_index,
    )


def _rebuild_baseline_record(value: object) -> EventLaneBaselineRecord:
    if type(value) is not EventLaneBaselineRecord:
        raise TypeError(
            "baseline records must be exact EventLaneBaselineRecord values"
        )
    return EventLaneBaselineRecord(
        value.lane_id,
        value.allowed_classes,
        value.disallowed_classes,
        value.max_speed_mps,
    )


def _movement_records_from_report(report: dict[str, object]) -> tuple[MovementViaRecord, ...]:
    rows = report.get("movement_bindings")
    if type(rows) is not list or any(type(row) is not dict for row in rows):
        raise ValueError("compiled-network report has malformed movement bindings")
    result = tuple(
        sorted(
            (
                MovementViaRecord(
                    row["movement_id"],
                    row["tls"],
                    row["from_lane"],
                    row["to_lane"],
                    row["via_lane"],
                    row["linkIndex"],
                )
                for row in rows
            ),
            key=lambda record: record.movement_id,
        )
    )
    if len(result) != 12 or result != _FROZEN_MOVEMENT_RECORDS:
        raise ValueError("compiled network is not the complete frozen 12-movement map")
    return result


def derive_via_to_affected_lane_pairs(
    movement_records: tuple[MovementViaRecord, ...],
) -> tuple[ViaAffectedLanePair, ...]:
    """Derive and cross-check all severity-specific exact-via target pairs."""

    if type(movement_records) is not tuple:
        raise TypeError("movement_records must be an exact tuple")
    rebuilt = tuple(
        sorted(
            (_rebuild_movement_record(value) for value in movement_records),
            key=lambda record: record.movement_id,
        )
    )
    if len(rebuilt) != 12 or rebuilt != _FROZEN_MOVEMENT_RECORDS:
        raise ValueError("movement records are missing, duplicated, extra, or drifted")
    by_target: dict[str, list[MovementViaRecord]] = {}
    for record in rebuilt:
        by_target.setdefault(record.to_lane_id, []).append(record)

    pairs: list[ViaAffectedLanePair] = []
    for severity_id, affected_lanes in _SEVERITY_AFFECTED_LANES.items():
        selected: list[MovementViaRecord] = []
        for lane_id in affected_lanes:
            entries = by_target.get(lane_id, [])
            if len(entries) != 1:
                raise ValueError("affected lane has a missing or ambiguous entry movement")
            selected.append(entries[0])
        entry_ids = tuple(sorted(record.movement_id for record in selected))
        if entry_ids != _SEVERITY_ENTRY_MOVEMENTS[severity_id]:
            raise ValueError("severity entry movements drifted from the frozen geometry")
        pairs.extend(
            ViaAffectedLanePair(
                severity_id,
                record.movement_id,
                record.exact_via_lane_id,
                record.to_lane_id,
            )
            for record in selected
        )
    normalized = tuple(
        sorted(
            pairs,
            key=lambda row: (
                row.severity_id,
                row.exact_via_lane_id,
                row.affected_lane_id,
            ),
        )
    )
    identities = tuple(
        (row.severity_id, row.exact_via_lane_id, row.affected_lane_id)
        for row in normalized
    )
    if len(identities) != len(set(identities)):
        raise ValueError("derived exact-via pairs are duplicated or ambiguous")
    return normalized


@dataclass(frozen=True, slots=True)
class MappingBaselineBundle:
    """Immutable, self-derived baseline binding for one compiled T2 network."""

    _compiled_network_xml: bytes = field(repr=False, compare=False)
    _netconvert_version: str = field(repr=False, compare=False)
    event_lane_baseline_records: tuple[EventLaneBaselineRecord, ...]
    compiled_network_sha256: str = field(init=False)
    verified_full_12_movement_via_records: tuple[MovementViaRecord, ...] = field(
        init=False
    )
    derived_via_to_affected_lane_pairs: tuple[ViaAffectedLanePair, ...] = field(
        init=False
    )
    road_lane_model_to_sumo_mapping_records: tuple[
        ModelSumoMappingRecord, ...
    ] = field(init=False)

    def __post_init__(self) -> None:
        if type(self._compiled_network_xml) is not bytes:
            raise TypeError("compiled_network_xml must be exact bytes")
        if not self._compiled_network_xml:
            raise ValueError("compiled_network_xml must not be empty")
        if type(self.event_lane_baseline_records) is not tuple:
            raise TypeError("event_lane_baseline_records must be an exact tuple")
        baselines = tuple(
            sorted(
                (
                    _rebuild_baseline_record(value)
                    for value in self.event_lane_baseline_records
                ),
                key=lambda record: record.lane_id,
            )
        )
        if tuple(record.lane_id for record in baselines) != EVENT_LANE_IDS:
            raise ValueError(
                f"baseline must contain exactly event lanes {EVENT_LANE_IDS!r}"
            )

        report = validate_compiled_network_xml(
            self._compiled_network_xml,
            netconvert_version=self._netconvert_version,
        )
        compiled = report.get("compiled_network")
        if type(compiled) is not dict:
            raise ValueError("compiled-network validation did not return hash material")
        if compiled.get("normalization") != COMPILED_NETWORK_NORMALIZATION:
            raise ValueError("compiled-network normalization is not frozen")
        compiled_hash = _sha256_hex(
            compiled.get("sha256"),
            name="compiled_network_sha256",
        )
        movements = _movement_records_from_report(report)
        _assert_model_mapping_resolves(self._compiled_network_xml, movements)
        pairs = derive_via_to_affected_lane_pairs(movements)

        object.__setattr__(self, "event_lane_baseline_records", baselines)
        object.__setattr__(self, "compiled_network_sha256", compiled_hash)
        object.__setattr__(
            self,
            "verified_full_12_movement_via_records",
            movements,
        )
        object.__setattr__(
            self,
            "derived_via_to_affected_lane_pairs",
            pairs,
        )
        object.__setattr__(
            self,
            "road_lane_model_to_sumo_mapping_records",
            _FROZEN_MODEL_SUMO_MAPPING_RECORDS,
        )

    def mapping_preimage_payload(self) -> dict[str, object]:
        return {
            "baseline_state_binding_schema_version": (
                BASELINE_STATE_BINDING_SCHEMA_VERSION
            ),
            "compiled_network_sha256": self.compiled_network_sha256,
            "derived_via_to_affected_lane_pairs": [
                row.payload() for row in self.derived_via_to_affected_lane_pairs
            ],
            "mapping_normalization": MAPPING_NORMALIZATION,
            "mapping_schema_version": MAPPING_SCHEMA_VERSION,
            "road_lane_model_to_sumo_mapping_records": [
                row.payload()
                for row in self.road_lane_model_to_sumo_mapping_records
            ],
            "verified_full_12_movement_via_records": [
                row.payload()
                for row in self.verified_full_12_movement_via_records
            ],
        }

    def baseline_preimage_payload(self) -> dict[str, object]:
        return {
            **self.mapping_preimage_payload(),
            "event_lane_baseline_records": [
                row.payload() for row in self.event_lane_baseline_records
            ],
        }

    @property
    def mapping_bundle_sha256(self) -> str:
        return _digest(self.mapping_preimage_payload())

    @property
    def baseline_state_sha256(self) -> str:
        return _digest(self.baseline_preimage_payload())

    def artifact_payload(self) -> dict[str, object]:
        return {
            **self.baseline_preimage_payload(),
            "baseline_state_sha256": self.baseline_state_sha256,
            "mapping_bundle_sha256": self.mapping_bundle_sha256,
        }

    def canonical_json_bytes(self) -> bytes:
        return _canonical_json_bytes(self.artifact_payload())

    @property
    def artifact_sha256(self) -> str:
        return hashlib.sha256(self.canonical_json_bytes()).hexdigest()


def build_mapping_baseline_bundle(
    *,
    compiled_network_xml: bytes,
    netconvert_version: str,
    event_lane_baseline_records: tuple[EventLaneBaselineRecord, ...],
) -> MappingBaselineBundle:
    """Build a bundle only after revalidating the concrete compiled network."""

    return MappingBaselineBundle(
        compiled_network_xml,
        netconvert_version,
        event_lane_baseline_records,
    )


def validate_mapping_baseline_bundle(
    value: MappingBaselineBundle,
    *,
    compiled_network_xml: bytes,
    netconvert_version: str,
    expected_event_lane_baseline_records: tuple[
        EventLaneBaselineRecord, ...
    ],
) -> MappingBaselineBundle:
    """Rebuild from independent concrete material and reject object drift."""

    if type(value) is not MappingBaselineBundle:
        raise TypeError("value must be an exact MappingBaselineBundle")
    expected = build_mapping_baseline_bundle(
        compiled_network_xml=compiled_network_xml,
        netconvert_version=netconvert_version,
        event_lane_baseline_records=expected_event_lane_baseline_records,
    )
    if value.canonical_json_bytes() != expected.canonical_json_bytes():
        raise ValueError("mapping baseline bundle does not match concrete material")
    return expected


def load_and_validate_mapping_baseline_bundle(
    artifact: bytes,
    *,
    compiled_network_xml: bytes,
    netconvert_version: str,
    expected_event_lane_baseline_records: tuple[
        EventLaneBaselineRecord, ...
    ],
) -> MappingBaselineBundle:
    """Validate canonical artifact bytes against independently supplied material."""

    if type(artifact) is not bytes:
        raise TypeError("artifact must be exact bytes")
    if artifact.startswith(b"\xef\xbb\xbf") or b"\r" in artifact:
        raise ValueError("artifact must be UTF-8/LF without BOM or CR")
    if not artifact.endswith(b"\n") or artifact.endswith(b"\n\n"):
        raise ValueError("artifact must contain exactly one terminal LF")
    try:
        decoded = artifact.decode("utf-8")
        payload = json.loads(
            decoded,
            parse_constant=lambda value: (_ for _ in ()).throw(
                ValueError(f"nonfinite JSON token is forbidden: {value}")
            ),
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("artifact is not strict UTF-8 JSON") from error
    if type(payload) is not dict:
        raise ValueError("artifact root must be an object")

    expected = build_mapping_baseline_bundle(
        compiled_network_xml=compiled_network_xml,
        netconvert_version=netconvert_version,
        event_lane_baseline_records=expected_event_lane_baseline_records,
    )
    if artifact != expected.canonical_json_bytes():
        raise ValueError(
            "artifact is noncanonical, forged, or mismatched to concrete material"
        )
    return expected
