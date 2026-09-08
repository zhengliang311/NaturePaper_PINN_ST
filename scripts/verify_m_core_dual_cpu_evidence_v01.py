"""Verify and compare two-host M-Core road-traffic model evidence.

The verifier accepts one source-archive origin record, the corresponding ZIP,
and independent CPU1/CPU2 evidence directories.  It validates canonical JSON,
all byte inventories, the source snapshot, and every available campaign
receipt before assigning one deliberately narrow cross-host classification.

The resulting hashes detect accidental byte changes.  They do not establish
who ran a command, which physical machine ran it, or empirical/causal validity
for an urban road-traffic system.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import re
import stat
import sys
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
while os.fspath(ROOT) in sys.path:
    sys.path.remove(os.fspath(ROOT))
sys.path.insert(0, os.fspath(ROOT))

from scripts import run_m_core_finite_amplitude_v01 as campaign_runner  # noqa: E402

_HEX64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_HEX_OBJECT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", re.ASCII)
_WINDOWS_ABSOLUTE = re.compile(r"[A-Za-z]:/", re.ASCII)
_REPARSE_ATTRIBUTE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_MANIFEST_NAME = "host_manifest.json"
_RUNS = (
    ("cpu1", "r1", "cpu1_r1", 1),
    ("cpu1", "r2", "cpu1_r2", 2),
    ("cpu2", "r1", "cpu2_r1", 1),
    ("cpu2", "r2", "cpu2_r2", 2),
)
_CLASS_EQUAL_COMPLETE = "CROSS_HOST_REPORT_BYTES_EQUAL_COMPATIBILITY_OBSERVATION"
_CLASS_NUMERICAL = "CROSS_HOST_NUMERICAL_SENSITIVITY"
_CLASS_EQUAL_INCOMPLETE = "EQUAL_INCOMPLETE_FAILURE_REPORTS"
_CLASS_OTHER = "NONNUMERICAL_OR_INCOMPLETE_DIVERGENCE"
_DERIVED_DIGEST_KEYS = frozenset(
    {"report_content_sha256", "evidence_content_sha256", "record_sha256"}
)


class EvidenceValidationError(RuntimeError):
    """Returned evidence failed a structural or byte-integrity check."""


@dataclass(frozen=True, slots=True)
class _Origin:
    document_small: dict[str, Any]
    record_bytes: bytes
    record_sha256: str
    archive_sha256: str
    archive_size: int
    source_commit: str
    source_tree: str
    regular_members: dict[str, tuple[int, str]]
    all_members: dict[str, tuple[str, int, str]]
    archive_member_count: int


@dataclass(frozen=True, slots=True)
class _Run:
    host_role: str
    slot: str
    run_label: str
    repeat_index: int
    exit_code: int | None
    report_bytes: bytes | None
    receipt_bytes: bytes | None
    receipt: dict[str, Any] | None

    @property
    def complete(self) -> bool:
        return bool(
            self.receipt is not None and self.receipt["result"]["report_execution_complete"] is True
        )


@dataclass(frozen=True, slots=True)
class _Host:
    role: str
    manifest_bytes: bytes
    manifest_sha256: str
    manifest_self_hash: str
    runs: tuple[_Run, _Run]


def _canonical_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _reject_constant(token: str) -> None:
    raise EvidenceValidationError(f"non-finite JSON token is forbidden: {token}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceValidationError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _strict_document_bytes(payload: bytes, *, name: str) -> dict[str, Any]:
    if payload.startswith(b"\xef\xbb\xbf"):
        raise EvidenceValidationError(f"{name} must not contain a UTF-8 BOM")
    try:
        text = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise EvidenceValidationError(f"{name} is not strict UTF-8") from exc
    try:
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except EvidenceValidationError:
        raise
    except (json.JSONDecodeError, ValueError) as exc:
        raise EvidenceValidationError(f"{name} is not valid strict JSON") from exc
    if type(value) is not dict:
        raise EvidenceValidationError(f"{name} root must be an exact JSON object")
    try:
        canonical = _canonical_bytes(value)
    except (TypeError, ValueError) as exc:
        raise EvidenceValidationError(f"{name} is not finite canonical JSON") from exc
    if canonical != payload:
        raise EvidenceValidationError(
            f"{name} must be canonical UTF-8 JSON with exactly one terminal LF"
        )
    return value


def _exact_object(value: object, *, keys: set[str], name: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise EvidenceValidationError(f"{name} must be an exact object")
    if set(value) != keys:
        raise EvidenceValidationError(
            f"{name} keys differ; missing={sorted(keys - set(value))!r}, "
            f"extra={sorted(set(value) - keys)!r}"
        )
    return value


def _exact_text(value: object, *, name: str, allow_empty: bool = False) -> str:
    if type(value) is not str or (not value and not allow_empty):
        raise EvidenceValidationError(f"{name} must be an exact non-empty string")
    return value


def _exact_bool(value: object, *, name: str) -> bool:
    if type(value) is not bool:
        raise EvidenceValidationError(f"{name} must be an exact boolean")
    return value


def _exact_int(value: object, *, name: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise EvidenceValidationError(f"{name} must be an exact integer >= {minimum}")
    return value


def _exact_digest(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX64.fullmatch(value) is None:
        raise EvidenceValidationError(f"{name} must be a lowercase SHA-256 digest")
    return value


def _exact_object_id(value: object, *, name: str) -> str:
    if type(value) is not str or _HEX_OBJECT.fullmatch(value) is None:
        raise EvidenceValidationError(f"{name} must be a lowercase Git object ID")
    return value


def _safe_relative(value: object, *, name: str, directory: bool = False) -> str:
    raw = _exact_text(value, name=name)
    if "\\" in raw or raw.startswith("/") or _WINDOWS_ABSOLUTE.match(raw):
        raise EvidenceValidationError(f"{name} is not a portable relative path")
    normalized = raw[:-1] if directory and raw.endswith("/") else raw
    if directory != raw.endswith("/"):
        raise EvidenceValidationError(f"{name} has the wrong directory suffix")
    parts = normalized.split("/")
    if (
        not normalized
        or any(part in {"", ".", ".."} or ":" in part for part in parts)
        or any(ord(character) < 32 or ord(character) == 127 for character in raw)
        or PurePosixPath(normalized).as_posix() != normalized
    ):
        raise EvidenceValidationError(f"{name} is not a canonical relative POSIX path")
    return raw


def _is_reparse(file_stat: os.stat_result) -> bool:
    return bool(getattr(file_stat, "st_file_attributes", 0) & _REPARSE_ATTRIBUTE)


def _inside(parent: Path, child: Path) -> bool:
    try:
        child.relative_to(parent)
    except ValueError:
        return False
    return True


def _regular_file_bytes(path: Path, *, name: str, reject_hardlink: bool = True) -> bytes:
    try:
        file_stat = path.lstat()
    except OSError as exc:
        raise EvidenceValidationError(f"cannot inspect {name}") from exc
    if (
        not stat.S_ISREG(file_stat.st_mode)
        or stat.S_ISLNK(file_stat.st_mode)
        or _is_reparse(file_stat)
        or (reject_hardlink and file_stat.st_nlink != 1)
    ):
        raise EvidenceValidationError(f"{name} must be one non-link, non-reparse regular file")
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise EvidenceValidationError(f"cannot read {name}") from exc
    try:
        after = path.lstat()
    except OSError as exc:
        raise EvidenceValidationError(f"cannot re-inspect {name}") from exc
    if (file_stat.st_dev, file_stat.st_ino, file_stat.st_size, file_stat.st_mtime_ns) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
    ) or after.st_size != len(payload):
        raise EvidenceValidationError(f"{name} changed while it was being read")
    return payload


def _bind_local_validation_sources(origin: _Origin) -> dict[str, Any]:
    """Bind locally imported project validation code to the source archive."""

    candidates = {Path(__file__).resolve(), Path(campaign_runner.__file__).resolve()}
    for module_name, module in tuple(sys.modules.items()):
        if module_name != "cascade_pinn" and not module_name.startswith("cascade_pinn."):
            continue
        raw_path = getattr(module, "__file__", None)
        if type(raw_path) is str:
            candidates.add(Path(raw_path).resolve())
    candidates.add(
        ROOT / "configs" / "mechanisms" / "m_core_finite_amplitude_development_v0.1.json"
    )

    observations: list[dict[str, object]] = []
    for path in sorted(candidates, key=os.fspath):
        resolved = path.resolve(strict=True)
        if not _inside(ROOT, resolved):
            raise EvidenceValidationError("a project validation source resolved outside the root")
        relative = resolved.relative_to(ROOT).as_posix()
        expected = origin.regular_members.get(relative)
        if expected is None:
            raise EvidenceValidationError(
                f"local validation source is absent from the source archive: {relative!r}"
            )
        payload = _regular_file_bytes(resolved, name=f"local validation source {relative!r}")
        observed = (len(payload), _sha256(payload))
        if observed != expected:
            raise EvidenceValidationError(
                f"local validation source differs from the source archive: {relative!r}"
            )
        observations.append(
            {
                "relative_path": relative,
                "byte_count": observed[0],
                "sha256": observed[1],
            }
        )
    return {"file_count": len(observations), "files": observations}


def _validate_self_hash(document: dict[str, Any], *, field: str, name: str) -> str:
    digest = _exact_digest(document.get(field), name=f"{name}.{field}")
    body = dict(document)
    del body[field]
    if _sha256(_canonical_bytes(body)) != digest:
        raise EvidenceValidationError(f"{name} self-hash mismatch")
    return digest


def _validate_byte_observation(
    value: object, *, name: str, path_key: str = "path"
) -> dict[str, Any]:
    observation = _exact_object(
        value,
        keys={path_key, "byte_count", "sha256"},
        name=name,
    )
    _exact_text(observation[path_key], name=f"{name}.{path_key}")
    _exact_int(observation["byte_count"], name=f"{name}.byte_count")
    _exact_digest(observation["sha256"], name=f"{name}.sha256")
    return observation


def _validate_origin_document(document: dict[str, Any], payload: bytes) -> _Origin:
    root = _exact_object(
        document,
        keys={
            "schema_version",
            "purpose",
            "status",
            "source",
            "checksum_preflight",
            "verified_inputs",
            "creation",
            "archive",
            "integrity_scope",
            "record_content_sha256",
        },
        name="origin_record",
    )
    if (
        root["schema_version"] != "0.1.0"
        or root["purpose"] != "m_core_urban_road_traffic_model_source_archive_origin"
        or root["status"] != "SOURCE_ARCHIVE_CREATED_AND_AUDITED"
    ):
        raise EvidenceValidationError("origin record identity/status drifted")
    self_hash = _validate_self_hash(root, field="record_content_sha256", name="origin_record")

    source = _exact_object(
        root["source"],
        keys={
            "requested_revision",
            "head_commit",
            "head_tree",
            "clean_head_required",
            "regular_file_count",
        },
        name="origin_record.source",
    )
    if source["requested_revision"] != "HEAD" or source["clean_head_required"] is not True:
        raise EvidenceValidationError("origin source is not a clean committed HEAD snapshot")
    commit = _exact_object_id(source["head_commit"], name="origin source commit")
    tree = _exact_object_id(source["head_tree"], name="origin source tree")
    regular_file_count = _exact_int(
        source["regular_file_count"], name="origin source regular_file_count"
    )

    preflight = _exact_object(
        root["checksum_preflight"],
        keys={
            "arguments",
            "started_at_utc",
            "finished_at_utc",
            "exit_code",
            "stdout_byte_count",
            "stdout_sha256",
            "stdout_base64",
            "stderr_byte_count",
            "stderr_sha256",
            "stderr_base64",
        },
        name="origin_record.checksum_preflight",
    )
    if (
        type(preflight["arguments"]) is not list
        or not preflight["arguments"]
        or any(type(item) is not str for item in preflight["arguments"])
    ):
        raise EvidenceValidationError("origin checksum arguments are invalid")
    _exact_text(preflight["started_at_utc"], name="origin checksum start")
    _exact_text(preflight["finished_at_utc"], name="origin checksum finish")
    if type(preflight["exit_code"]) is not int or preflight["exit_code"] != 0:
        raise EvidenceValidationError("origin checksum preflight did not exit zero")
    import base64
    import binascii

    for stream in ("stdout", "stderr"):
        count = _exact_int(preflight[f"{stream}_byte_count"], name=f"origin {stream} size")
        digest = _exact_digest(preflight[f"{stream}_sha256"], name=f"origin {stream} SHA")
        encoded = _exact_text(
            preflight[f"{stream}_base64"], name=f"origin {stream} base64", allow_empty=True
        )
        try:
            decoded = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise EvidenceValidationError(f"origin {stream} is not canonical base64") from exc
        if base64.b64encode(decoded).decode("ascii") != encoded:
            raise EvidenceValidationError(f"origin {stream} base64 is not canonical")
        if len(decoded) != count or _sha256(decoded) != digest:
            raise EvidenceValidationError(f"origin {stream} bytes disagree with metadata")
    arguments = preflight["arguments"]
    tracked_policy_positions = [
        index for index, value in enumerate(arguments) if value == "--tracked-policy"
    ]
    if (
        len(tracked_policy_positions) != 1
        or tracked_policy_positions[0] + 1 >= len(arguments)
        or arguments[tracked_policy_positions[0] + 1] != "head"
    ):
        raise EvidenceValidationError("origin checksum preflight is not tracked-policy=head")

    verified = _exact_object(
        root["verified_inputs"], keys={"manifest", "verifier"}, name="origin verified_inputs"
    )
    for key in ("manifest", "verifier"):
        observation = _validate_byte_observation(
            verified[key], name=f"origin verified_inputs.{key}"
        )
        _safe_relative(observation["path"], name=f"origin verified_inputs.{key}.path")

    creation = _exact_object(
        root["creation"],
        keys={
            "archive_format",
            "git_arguments",
            "git_executable",
            "git_executable_byte_count",
            "git_executable_sha256",
            "repository_root",
            "archive_output",
            "origin_record_output",
            "started_at_utc",
            "finished_at_utc",
        },
        name="origin creation",
    )
    if creation["archive_format"] != "zip":
        raise EvidenceValidationError("origin archive format is not ZIP")
    if creation["git_arguments"] != ["archive", "--format=zip", commit]:
        raise EvidenceValidationError("origin Git archive arguments drifted")
    for key in (
        "git_executable",
        "repository_root",
        "archive_output",
        "origin_record_output",
        "started_at_utc",
        "finished_at_utc",
    ):
        _exact_text(creation[key], name=f"origin creation.{key}")
    _exact_int(creation["git_executable_byte_count"], name="origin Git executable size")
    _exact_digest(creation["git_executable_sha256"], name="origin Git executable SHA")

    archive = _exact_object(
        root["archive"],
        keys={
            "byte_count",
            "sha256",
            "member_count",
            "regular_file_member_count",
            "directory_member_count",
            "members",
        },
        name="origin archive",
    )
    archive_size = _exact_int(archive["byte_count"], name="origin archive size")
    archive_sha256 = _exact_digest(archive["sha256"], name="origin archive SHA")
    member_count = _exact_int(archive["member_count"], name="origin archive member count")
    regular_count = _exact_int(
        archive["regular_file_member_count"], name="origin regular member count"
    )
    directory_count = _exact_int(
        archive["directory_member_count"], name="origin directory member count"
    )
    members = archive["members"]
    if type(members) is not list or len(members) != member_count:
        raise EvidenceValidationError("origin archive member roster/count disagree")
    if member_count != regular_count + directory_count or regular_count != regular_file_count:
        raise EvidenceValidationError("origin source and archive member counts disagree")
    seen: set[str] = set()
    regular: dict[str, tuple[int, str]] = {}
    all_members: dict[str, tuple[str, int, str]] = {}
    observed_directory_count = 0
    for index, raw in enumerate(members):
        member = _exact_object(
            raw,
            keys={"path", "kind", "size", "content_sha256"},
            name=f"origin archive member[{index}]",
        )
        if member["kind"] not in {"regular_file", "directory"}:
            raise EvidenceValidationError("origin archive member kind is invalid")
        is_directory = member["kind"] == "directory"
        member_path = _safe_relative(
            member["path"], name=f"origin archive member[{index}].path", directory=is_directory
        )
        if member_path in seen:
            raise EvidenceValidationError(f"duplicate origin archive member: {member_path!r}")
        seen.add(member_path)
        size = _exact_int(member["size"], name=f"origin archive member[{index}].size")
        digest = _exact_digest(
            member["content_sha256"], name=f"origin archive member[{index}].content_sha256"
        )
        if is_directory:
            observed_directory_count += 1
            if size != 0 or digest != _sha256(b""):
                raise EvidenceValidationError("origin ZIP directory must have empty content")
        else:
            regular[member_path] = (size, digest)
        all_members[member_path] = (member["kind"], size, digest)
    if len(regular) != regular_count or observed_directory_count != directory_count:
        raise EvidenceValidationError("origin archive member kinds/counts disagree")

    integrity = _exact_object(
        root["integrity_scope"],
        keys={
            "record_self_hash_role",
            "record_self_hash_preimage",
            "archive_execution_proven",
            "compute_host_identity_proven",
            "empirical_or_causal_road_traffic_claim_proven",
        },
        name="origin integrity_scope",
    )
    if integrity != {
        "record_self_hash_role": "accidental_byte_change_detection_only",
        "record_self_hash_preimage": (
            "canonical_json_without_record_content_sha256_with_terminal_lf"
        ),
        "archive_execution_proven": False,
        "compute_host_identity_proven": False,
        "empirical_or_causal_road_traffic_claim_proven": False,
    }:
        raise EvidenceValidationError("origin integrity scope overstates what hashes prove")

    return _Origin(
        {
            "record_content_sha256": self_hash,
            "archive_sha256": archive_sha256,
            "source_commit": commit,
            "source_tree": tree,
        },
        payload,
        _sha256(payload),
        archive_sha256,
        archive_size,
        commit,
        tree,
        regular,
        all_members,
        member_count,
    )


def _validate_zip(payload: bytes, *, origin: _Origin) -> None:
    if len(payload) != origin.archive_size or _sha256(payload) != origin.archive_sha256:
        raise EvidenceValidationError("source archive bytes/SHA differ from origin record")
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload), mode="r")
    except zipfile.BadZipFile as exc:
        raise EvidenceValidationError("source archive is not a readable ZIP") from exc
    observed: dict[str, tuple[str, int, str]] = {}
    member_count = 0
    with archive:
        for info in archive.infolist():
            member_count += 1
            is_directory = info.is_dir()
            member_path = _safe_relative(
                info.filename, name="source ZIP member path", directory=is_directory
            )
            if member_path in observed:
                raise EvidenceValidationError(f"duplicate source ZIP member: {member_path!r}")
            if info.flag_bits & 0x1:
                raise EvidenceValidationError(f"encrypted source ZIP member: {member_path!r}")
            unix_mode = (info.external_attr >> 16) & 0xFFFF
            if unix_mode:
                expected_type = stat.S_IFDIR if is_directory else stat.S_IFREG
                if stat.S_IFMT(unix_mode) not in {0, expected_type}:
                    raise EvidenceValidationError(
                        f"source ZIP member is a link or special entry: {member_path!r}"
                    )
            try:
                member_payload = archive.read(info)
            except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
                raise EvidenceValidationError(
                    f"cannot read source ZIP member: {member_path!r}"
                ) from exc
            if len(member_payload) != info.file_size:
                raise EvidenceValidationError("source ZIP member size metadata disagrees")
            kind = "directory" if is_directory else "regular_file"
            observed[member_path] = (kind, len(member_payload), _sha256(member_payload))
    if member_count != origin.archive_member_count:
        raise EvidenceValidationError("source ZIP member count differs from origin")
    if observed != origin.all_members:
        raise EvidenceValidationError("source ZIP member roster/content differs from origin")


def _scan_evidence_tree(root: Path, *, host_role: str) -> dict[str, bytes]:
    try:
        root_stat = root.lstat()
    except OSError as exc:
        raise EvidenceValidationError(f"cannot inspect {host_role} evidence root") from exc
    if (
        not stat.S_ISDIR(root_stat.st_mode)
        or stat.S_ISLNK(root_stat.st_mode)
        or _is_reparse(root_stat)
    ):
        raise EvidenceValidationError(
            f"{host_role} evidence root must be a non-link, non-reparse directory"
        )
    observed: dict[str, bytes] = {}

    def visit(directory: Path, prefix: str) -> None:
        try:
            entries = sorted(os.scandir(directory), key=lambda item: item.name)
        except OSError as exc:
            raise EvidenceValidationError(
                f"cannot enumerate {host_role} evidence directory"
            ) from exc
        for entry in entries:
            if "/" in entry.name or "\\" in entry.name:
                raise EvidenceValidationError("evidence filename contains a path separator")
            relative = f"{prefix}/{entry.name}" if prefix else entry.name
            _safe_relative(relative, name=f"{host_role} evidence path")
            item_path = Path(entry.path)
            try:
                # A freshly created file can transiently report st_nlink=0
                # through DirEntry.stat on Windows.  The path-level stat is
                # the stable observation retained for the link-count check.
                item_stat = item_path.stat(follow_symlinks=False)
            except OSError as exc:
                raise EvidenceValidationError(
                    f"cannot inspect {host_role} evidence entry {relative!r}"
                ) from exc
            if entry.is_symlink() or stat.S_ISLNK(item_stat.st_mode) or _is_reparse(item_stat):
                raise EvidenceValidationError(
                    f"{host_role} evidence contains a link/reparse entry: {relative!r}"
                )
            if stat.S_ISDIR(item_stat.st_mode):
                visit(item_path, relative)
            elif stat.S_ISREG(item_stat.st_mode):
                if item_stat.st_nlink != 1:
                    raise EvidenceValidationError(
                        f"{host_role} evidence contains a hard-linked file: {relative!r}"
                    )
                observed[relative] = _regular_file_bytes(
                    item_path, name=f"{host_role} evidence file {relative!r}"
                )
            else:
                raise EvidenceValidationError(
                    f"{host_role} evidence contains a special entry: {relative!r}"
                )

    visit(root, "")
    return observed


def _present_file_observation(value: object, *, name: str) -> dict[str, Any]:
    observation = _exact_object(
        value,
        keys={"relative_path", "role", "byte_count", "sha256"},
        name=name,
    )
    _safe_relative(observation["relative_path"], name=f"{name}.relative_path")
    _exact_text(observation["role"], name=f"{name}.role")
    _exact_int(observation["byte_count"], name=f"{name}.byte_count")
    _exact_digest(observation["sha256"], name=f"{name}.sha256")
    return observation


def _missing_file_observation(value: object, *, name: str) -> dict[str, Any]:
    observation = _exact_object(
        value,
        keys={"relative_path", "role", "present"},
        name=name,
    )
    _safe_relative(observation["relative_path"], name=f"{name}.relative_path")
    _exact_text(observation["role"], name=f"{name}.role")
    if observation["present"] is not False:
        raise EvidenceValidationError(f"{name}.present must be exact false")
    return observation


def _is_missing_observation(value: object) -> bool:
    return type(value) is dict and set(value) == {"relative_path", "role", "present"}


def _assert_observed_file(
    observation: dict[str, Any],
    *,
    files: Mapping[str, bytes],
    inventory: Mapping[str, dict[str, Any]],
    name: str,
) -> bytes:
    relative = observation["relative_path"]
    if relative not in inventory or inventory[relative] != observation:
        raise EvidenceValidationError(f"{name} does not exactly match host inventory")
    try:
        payload = files[relative]
    except KeyError as exc:
        raise EvidenceValidationError(f"{name} file is absent from evidence tree") from exc
    if len(payload) != observation["byte_count"] or _sha256(payload) != observation["sha256"]:
        raise EvidenceValidationError(f"{name} byte count/SHA mismatch")
    return payload


def _validate_process(
    value: object,
    *,
    files: Mapping[str, bytes],
    inventory: Mapping[str, dict[str, Any]],
    name: str,
) -> int:
    process = _exact_object(
        value,
        keys={
            "arguments",
            "started_at_utc",
            "finished_at_utc",
            "exit_code",
            "stdout",
            "stderr",
        },
        name=name,
    )
    arguments = process["arguments"]
    if (
        type(arguments) is not list
        or not arguments
        or any(type(item) is not str for item in arguments)
    ):
        raise EvidenceValidationError(f"{name}.arguments must be a non-empty string list")
    _exact_text(process["started_at_utc"], name=f"{name}.started_at_utc")
    _exact_text(process["finished_at_utc"], name=f"{name}.finished_at_utc")
    exit_code = process["exit_code"]
    if type(exit_code) is not int:
        raise EvidenceValidationError(f"{name}.exit_code must be an exact integer")
    for stream in ("stdout", "stderr"):
        observation = _present_file_observation(process[stream], name=f"{name}.{stream}")
        _assert_observed_file(
            observation,
            files=files,
            inventory=inventory,
            name=f"{name}.{stream}",
        )
    return exit_code


def _validate_attempt(
    value: object,
    *,
    host_role: str,
    slot: str,
    run_label: str,
    repeat_index: int,
    files: Mapping[str, bytes],
    inventory: Mapping[str, dict[str, Any]],
    origin: _Origin,
    configuration_sha256: str,
) -> _Run:
    name = f"{host_role} commands.{slot}"
    attempt = _exact_object(
        value,
        keys={
            "started",
            "repeat_index",
            "run_label",
            "arguments",
            "started_at_utc",
            "finished_at_utc",
            "exit_code",
            "stdout",
            "stderr",
            "report",
            "receipt",
        },
        name=name,
    )
    if attempt["repeat_index"] != repeat_index or type(attempt["repeat_index"]) is not int:
        raise EvidenceValidationError(f"{name} repeat index drifted")
    if attempt["run_label"] != run_label:
        raise EvidenceValidationError(f"{name} run label drifted")
    started = _exact_bool(attempt["started"], name=f"{name}.started")
    if not started:
        if (
            attempt["arguments"] != []
            or attempt["started_at_utc"] is not None
            or attempt["finished_at_utc"] is not None
            or attempt["exit_code"] is not None
        ):
            raise EvidenceValidationError(f"{name} unstarted process fields are not null/empty")
        for key in ("stdout", "stderr", "report", "receipt"):
            _missing_file_observation(attempt[key], name=f"{name}.{key}")
            if attempt[key]["relative_path"] in files:
                raise EvidenceValidationError(f"{name}.{key} claims missing but file exists")
        return _Run(host_role, slot, run_label, repeat_index, None, None, None, None)

    process_view = {
        key: attempt[key]
        for key in (
            "arguments",
            "started_at_utc",
            "finished_at_utc",
            "exit_code",
            "stdout",
            "stderr",
        )
    }
    exit_code = _validate_process(process_view, files=files, inventory=inventory, name=name)
    report_missing = _is_missing_observation(attempt["report"])
    receipt_missing = _is_missing_observation(attempt["receipt"])
    if report_missing != receipt_missing:
        raise EvidenceValidationError(f"{name} report/receipt presence differs")
    if report_missing:
        for key in ("report", "receipt"):
            missing = _missing_file_observation(attempt[key], name=f"{name}.{key}")
            if missing["relative_path"] in files:
                raise EvidenceValidationError(f"{name}.{key} claims missing but file exists")
        if exit_code != 1:
            raise EvidenceValidationError(
                f"{name} without report/receipt must retain execution-failure exit code 1"
            )
        return _Run(host_role, slot, run_label, repeat_index, exit_code, None, None, None)

    report_observation = _present_file_observation(attempt["report"], name=f"{name}.report")
    receipt_observation = _present_file_observation(attempt["receipt"], name=f"{name}.receipt")
    report_bytes = _assert_observed_file(
        report_observation,
        files=files,
        inventory=inventory,
        name=f"{name}.report",
    )
    receipt_bytes = _assert_observed_file(
        receipt_observation,
        files=files,
        inventory=inventory,
        name=f"{name}.receipt",
    )
    expected_identity: dict[str, object] = {
        "run_label": run_label,
        "repeat_index": repeat_index,
        "source_archive_sha256": origin.archive_sha256,
        "source_commit": origin.source_commit,
        "source_tree": origin.source_tree,
        "configuration_sha256": configuration_sha256,
    }
    try:
        receipt = campaign_runner.validate_receipt_bytes(
            receipt_bytes,
            report_bytes,
            expected_run_identity=expected_identity,
            perform_numerical_replay=False,
        )
    except Exception as exc:
        raise EvidenceValidationError(f"{name} report/receipt validation failed") from exc
    result = _exact_object(
        receipt["result"],
        keys={
            "report_execution_complete",
            "report_file_sha256",
            "report_content_sha256",
            "status",
            "scheduled_simulation_count",
            "simulation_error_count",
            "scheduled_measurement_count",
            "measurement_error_count",
            "summary",
        },
        name=f"{name} receipt.result",
    )
    complete = _exact_bool(result["report_execution_complete"], name=f"{name} report completion")
    simulation_errors = _exact_int(
        result["simulation_error_count"], name=f"{name} simulation error count"
    )
    measurement_errors = _exact_int(
        result["measurement_error_count"], name=f"{name} measurement error count"
    )
    _exact_int(result["scheduled_simulation_count"], name=f"{name} scheduled simulation count")
    _exact_int(result["scheduled_measurement_count"], name=f"{name} scheduled measurement count")
    if complete:
        if exit_code != 0 or simulation_errors != 0 or measurement_errors != 0:
            raise EvidenceValidationError(
                f"{name} complete report conflicts with process exit/error counts"
            )
    elif exit_code != 2:
        raise EvidenceValidationError(
            f"{name} retained incomplete report must have process exit code 2"
        )
    return _Run(
        host_role,
        slot,
        run_label,
        repeat_index,
        exit_code,
        report_bytes,
        receipt_bytes,
        receipt,
    )


def _inventory_map(
    value: object, *, files: Mapping[str, bytes], host_role: str
) -> dict[str, dict[str, Any]]:
    if type(value) is not list:
        raise EvidenceValidationError(f"{host_role} artifact_inventory must be an exact list")
    inventory: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for index, raw in enumerate(value):
        observation = _present_file_observation(
            raw, name=f"{host_role} artifact_inventory[{index}]"
        )
        relative = observation["relative_path"]
        if relative == _MANIFEST_NAME or relative in inventory:
            raise EvidenceValidationError(
                f"{host_role} artifact inventory contains a duplicate/reserved path"
            )
        inventory[relative] = observation
        order.append(relative)
    if order != sorted(order):
        raise EvidenceValidationError(f"{host_role} artifact_inventory is not path-sorted")
    expected_paths = set(files) - {_MANIFEST_NAME}
    if set(inventory) != expected_paths:
        raise EvidenceValidationError(
            f"{host_role} evidence files differ from artifact inventory; "
            f"missing={sorted(set(inventory) - expected_paths)!r}, "
            f"extra={sorted(expected_paths - set(inventory))!r}"
        )
    for relative, observation in inventory.items():
        payload = files[relative]
        if len(payload) != observation["byte_count"] or _sha256(payload) != observation["sha256"]:
            raise EvidenceValidationError(
                f"{host_role} inventory byte count/SHA mismatch for {relative!r}"
            )
    return inventory


def _embedded_file_observation(value: object, *, name: str) -> dict[str, Any]:
    observation = _exact_object(
        value,
        keys={"relative_path", "byte_count", "sha256"},
        name=name,
    )
    _safe_relative(observation["relative_path"], name=f"{name}.relative_path")
    _exact_int(observation["byte_count"], name=f"{name}.byte_count")
    _exact_digest(observation["sha256"], name=f"{name}.sha256")
    return observation


def _payload_for_embedded_observation(
    observation: dict[str, Any],
    *,
    files: Mapping[str, bytes],
    inventory: Mapping[str, dict[str, Any]],
    expected_role: str,
    name: str,
) -> bytes:
    relative = observation["relative_path"]
    inventory_row = inventory.get(relative)
    if inventory_row is None or inventory_row["role"] != expected_role:
        raise EvidenceValidationError(f"{name} is absent or has the wrong inventory role")
    if (
        inventory_row["byte_count"] != observation["byte_count"]
        or inventory_row["sha256"] != observation["sha256"]
    ):
        raise EvidenceValidationError(f"{name} differs from its inventory observation")
    payload = files[relative]
    if len(payload) != observation["byte_count"] or _sha256(payload) != observation["sha256"]:
        raise EvidenceValidationError(f"{name} byte count/SHA mismatch")
    return payload


def _require_inventory_payload(
    relative: str,
    *,
    files: Mapping[str, bytes],
    inventory: Mapping[str, dict[str, Any]],
    expected_role: str,
    name: str,
) -> bytes:
    row = inventory.get(relative)
    if row is None or row["role"] != expected_role:
        raise EvidenceValidationError(f"{name} is absent or has the wrong inventory role")
    payload = files[relative]
    if len(payload) != row["byte_count"] or _sha256(payload) != row["sha256"]:
        raise EvidenceValidationError(f"{name} byte count/SHA mismatch")
    return payload


def _validate_source_archive_observation(value: object, *, origin: _Origin) -> dict[str, Any]:
    observation = _exact_object(
        value,
        keys={
            "schema_version",
            "status",
            "source_archive_path",
            "observed_archive_byte_count",
            "observed_archive_sha256",
            "expected_archive_sha256",
            "archive_matches_expected_sha256",
            "archive_member_count",
            "archive_regular_file_count",
            "extracted_regular_file_count",
            "extracted_tree_matches_archive",
            "archive_members",
            "integrity_scope",
        },
        name="source_archive_observation",
    )
    if (
        observation["schema_version"] != "0.1.0"
        or observation["status"] != "PASS"
        or observation["integrity_scope"] != "byte_integrity_and_extracted_tree_identity_only"
    ):
        raise EvidenceValidationError("host source-archive observation did not pass")
    _exact_text(observation["source_archive_path"], name="source archive observed path")
    if (
        type(observation["observed_archive_byte_count"]) is not int
        or observation["observed_archive_byte_count"] != origin.archive_size
        or observation["observed_archive_sha256"] != origin.archive_sha256
        or observation["expected_archive_sha256"] != origin.archive_sha256
        or observation["archive_matches_expected_sha256"] is not True
        or type(observation["archive_member_count"]) is not int
        or observation["archive_member_count"] != origin.archive_member_count
        or type(observation["archive_regular_file_count"]) is not int
        or observation["archive_regular_file_count"] != len(origin.regular_members)
        or type(observation["extracted_regular_file_count"]) is not int
        or observation["extracted_regular_file_count"] != len(origin.regular_members)
        or observation["extracted_tree_matches_archive"] is not True
    ):
        raise EvidenceValidationError("host archive/tree observation differs from origin")
    expected_members = [
        {
            "relative_path": path,
            "kind": kind,
            "byte_count": size,
            "sha256": digest,
        }
        for path, (kind, size, digest) in sorted(origin.all_members.items())
    ]
    if observation["archive_members"] != expected_members:
        raise EvidenceValidationError("host archive member roster differs from origin")
    return observation


def _validate_source_tools(value: object, *, origin: _Origin) -> dict[str, Any]:
    tools = _exact_object(
        value,
        keys={"checksum_verifier", "m_core_runner", "checksum_manifest"},
        name="source_tools",
    )
    expected_paths = {
        "checksum_verifier": "scripts/verify_checksums.py",
        "m_core_runner": "scripts/run_m_core_finite_amplitude_v01.py",
        "checksum_manifest": "checksums.sha256",
    }
    for key, expected_path in expected_paths.items():
        row = _exact_object(
            tools[key],
            keys={"state", "relative_path", "byte_count", "sha256"},
            name=f"source_tools.{key}",
        )
        if row["state"] != "REGULAR_FILE" or row["relative_path"] != expected_path:
            raise EvidenceValidationError(f"source_tools.{key} is not the expected file")
        expected = origin.regular_members.get(expected_path)
        if expected is None or row["byte_count"] != expected[0] or row["sha256"] != expected[1]:
            raise EvidenceValidationError(f"source_tools.{key} differs from origin archive")
    return tools


def _validate_child_environment(value: object) -> None:
    environment = _exact_object(
        value,
        keys={"fixed_values", "removed_names", "python_executable", "interpreter_flags"},
        name="child_environment",
    )
    expected_fixed = {
        "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "PYTHONHASHSEED": "0",
        "PYTHONNOUSERSITE": "1",
    }
    if (
        environment["fixed_values"] != expected_fixed
        or environment["removed_names"] != ["PYTHONHOME", "PYTHONPATH"]
        or environment["interpreter_flags"] != ["-s", "-B"]
    ):
        raise EvidenceValidationError("host child-process environment policy drifted")
    _exact_text(environment["python_executable"], name="child Python executable")


def _flag_value(arguments: list[str], flag: str, *, name: str) -> str:
    positions = [index for index, value in enumerate(arguments) if value == flag]
    if len(positions) != 1 or positions[0] + 1 >= len(arguments):
        raise EvidenceValidationError(f"{name} must contain exactly one {flag}")
    value = arguments[positions[0] + 1]
    if type(value) is not str or not value:
        raise EvidenceValidationError(f"{name} has an invalid value for {flag}")
    return value


def _validate_process_record(
    value: object,
    *,
    expected_process_role: str,
    metadata_relative: str,
    metadata_role: str,
    stdout_role: str,
    stderr_role: str,
    files: Mapping[str, bytes],
    inventory: Mapping[str, dict[str, Any]],
    name: str,
) -> dict[str, Any]:
    process = _exact_object(
        value,
        keys={
            "schema_version",
            "process_role",
            "arguments",
            "working_directory",
            "started_at_utc",
            "finished_at_utc",
            "elapsed_seconds",
            "exit_code",
            "launch_error",
            "input_state_before",
            "input_state_after",
            "stdout",
            "stderr",
            "output_state",
        },
        name=name,
    )
    if process["schema_version"] != "0.1.0" or process["process_role"] != expected_process_role:
        raise EvidenceValidationError(f"{name} identity drifted")
    arguments = process["arguments"]
    if (
        type(arguments) is not list
        or not arguments
        or any(type(item) is not str for item in arguments)
    ):
        raise EvidenceValidationError(f"{name}.arguments must be a non-empty string list")
    for key in ("working_directory", "started_at_utc", "finished_at_utc"):
        _exact_text(process[key], name=f"{name}.{key}")
    elapsed = process["elapsed_seconds"]
    if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
        raise EvidenceValidationError(f"{name}.elapsed_seconds must be finite and non-negative")
    exit_code = process["exit_code"]
    launch_error = process["launch_error"]
    if exit_code is None:
        error = _exact_object(
            launch_error,
            keys={"exception_type", "message"},
            name=f"{name}.launch_error",
        )
        _exact_text(error["exception_type"], name=f"{name}.launch_error.exception_type")
        _exact_text(error["message"], name=f"{name}.launch_error.message")
    elif type(exit_code) is int:
        if launch_error is not None:
            raise EvidenceValidationError(f"{name} has exit_code and launch_error together")
    else:
        raise EvidenceValidationError(f"{name}.exit_code must be exact integer or null")
    for stream, role in (("stdout", stdout_role), ("stderr", stderr_role)):
        observation = _embedded_file_observation(process[stream], name=f"{name}.{stream}")
        _payload_for_embedded_observation(
            observation,
            files=files,
            inventory=inventory,
            expected_role=role,
            name=f"{name}.{stream}",
        )
    if type(process["output_state"]) is not dict:
        raise EvidenceValidationError(f"{name}.output_state must be an exact object")
    for state_name in ("input_state_before", "input_state_after"):
        if type(process[state_name]) is not dict:
            raise EvidenceValidationError(f"{name}.{state_name} must be an exact object")

    metadata_payload = _require_inventory_payload(
        metadata_relative,
        files=files,
        inventory=inventory,
        expected_role=metadata_role,
        name=f"{name} process metadata",
    )
    metadata = _strict_document_bytes(metadata_payload, name=f"{name} process metadata")
    if metadata != process:
        raise EvidenceValidationError(f"{name} embedded process differs from metadata file")
    return process


def _run_output_payload(
    value: object,
    *,
    expected_relative: str,
    expected_role: str,
    files: Mapping[str, bytes],
    inventory: Mapping[str, dict[str, Any]],
    name: str,
) -> bytes | None:
    if type(value) is not dict:
        raise EvidenceValidationError(f"{name} must be an exact object")
    if set(value) == {"state"}:
        if value["state"] != "MISSING":
            raise EvidenceValidationError(f"{name} has an unsupported output state")
        if expected_relative in files or expected_relative in inventory:
            raise EvidenceValidationError(f"{name} says missing but the file exists")
        return None
    row = _exact_object(
        value,
        keys={"state", "relative_path", "byte_count", "sha256"},
        name=name,
    )
    if row["state"] != "REGULAR_FILE" or row["relative_path"] != expected_relative:
        raise EvidenceValidationError(f"{name} does not identify the fixed expected output")
    observation = {
        "relative_path": row["relative_path"],
        "byte_count": row["byte_count"],
        "sha256": row["sha256"],
    }
    _embedded_file_observation(observation, name=name)
    return _payload_for_embedded_observation(
        observation,
        files=files,
        inventory=inventory,
        expected_role=expected_role,
        name=name,
    )


def _validate_actual_run(
    value: object,
    *,
    host_role: str,
    position: int,
    run_label: str,
    repeat_index: int,
    files: Mapping[str, bytes],
    inventory: Mapping[str, dict[str, Any]],
    origin: _Origin,
) -> _Run:
    name = f"{host_role} runs[{position - 1}]"
    run = _exact_object(
        value,
        keys={"run_label", "repeat_index", "process"},
        name=name,
    )
    if (
        run["run_label"] != run_label
        or type(run["repeat_index"]) is not int
        or run["repeat_index"] != repeat_index
    ):
        raise EvidenceValidationError(f"{name} fixed run identity drifted")
    prefix = f"runs/r{position}"
    process = _validate_process_record(
        run["process"],
        expected_process_role=f"m_core_run_{run_label}",
        metadata_relative=f"{prefix}/process.metadata.json",
        metadata_role="run_process_metadata",
        stdout_role="run_stdout",
        stderr_role="run_stderr",
        files=files,
        inventory=inventory,
        name=f"{name}.process",
    )
    arguments = process["arguments"]
    assert type(arguments) is list
    expected_flags = {
        "--source-archive-sha256": origin.archive_sha256,
        "--source-commit": origin.source_commit,
        "--source-tree": origin.source_tree,
        "--run-label": run_label,
        "--repeat-index": str(repeat_index),
    }
    for flag, expected in expected_flags.items():
        if _flag_value(arguments, flag, name=f"{name}.arguments") != expected:
            raise EvidenceValidationError(f"{name} argument {flag} differs from origin/fixed run")
    if arguments[1:3] != ["-s", "-B"]:
        raise EvidenceValidationError(f"{name} did not use fixed isolated interpreter flags")
    if process["input_state_before"] != {} or process["input_state_after"] != {}:
        raise EvidenceValidationError(f"{name} run input observations must be empty")
    output_state = _exact_object(
        process["output_state"], keys={"report", "receipt"}, name=f"{name}.output_state"
    )
    report_relative = f"{prefix}/m_core_v01_{run_label}.report.json"
    receipt_relative = f"{prefix}/m_core_v01_{run_label}.receipt.json"
    report_bytes = _run_output_payload(
        output_state["report"],
        expected_relative=report_relative,
        expected_role="report",
        files=files,
        inventory=inventory,
        name=f"{name}.report",
    )
    receipt_bytes = _run_output_payload(
        output_state["receipt"],
        expected_relative=receipt_relative,
        expected_role="receipt",
        files=files,
        inventory=inventory,
        name=f"{name}.receipt",
    )
    exit_code = process["exit_code"]
    if report_bytes is None or receipt_bytes is None:
        if exit_code == 0:
            raise EvidenceValidationError(
                f"{name} zero exit conflicts with missing report/receipt output"
            )
        return _Run(
            host_role,
            f"r{position}",
            run_label,
            repeat_index,
            exit_code,
            report_bytes,
            receipt_bytes,
            None,
        )

    expected_identity: dict[str, object] = {
        "run_label": run_label,
        "repeat_index": repeat_index,
        "source_archive_sha256": origin.archive_sha256,
        "source_commit": origin.source_commit,
        "source_tree": origin.source_tree,
        "configuration_sha256": campaign_runner.M_CORE_V01_CONFIG_SHA256,
    }
    try:
        receipt = campaign_runner.validate_receipt_bytes(
            receipt_bytes,
            report_bytes,
            expected_run_identity=expected_identity,
            perform_numerical_replay=False,
        )
    except Exception as exc:
        raise EvidenceValidationError(f"{name} report/receipt validation failed") from exc
    _runtime_classification(receipt, host_role=host_role)
    result = _exact_object(
        receipt["result"],
        keys={
            "report_execution_complete",
            "report_file_sha256",
            "report_content_sha256",
            "status",
            "scheduled_simulation_count",
            "simulation_error_count",
            "scheduled_measurement_count",
            "measurement_error_count",
            "summary",
        },
        name=f"{name} receipt.result",
    )
    complete = _exact_bool(result["report_execution_complete"], name=f"{name} completion")
    simulation_errors = _exact_int(
        result["simulation_error_count"], name=f"{name} simulation_error_count"
    )
    measurement_errors = _exact_int(
        result["measurement_error_count"], name=f"{name} measurement_error_count"
    )
    _exact_int(result["scheduled_simulation_count"], name=f"{name} simulation count")
    _exact_int(result["scheduled_measurement_count"], name=f"{name} measurement count")
    if complete:
        if exit_code != 0 or simulation_errors != 0 or measurement_errors != 0:
            raise EvidenceValidationError(
                f"{name} complete report conflicts with process exit/error counts"
            )
    elif exit_code != 2:
        raise EvidenceValidationError(
            f"{name} retained incomplete report must have runner exit code 2"
        )
    return _Run(
        host_role,
        f"r{position}",
        run_label,
        repeat_index,
        exit_code,
        report_bytes,
        receipt_bytes,
        receipt,
    )


def _version_pair(value: object, *, name: str) -> tuple[int, int]:
    text = _exact_text(value, name=name)
    match = re.match(r"^(\d+)\.(\d+)(?:\.|$)", text)
    if match is None:
        raise EvidenceValidationError(f"{name} does not begin with major.minor")
    return int(match.group(1)), int(match.group(2))


def _runtime_classification(receipt: Mapping[str, Any], *, host_role: str) -> str:
    runtime = receipt["runtime"]
    environment = runtime["environment"]
    expected_environment = {
        "PYTHONHASHSEED": "0",
        "PYTHONHOME": None,
        "PYTHONPATH": None,
        "PYTHONNOUSERSITE": "1",
        "OMP_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
    }
    if environment != expected_environment:
        raise EvidenceValidationError("receipt runtime environment differs from host policy")
    flags = {row["name"]: row["value"] for row in runtime["sys_flags"]}
    if (
        flags.get("no_user_site") != 1
        or flags.get("dont_write_bytecode") != 1
        or flags.get("hash_randomization") != 0
    ):
        raise EvidenceValidationError(
            "receipt sys.flags do not reflect -s -B and PYTHONHASHSEED=0 execution"
        )
    if runtime["user_site"]["enabled"] is not False:
        raise EvidenceValidationError("receipt user-site state conflicts with -s execution")
    python_version = _version_pair(
        runtime["python"]["version"], name=f"{host_role} receipt Python version"
    )
    numpy_version = _version_pair(
        runtime["imported_modules"]["numpy"]["version"],
        name=f"{host_role} receipt NumPy version",
    )
    if numpy_version < (2, 0):
        return "BELOW_PROJECT_NUMPY_BOUND_COMPATIBILITY_DIAGNOSTIC"
    if (3, 11) <= python_version < (3, 14) and (2, 0) <= numpy_version < (3, 0):
        return "PROJECT_DECLARED_PYTHON_AND_NUMPY_BOUNDS_OBSERVED"
    return "OUTSIDE_PROJECT_RUNTIME_BOUND_COMPATIBILITY_DIAGNOSTIC"


def _validate_host(root: Path, *, host_role: str, origin: _Origin) -> _Host:
    files = _scan_evidence_tree(root, host_role=host_role)
    if _MANIFEST_NAME not in files:
        raise EvidenceValidationError(f"{host_role} evidence lacks {_MANIFEST_NAME}")
    manifest_bytes = files[_MANIFEST_NAME]
    manifest = _strict_document_bytes(manifest_bytes, name=f"{host_role} host manifest")
    manifest = _exact_object(
        manifest,
        keys={
            "schema_version",
            "purpose",
            "status",
            "host_role",
            "source_identity",
            "source_archive_observation",
            "source_tools",
            "child_environment",
            "checksum_preflight",
            "runs",
            "checksum_postflight",
            "post_execution_source_tree",
            "decision_inputs",
            "artifact_inventory",
            "integrity_scope",
            "manifest_content_sha256",
        },
        name=f"{host_role} host manifest",
    )
    if (
        manifest["schema_version"] != "0.1.0"
        or manifest["purpose"] != "m_core_urban_road_traffic_host_roster_evidence"
        or manifest["host_role"] != host_role
    ):
        raise EvidenceValidationError(f"{host_role} host manifest identity drifted")
    manifest_self_hash = _validate_self_hash(
        manifest,
        field="manifest_content_sha256",
        name=f"{host_role} host manifest",
    )
    inventory = _inventory_map(manifest["artifact_inventory"], files=files, host_role=host_role)

    source_identity = _exact_object(
        manifest["source_identity"],
        keys={"source_archive_sha256", "source_commit", "source_tree"},
        name=f"{host_role} source_identity",
    )
    if source_identity != {
        "source_archive_sha256": origin.archive_sha256,
        "source_commit": origin.source_commit,
        "source_tree": origin.source_tree,
    }:
        raise EvidenceValidationError(f"{host_role} source identity differs from origin")

    archive_observation = _validate_source_archive_observation(
        manifest["source_archive_observation"], origin=origin
    )
    observed_archive_payload = _require_inventory_payload(
        "source_archive_observation.json",
        files=files,
        inventory=inventory,
        expected_role="received_source_observation",
        name=f"{host_role} source archive observation file",
    )
    stored_archive_observation = _strict_document_bytes(
        observed_archive_payload, name=f"{host_role} source archive observation file"
    )
    if stored_archive_observation != archive_observation:
        raise EvidenceValidationError(
            f"{host_role} embedded/archive-observation file values differ"
        )
    source_tools = _validate_source_tools(manifest["source_tools"], origin=origin)
    _validate_child_environment(manifest["child_environment"])

    preflight = _validate_process_record(
        manifest["checksum_preflight"],
        expected_process_role="checksum_preflight",
        metadata_relative="checksums/preflight.metadata.json",
        metadata_role="checksum_preflight_metadata",
        stdout_role="checksum_preflight_stdout",
        stderr_role="checksum_preflight_stderr",
        files=files,
        inventory=inventory,
        name=f"{host_role} checksum_preflight",
    )
    postflight = _validate_process_record(
        manifest["checksum_postflight"],
        expected_process_role="checksum_postflight",
        metadata_relative="checksums/postflight.metadata.json",
        metadata_role="checksum_postflight_metadata",
        stdout_role="checksum_postflight_stdout",
        stderr_role="checksum_postflight_stderr",
        files=files,
        inventory=inventory,
        name=f"{host_role} checksum_postflight",
    )
    for process, phase in ((preflight, "preflight"), (postflight, "postflight")):
        if process["exit_code"] != 0 or process["launch_error"] is not None:
            raise EvidenceValidationError(f"{host_role} checksum {phase} did not exit zero")
        if process["output_state"] != {}:
            raise EvidenceValidationError(
                f"{host_role} checksum {phase} output_state must be empty"
            )
        expected_inputs = {
            "checksum_manifest": source_tools["checksum_manifest"],
            "checksum_verifier": source_tools["checksum_verifier"],
        }
        if (
            process["input_state_before"] != expected_inputs
            or process["input_state_after"] != expected_inputs
        ):
            raise EvidenceValidationError(
                f"{host_role} checksum {phase} input bytes changed or differ from source archive"
            )
        arguments = process["arguments"]
        assert type(arguments) is list
        if (
            arguments[1:3] != ["-s", "-B"]
            or _flag_value(arguments, "--tracked-policy", name=f"{host_role} {phase}") != "none"
        ):
            raise EvidenceValidationError(f"{host_role} checksum {phase} invocation policy drifted")
    if preflight["arguments"] != postflight["arguments"]:
        raise EvidenceValidationError(f"{host_role} pre/post checksum commands differ")
    expected_stream_paths = {
        "preflight": preflight,
        "postflight": postflight,
    }
    for phase, process in expected_stream_paths.items():
        for stream in ("stdout", "stderr"):
            if process[stream]["relative_path"] != f"checksums/{phase}.{stream}.bin":
                raise EvidenceValidationError(f"{host_role} checksum {phase} {stream} path drifted")

    post_tree = _exact_object(
        manifest["post_execution_source_tree"],
        keys={"status", "regular_file_count", "matches_received_archive"},
        name=f"{host_role} post_execution_source_tree",
    )
    if (
        post_tree["status"] != "PASS"
        or post_tree["matches_received_archive"] is not True
        or type(post_tree["regular_file_count"]) is not int
        or post_tree["regular_file_count"] != len(origin.regular_members)
    ):
        raise EvidenceValidationError(f"{host_role} post-execution source tree did not match")

    raw_runs = manifest["runs"]
    if type(raw_runs) is not list or len(raw_runs) != 2:
        raise EvidenceValidationError(f"{host_role} must contain exactly two fixed runs")
    definitions = (
        (f"{host_role}_r1", 1),
        (f"{host_role}_r2", 2),
    )
    runs = tuple(
        _validate_actual_run(
            raw_runs[position - 1],
            host_role=host_role,
            position=position,
            run_label=run_label,
            repeat_index=repeat_index,
            files=files,
            inventory=inventory,
            origin=origin,
        )
        for position, (run_label, repeat_index) in enumerate(definitions, start=1)
    )

    decisions = _exact_object(
        manifest["decision_inputs"],
        keys={
            "source_ready",
            "preflight_passed",
            "two_runs_attempted",
            "both_run_processes_zero_exit",
            "all_report_and_receipt_files_present",
            "postflight_passed",
            "post_execution_source_tree_matches_archive",
        },
        name=f"{host_role} decision_inputs",
    )
    for key, value in decisions.items():
        _exact_bool(value, name=f"{host_role} decision_inputs.{key}")
    run_processes_zero = all(run.exit_code == 0 for run in runs)
    artifacts_present = all(
        run.report_bytes is not None and run.receipt_bytes is not None for run in runs
    )
    expected_decisions = {
        "source_ready": True,
        "preflight_passed": True,
        "two_runs_attempted": True,
        "both_run_processes_zero_exit": run_processes_zero,
        "all_report_and_receipt_files_present": artifacts_present,
        "postflight_passed": True,
        "post_execution_source_tree_matches_archive": True,
    }
    if decisions != expected_decisions:
        raise EvidenceValidationError(f"{host_role} decision inputs are not evidence-derived")
    overall_success = run_processes_zero and artifacts_present
    expected_status = "COMPLETE_ZERO_EXIT" if overall_success else "INCOMPLETE_OR_FAILED"
    if manifest["status"] != expected_status:
        raise EvidenceValidationError(f"{host_role} status is not decision-derived")

    integrity = _exact_object(
        manifest["integrity_scope"],
        keys={
            "self_hash_role",
            "host_identity_proven",
            "execution_authenticity_proven",
            "scientific_or_publication_claim_proven",
        },
        name=f"{host_role} integrity_scope",
    )
    if integrity != {
        "self_hash_role": "accidental_byte_change_detection_only",
        "host_identity_proven": False,
        "execution_authenticity_proven": False,
        "scientific_or_publication_claim_proven": False,
    }:
        raise EvidenceValidationError(f"{host_role} integrity scope overstates evidence")
    return _Host(
        host_role,
        manifest_bytes,
        _sha256(manifest_bytes),
        manifest_self_hash,
        runs,
    )


def _without_derived_digests(value: object) -> object:
    if type(value) is dict:
        return {
            key: _without_derived_digests(child)
            for key, child in value.items()
            if key not in _DERIVED_DIGEST_KEYS
        }
    if type(value) is list:
        return [_without_derived_digests(child) for child in value]
    return value


def _finite_numeric_leaf_differences_only(left: object, right: object) -> tuple[bool, bool]:
    if type(left) in (int, float) and type(right) in (int, float):
        if not math.isfinite(left) or not math.isfinite(right):
            return False, False
        return True, type(left) is not type(right) or left != right
    if type(left) is not type(right):
        return False, False
    if type(left) is dict:
        if set(left) != set(right):
            return False, False
        saw_numeric_difference = False
        for key in left:
            valid, different = _finite_numeric_leaf_differences_only(left[key], right[key])
            if not valid:
                return False, False
            saw_numeric_difference = saw_numeric_difference or different
        return True, saw_numeric_difference
    if type(left) is list:
        if len(left) != len(right):
            return False, False
        saw_numeric_difference = False
        for left_item, right_item in zip(left, right, strict=True):
            valid, different = _finite_numeric_leaf_differences_only(left_item, right_item)
            if not valid:
                return False, False
            saw_numeric_difference = saw_numeric_difference or different
        return True, saw_numeric_difference
    return (left == right), False


def _reports_have_only_finite_numeric_leaf_differences(runs: Sequence[_Run]) -> bool:
    reports = [run.report_bytes for run in runs]
    if any(payload is None for payload in reports):
        return False
    documents = [
        _without_derived_digests(_strict_document_bytes(payload, name=f"validated report {index}"))
        for index, payload in enumerate(reports)
        if payload is not None
    ]
    reference = documents[0]
    saw_difference = False
    for document in documents[1:]:
        valid, different = _finite_numeric_leaf_differences_only(reference, document)
        if not valid:
            return False
        saw_difference = saw_difference or different
    return saw_difference


def _classify(runs: Sequence[_Run]) -> tuple[str, dict[str, bool]]:
    four_present = len(runs) == 4 and all(run.report_bytes is not None for run in runs)
    four_validated = len(runs) == 4 and all(run.receipt is not None for run in runs)
    four_complete = four_validated and all(run.complete for run in runs)
    reports_equal = bool(
        four_present and all(run.report_bytes == runs[0].report_bytes for run in runs[1:])
    )
    numeric_only = bool(
        four_complete
        and not reports_equal
        and _reports_have_only_finite_numeric_leaf_differences(runs)
    )
    if four_complete and reports_equal:
        classification = _CLASS_EQUAL_COMPLETE
    elif four_validated and reports_equal and all(not run.complete for run in runs):
        classification = _CLASS_EQUAL_INCOMPLETE
    elif numeric_only:
        classification = _CLASS_NUMERICAL
    else:
        classification = _CLASS_OTHER
    return classification, {
        "all_four_reports_present": four_present,
        "all_four_receipts_validated": four_validated,
        "all_four_reports_complete": four_complete,
        "all_four_report_bytes_equal": reports_equal,
        "only_finite_numerical_leaf_differences": numeric_only,
    }


def _within_host_classification(runs: Sequence[_Run]) -> str:
    if len(runs) != 2:
        return "INCOMPLETE_OR_INVALID_RUN"
    both_validated = all(run.receipt is not None for run in runs)
    both_complete = both_validated and all(run.complete for run in runs)
    bytes_equal = (
        all(run.report_bytes is not None for run in runs)
        and runs[0].report_bytes == runs[1].report_bytes
    )
    if both_complete:
        return (
            "WITHIN_HOST_REPORT_BYTES_EQUAL" if bytes_equal else "WITHIN_HOST_REPORT_BYTES_DIFFER"
        )
    if both_validated and all(not run.complete for run in runs) and bytes_equal:
        return _CLASS_EQUAL_INCOMPLETE
    return "INCOMPLETE_OR_INVALID_RUN"


def _exclusive_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def verify_dual_cpu_evidence(
    *,
    origin_record: Path,
    source_archive: Path,
    cpu1_evidence: Path,
    cpu2_evidence: Path,
    output: Path,
) -> dict[str, Any]:
    """Validate two host rosters and write one new canonical comparison record."""

    output = output.resolve()
    if output.exists():
        raise FileExistsError("comparison output already exists; refusing to overwrite")
    try:
        origin_resolved = origin_record.resolve(strict=True)
        archive_resolved = source_archive.resolve(strict=True)
        cpu1_resolved = cpu1_evidence.resolve(strict=True)
        cpu2_resolved = cpu2_evidence.resolve(strict=True)
    except OSError as exc:
        raise EvidenceValidationError("one comparison input does not exist") from exc
    if (
        cpu1_resolved == cpu2_resolved
        or _inside(cpu1_resolved, cpu2_resolved)
        or _inside(cpu2_resolved, cpu1_resolved)
    ):
        raise EvidenceValidationError("CPU1 and CPU2 evidence roots must be distinct and disjoint")
    if (
        any(
            output == protected
            for protected in (origin_resolved, archive_resolved, cpu1_resolved, cpu2_resolved)
        )
        or _inside(cpu1_resolved, output)
        or _inside(cpu2_resolved, output)
    ):
        raise EvidenceValidationError(
            "comparison output must be new and outside both immutable evidence roots"
        )

    origin_payload = _regular_file_bytes(origin_resolved, name="origin record")
    origin_document = _strict_document_bytes(origin_payload, name="origin record")
    origin = _validate_origin_document(origin_document, origin_payload)
    archive_payload = _regular_file_bytes(archive_resolved, name="source archive")
    _validate_zip(archive_payload, origin=origin)
    local_validation_sources = _bind_local_validation_sources(origin)

    cpu1 = _validate_host(cpu1_resolved, host_role="cpu1", origin=origin)
    cpu2 = _validate_host(cpu2_resolved, host_role="cpu2", origin=origin)
    runs = (*cpu1.runs, *cpu2.runs)
    if tuple((run.host_role, run.slot, run.run_label, run.repeat_index) for run in runs) != _RUNS:
        raise EvidenceValidationError("fixed four-run ordering drifted")
    classification, comparison_flags = _classify(runs)

    run_observations: list[dict[str, Any]] = []
    for run in runs:
        result = run.receipt["result"] if run.receipt is not None else None
        runtime_classification = (
            _runtime_classification(run.receipt, host_role=run.host_role)
            if run.receipt is not None
            else "UNOBSERVED"
        )
        run_observations.append(
            {
                "host_role": run.host_role,
                "repeat_index": run.repeat_index,
                "run_label": run.run_label,
                "archive_observation": "PASS",
                "checksum_preflight_postflight": "PASS/PASS",
                "process_exit_code": run.exit_code,
                "report_present": run.report_bytes is not None,
                "receipt_present_and_validated": run.receipt is not None,
                "report_byte_count": (
                    len(run.report_bytes) if run.report_bytes is not None else None
                ),
                "report_file_sha256": (
                    _sha256(run.report_bytes) if run.report_bytes is not None else None
                ),
                "report_status": result["status"] if result is not None else None,
                "internal_report_sha256": (
                    result["report_content_sha256"] if result is not None else None
                ),
                "receipt_byte_count": (
                    len(run.receipt_bytes) if run.receipt_bytes is not None else None
                ),
                "receipt_file_sha256": (
                    _sha256(run.receipt_bytes) if run.receipt_bytes is not None else None
                ),
                "internal_receipt_sha256": (
                    run.receipt["receipt_content_sha256"] if run.receipt is not None else None
                ),
                "report_receipt_binding_validated": run.receipt is not None,
                "report_execution_complete": (
                    result["report_execution_complete"] if result is not None else None
                ),
                "scheduled_simulation_count": (
                    result["scheduled_simulation_count"] if result is not None else None
                ),
                "simulation_error_count": (
                    result["simulation_error_count"] if result is not None else None
                ),
                "scheduled_measurement_count": (
                    result["scheduled_measurement_count"] if result is not None else None
                ),
                "measurement_error_count": (
                    result["measurement_error_count"] if result is not None else None
                ),
                "runtime_classification": runtime_classification,
            }
        )

    record: dict[str, Any] = {
        "schema_version": "0.1.0",
        "purpose": "m_core_dual_cpu_road_traffic_evidence_comparison",
        "scientific_scope": "uncalibrated_software_model_compatibility_diagnostic_only",
        "empirical_evidence_claimed": False,
        "causal_effect_claimed": False,
        "publication_readiness_claimed": False,
        "receiver_validation_mode": {
            "canonical_json_and_self_hashes_validated": True,
            "source_archive_and_local_validation_code_bound": True,
            "report_receipt_and_run_identity_bound": True,
            "retained_trajectory_projections_rederived_with_tolerance": True,
            "receiver_side_ctm_traffic_solver_replay_performed": False,
            "reason": "preserve_observability_of_finite_cross_runtime_numerical_differences",
        },
        "source_identity": {
            "source_archive_byte_count": origin.archive_size,
            "source_archive_sha256": origin.archive_sha256,
            "source_commit": origin.source_commit,
            "source_tree": origin.source_tree,
            "configuration_sha256": campaign_runner.M_CORE_V01_CONFIG_SHA256,
        },
        "validated_inputs": {
            "origin_record": {
                "byte_count": len(origin.record_bytes),
                "file_sha256": origin.record_sha256,
                "record_content_sha256": origin.document_small["record_content_sha256"],
            },
            "local_validation_sources": local_validation_sources,
            "cpu1_host_manifest": {
                "byte_count": len(cpu1.manifest_bytes),
                "file_sha256": cpu1.manifest_sha256,
                "manifest_content_sha256": cpu1.manifest_self_hash,
            },
            "cpu2_host_manifest": {
                "byte_count": len(cpu2.manifest_bytes),
                "file_sha256": cpu2.manifest_sha256,
                "manifest_content_sha256": cpu2.manifest_self_hash,
            },
        },
        "run_observations": run_observations,
        "comparison": {
            "classification": classification,
            "within_host": {
                "cpu1": _within_host_classification(cpu1.runs),
                "cpu2": _within_host_classification(cpu2.runs),
            },
            **comparison_flags,
            "cpu2_evidence_role": "COMPATIBILITY_DIAGNOSTIC_ONLY",
            "scientific_sample_count": 0,
            "pooling_permitted": False,
            "n_equals_four_interpretation_permitted": False,
        },
        "integrity_scope": {
            "self_hash_role": "accidental_byte_change_detection_only",
            "execution_authenticity_proven": False,
            "compute_host_identity_proven": False,
            "empirical_or_causal_road_traffic_claim_proven": False,
        },
    }
    record["comparison_content_sha256"] = _sha256(_canonical_bytes(record))
    payload = _canonical_bytes(record)
    created_output = False
    try:
        _exclusive_write(output, payload)
        created_output = True
        if _regular_file_bytes(output, name="comparison output") != payload:
            raise EvidenceValidationError("comparison output differs after publication")
    except BaseException:
        if created_output and output.exists():
            output.unlink(missing_ok=True)
        raise
    return record


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify and compare fixed CPU1/CPU2 M-Core road-traffic evidence."
    )
    parser.add_argument("--origin-record", required=True, type=Path)
    parser.add_argument("--source-archive", required=True, type=Path)
    parser.add_argument("--cpu1-evidence", required=True, type=Path)
    parser.add_argument("--cpu2-evidence", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = verify_dual_cpu_evidence(
            origin_record=arguments.origin_record,
            source_archive=arguments.source_archive,
            cpu1_evidence=arguments.cpu1_evidence,
            cpu2_evidence=arguments.cpu2_evidence,
            output=arguments.output,
        )
    except (EvidenceValidationError, FileExistsError, OSError, ValueError) as exc:
        print(f"M-Core dual-CPU evidence verification failed: {exc}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "classification": result["comparison"]["classification"],
                "comparison_content_sha256": result["comparison_content_sha256"],
                "output": os.fspath(arguments.output),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
