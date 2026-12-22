#!/bin/bash
#SBATCH --job-name=t1offgrid-eb43e31-r2
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --nodelist=node001
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --output=/home/zhengliang01/scheduleurm_work/t1_offgrid_eb43e31_r2_node001/slurm-%j.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/t1_offgrid_eb43e31_r2_node001/slurm-%j.err

set -euo pipefail

source_dir=/home/zhengliang01/nature_signalcontrol_qualification/t1_offgrid_eb43e31_src_r2
run_dir=/home/zhengliang01/scheduleurm_work/t1_offgrid_eb43e31_r2_node001/run
python_bin=/home/zhengliang01/scheduleurm_work/conda_envs/mcwm-cpu-py310-v1/bin/python

test ! -e "$run_dir"
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1

cd "$source_dir"
"$python_bin" -B -c "import platform, socket, numpy; print(socket.gethostname(), platform.python_version(), numpy.__version__)"
"$python_bin" -B scripts/experiments/run_t1_downstream_offgrid_tensor_trilinear_challenge_v01.py \
  --config configs/physics/t1_downstream_offgrid_tensor_trilinear_challenge_v0.1.json \
  --output-dir "$run_dir" \
  --source-commit eb43e315a593ab49517d532a2d87085db6acb135 \
  --server-execution-ack ACK_SERVER_ONLY_T1_DOWNSTREAM_OFFGRID_TRILINEAR_V01
