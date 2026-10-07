"""Fresh process import and admitted incomplete-child interfaces, no traffic."""
import ast
from pathlib import Path
import subprocess
import sys

PARENT = Path(__file__).resolve().parents[2] / "scripts/remote/run_t1_tempered_supply_smc.py"


def test_new_entry_only_reads_new_inference_and_current_smc_evidence():
    constants = [n.value for n in ast.walk(ast.parse(PARENT.read_text())) if isinstance(n, ast.Constant)]
    assert "inference_inputs" in constants and "tune_evaluation" in constants
    assert "forward-records.jsonl" in constants and "transitions.jsonl" in constants
    assert "run_t1_tempered_supply_smc.py" in constants and "analyze_t1_tempered_supply_smc.py" in constants
    assert "dataset-readout.json" not in constants and "train-supervision.json" not in constants


def test_fresh_help_resolves_real_remote_helper_names():
    code = """import runpy, sys, types
from pathlib import Path
if sys.platform == 'win32':
    sys.modules['resource'] = types.SimpleNamespace(RUSAGE_SELF=0)
path = Path(sys.argv[1]); sys.path.insert(0, str(path.parent))
sys.argv = [str(path), '--help']; runpy.run_path(str(path), run_name='__main__')
"""
    result = subprocess.run([sys.executable, "-B", "-c", code, str(PARENT)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert "--runtime-profile" in result.stdout
