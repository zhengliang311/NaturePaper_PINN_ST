"""Artificial receipt/completion metadata and imports; no real evidence."""
import ast
from pathlib import Path
import subprocess
import sys


PARENT = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_recovery_marginalization.py"


def functions():
    tree = ast.parse(PARENT.read_text(encoding="utf-8"))
    module = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)
                             and node.name in ("origin_completed", "child_completed", "attempt_completed")], type_ignores=[])
    namespace = {"inputs_unchanged": lambda row: row["inputs_unchanged"]}
    exec(compile(module, str(PARENT), "exec"), namespace)
    return tree, namespace


def test_recovery_entry_binds_completed_origin_and_keeps_scientific_results():
    tree, namespace = functions()
    imports = [node.module for node in tree.body if isinstance(node, ast.ImportFrom)]
    assert imports.index("run_t1_two_signal_supply_loss_reference") < imports.index("run_t1_signal_reference_attempt")
    assert not any(isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
                   and node.slice.value == "design_path" for node in ast.walk(tree))
    constants = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)]
    for value in ("run_t1_recovery_marginalization.py", "analyze_t1_recovery_marginalization.py",
                  "measurement-results/measurement-readout.json", "measurement-results/measurement-summary.json",
                  "independent-analysis/independent-summary.json", "host-completion.json",
                  "recovery-readout.json", "measurement_allocation_id", "analysis_allocation_id"):
        assert value in constants
    host = {"status": "COMPLETED", "source": {"commit": "old"},
            "actual_child_exit_code": 0, "actual_independent_exit_code": 0}
    old_summary = {"source_commit": "old", "error": None, "all_requested_checks_passed": True}
    assert namespace["origin_completed"](host, old_summary, old_summary, "old")
    assert not namespace["origin_completed"](host, old_summary, old_summary, "other")
    host["actual_independent_exit_code"] = 2
    assert not namespace["origin_completed"](host, old_summary, old_summary, "old")
    summary = {"source_commit": "new", "error": None, "all_requested_checks_passed": True,
               "scientific_status": "UNFAVORABLE_COMPARISON"}
    records = [{"exit_code": 0, "inputs_unchanged": True} for _ in range(2)]
    complete = namespace["attempt_completed"]
    assert complete(True, records, [summary, summary], [True, True], True, None, "new")
    assert not complete(True, records, [summary, summary], [True, False], True, None, "new")
    assert not complete(True, records, [summary, summary], [True, True], False, None, "new")
    records[1]["exit_code"] = 2
    assert not complete(True, records, [summary, summary], [True, True], True, None, "new")
    records[1].update(exit_code=0, inputs_unchanged=False)
    assert not complete(True, records, [summary, summary], [True, True], True, None, "new")
    records[1]["inputs_unchanged"] = True
    summary["all_requested_checks_passed"] = False
    assert not complete(True, records, [summary, summary], [True, True], True, None, "new")


def test_recovery_entry_help_resolves_remote_helper_first():
    # Test-only Windows resource placeholder; --help invokes no evidence analysis.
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
    assert "--origin-run-dir" in result.stdout and "--source-commit" in result.stdout
