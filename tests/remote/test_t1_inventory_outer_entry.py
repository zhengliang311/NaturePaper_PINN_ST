"""Artificial parent/child receipts only: no traffic, graph solution or remote job."""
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
PARENT = ROOT / "scripts/remote/run_t1_inventory_outer_evaluation.py"


def artificial_attempt(tmp_path, monkeypatch, failure=None, failed_child=0):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0))
    monkeypatch.syspath_prepend(str(PARENT.parent))
    for name in ("run_t1_two_signal_supply_loss_reference", "run_t1_signal_reference_attempt"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    spec = importlib.util.spec_from_file_location("inventory_outer_entry_artificial", PARENT)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    repo, output = tmp_path / "source", tmp_path / "new-attempt"
    repo.mkdir()
    config, profile = repo / "design.json", repo / "runtime.json"
    observed = {"system": "Linux", "machine": "x86_64", "kernel": "fixture", "hostname": "fixture",
        "python_executable": sys.executable, "python_version": "3.11.15", "numpy_version": "fixture",
        "numpy_file": "fixture", "cpu_affinity": [7], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    config.write_text(json.dumps({"scope": "ARTIFICIAL", "budget": {},
        "sampling": {"event_count": 256, "role": entry.ROLE},
        "base_design_path": "base.json", "population_design_path": "population.json"}), encoding="utf-8")
    profile.write_text(json.dumps({"expected_runtime": observed, "design_path": "design.json"}), encoding="utf-8")
    for path in (repo / "base.json", repo / "population.json"):
        path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(entry, "REPO", repo)
    monkeypatch.setattr(entry, "DESIGN", config)
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setattr(entry, "runtime", lambda _: {**observed, "cpu_affinity": [8]}
                        if failure == "preflight" else observed)
    monkeypatch.setattr(entry, "source", lambda: {"commit": "fixed", "dirty": False})
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "before-fixture")
    calls = []

    def process(**kwargs):
        index = len(calls)
        calls.append(kwargs)
        this_failure = failure if index == failed_child else None
        path = kwargs["output_paths"]["summary"]
        path.parent.mkdir(parents=True)
        environment = {"hostname": "fixture", "machine": "x86_64", "kernel_release": "fixture",
            "python_executable": sys.executable, "python": "3.11.15", "numpy": "fixture",
            "numpy_module_file": "fixture", "cpu_affinity": [7], "ppid": os.getpid(),
            "thread_environment": observed["thread_environment"],
            ("analysis_allocation_id" if index == 2 else "measurement_allocation_id"):
                "wrong" if this_failure == "allocation" else os.environ["T1_REFERENCE_ALLOCATION_ID"]}
        panels = [{"issue_time_s": issue, "method_id": method, "status": "INFEASIBLE"}
                  for issue in entry.ISSUES for method in entry.METHODS]
        if this_failure == "duplicate_panel":
            panels[-1] = panels[0]
        summary = {**entry.event_identity(13), "source_commit": "wrong" if this_failure == "source" else "fixed",
            "error": None, "all_requested_checks_passed": this_failure != "partial", "environment": environment,
            "event_status": "SERIAL_BOUNDARIES_CLOSED", "graph_count": 3, "panel_statuses": panels,
            "evaluation_labels_read": this_failure == "label_access", "status": "COMPLETE",
            "all_independent_physical_checks_passed": True}
        if this_failure == "identity":
            summary["event_index"] = 14
        if this_failure == "role":
            summary["role"] = "train"
        if this_failure != "missing_summary":
            path.write_text(json.dumps(summary), encoding="utf-8")
        for name, target in kwargs["output_paths"].items():
            if name != "summary" and this_failure != "missing_output":
                target.write_text("{}", encoding="utf-8")
        before = {key: {"state": "REGULAR_FILE", "size": 1} for key in kwargs["input_paths"]}
        after = deepcopy(before)
        if this_failure == "input":
            after["design"]["size"] = 2
        return {"exit_code": 2 if this_failure == "exit" else 0,
                "input_state_before": before, "input_state_after": after}

    monkeypatch.setattr(entry, "_process_evidence", process)
    monkeypatch.setattr(sys, "argv", [str(PARENT), "--config", str(config), "--runtime-profile", str(profile),
        "--output-dir", str(output), "--source-commit", "fixed", "--event-index", "13", "--cpu", "7"])
    return entry, output, calls


def completion(output):
    return json.loads((output / "host-completion.json").read_text(encoding="utf-8"))


def test_runtime_mismatch_starts_no_generation(tmp_path, monkeypatch):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, "preflight")
    assert entry.main() == 3 and not calls
    assert completion(output)["actual_child_exit_codes"] == dict.fromkeys(("generation", "inference", "independent"))


@pytest.mark.parametrize("failed_child", [0, 1, 2])
@pytest.mark.parametrize("failure", ["exit", "partial", "allocation", "input", "source", "identity", "role"])
def test_incomplete_or_mismatched_stage_never_continues(tmp_path, monkeypatch, failed_child, failure):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, failure, failed_child)
    assert entry.main() == 3 and len(calls) == failed_child + 1
    result = completion(output)
    assert result["all_requested_checks_passed"] is False
    assert result["status"] == "FAILED_OR_INCOMPLETE"
    for later in ("generation", "inference", "independent")[failed_child + 1:]:
        assert result["actual_child_exit_codes"][later] is None


@pytest.mark.parametrize("failure", ["label_access", "duplicate_panel", "missing_summary", "missing_output"])
def test_inference_artifact_must_be_complete_before_truth_readout(tmp_path, monkeypatch, failure):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, failure, 1)
    assert entry.main() == 3 and len(calls) == 2
    assert completion(output)["actual_independent_exit_code"] is None


def test_empty_outer_set_can_complete_and_truth_is_not_an_inference_input(tmp_path, monkeypatch):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch)
    assert entry.main() == 0 and len(calls) == 3
    result = completion(output)
    assert result["status"] == "COMPLETED" and result["all_requested_checks_passed"] is True
    assert result["actual_child_exit_codes"] == {"generation": 0, "inference": 0, "independent": 0}
    assert result["event_id"] == "OUTER_0013" and result["event_index"] == 13 and result["role"] == entry.ROLE
    assert "event" not in calls[1]["input_paths"]
    assert calls[2]["input_paths"]["event"] == output / "generation-results/event-record.json"
    assert calls[2]["input_paths"]["readout"] == output / "inference-results/envelope-readout.json"
    assert all(call["environment"]["T1_REFERENCE_ALLOCATION_ID"] == result["allocation_id"] for call in calls)


def test_existing_attempt_is_not_overwritten(tmp_path, monkeypatch):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch)
    output.mkdir()
    old = output / "host-completion.json"
    old.write_text('{"previous_attempt":true}', encoding="utf-8")
    with pytest.raises(FileExistsError):
        entry.main()
    assert not calls and old.read_text(encoding="utf-8") == '{"previous_attempt":true}'


def test_event_identity_is_fixed_without_resampling(tmp_path, monkeypatch):
    entry, _output, _calls = artificial_attempt(tmp_path, monkeypatch)
    assert entry.event_identity(255)["event_id"] == "OUTER_0255"
    for index in (-1, 256, True):
        with pytest.raises(ValueError):
            entry.event_identity(index)


def test_fresh_help_imports_remote_helpers_without_computation():
    code = """import runpy, sys, types
from pathlib import Path
if sys.platform == 'win32':
    sys.modules['resource'] = types.SimpleNamespace(RUSAGE_SELF=0)
path = Path(sys.argv[1])
sys.path.insert(0, str(path.parent))
sys.argv = [str(path), '--help']
runpy.run_path(str(path), run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-B", "-c", code, str(PARENT)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert all(option in result.stdout for option in ("--event-index", "--cpu", "--runtime-profile"))
