"""Submit Wave 2 of v6.0 scientific verification via scheduleurm:
  1) R1-A2: UDOT 0.1 s real hardware preemptions (102->104) & direct 0.1 s red-to-green Theorem 1 test (gpu2)
  2) R1-C: USDOT NGSIM Peachtree (5 signals) & Lankershim (4 signals) 0.1 s continuous trajectory physical
           reopening -> contiguous upstream junction queue-tail & virtual-detector misclassification audit (gpu2)
  3) R1-D: Paris OpenData exact IANA Europe/Paris DST + strictly causal past-only baseline + placebo audit (gpu2)
  4) HPC runtime check on node003 (96 free cores, non-blocklisted) for Python 3.11 + Eclipse SUMO 1.25.0
"""

import base64
import json
import lzma
import pathlib
import subprocess

ROOT = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
PY_GPU2 = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
R_BASE = "/home/erzhu419/NaturePaper_PINN_ST_runs/v6_audit"


def pack_cmd(local_rel: str, remote_name: str, extra_args: str = "") -> str:
    p = ROOT / local_rel
    b64 = base64.b64encode(lzma.compress(p.read_bytes(), preset=9)).decode("ascii")
    wrapped = "\n".join(b64[i : i + 120] for i in range(0, len(b64), 120))
    r_scr = f"{R_BASE}/scripts/{remote_name}"
    return (
        f"mkdir -p {R_BASE}/scripts && "
        f"{PY_GPU2} -c \"import sys,base64,lzma,pathlib; pathlib.Path('{r_scr}').write_bytes(lzma.decompress(base64.b64decode(sys.stdin.read())))\" <<'PYEOF'\n{wrapped}\nPYEOF\n"
        f"PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "
        f"{PY_GPU2} -B {r_scr} {extra_args}"
    )


hpc_verify_cmd = r'''PY="/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
test -x "$PY" || PY="/home/zhengliang01/scheduleurm_work/paperb_env/bin/python3"
echo "HOST=$(hostname) PY=$PY"
"$PY" -c "
import os, sys, glob, subprocess
print('PYTHON:', sys.executable, sys.version.split()[0])
for pkg in ['numpy', 'scipy', 'pandas']:
    try:
        m = __import__(pkg); print('  pkg', pkg, getattr(m, '__version__', 'ok'))
    except Exception as e:
        print('  pkg', pkg, 'MISSING:', e)
for root in [
    '/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages',
    '/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25',
    '/home/zhengliang01/scheduleurm_work/runtimes/cfcmt-sumo122-py310-v1',
]:
    if os.path.exists(root):
        bins = glob.glob(root + '/**/sumo', recursive=True) + glob.glob(root + '/bin/sumo')
        print('ROOT:', root, 'sumo_bins=', bins[:6])
        for b in bins[:3]:
            if os.path.isfile(b) and os.access(b, os.X_OK):
                try:
                    out = subprocess.check_output([b, '--version'], text=True, stderr=subprocess.STDOUT)
                    print('  VERSION:', b, '->', out.splitlines()[0])
                except Exception as e:
                    print('  VER_ERR:', b, e)
        tools = glob.glob(root + '/**/traci/__init__.py', recursive=True)
        print('  TRACI:', tools[:4])
"'''

specs = [
    {
        "description": "v6 R1-A2 UDOT 0.1s hardware preemption (102->104) & direct red-to-green reopening Theorem 1 test",
        "cmd": pack_cmd("scripts/remote/v6_audit/run_v6_r1a2_udot_preemption_and_interjunction.py", "run_v6_r1a2_udot_preemption_and_interjunction.py"),
        "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v6_r1a2_udot_preempt_direct",
        "require_node": "gpu2",
        "vram": 0, "cpu": 2, "ram_mb": 4096, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "UDOT 0.1 s hardware preemption & direct red-to-green reopening analysis (CPU-only)",
    },
    {
        "description": "v6 R1-C USDOT NGSIM Peachtree (5-sig) & Lankershim (4-sig) 0.1s physical reopening & queue-tail verification",
        "cmd": pack_cmd("scripts/remote/v6_audit/run_v6_r1c_ngsim_lankershim_peachtree.py", "run_v6_r1c_ngsim_lankershim_peachtree.py"),
        "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v6_r1c_ngsim_9sig_physical",
        "require_node": "gpu2",
        "vram": 0, "cpu": 2, "ram_mb": 6144, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "USDOT NGSIM 9-intersection 0.1s continuous trajectory physical reopening and virtual detector misclassification audit (CPU-only)",
    },
    {
        "description": "v6 R1-D Paris 1-hour permanent loop exact IANA Europe/Paris DST + strictly causal baseline + placebo audit",
        "cmd": pack_cmd("scripts/remote/v6_audit/run_v6_r1d_paris_iana.py", "run_v6_r1d_paris_iana.py"),
        "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v6_r1d_paris_iana_causal",
        "require_node": "gpu2",
        "vram": 0, "cpu": 2, "ram_mb": 4096, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "Paris 1h permanent loop exact Europe/Paris DST and causal past-only baseline audit (CPU-only)",
    },
    {
        "description": "v6 R3-preflight verify HPC Python 3.11 + Eclipse SUMO 1.25 binary & traci on node003",
        "cmd": hpc_verify_cmd,
        "cwd": "/home/zhengliang01/scheduleurm_work",
        "signature": "v6_r3_hpc_verify_node003",
        "require_node": "node003",
        "vram": 0, "cpu": 1, "ram_mb": 2048, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "Verify Python 3.11 and Eclipse SUMO 1.25 binary + traci paths on HPC node003 before sharded SUMO batch",
    },
]

out_dir = ROOT / "artifacts" / "local_data" / "v6_jobs"
out_dir.mkdir(parents=True, exist_ok=True)
jsonl_p = out_dir / "v6_wave2_r1_hpc_jobs.jsonl"
jsonl_p.write_text("\n".join(json.dumps(s) for s in specs) + "\n", encoding="utf-8")

res = subprocess.run(
    [r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd", "submit-jsonl", "--file", str(jsonl_p), "--trusted", "--json"],
    capture_output=True, text=True,
)
print("SUBMIT RC:", res.returncode)
print(res.stdout)
if res.stderr:
    print("STDERR:", res.stderr)
