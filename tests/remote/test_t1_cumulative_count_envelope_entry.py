"""Artificial issue-time records and process receipts only; no traffic evidence."""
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
PARENT = ROOT / "scripts/remote/run_t1_cumulative_count_envelope.py"
sys.path.insert(0, str(ROOT / "scripts"))
from read_t1_cumulative_count_envelope import read_config, select_panels
import read_t1_cumulative_count_envelope as constructor


def panel_fixture():
    rows = [{"channel_id": "synthetic", "node_index": 1, "kind": "COUNT_INCREMENT",
        "sampling_model": "POISSON_INTERVAL_EXPECTED_PASSAGE", "interval_start_s": i * 15,
        "observed_at_s": (i + 1) * 15, "available_at_s": (i + 1) * 15 + 5,
        "revised_at_s": None, "value": i % 3} for i in range(51)]
    config = {"event_id": "TUNE_00", "design_id": "BOUNDARY_COUNTS",
              "issue_times_s": ["1270", "1470", "2170"]}
    document = {"panels": [{"event_id": "TUNE_00", "role": "tune", "issue_time_s": issue,
        "design_id": "BOUNDARY_COUNTS", "observation_panel": {"issue_time_s": float(issue),
        "design_id": "BOUNDARY_COUNTS", "observations": deepcopy(rows[:n])}}
        for issue, n in zip(config["issue_times_s"], (15, 23, 51))]}
    return document, config


def test_issue_panel_selector_keeps_all_canonical_counts_without_truth():
    document, config = panel_fixture()
    panels = select_panels(document, config)
    assert [len(p["observations"]) for p in panels] == [15, 23, 51]


def test_config_rejects_budget_extension_and_changed_confidence_family(tmp_path):
    path = ROOT / "configs/physics/t1_cumulative_count_envelope_design.json"
    config = read_config(path)
    changed = tmp_path / "changed.json"
    for field, value in (("budget", "maximum_wall_seconds_per_child"), ("confidence", "poisson_tail_exponent")):
        modified = deepcopy(config)
        modified[field][value] += 1
        changed.write_text(json.dumps(modified), encoding="utf-8")
        with pytest.raises(ValueError, match="confidence family or budget"):
            read_config(changed)


@pytest.mark.parametrize("failure", ["truth", "future", "changed_count", "missing_issue"])
def test_issue_panel_selector_rejects_actual_information_boundary_failures(failure):
    document, config = panel_fixture()
    if failure == "truth":
        document["panels"][0]["evaluation_truth"] = {}
    elif failure == "future":
        document["panels"][0]["observation_panel"]["observations"][0]["available_at_s"] = 1271
    elif failure == "changed_count":
        document["panels"][1]["observation_panel"]["observations"][0]["value"] = 999
    else:
        document["panels"].pop()
    with pytest.raises(ValueError):
        select_panels(document, config)


def load_entry(monkeypatch):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0))
    monkeypatch.syspath_prepend(str(PARENT.parent))
    # The supported remote helper has the same basename as a general script.
    for name in ("run_t1_two_signal_supply_loss_reference", "run_t1_signal_reference_attempt"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    spec = importlib.util.spec_from_file_location("count_envelope_entry_artificial", PARENT)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    return entry


def artificial_attempt(tmp_path, monkeypatch, failure=None):
    entry = load_entry(monkeypatch)
    repo, origin, output = tmp_path / "repo", tmp_path / "completed", tmp_path / "new-run"
    config = repo / "configs/physics/t1_cumulative_count_envelope_design.json"
    profile = repo / "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"
    config.parent.mkdir(parents=True)
    profile.parent.mkdir(parents=True)
    observed = {"system": "Linux", "machine": "x86_64", "kernel": "fixture", "hostname": "fixture",
        "python_executable": sys.executable, "python_version": "3.11.15", "numpy_version": "fixture",
        "numpy_file": "fixture", "cpu_affinity": [23], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    config.write_text(json.dumps({"scope": "ARTIFICIAL", "budget": {}, "origin_run_dir": str(origin),
        "base_design_path": "base.json", "runtime_profile": "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json"}), encoding="utf-8")
    profile.write_text(json.dumps({"expected_runtime": observed}), encoding="utf-8")
    monkeypatch.setattr(entry, "REPO", repo)
    monkeypatch.setattr(entry, "DESIGN", config)
    monkeypatch.setattr(entry, "PROFILE", profile)
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setattr(entry, "runtime", lambda _keys: {**observed, "cpu_affinity": [22]}
                        if failure == "preflight" else observed)
    original_source = {"commit": "fixed", "dirty": False}
    calls = []
    monkeypatch.setattr(entry, "source", lambda: original_source)
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "before-fixture")

    def process(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        allocation = os.environ["T1_REFERENCE_ALLOCATION_ID"]
        path = kwargs["output_paths"]["summary"]
        path.parent.mkdir(parents=True)
        exit_code = 2 if failure == "partial" and index == 0 else 0
        path.write_text(json.dumps({"source_commit": "fixed", "error": None,
            "all_requested_checks_passed": exit_code == 0, "scientific_status": "INFEASIBLE",
            "environment": {"hostname": observed["hostname"], "machine": observed["machine"],
                "kernel_release": observed["kernel"], "python_executable": observed["python_executable"],
                "python": observed["python_version"], "numpy": observed["numpy_version"],
                "numpy_module_file": observed["numpy_file"], "cpu_affinity": [23],
                "thread_environment": observed["thread_environment"],
                "measurement_allocation_id": "wrong" if failure == "allocation" else allocation,
                "ppid": os.getpid()}}), encoding="utf-8")
        before = {name: {"state": "REGULAR_FILE"} for name in kwargs["input_paths"]}
        after = {**before, "changed": {"state": "REGULAR_FILE"}} if failure == "inputs" else before
        return {"exit_code": exit_code, "input_state_before": before, "input_state_after": after}

    monkeypatch.setattr(entry, "_process_evidence", process)
    monkeypatch.setattr(sys, "argv", [str(PARENT), "--config", str(config), "--runtime-profile", str(profile),
        "--output-dir", str(output), "--source-commit", "fixed"])
    result = entry.main()
    return result, calls, json.loads((output / "host-completion.json").read_text())


def test_truth_readout_is_not_an_input_until_all_inference_completes(tmp_path, monkeypatch):
    result, calls, completion = artificial_attempt(tmp_path, monkeypatch)
    assert result == 0 and len(calls) == 2 and completion["status"] == "COMPLETED"
    assert completion["scientific_status"] == "INFEASIBLE"
    assert all("dataset-readout" not in str(path) and "tune-evaluation" not in str(path)
               for path in calls[0]["input_paths"].values())
    assert calls[1]["input_paths"]["original_reference"].name == "dataset-readout.json"
    assert completion["actual_child_exit_code"] == completion["actual_independent_exit_code"] == 0


@pytest.mark.parametrize("failure", ["partial", "allocation", "inputs", "preflight"])
def test_incomplete_or_mismatched_inference_never_unlocks_truth(tmp_path, monkeypatch, failure):
    result, calls, completion = artificial_attempt(tmp_path, monkeypatch, failure)
    assert result == 3 and len(calls) == (0 if failure == "preflight" else 1)
    assert completion["actual_independent_exit_code"] is None


def test_fresh_parent_help_loads_the_remote_helpers():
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


def test_fresh_constructor_help_has_no_physical_input_side_effects():
    result = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/read_t1_cumulative_count_envelope.py"),
                             "--help"], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert "--server-execution-ack" in result.stdout


def test_budget_partial_keeps_the_completed_method_and_pending_graph(tmp_path, monkeypatch):
    import signal
    monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0,
        getrusage=lambda _kind: types.SimpleNamespace(ru_maxrss=0)))
    monkeypatch.setattr(signal, "SIGALRM", 14, raising=False)
    monkeypatch.setattr(signal, "ITIMER_REAL", 0, raising=False)
    monkeypatch.setattr(signal, "signal", lambda *_: None)
    monkeypatch.setattr(signal, "setitimer", lambda *_: None, raising=False)
    monkeypatch.setattr(constructor.platform, "system", lambda: "Linux")
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "artificial")
    monkeypatch.setattr(constructor, "environment", lambda allocation: {"measurement_allocation_id": allocation})
    document, config = panel_fixture()
    monkeypatch.setattr(constructor, "load_inputs", lambda _: select_panels(document, config))
    monkeypatch.setattr(constructor, "build_graph", lambda *_args, **_kw:
                        {"vertices": [[0, "0"]], "edges": [], "intervals": []})
    calls = []
    def solve(_graph, _guard):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("artificial budget stop")
        return {"status": "FEASIBLE"}
    monkeypatch.setattr(constructor, "solve_graph", solve)
    output = tmp_path / "partial"
    args = types.SimpleNamespace(config=ROOT / "configs/physics/t1_cumulative_count_envelope_design.json",
        output_dir=output, source_commit="artificial", server_execution_ack=constructor.ACK)
    assert constructor.run(args) == 2
    result = json.loads((output / "envelope-readout.json").read_text())
    assert [r["solution"]["status"] for r in result["results"][0]["methods"]] == ["FEASIBLE", "PARTIAL"]
    assert result["error"]["message"] == "artificial budget stop" and result["evaluation_labels_read"] is False
