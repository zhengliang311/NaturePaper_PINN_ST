"""Artificial entry-import and fixed dataset-boundary tests; no traffic."""
import ast
from pathlib import Path
import subprocess
import sys

PARENT = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_supply_train_tune.py"


def test_new_dataset_entry_never_reads_old_outputs():
    tree = ast.parse(PARENT.read_text())
    constants = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)]
    assert "dataset-readout.json" in constants and "inference-inputs.json" in constants
    assert "train-supervision.json" in constants and "tune-evaluation.json" in constants
    assert "run_t1_supply_train_tune.py" in constants and "analyze_t1_supply_train_tune.py" in constants
    assert not any(isinstance(c, str) and ("t1_probability_2a76" in c or "t1_recovery_f1e" in c) for c in constants)


def test_fresh_help_resolves_existing_remote_helpers():
    code = """import runpy, sys, types
from pathlib import Path
if sys.platform == 'win32':
    sys.modules['resource'] = types.SimpleNamespace(RUSAGE_SELF=0)
path = Path(sys.argv[1])
sys.path.insert(0, str(path.parent))
sys.argv = [str(path), '--help']
runpy.run_path(str(path), run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-B", "-c", code, str(PARENT)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert "--runtime-profile" in result.stdout and "--source-commit" in result.stdout
