"""AST and artificial metadata contract; no real candidate solving or evidence I/O."""
import ast
from pathlib import Path
import subprocess
import sys


def test_fresh_process_entrypoint_imports_execution_helpers_without_traffic():
    root = Path(__file__).resolve().parents[2]
    path = root / "scripts/remote/run_t1_two_signal_finite_measurement.py"
    # Windows lacks resource; this unused placeholder is only an import fixture.
    code = ("import runpy,sys,types; "
            "sys.modules.setdefault('resource',types.ModuleType('resource')); "
            f"sys.path.insert(0,{str(path.parent)!r}); "
            f"sys.argv=[{str(path)!r},'--help']; "
            f"runpy.run_path({str(path)!r},run_name='__main__')")
    result = subprocess.run([sys.executable, "-B", "-c", code], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "--input-run-dir" in result.stdout


def test_finite_measurement_parent_uses_one_constructor_one_readout_not_a_score_gate():
    path = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_two_signal_finite_measurement.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Name) and node.func.id == "_process_evidence"]
    assert len(calls) == 2
    roles = [{node.id for node in ast.walk(call) if isinstance(node, ast.Name)} for call in calls]
    assert sum("CONSTRUCTOR" in role for role in roles) == 1
    assert sum("ANALYZER" in role for role in roles) == 1
    assert not {"run_grid", "solve_serial_reference"} & {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not any(isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
                   and node.slice.value == "design_path" for node in ast.walk(tree))
    helper = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)
                             and node.name in ("construction_completed", "measurement_completed")], type_ignores=[])
    namespace = {"INPUT_SOURCE_COMMIT": "original-source"}
    exec(compile(helper, str(path), "exec"), namespace)
    constructed = {"source_commit": "current-source", "input_source_commit": "original-source",
                   "all_requested_candidates_completed": True, "error": None}
    assert namespace["construction_completed"](constructed, 0, "current-source")
    independent = {"source_commit": "current-source", "input_source_commit": "original-source",
                   "all_requested_checks_passed": True, "error": None,
                   "posterior_improvement": -.4, "recovery_identifiable": False}
    complete = namespace["measurement_completed"]
    assert complete(independent, 0, None, True, True, True, True, "current-source")
    assert not complete(independent, 0, None, True, True, True, False, "current-source")
    assert not complete(independent, 2, None, True, True, True, True, "current-source")
    independent["all_requested_checks_passed"] = False
    assert not complete(independent, 0, None, True, True, True, True, "current-source")
