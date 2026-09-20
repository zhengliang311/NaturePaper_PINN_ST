from __future__ import annotations

import ast
import importlib.util
import io
import json
import math
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

import cascade_pinn.pinn_lwr_strong_form_comparator_qualification_v01 as qualification


ROOT = Path(__file__).resolve().parents[2]
CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_lwr_strong_form_comparator_qualification_v0.1.json"
)
SOURCE_CONTRACT = ROOT / "configs" / "physics" / "pinn_lwr_wepinn_source_adapter_v0.1.json"
PROFILE = ROOT / "configs" / "physics" / "pinn_moving_shock_vertical_slice_v0.2.json"
SOURCE = (
    ROOT
    / "src"
    / "cascade_pinn"
    / "pinn_lwr_strong_form_comparator_qualification_v01.py"
)
RUNNER = ROOT / "scripts" / "run_pinn_lwr_strong_form_comparator_qualification_v01.py"


def _experiment() -> qualification.StrongComparatorQualification:
    return qualification.load_strong_comparator_qualification(
        CONFIG, SOURCE_CONTRACT, PROFILE
    )


def _load_runner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("strong_comparator_runner_for_test", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_contract_reuses_project_native_profile_and_derives_exact_budget() -> None:
    experiment = _experiment()
    assert tuple(row.scenario_id for row in experiment.scenarios) == qualification.SCENARIO_IDS
    assert experiment.document["method_order"] == list(qualification.METHOD_ORDER)
    assert experiment.document["methods"][qualification.GLOBAL_AV_METHOD][
        "localized_viscosity"
    ] is False
    assert experiment.document["finite_volume_reference"][
        "maximum_relative_l1_error"
    ] == pytest.approx(0.015)
    assert experiment.document["evaluation"]["zero_field_collapse_definition"] == (
        "ANY_SNAPSHOT_MAXIMUM_DENSITY_LE_1E-7"
    )
    assert qualification.expected_budget(
        experiment.document, experiment.source_contract
    ) == {
        "scenario_count": 6,
        "method_count": 2,
        "algorithmic_seeds_per_scenario": 4,
        "training_run_count": 48,
        "optimizer_steps": 196_608,
        "backward_passes": 196_608,
        "training_network_point_evaluations": 956_301_312,
        "validation_calls": 816,
        "validation_network_point_evaluations": 3_969_024,
        "state_evaluation_count": 96,
        "state_metric_network_point_evaluations": 460_800,
        "all_neural_network_point_evaluations": 960_731_136,
        "finite_volume_solver_calls": 12,
        "finite_volume_time_step_ceiling": 1_926,
        "finite_volume_cell_update_ceiling": 1_540_800,
        "lbfgs_steps": 0,
    }


@pytest.mark.parametrize(
    ("section", "key", "value", "message"),
    [
        ("cohort", "algorithmic_seed_offsets", [0, 1, 2, 3], "seed_offsets"),
        ("methods", qualification.GLOBAL_AV_METHOD, {"localized_viscosity": True}, "GLOBAL_AV"),
        ("budget", "optimizer_steps", 1, "budget"),
    ],
)
def test_contract_rejects_seed_method_or_budget_drift(
    tmp_path: Path,
    section: str,
    key: str,
    value: object,
    message: str,
) -> None:
    document = json.loads(CONFIG.read_text(encoding="utf-8"))
    document[section][key] = value
    changed = tmp_path / "changed.json"
    changed.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(qualification.StrongComparatorQualificationError, match=message):
        qualification.load_strong_comparator_qualification(
            changed, SOURCE_CONTRACT, PROFILE
        )


def test_fixed_training_and_independent_validation_samples_have_exact_sizes() -> None:
    experiment = _experiment()
    scenario = experiment.scenarios[0]
    train, validation = qualification._sample_arrays(
        experiment, scenario, scenario.seed
    )
    assert train["initial_coordinates"].shape == (512, 2)
    assert train["boundary_left"].shape == (128, 2)
    assert train["boundary_right"].shape == (128, 2)
    assert train["interior"].shape == (4096, 2)
    assert validation["initial_coordinates"].shape == (512, 2)
    assert validation["boundary_left"].shape == (128, 2)
    assert validation["boundary_right"].shape == (128, 2)
    assert validation["interior"].shape == (4096, 2)
    assert not np.array_equal(train["initial_coordinates"], validation["initial_coordinates"])
    assert not np.array_equal(train["interior"], validation["interior"])


def test_inverse_softplus_initializes_exact_global_viscosity() -> None:
    target = 0.0025
    eta = qualification.inverse_softplus(target)
    assert math.log1p(math.exp(eta)) == pytest.approx(target, abs=1e-15)


def test_runner_rejects_before_numpy_torch_project_config_or_output_access() -> None:
    source = RUNNER.read_text(encoding="utf-8")
    tree = ast.parse(source)
    top_level_roots = {
        alias.name.split(".")[0]
        for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert "numpy" not in top_level_roots
    assert "torch" not in top_level_roots
    assert "cascade_pinn" not in top_level_roots
    assert source.index("_require_preimport_environment(args.server_execution_ack)") < source.index(
        "import numpy as np"
    )
    runner = _load_runner()
    with pytest.raises(RuntimeError, match="Linux server"):
        runner._require_preimport_environment(
            runner.SERVER_ACK, system="Windows", version_info=(3, 11, 0)
        )
    with pytest.raises(RuntimeError, match="must equal"):
        runner._require_preimport_environment(
            "WRONG", system="Linux", version_info=(3, 11, 0)
        )
    with pytest.raises(RuntimeError, match="Python"):
        runner._require_preimport_environment(
            runner.SERVER_ACK, system="Linux", version_info=(3, 10, 14)
        )


def test_runner_requires_declared_numpy_torch_and_cuda_ranges() -> None:
    runner = _load_runner()
    good_numpy = SimpleNamespace(__version__="2.4.4")
    good_torch = SimpleNamespace(
        __version__="2.6.0+cu124", cuda=SimpleNamespace(is_available=lambda: True)
    )
    runner._require_numeric_runtime(good_numpy, good_torch)
    with pytest.raises(RuntimeError, match="NumPy"):
        runner._require_numeric_runtime(
            SimpleNamespace(__version__="1.26.4"), good_torch
        )
    with pytest.raises(RuntimeError, match="Torch"):
        runner._require_numeric_runtime(
            good_numpy,
            SimpleNamespace(
                __version__="2.5.1+cu121",
                cuda=SimpleNamespace(is_available=lambda: True),
            ),
        )
    with pytest.raises(RuntimeError, match="CUDA"):
        runner._require_numeric_runtime(
            good_numpy,
            SimpleNamespace(
                __version__="2.6.0", cuda=SimpleNamespace(is_available=lambda: False)
            ),
        )


def _state(*, error: float, shock: bool, technical: bool = True) -> dict[str, object]:
    snapshots = [
        {
            "time": 0.0,
            "shock_detected": shock,
            "shock_localization_absolute_error": 0.005 if shock else None,
        },
        {
            "time": 0.12,
            "shock_detected": shock,
            "shock_localization_absolute_error": 0.005 if shock else None,
        },
        {
            "time": 0.24,
            "shock_detected": shock,
            "shock_localization_absolute_error": 0.005 if shock else None,
        },
    ]
    return {
        "technical_valid": technical,
        "positive_time": {
            "mean_relative_l1_error": error,
            "mean_relative_mass_error": 0.01,
        },
        "per_snapshot": snapshots,
    }


def _synthetic_runs(
    experiment: qualification.StrongComparatorQualification,
    *,
    inviscid_error: float,
    global_av_error: float,
) -> list[dict[str, object]]:
    runs: list[dict[str, object]] = []
    for scenario in experiment.scenarios:
        shock = scenario.scenario_id in qualification.SHOCK_SCENARIO_IDS
        for seed in experiment.seeds(scenario):
            for method, error in (
                (qualification.INVISCID_METHOD, inviscid_error),
                (qualification.GLOBAL_AV_METHOD, global_av_error),
            ):
                state = _state(error=error, shock=shock)
                runs.append(
                    {
                        "scenario_id": scenario.scenario_id,
                        "method_id": method,
                        "seed": seed,
                        "technical_success": True,
                        "states": {
                            "TERMINAL_OPTIMIZER_STATE": state,
                            "BEST_VALIDATION_STATE": state,
                        },
                    }
                )
    return runs


def test_selection_prefers_global_av_only_when_all_prospective_conditions_hold() -> None:
    experiment = _experiment()
    result = qualification.qualify_results(
        experiment,
        _synthetic_runs(experiment, inviscid_error=0.08, global_av_error=0.07),
    )
    assert result["status"] == qualification.SUCCESS_STATUS
    assert result["selected_method"] == qualification.GLOBAL_AV_METHOD
    assert result["global_av_selection"]["shock_seed_pair_wins"] == 16


def test_selection_falls_back_to_eligible_inviscid_then_negative() -> None:
    experiment = _experiment()
    fallback = qualification.qualify_results(
        experiment,
        _synthetic_runs(experiment, inviscid_error=0.08, global_av_error=0.081),
    )
    assert fallback["selected_method"] == qualification.INVISCID_METHOD
    negative = qualification.qualify_results(
        experiment,
        _synthetic_runs(experiment, inviscid_error=0.20, global_av_error=0.19),
    )
    assert negative["status"] == qualification.NEGATIVE_STATUS
    assert negative["selected_method"] is None


def test_method_specific_technical_failure_does_not_cancel_inviscid() -> None:
    experiment = _experiment()
    runs = _synthetic_runs(experiment, inviscid_error=0.08, global_av_error=0.07)
    failed_global_av = next(
        row for row in runs if row["method_id"] == qualification.GLOBAL_AV_METHOD
    )
    failed_global_av["technical_success"] = False
    result = qualification.qualify_results(experiment, runs)
    assert result["all_runs_technical"] is False
    assert result["method_all_runs_technical"] == {
        qualification.INVISCID_METHOD: True,
        qualification.GLOBAL_AV_METHOD: False,
    }
    assert result["method_eligible"][qualification.INVISCID_METHOD] is True
    assert result["method_eligible"][qualification.GLOBAL_AV_METHOD] is False
    assert result["selected_method"] == qualification.INVISCID_METHOD


def test_positive_time_zero_field_cannot_be_hidden_by_nonzero_t0() -> None:
    summary = qualification._zero_field_summary(
        [
            {"time": 0.0, "zero_field_collapse": False},
            {"time": 0.12, "zero_field_collapse": True},
            {"time": 0.24, "zero_field_collapse": True},
        ]
    )
    assert summary == {"any_snapshot": True, "any_positive_time": True}


def test_global_av_requires_practical_not_floating_point_improvement() -> None:
    experiment = _experiment()
    tiny_improvement = qualification.qualify_results(
        experiment,
        _synthetic_runs(
            experiment,
            inviscid_error=0.08,
            global_av_error=0.08 - 1e-12,
        ),
    )
    checks = tiny_improvement["global_av_selection"]["checks"]
    assert checks[
        "strictly_lower_equal_scenario_aggregate_median_error_than_inviscid"
    ] is True
    assert checks[
        "minimum_absolute_equal_scenario_aggregate_median_improvement_met"
    ] is False
    assert tiny_improvement["selected_method"] == qualification.INVISCID_METHOD


def test_scenario_needs_three_individual_seeds_even_when_median_passes() -> None:
    experiment = _experiment()
    runs = _synthetic_runs(experiment, inviscid_error=0.05, global_av_error=0.04)
    inviscid_a01 = [
        row
        for row in runs
        if row["method_id"] == qualification.INVISCID_METHOD
        and row["scenario_id"] == "LWR-SF-A01"
    ]
    for index, row in enumerate(inviscid_a01):
        error = 0.05 if index < 2 else 0.17
        for state in row["states"].values():
            state["positive_time"]["mean_relative_l1_error"] = error
    result = qualification.qualify_results(experiment, runs)
    a01 = result["scenario_summaries"][qualification.INVISCID_METHOD]["LWR-SF-A01"]
    assert a01["four_seed_median_best_positive_time_relative_l1"] == pytest.approx(0.11)
    assert a01["checks"][
        "median_best_positive_time_relative_l1_within_threshold"
    ] is True
    assert a01["individual_seed_threshold_pass_count"] == 2
    assert a01["checks"]["minimum_individual_seed_threshold_passes_met"] is False
    assert a01["eligible"] is False


def test_fvm_wrapper_logs_started_and_completed_or_failed_without_evolution() -> None:
    experiment = _experiment()
    scenario = experiment.scenarios[0]
    completed_log = io.StringIO()

    def fake_solver(contract, observed_scenario, target, cells, cfl):
        assert contract is experiment.source_contract
        assert observed_scenario is scenario
        assert (target, cells, cfl) == pytest.approx((0.12, 800, 0.9))
        return np.zeros(800), 107

    _, steps = qualification._run_logged_fvm_call(
        solver=fake_solver,
        log=completed_log,
        contract=experiment.source_contract,
        scenario=scenario,
        target_time=0.12,
        cell_count=800,
        cfl=0.9,
    )
    assert steps == 107
    events = [json.loads(line)["event"] for line in completed_log.getvalue().splitlines()]
    assert events == ["FINITE_VOLUME_CALL_STARTED", "FINITE_VOLUME_CALL_COMPLETED"]

    failed_log = io.StringIO()

    def failed_solver(*args):
        del args
        raise RuntimeError("injected")

    with pytest.raises(RuntimeError, match="injected"):
        qualification._run_logged_fvm_call(
            solver=failed_solver,
            log=failed_log,
            contract=experiment.source_contract,
            scenario=scenario,
            target_time=0.24,
            cell_count=800,
            cfl=0.9,
        )
    events = [json.loads(line)["event"] for line in failed_log.getvalue().splitlines()]
    assert events == ["FINITE_VOLUME_CALL_STARTED", "FINITE_VOLUME_CALL_FAILED"]


def test_fvm_nonfinite_or_budget_overrun_fails_before_training() -> None:
    experiment = _experiment()
    invalid = np.full(800, 0.2, dtype=np.float64)
    invalid[17] = np.nan
    with pytest.raises(
        qualification.StrongComparatorQualificationError, match="non-finite"
    ):
        qualification._validate_fvm_density(
            invalid, experiment.source_contract, 800
        )

    execution = qualification._empty_execution()
    execution["finite_volume_solver_calls"] = 12
    execution["finite_volume_time_steps"] = 1_927
    execution["finite_volume_cell_updates"] = 1_927 * 800
    with pytest.raises(
        qualification.StrongComparatorQualificationError,
        match="finite_volume_time_steps exceeds",
    ):
        qualification._assert_fvm_budget(
            experiment, execution, require_complete=True
        )


def test_injected_fvm_l1_mismatch_records_reference_failure_without_evolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    experiment = _experiment()
    monkeypatch.setattr(
        qualification,
        "_run_logged_fvm_call",
        lambda **kwargs: (np.full(800, 0.4, dtype=np.float64), 1),
    )
    monkeypatch.setattr(
        qualification,
        "exact_riemann_cell_averages",
        lambda *args: np.full(800, 0.2, dtype=np.float64),
    )
    log = io.StringIO()
    with pytest.raises(
        qualification.StrongComparatorQualificationError,
        match="relative L1 error .* exceeds 0.015",
    ):
        qualification._run_fvm_references(
            experiment, qualification._empty_execution(), log
        )
    events = [json.loads(line)["event"] for line in log.getvalue().splitlines()]
    assert events == ["FINITE_VOLUME_REFERENCE_FAILED"]


def test_source_contains_no_checkpoint_or_localized_viscosity_arm() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "torch.save" not in source
    assert "np.save" not in source
    assert "LBFGS" not in source
    assert "PROJECT_NATIVE_SIGMOID_LOCAL" not in source
    assert "TERMINAL_OPTIMIZER_STATE" in source
    assert "BEST_VALIDATION_STATE" in source
    assert "project_revision" in source
