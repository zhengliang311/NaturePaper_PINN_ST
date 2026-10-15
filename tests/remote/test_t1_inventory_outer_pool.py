"""Fixed pool assignment and mocked process exits; no server or physical work."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import signal
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/remote/run_t1_inventory_outer_pool.py"


@pytest.fixture
def setup_pool(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("inventory_pool_artificial", SCRIPT)
    pool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pool)
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setattr(pool, "REPO", source)
    monkeypatch.setattr(pool.platform, "system", lambda: "Linux")
    monkeypatch.setattr(pool.platform, "node", lambda: "fixture-node004")
    monkeypatch.setattr(pool.os, "sched_getaffinity", lambda _: set(range(86)), raising=False)
    monkeypatch.setattr(pool.signal, "SIGKILL", 9, raising=False)
    monkeypatch.setattr(pool, "source_state", lambda _: {"commit": "fixed", "dirty": False, "status_porcelain": ""})
    for relative in (pool.CONFIG, pool.PARENT, "runtime/node004.json", "runtime/node005.json", "runtime/node006.json"):
        path = source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
    manifest = {"scope": pool.SCOPE, "environment_group": "HPC_CPU_20261015_R2", "source_commit": "fixed",
        "source_root": str(source), "config": pool.CONFIG, "python_executable": sys.executable,
        "pool_output_root": str(tmp_path / "pools"), "entries": []}
    for i in range(256):
        node = pool.NODES[i % 3]
        run = str(tmp_path / "events" / f"OUTER_{i:04d}")
        manifest["entries"].append({"event_index": i, "event_id": f"OUTER_{i:04d}", "role": pool.ROLE,
            "run_dir": run, "origin_run_dir": run, "node": node, "cpu": i // 3,
            "runtime_profile": f"runtime/{node}.json", "parent_receipt_dir": str(tmp_path / "receipts" / f"OUTER_{i:04d}"),
            "expected_runtime": {"hostname": "fixture-" + node, "cpu_affinity": [i // 3],
                "python_executable": sys.executable, "thread_environment": {
                    "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}}})
    for i, node in enumerate(pool.NODES):
        expected = deepcopy(manifest["entries"][i]["expected_runtime"])
        expected.pop("cpu_affinity")
        (source / f"runtime/{node}.json").write_text(json.dumps({
            "design_path": pool.CONFIG, "expected_runtime": expected}), encoding="utf-8")
    return pool, manifest


def mock_processes(pool, monkeypatch, failure=None):
    calls, kills, lock = [], [], threading.Lock()

    class Process:
        def __init__(self, command):
            self.event = int(command[command.index("--event-index") + 1])
            self.pid, self.waits = 2000 + self.event, []

        def wait(self, timeout=None):
            self.waits.append(timeout)
            if self.event == 0:
                if failure == "timeout" and len(self.waits) == 1:
                    raise subprocess.TimeoutExpired("mock", timeout)
                if failure == "kill" and len(self.waits) <= 2:
                    raise subprocess.TimeoutExpired("mock", timeout)
                if failure == "timeout":
                    return -signal.SIGTERM
                if failure == "kill":
                    return -signal.SIGKILL
                if failure == "exit":
                    return 3
            return 0

    def popen(command, **kwargs):
        with lock:
            calls.append((command, kwargs))
        if failure == "launch" and command[command.index("--event-index") + 1] == "0":
            raise OSError("artificial launch failure")
        return Process(command)

    monkeypatch.setattr(pool.subprocess, "Popen", popen)
    monkeypatch.setattr(pool.os, "killpg", lambda pid, sig: kills.append((pid, sig)), raising=False)
    return calls, kills


def summary(manifest, node="node004"):
    return json.loads((Path(manifest["pool_output_root"]) / node / "pool-summary.json").read_text(encoding="utf-8"))


def test_manifest_partition_is_all_256_with_fixed_86_85_85(setup_pool):
    pool, manifest = setup_pool
    allocations = [pool.validated_entries(manifest, node, "fixed") for node in pool.NODES]
    assert list(map(len, allocations)) == [86, 85, 85]
    assert {row["event_index"] for rows in allocations for row in rows} == set(range(256))
    assert [row["cpu"] for row in allocations[0]] == list(range(86))


@pytest.mark.parametrize("field,value", [("event_index", 1), ("event_id", "OUTER_0001"), ("role", "train"),
    ("node", "node005"), ("cpu", 3), ("origin_run_dir", "/another/attempt")])
def test_invalid_or_mixed_manifest_never_dispatches(setup_pool, field, value):
    pool, manifest = setup_pool
    manifest["entries"][0][field] = value
    with pytest.raises(ValueError):
        pool.validated_entries(manifest, "node004", "fixed")


def test_missing_event_and_shared_output_are_rejected(setup_pool):
    pool, manifest = setup_pool
    missing = deepcopy(manifest)
    missing["entries"].pop()
    with pytest.raises(ValueError):
        pool.validated_entries(missing, "node004", "fixed")
    manifest["entries"][1]["parent_receipt_dir"] = manifest["entries"][0]["parent_receipt_dir"]
    with pytest.raises(ValueError):
        pool.validated_entries(manifest, "node004", "fixed")


def test_full_local_partition_runs_with_independent_sessions_and_real_exit_receipts(setup_pool, monkeypatch):
    pool, manifest = setup_pool
    calls, kills = mock_processes(pool, monkeypatch)
    assert pool.execute_pool(manifest, "node004", "fixed") == 0
    assert len(calls) == 86 and kills == []
    result = summary(manifest)
    assert result["expected_event_count"] == len(result["events"]) == 86
    assert result["all_parent_exits_zero"] is True and result["scientific_success_evaluated"] is False
    assert [row["event_index"] for row in result["events"]] == list(range(0, 256, 3))
    for command, kwargs in calls:
        index = int(command[command.index("--event-index") + 1])
        assert command[:3] == ["taskset", "-c", str(index // 3)]
        assert kwargs["start_new_session"] is True
        assert all(kwargs["env"][key] == "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))
        receipt = json.loads((Path(manifest["entries"][index]["parent_receipt_dir"]) / "parent-exit.json").read_text())
        assert receipt["parent_pid"] == 2000 + index and receipt["actual_parent_exit_code"] == 0
        assert receipt["run_dir"] == manifest["entries"][index]["origin_run_dir"]


@pytest.mark.parametrize("failure", ["exit", "launch", "timeout", "kill"])
def test_one_event_failure_is_preserved_while_other_events_finish(setup_pool, monkeypatch, failure):
    pool, manifest = setup_pool
    calls, kills = mock_processes(pool, monkeypatch, failure)
    assert pool.execute_pool(manifest, "node004", "fixed") == 2
    result = summary(manifest)
    assert len(calls) == 86
    assert all(row["actual_parent_exit_code"] == 0 for row in result["events"][1:])
    first = result["events"][0]
    if failure in ("timeout", "kill"):
        assert first["timed_out"] is True and first["status"] == "TECHNICAL_TIMEOUT"
        assert first["actual_parent_exit_code"] == (-signal.SIGKILL if failure == "kill" else -signal.SIGTERM)
        assert kills == [(2000, signal.SIGTERM)] + ([(2000, signal.SIGKILL)] if failure == "kill" else [])
    elif failure == "launch":
        assert first["actual_parent_exit_code"] is None and first["parent_pid"] is None and first["error"] is not None
    else:
        assert first["actual_parent_exit_code"] == 3 and not first["timed_out"]


@pytest.mark.parametrize("existing", ["run_dir", "parent_receipt_dir"])
def test_existing_event_or_receipt_is_not_restarted_or_overwritten(setup_pool, monkeypatch, existing):
    pool, manifest = setup_pool
    old = Path(manifest["entries"][0][existing])
    old.mkdir(parents=True)
    marker = old / "original.txt"
    marker.write_text("preserve", encoding="utf-8")
    calls, _kills = mock_processes(pool, monkeypatch)
    assert pool.execute_pool(manifest, "node004", "fixed") == 2
    assert len(calls) == 85 and marker.read_text(encoding="utf-8") == "preserve"
    assert summary(manifest)["events"][0]["status"] == "REFUSED_EXISTING_OUTPUT"
    if existing == "parent_receipt_dir":
        assert list(old.iterdir()) == [marker]


def test_wrong_hostname_or_unavailable_cpu_does_not_reduce_the_partition(setup_pool, monkeypatch):
    pool, manifest = setup_pool
    monkeypatch.setattr(pool.os, "sched_getaffinity", lambda _: {0})
    calls, _kills = mock_processes(pool, monkeypatch)
    assert pool.execute_pool(manifest, "node004", "fixed") == 2 and calls == []
    result = summary(manifest)
    assert len(result["events"]) == 86 and all(row["status"] == "PRE_RUN_REFUSED" for row in result["events"])


def test_only_matching_host_may_run_the_node_partition(setup_pool, monkeypatch):
    pool, manifest = setup_pool
    calls, _kills = mock_processes(pool, monkeypatch)
    assert pool.execute_pool(manifest, "node005", "fixed") == 2 and calls == []
    assert len(summary(manifest, "node005")["events"]) == 85


def test_manifest_profile_mismatch_starts_no_parent(setup_pool, monkeypatch):
    pool, manifest = setup_pool
    manifest["entries"][0]["expected_runtime"]["numpy_version"] = "different"
    calls, _kills = mock_processes(pool, monkeypatch)
    assert pool.execute_pool(manifest, "node004", "fixed") == 2 and calls == []
    assert "manifest runtime differs" in summary(manifest)["error"]["message"]


def test_existing_pool_directory_refuses_whole_dispatch(setup_pool, monkeypatch):
    pool, manifest = setup_pool
    output = Path(manifest["pool_output_root"]) / "node004"
    output.mkdir(parents=True)
    calls, _kills = mock_processes(pool, monkeypatch)
    with pytest.raises(FileExistsError):
        pool.execute_pool(manifest, "node004", "fixed")
    assert calls == []
