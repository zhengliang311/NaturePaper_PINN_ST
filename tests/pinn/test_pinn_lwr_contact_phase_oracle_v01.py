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

from cascade_pinn.pinn_lwr_contact_phase_oracle_v01 import (  # noqa: E402
    ContactPhaseContractError,
    derive_execution_budget,
    grid_plan,
    load_contact_phase_contract,
    observation_plan,
)


CONFIG_PATH = ROOT / "configs" / "physics" / "pinn_lwr_contact_phase_oracle_v0.1.json"
RUNNER_PATH = ROOT / "scripts" / "run_pinn_lwr_contact_phase_oracle_v01.py"
RUNNER_SPEC = importlib.util.spec_from_file_location("contact_phase_runner", RUNNER_PATH)
assert RUNNER_SPEC is not None and RUNNER_SPEC.loader is not None
runner = importlib.util.module_from_spec(RUNNER_SPEC)
RUNNER_SPEC.loader.exec_module(runner)


def test_two_contacts_stay_on_opposite_linear_branches() -> None:
    contract = load_contact_phase_contract(CONFIG_PATH)
    congested, free = contract.contacts
    assert congested.contact_id == "CONGESTED_LEFT_CONTACT"
    assert congested.speed_mps == pytest.approx(-contract.fd.congestion_wave_speed)
    assert contract.fd.critical_density < congested.left_density < congested.right_density
    assert free.contact_id == "FREE_RIGHT_CONTACT"
    assert free.speed_mps == pytest.approx(contract.fd.free_flow_speed)
    assert 0.0 < free.right_density < free.left_density < contract.fd.critical_density


def test_five_nested_grids_share_cfl_and_cover_declared_phase_cycles() -> None:
    contract = load_contact_phase_contract(CONFIG_PATH)
    plans = [grid_plan(contract, dx) for dx in contract.cell_widths_m]
    assert [row["cell_count"] for row in plans] == [80, 160, 320, 640, 1280]
    assert [row["solver_steps"] for row in plans] == [25, 50, 100, 200, 400]
    assert all(float(row["free_characteristic_cfl"]) == pytest.approx(0.8) for row in plans)
    assert all(
        float(row["congested_characteristic_cfl"]) == pytest.approx(0.24)
        for row in plans
    )
    for contact in contract.contacts:
        for dx in contract.cell_widths_m:
            observations = observation_plan(contract, contact, dx)
            phases = [float(row["subcell_phase"]) for row in observations]
            if contact.contact_id == "CONGESTED_LEFT_CONTACT":
                assert len(set(phases)) == 25
            else:
                assert len(set(phases)) == 5
                assert all(phases.count(value) == 5 for value in set(phases))


def test_budget_is_derived_from_grids_steps_and_observations() -> None:
    contract = load_contact_phase_contract(CONFIG_PATH)
    assert derive_execution_budget(contract) == {
        "contact_count": 2,
        "run_count": 10,
        "total_solver_steps": 1550,
        "finite_volume_cell_updates": 1364000,
        "observation_record_count": 250,
        "closed_form_cell_evaluations": 124000,
        "continuum_cell_average_evaluations": 124000,
    }


def test_five_grid_monotonicity_compares_the_four_adjacent_pairs() -> None:
    assert runner._strictly_decreases([5.0, 4.0, 3.0, 2.0, 1.0])
    assert not runner._strictly_decreases([5.0, 4.0, 4.0, 2.0, 1.0])


def test_budget_and_regression_thresholds_are_fixed(tmp_path: Path) -> None:
    document = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    document["execution_budget"]["total_solver_steps"] += 1
    changed_budget = tmp_path / "changed-budget.json"
    changed_budget.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ContactPhaseContractError, match="budget"):
        load_contact_phase_contract(changed_budget)

    document = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    document["qualification_criteria"]["phase_mean_loglog_regression_slope_min"] = 0.4
    changed_threshold = tmp_path / "changed-threshold.json"
    changed_threshold.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ContactPhaseContractError, match="qualification criteria"):
        load_contact_phase_contract(changed_threshold)


def _install_forbidden_solver(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    called = [False]

    def forbidden_solver(*args: object, **kwargs: object) -> None:
        called[0] = True
        raise AssertionError("traffic evolution must not run in a local contract test")

    monkeypatch.setattr(runner, "_simulate_contact", forbidden_solver)
    return called


def test_non_linux_is_rejected_before_config_output_or_solver(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    called = _install_forbidden_solver(monkeypatch)
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    output = tmp_path / "must-not-exist"
    missing_config = tmp_path / "must-not-be-read.json"
    with pytest.raises(RuntimeError, match="Linux server"):
        runner.run_contact_phase_oracle(
            missing_config, output, "revision", runner.SERVER_ACK
        )
    assert called == [False]
    assert not output.exists()


def test_wrong_ack_is_rejected_before_config_output_or_solver(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    called = _install_forbidden_solver(monkeypatch)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    output = tmp_path / "must-not-exist"
    missing_config = tmp_path / "must-not-be-read.json"
    with pytest.raises(RuntimeError, match="server-execution-ack"):
        runner.run_contact_phase_oracle(missing_config, output, "revision", "WRONG")
    assert called == [False]
    assert not output.exists()


def test_python_310_is_rejected_before_config_output_or_solver(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    called = _install_forbidden_solver(monkeypatch)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    monkeypatch.setattr(runner.sys, "version_info", (3, 10, 14, "final", 0))
    output = tmp_path / "must-not-exist"
    missing_config = tmp_path / "must-not-be-read.json"
    with pytest.raises(RuntimeError, match=r"Python >=3\.11,<3\.14"):
        runner.run_contact_phase_oracle(
            missing_config, output, "revision", runner.SERVER_ACK
        )
    assert called == [False]
    assert not output.exists()
