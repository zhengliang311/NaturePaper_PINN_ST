#!/usr/bin/env python3
"""Run a new six-slot NDW sequence with one server-side VILD acquisition."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.data import (  # noqa: E402
    probe_ndw_metadata_directed_linkability_sequence_v04 as slot_runner,
)
from scripts.data import (  # noqa: E402
    schedule_ndw_metadata_directed_linkability_sequence_v03 as previous_scheduler,
)

v02 = slot_runner.v02
previous = slot_runner.previous
DEFAULT_CONFIG = slot_runner.DEFAULT_CONFIG
DEFAULT_SLOT_RUNNER = (
    ROOT / "scripts" / "data" / "probe_ndw_metadata_directed_linkability_sequence_v04.py"
)


def run_sequence(
    config_path: Path,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
    *,
    runner_path: Path = DEFAULT_SLOT_RUNNER,
    python_executable: str = sys.executable,
    clock: Callable = previous_scheduler._now_utc,
    sleeper: Callable[[float], None] = time.sleep,
    launcher: Callable[[Sequence[str]], subprocess.CompletedProcess[str]] = previous_scheduler._launch_slot,
) -> dict[str, Any]:
    config = slot_runner.load_config(config_path)
    v02._require_server_execution(config, server_execution_ack)
    if not runner_path.is_file():
        raise FileNotFoundError(f"single-slot runner does not exist: {runner_path}")
    started_at = previous_scheduler._clock_utc(clock)
    with tempfile.TemporaryDirectory(prefix="ndw_sequence_v04_") as temporary:
        temporary_dir = Path(temporary)
        feed = previous._feed(config, "vild_topology")
        archive_path = temporary_dir / feed["temporary_filename"]
        try:
            receipt = v02._curl_fetch(
                feed, archive_path, int(config["download"]["curl_timeout_seconds"])
            )
            graph = previous._parse_vild_archive(archive_path, feed)
        except Exception as exc:
            output_dir.mkdir(parents=True, exist_ok=False)
            result = previous_scheduler._base_sequence_summary(
                config, source_commit, started_at
            )
            result.update(
                {
                    "status": "SEQUENCE_STOPPED_STATIC_TOPOLOGY_PREFETCH_FAILURE",
                    "updated_at_utc": previous_scheduler._clock_utc(clock).isoformat(),
                    "static_topology_prefetch": {
                        "status": "TECHNICAL_FAILURE",
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    },
                }
            )
            v02._write_json(output_dir / "run-summary.json", result)
            with (output_dir / "run.log").open("x", encoding="utf-8", newline="\n") as log_handle:
                v02._log(
                    log_handle,
                    "SEQUENCE_STOPPED",
                    reason="STATIC_TOPOLOGY_PREFETCH_FAILURE",
                    resolved_slot_count=0,
                )
            return result

        effective_config = temporary_dir / "effective-config.json"
        v02._write_json(effective_config, config)

        def launch_with_prefetched_archive(
            command: Sequence[str],
        ) -> subprocess.CompletedProcess[str]:
            return launcher(
                [*command, "--prefetched-vild-archive", str(archive_path)]
            )

        result = previous_scheduler.run_sequence(
            effective_config,
            output_dir,
            source_commit,
            server_execution_ack,
            runner_path=runner_path,
            python_executable=python_executable,
            clock=clock,
            sleeper=sleeper,
            launcher=launch_with_prefetched_archive,
        )
        result["static_topology_prefetch"] = {
            "status": "PREFETCHED_AND_VALIDATED",
            "receipt": receipt,
            "table_identity": list(graph["table_identity"]),
        }
        v02._write_json(output_dir / "run-summary.json", result)
        with (output_dir / "run.log").open("a", encoding="utf-8", newline="\n") as log_handle:
            v02._log(log_handle, "STATIC_TOPOLOGY_PREFETCH_ACCOUNTED")
        return result


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Schedule six prospective NDW metadata slots.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--server-execution-ack", required=True)
    parser.add_argument("--runner", type=Path, default=DEFAULT_SLOT_RUNNER)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    try:
        result = run_sequence(
            args.config,
            args.output_dir,
            args.source_commit,
            args.server_execution_ack,
            runner_path=args.runner,
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(v02._compact_json({"status": "TECHNICAL_FAILURE", "error": str(exc)}))
        return 2
    print(v02._compact_json({"status": result["status"], "output_dir": str(args.output_dir)}))
    return 0 if result["status"] == "SEQUENCE_COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
