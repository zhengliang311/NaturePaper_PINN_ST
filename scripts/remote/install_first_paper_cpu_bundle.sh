#!/bin/bash
# Offline userspace installation only; preserve every existing environment.
set -euo pipefail
bundle=$1
destination=$2
test -f "$bundle/download-summary.json"
test ! -e "$destination"
mkdir "$destination"
archive="$bundle/cpython-3.11.15+20260807-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz"
tar -xzf "$archive" -C "$destination"
interpreter="$destination/python/bin/python3.11"
# Check this actual binary's loader/library resolution before running it.
readelf -l "$interpreter" | sed -n '/interpreter/p'
dependencies=$(ldd "$interpreter")
printf '%s\n' "$dependencies"
if printf '%s\n' "$dependencies" | grep -q 'not found'; then exit 2; fi
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
"$interpreter" -m venv --copies "$destination/venv"
runtime="$destination/venv/bin/python"
"$runtime" -m pip install --no-index --no-cache-dir --only-binary=:all: "$bundle"/*.whl
"$runtime" -m pip check
"$runtime" - "$destination" <<'PY'
import importlib.metadata as md
import json
import pathlib
import platform
import sys
import numpy
import scipy
import pandas
import pyarrow
import pydantic
import yaml
import ruamel.yaml
import cryptography
from threadpoolctl import threadpool_info

result = {
    "status": "CPU_BASE_INSTALLED_IMPORTS_VERIFIED_NOT_SCIENTIFIC_ADMISSION",
    "node": platform.node(),
    "python": sys.version,
    "interpreter": sys.executable,
    "libc": platform.libc_ver(),
    "distributions": dict(sorted((d.metadata['Name'], d.version) for d in md.distributions())),
    "threadpools": threadpool_info(),
    "traffic_or_training_performed": False,
}
pathlib.Path(sys.argv[1], "installation-summary.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result), flush=True)
PY
printf 'CPU_BASE_INSTALL_COMPLETE\n'
