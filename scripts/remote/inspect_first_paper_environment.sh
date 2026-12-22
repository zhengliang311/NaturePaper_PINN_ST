#!/bin/bash
# Environment metadata only: no project inputs, solvers, installation or GPU allocation.
set -u
printf 'node=%s user=%s\n' "$(hostname)" "$(id -un)"
uname -srm
getconf GNU_LIBC_VERSION
getconf _NPROCESSORS_ONLN
df -Pk "$HOME" | tail -n 1
for executable in \
  /usr/bin/python /usr/bin/python3 \
  "$HOME/miniconda3/bin/python" "$HOME/anaconda3/bin/python" \
  "$HOME/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python" \
  "$HOME/scheduleurm_work/conda_envs/mcwm-cpu-py310-v1/bin/python"; do
  if [ -x "$executable" ]; then
    printf 'interpreter=%s\n' "$executable"
    timeout 12 "$executable" -c 'import sys,json,platform; print(json.dumps({"python":sys.version,"prefix":sys.prefix,"libc":platform.libc_ver()}))'
    timeout 12 "$executable" -c '
import importlib,json
result={}
for name in ("numpy","scipy"):
    try:
        module=importlib.import_module(name)
        result[name]={"available":True,"version":module.__version__}
    except ImportError as exc:
        result[name]={"available":False,"detail":str(exc)}
print(json.dumps(result))'
  fi
done
for manager in "$HOME/miniconda3/bin/conda" "$HOME/anaconda3/bin/conda"; do
  if [ -x "$manager" ]; then timeout 15 "$manager" env list; fi
done
for smi in /usr/bin/nvidia-smi /cm/local/apps/cuda-driver/libs/535.261.03/bin/nvidia-smi; do
  if [ -x "$smi" ]; then
    timeout 8 "$smi" --query-gpu=name,uuid,driver_version,memory.total --format=csv,noheader
    break
  fi
done
printf 'ENV_INVENTORY_COMPLETE\n'
