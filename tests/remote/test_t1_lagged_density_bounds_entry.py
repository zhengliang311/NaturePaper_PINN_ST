"""Finite artificial records and parent receipts; no traffic input or solver."""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "scripts/remote/run_t1_lagged_density_bounds.py"
sys.path.insert(0, str(ROOT / "scripts"))
from read_t1_lagged_density_bounds import DESIGN_ID, intersect_intervals, read_config, select_inputs


def input_fixture():
    config = {"event_id": "TUNE_00", "role": "tune", "design_id": DESIGN_ID,
              "issue_times_s": ["1270", "1470", "2170"], "count_source_commit": "completed"}
    wrappers, old = [], []
    for issue in config["issue_times_s"]:
        count = {"kind": "COUNT_INCREMENT", "observed_at_s": 15, "available_at_s": 20, "value": 1}
        panel = {"issue_time_s": issue, "design_id": DESIGN_ID, "observations": [deepcopy(count)]}
        wrappers.append({"event_id": "TUNE_00", "role": "tune", "design_id": DESIGN_ID,
                         "issue_time_s": issue, "observation_panel": panel})
        old.append({"event_id": "TUNE_00", "design_id": "BOUNDARY_COUNTS", "issue_time_s": issue,
                    "observation_panel": {"observations": [deepcopy(count)]}, "methods": [{
                    "method_id": "CAUSAL_COUNTS", "solution": {"status": "FEASIBLE",
                    "inventory_intervals_veh": [["0", "75/2"], ["1", "20"], ["0", "35"]]}}]})
    return {"panels": wrappers}, {"results": old, "source_commit": "completed",
                                   "all_requested_checks_passed": True, "error": None}, config


def test_inference_uses_the_same_count_records_and_completed_bounds():
    document, old, config = input_fixture()
    assert len(select_inputs(document, old, config)) == 3


@pytest.mark.parametrize("change", ["truth", "count", "source", "missing"])
def test_changed_information_or_old_bound_provenance_is_rejected(change):
    document, old, config = input_fixture()
    if change == "truth":
        document["panels"][0]["evaluation_truth"] = {}
    elif change == "count":
        document["panels"][0]["observation_panel"]["observations"][0]["value"] = 9
    elif change == "source":
        old["source_commit"] = "different"
    else:
        old["results"].pop()
    with pytest.raises(ValueError):
        select_inputs(document, old, config)


def test_exact_intersection_keeps_unmeasured_road_and_reports_empty_set():
    counts = [["0", "75/2"], ["1", "20"], ["0", "35"]]
    transported = [{"road_index": 1, "inventory_interval_veh": ["3/2", "10"]},
                   {"road_index": 2, "inventory_interval_veh": ["2", "34"]}]
    combined, status = intersect_intervals(counts, transported)
    assert combined == [["0", "75/2"], ["3/2", "10"], ["2", "34"]] and status == "FEASIBLE"
    transported[0]["inventory_interval_veh"] = ["21", "24"]
    combined, status = intersect_intervals(counts, transported)
    assert combined[1] == ["21", "20"] and status == "INFEASIBLE"


def test_fixed_density_family_and_budget_cannot_be_extended(tmp_path):
    config = read_config(ROOT / "configs/physics/t1_lagged_density_bounds_design.json")
    config["budget"]["maximum_wall_seconds_per_child"] += 1
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="confidence family or budget"):
        read_config(path)


def artificial_attempt(tmp_path, monkeypatch, failure=None):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0))
    monkeypatch.syspath_prepend(str(PARENT.parent))
    for name in ("run_t1_two_signal_supply_loss_reference", "run_t1_signal_reference_attempt"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    spec = importlib.util.spec_from_file_location("lagged_density_entry_artificial", PARENT)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    repo, origin, old, output = tmp_path / "repo", tmp_path / "dataset", tmp_path / "counts", tmp_path / "new"
    config = repo / "config.json"
    profile = repo / "runtime.json"
    repo.mkdir()
    observed = {"system": "Linux", "machine": "x86_64", "kernel": "fixture", "hostname": "fixture",
        "python_executable": sys.executable, "python_version": "3.11.15", "numpy_version": "fixture",
        "numpy_file": "fixture", "cpu_affinity": [23], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    config.write_text(json.dumps({"scope": "ARTIFICIAL", "budget": {}, "origin_run_dir": str(origin),
        "count_run_dir": str(old), "base_design_path": "base.json", "population_design_path": "population.json",
        "runtime_profile": "runtime.json"}), encoding="utf-8")
    profile.write_text(json.dumps({"expected_runtime": observed}), encoding="utf-8")
    for name, value in (("REPO", repo), ("DESIGN", config), ("PROFILE", profile)):
        monkeypatch.setattr(entry, name, value)
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setattr(entry, "runtime", lambda _: {**observed, "cpu_affinity": [22]}
                        if failure == "preflight" else observed)
    monkeypatch.setattr(entry, "source", lambda: {"commit": "fixed", "dirty": False})
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "before-fixture")
    calls = []
    def process(**kwargs):
        calls.append(kwargs)
        path = kwargs["output_paths"]["summary"]
        path.parent.mkdir(parents=True)
        exit_code = 2 if failure == "partial" else 0
        path.write_text(json.dumps({"source_commit": "fixed", "error": None,
            "all_requested_checks_passed": exit_code == 0, "scientific_status": "INFEASIBLE",
            "environment": {"hostname": "fixture", "machine": "x86_64", "kernel_release": "fixture",
                "python_executable": sys.executable, "python": "3.11.15", "numpy": "fixture",
                "numpy_module_file": "fixture", "cpu_affinity": [23], "ppid": os.getpid(),
                "thread_environment": observed["thread_environment"],
                "measurement_allocation_id": "wrong" if failure == "allocation" else os.environ["T1_REFERENCE_ALLOCATION_ID"]}}), encoding="utf-8")
        states = {key: {"state": "REGULAR_FILE"} for key in kwargs["input_paths"]}
        return {"exit_code": exit_code, "input_state_before": states, "input_state_after": states}
    monkeypatch.setattr(entry, "_process_evidence", process)
    monkeypatch.setattr(sys, "argv", [str(PARENT), "--config", str(config), "--runtime-profile", str(profile),
        "--output-dir", str(output), "--source-commit", "fixed"])
    result = entry.main()
    return result, calls, json.loads((output / "host-completion.json").read_text())


def test_successful_empty_intersection_still_gets_independent_readout(tmp_path, monkeypatch):
    result, calls, completion = artificial_attempt(tmp_path, monkeypatch)
    assert result == 0 and len(calls) == 2 and completion["scientific_status"] == "INFEASIBLE"
    assert all("dataset-readout" not in str(path) and "tune-evaluation" not in str(path)
               for path in calls[0]["input_paths"].values())
    assert calls[1]["input_paths"]["original_reference"].name == "dataset-readout.json"
    assert completion["new_graph_solutions"] == completion["new_continuous_solutions"] == 0


@pytest.mark.parametrize("failure", ["partial", "allocation", "preflight"])
def test_incomplete_new_inference_never_starts_truth_readout(tmp_path, monkeypatch, failure):
    result, calls, completion = artificial_attempt(tmp_path, monkeypatch, failure)
    assert result == 3 and len(calls) == (0 if failure == "preflight" else 1)
    assert completion["actual_independent_exit_code"] is None


def test_fresh_parent_help_resolves_supported_remote_helper():
    code = """import runpy, sys, types
from pathlib import Path
if sys.platform == 'win32': sys.modules['resource'] = types.SimpleNamespace(RUSAGE_SELF=0)
path = Path(sys.argv[1]); sys.path.insert(0, str(path.parent))
sys.argv = [str(path), '--help']; runpy.run_path(str(path), run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-B", "-c", code, str(PARENT)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
