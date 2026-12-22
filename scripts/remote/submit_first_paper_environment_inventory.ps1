param([string[]]$Nodes = @('gpu1','gpu2','311linux','node001','node002','node003','node004','node005','node006','node007'))
$ErrorActionPreference = 'Stop'
$scheduler = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm/scheduleurm.cmd'
$allowed = @('gpu1','gpu2','311linux','node001','node002','node003','node004','node005','node006','node007')
$script = Join-Path $PSScriptRoot 'inspect_first_paper_environment.sh'
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(([IO.File]::ReadAllText($script)).Replace("`r`n", "`n")))
$command = "printf '%s' '$encoded' | base64 -d | timeout 120 /bin/bash"
foreach ($node in $Nodes) {
    if ($node -notin $allowed) { throw "Node excluded from this environment preparation: $node" }
    & $scheduler submit --project NaturePaper_PINN_ST --description "Read-only interpreter and ABI inventory for first-paper environment on $node; no traffic computation" --cmd $command --cwd /tmp --signature "NaturePaper_PINN_ST/environment-inventory-20261015/$node" --require-node $node --cpu 1 --vram 0 --ram-mb 512 --skip-launch-staging --env-spec none
    if ($LASTEXITCODE -ne 0) { throw "Scheduler refused inventory for $node; preserve existing records and do not resubmit blindly" }
}
