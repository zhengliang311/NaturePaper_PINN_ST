from __future__ import annotations

import ast
import os
import runpy
from pathlib import Path
from typing import Any

import pytest


ROOT = Path(__file__).resolve().parents[2]
OPERATOR_PATHS = (
    ROOT / "scripts" / "sumo" / "operator_server_tls_sv01_v05.py",
    ROOT / "scripts" / "sumo" / "operator_server_db_sv01_v05.py",
)
FAILURE_AUTHORITIES = (
    "campaign.failure.json",
    "deployment_campaign.failure.json",
)


def _operator(path: Path) -> dict[str, Any]:
    return runpy.run_path(str(path))


@pytest.mark.parametrize("path", OPERATOR_PATHS)
@pytest.mark.parametrize("marker_name", FAILURE_AUTHORITIES)
def test_runtime_inputs_reject_root_failure_authority(
    path: Path,
    marker_name: str,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    runtime_run_dir = tmp_path / "runtime-run"
    runtime_run_dir.mkdir()
    (runtime_run_dir / marker_name).write_bytes(b"{}\n")

    with pytest.raises(
        operator["OperatorError"],
        match=f"runtime failure authority is present: {marker_name}",
    ):
        operator["_runtime_inputs"](
            runtime_run_dir,
            commit="a" * 40,
            runtime_module=object(),
            runtime_operator=object(),
            runtime_lock_raw=b"lock\n",
            repo=tmp_path,
            state_root=tmp_path,
            state_authority={},
            current_policy_binding={},
            source_records={},
        )


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_runtime_failure_authority_inspection_error_is_fail_closed(
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    runtime_run_dir = tmp_path / "runtime-run"
    runtime_run_dir.mkdir()
    original_lstat = Path.lstat

    def controlled_lstat(observed: Path) -> os.stat_result:
        if (
            observed.parent == runtime_run_dir
            and observed.name == FAILURE_AUTHORITIES[0]
        ):
            raise PermissionError("denied")
        return original_lstat(observed)

    monkeypatch.setattr(Path, "lstat", controlled_lstat)

    with pytest.raises(
        operator["OperatorError"],
        match="runtime failure authority cannot be inspected",
    ):
        operator["_reject_runtime_failure_authority"](runtime_run_dir)


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_runtime_inputs_check_failure_authority_at_entry_and_before_return(
    path: Path,
) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    runtime_inputs = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_runtime_inputs"
    )
    checks = [
        node
        for node in ast.walk(runtime_inputs)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_reject_runtime_failure_authority"
    ]
    assert len(checks) == 2
    assert isinstance(runtime_inputs.body[0], ast.Expr)
    assert isinstance(runtime_inputs.body[0].value, ast.Call)
    assert isinstance(runtime_inputs.body[0].value.func, ast.Name)
    assert runtime_inputs.body[0].value.func.id == "_reject_runtime_failure_authority"


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_receipt_inventory_rejects_at_expected_count_plus_one(
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    receipt_dir = tmp_path / "receipts"
    receipt_dir.mkdir()
    regular_file = tmp_path / "regular.json"
    regular_file.write_bytes(b"{}\n")
    regular_metadata = regular_file.stat()
    expected_names = {"one.json", "two.json", "three.json"}

    class Entry:
        def __init__(self, name: str) -> None:
            self.name = name

        @staticmethod
        def stat(*, follow_symlinks: bool = True) -> os.stat_result:
            assert follow_symlinks is False
            return regular_metadata

    class CountingScandir:
        def __init__(self) -> None:
            self.pulls = 0
            self._entries = iter(
                [
                    *(Entry(name) for name in sorted(expected_names)),
                    *(Entry(f"unexpected-{index}.json") for index in range(1000)),
                ]
            )

        def __enter__(self) -> CountingScandir:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def __iter__(self) -> CountingScandir:
            return self

        def __next__(self) -> Entry:
            self.pulls += 1
            if self.pulls > len(expected_names) + 1:
                raise AssertionError("receipt inventory scan exceeded its hard bound")
            return next(self._entries)

    stream = CountingScandir()

    def scandir(observed: os.PathLike[str]) -> CountingScandir:
        assert Path(observed) == receipt_dir
        return stream

    monkeypatch.setattr(operator["os"], "scandir", scandir)
    with pytest.raises(
        operator["OperatorError"],
        match="runtime receipt file universe differs from campaign",
    ):
        operator["_bounded_runtime_receipt_paths"](
            receipt_dir,
            expected_names,
        )
    assert stream.pulls == len(expected_names) + 1


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_bounded_receipt_inventory_accepts_exact_regular_file_set(
    path: Path,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    receipt_dir = tmp_path / "receipts"
    receipt_dir.mkdir()
    expected_names = {"one.json", "two.json", "three.json"}
    for name in expected_names:
        (receipt_dir / name).write_bytes(b"{}\n")

    observed = operator["_bounded_runtime_receipt_paths"](
        receipt_dir,
        expected_names,
    )

    assert observed == {name: receipt_dir / name for name in expected_names}


@pytest.mark.parametrize("path", OPERATOR_PATHS)
@pytest.mark.parametrize("mutation", ("delete", "replace"))
def test_controls_reject_runtime_directory_identity_change_between_calls(
    path: Path,
    mutation: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    globals_dict = operator["_revalidate_controls"].__globals__
    runtime_run_dir = tmp_path / "runtime-run"
    runtime_run_dir.mkdir()
    expected_snapshot = operator["_runtime_run_directory_snapshot"](
        runtime_run_dir
    )

    class RuntimeOperator:
        @staticmethod
        def _revalidate_all_policy_snapshots(
            _repo: Path,
            _policy: dict[str, Any],
        ) -> None:
            return None

    monkeypatch.setitem(globals_dict, "_revalidate_exact_state", lambda *a, **k: None)
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_repository_snapshot",
        lambda *a, **k: None,
    )
    controls = {
        "runtime_operator": RuntimeOperator(),
        "repo": tmp_path,
        "state_root": tmp_path,
        "state_authority": {},
        "policy": {},
        "git_executable": tmp_path / "git",
        "commit": "a" * 40,
        "source_records": {},
        "runtime_run_dir": runtime_run_dir,
        "expected_runtime_run_snapshot": expected_snapshot,
    }
    operator["_revalidate_controls"](**controls)

    runtime_run_dir.rename(tmp_path / "displaced-runtime-run")
    if mutation == "replace":
        runtime_run_dir.mkdir()

    with pytest.raises(
        operator["OperatorError"],
        match="runtime run directory (cannot be inspected|identity differs)",
    ):
        operator["_revalidate_controls"](**controls)


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_transport_finally_rejects_late_runtime_failure_authority(
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    operator = _operator(path)
    globals_dict = operator["_run_ssh_guarded"].__globals__
    runtime_run_dir = tmp_path / "runtime-run"
    runtime_run_dir.mkdir()
    expected_snapshot = operator["_runtime_run_directory_snapshot"](
        runtime_run_dir
    )

    class RuntimeOperator:
        @staticmethod
        def _revalidate_all_policy_snapshots(
            _repo: Path,
            _policy: dict[str, Any],
        ) -> None:
            return None

        @staticmethod
        def _run_ssh_text(*_args: object, **_kwargs: object) -> tuple[bytes, dict[str, Any]]:
            (runtime_run_dir / "campaign.failure.json").write_bytes(b"{}\n")
            return b"", {}

    monkeypatch.setitem(globals_dict, "_revalidate_exact_state", lambda *a, **k: None)
    monkeypatch.setitem(
        globals_dict,
        "_revalidate_repository_snapshot",
        lambda *a, **k: None,
    )

    with pytest.raises(
        operator["OperatorError"],
        match="runtime failure authority is present: campaign.failure.json",
    ):
        operator["_run_ssh_guarded"](
            RuntimeOperator(),
            repo=tmp_path,
            state_root=tmp_path,
            state_authority={},
            policy={},
            effective_policy={},
            slot_id="GPU1",
            remote_command="controlled-noop",
            git_executable=tmp_path / "git",
            commit="a" * 40,
            source_records={},
            runtime_run_dir=runtime_run_dir,
            expected_runtime_run_snapshot=expected_snapshot,
        )


@pytest.mark.parametrize("path", OPERATOR_PATHS)
def test_cli_maps_runtime_failure_authority_rejection_to_nonzero(
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    operator = _operator(path)
    globals_dict = operator["main"].__globals__

    def reject(_arguments: object) -> dict[str, Any]:
        raise operator["OperatorError"]("late runtime failure authority")

    monkeypatch.setitem(globals_dict, "execute", reject)
    return_code = operator["main"](
        ["execute", "--runtime-run-dir", "controlled-runtime-run"]
    )

    captured = capsys.readouterr()
    assert return_code == 2
    assert "late runtime failure authority" in captured.err
    assert captured.out == ""
