"""Stdin-only CLI for the non-authorizing machine-binding alias preflight.

The CLI reads bounded exact bytes from standard input, resolves one scheduling
alias, emits a canonical ``NOT_RUN`` diagnostic, and exits nonzero.  It accepts
no path, host, account, command, connection, or scheduler argument and has no
process-launch, network, simulation, or training capability.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import BinaryIO

if __package__:
    from cascade_pinn.repro.machine_binding_preflight_v05 import (
        MAX_DEPLOYMENT_MAP_BYTES,
        NOT_RUN_EXIT_CODE,
        canonical_report_bytes,
        invalid_stdin_report,
        resolve_host_alias,
    )
else:  # pragma: no cover - direct CLI import path
    _ROOT = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_ROOT / "src"))
    from cascade_pinn.repro.machine_binding_preflight_v05 import (  # noqa: E402
        MAX_DEPLOYMENT_MAP_BYTES,
        NOT_RUN_EXIT_CODE,
        canonical_report_bytes,
        invalid_stdin_report,
        resolve_host_alias,
    )


def _read_bounded_stdin(stream: BinaryIO) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = stream.read(min(65_536, MAX_DEPLOYMENT_MAP_BYTES + 1 - total))
        if type(chunk) is not bytes:
            raise ValueError("standard input did not return exact bytes")
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if total > MAX_DEPLOYMENT_MAP_BYTES:
            raise ValueError("standard-input deployment map exceeds the fixed byte bound")
    return b"".join(chunks)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Resolve an exact deployment map from stdin and remain NOT_RUN."
    )
    parser.add_argument("--alias", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        raw = _read_bounded_stdin(sys.stdin.buffer)
    except (OSError, ValueError):
        report = invalid_stdin_report()
    else:
        report = resolve_host_alias(raw, args.alias)
    sys.stdout.buffer.write(canonical_report_bytes(report))
    return NOT_RUN_EXIT_CODE


if __name__ == "__main__":  # pragma: no cover - direct CLI entry point
    raise SystemExit(main())
