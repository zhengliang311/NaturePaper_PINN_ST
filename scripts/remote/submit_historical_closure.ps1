param(
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-f]{40}$')][string]$SourceCommit,
    [switch]$ValidateOnly
)
$ErrorActionPreference = 'Stop'
$schedulerRoot = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm'
$scheduler = "$schedulerRoot/scheduleurm.cmd"
$env:SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS = '0'
$env:SCHEDULEURM_MIGRATION_MAX_PER_DISPATCH = '0'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$role = 'NEW_INDEPENDENT_CONDITIONAL_ACTION_EVALUATION'
$threadEnvironment = @{
    OMP_NUM_THREADS='1'; OPENBLAS_NUM_THREADS='1'; MKL_NUM_THREADS='1'
    PYTHONNOUSERSITE='1'; PYTHONHASHSEED='0'
}

function Quote-Posix([string]$Value) {
    # All supported manifest paths are explicit ASCII server paths, with no shell syntax.
    if ([string]::IsNullOrWhiteSpace($Value) -or $Value.Contains("'") -or $Value.Contains("`n") -or $Value.Contains("`r")) {
        throw 'Invalid server command argument'
    }
    return "'$Value'"
}

function Assert-Readiness($Item, [int[]]$Cpus) {
    if (-not (Test-Path -LiteralPath $Item.readiness_local_path -PathType Leaf)) {
        throw "Missing actual readiness receipt for $($Item.node)"
    }
    $receipt = Get-Content -LiteralPath $Item.readiness_local_path -Raw | ConvertFrom-Json
    if ($receipt.admitted -ne $true -or $receipt.dirty -ne $false -or $receipt.source_commit -ne $SourceCommit -or
        $receipt.scientific_result -ne $false -or $receipt.new_traffic_solutions -ne 0) {
        throw "Current clean-source readiness failed for $($Item.node)"
    }
    foreach ($key in @('node','source_root','python_executable')) {
        if ($receipt.$key -cne $Item.$key) { throw "Readiness $key mismatch for $($Item.node)" }
    }
    $relativeProfile = if ($Item.runtime_profile.StartsWith('/')) {
        $prefix = $Item.source_root.TrimEnd('/') + '/'
        if (-not $Item.runtime_profile.StartsWith($prefix)) { throw 'Runtime profile outside staged source' }
        $Item.runtime_profile.Substring($prefix.Length)
    } else { $Item.runtime_profile }
    if ($receipt.runtime_profile -cne $relativeProfile) { throw 'Readiness profile mismatch' }
    foreach ($key in @('source','runtime','scipy','blas_single_thread','entry_imports')) {
        if ($receipt.checks.$key -ne $true) { throw "Readiness check $key failed on $($Item.node)" }
    }
    if ($Item.node -eq 'gpu2' -and $receipt.checks.unchanged_side_provenance_available -ne $true) {
        throw 'Shared-side predecessor receipts are unavailable'
    }
    foreach ($key in $threadEnvironment.Keys) {
        if ($Item.environment.$key -cne $threadEnvironment[$key] -or
            $receipt.runtime.thread_environment.$key -cne $threadEnvironment[$key]) { throw 'Single-thread environment differs' }
    }
    foreach ($cpu in $Cpus) {
        if ($cpu -notin $receipt.physical_cpu_ids) { throw "CPU $cpu is not an admitted physical slot on $($Item.node)" }
    }
    if ([string]::IsNullOrWhiteSpace($Item.readiness_path) -or [string]::IsNullOrWhiteSpace($Item.batch_path)) {
        throw 'Server readiness location and execution PATH are required'
    }
}

$manifestDoc = Get-Content -LiteralPath $Manifest -Raw | ConvertFrom-Json
if ($manifestDoc.source_commit -cne $SourceCommit -or $manifestDoc.role -cne $role -or
    @($manifestDoc.events).Count -ne 400 -or @($manifestDoc.node_pools).Count -ne 3) {
    throw 'The fixed current-source 400-event manifest and three node pools are required'
}
$pools = @($manifestDoc.node_pools)
if (@($pools.node | Sort-Object -Unique).Count -ne 3 -or
    @($pools | Where-Object { $_.node -notin @('node002','node003','node006') }).Count) { throw 'Unexpected pool node set' }
$ids = [Collections.Generic.HashSet[string]]::new()
$runs = [Collections.Generic.HashSet[string]]::new()
$allocations = [Collections.Generic.HashSet[string]]::new()
$events = @{}
foreach ($row in $manifestDoc.events) {
    $expectedId = 'CLOSURE_Q3_{0:D4}' -f [int]$row.event_index
    if ($row.event_index -lt 0 -or $row.event_index -ge 400 -or $row.event_id -cne $expectedId -or
        $row.mode -cne 'event' -or $row.role -cne $role -or -not $ids.Add($row.event_id) -or
        -not $runs.Add($row.run_id) -or -not $allocations.Add($row.allocation_id)) { throw 'Repeated or invalid mother-event allocation' }
    $events[$row.event_id] = $row
}
$assigned = [Collections.Generic.HashSet[string]]::new()
$tasks = @()
$prefix = "NaturePaper_PINN_ST/historical-closure-20261107/$SourceCommit"
foreach ($pool in $pools) {
    $cpus = @($pool.slots | ForEach-Object { [int]$_.cpu })
    if ($cpus.Count -eq 0 -or @($cpus | Sort-Object -Unique).Count -ne $cpus.Count) { throw 'Repeated physical CPU slot' }
    foreach ($slot in $pool.slots) {
        if (@($slot.event_ids).Count -eq 0 -or @($slot.event_ids).Count -ne @($slot.event_indices).Count) { throw 'Incomplete CPU slot identities' }
        for ($index=0; $index -lt @($slot.event_ids).Count; $index++) {
            $id = $slot.event_ids[$index]
            $row = $events[$id]
            if ($null -eq $row -or $row.node -cne $pool.node -or $row.cpu -ne $slot.cpu -or
                $row.event_index -ne $slot.event_indices[$index] -or -not $assigned.Add($id)) { throw 'Event missing, spliced or assigned twice' }
        }
    }
    Assert-Readiness $pool $cpus
    $argv = @('taskset','-c',($cpus -join ','),$pool.python_executable,'-B',
        ($pool.source_root.TrimEnd('/') + '/scripts/remote/run_t1_historical_closure_pool.py'),
        '--manifest',$pool.manifest_path,'--node',$pool.node,'--source-commit',$SourceCommit)
    $tasks += [pscustomobject]@{ node=$pool.node; cwd=$pool.source_root; cpu=$cpus.Count; ram=($cpus.Count*768)
        signature="$prefix/pool/$($pool.node)"; command=(($argv | ForEach-Object { Quote-Posix $_ }) -join ' ')
        batchPath=$pool.batch_path; description="Fixed whole-event closure evaluation on $($pool.node); $($cpus.Count) physical workers, no retries" }
}
if ($assigned.Count -ne 400) { throw 'Pool assignment does not cover the fixed 400 mother events exactly once' }
$side = $manifestDoc.sides
if ($side.node -cne 'gpu2' -or $side.mode -cne 'sides' -or $side.role -cne $role -or
    -not $runs.Add($side.run_id) -or -not $allocations.Add($side.allocation_id) -or
    '--supervise' -notin $side.argv -or '--event-index' -in $side.argv) { throw 'Invalid shared-side allocation' }
Assert-Readiness $side @([int]$side.cpu)
$tasks += [pscustomobject]@{ node='gpu2'; cwd=$side.source_root; cpu=1; ram=768
    signature="$prefix/sides/gpu2"; command=(($side.argv | ForEach-Object { Quote-Posix $_ }) -join ' ')
    batchPath=$side.batch_path; description='Two fixed shared side components, actual supervised parent and independent reader; no retries' }

# Archived terminal tasks also consume these submission identities. Never resubmit an old pool.
$wanted = @($tasks.signature)
$queue = Get-Content -LiteralPath "$schedulerRoot/state/queue.json" -Raw | ConvertFrom-Json
if (@($queue.tasks | Where-Object { $_.signature -in $wanted }).Count) { throw 'A current scheduler task already covers this batch; inspect it instead' }
$archivePath = "$schedulerRoot/state/queue_archive.jsonl"
if (Test-Path -LiteralPath $archivePath -PathType Leaf) {
    foreach ($line in [IO.File]::ReadLines($archivePath)) {
        if ($line.Contains($prefix)) {
            $old = $line | ConvertFrom-Json
            if ($old.signature -in $wanted) { throw 'An archived scheduler task already consumed this batch identity; no resubmission' }
        }
    }
}
if ($ValidateOnly) {
    [pscustomobject]@{ validated=$true; submitted=$false; logicalMotherEvents=400; sharedSideUnits=1; schedulerTasks=$tasks } | ConvertTo-Json -Depth 5
    return
}
foreach ($task in $tasks) {
    & $scheduler submit --project NaturePaper_PINN_ST --description $task.description --cmd $task.command --cwd $task.cwd `
        --signature $task.signature --require-node $task.node --cpu $task.cpu --vram 0 --ram-mb $task.ram `
        --max-auto-retry 0 --protect-from-auto-eviction --skip-launch-staging --env-spec none --allow-no-ckpt `
        --env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONNOUSERSITE=1 PYTHONHASHSEED=0 "PATH=$($task.batchPath)"
    if ($LASTEXITCODE -ne 0) { throw "Submission stopped at $($task.node); retain earlier task IDs and inspect, never repeat the batch blindly" }
}
