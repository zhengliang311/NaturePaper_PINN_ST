"""Artificial same-allocation process receipts; no traffic or real input files."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import types

import pytest

PARENT = Path(__file__).resolve().parents[1] / "scripts/remote/run_t1_measurement_prerequisite.py"


def artificial_attempt(monkeypatch, *, prefix=True, exits=(0, 0), failure=None):
    if sys.platform == "win32":
        monkeypatch.setitem(sys.modules, "resource", types.SimpleNamespace(RUSAGE_SELF=0))
    monkeypatch.syspath_prepend(str(PARENT.parent))
    # The constructor and remote helper have the same basename. Joint tests
    # already loaded the constructor; explicitly bind the intended CLI helpers
    # for this fixture and restore the previous module cache on teardown.
    for name in ("run_t1_signal_reference_attempt", "run_t1_two_signal_supply_loss_reference"):
        helper_spec = importlib.util.spec_from_file_location(name, PARENT.parent / (name + ".py"))
        helper = importlib.util.module_from_spec(helper_spec)
        monkeypatch.setitem(sys.modules, name, helper)
        helper_spec.loader.exec_module(helper)
    spec = importlib.util.spec_from_file_location("measurement_prerequisite_artificial", PARENT)
    entry = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(entry)
    root = PARENT.parents[2] / "tests" / "ARTIFICIAL_PREREQUISITE_NO_FILES"
    repo, output, dataset = root / "source", root / "output", root / "existing-input"
    config = repo / ("configs/physics/t1_causal_prefix_contract_development_design.json" if prefix
                     else "configs/physics/t1_point_capacity_interface_development_design.json")
    profile = repo / "configs/environments/ARTIFICIAL_RUNTIME.json"
    observed = {"system": "Linux", "machine": "x86_64", "kernel": "ARTIFICIAL",
        "hostname": "ARTIFICIAL", "python_executable": sys.executable, "python_version": "3.11.15",
        "numpy_version": "ARTIFICIAL", "numpy_file": "ARTIFICIAL", "float64_itemsize": 8,
        "cpu_affinity": [23], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    files = {config: {"scope": "ARTIFICIAL_INTERFACE_ONLY", "budget": {},
        "runtime_profile_path": profile.relative_to(repo).as_posix(),
        "population_design_path": "configs/physics/ARTIFICIAL_POPULATION.json",
        "base_design_path": "configs/physics/ARTIFICIAL_BASE.json",
        "input_path": "dataset-results/inference-inputs.json"}, profile: {"expected_runtime": observed}}
    calls, saved = [], {}
    monkeypatch.setattr(entry, "REPO", repo)
    monkeypatch.setattr(entry.platform, "system", lambda: "Linux")
    monkeypatch.setattr(Path, "mkdir", lambda *args, **kwargs: None)
    monkeypatch.setattr(Path, "read_text", lambda path, *a, **kw: json.dumps(files[path]))
    monkeypatch.setattr(Path, "is_file", lambda path: path in files)
    monkeypatch.setattr(entry, "write", lambda path, value: saved.__setitem__(path.name, value))
    monkeypatch.setattr(entry, "runtime", lambda _keys: {**observed, "cpu_affinity": [22]}
                        if failure == "preflight" else observed)
    original_source = {"commit": "ARTIFICIAL_FIXED", "dirty": False, "status_porcelain": ""}
    monkeypatch.setattr(entry, "source", lambda: {**original_source, "dirty": True}
                        if failure == "source" and calls else original_source)
    monkeypatch.setenv("T1_REFERENCE_ALLOCATION_ID", "ARTIFICIAL_BEFORE")
    def process(**kwargs):
        index = len(calls)
        calls.append({**kwargs, "input_paths": dict(kwargs["input_paths"])})
        arguments = kwargs["arguments"]
        allocation = arguments[arguments.index("--allocation-id") + 1]
        if not (failure == "summary" and index == 0):
            files[kwargs["output_paths"]["summary"]] = {
                "source_commit": "ARTIFICIAL_FIXED", "error": None,
                "all_requested_checks_passed": exits[index] == 0,
                "scientific_status": "ARTIFICIAL_COMPLETE" if exits[index] == 0 else "PARTIAL",
                "environment": {"hostname": observed["hostname"], "machine": observed["machine"],
                    "kernel_release": observed["kernel"], "python_executable": observed["python_executable"],
                    "python": observed["python_version"], "numpy": observed["numpy_version"],
                    "numpy_module_file": observed["numpy_file"], "cpu_affinity": [23],
                    "thread_environment": observed["thread_environment"], "ppid": os.getpid(),
                    "analysis_allocation_id": "ARTIFICIAL_WRONG" if failure == "allocation" else allocation}}
        before = {name: {"state": "REGULAR_FILE"} for name in kwargs["input_paths"]}
        after = {**before, "changed": {"state": "REGULAR_FILE"}} if failure == "inputs" else before
        return {"exit_code": exits[index], "input_state_before": before, "input_state_after": after}
    monkeypatch.setattr(entry, "_process_evidence", process)
    arguments = [str(PARENT), "--config", str(config), "--runtime-profile", str(profile),
                 "--output-dir", str(output), "--source-commit", "ARTIFICIAL_FIXED"]
    if prefix:
        arguments += ["--dataset-dir", str(dataset)]
    monkeypatch.setattr(sys, "argv", arguments)
    return entry.main(), calls, saved


@pytest.mark.parametrize("prefix", [True, False])
def test_fixed_branch_cli_and_actual_exits_match_one_current_allocation(monkeypatch, prefix):
    result, calls, saved = artificial_attempt(monkeypatch, prefix=prefix)
    completion = saved["host-completion.json"]
    assert result == 0 and len(calls) == 2 and completion["status"] == "COMPLETED"
    assert completion["actual_child_exit_code"] == completion["actual_independent_exit_code"] == 0
    assert completion["child_runtime_and_allocation_match"] == [True, True]
    for call in calls:
        args = call["arguments"]
        assert args[args.index("--source-commit") + 1] == "ARTIFICIAL_FIXED"
        assert args[args.index("--allocation-id") + 1] == completion["allocation_id"]
        assert call["environment"]["T1_REFERENCE_ALLOCATION_ID"] == completion["allocation_id"]
        assert "--dataset-dir" in args if prefix else "--dataset-dir" not in args
    assert calls[0]["arguments"][-1] == ("ACK_SERVER_ONLY_T1_CAUSAL_PREFIX_CONTRACT" if prefix
                                          else "ACK_SERVER_ONLY_T1_POINT_CAPACITY_INTERFACE")
    assert ("--input-dir" if prefix else "--construction-dir") in calls[1]["arguments"]
    initial = {"design", "runtime_profile", "inference_inputs", "population_design", "base_design"} if prefix else {
        "design", "runtime_profile"}
    assert set(calls[0]["input_paths"]) == initial
    assert set(calls[1]["input_paths"]) - initial == ({"constructor_summary", "constructor_readout", "new_exact_forward_records"}
                                                       if prefix else {"constructor_summary", "constructor_readout"})
    assert saved["preflight.json"]["admitted"] is True


def test_partial_actual_exits_are_preserved_not_upgraded(monkeypatch):
    result, calls, saved = artificial_attempt(monkeypatch, exits=(2, 2))
    completion = saved["host-completion.json"]
    assert result == 3 and len(calls) == 2 and completion["scientific_status"] == "PARTIAL"
    assert completion["actual_child_exit_code"] == completion["actual_independent_exit_code"] == 2
    assert completion["all_requested_checks_passed"] is False and completion["process_record_failure"] is None


@pytest.mark.parametrize("failure", ["summary", "inputs", "source", "allocation"])
def test_missing_or_changed_current_evidence_stops_before_independent(monkeypatch, failure):
    result, calls, saved = artificial_attempt(monkeypatch, failure=failure)
    completion = saved["host-completion.json"]
    assert result == 3 and len(calls) == 1 and completion["actual_independent_exit_code"] is None
    assert completion["process_record_failure"]["type"] == "RuntimeError"


def test_runtime_not_admitted_starts_no_child(monkeypatch):
    result, calls, saved = artificial_attempt(monkeypatch, failure="preflight")
    assert result == 3 and calls == [] and saved["host-completion.json"]["scientific_status"] == "NOT_RUN"
    assert saved["preflight.json"]["admitted"] is False


def test_unexpected_actual_exit_does_not_start_independent(monkeypatch):
    result, calls, saved = artificial_attempt(monkeypatch, exits=(1, 0))
    assert result == 3 and len(calls) == 1
    assert saved["host-completion.json"]["actual_child_exit_code"] == 1
