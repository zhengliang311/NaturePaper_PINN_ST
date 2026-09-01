#!/usr/bin/env python3
"""Recoverably extend a local F-H1 discovery-poll JSONL generation.

Only local response-body bytes (HTTP headers excluded) and explicit canonical
control files are read.  Every
generation, including the empty genesis, requires a separately retained old
manifest and an expected-identity artifact.  A new manifest is first created at
a new path with exclusive-create plus file ``flush/fsync``; only then is JSONL
published through a same-directory temporary file and ``os.replace``.  These
are not a two-file atomic transaction.  This ordering is recoverable for the
tested process/write failure cases: before JSONL replacement the old pair
remains valid, and after replacement the already-written new manifest anchors
the new JSONL.  It does not promise power-loss or filesystem-failure durability
on every platform because directory metadata durability is not established.

This acquisition utility neither contacts a source nor establishes a cohort,
event eligibility, census completeness, fixed polling cadence, or any
scientific result.  Metadata digests bind externally retained artifacts but do
not verify their meaning, provenance, schedule coverage, or source behavior.
The three acquisition clocks are caller-declared.  ``ledger_observed_at`` alone
is sampled by this utility after reading the response and before publication;
it does not prove clock synchronization or source availability.

The utility does not parse the response body.  Status, HTTP code, complete-page
count, schema-parsed row count, pagination completeness, schema conformance,
and source-update time are caller declarations.  Manifest status counts merely
summarize those declarations; they do not count eligible traffic events or
verify a zero-event poll.

The required local transport/page manifest is hashed from exact file bytes by
this utility rather than copied from metadata.  Its externally specified
canonical form should retain, for every page in order, the request fingerprint,
cursor, status, selected Date/Retry-After/Link-or-cursor headers, exact body
digest and byte count, and page receipt time.  This pilot binds those bytes but
does not parse or validate that internal schema; a production validator remains
mandatory.

This is a bounded single-segment pilot utility.  Every append is linear in the
current segment's bytes/receipts because it replays and replaces the whole
generation; repeated appends have cumulative quadratic work.  It is not a
production long-running collector and cannot be
used to claim that a target polling cadence was sustained.  Epoch rotation,
cross-epoch anchoring, incremental validation, and cadence-specific soak tests
remain prerequisites for production prospective acquisition.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cascade_pinn.evaluation.fh1_discovery_poll_ledger import (
    GENESIS_PREVIOUS_RECEIPT_SHA256,
    MAX_LEDGER_JSONL_BYTES,
    MAX_MANIFEST_CANONICAL_BYTES,
    MAX_RAW_RESPONSE_BYTES,
    DiscoveryPollLedgerError,
    DiscoveryPollLedgerManifest,
    DiscoveryPollStatus,
    SchemaConformance,
    build_discovery_poll_ledger_manifest,
    build_discovery_poll_receipt,
    load_discovery_poll_ledger_manifest,
    load_unanchored_discovery_poll_ledger_jsonl,
    parse_discovery_poll_utc_timestamp,
    validate_discovery_poll_ledger_jsonl,
)

MAX_METADATA_BYTES = 64 * 1024
MAX_TRANSPORT_MANIFEST_BYTES = 16 * 1024 * 1024
EXPECTED_IDENTITY_SCHEMA_VERSION = "FH1-DISCOVERY-POLL-EXPECTED-IDENTITY-v0.1"
_SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}\Z", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
_METADATA_KEYS = {
    "city_id",
    "clock_provenance_sha256",
    "completed_at",
    "failure_detail_sha256",
    "http_status_code",
    "ledger_id",
    "page_count",
    "parser_sha256",
    "poll_interval_sha256",
    "query_sha256",
    "requested_window_sha256",
    "pagination_complete",
    "retrieved_at",
    "row_count",
    "schema_conformance",
    "source_id",
    "source_registration_sha256",
    "source_schema_sha256",
    "source_updated_at",
    "started_at",
    "status",
}
_EXPECTED_IDENTITY_KEYS = {
    "city_id",
    "identity_sha256",
    "ledger_id",
    "poll_interval_sha256",
    "query_sha256",
    "schema_version",
    "source_id",
    "source_registration_sha256",
}
_IDENTITY_FIELDS = (
    "city_id",
    "ledger_id",
    "poll_interval_sha256",
    "query_sha256",
    "source_id",
    "source_registration_sha256",
)


class AppendDiscoveryPollReceiptError(RuntimeError):
    """Raised before or during one fail-closed local append attempt."""


def _canonical_json_bytes(value: object) -> bytes:
    try:
        raw = (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
            + b"\n"
        )
    except (TypeError, ValueError) as exc:
        raise AppendDiscoveryPollReceiptError("local control object is not finite JSON") from exc
    if len(raw) > MAX_METADATA_BYTES:
        raise AppendDiscoveryPollReceiptError("local control object exceeds its byte cap")
    return raw


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, child in pairs:
        if key in value:
            raise AppendDiscoveryPollReceiptError(f"duplicate JSON key {key!r}")
        value[key] = child
    return value


def _reject_constant(value: str) -> object:
    raise AppendDiscoveryPollReceiptError(f"non-finite metadata constant {value!r}")


def _load_metadata(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("metadata bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_METADATA_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise AppendDiscoveryPollReceiptError(
            "metadata must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, AppendDiscoveryPollReceiptError):
            raise
        raise AppendDiscoveryPollReceiptError("metadata is invalid JSON") from exc
    if type(value) is not dict or set(value) != _METADATA_KEYS:
        raise AppendDiscoveryPollReceiptError("metadata has an unexpected schema")
    if _canonical_json_bytes(value) != raw:
        raise AppendDiscoveryPollReceiptError("metadata is not canonical JSON")
    return value


def _identity_identifier(value: object, *, name: str) -> str:
    if type(value) is not str or _SAFE_ID.fullmatch(value) is None:
        raise AppendDiscoveryPollReceiptError(f"expected identity {name} is invalid")
    return value


def _identity_digest(value: object, *, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise AppendDiscoveryPollReceiptError(f"expected identity {name} is invalid")
    return value


def build_expected_discovery_poll_identity_bytes(
    *,
    city_id: str,
    ledger_id: str,
    poll_interval_sha256: str,
    query_sha256: str,
    source_id: str,
    source_registration_sha256: str,
) -> bytes:
    """Build the exact expected identity that must be retained before append."""

    body: dict[str, object] = {
        "city_id": _identity_identifier(city_id, name="city ID"),
        "ledger_id": _identity_identifier(ledger_id, name="ledger ID"),
        "poll_interval_sha256": _identity_digest(
            poll_interval_sha256, name="poll interval digest"
        ),
        "query_sha256": _identity_digest(query_sha256, name="query digest"),
        "schema_version": EXPECTED_IDENTITY_SCHEMA_VERSION,
        "source_id": _identity_identifier(source_id, name="source ID"),
        "source_registration_sha256": _identity_digest(
            source_registration_sha256, name="source registration digest"
        ),
    }
    body["identity_sha256"] = hashlib.sha256(_canonical_json_bytes(body)).hexdigest()
    return _canonical_json_bytes(body)


def _load_expected_identity(raw: object) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise TypeError("expected identity bytes must have exact type bytes")
    if (
        not raw
        or len(raw) > MAX_METADATA_BYTES
        or b"\r" in raw
        or not raw.endswith(b"\n")
        or raw.count(b"\n") != 1
    ):
        raise AppendDiscoveryPollReceiptError(
            "expected identity must be one bounded LF-terminated JSON object"
        )
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        if isinstance(exc, AppendDiscoveryPollReceiptError):
            raise
        raise AppendDiscoveryPollReceiptError("expected identity is invalid JSON") from exc
    if type(value) is not dict or set(value) != _EXPECTED_IDENTITY_KEYS:
        raise AppendDiscoveryPollReceiptError("expected identity has an unexpected schema")
    if _canonical_json_bytes(value) != raw:
        raise AppendDiscoveryPollReceiptError("expected identity is not canonical JSON")
    if value["schema_version"] != EXPECTED_IDENTITY_SCHEMA_VERSION:
        raise AppendDiscoveryPollReceiptError("expected identity schema version differs")
    _identity_identifier(value["city_id"], name="city ID")
    _identity_identifier(value["ledger_id"], name="ledger ID")
    _identity_identifier(value["source_id"], name="source ID")
    _identity_digest(value["poll_interval_sha256"], name="poll interval digest")
    _identity_digest(value["query_sha256"], name="query digest")
    _identity_digest(
        value["source_registration_sha256"], name="source registration digest"
    )
    observed = _identity_digest(value["identity_sha256"], name="self-hash")
    body = dict(value)
    del body["identity_sha256"]
    if hashlib.sha256(_canonical_json_bytes(body)).hexdigest() != observed:
        raise AppendDiscoveryPollReceiptError("expected identity self-hash differs")
    return value


def _read_bounded_regular(
    path: Path,
    *,
    maximum: int,
    name: str,
    allow_missing: bool = False,
) -> bytes:
    try:
        if path.is_symlink():
            raise AppendDiscoveryPollReceiptError(f"{name} must not be a symbolic link")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    except FileNotFoundError:
        if allow_missing:
            return b""
        raise AppendDiscoveryPollReceiptError(f"{name} is absent") from None
    except OSError as exc:
        raise AppendDiscoveryPollReceiptError(f"cannot open {name}") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise AppendDiscoveryPollReceiptError(f"{name} must be a regular file")
        if before.st_size < 0 or before.st_size > maximum:
            raise AppendDiscoveryPollReceiptError(f"{name} exceeds its byte cap")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            raw = stream.read(maximum + 1)
        after = os.fstat(descriptor)
        if len(raw) > maximum:
            raise AppendDiscoveryPollReceiptError(f"{name} exceeds its byte cap")
        if (
            before.st_dev,
            before.st_ino,
            before.st_size,
            before.st_mtime_ns,
        ) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ) or len(raw) != after.st_size:
            raise AppendDiscoveryPollReceiptError(f"{name} changed while being read")
        return raw
    finally:
        os.close(descriptor)


def _path_key(path: Path) -> str:
    return os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(path))))


def _reject_reparse_components(path: Path, *, name: str) -> None:
    absolute = Path(os.path.abspath(os.fspath(path)))
    for candidate in (absolute, *absolute.parents):
        try:
            is_junction = getattr(candidate, "is_junction", lambda: False)()
            if candidate.is_symlink() or is_junction:
                raise AppendDiscoveryPollReceiptError(
                    f"{name} must not traverse a symbolic-link or junction component"
                )
        except OSError as exc:
            raise AppendDiscoveryPollReceiptError(
                f"cannot establish {name} path identity"
            ) from exc


def _reject_aliases(paths: dict[str, Path | None]) -> None:
    observed: dict[str, str] = {}
    existing: list[tuple[str, Path]] = []
    for name, path in paths.items():
        if path is None:
            continue
        _reject_reparse_components(path, name=name)
        key = _path_key(path)
        if key in observed:
            raise AppendDiscoveryPollReceiptError(
                f"{name} aliases {observed[key]}; append inputs and output must be distinct"
            )
        observed[key] = name
        if path.exists():
            for prior_name, prior_path in existing:
                try:
                    aliases = os.path.samefile(path, prior_path)
                except OSError as exc:
                    raise AppendDiscoveryPollReceiptError(
                        "cannot establish append-path identity"
                    ) from exc
                if aliases:
                    raise AppendDiscoveryPollReceiptError(
                        f"{name} aliases {prior_name}; append inputs and output must be distinct"
                    )
            existing.append((name, path))


def _reject_multiply_linked_ledger(path: Path) -> None:
    try:
        details = path.stat(follow_symlinks=False)
    except FileNotFoundError:
        return
    except OSError as exc:
        raise AppendDiscoveryPollReceiptError("cannot inspect existing ledger identity") from exc
    if details.st_nlink != 1:
        raise AppendDiscoveryPollReceiptError(
            "existing ledger must have one filesystem link for a unique append namespace"
        )


@contextmanager
def _exclusive_append_guard(ledger_path: Path) -> Iterator[None]:
    lock_path = ledger_path.with_name(f".{ledger_path.name}.append-in-progress")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(lock_path, flags, 0o600)
    except FileExistsError:
        raise AppendDiscoveryPollReceiptError(
            "another append is active or a prior append guard needs operator review"
        ) from None
    except OSError as exc:
        raise AppendDiscoveryPollReceiptError("cannot create append guard") from exc
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(b"FH1_DISCOVERY_POLL_APPEND_IN_PROGRESS\n")
            stream.flush()
            os.fsync(stream.fileno())
        yield
    finally:
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass


def _atomic_publish_ledger(path: Path, raw: bytes) -> None:
    if type(raw) is not bytes:
        raise TypeError("published ledger must have exact type bytes")
    if len(raw) > MAX_LEDGER_JSONL_BYTES:
        raise AppendDiscoveryPollReceiptError("published ledger exceeds its byte cap")
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        observed = _read_bounded_regular(
            temporary,
            maximum=MAX_LEDGER_JSONL_BYTES,
            name="temporary ledger generation",
        )
        if observed != raw:
            raise AppendDiscoveryPollReceiptError(
                "temporary ledger generation differs after fsync"
            )
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _publish_new_manifest_exclusive(path: Path, raw: bytes) -> None:
    if type(raw) is not bytes:
        raise TypeError("new manifest must have exact type bytes")
    if not raw or len(raw) > MAX_MANIFEST_CANONICAL_BYTES:
        raise AppendDiscoveryPollReceiptError("new manifest exceeds its byte cap")
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    descriptor: int | None = None
    created = False
    try:
        descriptor = os.open(path, flags, 0o600)
        created = True
        offset = 0
        while offset < len(raw):
            written = os.write(descriptor, raw[offset:])
            if written <= 0:
                raise OSError("new manifest write made no progress")
            offset += written
        os.fsync(descriptor)
        os.close(descriptor)
        descriptor = None
        observed = _read_bounded_regular(
            path,
            maximum=MAX_MANIFEST_CANONICAL_BYTES,
            name="new ledger manifest",
        )
        if observed != raw:
            raise AppendDiscoveryPollReceiptError("new manifest differs after fsync")
    except FileExistsError:
        raise AppendDiscoveryPollReceiptError(
            "new manifest path already exists; generations are never overwritten"
        ) from None
    except BaseException:
        if descriptor is not None:
            os.close(descriptor)
        if created:
            path.unlink(missing_ok=True)
        raise


def _load_expected_manifest(path: Path) -> DiscoveryPollLedgerManifest:
    raw = _read_bounded_regular(
        path,
        maximum=MAX_MANIFEST_CANONICAL_BYTES,
        name="expected ledger manifest",
    )
    try:
        return load_discovery_poll_ledger_manifest(raw)
    except (DiscoveryPollLedgerError, TypeError) as exc:
        raise AppendDiscoveryPollReceiptError("expected ledger manifest is invalid") from exc


def _load_expected_identity_path(path: Path) -> dict[str, Any]:
    raw = _read_bounded_regular(
        path,
        maximum=MAX_METADATA_BYTES,
        name="expected poll identity",
    )
    return _load_expected_identity(raw)


def _status(value: object) -> DiscoveryPollStatus:
    if type(value) is not str:
        raise AppendDiscoveryPollReceiptError("metadata status must be an exact string")
    try:
        return DiscoveryPollStatus(value)
    except ValueError as exc:
        raise AppendDiscoveryPollReceiptError("metadata status is not allowlisted") from exc


def _schema_conformance(value: object) -> SchemaConformance:
    if type(value) is not str:
        raise AppendDiscoveryPollReceiptError(
            "metadata schema conformance must be an exact string"
        )
    try:
        return SchemaConformance(value)
    except ValueError as exc:
        raise AppendDiscoveryPollReceiptError(
            "metadata schema conformance is not allowlisted"
        ) from exc


def append_local_discovery_poll_receipt(
    *,
    ledger_path: Path,
    response_path: Path,
    metadata_path: Path,
    transport_manifest_path: Path,
    expected_manifest_path: Path,
    expected_identity_path: Path,
    new_manifest_path: Path,
) -> bytes:
    """Publish one recoverable ledger generation and return its manifest bytes.

    The new manifest is exclusive-created, file-synced, and read back before
    ``os.replace``.  A failure before replacement preserves the old anchored
    generation; a failed replacement may additionally leave the valid new
    manifest as an orphan.
    """

    ledger_path = Path(ledger_path)
    response_path = Path(response_path)
    metadata_path = Path(metadata_path)
    transport_manifest_path = Path(transport_manifest_path)
    expected_manifest_path = Path(expected_manifest_path)
    expected_identity_path = Path(expected_identity_path)
    new_manifest_path = Path(new_manifest_path)
    _reject_aliases(
        {
            "ledger": ledger_path,
            "response": response_path,
            "metadata": metadata_path,
            "transport manifest": transport_manifest_path,
            "expected manifest": expected_manifest_path,
            "expected identity": expected_identity_path,
            "new manifest": new_manifest_path,
        }
    )
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    new_manifest_path.parent.mkdir(parents=True, exist_ok=True)
    if new_manifest_path.exists():
        raise AppendDiscoveryPollReceiptError(
            "new manifest path already exists; generations are never overwritten"
        )

    with _exclusive_append_guard(ledger_path):
        _reject_multiply_linked_ledger(ledger_path)
        existing_raw = _read_bounded_regular(
            ledger_path,
            maximum=MAX_LEDGER_JSONL_BYTES,
            name="existing ledger JSONL",
            allow_missing=True,
        )
        expected_manifest = _load_expected_manifest(expected_manifest_path)
        try:
            receipts = validate_discovery_poll_ledger_jsonl(
                existing_raw,
                expected_manifest=expected_manifest,
            )
        except DiscoveryPollLedgerError as exc:
            raise AppendDiscoveryPollReceiptError(
                "existing ledger does not replay against its anchor"
            ) from exc

        metadata_raw = _read_bounded_regular(
            metadata_path,
            maximum=MAX_METADATA_BYTES,
            name="poll metadata",
        )
        response_raw = _read_bounded_regular(
            response_path,
            maximum=MAX_RAW_RESPONSE_BYTES,
            name="local response",
        )
        transport_manifest_raw = _read_bounded_regular(
            transport_manifest_path,
            maximum=MAX_TRANSPORT_MANIFEST_BYTES,
            name="local transport/page manifest",
        )
        metadata = _load_metadata(metadata_raw)
        expected_identity = _load_expected_identity_path(expected_identity_path)
        if any(metadata[field] != expected_identity[field] for field in _IDENTITY_FIELDS):
            raise AppendDiscoveryPollReceiptError(
                "poll metadata differs from the externally retained expected identity"
            )
        ledger_observed_at = datetime.now(UTC)
        sequence = len(receipts)
        previous_sha256 = (
            GENESIS_PREVIOUS_RECEIPT_SHA256
            if not receipts
            else receipts[-1].receipt_sha256
        )
        source_updated_at = metadata["source_updated_at"]
        try:
            receipt = build_discovery_poll_receipt(
                ledger_id=metadata["ledger_id"],
                source_id=metadata["source_id"],
                city_id=metadata["city_id"],
                source_registration_sha256=metadata["source_registration_sha256"],
                poll_sequence=sequence,
                previous_receipt_sha256=previous_sha256,
                query_sha256=metadata["query_sha256"],
                poll_interval_sha256=metadata["poll_interval_sha256"],
                requested_window_sha256=metadata["requested_window_sha256"],
                started_at=parse_discovery_poll_utc_timestamp(
                    metadata["started_at"], name="metadata started_at"
                ),
                completed_at=parse_discovery_poll_utc_timestamp(
                    metadata["completed_at"], name="metadata completed_at"
                ),
                retrieved_at=parse_discovery_poll_utc_timestamp(
                    metadata["retrieved_at"], name="metadata retrieved_at"
                ),
                ledger_observed_at=ledger_observed_at,
                source_updated_at=(
                    None
                    if source_updated_at is None
                    else parse_discovery_poll_utc_timestamp(
                        source_updated_at, name="metadata source_updated_at"
                    )
                ),
                status=_status(metadata["status"]),
                http_status_code=metadata["http_status_code"],
                page_count=metadata["page_count"],
                row_count=metadata["row_count"],
                pagination_complete=metadata["pagination_complete"],
                raw_response_bytes=response_raw,
                source_schema_sha256=metadata["source_schema_sha256"],
                schema_conformance=_schema_conformance(metadata["schema_conformance"]),
                parser_sha256=metadata["parser_sha256"],
                clock_provenance_sha256=metadata["clock_provenance_sha256"],
                transport_manifest_sha256=hashlib.sha256(
                    transport_manifest_raw
                ).hexdigest(),
                failure_detail_sha256=metadata["failure_detail_sha256"],
            )
            extended_raw = existing_raw + receipt.canonical_json_bytes()
            load_unanchored_discovery_poll_ledger_jsonl(extended_raw)
            new_manifest = build_discovery_poll_ledger_manifest(extended_raw)
        except (DiscoveryPollLedgerError, TypeError) as exc:
            raise AppendDiscoveryPollReceiptError(
                "new receipt or extended ledger is invalid"
            ) from exc

        new_manifest_raw = new_manifest.canonical_json_bytes()
        try:
            _publish_new_manifest_exclusive(new_manifest_path, new_manifest_raw)
        except AppendDiscoveryPollReceiptError:
            raise
        except OSError as exc:
            raise AppendDiscoveryPollReceiptError(
                "new manifest publication failed before ledger replacement"
            ) from exc
        try:
            _atomic_publish_ledger(ledger_path, extended_raw)
        except OSError as exc:
            raise AppendDiscoveryPollReceiptError(
                "ledger replacement failed; old anchor remains and new manifest is orphaned"
            ) from exc
        published_raw = _read_bounded_regular(
            ledger_path,
            maximum=MAX_LEDGER_JSONL_BYTES,
            name="published ledger JSONL",
        )
        published_manifest = load_discovery_poll_ledger_manifest(
            _read_bounded_regular(
                new_manifest_path,
                maximum=MAX_MANIFEST_CANONICAL_BYTES,
                name="published new manifest",
            )
        )
        try:
            validate_discovery_poll_ledger_jsonl(
                published_raw,
                expected_manifest=published_manifest,
            )
        except DiscoveryPollLedgerError as exc:
            raise AppendDiscoveryPollReceiptError(
                "published ledger generation failed exact readback"
            ) from exc
        return new_manifest_raw


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "The new manifest path must be unused. NEVER redirect stdout to any argument "
            "path (--ledger, --response, --metadata, --transport-manifest, "
            "--expected-manifest, --expected-identity, or --new-manifest): a shell truncates "
            "its target before this program starts, and this program cannot recover that "
            "truncated file. If a stdout copy is retained, use a new, independent path. The "
            "expected manifest is the recovery anchor for the old generation."
        ),
    )
    parser.add_argument("--ledger", required=True, type=Path, help="JSONL generation path")
    parser.add_argument(
        "--response",
        required=True,
        type=Path,
        help="exact local response-body bundle (HTTP headers excluded)",
    )
    parser.add_argument(
        "--metadata", required=True, type=Path, help="exact canonical acquisition metadata"
    )
    parser.add_argument(
        "--transport-manifest",
        required=True,
        type=Path,
        help="exact local per-page request/status/header/cursor/body binding artifact",
    )
    parser.add_argument(
        "--expected-manifest",
        required=True,
        type=Path,
        help="external anchor for the current generation, including empty genesis",
    )
    parser.add_argument(
        "--expected-identity",
        required=True,
        type=Path,
        help="externally retained city/source/query/interval identity",
    )
    parser.add_argument(
        "--new-manifest",
        required=True,
        type=Path,
        help="unused path for the new generation anchor; never the old anchor",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    manifest_raw = append_local_discovery_poll_receipt(
        ledger_path=arguments.ledger,
        response_path=arguments.response,
        metadata_path=arguments.metadata,
        transport_manifest_path=arguments.transport_manifest,
        expected_manifest_path=arguments.expected_manifest,
        expected_identity_path=arguments.expected_identity,
        new_manifest_path=arguments.new_manifest,
    )
    sys.stdout.buffer.write(manifest_raw)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AppendDiscoveryPollReceiptError as error:
        raise SystemExit(f"discovery poll append failed: {error}") from error
