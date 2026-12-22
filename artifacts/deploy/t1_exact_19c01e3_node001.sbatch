#!/bin/bash
#SBATCH --job-name=t1exact-19c01e3
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --nodelist=node001
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=02:00:00
#SBATCH --output=/home/zhengliang01/scheduleurm_work/t1_exact_19c01e3_node001/slurm-%j.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/t1_exact_19c01e3_node001/slurm-%j.err

set -euo pipefail

source_dir=/home/zhengliang01/nature_signalcontrol_qualification/t1_exact_19c01e3_src
run_dir=/home/zhengliang01/scheduleurm_work/t1_exact_19c01e3_node001/run
python_bin=/home/zhengliang01/scheduleurm_work/conda_envs/mcwm-cpu-py310-v1/bin/python
source_commit=19c01e32d10fb29ab1fe133b2ed8df57d8867477
server_ack=ACK_SERVER_ONLY_T1_DOWNSTREAM_EXACT_LTM_OFFGRID_V01

test ! -e "$run_dir"
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1

cd "$source_dir"
"$python_bin" -B -c "import platform,socket,numpy; print(socket.gethostname(),platform.python_version(),numpy.__version__)"
"$python_bin" -B -c "import importlib.util,json; from pathlib import Path; root=Path('.').resolve(); p=root/'scripts/experiments/run_t1_downstream_exact_ltm_offgrid_inversion_v01.py'; spec=importlib.util.spec_from_file_location('t1_exact_remote_preflight',p); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); cfg=json.loads((root/'configs/physics/t1_downstream_exact_ltm_offgrid_inversion_v0.1.json').read_text()); ctx=m._validate_contract(cfg); m._require_server_execution(cfg,'ACK_SERVER_ONLY_T1_DOWNSTREAM_EXACT_LTM_OFFGRID_V01'); b=m._derived_budget(cfg)['maximum']; assert (len(ctx['references']),len(ctx['global_profiles']))==(8,256); assert (b['maximum_ltm_run_count'],b['reference_ctm_run_count'],b['maximum_total_solver_steps'],b['maximum_ltm_link_steps'],b['maximum_ctm_cell_updates'],b['maximum_exact_objective_evaluations'])==(18952,8,68256000,341136000,2880000,83968); print('REMOTE_PREFLIGHT_OK')"
"$python_bin" -B scripts/experiments/run_t1_downstream_exact_ltm_offgrid_inversion_v01.py \
  --config configs/physics/t1_downstream_exact_ltm_offgrid_inversion_v0.1.json \
  --output-dir "$run_dir" \
  --source-commit "$source_commit" \
  --server-execution-ack "$server_ack"
