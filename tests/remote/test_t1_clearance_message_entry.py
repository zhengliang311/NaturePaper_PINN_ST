"""Artificial child receipts only; no original traffic evidence or remote execution."""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT / "scripts/remote/run_t1_clearance_message_reselection.py"


def artificial_attempt(tmp_path, monkeypatch, failure=None, failed_child=0):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0))
    monkeypatch.syspath_prepend(str(PARENT.parent))
    for name in ("run_t1_two_signal_supply_loss_reference", "run_t1_signal_reference_attempt"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    spec = importlib.util.spec_from_file_location("clearance_message_entry_artificial", PARENT)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    repo, output = tmp_path / "repo", tmp_path / "new"
    repo.mkdir()
    config, profile = repo / "config.json", repo / "runtime.json"
    observed = {"system": "Linux", "machine": "x86_64", "kernel": "fixture", "hostname": "fixture",
        "python_executable": sys.executable, "python_version": "3.11.15", "numpy_version": "fixture",
        "numpy_file": "fixture", "cpu_affinity": [23], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    config.write_text(json.dumps({"scope": "ARTIFICIAL", "budget": {},
        "runtime_profile": "runtime.json", "origin_config": "origin-config.json",
        "origin_run_dir": str(tmp_path / "origin"),
        "origin_required_files": ["host-completion.json", "independent-analysis/independent-summary.json",
                                  "independent-analysis/scientific-source-data.json"]}), encoding="utf-8")
    profile.write_text(json.dumps({"expected_runtime": observed}), encoding="utf-8")
    for name, value in (("REPO", repo), ("DESIGN", config), ("PROFILE", profile)):
        monkeypatch.setattr(entry, name, value)
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setattr(entry, "runtime", lambda _: {**observed, "cpu_affinity": [22]}
                        if failure == "preflight" else observed)
    calls = []
    monkeypatch.setattr(entry, "source", lambda: {"commit": "other" if failure == "source" else "fixed",
                                                 "dirty": failure == "source_drift" and bool(calls)})
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "before-fixture")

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
        if this_failure != "missing_summary":
            path.write_text(json.dumps({"source_commit": "fixed", "error": None,
                "all_requested_checks_passed": this_failure != "partial", "environment": environment,
                "scientific_status": "NO_SUPPORTED_TRANSFER", "benefit": False}), encoding="utf-8")
        kwargs["output_paths"]["readout"].write_text("{}", encoding="utf-8")
        before = {key: {"state": "REGULAR_FILE", "size": 1} for key in kwargs["input_paths"]}
        after = deepcopy(before)
        if this_failure == "input":
            after["origin_2"]["size"] = 2
        return {"exit_code": 2 if this_failure == "exit" else 0,
                "input_state_before": before, "input_state_after": after}

    monkeypatch.setattr(entry, "_process_evidence", process)
    monkeypatch.setattr(sys, "argv", [str(PARENT), "--config", str(config), "--runtime-profile", str(profile),
        "--output-dir", str(output), "--source-commit", "fixed"])
    return entry, output, calls


def completion(output):
    return json.loads((output / "host-completion.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("failure", ["preflight", "source"])
def test_nonadmitted_runtime_or_source_starts_no_child(tmp_path, monkeypatch, failure):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, failure)
    assert entry.main() == 3 and calls == []
    record = completion(output)
    assert record["actual_child_exit_code"] is record["actual_independent_exit_code"] is None
    assert record["all_requested_checks_passed"] is False


@pytest.mark.parametrize("failure", ["exit", "partial", "missing_summary", "source_drift"])
def test_incomplete_constructor_does_not_start_independent(tmp_path, monkeypatch, failure):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, failure)
    assert entry.main() == 3 and len(calls) == 1
    assert completion(output)["actual_independent_exit_code"] is None


@pytest.mark.parametrize("failure", ["allocation", "input", "exit", "partial"])
@pytest.mark.parametrize("failed_child", [0, 1])
def test_actual_child_failure_or_mismatch_cannot_complete(tmp_path, monkeypatch, failure, failed_child):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch, failure, failed_child)
    assert entry.main() == 3 and len(calls) == failed_child + 1
    assert completion(output)["all_requested_checks_passed"] is False


def test_no_supported_transfer_can_complete_without_new_physics_inputs(tmp_path, monkeypatch):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch)
    assert entry.main() == 0 and len(calls) == 2
    record = completion(output)
    assert record["actual_child_exit_code"] == record["actual_independent_exit_code"] == 0
    assert record["all_requested_checks_passed"] is True
    assert set(calls[0]["input_paths"]) == {"design", "runtime_profile", "origin_config",
                                          "origin_0", "origin_1", "origin_2"}
    assert set(calls[1]["input_paths"]) == set(calls[0]["input_paths"]) | {
        "constructor_summary", "constructor_readout"}
    assert calls[1]["input_paths"]["constructor_readout"] == output / "message-results/message-readout.json"
    assert calls[0]["environment"]["T1_REFERENCE_ALLOCATION_ID"] == record["allocation_id"]
    assert calls[0]["arguments"][-2:] == ["--server-execution-ack", entry.ACK]
    assert all(record[name] == 0 for name in ("new_continuous_solutions", "new_ctm_solutions",
                                            "new_training_or_posterior_runs"))


def test_existing_attempt_is_not_overwritten(tmp_path, monkeypatch):
    entry, output, calls = artificial_attempt(tmp_path, monkeypatch)
    output.mkdir()
    original = output / "host-completion.json"
    original.write_text('{"previous_attempt": true}', encoding="utf-8")
    with pytest.raises(FileExistsError):
        entry.main()
    assert calls == []
    assert original.read_text(encoding="utf-8") == '{"previous_attempt": true}'
    assert list(output.iterdir()) == [original]


def test_artificial_constructor_to_independent_full_replay(monkeypatch):
    # Neither input costs nor clocks come from a traffic run; the hand-built
    # independent fixture is the expected result for this interface check.
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.delitem(sys.modules, "run_t1_two_signal_supply_loss_reference", raising=False)
    fixture_path = ROOT / "tests/physics/test_clearance_message_independent.py"
    fixture_spec = importlib.util.spec_from_file_location("message_fixture_integration", fixture_path)
    fixture_module = importlib.util.module_from_spec(fixture_spec)
    fixture_spec.loader.exec_module(fixture_module)
    spec = importlib.util.spec_from_file_location("message_constructor_integration",
        ROOT / "scripts/read_t1_clearance_message_reselection.py")
    constructor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(constructor)
    config, original, expected = fixture_module.fixture()
    result = constructor.replay(config, original)
    assert result == {key: value for key, value in expected.items() if key != "source_commit"}
    checked = fixture_module.MODULE.verify_replay(config, original, result)
    assert checked["row_count"] == 16 and checked["action_history_checks"] == 56
