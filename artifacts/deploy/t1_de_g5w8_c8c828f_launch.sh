#!/usr/bin/env bash
set -euo pipefail

run_root=/home/erzhu419/NaturePaper_PINN_ST_runs/t1_de_g5w8_c8c828f
source_root="${run_root}/source"
output_root="${run_root}/output"
python_bin=/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python

test -d "${source_root}"
test ! -e "${output_root}"
test ! -e "${run_root}/run.pid"
cd "${source_root}"

nohup env \
    PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    "${python_bin}" \
    scripts/experiments/run_t1_de_global_search_g5_w8_cross_generator_v01.py \
    --config configs/physics/t1_de_global_search_g5_w8_cross_generator_v0.1.json \
    --output-dir "${output_root}" \
    --source-commit c8c828f \
    --server-execution-ack ACK_SERVER_ONLY_T1_DE_GLOBAL_SEARCH_G5_W8_CROSS_GENERATOR_V01 \
    > "${run_root}/launcher.log" 2>&1 &
pid=$!
printf '%s\n' "${pid}" > "${run_root}/run.pid"
sleep 5
kill -0 "${pid}"
printf 'FORMAL_PID=%s\n' "${pid}"
tail -n 20 "${output_root}/run.log"
