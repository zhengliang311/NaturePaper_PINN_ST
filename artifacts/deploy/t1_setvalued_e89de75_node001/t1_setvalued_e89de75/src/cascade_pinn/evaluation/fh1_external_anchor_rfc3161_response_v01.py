"""Bounded, unvalidated RFC 3161 response semantic extraction.

This layer parses one ``TimeStampResp`` and exposes a semantic snapshot of its
CMS envelope and strict-DER ``TSTInfo``.  It checks fixed certificate hashes and
the internal equality of CMS messageDigest, ESS issuer/serial, and SignerInfo
fields, but deliberately does not verify CMS signature authenticity, an X.509
certificate path, revocation evidence, or any temporal relationship to an F-H1
plan.  It cannot issue an external-anchor report or represent ``VALID``.

The outer response and CMS containers admit a small, bounded BER subset.  The
signed ``TSTInfo`` is reparsed independently as complete, strict DER.  A
request/response comparison reports only deterministic semantic mismatch
codes; absence of such a mismatch is not cryptographic validation.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Final

from . import fh1_external_anchor_rfc3161_plan_v01 as plan_v01
from . import fh1_external_anchor_rfc3161_request_v01 as request_v01

MAX_RFC3161_RESPONSE_BER_DEPTH: Final = 32
MAX_RFC3161_RESPONSE_BER_NODES: Final = 4096
MAX_RFC3161_TST_INFO_DER_BYTES: Final = 16 * 1024
MAX_RFC3161_SIGNED_ATTRIBUTES: Final = 16
MAX_RFC3161_EMBEDDED_CERTIFICATES: Final = plan_v01.MAX_RFC3161_CERTIFICATE_COUNT
MAX_RFC3161_SIGNATURE_BYTES: Final = 8 * 1024
MAX_RFC3161_SERIAL_OCTETS: Final = 32
MAX_RFC3161_NONCE_OCTETS: Final = 32

PKCS7_SIGNED_DATA_OID: Final = "1.2.840.113549.1.7.2"
TST_INFO_CONTENT_TYPE_OID: Final = "1.2.840.113549.1.9.16.1.4"
CMS_CONTENT_TYPE_ATTRIBUTE_OID: Final = "1.2.840.113549.1.9.3"
CMS_MESSAGE_DIGEST_ATTRIBUTE_OID: Final = "1.2.840.113549.1.9.4"
CMS_ALGORITHM_PROTECTION_ATTRIBUTE_OID: Final = "1.2.840.113549.1.9.52"
ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID: Final = "1.2.840.113549.1.9.16.2.47"

MESSAGE_IMPRINT_MISMATCH: Final = "MESSAGE_IMPRINT_MISMATCH"
NONCE_MISMATCH: Final = "NONCE_MISMATCH"
NO_REQUEST_SEMANTIC_MISMATCH_DETECTED: Final = "NO_REQUEST_SEMANTIC_MISMATCH_DETECTED"

_REGISTERED_CERTIFICATE_SHA256: Final = frozenset(
    {
        plan_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256,
        *plan_v01.GLOBALSIGN_INTERMEDIATE_CERTIFICATE_SHA256,
        plan_v01.GLOBALSIGN_TRUST_ANCHOR_CERTIFICATE_SHA256,
    }
)

_UNIVERSAL = 0
_CONTEXT = 2
_BOOLEAN = 1
_INTEGER = 2
_BIT_STRING = 3
_OCTET_STRING = 4
_NULL = 5
_OBJECT_IDENTIFIER = 6
_SEQUENCE = 16
_SET = 17
_GENERALIZED_TIME = 24
_PRINTABLE_STRING = 19

_X501_COUNTRY_NAME_OID: Final = "2.5.4.6"
_X501_ORGANIZATION_NAME_OID: Final = "2.5.4.10"
_X501_COMMON_NAME_OID: Final = "2.5.4.3"
_REGISTERED_GLOBALSIGN_NAME_RDN_OIDS: Final = (
    _X501_COUNTRY_NAME_OID,
    _X501_ORGANIZATION_NAME_OID,
    _X501_COMMON_NAME_OID,
)

_SNAPSHOT_PROVENANCE = object()
_COMPARISON_PROVENANCE = object()
_GENERALIZED_TIME_RE = re.compile(
    rb"(?P<year>\d{4})(?P<month>\d{2})(?P<day>\d{2})"
    rb"(?P<hour>\d{2})(?P<minute>\d{2})(?P<second>\d{2})"
    rb"(?P<fraction>\.\d{1,6})?Z\Z",
    re.ASCII,
)
_PRINTABLE_STRING_RE = re.compile(rb"[A-Za-z0-9 '()+,\-./:=?]+\Z", re.ASCII)


class FH1ExternalAnchorRFC3161ResponseV01Error(ValueError):
    """Raised when response structure or unvalidated semantics are inadmissible."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _fail(code: str, message: str) -> None:
    raise FH1ExternalAnchorRFC3161ResponseV01Error(code, message)


@dataclass(frozen=True, slots=True)
class _Node:
    tag_class: int
    constructed: bool
    tag_number: int
    start: int
    header_end: int
    content_end: int
    end: int
    indefinite: bool
    children: tuple[_Node, ...]


@dataclass(slots=True)
class _Budget:
    nodes: int = 0

    def consume(self, *, depth: int) -> None:
        if depth > MAX_RFC3161_RESPONSE_BER_DEPTH:
            _fail("ASN1_DEPTH_LIMIT", "ASN.1 nesting exceeds the registered depth cap")
        self.nodes += 1
        if self.nodes > MAX_RFC3161_RESPONSE_BER_NODES:
            _fail("ASN1_NODE_LIMIT", "ASN.1 node count exceeds the registered cap")


def _parse_tag(raw: bytes, offset: int, limit: int) -> tuple[int, bool, int, int]:
    if offset >= limit:
        _fail("ASN1_TRUNCATED", "ASN.1 tag is truncated")
    first = raw[offset]
    offset += 1
    tag_class = first >> 6
    constructed = bool(first & 0x20)
    tag_number = first & 0x1F
    if tag_number != 0x1F:
        return tag_class, constructed, tag_number, offset

    tag_number = 0
    octets = 0
    while True:
        if offset >= limit:
            _fail("ASN1_TRUNCATED", "high-tag-number form is truncated")
        value = raw[offset]
        offset += 1
        octets += 1
        if octets == 1 and value == 0x80:
            _fail("ASN1_NON_MINIMAL_TAG", "high-tag-number form has a leading zero group")
        if octets > 5:
            _fail("ASN1_TAG_LIMIT", "ASN.1 tag number is unreasonably large")
        tag_number = (tag_number << 7) | (value & 0x7F)
        if not value & 0x80:
            break
    if tag_number < 31:
        _fail("ASN1_NON_MINIMAL_TAG", "high-tag-number form is not minimal")
    return tag_class, constructed, tag_number, offset


def _parse_length(raw: bytes, offset: int, limit: int) -> tuple[int | None, int]:
    if offset >= limit:
        _fail("ASN1_TRUNCATED", "ASN.1 length is truncated")
    first = raw[offset]
    offset += 1
    if first < 0x80:
        return first, offset
    if first == 0x80:
        return None, offset
    count = first & 0x7F
    if count == 0 or count > 4:
        _fail("ASN1_LENGTH_LIMIT", "ASN.1 length-of-length is inadmissible")
    if offset + count > limit:
        _fail("ASN1_TRUNCATED", "ASN.1 long-form length is truncated")
    if raw[offset] == 0:
        _fail("ASN1_NON_MINIMAL_LENGTH", "ASN.1 long-form length has a leading zero")
    length = int.from_bytes(raw[offset : offset + count], "big")
    offset += count
    if length < 128:
        _fail("ASN1_NON_MINIMAL_LENGTH", "ASN.1 long-form length is not minimal")
    return length, offset


def _indefinite_container_allowed(tag_class: int, tag_number: int) -> bool:
    return (tag_class == _UNIVERSAL and tag_number in {_OCTET_STRING, _SEQUENCE, _SET}) or (
        tag_class == _CONTEXT and tag_number in {0, 1}
    )


def _parse_node(
    raw: bytes,
    offset: int,
    limit: int,
    *,
    depth: int,
    budget: _Budget,
    allow_indefinite: bool,
) -> tuple[_Node, int]:
    start = offset
    tag_class, constructed, tag_number, offset = _parse_tag(raw, offset, limit)
    length, header_end = _parse_length(raw, offset, limit)
    if tag_class == _UNIVERSAL and tag_number == 0:
        _fail("ASN1_UNEXPECTED_EOC", "end-of-contents appears outside an indefinite container")
    budget.consume(depth=depth)

    if length is None:
        if not allow_indefinite:
            _fail("TSTINFO_NOT_DER", "indefinite length is forbidden in strict DER")
        if not constructed:
            _fail("ASN1_INDEFINITE_PRIMITIVE", "primitive ASN.1 value uses indefinite length")
        if not _indefinite_container_allowed(tag_class, tag_number):
            _fail("ASN1_INDEFINITE_CONTAINER", "indefinite length is not allowed for this tag")
        children: list[_Node] = []
        cursor = header_end
        while True:
            if cursor + 2 > limit:
                _fail("ASN1_MISSING_EOC", "indefinite ASN.1 container has no complete EOC")
            if raw[cursor : cursor + 2] == b"\x00\x00":
                return (
                    _Node(
                        tag_class,
                        constructed,
                        tag_number,
                        start,
                        header_end,
                        cursor,
                        cursor + 2,
                        True,
                        tuple(children),
                    ),
                    cursor + 2,
                )
            child, cursor = _parse_node(
                raw,
                cursor,
                limit,
                depth=depth + 1,
                budget=budget,
                allow_indefinite=allow_indefinite,
            )
            children.append(child)

    content_end = header_end + length
    if content_end > limit:
        _fail("ASN1_TRUNCATED", "ASN.1 content extends beyond its enclosing value")
    children_tuple: tuple[_Node, ...] = ()
    if constructed:
        children: list[_Node] = []
        cursor = header_end
        while cursor < content_end:
            child, cursor = _parse_node(
                raw,
                cursor,
                content_end,
                depth=depth + 1,
                budget=budget,
                allow_indefinite=allow_indefinite,
            )
            children.append(child)
        if cursor != content_end:
            _fail("ASN1_CONTAINER_LENGTH", "constructed ASN.1 content is not fully consumed")
        children_tuple = tuple(children)
    return (
        _Node(
            tag_class,
            constructed,
            tag_number,
            start,
            header_end,
            content_end,
            content_end,
            False,
            children_tuple,
        ),
        content_end,
    )


def _parse_single(raw: bytes, *, allow_indefinite: bool) -> _Node:
    budget = _Budget()
    node, end = _parse_node(
        raw,
        0,
        len(raw),
        depth=1,
        budget=budget,
        allow_indefinite=allow_indefinite,
    )
    if end != len(raw):
        _fail("ASN1_TRAILING_BYTES", "ASN.1 object has trailing bytes")
    return node


def _expect(
    node: _Node,
    *,
    tag_class: int,
    tag_number: int,
    constructed: bool | None = None,
    code: str,
    name: str,
) -> None:
    if node.tag_class != tag_class or node.tag_number != tag_number:
        _fail(code, f"{name} has an unexpected ASN.1 tag")
    if constructed is not None and node.constructed is not constructed:
        _fail(code, f"{name} has an unexpected primitive/constructed form")


def _content(raw: bytes, node: _Node) -> bytes:
    return raw[node.header_end : node.content_end]


def _encoded(raw: bytes, node: _Node) -> bytes:
    return raw[node.start : node.end]


def _decode_oid_content(content: bytes, *, code: str, name: str) -> str:
    if not content:
        _fail(code, f"{name} OID is empty")
    subidentifiers: list[int] = []
    value = 0
    in_component = False
    first_group = True
    for octet in content:
        if first_group and octet == 0x80:
            _fail(code, f"{name} OID has a non-minimal base-128 component")
        value = (value << 7) | (octet & 0x7F)
        if value > (1 << 63) - 1:
            _fail(code, f"{name} OID component is too large")
        in_component = bool(octet & 0x80)
        if not in_component:
            subidentifiers.append(value)
            value = 0
            first_group = True
        else:
            first_group = False
    if in_component or not subidentifiers:
        _fail(code, f"{name} OID is truncated")
    first = subidentifiers[0]
    if first < 40:
        arcs = [0, first]
    elif first < 80:
        arcs = [1, first - 40]
    else:
        arcs = [2, first - 80]
    arcs.extend(subidentifiers[1:])
    return ".".join(str(arc) for arc in arcs)


def _oid(raw: bytes, node: _Node, *, code: str, name: str) -> str:
    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_OBJECT_IDENTIFIER,
        constructed=False,
        code=code,
        name=name,
    )
    return _decode_oid_content(_content(raw, node), code=code, name=name)


def _integer_magnitude(
    raw: bytes,
    node: _Node,
    *,
    code: str,
    name: str,
    allow_zero: bool,
    maximum_octets: int,
) -> bytes:
    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_INTEGER,
        constructed=False,
        code=code,
        name=name,
    )
    value = _content(raw, node)
    if not value:
        _fail(code, f"{name} INTEGER is empty")
    if value[0] & 0x80:
        _fail(code, f"{name} INTEGER is negative")
    if len(value) > 1 and value[0] == 0 and value[1] < 0x80:
        _fail(code, f"{name} INTEGER is not minimally encoded")
    magnitude = value[1:] if len(value) > 1 and value[0] == 0 else value
    if len(magnitude) > maximum_octets:
        _fail(code, f"{name} INTEGER exceeds its octet cap")
    if not allow_zero and (not magnitude or all(octet == 0 for octet in magnitude)):
        _fail(code, f"{name} INTEGER must be positive")
    return magnitude


def _integer_value(
    raw: bytes,
    node: _Node,
    *,
    code: str,
    name: str,
    maximum_octets: int = 8,
) -> int:
    magnitude = _integer_magnitude(
        raw,
        node,
        code=code,
        name=name,
        allow_zero=True,
        maximum_octets=maximum_octets,
    )
    return int.from_bytes(magnitude, "big")


def _implicit_integer_value(content: bytes, *, code: str, name: str) -> int:
    if not content or content[0] & 0x80:
        _fail(code, f"{name} implicit INTEGER is empty or negative")
    if len(content) > 1 and content[0] == 0 and content[1] < 0x80:
        _fail(code, f"{name} implicit INTEGER is not minimally encoded")
    if len(content) > 4:
        _fail(code, f"{name} implicit INTEGER exceeds its octet cap")
    return int.from_bytes(content, "big")


def _algorithm_identifier(
    raw: bytes,
    node: _Node,
    *,
    expected_oid: str,
    parameters: str,
    code: str,
    name: str,
) -> None:
    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code=code,
        name=name,
    )
    expected_count = 1 if parameters == "ABSENT" else 2
    if len(node.children) != expected_count:
        _fail(code, f"{name} AlgorithmIdentifier parameters differ")
    if _oid(raw, node.children[0], code=code, name=name) != expected_oid:
        _fail(code, f"{name} algorithm OID differs")
    if parameters == "NULL":
        null = node.children[1]
        _expect(
            null,
            tag_class=_UNIVERSAL,
            tag_number=_NULL,
            constructed=False,
            code=code,
            name=f"{name} parameters",
        )
        if _content(raw, null):
            _fail(code, f"{name} NULL parameters are not empty")


def _implicit_signature_algorithm_identifier(raw: bytes, node: _Node) -> None:
    _expect(
        node,
        tag_class=_CONTEXT,
        tag_number=1,
        constructed=True,
        code="CMS_ALGORITHM_PROTECTION_SHAPE",
        name="CMSAlgorithmProtection signature algorithm",
    )
    if len(node.children) != 2:
        _fail(
            "CMS_ALGORITHM_PROTECTION_SHAPE",
            "CMSAlgorithmProtection signature AlgorithmIdentifier differs",
        )
    if (
        _oid(
            raw,
            node.children[0],
            code="CMS_ALGORITHM_PROTECTION_SHAPE",
            name="CMSAlgorithmProtection signature algorithm",
        )
        != plan_v01.SHA384_WITH_RSA_OID
    ):
        _fail(
            "CMS_ALGORITHM_PROTECTION_SHAPE",
            "CMSAlgorithmProtection signature algorithm OID differs",
        )
    null = node.children[1]
    _expect(
        null,
        tag_class=_UNIVERSAL,
        tag_number=_NULL,
        constructed=False,
        code="CMS_ALGORITHM_PROTECTION_SHAPE",
        name="CMSAlgorithmProtection signature parameters",
    )
    if _content(raw, null):
        _fail(
            "CMS_ALGORITHM_PROTECTION_SHAPE",
            "CMSAlgorithmProtection signature NULL parameters are not empty",
        )


def _require_der_tree(
    raw: bytes,
    node: _Node,
    *,
    code: str = "TSTINFO_NOT_DER",
) -> None:
    if node.indefinite:
        _fail(code, "strict DER contains an indefinite-length value")
    if node.tag_class == _UNIVERSAL:
        if node.tag_number in {_SEQUENCE, _SET} and not node.constructed:
            _fail(code, "DER SEQUENCE or SET is primitive")
        if node.tag_number not in {_SEQUENCE, _SET} and node.constructed:
            _fail(code, "DER primitive universal value is constructed")
        value = _content(raw, node)
        if node.tag_number == _BOOLEAN and value not in {b"\x00", b"\xff"}:
            _fail(code, "DER BOOLEAN is not canonical")
        if node.tag_number == _INTEGER:
            if not value:
                _fail(code, "DER INTEGER is empty")
            if len(value) > 1 and (
                (value[0] == 0 and value[1] < 0x80) or (value[0] == 0xFF and value[1] >= 0x80)
            ):
                _fail(code, "DER INTEGER is not minimal")
        if node.tag_number == _BIT_STRING:
            if not value or value[0] > 7:
                _fail(code, "DER BIT STRING has invalid unused-bit count")
            if len(value) == 1 and value[0] != 0:
                _fail(code, "empty DER BIT STRING has unused bits")
            if len(value) > 1 and value[0] and value[-1] & ((1 << value[0]) - 1):
                _fail(code, "DER BIT STRING has nonzero unused bits")
        if node.tag_number == _NULL and value:
            _fail(code, "DER NULL is not empty")
        if node.tag_number == _OBJECT_IDENTIFIER:
            _decode_oid_content(value, code=code, name="DER")
        if node.tag_number == _SET:
            encoded_children = [_encoded(raw, child) for child in node.children]
            if encoded_children != sorted(encoded_children):
                _fail(code, "DER SET OF members are not sorted")
    for child in node.children:
        _require_der_tree(raw, child, code=code)


def _require_registered_globalsign_x501_name(
    raw: bytes,
    node: _Node,
    *,
    code: str,
    name: str,
) -> None:
    """Require the fixed strict-DER GlobalSign C/O/CN Name profile."""

    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code=code,
        name=name,
    )
    _require_der_tree(raw, node, code=code)
    if len(node.children) != len(_REGISTERED_GLOBALSIGN_NAME_RDN_OIDS):
        _fail(code, f"{name} RDNSequence differs from the registered C/O/CN profile")
    for rdn, expected_oid in zip(node.children, _REGISTERED_GLOBALSIGN_NAME_RDN_OIDS, strict=True):
        _expect(
            rdn,
            tag_class=_UNIVERSAL,
            tag_number=_SET,
            constructed=True,
            code=code,
            name=f"{name} RelativeDistinguishedName",
        )
        if len(rdn.children) != 1:
            _fail(code, f"{name} RelativeDistinguishedName is not single-valued")
        attribute = rdn.children[0]
        _expect(
            attribute,
            tag_class=_UNIVERSAL,
            tag_number=_SEQUENCE,
            constructed=True,
            code=code,
            name=f"{name} AttributeTypeAndValue",
        )
        if len(attribute.children) != 2:
            _fail(code, f"{name} AttributeTypeAndValue field count differs")
        observed_oid = _oid(
            raw,
            attribute.children[0],
            code=code,
            name=f"{name} attribute type",
        )
        if observed_oid != expected_oid:
            _fail(code, f"{name} attribute OID order differs from the registered C/O/CN profile")
        value = attribute.children[1]
        _expect(
            value,
            tag_class=_UNIVERSAL,
            tag_number=_PRINTABLE_STRING,
            constructed=False,
            code=code,
            name=f"{name} attribute value",
        )
        text = _content(raw, value)
        if _PRINTABLE_STRING_RE.fullmatch(text) is None:
            _fail(code, f"{name} attribute value is not a valid non-empty PrintableString")
        if observed_oid == _X501_COUNTRY_NAME_OID:
            if len(text) != 2 or not all(0x41 <= octet <= 0x5A for octet in text):
                _fail(code, f"{name} countryName is not two uppercase ASCII letters")
        elif len(text) > 64:
            _fail(code, f"{name} organizationName or commonName exceeds 64 characters")


def _flatten_octet_string(raw: bytes, node: _Node) -> bytes:
    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_OCTET_STRING,
        constructed=None,
        code="CMS_ECONTENT_SHAPE",
        name="CMS eContent OCTET STRING",
    )
    if not node.constructed:
        result = _content(raw, node)
    else:
        pieces = [_flatten_octet_string(raw, child) for child in node.children]
        result = b"".join(pieces)
    if not result or len(result) > MAX_RFC3161_TST_INFO_DER_BYTES:
        _fail("CMS_TSTINFO_SIZE", "CMS TSTInfo is empty or exceeds its byte cap")
    return result


def _parse_generalized_time(raw: bytes, node: _Node) -> tuple[str, datetime]:
    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_GENERALIZED_TIME,
        constructed=False,
        code="TSTINFO_GENTIME",
        name="TSTInfo genTime",
    )
    value = _content(raw, node)
    match = _GENERALIZED_TIME_RE.fullmatch(value)
    if match is None:
        _fail("TSTINFO_GENTIME", "TSTInfo genTime is not strict UTC GeneralizedTime")
    fraction = match.group("fraction")
    if fraction is not None and fraction.endswith(b"0"):
        _fail("TSTINFO_GENTIME", "DER GeneralizedTime fractional seconds have trailing zeroes")
    microseconds = int((fraction[1:] if fraction else b"").ljust(6, b"0") or b"0")
    try:
        parsed = datetime(
            int(match.group("year")),
            int(match.group("month")),
            int(match.group("day")),
            int(match.group("hour")),
            int(match.group("minute")),
            int(match.group("second")),
            microseconds,
            tzinfo=UTC,
        )
    except ValueError as exc:
        raise FH1ExternalAnchorRFC3161ResponseV01Error(
            "TSTINFO_GENTIME", "TSTInfo genTime is not a real UTC instant"
        ) from exc
    text = parsed.strftime("%Y-%m-%dT%H:%M:%S")
    if fraction:
        text += fraction.decode("ascii")
    return text + "Z", parsed


def _parse_accuracy(raw: bytes, node: _Node) -> int:
    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="TSTINFO_ACCURACY",
        name="TSTInfo accuracy",
    )
    index = 0
    seconds = 0
    millis = 0
    micros = 0
    children = node.children
    if index < len(children) and children[index].tag_class == _UNIVERSAL:
        if children[index].tag_number != _INTEGER:
            _fail("TSTINFO_ACCURACY", "accuracy begins with an unknown universal field")
        seconds = _integer_value(
            raw,
            children[index],
            code="TSTINFO_ACCURACY",
            name="accuracy seconds",
            maximum_octets=4,
        )
        index += 1
    if index < len(children) and (
        children[index].tag_class == _CONTEXT and children[index].tag_number == 0
    ):
        child = children[index]
        if child.constructed:
            _fail("TSTINFO_ACCURACY", "accuracy millis is unexpectedly constructed")
        millis = _implicit_integer_value(
            _content(raw, child), code="TSTINFO_ACCURACY", name="accuracy millis"
        )
        if not 1 <= millis <= 999:
            _fail("TSTINFO_ACCURACY", "accuracy millis is outside 1..999")
        index += 1
    if index < len(children) and (
        children[index].tag_class == _CONTEXT and children[index].tag_number == 1
    ):
        child = children[index]
        if child.constructed:
            _fail("TSTINFO_ACCURACY", "accuracy micros is unexpectedly constructed")
        micros = _implicit_integer_value(
            _content(raw, child), code="TSTINFO_ACCURACY", name="accuracy micros"
        )
        if not 1 <= micros <= 999:
            _fail("TSTINFO_ACCURACY", "accuracy micros is outside 1..999")
        index += 1
    if index != len(children):
        _fail("TSTINFO_ACCURACY", "accuracy contains a duplicate or unknown field")
    total = seconds * 1_000_000 + millis * 1_000 + micros
    if not 1 <= total <= plan_v01.MAXIMUM_ACCURACY_MICROSECONDS:
        _fail("TSTINFO_ACCURACY", "accuracy is zero or exceeds the registered ceiling")
    return total


def _parse_tst_info(tst_info_der: bytes) -> dict[str, object]:
    if not tst_info_der or len(tst_info_der) > MAX_RFC3161_TST_INFO_DER_BYTES:
        _fail("CMS_TSTINFO_SIZE", "TSTInfo is empty or exceeds its byte cap")
    root = _parse_single(tst_info_der, allow_indefinite=False)
    _require_der_tree(tst_info_der, root)
    _expect(
        root,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="TSTINFO_SHAPE",
        name="TSTInfo",
    )
    children = root.children
    if len(children) < 7:
        _fail("TSTINFO_SHAPE", "TSTInfo lacks a mandatory registered-profile field")
    index = 0

    version = _integer_value(
        tst_info_der,
        children[index],
        code="TSTINFO_VERSION",
        name="TSTInfo version",
    )
    index += 1
    if version != 1:
        _fail("TSTINFO_VERSION", "TSTInfo version is not v1")

    policy_oid = _oid(
        tst_info_der,
        children[index],
        code="TSTINFO_POLICY",
        name="TSTInfo policy",
    )
    index += 1
    if policy_oid != plan_v01.GLOBALSIGN_TSA_POLICY_OID:
        _fail("TSTINFO_POLICY", "TSTInfo policy differs from the registered GlobalSign policy")

    imprint = children[index]
    index += 1
    _expect(
        imprint,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="TSTINFO_MESSAGE_IMPRINT",
        name="TSTInfo messageImprint",
    )
    if len(imprint.children) != 2:
        _fail("TSTINFO_MESSAGE_IMPRINT", "TSTInfo messageImprint shape differs")
    _algorithm_identifier(
        tst_info_der,
        imprint.children[0],
        expected_oid=plan_v01.SHA256_OID,
        parameters="NULL",
        code="TSTINFO_MESSAGE_IMPRINT",
        name="TSTInfo message-imprint",
    )
    hashed_message = imprint.children[1]
    _expect(
        hashed_message,
        tag_class=_UNIVERSAL,
        tag_number=_OCTET_STRING,
        constructed=False,
        code="TSTINFO_MESSAGE_IMPRINT",
        name="TSTInfo hashedMessage",
    )
    message_imprint = _content(tst_info_der, hashed_message)
    if len(message_imprint) != 32:
        _fail("TSTINFO_MESSAGE_IMPRINT", "TSTInfo hashedMessage is not exactly 32 bytes")

    serial = _integer_magnitude(
        tst_info_der,
        children[index],
        code="TSTINFO_SERIAL",
        name="TSTInfo serialNumber",
        allow_zero=False,
        maximum_octets=MAX_RFC3161_SERIAL_OCTETS,
    )
    index += 1
    gen_time, _ = _parse_generalized_time(tst_info_der, children[index])
    index += 1

    if index >= len(children) or not (
        children[index].tag_class == _UNIVERSAL and children[index].tag_number == _SEQUENCE
    ):
        _fail("TSTINFO_ACCURACY", "registered-profile TSTInfo accuracy is absent")
    accuracy_microseconds = _parse_accuracy(tst_info_der, children[index])
    index += 1

    if index < len(children) and (
        children[index].tag_class == _UNIVERSAL and children[index].tag_number == _BOOLEAN
    ):
        _fail("TSTINFO_ORDERING", "registered profile requires default ordering=false to be absent")

    if index >= len(children) or not (
        children[index].tag_class == _UNIVERSAL and children[index].tag_number == _INTEGER
    ):
        _fail("TSTINFO_NONCE", "registered-profile TSTInfo nonce is absent")
    nonce = _integer_magnitude(
        tst_info_der,
        children[index],
        code="TSTINFO_NONCE",
        name="TSTInfo nonce",
        allow_zero=False,
        maximum_octets=MAX_RFC3161_NONCE_OCTETS,
    )
    index += 1

    if index < len(children) and (
        children[index].tag_class == _UNIVERSAL and children[index].tag_number == _INTEGER
    ):
        _fail("TSTINFO_NONCE", "TSTInfo contains a duplicate nonce field")

    tsa_directory_name_der_sha256: str | None = None
    if index < len(children) and (
        children[index].tag_class == _CONTEXT and children[index].tag_number == 0
    ):
        tsa = children[index]
        if not tsa.constructed or len(tsa.children) != 1:
            _fail("TSTINFO_TSA_NAME", "TSTInfo tsa field has an unexpected shape")
        directory_name = tsa.children[0]
        _expect(
            directory_name,
            tag_class=_CONTEXT,
            tag_number=4,
            constructed=True,
            code="TSTINFO_TSA_NAME",
            name="TSTInfo tsa directoryName",
        )
        if len(directory_name.children) != 1:
            _fail("TSTINFO_TSA_NAME", "TSTInfo tsa directoryName cardinality differs")
        tsa_name = directory_name.children[0]
        _require_registered_globalsign_x501_name(
            tst_info_der,
            tsa_name,
            code="TSTINFO_TSA_NAME",
            name="TSTInfo tsa Name",
        )
        tsa_directory_name_der_sha256 = hashlib.sha256(_encoded(tst_info_der, tsa_name)).hexdigest()
        index += 1

    if tsa_directory_name_der_sha256 is None:
        _fail("TSTINFO_TSA_NAME", "registered-profile TSTInfo tsa directoryName is absent")

    if index < len(children) and (
        children[index].tag_class == _CONTEXT and children[index].tag_number == 1
    ):
        _fail("TSTINFO_EXTENSIONS", "registered profile forbids TSTInfo extensions")
    if index != len(children):
        _fail("TSTINFO_UNKNOWN_FIELD", "TSTInfo contains a duplicate, unknown, or trailing field")

    return {
        "tst_info_version": version,
        "tsa_policy_oid": policy_oid,
        "message_imprint_algorithm_oid": plan_v01.SHA256_OID,
        "message_imprint_sha256": message_imprint.hex(),
        "serial_number_hex": serial.hex(),
        "gen_time": gen_time,
        "accuracy_microseconds": accuracy_microseconds,
        "ordering": False,
        "nonce_magnitude_hex": nonce.hex(),
        "nonce_magnitude_octets": len(nonce),
        "tsa_name_present": True,
        "tsa_directory_name_der_sha256": tsa_directory_name_der_sha256,
        "extensions_present": False,
    }


def _parse_pki_status(raw: bytes, node: _Node) -> int:
    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="PKI_STATUS_INFO_SHAPE",
        name="PKIStatusInfo",
    )
    if not node.children:
        _fail("PKI_STATUS_INFO_SHAPE", "PKIStatusInfo is empty")
    status = _integer_value(
        raw,
        node.children[0],
        code="PKI_STATUS_INFO_SHAPE",
        name="PKIStatus",
        maximum_octets=4,
    )
    if status != 0:
        _fail("PKI_STATUS_NOT_GRANTED", "TimeStampResp status is not granted(0)")
    if len(node.children) != 1:
        _fail(
            "PKI_STATUS_INFO_SHAPE",
            "granted response has an unexpected statusString, failInfo, or trailing field",
        )
    return status


def _parse_ess_signing_certificate_v2(raw: bytes, value: _Node) -> dict[str, str]:
    _expect(
        value,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="SigningCertificateV2",
    )
    if len(value.children) != 1:
        _fail("CMS_ESS_CERT_ID_V2_SHAPE", "SigningCertificateV2 policies or fields differ")
    certs = value.children[0]
    _expect(
        certs,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="SigningCertificateV2 certs",
    )
    if len(certs.children) != 1:
        _fail("CMS_ESS_CERT_ID_V2_SHAPE", "SigningCertificateV2 must contain one ESSCertIDv2")
    ess = certs.children[0]
    _expect(
        ess,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="ESSCertIDv2",
    )
    if len(ess.children) != 2:
        _fail("CMS_ESS_CERT_ID_V2_SHAPE", "ESSCertIDv2 field count differs")
    cert_hash = ess.children[0]
    _expect(
        cert_hash,
        tag_class=_UNIVERSAL,
        tag_number=_OCTET_STRING,
        constructed=False,
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="ESSCertIDv2 certHash",
    )
    value_hash = _content(raw, cert_hash)
    if len(value_hash) != 32:
        _fail("CMS_ESS_CERT_ID_V2_SHAPE", "ESSCertIDv2 default-SHA256 certHash differs")
    issuer_serial = ess.children[1]
    _expect(
        issuer_serial,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="ESSCertIDv2 issuerSerial",
    )
    if len(issuer_serial.children) != 2:
        _fail("CMS_ESS_CERT_ID_V2_SHAPE", "ESSCertIDv2 issuerSerial shape differs")
    general_names = issuer_serial.children[0]
    _expect(
        general_names,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="ESSCertIDv2 issuer GeneralNames",
    )
    if len(general_names.children) != 1:
        _fail("CMS_ESS_CERT_ID_V2_SHAPE", "ESS issuer GeneralNames cardinality differs")
    directory_name = general_names.children[0]
    _expect(
        directory_name,
        tag_class=_CONTEXT,
        tag_number=4,
        constructed=True,
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="ESS issuer directoryName",
    )
    if len(directory_name.children) != 1:
        _fail("CMS_ESS_CERT_ID_V2_SHAPE", "ESS issuer directoryName cardinality differs")
    issuer_name = directory_name.children[0]
    _require_registered_globalsign_x501_name(
        raw,
        issuer_name,
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="ESS issuer Name",
    )
    issuer_serial_magnitude = _integer_magnitude(
        raw,
        issuer_serial.children[1],
        code="CMS_ESS_CERT_ID_V2_SHAPE",
        name="ESSCertIDv2 issuer serial",
        allow_zero=False,
        maximum_octets=MAX_RFC3161_SERIAL_OCTETS,
    )
    return {
        "ess_cert_id_v2_sha256": value_hash.hex(),
        "ess_issuer_name_der_sha256": hashlib.sha256(_encoded(raw, issuer_name)).hexdigest(),
        "ess_issuer_serial_hex": issuer_serial_magnitude.hex(),
    }


def _parse_signed_attributes(
    raw: bytes,
    node: _Node,
) -> tuple[tuple[str, ...], str, dict[str, str], bytes]:
    _expect(
        node,
        tag_class=_CONTEXT,
        tag_number=0,
        constructed=True,
        code="CMS_SIGNED_ATTRIBUTES_SHAPE",
        name="SignerInfo signedAttrs",
    )
    attributes = node.children
    if not attributes or len(attributes) > MAX_RFC3161_SIGNED_ATTRIBUTES:
        _fail("CMS_SIGNED_ATTRIBUTES_LIMIT", "signedAttrs is empty or exceeds its count cap")
    _require_der_tree(raw, node, code="CMS_SIGNED_ATTRIBUTES_DER")
    encoded_attributes = [_encoded(raw, child) for child in attributes]
    if encoded_attributes != sorted(encoded_attributes):
        _fail("CMS_SIGNED_ATTRIBUTES_DER", "signedAttrs SET OF is not DER sorted")

    parsed: dict[str, _Node] = {}
    for attribute in attributes:
        _expect(
            attribute,
            tag_class=_UNIVERSAL,
            tag_number=_SEQUENCE,
            constructed=True,
            code="CMS_SIGNED_ATTRIBUTES_SHAPE",
            name="CMS Attribute",
        )
        if len(attribute.children) != 2:
            _fail("CMS_SIGNED_ATTRIBUTES_SHAPE", "CMS Attribute field count differs")
        oid = _oid(
            raw,
            attribute.children[0],
            code="CMS_SIGNED_ATTRIBUTES_SHAPE",
            name="CMS Attribute type",
        )
        values = attribute.children[1]
        _expect(
            values,
            tag_class=_UNIVERSAL,
            tag_number=_SET,
            constructed=True,
            code="CMS_SIGNED_ATTRIBUTES_SHAPE",
            name="CMS Attribute values",
        )
        if len(values.children) != 1:
            _fail("CMS_SIGNED_ATTRIBUTES_SHAPE", "CMS Attribute must contain exactly one value")
        if oid in parsed:
            _fail("CMS_SIGNED_ATTRIBUTES_DUPLICATE", "CMS signedAttrs contains a duplicate OID")
        parsed[oid] = values.children[0]

    expected = {
        CMS_CONTENT_TYPE_ATTRIBUTE_OID,
        CMS_MESSAGE_DIGEST_ATTRIBUTE_OID,
        CMS_ALGORITHM_PROTECTION_ATTRIBUTE_OID,
        ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID,
    }
    if set(parsed) != expected:
        _fail("CMS_SIGNED_ATTRIBUTES_UNKNOWN", "CMS signedAttrs key set differs from the profile")

    content_type = _oid(
        raw,
        parsed[CMS_CONTENT_TYPE_ATTRIBUTE_OID],
        code="CMS_CONTENT_TYPE_ATTRIBUTE",
        name="CMS contentType attribute",
    )
    if content_type != TST_INFO_CONTENT_TYPE_OID:
        _fail("CMS_CONTENT_TYPE_ATTRIBUTE", "CMS contentType attribute differs from TSTInfo")

    digest = parsed[CMS_MESSAGE_DIGEST_ATTRIBUTE_OID]
    _expect(
        digest,
        tag_class=_UNIVERSAL,
        tag_number=_OCTET_STRING,
        constructed=False,
        code="CMS_MESSAGE_DIGEST_ATTRIBUTE",
        name="CMS messageDigest attribute",
    )
    message_digest = _content(raw, digest)
    if len(message_digest) != 48:
        _fail("CMS_MESSAGE_DIGEST_ATTRIBUTE", "CMS SHA-384 messageDigest is not 48 bytes")

    protection = parsed[CMS_ALGORITHM_PROTECTION_ATTRIBUTE_OID]
    _expect(
        protection,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_ALGORITHM_PROTECTION_SHAPE",
        name="CMSAlgorithmProtection",
    )
    if len(protection.children) != 2:
        _fail("CMS_ALGORITHM_PROTECTION_SHAPE", "CMSAlgorithmProtection field count differs")
    _algorithm_identifier(
        raw,
        protection.children[0],
        expected_oid=plan_v01.SHA384_OID,
        parameters="ABSENT",
        code="CMS_ALGORITHM_PROTECTION_SHAPE",
        name="CMSAlgorithmProtection digest",
    )
    _implicit_signature_algorithm_identifier(raw, protection.children[1])

    ess = _parse_ess_signing_certificate_v2(raw, parsed[ESS_SIGNING_CERTIFICATE_V2_ATTRIBUTE_OID])
    encoded_signed_attributes = _encoded(raw, node)
    if encoded_signed_attributes[0] != 0xA0:
        _fail("CMS_SIGNED_ATTRIBUTES_DER", "signedAttrs does not use canonical [0] tag form")
    signature_input = b"\x31" + encoded_signed_attributes[1:]
    return tuple(parsed), message_digest.hex(), ess, signature_input


def _parse_signer_info(raw: bytes, node: _Node) -> dict[str, object]:
    _expect(
        node,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_SIGNER_INFO_SHAPE",
        name="SignerInfo",
    )
    children = node.children
    if len(children) != 6:
        _fail("CMS_SIGNER_INFO_SHAPE", "SignerInfo field count differs")
    if (
        _integer_value(
            raw,
            children[0],
            code="CMS_SIGNER_INFO_VERSION",
            name="SignerInfo version",
        )
        != 1
    ):
        _fail("CMS_SIGNER_INFO_VERSION", "SignerInfo version is not issuerAndSerial v1")
    sid = children[1]
    _expect(
        sid,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_SIGNER_IDENTIFIER_SHAPE",
        name="SignerInfo issuerAndSerialNumber",
    )
    if len(sid.children) != 2:
        _fail("CMS_SIGNER_IDENTIFIER_SHAPE", "issuerAndSerialNumber field count differs")
    signer_issuer_name = sid.children[0]
    _require_registered_globalsign_x501_name(
        raw,
        signer_issuer_name,
        code="CMS_SIGNER_IDENTIFIER_SHAPE",
        name="SignerInfo issuer Name",
    )
    signer_serial = _integer_magnitude(
        raw,
        sid.children[1],
        code="CMS_SIGNER_IDENTIFIER_SHAPE",
        name="SignerInfo signer serial",
        allow_zero=False,
        maximum_octets=MAX_RFC3161_SERIAL_OCTETS,
    )
    _algorithm_identifier(
        raw,
        children[2],
        expected_oid=plan_v01.SHA384_OID,
        parameters="ABSENT",
        code="CMS_DIGEST_ALGORITHM",
        name="SignerInfo digest",
    )
    attribute_oids, message_digest, ess, signature_input = _parse_signed_attributes(
        raw, children[3]
    )
    signer_issuer_name_sha256 = hashlib.sha256(_encoded(raw, signer_issuer_name)).hexdigest()
    if ess["ess_issuer_name_der_sha256"] != signer_issuer_name_sha256:
        _fail("CMS_ESS_SIGNER_IDENTIFIER_MISMATCH", "ESS and SignerInfo issuer Names differ")
    if ess["ess_issuer_serial_hex"] != signer_serial.hex():
        _fail("CMS_ESS_SIGNER_IDENTIFIER_MISMATCH", "ESS and SignerInfo serials differ")
    _algorithm_identifier(
        raw,
        children[4],
        expected_oid=plan_v01.SHA384_WITH_RSA_OID,
        parameters="NULL",
        code="CMS_SIGNATURE_ALGORITHM",
        name="SignerInfo signature",
    )
    signature = children[5]
    _expect(
        signature,
        tag_class=_UNIVERSAL,
        tag_number=_OCTET_STRING,
        constructed=False,
        code="CMS_SIGNATURE_SHAPE",
        name="SignerInfo signature value",
    )
    signature_bytes = _content(raw, signature)
    if not signature_bytes or len(signature_bytes) > MAX_RFC3161_SIGNATURE_BYTES:
        _fail("CMS_SIGNATURE_SHAPE", "SignerInfo signature is empty or exceeds its cap")
    return {
        "signed_attribute_oids": attribute_oids,
        "cms_message_digest_sha384": message_digest,
        **ess,
        "signer_identifier_issuer_name_der_sha256": signer_issuer_name_sha256,
        "signer_identifier_serial_hex": signer_serial.hex(),
        "cms_signature_octets": len(signature_bytes),
        "cms_signed_attributes_der_for_signature": signature_input,
    }


def _parse_cms(raw: bytes, content_info: _Node) -> tuple[bytes, bytes, dict[str, object]]:
    _expect(
        content_info,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_CONTENT_INFO_SHAPE",
        name="CMS ContentInfo",
    )
    if len(content_info.children) != 2:
        _fail("CMS_CONTENT_INFO_SHAPE", "CMS ContentInfo field count differs")
    content_type = _oid(
        raw,
        content_info.children[0],
        code="CMS_CONTENT_INFO_SHAPE",
        name="CMS ContentInfo contentType",
    )
    if content_type != PKCS7_SIGNED_DATA_OID:
        _fail("CMS_CONTENT_TYPE_MISMATCH", "CMS ContentInfo is not signedData")
    explicit = content_info.children[1]
    _expect(
        explicit,
        tag_class=_CONTEXT,
        tag_number=0,
        constructed=True,
        code="CMS_CONTENT_INFO_SHAPE",
        name="CMS ContentInfo content",
    )
    if len(explicit.children) != 1:
        _fail("CMS_CONTENT_INFO_SHAPE", "CMS explicit content cardinality differs")
    signed_data = explicit.children[0]
    _expect(
        signed_data,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_SIGNED_DATA_SHAPE",
        name="CMS SignedData",
    )
    children = signed_data.children
    if len(children) < 4:
        _fail("CMS_SIGNED_DATA_SHAPE", "CMS SignedData lacks mandatory fields")
    index = 0
    if (
        _integer_value(
            raw,
            children[index],
            code="CMS_SIGNED_DATA_VERSION",
            name="SignedData version",
        )
        != 3
    ):
        _fail("CMS_SIGNED_DATA_VERSION", "SignedData version is not v3")
    index += 1
    digest_algorithms = children[index]
    index += 1
    _expect(
        digest_algorithms,
        tag_class=_UNIVERSAL,
        tag_number=_SET,
        constructed=True,
        code="CMS_DIGEST_ALGORITHMS",
        name="SignedData digestAlgorithms",
    )
    if len(digest_algorithms.children) != 1:
        _fail("CMS_DIGEST_ALGORITHMS", "SignedData must contain exactly one digest algorithm")
    _algorithm_identifier(
        raw,
        digest_algorithms.children[0],
        expected_oid=plan_v01.SHA384_OID,
        parameters="ABSENT",
        code="CMS_DIGEST_ALGORITHMS",
        name="SignedData digest",
    )

    encap = children[index]
    index += 1
    _expect(
        encap,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="CMS_ENCAP_CONTENT_SHAPE",
        name="EncapsulatedContentInfo",
    )
    if len(encap.children) != 2:
        _fail("CMS_ENCAP_CONTENT_SHAPE", "EncapsulatedContentInfo field count differs")
    if (
        _oid(
            raw,
            encap.children[0],
            code="CMS_ENCAP_CONTENT_SHAPE",
            name="encapsulated content type",
        )
        != TST_INFO_CONTENT_TYPE_OID
    ):
        _fail("CMS_ECONTENT_TYPE_MISMATCH", "CMS eContentType is not id-ct-TSTInfo")
    econtent = encap.children[1]
    _expect(
        econtent,
        tag_class=_CONTEXT,
        tag_number=0,
        constructed=True,
        code="CMS_ECONTENT_SHAPE",
        name="CMS eContent",
    )
    if len(econtent.children) != 1:
        _fail("CMS_ECONTENT_SHAPE", "CMS eContent cardinality differs")
    tst_info_der = _flatten_octet_string(raw, econtent.children[0])

    certificate_count = 0
    if index < len(children) and (
        children[index].tag_class == _CONTEXT and children[index].tag_number == 0
    ):
        certificates = children[index]
        index += 1
        if not certificates.constructed:
            _fail("CMS_CERTIFICATE_SET_SHAPE", "CMS CertificateSet is primitive")
        certificate_count = len(certificates.children)
        if not 1 <= certificate_count <= MAX_RFC3161_EMBEDDED_CERTIFICATES:
            _fail("CMS_CERTIFICATE_COUNT", "CMS embedded-certificate count is outside its cap")
        seen: set[str] = set()
        certificate_octets = 0
        for certificate in certificates.children:
            _expect(
                certificate,
                tag_class=_UNIVERSAL,
                tag_number=_SEQUENCE,
                constructed=True,
                code="CMS_CERTIFICATE_SET_SHAPE",
                name="CMS certificate choice",
            )
            certificate_der = _encoded(raw, certificate)
            if len(certificate_der) > plan_v01.MAX_RFC3161_CERTIFICATE_DER_BYTES:
                _fail("CMS_CERTIFICATE_SIZE", "embedded certificate exceeds its byte cap")
            certificate_octets += len(certificate_der)
            if certificate_octets > plan_v01.MAX_RFC3161_CERTIFICATE_CHAIN_DER_BYTES:
                _fail("CMS_CERTIFICATE_SIZE", "embedded certificate set exceeds its byte cap")
            _require_der_tree(raw, certificate, code="CMS_CERTIFICATE_DER")
            digest = hashlib.sha256(certificate_der).hexdigest()
            if digest in seen:
                _fail("CMS_CERTIFICATE_DUPLICATE", "CMS CertificateSet contains duplicates")
            if digest not in _REGISTERED_CERTIFICATE_SHA256:
                _fail("CMS_CERTIFICATE_UNREGISTERED", "CMS embeds an unregistered certificate")
            seen.add(digest)
        if plan_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256 not in seen:
            _fail("CMS_SIGNER_CERTIFICATE_MISSING", "registered signer certificate is absent")
    else:
        _fail("CMS_CERTIFICATE_COUNT", "registered-profile CMS CertificateSet is absent")

    if index < len(children) and (
        children[index].tag_class == _CONTEXT and children[index].tag_number == 1
    ):
        _fail("CMS_EMBEDDED_CRLS_UNSUPPORTED", "registered profile forbids embedded CMS CRLs")
    if index >= len(children):
        _fail("CMS_SIGNER_INFO_COUNT", "CMS signerInfos is absent")
    signer_infos = children[index]
    index += 1
    _expect(
        signer_infos,
        tag_class=_UNIVERSAL,
        tag_number=_SET,
        constructed=True,
        code="CMS_SIGNER_INFO_COUNT",
        name="CMS signerInfos",
    )
    if len(signer_infos.children) != 1:
        _fail("CMS_SIGNER_INFO_COUNT", "CMS must contain exactly one SignerInfo")
    signer = _parse_signer_info(raw, signer_infos.children[0])
    if signer["cms_message_digest_sha384"] != hashlib.sha384(tst_info_der).hexdigest():
        _fail("CMS_MESSAGE_DIGEST_MISMATCH", "CMS messageDigest differs from TSTInfo")
    if signer["ess_cert_id_v2_sha256"] != plan_v01.GLOBALSIGN_SIGNER_CERTIFICATE_SHA256:
        _fail(
            "CMS_ESS_SIGNER_CERTIFICATE_MISMATCH",
            "ESSCertIDv2 does not identify the registered signer certificate",
        )
    if index != len(children):
        _fail("CMS_SIGNED_DATA_UNKNOWN_FIELD", "SignedData has an unknown or trailing field")
    signature_input = signer.pop("cms_signed_attributes_der_for_signature")
    if type(signature_input) is not bytes:
        _fail("CMS_SIGNED_ATTRIBUTES_DER", "signedAttrs signature input is absent")
    return (
        tst_info_der,
        signature_input,
        {
            "cms_content_type_oid": content_type,
            "signed_data_version": 3,
            "cms_digest_algorithm_oid": plan_v01.SHA384_OID,
            "embedded_certificate_count": certificate_count,
            "embedded_certificate_sha256": tuple(sorted(seen)),
            "embedded_crl_count": 0,
            "signer_info_count": 1,
            **signer,
        },
    )


def _parse_response(raw: bytes) -> tuple[dict[str, object], bytes, bytes]:
    root = _parse_single(raw, allow_indefinite=True)
    _expect(
        root,
        tag_class=_UNIVERSAL,
        tag_number=_SEQUENCE,
        constructed=True,
        code="TIMESTAMP_RESPONSE_SHAPE",
        name="TimeStampResp",
    )
    if not root.children:
        _fail("PKI_STATUS_INFO_SHAPE", "TimeStampResp has no PKIStatusInfo")
    status = _parse_pki_status(raw, root.children[0])
    if len(root.children) < 2:
        _fail("TIMESTAMP_TOKEN_MISSING", "granted TimeStampResp has no TimeStampToken")
    if len(root.children) > 2:
        _fail("TIMESTAMP_TOKEN_CARDINALITY", "TimeStampResp has duplicate or trailing token data")
    tst_info_der, signature_input, cms = _parse_cms(raw, root.children[1])
    tst_info = _parse_tst_info(tst_info_der)
    return (
        {
            "response_sha256": hashlib.sha256(raw).hexdigest(),
            "pki_status": status,
            **cms,
            **tst_info,
        },
        tst_info_der,
        signature_input,
    )


class _FactoryArtifact:
    __slots__ = ()

    def __new__(cls, *_args: object, **_kwargs: object) -> _FactoryArtifact:
        raise TypeError(f"{cls.__name__} instances are factory-issued only")

    def __setattr__(self, _name: str, _value: object) -> None:
        raise AttributeError(f"{type(self).__name__} is immutable")


class FH1RFC3161UnvalidatedResponseSemanticSnapshotV01(_FactoryArtifact):
    """Factory-issued response semantics with no cryptographic-validity meaning."""

    __slots__ = (
        "_bindings",
        "_cms_signed_attributes_der_for_signature",
        "_provenance",
        "_response_bytes",
        "_tst_info_der",
    )

    @property
    def bindings(self) -> Mapping[str, object]:
        _snapshot_parts(self)
        return self._bindings

    @property
    def tst_info_der(self) -> bytes:
        _snapshot_parts(self)
        return bytes(self._tst_info_der)

    @property
    def cms_signed_attributes_der_for_signature(self) -> bytes:
        """Return the DER SET OF bytes a later CMS verifier must verify."""

        _snapshot_parts(self)
        return bytes(self._cms_signed_attributes_der_for_signature)


class FH1RFC3161UnvalidatedRequestResponseSemanticComparisonV01(_FactoryArtifact):
    """Request/response field comparison; never a validation result."""

    __slots__ = ("_bindings", "_provenance", "_request", "_response")

    @property
    def bindings(self) -> Mapping[str, object]:
        _comparison_bindings(self)
        return self._bindings

    @property
    def failure_code(self) -> str:
        return str(_comparison_bindings(self)["failure_code"])


def _exact_semantic_value_matches(observed: object, expected: object) -> bool:
    if type(observed) is not type(expected):
        return False
    if type(expected) is tuple:
        return len(observed) == len(expected) and all(  # type: ignore[arg-type]
            _exact_semantic_value_matches(left, right)
            for left, right in zip(observed, expected, strict=True)  # type: ignore[arg-type]
        )
    return observed == expected


def _exact_semantic_mapping_matches(
    observed: Mapping[str, object],
    expected: Mapping[str, object],
) -> bool:
    return set(observed) == set(expected) and all(
        _exact_semantic_value_matches(observed[key], value) for key, value in expected.items()
    )


def _snapshot_parts(
    snapshot: object,
) -> tuple[dict[str, object], bytes, bytes]:
    if type(snapshot) is not FH1RFC3161UnvalidatedResponseSemanticSnapshotV01:
        raise TypeError(
            "snapshot must have exact type FH1RFC3161UnvalidatedResponseSemanticSnapshotV01"
        )
    if getattr(snapshot, "_provenance", None) is not _SNAPSHOT_PROVENANCE:
        _fail("SNAPSHOT_PROVENANCE", "response semantic snapshot was not factory-issued")
    bindings = getattr(snapshot, "_bindings", None)
    tst_info_der = getattr(snapshot, "_tst_info_der", None)
    signature_input = getattr(snapshot, "_cms_signed_attributes_der_for_signature", None)
    response_bytes = getattr(snapshot, "_response_bytes", None)
    if (
        type(bindings) is not MappingProxyType
        or type(tst_info_der) is not bytes
        or type(signature_input) is not bytes
        or type(response_bytes) is not bytes
    ):
        _fail("SNAPSHOT_SEAL", "response semantic snapshot seal is absent")
    if not response_bytes or len(response_bytes) > plan_v01.MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES:
        _fail("SNAPSHOT_SEAL", "sealed response bytes are outside the registered size cap")
    try:
        expected_bindings, expected_tst_info, expected_signature_input = _parse_response(
            response_bytes
        )
    except FH1ExternalAnchorRFC3161ResponseV01Error as exc:
        raise FH1ExternalAnchorRFC3161ResponseV01Error(
            "SNAPSHOT_SEAL", "sealed response bytes no longer parse"
        ) from exc
    if (
        not _exact_semantic_mapping_matches(bindings, expected_bindings)
        or tst_info_der != expected_tst_info
        or signature_input != expected_signature_input
    ):
        _fail("SNAPSHOT_SEAL", "response semantic snapshot differs from sealed response bytes")
    return dict(bindings), bytes(tst_info_der), bytes(signature_input)


def _semantic_comparison_payload(
    *,
    response: FH1RFC3161UnvalidatedResponseSemanticSnapshotV01,
    request: request_v01.FH1RFC3161UnvalidatedTimestampRequestV01,
) -> dict[str, object]:
    response_bindings, _, _ = _snapshot_parts(response)
    if type(request) is not request_v01.FH1RFC3161UnvalidatedTimestampRequestV01:
        raise TypeError("request must have exact type FH1RFC3161UnvalidatedTimestampRequestV01")
    request_bindings = dict(request.bindings)
    imprint_matches = (
        response_bindings["message_imprint_sha256"] == request_bindings["message_imprint_sha256"]
    )
    nonce_matches = (
        response_bindings["nonce_magnitude_hex"] == request_bindings["nonce_magnitude_hex"]
    )
    if not imprint_matches:
        failure_code = MESSAGE_IMPRINT_MISMATCH
    elif not nonce_matches:
        failure_code = NONCE_MISMATCH
    else:
        failure_code = NO_REQUEST_SEMANTIC_MISMATCH_DETECTED
    return {
        "message_imprint_matches": imprint_matches,
        "nonce_matches": nonce_matches,
        "failure_code": failure_code,
        "cryptographic_validation_performed": False,
    }


def _comparison_bindings(comparison: object) -> dict[str, object]:
    if type(comparison) is not FH1RFC3161UnvalidatedRequestResponseSemanticComparisonV01:
        raise TypeError(
            "comparison must have exact type "
            "FH1RFC3161UnvalidatedRequestResponseSemanticComparisonV01"
        )
    if getattr(comparison, "_provenance", None) is not _COMPARISON_PROVENANCE:
        _fail("COMPARISON_PROVENANCE", "semantic comparison was not factory-issued")
    bindings = getattr(comparison, "_bindings", None)
    response = getattr(comparison, "_response", None)
    request = getattr(comparison, "_request", None)
    if (
        type(bindings) is not MappingProxyType
        or type(response) is not FH1RFC3161UnvalidatedResponseSemanticSnapshotV01
        or type(request) is not request_v01.FH1RFC3161UnvalidatedTimestampRequestV01
    ):
        _fail("COMPARISON_SEAL", "semantic comparison seal is absent")
    expected = _semantic_comparison_payload(response=response, request=request)
    if not _exact_semantic_mapping_matches(bindings, expected):
        _fail("COMPARISON_SEAL", "semantic comparison differs from sealed inputs")
    return dict(bindings)


def parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01(
    raw: object,
) -> FH1RFC3161UnvalidatedResponseSemanticSnapshotV01:
    """Parse bounded response semantics without verifying any cryptographic claim."""

    if type(raw) is not bytes:
        raise TypeError("RFC 3161 timestamp-response bytes must have exact type bytes")
    if not raw or len(raw) > plan_v01.MAX_RFC3161_TIMESTAMP_RESPONSE_BYTES:
        _fail("RESPONSE_SIZE", "RFC 3161 timestamp response is empty or exceeds its cap")
    bindings, tst_info_der, signature_input = _parse_response(raw)
    snapshot = object.__new__(FH1RFC3161UnvalidatedResponseSemanticSnapshotV01)
    object.__setattr__(snapshot, "_bindings", MappingProxyType(dict(bindings)))
    object.__setattr__(snapshot, "_response_bytes", bytes(raw))
    object.__setattr__(snapshot, "_tst_info_der", bytes(tst_info_der))
    object.__setattr__(
        snapshot,
        "_cms_signed_attributes_der_for_signature",
        bytes(signature_input),
    )
    object.__setattr__(snapshot, "_provenance", _SNAPSHOT_PROVENANCE)
    _snapshot_parts(snapshot)
    return snapshot


def compare_fh1_rfc3161_unvalidated_response_to_request_v01(
    *,
    response: FH1RFC3161UnvalidatedResponseSemanticSnapshotV01,
    request: request_v01.FH1RFC3161UnvalidatedTimestampRequestV01,
) -> FH1RFC3161UnvalidatedRequestResponseSemanticComparisonV01:
    """Compare imprint then nonce; no-match-detected is not validity."""

    bindings = _semantic_comparison_payload(response=response, request=request)
    comparison = object.__new__(FH1RFC3161UnvalidatedRequestResponseSemanticComparisonV01)
    object.__setattr__(
        comparison,
        "_bindings",
        MappingProxyType(dict(bindings)),
    )
    object.__setattr__(comparison, "_response", response)
    object.__setattr__(comparison, "_request", request)
    object.__setattr__(comparison, "_provenance", _COMPARISON_PROVENANCE)
    _comparison_bindings(comparison)
    return comparison


__all__ = [
    "FH1ExternalAnchorRFC3161ResponseV01Error",
    "FH1RFC3161UnvalidatedRequestResponseSemanticComparisonV01",
    "FH1RFC3161UnvalidatedResponseSemanticSnapshotV01",
    "MAX_RFC3161_RESPONSE_BER_DEPTH",
    "MAX_RFC3161_RESPONSE_BER_NODES",
    "MAX_RFC3161_SIGNED_ATTRIBUTES",
    "MAX_RFC3161_TST_INFO_DER_BYTES",
    "MESSAGE_IMPRINT_MISMATCH",
    "NONCE_MISMATCH",
    "NO_REQUEST_SEMANTIC_MISMATCH_DETECTED",
    "compare_fh1_rfc3161_unvalidated_response_to_request_v01",
    "parse_fh1_rfc3161_unvalidated_response_semantic_snapshot_v01",
]
