from __future__ import annotations

import ast
import hashlib
import importlib
import json
import os
import py_compile
import runpy
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
OPERATOR_PATHS = (
    ROOT / "scripts" / "sumo" / "operator_server_tls_sv01_v05.py",
    ROOT / "scripts" / "sumo" / "operator_server_db_sv01_v05.py",
)
V02_STATE_RESULT_FIELDS = {
    "state_fault_path_binding_sha256",
    "state_head_path_binding_sha256",
    "state_head_sha256",
    "state_locator_path_binding_sha256",
    "state_lock_path_binding_sha256",
    "state_root_binding_sha256",
}
EXACT_AUTHORITY_FIELDS = {
    "fault_path_binding_sha256",
    "genesis_high_water",
    "genesis_inventory_sha256",
    "head_path_binding_sha256",
    "head_sha256",
    "locator_path_binding_sha256",
    "locator_sha256",
    "lock_path_binding_sha256",
    "marker_sha256",
    "namespace_id",
    "state_root_binding_sha256",
    "high_water",
    "inventory_sha256",
    "tail_sha256",
}


def _operator(path: Path) -> dict[str, object]:
    return runpy.run_path(str(path))


@contextmanager
def _without_project_modules():
    saved = {
        name: module
        for name, module in tuple(sys.modules.items())
        if name == "cascade_pinn" or name.startswith("cascade_pinn.")
    }
    for name in saved:
        del sys.modules[name]
    try:
        yield
    finally:
        for name in tuple(sys.modules):
            if name == "cascade_pinn" or name.startswith("cascade_pinn."):
                del sys.modules[name]
        sys.modules.update(saved)


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_formal_execute_is_isolated_and_holds_authority_lock(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    execute = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "execute"
    )
    calls = [
        node
        for node in ast.walk(execute)
        if isinstance(node, ast.Call)
    ]
    attributes = {
        node.func.attr
        for node in calls
        if isinstance(node.func, ast.Attribute)
    }
    assert "_require_isolated_operator" in attributes
    authority_with = [
        node
        for node in ast.walk(execute)
        if isinstance(node, ast.With)
        and any(
            isinstance(item.context_expr, ast.Call)
            and isinstance(item.context_expr.func, ast.Attribute)
            and item.context_expr.func.attr == "_authority_kernel_lock"
            for item in node.items
        )
    ]
    assert len(authority_with) == 1
    assert "formal operator requires Python -I -S -B" in source
    assert source.index("_require_isolated_operator()") < source.index(
        "_load_state_authority("
    )


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_v02_runtime_and_source_authority_are_explicit(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    assert "EXECUTION_RESULT_SCHEMA_VERSION" in source
    for field in V02_STATE_RESULT_FIELDS:
        assert f'"{field}"' in source
    assert '"tail_sha256"' in source
    assert '"sequence_ledger_tail_sha256"' in source
    assert '"policy_binding.json"' in source
    assert "_validate_recovery_policy_binding" in source
    assert "_validate_campaign_and_ledger" in source
    assert '("ls-tree", commit, "--", relative)' in source
    assert '("cat-file", "blob", f"{commit}:{relative}")' in source
    assert "executing " in source and "differs from the HEAD blob" in source
    assert "_load_module_from_commit_bytes" in source
    assert 'source_records[RUNTIME_OPERATOR_RELATIVE_PATH]["raw"]' in source
    assert "_revalidate_repository_snapshot" in source
    assert "_revalidate_all_policy_snapshots" in source
    controls = source[
        source.index("def _revalidate_controls(") : source.index("def _run_ssh_guarded(")
    ]
    assert controls.count("_revalidate_exact_state(") == 2
    assert "_revalidate_repository_snapshot(" in controls
    assert "_revalidate_all_policy_snapshots(" in controls


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_commit_source_finder_ignores_disk_source_and_pyc(
    path: Path,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    package = tmp_path / "src" / "cascade_pinn"
    sumo = package / "sumo"
    sumo.mkdir(parents=True)
    (package / "__init__.py").write_text("ORIGIN = 'disk'\n", encoding="utf-8")
    (sumo / "__init__.py").write_text(
        "from .payload import VALUE\n",
        encoding="utf-8",
    )
    payload = sumo / "payload.py"
    payload.write_text("VALUE = 'disk-or-pyc'\n", encoding="utf-8")
    py_compile.compile(str(payload), doraise=True)
    records = {
        "src/cascade_pinn/__init__.py": {"raw": b"ORIGIN = 'commit'\n"},
        "src/cascade_pinn/sumo/__init__.py": {
            "raw": b"from .payload import VALUE\n"
        },
        "src/cascade_pinn/sumo/payload.py": {"raw": b"VALUE = 'commit'\n"},
    }
    with _without_project_modules():
        modules = operator["_import_modules_from_commit_bytes"](
            tmp_path,
            records,
            (
                "cascade_pinn",
                "cascade_pinn.sumo",
                "cascade_pinn.sumo.payload",
            ),
        )
        assert modules["cascade_pinn"].ORIGIN == "commit"
        assert modules["cascade_pinn.sumo"].VALUE == "commit"
        assert modules["cascade_pinn.sumo.payload"].VALUE == "commit"
        assert modules["cascade_pinn"].__path__ == ()
        assert modules["cascade_pinn"].__spec__.submodule_search_locations == []
        assert modules["cascade_pinn.sumo"].__path__ == ()
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module("cascade_pinn.sumo.rogue")


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_commit_source_finder_blocks_unmapped_project_import(
    path: Path,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    package = tmp_path / "src" / "cascade_pinn"
    sumo = package / "sumo"
    sumo.mkdir(parents=True)
    (sumo / "rogue.py").write_text("VALUE = 'uncontrolled'\n", encoding="utf-8")
    records = {
        "src/cascade_pinn/__init__.py": {"raw": b"ROOT = True\n"},
        "src/cascade_pinn/sumo/__init__.py": {
            "raw": b"from .rogue import VALUE\n"
        },
    }
    with _without_project_modules(), pytest.raises(
        operator["OperatorError"],
        match="failed to load",
    ):
        operator["_import_modules_from_commit_bytes"](
            tmp_path,
            records,
            ("cascade_pinn", "cascade_pinn.sumo"),
        )


@pytest.mark.parametrize("path", OPERATOR_PATHS)
@pytest.mark.parametrize("tamper", ("deployment", "bundle"))
def test_runtime_inputs_reconstruct_exact_head_deployment_before_use(
    path: Path,
    tamper: str,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    state_root = tmp_path / "state"
    runtime_dir = state_root / "runs" / "rta-controlled-run"
    runtime_dir.mkdir(parents=True)
    commit = "a" * 40
    source_records = {"controlled.py": {"raw": b"VALUE = 1\n"}}
    expected_bundle = b"exact-head-bundle"
    expected_deployment = {
        "bundle": {},
        "files": [],
        "git_commit": commit,
        "operator_controlled_sources": [],
        "run_id": runtime_dir.name,
        "schema_version": "manifest-v0.1",
    }
    observed_deployment = dict(expected_deployment)
    observed_bundle = expected_bundle
    if tamper == "deployment":
        observed_deployment["git_commit"] = "b" * 40
    else:
        observed_bundle = b"altered-head-bndl"
        assert len(observed_bundle) == len(expected_bundle)
    (runtime_dir / "deployment_manifest.json").write_bytes(
        operator["_canonical_json"](observed_deployment)
    )
    (runtime_dir / "source.tar").write_bytes(observed_bundle)
    authority = {
        "fault_path_binding_sha256": "0" * 64,
        "genesis_high_water": 0,
        "genesis_inventory_sha256": "1" * 64,
        "head_path_binding_sha256": "2" * 64,
        "head_sha256": "3" * 64,
        "high_water": 0,
        "inventory_sha256": "4" * 64,
        "locator_path_binding_sha256": "5" * 64,
        "locator_sha256": "6" * 64,
        "lock_path_binding_sha256": "7" * 64,
        "marker_sha256": "8" * 64,
        "namespace_id": "controlled-runtime",
        "state_root_binding_sha256": "9" * 64,
        "tail_sha256": "a" * 64,
    }

    class RuntimeOperator:
        @staticmethod
        def _bundle_bytes(records: dict[str, object]) -> bytes:
            assert records == source_records
            return expected_bundle

        @staticmethod
        def _deployment_manifest(
            observed_commit: str,
            observed_run_id: str,
            records: dict[str, object],
            bundle: bytes,
        ) -> dict[str, object]:
            assert observed_commit == commit
            assert observed_run_id == runtime_dir.name
            assert records == source_records
            assert bundle == expected_bundle
            return expected_deployment

    with pytest.raises(operator["OperatorError"], match="differs from current HEAD"):
        operator["_runtime_inputs"](
            runtime_dir,
            commit=commit,
            runtime_module=object(),
            runtime_operator=RuntimeOperator(),
            runtime_lock_raw=b"lock\n",
            repo=tmp_path,
            state_root=state_root,
            state_authority=authority,
            current_policy_binding={},
            source_records=source_records,
        )


def _local_bounded_runtime(
    code: str,
    bounded_process: object,
) -> SimpleNamespace:
    def no_session(*_args: object, **_kwargs: object) -> dict[str, str]:
        raise AssertionError("failed bounded transport cannot create a session")

    return SimpleNamespace(
        _client_environment=lambda: dict(os.environ),
        _new_session_id=lambda: "local-bounded-session",
        _run_bounded_process=bounded_process,
        _session_record=no_session,
        _ssh_base=lambda *_args, **_kwargs: [
            sys.executable,
            "-I",
            "-S",
            "-B",
            "-c",
            code,
        ],
        _validate_ssh_policy_once=lambda *_args, **_kwargs: {},
    )


def _local_capture_arguments(tmp_path: Path) -> dict[str, object]:
    return {
        "repo": tmp_path,
        "state_root": tmp_path / "state",
        "state_authority": {},
        "policy": {"slots": {"GPU1": {"alias": "local-child"}}},
        "effective_policy": {},
        "slot_id": "GPU1",
        "remote_command": "ignored-local-argument",
        "git_executable": tmp_path / "git",
        "commit": "a" * 40,
        "source_records": {},
    }


@pytest.mark.parametrize("path", OPERATOR_PATHS)
@pytest.mark.parametrize(
    ("descriptor", "stream_name", "expected_stage"),
    (
        (1, "stdout", "execute_ssh_stdout"),
        (2, "stderr", "execute_ssh_stderr"),
    ),
)
def test_real_local_collector_stream_flood_is_hard_bounded(
    path: Path,
    descriptor: int,
    stream_name: str,
    expected_stage: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator(path)
    runtime = runpy.run_path(
        str(ROOT / "scripts" / "sumo" / "operator_server_runtime_capture_v05.py")
    )
    limit = 4096
    code = (
        "import os\n"
        "payload=b'x'*65536\n"
        f"descriptor={descriptor}\n"
        "while True:\n"
        "    os.write(descriptor,payload)\n"
    )
    globals_dict = operator["_run_ssh_capture_guarded"].__globals__
    monkeypatch.setitem(globals_dict, "MAX_STDOUT_BYTES", limit)
    monkeypatch.setitem(globals_dict, "MAX_STDERR_BYTES", limit)
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_controls",
        lambda *_args, **_kwargs: None,
    )

    stdout, stderr, _return_code, session, errors = operator[
        "_run_ssh_capture_guarded"
    ](
        _local_bounded_runtime(code, runtime["_run_bounded_process"]),
        **_local_capture_arguments(tmp_path),
    )

    observed = stdout if stream_name == "stdout" else stderr
    assert observed is not None and len(observed) == limit
    assert session is None
    assert [stage for stage, _error in errors] == [expected_stage]


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_real_local_collector_timeout_retains_only_bounded_partial_streams(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator(path)
    runtime = runpy.run_path(
        str(ROOT / "scripts" / "sumo" / "operator_server_runtime_capture_v05.py")
    )
    real_bounded_process = runtime["_run_bounded_process"]
    code = (
        "import sys,time\n"
        "sys.stdout.buffer.write(b'partial-out')\n"
        "sys.stdout.buffer.flush()\n"
        "sys.stderr.buffer.write(b'partial-err')\n"
        "sys.stderr.buffer.flush()\n"
        "time.sleep(10)\n"
    )

    def short_timeout(command: object, **kwargs: object) -> object:
        kwargs["timeout_seconds"] = 0.2
        return real_bounded_process(command, **kwargs)

    globals_dict = operator["_run_ssh_capture_guarded"].__globals__
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_controls",
        lambda *_args, **_kwargs: None,
    )
    stdout, stderr, _return_code, session, errors = operator[
        "_run_ssh_capture_guarded"
    ](
        _local_bounded_runtime(code, short_timeout),
        **_local_capture_arguments(tmp_path),
    )

    assert stdout == b"partial-out"
    assert stderr == b"partial-err"
    assert session is None
    assert [stage for stage, _error in errors] == ["execute_ssh_timeout"]


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_real_local_scp_stdout_flood_is_killed_at_zero_byte_cap(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator(path)
    runtime = runpy.run_path(
        str(ROOT / "scripts" / "sumo" / "operator_server_runtime_capture_v05.py")
    )
    calls: list[dict[str, object]] = []
    real_bounded_process = runtime["_run_bounded_process"]
    code = (
        "import os\n"
        "payload=b'x'*65536\n"
        "while True:\n"
        "    os.write(1,payload)\n"
    )

    def observed_bounded_process(command: object, **kwargs: object) -> object:
        calls.append(dict(kwargs))
        return real_bounded_process(command, **kwargs)

    globals_dict = operator["_scp"].__globals__
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_controls",
        lambda *_args, **_kwargs: None,
    )
    source = tmp_path / "controlled-upload.bin"
    source.write_bytes(b"controlled\n")

    with pytest.raises(operator["OperatorError"], match="did not complete"):
        operator["_scp"](
            _local_bounded_runtime(code, observed_bounded_process),
            repo=tmp_path,
            state_root=tmp_path / "state",
            state_authority={},
            policy={"slots": {"GPU1": {"alias": "local-child"}}},
            git_executable=tmp_path / "git",
            commit="a" * 40,
            source_records={},
            slot_id="GPU1",
            sources=(source,),
            remote_destination="ignored-local-destination",
        )

    assert len(calls) == 1
    assert calls[0]["stdout_limit"] == 0
    assert calls[0]["stderr_limit"] == operator["MAX_STDERR_BYTES"]


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_scp_and_collector_capture_use_only_bounded_processes(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    scp = source[source.index("def _scp(") : source.index("def _run_ssh_capture_guarded(")]
    capture = source[
        source.index("def _run_ssh_capture_guarded(") : source.index("def _remote_role(")
    ]
    for block in (scp, capture):
        assert "runtime_operator._run_bounded_process(" in block
        assert "subprocess.run(" not in block
        assert "stdout=subprocess.PIPE" not in block
        assert "stderr=subprocess.PIPE" not in block
    assert "stdout_limit=0" in scp
    assert "stdout_limit=MAX_STDOUT_BYTES" in capture


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_remote_failure_evidence_is_retrieved_before_rejection(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    remote = source[
        source.index("def _remote_role(") : source.index("def _write_durable(")
    ]
    assert '"FAIL_EVIDENCE_WRITTEN"' in remote
    assert "2>" in remote and "$STDERR" in remote
    assert "rc=$?" in remote
    assert "set -eu" in remote
    assert "PRESENCEFILE" in remote and "output_presence" in remote
    assert "tmp.$$" in remote and "/bin/mv" in remote
    assert "exit 0" in remote
    assert "failure_dir /" in remote
    assert "collector.stderr" in remote
    assert "collector.rc" in remote
    assert "FAIL_EVIDENCE_PERSISTED" in remote
    persisted = remote.index("FAIL_EVIDENCE_PERSISTED")
    rejected = remote.index("collector wrote failure evidence")
    assert persisted < rejected
    assert "collector_return_code" in remote
    assert "collector_stderr" in remote
    assert "_durable_existing_bytes(" in remote


@pytest.mark.parametrize(
    ("path", "kind"),
    ((OPERATOR_PATHS[0], "tls"), (OPERATOR_PATHS[1], "db")),
)
def test_remote_failure_branch_persists_artifacts_before_throwing(
    path: Path,
    kind: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator(path)
    globals_dict = operator["_remote_role"].__globals__
    evidence = b"canonical failure evidence\n"
    output_name = (
        "tls_sv01_evidence.tar" if kind == "tls" else "db_sv01_receipt.json"
    )
    summary = {
        "byte_count": len(evidence),
        "output_name": output_name,
        "sha256": hashlib.sha256(evidence).hexdigest(),
        "status": "FAIL_EVIDENCE_WRITTEN",
    }
    summary_raw = operator["_canonical_json"](summary)
    ssh_calls = 0
    transfers: list[str] = []

    def fake_ssh(*_args: object, **_kwargs: object) -> tuple[bytes, dict[str, str]]:
        nonlocal ssh_calls
        ssh_calls += 1
        if ssh_calls == 1:
            return b"", {"stage": "bootstrap"}
        return summary_raw, {"stage": "execute"}

    def fake_capture(
        *_args: object, **_kwargs: object
    ) -> tuple[
        bytes,
        bytes,
        int,
        dict[str, str],
        list[tuple[str, Exception]],
    ]:
        return (
            summary_raw,
            b"strict ssh transcript\n",
            0,
            {"stage": "execute"},
            [],
        )

    def fake_scp(*_args: object, **kwargs: object) -> dict[str, str]:
        sources = kwargs.get("sources")
        if sources is not None:
            transfers.append("upload")
            return {"stage": "upload"}
        remote_source = str(kwargs["remote_source"])
        destination = Path(kwargs["local_destination"])
        if remote_source.endswith("collector.rc"):
            raw = b"2\n"
            stage = "rc"
        elif remote_source.endswith("output_presence.txt"):
            raw = b"1\n"
            stage = "presence"
        elif remote_source.endswith("collector.stderr"):
            raw = b"controlled diagnostic\n"
            stage = "stderr"
        else:
            raw = evidence
            stage = "evidence"
        destination.write_bytes(raw)
        transfers.append(stage)
        return {"stage": stage}

    monkeypatch.setitem(globals_dict, "_run_ssh_guarded", fake_ssh)
    monkeypatch.setitem(globals_dict, "_run_ssh_capture_guarded", fake_capture)
    monkeypatch.setitem(globals_dict, "_scp", fake_scp)
    monkeypatch.setitem(
        globals_dict, "_revalidate_controls", lambda *_args, **_kwargs: None
    )
    monkeypatch.setitem(
        globals_dict, "_revalidate_exact_state", lambda *_args, **_kwargs: {}
    )
    role_id = operator["REFERENCE_ROLE_ID"]
    runtime_receipt = {
        "artifact_evidence": [
            {"component_id": component, "realpath": f"/controlled/{component.lower()}"}
            for component in ("PYTHON", "SUMO", "NETCONVERT")
        ],
        "environment": {
            "path_raw": "/controlled/bin",
            "pythonpath_raw": "/controlled/tools",
            "sumo_home_raw": "/controlled/sumo",
        },
    }
    failures = tmp_path / "attempts" / "failures"
    failures.mkdir(parents=True)
    common = {
        "repo": ROOT,
        "state_root": tmp_path / "state",
        "state_authority": {},
        "policy": {
            "slots": {
                "GPU1": {"alias": "gpu1"},
                "GPU2": {"alias": "gpu2"},
            }
        },
        "effective_policy": {},
        "run_id": "failure-run",
        "commit": "a" * 40,
        "role_id": role_id,
        "collector_path": tmp_path / "collector.py",
        "runtime_receipt": runtime_receipt,
        "failure_dir": failures,
        "git_executable": tmp_path / "git",
        "source_records": {},
    }
    if kind == "tls":
        arguments = {
            **common,
            "input_path": tmp_path / "input.tar",
            "input_raw": b"input",
            "collector_raw": b"collector",
            "runtime_receipt_raw": b"runtime",
            "local_evidence": tmp_path / "attempts" / "success.tar",
        }
    else:
        arguments = {
            **common,
            "fixture_tar": tmp_path / "fixture.tar",
            "collector_source_sha256": "b" * 64,
            "runtime_receipt_sha256": "c" * 64,
            "local_receipt": tmp_path / "attempts" / "success.json",
        }
    with pytest.raises(operator["OperatorError"], match="wrote failure evidence"):
        operator["_remote_role"](SimpleNamespace(), **arguments)
    assert transfers == ["upload", "rc", "presence", "stderr", "evidence"]
    manifest_path = failures / f"{role_id}.failure.json"
    manifest = json.loads(manifest_path.read_bytes())
    assert manifest["status"] == "FAIL_EVIDENCE_PERSISTED"
    assert manifest["collector_return_code"] == 2
    assert manifest["evidence_sha256"] == hashlib.sha256(evidence).hexdigest()
    assert (failures / f"{role_id}.collector.stderr").read_bytes() == (
        b"controlled diagnostic\n"
    )


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_plan_defaults_use_trusted_state_and_execute_requires_policy(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator(path)
    trusted = Path("X:/authority-base")

    class RuntimeOperator:
        @staticmethod
        def _trusted_platform_state_base() -> Path:
            return trusted

        @staticmethod
        def _default_state_root() -> Path:
            return trusted / "NaturePaper_PINN_ST" / "runtime-attestation-v05"

    runtime = RuntimeOperator()
    assert operator["_default_state_root"](runtime) == (
        trusted / "NaturePaper_PINN_ST" / "runtime-attestation-v05"
    )
    parser = operator["_parser"]()
    arguments = parser.parse_args(["plan", "--runtime-run-dir", "unused"])
    assert arguments.state_root is None
    assert arguments.ssh_policy_manifest is None
    source = path.read_text(encoding="utf-8")
    default_source = source[
        source.index("def _default_state_root(") : source.index("def execute(")
    ]
    assert "Path.home" not in default_source
    assert "LOCALAPPDATA" not in default_source
    assert "operator-private-" not in source

    flags = SimpleNamespace(
        dont_write_bytecode=1,
        isolated=1,
        no_site=1,
        safe_path=True,
    )
    monkeypatch.setitem(
        operator["execute"].__globals__,
        "sys",
        SimpleNamespace(flags=flags, executable=os.path.abspath(sys.executable)),
    )
    with pytest.raises(
        operator["OperatorError"],
        match="requires explicit --ssh-policy-manifest",
    ):
        operator["execute"](
            SimpleNamespace(repo=tmp_path, ssh_policy_manifest=None)
        )


@pytest.mark.parametrize("path", OPERATOR_PATHS)
@pytest.mark.parametrize("field", sorted(EXACT_AUTHORITY_FIELDS))
def test_every_authority_field_mutation_is_rejected(path: Path, field: str) -> None:
    operator = _operator(path)
    expected = {
        name: (7 if name.endswith("high_water") or name == "high_water" else name)
        for name in EXACT_AUTHORITY_FIELDS
    }
    changed = dict(expected)
    changed[field] = 8 if type(changed[field]) is int else f"changed-{field}"

    class RuntimeOperator:
        @staticmethod
        def _revalidate_state_authority(
            _repo: Path,
            _state_root: Path,
            _expected: dict[str, object],
        ) -> dict[str, object]:
            return changed

    with pytest.raises(operator["OperatorError"]):
        operator["_revalidate_exact_state"](
            RuntimeOperator(),
            repo=ROOT,
            state_root=ROOT.parent,
            expected=expected,
        )


def _run_git(git: str, repo: Path, *arguments: str) -> None:
    result = subprocess.run(
        [git, "-C", str(repo), *arguments],
        check=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr.decode("utf-8", errors="replace"))


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_commit_blob_snapshot_rejects_worktree_mutation(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    git = shutil.which("git")
    if git is None:
        pytest.skip("Git is unavailable")
    for name in tuple(os.environ):
        if name.upper().startswith("GIT_"):
            monkeypatch.delenv(name, raising=False)
    operator = _operator(path)
    repository = tmp_path / "repo"
    repository.mkdir()
    operator_relative = "operator.py"
    controlled_relative = "core.py"
    (repository / operator_relative).write_bytes(b"print('operator')\n")
    (repository / controlled_relative).write_bytes(b"VALUE = 1\n")
    _run_git(git, repository, "init")
    _run_git(git, repository, "add", "--", operator_relative, controlled_relative)
    _run_git(
        git,
        repository,
        "-c",
        "user.name=Codex Test",
        "-c",
        "user.email=codex@example.invalid",
        "commit",
        "-m",
        "snapshot",
    )
    globals_dict = operator["_repository_snapshot"].__globals__
    monkeypatch.setitem(globals_dict, "OPERATOR_RELATIVE_PATH", operator_relative)
    monkeypatch.setitem(
        globals_dict,
        "CONTROLLED_SOURCE_PATHS",
        (operator_relative, controlled_relative),
    )
    monkeypatch.setitem(globals_dict, "__file__", str(repository / operator_relative))
    commit, records = operator["_repository_snapshot"](repository, Path(git))
    assert records[controlled_relative]["raw"] == b"VALUE = 1\n"
    (repository / controlled_relative).write_bytes(b"VALUE = 2\n")
    with pytest.raises(operator["OperatorError"]):
        operator["_revalidate_repository_snapshot"](
            repository,
            Path(git),
            commit,
            records,
        )


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_execute_lock_fake_covers_entire_locked_body(
    path: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    operator = _operator(path)
    globals_dict = operator["execute"].__globals__
    events: list[str] = []
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    trusted = tmp_path / "trusted"
    git = tmp_path / "git"
    git.write_bytes(b"git")

    @contextmanager
    def lock(_repo: Path):
        events.append("enter")
        try:
            yield SimpleNamespace()
        finally:
            events.append("exit")

    class RuntimeOperator:
        @staticmethod
        def _require_isolated_operator() -> None:
            events.append("isolated")

        @staticmethod
        def _trusted_platform_state_base() -> Path:
            return trusted

        @staticmethod
        def _load_ssh_policy(_repo: Path, _manifest: Path) -> dict[str, object]:
            events.append("policy")
            return {"clients": {"git": {"path": git}}}

        _authority_kernel_lock = staticmethod(lock)

    monkeypatch.setitem(
        globals_dict,
        "sys",
        SimpleNamespace(
            executable=str(tmp_path / "python"),
            flags=SimpleNamespace(
                isolated=1,
                no_site=1,
                dont_write_bytecode=1,
                safe_path=True,
            ),
        ),
    )
    monkeypatch.setitem(
        globals_dict, "_bootstrap_trusted_platform_state_base", lambda: trusted
    )
    monkeypatch.setitem(
        globals_dict, "_bootstrap_git_executable", lambda *_args: git
    )
    runtime_relative = globals_dict["RUNTIME_OPERATOR_RELATIVE_PATH"]
    monkeypatch.setitem(
        globals_dict,
        "_repository_snapshot",
        lambda *_args: ("a" * 40, {runtime_relative: {"raw": b""}}),
    )
    monkeypatch.setitem(
        globals_dict, "_revalidate_repository_snapshot", lambda *_args: None
    )
    monkeypatch.setitem(
        globals_dict,
        "_load_module_from_commit_bytes",
        lambda *_args: RuntimeOperator(),
    )

    def locked_body(*_args: object, **_kwargs: object) -> dict[str, str]:
        events.append("body")
        return {"status": "PASS"}

    monkeypatch.setitem(globals_dict, "_execute_locked", locked_body)
    arguments = SimpleNamespace(
        repo=repo,
        ssh_policy_manifest=tmp_path / "policy.json",
        state_root=tmp_path / "state",
    )
    assert operator["execute"](arguments) == {"status": "PASS"}
    assert events == ["isolated", "policy", "enter", "body", "exit"]
