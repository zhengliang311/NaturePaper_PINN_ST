"""Artificial parent metadata and fresh help imports; no traffic calculation."""
import ast
from pathlib import Path
import subprocess
import sys


PARENT = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_causal_release_witness.py"


def test_witness_parent_keeps_negative_science_separate_from_execution():
    tree = ast.parse(PARENT.read_text(encoding="utf-8"))
    imports = [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]
    assert imports.index("run_t1_two_signal_supply_loss_reference") < imports.index("run_t1_signal_reference_attempt")
    launches = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name) and node.func.id == "_process_evidence"]
    assert len(launches) == 2
    assert not any(isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
                   and node.slice.value == "design_path" for node in ast.walk(tree))
    functions = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)
                                and node.name in ("construction_completed", "witness_readout_completed")], type_ignores=[])
    namespace = {"INPUT_SOURCE_COMMIT": "original-source"}
    exec(compile(functions, str(PARENT), "exec"), namespace)
    constructor = {"source_commit": "new-source", "input_source_commit": "original-source", "error": None,
                   "all_requested_construction_completed": True}
    assert namespace["construction_completed"](constructor, 0, "new-source")
    independent = {"source_commit": "new-source", "input_source_commit": "original-source", "error": None,
                   "all_requested_checks_passed": True, "continuous_witness_established": False,
                   "scientific_status": "NEGATIVE_WITNESS"}
    completed = namespace["witness_readout_completed"]
    assert completed(independent, 0, None, True, True, True, True, "new-source")
    assert not completed(independent, 0, None, True, True, False, True, "new-source")
    assert not completed(independent, 2, None, True, True, True, True, "new-source")
    independent["all_requested_checks_passed"] = False
    assert not completed(independent, 0, None, True, True, True, True, "new-source")


def test_witness_parent_help_in_fresh_process_resolves_remote_helper_first():
    # Windows lacks resource. This test-only placeholder is not used by --help.
    code = """import runpy, sys, types
from pathlib import Path
if sys.platform == 'win32':
    sys.modules['resource'] = types.SimpleNamespace(RUSAGE_SELF=0)
path = Path(sys.argv[1])
sys.path.insert(0, str(path.parent))
sys.argv = [str(path), '--help']
runpy.run_path(str(path), run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-B", "-c", code, str(PARENT)],
                            capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert "--input-run-dir" in result.stdout and "--source-commit" in result.stdout
