#!/usr/bin/env python3
"""Acquire one bounded, permanently non-project RFC 3161 R45 response.

The command records one fixed HTTP transaction for capability observation. It
does not parse or validate the response, establish authoritative time, confer
project-artifact eligibility, or support a scientific claim. The command has
no endpoint, header, proxy, redirect, retry, credential, or request override.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import secrets
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

ENDPOINT: Final = "http://timestamp.globalsign.com/tsa/r45standard"
HOST: Final = "timestamp.globalsign.com"
PORT: Final = 80
REQUEST_TARGET: Final = "/tsa/r45standard"
POLICY_OID: Final = "1.3.6.1.4.1.4146.2.3.2.2"
SHA256_OID: Final = "2.16.840.1.101.3.4.2.1"
DOMAIN_SEPARATOR: Final = b"CASCADE-PINN/RFC3161/NONPROJECT-R45-ACQUISITION/v0.2\x00"
SCHEMA_VERSION: Final = "RFC3161-NONPROJECT-R45-ACQUISITION-v0.2"
HEADERS_SCHEMA_VERSION: Final = (
    "RFC3161-NONPROJECT-R45-PARSED-HTTP-HEADER-OBSERVATION-v0.2"
)
SCOPE: Final = "PERMANENT_NONPROJECT_CAPABILITY_OBSERVATION_ONLY"

CONNECT_SOCKET_TIMEOUT_SECONDS: Final = 10.0
COOPERATIVE_DEADLINE_SECONDS: Final = 30.0
MAX_RESPONSE_BYTES: Final = 256 * 1024
MAX_HEADERS_BYTES: Final = 64 * 1024
MAX_MANIFEST_BYTES: Final = 64 * 1024
MAX_IMPLEMENTATION_BYTES: Final = 512 * 1024
MAX_FAILURE_INVENTORY_MEMBER_BYTES: Final = 512 * 1024
MAX_FAILURE_INVENTORY_AGGREGATE_BYTES: Final = 2 * 1024 * 1024
MAX_RANDOM_DRAWS: Final = 256

CHALLENGE_FILE: Final = "challenge.bin"
PREIMAGE_FILE: Final = "message_imprint_preimage.bin"
REQUEST_FILE: Final = "timestamp_request.tsq"
RESPONSE_FILE: Final = "timestamp_response.tsr"
HEADERS_FILE: Final = "response_headers.json"
MANIFEST_FILE: Final = "acquisition_manifest.json"
FAILURE_FILE: Final = "acquisition_failure.json"


class AcquisitionError(RuntimeError):
    """A bounded acquisition failed closed."""


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical(value: object, *, name: str, maximum: int) -> bytes:
    try:
        raw = (
            json.dumps(
                value,
                ensure_ascii=True,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
            + b"\n"
        )
    except (TypeError, ValueError, RecursionError) as exc:
        raise AcquisitionError(f"{name} is not finite canonical JSON") from exc
    if not raw or len(raw) > maximum:
        raise AcquisitionError(f"{name} exceeds its byte cap")
    return raw


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _der_length(length: int) -> bytes:
    if type(length) is not int or length < 0:
        raise AcquisitionError("DER length is invalid")
    if length < 128:
        return bytes((length,))
    magnitude = length.to_bytes((length.bit_length() + 7) // 8, "big")
    return bytes((0x80 | len(magnitude),)) + magnitude


def _der_tlv(tag: int, content: bytes) -> bytes:
    if type(tag) is not int or not 0 <= tag <= 255 or type(content) is not bytes:
        raise AcquisitionError("DER TLV input is invalid")
    return bytes((tag,)) + _der_length(len(content)) + content


def _der_oid(value: str) -> bytes:
    try:
        arcs = [int(part) for part in value.split(".")]
    except (AttributeError, ValueError) as exc:
        raise AcquisitionError("fixed OID is invalid") from exc
    if (
        len(arcs) < 2
        or arcs[0] not in (0, 1, 2)
        or arcs[1] < 0
        or (arcs[0] < 2 and arcs[1] > 39)
        or any(arc < 0 for arc in arcs[2:])
    ):
        raise AcquisitionError("fixed OID is invalid")
    encoded = bytearray()
    for number in (40 * arcs[0] + arcs[1], *arcs[2:]):
        groups = [number & 0x7F]
        number >>= 7
        while number:
            groups.append(0x80 | (number & 0x7F))
            number >>= 7
        encoded.extend(reversed(groups))
    return _der_tlv(0x06, bytes(encoded))


def _der_positive_integer(magnitude: bytes) -> bytes:
    if type(magnitude) is not bytes or not magnitude or magnitude[0] == 0:
        raise AcquisitionError("nonce is not a minimal positive magnitude")
    content = (b"\x00" if magnitude[0] & 0x80 else b"") + magnitude
    return _der_tlv(0x02, content)


def build_timestamp_request_der(*, imprint: bytes, nonce: bytes) -> bytes:
    """Build the fixed strict-DER SHA-256, policy, nonce, certReq request."""

    if type(imprint) is not bytes or len(imprint) != 32:
        raise AcquisitionError("imprint must be exactly 32 bytes")
    if type(nonce) is not bytes or len(nonce) != 16 or nonce[0] == 0:
        raise AcquisitionError("nonce must be a 16-byte nonzero-leading magnitude")
    algorithm = _der_tlv(0x30, _der_oid(SHA256_OID) + _der_tlv(0x05, b""))
    message_imprint = _der_tlv(0x30, algorithm + _der_tlv(0x04, imprint))
    return _der_tlv(
        0x30,
        _der_tlv(0x02, b"\x01")
        + message_imprint
        + _der_oid(POLICY_OID)
        + _der_positive_integer(nonce)
        + _der_tlv(0x01, b"\xff"),
    )


def _random_exact(count: int, *, nonzero_first: bool = False) -> bytes:
    for _ in range(MAX_RANDOM_DRAWS):
        value = secrets.token_bytes(count)
        if type(value) is not bytes or len(value) != count:
            raise AcquisitionError("random API returned malformed bytes")
        if not nonzero_first or value[0] != 0:
            return value
    raise AcquisitionError("random API did not produce a permitted nonce")


def _request_headers(request_der: bytes) -> tuple[tuple[str, str], ...]:
    return (
        ("Host", HOST),
        ("Accept", "application/timestamp-reply"),
        ("Content-Type", "application/timestamp-query"),
        ("Accept-Encoding", "identity"),
        ("User-Agent", "cascade-pinn-nonproject-rfc3161-acquirer/0.2"),
        ("Content-Length", str(len(request_der))),
        ("Connection", "close"),
    )


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise AcquisitionError("total HTTP timeout elapsed")
    return remaining


def _set_remaining_socket_timeout(connection: http.client.HTTPConnection, deadline: float) -> None:
    remaining = _remaining(deadline)
    if connection.sock is None:
        raise AcquisitionError("HTTP connection socket is absent")
    connection.sock.settimeout(remaining)


def _set_response_socket_timeout(response: http.client.HTTPResponse, deadline: float) -> None:
    """Tighten the retained response socket when HTTPConnection released it."""

    remaining = _remaining(deadline)
    file_object = getattr(response, "fp", None)
    raw = getattr(file_object, "raw", None)
    response_socket = getattr(raw, "_sock", None)
    if response_socket is not None:
        response_socket.settimeout(remaining)


def _direct_http(request_der: bytes) -> tuple[int, int, list[tuple[str, str]], bytes]:
    """Perform one direct, fixed-host HTTP POST without proxy, redirect, or retry."""

    if type(request_der) is not bytes or not request_der:
        raise AcquisitionError("timestamp request is absent")
    deadline = time.monotonic() + COOPERATIVE_DEADLINE_SECONDS
    connection = http.client.HTTPConnection(
        HOST,
        PORT,
        timeout=CONNECT_SOCKET_TIMEOUT_SECONDS,
    )
    try:
        connection.connect()
        _set_remaining_socket_timeout(connection, deadline)
        connection.putrequest(
            "POST",
            REQUEST_TARGET,
            skip_host=True,
            skip_accept_encoding=True,
        )
        for name, value in _request_headers(request_der):
            connection.putheader(name, value)
        connection.endheaders(request_der)
        _set_remaining_socket_timeout(connection, deadline)
        response = connection.getresponse()
        status = response.status
        version = response.version
        headers = [(str(name), str(value)) for name, value in response.getheaders()]
        chunks: list[bytes] = []
        remaining_capacity = MAX_RESPONSE_BYTES + 1
        while remaining_capacity:
            _set_response_socket_timeout(response, deadline)
            chunk = response.read1(min(64 * 1024, remaining_capacity))
            if not chunk:
                break
            chunks.append(chunk)
            remaining_capacity -= len(chunk)
        body = b"".join(chunks)
    except AcquisitionError:
        raise
    except (OSError, TimeoutError, http.client.HTTPException) as exc:
        raise AcquisitionError("direct HTTP transport failed") from exc
    finally:
        connection.close()
    return status, version, headers, body


Transport = Callable[[bytes], tuple[int, int, list[tuple[str, str]], bytes]]


def _facts(*, live: bool, submitted: bool, returned: bool, accepted: bool) -> dict[str, bool]:
    return {
        "live_direct_transport_selected": live,
        "network_submission_attempt_invoked": live and submitted,
        "http_response_returned": live and returned,
        "nonproject_transport_observed": live and accepted,
        "nonproject_response_observed": live and accepted,
        "test_callback_returned": (not live) and returned,
        "request_structure_validated": False,
        "response_structure_validated": False,
        "cryptographic_verification_performed": False,
        "cms_signature_validated": False,
        "certificate_path_validated": False,
        "revocation_validated": False,
        "external_time_established": False,
        "project_artifact_eligible": False,
        "scientific_evidence_authorized": False,
        "validation_report_authorized": False,
        "report_issued": False,
        "authorization_issued": False,
        "research_execution_allowed": False,
        "production_qualified": False,
        "promotion_allowed": False,
        "publication_claim_authorized": False,
        "fresh_random_generation_established": False,
        "nonproject_origin_established": False,
        "filesystem_identity_proven": False,
        "same_privilege_process_mutation_excluded": False,
        "cross_machine_result_pooling_allowed": False,
    }


def _write_new(path: Path, raw: bytes) -> None:
    if type(raw) is not bytes or not raw:
        raise AcquisitionError("exclusive acquisition member is empty or malformed")
    temporary = path.with_name(f".{path.name}.partial")
    descriptor: int | None = None
    try:
        descriptor = os.open(
            temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0),
            0o600,
        )
        offset = 0
        while offset < len(raw):
            written = os.write(descriptor, raw[offset:])
            if type(written) is not int or written <= 0:
                raise AcquisitionError("exclusive acquisition member write was incomplete")
            offset += written
        os.fsync(descriptor)
        os.close(descriptor)
        descriptor = None
        os.link(temporary, path, follow_symlinks=False)
        retained = path.read_bytes()
        if retained != raw:
            raise AcquisitionError("published acquisition member differs on readback")
        os.unlink(temporary)
    except AcquisitionError:
        raise
    except OSError as exc:
        raise AcquisitionError("cannot publish exclusive acquisition member") from exc
    finally:
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def _failure_inventory(output_dir: Path) -> tuple[bool, list[dict[str, object]]]:
    complete = True
    aggregate = 0
    records: list[dict[str, object]] = []
    try:
        members = sorted(output_dir.iterdir(), key=lambda item: item.name)
    except OSError:
        return False, records
    for member in members:
        record: dict[str, object] = {
            "name": member.name,
            "regular_file": False,
            "octets": None,
            "sha256": None,
        }
        try:
            if member.is_symlink() or not member.is_file():
                complete = False
            else:
                size = member.stat().st_size
                if (
                    size < 0
                    or size > MAX_FAILURE_INVENTORY_MEMBER_BYTES
                    or aggregate + size > MAX_FAILURE_INVENTORY_AGGREGATE_BYTES
                ):
                    complete = False
                    record["octets"] = size
                else:
                    raw = member.read_bytes()
                    if len(raw) != size:
                        complete = False
                    else:
                        record.update(
                            {
                                "regular_file": True,
                                "octets": len(raw),
                                "sha256": _sha256(raw),
                            }
                        )
                        aggregate += len(raw)
        except OSError:
            complete = False
        records.append(record)
    return complete, records


def _implementation_snapshot() -> bytes:
    path = Path(__file__).resolve(strict=True)
    try:
        size = path.stat().st_size
        if size <= 0 or size > MAX_IMPLEMENTATION_BYTES:
            raise AcquisitionError("implementation file exceeds its byte cap")
        raw = path.read_bytes()
    except AcquisitionError:
        raise
    except OSError as exc:
        raise AcquisitionError("implementation file cannot be read") from exc
    if len(raw) != size:
        raise AcquisitionError("implementation file changed while being read")
    return raw


def _validated_response(
    result: object,
) -> tuple[int, int, list[tuple[str, str]], bytes, bytes]:
    if type(result) is not tuple or len(result) != 4:
        raise AcquisitionError("transport returned a malformed result")
    status, version, headers, response_body = result
    if type(status) is not int or status != 200:
        raise AcquisitionError("HTTP response status is not 200")
    if type(version) is not int or version not in (10, 11):
        raise AcquisitionError("HTTP protocol version is not HTTP/1.0 or HTTP/1.1")
    if type(headers) is not list or any(
        type(item) is not tuple
        or len(item) != 2
        or type(item[0]) is not str
        or type(item[1]) is not str
        for item in headers
    ):
        raise AcquisitionError("HTTP response headers are malformed")
    if type(response_body) is not bytes or not response_body:
        raise AcquisitionError("HTTP response body is empty or malformed")
    if len(response_body) > MAX_RESPONSE_BYTES:
        raise AcquisitionError("HTTP response body exceeds 256 KiB")

    lowered: dict[str, list[str]] = {}
    for name, value in headers:
        lowered.setdefault(name.lower(), []).append(value.strip())
    if lowered.get("content-type") != ["application/timestamp-reply"]:
        raise AcquisitionError("HTTP Content-Type is not exact application/timestamp-reply")
    if "content-encoding" in lowered:
        raise AcquisitionError("HTTP Content-Encoding is forbidden")
    if "location" in lowered:
        raise AcquisitionError("HTTP Location is forbidden")
    if "content-length" in lowered:
        values = lowered["content-length"]
        if len(values) != 1 or not values[0].isascii() or not values[0].isdigit():
            raise AcquisitionError("HTTP Content-Length is not one decimal value")
        if int(values[0]) != len(response_body):
            raise AcquisitionError("HTTP Content-Length differs from retained body")

    header_document = {
        "schema_version": HEADERS_SCHEMA_VERSION,
        "representation": "HTTP_CLIENT_PARSED_FIELDS_NOT_WIRE_BYTES",
        "wire_header_octets_retained": False,
        "http_version": "HTTP/1.0" if version == 10 else "HTTP/1.1",
        "http_status": status,
        "ordered_fields": [[name, value] for name, value in headers],
    }
    header_raw = _canonical(
        header_document,
        name="response-header document",
        maximum=MAX_HEADERS_BYTES,
    )
    return status, version, headers, response_body, header_raw


def acquire_nonproject_r45_response(
    output_dir: Path,
    *,
    _transport: Transport | None = None,
) -> dict[str, object]:
    """Attempt one acquisition in a fresh directory; injected transport is test-only."""

    if type(output_dir) is not type(Path()):
        raise TypeError("output_dir must be the exact platform pathlib.Path type")
    if not output_dir.is_absolute():
        raise AcquisitionError("output_dir must be absolute")
    try:
        output_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
    except OSError as exc:
        raise AcquisitionError("fresh acquisition directory cannot be created exclusively") from exc

    live = _transport is None
    submitted = False
    returned = False
    accepted = False
    request_der: bytes | None = None
    try:
        implementation_raw = _implementation_snapshot()
        challenge = _random_exact(32)
        nonce = _random_exact(16, nonzero_first=True)
        preimage = DOMAIN_SEPARATOR + challenge
        request_der = build_timestamp_request_der(
            imprint=hashlib.sha256(preimage).digest(),
            nonce=nonce,
        )
        _write_new(output_dir / CHALLENGE_FILE, challenge)
        _write_new(output_dir / PREIMAGE_FILE, preimage)
        _write_new(output_dir / REQUEST_FILE, request_der)

        transport = _direct_http if live else _transport
        assert transport is not None
        submitted = True
        raw_result = transport(request_der)
        returned = True
        status, version, _headers, response_body, header_raw = _validated_response(raw_result)
        accepted = True

        request_headers = _request_headers(request_der)
        manifest: dict[str, object] = {
            "schema_version": SCHEMA_VERSION,
            "scope": SCOPE,
            "outcome": (
                "NONPROJECT_TRANSPORT_RESPONSE_OBSERVED_UNVALIDATED"
                if live
                else "TEST_CALLBACK_RESPONSE_OBSERVED_UNVALIDATED"
            ),
            "transport_mode": "FIXED_DIRECT_HTTP_CLIENT" if live else "TEST_CALLBACK_NON_NETWORK",
            "endpoint": ENDPOINT,
            "method": "POST",
            "request_target": REQUEST_TARGET,
            "request_headers": [[name, value] for name, value in request_headers],
            "connect_socket_timeout_seconds": CONNECT_SOCKET_TIMEOUT_SECONDS,
            "cooperative_deadline_seconds": COOPERATIVE_DEADLINE_SECONDS,
            "process_wall_clock_hard_limit_enforced": False,
            "dns_resolution_hard_bounded": False,
            "address_level_connect_attempt_count_observed": False,
            "maximum_submission_attempts": 1,
            "redirects_enabled": False,
            "proxies_enabled": False,
            "retry_count": 0,
            "credentials_submitted": False,
            "cache_reuse_allowed": False,
            "policy_oid": POLICY_OID,
            "message_imprint_algorithm_oid": SHA256_OID,
            "message_imprint_preimage_profile": (
                "FIXED-NONPROJECT-DOMAIN-SEPARATOR-PLUS-32-OCTET-CHALLENGE"
            ),
            "cert_req": True,
            "nonce_magnitude_hex": nonce.hex(),
            "nonce_magnitude_octets": len(nonce),
            "claimed_random_generation_api_called": "secrets.token_bytes",
            "challenge_file": CHALLENGE_FILE,
            "challenge_sha256": _sha256(challenge),
            "challenge_octets": len(challenge),
            "preimage_file": PREIMAGE_FILE,
            "preimage_sha256": _sha256(preimage),
            "preimage_octets": len(preimage),
            "request_file": REQUEST_FILE,
            "request_sha256": _sha256(request_der),
            "request_octets": len(request_der),
            "response_file": RESPONSE_FILE,
            "response_sha256": _sha256(response_body),
            "response_octets": len(response_body),
            "response_headers_file": HEADERS_FILE,
            "response_headers_sha256": _sha256(header_raw),
            "response_headers_octets": len(header_raw),
            "response_header_representation": "HTTP_CLIENT_PARSED_FIELDS_NOT_WIRE_BYTES",
            "response_wire_header_octets_retained": False,
            "http_status": status,
            "http_version": "HTTP/1.0" if version == 10 else "HTTP/1.1",
            "observed_at_utc_non_authoritative": _utc_now(),
            "implementation_file": Path(__file__).name,
            "implementation_file_sha256": _sha256(implementation_raw),
            "implementation_file_octets": len(implementation_raw),
            "filesystem_assessment": "EXCLUSIVE-CREATE-ONLY;PATH-AND-IDENTITY-NOT-PROVEN",
            "local_clock_is_authoritative": False,
            "http_transport_is_authenticity_evidence": False,
            "response_bytes_are_validation_evidence": False,
            **_facts(live=live, submitted=submitted, returned=returned, accepted=accepted),
        }
        manifest["acquisition_manifest_body_sha256"] = _sha256(
            _canonical(
                manifest,
                name="acquisition manifest body",
                maximum=MAX_MANIFEST_BYTES,
            )
        )
        manifest_raw = _canonical(
            manifest,
            name="acquisition manifest",
            maximum=MAX_MANIFEST_BYTES,
        )
        _write_new(output_dir / RESPONSE_FILE, response_body)
        _write_new(output_dir / HEADERS_FILE, header_raw)
        _write_new(output_dir / MANIFEST_FILE, manifest_raw)
        return manifest
    except BaseException as exc:
        inventory_complete, retained_members = _failure_inventory(output_dir)
        failure: dict[str, object] = {
            "schema_version": SCHEMA_VERSION,
            "scope": SCOPE,
            "outcome": "NONPROJECT_ACQUISITION_FAILED_PARTIAL",
            "transport_mode": "FIXED_DIRECT_HTTP_CLIENT" if live else "TEST_CALLBACK_NON_NETWORK",
            "endpoint": ENDPOINT,
            "request_sha256": _sha256(request_der) if request_der is not None else None,
            "failure_class": type(exc).__name__,
            "filesystem_assessment": "EXCLUSIVE-CREATE-ONLY;PATH-AND-IDENTITY-NOT-PROVEN",
            "retained_member_inventory_complete": inventory_complete,
            "retained_members_before_failure_manifest": retained_members,
            **_facts(live=live, submitted=submitted, returned=returned, accepted=accepted),
        }
        failure["failure_manifest_body_sha256"] = _sha256(
            _canonical(
                failure,
                name="failure manifest body",
                maximum=MAX_MANIFEST_BYTES,
            )
        )
        try:
            _write_new(
                output_dir / FAILURE_FILE,
                _canonical(failure, name="failure manifest", maximum=MAX_MANIFEST_BYTES),
            )
        except AcquisitionError:
            pass
        if isinstance(exc, (KeyboardInterrupt, SystemExit, MemoryError)):
            raise
        if isinstance(exc, AcquisitionError):
            raise
        raise AcquisitionError("transport callback failed") from exc


def _require_cli_runtime() -> None:
    if (
        sys.flags.isolated != 1
        or sys.flags.no_site != 1
        or sys.flags.dont_write_bytecode != 1
        or sys.flags.ignore_environment != 1
    ):
        raise AcquisitionError("formal CLI requires python -I -S -B")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        _require_cli_runtime()
        report = acquire_nonproject_r45_response(_parser().parse_args(argv).output_dir)
    except AcquisitionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(
        _canonical(report, name="stdout manifest", maximum=MAX_MANIFEST_BYTES).decode("utf-8"),
        end="",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
