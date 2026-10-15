"""In-memory completion receipts and point masses; no traffic or server access."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import summarize_t1_lattice_supply_smc as aggregate

COMMIT = "a" * 40
BATCH = Path("ARTIFICIAL_LATTICE_BATCH")


@pytest.fixture
def config():
    return json.loads((ROOT / "configs/physics/t1_lattice_supply_smc_development_design.json").read_text())


def records_for(index, config):
    issue = config["issue_times_s"][index // 4]
    design = config["observation_designs"][(index // 2) % 2]
    n = (32, 64)[index % 2]
    directory = BATCH / f"P{index:03d}"
    allocation = f"artificial-allocation-{index}"
    source = {"commit": COMMIT, "dirty": False}
    runtime = {"cpu_affinity": [index], "python_version": "ARTIFICIAL"}
    common = {"source_commit": COMMIT, "panel_index": index, "allocation_id": allocation,
              "issue_time_s": issue, "design_id": design, "n_particles": n,
              "all_requested_checks_passed": True, "error": None, "evaluation_labels_opened": False}
    branch = {"status": "COMPLETE", "beta": 1., "log_evidence": 0., "evaluation_count": n,
              "ess": float(n), "unique_ancestors": n, "positive_weight_unique_ancestors": n,
              "positive_weight_unique_supply_parameters": n, "moves_attempted": n, "moves_accepted": n,
              "out_of_bounds_rejections": 0,
              "domain_mass": {"numerator": 1, "denominator": 1, "value": 1., "log_value": 0.},
              "bridge_diagnostics": []}
    target = {"state": [.2, .3, .4], "severity": [.5], "recovery": [.6, .7, .8]}
    row = {"panel_id": directory.name, "issue_time_s": issue, "design_id": design, "n_particles": n,
           "posterior": {"status": "COMPLETE", "branch_mass": {"ZERO": .25, "POSITIVE": .75},
                         "weights": [.25, .75], "targets": [deepcopy(target), deepcopy(target)]}}
    return {
        directory / "host-completion.json": {**common, "source": source, "runtime": runtime,
            "runtime_and_source_unchanged": True, "child_runtime_and_allocation_match": [True, True],
            "child_inputs_unchanged": [True, True], "actual_child_exit_code": 0,
            "actual_independent_exit_code": 0, "process_record_failure": None, "status": "COMPLETED"},
        directory / "preflight.json": {**common, "source": source, "runtime": runtime,
            "runtime_mismatch": {}, "admitted": True},
        BATCH / f"P{index:03d}-parent-exit.json": {**common, "exit_code": 0},
        directory / "smc-results/smc-summary.json": {**common,
            "environment": {"measurement_allocation_id": allocation},
            "likelihood_callback_count": n, "new_prefix_solution_count": n,
            "new_full_horizon_solution_count": 2 * n, "new_exact_solution_count": 3 * n,
            "new_ctm_solution_count": 0, "elapsed_seconds": 1., "peak_rss_mib": 20.},
        directory / "independent-analysis/independent-summary.json": {**common,
            "environment": {"analysis_allocation_id": allocation}, "elapsed_seconds": 1., "peak_rss_mib": 20.,
            "bridge_diagnostic_columns": [], "panels": [{"branches": {b: deepcopy(branch) for b in ("ZERO", "POSITIVE")}}]},
        directory / "0-process.json": {"exit_code": 0},
        directory / "1-process.json": {"exit_code": 0},
        directory / "independent-analysis/verified-panel.json": {**common, "panel": row},
    }


def install_reads(monkeypatch, records):
    def read(path, *args, **kwargs):
        if path not in records:
            raise FileNotFoundError(str(path))
        return json.dumps(records[path])
    monkeypatch.setattr(Path, "read_text", read)


def complete_records(config):
    return {path: record for index in range(12) for path, record in records_for(index, config).items()}


def test_no_shards_retains_six_unevaluable_pairs_without_invented_targets(config, monkeypatch):
    install_reads(monkeypatch, {})
    result = aggregate.collect(BATCH, config, COMMIT)
    assert len(result["slots"]) == 12 and all(s["status"] == "NOT_EVALUABLE" for s in result["slots"])
    assert len(result["marginal_comparisons"]) == 6
    assert all(r["status"] == "NOT_EVALUABLE" and r["targets"] == [] for r in result["marginal_comparisons"])
    assert result["compared_marginal_count"] == 0 and result["numerical_agreement"] is None
    assert result["all_panels_independently_read"] is False


def test_twelve_complete_artificial_distributions_produce_exactly_42_comparisons(config, monkeypatch):
    install_reads(monkeypatch, complete_records(config))
    result = aggregate.collect(BATCH, config, COMMIT)
    assert result["all_panels_independently_read"] is True and result["numerical_agreement"] is True
    assert result["compared_marginal_count"] == result["matching_marginal_count"] == 42
    assert len(result["slots"]) == 12 and len(result["marginal_comparisons"]) == 6
    assert all(r["status"] == "EVALUABLE" and len(r["targets"]) == 7 for r in result["marginal_comparisons"])
    assert result["new_traffic_solutions"] == 0 and result["evaluation_labels_opened"] is False


def test_missing_one_shard_is_not_dropped_from_the_declared_pairs(config, monkeypatch):
    records = {path: record for index in range(11) for path, record in records_for(index, config).items()}
    install_reads(monkeypatch, records)
    result = aggregate.collect(BATCH, config, COMMIT)
    assert result["compared_marginal_count"] == 35 and result["numerical_agreement"] is None
    assert result["slots"][11]["status"] == "NOT_EVALUABLE"
    assert result["marginal_comparisons"][-1]["status"] == "NOT_EVALUABLE"
    assert len(result["marginal_comparisons"]) == 6 and result["all_panels_independently_read"] is False


@pytest.mark.parametrize("case", ["parent_exit", "constructor_exit", "independent_exit", "host_source",
    "constructor_source", "independent_source", "parent_source", "preflight_allocation", "verified_allocation",
    "constructor_allocation", "independent_allocation", "constructor_time", "independent_time", "memory",
    "callback_budget", "forecast_budget", "missing_branch_diagnostic"])
def test_failed_identity_allocation_exit_or_budget_cannot_enter_paired_comparison(case, config, monkeypatch):
    records = complete_records(config)
    directory = BATCH / "P000"
    host = records[directory / "host-completion.json"]
    constructor = records[directory / "smc-results/smc-summary.json"]
    independent = records[directory / "independent-analysis/independent-summary.json"]
    parent = records[BATCH / "P000-parent-exit.json"]
    if case == "parent_exit":
        parent["exit_code"] = 3
    elif case in ("constructor_exit", "independent_exit"):
        records[directory / ("0-process.json" if case == "constructor_exit" else "1-process.json")]["exit_code"] = 2
    elif case == "host_source":
        host["source"] = {"commit": "b" * 40, "dirty": False}
    elif case in ("constructor_source", "independent_source", "parent_source"):
        {"constructor_source": constructor, "independent_source": independent, "parent_source": parent}[case]["source_commit"] = "b" * 40
    elif case == "preflight_allocation":
        records[directory / "preflight.json"]["allocation_id"] = "OTHER"
    elif case == "verified_allocation":
        records[directory / "independent-analysis/verified-panel.json"]["allocation_id"] = "OTHER"
    elif case == "constructor_allocation":
        constructor["environment"]["measurement_allocation_id"] = "OTHER"
    elif case == "independent_allocation":
        independent["allocation_id"] = "OTHER"
    elif case == "constructor_time":
        constructor["elapsed_seconds"] = 901.
    elif case == "independent_time":
        independent["elapsed_seconds"] = 901.
    elif case == "memory":
        independent["peak_rss_mib"] = 513.
    elif case == "callback_budget":
        constructor["likelihood_callback_count"] = 114 * 32 + 1
    elif case == "forecast_budget":
        constructor["new_full_horizon_solution_count"] = 65
    else:
        independent["panels"][0]["branches"]["ZERO"].pop("moves_accepted")
    install_reads(monkeypatch, records)
    result = aggregate.collect(BATCH, config, COMMIT)
    assert result["slots"][0]["status"] == "NOT_EVALUABLE" and result["slots"][0]["error"]
    assert result["all_panels_independently_read"] is False and result["numerical_agreement"] is None
    assert result["compared_marginal_count"] == 35
    assert result["marginal_comparisons"][0]["status"] == "NOT_EVALUABLE"
