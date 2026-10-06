"""AST and artificial process metadata only; no server or physical evidence read."""
import ast
import os
from pathlib import Path


def test_finite_front_parent_has_one_readout_and_keeps_numerical_partial_scientific():
    path = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_two_signal_finite_front_readout.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    launches = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name) and node.func.id == "_process_evidence"]
    assert len(launches) == 1
    assert "ANALYZER" in {node.id for node in ast.walk(launches[0]) if isinstance(node, ast.Name)}
    assert not {"solve_serial_reference", "run_grid"} & {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not any(isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant)
                   and node.slice.value == "design_path" for node in ast.walk(tree))
    helper_nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                    and node.name in ("child_matches", "readout_completed")]
    functions = ast.Module(body=helper_nodes, type_ignores=[])
    namespace = {"os": os, "INPUT_SOURCE_COMMIT": "original-science-source"}
    exec(compile(functions, str(path), "exec"), namespace)
    observed = {"hostname": "synthetic-host", "machine": "x86_64", "kernel": "synthetic-kernel",
                "python_executable": "/synthetic/python", "python_version": "3.11.15", "numpy_version": "2.4.4",
                "numpy_file": "/synthetic/numpy.py", "cpu_affinity": [23], "thread_environment": {"OMP_NUM_THREADS": "1"}}
    child = {"hostname": observed["hostname"], "machine": observed["machine"], "kernel_release": observed["kernel"],
             "python_executable": observed["python_executable"], "python": "3.11.15 synthetic",
             "numpy": observed["numpy_version"], "numpy_module_file": observed["numpy_file"],
             "cpu_affinity": [23], "thread_environment": observed["thread_environment"],
             "analysis_allocation_id": "one-allocation", "ppid": os.getpid()}
    summary = {"source_commit": "new-reader-source", "input_source_commit": "original-science-source",
               "all_requested_profiles_analyzed": True, "all_local_continuous_fronts_certified": True,
               "numerical_position_status": "PARTIAL", "environment": child}
    assert namespace["child_matches"](summary, observed, "one-allocation")
    completed = namespace["readout_completed"]
    assert completed(summary, 0, None, True, True, True, "new-reader-source")
    summary["numerical_position_status"] = "UNRESOLVED"
    assert completed(summary, 0, None, True, True, True, "new-reader-source")
    assert not completed(summary, 2, None, True, True, True, "new-reader-source")
    assert not completed(summary, 0, None, True, True, False, "new-reader-source")
    summary["all_local_continuous_fronts_certified"] = False
    assert not completed(summary, 0, None, True, True, True, "new-reader-source")
