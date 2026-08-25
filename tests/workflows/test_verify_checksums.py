from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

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

    result = verifier.verify_checksums(root=tmp_path)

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
        verifier.verify_checksums(root=tmp_path)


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
        verifier.verify_checksums(root=tmp_path)


def test_rejects_duplicate_paths_before_hashing(tmp_path: Path) -> None:
    payload = b"same"
    (tmp_path / "file.txt").write_bytes(payload)
    record = (_digest(payload), "file.txt")
    _write_manifest(tmp_path, [record, record])

    with pytest.raises(verifier.ChecksumVerificationError, match="duplicate"):
        verifier.verify_checksums(root=tmp_path)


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
        verifier.verify_checksums(root=tmp_path)


def test_rejects_missing_file(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [("a" * 64, "missing.txt")])
    with pytest.raises(verifier.ChecksumVerificationError, match="missing"):
        verifier.verify_checksums(root=tmp_path)


def test_rejects_directory_entry(tmp_path: Path) -> None:
    (tmp_path / "directory").mkdir()
    _write_manifest(tmp_path, [("a" * 64, "directory")])
    with pytest.raises(verifier.ChecksumVerificationError, match="regular file"):
        verifier.verify_checksums(root=tmp_path)


def test_rejects_checksum_mismatch_without_disclosing_file_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    canary_content = "DO_NOT_DISCLOSE_THIS_CONTENT"
    (tmp_path / "file.txt").write_text(canary_content, encoding="utf-8")
    _write_manifest(tmp_path, [("0" * 64, "file.txt")])

    exit_code = verifier.main(["--root", str(tmp_path)])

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
        verifier.verify_checksums(root=tmp_path)


def test_rejects_hardlink_alias_of_manifest_when_supported(tmp_path: Path) -> None:
    manifest = tmp_path / "checksums.sha256"
    manifest.write_text(f"{'0' * 64}  alias.sha256\n", encoding="utf-8")
    alias = tmp_path / "alias.sha256"
    try:
        alias.hardlink_to(manifest)
    except OSError:
        pytest.skip("hard links are unavailable on this filesystem")

    with pytest.raises(verifier.ChecksumVerificationError, match="include itself"):
        verifier.verify_checksums(root=tmp_path)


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
        verifier.verify_checksums(root=tmp_path)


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
        verifier.verify_checksums(root=tmp_path)


def test_rejects_symlink_manifest_when_supported(tmp_path: Path) -> None:
    real_manifest = tmp_path / "real.sha256"
    real_manifest.write_text(f"{'0' * 64}  missing.txt\n", encoding="utf-8")
    manifest = tmp_path / "checksums.sha256"
    try:
        manifest.symlink_to(real_manifest)
    except OSError:
        pytest.skip("symbolic links are unavailable on this filesystem")

    with pytest.raises(verifier.ChecksumVerificationError, match="symbolic link"):
        verifier.verify_checksums(root=tmp_path)


def test_rejects_manifest_outside_root(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    manifest = tmp_path / "checksums.sha256"
    manifest.write_text(f"{'0' * 64}  missing.txt\n", encoding="utf-8")

    with pytest.raises(verifier.ChecksumVerificationError, match="outside"):
        verifier.verify_checksums(root=root, manifest=manifest)


def test_cli_success_reports_only_entry_count(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    payload = b"content"
    (tmp_path / "file.txt").write_bytes(payload)
    _write_manifest(tmp_path, [(_digest(payload), "file.txt")])

    exit_code = verifier.main(["--root", str(tmp_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.strip() == "verified 1 files"
    assert captured.err == ""
