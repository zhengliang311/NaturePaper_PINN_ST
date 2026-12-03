import base64, json, lzma, pathlib, subprocess

root = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
net_dir = root / "artifacts" / "local_data" / "real_osm_v4"
script_p = root / "scripts" / "remote" / "v3_s3_s4" / "run_v4_real_osm_sumo_20seed.py"

py = "/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
r_base = "/home/erzhu419/NaturePaper_PINN_ST_runs/v4_flagship/real_osm_20seed"


def b64_lzma_str(p: pathlib.Path) -> str:
    return base64.b64encode(lzma.compress(p.read_bytes(), preset=9)).decode("ascii")


def wrap(s: str) -> str:
    return "\n".join(s[i : i + 120] for i in range(0, len(s), 120))


scr_b64 = wrap(b64_lzma_str(script_p))
slc_raw = b64_lzma_str(net_dir / "slc_700e_central_real_compat.net.xml")
mid = len(slc_raw) // 2
slc_p1, slc_p2 = wrap(slc_raw[:mid]), wrap(slc_raw[mid:])
par_b64 = wrap(b64_lzma_str(net_dir / "paris_bsg_real_compat.net.xml"))

r_slc_net = f"{r_base}/nets/slc_700e_central_real.net.xml"
r_par_net = f"{r_base}/nets/paris_bsg_real.net.xml"
r_scr_slc = f"{r_base}/scripts/run_v4_real_osm_sumo_20seed_slc.py"
r_scr_par = f"{r_base}/scripts/run_v4_real_osm_sumo_20seed_paris.py"

# Task 1: Stage first half of SLC real OSM compat net.xml (~67 KB cmd << 128 KB)
cmd_stage_slc = (
    f"mkdir -p {r_base}/nets {r_base}/scripts {r_base}/out && "
    f"rm -f {r_base}/nets/slc.p1.done && "
    f"cat > {r_base}/nets/slc.p1 <<'P1EOF'\n{slc_p1}\nP1EOF\n"
    f"touch {r_base}/nets/slc.p1.done && echo STAGED_SLC_P1"
)

# Task 2: Assemble SLC net.xml + run full 20-seed Real-OSM SLC 700 East (~85 KB cmd << 128 KB)
cmd_slc = (
    f"mkdir -p {r_base}/nets {r_base}/scripts {r_base}/out && "
    f"cat > {r_base}/nets/slc.p2 <<'P2EOF'\n{slc_p2}\nP2EOF\n"
    f"{py} -c \"import sys,base64,lzma,pathlib; pathlib.Path('{r_scr_slc}').write_bytes(lzma.decompress(base64.b64decode(sys.stdin.read())))\" <<'PYEOF'\n{scr_b64}\nPYEOF\n"
    f"for i in $(seq 1 180); do [ -f {r_base}/nets/slc.p1.done ] && break; sleep 1; done && "
    f"test -f {r_base}/nets/slc.p1.done && "
    f"{py} -c \"import base64,lzma,pathlib; p=pathlib.Path('{r_base}/nets'); s=(p/'slc.p1').read_text()+(p/'slc.p2').read_text(); pathlib.Path('{r_slc_net}').write_bytes(lzma.decompress(base64.b64decode(s)))\" && "
    f"PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "
    f"{py} -B {r_scr_slc} --city slc_700e_osm --net-dir {r_base}/nets --out-json {r_base}/out/slc_700e_osm_20seed_summary.json --mode full --workers 5"
)

# Task 3: Stage Paris real OSM compat net.xml + run full 20-seed Real-OSM Paris Bd St-Germain (~92 KB cmd << 128 KB)
cmd_par = (
    f"mkdir -p {r_base}/nets {r_base}/scripts {r_base}/out && "
    f"{py} -c \"import sys,base64,lzma,pathlib; pathlib.Path('{r_par_net}').write_bytes(lzma.decompress(base64.b64decode(sys.stdin.read())))\" <<'NETEOF'\n{par_b64}\nNETEOF\n"
    f"{py} -c \"import sys,base64,lzma,pathlib; pathlib.Path('{r_scr_par}').write_bytes(lzma.decompress(base64.b64decode(sys.stdin.read())))\" <<'PYEOF'\n{scr_b64}\nPYEOF\n"
    f"PYTHONNOUSERSITE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 "
    f"{py} -B {r_scr_par} --city paris_bsg_osm --net-dir {r_base}/nets --out-json {r_base}/out/paris_bsg_osm_20seed_summary.json --mode full --workers 5"
)

for nm, c in [("stage_slc_p1", cmd_stage_slc), ("slc_full", cmd_slc), ("paris_full", cmd_par)]:
    print(f"CMD LEN {nm}: {len(c):,} bytes (limit 131,072)")
    assert len(c) < 115000, f"{nm} too large!"

specs = [
    {
        "description": "v4 Stage SLC 700E real-OSM net part 1 (~1s)",
        "cmd": cmd_stage_slc, "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v4_stage_slc_p1_r2", "require_node": "gpu2",
        "vram": 0, "cpu": 1, "ram_mb": 1024, "max_auto_retry": 0, "priority": "high",
        "allow_cpu_training": True,
        "cpu_training_justification": "Stage first half of sanitized Salt Lake City 700 East OpenStreetMap SUMO network (<1s CPU)",
    },
    {
        "description": "v4 Real-OSM Salt Lake City 700E 20-seed blind SUMO 1.26 (360 runs, r2)",
        "cmd": cmd_slc, "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v4_realosm_slc_20seed_r2", "require_node": "gpu2",
        "vram": 0, "cpu": 5, "ram_mb": 8192, "max_auto_retry": 0,
        "allow_cpu_training": True,
        "cpu_training_justification": "Real-OpenStreetMap Salt Lake City 700E SUMO microscopic simulation (CPU-only, 5 workers, ~12 min)",
    },
    {
        "description": "v4 Real-OSM Paris Bd St-Germain 20-seed blind SUMO 1.26 (340 runs, r2)",
        "cmd": cmd_par, "cwd": "/home/erzhu419/NaturePaper_PINN_ST_runs",
        "signature": "v4_realosm_paris_20seed_r2", "require_node": "gpu2",
        "vram": 0, "cpu": 5, "ram_mb": 8192, "max_auto_retry": 0,
        "allow_cpu_training": True,
        "cpu_training_justification": "Real-OpenStreetMap Paris Bd St-Germain SUMO microscopic simulation (CPU-only, 5 workers, ~12 min)",
    },
]

jsonl_p = root / "artifacts" / "local_data" / "real_osm_v4" / "v4_realosm_jobs_r2.jsonl"
jsonl_p.write_text("\n".join(json.dumps(s) for s in specs) + "\n", encoding="utf-8")
res = subprocess.run([
    r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd",
    "submit-jsonl", "--file", str(jsonl_p), "--trusted", "--json",
], capture_output=True, text=True)
print("SUBMIT RC:", res.returncode)
print(res.stdout)
print(res.stderr)
