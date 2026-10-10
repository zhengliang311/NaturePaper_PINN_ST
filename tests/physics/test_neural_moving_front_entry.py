"""Artificial dispatch and optimizer checks; no physical optimization locally."""
import importlib.util
import io
import json
from pathlib import Path
import sys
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


@pytest.mark.parametrize("path,name", [
    ("scripts/run_t1_neural_moving_front.py", "front_training_import_order_fixture"),
    ("scripts/analyze_t1_neural_moving_front.py", "front_readout_import_order_fixture"),
])
def test_actual_runtime_import_order_reaches_inputs_without_script_name_collision(monkeypatch, path, name):
    """Reproduce the helper's remote-first sys.path mutation, without any CUDA or physics."""
    entry = load_entry(path, name)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.delitem(sys.modules, "remote.run_t1_neural_density_forward", raising=False)
    monkeypatch.delitem(sys.modules, "run_t1_neural_moving_front", raising=False)
    # The Linux-only resource import is irrelevant to this import-order fixture;
    # stop at its first input read before runtime observation or allocation work.
    monkeypatch.setitem(sys.modules, "resource", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "remote.run_t1_signal_reference_attempt",
                        SimpleNamespace(source=lambda: None))
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL_IMPORT_ORDER")

    class StopBeforeInputs:
        def read_text(self, *, encoding):
            raise RuntimeError("ARTIFICIAL_CONFIG_READ_STOP")

    with pytest.raises(RuntimeError, match="ARTIFICIAL_CONFIG_READ_STOP"):
        entry.run(SimpleNamespace(config=StopBeforeInputs()))
    helper = sys.modules["remote.run_t1_neural_density_forward"]
    assert Path(helper.__file__).parent == ROOT / "scripts" / "remote"
    assert "run_t1_neural_moving_front" not in sys.modules


def test_model_configuration_factory_belongs_to_source_module():
    from cascade_pinn.physics.neural_moving_front import NeuralMovingFront, build_model
    config = json.loads((ROOT / "configs/physics/t1_neural_moving_front_development_design.json")
                        .read_text(encoding="utf-8"))
    with torch.random.fork_rng(devices=[]):
        model = build_model(config)
    assert isinstance(model, NeuralMovingFront)
    assert build_model.__module__ == "cascade_pinn.physics.neural_moving_front"
    assert model.horizon_s == 12.
    assert model.left_density == model.right_density == 27 / 2080
    assert model.point_capacity == 75 / 832
    assert model.fields["left"][0].weight.shape == (16, 2)
    assert model.fields["right"][4].weight.shape == (1, 16)
