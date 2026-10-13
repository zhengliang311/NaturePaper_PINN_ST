"""Artificial child receipts only; no traffic evolution or remote process."""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "scripts/remote/run_t1_competing_service.py"


def artificial_attempt(tmp_path, monkeypatch, failure=None, failed_child=0):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0))
    monkeypatch.syspath_prepend(str(PARENT.parent))
    for name in ("run_t1_two_signal_supply_loss_reference", "run_t1_signal_reference_attempt"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    spec = importlib.util.spec_from_file_location("competing_service_entry_artificial", PARENT)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    repo, output = tmp_path / "repo", tmp_path / "new"
    repo.mkdir()
    config, profile = repo / "config.json", repo / "runtime.json"
    observed = {"system": "Linux", "machine": "x86_64", "kernel": "fixture", "hostname": "fixture",
        "python_executable": sys.executable, "python_version": "3.11.15", "numpy_version": "fixture",
        "numpy_file": "fixture", "cpu_affinity": [23], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    config.write_text(json.dumps({"scope": "ARTIFICIAL", "budget": {},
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
        index = len(calls)
        calls.append(kwargs)
        this_failure = failure if index == failed_child else None
        path = kwargs["output_paths"]["summary"]
        path.parent.mkdir(parents=True)
        environment = {"hostname": "fixture", "machine": "x86_64", "kernel_release": "fixture",
            "python_executable": sys.executable, "python": "3.11.15", "numpy": "fixture",
            "numpy_module_file": "fixture", "cpu_affinity": [23], "ppid": os.getpid(),
            "thread_environment": observed["thread_environment"],
            "t1_reference_allocation_id": "wrong" if this_failure == "allocation"
                else os.environ["T1_REFERENCE_ALLOCATION_ID"]}
        path.write_text(json.dumps({"source_commit": "fixed", "error": None,
            "all_requested_checks_passed": this_failure != "partial", "environment": environment,
            "scientific_status": "NO_CONDITIONALLY_BENEFICIAL_ACTION", "benefit": False}), encoding="utf-8")
        if index == 0:
            component = path.parent / "component.json"
            component.write_text("{}", encoding="utf-8")
            kwargs["output_paths"]["readout"].write_text(json.dumps({"components": {
                "artificial_component": {"component_file": component.name}}}), encoding="utf-8")
        else:
            kwargs["output_paths"]["readout"].write_text("[]", encoding="utf-8")
        before = {key: {"state": "REGULAR_FILE", "size": 1} for key in kwargs["input_paths"]}
        after = deepcopy(before)
        if this_failure == "input":
            after["design"]["size"] = 2
        return {"exit_code": 2 if this_failure == "exit" else 0,
                "input_state_before": before, "input_state_after": after}

    monkeypatch.setattr(entry, "_process_evidence", process)
    monkeypatch.setattr(sys, "argv", [str(PARENT), "--config", str(config), "--runtime-profile", str(profile),
        "--output-dir", str(output), "--source-commit", "fixed"])
    return entry, output, calls


def completion(output):
    return json.loads((output / "host-completion.json").read_text(encoding="utf-8"))


def test_current_runtime_mismatch_never_starts_a_child(tmp_path, monkeypatch):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, "preflight")
    assert entry.main() == 3
    assert calls == []
    record = completion(output)
    assert record["actual_child_exit_code"] is None
    assert record["actual_independent_exit_code"] is None
    assert record["all_requested_checks_passed"] is False


@pytest.mark.parametrize("failure", ["exit", "partial"])
def test_constructor_failure_does_not_start_independent_readout(tmp_path, monkeypatch, failure):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, failure)
    assert entry.main() == 3 and len(calls) == 1
    record = completion(output)
    assert record["actual_independent_exit_code"] is None
    assert record["all_requested_checks_passed"] is False


@pytest.mark.parametrize("failure", ["allocation", "input"])
@pytest.mark.parametrize("failed_child", [0, 1])
def test_changed_child_allocation_or_input_cannot_complete(tmp_path, monkeypatch, failure, failed_child):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, failure, failed_child)
    assert entry.main() == 3 and len(calls) == failed_child + 1
    record = completion(output)
    assert record["all_requested_checks_passed"] is False
    key = "child_runtime_and_allocation_match" if failure == "allocation" else "child_inputs_unchanged"
    assert record[key][failed_child] is False


def test_no_benefit_is_completed_science_and_component_is_independent_input(tmp_path, monkeypatch):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch)
    assert entry.main() == 0 and len(calls) == 2
    record = completion(output)
    assert record["all_requested_checks_passed"] is True
    assert record["actual_child_exit_code"] == record["actual_independent_exit_code"] == 0
    assert record["scientific_status"] == "NO_CONDITIONALLY_BENEFICIAL_ACTION"
    assert calls[1]["input_paths"]["artificial_component"] == output / "service-results/component.json"
    assert calls[0]["environment"]["T1_REFERENCE_ALLOCATION_ID"] == record["allocation_id"]


def test_existing_output_directory_is_not_overwritten(tmp_path, monkeypatch):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch)
    output.mkdir()
    original = output / "host-completion.json"
    original.write_text('{"previous_attempt": true}', encoding="utf-8")
    with pytest.raises(FileExistsError):
        entry.main()
    assert calls == []
    assert original.read_text(encoding="utf-8") == '{"previous_attempt": true}'
    assert list(output.iterdir()) == [original]
