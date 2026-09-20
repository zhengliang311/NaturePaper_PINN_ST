from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cascade_pinn.sumo import event_propagation_internal_links_no_event_v01 as design  # noqa: E402


CONFIG_PATH = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_internal_links_no_event_v0.1.json"
)
SERVICE_SUMMARY_PATH = (
    ROOT
    / "artifacts"
    / "remote_evidence"
    / "sumo_internal_links_service_467a670_gpu2_r1"
    / "run-summary.json"
)
RUNNER_PATH = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_internal_links_no_event_v01.py"
)
SPEC = importlib.util.spec_from_file_location(
    "internal_links_no_event_runner", RUNNER_PATH
)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def _service_summary() -> dict:
    return json.loads(SERVICE_SUMMARY_PATH.read_text(encoding="utf-8"))


def test_config_exact_boundaries_default_internal_links_and_budget() -> None:
    runner._validate_config(_config())
    cases = design.no_event_case_matrix(_service_summary())
    assert [case.case_id for case in cases] == [
        "PHI000_D030_INTERNAL_LINKS_NO_EVENT_LOWER",
        "PHI000_D030_INTERNAL_LINKS_NO_EVENT_UPPER",
        "PHI050_D030_INTERNAL_LINKS_NO_EVENT_LOWER",
        "PHI050_D030_INTERNAL_LINKS_NO_EVENT_UPPER",
    ]
    assert [
        (
            case.planned_feedback_share,
            case.side.value,
            case.boundary.point_id,
            case.boundary.primary_green_seconds,
            case.boundary.observed_service_vehicles_per_cycle,
        )
        for case in cases
    ] == [
        (0.0, "LOWER", "g18", 3.6, 1.0),
        (0.0, "UPPER", "g19", 3.8, 1.5),
        (0.5, "LOWER", "g04", 0.8, 0.5),
        (0.5, "UPPER", "g05", 1.0, 1.0),
    ]
    command = runner._netconvert_command("netconvert")
    assert "--no-internal-links" not in command
    assert design.planned_budget()["maximum_sumo_steps"] == 24_200
    assert design.planned_budget()["analysis_sumo_steps"] == 24_000


def test_only_fresh_exact_service_boundaries_are_accepted() -> None:
    wrong_design = _service_summary()
    wrong_design["design_id"] = "OLD_NO_INTERNAL_LINKS_CALIBRATION"
    with pytest.raises(ValueError, match="wrong design identity"):
        design.no_event_case_matrix(wrong_design)

    interpolated = _service_summary()
    interpolated["selected_service_brackets"]["0.5"]["LOWER"][
        "primary_green_seconds"
    ] = 0.9
    with pytest.raises(ValueError, match="not the fresh internal-links observation"):
        design.no_event_case_matrix(interpolated)

    incomplete = _service_summary()
    incomplete["selected_service_brackets"]["0.0"]["UPPER"][
        "completed_observed_primary_passages"
    ] -= 1
    with pytest.raises(ValueError, match="passage_closure"):
        design.no_event_case_matrix(incomplete)


def test_signal_tail_is_red_for_primary_and_does_not_change_analysis() -> None:
    assert design.commanded_signal_state(1199.8, 1.0) in {"GG", "Gy", "Gr"}
    assert design.commanded_signal_state(1200.0, 1.0) == "Gr"
    assert design.commanded_signal_state(1209.8, 3.8) == "Gr"
    with pytest.raises(ValueError, match="nonnegative"):
        design.commanded_signal_state(-0.2, 1.0)


def _via_contract() -> dict[str, dict[str, str]]:
    return {
        ":A_source_0": {
            "from_lane_id": "SOURCE_0",
            "to_lane_id": "UPSTREAM_0",
        },
        ":A_return_0": {
            "from_lane_id": "RETURN_IN_0",
            "to_lane_id": "UPSTREAM_0",
        },
        ":C_primary_0": {
            "from_lane_id": "DOWNSTREAM_0",
            "to_lane_id": "PRIMARY_EXIT_0",
        },
        ":B_0_0": {
            "from_lane_id": "UPSTREAM_0",
            "to_lane_id": "DOWNSTREAM_0",
        },
    }


def test_passage_tracker_resets_A_owner_for_same_vehicle_return() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    tracker.observe({"v": "SOURCE_0"})
    tracker.observe({"v": ":A_source_0"})
    tracker.observe({"v": "UPSTREAM_0"})
    assert "v" not in tracker.a_owner_by_vehicle
    tracker.observe({"v": "RETURN_IN_0"})
    tracker.observe({"v": ":A_return_0"})
    tracker.observe({"v": "UPSTREAM_0"})
    summary = tracker.summary()
    assert summary["A_passages_started_by_owner"] == {
        "SOURCE": 1,
        "RETURN_IN": 1,
    }
    assert summary["A_passages_completed_by_owner"] == {
        "SOURCE": 1,
        "RETURN_IN": 1,
    }
    assert summary["maximum_internal_passage_ordinal_by_vehicle"] == 2
    assert summary["all_analysis_scoped_passages_closed"] is True


def test_passage_tracker_rejects_wrong_exit_and_disappearance() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    tracker.observe({"v": "SOURCE_0"})
    tracker.observe({"v": ":A_source_0"})
    with pytest.raises(design.InternalPassageAccountingError, match="expected"):
        tracker.observe({"v": "DOWNSTREAM_0"})

    tracker = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    tracker.observe({"v": "SOURCE_0"})
    tracker.observe({"v": ":A_source_0"})
    with pytest.raises(design.InternalPassageAccountingError, match="disappeared"):
        tracker.observe({})


def test_short_via_direct_external_crossing_is_paired_atomically() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(),
        (":A_source_0", ":A_return_0"),
        (":B_0_0",),
    )
    tracker.observe({"v": "UPSTREAM_0"})
    tracker.observe({"v": "DOWNSTREAM_0"})
    summary = tracker.summary()
    movement = "UPSTREAM_0->DOWNSTREAM_0"
    assert summary["passages_started_by_movement"] == {movement: 1}
    assert summary["passages_completed_by_movement"] == {movement: 1}
    assert summary[
        "atomic_external_pair_passages_completed_by_movement"
    ] == {movement: 1}
    assert summary["maximum_internal_passage_ordinal_by_vehicle"] == 1
    assert summary["all_analysis_scoped_passages_closed"] is True


def test_atomic_A_crossing_preserves_passage_scoped_owner() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(),
        (":A_source_0", ":A_return_0"),
        (":A_source_0",),
    )
    tracker.observe({"v": "SOURCE_0"})
    tracker.observe({"v": "UPSTREAM_0"})
    summary = tracker.summary()
    assert summary["A_passages_started_by_owner"] == {
        "SOURCE": 1,
        "RETURN_IN": 0,
    }
    assert summary["A_passages_completed_by_owner"] == {
        "SOURCE": 1,
        "RETURN_IN": 0,
    }
    assert "v" not in tracker.a_owner_by_vehicle


def test_only_short_unique_via_may_be_crossed_atomically() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(),
        (":A_source_0", ":A_return_0"),
        (":B_0_0",),
    )
    tracker.observe({"v": "SOURCE_0"})
    with pytest.raises(
        design.InternalPassageAccountingError,
        match="skipped stepwise-observable internal lane",
    ):
        tracker.observe({"v": "UPSTREAM_0"})


def test_post_analysis_atomic_crossing_is_counted_but_not_enrolled() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(),
        (":A_source_0", ":A_return_0"),
        (":B_0_0",),
    )
    tracker.observe({"v": "UPSTREAM_0"})
    tracker.begin_close_existing_only()
    tracker.observe({"v": "DOWNSTREAM_0"})
    summary = tracker.summary()
    assert summary["post_analysis_new_internal_entry_count_ignored"] == 1
    assert summary["analysis_scoped_internal_passages_started"] == 0
    assert summary["analysis_scoped_internal_passages_completed"] == 0
    assert summary["all_analysis_scoped_passages_closed"] is True


def test_closure_tail_freezes_boundary_set_and_ignores_new_entries() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    tracker.observe({"boundary": "SOURCE_0", "new": "UPSTREAM_0"})
    tracker.observe({"boundary": ":A_source_0", "new": "UPSTREAM_0"})
    tracker.begin_close_existing_only()
    assert tracker.analysis_boundary_pending_count == 1

    # The boundary passage closes correctly.  A simultaneous post-analysis B
    # entry is counted for transparency but cannot move the closure target.
    tracker.observe({"boundary": "UPSTREAM_0", "new": ":B_0_0"})
    summary = tracker.summary()
    assert summary["pending_analysis_boundary_passage_count"] == 0
    assert summary["post_analysis_new_internal_entry_count_ignored"] == 1
    assert summary["analysis_scoped_internal_passages_started"] == 1
    assert summary["analysis_scoped_internal_passages_completed"] == 1
    assert summary["analysis_boundary_passages_completed_in_tail"] == 1
    assert summary["all_analysis_scoped_passages_closed"] is True
    assert "new" not in tracker.active_by_vehicle


def test_closure_tail_still_rejects_wrong_exit_of_boundary_passage() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    tracker.observe({"v": "SOURCE_0"})
    tracker.observe({"v": ":A_source_0"})
    tracker.begin_close_existing_only()
    with pytest.raises(design.InternalPassageAccountingError, match="expected"):
        tracker.observe({"v": "DOWNSTREAM_0"})
    assert tracker.pending_count == 1


def test_closure_tail_rejects_disappearance_and_other_internal_lane() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    tracker.observe({"v": "SOURCE_0"})
    tracker.observe({"v": ":A_source_0"})
    tracker.begin_close_existing_only()
    with pytest.raises(design.InternalPassageAccountingError, match="disappeared"):
        tracker.observe({})
    assert tracker.pending_count == 1

    tracker = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    tracker.observe({"v": "SOURCE_0"})
    tracker.observe({"v": ":A_source_0"})
    tracker.begin_close_existing_only()
    with pytest.raises(design.InternalPassageAccountingError, match="expected"):
        tracker.observe({"v": ":B_0_0"})
    assert tracker.pending_count == 1


def test_closure_cohort_is_frozen_once_and_budget_does_not_move() -> None:
    empty = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    empty.observe({"v": "SOURCE_0"})
    empty.begin_close_existing_only()
    assert empty.pending_count == 0
    with pytest.raises(design.InternalPassageAccountingError, match="already"):
        empty.begin_close_existing_only()

    pending = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    pending.observe({"v": "SOURCE_0"})
    pending.observe({"v": ":A_source_0"})
    pending.begin_close_existing_only()
    for _ in range(design.MAXIMUM_PASSAGE_CLOSURE_TAIL_STEPS):
        pending.observe({"v": ":A_source_0"})
    assert design.MAXIMUM_PASSAGE_CLOSURE_TAIL_STEPS == 50
    assert pending.pending_count == 1


def test_completed_boundary_vehicle_reentry_does_not_rejoin_cohort() -> None:
    tracker = design.InternalPassageTracker(
        _via_contract(), (":A_source_0", ":A_return_0")
    )
    tracker.observe({"v": "SOURCE_0", "hold": "DOWNSTREAM_0"})
    tracker.observe({"v": ":A_source_0", "hold": ":C_primary_0"})
    tracker.begin_close_existing_only()
    assert tracker.pending_count == 2

    tracker.observe({"v": "UPSTREAM_0", "hold": ":C_primary_0"})
    tracker.observe({"v": "RETURN_IN_0", "hold": ":C_primary_0"})
    tracker.observe({"v": ":A_return_0", "hold": ":C_primary_0"})
    assert tracker.pending_count == 1
    assert "v" not in tracker.active_by_vehicle
    assert "v" not in tracker.a_owner_by_vehicle
    assert tracker.post_analysis_new_internal_entries_ignored == 1

    tracker.observe({"v": ":A_return_0", "hold": "PRIMARY_EXIT_0"})
    assert tracker.pending_count == 0


def _compiled_xml() -> ET.Element:
    root = ET.Element("net")
    pairs = [
        ("SOURCE", "UPSTREAM", ":A_source_0"),
        ("RETURN_IN", "UPSTREAM", ":A_return_0"),
        ("UPSTREAM", "DOWNSTREAM", ":B_0_0"),
        ("DOWNSTREAM", "RETURN_OUT", ":C_return_0"),
        ("DOWNSTREAM", "PRIMARY_EXIT", ":C_primary_0"),
        ("RETURN_OUT", "RETURN_IN", ":RETURN_MID_0_0"),
    ]
    for _source, _target, via in pairs:
        edge = ET.SubElement(root, "edge", id=via.rsplit("_0", 1)[0], function="internal")
        ET.SubElement(edge, "lane", id=via)
    ET.SubElement(
        root,
        "junction",
        id="A",
        type="zipper",
        intLanes=":A_source_0 :A_return_0",
    )
    for index, (source, target, via) in enumerate(pairs):
        attributes = {
            "from": source,
            "fromLane": "0",
            "to": target,
            "toLane": "0",
            "via": via,
        }
        if source in {"SOURCE", "RETURN_IN"}:
            attributes.update({"state": "Z", "visibility": "50.0"})
        if source == "DOWNSTREAM":
            attributes.update(
                {
                    "tl": "C",
                    "linkIndex": "0" if target == "RETURN_OUT" else "1",
                }
            )
        ET.SubElement(root, "connection", **attributes)
    return root


def test_compiled_contract_covers_all_six_internal_connections() -> None:
    contract = runner._inspect_compiled_network(_compiled_xml())
    assert len(contract["via_contract"]) == 6
    assert contract["A_internal_lane_ids"] == [":A_return_0", ":A_source_0"]
    assert contract["via_lane_by_external_pair"][
        "UPSTREAM_0->DOWNSTREAM_0"
    ] == ":B_0_0"


def test_runtime_accepts_short_unique_via_and_marks_atomic_observation() -> None:
    compiled = runner._inspect_compiled_network(_compiled_xml())
    via_contract = compiled["via_contract"]

    class Lane:
        def getIDList(self) -> tuple[str, ...]:
            return tuple(
                {
                    "SOURCE_0",
                    "UPSTREAM_0",
                    "DOWNSTREAM_0",
                    "RETURN_OUT_0",
                    "RETURN_IN_0",
                    "PRIMARY_EXIT_0",
                    *via_contract,
                }
            )

        def getEdgeID(self, lane_id: str) -> str:
            return compiled["internal_lane_to_edge"][lane_id]

        def getLength(self, lane_id: str) -> float:
            return 0.5 if lane_id == ":B_0_0" else 2.0

        def getLinks(self, from_lane_id: str, *, extended: bool):
            assert extended is True
            rows = []
            for via, row in via_contract.items():
                if row["from_lane_id"] == from_lane_id:
                    rows.append(
                        (
                            row["to_lane_id"],
                            True,
                            True,
                            False,
                            via,
                            "s",
                            0.0,
                            0.0,
                        )
                    )
            return tuple(rows)

    class TrafficLight:
        def getControlledLinks(self, _tls_id: str):
            return (
                (("DOWNSTREAM_0", "RETURN_OUT_0", ":C_return_0"),),
                (("DOWNSTREAM_0", "PRIMARY_EXIT_0", ":C_primary_0"),),
            )

        def getAllProgramLogics(self, _tls_id: str):
            return (
                SimpleNamespace(
                    phases=tuple(
                        SimpleNamespace(state=state)
                        for state in ("GG", "Gy", "Gr")
                    )
                ),
            )

    runtime = runner._validate_runtime(
        SimpleNamespace(lane=Lane(), trafficlight=TrafficLight()), compiled
    )
    assert runtime["atomic_external_pair_via_lane_ids"] == [":B_0_0"]
    assert runtime["passage_observation_mode_by_via"][":B_0_0"] == (
        "STEPWISE_INTERNAL_OR_ATOMIC_UNIQUE_EXTERNAL_PAIR"
    )
    assert runtime["passage_observation_mode_by_via"][":A_source_0"] == (
        "STEPWISE_INTERNAL_REQUIRED"
    )


class _FakeLane:
    def getLastStepVehicleIDs(self, lane_id: str) -> tuple[str, ...]:
        return {
            "DOWNSTREAM_0": ("down",),
            "UPSTREAM_0": ("up",),
        }.get(lane_id, ())

    def getLength(self, _lane_id: str) -> float:
        return 100.0


class _FakeVehicle:
    leader_lane = ":B_0_0"

    def getSpeed(self, _vehicle_id: str) -> float:
        return 0.0

    def getLanePosition(self, vehicle_id: str) -> float:
        return 99.0 if vehicle_id == "up" else 0.0

    def getLeader(self, _vehicle_id: str, _distance: float):
        return ("leader", 0.0)

    def getLaneID(self, _vehicle_id: str) -> str:
        return self.leader_lane


def test_classifier_treats_internal_via_as_part_of_receiving_path() -> None:
    connection = SimpleNamespace(lane=_FakeLane(), vehicle=_FakeVehicle())
    assert runner._path_is_constrained(
        connection,
        "DOWNSTREAM_0",
        ("UPSTREAM_0",),
        {"DOWNSTREAM_0", "UPSTREAM_0", ":B_0_0"},
        {"UPSTREAM_0->DOWNSTREAM_0": ":B_0_0"},
    )
    connection.vehicle.leader_lane = "UNRELATED_0"
    assert not runner._path_is_constrained(
        connection,
        "DOWNSTREAM_0",
        ("UPSTREAM_0",),
        {"DOWNSTREAM_0", "UPSTREAM_0", ":B_0_0"},
        {"UPSTREAM_0->DOWNSTREAM_0": ":B_0_0"},
    )


def test_A_classifier_accepts_the_other_merge_input_via_as_receiving_path() -> None:
    class Lane:
        def getLastStepVehicleIDs(self, lane_id: str) -> tuple[str, ...]:
            return {
                "UPSTREAM_0": ("down",),
                "SOURCE_0": ("source",),
                "RETURN_IN_0": (),
            }.get(lane_id, ())

        def getLength(self, _lane_id: str) -> float:
            return 100.0

    class Vehicle(_FakeVehicle):
        leader_lane = ":A_return_0"

        def getLanePosition(self, vehicle_id: str) -> float:
            return 99.0 if vehicle_id == "source" else 0.0

    connection = SimpleNamespace(lane=Lane(), vehicle=Vehicle())
    assert runner._path_is_constrained(
        connection,
        "UPSTREAM_0",
        ("SOURCE_0", "RETURN_IN_0"),
        {"UPSTREAM_0", "SOURCE_0", "RETURN_IN_0"},
        {
            "SOURCE_0->UPSTREAM_0": ":A_source_0",
            "RETURN_IN_0->UPSTREAM_0": ":A_return_0",
        },
    )


def _network_result(
    case: design.NoEventCase,
    *,
    technical_valid: bool = True,
    label: str = "K0",
) -> dict:
    return {
        "case_id": case.case_id,
        "planned_feedback_share": case.planned_feedback_share,
        "side": case.side.value,
        "technical_valid": technical_valid,
        "pre_event_classification": {"label": "K0"},
        "classification": {"label": label},
        "pre_event_source_queue_intervals": [],
        "source_queue_intervals": [],
        "internal_passage_accounting": {
            "all_analysis_scoped_passages_closed": technical_valid,
            "analysis_scoped_internal_passages_started": 10,
            "analysis_scoped_internal_passages_completed": 10,
            "analysis_boundary_active_internal_passage_count": 0,
            "analysis_boundary_passages_completed_in_tail": 0,
            "pending_analysis_boundary_passage_count": (
                0 if technical_valid else 1
            ),
            "post_analysis_new_internal_entry_count_ignored": 0,
        },
        "analysis_simulation_steps": 6000,
        "passage_closure_tail_steps": 0,
        "executed_simulation_steps": 6000,
        "signal_command_count": 6000,
        "signal_readback_count": 6000,
        "active_vehicle_state_observation_count": 100,
        "traffic_run_attempted": True,
        "runtime_error": None,
        "road_traffic_physical_warning_count": 0,
    }


def test_terminal_decision_keeps_boundary_meaning_and_requires_all_four() -> None:
    cases = design.no_event_case_matrix(_service_summary())
    decision = design.terminal_decision([_network_result(case) for case in cases])
    assert decision["status"] == "INTERNAL_LINKS_NO_EVENT_BASELINE_ADMISSIBLE"
    assert decision["future_event_design_eligible"] is True
    sensitive = [_network_result(case) for case in cases]
    sensitive[0]["classification"] = {"label": "K1"}
    decision = design.terminal_decision(sensitive)
    assert decision["status"] == "INTERNAL_LINKS_NO_EVENT_SERVICE_BOUNDARY_SENSITIVE"
    assert decision["claim_authorized"] is False
    assert (
        design.terminal_decision(sensitive[:3])["status"]
        == "INTERNAL_LINKS_NO_EVENT_MATRIX_INCOMPLETE"
    )


def _arguments(output: Path, acknowledgement: str) -> argparse.Namespace:
    return argparse.Namespace(
        config=CONFIG_PATH,
        service_summary=SERVICE_SUMMARY_PATH,
        output_dir=output,
        sumo_binary="sumo",
        netconvert_binary="netconvert",
        server_execution_ack=acknowledgement,
    )


def _fresh_output(stem: str) -> Path:
    parent = ROOT / "artifacts" / "mock_test_outputs"
    parent.mkdir(parents=True, exist_ok=True)
    return parent / f"{stem}-{uuid.uuid4().hex}"


def _version(binary: str) -> dict:
    return {
        "command": binary,
        "return_code": 0,
        "first_line": f"Eclipse SUMO {binary} 1.25.0",
    }


def _zero_diagnostics() -> dict:
    return {
        "warning_line_count": 0,
        "classified_warning_line_count": 0,
        "road_traffic_physical_warning_count": 0,
        "error_line_count": 0,
        "fatal_line_count": 0,
        "category_counts": {},
        "examples": {},
        "all_warnings_classified": True,
    }


def test_ack_precedes_config_evidence_output_and_binaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("forbidden-internal-links-no-event")

    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("nothing may run before acknowledgement")

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_load_json", forbidden)
    with pytest.raises(runner.InternalLinksNoEventRunError, match="acknowledgement"):
        runner.run_study(_arguments(output, "WRONG_ACK"))
    assert not output.exists()


def test_mocked_runner_executes_four_arms_and_exact_analysis_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("internal-links-no-event-complete")
    calls: list[str] = []
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_validate_sumo_home", lambda *args, **kwargs: None)
    monkeypatch.setattr(runner, "_binary_version", _version)
    monkeypatch.setattr(
        runner,
        "_compile_assets",
        lambda *args, **kwargs: {"diagnostics": _zero_diagnostics()},
    )

    def execute(case: design.NoEventCase, *_: object, **__: object) -> dict:
        calls.append(case.case_id)
        return _network_result(case)

    monkeypatch.setattr(runner, "_execute_no_event_case", execute)
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 0
    )
    assert calls == [
        "PHI000_D030_INTERNAL_LINKS_NO_EVENT_LOWER",
        "PHI000_D030_INTERNAL_LINKS_NO_EVENT_UPPER",
        "PHI050_D030_INTERNAL_LINKS_NO_EVENT_LOWER",
        "PHI050_D030_INTERNAL_LINKS_NO_EVENT_UPPER",
    ]
    assert {path.name for path in output.iterdir()} == {
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    }
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "INTERNAL_LINKS_NO_EVENT_BASELINE_ADMISSIBLE"
    assert summary["budget"]["executed"]["traffic_run_count"] == 4
    assert summary["budget"]["executed"]["analysis_sumo_steps"] == 24_000
    assert summary["budget"]["executed"]["sumo_steps"] == 24_000
    assert summary["budget"]["executed"]["passage_closure_tail_steps"] == 0
    assert summary["claim_authorized"] is False


def test_technical_failure_stops_before_next_arm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    output = _fresh_output("internal-links-no-event-stop")
    calls: list[str] = []
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner, "_validate_sumo_home", lambda *args, **kwargs: None)
    monkeypatch.setattr(runner, "_binary_version", _version)
    monkeypatch.setattr(
        runner,
        "_compile_assets",
        lambda *args, **kwargs: {"diagnostics": _zero_diagnostics()},
    )

    def execute(case: design.NoEventCase, *_: object, **__: object) -> dict:
        calls.append(case.case_id)
        return _network_result(case, technical_valid=False)

    monkeypatch.setattr(runner, "_execute_no_event_case", execute)
    assert (
        runner.run_study(
            _arguments(output, design.REQUIRED_SERVER_ACKNOWLEDGEMENT)
        )
        == 2
    )
    assert calls == ["PHI000_D030_INTERNAL_LINKS_NO_EVENT_LOWER"]


def test_runner_is_zero_local_traffic_and_compact_output_by_construction() -> None:
    tree = ast.parse(RUNNER_PATH.read_text(encoding="utf-8"))
    imports = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert "traci" not in imports
    source = RUNNER_PATH.read_text(encoding="utf-8")
    for suffix in (".csv", ".npz", ".npy", ".ckpt", "trace.jsonl"):
        assert suffix not in source
    assert '"--no-warnings"' not in source
    assert _config()["execution_policy"]["allowed_output_files"] == [
        "run.log",
        "run-summary.json",
        "traffic-errors.log",
    ]
