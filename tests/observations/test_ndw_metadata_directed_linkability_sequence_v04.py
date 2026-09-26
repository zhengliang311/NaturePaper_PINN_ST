"""Local no-feed tests for the prospective NDW sequence changes."""

from __future__ import annotations

import io
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.data import (
    probe_ndw_metadata_directed_linkability_sequence_v04 as probe,
)
from scripts.data import (
    schedule_ndw_metadata_directed_linkability_sequence_v04 as scheduler,
)


@pytest.fixture(autouse=True)
def linux_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe.v02.platform, "system", lambda: "Linux")


def _utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def test_s01_observed_source_times_fit_the_new_slot_rule() -> None:
    """A valid old snapshot must not be rejected by the new as-of rule."""
    config = probe.load_config(probe.DEFAULT_CONFIG)
    observed = probe._slot_asof_alignment(
        config,
        "S01",
        {
            "current_site_publication": "2026-10-01T07:58:00+08:00",
            "minimum_measurement_time": "2026-10-01T07:57:00+08:00",
            "maximum_measurement_time": "2026-10-01T07:58:00+08:00",
            "measurement_publication": "2026-10-01T08:00:00+08:00",
            "event_publication": "2026-10-01T08:00:00+08:00",
        },
    )
    assert observed["aligned"] is True
    assert observed["source_timestamps_utc"]["current_site_publication"] == (
        "2026-09-30T23:58:00+00:00"
    )
    assert observed["product_offsets_seconds"] == {
        "current_site_publication": -120.0,
        "minimum_measurement_time": -180.0,
        "maximum_measurement_time": -120.0,
        "measurement_publication": 0.0,
        "event_publication": 0.0,
    }


@pytest.mark.parametrize(
    "late_field",
    [
        "current_site_publication",
        "minimum_measurement_time",
        "maximum_measurement_time",
        "measurement_publication",
        "event_publication",
    ],
)
@pytest.mark.parametrize(
    ("timestamp", "offset"),
    [
        ("2026-09-30T23:40:00Z", -1200.0),
        ("2026-10-01T00:20:00Z", 1200.0),
    ],
)
def test_each_dynamic_source_time_outside_slot_is_rejected(
    late_field: str, timestamp: str, offset: float
) -> None:
    """A stale or late product must fail even if other products agree with it."""
    config = probe.load_config(probe.DEFAULT_CONFIG)
    timestamps = {late_field: timestamp}
    observed = probe._slot_asof_alignment(config, "S01", timestamps)
    assert observed["aligned"] is False
    assert observed["product_offsets_seconds"][late_field] == offset


def test_late_site_product_stops_before_any_other_feed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A late site table cannot enter the mapping or event decision."""
    config = probe.load_config(probe.DEFAULT_CONFIG)
    requested: list[str] = []

    def fetch(feed: dict, destination: Path, timeout: int) -> dict:
        requested.append(feed["role"])
        return {"role": feed["role"]}

    monkeypatch.setattr(probe.v02, "_curl_fetch", fetch)
    monkeypatch.setattr(
        probe.v02,
        "_parse_current_candidates",
        lambda *args: {
            "publication_time_utc": "2026-10-01T00:20:00Z",
            "_candidates": {},
        },
    )
    result = probe._run_resolved_schema_slot(
        config, tmp_path, io.StringIO(), [], "S01", tmp_path / "unused.zip"
    )
    assert result["status"] == "TEMPORAL_ALIGNMENT_FAILURE"
    assert requested == ["current_measurement_sites"]
    assert result["slot_asof_alignment"]["product_offsets_seconds"] == {
        "current_site_publication": 1200.0
    }
    assert result["slot_asof_alignment"]["source_timestamps_utc"] == {
        "current_site_publication": "2026-10-01T00:20:00+00:00"
    }


def test_late_event_product_stops_before_event_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cross-feed alignment cannot silently replace the planned-slot test."""
    config = probe.load_config(probe.DEFAULT_CONFIG)
    assert probe.v02._event_publication_alignment(
        "2026-10-01T00:05:01Z",
        "2026-10-01T00:05:00Z",
        config["temporal_alignment"],
    )["aligned"] is True
    requested: list[str] = []

    def fetch(feed: dict, destination: Path, timeout: int) -> dict:
        requested.append(feed["role"])
        return {"role": feed["role"]}

    monkeypatch.setattr(probe.v02, "_curl_fetch", fetch)
    monkeypatch.setattr(
        probe.v02,
        "_parse_current_candidates",
        lambda *args: {
            "publication_time_utc": "2026-10-01T00:04:00Z",
            "_candidates": {"A": {}, "B": {}},
        },
    )
    monkeypatch.setattr(probe.previous, "_parse_legacy_site_table", lambda *args: {})
    monkeypatch.setattr(
        probe.previous,
        "_parse_vild_archive",
        lambda *args: {"table_identity": ("8", "6.13", "A"), "_nodes": {}},
    )
    monkeypatch.setattr(
        probe.previous,
        "_build_full_candidate_mapping",
        lambda *args: {
            "source_product": {"publication_time_utc": "2026-09-30T23:57:00Z"},
            "_usable_candidates": {"A": {}, "B": {}},
        },
    )
    monkeypatch.setattr(
        probe.v02,
        "_parse_measurement_clock",
        lambda *args: {
            "minimum_measurement_time_utc": "2026-10-01T00:04:00Z",
            "maximum_measurement_time_utc": "2026-10-01T00:05:00Z",
            "publication_time_utc": "2026-10-01T00:05:00Z",
            "measurement_time_spread_seconds": 60.0,
        },
    )
    monkeypatch.setattr(
        probe.v02, "_dynamic_clock_alignment", lambda *args: {"aligned": True}
    )
    monkeypatch.setattr(
        probe.previous,
        "_parse_events",
        lambda *args: {
            "publication_time_utc": "2026-10-01T00:05:01Z",
            "_records": [],
        },
    )
    monkeypatch.setattr(
        probe.previous,
        "_select_event_then_deduplicate",
        lambda *args: pytest.fail("late product reached event selection"),
    )
    result = probe._run_resolved_schema_slot(
        config, tmp_path, io.StringIO(), [], "S01", tmp_path / "prefetched.zip"
    )
    assert result["status"] == "TEMPORAL_ALIGNMENT_FAILURE"
    assert result["slot_asof_alignment"]["product_offsets_seconds"]["event_publication"] == 301.0
    assert requested == [
        "current_measurement_sites",
        "legacy_measurement_site_table",
        "current_measurement_clock_only",
        "current_events",
    ]


def test_prefetch_is_reused_for_all_six_slots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A static ZIP must be downloaded once, not once per child slot."""
    config = probe.load_config(probe.DEFAULT_CONFIG)
    calls: list[str] = []
    paths: list[str] = []

    def fetch(feed: dict, destination: Path, timeout: int) -> dict:
        calls.append(feed["role"])
        destination.write_bytes(b"fake archive")
        return {"role": feed["role"], "compressed_bytes": 12}

    monkeypatch.setattr(probe.v02, "_curl_fetch", fetch)
    monkeypatch.setattr(
        probe.previous,
        "_parse_vild_archive",
        lambda *args: {"table_identity": ("8", "6.13", "A")},
    )

    def launch(command: list[str]) -> subprocess.CompletedProcess[str]:
        path = command[command.index("--prefetched-vild-archive") + 1]
        assert Path(path).is_file()
        paths.append(path)
        slot_id = command[command.index("--slot-id") + 1]
        output = Path(command[command.index("--output-dir") + 1])
        output.mkdir(parents=True)
        (output / "run-summary.json").write_text(
            json.dumps(
                {
                    "sequence_id": config["snapshot_sequence"]["sequence_id"],
                    "slot_id": slot_id,
                    "status": "NO_NEW_ELIGIBLE_CURRENT_EVENT",
                    "selected_event_episode_key": None,
                    "traffic_values_read": False,
                }
            ),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    current = [_utc("2026-09-30T23:59:55Z")]

    def now() -> datetime:
        return current[0]

    def sleep(seconds: float) -> None:
        from datetime import timedelta

        current[0] += timedelta(seconds=seconds)

    output = tmp_path / "sequence"
    result = scheduler.run_sequence(
        probe.DEFAULT_CONFIG,
        output,
        "test-source",
        config["execution_policy"]["required_server_acknowledgement"],
        clock=now,
        sleeper=sleep,
        launcher=launch,
    )
    assert result["status"] == "SEQUENCE_COMPLETE"
    assert result["resolved_slot_count"] == 6
    assert calls == ["vild_topology"]
    assert len(paths) == 6 and len(set(paths)) == 1
    assert result["static_topology_prefetch"]["status"] == "PREFETCHED_AND_VALIDATED"
    assert json.loads((output / "run-summary.json").read_text(encoding="utf-8")) == result


def test_prefetch_failure_stops_before_s01(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A static-feed failure must not become a road-linkage negative result."""
    config = probe.load_config(probe.DEFAULT_CONFIG)

    def fail_fetch(*args: object) -> dict:
        raise OSError("static VILD download timed out")

    monkeypatch.setattr(probe.v02, "_curl_fetch", fail_fetch)
    output = tmp_path / "sequence"
    result = scheduler.run_sequence(
        probe.DEFAULT_CONFIG,
        output,
        "test-source",
        config["execution_policy"]["required_server_acknowledgement"],
        clock=lambda: _utc("2026-09-30T23:00:00Z"),
        launcher=lambda command: pytest.fail(f"S01 launched after prefetch failure: {command}"),
    )
    assert result["status"] == "SEQUENCE_STOPPED_STATIC_TOPOLOGY_PREFETCH_FAILURE"
    assert result["resolved_slot_count"] == 0
    assert result["slot_results"] == []
    assert result["traffic_values_read"] is False
    assert "static VILD download timed out" in result["static_topology_prefetch"]["error"]
    assert json.loads((output / "run-summary.json").read_text(encoding="utf-8")) == result
