"""Artificial dispatch and optimizer checks; no physical optimization locally."""
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")
ROOT = Path(__file__).resolve().parents[2]


def load_entry(path, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("path,name", [
    ("scripts/run_t1_neural_moving_front.py", "front_training_fixture"),
    ("scripts/analyze_t1_neural_moving_front.py", "front_readout_fixture"),
])
def test_local_physical_entry_stops_before_inputs_or_cuda(monkeypatch, path, name):
    entry = load_entry(path, name)
    monkeypatch.setattr(entry.platform, "system", lambda: "Windows")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL")
    with pytest.raises(RuntimeError, match="server allocation"):
        entry.run(SimpleNamespace(config=Path("ABSENT_ARTIFICIAL_INPUT")))


def test_parent_profile_and_bounded_local_scope_agree():
    parent = load_entry("scripts/remote/run_t1_neural_moving_front.py", "front_parent_fixture")
    config = json.loads(parent.DESIGN.read_text(encoding="utf-8"))
    profile = json.loads(parent.PROFILE.read_text(encoding="utf-8"))
    assert ROOT / config["runtime_profile_path"] == parent.PROFILE
    assert ROOT / profile["design_path"] == parent.DESIGN
    assert config["horizon_s"] == 12 and config["half_length_m"] == 250
    assert config["architecture"]["analytical_density_decoder"] is False
    assert config["stopping"]["read_train_tune_dataset"] is False
    assert config["budget"]["neural_training_attempts"] == 1
    assert config["budget"]["training_wall_seconds"] == 600
    assert config["budget"]["independent_wall_seconds"] == 180
    assert profile["expected_runtime"]["cpu_affinity"] == [22]


class ArtificialTwoParameterModel(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.fields = torch.nn.Linear(1, 1, bias=False, dtype=torch.float64)
        self.raw_left_speed = torch.nn.Parameter(torch.zeros((), dtype=torch.float64))
        with torch.no_grad():
            self.fields.weight.zero_()


class ArtificialQuadratic:
    def objective(self, model, rng, *, batch_per_field):
        value = (model.fields.weight - 1.).square().mean() + (model.raw_left_speed - 1.).square()
        return value, {"artificial_quadratic": value}


def test_distinct_front_and_field_scales_and_budget_partial():
    entry = load_entry("scripts/run_t1_neural_moving_front.py", "front_optimizer_fixture")
    model, calls = ArtificialTwoParameterModel(), []
    def check():
        calls.append(None)
        if len(calls) == 2:
            raise RuntimeError("ARTIFICIAL_BUDGET_STOP")
    train = {"seed": 1, "steps": 2, "learning_rate": .001, "front_learning_rate": .01,
             "batch_per_field": 1, "log_every_steps": 1}
    state = entry.optimize(model, ArtificialQuadratic(), train, io.StringIO(), check)
    assert state["completed_steps"] == 1
    assert state["error"]["message"] == "ARTIFICIAL_BUDGET_STOP"
    assert len(calls) == 2
    assert model.fields.weight.item() == pytest.approx(.001)
    assert model.raw_left_speed.item() == pytest.approx(.01)
