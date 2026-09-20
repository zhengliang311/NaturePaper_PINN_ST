from __future__ import annotations

import argparse
import ast
import importlib.util
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

import cascade_pinn.pinn_lwr_wepinn_stage_a_development_v01 as stage_a
from cascade_pinn.pinn_lwr_wepinn_source_adapter_v01 import (
    load_source_adapter_contract,
)


ROOT = Path(__file__).resolve().parents[2]
SOURCE_CONTRACT = (
    ROOT / "configs" / "physics" / "pinn_lwr_wepinn_source_adapter_v0.1.json"
)
EXPERIMENT_CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_lwr_wepinn_stage_a_development_v0.1.json"
)
RUNNER = ROOT / "scripts" / "run_pinn_lwr_wepinn_stage_a_development_v01.py"
SOURCE = (
    ROOT
    / "src"
    / "cascade_pinn"
    / "pinn_lwr_wepinn_stage_a_development_v01.py"
)


def _load_runner_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("stage_a_runner_for_test", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _experiment() -> stage_a.StageAExperiment:
    contract = load_source_adapter_contract(SOURCE_CONTRACT)
    return stage_a.load_stage_a_experiment(EXPERIMENT_CONFIG, contract)


def _preflight_fixture(experiment: stage_a.StageAExperiment) -> dict[str, object]:
    return {
        "schema_version": "PINN-LWR-WEPINN-SOURCE-PARITY-PREFLIGHT-v0.1",
        "status": "SOURCE_PARITY_PREFLIGHT_PASSED",
        "scenario_id": "LWR-SF-A01",
        "upstream": {
            "head": experiment.source_contract.document["upstream"]["commit"],
            "tracked_worktree_clean": True,
            "module_origins": dict(stage_a.EXPECTED_UPSTREAM_MODULES),
        },
        "budget": {
            "actual_optimizer_steps": 2,
            "actual_network_point_evaluations": 126440,
            "validation_calls": 0,
            "finite_volume_time_steps": 0,
            "lbfgs_steps": 0,
        },
        # Sorted JSON can place STANDARD before WE; membership, not object-key
        # order, carries the scientific meaning.
        "methods": {
            stage_a.STANDARD_METHOD: {
                "optimizer_steps": 1,
                "network_point_evaluations": 4520,
            },
            stage_a.WE_METHOD: {
                "optimizer_steps": 1,
                "network_point_evaluations": 121920,
            },
        },
    }


def test_runner_rejects_before_project_training_or_upstream_import(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = RUNNER.read_text(encoding="utf-8")
    tree = ast.parse(source)
    top_level_imports = {
        alias.name
        for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert top_level_imports <= {
        "annotations",
        "argparse",
        "Path",
        "platform",
        "sys",
    }
    assert source.index("_require_server_ack(args)") < source.index(
        "from cascade_pinn.pinn_lwr_wepinn_stage_a_development_v01 import"
    )

    runner = _load_runner_module()
    args = argparse.Namespace(server_execution_ack=runner.SERVER_ACK)
    monkeypatch.setattr(runner.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="Linux server"):
        runner._require_server_ack(args)
    monkeypatch.setattr(runner.platform, "system", lambda: "Linux")
    args.server_execution_ack = "WRONG"
    with pytest.raises(RuntimeError, match="must equal"):
        runner._require_server_ack(args)


def test_experiment_reconciles_source_faithful_early_stop_and_explicit_budgets() -> None:
    experiment = _experiment()
    document = experiment.document
    assert [scenario.scenario_id for scenario in experiment.source_contract.scenarios] == [
        "LWR-SF-A01",
        "LWR-SF-A02",
        "LWR-SF-A03",
        "LWR-SF-A04",
        "LWR-SF-A05",
        "LWR-SF-A06",
    ]
    assert document["training"] == {
        "adam_step_ceiling_per_method_scenario": 2000,
        "cosine_scheduler_steps_with_optimizer": True,
        "gradient_clip_norm": 1.0,
        "lbfgs_enabled": False,
        "early_stopping_enabled": True,
        "early_stopping_patience": 8,
        "validation_every_steps": 200,
        "best_weight_restoration": True,
        "seed_policy": "RESET_ONCE_PER_SCENARIO_THEN_RUN_FIXED_METHOD_ORDER",
    }
    assert document["budget"] == {
        "preflight_optimizer_steps_excluded_from_development": 2,
        "development_optimizer_step_ceiling": 24000,
        "equal_optimizer_step_ceiling_across_neural_methods": True,
        "equal_network_point_evaluations_across_neural_methods": False,
        "we_training_network_point_ceiling": 1463040000,
        "standard_training_network_point_ceiling": 54240000,
        "we_validation_network_point_ceiling": 8046720,
        "standard_validation_network_point_ceiling": 298320,
        "metric_network_point_evaluations": 18000,
        "all_development_neural_point_ceiling": 1525643040,
        "finite_volume_space_cells": 800,
        "finite_volume_cfl": 0.9,
        "finite_volume_solver_call_ceiling": 12,
        "finite_volume_time_step_ceiling": 1926,
        "finite_volume_cell_update_ceiling": 1540800,
        "analytic_truth_point_evaluations": 9000,
    }
    assert document["evaluation"]["source_faithful_diagnostics"] == {
        stage_a.WE_METHOD: [
            "HELD_OUT_STRUCTURED_GRID_WEAK_CONSERVATION_LOSS",
            "HELD_OUT_STRUCTURED_GRID_KRUZKOV_ENTROPY_LOSS",
            "SHARED_BOUNDARY_QUADRATURE_LOSS",
            "HARD_INITIAL_CONDITION_STRUCTURAL_ZERO_LOSS",
        ],
        stage_a.STANDARD_METHOD: [
            "HELD_OUT_FIXED_INTERIOR_STRONG_PDE_RESIDUAL_LOSS",
            "HELD_OUT_FIXED_INITIAL_SAMPLE_LOSS",
            "SHARED_BOUNDARY_QUADRATURE_LOSS",
        ],
    }


def test_contract_change_to_disable_early_stop_is_rejected(tmp_path: Path) -> None:
    document = json.loads(EXPERIMENT_CONFIG.read_text(encoding="utf-8"))
    document["training"]["early_stopping_enabled"] = False
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    contract = load_source_adapter_contract(SOURCE_CONTRACT)
    with pytest.raises(stage_a.StageADevelopmentError, match="early_stopping_enabled"):
        stage_a.load_stage_a_experiment(path, contract)


def test_successful_preflight_is_required_without_assuming_json_object_order(
    tmp_path: Path,
) -> None:
    experiment = _experiment()
    payload = _preflight_fixture(experiment)
    path = tmp_path / "preflight.json"
    path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
    observed = stage_a.validate_source_parity_preflight(path, experiment)
    assert observed["status"] == "SOURCE_PARITY_PREFLIGHT_PASSED"

    payload["budget"]["actual_network_point_evaluations"] = 126439
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(stage_a.StageADevelopmentError, match="actual_network_point_evaluations"):
        stage_a.validate_source_parity_preflight(path, experiment)


def test_exact_riemann_truth_covers_moving_stationary_and_rarefaction_families() -> None:
    experiment = _experiment()
    contract = experiment.source_contract
    scenarios = {row.scenario_id: row for row in contract.scenarios}

    moving = scenarios["LWR-SF-A01"]
    moving_position = moving.discontinuity + contract.shock_speed(moving) * 0.24
    moving_values = stage_a.triangular_lwr_riemann_state(
        contract,
        moving,
        np.array([moving_position - 1e-6, moving_position + 1e-6]),
        0.24,
    )
    assert moving_values.tolist() == pytest.approx(
        [moving.left_density, moving.right_density]
    )

    stationary = scenarios["LWR-SF-A03"]
    assert contract.shock_speed(stationary) == pytest.approx(0.0, abs=1e-15)
    stationary_values = stage_a.triangular_lwr_riemann_state(
        contract,
        stationary,
        np.array([stationary.discontinuity - 1e-6, stationary.discontinuity + 1e-6]),
        0.24,
    )
    assert stationary_values.tolist() == pytest.approx(
        [stationary.left_density, stationary.right_density]
    )

    rarefaction = scenarios["LWR-SF-A05"]
    left_front = rarefaction.discontinuity - contract.congestion_wave_speed * 0.24
    right_front = rarefaction.discontinuity + contract.free_flow_speed * 0.24
    rarefaction_values = stage_a.triangular_lwr_riemann_state(
        contract,
        rarefaction,
        np.array([left_front - 1e-6, 0.5 * (left_front + right_front), right_front + 1e-6]),
        0.24,
    )
    assert rarefaction_values.tolist() == pytest.approx(
        [rarefaction.left_density, contract.critical_density, rarefaction.right_density]
    )


@pytest.mark.parametrize("scenario_id", [f"LWR-SF-A0{i}" for i in range(1, 7)])
@pytest.mark.parametrize("time_value", [0.0, 0.12, 0.24])
def test_exact_cell_averages_reproduce_continuum_mass(
    scenario_id: str,
    time_value: float,
) -> None:
    experiment = _experiment()
    contract = experiment.source_contract
    scenario = next(row for row in contract.scenarios if row.scenario_id == scenario_id)
    edges = np.linspace(0.0, 1.0, 801)
    averages = stage_a.exact_riemann_cell_averages(
        contract,
        scenario,
        edges,
        time_value,
    )
    assert averages.shape == (800,)
    assert float(np.min(averages)) >= 0.0
    assert float(np.max(averages)) <= 1.0
    assert np.sum(averages * np.diff(edges)) == pytest.approx(
        stage_a.exact_domain_mass(contract, scenario, time_value),
        abs=2e-15,
    )


def test_shock_localization_requires_one_resolved_increasing_crossing() -> None:
    coordinates = np.linspace(0.0, 1.0, 501)
    values = 0.1 + 0.7 / (1.0 + np.exp(-(coordinates - 0.42) / 0.004))
    observed = stage_a.shock_position_from_samples(
        values,
        coordinates,
        left_density=0.1,
        right_density=0.8,
        minimum_resolved_jump_fraction=0.5,
    )
    assert observed == pytest.approx(0.42, abs=2e-4)
    unresolved = np.full_like(coordinates, 0.45)
    assert (
        stage_a.shock_position_from_samples(
            unresolved,
            coordinates,
            left_density=0.1,
            right_density=0.8,
            minimum_resolved_jump_fraction=0.5,
        )
        is None
    )


def _empty_execution_counter() -> dict[str, int]:
    return {
        "optimizer_steps": 0,
        "scheduler_steps": 0,
        "training_network_point_evaluations": 0,
        "validation_network_point_evaluations": 0,
        "metric_network_point_evaluations": 0,
        "validation_calls": 0,
        "finite_volume_solver_calls": 0,
        "finite_volume_time_steps": 0,
        "finite_volume_cell_updates": 0,
        "analytic_truth_point_evaluations": 0,
        "lbfgs_steps": 0,
    }


def test_fvm_proxy_delegates_equation_and_positive_snapshots_are_final_time_aligned() -> None:
    experiment = _experiment()
    contract = experiment.source_contract
    scenario = contract.scenarios[0]
    problem = stage_a.HomogeneousTriangularLWRProblem(
        contract,
        scenario,
        torch_module=object(),
        numpy_module=np,
    )
    calls: list[tuple[float, ...]] = []
    edges = np.linspace(0.0, 1.0, 801)
    centers = 0.5 * (edges[:-1] + edges[1:])

    def fake_run_fvm(proxy, save_times, n_fvm, cfl):
        assert proxy.equation == "LWR_TRIANGULAR"
        assert n_fvm == 800
        assert cfl == pytest.approx(0.9)
        calls.append(tuple(save_times))
        target = float(save_times[-1])
        # One mocked native update per call is enough to exercise accounting;
        # analytical cell averages keep the metric path deterministic.
        proxy.godunov_flux_np(np.zeros(801), np.zeros(801))
        return centers, {
            0.0: stage_a.exact_riemann_cell_averages(contract, scenario, edges, 0.0),
            target: stage_a.exact_riemann_cell_averages(
                contract, scenario, edges, target
            ),
        }

    execution = _empty_execution_counter()
    result = stage_a._run_finite_volume_reference(
        problem=problem,
        scenario=scenario,
        experiment=experiment,
        bindings=SimpleNamespace(run_fvm=fake_run_fvm),
        execution=execution,
    )
    assert calls == [(0.0, 0.12), (0.0, 0.24)]
    assert result["snapshot_alignment"] == (
        "SEPARATE_UPSTREAM_RUN_PER_POSITIVE_SNAPSHOT_AS_FINAL_TIME"
    )
    assert result["solver_calls"] == 2
    assert result["time_steps"] == 2
    assert execution["finite_volume_solver_calls"] == 2
    assert execution["finite_volume_time_steps"] == 2
    assert execution["finite_volume_cell_updates"] == 1600


def test_failure_paths_preserve_consumed_point_optimizer_and_fvm_work() -> None:
    class FakeOutput:
        def detach(self):
            return self

        def numel(self):
            return 5

        def amin(self):
            return float("nan")

        def amax(self):
            return 0.5

    class FakeStack:
        def cpu(self):
            return self

        def tolist(self):
            return [float("nan"), 0.5]

    fake_torch = SimpleNamespace(
        is_tensor=lambda value: isinstance(value, FakeOutput),
        stack=lambda values: FakeStack(),
    )
    forward_counter = stage_a._ForwardCounter(fake_torch, 1.0)
    with pytest.raises(stage_a.StageADevelopmentError, match="non-finite"):
        forward_counter.hook(None, None, FakeOutput())
    assert forward_counter.calls == 1
    assert forward_counter.points == 5

    execution = _empty_execution_counter()
    counter = SimpleNamespace(points=17)
    with pytest.raises(stage_a.StageADevelopmentError, match="expected exactly 10"):
        stage_a._consume_points(
            counter,
            0,
            10,
            "training_network_point_evaluations",
            execution,
        )
    assert execution["training_network_point_evaluations"] == 17

    def failed_optimizer() -> None:
        raise RuntimeError("optimizer failed")

    with pytest.raises(RuntimeError, match="optimizer failed"):
        stage_a._invoke_and_count_success(
            failed_optimizer, execution, "optimizer_steps"
        )
    assert execution["optimizer_steps"] == 0
    stage_a._invoke_and_count_success(lambda: None, execution, "optimizer_steps")
    assert execution["optimizer_steps"] == 1

    experiment = _experiment()
    contract = experiment.source_contract
    scenario = contract.scenarios[0]
    problem = stage_a.HomogeneousTriangularLWRProblem(
        contract,
        scenario,
        torch_module=object(),
        numpy_module=np,
    )

    def failing_fvm(proxy, save_times, n_fvm, cfl):
        del save_times, n_fvm, cfl
        assert proxy.equation == "LWR_TRIANGULAR"
        proxy.godunov_flux_np(np.zeros(801), np.zeros(801))
        raise RuntimeError("injected FVM failure")

    with pytest.raises(RuntimeError, match="injected FVM failure"):
        stage_a._run_finite_volume_reference(
            problem=problem,
            scenario=scenario,
            experiment=experiment,
            bindings=SimpleNamespace(run_fvm=failing_fvm),
            execution=execution,
        )
    assert execution["finite_volume_solver_calls"] == 1
    assert execution["finite_volume_time_steps"] == 1
    assert execution["finite_volume_cell_updates"] == 800


def test_implementation_uses_upstream_objects_and_forbids_training_artifacts() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "class WEPINN" not in source
    assert "class StandardPINN" not in source
    assert "def compute_we_losses" not in source
    assert "def compute_pinn_losses" not in source
    assert '"runners.scalar.runner": "runners/scalar/runner.py"' in source
    assert '"problems.scalar.fvm": "problems/scalar/fvm.py"' in source
    assert "torch.save" not in source
    assert "np.save" not in source
    assert "LBFGS(" not in source
    assert "run-summary.json" in source
    assert "run.log" in source
    assert '"cuda_runtime"' in source
    assert '"gpu_name"' in source


def test_core_has_no_top_level_torch_or_generic_upstream_import() -> None:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    prohibited_roots = {"torch", "models", "runners", "losses", "problems", "utils"}
    for node in tree.body:
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] not in prohibited_roots for alias in node.names)
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            assert node.module.split(".")[0] not in prohibited_roots
