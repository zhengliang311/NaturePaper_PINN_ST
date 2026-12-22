#!/bin/bash
#SBATCH --job-name=t1_setvalued
#SBATCH --partition=cpu
#SBATCH --nodelist=node001
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=04:00:00
#SBATCH --output=/home/zhengliang01/scheduleurm_work/NaturePaper_PINN_ST/t1_setvalued_e89de75/slurm-%j.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/NaturePaper_PINN_ST/t1_setvalued_e89de75/slurm-%j.err

set -euo pipefail

export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1

base=/home/zhengliang01/scheduleurm_work/NaturePaper_PINN_ST/t1_setvalued_e89de75
package=${base}/t1_setvalued_e89de75
output=${base}/result_e89de75_node001
python_bin=/home/zhengliang01/scheduleurm_work/conda_envs/mcwm-cpu-py310-v1/bin/python

"${python_bin}" \
  "${package}/scripts/experiments/run_t1_downstream_mechanism_family_feasibility_extent_v01.py" \
  --config "${package}/configs/physics/t1_downstream_mechanism_family_feasibility_extent_v0.1.json" \
  --output-dir "${output}" \
  --source-commit e89de7518478 \
  --server-execution-ack ACK_SERVER_ONLY_T1_MECHANISM_FAMILY_FEASIBILITY_EXTENT_V01
