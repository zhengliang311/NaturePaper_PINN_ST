"""Emit a read-only, credential-free compute preflight report.

Run this script only after the server host key has been verified out of band and
authentication is provided by a project-specific SSH key.  It never reads the
general process environment and never prints a username, home path, raw host
name, SSH configuration, or credential.  The report is infrastructure evidence,
not a scientific Gate result.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence


PACKAGE_NAMES = ("numpy", "scipy", "pandas", "pyarrow", "pydantic", "torch")


def _run(command: Sequence[str], *, cwd: Path) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            list(command),
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "exit_code": None, "value": type(exc).__name__}
    output = completed.stdout.strip().splitlines()
    return {
        "available": completed.returncode == 0,
        "exit_code": completed.returncode,
        "value": output[0][:500] if output else "",
    }


def _git_state(repo: Path) -> dict[str, Any]:
    commit = _run(("git", "rev-parse", "HEAD"), cwd=repo)
    status = _run(("git", "status", "--porcelain", "--untracked-files=normal"), cwd=repo)
    return {
        "repository": bool(commit["available"]),
        "commit": commit["value"] if commit["available"] else None,
        "clean": bool(status["available"] and not status["value"]),
        "status_probe_ok": bool(status["available"]),
    }


def _package_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in PACKAGE_NAMES:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _gpu_inventory(repo: Path) -> dict[str, Any]:
    query = _run(
        (
            "nvidia-smi",
            "--query-gpu=uuid,name,memory.total,driver_version",
            "--format=csv,noheader,nounits",
        ),
        cwd=repo,
    )
    if not query["available"]:
        return {"probe_ok": False, "count": 0, "devices": []}
    raw = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=uuid,name,memory.total,driver_version",
            "--format=csv,noheader,nounits",
        ],
        cwd=repo,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        check=False,
    )
    devices = []
    for line in raw.stdout.splitlines():
        fields = [field.strip() for field in line.split(",", 3)]
        if len(fields) == 4:
            devices.append(
                {
                    "uuid": fields[0],
                    "name": fields[1],
                    "memory_total_mib": fields[2],
                    "driver_version": fields[3],
                }
            )
    return {"probe_ok": raw.returncode == 0, "count": len(devices), "devices": devices}


def _cpu_model() -> str:
    value = platform.processor().strip()
    if value:
        return value[:500]
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.is_file():
        for line in cpuinfo.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("model name") and ":" in line:
                return line.split(":", 1)[1].strip()[:500]
    return "UNKNOWN"


def _canonical_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_report(
    *,
    repo: Path,
    host_alias: str,
    role: str,
    expected_commit: str | None,
    minimum_free_gib: float,
) -> dict[str, Any]:
    repo = repo.resolve()
    if role not in {"cpu", "gpu"}:
        raise ValueError("role must be cpu or gpu")
    if not host_alias.strip():
        raise ValueError("host_alias must be non-empty")
    if not repo.is_dir():
        raise ValueError("repo must be an existing directory")
    if not (minimum_free_gib >= 0.0):
        raise ValueError("minimum_free_gib must be non-negative")

    git = _git_state(repo)
    disk = shutil.disk_usage(repo)
    free_gib = disk.free / (1024**3)
    gpu = _gpu_inventory(repo)
    package_versions = _package_versions()
    checks = {
        "git_repository": git["repository"],
        "git_clean": git["clean"],
        "expected_commit_matches": bool(
            expected_commit is None or git["commit"] == expected_commit
        ),
        "numpy_available": package_versions["numpy"] is not None,
        "minimum_disk_available": free_gib >= minimum_free_gib,
        "gpu_available_for_gpu_role": bool(role == "cpu" or gpu["count"] > 0),
    }
    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "report_type": "READ_ONLY_COMPUTE_PREFLIGHT",
        "scientific_gate_evidence": False,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "host_alias": host_alias.strip(),
        "host_identifier_sha256": hashlib.sha256(socket.gethostname().encode()).hexdigest(),
        "role": role,
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
            "cpu_model": _cpu_model(),
        },
        "git": git,
        "packages": package_versions,
        "tools": {
            "git": _run(("git", "--version"), cwd=repo),
            "sumo": _run(("sumo", "--version"), cwd=repo),
        },
        "gpu": gpu,
        "storage": {
            "total_bytes": disk.total,
            "free_bytes": disk.free,
            "minimum_free_gib": minimum_free_gib,
        },
        "checks": checks,
        "ready_for_exploratory_compute": all(checks.values()),
        "confirmatory_compute_authorized": False,
    }
    payload["preflight_payload_sha256"] = _canonical_hash(payload)
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--host-alias", required=True)
    parser.add_argument("--role", choices=("cpu", "gpu"), required=True)
    parser.add_argument("--expected-commit")
    parser.add_argument("--minimum-free-gib", type=float, default=20.0)
    args = parser.parse_args(argv)
    report = build_report(
        repo=args.repo,
        host_alias=args.host_alias,
        role=args.role,
        expected_commit=args.expected_commit,
        minimum_free_gib=args.minimum_free_gib,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ready_for_exploratory_compute"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
