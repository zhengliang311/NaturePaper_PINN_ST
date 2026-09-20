from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCE_ROOT = ROOT / "src"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))

from cascade_pinn.pinn_lwr_discontinuous_flux_germ_qualification_v01 import (  # noqa: E402
    CLASS_ORDER,
    GermQualificationContractError,
    construct_interface_germ,
    derive_execution_budget,
    grid_plan,
    load_germ_qualification_contract,
)

CONFIG_PATH = (
    ROOT / "configs" / "physics" / "pinn_lwr_discontinuous_flux_germ_qualification_v0.1.json"
)
RUNNER_PATH = ROOT / "scripts" / "run_pinn_lwr_discontinuous_flux_germ_qualification_v01.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("germ_qualification_runner", RUNNER_PATH)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
runner = importlib.util.module_from_spec(RUNNER_SPEC)
RUNNER_SPEC.loader.exec_module(runner)


def test_fixed_physical_scaling_and_fifteen_nondegenerate_state_classes() -> None:
    contract = load_germ_qualification_contract(CONFIG_PATH)
    fd = contract.upstream_fd
    assert fd.free_flow_speed == pytest.approx(13.88888888888889)
    assert fd.congestion_wave_speed == pytest.approx(4.166666666666667)
    assert fd.jam_density == pytest.approx(0.15)
    assert fd.capacity == pytest.approx(0.4807692307692308)
    assert len(contract.scenarios) == 15
    assert tuple(dict.fromkeys(row.class_id for row in contract.scenarios)) == CLASS_ORDER

    for scenario in contract.scenarios:
        assert scenario.right_fd.free_flow_speed == fd.free_flow_speed
        assert scenario.right_fd.congestion_wave_speed == fd.congestion_wave_speed
        assert scenario.right_fd.critical_density == pytest.approx(
            scenario.alpha * fd.critical_density
        )
        assert scenario.right_fd.jam_density == pytest.approx(scenario.alpha * fd.jam_density)
        assert scenario.right_fd.capacity == pytest.approx(scenario.alpha * fd.capacity)
        demand = float(fd.demand(scenario.left_density))
        supply = float(scenario.right_fd.supply(scenario.right_density))
        assert min(demand, supply) == pytest.approx(scenario.expected_flux)


def test_each_trace_pair_is_uniquely_constructed_from_flux_roots_and_outgoing_waves() -> None:
    contract = load_germ_qualification_contract(CONFIG_PATH)
    for scenario in contract.scenarios:
        germ = construct_interface_germ(scenario, tolerance=contract.uniqueness_tolerance)
        assert germ.left_candidate_count == 1
        assert germ.right_candidate_count == 1
        assert float(scenario.left_fd.flux(germ.left_trace)) == pytest.approx(germ.flux)
        assert float(scenario.right_fd.flux(germ.right_trace)) == pytest.approx(germ.flux)
        assert germ.flux == pytest.approx(scenario.expected_flux)
        assert germ.left_wave.is_none or germ.left_wave.maximum_speed_mps < 0.0
        assert germ.right_wave.is_none or germ.right_wave.minimum_speed_mps > 0.0
        if scenario.class_id == "DEMAND_LIMITED_FF_STEADY":
            assert germ.left_trace == pytest.approx(scenario.left_density)
            assert germ.right_trace == pytest.approx(scenario.right_density)
            assert germ.left_wave.is_none
            assert germ.right_wave.is_none


def test_budget_is_derived_from_domain_cfl_and_single_sixty_second_run_per_grid() -> None:
    contract = load_germ_qualification_contract(CONFIG_PATH)
    plans = [grid_plan(contract, dx) for dx in contract.cell_widths_m]
    assert [row["cell_count"] for row in plans] == [40, 80, 160]
    assert [row["solver_steps"] for row in plans] == [21, 42, 84]
    assert all(float(row["realized_cfl"]) <= 0.8 for row in plans)
    assert derive_execution_budget(contract) == {
        "scenario_count": 15,
        "run_count": 45,
        "total_solver_steps": 2205,
        "finite_volume_cell_updates": 264600,
    }


def test_declared_budget_mismatch_is_rejected_before_any_solver_call(tmp_path: Path) -> None:
    document = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    document["execution_budget"]["total_solver_steps"] += 1
    changed = tmp_path / "changed.json"
    changed.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(GermQualificationContractError, match="budget"):
        load_germ_qualification_contract(changed)


def test_post_result_tolerance_relaxation_is_not_a_valid_contract(tmp_path: Path) -> None:
    document = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    document["qualification_criteria"]["observed_order_50m_to_12_5m_min"] = 0.25
    changed = tmp_path / "relaxed.json"
    changed.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(GermQualificationContractError, match="qualification criteria"):
        load_germ_qualification_contract(changed)


def test_local_runner_is_rejected_before_the_mocked_solver(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    solver_called = False

    def forbidden_solver(*args: object, **kwargs: object) -> None:
        nonlocal solver_called
        solver_called = True
        raise AssertionError("traffic solver must not run in a local test")

    monkeypatch.setattr(runner, "_simulate_run", forbidden_solver)
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="Linux server"):
        runner.run_qualification(
            CONFIG_PATH,
            tmp_path / "must-not-exist",
            "test-revision",
            runner.SERVER_ACK,
        )
    assert solver_called is False
    assert not (tmp_path / "must-not-exist").exists()


def test_wrong_ack_is_rejected_on_linux_before_the_mocked_solver(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    solver_called = False

    def forbidden_solver(*args: object, **kwargs: object) -> None:
        nonlocal solver_called
        solver_called = True
        raise AssertionError("traffic solver must not run without the exact acknowledgement")

    monkeypatch.setattr(runner, "_simulate_run", forbidden_solver)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    with pytest.raises(RuntimeError, match="server-execution-ack"):
        runner.run_qualification(
            CONFIG_PATH,
            tmp_path / "must-not-exist",
            "test-revision",
            "WRONG",
        )
    assert solver_called is False
    assert not (tmp_path / "must-not-exist").exists()


def test_unsupported_python_is_rejected_before_config_output_or_solver(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    solver_called = False

    def forbidden_solver(*args: object, **kwargs: object) -> None:
        nonlocal solver_called
        solver_called = True
        raise AssertionError("traffic solver must not run under unsupported Python")

    monkeypatch.setattr(runner, "_simulate_run", forbidden_solver)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner.sys, "version_info", (3, 10, 14))
    with pytest.raises(RuntimeError, match="Python 3.11--3.13"):
        runner.run_qualification(
            tmp_path / "missing-config-must-not-be-read.json",
            tmp_path / "must-not-exist",
            "test-revision",
            runner.SERVER_ACK,
        )
    assert solver_called is False
    assert not (tmp_path / "must-not-exist").exists()
