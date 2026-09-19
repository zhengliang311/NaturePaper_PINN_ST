"""Focused tests for the NDW v0.3 UTC sequence scheduler.

Each test has an operational consequence:

* ``test_scheduler_waits_and_passes_prior_summaries_in_order`` detects early
  execution, omitted slots, added slots, or unordered history; failure changes
  the waiting loop or command construction before server deployment.
* ``test_scheduler_continues_after_slots_are_recorded_as_missed`` detects an
  invalid stop or replacement after a late slot; failure changes the resolved
  status handling, not the scientific selection rules.
* ``test_scheduler_rejects_a_late_slot_not_recorded_as_missed`` detects a
  single-slot runner result that contradicts the frozen lateness rule; failure
  keeps the sequence stopped until the runner/scheduler boundary is corrected.
* ``test_scheduler_rejects_unfrozen_contract_before_waiting_or_writing`` and
  ``test_scheduler_rejects_missing_runner_before_waiting_or_writing`` detect
  deployment defects that would otherwise consume a fixed observation slot;
  failure keeps both checks ahead of waiting and output creation.
* ``test_scheduler_retries_one_transient_failure_in_the_same_slot`` detects a
  skipped slot, reused attempt directory, or contaminated prior history after
  a transient technical failure; failure changes the bounded retry state.
* ``test_scheduler_stops_when_technical_attempts_are_exhausted`` detects an
  unbounded retry or an advance to the next slot after three failed attempts;
  failure changes the exhaustion decision before server deployment.
* ``test_scheduler_rejects_a_bad_server_ack_before_waiting`` detects delayed
  validation that could consume the first fixed slot before rejecting an
  invalid launch; failure moves the execution precondition ahead of all waits.

All launchers are local fakes that only write compact metadata summaries.  No
feed request, traffic observation read, or traffic evolution is performed.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts.data import (
    schedule_ndw_metadata_directed_linkability_sequence_v03 as scheduler,
)


ROOT = Path(__file__).resolve().parents[2]
BASE_CONFIG = (
    ROOT
    / "configs"
    / "observations"
    / "ndw_metadata_directed_linkability_sequence_v0.3.json"
)


@pytest.fixture
def work_dir() -> Path:
    root = ROOT / ".ndw_scheduler_v03_test_work"
    root.mkdir(exist_ok=True)
    case = root / uuid.uuid4().hex
    case.mkdir()
    try:
        yield case
    finally:
        shutil.rmtree(case)
        try:
            root.rmdir()
        except OSError:
            pass


@pytest.fixture(autouse=True)
def linux_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(scheduler.v02.platform, "system", lambda: "Linux")


class FakeClock:
    def __init__(self, current: datetime) -> None:
        self.current = current
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self.current

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.current += timedelta(seconds=seconds)


def _write_test_config(path: Path) -> dict:
    config = json.loads(BASE_CONFIG.read_text(encoding="utf-8"))
    start = datetime(2026, 9, 22, tzinfo=timezone.utc)
    for index, slot in enumerate(config["snapshot_sequence"]["slots"]):
        slot["scheduled_at_utc"] = (start + timedelta(seconds=10 * index)).isoformat()
    config["snapshot_sequence"]["cadence_seconds"] = 10
    path.write_text(json.dumps(config), encoding="utf-8")
    return config


def _argument(command: list[str], name: str) -> str:
    return command[command.index(name) + 1]


def _prior_arguments(command: list[str]) -> list[str]:
    return [
        command[index + 1]
        for index, item in enumerate(command)
        if item == "--prior-summary"
    ]


def _write_child_summary(
    command: list[str], config: dict, status: str
) -> subprocess.CompletedProcess[str]:
    output = Path(_argument(command, "--output-dir"))
    output.mkdir(parents=True, exist_ok=False)
    summary = {
        "sequence_id": config["snapshot_sequence"]["sequence_id"],
        "slot_id": _argument(command, "--slot-id"),
        "status": status,
        "selected_event_episode_key": None,
        "traffic_values_read": False,
    }
    (output / "run-summary.json").write_text(json.dumps(summary), encoding="utf-8")
    return subprocess.CompletedProcess(command, 0, stdout="", stderr="")


def test_scheduler_waits_and_passes_prior_summaries_in_order(work_dir: Path) -> None:
    config_path = work_dir / "config.json"
    config = _write_test_config(config_path)
    clock = FakeClock(datetime(2026, 9, 21, 23, 59, 55, tzinfo=timezone.utc))
    commands: list[list[str]] = []

    def launch(command: list[str]) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return _write_child_summary(
            command,
            config,
            "NO_NEW_ELIGIBLE_CURRENT_EVENT",
        )

    output = work_dir / "sequence"
    result = scheduler.run_sequence(
        config_path,
        output,
        "test-commit",
        config["execution_policy"]["required_server_acknowledgement"],
        clock=clock.now,
        sleeper=clock.sleep,
        launcher=launch,
    )

    assert result["status"] == "SEQUENCE_COMPLETE"
    assert result["resolved_slot_count"] == 6
    assert [float(value) for value in clock.sleeps] == [5.0, 10.0, 10.0, 10.0, 10.0, 10.0]
    assert [_argument(command, "--slot-id") for command in commands] == [
        "S01",
        "S02",
        "S03",
        "S04",
        "S05",
        "S06",
    ]
    for index, command in enumerate(commands):
        expected = [
            str(output / f"S{number:02d}" / "attempt-01" / "run-summary.json")
            for number in range(1, index + 1)
        ]
        assert _prior_arguments(command) == expected


def test_scheduler_continues_after_slots_are_recorded_as_missed(work_dir: Path) -> None:
    config_path = work_dir / "config.json"
    config = _write_test_config(config_path)
    clock = FakeClock(datetime(2026, 9, 22, 0, 5, 11, tzinfo=timezone.utc))
    launched: list[str] = []

    def launch(command: list[str]) -> subprocess.CompletedProcess[str]:
        slot_id = _argument(command, "--slot-id")
        launched.append(slot_id)
        scheduled = next(
            slot for slot in config["snapshot_sequence"]["slots"] if slot["slot_id"] == slot_id
        )
        lateness = (
            clock.now() - datetime.fromisoformat(scheduled["scheduled_at_utc"])
        ).total_seconds()
        status = (
            "PLANNED_SLOT_MISSED"
            if lateness > config["snapshot_sequence"]["maximum_slot_start_lateness_seconds"]
            else "NO_NEW_ELIGIBLE_CURRENT_EVENT"
        )
        return _write_child_summary(command, config, status)

    result = scheduler.run_sequence(
        config_path,
        work_dir / "sequence",
        "test-commit",
        config["execution_policy"]["required_server_acknowledgement"],
        clock=clock.now,
        sleeper=clock.sleep,
        launcher=launch,
    )

    assert result["status"] == "SEQUENCE_COMPLETE"
    assert launched == ["S01", "S02", "S03", "S04", "S05", "S06"]
    assert [item["status"] for item in result["slot_results"]] == [
        "PLANNED_SLOT_MISSED",
        "PLANNED_SLOT_MISSED",
        "NO_NEW_ELIGIBLE_CURRENT_EVENT",
        "NO_NEW_ELIGIBLE_CURRENT_EVENT",
        "NO_NEW_ELIGIBLE_CURRENT_EVENT",
        "NO_NEW_ELIGIBLE_CURRENT_EVENT",
    ]


def test_scheduler_rejects_a_late_slot_not_recorded_as_missed(work_dir: Path) -> None:
    config_path = work_dir / "config.json"
    config = _write_test_config(config_path)
    clock = FakeClock(datetime(2026, 9, 22, 0, 5, 1, tzinfo=timezone.utc))

    def launch(command: list[str]) -> subprocess.CompletedProcess[str]:
        return _write_child_summary(
            command,
            config,
            "NO_NEW_ELIGIBLE_CURRENT_EVENT",
        )

    result = scheduler.run_sequence(
        config_path,
        work_dir / "sequence",
        "test-commit",
        config["execution_policy"]["required_server_acknowledgement"],
        clock=clock.now,
        sleeper=clock.sleep,
        launcher=launch,
    )

    assert result["status"] == "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
    assert result["unresolved_slot"] == {
        "slot_id": "S01",
        "reason": "LATE_SLOT_WAS_NOT_RECORDED_AS_MISSED",
        "runner_status": "NO_NEW_ELIGIBLE_CURRENT_EVENT",
        "attempt_count": 1,
    }
    assert len(result["slot_results"]) == 1


def test_scheduler_rejects_unfrozen_contract_before_waiting_or_writing(
    work_dir: Path,
) -> None:
    config_path = work_dir / "config.json"
    config = _write_test_config(config_path)
    config["feeds"]["vild_topology"]["schema_contract"]["status"] = (
        "VILD_DBF_CONTENT_PREFLIGHT_COMPLETE"
    )
    config_path.write_text(json.dumps(config), encoding="utf-8")
    output = work_dir / "sequence"
    clock = FakeClock(datetime(2026, 9, 21, 23, 59, 55, tzinfo=timezone.utc))

    with pytest.raises(scheduler.slot_runner.VildSchemaPreflightRequired):
        scheduler.run_sequence(
            config_path,
            output,
            "test-commit",
            config["execution_policy"]["required_server_acknowledgement"],
            clock=clock.now,
            sleeper=clock.sleep,
            launcher=lambda command: pytest.fail(f"runner launched: {command}"),
        )

    assert clock.sleeps == []
    assert not output.exists()


def test_scheduler_rejects_missing_runner_before_waiting_or_writing(
    work_dir: Path,
) -> None:
    config_path = work_dir / "config.json"
    config = _write_test_config(config_path)
    output = work_dir / "sequence"
    clock = FakeClock(datetime(2026, 9, 21, 23, 59, 55, tzinfo=timezone.utc))

    with pytest.raises(FileNotFoundError, match="single-slot runner does not exist"):
        scheduler.run_sequence(
            config_path,
            output,
            "test-commit",
            config["execution_policy"]["required_server_acknowledgement"],
            runner_path=work_dir / "missing_runner.py",
            clock=clock.now,
            sleeper=clock.sleep,
            launcher=lambda command: pytest.fail(f"runner launched: {command}"),
        )

    assert clock.sleeps == []
    assert not output.exists()


def test_scheduler_retries_one_transient_failure_in_the_same_slot(
    work_dir: Path,
) -> None:
    config_path = work_dir / "config.json"
    config = _write_test_config(config_path)
    clock = FakeClock(datetime(2026, 9, 22, tzinfo=timezone.utc))
    commands: list[list[str]] = []
    s01_attempts = 0

    def launch(command: list[str]) -> subprocess.CompletedProcess[str]:
        nonlocal s01_attempts
        commands.append(command)
        slot_id = _argument(command, "--slot-id")
        if slot_id == "S01":
            s01_attempts += 1
            status = (
                "TECHNICAL_FAILURE"
                if s01_attempts == 1
                else "NO_NEW_ELIGIBLE_CURRENT_EVENT"
            )
        else:
            status = "NO_NEW_ELIGIBLE_CURRENT_EVENT"
        return _write_child_summary(command, config, status)

    output = work_dir / "sequence"
    result = scheduler.run_sequence(
        config_path,
        output,
        "test-commit",
        config["execution_policy"]["required_server_acknowledgement"],
        clock=clock.now,
        sleeper=clock.sleep,
        launcher=launch,
    )

    assert result["status"] == "SEQUENCE_COMPLETE"
    assert [_argument(command, "--slot-id") for command in commands[:3]] == [
        "S01",
        "S01",
        "S02",
    ]
    assert [
        _argument(command, "--output-dir") for command in commands[:2]
    ] == [
        str(output / "S01" / "attempt-01"),
        str(output / "S01" / "attempt-02"),
    ]
    assert _prior_arguments(commands[0]) == []
    assert _prior_arguments(commands[1]) == []
    assert _prior_arguments(commands[2]) == [
        str(output / "S01" / "attempt-02" / "run-summary.json")
    ]
    assert [
        attempt["status"] for attempt in result["slot_results"][0]["attempts"]
    ] == ["TECHNICAL_FAILURE", "NO_NEW_ELIGIBLE_CURRENT_EVENT"]
    assert result["slot_results"][0]["attempt_count"] == 2
    assert clock.sleeps.count(30.0) == 1


def test_scheduler_stops_when_technical_attempts_are_exhausted(
    work_dir: Path,
) -> None:
    config_path = work_dir / "config.json"
    config = _write_test_config(config_path)
    clock = FakeClock(datetime(2026, 9, 22, tzinfo=timezone.utc))
    commands: list[list[str]] = []

    def launch(command: list[str]) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        return _write_child_summary(command, config, "TECHNICAL_FAILURE")

    result = scheduler.run_sequence(
        config_path,
        work_dir / "sequence",
        "test-commit",
        config["execution_policy"]["required_server_acknowledgement"],
        clock=clock.now,
        sleeper=clock.sleep,
        launcher=launch,
    )

    assert result["status"] == "SEQUENCE_STOPPED_UNRESOLVED_SLOT"
    assert [_argument(command, "--slot-id") for command in commands] == [
        "S01",
        "S01",
        "S01",
    ]
    assert [
        _argument(command, "--output-dir") for command in commands
    ] == [
        str(work_dir / "sequence" / "S01" / "attempt-01"),
        str(work_dir / "sequence" / "S01" / "attempt-02"),
        str(work_dir / "sequence" / "S01" / "attempt-03"),
    ]
    assert all(_prior_arguments(command) == [] for command in commands)
    assert clock.sleeps == [30.0, 30.0]
    assert result["unresolved_slot"] == {
        "slot_id": "S01",
        "reason": "TECHNICAL_RETRY_ATTEMPTS_EXHAUSTED",
        "runner_status": "TECHNICAL_FAILURE",
        "attempt_count": 3,
    }
    assert [
        attempt["status"] for attempt in result["slot_results"][0]["attempts"]
    ] == ["TECHNICAL_FAILURE"] * 3


def test_scheduler_rejects_a_bad_server_ack_before_waiting(work_dir: Path) -> None:
    config_path = work_dir / "config.json"
    _write_test_config(config_path)
    output = work_dir / "sequence"
    clock = FakeClock(datetime(2026, 9, 21, 23, 59, 55, tzinfo=timezone.utc))

    with pytest.raises(RuntimeError, match="acknowledgement is absent"):
        scheduler.run_sequence(
            config_path,
            output,
            "test-commit",
            "WRONG_ACK",
            clock=clock.now,
            sleeper=clock.sleep,
            launcher=lambda command: pytest.fail(f"runner launched: {command}"),
        )

    assert not output.exists()
    assert clock.sleeps == []
