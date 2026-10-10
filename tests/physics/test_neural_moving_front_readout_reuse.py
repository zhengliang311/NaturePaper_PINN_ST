"""Artificial origin-record examples; no checkpoint or traffic read locally."""
import copy
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("readout_reuse_fixture", ROOT / "scripts/remote/run_t1_neural_moving_front_readout.py")
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)


def records():
    runtime = {"artificial_runtime": 1}
    source = {"commit": entry.TRAINING_COMMIT, "dirty": False}
    pre = {"admitted": True, "source": source, "runtime": runtime, "allocation_id": "OLD"}
    host = {"source": source, "runtime": runtime, "allocation_id": "OLD", "parent_pid": 10,
        "runtime_and_source_unchanged": True, "actual_child_exit_code": 0,
        "child_runtime_and_allocation_match": [True, False], "child_inputs_unchanged": [True, True],
        "status": "FAILED_OR_INCOMPLETE", "actual_independent_exit_code": 1}
    child = {"exit_code": 0, "input_state_before": {"input": 1}, "input_state_after": {"input": 1}}
    summary = {"scientific_status": "OPTIMIZATION_COMPLETE", "completed_steps": 600, "error": None,
        "source_commit": entry.TRAINING_COMMIT, "allocation_id": "OLD", "ppid": 10,
        "runtime_before": runtime, "runtime_after": runtime}
    return [pre, host, child, summary], runtime


def test_successful_training_reused_without_relabeling_original_failed_independent():
    value, runtime = records()
    assert entry.completed_training(value, runtime, 600)
    assert value[1]["status"] == "FAILED_OR_INCOMPLETE"
    assert value[1]["actual_independent_exit_code"] == 1


def test_incomplete_training_changed_input_and_different_runtime_are_rejected():
    value, runtime = records()
    for index, key, wrong in ((2, "exit_code", 1), (2, "input_state_after", {"input": 2}),
                              (3, "completed_steps", 599), (3, "allocation_id", "WRONG"),
                              (1, "child_runtime_and_allocation_match", [False, False])):
        modified = copy.deepcopy(value)
        modified[index][key] = wrong
        assert not entry.completed_training(modified, runtime, 600)
    assert not entry.completed_training(value, {"artificial_runtime": 2}, 600)
