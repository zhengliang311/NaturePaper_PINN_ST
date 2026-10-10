"""Artificial current-allocation contracts; no CUDA or traffic workload."""
import importlib.util
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "neural_gpu_parent_fixture", ROOT / "scripts/remote/run_t1_neural_density_forward.py")
PARENT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PARENT)


def test_current_child_requires_both_runtime_observations_and_parent():
    observed = {"cpu_affinity": [22], "gpu_properties": [{"uuid": "artificial-device"}]}
    summary = {"runtime_before": observed, "runtime_after": observed,
               "allocation_id": "artificial-allocation", "source_commit": "artificial-source",
               "ppid": os.getpid()}
    assert PARENT.child_current(summary, observed, "artificial-allocation", "artificial-source")
    for key, wrong in (("runtime_after", None), ("allocation_id", "other"),
                       ("source_commit", "other"), ("ppid", -1)):
        assert not PARENT.child_current({**summary, key: wrong}, observed,
                                        "artificial-allocation", "artificial-source")


def test_gpu_profile_names_this_design_and_applies_deterministic_policy():
    config = json.loads(PARENT.DESIGN.read_text(encoding="utf-8"))
    profile = json.loads(PARENT.PROFILE.read_text(encoding="utf-8"))
    expected = profile["expected_runtime"]
    assert ROOT / config["runtime_profile_path"] == PARENT.PROFILE
    assert ROOT / profile["design_path"] == PARENT.DESIGN
    assert expected["cpu_affinity"] == [22]
    assert set(expected["thread_environment"]) == set(PARENT.THREAD_KEYS)
    assert expected["deterministic"] is True
    assert expected["matmul_tf32"] is expected["cudnn_tf32"] is False
    assert expected["threads"] == [1, 1]
    assert config["budget"]["neural_training_attempts"] == 1
    assert config["stopping"]["increase_budget_or_steps_to_repair_result"] is False
