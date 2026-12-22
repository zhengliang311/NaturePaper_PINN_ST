param([Parameter(Mandatory=$true)][ValidateSet('311linux','gpu1','hpc')][string]$Target)
$ErrorActionPreference = 'Stop'
$remoteHost = switch ($Target) {
    '311linux' { 'scheduleurm-311linux' }
    'gpu1' { 'scheduleurm-gpu1' }
    'hpc' { 'scheduleurm-hpc' }
}
$account = switch ($Target) {
    '311linux' { 'zhengliang' }
    'gpu1' { 'erzhu419' }
    'hpc' { 'zhengliang01' }
}
$python = 'D:\miniconda3\python.exe'
if (!(Test-Path -LiteralPath $python)) { throw "Transfer runtime missing: $python" }
# Connect SSH byte streams through an OS pipe; no local bundle file is created.
$transfer = @'
import shlex
import subprocess
import sys

source_host = 'scheduleurm-gpu2'
source_path = '/home/erzhu419/NaturePaper_PINN_ST_envs/first_paper_cpu_bundle_20261015_r2.tar'
target_host, account = sys.argv[1:]
destination = f'/home/{account}/first_paper_cpu_bundle_20261015_r2.tar'
partial = destination + '.partial'
qsource, qfinal, qpartial = map(shlex.quote, (source_path, destination, partial))
options = ['-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
           '-o', 'ConnectTimeout=15', '-o', 'ServerAliveInterval=15',
           '-o', 'ServerAliveCountMax=3']

def ssh(host, command):
    return ['ssh', *options, host, command]

def read_remote(host, command, phase):
    result = subprocess.run(ssh(host, command), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
    if result.returncode:
        raise RuntimeError(f'{phase}: remote SSH command failed rc={result.returncode}')
    return result.stdout.strip()

try:
    expected = int(read_remote(source_host, f'test -s {qsource} && stat -c %s -- {qsource}', 'source-size'))
    state_command = (
        f'if test -e {qfinal}; then state=FINAL; path={qfinal}; '
        f'elif test -e {qpartial}; then state=PARTIAL; path={qpartial}; '
        'else printf "ABSENT 0\\n"; exit 0; fi; '
        'size=$(stat -c %s -- "$path") || exit $?; printf "%s %s\\n" "$state" "$size"'
    )
    state, observed = read_remote(target_host, state_command, 'destination-state').split()
    offset = int(observed)
    if state == 'FINAL':
        if offset != expected:
            raise RuntimeError(f'Destination size differs from source ({offset}!={expected}); retained without overwrite')
        read_remote(target_host, f'tar -tf {qfinal} >/dev/null', 'existing-final-validation')
        print(f'TRANSFER_COMPLETE target={target_host} path={destination} bytes={offset}; existing final retained; no local artifact file', flush=True)
        sys.exit(0)
    if offset > expected:
        raise RuntimeError(f'Partial exceeds source ({offset}>{expected}); retained for inspection')
    print(f'TRANSFER_SOURCE_BYTES={expected} PARTIAL_BYTES={offset}', flush=True)
    if offset < expected:
        # The fixed source archive is immutable; this partial was created by this transfer.
        source_command = f'tail -c +{offset + 1} -- {qsource}'
        target_command = (
            f'test ! -e {qfinal} && '
            f'{{ test ! -e {qpartial} || test "$(stat -c %s -- {qpartial})" -eq {offset}; }} '
            f'&& cat >> {qpartial}'
        )
        reader = subprocess.Popen(ssh(source_host, source_command), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        try:
            writer = subprocess.Popen(ssh(target_host, target_command), stdin=reader.stdout)
        finally:
            reader.stdout.close()
        write_rc = writer.wait()
        read_rc = reader.wait()
        if read_rc or write_rc:
            raise RuntimeError(f'Transfer incomplete: source rc={read_rc}, destination rc={write_rc}; partial retained')
    actual = int(read_remote(target_host, f'stat -c %s -- {qpartial}', 'transferred-size'))
    if actual != expected:
        raise RuntimeError(f'Transfer incomplete: expected {expected} bytes, observed {actual}; partial retained')
    read_remote(target_host, f'tar -tf {qpartial} >/dev/null && test ! -e {qfinal} && mv {qpartial} {qfinal}', 'finalization')
    print(f'TRANSFER_COMPLETE target={target_host} path={destination} bytes={actual}; no local artifact file', flush=True)
except (OSError, RuntimeError, ValueError) as error:
    print(f'TRANSFER_FAILED: {error}', file=sys.stderr, flush=True)
    sys.exit(1)
'@
$transfer | & $python -B - $remoteHost $account
if ($LASTEXITCODE -ne 0) { throw 'Transfer failed; see TRANSFER_FAILED for the exact stage and exit status' }
