"""Verify Suite C DEV calibration JSONs on HPC NFS, preview Suite A causal sweep,
freeze optimal DEV hyperparameters into `calib/frozen_dev_params.json`, and
immediately launch Stage R3 Wave 2 (39 ultra-parallel Suite B shards = 1,940 Real-OSM runs)."""

import base64
import subprocess
import sys

SSH = [
    "ssh", "-o", "ConnectTimeout=15", "-o", "BatchMode=yes",
    "-o", "IdentitiesOnly=yes", "-i", r"C:\Users\Liang\.ssh\id_ed25519",
    "-J", "scheduleurm-gpu1", "zhengliang01@202.197.46.16",
]
PY = "/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"

REMOTE_PY = """
import glob, json, pathlib, sys
from collections import defaultdict

# 1. Preview Suite A single-network causal sweep (700 runs!)
rdir = pathlib.Path('/home/zhengliang01/scheduleurm_work/v6_sumo_stage/results')
g = defaultdict(lambda: defaultdict(list))
for f in sorted(rdir.glob('suite_a_*.json')):
    for r in json.loads(f.read_text())['runs']:
        g[r['scenario']][r['policy']].append(r['total_delay_vehh'])
print('=== SUITE A SINGLE-NETWORK CAUSAL SWEEP (N=20 SEEDS) ===')
for sc in ('ctrl_L120m', 'ctrl_L180m', 'ctrl_L250m', 'ctrl_L350m', 'ctrl_L480m'):
    if sc in g and 'Baseline_Fixed' in g[sc]:
        bs = sum(g[sc]['Baseline_Fixed'])
        row = {p: round(100.0 * (sum(v) - bs) / bs, 2) for p, v in sorted(g[sc].items()) if p != 'Baseline_Fixed'}
        print(f'  {sc:12s} (n={len(g[sc]["Baseline_Fixed"])}, base_mean={bs/len(g[sc]["Baseline_Fixed"]):.1f} veh-h): {row}')

# 2. Freeze Suite C DEV calibration winners
cdir = pathlib.Path('/home/zhengliang01/scheduleurm_work/v6_sumo_stage/calib')
req = ['calib_slc_700e_sb_osm.json', 'calib_paris_bsg_osm.json']
missing = [f for f in req if not (cdir / f).exists()]
if missing:
    print('WAITING_FOR_SUITE_C:', missing)
    sys.exit(2)
out = {'by_city': {}}
print('=== SUITE C DISJOINT DEV CALIBRATION FROZEN WINNERS ===')
for fn in req:
    d = json.loads((cdir / fn).read_text())
    ck = d['city']
    out['by_city'][ck] = {m: mv['best_params'] for m, mv in d['methods'].items()}
    print(f'  {ck}: base_dev={d["baseline_dev"]}')
    for m, mv in d['methods'].items():
        print(f'    {m:16s}: best_dev={mv["best_dev_metrics"]} params={mv["best_params"]}')
(cdir / 'frozen_dev_params.json').write_text(json.dumps(out, indent=2))
print('FROZEN_WRITTEN_OK')
"""

b64 = base64.b64encode(REMOTE_PY.encode("utf-8")).decode("ascii")
r = subprocess.run(SSH + [f'{PY} -c "import base64; exec(base64.b64decode(\'{b64}\').decode())"'], capture_output=True, text=True)
print(r.stdout)
if r.stderr:
    print("STDERR:", r.stderr[:400])
if r.returncode != 0:
    sys.exit(r.returncode)

# Launch Wave 2 (39 shards = 1,940 real-OSM simulations!)
r2 = subprocess.run([sys.executable, "scripts/local/submit_v6_r3_hpc_sharded_suite.py", "--phase", "wave2_b"], capture_output=True, text=True)
print(r2.stdout)
if r2.stderr:
    print("W2_STDERR:", r2.stderr[:400])
sys.exit(r2.returncode)
