from __future__ import annotations

import argparse
import ast
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

import cascade_pinn.pinn_lwr_wepinn_source_parity_preflight_v01 as preflight
from cascade_pinn.pinn_lwr_wepinn_source_adapter_v01 import (
    load_source_adapter_contract,
    stage_a_budget,
)


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs" / "physics" / "pinn_lwr_wepinn_source_adapter_v0.1.json"
RUNNER = ROOT / "scripts" / "run_pinn_lwr_wepinn_source_parity_preflight_v01.py"
SOURCE = ROOT / "src" / "cascade_pinn" / "pinn_lwr_wepinn_source_parity_preflight_v01.py"


def _load_runner_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("source_parity_runner_for_test", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_runner_rejects_before_project_or_training_import(monkeypatch: pytest.MonkeyPatch) -> None:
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
        "from cascade_pinn.pinn_lwr_wepinn_source_parity_preflight_v01 import"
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


def test_core_import_has_no_eager_torch_numpy_or_upstream_training_import() -> None:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    prohibited_roots = {"torch", "numpy", "models", "runners", "losses", "utils"}
    for node in tree.body:
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] not in prohibited_roots for alias in node.names)
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            assert node.module.split(".")[0] not in prohibited_roots


def test_upstream_bindings_are_named_at_the_pinned_module_boundaries() -> None:
    assert preflight.EXPECTED_UPSTREAM_MODULES == {
        "models.scalar.we_pinn": "models/scalar/we_pinn.py",
        "models.scalar.standard_pinn": "models/scalar/standard_pinn.py",
        "models.scalar.activations": "models/scalar/activations.py",
        "runners.scalar.grids": "runners/scalar/grids.py",
        "losses.scalar.we": "losses/scalar/we.py",
        "losses.scalar.pinn": "losses/scalar/pinn.py",
        "losses.scalar.boundary": "losses/scalar/boundary.py",
        "losses.common.cell": "losses/common/cell.py",
        "losses.common.scaling": "losses/common/scaling.py",
        "utils.quadrature": "utils/quadrature.py",
    }
    source = SOURCE.read_text(encoding="utf-8")
    for symbol in (
        "WEPINN",
        "StandardPINN",
        "prepare_random_grid",
        "prepare_bc_points",
        "compute_we_losses",
        "compute_pinn_losses",
        "RunningNormalizer",
        "DualAugmentedLagrangianState",
        "gauss_legendre",
    ):
        assert f'"{symbol}"' in source
    assert "class WEPINN" not in source
    assert "class StandardPINN" not in source
    assert "def compute_we_losses" not in source
    assert "def compute_pinn_losses" not in source


def test_checkout_inspection_calls_fixed_head_contract_and_requires_tracked_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contract = load_source_adapter_contract(CONFIG)
    calls: list[str] = []

    def fake_git(root: Path, *arguments: str) -> str:
        assert root == tmp_path.resolve()
        if arguments == ("rev-parse", "--is-inside-work-tree"):
            return "true\n"
        if arguments == ("rev-parse", "--show-toplevel"):
            return str(tmp_path.resolve()) + "\n"
        if arguments == ("rev-parse", "HEAD"):
            return contract.document["upstream"]["commit"] + "\n"
        if arguments == ("status", "--porcelain", "--untracked-files=no"):
            return ""
        raise AssertionError(arguments)

    monkeypatch.setattr(preflight, "_git_output", fake_git)
    monkeypatch.setattr(
        preflight,
        "require_upstream_checkout_head",
        lambda observed_contract, head: calls.append(
            f"{observed_contract.document['upstream']['commit']}:{head}"
        ),
    )
    observed = preflight.inspect_upstream_checkout(tmp_path, contract)
    assert observed.tracked_worktree_clean is True
    assert observed.head == contract.document["upstream"]["commit"]
    assert calls == [f"{observed.head}:{observed.head}"]


def test_checkout_inspection_rejects_tracked_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    contract = load_source_adapter_contract(CONFIG)

    def fake_git(root: Path, *arguments: str) -> str:
        del root
        if arguments == ("rev-parse", "--is-inside-work-tree"):
            return "true\n"
        if arguments == ("rev-parse", "--show-toplevel"):
            return str(tmp_path.resolve()) + "\n"
        if arguments == ("rev-parse", "HEAD"):
            return contract.document["upstream"]["commit"] + "\n"
        if arguments == ("status", "--porcelain", "--untracked-files=no"):
            return " M losses/scalar/we.py\n"
        raise AssertionError(arguments)

    monkeypatch.setattr(preflight, "_git_output", fake_git)
    with pytest.raises(preflight.SourceParityPreflightError, match="tracked worktree"):
        preflight.inspect_upstream_checkout(tmp_path, contract)


def test_module_origin_must_equal_the_fixed_checkout_file(tmp_path: Path) -> None:
    expected = tmp_path / "models" / "scalar" / "we_pinn.py"
    expected.parent.mkdir(parents=True)
    expected.write_text("# fixture\n", encoding="utf-8")
    module = ModuleType("models.scalar.we_pinn")
    module.__file__ = str(expected)
    assert (
        preflight._module_origin(module, tmp_path, "models/scalar/we_pinn.py")
        == "models/scalar/we_pinn.py"
    )
    module.__file__ = str(tmp_path / "other.py")
    with pytest.raises(preflight.SourceParityPreflightError, match="came from"):
        preflight._module_origin(module, tmp_path, "models/scalar/we_pinn.py")


def test_triangular_lwr_flux_godunov_and_wave_speed_are_exact() -> None:
    critical = 1.0 / 3.0
    assert preflight.triangular_flux_scalar(0.0) == pytest.approx(0.0)
    assert preflight.triangular_flux_scalar(critical) == pytest.approx(critical)
    assert preflight.triangular_flux_scalar(1.0) == pytest.approx(0.0)
    assert preflight.exact_godunov_flux_scalar(0.10, 0.20) == pytest.approx(0.10)
    assert preflight.exact_godunov_flux_scalar(0.80, 0.60) == pytest.approx(0.20)
    assert preflight.exact_godunov_flux_scalar(0.20, 0.80) == pytest.approx(0.10)
    assert preflight.exact_godunov_flux_scalar(0.80, 0.10) == pytest.approx(critical)
    assert preflight.maximum_lwr_wave_speed() == pytest.approx(1.0)


def test_problem_metadata_fixes_hard_ic_compatible_outflow_neumann_contract() -> None:
    contract = load_source_adapter_contract(CONFIG)
    problem = preflight.HomogeneousTriangularLWRProblem(
        contract,
        contract.scenarios[0],
        torch_module=object(),
        numpy_module=object(),
    )
    assert problem.data.equation == "LWR_TRIANGULAR"
    assert problem.data.bc_type == "neumann"
    assert problem.data.fvm_bc == "outflow"
    assert problem.data.bc_left_val == 0.0
    assert problem.data.bc_right_val == 0.0
    assert problem.data.n_k == 50
    assert (problem.data.k_lo, problem.data.k_hi) == (0.0, 1.0)


def test_preflight_budget_is_two_steps_with_exact_network_point_limits() -> None:
    contract = load_source_adapter_contract(CONFIG)
    budget = stage_a_budget(contract)
    assert budget["preflight_optimizer_steps"] == preflight.TOTAL_OPTIMIZER_STEP_LIMIT == 2
    assert budget["weak_preflight_network_point_evaluations"] == preflight.WE_POINT_LIMIT == 121_920
    assert budget["strong_preflight_network_point_evaluations"] == preflight.STANDARD_POINT_LIMIT == 4_520


def test_runner_and_summary_contract_forbid_training_outputs_and_claim_escalation() -> None:
    document = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert document["execution"]["allowed_output_files"] == [
        "run-summary.json",
        "run.log",
    ]
    assert document["execution"]["save_checkpoints"] is False
    assert document["execution"]["save_field_trajectories"] is False
    source = SOURCE.read_text(encoding="utf-8")
    assert '"validation_calls": 0' in source
    assert '"finite_volume_time_steps": 0' in source
    assert '"lbfgs_steps": 0' in source
    assert '"six_scenario_development_authorized_by_this_result": False' in source
    assert '"publication_claim_authorized": False' in source
    assert "torch.save" not in source
