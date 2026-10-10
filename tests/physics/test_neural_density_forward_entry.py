"""Artificial entry/optimizer contracts; never a traffic training experiment."""
import importlib.util
import io
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")


def entry_module():
    path = Path(__file__).resolve().parents[2] / "scripts/run_t1_neural_density_forward.py"
    spec = importlib.util.spec_from_file_location("neural_density_forward_entry", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def config():
    return {"horizon_s": 5400, "training": {"seed": 622101, "steps": 600, "learning_rate": .001,
        "batch_per_field": 64, "log_every_steps": 25, "device": "cuda:0", "dtype": "float64",
        "spatial_cells_per_field": 4, "maximum_time_slab_s": 10, "quadrature_order": 2,
        "entropy_levels": ["0", "critical_density", "jam_density"],
        "objective_components": ["mass", "entropy", "initial", "trace_flux", "trace_density"],
        "component_weights": [1, 1, 1, 1, 1]},
        "budget": {"training_wall_seconds": 600, "maximum_peak_rss_mib": 4096,
                   "maximum_gpu_memory_mib": 3072}}


def test_fixed_configuration_and_changed_budget():
    # A changed algorithm or enlarged budget must stop before any reference reads.
    module = entry_module()
    module.validate_config(config())
    altered = config()
    altered["budget"]["training_wall_seconds"] = 601
    with pytest.raises(ValueError, match="budget"):
        module.validate_config(altered)
    altered = config()
    altered["training"]["steps"] = 601
    with pytest.raises(ValueError, match="optimization"):
        module.validate_config(altered)


def test_nonserver_entry_stops_before_configuration_or_reference_reads(monkeypatch):
    # This forbids accidentally turning the artificial local entry test into traffic training.
    module = entry_module()
    monkeypatch.setattr(module.platform, "system", lambda: "Windows")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL")
    with pytest.raises(RuntimeError, match="server allocation"):
        module.run(SimpleNamespace(config=Path("ARTIFICIAL_MISSING_CONFIG.json")))


class ArtificialProblem:
    def objective(self, model, _rng, *, batch_per_field):
        assert batch_per_field == 1
        loss = (model(torch.ones((1, 1), dtype=torch.float64)) - 2.).square().mean()
        return loss, {"mass": loss, "entropy": loss * 0, "initial": loss * 0,
                      "trace_flux": loss * 0, "trace_density": loss * 0}


def test_single_tiny_artificial_step_preserves_gradient_and_logs_no_validation():
    # A detached objective would fail backward or leave the artificial scalar unchanged.
    module = entry_module()
    model = torch.nn.Linear(1, 1, bias=False, dtype=torch.float64)
    with torch.no_grad():
        model.weight.zero_()
    log = io.StringIO()
    result = module.optimize(model, ArtificialProblem(), steps=1, learning_rate=.001,
        batch_per_field=1, seed=622101, log_every_steps=25, log=log, guard=lambda: None)
    assert result["completed_steps"] == 1 and result["error"] is None
    assert model.weight.item() > 0.
    assert result["final_metrics"]["total"] == 4.
    assert "STEP 1" in log.getvalue() and "VALIDATED" not in log.getvalue()


def test_budget_stop_retains_completed_steps_without_retry():
    # A budget exception after one artificial step must return PARTIAL-compatible progress.
    module = entry_module()
    model = torch.nn.Linear(1, 1, bias=False, dtype=torch.float64)
    checks = []
    def guard():
        checks.append(None)
        if len(checks) == 2:
            raise RuntimeError("ARTIFICIAL_BUDGET")
    result = module.optimize(model, ArtificialProblem(), steps=2, learning_rate=.001,
        batch_per_field=1, seed=622101, log_every_steps=25, log=io.StringIO(), guard=guard)
    assert result["completed_steps"] == 1
    assert result["error"]["message"] == "ARTIFICIAL_BUDGET"
    assert len(checks) == 2
