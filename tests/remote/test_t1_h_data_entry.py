"""Artificial server admission and actual-exit interfaces, without traffic."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import types

import pytest

PARENT = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_h_data.py"


def load_entry(monkeypatch):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0))
    monkeypatch.syspath_prepend(str(PARENT.parent))
    spec = importlib.util.spec_from_file_location("h_data_entry_artificial", PARENT)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    return entry


def artificial_attempt(tmp_path, monkeypatch, *, exits=(0, 0), missing_summary=False,
                       mismatch=False, changed_inputs=False, changed_source=False):
    entry = load_entry(monkeypatch)
    repo, dataset, output = tmp_path / "repo", tmp_path / "dataset", tmp_path / "new-run"
    config = repo / "configs/physics/t1_h_data_development_design.json"
    profile = repo / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
    population = repo / "configs/physics/population.json"
    config.parent.mkdir(parents=True)
    profile.parent.mkdir(parents=True)
    observed = {"system": "Linux", "machine": "x86_64", "kernel": "fixture",
        "hostname": "fixture", "python_executable": sys.executable, "python_version": "3.11.15",
        "numpy_version": "fixture", "numpy_file": "fixture", "float64_itemsize": 8,
        "cpu_affinity": [23], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    config.write_text(json.dumps({"scope": "ARTIFICIAL_NO_TRAFFIC", "budget": {
        "maximum_construction_wall_seconds": 1800, "maximum_independent_wall_seconds": 1800,
        "maximum_peak_rss_mib": 512}, "dataset_run_dir": str(dataset),
        "population_design_path": "configs/physics/population.json",
        "runtime_profile_path": "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json",
        "information": {"input_path": "dataset-results/inference-inputs.json",
            "train_target_path": "dataset-results/train-supervision.json",
            "tune_target_path": "dataset-results/tune-evaluation.json"}}), encoding="utf-8")
    population.write_text(json.dumps({"base_design_path": "configs/physics/base.json"}), encoding="utf-8")
    profile.write_text(json.dumps({"expected_runtime": observed}), encoding="utf-8")
    monkeypatch.setattr(entry, "REPO", repo)
    monkeypatch.setattr(entry, "DESIGN", config)
    monkeypatch.setattr(entry, "PROFILE", profile)
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setattr(entry, "runtime", lambda _keys: {**observed, "cpu_affinity": [22]} if mismatch else observed)
    source = {"commit": "fixed", "dirty": False, "status_porcelain": ""}
    calls = []
    monkeypatch.setattr(entry, "source", lambda: {**source, "dirty": True} if changed_source and calls else source)
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "before-artificial-attempt")

    def process(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        arguments = kwargs["arguments"]
        allocation = arguments[arguments.index("--allocation-id") + 1]
        path = kwargs["output_paths"]["summary"]
        path.parent.mkdir(parents=True)
        if not (missing_summary and index == 0):
            key = "measurement_allocation_id" if index == 0 else "analysis_allocation_id"
            path.write_text(json.dumps({"source_commit": "fixed", "error": None,
                "all_requested_checks_passed": exits[index] == 0,
                "scientific_status": "INDEPENDENT_COMPLETE" if exits[index] == 0 else "PARTIAL",
                "environment": {"hostname": observed["hostname"], "machine": observed["machine"],
                    "kernel_release": observed["kernel"], "python_executable": observed["python_executable"],
                    "python": observed["python_version"], "numpy": observed["numpy_version"],
                    "numpy_module_file": observed["numpy_file"], "cpu_affinity": [23],
                    "thread_environment": observed["thread_environment"], key: allocation, "ppid": os.getpid()}}),
                encoding="utf-8")
        before = {name: {"state": "REGULAR_FILE"} for name in kwargs["input_paths"]}
        after = {**before, "changed": {"state": "REGULAR_FILE"}} if changed_inputs else before
        return {"exit_code": exits[index], "input_state_before": before, "input_state_after": after}

    monkeypatch.setattr(entry, "_process_evidence", process)
    monkeypatch.setattr(sys, "argv", [str(PARENT), "--config", str(config), "--runtime-profile", str(profile),
                                    "--output-dir", str(output), "--source-commit", "fixed"])
    result = entry.main()
    return result, calls, json.loads((output / "host-completion.json").read_text()), output


def test_success_records_current_source_allocation_and_both_exits(tmp_path, monkeypatch):
    result, calls, receipt, output = artificial_attempt(tmp_path, monkeypatch)
    assert result == 0 and len(calls) == 2
    assert receipt["status"] == "COMPLETED" and receipt["runtime_and_source_unchanged"] is True
    assert receipt["actual_child_exit_code"] == receipt["actual_independent_exit_code"] == 0
    assert receipt["child_runtime_and_allocation_match"] == [True, True]
    assert "numerical_agreement" not in receipt
    assert calls[0]["arguments"][-1] == "ACK_SERVER_ONLY_T1_H_DATA"
    assert set(calls[0]["input_paths"]) >= {"inference_inputs", "train_supervision", "tune_evaluation",
                                              "training_supply_source", "dataset_receipt"}
    assert {"model-record.json", "train-supply-supervision.json", "forward-records.jsonl"} <= set(calls[1]["input_paths"])
    assert json.loads((output / "preflight.json").read_text())["admitted"] is True


def test_scientific_partial_gets_one_independent_readout_not_a_retry(tmp_path, monkeypatch):
    result, calls, receipt, _ = artificial_attempt(tmp_path, monkeypatch, exits=(2, 2))
    assert result == 3 and len(calls) == 2
    assert receipt["actual_child_exit_code"] == receipt["actual_independent_exit_code"] == 2
    assert receipt["scientific_status"] == "PARTIAL" and receipt["all_requested_checks_passed"] is False
    assert receipt["process_record_failure"] is None


@pytest.mark.parametrize("failure", ["missing_summary", "changed_inputs", "changed_source"])
def test_missing_or_changed_evidence_stops_before_independent(tmp_path, monkeypatch, failure):
    result, calls, receipt, _ = artificial_attempt(tmp_path, monkeypatch, **{failure: True})
    assert result == 3 and len(calls) == 1
    assert receipt["actual_independent_exit_code"] is None
    assert receipt["process_record_failure"]["type"] == "RuntimeError"


def test_runtime_mismatch_launches_no_child(tmp_path, monkeypatch):
    result, calls, receipt, output = artificial_attempt(tmp_path, monkeypatch, mismatch=True)
    assert result == 3 and calls == [] and receipt["scientific_status"] == "NOT_RUN"
    preflight = json.loads((output / "preflight.json").read_text())
    assert preflight["admitted"] is False and "cpu_affinity" in preflight["runtime_mismatch"]


def test_fresh_help_resolves_real_remote_helpers():
    code = """import runpy, sys, types
from pathlib import Path
if sys.platform == 'win32':
    sys.modules['resource'] = types.SimpleNamespace(RUSAGE_SELF=0)
path = Path(sys.argv[1]); sys.path.insert(0, str(path.parent))
sys.argv = [str(path), '--help']; runpy.run_path(str(path), run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-B", "-c", code, str(PARENT)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert "--runtime-profile" in result.stdout and "--source-commit" in result.stdout
