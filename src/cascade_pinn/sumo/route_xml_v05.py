"""Canonical T2 v0.5 SUMO route XML rendering and strict reverification.

This module consumes only canonical demand-bundle bytes. Every public entry
reverifies those bytes by fixed-authority regeneration before reading their
contents. It does not import SUMO, TraCI, sumolib, or execute any traffic step.
The resulting XML and records are non-authorizing development inputs while all
v0.5 execution gates remain HOLD/NOT_RUN.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any
from xml.parsers import expat

from . import demand_v05 as _demand_v05

ROUTE_XML_SCHEMA_VERSION = "T2-SUMO-ROUTE-XML-v0.1.0"
REVERIFICATION_SCHEMA_VERSION = "T2-ROUTE-XML-REVERIFICATION-v0.1.0"
FROZEN_CONTRACT_ARTIFACT_SHA256 = (
    "7eef4f885a6374941a1c0ee1900419a97b4d1c4f393ed0cb9b7635b439cb954e"
)
FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256 = (
    "e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0"
)
GATE_DECISION = "HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN"
EXECUTION_STATUS = "NOT_RUN"
DB_SV01_STATUS = "NOT_RUN"
REVERIFICATION_STATUS = "REVERIFIED_NON_AUTHORIZING"
MAX_DEMAND_ARTIFACT_BYTES = 1_500_000
MAX_ROUTE_XML_BYTES = 1_000_000
MAX_XML_DEPTH = 2
MAX_XML_ELEMENTS = 2_010
MAX_XML_ATTRIBUTES_PER_ELEMENT = 16
MAX_XML_ATTRIBUTE_CHARACTERS = 256
MAX_XML_TOTAL_ATTRIBUTE_CHARACTERS = 1_000_000
MAX_XML_ROUTES = 8
MAX_XML_VEHICLES = 2_000
_XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8"?>'
_EXPECTED_ROUTE_IDS = (
    "LL_DIRECT",
    "LL_VIA_UPPER",
    "LU_VIA_X1",
    "LU_VIA_X2",
    "UL_VIA_X1",
    "UL_VIA_X2",
    "UU_DIRECT",
    "UU_VIA_LOWER",
)
_VTYPE_ATTRIBUTE_FIELDS = (
    ("id", "type_id"),
    ("vClass", "vClass"),
    ("carFollowModel", "carFollowModel"),
    ("length", "length_m_decimal"),
    ("minGap", "minGap_m_decimal"),
    ("maxSpeed", "maxSpeed_mps_decimal"),
    ("accel", "accel_mps2_decimal"),
    ("decel", "decel_mps2_decimal"),
    ("emergencyDecel", "emergencyDecel_mps2_decimal"),
    ("tau", "tau_seconds_decimal"),
    ("sigma", "sigma_decimal"),
    ("speedFactor", "speedFactor_decimal"),
    ("speedDev", "speedDev_decimal"),
)
_VEHICLE_ATTRIBUTE_NAMES = (
    "id",
    "type",
    "route",
    "depart",
    "departLane",
    "departPos",
    "departSpeed",
    "arrivalLane",
    "arrivalPos",
    "arrivalSpeed",
)
_TWO_DECIMAL = re.compile(r"(?:0|[1-9][0-9]*)\.[0-9]{2}\Z")
_ONE_DECIMAL = re.compile(r"(?:0|[1-9][0-9]*)\.[0-9]\Z")
_ESCAPE_TRANSLATION = str.maketrans(
    {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&apos;",
    }
)

# These twelve literals are the frozen renderer known answers. They are
# deliberately not an execution authorization and do not lift DB-SV01.
FROZEN_ROUTE_XML_SHA256 = MappingProxyType(
    {
        ("NOMINAL", 26082701): (
            "1cdb62ab51b75f3e93f9f99f935c4078b70a209a6cbd469221f6fd1572ce9447"
        ),
        ("NOMINAL", 26082702): (
            "f7d665f03655ee5cadd5df8bf9f038fbc974b664ddddc160c546c91abd169915"
        ),
        ("NOMINAL", 26082811): (
            "a2a886afde00ce987fbcec6b4d63c870e043ff94b3271f8b359924072c614281"
        ),
        ("NOMINAL", 26082812): (
            "dbd7ee66d530a355b2cb3c8239c1ae9b57d40223faa763a85cf31c1f669c61ce"
        ),
        ("NOMINAL", 26082813): (
            "d86cecd5d3454dc90f85ee799aeebaf04bfbf1ab8aa907c01de496d02a7f96e3"
        ),
        ("NOMINAL", 26082814): (
            "103d90d4033f0b4bea6ffdff1333e77079b56f3edda204e473a7eb43d11d3364"
        ),
        ("NOMINAL", 26082815): (
            "b93557e30d7a83f03d71510549f0b143bbe7132b637d78d36296cbfdb60de089"
        ),
        ("HIGH", 26082811): (
            "83277fe40b05549f88259723819b4f39175adb47912038f1594efb4ebfa02f7d"
        ),
        ("HIGH", 26082812): (
            "b64895136d45226aa713dbd67ec539a0bf242741a5d85f4a1dd586e30b825c91"
        ),
        ("HIGH", 26082813): (
            "68826dcd6e3f2a53c5e9f8e4fdb6062aa52c6f37ab16169ab36f082b30c70a83"
        ),
        ("HIGH", 26082814): (
            "beb6947762136120ad81731e509e9ecfabb2aa77443c19e4385951a66218ef89"
        ),
        ("HIGH", 26082815): (
            "00a211613002dc73be3b32d0d3dc593ef214558c3f59828f5647439edffe9477"
        ),
    }
)


class RouteXMLV05Error(ValueError):
    """A fixed-authority route XML rendering or reverification failure."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _sha256_hex(value: object, *, name: str) -> str:
    if type(value) is not str or len(value) != 64:
        raise RouteXMLV05Error(f"{name} must be lowercase SHA-256 hexadecimal")
    if any(character not in "0123456789abcdef" for character in value):
        raise RouteXMLV05Error(f"{name} must be lowercase SHA-256 hexadecimal")
    return value


def _exact_ascii_attribute(value: object, *, name: str) -> str:
    if type(value) is not str or not value:
        raise RouteXMLV05Error(f"{name} must be a nonempty exact string")
    if len(value) > MAX_XML_ATTRIBUTE_CHARACTERS:
        raise RouteXMLV05Error(f"{name} exceeds the XML attribute resource limit")
    if not value.isascii() or unicodedata.normalize("NFC", value) != value:
        raise RouteXMLV05Error(f"{name} must be strict ASCII and Unicode NFC")
    if any(ord(character) < 32 or ord(character) == 127 for character in value):
        raise RouteXMLV05Error(f"{name} contains a control character")
    return value


def _renderer_escape(value: object, *, name: str) -> str:
    return _exact_ascii_attribute(value, name=name).translate(_ESCAPE_TRANSLATION)


def _renderer_empty_element(
    tag: str,
    attributes: tuple[tuple[str, str], ...],
) -> str:
    rendered = " ".join(
        f'{name}="{_renderer_escape(value, name=f"{tag}.{name}")}"'
        for name, value in attributes
    )
    return f"    <{tag} {rendered}/>"


def _exact_int(value: object, *, name: str) -> int:
    if type(value) is not int:
        raise RouteXMLV05Error(f"{name} must be an exact integer")
    return value


def _verified_bundle_preimage(
    demand_artifact_bytes: object,
) -> tuple[dict[str, Any], str]:
    if type(demand_artifact_bytes) is not bytes:
        raise RouteXMLV05Error("demand artifact must be exact canonical bytes")
    if len(demand_artifact_bytes) > MAX_DEMAND_ARTIFACT_BYTES:
        raise RouteXMLV05Error("demand artifact exceeds the byte resource limit")
    if (
        _demand_v05.FROZEN_CONTRACT_ARTIFACT_SHA256
        != FROZEN_CONTRACT_ARTIFACT_SHA256
        or _demand_v05.FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
        != FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
    ):
        raise RouteXMLV05Error("demand authority hash constants drifted")
    try:
        verified = _demand_v05.verify_demand_route_bundle(
            demand_artifact_bytes,
            expected_contract_artifact_sha256=FROZEN_CONTRACT_ARTIFACT_SHA256,
        )
    except _demand_v05.DemandV05Error as error:
        raise RouteXMLV05Error(
            "demand artifact failed fixed-authority byte regeneration"
        ) from error
    if verified.artifact_bytes != demand_artifact_bytes:
        raise RouteXMLV05Error("demand byte regeneration was not exact")
    preimage = verified.preimage
    if type(preimage) is not dict:
        raise RouteXMLV05Error("regenerated demand preimage is not an object")
    return preimage, verified.demand_route_bundle_sha256


def _renderer_vtype_attributes(
    preimage: dict[str, Any],
) -> tuple[tuple[str, str], ...]:
    record = preimage.get("vehicle_type_record")
    if type(record) is not dict:
        raise RouteXMLV05Error("vehicle_type_record is not an object")
    expected_order = tuple(field for _attribute, field in _VTYPE_ATTRIBUTE_FIELDS)
    if tuple(record.get("record_order", ())) != expected_order:
        raise RouteXMLV05Error("vType record order is not exact")
    result: list[tuple[str, str]] = []
    for attribute, field in _VTYPE_ATTRIBUTE_FIELDS:
        value = _exact_ascii_attribute(record.get(field), name=f"vType.{field}")
        if field.endswith("_decimal") and not _TWO_DECIMAL.fullmatch(value):
            raise RouteXMLV05Error(f"vType.{field} is not fixed two-decimal text")
        result.append((attribute, value))
    return tuple(result)


def _renderer_route_attributes(row: object) -> tuple[tuple[str, str], ...]:
    if type(row) is not dict:
        raise RouteXMLV05Error("route record is not an object")
    route_id = _exact_ascii_attribute(row.get("route_id"), name="route.id")
    edge_ids = row.get("edge_ids")
    if type(edge_ids) is not list or not edge_ids:
        raise RouteXMLV05Error("route edge_ids must be a nonempty array")
    edges = " ".join(
        _exact_ascii_attribute(edge_id, name=f"route[{route_id}].edge")
        for edge_id in edge_ids
    )
    return (("id", route_id), ("edges", edges))


def _canonical_departure(row: dict[str, Any]) -> str:
    depart_step = _exact_int(row.get("depart_step"), name="vehicle.depart_step")
    depart_ms = _exact_int(row.get("depart_time_ms"), name="vehicle.depart_time_ms")
    departure = _exact_ascii_attribute(
        row.get("depart_time_seconds_decimal"),
        name="vehicle.depart_time_seconds_decimal",
    )
    if depart_step < 0 or depart_ms != depart_step * 500:
        raise RouteXMLV05Error("vehicle departure grid is inconsistent")
    expected = f"{depart_ms // 1000}.{(depart_ms % 1000) // 100}"
    if not _ONE_DECIMAL.fullmatch(departure) or departure != expected:
        raise RouteXMLV05Error("vehicle departure decimal is not exact")
    return departure


def _renderer_vehicle_attributes(
    row: object,
) -> tuple[tuple[str, str], ...]:
    if type(row) is not dict:
        raise RouteXMLV05Error("planned vehicle record is not an object")
    values = (
        row.get("vehicle_id"),
        row.get("vehicle_type_id"),
        row.get("initial_route_id"),
        _canonical_departure(row),
        row.get("departLane"),
        row.get("departPos"),
        row.get("departSpeed"),
        row.get("arrivalLane"),
        row.get("arrivalPos"),
        row.get("arrivalSpeed"),
    )
    return tuple(
        (
            name,
            _exact_ascii_attribute(value, name=f"vehicle.{name}"),
        )
        for name, value in zip(_VEHICLE_ATTRIBUTE_NAMES, values, strict=True)
    )


def _validate_xml_projection(preimage: dict[str, Any]) -> tuple[str, int, int]:
    profile_id = _exact_ascii_attribute(preimage.get("profile_id"), name="profile_id")
    seed = _exact_int(preimage.get("seed"), name="seed")
    routes = preimage.get("route_records")
    vehicles = preimage.get("planned_vehicle_records")
    if type(routes) is not list or len(routes) != MAX_XML_ROUTES:
        raise RouteXMLV05Error("exactly eight route records are required")
    route_ids = tuple(row.get("route_id") for row in routes if type(row) is dict)
    if route_ids != _EXPECTED_ROUTE_IDS:
        raise RouteXMLV05Error("route records are not in frozen route_id order")
    if type(vehicles) is not list or not 0 < len(vehicles) <= MAX_XML_VEHICLES:
        raise RouteXMLV05Error("planned vehicle cardinality is invalid")
    expected_count = 1_500 if profile_id == "NOMINAL" else 2_000
    if profile_id not in {"NOMINAL", "HIGH"} or len(vehicles) != expected_count:
        raise RouteXMLV05Error("profile vehicle cardinality is not exact")
    sort_key = lambda row: (
        row["depart_step"],
        row["source_order"],
        row["source_ordinal"],
    )
    try:
        if vehicles != sorted(vehicles, key=sort_key):
            raise RouteXMLV05Error("vehicles are not in canonical departure order")
    except (KeyError, TypeError) as error:
        raise RouteXMLV05Error("vehicle sort-key fields are invalid") from error
    route_edges = {row["route_id"]: row["edge_ids"] for row in routes}
    type_id = preimage["vehicle_type_record"]["type_id"]
    for row in vehicles:
        if (
            type(row) is not dict
            or row.get("vehicle_type_id") != type_id
            or row.get("initial_route_id") not in route_edges
            or row.get("initial_route_edge_ids")
            != route_edges.get(row.get("initial_route_id"))
        ):
            raise RouteXMLV05Error("vehicle type or route projection is inconsistent")
    return profile_id, seed, len(vehicles)


def _render_route_xml_bytes(preimage: dict[str, Any]) -> bytes:
    _validate_xml_projection(preimage)
    lines = [_XML_DECLARATION, "<routes>"]
    lines.append(
        _renderer_empty_element("vType", _renderer_vtype_attributes(preimage))
    )
    for route in preimage["route_records"]:
        lines.append(
            _renderer_empty_element("route", _renderer_route_attributes(route))
        )
    for vehicle in preimage["planned_vehicle_records"]:
        lines.append(
            _renderer_empty_element(
                "vehicle",
                _renderer_vehicle_attributes(vehicle),
            )
        )
    lines.append("</routes>")
    try:
        raw = ("\n".join(lines) + "\n").encode("utf-8", errors="strict")
    except UnicodeError as error:
        raise RouteXMLV05Error("route XML is not strict UTF-8") from error
    if len(raw) > MAX_ROUTE_XML_BYTES:
        raise RouteXMLV05Error("rendered route XML exceeds the byte resource limit")
    return raw


@dataclass(frozen=True, slots=True)
class RouteXMLArtifact:
    """Canonical XML bytes and their non-authorizing frozen provenance."""

    _canonical_xml_bytes: bytes
    route_xml_sha256: str
    demand_route_bundle_sha256: str
    profile_id: str
    seed: int
    vehicle_count: int

    def __post_init__(self) -> None:
        if type(self._canonical_xml_bytes) is not bytes:
            raise RouteXMLV05Error("canonical route XML must be exact bytes")
        digest = _sha256_hex(self.route_xml_sha256, name="route XML SHA-256")
        if _sha256(self._canonical_xml_bytes) != digest:
            raise RouteXMLV05Error("route XML SHA-256 does not hash its bytes")
        _sha256_hex(
            self.demand_route_bundle_sha256,
            name="demand route bundle SHA-256",
        )
        _exact_ascii_attribute(self.profile_id, name="profile_id")
        _exact_int(self.seed, name="seed")
        _exact_int(self.vehicle_count, name="vehicle_count")

    @property
    def canonical_xml_bytes(self) -> bytes:
        return bytes(self._canonical_xml_bytes)

    @property
    def schema_version(self) -> str:
        return ROUTE_XML_SCHEMA_VERSION

    @property
    def authorizes_sumo_execution(self) -> bool:
        return False

    @property
    def gate_decision(self) -> str:
        return GATE_DECISION

    @property
    def execution_status(self) -> str:
        return EXECUTION_STATUS

    @property
    def db_sv01_status(self) -> str:
        return DB_SV01_STATUS


def render_route_xml_v05(demand_artifact_bytes: bytes) -> RouteXMLArtifact:
    """Render one frozen XML artifact from reverified demand artifact bytes."""

    preimage, bundle_digest = _verified_bundle_preimage(demand_artifact_bytes)
    profile_id, seed, vehicle_count = _validate_xml_projection(preimage)
    raw = _render_route_xml_bytes(preimage)
    digest = _sha256(raw)
    expected = FROZEN_ROUTE_XML_SHA256.get((profile_id, seed))
    if expected is None or digest != expected:
        raise RouteXMLV05Error("route XML does not match its frozen known answer")
    return RouteXMLArtifact(
        raw,
        digest,
        bundle_digest,
        profile_id,
        seed,
        vehicle_count,
    )


@dataclass(frozen=True, slots=True)
class RouteXMLReverificationRecord:
    """Non-authorizing receipt from strict parse and bundle comparison."""

    route_xml_sha256: str
    demand_route_bundle_sha256: str
    profile_id: str
    seed: int
    vehicle_type_count: int
    route_count: int
    vehicle_count: int

    def __post_init__(self) -> None:
        _sha256_hex(self.route_xml_sha256, name="route XML SHA-256")
        _sha256_hex(
            self.demand_route_bundle_sha256,
            name="demand route bundle SHA-256",
        )
        _exact_ascii_attribute(self.profile_id, name="profile_id")
        _exact_int(self.seed, name="seed")
        if self.vehicle_type_count != 1 or self.route_count != MAX_XML_ROUTES:
            raise RouteXMLV05Error("reverification record cardinalities are invalid")
        if self.vehicle_count not in {1_500, 2_000}:
            raise RouteXMLV05Error("reverification vehicle count is invalid")

    @property
    def schema_version(self) -> str:
        return REVERIFICATION_SCHEMA_VERSION

    @property
    def status(self) -> str:
        return REVERIFICATION_STATUS

    @property
    def authorizes_sumo_execution(self) -> bool:
        return False

    @property
    def gate_decision(self) -> str:
        return GATE_DECISION

    @property
    def execution_status(self) -> str:
        return EXECUTION_STATUS

    @property
    def db_sv01_status(self) -> str:
        return DB_SV01_STATUS

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "route_xml_schema_version": ROUTE_XML_SCHEMA_VERSION,
            "status": self.status,
            "authorizes_sumo_execution": self.authorizes_sumo_execution,
            "gate_decision": self.gate_decision,
            "execution_status": self.execution_status,
            "db_sv01_status": self.db_sv01_status,
            "contract_artifact_sha256": FROZEN_CONTRACT_ARTIFACT_SHA256,
            "structural_contract_artifact_sha256": (
                FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256
            ),
            "route_xml_sha256": self.route_xml_sha256,
            "demand_route_bundle_sha256": self.demand_route_bundle_sha256,
            "profile_id": self.profile_id,
            "seed": self.seed,
            "vehicle_type_count": self.vehicle_type_count,
            "route_count": self.route_count,
            "vehicle_count": self.vehicle_count,
            "canonical_bytes_match": True,
            "bundle_regeneration_match": True,
        }

    def canonical_json_bytes(self) -> bytes:
        return (
            json.dumps(
                self.as_dict(),
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")


_XMLAttributeTuple = tuple[tuple[str, str], ...]
_XMLEvent = tuple[str, _XMLAttributeTuple]


def _strict_route_xml_text(raw: object) -> str:
    if type(raw) is not bytes:
        raise RouteXMLV05Error("route XML must be exact bytes")
    if len(raw) > MAX_ROUTE_XML_BYTES:
        raise RouteXMLV05Error("route XML exceeds the byte resource limit")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw or not raw.endswith(b"\n"):
        raise RouteXMLV05Error("route XML must be UTF-8, no BOM, LF terminated")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise RouteXMLV05Error("route XML is not strict UTF-8") from error
    if not text.isascii() or unicodedata.normalize("NFC", text) != text:
        raise RouteXMLV05Error("route XML must be canonical ASCII-subset UTF-8")
    if not text.startswith(_XML_DECLARATION + "\n"):
        raise RouteXMLV05Error("route XML declaration is not exact")
    remainder = text[len(_XML_DECLARATION) + 1 :]
    if "<!" in remainder.lower() or "<?" in remainder:
        raise RouteXMLV05Error("DTD, entity, CDATA, comments, and PI are forbidden")
    return text


def _parse_ordered_events(raw: bytes) -> tuple[_XMLEvent, ...]:
    _strict_route_xml_text(raw)
    parser = expat.ParserCreate("utf-8")
    parser.ordered_attributes = True
    parser.specified_attributes = True
    events: list[_XMLEvent] = []
    open_tags: list[str] = []
    depth = 0
    total_attribute_characters = 0

    def start(name: str, attributes: object) -> None:
        nonlocal depth, total_attribute_characters
        element_name = _exact_ascii_attribute(name, name="parsed element name")
        depth += 1
        if depth > MAX_XML_DEPTH:
            raise RouteXMLV05Error("route XML exceeds the depth resource limit")
        if len(events) >= MAX_XML_ELEMENTS:
            raise RouteXMLV05Error("route XML exceeds the element resource limit")
        if type(attributes) is not list or len(attributes) % 2:
            raise RouteXMLV05Error("ordered XML attributes are unavailable")
        if len(attributes) // 2 > MAX_XML_ATTRIBUTES_PER_ELEMENT:
            raise RouteXMLV05Error("XML attribute cardinality exceeds its limit")
        pairs: list[tuple[str, str]] = []
        for index in range(0, len(attributes), 2):
            attribute = _exact_ascii_attribute(
                attributes[index],
                name="parsed attribute name",
            )
            value = _exact_ascii_attribute(
                attributes[index + 1],
                name=f"parsed {attribute}",
            )
            total_attribute_characters += len(attribute) + len(value)
            if total_attribute_characters > MAX_XML_TOTAL_ATTRIBUTE_CHARACTERS:
                raise RouteXMLV05Error("XML attributes exceed the total resource limit")
            pairs.append((attribute, value))
        if len({attribute for attribute, _value in pairs}) != len(pairs):
            raise RouteXMLV05Error("duplicate XML attributes are forbidden")
        events.append((element_name, tuple(pairs)))
        open_tags.append(element_name)

    def end(name: str) -> None:
        nonlocal depth
        if not open_tags or open_tags.pop() != name:
            raise RouteXMLV05Error("XML element nesting is inconsistent")
        depth -= 1

    def characters(value: str) -> None:
        if value.strip():
            raise RouteXMLV05Error("route XML character data is forbidden")

    def forbidden(*_args: object) -> None:
        raise RouteXMLV05Error("DTD, entity, comment, and PI are forbidden")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = characters
    parser.StartDoctypeDeclHandler = forbidden
    parser.EntityDeclHandler = forbidden
    parser.ExternalEntityRefHandler = forbidden
    parser.ProcessingInstructionHandler = forbidden
    parser.CommentHandler = forbidden
    try:
        parser.Parse(raw, True)
    except RouteXMLV05Error:
        raise
    except (expat.ExpatError, OverflowError, ValueError) as error:
        raise RouteXMLV05Error("route XML is not strict well-formed XML") from error
    if depth != 0 or open_tags:
        raise RouteXMLV05Error("route XML did not close all elements")
    return tuple(events)


def _parser_expected_vtype(preimage: dict[str, Any]) -> _XMLAttributeTuple:
    record = preimage["vehicle_type_record"]
    return (
        ("id", record["type_id"]),
        ("vClass", record["vClass"]),
        ("carFollowModel", record["carFollowModel"]),
        ("length", record["length_m_decimal"]),
        ("minGap", record["minGap_m_decimal"]),
        ("maxSpeed", record["maxSpeed_mps_decimal"]),
        ("accel", record["accel_mps2_decimal"]),
        ("decel", record["decel_mps2_decimal"]),
        ("emergencyDecel", record["emergencyDecel_mps2_decimal"]),
        ("tau", record["tau_seconds_decimal"]),
        ("sigma", record["sigma_decimal"]),
        ("speedFactor", record["speedFactor_decimal"]),
        ("speedDev", record["speedDev_decimal"]),
    )


def _parser_expected_route(row: dict[str, Any]) -> _XMLAttributeTuple:
    return (("id", row["route_id"]), ("edges", " ".join(row["edge_ids"])))


def _parser_expected_vehicle(row: dict[str, Any]) -> _XMLAttributeTuple:
    return (
        ("id", row["vehicle_id"]),
        ("type", row["vehicle_type_id"]),
        ("route", row["initial_route_id"]),
        ("depart", row["depart_time_seconds_decimal"]),
        ("departLane", row["departLane"]),
        ("departPos", row["departPos"]),
        ("departSpeed", row["departSpeed"]),
        ("arrivalLane", row["arrivalLane"]),
        ("arrivalPos", row["arrivalPos"]),
        ("arrivalSpeed", row["arrivalSpeed"]),
    )


def _semantic_reverify_events(
    events: tuple[_XMLEvent, ...],
    preimage: dict[str, Any],
) -> None:
    vehicles = preimage["planned_vehicle_records"]
    expected_count = 1 + 1 + MAX_XML_ROUTES + len(vehicles)
    if len(events) != expected_count:
        raise RouteXMLV05Error("route XML has extra or missing elements")
    if events[0] != ("routes", ()):
        raise RouteXMLV05Error("route XML root or root attributes are not exact")
    if events[1] != ("vType", _parser_expected_vtype(preimage)):
        raise RouteXMLV05Error("vType element or ordered attributes differ")
    offset = 2
    for index, row in enumerate(preimage["route_records"]):
        expected = ("route", _parser_expected_route(row))
        if events[offset + index] != expected:
            raise RouteXMLV05Error("route element, order, or attributes differ")
    offset += MAX_XML_ROUTES
    for index, row in enumerate(vehicles):
        expected = ("vehicle", _parser_expected_vehicle(row))
        if events[offset + index] != expected:
            raise RouteXMLV05Error("vehicle element, order, or attributes differ")


def _parser_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def _canonical_bytes_from_events(events: tuple[_XMLEvent, ...]) -> bytes:
    lines = [_XML_DECLARATION, "<routes>"]
    for tag, attributes in events[1:]:
        rendered = " ".join(
            f'{name}="{_parser_escape(value)}"' for name, value in attributes
        )
        lines.append(f"    <{tag} {rendered}/>")
    lines.append("</routes>")
    return ("\n".join(lines) + "\n").encode("utf-8")


def parse_and_reverify_route_xml_v05(
    route_xml_bytes: bytes,
    demand_artifact_bytes: bytes,
) -> RouteXMLReverificationRecord:
    """Strictly parse XML and compare every ordered field to regenerated demand."""

    preimage, bundle_digest = _verified_bundle_preimage(demand_artifact_bytes)
    profile_id, seed, vehicle_count = _validate_xml_projection(preimage)
    events = _parse_ordered_events(route_xml_bytes)
    _semantic_reverify_events(events, preimage)
    if route_xml_bytes != _canonical_bytes_from_events(events):
        raise RouteXMLV05Error("route XML bytes are not canonical")
    digest = _sha256(route_xml_bytes)
    if digest != FROZEN_ROUTE_XML_SHA256.get((profile_id, seed)):
        raise RouteXMLV05Error("route XML SHA-256 is not the frozen known answer")
    return RouteXMLReverificationRecord(
        digest,
        bundle_digest,
        profile_id,
        seed,
        1,
        MAX_XML_ROUTES,
        vehicle_count,
    )


__all__ = [
    "DB_SV01_STATUS",
    "EXECUTION_STATUS",
    "FROZEN_CONTRACT_ARTIFACT_SHA256",
    "FROZEN_ROUTE_XML_SHA256",
    "FROZEN_STRUCTURAL_CONTRACT_ARTIFACT_SHA256",
    "GATE_DECISION",
    "MAX_DEMAND_ARTIFACT_BYTES",
    "MAX_ROUTE_XML_BYTES",
    "REVERIFICATION_SCHEMA_VERSION",
    "REVERIFICATION_STATUS",
    "ROUTE_XML_SCHEMA_VERSION",
    "RouteXMLArtifact",
    "RouteXMLReverificationRecord",
    "RouteXMLV05Error",
    "parse_and_reverify_route_xml_v05",
    "render_route_xml_v05",
]
