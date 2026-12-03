import base64, json, lzma, pathlib, subprocess

root = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
script_p = root / "scripts" / "remote" / "v3_s3_s4" / "run_v4_real_osm_sumo_20seed.py"

py = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
r_base = "/home/erzhu419/NaturePaper_PINN_ST_runs/v4_flagship/real_osm_20seed"


def b64_lzma_str(p: pathlib.Path) -> str:
    return base64.b64encode(lzma.compress(p.read_bytes(), preset=9)).decode("ascii")


def wrap(s: str) -> str:
    return "\n".join(s[i : i + 120] for i in range(0, len(s), 120))


scr_b64 = wrap(b64_lzma_str(script_p))
r_scr_slc = f"{r_base}/scripts/run_v41_real_osm_slc.py"
r_scr_par = f"{r_base}/scripts/run_v41_real_osm_paris.py"

cmd_slc = (
    f"mkdir -p {r_base}/scripts {r_base}/out_v41 && "
    f"test -f {r_base}/nets/slc_700e_central_real.net.xml && "
    f"{py} -c \"import sys,base64,lzma,pathlib; pathlib.Path('{r_scr_slc}').write_bytes(lzma.decompress(base64.b64decode(sys.stdin.read())))\" <<'PYEOF'\n{scr_b64}\nPYEOF\n"
    f"PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "
    f"{py} -B {r_scr_slc} --city slc_700e_osm --net-dir {r_base}/nets --out-json {r_base}/out_v41/slc_700e_osm_v41_20seed_summary.json --mode full --workers 5"
)

cmd_par = (
    f"mkdir -p {r_base}/scripts {r_base}/out_v41 && "
    f"test -f {r_base}/nets/paris_bsg_real.net.xml && "
    f"{py} -c \"import sys,base64,lzma,pathlib; pathlib.Path('{r_scr_par}').write_bytes(lzma.decompress(base64.b64decode(sys.stdin.read())))\" <<'PYEOF'\n{scr_b64}\nPYEOF\n"
    f"PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "
    f"{py} -B {r_scr_par} --city paris_bsg_osm --net-dir {r_base}/nets --out-json {r_base}/out_v41/paris_bsg_osm_v41_20seed_summary.json --mode full --workers 5"
)

for nm, c in [("slc_v41", cmd_slc), ("paris_v41", cmd_par)]:
    print(f"CMD LEN {nm}: {len(c):,} bytes (limit 131,072)")
    assert len(c) < 100000

specs = [
    {
        "description": "v4.1 Real-OSM SLC 700E 20-seed exact-unentered unconfounded SUMO 1.26 (380 runs)",
        "cmd": cmd_slc, "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v41_realosm_slc_20seed", "require_node": "gpu2",
        "vram": 0, "cpu": 5, "ram_mb": 8192, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "v4.1 Real-OSM Salt Lake City 700E SUMO microscopic simulation with exact sim_end-depart unentered delay, unconfounded lockup rate, permissive left turns, and Strong_MP_IncAware (CPU-only, 5 workers)",
    },
    {
        "description": "v4.1 Real-OSM Paris Bd St-Germain 20-seed exact-unentered unconfounded SUMO 1.26 (360 runs)",
        "cmd": cmd_par, "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v41_realosm_paris_20seed", "require_node": "gpu2",
        "vram": 0, "cpu": 5, "ram_mb": 8192, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "v4.1 Real-OSM Paris Bd St-Germain SUMO microscopic simulation with exact sim_end-depart unentered delay, unconfounded lockup rate, and Strong_MP_IncAware (CPU-only, 5 workers)",
    },
]

jsonl_p = root / "artifacts" / "local_data" / "real_osm_v4" / "v41_realosm_jobs.jsonl"
jsonl_p.write_text("\n".join(json.dumps(s) for s in specs) + "\n", encoding="utf-8")
res = subprocess.run([
    r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd",
    "submit-jsonl", "--file", str(jsonl_p), "--trusted", "--json",
], capture_output=True, text=True)
print("SUBMIT RC:", res.returncode)
print(res.stdout)
print(res.stderr)
