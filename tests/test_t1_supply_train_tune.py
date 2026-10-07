"""Artificial draw and data-separation contracts; never evolve traffic."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_t1_supply_train_tune as builder


def configs():
    cfg = json.loads((ROOT / "configs/physics/t1_supply_train_tune_development_design.json").read_text())
    return cfg, json.loads((ROOT / cfg["population_design_path"]).read_text())


def test_new_roles_and_unmade_future_partitions():
    cfg, population = configs()
    specs = builder.sample_specs(cfg, population, 5400)
    assert len(specs) == 12
    assert [r["candidate_id"] for r in specs] == [f"TRAIN_{i:02d}" for i in range(8)] + [f"TUNE_{i:02d}" for i in range(4)]
    assert len({tuple(r["parameters"].items()) for r in specs}) == 12
    assert all(cfg["future_roles"][r]["generated_count"] == 0 and cfg["future_roles"][r]["seed"] is None
               for r in ("calibration", "locked_test"))
    assert cfg["budget"]["maximum_new_continuous_solutions"] == 12
    assert cfg["budget"]["maximum_new_ctm_solutions"] == 0


def test_inference_does_not_contain_labels_and_roles_stay_separate():
    toy = [{"event_id": r, "role": r, "issue_time_s": "10", "design_id": "toy", "observation_panel": {"observations": []},
            "evaluation_truth": {"severity": [value]}} for r, value in (("train", .1), ("tune", .9))]
    inputs, train, tune = builder.split_records(toy)
    assert all("evaluation_truth" not in row for row in inputs["panels"])
    assert train["targets"][0]["evaluation_truth"] == {"severity": [.1]}
    assert tune["targets"][0]["evaluation_truth"] == {"severity": [.9]}
    assert train["targets"][0]["event_id"] != tune["targets"][0]["event_id"]


def test_population_observation_and_target_contract_not_redefined():
    cfg, population = configs()
    assert population["issue_times_s"] == ["1270", "1470", "2170"]
    assert population["targets"]["semantic_component_weights"] == ["1/3"] * 3
    assert len(population["observations"]["designs"]) == 2
    assert cfg["same_information"]["truth_or_future_supply_in_inference"] is False
    assert cfg["same_information"]["formal_split_contract_replaced"] is False


def test_next_smc_budget_counts_every_possible_panel_callback():
    cfg = json.loads((ROOT / "configs/physics/t1_tempered_supply_smc_development_design.json").read_text())
    cap = sum(cfg["particle_counts"]) * (1 + cfg["method"]["maximum_tempering_bridges"]) \
        * len(cfg["issue_times_s"]) * len(cfg["observation_designs"])
    assert cap == cfg["budget"]["maximum_likelihood_callback_evaluations"] == 9792
    assert cfg["event_id"] == "TUNE_00" and cfg["execution_status"] == "NOT_RUN"
    assert cfg["method"]["each_panel_starts_from_prior"] is True
    assert cfg["method"]["early_restoration_factorization_used_at_later_issue"] is False
    assert cfg["likelihood_has_no_evaluation_targets"] is True
    assert cfg["stopping"]["automatic_retry_or_budget_extension"] is False
