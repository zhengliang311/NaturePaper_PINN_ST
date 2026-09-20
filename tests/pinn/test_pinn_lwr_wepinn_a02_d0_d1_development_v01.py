from __future__ import annotations

import argparse
import ast
import importlib.util
import io
import json
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

import cascade_pinn.pinn_lwr_wepinn_a02_d0_d1_development_v01 as diagnostic
import cascade_pinn.pinn_lwr_wepinn_stage_a_development_v01 as stage_a
from cascade_pinn.pinn_lwr_wepinn_source_adapter_v01 import (
    load_source_adapter_contract,
)


ROOT = Path(__file__).resolve().parents[2]
SOURCE_CONTRACT = (
    ROOT / "configs" / "physics" / "pinn_lwr_wepinn_source_adapter_v0.1.json"
)
STAGE_A_CONFIG = (
    ROOT / "configs" / "physics" / "pinn_lwr_wepinn_stage_a_development_v0.1.json"
)
EXPERIMENT_CONFIG = (
    ROOT
    / "configs"
    / "physics"
    / "pinn_lwr_wepinn_a02_d0_d1_development_v0.1.json"
)
SOURCE = (
    ROOT
    / "src"
    / "cascade_pinn"
    / "pinn_lwr_wepinn_a02_d0_d1_development_v01.py"
)
RUNNER = ROOT / "scripts" / "run_pinn_lwr_wepinn_a02_d0_d1_development_v01.py"


def _experiment() -> diagnostic.A02D0D1Experiment:
    contract = load_source_adapter_contract(SOURCE_CONTRACT)
    stage_a_experiment = stage_a.load_stage_a_experiment(STAGE_A_CONFIG, contract)
    return diagnostic.load_a02_d0_d1_experiment(
        EXPERIMENT_CONFIG, stage_a_experiment
    )


def _load_runner_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("a02_d0_d1_runner_for_test", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_config_freezes_consumed_a02_two_arms_eight_seeds_and_exact_budgets() -> None:
    experiment = _experiment()
    assert experiment.scenario.scenario_id == "LWR-SF-A02"
    assert experiment.seeds == diagnostic.FIXED_SEEDS
    assert experiment.document["method_order"] == list(diagnostic.METHOD_ORDER)
    assert experiment.document["d1_result_contract"]["we_training_in_d0"] is False
    assert experiment.document["budget"] == {
        "seed_count": 8,
        "method_count": 2,
        "neural_training_count": 16,
        "optimizer_step_ceiling": 32000,
        "scheduler_step_ceiling": 32000,
        "validation_call_ceiling": 176,
        "training_network_point_ceiling": 144640000,
        "validation_network_point_ceiling": 795520,
        "state_diagnostic_network_point_ceiling": 144640,
        "state_metric_network_point_ceiling": 48000,
        "all_neural_network_point_ceiling": 145628160,
        "state_evaluation_count": 32,
        "component_gradient_backward_call_ceiling": 96,
        "analytic_truth_point_evaluations": 1500,
        "finite_volume_space_cells": 800,
        "finite_volume_cfl": 0.9,
        "finite_volume_solver_call_ceiling": 2,
        "finite_volume_time_step_ceiling": 321,
        "finite_volume_cell_update_ceiling": 256800,
        "lbfgs_step_ceiling": 0,
        "equal_optimizer_step_ceiling_across_methods": True,
        "equal_network_point_ceiling_across_methods": True,
    }


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (("fixed_seeds", None, [1] * 8), "fixed_seeds"),
        (("budget", "optimizer_step_ceiling", 31999), "budget"),
        (("d1_result_contract", "we_training_in_d0", True), "we_training_in_d0"),
        (("diagnostics", "positive_time_error_is_primary", False), "positive_time"),
    ],
)
def test_contract_rejects_budget_seed_scope_or_d1_drift(
    tmp_path: Path,
    mutation: tuple[str, str | None, object],
    message: str,
) -> None:
    document = json.loads(EXPERIMENT_CONFIG.read_text(encoding="utf-8"))
    section, key, value = mutation
    if key is None:
        document[section] = value
    else:
        document[section][key] = value
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    contract = load_source_adapter_contract(SOURCE_CONTRACT)
    stage_a_experiment = stage_a.load_stage_a_experiment(STAGE_A_CONFIG, contract)
    with pytest.raises(diagnostic.A02D0D1DevelopmentError, match=message):
        diagnostic.load_a02_d0_d1_experiment(path, stage_a_experiment)


def test_runner_rejects_before_importing_project_training_or_torch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = RUNNER.read_text(encoding="utf-8")
    tree = ast.parse(source)
    top_level_roots = {
        alias.name.split(".")[0]
        for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert "torch" not in top_level_roots
    assert "cascade_pinn" not in top_level_roots
    assert source.index("_require_server_ack(args)") < source.index(
        "from cascade_pinn.pinn_lwr_wepinn_a02_d0_d1_development_v01 import"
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


class _NumpyTorch:
    @staticmethod
    def clamp(value, min, max):
        return np.clip(value, min, max)

    @staticmethod
    def sigmoid(value):
        return 1.0 / (1.0 + np.exp(-value))


def _activation_problem(method_id: str) -> diagnostic.DiagnosticLWRProblem:
    problem = object.__new__(diagnostic.DiagnosticLWRProblem)
    problem.contract = SimpleNamespace(jam_density=1.0)
    problem._torch = _NumpyTorch()
    problem.method_id = method_id
    problem.activation_probe = diagnostic.OutputActivationProbe(1.0)
    return problem


def test_output_probe_distinguishes_hard_clamp_from_differentiable_bound() -> None:
    raw = np.array([[-2.0], [0.0], [0.5], [1.0], [2.0]])
    x = np.zeros_like(raw)
    hard = _activation_problem(diagnostic.HARD_METHOD)
    hard.activation_probe.begin("hard")
    hard_output = hard.output_activation(raw, x)
    hard_summary = hard.activation_probe.finish("hard")
    assert hard_output[:, 0].tolist() == [0.0, 0.0, 0.5, 1.0, 1.0]
    assert hard_summary["raw_below_zero_fraction"] == pytest.approx(0.2)
    assert hard_summary["raw_above_jam_fraction"] == pytest.approx(0.2)
    assert hard_summary["output_at_zero_fraction"] == pytest.approx(0.4)
    assert hard_summary["output_at_jam_fraction"] == pytest.approx(0.4)

    bounded = _activation_problem(diagnostic.BOUNDED_METHOD)
    bounded.activation_probe.begin("bounded")
    bounded_output = bounded.output_activation(raw, x)
    bounded_summary = bounded.activation_probe.finish("bounded")
    assert np.all((bounded_output > 0.0) & (bounded_output < 1.0))
    assert bounded_summary["raw_below_zero_fraction"] == pytest.approx(0.2)
    assert bounded_summary["raw_above_jam_fraction"] == pytest.approx(0.2)
    assert bounded_summary["output_strictly_inside_domain_fraction"] == 1.0


def test_complete_best_state_restores_we_temperature_after_official_weights() -> None:
    class FakeModel:
        def __init__(self) -> None:
            self.weight = 3
            self.temp = 0.25

        def state_dict(self):
            return {"weight": self.weight}

        def set_temperature(self, value):
            self.temp = value

    class FakeStopper:
        def restore(self, model):
            model.weight = 3

    model = FakeModel()
    captured = diagnostic.capture_complete_evaluation_state(model)
    model.weight = 99
    model.temp = 9.0
    metadata = diagnostic.restore_complete_best_state(
        stopper=FakeStopper(), model=model, captured_state=captured
    )
    assert model.weight == 3
    assert model.temp == pytest.approx(0.25)
    assert metadata == {
        "we_temperature_present": True,
        "we_temperature": 0.25,
    }


def test_component_diagnostics_use_three_independent_actual_torch_graphs() -> None:
    """A freed PDE graph must not invalidate the separately forwarded IC/BC graphs."""

    torch = pytest.importorskip("torch")
    torch.manual_seed(17)

    class ToyProblem:
        def __init__(self) -> None:
            self.contract = SimpleNamespace(jam_density=1.0)
            self.activation_probe = diagnostic.OutputActivationProbe(1.0)

        def output_activation(self, raw, x):
            del x
            output = torch.sigmoid(raw)
            self.activation_probe.observe(raw, output)
            return output

        @staticmethod
        def u0_torch(x):
            return torch.full_like(x, 0.22)

    class ToyModel(torch.nn.Module):
        def __init__(self, problem) -> None:
            super().__init__()
            self.problem = problem
            self.network = torch.nn.Sequential(
                torch.nn.Linear(2, 6),
                torch.nn.Tanh(),
                torch.nn.Linear(6, 1),
            )

        def forward(self, x, t):
            raw = self.network(torch.cat((x, t), dim=1))
            return self.problem.output_activation(raw, x)

    problem = ToyProblem()
    model = ToyModel(problem)
    validation_x = torch.linspace(0.0, 1.0, 2500).view(-1, 1).requires_grad_(True)
    validation_t = torch.linspace(0.0, 0.24, 2500).view(-1, 1).requires_grad_(True)
    validation_ic_x = torch.linspace(0.0, 1.0, 100).view(-1, 1)
    validation_ic_t = torch.zeros_like(validation_ic_x)
    boundary_x = torch.zeros(960, 1)
    boundary_t = torch.linspace(0.0, 0.24, 960).view(-1, 1)

    def pde_residual(observed_model, observed_problem, x, t):
        del observed_problem
        density = observed_model(x, t)
        density_x, density_t = torch.autograd.grad(
            density,
            (x, t),
            grad_outputs=torch.ones_like(density),
            create_graph=True,
        )
        return density_t + density_x

    def boundary_loss(
        observed_model,
        observed_problem,
        bc_left,
        bc_right,
        ht_bc,
        nodes_gl,
        weights_gl,
        q,
        device,
    ):
        del observed_problem, ht_bc, nodes_gl, weights_gl, q, device
        left = observed_model(bc_left[0], bc_left[1])
        right = observed_model(bc_right[0], bc_right[1])
        return torch.mean(left**2) + torch.mean(right**2)

    bindings = SimpleNamespace(
        pde_residual=pde_residual,
        compute_bc_loss=boundary_loss,
    )
    common = {
        "bc_left": (boundary_x, boundary_t),
        "bc_right": (torch.ones_like(boundary_x), boundary_t),
        "ht_bc": 1.0,
        "nodes_gl": None,
        "weights_gl": None,
        "q": 12,
    }
    execution = diagnostic._empty_execution()
    counter = stage_a._ForwardCounter(torch, 1.0)
    hook = model.register_forward_hook(counter.hook)
    try:
        result = diagnostic._component_diagnostics(
            model=model,
            problem=problem,
            bindings=bindings,
            common=common,
            validation_x=validation_x,
            validation_t=validation_t,
            validation_ic_x=validation_ic_x,
            validation_ic_t=validation_ic_t,
            device=torch.device("cpu"),
            torch_module=torch,
            counter=counter,
            execution=execution,
            state_label="ACTUAL_TORCH_GRAPH_TEST",
        )
    finally:
        hook.remove()

    assert counter.points == 4520
    assert execution["state_diagnostic_network_point_evaluations"] == 4520
    assert execution["component_gradient_backward_calls"] == 3
    assert set(result["component_gradients"]) == {"pde", "initial", "boundary"}
    assert all(
        row["parameter_tensors_with_gradient"] > 0
        for row in result["component_gradients"].values()
    )


@pytest.mark.parametrize(
    ("hard", "bounded", "expected"),
    [
        (True, False, "HARD_ONLY_ZERO_FIELD"),
        (False, True, "DIFFERENTIABLE_ONLY_ZERO_FIELD"),
        (True, True, "BOTH_ZERO_FIELD"),
        (False, False, "NEITHER_ZERO_FIELD"),
    ],
)
def test_paired_zero_field_outcomes_are_exhaustive(
    hard: bool,
    bounded: bool,
    expected: str,
) -> None:
    assert diagnostic.paired_zero_field_outcome(hard, bounded) == expected


def test_fvm_wrapper_emits_started_and_terminal_event_without_solving_locally() -> None:
    log = io.StringIO()
    proxy = SimpleNamespace(time_steps=0)

    def fake_run_fvm(observed_proxy, save_times, cell_count, cfl):
        assert save_times == [0.0, 0.12]
        assert cell_count == 800
        assert cfl == pytest.approx(0.9)
        observed_proxy.time_steps += 107
        return "mock-result"

    wrapped = diagnostic._LoggedFVMCall(fake_run_fvm, log, "LWR-SF-A02")
    assert wrapped(proxy, [0.0, 0.12], 800, 0.9) == "mock-result"
    events = [json.loads(line) for line in log.getvalue().splitlines()]
    assert [row["event"] for row in events] == [
        "FINITE_VOLUME_CALL_STARTED",
        "FINITE_VOLUME_CALL_COMPLETED",
    ]
    assert events[1]["realized_time_steps"] == 107


def test_fvm_wrapper_logs_failure_before_propagating() -> None:
    log = io.StringIO()
    proxy = SimpleNamespace(time_steps=0)

    def fail(observed_proxy, save_times, cell_count, cfl):
        del save_times, cell_count, cfl
        observed_proxy.time_steps += 4
        raise RuntimeError("injected FVM failure")

    wrapped = diagnostic._LoggedFVMCall(fail, log, "LWR-SF-A02")
    with pytest.raises(RuntimeError, match="injected FVM failure"):
        wrapped(proxy, [0.0, 0.24], 800, 0.9)
    events = [json.loads(line) for line in log.getvalue().splitlines()]
    assert [row["event"] for row in events] == [
        "FINITE_VOLUME_CALL_STARTED",
        "FINITE_VOLUME_CALL_FAILED",
    ]
    assert events[1]["attempted_time_steps"] == 4


def test_project_revision_is_explicit_and_not_inferred_from_an_archive() -> None:
    revision = "a" * 40
    assert diagnostic.require_project_revision(revision) == revision
    for invalid in ("a" * 39, "A" * 40, "not-a-revision", None):
        with pytest.raises(diagnostic.A02D0D1DevelopmentError, match="40 lowercase"):
            diagnostic.require_project_revision(invalid)


def test_implementation_reuses_upstream_standard_and_does_not_train_we() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "class StandardPINN" not in source
    assert "class WEPINN" not in source
    assert "bindings.base.StandardPINN(" in source
    assert "bindings.base.WEPINN(" not in source
    assert "torch.save" not in source
    assert "np.save" not in source
    assert "LBFGS(" not in source
    assert "TERMINAL_OPTIMIZER_STATE" in source
    assert "FULL_BEST_VALIDATION_STATE" in source
    assert "we_temperature" in source
    assert "FINITE_VOLUME_CALL_STARTED" in source
    assert "project_revision" in source


def test_core_has_no_top_level_torch_or_generic_upstream_import() -> None:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    prohibited_roots = {"torch", "models", "runners", "losses", "problems", "utils"}
    for node in tree.body:
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] not in prohibited_roots for alias in node.names)
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            assert node.module.split(".")[0] not in prohibited_roots
