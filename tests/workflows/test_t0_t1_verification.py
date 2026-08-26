import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.run_t0_t1_verification import build_verification_report


ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "scripts" / "run_t0_t1_verification.py"


@pytest.fixture(scope="module")
def report() -> dict:
    return build_verification_report(generated_at_utc="2026-08-25T00:00:00Z")


def checks_by_id(report: dict) -> dict[str, dict]:
    return {check["check_id"]: check for check in report["checks"]}


def test_report_covers_required_t0_t1_contracts(report: dict) -> None:
    checks = checks_by_id(report)
    assert set(checks) == {
        "T0_CLOSED_BOUNDARY_MASS",
        "T0_OPEN_BOUNDARY_LEDGER",
        "T0_RIEMANN_SHOCK_DIRECTION",
        "T0_RIEMANN_GRID_CONVERGENCE",
        "T0_INCIDENT_INTERFACE",
        "T1_FULL_FIFO_DIVERGE",
        "T1_PRIORITY_MERGE",
        "T1_SMALL_NETWORK_MASS",
        "T1_FINITE_STORAGE_SPILLBACK",
        "T1_TIME_VARYING_MOVEMENT_CAPACITY",
        "T1_GENERAL_MXN_FULL_FIFO",
        "T1_PARTIAL_FIFO",
        "T1_MOVEMENT_PHASE_CONFLICT_SIGNALS",
    }
    required = [check for check in checks.values() if check["required_for_implemented_scope"]]
    assert len(required) == 11
    assert all(check["status"] == "PASS" for check in required)
    assert report["summary"]["implemented_scope_passed"] is True
    assert report["summary"]["verification_status"] == "PASSED_WITH_BLOCKED_SCOPE"
    assert report["summary"]["exit_code"] == 0


def test_unsupported_junction_scopes_are_blocked_and_cannot_be_claimed(report: dict) -> None:
    partial = checks_by_id(report)["T1_PARTIAL_FIFO"]
    assert partial["status"] == "BLOCKED"
    assert partial["implemented"] is False
    assert partial["required_for_implemented_scope"] is False
    assert "Do not claim" in partial["gate_effect"]
    assert report["coverage"]["t1_not_implemented"]["partial_fifo"] == {
        "status": "BLOCKED",
        "claim_allowed": False,
    }
    signals = checks_by_id(report)["T1_MOVEMENT_PHASE_CONFLICT_SIGNALS"]
    assert signals["status"] == "BLOCKED"
    assert signals["implemented"] is False
    assert signals["required_for_implemented_scope"] is False
    assert "Do not claim" in signals["gate_effect"]
    assert report["coverage"]["t1_not_implemented"][
        "movement_phase_conflict_signals"
    ] == {
        "status": "BLOCKED",
        "claim_allowed": False,
    }
    assert report["summary"]["status_counts"]["BLOCKED"] == 2


def test_report_is_only_software_verification_not_paper_evidence(report: dict) -> None:
    assert report["report_type"] == "SOFTWARE_VERIFICATION_ONLY"
    assert report["evidence_use"]["scientific_evidence"] is False
    assert report["evidence_use"]["paper_evidence"] is False
    assert report["evidence_use"]["causal_evidence"] is False
    assert report["evidence_use"]["field_validation"] is False
    assert report["gate_mapping"]["gp2_decision"] == "NOT_ASSESSED"
    assert report["gate_mapping"]["gate_decision"] == "NOT_ASSESSED"
    assert report["gate_mapping"]["automatic_gate_transition_allowed"] is False


def test_provenance_uses_portable_relative_paths(report: dict) -> None:
    assert report["provenance"]["repository_root"] == "."
    assert str(ROOT) not in json.dumps(report, ensure_ascii=False)
    assert "src/cascade_pinn/physics/network.py" in report["provenance"]["source_sha256"]
    assert (
        "configs/physics/t1_small_network.yaml" in report["provenance"]["source_sha256"]
    )
    assert (
        "src/cascade_pinn/physics/general_junction.py"
        in report["provenance"]["source_sha256"]
    )
    assert all(not Path(path).is_absolute() for path in report["provenance"]["source_sha256"])


def test_numerical_metrics_demonstrate_the_declared_contracts(report: dict) -> None:
    checks = checks_by_id(report)
    closed = checks["T0_CLOSED_BOUNDARY_MASS"]
    opened = checks["T0_OPEN_BOUNDARY_LEDGER"]
    direction = checks["T0_RIEMANN_SHOCK_DIRECTION"]
    convergence = checks["T0_RIEMANN_GRID_CONVERGENCE"]
    incident = checks["T0_INCIDENT_INTERFACE"]

    assert closed["metrics"]["relative_balance_error"] <= 1.0e-6
    assert closed["metrics"]["hard_density_violations"] == 0
    assert closed["metrics"]["hard_capacity_violations"] == 0
    assert opened["metrics"]["cumulative_inflow_mass"] > 0.0
    assert opened["metrics"]["cumulative_outflow_mass"] > 0.0
    assert opened["metrics"]["absolute_ledger_closure_error"] <= 1.0e-12
    assert direction["metrics"]["rankine_hugoniot_speed"] < 0.0
    assert all(
        run["numerical_shock_position"] < direction["configuration"][
            "initial_discontinuity"
        ]
        for run in direction["metrics"]["runs"]
    )
    errors = convergence["metrics"]["l1_errors"]
    assert errors[2] < errors[1] < errors[0]
    assert convergence["metrics"]["fine_to_coarse_l1_error_ratio"] < 0.8
    assert incident["metrics"]["phase_samples"]["closed"]["flux"] == 0.0
    assert incident["metrics"]["cumulative_source_mass"] == 0.0


def test_junction_metrics_satisfy_conservation_and_hard_constraints(report: dict) -> None:
    checks = checks_by_id(report)
    diverge = checks["T1_FULL_FIFO_DIVERGE"]
    merge = checks["T1_PRIORITY_MERGE"]
    general = checks["T1_GENERAL_MXN_FULL_FIFO"]

    assert abs(diverge["metrics"]["main_conservation_residual"]) <= 1.0e-12
    assert diverge["metrics"]["main_outgoing_flows"] == pytest.approx(
        [0.075, 0.15, 0.075]
    )
    assert diverge["metrics"]["zero_turning_outgoing_flows"] == pytest.approx(
        [0.24, 0.0, 0.16]
    )
    assert abs(merge["metrics"]["conservation_residual"]) <= 1.0e-12
    assert merge["metrics"]["incoming_flows"] == pytest.approx(
        [0.05, 0.23333333333333334, 0.11666666666666667]
    )
    assert merge["metrics"]["incoming_flows"] == pytest.approx(
        merge["metrics"]["scaled_priority_incoming_flows"]
    )
    assert general["status"] == "PASS"
    assert general["implemented"] is True
    assert general["criterion_results"][
        "published_four_by_four_table_reproduced_within_rounding"
    ] is True
    assert general["metrics"]["maximum_rounding_interval_fraction"] <= 1.0
    assert general["metrics"]["published_conservation_residual"] == pytest.approx(
        0.0,
        abs=1.0e-9,
    )
    integrated_movement = general["metrics"]["integrated_first_movement_flows"]
    assert integrated_movement[0] == pytest.approx(
        [0.08, 0.02], abs=2.0e-12
    )
    assert integrated_movement[1] == pytest.approx(
        [0.02, 0.08], abs=2.0e-12
    )
    assert general["metrics"]["absolute_ledger_closure_error"] <= 2.0e-12
    assert general["metrics"]["cumulative_inflow_mass"] > 0.0
    assert general["metrics"]["cumulative_outflow_mass"] > 0.0
    assert general["metrics"]["hard_density_violations"] == 0
    assert general["criterion_results"][
        "analytical_first_step_mass_delta_matches"
    ] is True
    assert general["criterion_results"][
        "boundary_flow_histories_reconcile_to_ledger"
    ] is True


def test_integrated_network_metrics_satisfy_the_declared_scope(report: dict) -> None:
    checks = checks_by_id(report)
    network = checks["T1_SMALL_NETWORK_MASS"]
    spillback = checks["T1_FINITE_STORAGE_SPILLBACK"]
    movement = checks["T1_TIME_VARYING_MOVEMENT_CAPACITY"]

    assert network["metrics"]["absolute_ledger_closure_error"] <= 1.0e-12
    assert network["metrics"]["relative_balance_error"] <= 1.0e-12
    assert network["metrics"]["max_step_abs_balance_residual"] <= 1.0e-12
    assert network["metrics"]["max_node_abs_conservation_residual"] <= 1.0e-12
    assert network["metrics"]["cumulative_inflow_mass"] > 0.0
    assert network["metrics"]["cumulative_outflow_mass"] > 0.0
    assert network["metrics"]["hard_density_violations"] == 0
    assert "priority_merge" in network["configuration"]["topology"]
    assert "full_fifo_diverge" in network["configuration"]["topology"]

    assert spillback["metrics"]["junction_flow_final"] < spillback["metrics"][
        "junction_flow_initial"
    ]
    assert spillback["metrics"]["receiving_supply_final"] < spillback["metrics"][
        "receiving_supply_initial"
    ]
    assert spillback["metrics"]["absolute_ledger_closure_error"] <= 1.0e-12
    assert spillback["metrics"]["hard_density_violations"] == 0

    assert movement["metrics"]["runtime_factors"] == [0.0, 0.0, 0.5, 0.5, 1.0, 1.0]
    assert movement["metrics"]["hard_capacity_violations"] == 0
    assert movement["metrics"]["relative_balance_error"] <= 1.0e-12
    assert movement["metrics"]["hard_density_violations"] == 0
    assert "movement-capacity-factor" in movement["requirement"]
    assert report["coverage"]["t1_implemented"][-1] == (
        "single_commodity_fixed_turning_positive_priority_general_mxn_full_fifo"
    )


def test_report_is_strict_json_without_nan(report: dict) -> None:
    encoded = json.dumps(report, allow_nan=False)
    decoded = json.loads(encoded)
    assert decoded["summary"] == report["summary"]


def test_cli_writes_machine_readable_json_and_returns_success(tmp_path: Path) -> None:
    output = tmp_path / "t0_t1.json"
    completed = subprocess.run(
        [sys.executable, str(RUNNER), "--output", str(output)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="strict",
        timeout=30.0,
    )

    assert completed.returncode == 0, completed.stderr
    summary = json.loads(completed.stdout)
    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert summary["verification_status"] == "PASSED_WITH_BLOCKED_SCOPE"
    assert summary["gate_decision"] == "NOT_ASSESSED"
    assert artifact["summary"]["implemented_scope_passed"] is True
    assert checks_by_id(artifact)["T1_PARTIAL_FIFO"]["status"] == "BLOCKED"
    assert checks_by_id(artifact)["T1_GENERAL_MXN_FULL_FIFO"]["status"] == "PASS"
    assert (
        checks_by_id(artifact)["T1_MOVEMENT_PHASE_CONFLICT_SIGNALS"]["status"]
        == "BLOCKED"
    )
