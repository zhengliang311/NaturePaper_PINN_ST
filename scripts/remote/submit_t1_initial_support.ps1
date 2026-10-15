param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$SourceCommit)
$ErrorActionPreference = 'Stop'
$scheduler = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm/scheduleurm.cmd'
$sourcePath = 'scripts/read_t1_initial_support.py'
& git diff --quiet $SourceCommit -- $sourcePath
if ($LASTEXITCODE -ne 0) { throw 'Reader differs from the committed source; do not submit' }
$source = ((& git show "${SourceCommit}:$sourcePath") -join "`n") + "`n"
if ($LASTEXITCODE -ne 0) { throw 'Committed reader unavailable' }
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($source))
$root = '/home/erzhu419/NaturePaper_PINN_ST_runs'
$stage = "$root/t1_initial_support_$($SourceCommit.Substring(0,7))_stage"
$output = "$root/t1_initial_support_$($SourceCommit.Substring(0,7))_r1"
$python = '/home/erzhu419/NaturePaper_PINN_ST_envs/pinn_py311_torch260_cu118/bin/python'
$likelihood = "$root/t1_stratified_973aa87_r1/smc-results/likelihood-calls.jsonl"
$inputFile = "$root/t1_train_tune_6a18a97_r1/dataset-results/inference-inputs.json"
# No replacement of an existing stage/run after an unknown launch outcome.
$command = "test -x '$python' && test -r '$likelihood' && test -r '$inputFile' && test ! -e '$output' && mkdir '$stage' && printf '%s' '$encoded' | base64 -d > '$stage/read_t1_initial_support.py' && taskset -c 23 timeout 35 '$python' -B '$stage/read_t1_initial_support.py' --output-dir '$output' --source-commit '$SourceCommit'"
& $scheduler submit --project NaturePaper_PINN_ST --description 'Join 64 existing initial ZERO records with issue-visible counts; no traffic or evaluation labels' --cmd $command --cwd /tmp --signature 'NaturePaper_PINN_ST/initial-zero-support-readout-20261015' --require-node gpu2 --cpu 1 --vram 0 --ram-mb 512 --max-auto-retry 0 --protect-from-auto-eviction --skip-launch-staging --env-spec none --env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1 PYTHONHASHSEED=0
if ($LASTEXITCODE -ne 0) { throw 'Submission failed; inspect task identity before any further submission' }
