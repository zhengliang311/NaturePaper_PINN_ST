from __future__ import annotations

import argparse
import ast
import base64
import copy
import hashlib
import io
import json
import runpy
import stat
import tarfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import cascade_pinn.sumo.tls_sv01 as tls_model
import cascade_pinn.sumo.tls_sv01_server_v05 as tls_server
from cascade_pinn.sumo.toy_assets import original_two_corridor_asset_bytes


ROOT = Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "scripts" / "sumo" / "collect_server_runtime_attestation_v05.py"
DB = ROOT / "scripts" / "sumo" / "collect_server_db_sv01_v05.py"
TLS = ROOT / "scripts" / "sumo" / "collect_server_tls_sv01_v05.py"
COLLECTORS = (DB, TLS)


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _function(path: Path, name: str) -> ast.FunctionDef:
    return next(
        node
        for node in _tree(path).body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _canonical_json(value: object) -> bytes:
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


def _tar_bytes(
    *,
    name: str,
    payload: bytes,
    mode: int,
    uid: int = 0,
    gid: int = 0,
    uname: str = "",
    gname: str = "",
    mtime: int = 0,
) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        info = tarfile.TarInfo(name)
        info.size = len(payload)
        info.mode = mode
        info.uid = uid
        info.gid = gid
        info.uname = uname
        info.gname = gname
        info.mtime = mtime
        archive.addfile(info, io.BytesIO(payload))
    return output.getvalue()


def _runtime_value() -> tuple[dict[str, Any], dict[str, Any]]:
    tree_specs = (
        ("TRACI_PYTHON_SOURCE", ".py", "/runtime/traci", "traci-tree"),
        ("SUMOLIB_PYTHON_SOURCE", ".py", "/runtime/sumolib", "sumolib-tree"),
        ("SUMO_XML_SCHEMA", ".xsd", "/runtime/xsd", "xsd-tree"),
        ("SUMO_TYPEMAP", ".xml", "/runtime/typemap", "typemap-tree"),
    )
    trees = []
    for index, (kind, suffix, path, summary_id) in enumerate(tree_specs, start=1):
        digest = f"{index}" * 64
        trees.append(
            {
                "contract_logical_path": path,
                "file_count": index,
                "final_file_count": index,
                "final_realpath": path,
                "final_total_bytes": index * 10,
                "final_tree_sha256": digest,
                "include_suffixes": [suffix],
                "logical_path": path,
                "path_id": f"path-{index}",
                "realpath": path,
                "total_bytes": index * 10,
                "tree_kind": kind,
                "tree_sha256": digest,
                "tree_summary_id": summary_id,
            }
        )
    imports = []
    modules: dict[str, Any] = {}
    for index, (module, root, summary_id) in enumerate(
        (
            ("traci", "/runtime/traci", "traci-tree"),
            ("sumolib", "/runtime/sumolib", "sumolib-tree"),
        ),
        start=1,
    ):
        path = f"{root}/__init__.py"
        digest = f"{index + 4}" * 64
        imports.append(
            {
                "final_origin_byte_count": index * 100,
                "final_origin_realpath": path,
                "final_origin_sha256": digest,
                "module": module,
                "origin_byte_count": index * 100,
                "origin_logical_path": path,
                "origin_realpath": path,
                "origin_sha256": digest,
                "relative_path": "__init__.py",
                "tree_summary_id": summary_id,
            }
        )
        modules[module] = SimpleNamespace(__file__=path)
    return {"import_evidence": imports, "tree_evidence": trees}, modules


def _install_fake_runtime_measurements(
    monkeypatch: pytest.MonkeyPatch,
    namespace: dict[str, Any],
    runtime: dict[str, Any],
) -> None:
    globals_map = namespace["_runtime_guard"].__globals__

    def fake_tree_summary(**kwargs: Any) -> dict[str, Any]:
        expected = kwargs["expected"]
        return {
            key: expected[key]
            for key in (
                "contract_logical_path",
                "file_count",
                "include_suffixes",
                "logical_path",
                "path_id",
                "realpath",
                "total_bytes",
                "tree_kind",
                "tree_sha256",
                "tree_summary_id",
            )
        }

    origin_by_path = {
        row["origin_realpath"]: (row["origin_byte_count"], row["origin_sha256"])
        for row in runtime["import_evidence"]
    }
    monkeypatch.setitem(globals_map, "_tree_summary", fake_tree_summary)
    monkeypatch.setitem(globals_map, "_absolute_logical", lambda path, _name: path)
    monkeypatch.setitem(globals_map, "_safe_relative", lambda value: value)
    monkeypatch.setitem(globals_map, "_sha_file", lambda path: origin_by_path[path])
    monkeypatch.setattr("os.path.islink", lambda _path: False)
    monkeypatch.setattr("os.path.realpath", lambda path: path)
    monkeypatch.setattr("os.lstat", lambda _path: SimpleNamespace(st_mode=stat.S_IFREG))


def test_tree_summary_algorithm_is_exact_runtime_collector_ast() -> None:
    reference = {
        name: ast.dump(_function(RUNTIME, name), include_attributes=False)
        for name in ("_absolute_logical", "_sha_file", "_safe_relative", "_tree_summary")
    }
    for collector in COLLECTORS:
        for name, expected in reference.items():
            assert ast.dump(_function(collector, name), include_attributes=False) == expected


@pytest.mark.parametrize("collector", COLLECTORS)
def test_runtime_guard_rejects_tree_and_import_mutations(
    collector: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace = runpy.run_path(str(collector))
    runtime, modules = _runtime_value()
    _install_fake_runtime_measurements(monkeypatch, namespace, runtime)
    baseline = namespace["_runtime_guard"](runtime, modules)
    assert set(baseline["imports"]) == {"traci", "sumolib"}
    assert len(baseline["trees"]) == 4

    mutations: list[dict[str, Any]] = []
    missing_tree = copy.deepcopy(runtime)
    missing_tree["tree_evidence"].pop()
    mutations.append(missing_tree)
    swapped_trees = copy.deepcopy(runtime)
    swapped_trees["tree_evidence"][0], swapped_trees["tree_evidence"][1] = (
        swapped_trees["tree_evidence"][1],
        swapped_trees["tree_evidence"][0],
    )
    mutations.append(swapped_trees)
    final_tree_drift = copy.deepcopy(runtime)
    final_tree_drift["tree_evidence"][2]["final_tree_sha256"] = "f" * 64
    mutations.append(final_tree_drift)
    suffix_drift = copy.deepcopy(runtime)
    suffix_drift["tree_evidence"][3]["include_suffixes"] = [".xsd"]
    mutations.append(suffix_drift)
    missing_import = copy.deepcopy(runtime)
    missing_import["import_evidence"].pop()
    mutations.append(missing_import)
    swapped_imports = copy.deepcopy(runtime)
    swapped_imports["import_evidence"].reverse()
    mutations.append(swapped_imports)
    final_import_drift = copy.deepcopy(runtime)
    final_import_drift["import_evidence"][1]["final_origin_sha256"] = "f" * 64
    mutations.append(final_import_drift)
    origin_escape = copy.deepcopy(runtime)
    origin_escape["import_evidence"][0]["origin_logical_path"] = "/outside/__init__.py"
    mutations.append(origin_escape)

    for mutation in mutations:
        with pytest.raises(namespace["CollectionError"]):
            namespace["_runtime_guard"](mutation, modules)


def test_collect_call_order_brackets_all_subprocess_and_sessions() -> None:
    for collector, session_name in ((DB, "_run_case"), (TLS, "_run_session")):
        collect = _function(collector, "collect")
        calls = [node for node in ast.walk(collect) if isinstance(node, ast.Call)]
        guards = sorted(node.lineno for node in calls if _call_name(node) == "_runtime_guard")
        compiles = sorted(
            node.lineno for node in calls if _call_name(node) == "_compile_network"
        )
        sessions = sorted(node.lineno for node in calls if _call_name(node) == session_name)
        assert len(guards) == 2
        assert compiles and sessions
        assert guards[0] < compiles[0] < sessions[0] <= sessions[-1] < guards[1]


def test_owned_process_connect_and_retry_stream_isolation_ast() -> None:
    for collector, function_name in ((DB, "_run_case"), (TLS, "_run_session")):
        function = _function(collector, function_name)
        calls = [node for node in ast.walk(function) if isinstance(node, ast.Call)]
        connect = next(
            node
            for node in calls
            if isinstance(node.func, ast.Attribute)
            and node.func.attr == "connect"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "traci"
        )
        keywords = {item.arg: item.value for item in connect.keywords}
        assert isinstance(keywords.get("proc"), ast.Name)
        assert keywords["proc"].id == "process"
        call_names = [_call_name(node) for node in calls]
        assert "redirect_stdout" in call_names
        assert "redirect_stderr" in call_names
        assert call_names.count("poll") >= 2


@pytest.mark.parametrize("collector", COLLECTORS)
def test_connect_diagnostics_and_combined_stdout_are_byte_bound(collector: Path) -> None:
    namespace = runpy.run_path(str(collector))
    process = SimpleNamespace(pid=12345)
    diagnostic_raw = namespace["_connect_diagnostics_bytes"](
        process=process,
        retry_stdout="retry one\n",
        retry_stderr="diagnostic two\n",
        succeeded=True,
    )
    diagnostic = json.loads(diagnostic_raw)
    assert diagnostic["proc_argument_bound"] is True
    assert diagnostic["connection_succeeded"] is True
    assert diagnostic_raw == _canonical_json(diagnostic)
    for key, raw in (
        ("retry_stdout", b"retry one\n"),
        ("retry_stderr", b"diagnostic two\n"),
    ):
        record = diagnostic[key]
        assert record["byte_count"] == len(raw)
        assert record["sha256"] == hashlib.sha256(raw).hexdigest()
        assert base64.b64decode(record["base64"], validate=True) == raw

    sumo_stdout = b"SUMO-owned stdout\n"
    combined_raw = namespace["_combined_stdout_evidence"](
        sumo_stdout,
        diagnostic_raw,
    )
    combined = json.loads(combined_raw)
    assert combined_raw == _canonical_json(combined)
    assert base64.b64decode(
        combined["sumo_process_stdout"]["base64"], validate=True
    ) == sumo_stdout
    assert base64.b64decode(
        combined["traci_connect_diagnostics"]["base64"], validate=True
    ) == diagnostic_raw


@pytest.mark.parametrize(
    ("collector", "member_name", "mode", "reader_name"),
    (
        (DB, "fixture_manifest.json", 0o644, "_safe_extract"),
        (TLS, "input.json", 0o600, "_read_input_tar"),
    ),
)
def test_tar_parser_rejects_nonzero_tail_and_metadata_drift(
    collector: Path,
    member_name: str,
    mode: int,
    reader_name: str,
    tmp_path: Path,
) -> None:
    namespace = runpy.run_path(str(collector))
    canonical = _tar_bytes(name=member_name, payload=b"{}\n", mode=mode)

    def parse(raw: bytes, index: int) -> object:
        archive_path = tmp_path / f"archive-{index}.tar"
        archive_path.write_bytes(raw)
        if reader_name == "_safe_extract":
            target = tmp_path / f"extract-{index}"
            target.mkdir()
            return namespace[reader_name](archive_path, target)
        return namespace[reader_name](archive_path)

    assert parse(canonical, 0)
    nonzero_tail = bytearray(canonical)
    nonzero_tail[-1] = 1
    mutations = [
        bytes(nonzero_tail),
        _tar_bytes(name=member_name, payload=b"{}\n", mode=mode, uname="root"),
        _tar_bytes(name=member_name, payload=b"{}\n", mode=mode, gname="root"),
        _tar_bytes(name=member_name, payload=b"{}\n", mode=mode, uid=1),
        _tar_bytes(name=member_name, payload=b"{}\n", mode=mode, gid=1),
        _tar_bytes(name=member_name, payload=b"{}\n", mode=mode, mtime=1),
        _tar_bytes(name=member_name, payload=b"{}\n", mode=mode ^ 0o111),
    ]
    for index, raw in enumerate(mutations, start=1):
        with pytest.raises(namespace["CollectionError"]):
            parse(raw, index)


def test_tar_tail_and_metadata_checks_are_present_in_both_collectors_ast() -> None:
    reference = ast.dump(_function(DB, "_validate_tar_tail"), include_attributes=False)
    assert ast.dump(_function(TLS, "_validate_tar_tail"), include_attributes=False) == reference
    for collector in COLLECTORS:
        source = collector.read_text(encoding="utf-8")
        for token in (
            "member.uname",
            "member.gname",
            "member.pax_headers",
            "member.devmajor",
            "member.devminor",
            "member.linkname",
        ):
            assert token in source


def test_main_stdout_has_only_one_canonical_summary_write() -> None:
    for collector in COLLECTORS:
        main = _function(collector, "main")
        stdout_writes = [
            node
            for node in ast.walk(main)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "write"
            and isinstance(node.func.value, ast.Attribute)
            and node.func.value.attr == "buffer"
            and isinstance(node.func.value.value, ast.Attribute)
            and node.func.value.value.attr == "stdout"
        ]
        assert len(stdout_writes) == 1


def _tls_failure_arguments(tmp_path: Path) -> SimpleNamespace:
    return SimpleNamespace(
        expected_collector_sha256="b" * 64,
        expected_input_bundle_sha256="c" * 64,
        expected_runtime_receipt_sha256="d" * 64,
        input_bundle=tmp_path / "input.tar",
        output=tmp_path / "failure.tar",
        role_id="GPU1",
        run_id="tls-failure-run-1",
        source_commit="a" * 40,
    )


def test_tls_failure_archive_is_canonical_bounded_and_non_overwriting(
    tmp_path: Path,
) -> None:
    namespace = runpy.run_path(str(TLS))
    arguments = _tls_failure_arguments(tmp_path)
    root = tmp_path / "work"
    compile_root = root / "compile_work" / "OFFSET_0"
    compile_root.mkdir(parents=True)
    oversized_stdout = b"x" * (namespace["MAX_FAILURE_FILE_BYTES"] + 17)
    (compile_root / "netconvert_stdout.bin").write_bytes(oversized_stdout)
    (compile_root / "netconvert_stderr.bin").write_bytes(b"compile warning\n")
    compile_artifacts = {
        "netconvert_native.net.xml": b"<net><tlLogic/></net>\n",
        "original_two_corridor.net.xml": b"<net><tlLogic selected=\"true\"/></net>\n",
        "selected_program.tll.xml": b"<tlLogics/>\n",
    }
    for name, payload in compile_artifacts.items():
        (compile_root / name).write_bytes(payload)
    session_root = (
        root
        / "session_work"
        / "OFFSET_0--EVENT"
    )
    (session_root / "core_evidence").mkdir(parents=True)
    (session_root / "sumo_stdout.bin").write_bytes(b"SUMO output\n")
    (session_root / "sumo_stderr.bin").write_bytes(b"SUMO error\n")
    diagnostics = _canonical_json({"connection_succeeded": False})
    (session_root / "traci_connect_diagnostics.json").write_bytes(diagnostics)
    process_id = "pid-4321-start-987654"
    transient_records = {
        "transient_connection_receipt.json": _canonical_json(
            {"connection_id": "connection-test", "process_id": process_id}
        ),
        "transient_launch_receipt.json": _canonical_json(
            {"launch_id": "launch-test", "process_id": process_id}
        ),
        "transient_process_end.json": _canonical_json(
            {"process_id": process_id, "process_return_code": 1}
        ),
        "transient_process_start.json": _canonical_json(
            {
                "owned_process_pid": 4321,
                "process_id": process_id,
                "process_start_ticks": 987654,
            }
        ),
        "transient_sumo_command.json": _canonical_json(
            {"program_id": "OFFSET_0", "simulation_step_budget": 0}
        ),
    }
    for name, payload in transient_records.items():
        (session_root / name).write_bytes(payload)
    core_failure = _canonical_json({"gate_status": "FAIL"})
    (session_root / "core_evidence" / "tls_sv01_session.json").write_bytes(
        core_failure
    )
    observed = {
        "collector_source_sha256": "1" * 64,
        "input_bundle_sha256": "2" * 64,
        "runtime_receipt_sha256": "3" * 64,
    }
    raw = namespace["_write_failure_archive"](
        arguments,
        namespace["CollectionError"]("synthetic compile failure"),
        failure_stage="network_compile",
        root=root,
        observed_digests=observed,
    )
    assert arguments.output.read_bytes() == raw
    assert len(raw) <= namespace["MAX_ARCHIVE_BYTES"]
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        members = archive.getmembers()
        assert [member.name for member in members] == sorted(
            member.name for member in members
        )
        assert archive.pax_headers == {}
        for member in members:
            assert member.isfile()
            assert member.type == tarfile.REGTYPE
            assert member.mode == 0o600
            assert member.uid == member.gid == 0
            assert member.uname == member.gname == ""
            assert member.mtime == 0
            assert member.linkname == ""
            assert member.devmajor == member.devminor == 0
            assert member.pax_headers == {}
        files = {
            member.name: archive.extractfile(member).read()
            for member in members
        }
    data_end = max(
        member.offset_data
        + ((member.size + tarfile.BLOCKSIZE - 1) // tarfile.BLOCKSIZE)
        * tarfile.BLOCKSIZE
        for member in members
    )
    assert raw[data_end : data_end + (2 * tarfile.BLOCKSIZE)] == b"\0" * (
        2 * tarfile.BLOCKSIZE
    )
    assert not any(raw[data_end + (2 * tarfile.BLOCKSIZE) :])
    receipt_raw = files["failure_receipt.json"]
    receipt = json.loads(receipt_raw)
    assert receipt_raw == _canonical_json(receipt)
    assert receipt["schema_version"] == namespace["FAILURE_SCHEMA_VERSION"]
    assert receipt["role_id"] == "GPU1"
    assert receipt["run_id"] == "tls-failure-run-1"
    assert receipt["source_commit"] == "a" * 40
    assert receipt["failure_type"] == "CollectionError"
    assert receipt["failure_message"] == "synthetic compile failure"
    assert receipt["failure_stage"] == "network_compile"
    assert receipt["simulation_step_budget"] == 0
    assert receipt["simulation_step_called"] is False
    assert receipt["traci_load_budget"] == 0
    assert receipt["traci_load_called"] is False
    assert receipt["zero_step_contract"] is True
    assert receipt["research_execution_authorized"] is False
    assert receipt["observed_digests"] == observed
    records = {item["path"]: item for item in receipt["retained_file_records"]}
    stdout_path = "failure_evidence/compile/OFFSET_0/netconvert_stdout.bin"
    assert records[stdout_path]["source_byte_count"] == len(oversized_stdout)
    assert records[stdout_path]["retained_byte_count"] == namespace[
        "MAX_FAILURE_FILE_BYTES"
    ]
    assert records[stdout_path]["truncated"] is True
    assert files[stdout_path] == oversized_stdout[: namespace["MAX_FAILURE_FILE_BYTES"]]
    for name, payload in compile_artifacts.items():
        assert files[f"failure_evidence/compile/OFFSET_0/{name}"] == payload
    assert (
        files[
            "failure_evidence/sessions/OFFSET_0--EVENT/core/"
            "tls_sv01_session.json"
        ]
        == core_failure
    )
    assert (
        files[
            "failure_evidence/sessions/OFFSET_0--EVENT/"
            "process_start_diagnostic.json"
        ]
        == transient_records["transient_process_start.json"]
    )
    assert (
        files[
            "failure_evidence/sessions/OFFSET_0--EVENT/"
            "process_end_diagnostic.json"
        ]
        == transient_records["transient_process_end.json"]
    )
    assert (
        files["failure_evidence/sessions/OFFSET_0--EVENT/sumo_command.json"]
        == transient_records["transient_sumo_command.json"]
    )
    before = arguments.output.read_bytes()
    with pytest.raises(namespace["CollectionError"]):
        namespace["_write_failure_archive"](
            arguments,
            namespace["CollectionError"]("second failure"),
            failure_stage="network_compile",
            root=root,
        )
    assert arguments.output.read_bytes() == before


def test_tls_compile_persists_abnormal_netconvert_output_before_rejection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace = runpy.run_path(str(TLS))
    globals_map = namespace["_compile_network"].__globals__
    result = SimpleNamespace(
        returncode=9,
        stdout=b"unexpected netconvert stdout\n",
        stderr=b"unexpected netconvert stderr\n",
    )
    monkeypatch.setattr(globals_map["subprocess"], "run", lambda *args, **kwargs: result)
    input_files = {
        "network/original_two_corridor.nod.xml": b"<nodes/>\n",
        "network/original_two_corridor.edg.xml": b"<edges/>\n",
        "network/original_two_corridor.con.xml": b"<connections/>\n",
        "network/original_two_corridor.tll.xml": b"<additional/>\n",
    }
    tls_server = SimpleNamespace(
        selected_program_tls_input_bytes=lambda _raw, _program: b"<additional/>\n"
    )
    tls_module = SimpleNamespace()
    root = tmp_path / "compile"
    root.mkdir()
    with pytest.raises(namespace["CollectionError"], match="output differs"):
        namespace["_compile_network"](
            program_id="OFFSET_0",
            root=root,
            input_files=input_files,
            tls_server=tls_server,
            tls_module=tls_module,
            netconvert="/runtime/netconvert",
            timeout_seconds=10,
        )
    work = root / "OFFSET_0"
    assert (work / "netconvert_stdout.bin").read_bytes() == result.stdout
    assert (work / "netconvert_stderr.bin").read_bytes() == result.stderr
    capture_raw = (work / "netconvert_output_capture.json").read_bytes()
    capture = json.loads(capture_raw)
    assert capture_raw == _canonical_json(capture)
    assert capture["stdout"]["byte_count"] == len(result.stdout)
    assert capture["stdout"]["sha256"] == hashlib.sha256(result.stdout).hexdigest()
    assert capture["stderr"]["byte_count"] == len(result.stderr)
    assert capture["stderr"]["sha256"] == hashlib.sha256(result.stderr).hexdigest()


def test_tls_compile_repairs_netconvert_order_and_retains_native_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    namespace = runpy.run_path(str(TLS))
    globals_map = namespace["_compile_network"].__globals__
    assets = original_two_corridor_asset_bytes()
    native = assets["original_two_corridor.tll.xml"].replace(
        b"<tlLogics>\n", b'<net version="fixture">\n', 1
    ).replace(b"</tlLogics>\n", b"</net>\n", 1)

    def fake_run(*_args: object, **kwargs: object) -> SimpleNamespace:
        Path(kwargs["cwd"]).joinpath("netconvert_native.net.xml").write_bytes(native)
        return SimpleNamespace(returncode=0, stdout=b"Success.\n", stderr=b"")

    monkeypatch.setattr(globals_map["subprocess"], "run", fake_run)
    input_files = {
        "network/original_two_corridor.nod.xml": b"<nodes/>\n",
        "network/original_two_corridor.edg.xml": b"<edges/>\n",
        "network/original_two_corridor.con.xml": b"<connections/>\n",
        "network/original_two_corridor.tll.xml": assets[
            "original_two_corridor.tll.xml"
        ],
    }
    root = tmp_path / "compile"
    root.mkdir()
    launch, files = namespace["_compile_network"](
        program_id="OFFSET_0",
        root=root,
        input_files=input_files,
        tls_server=tls_server,
        tls_module=tls_model,
        netconvert="/runtime/netconvert",
        timeout_seconds=10,
    )
    expected = tls_server.selected_program_compiled_network_bytes(native, "OFFSET_0")
    assert launch == expected
    assert launch != native
    assert files["compile/OFFSET_0/netconvert_native.net.xml"] == native
    assert files["compile/OFFSET_0/original_two_corridor.net.xml"] == launch
    receipt = json.loads(files["compile/OFFSET_0/compile_receipt.json"])
    assert receipt["native_network_sha256"] == hashlib.sha256(native).hexdigest()
    assert receipt["launch_network_sha256"] == hashlib.sha256(launch).hexdigest()
    assert receipt["network_transform_id"] == (
        tls_server.COMPILED_NETWORK_TRANSFORM_ID
    )
    work = root / "OFFSET_0"
    assert (work / "netconvert_native.net.xml").read_bytes() == native
    assert (work / "original_two_corridor.net.xml").read_bytes() == launch


def test_tls_main_reports_canonical_failure_summary_and_archive(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    namespace = runpy.run_path(str(TLS))
    main_globals = namespace["main"].__globals__

    def fail_collect(_arguments: argparse.Namespace) -> bytes:
        raise namespace["CollectionError"]("synthetic input rejection")

    monkeypatch.setitem(main_globals, "collect", fail_collect)
    input_path = tmp_path / "input.tar"
    input_path.write_bytes(b"not parsed by the fake collector")
    output_path = tmp_path / "failure.tar"
    rc = namespace["main"](
        [
            "--input-bundle",
            str(input_path),
            "--output",
            str(output_path),
            "--role-id",
            "GPU1",
            "--run-id",
            "tls-failure-run-2",
            "--source-commit",
            "a" * 40,
            "--expected-input-bundle-sha256",
            "b" * 64,
            "--expected-collector-sha256",
            "c" * 64,
            "--expected-runtime-receipt-sha256",
            "d" * 64,
            "--sumo",
            "/runtime/sumo",
            "--netconvert",
            "/runtime/netconvert",
            "--python",
            "/runtime/python",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 2
    assert "synthetic input rejection" in captured.err
    summary = json.loads(captured.out)
    assert set(summary) == {"byte_count", "output_name", "sha256", "status"}
    assert summary["status"] == "FAIL_EVIDENCE_WRITTEN"
    assert summary["output_name"] == output_path.name
    raw = output_path.read_bytes()
    assert summary["byte_count"] == len(raw)
    assert summary["sha256"] == hashlib.sha256(raw).hexdigest()
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        receipt_raw = archive.extractfile("failure_receipt.json").read()
    receipt = json.loads(receipt_raw)
    assert receipt_raw == _canonical_json(receipt)
    assert receipt["failure_stage"] == "input_validation"
    assert receipt["failure_type"] == "CollectionError"
    assert receipt["research_execution_authorized"] is False


def test_tls_collect_failure_archive_precedes_temporary_cleanup_ast() -> None:
    collect = _function(TLS, "collect")
    calls = [node for node in ast.walk(collect) if isinstance(node, ast.Call)]
    failure_write = next(
        node for node in calls if _call_name(node) == "_write_failure_archive"
    )
    cleanup = next(node for node in calls if _call_name(node) == "cleanup")
    assert failure_write.lineno < cleanup.lineno
    handlers = [node for node in ast.walk(collect) if isinstance(node, ast.ExceptHandler)]
    handled_names = {
        item.id
        for handler in handlers
        if isinstance(handler.type, ast.Tuple)
        for item in handler.type.elts
        if isinstance(item, ast.Name)
    }
    assert {"CollectionError", "OSError", "TypeError", "ValueError"} <= handled_names


def test_tls_session_persists_process_identity_before_risky_boundaries_ast() -> None:
    source = TLS.read_text(encoding="utf-8")
    start = source.index("def _run_session(")
    end = source.index("\ndef collect(", start)
    session = source[start:end]
    command_write = session.index('work / "transient_sumo_command.json"')
    process_launch = session.index("subprocess.Popen(")
    start_ticks = session.index("_process_start_ticks(process.pid)")
    process_start_write = session.index('work / "transient_process_start.json"')
    launch_write = session.index('work / "transient_launch_receipt.json"')
    connect = session.index("connection = traci.connect(")
    connection_write = session.index('work / "transient_connection_receipt.json"')
    core_capture = session.index("tls_module.collect_tls_sv01_session(")
    terminate = session.index("_terminate_owned_process(process)")
    process_end_write = session.index('work / "transient_process_end.json"')
    assert command_write < process_launch
    assert start_ticks < process_start_write < launch_write < connect
    assert connect < connection_write < core_capture
    assert terminate < process_end_write
