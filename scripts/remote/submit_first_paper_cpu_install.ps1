param([ValidateSet('gpu2','gpu1','311linux','node001')][string]$Node = 'gpu2')
$ErrorActionPreference = 'Stop'
$scheduler = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm/scheduleurm.cmd'
$account = if ($Node -in @('gpu1','gpu2')) { 'erzhu419' } elseif ($Node -eq '311linux') { 'zhengliang' } else { 'zhengliang01' }
$prefix = "/home/$account/NaturePaper_PINN_ST_envs"
$bundle = "$prefix/first_paper_cpu_bundle_20261015_r2"
$destination = "$prefix/first_paper_cpu_20261015_r2"
$script = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'install_first_paper_cpu_bundle.sh')).Replace("`r`n", "`n")
$encoded = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($script))
$command = "printf '%s' '$encoded' | base64 -d | timeout 300 /bin/bash -s -- '$bundle' '$destination'"
$prerequisite = "$bundle/download-summary.json"
if ($Node -notin @('gpu1','gpu2')) {
    $prerequisite = "/home/$account/first_paper_cpu_bundle_20261015_r2.tar"
    $command = "test ! -e '$bundle' && mkdir -p '$prefix' && tar -xf '$prerequisite' -C '$prefix' && $command"
}
$command = "test -s '$prerequisite' && $command"
# wait-for-file is controller-local in scheduleurm; remote checks belong in this command.
# Submit only after the preceding transfer/download has actually completed.
& $scheduler submit --project NaturePaper_PINN_ST --description "Install isolated offline CPU base on $Node after verified bundle completion; no traffic or GPU use" --cmd $command --cwd /tmp --signature "NaturePaper_PINN_ST/cpu-base-install-20261015-r2/$Node" --require-node $Node --cpu 1 --vram 0 --ram-mb 2048 --max-auto-retry 0 --protect-from-auto-eviction --skip-launch-staging --env-spec none
if ($LASTEXITCODE -ne 0) { throw 'Scheduler refused install; inspect before resubmission' }
