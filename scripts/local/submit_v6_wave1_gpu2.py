"""Submit Stage R1-A (UDOT 10-sig + XLS + unified 4-model), R1-B (Songdo forensic + Madrid),
and R2.1 (TraffiDent prior-month baselines + unopened Oct 2024 + NGSIM probe) cleanly via scheduleurm."""

import base64
import json
import lzma
import pathlib
import subprocess

ROOT = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
PY = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
R_BASE = "/home/erzhu419/NaturePaper_PINN_ST_runs/v6_audit"


def pack_cmd(local_rel: str, remote_name: str, extra_args: str = "") -> str:
    p = ROOT / local_rel
    b64 = base64.b64encode(lzma.compress(p.read_bytes(), preset=9)).decode("ascii")
    wrapped = "\n".join(b64[i : i + 120] for i in range(0, len(b64), 120))
    r_scr = f"{R_BASE}/scripts/{remote_name}"
    return (
        f"mkdir -p {R_BASE}/scripts && "
        f"{PY} -c \"import sys,base64,lzma,pathlib; pathlib.Path('{r_scr}').write_bytes(lzma.decompress(base64.b64decode(sys.stdin.read())))\" <<'PYEOF'\n{wrapped}\nPYEOF\n"
        f"PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "
        f"{PY} -B {r_scr} {extra_args}"
    )


specs = [
    {
        "description": "v6 R1-A UDOT 10-signal preemption/XLS & unified-operator 4-model audit",
        "cmd": pack_cmd("scripts/remote/v6_audit/run_v6_r1a_udot_10sig_and_xls.py", "run_v6_r1a_udot_10sig_and_xls.py"),
        "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v6_r1a_udot_10sig_xls",
        "require_node": "gpu2",
        "vram": 0, "cpu": 2, "ram_mb": 4096, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "UDOT 0.1s 10-signal ATSPM event scan, XLS metadata parser, and unified-operator 4-model verification (CPU-only)",
    },
    {
        "description": "v6 R1-B Songdo A/B/E forensic overlap & Madrid 2025 alignment audit",
        "cmd": pack_cmd("scripts/remote/v6_audit/run_v6_r1b_songdo_and_madrid_forensic.py", "run_v6_r1b_songdo_and_madrid_forensic.py"),
        "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v6_r1b_songdo_madrid",
        "require_node": "gpu2",
        "vram": 0, "cpu": 2, "ram_mb": 4096, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "Songdo 1s aerial trajectory overlap/queue forensic check and Madrid 2025 archive schema audit (CPU-only)",
    },
    {
        "description": "v6 R2.1 TraffiDent prior-month baselines + unopened Oct 2024 Range extract + NGSIM probe",
        "cmd": pack_cmd("scripts/remote/v6_audit/run_v6_r2_extract_traffident_new_months.py", "run_v6_r2_extract_traffident_new_months.py", "--workers 16"),
        "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v6_r2_ingest_prior_oct2024",
        "require_node": "gpu2",
        "vram": 0, "cpu": 4, "ram_mb": 6144, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "Pure Stage-I/O parallel HTTP 206 ZIP64 Range extraction + CRC32 check of strictly prior TraffiDent baseline months and unopened Oct 2024 locked test month",
    },
]

out_dir = ROOT / "artifacts" / "local_data" / "v6_jobs"
out_dir.mkdir(parents=True, exist_ok=True)
jsonl_p = out_dir / "v6_wave1_gpu2_jobs.jsonl"
jsonl_p.write_text("\n".join(json.dumps(s) for s in specs) + "\n", encoding="utf-8")

res = subprocess.run(
    [r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd", "submit-jsonl", "--file", str(jsonl_p), "--trusted", "--json"],
    capture_output=True, text=True,
)
print("SUBMIT RC:", res.returncode)
print(res.stdout)
if res.stderr:
    print("STDERR:", res.stderr)
