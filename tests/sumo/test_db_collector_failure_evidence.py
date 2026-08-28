from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
COLLECTOR_PATH = (
    REPOSITORY_ROOT / "scripts" / "sumo" / "collect_server_db_sv01_v05.py"
)


def _load_collector() -> ModuleType:
    """Load the collector without importing either server SUMO Python module."""

    missing = object()
    before = {
        name: sys.modules.get(name, missing) for name in ("sumolib", "traci")
    }
    spec = importlib.util.spec_from_file_location(
        "_test_collect_server_db_sv01_v05",
        COLLECTOR_PATH,
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    after = {
        name: sys.modules.get(name, missing) for name in ("sumolib", "traci")
    }
    assert after == before
    return module


@pytest.fixture(scope="module")
def collector() -> ModuleType:
    return _load_collector()


def _arguments(output: Path) -> argparse.Namespace:
    return argparse.Namespace(
        bundle_tar=Path("unused-fixture.tar"),
        expected_collector_sha256="a" * 64,
        expected_runtime_receipt_sha256="b" * 64,
        netconvert=Path("unused-netconvert"),
        output=output,
        role_id="GPU1",
        run_id="rta-test-run",
        source_commit="c" * 40,
        sumo=Path("unused-sumo"),
        timeout_seconds=1,
    )


def _argv(output: Path) -> list[str]:
    arguments = _arguments(output)
    return [
        "--bundle-tar",
        str(arguments.bundle_tar),
        "--output",
        str(arguments.output),
        "--role-id",
        arguments.role_id,
        "--run-id",
        arguments.run_id,
        "--source-commit",
        arguments.source_commit,
        "--expected-collector-sha256",
        arguments.expected_collector_sha256,
        "--expected-runtime-receipt-sha256",
        arguments.expected_runtime_receipt_sha256,
        "--sumo",
        str(arguments.sumo),
        "--netconvert",
        str(arguments.netconvert),
        "--timeout-seconds",
        str(arguments.timeout_seconds),
    ]


def _function_node(name: str) -> ast.FunctionDef:
    tree = ast.parse(COLLECTOR_PATH.read_text(encoding="utf-8"))
    matches = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    assert len(matches) == 1
    return matches[0]


def _json_bytes(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def test_process_start_ticks_parses_linux_field_22(
    collector: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fields = ["S", *(str(index) for index in range(1, 19)), "987654", "tail"]

    class FakeProcStat:
        def __init__(self, value: str) -> None:
            assert value == "/proc/321/stat"

        def read_text(self, *, encoding: str, errors: str) -> str:
            assert (encoding, errors) == ("ascii", "strict")
            return "321 (worker name with ) parenthesis) " + " ".join(fields)

    monkeypatch.setattr(collector, "Path", FakeProcStat)
    assert collector._process_start_ticks(321) == 987654


def test_process_id_is_bound_to_owned_pid_and_start_ticks_in_ast() -> None:
    function = _function_node("_run_case")
    assignments = [node for node in ast.walk(function) if isinstance(node, ast.Assign)]

    start_assignments = [
        node
        for node in assignments
        if any(
            isinstance(target, ast.Name) and target.id == "start_ticks"
            for target in node.targets
        )
    ]
    assert len(start_assignments) == 1
    start_call = start_assignments[0].value
    assert isinstance(start_call, ast.Call)
    assert isinstance(start_call.func, ast.Name)
    assert start_call.func.id == "_process_start_ticks"
    assert len(start_call.args) == 1
    assert ast.dump(start_call.args[0], include_attributes=False) == ast.dump(
        ast.Attribute(
            value=ast.Name(id="process", ctx=ast.Load()),
            attr="pid",
            ctx=ast.Load(),
        ),
        include_attributes=False,
    )

    identity_assignments = [
        node
        for node in assignments
        if any(
            isinstance(target, ast.Name) and target.id == "process_id"
            for target in node.targets
        )
        and isinstance(node.value, ast.JoinedStr)
    ]
    assert len(identity_assignments) == 1
    rendered = ast.unparse(identity_assignments[0].value)
    assert rendered == "f'pid-{process.pid}-start-{start_ticks}'"

    return_rows = [node for node in ast.walk(function) if isinstance(node, ast.Return)]
    assert len(return_rows) == 1
    returned = return_rows[0].value
    assert isinstance(returned, ast.Dict)
    pairs = {
        key.value: value
        for key, value in zip(returned.keys, returned.values, strict=True)
        if isinstance(key, ast.Constant) and isinstance(key.value, str)
    }
    assert isinstance(pairs["process_id"], ast.Name)
    assert pairs["process_id"].id == "process_id"


def test_failure_json_is_canonical_hashed_and_exclusive(
    collector: ModuleType,
    tmp_path: Path,
) -> None:
    output = tmp_path / "failure.json"
    arguments = _arguments(output)

    raw = collector._write_failure_evidence(
        arguments,
        collector.CollectionError("deliberate failure"),
        work_root=None,
    )
    assert output.read_bytes() == raw
    value = json.loads(raw)
    assert raw == _json_bytes(value)
    receipt_sha256 = value.pop("receipt_sha256")
    assert receipt_sha256 == hashlib.sha256(_json_bytes(value)).hexdigest()
    verified = collector._verify_failure_evidence_bytes(raw)
    assert verified["advancement_call_observation_status"] == "UNOBSERVED"
    assert verified["all_advancement_call_observations_complete"] is False
    assert verified["all_time_observations_complete"] is False
    assert verified["execute_move_called"] is None
    assert verified["simulation_step_called"] is None
    assert verified["time_zero_observation_status"] == "UNOBSERVED_OR_INCOMPLETE"
    assert verified["failure"] == {
        "failure_message": "deliberate failure",
        "failure_type": "CollectionError",
    }

    before = output.read_bytes()
    with pytest.raises(collector.CollectionError, match="already exists"):
        collector._write_failure_evidence(
            arguments,
            collector.CollectionError("must not replace"),
            work_root=None,
        )
    assert output.read_bytes() == before


def test_failure_receipt_hash_tampering_is_rejected(
    collector: ModuleType,
    tmp_path: Path,
) -> None:
    output = tmp_path / "failure.json"
    raw = collector._write_failure_evidence(
        _arguments(output),
        collector.CollectionError("original"),
        work_root=None,
    )
    value = json.loads(raw)
    value["failure"]["failure_message"] = "tampered"

    with pytest.raises(collector.CollectionError, match="receipt SHA differs"):
        collector._verify_failure_evidence_bytes(_json_bytes(value))


def test_workdir_failure_retains_empty_and_nonempty_logs_before_cleanup(
    collector: ModuleType,
    tmp_path: Path,
) -> None:
    output = tmp_path / "failure.json"
    arguments = _arguments(output)
    captured_root: Path | None = None

    with pytest.raises(collector.CollectionError, match="session failed"):
        with collector._failure_capturing_workdir(arguments) as work_root:
            captured_root = work_root
            sessions = work_root / "sessions"
            sessions.mkdir()
            (sessions / "NOMINAL-26082701.sumo.stdout").write_bytes(b"")
            (sessions / "NOMINAL-26082701.sumo.stderr").write_bytes(
                b"fatal diagnostic\x00\xff"
            )
            raise collector.CollectionError("session failed")

    assert captured_root is not None
    assert not captured_root.exists()
    value = collector._verify_failure_evidence_bytes(output.read_bytes())
    records = {row["path"]: row for row in value["retained_files"]}
    empty = records["sessions/NOMINAL-26082701.sumo.stdout"]
    nonempty = records["sessions/NOMINAL-26082701.sumo.stderr"]
    assert empty["original_byte_count"] == 0
    assert empty["original_sha256"] == hashlib.sha256(b"").hexdigest()
    assert empty["retained_prefix"] == {
        "base64": "",
        "byte_count": 0,
        "sha256": hashlib.sha256(b"").hexdigest(),
    }
    expected = b"fatal diagnostic\x00\xff"
    assert nonempty["original_byte_count"] == len(expected)
    assert nonempty["original_sha256"] == hashlib.sha256(expected).hexdigest()
    assert base64.b64decode(nonempty["retained_prefix"]["base64"], validate=True) == expected
    assert value["retention_failures"] == []


def test_main_failure_writes_canonical_summary_and_returns_two(
    collector: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "failure.json"

    def fail(_arguments: argparse.Namespace) -> bytes:
        raise collector.CollectionError("forced collection failure")

    monkeypatch.setattr(collector, "collect", fail)
    assert collector.main(_argv(output)) == 2
    captured = capfd.readouterr()
    raw = output.read_bytes()
    expected_summary = {
        "byte_count": len(raw),
        "output_name": output.name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "status": "FAIL_EVIDENCE_WRITTEN",
    }
    assert captured.out.encode("utf-8") == _json_bytes(expected_summary)
    assert captured.err == "DB-SV01 collection failed: forced collection failure\n"
    assert collector._verify_failure_evidence_bytes(raw)["status"] == "FAIL"


def test_main_does_not_replace_preexisting_target_and_returns_three(
    collector: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    output = tmp_path / "existing.json"
    sentinel = b"owner-controlled preexisting bytes\n"
    output.write_bytes(sentinel)

    def fail(_arguments: argparse.Namespace) -> bytes:
        raise collector.CollectionError("forced collection failure")

    monkeypatch.setattr(collector, "collect", fail)
    assert collector.main(_argv(output)) == 3
    captured = capfd.readouterr()
    assert captured.out == ""
    assert "failure evidence target pre-existed" in captured.err
    assert output.read_bytes() == sentinel


def test_netconvert_nonzero_retains_both_streams_before_raising(
    collector: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = tmp_path / "fixture"
    work = tmp_path / "sessions"
    root.mkdir()
    work.mkdir()
    result = SimpleNamespace(
        returncode=17,
        stdout=b"partial compiler stdout\n",
        stderr=b"fatal compiler stderr\n",
    )

    def run(*_args: Any, **_kwargs: Any) -> SimpleNamespace:
        return result

    monkeypatch.setattr(collector.subprocess, "run", run)
    with pytest.raises(collector.CollectionError, match="returned nonzero"):
        collector._compile_network(
            root,
            work,
            netconvert=Path("/attested/netconvert"),
            timeout_seconds=1,
        )
    assert (work / "netconvert.stdout.bin").read_bytes() == result.stdout
    assert (work / "netconvert.stderr.bin").read_bytes() == result.stderr


def test_netconvert_ast_persists_streams_before_nonzero_decision() -> None:
    function = _function_node("_compile_network")
    calls = [node for node in ast.walk(function) if isinstance(node, ast.Call)]
    persistence_lines = sorted(
        node.lineno
        for node in calls
        if isinstance(node.func, ast.Name) and node.func.id == "_write_log_exclusive"
        and len(node.args) == 2
        and isinstance(node.args[1], ast.Name)
        and node.args[1].id in {"stderr", "stdout"}
    )
    nonzero_raises = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Raise)
        and isinstance(node.exc, ast.Call)
        and node.exc.args
        and isinstance(node.exc.args[0], ast.Constant)
        and node.exc.args[0].value == "netconvert returned nonzero"
    ]
    assert len(persistence_lines) == 2
    assert len(nonzero_raises) == 1
    assert max(persistence_lines) < nonzero_raises[0].lineno


def test_netconvert_timeout_retains_partial_streams_before_raising(
    collector: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = tmp_path / "fixture"
    work = tmp_path / "sessions"
    root.mkdir()
    work.mkdir()
    error = subprocess.TimeoutExpired(
        cmd=["netconvert"],
        timeout=3,
        output=b"partial stdout",
        stderr=b"partial stderr",
    )

    def run(*_args: Any, **_kwargs: Any) -> SimpleNamespace:
        raise error

    monkeypatch.setattr(collector.subprocess, "run", run)
    with pytest.raises(collector.CollectionError, match="execution timed out"):
        collector._compile_network(
            root,
            work,
            netconvert=Path("/attested/netconvert"),
            timeout_seconds=3,
        )
    assert (work / "netconvert.stdout.bin").read_bytes() == b"partial stdout"
    assert (work / "netconvert.stderr.bin").read_bytes() == b"partial stderr"


def test_failure_candidate_whitelist_includes_trace_and_process_receipts(
    collector: ModuleType,
) -> None:
    accepted = {
        "sessions/NOMINAL-26082701.process-end.json",
        "sessions/NOMINAL-26082701.process-start.json",
        "sessions/NOMINAL-26082701.traci-getters.jsonl",
        "sessions/NOMINAL-26082701.traci.py",
        "sessions/NOMINAL-26082701.traci-connect.json",
        "sessions/NOMINAL-26082701.sumo.stderr",
        "sessions/NOMINAL-26082701.sumo.stdout",
    }
    assert all(collector._is_failure_evidence_candidate(path) for path in accepted)
    assert not collector._is_failure_evidence_candidate(
        "fixture/NOMINAL-26082701.process-start.json"
    )
    assert not collector._is_failure_evidence_candidate(
        "sessions/NOMINAL-26082701.process-start.json.backup"
    )


def test_failure_file_count_bound_covers_every_frozen_case_artifact(
    collector: ModuleType,
) -> None:
    per_case_candidates = 7
    compilation_candidates = 3
    required_capacity = (
        collector.MAX_CASES * per_case_candidates + compilation_candidates
    )
    assert collector.MAX_FAILURE_FILES >= required_capacity


def test_failed_session_log_observation_embeds_trace_and_process_receipts(
    collector: ModuleType,
    tmp_path: Path,
) -> None:
    case_id = "NOMINAL-26082701"
    payloads = {
        "process_end": b'{"process_return_code":1}\n',
        "process_start": b'{"process_id":"pid-7-start-11"}\n',
        "stderr": b"fatal\xff",
        "stdout": b"",
        "traci_connect": b'{"connection_succeeded":false}\n',
        "traci_bound_domain_native_trace": b"traci.simulation.getTime()\n",
        "traci_getter_trace": b'{"phase":"INTENT"}\n',
    }
    suffixes = {
        "process_end": ".process-end.json",
        "process_start": ".process-start.json",
        "stderr": ".sumo.stderr",
        "stdout": ".sumo.stdout",
        "traci_connect": ".traci-connect.json",
        "traci_bound_domain_native_trace": ".traci.py",
        "traci_getter_trace": ".traci-getters.jsonl",
    }
    for key, raw in payloads.items():
        (tmp_path / f"{case_id}{suffixes[key]}").write_bytes(raw)

    observation = collector._failed_process_log_observations(tmp_path, case_id)
    assert observation["retention_failures"] == {}
    assert set(observation["records"]) == set(payloads)
    for key, raw in payloads.items():
        record = observation["records"][key]
        assert record["byte_count"] == len(raw)
        assert record["sha256"] == hashlib.sha256(raw).hexdigest()
        assert base64.b64decode(record["base64"], validate=True) == raw


def test_main_contains_one_stdout_buffer_write_call() -> None:
    function = _function_node("main")
    stdout_writes = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "write"
        and ast.unparse(node.func.value) == "sys.stdout.buffer"
    ]
    assert len(stdout_writes) == 1
    assert ast.unparse(stdout_writes[0].args[0]) == "_canonical_json(summary)"
