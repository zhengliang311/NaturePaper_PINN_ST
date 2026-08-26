from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

from scripts import build_checksums as builder
from scripts import verify_checksums as verifier


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write_manifest(root: Path, records: list[tuple[str, str]]) -> Path:
    manifest = root / "checksums.sha256"
    manifest.write_text(
        "".join(f"{digest}  {path}\n" for digest, path in records),
        encoding="utf-8",
        newline="\n",
    )
    return manifest


def _git(root: Path, *arguments: str) -> bytes:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=root,
        input=None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    )
    return completed.stdout


def _init_repository(root: Path) -> None:
    _git(root, "init", "--quiet")
    _git(root, "config", "user.name", "Checksum Test")
    _git(root, "config", "user.email", "checksums@example.invalid")
    _git(root, "config", "core.autocrlf", "false")


def _write_built_manifest(root: Path) -> tuple[Path, list[str]]:
    manifest = root / "checksums.sha256"
    lines = builder.build(manifest, root=root)
    manifest.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest, lines


def test_verifies_valid_nested_files_without_writing(tmp_path: Path) -> None:
    payload_a = b"alpha\n"
    payload_b = b"beta\x00payload"
    (tmp_path / "a.txt").write_bytes(payload_a)
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "b data.bin").write_bytes(payload_b)
    manifest = _write_manifest(
        tmp_path,
        [
            (_digest(payload_a).upper(), "a.txt"),
            (_digest(payload_b), "nested/b data.bin"),
        ],
    )
    before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}

    result = verifier.verify_checksums(root=tmp_path, tracked_policy=None)

    after = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
    assert result == verifier.VerificationResult(manifest=manifest, files_verified=2)
    assert after == before


@pytest.mark.parametrize(
    "record",
    [
        f"{'a' * 63}  file.txt\n",
        f"{'g' * 64}  file.txt\n",
        f"{'a' * 64} file.txt\n",
        f"{'a' * 64}\tfile.txt\n",
        f"{'a' * 64}   file.txt\n",
        f"{'a' * 64}  file.txt  \n",
        f"{'a' * 64}  file.txt\n\n",
        "\n",
        "",
    ],
)
def test_rejects_noncanonical_record_grammar(tmp_path: Path, record: str) -> None:
    (tmp_path / "checksums.sha256").write_text(record, encoding="utf-8")
    with pytest.raises(verifier.ChecksumVerificationError):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


@pytest.mark.parametrize(
    "path",
    [
        "/absolute.txt",
        "C:/absolute.txt",
        "../escape.txt",
        "nested/../escape.txt",
        "./file.txt",
        "nested//file.txt",
        "nested\\file.txt",
        "nested/file.txt/",
        "C:drive-relative.txt",
        "file.txt:alternate-stream",
    ],
)
def test_rejects_unsafe_or_noncanonical_paths(tmp_path: Path, path: str) -> None:
    _write_manifest(tmp_path, [("a" * 64, path)])
    with pytest.raises(verifier.ChecksumVerificationError):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_duplicate_paths_before_hashing(tmp_path: Path) -> None:
    payload = b"same"
    (tmp_path / "file.txt").write_bytes(payload)
    record = (_digest(payload), "file.txt")
    _write_manifest(tmp_path, [record, record])

    with pytest.raises(verifier.ChecksumVerificationError, match="duplicate"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_nondeterministic_manifest_order(tmp_path: Path) -> None:
    payload_a = b"a"
    payload_b = b"b"
    (tmp_path / "a.txt").write_bytes(payload_a)
    (tmp_path / "b.txt").write_bytes(payload_b)
    _write_manifest(
        tmp_path,
        [(_digest(payload_b), "b.txt"), (_digest(payload_a), "a.txt")],
    )

    with pytest.raises(verifier.ChecksumVerificationError, match="strictly increasing"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_missing_file(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [("a" * 64, "missing.txt")])
    with pytest.raises(verifier.ChecksumVerificationError, match="missing"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_directory_entry(tmp_path: Path) -> None:
    (tmp_path / "directory").mkdir()
    _write_manifest(tmp_path, [("a" * 64, "directory")])
    with pytest.raises(verifier.ChecksumVerificationError, match="regular file"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_checksum_mismatch_without_disclosing_file_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    canary_content = "DO_NOT_DISCLOSE_THIS_CONTENT"
    (tmp_path / "file.txt").write_text(canary_content, encoding="utf-8")
    _write_manifest(tmp_path, [("0" * 64, "file.txt")])

    exit_code = verifier.main(["--root", str(tmp_path), "--tracked-policy", "none"])

    captured = capsys.readouterr()
    assert exit_code != 0
    assert "checksum mismatch" in captured.err
    assert canary_content not in captured.out
    assert canary_content not in captured.err


def test_rejects_manifest_self_inclusion(tmp_path: Path) -> None:
    manifest = tmp_path / "checksums.sha256"
    manifest.write_text(
        f"{'0' * 64}  checksums.sha256\n",
        encoding="utf-8",
    )
    with pytest.raises(verifier.ChecksumVerificationError, match="include itself"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_hardlink_alias_of_manifest_when_supported(tmp_path: Path) -> None:
    manifest = tmp_path / "checksums.sha256"
    manifest.write_text(f"{'0' * 64}  alias.sha256\n", encoding="utf-8")
    alias = tmp_path / "alias.sha256"
    try:
        alias.hardlink_to(manifest)
    except OSError:
        pytest.skip("hard links are unavailable on this filesystem")

    with pytest.raises(verifier.ChecksumVerificationError, match="hard link"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_symbolic_link_file_when_supported(tmp_path: Path) -> None:
    payload = b"target"
    target = tmp_path / "target.txt"
    target.write_bytes(payload)
    link = tmp_path / "link.txt"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symbolic links are unavailable on this filesystem")
    _write_manifest(tmp_path, [(_digest(payload), "link.txt")])

    with pytest.raises(verifier.ChecksumVerificationError, match="symbolic link"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_symbolic_link_parent_when_supported(tmp_path: Path) -> None:
    payload = b"target"
    real_directory = tmp_path / "real"
    real_directory.mkdir()
    (real_directory / "file.txt").write_bytes(payload)
    linked_directory = tmp_path / "linked"
    try:
        linked_directory.symlink_to(real_directory, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are unavailable on this filesystem")
    _write_manifest(tmp_path, [(_digest(payload), "linked/file.txt")])

    with pytest.raises(verifier.ChecksumVerificationError, match="symbolic link"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_symlink_manifest_when_supported(tmp_path: Path) -> None:
    real_manifest = tmp_path / "real.sha256"
    real_manifest.write_text(f"{'0' * 64}  missing.txt\n", encoding="utf-8")
    manifest = tmp_path / "checksums.sha256"
    try:
        manifest.symlink_to(real_manifest)
    except OSError:
        pytest.skip("symbolic links are unavailable on this filesystem")

    with pytest.raises(verifier.ChecksumVerificationError, match="symbolic link"):
        verifier.verify_checksums(root=tmp_path, tracked_policy=None)


def test_rejects_manifest_outside_root(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    manifest = tmp_path / "checksums.sha256"
    manifest.write_text(f"{'0' * 64}  missing.txt\n", encoding="utf-8")

    with pytest.raises(verifier.ChecksumVerificationError, match="outside"):
        verifier.verify_checksums(
            root=root, manifest=manifest, tracked_policy=None
        )


def test_cli_success_reports_only_entry_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = b"content"
    (tmp_path / "file.txt").write_bytes(payload)
    _write_manifest(tmp_path, [(_digest(payload), "file.txt")])

    exit_code = verifier.main(["--root", str(tmp_path), "--tracked-policy", "none"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.strip() == (
        "verified 1 files (tracked_policy=none)"
    )
    assert captured.err == ""


def test_builder_hashes_index_blob_and_verifier_rejects_unstaged_drift(
    tmp_path: Path,
) -> None:
    _init_repository(tmp_path)
    tracked = tmp_path / "tracked.txt"
    staged_payload = b"staged bytes\n"
    tracked.write_bytes(staged_payload)
    _git(tmp_path, "add", "tracked.txt")

    _, lines = _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")

    assert lines == [f"{_digest(staged_payload)}  tracked.txt"]
    tracked.write_bytes(b"unstaged drift\n")
    with pytest.raises(verifier.ChecksumVerificationError, match="checksum mismatch"):
        verifier.verify_checksums(root=tmp_path)


def test_index_completeness_rejects_missing_manifest_entry(tmp_path: Path) -> None:
    _init_repository(tmp_path)
    (tmp_path / "a.txt").write_bytes(b"a")
    (tmp_path / "b.txt").write_bytes(b"b")
    _git(tmp_path, "add", "a.txt", "b.txt")
    manifest, lines = _write_built_manifest(tmp_path)
    manifest.write_text(lines[0] + "\n", encoding="utf-8", newline="\n")
    _git(tmp_path, "add", "checksums.sha256")

    with pytest.raises(
        verifier.ChecksumVerificationError,
        match=r"completeness mismatch: missing .*b\.txt",
    ):
        verifier.verify_checksums(root=tmp_path)


def test_index_completeness_rejects_extra_manifest_entry(tmp_path: Path) -> None:
    _init_repository(tmp_path)
    (tmp_path / "a.txt").write_bytes(b"a")
    extra_payload = b"not tracked"
    (tmp_path / "extra.txt").write_bytes(extra_payload)
    _git(tmp_path, "add", "a.txt")
    _, lines = _write_built_manifest(tmp_path)
    records = [
        tuple(line.split("  ", maxsplit=1)) for line in lines
    ] + [(_digest(extra_payload), "extra.txt")]
    _write_manifest(tmp_path, sorted(records, key=lambda record: record[1]))
    _git(tmp_path, "add", "checksums.sha256")

    with pytest.raises(
        verifier.ChecksumVerificationError,
        match=r"completeness mismatch: unexpected .*extra\.txt",
    ):
        verifier.verify_checksums(root=tmp_path)


def test_index_policy_includes_staged_addition_and_excludes_staged_deletion(
    tmp_path: Path,
) -> None:
    _init_repository(tmp_path)
    (tmp_path / "keep.txt").write_bytes(b"keep")
    (tmp_path / "deleted.txt").write_bytes(b"delete")
    _git(tmp_path, "add", "keep.txt", "deleted.txt")
    _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")
    _git(tmp_path, "commit", "--quiet", "-m", "base")
    (tmp_path / "added.txt").write_bytes(b"added")
    _git(tmp_path, "add", "added.txt")
    _git(tmp_path, "rm", "--quiet", "deleted.txt")

    _, lines = _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")
    listed = [line.split("  ", maxsplit=1)[1] for line in lines]

    assert listed == ["added.txt", "keep.txt"]
    assert verifier.verify_checksums(root=tmp_path).files_verified == 2
    with pytest.raises(verifier.ChecksumVerificationError, match="Git head snapshot"):
        verifier.verify_checksums(root=tmp_path, tracked_policy="head")


def test_builder_and_verifier_exclude_manifest_itself_when_tracked(
    tmp_path: Path,
) -> None:
    _init_repository(tmp_path)
    payload = b"evidence"
    (tmp_path / "evidence.txt").write_bytes(payload)
    (tmp_path / "checksums.sha256").write_text("placeholder\n", encoding="utf-8")
    _git(tmp_path, "add", "evidence.txt", "checksums.sha256")

    manifest, lines = _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")
    _git(tmp_path, "commit", "--quiet", "-m", "evidence")

    assert lines == [f"{_digest(payload)}  evidence.txt"]
    assert verifier.verify_checksums(root=tmp_path).manifest == manifest
    assert verifier.verify_checksums(root=tmp_path, tracked_policy="head").manifest == manifest
    manifest.write_text(
        f"{'0' * 64}  checksums.sha256\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(verifier.ChecksumVerificationError, match="include itself"):
        verifier.verify_checksums(root=tmp_path)


def test_index_rejects_correct_worktree_manifest_when_placeholder_is_staged(
    tmp_path: Path,
) -> None:
    _init_repository(tmp_path)
    payload = b"staged evidence"
    (tmp_path / "evidence.txt").write_bytes(payload)
    _write_manifest(tmp_path, [("0" * 64, "evidence.txt")])
    _git(tmp_path, "add", "evidence.txt", "checksums.sha256")

    manifest, lines = _write_built_manifest(tmp_path)

    assert lines == [f"{_digest(payload)}  evidence.txt"]
    with pytest.raises(
        verifier.ChecksumVerificationError,
        match="worktree manifest bytes do not match Git index snapshot",
    ):
        verifier.verify_checksums(root=tmp_path, manifest=manifest)


def test_head_rejects_correct_worktree_manifest_when_committed_manifest_is_bad(
    tmp_path: Path,
) -> None:
    _init_repository(tmp_path)
    payload = b"committed evidence"
    (tmp_path / "evidence.txt").write_bytes(payload)
    _write_manifest(tmp_path, [("0" * 64, "evidence.txt")])
    _git(tmp_path, "add", "evidence.txt", "checksums.sha256")
    _git(tmp_path, "commit", "--quiet", "-m", "bad manifest")

    manifest, lines = _write_built_manifest(tmp_path)

    assert lines == [f"{_digest(payload)}  evidence.txt"]
    with pytest.raises(
        verifier.ChecksumVerificationError,
        match="worktree manifest bytes do not match Git head snapshot",
    ):
        verifier.verify_checksums(
            root=tmp_path,
            manifest=manifest,
            tracked_policy="head",
        )


def test_builder_rejects_nonregular_git_mode(tmp_path: Path) -> None:
    _init_repository(tmp_path)
    target = tmp_path / "target.txt"
    target.write_bytes(b"target.txt")
    object_id = _git(tmp_path, "hash-object", "-w", "target.txt").decode().strip()
    _git(tmp_path, "update-index", "--add", "--cacheinfo", f"120000,{object_id},link.txt")

    with pytest.raises(RuntimeError, match="not a regular Git file"):
        builder.build(tmp_path / "checksums.sha256", root=tmp_path)


def test_builder_output_must_remain_inside_repository(tmp_path: Path) -> None:
    _init_repository(tmp_path)
    (tmp_path / "tracked.txt").write_bytes(b"tracked")
    _git(tmp_path, "add", "tracked.txt")
    outside = tmp_path.parent / f"{tmp_path.name}-outside.sha256"

    with pytest.raises(RuntimeError, match="inside the repository root"):
        builder.build(outside, root=tmp_path)


def test_reserved_components_are_excluded_case_insensitively(tmp_path: Path) -> None:
    _init_repository(tmp_path)
    (tmp_path / "keep.txt").write_bytes(b"keep")
    reserved = tmp_path / "data" / "Raw"
    reserved.parent.mkdir()
    reserved.mkdir()
    (reserved / "secret.bin").write_bytes(b"not-in-source-manifest")
    nested = tmp_path / "src" / "package" / "raw"
    nested.mkdir(parents=True)
    (nested / "tracked.txt").write_bytes(b"must-remain-covered")
    _git(tmp_path, "add", "keep.txt", "data/Raw/secret.bin", "src/package/raw/tracked.txt")

    manifest, lines = _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")

    assert lines == [
        f"{_digest(b'keep')}  keep.txt",
        f"{_digest(b'must-remain-covered')}  src/package/raw/tracked.txt",
    ]
    result = verifier.verify_checksums(root=tmp_path, manifest=manifest)
    assert result.files_verified == 2


def test_verifier_rejects_git_environment_redirection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_repository(tmp_path)
    (tmp_path / "tracked.txt").write_bytes(b"tracked")
    _git(tmp_path, "add", "tracked.txt")
    _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")
    monkeypatch.setenv("GIT_INDEX_FILE", str(tmp_path / "alternate-index"))

    with pytest.raises(verifier.ChecksumVerificationError, match="environment overrides"):
        verifier.verify_checksums(root=tmp_path)


def test_snapshot_refresh_detects_mode_only_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_repository(tmp_path)
    (tmp_path / "tracked.txt").write_bytes(b"tracked")
    _git(tmp_path, "add", "tracked.txt")
    _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")
    original = verifier._git_snapshot
    calls = 0

    def drifting_snapshot(*args, **kwargs):
        nonlocal calls
        snapshot = original(*args, **kwargs)
        calls += 1
        if calls != 2:
            return snapshot
        entries = list(snapshot.entries)
        relative, entry = entries[0]
        entries[0] = (
            relative,
            verifier._GitTrackedEntry(
                mode="100755" if entry.mode == "100644" else "100644",
                object_id=entry.object_id,
                content_digest=entry.content_digest,
            ),
        )
        return verifier._GitSnapshot(
            policy=snapshot.policy,
            head_commit=snapshot.head_commit,
            head_tree=snapshot.head_tree,
            entries=tuple(entries),
            manifest_mode=snapshot.manifest_mode,
            manifest_object_id=snapshot.manifest_object_id,
            manifest_payload=snapshot.manifest_payload,
            snapshot_sha256=snapshot.snapshot_sha256,
        )

    monkeypatch.setattr(verifier, "_git_snapshot", drifting_snapshot)
    with pytest.raises(verifier.ChecksumVerificationError, match="snapshot changed"):
        verifier.verify_checksums(root=tmp_path)


def test_verifier_uses_absolute_hardened_git_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_repository(tmp_path)
    (tmp_path / "tracked.txt").write_bytes(b"tracked")
    _git(tmp_path, "add", "tracked.txt")
    _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")
    real_run = subprocess.run
    observed: list[list[str]] = []

    def capture(command: list[str], **kwargs):
        observed.append(command)
        return real_run(command, **kwargs)

    monkeypatch.setattr(verifier.subprocess, "run", capture)
    verifier.verify_checksums(root=tmp_path)

    assert observed
    assert all(Path(command[0]).is_absolute() for command in observed)
    assert all(
        command[1:5]
        == [
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.untrackedCache=false",
        ]
        for command in observed
    )


def test_verifier_rejects_successful_git_read_with_stderr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _init_repository(tmp_path)
    (tmp_path / "tracked.txt").write_bytes(b"tracked")
    _git(tmp_path, "add", "tracked.txt")
    _write_built_manifest(tmp_path)
    _git(tmp_path, "add", "checksums.sha256")

    def emit_warning(root: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(
            verifier._git_command(*arguments),
            0,
            stdout=b"",
            stderr=b"warning: incomplete filesystem traversal\n",
        )

    monkeypatch.setattr(verifier, "_run_git", emit_warning)
    with pytest.raises(verifier.ChecksumVerificationError, match="unexpected stderr"):
        verifier.verify_checksums(root=tmp_path)
