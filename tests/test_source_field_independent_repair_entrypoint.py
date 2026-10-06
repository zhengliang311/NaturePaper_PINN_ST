"""Artificial entry checks; no server records or traffic computation."""

import argparse
import ast
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "scripts/remote/run_t1_source_field_independent_repair.py"


def entry_tree():
    return ast.parse(ENTRY.read_text(encoding="utf-8"))


def test_nonserver_entry_refuses_before_reading_profile_or_original_records(monkeypatch):
    main = next(node for node in entry_tree().body
                if isinstance(node, ast.FunctionDef) and node.name == "main")
    namespace = {"argparse": argparse, "Path": Path,
                 "platform": SimpleNamespace(system=lambda: "Windows")}
    exec(compile(ast.Module(body=[main], type_ignores=[]), str(ENTRY), "exec"), namespace)
    monkeypatch.setattr(sys, "argv", ["repair", "--runtime-profile", "absent-profile",
        "--config", "absent-config", "--constructed-run-dir", "absent-original",
        "--output-dir", "absent-output", "--source-commit", "artificial-source"])
    with pytest.raises(RuntimeError, match="server-only"):
        namespace["main"]()


def test_repair_entry_uses_independent_reader_not_any_constructor():
    tree = entry_tree()
    literal = [node.value for node in ast.walk(tree)
               if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    assert "scripts/analyze_t1_continuous_source_field_coverage.py" in literal
    assert not any("run_t1_continuous_source_field_coverage.py" in value for value in literal)
    assert not any(isinstance(node, ast.Name) and node.id == "build_constant_source_coverage"
                   for node in ast.walk(tree))


def test_repair_requires_original_constructed_directory_not_new_traffic_inputs():
    main = next(node for node in entry_tree().body
                if isinstance(node, ast.FunctionDef) and node.name == "main")
    names = next(node.iter for node in main.body if isinstance(node, ast.For))
    assert {node.value for node in names.elts} == {
        "runtime-profile", "config", "constructed-run-dir", "output-dir"}
