"""Fail-closed parser for SUMO's final native statistic safety counters."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from xml.etree import ElementTree

from .event_schedule import _sha256_hex
from .model import _identifier, _strict_nonnegative_int, _strict_positive_int


STATISTIC_ARTIFACT_NAME = "statistic-output.xml"
PARSER_SCHEMA_VERSION = "1.0.0"
_INTEGER_PATTERN = re.compile(r"0|[1-9][0-9]*", flags=re.ASCII)


class StatisticSafetyError(RuntimeError):
    """Raised when native safety evidence is absent, malformed, or nonzero."""


@dataclass(frozen=True, slots=True)
class DurableArtifactReceipt:
    artifact_name: str
    byte_count: int
    sha256: str
    flush_sequence: int
    acknowledged: bool
    closed: bool

    def __post_init__(self) -> None:
        name = _identifier(self.artifact_name, name="artifact_name")
        if name != STATISTIC_ARTIFACT_NAME:
            raise ValueError(f"artifact_name must be {STATISTIC_ARTIFACT_NAME!r}")
        object.__setattr__(
            self,
            "byte_count",
            _strict_positive_int(self.byte_count, name="byte_count"),
        )
        object.__setattr__(self, "sha256", _sha256_hex(self.sha256, name="sha256"))
        object.__setattr__(
            self,
            "flush_sequence",
            _strict_nonnegative_int(self.flush_sequence, name="flush_sequence"),
        )
        if type(self.acknowledged) is not bool or type(self.closed) is not bool:
            raise TypeError("acknowledged and closed must be exact bool values")
        if not self.acknowledged or not self.closed:
            raise ValueError("native artifact must be closed and durably acknowledged")
        object.__setattr__(self, "artifact_name", name)


@dataclass(frozen=True, slots=True)
class StatisticSafetyObservation:
    raw_xml_sha256: str
    raw_xml_byte_count: int
    collisions: int
    emergency_stops: int
    emergency_braking: int

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "raw_xml_sha256",
            _sha256_hex(self.raw_xml_sha256, name="raw_xml_sha256"),
        )
        object.__setattr__(
            self,
            "raw_xml_byte_count",
            _strict_positive_int(
                self.raw_xml_byte_count,
                name="raw_xml_byte_count",
            ),
        )
        for name in ("collisions", "emergency_stops", "emergency_braking"):
            object.__setattr__(
                self,
                name,
                _strict_nonnegative_int(getattr(self, name), name=name),
            )

    @property
    def observation_sha256(self) -> str:
        payload = {
            "collisions": self.collisions,
            "emergency_braking": self.emergency_braking,
            "emergency_stops": self.emergency_stops,
            "parser_schema_version": PARSER_SCHEMA_VERSION,
            "raw_xml_byte_count": self.raw_xml_byte_count,
            "raw_xml_sha256": self.raw_xml_sha256,
        }
        canonical = (
            json.dumps(
                payload,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("ascii")
        return hashlib.sha256(canonical).hexdigest()

    def assert_zero_hard_gates(self) -> None:
        failures = {
            "collisions": self.collisions,
            "emergency_stops": self.emergency_stops,
            "emergency_braking": self.emergency_braking,
        }
        nonzero = {name: value for name, value in failures.items() if value != 0}
        if nonzero:
            raise StatisticSafetyError(f"native SUMO safety hard gate failed: {nonzero!r}")


def _parse_nonnegative_integer(raw: object, *, name: str) -> int:
    if type(raw) is not str or _INTEGER_PATTERN.fullmatch(raw) is None:
        raise StatisticSafetyError(f"{name} must be a canonical nonnegative integer")
    return _strict_nonnegative_int(int(raw), name=name)


def parse_final_statistic_safety(
    raw_xml: bytes,
    *,
    durable_receipt: DurableArtifactReceipt,
) -> StatisticSafetyObservation:
    """Parse final counters only after exact native bytes were durably retained."""

    if type(raw_xml) is not bytes or not raw_xml:
        raise StatisticSafetyError("raw statistic output must be non-empty exact bytes")
    if type(durable_receipt) is not DurableArtifactReceipt:
        raise TypeError("durable_receipt must be an exact DurableArtifactReceipt")
    receipt = DurableArtifactReceipt(
        durable_receipt.artifact_name,
        durable_receipt.byte_count,
        durable_receipt.sha256,
        durable_receipt.flush_sequence,
        durable_receipt.acknowledged,
        durable_receipt.closed,
    )
    raw_sha256 = hashlib.sha256(raw_xml).hexdigest()
    if receipt.byte_count != len(raw_xml) or receipt.sha256 != raw_sha256:
        raise StatisticSafetyError("durable receipt does not bind the exact raw bytes")
    try:
        root = ElementTree.fromstring(raw_xml)
    except ElementTree.ParseError as error:
        raise StatisticSafetyError("statistic output is not well-formed XML") from error
    if root.tag != "statistics":
        raise StatisticSafetyError("statistic output root must be exactly statistics")
    safety_nodes = root.findall("safety")
    if len(safety_nodes) != 1:
        raise StatisticSafetyError("statistic output must contain exactly one safety node")
    safety = safety_nodes[0]
    expected_attributes = {"collisions", "emergencyStops", "emergencyBraking"}
    if set(safety.attrib) != expected_attributes:
        raise StatisticSafetyError("safety node attributes changed from the frozen schema")
    return StatisticSafetyObservation(
        raw_xml_sha256=raw_sha256,
        raw_xml_byte_count=len(raw_xml),
        collisions=_parse_nonnegative_integer(
            safety.attrib["collisions"],
            name="collisions",
        ),
        emergency_stops=_parse_nonnegative_integer(
            safety.attrib["emergencyStops"],
            name="emergency_stops",
        ),
        emergency_braking=_parse_nonnegative_integer(
            safety.attrib["emergencyBraking"],
            name="emergency_braking",
        ),
    )
