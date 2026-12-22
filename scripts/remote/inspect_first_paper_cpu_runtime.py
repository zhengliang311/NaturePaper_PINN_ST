"""Read the installed CPU base on one node; perform no traffic calculation."""
import importlib
import importlib.metadata as md
import json
import os
import pathlib
import platform
import sys

prefix = pathlib.Path(sys.prefix).parent
installation = prefix / "installation-summary.json"
result = {
    "requested_node": os.environ["PINN_EXPECTED_NODE"],
    "hostname": platform.node(),
    "interpreter": sys.executable,
    "python": platform.python_version(),
    "libc": platform.libc_ver(),
    "cpu_affinity": sorted(os.sched_getaffinity(0)),
    "installation_record": str(installation),
    "traffic_or_training_performed": False,
    "scientific_admission": False,
}
errors = []
try:
    record = json.loads(installation.read_text())
    result["installed_on"] = record["node"]
    for module in ("numpy", "scipy.linalg", "pandas", "pyarrow", "pydantic", "yaml", "ruamel.yaml", "cryptography"):
        importlib.import_module(module)
    from threadpoolctl import threadpool_info
    result["distributions"] = {
        name: md.version(name) for name in ("numpy", "scipy", "pandas", "pyarrow", "pydantic", "threadpoolctl")
    }
    result["threadpools"] = threadpool_info()
    if result["python"] != "3.11.15":
        errors.append("Python differs from installed CPU base")
    for name, version in result["distributions"].items():
        if version != record["distributions"][name]:
            errors.append(f"Installed version differs for {name}")
    if not result["threadpools"] or any(p["num_threads"] != 1 for p in result["threadpools"]):
        errors.append("BLAS single-thread setting not confirmed")
except Exception as exc:
    errors.append(f"{type(exc).__name__}: {exc}")
result["errors"] = errors
result["status"] = "CPU_RUNTIME_IMPORTS_VERIFIED" if not errors else "CPU_RUNTIME_NOT_READY"
print(json.dumps(result, sort_keys=True), flush=True)
sys.exit(2 if errors else 0)
