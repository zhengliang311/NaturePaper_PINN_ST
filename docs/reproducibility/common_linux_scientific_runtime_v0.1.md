# Common Linux scientific runtime historical candidate v0.1

## Decision and evidence boundary

This is an internal reproducibility record for physics-informed modelling and
SUMO simulation of urban road traffic networks. It is not manuscript or
Supplementary Information text. It contains no server endpoint, account,
credential, private path, or raw accelerator identifier.

This v0.1 contract is superseded for current-project use because it composes the
historical PINN GPU lock whose 34-wheel closure omits the current base
`ruamel.yaml` and `cryptography` dependencies, together with the required
CPython 3.11 `ruamel-yaml-clib`, `cffi`, and `pycparser` transitive
dependencies.
The authority file is
`configs/environments/common_linux_scientific_runtime_lock_v0.1.json`. Its
state is `DRAFT_NOT_PROVISIONED / HOLD`; `formal_eligible=false` and
`research_execution_authorized=false`. Its supersession is recorded by
`configs/environments/pinn_gpu_runtime_lock_v0.1_supersession_v0.1.json`, and
the exact historical project bytes remain under
`configs/environments/history/pinn_gpu_runtime_v0.1/pyproject.bound.toml`.
The validator is pure and read-only.
Creating this revision involved no server connection, package installation,
CUDA call, SUMO traffic process, TraCI connection, `simulationStep`, or PINN
training.

The contract composes, but does not rewrite, the exact raw bytes of the
historical CPython, PINN and SUMO draft locks. Each source path, byte count and
SHA-256 is fixed. A source-lock change requires a new integrated version; a
receipt cannot be backfilled into v0.1. The supersession record preserves the
prior project-transition record by exact byte count and SHA-256 before binding
the current `pyproject.toml` bytes. The portable v0.2.1 artifact is the current
successor candidate, but its draft state is not formal admission and does not
authorize scientific execution.

## Artifact choice

The historical source PINN lock contains 34 hashed wheels. The environment collector
requires `threadpoolctl` to read the active BLAS/OpenMP thread pools in the
same scientific process. Reimplementing all supported backend APIs in a new
collector would create a larger validation surface, so v0.1 explicitly adds
one audit-runtime wheel instead:

| Artifact | Filename | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| threadpoolctl 3.6.0 | `threadpoolctl-3.6.0-py3-none-any.whl` | 18,638 | `43a0b8fd5a2928500110039e43a5eed8480b918967083ea48dc3ab9f13c4a7fb` |
| Eclipse SUMO 1.25.0 Linux | `eclipse_sumo-1.25.0-py2.py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl` | 105,816,894 | `57bee7cd36f9859e20e2143ca67163f7aa4e8fd36f73b078af8a3b443d4845b3` |

Filename, size, digest, package type, yanked state and metadata digest were
checked against the official
[threadpoolctl 3.6.0 PyPI JSON](https://pypi.org/pypi/threadpoolctl/3.6.0/json)
and
[eclipse-sumo 1.25.0 PyPI JSON](https://pypi.org/pypi/eclipse-sumo/1.25.0/json)
on 2026-08-29.

The historical v0.1 virtual environment therefore has exactly 35 distributions:
the inherited 34 plus `threadpoolctl`. SUMO is materialized in a separate
target and is not counted as a virtual-environment distribution. Base pip,
setuptools or wheel packages cannot satisfy the lock. Installation must be
offline, wheel-only, without dependency resolution, user or system site
packages, editable project installation, or bytecode generation.

No archive or wheel bytes are stored in the repository yet. The hashes define
candidate identities; they are not host installation receipts or publisher
signatures.

## Exact import and process path

The integrated process resolves `PYTHONPATH` in exactly this logical order:

```text
SUMO_TOOLS_ROOT:DEPLOYED_REPOSITORY_SRC_ROOT
```

`SUMO_HOME/tools` must be first so that `traci` and `sumolib` resolve from the
frozen SUMO target. The clean committed project `src` root is second. Empty,
duplicate, relative, current-working-directory and user-site components are
forbidden. Both roots require canonical absolute realpaths and an ordered
digest. The same canonical absolute runtime root is required for any role
comparison.

The fixed process environment also requires:

```text
PATH=/usr/bin:/bin
LD_LIBRARY_PATH=
LD_PRELOAD=
PYTHONNOUSERSITE=1
PYTHONSAFEPATH=1
PYTHONDONTWRITEBYTECODE=1
```

`SUMO_HOME`, one canonical GPU UUID visibility token and the registered
unsigned 32-bit `PYTHONHASHSEED` are run-bound. Their raw private values are
not retained in this repository.

## Complete installation and native-runtime closure

A future GPU2 diagnostic materialization must start from new versioned roots.
It cannot reuse an earlier virtual environment or SUMO target. Before
extraction, every artifact must match the filename, size and SHA-256 manifest.
Any extra, missing, renamed, source-distribution or hash-mismatched artifact is
a hard failure.

The minimum receipt closure is:

1. Replay every wheel `.dist-info/RECORD` path, size, digest and installed
   byte string. Reject an unrecorded installed file.
2. Hash the complete CPython, virtual-environment and SUMO trees. The SUMO
   tree includes all Python, native-library, data, configuration, schema,
   typemap, licence and `.dist-info` files, not only the three executables and
   four source/data subtrees in the earlier SUMO lock. Symlink targets and
   executable modes are part of the tree identity; caches are forbidden.
3. For every executable, extension module and shared object, parse PT_INTERP
   and DT_NEEDED and recursively bind each resolved file realpath, size and
   SHA-256. Missing, unparsed, unresolved, unhashable or drifting records fail.
4. In the same Python process, retain PRE and POST `/proc/self/maps` records
   with path, size and file SHA-256. The closure must include Python, glibc,
   the ELF loader, libstdc++, BLAS/OpenMP, Torch, the CUDA driver/runtime and
   cuBLAS. A new unknown or unhashable mapping is a hard failure.
5. Require imports of `cascade_pinn`, NumPy, Pandas, SciPy, threadpoolctl,
   Torch, TraCI, sumolib and their origins inside the expected frozen trees.
   Re-read exact Python, Torch/CUDA, Pandas and SUMO tool versions and binary
   identities.

Exactly one private canonical GPU UUID token is permitted in
`CUDA_VISIBLE_DEVICES`; ordinal tokens are forbidden. Scheduler assignment,
visibility, runtime current device and inventory UUID/PCI observations must
bind the same accelerator. The retained repository evidence contains only
role-scoped digests. The process also requires CUDA Driver API initialization,
allocation and synchronization, compiled `sm_86` support, float64 default
dtype, deterministic algorithms with error mode, disabled AMP/TF32,
`torch.compile` disabled, one Torch and native-library thread, and
`CUBLAS_WORKSPACE_CONFIG=:4096:8`.

## Host compatibility correction

The latest read-only, zero-traffic, zero-training host diagnostic changes the
original two-role deployment assumption:

| Role | Kernel | glibc | System Python | NVIDIA driver | Selected v0.1 disposition |
| --- | --- | --- | --- | --- | --- |
| GPU2 | 6.17 | 2.39 | 3.12 | 535.309.01 | only initial diagnostic candidate |
| GPU1 | 5.4 | 2.27 | 3.6 | 525.116.04 | HOLD: glibc below required 2.28 |

The immutable v0.1 lock still contains the literal historical value 2.25. A
later three-source read-only cross-check (`getconf`, the `ldd` package identity
and the resolved libc file) corrected the current GPU1 observation to 2.27.
The v0.1 bytes are deliberately not edited: their 2.25 value is archived audit
evidence of the earlier transcription/diagnostic-reading error and no longer
represents the current host.

Both roles report an RTX 3080 Ti, but equal product names cannot override the
platform and driver differences. The selected CPython source lock applies a
project minimum glibc of 2.28; therefore this v0.1 cannot provision or probe
GPU1 and cannot claim a two-role common runtime.

Three future choices remain, each requiring a new versioned lock:

1. select and fully attest CPython 3.11.15 plus scientific wheels compatible
   with a glibc 2.17/2.27 baseline;
2. use a separately attested container while retaining host driver, namespace,
   loader and scheduler boundaries as explicit factors; or
3. keep this runtime GPU2-only and exclude GPU1.

The v0.1 embedded diagnostic recorded an earlier 34-distribution
`x86_64-manylinux_2_17` discovery. That diagnostic is historical. The separate
portable v0.2.1 successor now freezes a 39-distribution scientific closure,
including `ruamel.yaml`, `ruamel-yaml-clib`, `cryptography`, `cffi`, and
`pycparser`, within a 42-artifact integrated contract. Its exact contract bytes
are frozen, but its artifact bundle is not
staged and its host receipts are not complete. It remains
`DRAFT_BYTES_FROZEN_NOT_STAGED`, is not selected by v0.1, and is not formally
admitted.

## GPU2-only zero-traffic, zero-training probe

If separately authorized later, the only initial role under this lock is
GPU2. It must receive one frozen offline bundle and new isolated roots. The
bounded probe may perform package import/version readback, thread-pool and
loaded-library inspection, CUDA initialization/allocation/synchronization, a
small fixed `torch.no_grad()` GEMM, exact SUMO tool version readback, TraCI and
sumolib imports without a connection, and a frozen toy `netconvert` local-XSD
compile.

It must not start a SUMO traffic process, open a TraCI connection, call
`simulationStep`, execute autograd/backward, take an optimizer step, train a
PINN, create a scientific checkpoint, or support a scientific result claim.
All probe receipts remain null and `NOT_RUN` in v0.1. GPU1 remains prohibited
until a separate compatible runtime is selected and admitted.

## Claim boundary and later canary

Equal application artifacts would establish common userspace only. They do
not establish seven-axis equality. The two roles already differ in driver and
CPU microcode, and kernel/glibc evidence differs as well. Results cannot be
pooled as interchangeable repeats; a future cross-role comparison is a
predeclared multi-axis robustness analysis unless every factor axis is
separately observed equal. Wall-clock claims additionally require exclusive
resources and clock, power, thermal and load evidence.

This lock does not authorize a PINN canary. A later canary-only authority must
bind the clean source commit, inputs, seed assignment, optimizer, fixed step
count and checkpoint format. Same-host prediction and checkpoint artifacts
must be bitwise equal across two fresh GPU2 processes before any broader
scientific execution is considered.

## Local validation and current-applicability rejection

The default command evaluates current-project applicability and must reject
v0.1 with `REJECT_CURRENT_SUPERSEDED`. Historical validation is deliberately
explicit:

```text
python scripts/remote/verify_common_linux_scientific_runtime_v01.py --repo .
python scripts/remote/verify_common_linux_scientific_runtime_v01.py --repo . --historical-bytes-only
python -m pytest -q tests/workflows/test_common_linux_scientific_runtime_v01.py
```

Only the second command can return `PASS_HISTORICAL_BYTES_ONLY`; it still
reports `current_project_applicable=false`, `formal_eligible=false`, and
`research_execution_authorized=false`. Neither command authorizes provisioning,
SUMO traffic simulation, PINN training, or use of v0.1 evidence in a current
scientific result.
