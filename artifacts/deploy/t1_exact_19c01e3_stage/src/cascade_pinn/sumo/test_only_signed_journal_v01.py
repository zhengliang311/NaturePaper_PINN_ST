"""Strict, permanently non-authorizing Ed25519 JSONL journals for tests.

This module is a small shared trust primitive for synthetic/offline adapter
tests.  Its public API, schemas, domains, purposes, statuses, and result types
are deliberately marked ``TEST_ONLY``.  Successful verification never grants
production execution authority or scientific-inference authority.

Verification establishes only that the *supplied prefix* is an internally
gapless, signature-valid hash chain.  The supplied bytes cannot establish
external completeness, absence of an independently supplied fork, or absence
of an earlier hidden attempt.  Optional expected-count/head checks bind caller
inputs to this supplied prefix only and do not strengthen those conclusions.

The key registry has only a static ACTIVE/REVOKED status.  A REVOKED key is
therefore rejected fail closed, but there is no revocation effective time and
this format cannot prove historical revocation semantics.  Historical ACTIVE
keys may be verified after their validity interval: each record's journal time
must be within its signing key interval, while verification time need only be
at or after every journal time.

Ed25519 is supplied exclusively by :mod:`cryptography`; no curve arithmetic
is implemented here.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

TEST_ONLY_RECORD_SCHEMA_VERSION = "TEST-ONLY-SIGNED-JOURNAL-RECORD-v0.1.0"
TEST_ONLY_REGISTRY_SCHEMA_VERSION = "TEST-ONLY-ED25519-REGISTRY-v0.1.0"
TEST_ONLY_RECORD_STATUS = "TEST_ONLY_SIGNED_NON_AUTHORIZING"
TEST_ONLY_REGISTRY_STATUS = "TEST_ONLY_REGISTRY_NON_AUTHORIZING"
TEST_ONLY_KEY_STATUS_ACTIVE = "TEST_ONLY_ACTIVE"
TEST_ONLY_KEY_STATUS_REVOKED = "TEST_ONLY_REVOKED"
TEST_ONLY_DOMAIN_PREFIX = "TEST_ONLY/"
TEST_ONLY_PURPOSE_PREFIX = "TEST_ONLY_"

MAX_TEST_ONLY_JOURNAL_BYTES = 8_388_608
MAX_TEST_ONLY_LINE_BYTES = 262_144
MAX_TEST_ONLY_REGISTRY_BYTES = 1_048_576
MAX_TEST_ONLY_JSON_DEPTH = 32
MAX_TEST_ONLY_JSON_NODES = 25_000
MAX_TEST_ONLY_STRING_UTF8_BYTES = 65_536
MAX_TEST_ONLY_ARRAY_ITEMS = 4_096
MAX_TEST_ONLY_OBJECT_MEMBERS = 1_024
MAX_TEST_ONLY_REGISTRY_ENTRIES = 1_024
MAX_TEST_ONLY_DOMAIN_ASCII_BYTES = 256

_INT64_MIN = -(2**63)
_INT64_MAX = 2**63 - 1
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", flags=re.ASCII)
_PURPOSE = re.compile(r"TEST_ONLY_[A-Z0-9][A-Z0-9_.:-]{0,127}\Z", flags=re.ASCII)
_DOMAIN = re.compile(
    r"TEST_ONLY(?:/[A-Za-z0-9][A-Za-z0-9_.:-]{0,63})+\Z",
    flags=re.ASCII,
)
_FORBIDDEN_PAYLOAD_AUTHORIZATION_KEYS = frozenset(
    {
        "authorizes_production_execution",
        "authorizes_scientific_inference",
        "gate_approval",
        "gate_approved",
        "gate_authorisation",
        "gate_authority",
        "gate_authorization",
        "gate_pass",
        "gate_passed",
        "production_authorisation",
        "production_authority",
        "production_authorization",
        "production_ready",
        "scientific_authorisation",
        "scientific_authority",
        "scientific_authorization",
        "scientific_inference_ready",
    }
)

_SIGNED_RECORD_KEYS = frozenset(
    {
        "authorizes_production_execution",
        "authorizes_scientific_inference",
        "event_time_unix_ns",
        "issuer_key_id",
        "issuer_purpose",
        "issuer_signature_base64",
        "journal_index",
        "journal_time_unix_ns",
        "payload",
        "previous_signed_line_sha256_or_null",
        "schema_version",
        "status",
    }
)
_UNSIGNED_RECORD_KEYS = _SIGNED_RECORD_KEYS - {"issuer_signature_base64"}
_REGISTRY_KEYS = frozenset(
    {
        "authorizes_production_execution",
        "authorizes_scientific_inference",
        "entries",
        "schema_version",
        "status",
    }
)
_REGISTRY_ENTRY_KEYS = frozenset(
    {
        "key_id",
        "not_after_unix_ns",
        "not_before_unix_ns",
        "public_key_base64",
        "purpose",
        "status",
    }
)


class TestOnlySignedJournalV01Error(ValueError):
    """Raised when strict TEST_ONLY journal validation fails closed."""


@dataclass(frozen=True, slots=True)
class TestOnlyVerifiedRecordV01:
    """Immutable verified-record view with permanently false authorities."""

    event_time_unix_ns: int
    issuer_key_id: str
    issuer_purpose: str
    journal_index: int
    journal_time_unix_ns: int
    payload_canonical_json_line: bytes
    signed_line_raw: bytes
    signed_line_sha256: str

    @property
    def authorizes_production_execution(self) -> Literal[False]:
        return False

    @property
    def authorizes_scientific_inference(self) -> Literal[False]:
        return False

    @property
    def status(self) -> Literal["TEST_ONLY_VERIFIED_NON_AUTHORIZING"]:
        return "TEST_ONLY_VERIFIED_NON_AUTHORIZING"


@dataclass(frozen=True, slots=True)
class TestOnlySignedJournalVerificationV01:
    """Result for one supplied prefix; no external completeness is inferred."""

    records: tuple[TestOnlyVerifiedRecordV01, ...]
    journal_raw_sha256: str
    final_signed_line_sha256: str

    @property
    def record_count(self) -> int:
        return len(self.records)

    @property
    def authorizes_production_execution(self) -> Literal[False]:
        return False

    @property
    def authorizes_scientific_inference(self) -> Literal[False]:
        return False

    @property
    def supplied_prefix_chain_valid(self) -> Literal[True]:
        return True

    @property
    def external_completeness_established(self) -> Literal[False]:
        return False

    @property
    def absence_of_external_forks_established(self) -> Literal[False]:
        return False

    @property
    def absence_of_hidden_prior_attempts_established(self) -> Literal[False]:
        return False

    @property
    def status(self) -> Literal["TEST_ONLY_SUPPLIED_PREFIX_CHAIN_VALID_NON_AUTHORIZING"]:
        return "TEST_ONLY_SUPPLIED_PREFIX_CHAIN_VALID_NON_AUTHORIZING"


@dataclass(frozen=True, slots=True)
class TestOnlyStrictIntervalOrderV01:
    """Successful strict interval ordering, with no production/scientific authority."""

    earlier_upper_unix_ns: int
    later_lower_unix_ns: int

    @property
    def strictly_precedes(self) -> Literal[True]:
        return True

    @property
    def authorizes_production_execution(self) -> Literal[False]:
        return False

    @property
    def authorizes_scientific_inference(self) -> Literal[False]:
        return False

    @property
    def status(self) -> Literal["TEST_ONLY_STRICT_INTERVAL_ORDER_VERIFIED"]:
        return "TEST_ONLY_STRICT_INTERVAL_ORDER_VERIFIED"


def _fail(message: str) -> None:
    raise TestOnlySignedJournalV01Error(message)


def _sha256(raw: bytes) -> str:
    if type(raw) is not bytes:
        raise TypeError("SHA-256 input must be exact bytes")
    return hashlib.sha256(raw).hexdigest()


def _int64(value: object, *, name: str) -> int:
    if type(value) is not int or not _INT64_MIN <= value <= _INT64_MAX:
        _fail(f"{name} must be an exact signed int64 (booleans are forbidden)")
    return value


def _json_parse_int(token: str) -> int:
    try:
        value = int(token)
    except ValueError as error:  # pragma: no cover - guarded by the JSON lexer
        raise TestOnlySignedJournalV01Error("invalid JSON integer") from error
    return _int64(value, name="JSON integer")


def _reject_json_float(token: str) -> None:
    _fail(f"JSON floats are forbidden: {token!r}")


def _reject_json_constant(token: str) -> None:
    _fail(f"non-finite JSON constants are forbidden: {token!r}")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            _fail(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _validate_unicode_string(value: str, *, name: str) -> None:
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        _fail(f"{name} contains a lone UTF-16 surrogate")
    if unicodedata.normalize("NFC", value) != value:
        _fail(f"{name} must already be Unicode NFC")
    if len(value.encode("utf-8", errors="strict")) > MAX_TEST_ONLY_STRING_UTF8_BYTES:
        _fail(f"{name} exceeds the UTF-8 string byte limit")


def _validate_json_tree(value: object, *, name: str) -> None:
    nodes = 0

    def visit(child: object, *, path: str, depth: int) -> None:
        nonlocal nodes
        if depth > MAX_TEST_ONLY_JSON_DEPTH:
            _fail(f"{name} exceeds the JSON depth limit at {path}")
        nodes += 1
        if nodes > MAX_TEST_ONLY_JSON_NODES:
            _fail(f"{name} exceeds the JSON node limit")

        if child is None or type(child) is bool:
            return
        if type(child) is int:
            _int64(child, name=path)
            return
        if type(child) is float:
            _fail(f"{path} contains a forbidden JSON float")
        if type(child) is str:
            _validate_unicode_string(child, name=path)
            return
        if type(child) is list:
            if len(child) > MAX_TEST_ONLY_ARRAY_ITEMS:
                _fail(f"{path} exceeds the JSON array item limit")
            for index, item in enumerate(child):
                visit(item, path=f"{path}[{index}]", depth=depth + 1)
            return
        if type(child) is dict:
            if len(child) > MAX_TEST_ONLY_OBJECT_MEMBERS:
                _fail(f"{path} exceeds the JSON object member limit")
            for key, item in child.items():
                if type(key) is not str or not key.isascii():
                    _fail(f"{path} contains a non-ASCII JSON object key")
                _validate_unicode_string(key, name=f"{path} key")
                visit(item, path=f"{path}.{key}", depth=depth + 1)
            return
        _fail(f"{path} contains a non-JSON Python value")

    visit(value, path=name, depth=0)


def _canonical_json_line(value: object, *, name: str) -> bytes:
    _validate_json_tree(value, name=name)
    try:
        text = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        raw = (text + "\n").encode("utf-8", errors="strict")
    except (TypeError, UnicodeEncodeError, ValueError) as error:
        raise TestOnlySignedJournalV01Error(f"{name} cannot be canonicalized") from error
    if len(raw) > MAX_TEST_ONLY_LINE_BYTES:
        _fail(f"{name} exceeds the canonical line byte limit")
    return raw


def _strict_canonical_json_line(raw: bytes, *, name: str, maximum_bytes: int) -> dict[str, Any]:
    if type(raw) is not bytes or not raw or len(raw) > maximum_bytes:
        _fail(f"{name} must be nonempty bounded exact bytes")
    if raw.startswith(b"\xef\xbb\xbf") or b"\r" in raw:
        _fail(f"{name} must be BOM-free UTF-8 without carriage returns")
    if not raw.endswith(b"\n") or raw.count(b"\n") != 1:
        _fail(f"{name} must contain exactly one terminal LF")
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
            parse_float=_reject_json_float,
            parse_int=_json_parse_int,
        )
    except TestOnlySignedJournalV01Error:
        raise
    except (RecursionError, UnicodeDecodeError, ValueError) as error:
        raise TestOnlySignedJournalV01Error(f"{name} is not strict UTF-8 JSON") from error
    if type(value) is not dict:
        _fail(f"{name} must be a JSON object")
    _validate_json_tree(value, name=name)
    if _canonical_json_line(value, name=name) != raw:
        _fail(f"{name} is not compact sorted UTF-8 canonical JSON")
    return value


def _exact_keys(value: object, expected: frozenset[str], *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != expected:
        _fail(f"{name} has missing or additional fields")
    return value


def _false(value: object, *, name: str) -> None:
    if type(value) is not bool or value is not False:
        _fail(f"{name} must be the exact boolean false")


def _status(value: object, allowed: frozenset[str], *, name: str) -> str:
    if type(value) is not str:
        _fail(f"{name} must be a string")
    if value not in allowed:
        _fail(f"{name} is invalid")
    return value


def _purpose(value: object, *, name: str) -> str:
    if type(value) is not str or _PURPOSE.fullmatch(value) is None:
        _fail(f"{name} must be an ASCII {TEST_ONLY_PURPOSE_PREFIX!r} purpose")
    return value


def _domain(value: object, *, name: str) -> str:
    if type(value) is not str:
        _fail(f"{name} must be a string")
    _validate_unicode_string(value, name=name)
    if (
        not value.isascii()
        or len(value.encode("ascii")) > MAX_TEST_ONLY_DOMAIN_ASCII_BYTES
        or _DOMAIN.fullmatch(value) is None
    ):
        _fail(
            f"{name} must be a bounded ASCII {TEST_ONLY_DOMAIN_PREFIX!r} domain "
            "with nonempty segments"
        )
    return value


def _sha256_value(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        _fail(f"{name} must be a lowercase SHA-256 hex digest")
    return value


def _strict_standard_base64(value: object, *, name: str, decoded_length: int) -> bytes:
    if type(value) is not str or not value.isascii() or len(value) % 4 != 0:
        _fail(f"{name} must be padded standard ASCII Base64")
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as error:
        raise TestOnlySignedJournalV01Error(
            f"{name} must be padded standard Base64"
        ) from error
    if len(raw) != decoded_length or base64.b64encode(raw).decode("ascii") != value:
        _fail(f"{name} has a noncanonical encoding or incorrect decoded length")
    return raw


def derive_test_only_ed25519_key_id_v01(public_key_raw: bytes) -> str:
    """Derive the TEST_ONLY key identifier as SHA-256 of a raw 32-byte public key."""

    if type(public_key_raw) is not bytes or len(public_key_raw) != 32:
        _fail("TEST_ONLY Ed25519 public key must be exactly 32 raw bytes")
    return _sha256(public_key_raw)


def build_test_only_registry_entry_v01(
    *,
    public_key_raw: bytes,
    purpose: str,
    not_before_unix_ns: int,
    not_after_unix_ns: int,
    status: str = TEST_ONLY_KEY_STATUS_ACTIVE,
) -> dict[str, Any]:
    """Build one exact TEST_ONLY key entry; it carries no authorization fields."""

    key_id = derive_test_only_ed25519_key_id_v01(public_key_raw)
    purpose = _purpose(purpose, name="registry entry purpose")
    lower = _int64(not_before_unix_ns, name="not_before_unix_ns")
    upper = _int64(not_after_unix_ns, name="not_after_unix_ns")
    if lower >= upper:
        _fail("TEST_ONLY registry validity requires not_before_unix_ns < not_after_unix_ns")
    status = _status(
        status,
        frozenset({TEST_ONLY_KEY_STATUS_ACTIVE, TEST_ONLY_KEY_STATUS_REVOKED}),
        name="TEST_ONLY registry key status",
    )
    return {
        "key_id": key_id,
        "not_after_unix_ns": upper,
        "not_before_unix_ns": lower,
        "public_key_base64": base64.b64encode(public_key_raw).decode("ascii"),
        "purpose": purpose,
        "status": status,
    }


def build_test_only_key_registry_v01(*, entries: list[Mapping[str, Any]]) -> bytes:
    """Serialize an exact canonical TEST_ONLY registry with one terminal LF."""

    if type(entries) is not list or not entries or len(entries) > MAX_TEST_ONLY_REGISTRY_ENTRIES:
        _fail("TEST_ONLY registry requires a nonempty bounded exact list")
    copied_entries: list[dict[str, Any]] = []
    for index, entry in enumerate(entries):
        if type(entry) is not dict:
            _fail(f"registry entry {index} must be an exact dict")
        copied_entries.append(dict(entry))
    registry = {
        "authorizes_production_execution": False,
        "authorizes_scientific_inference": False,
        "entries": copied_entries,
        "schema_version": TEST_ONLY_REGISTRY_SCHEMA_VERSION,
        "status": TEST_ONLY_REGISTRY_STATUS,
    }
    raw = _canonical_json_line(registry, name="TEST_ONLY registry")
    if len(raw) > MAX_TEST_ONLY_REGISTRY_BYTES:
        _fail("TEST_ONLY registry exceeds its total byte limit")
    _load_test_only_registry_v01(raw)
    return raw


def _load_test_only_registry_v01(raw: bytes) -> dict[str, dict[str, Any]]:
    registry = _strict_canonical_json_line(
        raw,
        name="TEST_ONLY registry",
        maximum_bytes=MAX_TEST_ONLY_REGISTRY_BYTES,
    )
    _exact_keys(registry, _REGISTRY_KEYS, name="TEST_ONLY registry")
    if registry["schema_version"] != TEST_ONLY_REGISTRY_SCHEMA_VERSION:
        _fail("TEST_ONLY registry schema version is invalid")
    _status(
        registry["status"],
        frozenset({TEST_ONLY_REGISTRY_STATUS}),
        name="TEST_ONLY registry status",
    )
    _false(
        registry["authorizes_production_execution"],
        name="registry authorizes_production_execution",
    )
    _false(
        registry["authorizes_scientific_inference"],
        name="registry authorizes_scientific_inference",
    )
    entries = registry["entries"]
    if type(entries) is not list or not entries or len(entries) > MAX_TEST_ONLY_REGISTRY_ENTRIES:
        _fail("TEST_ONLY registry entries must be a nonempty bounded list")

    by_key: dict[str, dict[str, Any]] = {}
    ordered_key_ids: list[str] = []
    for index, entry in enumerate(entries):
        entry = _exact_keys(entry, _REGISTRY_ENTRY_KEYS, name=f"registry entry {index}")
        raw_public_key = _strict_standard_base64(
            entry["public_key_base64"],
            name=f"registry entry {index} public key",
            decoded_length=32,
        )
        key_id = _sha256_value(entry["key_id"], name=f"registry entry {index} key_id")
        if derive_test_only_ed25519_key_id_v01(raw_public_key) != key_id:
            _fail(f"registry entry {index} key_id does not bind its raw public key")
        _purpose(entry["purpose"], name=f"registry entry {index} purpose")
        lower = _int64(entry["not_before_unix_ns"], name=f"registry entry {index} lower")
        upper = _int64(entry["not_after_unix_ns"], name=f"registry entry {index} upper")
        if lower >= upper:
            _fail(f"registry entry {index} has an empty or reversed validity interval")
        _status(
            entry["status"],
            frozenset({TEST_ONLY_KEY_STATUS_ACTIVE, TEST_ONLY_KEY_STATUS_REVOKED}),
            name=f"registry entry {index} status",
        )
        if key_id in by_key:
            _fail("TEST_ONLY registry contains a duplicate key_id")
        by_key[key_id] = entry
        ordered_key_ids.append(key_id)
    if ordered_key_ids != sorted(ordered_key_ids):
        _fail("TEST_ONLY registry entries must be strictly sorted by key_id")
    return by_key


def make_test_only_unsigned_record_v01(
    *,
    event_time_unix_ns: int,
    issuer_key_id: str,
    issuer_purpose: str,
    journal_index: int,
    journal_time_unix_ns: int,
    payload: dict[str, Any],
    previous_signed_line_sha256_or_null: str | None,
) -> dict[str, Any]:
    """Build one exact unsigned TEST_ONLY record ready for Ed25519 signing."""

    record = {
        "authorizes_production_execution": False,
        "authorizes_scientific_inference": False,
        "event_time_unix_ns": event_time_unix_ns,
        "issuer_key_id": issuer_key_id,
        "issuer_purpose": issuer_purpose,
        "journal_index": journal_index,
        "journal_time_unix_ns": journal_time_unix_ns,
        "payload": payload,
        "previous_signed_line_sha256_or_null": previous_signed_line_sha256_or_null,
        "schema_version": TEST_ONLY_RECORD_SCHEMA_VERSION,
        "status": TEST_ONLY_RECORD_STATUS,
    }
    _validate_test_only_record_v01(record, signed=False)
    return record


def _payload_forbidden_authorization_key(value: object) -> str | None:
    if type(value) is dict:
        for key, child in value.items():
            normalized_key = key.lower()
            if (
                normalized_key in _FORBIDDEN_PAYLOAD_AUTHORIZATION_KEYS
                or normalized_key.startswith("authorizes_")
                or normalized_key.endswith(
                    ("_authorized", "_authorised", "_admission")
                )
            ):
                return key
            found = _payload_forbidden_authorization_key(child)
            if found is not None:
                return found
    elif type(value) is list:
        for child in value:
            found = _payload_forbidden_authorization_key(child)
            if found is not None:
                return found
    return None


def _validate_test_only_record_v01(
    record: object,
    *,
    signed: bool,
) -> dict[str, Any]:
    expected = _SIGNED_RECORD_KEYS if signed else _UNSIGNED_RECORD_KEYS
    record = _exact_keys(record, expected, name="TEST_ONLY signed record")
    _validate_json_tree(record, name="TEST_ONLY signed record")
    if record["schema_version"] != TEST_ONLY_RECORD_SCHEMA_VERSION:
        _fail("TEST_ONLY record schema version is invalid")
    _status(
        record["status"],
        frozenset({TEST_ONLY_RECORD_STATUS}),
        name="TEST_ONLY record status",
    )
    _false(
        record["authorizes_production_execution"],
        name="record authorizes_production_execution",
    )
    _false(
        record["authorizes_scientific_inference"],
        name="record authorizes_scientific_inference",
    )
    index = _int64(record["journal_index"], name="journal_index")
    if index < 0:
        _fail("journal_index must be nonnegative")
    _int64(record["journal_time_unix_ns"], name="journal_time_unix_ns")
    _int64(record["event_time_unix_ns"], name="event_time_unix_ns")
    _sha256_value(record["issuer_key_id"], name="issuer_key_id")
    _purpose(record["issuer_purpose"], name="issuer_purpose")
    previous = record["previous_signed_line_sha256_or_null"]
    if index == 0:
        if previous is not None:
            _fail("the first record previous hash must be null")
    elif previous is None:
        _fail("non-genesis records require a previous full signed-line SHA-256")
    else:
        _sha256_value(previous, name="previous_signed_line_sha256_or_null")
    if type(record["payload"]) is not dict:
        _fail("TEST_ONLY record payload must be an exact JSON object")
    forbidden = _payload_forbidden_authorization_key(record["payload"])
    if forbidden is not None:
        _fail(f"caller authorization key is forbidden in TEST_ONLY payload: {forbidden}")
    if signed:
        _strict_standard_base64(
            record["issuer_signature_base64"],
            name="issuer_signature_base64",
            decoded_length=64,
        )
    return record


def _signing_preimage(domain: str, unsigned_record: dict[str, Any]) -> bytes:
    domain = _domain(domain, name="TEST_ONLY signature domain")
    unsigned_line = _canonical_json_line(unsigned_record, name="TEST_ONLY unsigned record")
    return domain.encode("utf-8", errors="strict") + b"\x00" + unsigned_line


def sign_test_only_record_v01(
    *,
    unsigned_record: dict[str, Any],
    ed25519_seed_raw: bytes,
    domain: str,
) -> bytes:
    """Sign one exact TEST_ONLY record and return its canonical full line."""

    if type(unsigned_record) is not dict:
        _fail("unsigned TEST_ONLY record must be an exact dict")
    unsigned_record = dict(unsigned_record)
    _validate_test_only_record_v01(unsigned_record, signed=False)
    if type(ed25519_seed_raw) is not bytes or len(ed25519_seed_raw) != 32:
        _fail("TEST_ONLY Ed25519 private key must be exactly 32 raw seed bytes")
    signing_key = Ed25519PrivateKey.from_private_bytes(ed25519_seed_raw)
    public_key_raw = signing_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    expected_key_id = derive_test_only_ed25519_key_id_v01(public_key_raw)
    if unsigned_record["issuer_key_id"] != expected_key_id:
        _fail("issuer_key_id does not match the TEST_ONLY private key")
    signature = signing_key.sign(_signing_preimage(domain, unsigned_record))
    signed_record = dict(unsigned_record)
    signed_record["issuer_signature_base64"] = base64.b64encode(signature).decode("ascii")
    _validate_test_only_record_v01(signed_record, signed=True)
    return _canonical_json_line(signed_record, name="TEST_ONLY signed record")


def _payload_line(payload: dict[str, Any]) -> bytes:
    return _canonical_json_line(payload, name="verified TEST_ONLY payload")


def verify_test_only_signed_journal_v01(
    *,
    journal_raw: bytes,
    registry_raw: bytes,
    expected_domain: str,
    expected_purpose: str,
    verification_time_unix_ns: int,
    expected_record_count: int | None = None,
    expected_final_signed_line_sha256: str | None = None,
) -> TestOnlySignedJournalVerificationV01:
    """Verify one supplied TEST_ONLY prefix, failing closed and non-authorizing.

    Matching optional expected count/head values binds those caller-supplied
    values to these bytes.  It does not prove that the caller supplied the
    complete external journal, nor that no independent fork or prior attempt
    exists.
    """

    expected_domain = _domain(expected_domain, name="expected TEST_ONLY domain")
    expected_purpose = _purpose(expected_purpose, name="expected TEST_ONLY purpose")
    verification_time = _int64(
        verification_time_unix_ns,
        name="verification_time_unix_ns",
    )
    if expected_record_count is not None:
        expected_record_count = _int64(
            expected_record_count,
            name="expected_record_count",
        )
        if expected_record_count <= 0:
            _fail("expected_record_count must be strictly positive")
    if expected_final_signed_line_sha256 is not None:
        expected_final_signed_line_sha256 = _sha256_value(
            expected_final_signed_line_sha256,
            name="expected_final_signed_line_sha256",
        )
    registry = _load_test_only_registry_v01(registry_raw)
    if type(journal_raw) is not bytes or not journal_raw:
        _fail("TEST_ONLY journal must be nonempty exact bytes")
    if len(journal_raw) > MAX_TEST_ONLY_JOURNAL_BYTES:
        _fail("TEST_ONLY journal exceeds its total byte limit")
    if journal_raw.startswith(b"\xef\xbb\xbf") or b"\r" in journal_raw:
        _fail("TEST_ONLY journal must be BOM-free UTF-8 JSONL without carriage returns")
    if not journal_raw.endswith(b"\n") or journal_raw.endswith(b"\n\n"):
        _fail("TEST_ONLY journal requires exactly one final LF and no blank final line")
    bodies = journal_raw[:-1].split(b"\n")
    if not bodies or any(not body for body in bodies):
        _fail("TEST_ONLY journal contains an empty JSONL record")
    if expected_record_count is not None and len(bodies) != expected_record_count:
        _fail("supplied TEST_ONLY prefix does not match expected_record_count")

    verified: list[TestOnlyVerifiedRecordV01] = []
    previous_line: bytes | None = None
    previous_journal_time: int | None = None
    for expected_index, body in enumerate(bodies):
        line = body + b"\n"
        record = _strict_canonical_json_line(
            line,
            name=f"TEST_ONLY journal line {expected_index}",
            maximum_bytes=MAX_TEST_ONLY_LINE_BYTES,
        )
        record = _validate_test_only_record_v01(record, signed=True)
        if record["journal_index"] != expected_index:
            _fail(f"TEST_ONLY journal index is not gapless at line {expected_index}")
        expected_previous = None if previous_line is None else _sha256(previous_line)
        if record["previous_signed_line_sha256_or_null"] != expected_previous:
            _fail(
                "TEST_ONLY journal previous full signed-line hash mismatch "
                f"at line {expected_index}"
            )
        journal_time = record["journal_time_unix_ns"]
        event_time = record["event_time_unix_ns"]
        if previous_journal_time is not None and journal_time < previous_journal_time:
            _fail("TEST_ONLY journal_time_unix_ns values must be nondecreasing")
        if event_time > journal_time:
            _fail("TEST_ONLY event_time_unix_ns must not exceed journal_time_unix_ns")
        if journal_time > verification_time:
            _fail("TEST_ONLY verification time must be at or after every journal time")
        if record["issuer_purpose"] != expected_purpose:
            _fail("TEST_ONLY record purpose does not match the expected purpose")
        key_id = record["issuer_key_id"]
        entry = registry.get(key_id)
        if entry is None:
            _fail("TEST_ONLY record issuer key is absent from the exact registry")
        if entry["purpose"] != expected_purpose:
            _fail("TEST_ONLY registry purpose does not match the expected purpose")
        if entry["status"] != TEST_ONLY_KEY_STATUS_ACTIVE:
            _fail("TEST_ONLY registry key is not active")
        lower = entry["not_before_unix_ns"]
        upper = entry["not_after_unix_ns"]
        if not lower <= journal_time < upper:
            _fail("TEST_ONLY signing journal time is outside the key validity interval")

        signature = _strict_standard_base64(
            record["issuer_signature_base64"],
            name="issuer_signature_base64",
            decoded_length=64,
        )
        public_key_raw = _strict_standard_base64(
            entry["public_key_base64"],
            name="registry public key",
            decoded_length=32,
        )
        unsigned_record = dict(record)
        del unsigned_record["issuer_signature_base64"]
        try:
            Ed25519PublicKey.from_public_bytes(public_key_raw).verify(
                signature,
                _signing_preimage(expected_domain, unsigned_record),
            )
        except (InvalidSignature, ValueError) as error:
            raise TestOnlySignedJournalV01Error(
                f"TEST_ONLY Ed25519 signature verification failed at line {expected_index}"
            ) from error

        signed_line_sha256 = _sha256(line)
        verified.append(
            TestOnlyVerifiedRecordV01(
                event_time_unix_ns=event_time,
                issuer_key_id=key_id,
                issuer_purpose=record["issuer_purpose"],
                journal_index=record["journal_index"],
                journal_time_unix_ns=journal_time,
                payload_canonical_json_line=_payload_line(record["payload"]),
                signed_line_raw=line,
                signed_line_sha256=signed_line_sha256,
            )
        )
        previous_line = line
        previous_journal_time = journal_time

    if (
        expected_final_signed_line_sha256 is not None
        and verified[-1].signed_line_sha256 != expected_final_signed_line_sha256
    ):
        _fail("supplied TEST_ONLY prefix does not match expected final signed-line head")

    return TestOnlySignedJournalVerificationV01(
        records=tuple(verified),
        journal_raw_sha256=_sha256(journal_raw),
        final_signed_line_sha256=verified[-1].signed_line_sha256,
    )


def assert_test_only_strict_interval_order_v01(
    *,
    earlier_upper_unix_ns: int,
    later_lower_unix_ns: int,
) -> TestOnlyStrictIntervalOrderV01:
    """Accept only a strictly separated interval pair (``upper < lower``)."""

    earlier = _int64(earlier_upper_unix_ns, name="earlier_upper_unix_ns")
    later = _int64(later_lower_unix_ns, name="later_lower_unix_ns")
    if not earlier < later:
        _fail("TEST_ONLY interval order requires earlier_upper_unix_ns < later_lower_unix_ns")
    return TestOnlyStrictIntervalOrderV01(
        earlier_upper_unix_ns=earlier,
        later_lower_unix_ns=later,
    )


__all__ = [
    "MAX_TEST_ONLY_ARRAY_ITEMS",
    "MAX_TEST_ONLY_DOMAIN_ASCII_BYTES",
    "MAX_TEST_ONLY_JOURNAL_BYTES",
    "MAX_TEST_ONLY_JSON_DEPTH",
    "MAX_TEST_ONLY_JSON_NODES",
    "MAX_TEST_ONLY_LINE_BYTES",
    "MAX_TEST_ONLY_OBJECT_MEMBERS",
    "MAX_TEST_ONLY_REGISTRY_BYTES",
    "MAX_TEST_ONLY_REGISTRY_ENTRIES",
    "MAX_TEST_ONLY_STRING_UTF8_BYTES",
    "TEST_ONLY_DOMAIN_PREFIX",
    "TEST_ONLY_KEY_STATUS_ACTIVE",
    "TEST_ONLY_KEY_STATUS_REVOKED",
    "TEST_ONLY_PURPOSE_PREFIX",
    "TEST_ONLY_RECORD_SCHEMA_VERSION",
    "TEST_ONLY_RECORD_STATUS",
    "TEST_ONLY_REGISTRY_SCHEMA_VERSION",
    "TEST_ONLY_REGISTRY_STATUS",
    "TestOnlySignedJournalV01Error",
    "TestOnlySignedJournalVerificationV01",
    "TestOnlyStrictIntervalOrderV01",
    "TestOnlyVerifiedRecordV01",
    "assert_test_only_strict_interval_order_v01",
    "build_test_only_key_registry_v01",
    "build_test_only_registry_entry_v01",
    "derive_test_only_ed25519_key_id_v01",
    "make_test_only_unsigned_record_v01",
    "sign_test_only_record_v01",
    "verify_test_only_signed_journal_v01",
]
