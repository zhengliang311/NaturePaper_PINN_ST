"""Read-only CPU dependency and physical-core inventory for the new Q2 batch."""
import json
import os
import platform
import subprocess
import sys

import numpy as np
import scipy
from threadpoolctl import threadpool_info

keys = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
        "PYTHONNOUSERSITE", "PYTHONHASHSEED")
affinity = sorted(os.sched_getaffinity(0))
topology = subprocess.check_output(["lscpu", "-p=CPU,CORE,SOCKET"], text=True)
cores = {}
for line in topology.splitlines():
    if line.startswith("#") or not line.strip():
        continue
    cpu, core, socket = map(int, line.split(","))
    if cpu in affinity:
        cores.setdefault((socket, core), cpu)
runtime = {"system": platform.system(), "machine": platform.machine(),
    "kernel": platform.release(), "hostname": platform.node(),
    "python_executable": sys.executable, "python_version": platform.python_version(),
    "numpy_version": np.__version__, "numpy_file": np.__file__,
    "float64_itemsize": np.dtype(np.float64).itemsize,
    "cpu_affinity": affinity, "thread_environment": {key: os.environ.get(key) for key in keys}}
pools = threadpool_info()
ok = (platform.system() == "Linux" and platform.python_version() == "3.11.15"
      and np.__version__ == "2.0.2" and scipy.__version__ == "1.13.1"
      and len(cores) >= 86 and all(p["num_threads"] == 1 for p in pools)
      and all(runtime["thread_environment"][k] == ("0" if k == "PYTHONHASHSEED" else "1") for k in keys))
print(json.dumps({"runtime": runtime, "scipy_version": scipy.__version__,
    "physical_cpu_ids": sorted(cores.values()), "threadpools": pools,
    "dependencies_match": ok, "scientific_admission": False,
    "new_physical_solutions": 0}, sort_keys=True))
raise SystemExit(0 if ok else 2)
