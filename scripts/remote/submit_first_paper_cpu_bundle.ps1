param([ValidateSet('r1','r2')][string]$Attempt = 'r1', [ValidateSet('gpu1','gpu2')][string]$Node = 'gpu2')
$ErrorActionPreference = 'Stop'
$scheduler = 'C:/Users/Liang/Documents/Codex/tools/scheduleurm/scheduleurm.cmd'
$repo = Split-Path (Split-Path $PSScriptRoot)
$contract = Get-Content (Join-Path $repo 'configs/environments/common_linux_portable_runtime_lock_v0.2.json') -Raw | ConvertFrom-Json
$names = @('annotated-types','cffi','cryptography','numpy','pandas','pyarrow','pycparser','pydantic','pydantic-core','python-dateutil','pytz','pyyaml','ruamel-yaml','ruamel-yaml-clib','scipy','six','threadpoolctl','typing-extensions','tzdata')
$records = @($contract.publisher_artifacts.cpython) + @($contract.distribution_closure.records | Where-Object { $_.name -in $names })
if ($records.Count -ne 20) { throw 'CPU artifact subset incomplete' }
$metadata = $records | Select-Object filename,size_bytes,sha256,url | ConvertTo-Json -Compress
function Encode-Gzip([string]$Value) {
    $stream = New-Object IO.MemoryStream
    $gzip = New-Object IO.Compression.GZipStream($stream, [IO.Compression.CompressionMode]::Compress, $true)
    $bytes = [Text.Encoding]::UTF8.GetBytes($Value)
    $gzip.Write($bytes, 0, $bytes.Length)
    $gzip.Dispose()
    $encoded = [Convert]::ToBase64String($stream.ToArray())
    $stream.Dispose()
    return $encoded
}
$payload = Encode-Gzip ([IO.File]::ReadAllText((Join-Path $PSScriptRoot 'prepare_first_paper_cpu_bundle.py')).Replace("`r`n", "`n"))
$metadata64 = Encode-Gzip $metadata
$command = "printf '%s' '$payload' | base64 -d | gzip -d | timeout 620 /usr/bin/python3 - '$metadata64' /home/erzhu419/NaturePaper_PINN_ST_envs/first_paper_cpu_bundle_20261015_$Attempt"
if ($Attempt -eq 'r2' -and $Node -eq 'gpu2') { $command += ' /home/erzhu419/NaturePaper_PINN_ST_envs/first_paper_cpu_bundle_20261015_r1' }
if ($command.Length -gt 7000) { throw 'Payload too large for the configured CLI wrapper' }
& $scheduler submit --project NaturePaper_PINN_ST --description "Download the existing 20 CPU artifacts on $Node for offline first-paper environments; no install or traffic" --cmd $command --cwd /tmp --signature "NaturePaper_PINN_ST/cpu-bundle-download-20261015/$Attempt/$Node" --require-node $Node --cpu 1 --vram 0 --ram-mb 512 --max-auto-retry 0 --protect-from-auto-eviction --skip-launch-staging --env-spec none
if ($LASTEXITCODE -ne 0) { throw 'Scheduler refused download; inspect before any resubmission' }
