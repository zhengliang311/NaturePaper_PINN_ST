"""Artificial interface arrays and stubbed forward records, not traffic evidence."""
from copy import deepcopy
from fractions import Fraction as Q
from io import StringIO
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("h_data_adapter", ROOT / "scripts/run_t1_h_data.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


def artificial_inputs():
    from cascade_pinn.observations.finite_supply_measurement import _phase_history
    config = json.loads((ROOT / "configs/physics/t1_h_data_development_design.json").read_text())
    population = json.loads((ROOT / config["population_design_path"]).read_text())
    base = json.loads((ROOT / population["base_design_path"]).read_text())
    schema = M.build_feature_schema(population, base)
    inputs, labels = [], []
    for role, prefix, count in (("train", "TRAIN", 8), ("tune", "TUNE", 4)):
        for index in range(count):
            for issue in config["information"]["issue_times_s"]:
                for design in config["information"]["observation_designs"]:
                    row = {"event_id": f"{prefix}_{index:02d}", "role": role,
                           "issue_time_s": issue, "design_id": design}
                    panel = {"issue_time_s": float(issue), "design_id": design,
                        "report": deepcopy(schema["report"]), "known_fixed_timing_plan": deepcopy(schema["known_fixed_timing_plan"]),
                        "phase_history": _phase_history(base, 900., float(issue) - 5.),
                        "observations": [{**{k: v for k, v in slot.items() if k != "value_scale"},
                            "value": 0., "revised_at_s": None} for slot in schema["observation_slots"]
                            if slot["available_at_s"] <= float(issue)
                            and (design != "BOUNDARY_COUNTS" or slot["kind"] == "COUNT_INCREMENT")]}
                    inputs.append({**row, "observation_panel": panel})
                    if role == "train":
                        labels.append({**row, "evaluation_truth": M.vector_targets([index / 10] * 7)})
    supply = {"labels": [{"event_id": f"TRAIN_{i:02d}", "role": "train", "initial_zero_atom": i == 0,
                           "unit_supply": [None if i == 0 else .5, .2, .3, .4]} for i in range(8)]}
    return config, {"panels": inputs}, {"targets": labels}, supply, schema


def test_training_models_only_read_train_inputs_and_shared_labels():
    config, raw, labels, supply, schema = artificial_inputs()
    inputs = M.ordered_inputs(raw, config)
    class NotReadable:
        def __iter__(self):
            pytest.fail("tuning inputs reached model fitting")
    inputs["tune"] = NotReadable()
    record = M.fit_models(inputs, labels, supply, schema)
    assert len(record["train_keys"]) == len(record["train_features"]) == 48
    assert record["train_auxiliary"][0][1] is None
    assert record["h_model"]["heads"][0]["y_mean"] == [0.]
    assert record["data_model"]["training_event_count"] == 8
    assert record["data_model"]["auxiliary_heads"][1]["training_rows"] == 42
    json.dumps(M.json_values(record), allow_nan=False)


@pytest.mark.parametrize("change", ["role", "truth", "duplicate", "missing"])
def test_actual_panel_partition_failures_stop_adapter(change):
    config, raw, _, _, _ = artificial_inputs()
    if change == "role":
        raw["panels"][0]["role"] = "tune"
    elif change == "truth":
        raw["panels"][0]["evaluation_truth"] = {"severity": [.9]}
    elif change == "duplicate":
        raw["panels"].append(deepcopy(raw["panels"][0]))
    else:
        raw["panels"].pop()
    with pytest.raises(ValueError):
        M.ordered_inputs(raw, config)


def test_training_label_partition_and_prospective_budget_are_not_relaxed():
    config, raw, labels, supply, schema = artificial_inputs()
    labels["targets"][0]["role"] = "tune"
    with pytest.raises(ValueError, match="role"):
        M.fit_models(M.ordered_inputs(raw, config), labels, supply, schema)
    M.check_design(config)
    config["budget"]["maximum_construction_wall_seconds"] += 1
    with pytest.raises(ValueError, match="prospective"):
        M.check_design(config)


def test_equal_event_folding_preserves_missing_h_panel():
    score = {"status": "EVALUABLE", "three_component_crps": .2,
             "component_scores": {c: {"mean_crps": .2} for c in M.COMPONENTS}}
    panels = [{"event_id": f"TUNE_{i:02d}", "score": {"h": score, "data": score}}
              for i in range(4) for _ in range(6)]
    folded = M.fold_scores(panels)
    assert folded["h"]["mean_three_component_crps"] == pytest.approx(.2)
    panels[0]["score"] = {"h": None, "data": score}
    folded = M.fold_scores(panels)
    assert folded["h"]["status"] == "NOT_EVALUABLE" and folded["h"]["mean_three_component_crps"] is None
    assert folded["h"]["events"][0]["status"] == "NOT_EVALUABLE"
    assert folded["data"]["status"] == "EVALUABLE"


def test_forward_cache_streams_artificial_physics_and_reuses_only_exact_tuple(monkeypatch):
    calls = []
    monkeypatch.setattr(M, "solve_serial_reference", lambda *a: calls.append(a) or object())
    monkeypatch.setattr(M, "serial_boundary_record", lambda _: {"status": "SERIAL_BOUNDARIES_CLOSED", "error": None,
        "boundaries": ["ARTIFICIAL_NOT_TRAFFIC_EVOLUTION"]})
    monkeypatch.setattr(M, "SerialDesign", lambda *a: None)
    monkeypatch.setattr(M, "candidate_prediction", lambda record, row, base: 2. if "value" not in row else pytest.fail("value entered physical decoder"))
    monkeypatch.setattr(M, "candidate_targets", lambda *a: M.vector_targets([.2] * 7))
    reference = SimpleNamespace(horizon=Q(5400), node_caps=[None] * 5,
                                links=[SimpleNamespace(capacity=Q(1))], signal_nodes=())
    handle = StringIO()
    cache = M.ForwardCache(reference, {}, {"issue_times_s": ["1270"]},
        {("1270", "COUNTS"): {"observations": [{"value": 1., "kind": "COUNT_INCREMENT"}]}}, handle, lambda: None, lambda: 0)
    p = {"onset_s": "1200", "a0": "0", "a1": "1/2", "t1_s": "1600", "t2_s": "2300", "initial_zero_atom": True}
    first = cache.evaluate(p)
    second = cache.evaluate(dict(p))
    assert first is second and len(calls) == cache.count == cache.written == 1
    assert "record" not in first and "boundaries" not in first
    assert json.loads(handle.getvalue())["record"]["new_exact_solution"] is True
