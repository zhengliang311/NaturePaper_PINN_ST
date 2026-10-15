param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$SourceCommit)
$ErrorActionPreference = 'Stop'
$schedulerRoot = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm'
$scheduler = "$schedulerRoot/venv/Scripts/scheduleurm.exe"
$env:SCHEDULEURM_STATE_DIR = "$schedulerRoot/state"
$env:SCHEDULEURM_NODES_FILE = "$schedulerRoot/state/nodes.json"
$env:SCHEDULEURM_PROBE_ROUTE_MAX_WORKERS = '1'
$env:SCHEDULEURM_PROBE_ALL_MAX_WORKERS = '2'
$env:SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS = '0'
$env:SCHEDULEURM_MIGRATION_MAX_PER_DISPATCH = '0'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$root = '/home/erzhu419/NaturePaper_PINN_ST_runs'
$stem = "t1_lattice_$($SourceCommit.Substring(0,7))"
$source = "$root/${stem}_stage/source"
$batch = "$root/${stem}_r1"
$python = '/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python'
$config = "$source/configs/physics/t1_lattice_supply_smc_development_design.json"
$profile = "$source/configs/environments/t1_lattice_supply_smc_cpu_runtime.json"
$dataset = "$root/t1_train_tune_6a18a97_r1"
# P000..P011 use distinct physical cores confirmed by t0180. Scheduler admits
# only the resources currently free; a queued panel is not duplicated elsewhere.
foreach ($index in 0..11) {
    $panel = 'P{0:D3}' -f $index
    $output = "$batch/$panel"
    $receipt = "$batch/$panel-parent-exit.json"
    $wall = if ($index % 2 -eq 0) { 2400 } else { 4200 }
    # These wrapper limits cover both fixed scientific stages plus recording I/O;
    # the two scientific limits remain 900/1800 seconds each inside the children.
    $command = "test -s '$root/${stem}_stage/deployment-ready.json' && test -r '$dataset/dataset-results/inference-inputs.json' && { if test -e '$output' || test -e '$receipt'; then exit 78; fi; taskset -c $index timeout $wall '$python' -B '$source/scripts/remote/run_t1_lattice_supply_smc.py' --config '$config' --runtime-profile '$profile' --dataset-dir '$dataset' --output-dir '$output' --source-commit '$SourceCommit' --panel-index $index --cpu $index; code=`$?; printf '{`"source_commit`":`"$SourceCommit`",`"panel_index`":$index,`"exit_code`":%s}\n' `"`$code`" > '$receipt'; exit `$code; }"
    & $scheduler submit --project NaturePaper_PINN_ST --description "Fixed same-information lattice R $panel; paired ZERO/POSITIVE and automatic independent readout; no evaluation labels" --cmd $command --cwd $source --signature "NaturePaper_PINN_ST/lattice-r-20261015/$panel" --require-node gpu2 --cpu 1 --vram 0 --ram-mb 768 --max-auto-retry 0 --protect-from-auto-eviction --skip-launch-staging --env-spec none --allow-cpu-training --cpu-training-justification 'CPU-only exact traffic forward numerical inference, not neural training; train_tune is the name of an existing input-only dataset.' --allow-no-ckpt --env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1 PYTHONHASHSEED=0
    if ($LASTEXITCODE -ne 0) { throw "Submission stopped at $panel; inspect assigned identities before continuing, never repeat the batch blindly" }
}
