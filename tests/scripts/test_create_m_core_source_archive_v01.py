from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import stat
import subprocess
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

import scripts.create_m_core_source_archive_v01 as creator
import scripts.verify_m_core_dual_cpu_evidence_v01 as receiver


def _git(repo: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=repo,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr.decode(errors="replace")
    return completed.stdout


def _make_repository(path: Path) -> Path:
    path.mkdir()
    _git(path, "init", "--quiet")
    _git(path, "config", "user.name", "M-Core test")
    _git(path, "config", "user.email", "m-core-test@example.invalid")
    scripts = path / "scripts"
    scripts.mkdir()
    shutil.copyfile(creator.ROOT / creator.DEFAULT_VERIFIER, scripts / "verify_checksums.py")
    (path / "payload.txt").write_bytes(b"road-traffic-source\n")
    listed = (path / "payload.txt", scripts / "verify_checksums.py")
    lines = []
    for item in sorted(listed, key=lambda value: value.relative_to(path).as_posix()):
        relative = item.relative_to(path).as_posix()
        lines.append(f"{hashlib.sha256(item.read_bytes()).hexdigest()}  {relative}")
    (path / "checksums.sha256").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    _git(path, "add", ".")
    _git(path, "commit", "--quiet", "-m", "fixture")
    return path


@pytest.fixture
def repository_factory(tmp_path: Path) -> Callable[[], Path]:
    sequence = 0

    def create() -> Path:
        nonlocal sequence
        sequence += 1
        return _make_repository(tmp_path / f"repo-{sequence}")

    return create


def test_create_source_archive_records_clean_head_preflight_and_every_member(
    repository_factory: Callable[[], Path], tmp_path: Path
) -> None:
    repo = repository_factory()
    output = tmp_path / "source.zip"
    record_path = tmp_path / "source.origin.json"

    result = creator.create_source_archive(output=output, record=record_path, root=repo)

    assert output.is_file()
    assert record_path.read_bytes().endswith(b"\n")
    stored = json.loads(record_path.read_bytes())
    assert stored == result
    origin_payload = record_path.read_bytes()
    origin = receiver._validate_origin_document(
        receiver._strict_document_bytes(origin_payload, name="origin fixture"),
        origin_payload,
    )
    receiver._validate_zip(output.read_bytes(), origin=origin)
    seal = stored.pop("record_content_sha256")
    assert seal == creator._sha256_bytes(creator._canonical_bytes(stored))
    assert result["source"]["clean_head_required"] is True
    assert result["checksum_preflight"]["exit_code"] == 0
    preflight_stdout = base64.b64decode(result["checksum_preflight"]["stdout_base64"])
    preflight_stderr = base64.b64decode(result["checksum_preflight"]["stderr_base64"])
    assert b"tracked_policy=head" in preflight_stdout
    assert preflight_stderr == b""
    assert creator._sha256_file(output) == (
        result["archive"]["byte_count"],
        result["archive"]["sha256"],
    )
    regular = {row["path"] for row in result["archive"]["members"] if row["kind"] == "regular_file"}
    assert regular == {"checksums.sha256", "payload.txt", "scripts/verify_checksums.py"}
    assert result["integrity_scope"] == {
        "record_self_hash_role": "accidental_byte_change_detection_only",
        "record_self_hash_preimage": (
            "canonical_json_without_record_content_sha256_with_terminal_lf"
        ),
        "archive_execution_proven": False,
        "compute_host_identity_proven": False,
        "empirical_or_causal_road_traffic_claim_proven": False,
    }


def test_dirty_repository_fails_nonzero_without_archive_or_success_record(
    repository_factory: Callable[[], Path], tmp_path: Path
) -> None:
    repo = repository_factory()
    (repo / "untracked.txt").write_text("not part of HEAD", encoding="utf-8")
    output = tmp_path / "dirty.zip"
    record = tmp_path / "dirty.origin.json"

    status = creator.main(
        [
            "--root",
            os.fspath(repo),
            "--output",
            os.fspath(output),
            "--record",
            os.fspath(record),
        ]
    )

    assert status != 0
    assert not output.exists()
    assert not record.exists()


def test_receiver_requires_one_adjacent_head_tracked_policy_argument(
    repository_factory: Callable[[], Path], tmp_path: Path
) -> None:
    repo = repository_factory()
    output = tmp_path / "source.zip"
    record_path = tmp_path / "source.origin.json"
    result = creator.create_source_archive(output=output, record=record_path, root=repo)
    result["checksum_preflight"]["arguments"].extend(["head", "--tracked-policy", "none"])
    body = dict(result)
    body.pop("record_content_sha256")
    result["record_content_sha256"] = hashlib.sha256(creator._canonical_bytes(body)).hexdigest()
    payload = creator._canonical_bytes(result)

    with pytest.raises(receiver.EvidenceValidationError, match="tracked-policy=head"):
        receiver._validate_origin_document(
            receiver._strict_document_bytes(payload, name="mutated origin fixture"),
            payload,
        )


@pytest.mark.parametrize("existing_name", ["archive", "record"])
def test_existing_output_is_never_overwritten(
    repository_factory: Callable[[], Path], tmp_path: Path, existing_name: str
) -> None:
    repo = repository_factory()
    output = tmp_path / "existing.zip"
    record = tmp_path / "existing.origin.json"
    existing = output if existing_name == "archive" else record
    existing.write_bytes(b"retain-me")

    with pytest.raises(FileExistsError):
        creator.create_source_archive(output=output, record=record, root=repo)

    assert existing.read_bytes() == b"retain-me"
    other = record if existing_name == "archive" else output
    assert not other.exists()


def test_reservation_race_never_deletes_competing_outputs(
    repository_factory: Callable[[], Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = repository_factory()
    output = tmp_path / "raced.zip"
    record = tmp_path / "raced.origin.json"

    def competing_reservation(archive: Path, origin: Path) -> None:
        archive.write_bytes(b"competing-archive")
        origin.write_bytes(b"competing-origin")
        raise FileExistsError("simulated O_EXCL race")

    monkeypatch.setattr(creator, "_reserve_outputs", competing_reservation)

    with pytest.raises(FileExistsError, match="simulated O_EXCL race"):
        creator.create_source_archive(output=output, record=record, root=repo)

    assert output.read_bytes() == b"competing-archive"
    assert record.read_bytes() == b"competing-origin"


def _expected_payload() -> creator._HeadFile:
    payload = b"payload"
    return creator._HeadFile(
        path="payload.txt",
        mode="100644",
        object_id="a" * 40,
        size=len(payload),
        sha256=hashlib.sha256(payload).hexdigest(),
    )


@pytest.mark.parametrize(
    ("member_name", "link_mode"),
    [
        ("/payload.txt", False),
        ("../payload.txt", False),
        ("folder\\payload.txt", False),
        ("payload.txt", True),
    ],
)
def test_zip_audit_rejects_absolute_parent_backslash_and_link_members(
    tmp_path: Path, member_name: str, link_mode: bool
) -> None:
    archive = tmp_path / "bad-member.zip"
    with zipfile.ZipFile(archive, mode="w") as handle:
        info = zipfile.ZipInfo(member_name)
        if link_mode:
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
        handle.writestr(info, b"payload")

    with pytest.raises(creator.SourceArchiveError):
        creator._audit_zip(archive, (_expected_payload(),))


@pytest.mark.parametrize("case", ["duplicate", "missing", "extra"])
def test_zip_audit_rejects_duplicate_or_inexact_member_set(tmp_path: Path, case: str) -> None:
    archive = tmp_path / f"{case}.zip"
    with zipfile.ZipFile(archive, mode="w") as handle:
        if case != "missing":
            handle.writestr("payload.txt", b"payload")
        if case == "duplicate":
            with pytest.warns(UserWarning, match="Duplicate name"):
                handle.writestr("payload.txt", b"payload")
        if case == "extra":
            handle.writestr("extra.txt", b"extra")

    with pytest.raises(creator.SourceArchiveError):
        creator._audit_zip(archive, (_expected_payload(),))
