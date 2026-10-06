"""Artificial completion metadata and fresh imports; no traffic evidence."""
import ast
from pathlib import Path
import subprocess
import sys


PARENT = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_independent_supply_probability.py"


def test_new_population_entry_keeps_zero_support_separate_from_execution():
    tree = ast.parse(PARENT.read_text(encoding="utf-8"))
    imports = [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]
    assert imports.index("run_t1_two_signal_supply_loss_reference") < imports.index("run_t1_signal_reference_attempt")
    assert not any(isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
                   and node.slice.value in ("design_path", "origin") for node in ast.walk(tree))
    constants = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)]
    assert "run_t1_independent_supply_probability.py" in constants
    assert "analyze_t1_independent_supply_probability.py" in constants
    assert "measurement-readout.json" in constants
    assert "measurement_allocation_id" in constants and "analysis_allocation_id" in constants
    functions = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)
                                and node.name in ("child_completed", "attempt_completed")], type_ignores=[])
    namespace = {"inputs_unchanged": lambda row: row["inputs_unchanged"]}
    exec(compile(functions, str(PARENT), "exec"), namespace)
    summary = {"source_commit": "new-source", "error": None, "all_requested_checks_passed": True,
               "scientific_status": "ZERO_FINITE_SUPPORT"}
    records = [{"exit_code": 0, "inputs_unchanged": True} for _ in range(2)]
    completed = namespace["attempt_completed"]
    assert completed(True, records, [summary, summary], [True, True], True, None, "new-source")
    assert not completed(True, records, [summary, summary], [True, False], True, None, "new-source")
    assert not completed(True, records, [summary, summary], [True, True], False, None, "new-source")
    assert not completed(True, records, [summary, summary], [True, True], True, None, "wrong-source")
    records[1]["exit_code"] = 2
    assert not completed(True, records, [summary, summary], [True, True], True, None, "new-source")
    records[1].update(exit_code=0, inputs_unchanged=False)
    assert not completed(True, records, [summary, summary], [True, True], True, None, "new-source")
    records[1]["inputs_unchanged"] = True
    summary["all_requested_checks_passed"] = False
    assert not completed(True, records, [summary, summary], [True, True], True, None, "new-source")


def test_supply_probability_help_resolves_remote_helper_first():
    # Windows lacks resource; this artificial --help never invokes its functions.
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
    assert "--runtime-profile" in result.stdout and "--source-commit" in result.stdout
