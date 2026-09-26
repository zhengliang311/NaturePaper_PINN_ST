"""Zero-traffic checks for the consumed-RG cross-generator diagnostic."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/experiments/run_t1_rplus_rg_cross_generator_diagnostic_v01.py"
CONFIG = ROOT / "configs/physics/t1_rplus_rg_cross_generator_diagnostic_v0.1.json"


def _load_runner():
    specification = importlib.util.spec_from_file_location("t1_rgdiag_under_test", SCRIPT)
    assert specification is not None and specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


RUNNER = _load_runner()


def test_formal_negative_contract_preflight_starts_no_traffic() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    result = RUNNER.contract_preflight(config)
    assert result["status"] == "ZERO_TRAFFIC_RG_DIAGNOSTIC_PREFLIGHT_PASSED"
    assert result["development_reference_count"] == 10
    assert result["validation_traffic_evolution_count"] == 0
    assert result["validation_profiles_consumed"] is False
    assert result["traffic_evolution_performed"] is False


def test_paired_prior_attribution_separates_ltm_miss_from_generator_miss() -> None:
    variable = np.linspace(-1.0, 1.0, 512)
    draws = np.stack(
        [
            np.ones(512),
            np.full(512, 2.0),
            variable,
            np.linspace(5.0, 6.0, 512),
            np.linspace(9.0, 11.0, 512),
        ],
        axis=1,
    )[:, None, :]
    ltm = np.broadcast_to(np.array([1.0, 2.0, 0.0, 0.0, 0.0]), (5, 1, 5))
    ctm = np.broadcast_to(np.array([1.0, 2.001, 3.0, 7.0, 10.0]), (5, 1, 5))
    result = RUNNER._paired_prior_attribution(
        draws,
        ctm,
        ltm,
        coordinate_mask=np.ones((1, 5), dtype=bool),
        constant_mask=np.array([[True, True, False, False, False]]),
        nominal_level=0.8,
        generator_agreement_tolerance=1e-12,
    )
    assert result["target_count"] == 25
    assert result["same_coordinate_ltm_missed_count"] == 10
    assert result["ctm_missed_count"] == 15
    assert result["miss_attribution_counts"] == {
        "both_covered": 5,
        "ltm_covered_ctm_missed": 10,
        "ltm_missed_ctm_covered": 5,
        "both_missed_same_side": 0,
        "both_missed_opposite_sides": 5,
    }
    assert result["prior_bank_constant_target_count"] == 10
    assert result["prior_bank_constant_generator_agreement_count"] == 5
    assert result["prior_bank_constant_generator_disagreement_count"] == 5


def test_loo_residual_prediction_never_fits_held_out_reference() -> None:
    residuals = np.array([0.0, 0.0, 0.0, 0.0, 10.0])[:, None, None]
    lower, upper, covered = RUNNER.leave_one_out_student_t_intervals(
        residuals, nominal_level=0.8
    )
    assert lower[4, 0, 0] == upper[4, 0, 0] == 0.0
    assert not bool(covered[4, 0, 0])


def test_full_mechanism_analysis_reports_both_truths_without_traffic() -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    base_config = json.loads(
        (ROOT / config["base_config_relative_path"]).read_text(encoding="utf-8")
    )
    draws = np.broadcast_to(
        np.linspace(0.0, 1.0, 512)[:, None, None], (512, 40, 3)
    ).copy()
    draws[:, -1, 0] = 1.0
    rows = []
    for index in range(5):
        ltm_truth = np.full((40, 3), 0.5)
        ctm_truth = ltm_truth.copy()
        ltm_truth[-1, 0] = 1.0
        ctm_truth[-1, 0] = 1.001
        rows.append(
            {
                "profile_id": f"RG{index + 1:02d}",
                "ctm_counts": ctm_truth,
                "ltm_truth_counts": ltm_truth,
            }
        )
    result = RUNNER.analyze_mechanism(
        config,
        base_config,
        mechanism="SUPPLY_LOSS",
        prior_predictions=draws,
        reference_rows=rows,
    )
    assert result["issues"]["2100"]["future_interval_count"] == 25
    issue = result["issues"]["2700"]
    assert issue["future_interval_count"] == 15
    attribution = issue["paired_prior_miss_attribution"]["0.8"]
    assert attribution["target_count"] == 225
    assert attribution["miss_attribution_counts"]["ltm_covered_ctm_missed"] == 5
    assert attribution["prior_bank_constant_generator_disagreement_count"] == 5
    assert len(result["coordinate_diagnostics"]) == 120
    last = result["coordinate_diagnostics"][-3]
    assert last["numerically_constant_on_prior_bank"] is True
    assert last["development_truths"][0]["ctm_minus_ltm_vehicles"] > 0.0


def test_orchestration_uses_only_rg_truths_and_closes_budget_without_traffic(
    monkeypatch, tmp_path: Path
) -> None:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    admitted = RUNNER._validate_contract(config)
    expected = {
        (str(row["truth_mechanism"]), tuple(row["truth_normalized"]))
        for row in admitted["references"]
    }
    observed_ctm = []
    observed_ltm = []
    counts = np.full((40, 3), 0.5)
    ltm_budget = {"solver_steps": 3600, "link_steps": 18000}
    prior_record = RUNNER.RPLUS.TrajectoryRecord(counts, {}, ltm_budget, True)

    class FakePhysics:
        def __init__(self, *_args, **_kwargs):
            pass

        def ctm_reference(self, mechanism, normalized):
            observed_ctm.append((mechanism, tuple(normalized)))
            return counts, {
                "budget": {"solver_steps": 14400, "ctm_cell_updates": 5760000}
            }

        def exact_ltm_record(self, mechanism, normalized):
            observed_ltm.append((mechanism, tuple(normalized)))
            return RUNNER.RPLUS.TrajectoryRecord(counts, {}, ltm_budget, True)

    def fake_prior_bank(_validated, _physics):
        return {
            "records_by_mechanism": {
                mechanism: [prior_record] * 512
                for mechanism in RUNNER.RPLUS.MECHANISMS
            },
            "accounting": {
                "ltm_run_count": 1024,
                "budget_totals": {
                    "solver_steps": 1024 * 3600,
                    "link_steps": 1024 * 18000,
                },
            },
        }

    monkeypatch.setattr(RUNNER, "_require_server", lambda *_args: None)
    monkeypatch.setattr(RUNNER.RPLUS, "ServerPhysicsAdapter", FakePhysics)
    monkeypatch.setattr(RUNNER.RPLUS, "build_common_prior_bank", fake_prior_bank)
    output_dir = tmp_path / "rgdiag"
    result = RUNNER.run_diagnostic(
        config,
        output_dir=output_dir,
        source_commit="zero-traffic-test",
        server_execution_ack=RUNNER.SERVER_EXECUTION_ACK,
    )
    assert result["status"] == RUNNER.COMPLETED_STATUS
    assert set(observed_ctm) == set(observed_ltm) == expected
    assert len(observed_ctm) == len(observed_ltm) == 10
    assert result["accounting"]["total_traffic_run_count"] == 1044
    assert result["accounting"]["total_solver_steps"] == 3866400
    assert result["decision_diagnostic"]["rw_profiles_consumed"] is False
    assert {path.name for path in output_dir.iterdir()} == {
        "run.log",
        "run-summary.json",
    }
