param([ValidateSet('gpu1','node001','node002','node005','node006','node007')][string[]]$Nodes = @('node001','node002','node005','node006','node007','gpu1'))
$ErrorActionPreference = 'Stop'
$scheduler = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm/scheduleurm.cmd'
$source = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'inspect_first_paper_cpu_runtime.py')).Replace("`r`n", "`n")
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($source))
foreach ($node in $Nodes) {
    $account = if ($node -eq 'gpu1') { 'erzhu419' } else { 'zhengliang01' }
    $prefix = "/home/$account/NaturePaper_PINN_ST_envs/first_paper_cpu_20261015_r2"
    $runtime = "$prefix/venv/bin/python"
    $command = "if ! test -x '$runtime'; then printf 'CPU_RUNTIME_MISSING node=$node path=$runtime\n'; exit 2; fi; printf '%s' '$encoded' | base64 -d | timeout 45 '$runtime' -B -"
    & $scheduler submit --project NaturePaper_PINN_ST --description "Verify existing CPU base imports and single-thread settings on $node; no traffic, installation or data read" --cmd $command --cwd /tmp --signature "NaturePaper_PINN_ST/cpu-runtime-import-20261015/$node" --require-node $node --cpu 1 --vram 0 --ram-mb 512 --max-auto-retry 0 --protect-from-auto-eviction --skip-launch-staging --env-spec none --env "PINN_EXPECTED_NODE=$node" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 PYTHONNOUSERSITE=1
    if ($LASTEXITCODE -ne 0) { throw "Submission stopped at $node; inspect before retry" }
}
