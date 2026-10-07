"""Finite artificial records only; all physical evolution is stubbed."""
from copy import deepcopy
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import analyze_t1_supply_train_tune as reader
from cascade_pinn.physics.supply_probability import draw_supply


def designs():
    population = json.loads((ROOT / "configs/physics/t1_independent_supply_probability_development_design.json").read_text())
    base = json.loads((ROOT / population["base_design_path"]).read_text())
    config = json.loads((ROOT / "configs/physics/t1_supply_train_tune_development_design.json").read_text())
    return config, population, base


def test_independent_role_seeds_match_pure_arithmetic_sampler():
    config, population, base = designs()
    specs = reader.specifications(config, population, base["horizon_seconds"])
    assert len(specs) == 12 and [s["role"] for s in specs] == ["train"] * 8 + ["tune"] * 4
    for allocation in reader.ALLOCATIONS:
        rng = np.random.default_rng(allocation["event_seed"])
        for spec in (s for s in specs if s["role"] == allocation["role"]):
            assert spec["parameters"] == draw_supply(rng, population["population"]["onset_s"])
            assert [stage["capacity_fraction"] for stage in spec["capacity_stages"]] == [
                "1", spec["parameters"]["a0"], spec["parameters"]["a1"], "1"]
    assert len({tuple(spec["parameters"].items()) for spec in specs}) == 12


@pytest.fixture
def artificial(monkeypatch):
    config, population, base = designs()
    events = [{**spec, "new_exact_solution": True, "analytic_event_count": 1, "elapsed_seconds": 0.}
              for spec in reader.specifications(config, population, base["horizon_seconds"])]
    # These stubs test record/role wiring, never claim physical validation.
    monkeypatch.setattr(reader, "verify_reference_arm", lambda *args: {
        "curves": "HAND_SET_NO_TRAFFIC", "summary": {"all_exact_interval_checks_passed": True}})
    monkeypatch.setattr(reader.finite, "predict", lambda curve, row, base: 0. if row["kind"] == "COUNT_INCREMENT" else .04)
    monkeypatch.setattr(reader.finite, "targets", lambda *args: {"state": [.1, .2, .3], "severity": [.4], "recovery": [.3, .2, .1]})
    streams, means, panels = {}, {}, []
    template = reader.probability.schedule(population)
    for allocation in reader.ALLOCATIONS:
        rng = np.random.default_rng(allocation["observation_seed"])
        for event in (e for e in events if e["role"] == allocation["role"]):
            stream, predicted = [], []
            for row in template:
                mean = 0. if row["kind"] == "COUNT_INCREMENT" else .04
                value = int(rng.poisson(mean)) if row["kind"] == "COUNT_INCREMENT" else reader.probability.sample_density(rng, mean, .005, .15)
                stream.append({**row, "value": value})
                predicted.append(mean)
            event_id = event["candidate_id"]
            streams[event_id], means[event_id] = stream, predicted
            for issue in population["issue_times_s"]:
                for design in population["observations"]["designs"]:
                    panels.append({"event_id": event_id, "role": event["role"], "issue_time_s": issue, "design_id": design,
                        "observation_panel": reader.probability.panel(stream, population, issue, design, base),
                        "evaluation_truth": {"state": [.1, .2, .3], "severity": [.4], "recovery": [.3, .2, .1]}})
    full = {"events": events, "all_requested_candidates_completed": True, "new_exact_solution_count": 12,
            "new_ctm_solution_count": 0, "error": None, "observation_streams": streams,
            "evaluation_observation_means": means, "panels": panels}
    partitions = {"inference": {"panels": [{k: deepcopy(v) for k, v in row.items() if k != "evaluation_truth"} for row in panels]}}
    for role in ("train", "tune"):
        partitions[role] = {"targets": [{k: deepcopy(row[k]) for k in ("event_id", "role", "issue_time_s", "design_id", "evaluation_truth")}
                                        for row in panels if row["role"] == role]}
    return full, config, population, base, partitions


def test_hand_records_verify_12_events_and_72_role_separated_panels(artificial):
    result = reader.analyse(*artificial)
    assert result["event_count"] == result["train_event_count"] + result["tune_event_count"] == 12
    assert result["inference_panel_count"] == 72
    assert result["train_target_panel_count"] == 48 and result["tune_target_panel_count"] == 24
    assert result["calibration_events_generated"] == result["locked_test_events_generated"] == 0


@pytest.mark.parametrize("mutation,match", [
    (lambda f, c, p: p["inference"]["panels"][0].update(evaluation_truth={}), "truth-free"),
    (lambda f, c, p: p["inference"]["panels"][0]["observation_panel"]["report"].update(severity="KNOWN"), "truth-free"),
    (lambda f, c, p: p["train"]["targets"].append(p["tune"]["targets"][0]), "train labels"),
    (lambda f, c, p: f["events"][8].update(role="train"), "independent event draws role"),
    (lambda f, c, p: f["observation_streams"]["TRAIN_00"][0].update(value=99), "role-seeded"),
    (lambda f, c, p: c["future_roles"]["calibration"].update(generated_count=1), "no calibration"),
    (lambda f, c, p: f.update(new_ctm_solution_count=1), "twelve completed"),
])
def test_reachable_role_truth_or_replay_errors_are_rejected(artificial, mutation, match):
    full, config, population, base, partitions = artificial
    mutation(full, config, partitions)
    with pytest.raises(ValueError, match=match):
        reader.analyse(full, config, population, base, partitions)


def test_server_entry_rejects_local_real_evidence(monkeypatch):
    monkeypatch.setattr(reader.platform, "system", lambda: "Windows")
    with pytest.raises(RuntimeError, match="admitted server allocation"):
        reader.run(type("Args", (), {"allocation_id": "ARTIFICIAL"})())
