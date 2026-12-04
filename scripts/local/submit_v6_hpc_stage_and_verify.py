"""Stage verbatim real-OSM networks + v6 R3 fair SUMO worker onto HPC shared NFS
`/home/zhengliang01/scheduleurm_work/v6_sumo_stage/` and run a 1-run pre-flight SUMO 1.25 verify on node003."""

import base64
import hashlib
import json
import lzma
import pathlib
import subprocess

ROOT = pathlib.Path(r"d:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST")
STAGE = "/home/zhengliang01/scheduleurm_work/v6_sumo_stage"

files_to_stage = [
    ("artifacts/local_data/real_osm_v4/slc_700e_central_real.net.xml", f"{STAGE}/nets/slc_700e_central_real.net.xml"),
    ("artifacts/local_data/real_osm_v4/paris_bsg_real.net.xml", f"{STAGE}/nets/paris_bsg_real.net.xml"),
    ("scripts/remote/v6_audit/run_v6_r3_fair_sumo_worker.py", f"{STAGE}/scripts/run_v6_r3_fair_sumo_worker.py"),
]

# Build a single pure-Python unpacker + SHA256 verifier + HPC SUMO/traci runtime verifier!
manifest = {}
for rel, rpath in files_to_stage:
    raw = (ROOT / rel).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    b64 = base64.b64encode(lzma.compress(raw, preset=9)).decode("ascii")
    manifest[rpath] = {"sha256": sha, "b64": b64, "size": len(raw)}

unpack_py = f"""import base64, glob, hashlib, json, lzma, os, pathlib, subprocess, sys
print("HOST:", os.uname().nodename, "PY:", sys.executable, sys.version.split()[0], flush=True)
for pkg in ("numpy", "scipy", "pandas"):
    try:
        m = __import__(pkg)
        print("  PKG", pkg, getattr(m, "__version__", "ok"), flush=True)
    except Exception as e:
        print("  PKG", pkg, "ERR:", e, flush=True)

manifest = json.loads(sys.stdin.read())
for rpath, info in manifest.items():
    p = pathlib.Path(rpath)
    p.parent.mkdir(parents=True, exist_ok=True)
    raw = lzma.decompress(base64.b64decode(info["b64"]))
    got = hashlib.sha256(raw).hexdigest()
    assert got == info["sha256"], f"SHA256 mismatch on {{rpath}}: {{got}} != {{info['sha256']}}"
    p.write_bytes(raw)
    print(f"STAGED_OK {{rpath}} bytes={{len(raw)}} sha256={{got[:12]}}", flush=True)

# Discover exact sumo, netconvert, and traci paths on HPC!
found = {{}}
for root in (
    "/home/zhengliang01/scheduleurm_work/sumo-1.25.0/site-packages",
    "/home/zhengliang01/scheduleurm_work/python_pkgs/eclipse_sumo_1_25",
    "/home/zhengliang01/scheduleurm_work/runtimes/cfcmt-sumo122-py310-v1",
):
    if not os.path.exists(root):
        continue
    sb = [x for x in glob.glob(root + "/**/sumo", recursive=True) if os.path.isfile(x) and os.access(x, os.X_OK)]
    nc = [x for x in glob.glob(root + "/**/netconvert", recursive=True) if os.path.isfile(x) and os.access(x, os.X_OK)]
    tr = glob.glob(root + "/**/traci/__init__.py", recursive=True)
    print("SCAN", root, "sumo=", sb[:3], "nc=", nc[:3], "traci=", tr[:2], flush=True)
    for b in sb[:2]:
        try:
            out = subprocess.check_output([b, "--version"], text=True, stderr=subprocess.STDOUT)
            print("  SUMO_VERSION:", b, "->", out.splitlines()[0], flush=True)
            if "sumo_bin" not in found:
                found["sumo_bin"] = b
        except Exception as e:
            print("  SUMO_ERR:", b, e, flush=True)
    if nc and "netconvert_bin" not in found:
        found["netconvert_bin"] = nc[0]
    if tr and "traci_parent" not in found:
        found["traci_parent"] = str(pathlib.Path(tr[0]).parent.parent)

# Also check python venv site-packages for traci!
try:
    import traci
    found["traci_in_venv"] = traci.__file__
except Exception as e:
    print("  traci_in_venv:", e, flush=True)

cfg_p = pathlib.Path("{STAGE}/hpc_runtime_verified.json")
found["python_bin"] = sys.executable
cfg_p.write_text(json.dumps(found, indent=2), encoding="utf-8")
print("RUNTIME_JSON:", json.dumps(found), flush=True)

# Run a 1-run quick sanity test of run_v6_r3_fair_sumo_worker.py on Paris seed 999!
cmd = [
    sys.executable, "{STAGE}/scripts/run_v6_r3_fair_sumo_worker.py",
    "--mode", "suite_b_main", "--city", "paris_bsg_osm", "--seeds", "999",
    "--policies", "Baseline_Fixed", "--net-dir", "{STAGE}/nets",
    "--work-dir", "{STAGE}/work", "--out-json", "{STAGE}/preflight_paris_s999.json",
    "--workers", "1",
]
if found.get("sumo_bin"):
    cmd += ["--sumo-bin", found["sumo_bin"]]
if found.get("netconvert_bin"):
    cmd += ["--netconvert-bin", found["netconvert_bin"]]
if found.get("traci_parent"):
    cmd += ["--sumo-tools", found["traci_parent"]]
r = subprocess.run(cmd, capture_output=True, text=True)
print("PREFLIGHT_SUMO_RC:", r.returncode, flush=True)
print(r.stdout[-600:], flush=True)
if r.stderr:
    print("PREFLIGHT_STDERR:", r.stderr[-600:], flush=True)
assert r.returncode == 0, "Preflight SUMO failed!"
"""

unpack_b64 = base64.b64encode(unpack_py.encode("utf-8")).decode("ascii")
manifest_b64 = base64.b64encode(lzma.compress(json.dumps(manifest).encode("utf-8"), preset=6)).decode("ascii")
wrapped_m = "\n".join(manifest_b64[i : i + 120] for i in range(0, len(manifest_b64), 120))

# PURE LF-ONLY bash command! Zero CRLF!
bash_cmd = "\n".join([
    'PY="/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"',
    'test -x "$PY" || PY="/home/zhengliang01/scheduleurm_work/paperb_env/bin/python3"',
    'echo "USING_PY=$PY"',
    f'mkdir -p {STAGE}',
    f'cat <<\'MEOF\' > {STAGE}/stage_bundle.b64',
    wrapped_m,
    'MEOF',
    f'"$PY" -c "import base64,lzma,pathlib; print(lzma.decompress(base64.b64decode(pathlib.Path(\'{STAGE}/stage_bundle.b64\').read_text())).decode())" | "$PY" -c "import base64; exec(base64.b64decode(\'{unpack_b64}\').decode())"',
])

spec = {
    "description": "v6 R3 stage real-OSM nets & worker to HPC NFS + verify SUMO 1.25 preflight on node003",
    "cmd": bash_cmd,
    "cwd": "/home/zhengliang01/scheduleurm_work",
    "signature": "v6_r3_hpc_stage_and_preflight_n3",
    "require_node": "node003",
    "vram": 0, "cpu": 2, "ram_mb": 4096, "max_auto_retry": 0, "priority": "high",
    "allow_cpu_training": True,
    "cpu_training_justification": "Stage verbatim real-OSM networks and run 1-seed SUMO 1.25 preflight verification on HPC node003",
}

p = ROOT / "artifacts" / "local_data" / "v6_jobs" / "hpc_stage_preflight.jsonl"
p.write_text(json.dumps(spec) + "\n", encoding="utf-8", newline="\n")
res = subprocess.run(
    [r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd", "submit-jsonl", "--file", str(p), "--trusted", "--json"],
    capture_output=True, text=True,
)
print("SUBMIT RC:", res.returncode)
print(res.stdout)
if res.stderr:
    print("STDERR:", res.stderr)
