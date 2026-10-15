param([Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$SourceCommit,
      [ValidateSet('readiness','science')][string]$Phase = 'readiness')
$ErrorActionPreference = 'Stop'
$schedulerRoot = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm'
$scheduler = "$schedulerRoot/venv/Scripts/scheduleurm.exe"
$env:SCHEDULEURM_STATE_DIR = "$schedulerRoot/state"
$env:SCHEDULEURM_NODES_FILE = "$schedulerRoot/state/nodes.json"
$env:SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS = '0'
$env:SCHEDULEURM_MIGRATION_MAX_PER_DISPATCH = '0'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$stem = "t1_outer_$($SourceCommit.Substring(0,7))"
$stage = "/home/zhengliang01/NaturePaper_PINN_ST_runs/${stem}_stage"
$source = "$stage/source"
$manifest = "$stage/event-manifest.json"
$python = '/home/zhengliang01/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2/venv/bin/python'
$batchPath = '/home/zhengliang01/NaturePaper_PINN_ST_envs/git_2_54_0_20261015_r2/bin:/usr/local/bin:/usr/bin:/bin'
# This guard prevents a second submission of the same pool, including a queued one.
$queue = Get-Content "$schedulerRoot/state/queue.json" -Raw | ConvertFrom-Json
$nodes = @('node004','node005','node006')
foreach ($node in $nodes) {
    $signature = "NaturePaper_PINN_ST/inventory-outer-20261015/$SourceCommit/$Phase/$node"
    if (@($queue.tasks | Where-Object signature -EQ $signature).Count -ne 0) {
        throw "An existing scheduler identity already covers $Phase/$node; inspect instead of resubmitting"
    }
}
foreach ($node in $nodes) {
    if ($Phase -eq 'readiness') {
        $cores = 1
        $ram = 512
        $command = "taskset -c 0 timeout 100 '$python' -B '$source/scripts/remote/check_inventory_outer_readiness.py' --node '$node' --source-commit '$SourceCommit' --output '$stage/readiness/$node.json'"
        $description = "New inventory evaluation entries and finite artificial graph checks on $node; zero traffic"
    } else {
        $cores = if ($node -eq 'node004') { 86 } else { 85 }
        $ram = $cores * 768
        # This marker is created only after all three original readiness receipts are checked.
        $command = "test -s '$stage/dispatch-ready.json' && '$python' -B '$source/scripts/remote/run_t1_inventory_outer_pool.py' --manifest '$manifest' --node '$node' --source-commit '$SourceCommit'"
        $description = "Fixed independent inventory range evaluation: $cores whole-event shards on $node, paired three methods and automatic independent readout; no retries"
    }
    & $scheduler submit --project NaturePaper_PINN_ST --description $description --cmd $command --cwd $source --signature "NaturePaper_PINN_ST/inventory-outer-20261015/$SourceCommit/$Phase/$node" --require-node $node --cpu $cores --vram 0 --ram-mb $ram --max-auto-retry 0 --protect-from-auto-eviction --skip-launch-staging --env-spec none --allow-no-ckpt --env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1 PYTHONHASHSEED=0 "PATH=$batchPath"
    if ($LASTEXITCODE -ne 0) { throw "Submission stopped at $node; retain prior task identities, never resubmit the batch blindly" }
}
