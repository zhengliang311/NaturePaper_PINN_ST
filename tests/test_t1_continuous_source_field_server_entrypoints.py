"""AST-extracted entry refusal checks; no traffic imports or real evidence."""

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts/run_t1_continuous_source_field_coverage.py"
ACK = "ACK_SERVER_ONLY_T1_SOURCE_FIELD_COVERAGE"


def entrypoint(system, environment):
    tree = ast.parse(RUNNER.read_text(encoding="utf-8"))
    run = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "run")
    namespace = {"platform": SimpleNamespace(system=lambda: system),
                 "os": SimpleNamespace(environ=environment), "ACK": ACK}
    exec(compile(ast.Module(body=[run], type_ignores=[]), str(RUNNER), "exec"), namespace)
    return namespace["run"]


@pytest.mark.parametrize("system,ack,environment", [
    ("Windows", ACK, {"T1_REFERENCE_ALLOCATION_ID": "synthetic-entry-test"}),
    ("Linux", "WRONG_ACK", {"T1_REFERENCE_ALLOCATION_ID": "synthetic-entry-test"}),
    ("Linux", ACK, {}),
])
def test_server_refusal_precedes_any_configuration_or_evidence_read(system, ack, environment):
    with pytest.raises(RuntimeError, match="server-only"):
        entrypoint(system, environment)(None, None, None, None, None, None, "not-a-run", ack)


def test_cli_requires_all_four_completed_source_directories():
    tree = ast.parse(RUNNER.read_text(encoding="utf-8"))
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    directories = next(node.iter for node in main.body if isinstance(node, ast.For))
    assert {node.value for node in directories.elts} == {
        "config", "output-dir", "origin-run-dir", "geometry-run-dir", "jump-run-dir", "bands-run-dir"}
