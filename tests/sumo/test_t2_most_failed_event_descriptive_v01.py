"""Zero-SUMO checks for the retained MoST event failure extraction."""

from __future__ import annotations

from copy import deepcopy
import importlib.util
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/sumo/extract_t2_most_failed_event_descriptive_v01.py"
spec = importlib.util.spec_from_file_location("t2_most_failed_event_descriptive_test", SCRIPT)
assert spec is not None and spec.loader is not None
extractor = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = extractor
spec.loader.exec_module(extractor)


def _fake_records() -> tuple[list[dict], list[dict], dict]:
    event = [
        extractor.BASE._new_minute(extractor.BASE.BEGIN + 60 * index)
        for index in range(240)
    ]
    for minute in event:
        minute["sampled_steps"] = extractor.BASE.STEPS_PER_MINUTE
        for edge in extractor.BASE.EDGE_LANES:
            minute["edges"][edge]["vehicle_lane_occupancy_percent_step_sum"] = 480.0
    baseline = deepcopy(event)
    for minute in baseline:
        for edge in extractor.BASE.EDGE_LANES:
            lane = minute["edges"][edge]
            lane["mean_vehicle_lane_occupancy_percent"] = (
                lane.pop("vehicle_lane_occupancy_percent_step_sum")
                / minute["sampled_steps"]
            )
    event[120]["edges"]["153641"]["halted_vehicle_seconds"] = 5.0
    event[144]["emergency_stop_vehicle_observations"] = 1
    event[167]["emergency_stop_vehicle_observations"] = 1
    failure = {
        "status": "STOPPED_RETAINED",
        "completed_steps": extractor.BASE.MAX_STEPS,
        "error": "RuntimeError: MoST event arm produced collision or emergency-stop observations",
        "formal_t2_status": "UNCHANGED_NOT_RUN",
    }
    return baseline, event, failure


def test_complete_failed_event_is_described_without_promoting_it() -> None:
    baseline, event, failure = _fake_records()
    original_event = deepcopy(event)
    result = extractor.extract_descriptive(baseline, event, failure)
    assert result["status"] == "FAILED_EVENT_DESCRIPTIVE_EXTRACTION_ONLY"
    assert result["safety_rule_failed"] is True
    assert result["new_sumo_run_count"] == 0
    assert result["event_execution_status"] == "STOPPED_RETAINED"
    assert result["safety_totals"]["event_emergency_stop_vehicle_observations"] == 2
    assert [row["minute_start_seconds"] for row in result["safety_minutes"]] == [23040, 24420]
    assert result["paired_windows"][0]["event_minus_baseline"]["edges"]["153641"]["halted_vehicle_seconds"] == 5.0
    assert event == original_event  # archived partial record is never rewritten


def test_incomplete_or_other_failure_cannot_be_summarized_as_this_case() -> None:
    baseline, event, failure = _fake_records()
    failure["completed_steps"] -= 1
    with pytest.raises(ValueError, match="safety-rule failure"):
        extractor.extract_descriptive(baseline, event, failure)
    failure["completed_steps"] = extractor.BASE.MAX_STEPS
    event.pop()
    with pytest.raises(ValueError, match="full 14400–28800"):
        extractor.extract_descriptive(baseline, event, failure)
