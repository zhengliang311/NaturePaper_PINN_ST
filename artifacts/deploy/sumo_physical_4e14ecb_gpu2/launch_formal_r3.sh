#!/usr/bin/env bash
set -euo pipefail

run_root=/home/erzhu419/NaturePaper_PINN_ST_runs/sumo_physical_4e14ecbd270_20260920_r3
output_dir="$run_root/formal_output"
pid_file="$run_root/formal.pid"
launch_lock="$run_root/formal_launch.lock"
export SUMO_HOME=/home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo

if pgrep -af '[r]un_m_core_event_propagation_physical_recalibration_v01.py' >/dev/null; then
  echo DUPLICATE_RUNNER_FOUND
  exit 31
fi
if [[ -e "$output_dir" || -e "$pid_file" || -e "$launch_lock" ]]; then
  echo FORMAL_TARGET_ALREADY_USED
  exit 32
fi
mkdir "$launch_lock"
cd "$run_root/source"

nohup /home/erzhu419/miniconda3/envs/csbapr/bin/python -B \
  scripts/sumo/run_m_core_event_propagation_physical_recalibration_v01.py \
  --config configs/physics/m_core_event_propagation_sumo_physical_recalibration_v0.1.json \
  --output-dir "$output_dir" \
  --sumo-binary /home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/bin/sumo \
  --netconvert-binary /home/erzhu419/NaturePaper_PINN_ST_envs/sumo-1.25-pytarget/sumo/bin/netconvert \
  --server-execution-ack RUN_M_CORE_PHYSICAL_RECALIBRATION_ON_DECLARED_LINUX_SERVER \
  > "$run_root/launcher.stdout.log" \
  2> "$run_root/launcher.stderr.log" \
  < /dev/null &

formal_pid=$!
printf '%s\n' "$formal_pid" > "$pid_file"
printf 'FORMAL_PID=%s\nSUMO_HOME=%s\n' "$formal_pid" "$SUMO_HOME"
sleep 1
if kill -0 "$formal_pid" 2>/dev/null; then
  ps -o pid,ppid,stat,etime,args -p "$formal_pid"
else
  wait "$formal_pid"
fi
