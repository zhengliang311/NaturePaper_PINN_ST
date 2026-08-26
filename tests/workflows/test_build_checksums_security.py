from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from scripts import build_checksums as builder


def _git(root: Path, *arguments: str) -> None:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=root,
        check=False,
        capture_output=True,
    )
    assert completed.returncode == 0, completed.stderr.decode(
        "utf-8", errors="replace"
    )


def _staged_repository(root: Path) -> None:
    _git(root, "init", "--quiet")
    tracked = root / "tracked.txt"
    tracked.write_bytes(b"tracked")
    _git(root, "add", "tracked.txt")


def test_library_rejects_parent_relative_output(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    _staged_repository(repository)

    with pytest.raises(RuntimeError, match="remain inside"):
        builder.build(Path("../outside.sha256"), root=repository)


@pytest.mark.parametrize(
    "variable",
    [
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_REPLACE_REF_BASE",
        "GIT_CONFIG_COUNT",
        "GIT_SHALLOW_FILE",
        "GIT_TRACE",
    ],
)
def test_rejects_git_environment_redirection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    variable: str,
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    _staged_repository(repository)
    monkeypatch.setenv(variable, os.fspath(tmp_path / "attacker-controlled"))

    with pytest.raises(RuntimeError, match="environment overrides"):
        builder.build(repository / "checksums.sha256", root=repository)


def test_rejects_repository_subdirectory_as_root(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    _staged_repository(repository)
    nested = repository / "nested"
    nested.mkdir()

    with pytest.raises(RuntimeError, match="repository root"):
        builder.build(nested / "checksums.sha256", root=nested)


def test_rejects_empty_eligible_snapshot(tmp_path: Path) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    _git(repository, "init", "--quiet")
    output = repository / "checksums.sha256"
    output.write_text("placeholder\n", encoding="utf-8")
    _git(repository, "add", "checksums.sha256")

    with pytest.raises(RuntimeError, match="no eligible entries"):
        builder.build(output, root=repository)


def test_builder_uses_absolute_hardened_git_command(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    _staged_repository(repository)
    real_run = subprocess.run
    observed: list[list[str]] = []

    def capture(command: list[str], **kwargs):
        observed.append(command)
        return real_run(command, **kwargs)

    monkeypatch.setattr(builder.subprocess, "run", capture)
    builder.build(repository / "checksums.sha256", root=repository)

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


def test_builder_rejects_successful_git_read_with_stderr(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = tmp_path / "repo"
    repository.mkdir()
    _staged_repository(repository)

    def emit_warning(root: Path, *arguments: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(
            builder._git_command(*arguments),
            0,
            stdout=b"",
            stderr=b"warning: incomplete filesystem traversal\n",
        )

    monkeypatch.setattr(builder, "_run_git", emit_warning)
    with pytest.raises(RuntimeError, match="unexpected stderr"):
        builder.build(repository / "checksums.sha256", root=repository)
