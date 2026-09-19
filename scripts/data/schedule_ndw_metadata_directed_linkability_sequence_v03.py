#!/usr/bin/env python3
"""Schedule the six metadata-only NDW v0.3 snapshots in UTC order.

The scheduler only waits, invokes the checked-in single-slot runner, and
records compact progress.  Feed acquisition and all scientific decisions stay
inside the single-slot runner.  No traffic observation value is read here.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Sequence


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.data import (  # noqa: E402
    probe_ndw_current_structured_linkability_v02 as v02,
)
from scripts.data import (  # noqa: E402
    probe_ndw_metadata_directed_linkability_sequence_v03 as slot_runner,
)


DEFAULT_CONFIG = (
    ROOT
    / "configs"
    / "observations"
    / "ndw_metadata_directed_linkability_sequence_v0.3.json"
)
DEFAULT_SLOT_RUNNER = (
    ROOT / "scripts" / "data" / "probe_ndw_metadata_directed_linkability_sequence_v03.py"
)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _resolved_statuses(config: dict[str, Any]) -> set[str]:
    decision = config["decision_rule"]
    return {
        decision["successful_metadata_status"],
        *decision["scientific_negative_statuses"],
        *decision["resolved_without_snapshot_statuses"],
    }


def _slot_command(
    *,
    python_executable: str,
    runner_path: Path,
    config_path: Path,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
    slot_id: str,
    prior_summary_paths: Sequence[Path],
) -> list[str]:
    command = [
        python_executable,
        str(runner_path),
        "--config",
        str(config_path),
        "--output-dir",
        str(output_dir),
        "--source-commit",
        source_commit,
        "--server-execution-ack",
        server_execution_ack,
        "--slot-id",
        slot_id,
    ]
    for path in prior_summary_paths:
        command.extend(["--prior-summary", str(path)])
    return command


def _launch_slot(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        check=False,
        capture_output=True,
        text=True,
    )


def _wait_until(
    scheduled_at: datetime,
    *,
    clock: Callable[[], datetime],
    sleeper: Callable[[float], None],
) -> datetime:
    while True:
        observed_at = clock()
        if observed_at.tzinfo is None:
            raise ValueError("scheduler clock must be timezone-aware")
        observed_at = observed_at.astimezone(timezone.utc)
        remaining = (scheduled_at - observed_at).total_seconds()
        if remaining <= 0.0:
            return observed_at
        sleeper(remaining)


def _clock_utc(clock: Callable[[], datetime]) -> datetime:
    observed_at = clock()
    if observed_at.tzinfo is None:
        raise ValueError("scheduler clock must be timezone-aware")
    return observed_at.astimezone(timezone.utc)


def _base_sequence_summary(
    config: dict[str, Any], source_commit: str, started_at: datetime
) -> dict[str, Any]:
    return {
        "schema_version": config["schema_version"],
        "probe_id": config["probe_id"],
        "sequence_id": config["snapshot_sequence"]["sequence_id"],
        "source_commit": source_commit,
        "status": "RUNNING",
        "started_at_utc": started_at.isoformat(),
        "updated_at_utc": started_at.isoformat(),
        "resolved_slot_count": 0,
        "planned_slot_count": len(config["snapshot_sequence"]["slots"]),
        "slot_results": [],
        "traffic_values_read": False,
    }


def run_sequence(
    config_path: Path,
    output_dir: Path,
    source_commit: str,
    server_execution_ack: str,
    *,
    runner_path: Path = DEFAULT_SLOT_RUNNER,
    python_executable: str = sys.executable,
    clock: Callable[[], datetime] = _now_utc,
    sleeper: Callable[[float], None] = time.sleep,
    launcher: Callable[[Sequence[str]], subprocess.CompletedProcess[str]] = _launch_slot,
) -> dict[str, Any]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    v02._require_server_execution(config, server_execution_ack)
    slots = slot_runner._validate_sequence_config(config)
    slot_runner._frozen_vild_contract(config["feeds"]["vild_topology"])
    if not runner_path.is_file():
        raise FileNotFoundError(f"single-slot runner does not exist: {runner_path}")
    resolved_statuses = _resolved_statuses(config)
    sequence = config["snapshot_sequence"]
    maximum_lateness = float(sequence["maximum_slot_start_lateness_seconds"])
    maximum_attempts = int(sequence["maximum_technical_attempts_per_slot"])
    retry_interval = float(sequence["technical_retry_interval_seconds"])
    retryable_statuses = set(sequence["retryable_technical_statuses"])

    started_at = _clock_utc(clock)
    output_dir.mkdir(parents=True, exist_ok=False)
    summary_path = output_dir / "run-summary.json"
    log_path = output_dir / "run.log"
    summary = _base_sequence_summary(config, source_commit, started_at)
    prior_paths: list[Path] = []

    with log_path.open("x", encoding="utf-8", newline="\n") as log_handle:
        v02._log(
            log_handle,
            "SEQUENCE_STARTED",
            sequence_id=summary["sequence_id"],
            planned_slot_count=len(slots),
        )
        v02._write_json(summary_path, summary)

        for slot in slots:
            slot_id = str(slot["slot_id"])
            scheduled_at = v02._parse_utc(str(slot["scheduled_at_utc"]))
            first_launch_at = _wait_until(scheduled_at, clock=clock, sleeper=sleeper)
            latest_launch_at = scheduled_at + timedelta(seconds=maximum_lateness)
            slot_result: dict[str, Any] = {
                "slot_id": slot_id,
                "scheduled_at_utc": scheduled_at.isoformat(),
                "status": "RUNNING",
                "attempts": [],
            }
            summary["slot_results"].append(slot_result)
            launch_at = first_launch_at

            for attempt_number in range(1, maximum_attempts + 1):
                if attempt_number > 1:
                    launch_at = _clock_utc(clock)
                    if launch_at > latest_launch_at:
                        summary["status"] = "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
                        slot_result["status"] = "UNRESOLVED"
                        summary["unresolved_slot"] = {
                            "slot_id": slot_id,
                            "reason": "TECHNICAL_RETRY_WINDOW_EXHAUSTED",
                            "runner_status": slot_result["attempts"][-1]["status"],
                            "attempt_count": len(slot_result["attempts"]),
                        }
                        summary["updated_at_utc"] = launch_at.isoformat()
                        v02._write_json(summary_path, summary)
                        v02._log(
                            log_handle,
                            "SEQUENCE_STOPPED",
                            slot_id=slot_id,
                            reason="TECHNICAL_RETRY_WINDOW_EXHAUSTED",
                        )
                        return summary

                launch_lateness = (launch_at - scheduled_at).total_seconds()
                attempt_output = output_dir / slot_id / f"attempt-{attempt_number:02d}"
                command = _slot_command(
                    python_executable=python_executable,
                    runner_path=runner_path,
                    config_path=config_path,
                    output_dir=attempt_output,
                    source_commit=source_commit,
                    server_execution_ack=server_execution_ack,
                    slot_id=slot_id,
                    prior_summary_paths=prior_paths,
                )
                v02._log(
                    log_handle,
                    "SLOT_ATTEMPT_LAUNCHED",
                    slot_id=slot_id,
                    attempt_number=attempt_number,
                    scheduled_at_utc=scheduled_at.isoformat(),
                    launch_lateness_seconds=launch_lateness,
                    prior_summary_count=len(prior_paths),
                )
                completed = launcher(command)
                child_summary_path = attempt_output / "run-summary.json"
                attempt_record: dict[str, Any] = {
                    "attempt_number": attempt_number,
                    "launch_lateness_seconds": launch_lateness,
                    "runner_return_code": completed.returncode,
                    "summary_path": str(child_summary_path.relative_to(output_dir)),
                }
                slot_result["attempts"].append(attempt_record)

                if not child_summary_path.is_file():
                    attempt_record["status"] = "SUMMARY_MISSING"
                    slot_result["status"] = "UNRESOLVED"
                    summary["status"] = "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
                    summary["unresolved_slot"] = {
                        "slot_id": slot_id,
                        "reason": "SINGLE_SLOT_SUMMARY_MISSING",
                        "runner_return_code": completed.returncode,
                        "attempt_count": attempt_number,
                    }
                    summary["updated_at_utc"] = _clock_utc(clock).isoformat()
                    v02._write_json(summary_path, summary)
                    v02._log(
                        log_handle,
                        "SEQUENCE_STOPPED",
                        slot_id=slot_id,
                        reason="SINGLE_SLOT_SUMMARY_MISSING",
                    )
                    return summary

                child = json.loads(child_summary_path.read_text(encoding="utf-8"))
                if (
                    child.get("sequence_id") != summary["sequence_id"]
                    or child.get("slot_id") != slot_id
                    or child.get("traffic_values_read") is not False
                ):
                    attempt_record["status"] = "SUMMARY_CONTRACT_MISMATCH"
                    slot_result["status"] = "UNRESOLVED"
                    summary["status"] = "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
                    summary["unresolved_slot"] = {
                        "slot_id": slot_id,
                        "reason": "SINGLE_SLOT_SUMMARY_CONTRACT_MISMATCH",
                        "runner_return_code": completed.returncode,
                        "attempt_count": attempt_number,
                    }
                    summary["updated_at_utc"] = _clock_utc(clock).isoformat()
                    v02._write_json(summary_path, summary)
                    v02._log(
                        log_handle,
                        "SEQUENCE_STOPPED",
                        slot_id=slot_id,
                        reason="SINGLE_SLOT_SUMMARY_CONTRACT_MISMATCH",
                    )
                    return summary

                status = str(child.get("status"))
                attempt_record["status"] = status
                summary["updated_at_utc"] = _clock_utc(clock).isoformat()
                v02._write_json(summary_path, summary)
                v02._log(
                    log_handle,
                    "SLOT_ATTEMPT_RESOLVED"
                    if status in resolved_statuses
                    else "SLOT_ATTEMPT_UNRESOLVED",
                    slot_id=slot_id,
                    attempt_number=attempt_number,
                    status=status,
                    runner_return_code=completed.returncode,
                )

                if launch_lateness > maximum_lateness and status != "PLANNED_SLOT_MISSED":
                    slot_result["status"] = "UNRESOLVED"
                    summary["status"] = "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
                    summary["unresolved_slot"] = {
                        "slot_id": slot_id,
                        "reason": "LATE_SLOT_WAS_NOT_RECORDED_AS_MISSED",
                        "runner_status": status,
                        "attempt_count": attempt_number,
                    }
                    v02._write_json(summary_path, summary)
                    v02._log(
                        log_handle,
                        "SEQUENCE_STOPPED",
                        slot_id=slot_id,
                        reason="LATE_SLOT_WAS_NOT_RECORDED_AS_MISSED",
                    )
                    return summary

                if status in resolved_statuses:
                    slot_result.update(
                        {
                            "launch_lateness_seconds": launch_lateness,
                            "status": status,
                            "runner_return_code": completed.returncode,
                            "summary_path": attempt_record["summary_path"],
                            "attempt_count": attempt_number,
                        }
                    )
                    prior_paths.append(child_summary_path)
                    summary["resolved_slot_count"] = len(prior_paths)
                    v02._write_json(summary_path, summary)
                    break

                if status not in retryable_statuses:
                    slot_result["status"] = "UNRESOLVED"
                    summary["status"] = "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
                    summary["unresolved_slot"] = {
                        "slot_id": slot_id,
                        "reason": "SINGLE_SLOT_STATUS_UNRESOLVED",
                        "runner_status": status,
                        "attempt_count": attempt_number,
                    }
                    v02._write_json(summary_path, summary)
                    v02._log(
                        log_handle,
                        "SEQUENCE_STOPPED",
                        slot_id=slot_id,
                        reason="SINGLE_SLOT_STATUS_UNRESOLVED",
                    )
                    return summary

                if attempt_number >= maximum_attempts:
                    slot_result["status"] = "UNRESOLVED"
                    summary["status"] = "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
                    summary["unresolved_slot"] = {
                        "slot_id": slot_id,
                        "reason": "TECHNICAL_RETRY_ATTEMPTS_EXHAUSTED",
                        "runner_status": status,
                        "attempt_count": attempt_number,
                    }
                    v02._write_json(summary_path, summary)
                    v02._log(
                        log_handle,
                        "SEQUENCE_STOPPED",
                        slot_id=slot_id,
                        reason="TECHNICAL_RETRY_ATTEMPTS_EXHAUSTED",
                    )
                    return summary

                retry_decision_at = _clock_utc(clock)
                if retry_decision_at + timedelta(seconds=retry_interval) > latest_launch_at:
                    slot_result["status"] = "UNRESOLVED"
                    summary["status"] = "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
                    summary["unresolved_slot"] = {
                        "slot_id": slot_id,
                        "reason": "TECHNICAL_RETRY_WINDOW_EXHAUSTED",
                        "runner_status": status,
                        "attempt_count": attempt_number,
                    }
                    summary["updated_at_utc"] = retry_decision_at.isoformat()
                    v02._write_json(summary_path, summary)
                    v02._log(
                        log_handle,
                        "SEQUENCE_STOPPED",
                        slot_id=slot_id,
                        reason="TECHNICAL_RETRY_WINDOW_EXHAUSTED",
                    )
                    return summary

                v02._log(
                    log_handle,
                    "SLOT_TECHNICAL_RETRY_WAIT",
                    slot_id=slot_id,
                    completed_attempt=attempt_number,
                    retry_interval_seconds=retry_interval,
                )
                _wait_until(
                    retry_decision_at + timedelta(seconds=retry_interval),
                    clock=clock,
                    sleeper=sleeper,
                )

        summary["status"] = "SEQUENCE_COMPLETE"
        summary["updated_at_utc"] = _clock_utc(clock).isoformat()
        v02._write_json(summary_path, summary)
        v02._log(
            log_handle,
            "SEQUENCE_COMPLETE",
            resolved_slot_count=summary["resolved_slot_count"],
        )
    return summary


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Schedule the six metadata-only NDW v0.3 snapshots."
    )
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
    print(
        v02._compact_json(
            {"status": result["status"], "output_dir": str(args.output_dir)}
        )
    )
    return 0 if result["status"] == "SEQUENCE_COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
