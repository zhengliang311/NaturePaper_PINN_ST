"""Strict RFC 3161 TimeStampReq generation for an F-H1 plan-anchor envelope.

The module generates and replays one deliberately narrow DER profile.  It never
sends network traffic, parses a TimeStampResp, validates a token, or issues an
external-anchor report.  A request proves only what bytes were prepared for a
transaction; it does not prove that a timestamp authority received or answered it.
"""

from __future__ import annotations

import hashlib
import secrets
from types import MappingProxyType
from typing import Final

from . import fh1_cadence_plan_v02 as plan_v02
from . import fh1_external_anchor_rfc3161_plan_v01 as plan_anchor_v01

TIMESTAMP_REQUEST_VERSION: Final = 1
DER_SEQUENCE: Final = 0x30
DER_INTEGER: Final = 0x02
DER_OBJECT_IDENTIFIER: Final = 0x06
DER_NULL: Final = 0x05
DER_OCTET_STRING: Final = 0x04
DER_BOOLEAN: Final = 0x01
DER_TRUE: Final = b"\xff"

_REQUEST_PROVENANCE = object()
CSPRNG_GENERATED_THIS_PROCESS: Final = "CSPRNG_GENERATED_THIS_PROCESS"
REPLAYED_FROM_EXACT_BYTES: Final = "REPLAYED_FROM_EXACT_BYTES"
_REQUEST_ORIGINS: Final = {CSPRNG_GENERATED_THIS_PROCESS, REPLAYED_FROM_EXACT_BYTES}


class FH1ExternalAnchorRFC3161RequestV01Error(ValueError):
    """Raised when the registered TimeStampReq profile cannot be reproduced."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _der_length(length: int) -> bytes:
    if type(length) is not int:
        raise TypeError("DER content length must have exact type int")
    if length < 0:
        raise FH1ExternalAnchorRFC3161RequestV01Error("DER content length is negative")
    if length < 0x80:
        return bytes((length,))
    encoded = length.to_bytes((length.bit_length() + 7) // 8, "big")
    if len(encoded) > 4:
        raise FH1ExternalAnchorRFC3161RequestV01Error("DER content length is too large")
    return bytes((0x80 | len(encoded),)) + encoded


def _der_tlv(tag: int, content: bytes) -> bytes:
    if type(tag) is not int or not 0 <= tag <= 0xFF:
        raise TypeError("DER tag must be one exact octet")
    if type(content) is not bytes:
        raise TypeError("DER content must have exact type bytes")
    return bytes((tag,)) + _der_length(len(content)) + content


def _base128(value: int) -> bytes:
    if value < 0:
        raise FH1ExternalAnchorRFC3161RequestV01Error("OID arc is negative")
    encoded = [value & 0x7F]
    value >>= 7
    while value:
        encoded.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(encoded))


def _oid_content(text: str) -> bytes:
    if type(text) is not str:
        raise TypeError("OID must have exact type str")
    try:
        arcs = tuple(int(part) for part in text.split("."))
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161RequestV01Error("OID contains a non-integer arc") from exc
    if len(arcs) < 2 or arcs[0] not in {0, 1, 2} or arcs[1] < 0:
        raise FH1ExternalAnchorRFC3161RequestV01Error("OID has an invalid root")
    if arcs[0] < 2 and arcs[1] > 39:
        raise FH1ExternalAnchorRFC3161RequestV01Error("OID second arc exceeds its root")
    if any(arc < 0 for arc in arcs[2:]):
        raise FH1ExternalAnchorRFC3161RequestV01Error("OID arc is negative")
    return b"".join((_base128(40 * arcs[0] + arcs[1]), *(_base128(arc) for arc in arcs[2:])))


def _positive_integer_content(magnitude: bytes) -> bytes:
    if type(magnitude) is not bytes:
        raise TypeError("positive-integer magnitude must have exact type bytes")
    if not magnitude or magnitude[0] == 0:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "positive-integer magnitude must be nonempty and minimally encoded"
        )
    return (b"\x00" if magnitude[0] & 0x80 else b"") + magnitude


def _timestamp_request_der(*, message_imprint: bytes, nonce_magnitude: bytes) -> bytes:
    if type(message_imprint) is not bytes or len(message_imprint) != 32:
        raise FH1ExternalAnchorRFC3161RequestV01Error("message imprint must be exactly 32 bytes")
    algorithm_identifier = _der_tlv(
        DER_SEQUENCE,
        _der_tlv(
            DER_OBJECT_IDENTIFIER,
            _oid_content(plan_anchor_v01.SHA256_OID),
        )
        + _der_tlv(DER_NULL, b""),
    )
    message_imprint_der = _der_tlv(
        DER_SEQUENCE,
        algorithm_identifier + _der_tlv(DER_OCTET_STRING, message_imprint),
    )
    content = b"".join(
        (
            _der_tlv(DER_INTEGER, b"\x01"),
            message_imprint_der,
            _der_tlv(
                DER_OBJECT_IDENTIFIER,
                _oid_content(plan_anchor_v01.GLOBALSIGN_TSA_POLICY_OID),
            ),
            _der_tlv(DER_INTEGER, _positive_integer_content(nonce_magnitude)),
            _der_tlv(DER_BOOLEAN, DER_TRUE),
        )
    )
    return _der_tlv(DER_SEQUENCE, content)


class _DERReader:
    __slots__ = ("_raw", "_position")

    def __init__(self, raw: bytes) -> None:
        if type(raw) is not bytes:
            raise TypeError("DER reader input must have exact type bytes")
        self._raw = raw
        self._position = 0

    def read(self, expected_tag: int, *, name: str) -> bytes:
        if self._position >= len(self._raw):
            raise FH1ExternalAnchorRFC3161RequestV01Error(f"{name} is absent")
        tag = self._raw[self._position]
        self._position += 1
        if tag != expected_tag:
            raise FH1ExternalAnchorRFC3161RequestV01Error(f"{name} has an unexpected DER tag")
        if self._position >= len(self._raw):
            raise FH1ExternalAnchorRFC3161RequestV01Error(f"{name} has no DER length")
        first = self._raw[self._position]
        self._position += 1
        if first < 0x80:
            length = first
        else:
            length_octets = first & 0x7F
            if length_octets == 0:
                raise FH1ExternalAnchorRFC3161RequestV01Error(
                    f"{name} uses forbidden indefinite DER length"
                )
            if length_octets > 4 or self._position + length_octets > len(self._raw):
                raise FH1ExternalAnchorRFC3161RequestV01Error(
                    f"{name} has an invalid DER length extent"
                )
            encoded = self._raw[self._position : self._position + length_octets]
            self._position += length_octets
            if encoded[0] == 0:
                raise FH1ExternalAnchorRFC3161RequestV01Error(
                    f"{name} DER length has a redundant leading zero"
                )
            length = int.from_bytes(encoded, "big")
            if length < 0x80:
                raise FH1ExternalAnchorRFC3161RequestV01Error(
                    f"{name} DER length uses a non-minimal long form"
                )
        end = self._position + length
        if end > len(self._raw):
            raise FH1ExternalAnchorRFC3161RequestV01Error(f"{name} DER content is truncated")
        content = self._raw[self._position : end]
        self._position = end
        return content

    def require_end(self, *, name: str) -> None:
        if self._position != len(self._raw):
            raise FH1ExternalAnchorRFC3161RequestV01Error(f"{name} has trailing DER content")


def _positive_integer_magnitude(content: bytes, *, name: str) -> bytes:
    if not content:
        raise FH1ExternalAnchorRFC3161RequestV01Error(f"{name} INTEGER is empty")
    if content[0] & 0x80:
        raise FH1ExternalAnchorRFC3161RequestV01Error(f"{name} INTEGER is negative")
    if content[0] == 0:
        if len(content) == 1 or not content[1] & 0x80:
            raise FH1ExternalAnchorRFC3161RequestV01Error(
                f"{name} INTEGER has a redundant leading zero"
            )
        magnitude = content[1:]
    else:
        magnitude = content
    if not magnitude or not any(magnitude):
        raise FH1ExternalAnchorRFC3161RequestV01Error(f"{name} INTEGER is not positive")
    return magnitude


def _parse_timestamp_request_der(raw: object) -> tuple[bytes, bytes]:
    if type(raw) is not bytes:
        raise TypeError("RFC 3161 timestamp-request DER must have exact type bytes")
    if not raw or len(raw) > plan_anchor_v01.MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "RFC 3161 timestamp-request DER is empty or exceeds its cap"
        )
    root = _DERReader(raw)
    sequence = _DERReader(root.read(DER_SEQUENCE, name="TimeStampReq"))
    root.require_end(name="TimeStampReq")

    version = sequence.read(DER_INTEGER, name="TimeStampReq version")
    if version != b"\x01":
        raise FH1ExternalAnchorRFC3161RequestV01Error("TimeStampReq version is not exact v1")

    imprint = _DERReader(sequence.read(DER_SEQUENCE, name="messageImprint"))
    algorithm = _DERReader(imprint.read(DER_SEQUENCE, name="hashAlgorithm"))
    if algorithm.read(DER_OBJECT_IDENTIFIER, name="message-imprint algorithm") != _oid_content(
        plan_anchor_v01.SHA256_OID
    ):
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "message-imprint algorithm differs from registered SHA-256"
        )
    if algorithm.read(DER_NULL, name="message-imprint algorithm parameters") != b"":
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "message-imprint algorithm parameters are not exact NULL"
        )
    algorithm.require_end(name="hashAlgorithm")
    message_imprint = imprint.read(DER_OCTET_STRING, name="hashedMessage")
    if len(message_imprint) != 32:
        raise FH1ExternalAnchorRFC3161RequestV01Error("hashedMessage is not exactly 32 bytes")
    imprint.require_end(name="messageImprint")

    if sequence.read(DER_OBJECT_IDENTIFIER, name="reqPolicy") != _oid_content(
        plan_anchor_v01.GLOBALSIGN_TSA_POLICY_OID
    ):
        raise FH1ExternalAnchorRFC3161RequestV01Error("reqPolicy differs from registered TSA OID")
    nonce_magnitude = _positive_integer_magnitude(
        sequence.read(DER_INTEGER, name="nonce"), name="nonce"
    )
    if not (
        plan_anchor_v01.MINIMUM_NONCE_OCTETS
        <= len(nonce_magnitude)
        <= plan_anchor_v01.MAXIMUM_NONCE_OCTETS
    ):
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "nonce magnitude is outside the registered octet bounds"
        )
    if sequence.read(DER_BOOLEAN, name="certReq") != DER_TRUE:
        raise FH1ExternalAnchorRFC3161RequestV01Error("certReq is not exact DER TRUE")
    sequence.require_end(name="TimeStampReq")

    rebuilt = _timestamp_request_der(
        message_imprint=message_imprint,
        nonce_magnitude=nonce_magnitude,
    )
    if rebuilt != raw:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "TimeStampReq does not reproduce the registered canonical DER profile"
        )
    return message_imprint, nonce_magnitude


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1RFC3161UnvalidatedTimestampRequestV01(_FactoryArtifact):
    """Factory-issued DER request shape; origin is explicit and no response is validated."""

    __slots__ = ("_der_bytes", "_origin", "_provenance")

    @property
    def der_bytes(self) -> bytes:
        _request_parts(self)
        return bytes(self._der_bytes)

    @property
    def der_sha256(self) -> str:
        return _sha256(self.der_bytes)

    @property
    def origin(self) -> str:
        _request_parts(self)
        return self._origin

    @property
    def bindings(self) -> MappingProxyType[str, str]:
        imprint, nonce = _request_parts(self)
        return MappingProxyType(
            {
                "message_imprint_sha256": imprint.hex(),
                "nonce_magnitude_hex": nonce.hex(),
                "timestamp_request_der_sha256": _sha256(self._der_bytes),
            }
        )


def _request_parts(request: object) -> tuple[bytes, bytes]:
    if type(request) is not FH1RFC3161UnvalidatedTimestampRequestV01:
        raise TypeError("request must have exact type FH1RFC3161UnvalidatedTimestampRequestV01")
    if getattr(request, "_provenance", None) is not _REQUEST_PROVENANCE:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "RFC 3161 timestamp request was not factory-issued"
        )
    raw = getattr(request, "_der_bytes", None)
    if type(raw) is not bytes:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "RFC 3161 timestamp request sealed DER is absent"
        )
    if getattr(request, "_origin", None) not in _REQUEST_ORIGINS:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "RFC 3161 timestamp request origin is absent or unknown"
        )
    return _parse_timestamp_request_der(raw)


def _issue_request(raw: bytes, *, origin: str) -> FH1RFC3161UnvalidatedTimestampRequestV01:
    _parse_timestamp_request_der(raw)
    if origin not in _REQUEST_ORIGINS:
        raise FH1ExternalAnchorRFC3161RequestV01Error("timestamp request origin is unknown")
    request = object.__new__(FH1RFC3161UnvalidatedTimestampRequestV01)
    object.__setattr__(request, "_der_bytes", bytes(raw))
    object.__setattr__(request, "_origin", origin)
    object.__setattr__(request, "_provenance", _REQUEST_PROVENANCE)
    _request_parts(request)
    return request


def _context_bytes(
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    envelope: plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01,
    policy: plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01,
) -> tuple[bytes, bytes, bytes, bytes]:
    if type(plan) is not plan_v02.FH1CadencePlanBundleV02:
        raise TypeError("plan must have exact type FH1CadencePlanBundleV02")
    if type(envelope) is not plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01:
        raise TypeError("envelope must have exact type FH1RFC3161PlanAnchorRequestEnvelopeV01")
    if type(policy) is not plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01:
        raise TypeError("policy must have exact type FH1RFC3161AnchorValidationPolicyV01")
    try:
        envelope_raw = envelope.canonical_json_bytes()
        expected = plan_anchor_v01.validate_fh1_rfc3161_plan_anchor_request_envelope_v01(
            envelope_raw,
            plan=plan,
        )
        plan_raw = plan.manifest.canonical_json_bytes()
        policy_raw = policy.canonical_json_bytes()
        envelope_bindings = dict(expected.bindings)
        policy_bindings = dict(policy.bindings)
    except (
        plan_anchor_v01.FH1ExternalAnchorRFC3161PlanV01Error,
        plan_v02.FH1CadencePlanV02Error,
    ) as exc:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "request envelope or validation policy is not intact"
        ) from exc
    if envelope_bindings["anchor_validation_policy_sha256"] != _sha256(policy_raw):
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "request envelope and validation policy digests differ"
        )
    if policy_bindings["message_imprint_algorithm_oid"] != plan_anchor_v01.SHA256_OID:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "validation policy does not select registered SHA-256"
        )
    if policy_bindings["tsa_policy_oid"] != plan_anchor_v01.GLOBALSIGN_TSA_POLICY_OID:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "validation policy does not select the registered TSA policy"
        )
    if policy_bindings["require_nonce"] is not True or policy_bindings["cert_req"] is not True:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "validation policy does not require nonce and certificate response"
        )
    return plan_raw, envelope_raw, policy_raw, hashlib.sha256(envelope_raw).digest()


def generate_fh1_rfc3161_timestamp_request_v01(
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    envelope: plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01,
    policy: plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01,
) -> FH1RFC3161UnvalidatedTimestampRequestV01:
    """Generate a fresh 128-bit-nonce DER request for an exact envelope."""

    plan_raw_before, envelope_raw_before, policy_raw_before, imprint = _context_bytes(
        plan=plan, envelope=envelope, policy=policy
    )
    nonce: bytes | None = None
    for _ in range(256):
        candidate = secrets.token_bytes(plan_anchor_v01.MINIMUM_NONCE_OCTETS)
        if type(candidate) is not bytes or len(candidate) != plan_anchor_v01.MINIMUM_NONCE_OCTETS:
            raise FH1ExternalAnchorRFC3161RequestV01Error(
                "cryptographic nonce source did not return the required exact bytes"
            )
        if candidate[0] != 0:
            nonce = candidate
            break
    if nonce is None:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "cryptographic nonce source did not produce a 16-octet magnitude"
        )
    raw = _timestamp_request_der(message_imprint=imprint, nonce_magnitude=nonce)
    if len(raw) > plan_anchor_v01.MAX_RFC3161_TIMESTAMP_REQUEST_DER_BYTES:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "generated RFC 3161 timestamp request exceeds the registered cap"
        )
    plan_raw_after, envelope_raw_after, policy_raw_after, _ = _context_bytes(
        plan=plan, envelope=envelope, policy=policy
    )
    if (
        plan_raw_after != plan_raw_before
        or envelope_raw_after != envelope_raw_before
        or policy_raw_after != policy_raw_before
    ):
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "request envelope or validation policy changed during request generation"
        )
    return _issue_request(raw, origin=CSPRNG_GENERATED_THIS_PROCESS)


def load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01(
    raw: object,
    *,
    plan: plan_v02.FH1CadencePlanBundleV02,
    envelope: plan_anchor_v01.FH1RFC3161PlanAnchorRequestEnvelopeV01,
    policy: plan_anchor_v01.FH1RFC3161AnchorValidationPolicyV01,
) -> FH1RFC3161UnvalidatedTimestampRequestV01:
    """Replay exact DER and require the registered envelope imprint and policy."""

    plan_raw_before, envelope_raw_before, policy_raw_before, expected_imprint = _context_bytes(
        plan=plan, envelope=envelope, policy=policy
    )
    if type(raw) is not bytes:
        raise TypeError("RFC 3161 timestamp-request DER must have exact type bytes")
    request = _issue_request(raw, origin=REPLAYED_FROM_EXACT_BYTES)
    observed_imprint, _ = _request_parts(request)
    if observed_imprint != expected_imprint:
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "timestamp-request message imprint differs from the exact request envelope"
        )
    plan_raw_after, envelope_raw_after, policy_raw_after, _ = _context_bytes(
        plan=plan, envelope=envelope, policy=policy
    )
    if (
        plan_raw_after != plan_raw_before
        or envelope_raw_after != envelope_raw_before
        or policy_raw_after != policy_raw_before
    ):
        raise FH1ExternalAnchorRFC3161RequestV01Error(
            "request envelope or validation policy changed during request replay"
        )
    return request


__all__ = [
    "CSPRNG_GENERATED_THIS_PROCESS",
    "FH1ExternalAnchorRFC3161RequestV01Error",
    "FH1RFC3161UnvalidatedTimestampRequestV01",
    "REPLAYED_FROM_EXACT_BYTES",
    "generate_fh1_rfc3161_timestamp_request_v01",
    "load_and_replay_fh1_rfc3161_unvalidated_timestamp_request_v01",
]
