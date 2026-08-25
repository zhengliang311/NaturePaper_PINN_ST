"""Create a deterministic SHA256 manifest for tracked research assets.

The script excludes Git internals, raw/restricted data, run outputs, the output
manifest itself, and common caches.  The manifest uses POSIX relative paths so
it is portable across Windows and Linux.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "checksums.sha256"
EXCLUDED_PARTS = {
    ".git",
    ".pytest_cache",
    "__pycache__",
    ".venv",
    ".agents",
    ".codex",
    "patches",
    "raw",
    "interim",
    "processed",
    "locked_test",
    "runs",
    "checkpoints",
}


def included(path: Path, output: Path) -> bool:
    relative = path.relative_to(ROOT)
    if path.resolve() == output.resolve():
        return False
    if any(part in EXCLUDED_PARTS for part in relative.parts):
        return False
    return path.is_file()


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def build(output: Path) -> list[str]:
    completed = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"cannot enumerate tracked files: {message}")
    paths = []
    for raw_relative in completed.stdout.split(b"\0"):
        if not raw_relative:
            continue
        relative = Path(raw_relative.decode("utf-8"))
        path = ROOT / relative
        if not path.exists():
            raise RuntimeError(f"tracked path is absent from the worktree: {relative.as_posix()}")
        if path.is_symlink():
            raise RuntimeError(
                "tracked symbolic links require an explicit hash policy: "
                f"{relative.as_posix()}"
            )
        if included(path, output):
            paths.append(path)
    paths.sort(key=lambda path: path.relative_to(ROOT).as_posix())
    return [f"{digest(path)}  {path.relative_to(ROOT).as_posix()}" for path in paths]


def atomic_write(output: Path, lines: list[str]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{output.name}.", dir=output.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(lines) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, output)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    output = args.output.resolve()
    lines = build(output)
    atomic_write(output, lines)
    print(f"wrote {len(lines)} entries to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
