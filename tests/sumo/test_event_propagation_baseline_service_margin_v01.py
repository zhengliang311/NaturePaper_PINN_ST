from __future__ import annotations

import argparse
import importlib.util
import inspect
import json
from pathlib import Path

import pytest

from cascade_pinn.sumo import event_propagation_service_envelope_v01 as design


ROOT = Path(__file__).resolve().parents[2]
CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "m_core_event_propagation_sumo_baseline_service_margin_v0.1.json"
)
RUNNER = (
    ROOT
    / "scripts"
    / "sumo"
    / "run_m_core_event_propagation_baseline_service_margin_v01.py"
)
SPEC = importlib.util.spec_from_file_location("baseline_margin_runner", RUNNER)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)
ORIGINAL_EXECUTE_NETWORK_CASE = runner.base_runner._execute_network_case


def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _forbid_local_traffic(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_: object, **__: object) -> object:
        raise AssertionError("local tests must not execute SUMO traffic")

    monkeypatch.setattr(runner.base_runner, "_execute_network_case", forbidden)


def test_upper_service_actions_are_uniquely_derived_from_frozen_staircase() -> None:
    runner._validate_config(_config())
    zero = runner.minimum_upper_capacity_point(0.0)
    half = runner.minimum_upper_capacity_point(0.5)
    assert (zero.primary_green_seconds, zero.service_vehicles_per_cycle) == (4.2, 1.5)
    assert (half.primary_green_seconds, half.service_vehicles_per_cycle) == (1.0, 1.0)
    assert runner.fixed_green_seconds_by_phi() == {0.0: 4.2, 0.5: 1.0}


def test_matrix_contains_only_two_no_event_cases_and_fixed_budget() -> None:
    config = _config()
    assert [case.case_id for case in runner.FIXED_NO_EVENT_CASES] == [
        "PHI000_D030_NO_EVENT",
        "PHI050_D030_NO_EVENT",
    ]
    assert all(case.arm is design.NetworkArm.NO_EVENT for case in runner.FIXED_NO_EVENT_CASES)
    assert config["diagnostic_matrix"]["event_run_count"] == 0
    assert config["budget"] == {
        "run_count": 2,
        "sumo_steps_per_run": 6000,
        "maximum_sumo_steps": 12000,
        "statistical_replicate_count": 0,
    }


def test_original_network_executor_default_remains_the_original_green_rule() -> None:
    parameter = inspect.signature(
        ORIGINAL_EXECUTE_NETWORK_CASE
    ).parameters["green_seconds_function"]
    assert parameter.default is design.green_seconds_for_network_cycle


def test_ack_fails_before_binary_output_or_traffic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    output = tmp_path / "forbidden"

    def forbidden_binary(*_: object, **__: object) -> object:
        raise AssertionError("binary must not start before acknowledgement")

    monkeypatch.setattr(runner.base_runner, "_binary_version", forbidden_binary)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    with pytest.raises(runner.BaselineMarginRunError, match="acknowledgement"):
        runner.run_study(_arguments(output, "WRONG_ACK"))
    assert not output.exists()


def _valid_version(binary: str) -> dict:
    return {
        "command": binary,
        "return_code": 0,
        "first_line": f"Eclipse SUMO {binary} 1.25.0",
    }


def _result(case: design.NetworkCase, label: str = "K0") -> dict:
    return {
        "case_id": case.case_id,
        "planned_feedback_share": case.planned_feedback_share,
        "arm": case.arm.value,
        "technical_valid": True,
        "pre_event_classification": {"label": "K0"},
        "classification": {"label": label},
        "pre_event_source_queue_intervals": [],
        "source_queue_intervals": [],
        "executed_simulation_steps": 6000,
        "_pre_event_snapshot": {"unused": True},
    }


def _arguments(output: Path, acknowledgement: str) -> argparse.Namespace:
    return argparse.Namespace(
        config=CONFIG,
        output_dir=output,
        sumo_binary="sumo",
        netconvert_binary="netconvert",
        server_execution_ack=acknowledgement,
    )


def test_mocked_runner_injects_fixed_green_runs_two_and_writes_only_json_log(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen: list[tuple[str, float]] = []

    def mocked(case: design.NetworkCase, *_: object, **kwargs: object) -> dict:
        green = kwargs["green_seconds_function"]
        assert callable(green)
        seen.append((case.case_id, green(case, 37)))
        return _result(case)

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner.base_runner, "_binary_version", _valid_version)
    monkeypatch.setattr(runner.base_runner, "_compile_assets", lambda *a, **k: None)
    monkeypatch.setattr(runner.base_runner, "_execute_network_case", mocked)
    output = tmp_path / "result"
    assert runner.run_study(_arguments(output, runner.REQUIRED_ACKNOWLEDGEMENT)) == 0
    assert seen == [
        ("PHI000_D030_NO_EVENT", 4.2),
        ("PHI050_D030_NO_EVENT", 1.0),
    ]
    assert {path.name for path in output.iterdir()} == {"run.log", "run-summary.json"}
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "ZERO_MARGIN_BASELINE_FAILURE_MECHANISM_SUPPORTED"
    assert summary["ctm_transfer_authorized"] is False
    assert summary["budget"]["executed_sumo_steps"] == 12000


def test_any_non_k0_closes_fixed_network_roster_route(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def mocked(case: design.NetworkCase, *_: object, **__: object) -> dict:
        return _result(case, "K1" if case.planned_feedback_share == 0.5 else "K0")

    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner.base_runner, "_binary_version", _valid_version)
    monkeypatch.setattr(runner.base_runner, "_compile_assets", lambda *a, **k: None)
    monkeypatch.setattr(runner.base_runner, "_execute_network_case", mocked)
    output = tmp_path / "closed"
    assert runner.run_study(_arguments(output, runner.REQUIRED_ACKNOWLEDGEMENT)) == 2
    summary = json.loads((output / "run-summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "FIXED_NETWORK_ROSTER_TRANSFER_ROUTE_CLOSED"
    assert summary["ctm_transfer_authorized"] is False
