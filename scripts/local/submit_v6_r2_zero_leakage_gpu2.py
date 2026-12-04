"""Submit v6.0 Stage R2 (Decisive Validation #2): 100% Zero-Leakage Prospective California H1 + H2
with strictly prior-month baselines, rescued long-incident onset_min_dm, exact Union-Find, full-window
placebo, true 3-way disjoint Split Conformal + Mondrian + Online ACI (Gibbs & Candes 2021), decomposed
hindsight oracle, 3 model families with iterative convergence curves, and ONE-SHOT UNOPENED 2024-10 TEST!"""

import base64
import json
import lzma
import pathlib
import subprocess

ROOT = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
PY = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
R_BASE = "/home/erzhu419/NaturePaper_PINN_ST_runs/v6_audit"

p = ROOT / "scripts/remote/v6_audit/run_v6_r2_ca_zero_leakage.py"
b64 = base64.b64encode(lzma.compress(p.read_bytes(), preset=9)).decode("ascii")
wrapped = "\n".join(b64[i : i + 120] for i in range(0, len(b64), 120))
r_scr = f"{R_BASE}/scripts/run_v6_r2_ca_zero_leakage.py"

cmd = "\n".join([
    f"mkdir -p {R_BASE}/scripts {R_BASE}/r2_ca_zero_leakage",
    f"{PY} -c \"import sys,base64,lzma,pathlib; pathlib.Path('{r_scr}').write_bytes(lzma.decompress(base64.b64decode(sys.stdin.read())))\" <<'PYEOF'",
    wrapped,
    "PYEOF",
    f"PYTHONNOUSERSITE=1 OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 {PY} -B {r_scr}",
])

spec = {
    "description": "v6 R2 Decisive Validation #2: Zero-leakage CA H1+H2, Split Conformal+ACI, 3 models, UNOPENED 2024-10 test",
    "cmd": cmd,
    "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
    "signature": "v6_r2_ca_zero_leakage_oct2024_r2",
    "require_node": "gpu2",
    "vram": 0, "cpu": 6, "ram_mb": 16384, "max_auto_retry": 0, "priority": "high",
    "allow_cpu_training": True,
    "cpu_training_justification": "Zero-leakage California 4-month H1+H2 causal ladder, 3 tabular model families (LR/HGB/MLP), Split Conformal + ACI, and one-shot unopened Oct 2024 evaluation (CPU-only)",
}

out_p = ROOT / "artifacts/local_data/v6_jobs/v6_r2_ca_zero_leakage.jsonl"
out_p.write_text(json.dumps(spec) + "\n", encoding="utf-8", newline="\n")
res = subprocess.run(
    [r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd", "submit-jsonl", "--file", str(out_p), "--trusted", "--json"],
    capture_output=True, text=True,
)
print("SUBMIT RC:", res.returncode)
print(res.stdout)
if res.stderr:
    print("STDERR:", res.stderr)
