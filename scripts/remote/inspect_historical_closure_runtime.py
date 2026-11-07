"""Read current dependencies and physical cores; no traffic, fitting or installation."""
import json
import os
import platform
import subprocess
import sys

import numpy as np
import scipy
from threadpoolctl import threadpool_info

KEYS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "PYTHONNOUSERSITE", "PYTHONHASHSEED")
affinity = sorted(os.sched_getaffinity(0))
cores = {}
for line in subprocess.check_output(["lscpu", "-p=CPU,CORE,SOCKET"], text=True).splitlines():
    if line.startswith("#") or not line:
        continue
    cpu, core, socket = map(int, line.split(","))
    if cpu in affinity:
        cores.setdefault((socket, core), cpu)
runtime = {"system": platform.system(), "machine": platform.machine(), "kernel": platform.release(),
    "hostname": platform.node(), "python_executable": sys.executable,
    "python_version": platform.python_version(), "numpy_version": np.__version__, "numpy_file": np.__file__,
    "float64_itemsize": np.dtype(np.float64).itemsize, "cpu_affinity": affinity,
    "thread_environment": {key: os.environ.get(key) for key in KEYS}}
pools = threadpool_info()
ready = (runtime["system"] == "Linux" and runtime["python_version"] == "3.11.15"
    and np.__version__ == "2.0.2" and scipy.__version__ == "1.13.1" and bool(cores)
    and all(pool["num_threads"] == 1 for pool in pools)
    and all(runtime["thread_environment"][key] == ("0" if key == "PYTHONHASHSEED" else "1") for key in KEYS))
print(json.dumps({"runtime": runtime, "scipy_version": scipy.__version__,
    "physical_cpu_ids": sorted(cores.values()), "threadpools": pools,
    "dependencies_match": ready, "scientific_admission": False, "new_physical_solutions": 0}))
raise SystemExit(0 if ready else 2)
