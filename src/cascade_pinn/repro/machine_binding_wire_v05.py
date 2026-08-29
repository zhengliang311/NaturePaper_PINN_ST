"""Strict, non-authorizing machine-binding v0.5 parser bootstrap.

This phase intentionally implements only an exact-byte canonical-JSON wire
boundary and the closed parser-bootstrap policy record that describes it.  It does not read
paths or file descriptors, resolve production artifact kinds, accept trust
material from an evidence bundle, verify production signatures, or derive
machine binding.  Those omissions are fail-closed states, not optional modes.

The public parse APIs accept ``bytes`` only.  Length checking and SHA-256 are
completed before UTF-8 decoding, JSON parsing, or tree traversal.  The returned
diagnostics are immutable and every authority field is fixed false.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import unicodedata
from dataclasses import dataclass, field
from typing import Any

PARSER_BOOTSTRAP_RECORD_SCHEMA_VERSION = "CASCADE-PINN-MACHINE-BINDING-WIRE-PARSER-BOOTSTRAP-v0.5.0"
PARSER_BOOTSTRAP_STATUS = "PARSER_BOOTSTRAP_ONLY_NON_AUTHORIZING"
PARSER_BOOTSTRAP_RECORD_RELATIVE_PATH = (
    "configs/environments/schemas/machine_binding_v05/parser_bootstrap_record_v0.5.json"
)

# This pin is updated only together with the canonical checked-in bootstrap
# record.  It is not accepted from a parser caller or an evidence bundle.
PARSER_BOOTSTRAP_RECORD_RAW_SHA256 = (
    "181efea8e9b2baad85aaa0ef5fa8890e7a2a4b4525685d3dd7db171505cc337f"
)

MAX_ARTIFACT_BYTES = 1_048_576
MAX_CANONICAL_JSON_DEPTH = 32
MAX_CANONICAL_JSON_AGGREGATE_NODES = 100_000
MAX_CANONICAL_JSON_OBJECT_MEMBERS = 1_024
MAX_CANONICAL_JSON_ARRAY_ITEMS = 4_096
MAX_CANONICAL_JSON_STRING_UTF8_BYTES = 65_536
MAX_CANONICAL_JSON_INTEGER_ABSOLUTE_VALUE = 9_223_372_036_854_775_807

_AUTHORIZATION = {
    "authorizes_pinn_training": False,
    "authorizes_remote_dispatch": False,
    "authorizes_scientific_inference": False,
    "authorizes_sumo_execution": False,
    "authorizes_traci_connection": False,
    "formal_machine_binding_admission": False,
    "formal_scientific_run_admission": False,
}

_EXPECTED_PARSER_BOOTSTRAP_RECORD: dict[str, object] = {
    "authorization": _AUTHORIZATION,
    "canonical_json_policy": {
        "bom_allowed": False,
        "canonical_reencode_must_equal_input_bytes": True,
        "carriage_return_allowed": False,
        "duplicate_object_keys_allowed": False,
        "exactly_one_terminal_lf_required": True,
        "floats_allowed": False,
        "json_separators": [",", ":"],
        "nonfinite_numbers_allowed": False,
        "unicode_normalization": "NFC",
        "unknown_fields_allowed": False,
    },
    "file_ingestion_capability": {
        "accepted_source_type": "EXACT_BYTES_ONLY",
        "o_nofollow_regular_file_and_pre_post_fstat_implemented": False,
        "status": "NOT_IMPLEMENTED_FAIL_CLOSED",
        "windows_file_ingestion_action": "FAIL_CLOSED",
    },
    "production_artifact_kind_schema_coverage": 0,
    "resource_limits": {
        "maximum_artifact_bytes": MAX_ARTIFACT_BYTES,
        "maximum_canonical_json_aggregate_nodes": MAX_CANONICAL_JSON_AGGREGATE_NODES,
        "maximum_canonical_json_array_items": MAX_CANONICAL_JSON_ARRAY_ITEMS,
        "maximum_canonical_json_depth": MAX_CANONICAL_JSON_DEPTH,
        "maximum_canonical_json_integer_absolute_value": (
            MAX_CANONICAL_JSON_INTEGER_ABSOLUTE_VALUE
        ),
        "maximum_canonical_json_object_members": MAX_CANONICAL_JSON_OBJECT_MEMBERS,
        "maximum_canonical_json_string_utf8_bytes": (MAX_CANONICAL_JSON_STRING_UTF8_BYTES),
    },
    "schema_version": PARSER_BOOTSTRAP_RECORD_SCHEMA_VERSION,
    "status": PARSER_BOOTSTRAP_STATUS,
    "trust_bootstrap_capability": {
        "caller_digest_key_or_status_argument_accepted": False,
        "evidence_bundle_supplied_trust_root_accepted": False,
        "preinstalled_trust_root_required_for_future_production_verification": True,
        "production_signature_verification_implemented": False,
        "status": "NOT_IMPLEMENTED_FAIL_CLOSED",
    },
}


class MachineBindingWireV05Error(ValueError):
    """Fail-closed wire error with a stable diagnostic reason code."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


@dataclass(frozen=True, slots=True)
class NonAuthorizingWireDiagnostic:
    """Immutable byte identity and fixed non-authorizing parser status."""

    byte_count: int
    raw_sha256: str
    verification_status: str = field(
        init=False,
        default="CANONICAL_JSON_PARSED_NON_AUTHORIZING",
    )
    source_type: str = field(init=False, default="EXACT_BYTES")
    production_artifact_kind_schema_coverage: int = field(init=False, default=0)
    formal_machine_binding_admission: bool = field(init=False, default=False)
    formal_scientific_run_admission: bool = field(init=False, default=False)
    authorizes_sumo_execution: bool = field(init=False, default=False)
    authorizes_traci_connection: bool = field(init=False, default=False)
    authorizes_pinn_training: bool = field(init=False, default=False)
    authorizes_remote_dispatch: bool = field(init=False, default=False)
    authorizes_scientific_inference: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        if type(self.byte_count) is not int or not 1 <= self.byte_count <= MAX_ARTIFACT_BYTES:
            raise MachineBindingWireV05Error(
                "INVALID_DIAGNOSTIC_BYTE_COUNT",
                "diagnostic byte count is outside the fixed parser cap",
            )
        if (
            type(self.raw_sha256) is not str
            or len(self.raw_sha256) != 64
            or any(character not in "0123456789abcdef" for character in self.raw_sha256)
        ):
            raise MachineBindingWireV05Error(
                "INVALID_DIAGNOSTIC_SHA256",
                "diagnostic SHA-256 must be 64 lowercase hexadecimal characters",
            )
        if type(self.verification_status) is not str or self.verification_status not in {
            "CANONICAL_JSON_PARSED_NON_AUTHORIZING",
            "PARSER_BOOTSTRAP_RECORD_VERIFIED_NON_AUTHORIZING",
        }:
            raise MachineBindingWireV05Error(
                "INVALID_DIAGNOSTIC_STATUS",
                "diagnostic status is outside the two fixed Phase-1 statuses",
            )


@dataclass(frozen=True, slots=True)
class _ParserBootstrapRecordWireDiagnostic(NonAuthorizingWireDiagnostic):
    """Private fixed-status diagnostic; no status argument exists in its constructor."""

    verification_status: str = field(
        init=False,
        default="PARSER_BOOTSTRAP_RECORD_VERIFIED_NON_AUTHORIZING",
    )


@dataclass(frozen=True, slots=True)
class ParsedCanonicalJSONObject:
    """Immutable canonical bytes plus their non-authorizing diagnostic."""

    _canonical_raw: bytes = field(repr=False)
    diagnostic: NonAuthorizingWireDiagnostic

    def __post_init__(self) -> None:
        if type(self._canonical_raw) is not bytes:
            raise MachineBindingWireV05Error(
                "INVALID_RETAINED_CANONICAL_BYTES",
                "retained canonical representation must be exact immutable bytes",
            )
        if len(self._canonical_raw) != self.diagnostic.byte_count:
            raise MachineBindingWireV05Error(
                "RETAINED_BYTE_COUNT_MISMATCH",
                "retained canonical bytes differ from the diagnostic byte count",
            )
        if hashlib.sha256(self._canonical_raw).hexdigest() != self.diagnostic.raw_sha256:
            raise MachineBindingWireV05Error(
                "RETAINED_RAW_SHA256_MISMATCH",
                "retained canonical bytes differ from the diagnostic SHA-256",
            )

    @property
    def exact_object(self) -> dict[str, Any]:
        """Strictly reparse an isolated object from immutable retained bytes."""

        exact_raw, raw_sha256 = _ingest_and_hash_before_parse(self._canonical_raw)
        if raw_sha256 != self.diagnostic.raw_sha256:
            raise MachineBindingWireV05Error(
                "RETAINED_RAW_SHA256_MISMATCH",
                "retained canonical bytes differ from the diagnostic SHA-256",
            )
        return copy.deepcopy(_parse_after_hash(exact_raw))

    @property
    def byte_count(self) -> int:
        return self.diagnostic.byte_count

    @property
    def raw_sha256(self) -> str:
        return self.diagnostic.raw_sha256


@dataclass(frozen=True, slots=True)
class FileIngestionCapability:
    """Explicit Phase-1 file-ingestion capability state.

    No file API is exposed in this module.  Merely detecting ``O_NOFOLLOW`` on
    a platform would not establish a secure open, regular-file check, access
    mode check, or stable pre/post ``fstat`` read.  All such claims therefore
    remain false on every platform, with a Windows-specific fail-closed reason.
    """

    platform_name: str
    platform_exposes_o_nofollow: bool
    status: str = field(init=False, default="NOT_IMPLEMENTED_FAIL_CLOSED")
    accepts_paths: bool = field(init=False, default=False)
    accepts_file_descriptors: bool = field(init=False, default=False)
    readonly_access_mode_verified: bool = field(init=False, default=False)
    nofollow_open_verified: bool = field(init=False, default=False)
    regular_file_verified: bool = field(init=False, default=False)
    pre_post_fstat_stability_verified: bool = field(init=False, default=False)
    formal_machine_binding_admission: bool = field(init=False, default=False)
    formal_scientific_run_admission: bool = field(init=False, default=False)
    authorizes_sumo_execution: bool = field(init=False, default=False)
    authorizes_traci_connection: bool = field(init=False, default=False)
    authorizes_pinn_training: bool = field(init=False, default=False)
    authorizes_remote_dispatch: bool = field(init=False, default=False)
    authorizes_scientific_inference: bool = field(init=False, default=False)

    @property
    def reason_code(self) -> str:
        if self.platform_name == "nt":
            return "WINDOWS_SECURE_FILE_INGESTION_UNAVAILABLE_FAIL_CLOSED"
        return "FILE_INGESTION_NOT_IMPLEMENTED_PHASE1_FAIL_CLOSED"


def file_ingestion_capability() -> FileIngestionCapability:
    """Return the explicit fail-closed status; this function never opens a file."""

    return FileIngestionCapability(
        platform_name=os.name,
        platform_exposes_o_nofollow=hasattr(os, "O_NOFOLLOW"),
    )


def canonical_json_bytes(value: object) -> bytes:
    """Encode the exact built-in, no-float JSON subset used by this parser.

    This helper is for deterministic diagnostics and test-fixture construction;
    verifier inputs are still accepted only as exact bytes.
    """

    try:
        _validate_tree(value)
        return (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8", errors="strict")
            + b"\n"
        )
    except MachineBindingWireV05Error:
        raise
    except (RecursionError, TypeError, UnicodeError, ValueError) as error:
        raise MachineBindingWireV05Error(
            "CANONICAL_ENCODING_FAILED",
            "value is outside the canonical no-float UTF-8 JSON subset",
        ) from error


def _sha256_raw(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _ingest_and_hash_before_parse(raw: bytes) -> tuple[bytes, str]:
    if type(raw) is not bytes:
        raise MachineBindingWireV05Error(
            "EXACT_BYTES_REQUIRED",
            "wire input must be exact bytes, not a path, descriptor, mapping, or buffer view",
        )
    if not raw:
        raise MachineBindingWireV05Error("EMPTY_ARTIFACT", "wire input is empty")
    if len(raw) > MAX_ARTIFACT_BYTES:
        raise MachineBindingWireV05Error(
            "ARTIFACT_BYTE_LIMIT_EXCEEDED",
            "wire input exceeds the fixed parser byte cap",
        )
    try:
        digest = _sha256_raw(raw)
    except Exception as error:
        raise MachineBindingWireV05Error(
            "RAW_SHA256_FAILED",
            "SHA-256 computation failed before parsing",
        ) from error
    return raw, digest


def _preflight_depth(text: str) -> None:
    depth = 0
    inside_string = False
    escaped = False
    for character in text:
        if inside_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                inside_string = False
            continue
        if character == '"':
            inside_string = True
        elif character in "{[":
            depth += 1
            if depth > MAX_CANONICAL_JSON_DEPTH:
                raise MachineBindingWireV05Error(
                    "JSON_DEPTH_LIMIT_EXCEEDED",
                    "JSON nesting exceeds the fixed pre-parse depth cap",
                )
        elif character in "}]":
            depth -= 1


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MachineBindingWireV05Error(
                "DUPLICATE_JSON_KEY",
                f"duplicate JSON object key: {key!r}",
            )
        result[key] = value
    return result


def _reject_float(token: str) -> None:
    raise MachineBindingWireV05Error(
        "JSON_FLOAT_FORBIDDEN",
        f"JSON floating-point token is forbidden: {token}",
    )


def _reject_nonfinite(token: str) -> None:
    raise MachineBindingWireV05Error(
        "JSON_NONFINITE_FORBIDDEN",
        f"non-finite JSON token is forbidden: {token}",
    )


def _bounded_integer(token: str) -> int:
    try:
        value = int(token, 10)
    except ValueError as error:
        raise MachineBindingWireV05Error(
            "INVALID_JSON_INTEGER",
            "JSON integer token is invalid",
        ) from error
    if abs(value) > MAX_CANONICAL_JSON_INTEGER_ABSOLUTE_VALUE:
        raise MachineBindingWireV05Error(
            "JSON_INTEGER_LIMIT_EXCEEDED",
            "JSON integer exceeds the fixed signed-64-bit magnitude cap",
        )
    return value


def _utf8_size(value: str, *, label: str) -> int:
    try:
        size = len(value.encode("utf-8", errors="strict"))
    except UnicodeError as error:
        raise MachineBindingWireV05Error(
            "INVALID_UNICODE_SCALAR",
            f"{label} contains an invalid Unicode scalar",
        ) from error
    if size > MAX_CANONICAL_JSON_STRING_UTF8_BYTES:
        raise MachineBindingWireV05Error(
            "JSON_STRING_LIMIT_EXCEEDED",
            f"{label} exceeds the fixed UTF-8 byte cap",
        )
    return size


def _validate_tree(value: object) -> None:
    aggregate_nodes = 0
    stack: list[tuple[object, int]] = [(value, 1)]
    while stack:
        current, depth = stack.pop()
        if depth > MAX_CANONICAL_JSON_DEPTH:
            raise MachineBindingWireV05Error(
                "JSON_DEPTH_LIMIT_EXCEEDED",
                "parsed JSON tree exceeds the fixed depth cap",
            )
        aggregate_nodes += 1
        if aggregate_nodes > MAX_CANONICAL_JSON_AGGREGATE_NODES:
            raise MachineBindingWireV05Error(
                "JSON_NODE_LIMIT_EXCEEDED",
                "parsed JSON tree exceeds the fixed aggregate-node cap",
            )

        if type(current) is dict:
            if len(current) > MAX_CANONICAL_JSON_OBJECT_MEMBERS:
                raise MachineBindingWireV05Error(
                    "JSON_OBJECT_MEMBER_LIMIT_EXCEEDED",
                    "JSON object exceeds the fixed member cap",
                )
            for key, child in current.items():
                if type(key) is not str:
                    raise MachineBindingWireV05Error(
                        "NON_STRING_JSON_KEY",
                        "JSON object key is not an exact string",
                    )
                aggregate_nodes += 1
                if aggregate_nodes > MAX_CANONICAL_JSON_AGGREGATE_NODES:
                    raise MachineBindingWireV05Error(
                        "JSON_NODE_LIMIT_EXCEEDED",
                        "parsed JSON tree exceeds the fixed aggregate-node cap",
                    )
                _utf8_size(key, label="JSON object key")
                if unicodedata.normalize("NFC", key) != key or "\ufeff" in key:
                    raise MachineBindingWireV05Error(
                        "JSON_UNICODE_NOT_NFC",
                        "JSON object key is not BOM-free NFC Unicode",
                    )
                stack.append((child, depth + 1))
        elif type(current) is list:
            if len(current) > MAX_CANONICAL_JSON_ARRAY_ITEMS:
                raise MachineBindingWireV05Error(
                    "JSON_ARRAY_ITEM_LIMIT_EXCEEDED",
                    "JSON array exceeds the fixed item cap",
                )
            stack.extend((child, depth + 1) for child in current)
        elif type(current) is str:
            _utf8_size(current, label="JSON string")
            if unicodedata.normalize("NFC", current) != current or "\ufeff" in current:
                raise MachineBindingWireV05Error(
                    "JSON_UNICODE_NOT_NFC",
                    "JSON string is not BOM-free NFC Unicode",
                )
        elif type(current) is int:
            if abs(current) > MAX_CANONICAL_JSON_INTEGER_ABSOLUTE_VALUE:
                raise MachineBindingWireV05Error(
                    "JSON_INTEGER_LIMIT_EXCEEDED",
                    "JSON integer exceeds the fixed signed-64-bit magnitude cap",
                )
        elif type(current) not in {bool, type(None)}:
            raise MachineBindingWireV05Error(
                "UNSUPPORTED_JSON_VALUE_TYPE",
                "parsed tree contains a value outside the strict JSON subset",
            )


def _parse_after_hash(raw: bytes) -> dict[str, Any]:
    if b"\xef\xbb\xbf" in raw:
        raise MachineBindingWireV05Error("UTF8_BOM_FORBIDDEN", "UTF-8 BOM is forbidden")
    if b"\r" in raw:
        raise MachineBindingWireV05Error(
            "CARRIAGE_RETURN_FORBIDDEN",
            "carriage-return bytes are forbidden",
        )
    if not raw.endswith(b"\n") or raw.endswith(b"\n\n"):
        raise MachineBindingWireV05Error(
            "EXACT_TERMINAL_LF_REQUIRED",
            "canonical JSON requires exactly one terminal LF",
        )
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as error:
        raise MachineBindingWireV05Error(
            "INVALID_UTF8",
            "wire input is not strict UTF-8",
        ) from error
    if "\ufeff" in text:
        raise MachineBindingWireV05Error("UTF8_BOM_FORBIDDEN", "Unicode BOM is forbidden")
    if unicodedata.normalize("NFC", text) != text:
        raise MachineBindingWireV05Error(
            "JSON_UNICODE_NOT_NFC",
            "wire text is not NFC-normalized Unicode",
        )
    _preflight_depth(text)
    try:
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_nonfinite,
            parse_float=_reject_float,
            parse_int=_bounded_integer,
        )
    except MachineBindingWireV05Error:
        raise
    except (RecursionError, json.JSONDecodeError, UnicodeError, ValueError) as error:
        raise MachineBindingWireV05Error(
            "INVALID_JSON",
            "wire input is not valid strict JSON",
        ) from error
    if type(value) is not dict:
        raise MachineBindingWireV05Error(
            "ROOT_JSON_OBJECT_REQUIRED",
            "wire artifact root must be an exact JSON object",
        )
    _validate_tree(value)
    if canonical_json_bytes(value) != raw:
        raise MachineBindingWireV05Error(
            "CANONICAL_JSON_BYTE_MISMATCH",
            "canonical re-encoding is not byte-for-byte equal to the wire input",
        )
    return value


def parse_canonical_json_bytes(raw: bytes) -> ParsedCanonicalJSONObject:
    """Parse one bounded canonical JSON object from exact bytes.

    This establishes syntax, canonical encoding and local resource bounds only.
    It does not establish an artifact schema, signature, trust root, machine
    identity, execution permission or scientific authority.
    """

    exact_raw, raw_sha256 = _ingest_and_hash_before_parse(raw)
    _parse_after_hash(exact_raw)
    return ParsedCanonicalJSONObject(
        _canonical_raw=exact_raw,
        diagnostic=NonAuthorizingWireDiagnostic(
            byte_count=len(exact_raw),
            raw_sha256=raw_sha256,
        ),
    )


def _exact_value_equal(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if type(left) is dict:
        if set(left) != set(right):
            return False
        return all(_exact_value_equal(left[key], right[key]) for key in left)
    if type(left) is list:
        return len(left) == len(right) and all(
            _exact_value_equal(left_item, right_item)
            for left_item, right_item in zip(left, right, strict=True)
        )
    return left == right


def verify_parser_bootstrap_record_bytes(raw: bytes) -> ParsedCanonicalJSONObject:
    """Verify the exact checked-in closed parser-bootstrap policy record.

    The compiled raw hash is checked before JSON parsing.  No expected digest,
    key, status override, unsigned mode or parsed object is accepted from the
    caller.  Production artifact-kind coverage remains exactly zero.
    """

    exact_raw, raw_sha256 = _ingest_and_hash_before_parse(raw)
    if raw_sha256 != PARSER_BOOTSTRAP_RECORD_RAW_SHA256:
        raise MachineBindingWireV05Error(
            "PARSER_BOOTSTRAP_RECORD_RAW_SHA256_MISMATCH",
            "parser-bootstrap bytes differ from the compiled local pin",
        )
    value = _parse_after_hash(exact_raw)
    if not _exact_value_equal(value, _EXPECTED_PARSER_BOOTSTRAP_RECORD):
        raise MachineBindingWireV05Error(
            "PARSER_BOOTSTRAP_RECORD_UNKNOWN_MISSING_OR_CHANGED_FIELD",
            "parser-bootstrap record has an unknown, missing, type-aliased, or changed field",
        )
    return ParsedCanonicalJSONObject(
        _canonical_raw=exact_raw,
        diagnostic=_ParserBootstrapRecordWireDiagnostic(
            byte_count=len(exact_raw),
            raw_sha256=raw_sha256,
        ),
    )
