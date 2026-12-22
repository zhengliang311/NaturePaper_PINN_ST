#!/usr/bin/env bash
set -euo pipefail

stage_dir="/home/erzhu419/NaturePaper_PINN_ST_runs/t1_rplus_rgdiag_8d9dff6_stage"
python_bin="/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python"
output_dir="/home/erzhu419/NaturePaper_PINN_ST_runs/t1_rplus_rgdiag_8d9dff6_formal_r1"

if [[ -e "${output_dir}" ]]; then
  echo "RG diagnostic output directory already exists" >&2
  exit 1
fi

export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export PYTHONUNBUFFERED=1

cd "${stage_dir}"
exec "${python_bin}" -u \
  scripts/experiments/run_t1_rplus_rg_cross_generator_diagnostic_v01.py \
  --config configs/physics/t1_rplus_rg_cross_generator_diagnostic_v0.1.json \
  --output-dir "${output_dir}" \
  --source-commit 8d9dff6 \
  --server-execution-ack ACK_SERVER_ONLY_T1_RPLUS_RG_CROSS_GENERATOR_DIAGNOSTIC_V01
