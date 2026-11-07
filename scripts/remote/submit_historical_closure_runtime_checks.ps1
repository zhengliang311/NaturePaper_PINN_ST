param([ValidateSet('node001','node002','node003','node004','node005','node006','gpu2')][string[]]$Nodes = @('node001','node002','node003','node004','node005','node006','gpu2'))
$ErrorActionPreference = 'Stop'
$schedulerRoot = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm'
$scheduler = "$schedulerRoot/scheduleurm.cmd"
$queue = Get-Content "$schedulerRoot/state/queue.json" -Raw | ConvertFrom-Json
$probeSource = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'inspect_historical_closure_runtime.py')).Replace("`r`n", "`n")
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($probeSource))
foreach ($node in $Nodes) {
    $signature = "NaturePaper_PINN_ST/historical-closure-runtime-20261107-r1/$node"
    if (@($queue.tasks | Where-Object signature -EQ $signature).Count -ne 0) {
        throw "Existing probe identity for $node; inspect its receipt, do not resubmit"
    }
}
foreach ($node in $Nodes) {
    $account = if ($node -eq 'gpu2') { 'erzhu419' } else { 'zhengliang01' }
    $python = "/home/$account/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python"
    $command = "test -x '$python' && printf '%s' '$encoded' | base64 -d | timeout 45 '$python' -B -"
    & $scheduler submit --project NaturePaper_PINN_ST --description "Current read-only runtime for independent past-information Q3 on $node; no traffic or install" --cmd $command --cwd /tmp --signature "NaturePaper_PINN_ST/historical-closure-runtime-20261107-r1/$node" --require-node $node --cpu 1 --vram 0 --ram-mb 512 --max-auto-retry 0 --protect-from-auto-eviction --skip-launch-staging --env-spec none --env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1 PYTHONHASHSEED=0
    if ($LASTEXITCODE -ne 0) { throw "Probe submission stopped at $node; preserve prior identities" }
}
