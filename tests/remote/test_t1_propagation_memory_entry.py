"""Artificial parent/child receipts only: no server, evidence, or traffic."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import types

import pytest

PARENT = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_propagation_memory.py"


@pytest.mark.parametrize("failure", [None, "runtime", "source", "child_exit"])
def test_fixed_parent_admission_and_independent_sequence(tmp_path, monkeypatch, failure):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0))
    # Other readout tests import the general helper with this same module name.
    monkeypatch.delitem(sys.modules, "run_t1_two_signal_supply_loss_reference", raising=False)
    monkeypatch.syspath_prepend(str(PARENT.parent))
    spec = importlib.util.spec_from_file_location("propagation_parent_artificial", PARENT)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    repo, output = tmp_path / "repo", tmp_path / "new-run"
    config, profile = repo / "design.json", repo / "profile.json"
    repo.mkdir()
    observed = {"system": "Linux", "machine": "x86_64", "kernel": "fixture",
        "hostname": "fixture", "python_executable": sys.executable, "python_version": "3.11.15",
        "numpy_version": "fixture", "numpy_file": "fixture", "float64_itemsize": 8,
        "cpu_affinity": [23], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    budget = {"maximum_seconds_per_child": 20, "maximum_peak_rss_mib": 512,
              "maximum_joint_cut_and_root_events_per_child": 20000,
              "maximum_local_small_records_bytes": 65536}
    config.write_text(json.dumps({"scope": "ARTIFICIAL", "budget": budget,
        "runtime_profile": "profile.json", "base_design_path": "duration.json",
        "origins": {"baseline": {"run_dir": str(tmp_path / "baseline"),
            "boundary_file": "traffic-results/NO_EVENT_reference-boundaries.json"},
            "duration": {"run_dir": str(tmp_path / "duration")}}}), encoding="utf-8")
    profile.write_text(json.dumps({"expected_runtime": observed}), encoding="utf-8")
    (repo / "duration.json").write_text(json.dumps({"base_design_path": "two-signal.json"}), encoding="utf-8")
    for name, value in (("REPO", repo), ("DESIGN", config), ("PROFILE", profile)):
        monkeypatch.setattr(entry, name, value)
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setattr(entry, "runtime", lambda _: {**observed, "cpu_affinity": [22]}
                        if failure == "runtime" else observed)
    monkeypatch.setattr(entry, "source", lambda: {"commit": "other" if failure == "source" else "fixed",
                                                 "dirty": False, "status_porcelain": ""})
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "before-artificial-attempt")
    calls = []

    def process(**kwargs):
        calls.append({**kwargs, "input_paths": dict(kwargs["input_paths"])})
        exit_code = 2 if failure == "child_exit" else 0
        path = kwargs["output_paths"]["summary"]
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"source_commit": "fixed", "error": None,
            "all_requested_checks_passed": exit_code == 0,
            "environment": {"hostname": observed["hostname"], "machine": observed["machine"],
                "kernel_release": observed["kernel"], "python_executable": observed["python_executable"],
                "python": observed["python_version"], "numpy": observed["numpy_version"],
                "numpy_module_file": observed["numpy_file"], "cpu_affinity": [23],
                "thread_environment": observed["thread_environment"], "ppid": os.getpid(),
                "t1_reference_allocation_id": os.environ["T1_REFERENCE_ALLOCATION_ID"]}}), encoding="utf-8")
        receipt = {name: {"state": "REGULAR_FILE"} for name in kwargs["input_paths"]}
        return {"exit_code": exit_code, "input_state_before": receipt, "input_state_after": receipt}

    monkeypatch.setattr(entry, "_process_evidence", process)
    monkeypatch.setattr(sys, "argv", [str(PARENT), "--config", str(config), "--runtime-profile", str(profile),
                                    "--output-dir", str(output), "--source-commit", "fixed"])
    result = entry.main()
    completion = json.loads((output / "host-completion.json").read_text(encoding="utf-8"))
    assert completion["budget"] == budget
    assert completion["new_continuous_solutions"] == completion["new_ctm_solutions"] == 0
    if failure in ("runtime", "source"):
        assert result == 3 and calls == [] and completion["actual_child_exit_code"] is None
    elif failure == "child_exit":
        assert result == 3 and len(calls) == 1
        assert completion["actual_child_exit_code"] == 2 and completion["actual_independent_exit_code"] is None
    else:
        assert result == 0 and len(calls) == 2 and completion["status"] == "COMPLETED"
        assert completion["actual_child_exit_code"] == completion["actual_independent_exit_code"] == 0
        assert completion["child_runtime_and_allocation_match"] == [True, True]
        assert set(calls[0]["input_paths"]) == {"design", "runtime_profile", "duration_design", "two_signal_design",
            "baseline_completion", "baseline_independent", "duration_completion", "duration_independent",
            "baseline_no_event_boundaries"}
        assert set(calls[1]["input_paths"]) - set(calls[0]["input_paths"]) == {
            "constructor_summary", "constructor_readout", "constructor_predictions"}
        assert calls[0]["output_paths"]["predictions"].name == "predictions.json"
        assert calls[0]["arguments"][-1] == "ACK_SERVER_ONLY_T1_PROPAGATION_MEMORY"


def test_watcher_records_actual_wait_exit_and_never_reuses_records(tmp_path, monkeypatch):
    path = PARENT.with_name("launch_t1_propagation_memory.py")
    spec = importlib.util.spec_from_file_location("propagation_watcher_artificial", path)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    stage = tmp_path / "stage"
    stage.mkdir()
    calls = []

    def launch(command, **kwargs):
        calls.append((command, kwargs))
        return types.SimpleNamespace(pid=12345, wait=lambda: 3)

    monkeypatch.setattr(entry.subprocess, "Popen", launch)
    monkeypatch.setattr(sys, "argv", [str(path), "--stage-dir", str(stage),
        "--config", "configs/physics/t1_propagation_memory_readout_design.json",
        "--runtime-profile", "configs/environments/t1_two_signal_supply_loss_cpu_runtime.json",
        "--output-dir", str(tmp_path / "run"), "--source-commit", "fixed"])
    assert entry.main() == 3 and len(calls) == 1
    start = json.loads((stage / "parent-start.json").read_text(encoding="utf-8"))
    done = json.loads((stage / "parent-exit.json").read_text(encoding="utf-8"))
    assert start["parent_pid"] == done["parent_pid"] == 12345
    assert done["exit_code"] == 3 and "exit_code" not in start
    assert calls[0][0][2] == str(PARENT) and calls[0][1]["cwd"] == PARENT.parents[2]
    assert (stage / "launch.log").is_file()
    with pytest.raises(ValueError, match="inspect prior state"):
        entry.main()
    assert len(calls) == 1
