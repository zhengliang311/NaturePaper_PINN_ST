# Compute-environment diagnostic inventory (2026-08-29)

## Scope and status

This is an internal reproducibility audit. It is not a submission artifact and
does not support a scientific claim. The inventory was collected without a
SUMO traffic step and without PINN training. No remote account, endpoint,
credential, host key, or private filesystem path is recorded here.

The v0.1 collector was used only for read-only diagnosis. Its reported
eligibility fields are not formal admission decisions because the v0.1
admission logic did not bind the Git source, runtime lock, and workload
execution strongly enough. Formal experiments remain on hold until the
fail-closed compute-environment protocol and a trusted workload launcher are
complete.

## Retained evidence identities

- Diagnostic run identifier:
  `compute-env-20260828T163139Z-8f3f8521d394-eafe25038991`.
- Sanitized inventory summary SHA-256:
  `ec8e6624ab7818a721b71e19a237043e12668f970ce06285abb40337d39609b7`.
- Inventory artifact SHA-256:
  `c6bc9abf197aaa41d6475cf7d45777c060e9e57d622ebe51be0486ff0a5defe4`.
- Canonical inventory-payload SHA-256:
  `3e390e031435374f49193aff38faf1775fa963b1eae171e159ac105b524f1d82`.
- Sanitized failure-evidence SHA-256:
  `0628a995a31338dc34f0eceb2432c4b93ae250c6462442315f2990d4994f56aa`.

Original PRE and POST receipts were replayed for all four collected
host/profile pairs. The stable-identity projections were unchanged, volatile
load fields changed as expected, and recomputed pair artifacts were
byte-identical. This establishes diagnostic consistency only, not independent
provenance or formal workload admission.

The Python rows below identify only the profiles selected by this diagnostic
inventory. Earlier T2 SUMO micro-validation records selected other
task-specific interpreters on the same physical hosts. Those observations are
not contradictory, but neither set may be substituted for the other: a host
label is not a runtime identity. Moreover, evidence bound to an earlier Git
object is historical evidence and must be replayed against the current clean
Git object before it can support a current formal run.

## Sanitized observations

| Field | GPU1 | GPU2 |
|---|---|---|
| CPU | Intel Xeon Silver 4310, 24 logical CPUs observed | Intel Xeon Silver 4310, 24 logical CPUs observed |
| GPU | 2 x NVIDIA GeForce RTX 3080 Ti, 12 GB, compute capability 8.6 | 2 x NVIDIA GeForce RTX 3080 Ti, 12 GB, compute capability 8.6 |
| NVIDIA driver | 525.116.04 | 535.309.01 |
| CPU microcode | `0xd000389` | `0xd000421` |
| Diagnostic Python | 3.11.13 | 3.11.15 |
| PyTorch in diagnostic Python | unavailable | 2.4.0+cu121 |
| PyTorch CUDA / cuDNN / NCCL | unavailable | CUDA 12.1 / cuDNN 90100 / NCCL 2.20.5 |
| NumPy / SciPy / Pandas | 2.4.4 / 1.17.1 / 3.0.3 | 2.4.4 / 1.17.1 / 3.0.2 |
| Observed numerical libraries | SciPy OpenBLAS | cuBLAS, cuBLASLt, and SciPy OpenBLAS |

### Common-runtime preflight addendum

A later public-key-authenticated, read-only preflight inspected only platform
compatibility and available storage before any common-runtime provisioning. It
did not open a TraCI connection, call `simulationStep`, initialize a training
loop, or modify either host. The system-Python rows below are not substitutes
for the task-specific diagnostic interpreters in the preceding table.

| Field | GPU1 | GPU2 |
|---|---|---|
| Kernel | Linux 5.4.0-150, x86_64 | Linux 6.17.0-40, x86_64 |
| glibc | 2.27 | 2.39 |
| System Python | CPython 3.6.9, 64 bit | CPython 3.12.3, 64 bit |
| Free storage under the research account | 398,820,335,616 bytes | 495,619,731,456 bytes |
| Existing project-isolated SUMO entries | `sumo-1.25-pytarget` | `sumo-1.25`, `sumo-1.25-pytarget` |

A pre-staging correction cross-check supersedes the earlier GPU1 value:
`getconf` reported glibc 2.27, the `ldd` identity reported Ubuntu GLIBC
2.27-3ubuntu1.6, and the resolved `libc-2.27.so` bytes had SHA-256
`acf8ac6d219b657af09328abde95a6a52a3ce7019c6717cade77db5634498866`.
The earlier 2.25 entry was a transcription/diagnostic-reading error. Literal
2.25 fields remain unchanged inside the immutable v0.1 lock only to preserve
its historical byte identity; those bytes no longer describe the current GPU1
host. GPU2 was consistently observed as Ubuntu GLIBC 2.39-0ubuntu8.8, with
resolved libc SHA-256
`8db37cf3f2169f59a0f07ef1fea308c35656668c64c8ff294e1860f4121eb161`.

The corrected observation refines but does not remove the v0.1 deployment
hold. The selected standalone CPython artifact advertises a glibc 2.17
baseline and is not itself limiting. GPU1 glibc 2.27 can satisfy
manylinux-2.27 artifacts, but the v0.1 project policy and part of its PINN wheel
closure require glibc 2.28; GPU1 therefore remains `HOLD` for v0.1. It requires
the separately versioned manylinux2014/glibc-2.17 portable candidate, another
closure whose maximum requirement does not exceed 2.27, or a separately
attested container boundary. GPU2 can proceed only to an isolated diagnostic
provisioning attempt. This compatibility distinction is not evidence that
either host is unsuitable for the scientific problem.

A subsequent portable-runtime v0.2 contract now freezes a distinct
manylinux2014/manylinux-2.17 candidate closure rather than weakening or editing
the v0.1 closure in place. It contains 36 exact Python distributions, including
the runtime-required `ruamel.yaml` and `ruamel.yaml.clib` closure, plus the
locked CPython, uv and Eclipse SUMO artifacts: 39 files and 3,209,354,100 bytes
in total. Its canonical staging projection has SHA-256
`e8e5ae119a049d0b6e8112ba278da5472b07cc3efc76c246c3960193cb610462`.
The contract also binds the current `pyproject.toml`, the `pinn` extra, the
runtime source that imports `ruamel.yaml`, nine exact root requirements, and a
full 36-distribution uv 0.12.7 target-resolution projection. That resolution
was metadata-only: its local resolver executable was version-bound but not
byte-attested, and no wheel payload or installed dependency edge was observed.
Both hosts meet only the publisher-level glibc version floor for that new
candidate. No artifact had yet been staged, unpacked, imported or executed at
the time of this addendum; installed-tree, ELF, dynamic-library, CUDA and
cross-host evidence therefore remained `NOT_RUN`, and the hosts still could
not be pooled as interchangeable replicates.

GPU1 also exposed other Python environments, but they were not admissible: one
used Python 3.8, below the project's Python requirement, and another Python
3.11 environment failed during the actual PyTorch import because its CUDA
runtime was incomplete. A successful module-discovery probe is therefore not
accepted as evidence that PyTorch can execute.

Both hosts exposed a SUMO executable whose SHA-256 matched the frozen SUMO
1.25.0 binary (`19a464...`). The exact first version header was `Eclipse SUMO
sumo 1.25.0`; selected TraCI and sumolib identities also matched the prior
formal runtime receipts. A v0.1 regular expression incorrectly reported the
version as `2` by matching the licence text `Version 2`. This was a parser
defect, not evidence that a different SUMO executable ran. The revised parser
binds the exact version header and the complete version-output digest.

### CPU-host diagnostic addendum

A later public-key-authenticated read-only query reached CPU1 and CPU2, without
a frozen CPU-specific transport policy and without starting SUMO. Registry and
`nvidia-smi` readback produced the following sanitized observations; CIM-based
physical-memory fields remained unavailable under the research account.

| Field | CPU1 | CPU2 |
|---|---|---|
| Operating system | Windows 10 Pro for Workstations 22H2, build 19045.7548 | Windows 10 Pro for Workstations 22H2, build 19045.6466 |
| CPU | AMD EPYC 7T83, 256 logical processors exposed | AMD EPYC 7T83, 128 logical processors exposed |
| GPU | NVIDIA T1000, 4,096 MiB | NVIDIA T1000, 4,096 MiB |
| NVIDIA driver | 553.35 | 595.95 |
| Python on `PATH` | unavailable | 3.12.7 |
| SUMO on `PATH` | unavailable | unavailable |

These CPU hosts are materially different execution environments despite the
same CPU and GPU product names. The exposed logical-processor counts, Windows
servicing revisions, NVIDIA drivers, and available Python runtime differ.
Neither host is admitted, and the read-only query is not a PRE/workload/POST
receipt or proof of exclusive resources.

Both hosts also exceed one 64-processor Windows processor group. The current
Windows fallback collector uses one `GetProcessAffinityMask` bit mask and does
not record processor-group identifiers, per-group active counts, thread group
affinities/CPU Sets, or group-aware NUMA/core topology. A reported `0..63`
mask would therefore describe at most one group rather than the host-wide CPU
set; under the documented cross-group condition the API can also return zero
masks. CPU1 and CPU2 remain blocked until a group-aware Windows collector and
verifier are implemented. Official API boundaries are documented for
[`GetProcessAffinityMask`](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getprocessaffinitymask)
and [Windows processor groups](https://learn.microsoft.com/en-us/windows/win32/procthread/processor-groups).

## Why machine configuration can affect results

Machine differences can affect two distinct outcome classes:

1. **Numerical outcomes.** Driver, CUDA, PyTorch, cuDNN, cuBLAS, BLAS, CPU
   microcode, instruction selection, thread scheduling, and reduction order can
   alter floating-point trajectories. A fixed random seed does not eliminate
   these sources of variation.
2. **Performance outcomes.** CPU/GPU clocks, thermal and power limits, NUMA
   placement, process affinity, background load, and library thread counts can
   change elapsed time without changing fixed-work scientific metrics.

The two classes must not be conflated. Scientific comparisons use fixed work,
paired inputs, paired seeds, and the same execution environment. Wall-clock
performance is reported separately and requires exclusive-resource and raw
load/clock/power evidence.

This is also the explicit boundary in the documentation for the locked
PyTorch 2.6 line: identical seeds do not guarantee reproducibility across
platforms or between CPU and GPU, and cuDNN benchmarking noise can select a
different algorithm even on repeated executions of one machine. Deterministic
algorithm settings reduce known nondeterminism but do not turn a changed
platform or runtime into an identical environment.

## Required comparison design

- **Within-machine repeatability:** rerun identical candidate and baseline
  workloads on the same machine with the same input and seed, but independent
  execution nonces.
- **Cross-machine sensitivity:** replay the complete candidate/baseline matrix
  on a second admitted machine. Every stable identity difference must be
  classified before comparing outcomes.
- **Factor isolation:** a comparison that changes both machine and software
  runtime estimates only their joint sensitivity. It must not be labelled a
  hardware effect, driver effect, or SUMO-version effect. Isolating one factor
  requires holding every other recorded factor byte-identical or using an
  explicitly designed factorial comparison.
- **Current classifier limitation:** the diagnostic v0.2 result-sensitivity
  implementation uses a priority-ordered single label. A joint software and
  hardware change can therefore receive the software label, while a driver
  change is currently embedded in the GPU-identity digest and can receive the
  hardware label. This is a known classification defect, not an admissible
  causal interpretation. Formal execution remains blocked until a multi-axis
  revision separates physical hardware, firmware/driver, operating system,
  interpreter/SUMO, scientific libraries, and numerical-policy changes and
  reserves single-factor labels for exactly one changed axis.
- **Instance versus equivalence:** the current stable identity also mixes
  physical-instance fields with numerical-equivalence fields. GPU UUID and PCI
  location make two distinct devices unequal even when their numerical
  hardware class and complete software runtime match, whereas a CPU-only
  record has no equally strong physical-instance field. The present R2 path
  also does not independently require distinct hashed host instances, so two
  environment labels on one machine are not sufficient evidence of a
  cross-machine comparison. A successor must keep three separate digests:
  hashed physical instance, numerical runtime equivalence, and scheduler
  allocation/CPU-set/selected-device identity. Cross-machine replay requires
  distinct physical-instance digests; equivalent-runtime replay requires
  equal numerical-equivalence digests; within-run pairing requires the exact
  frozen allocation digest.
- **Workload and contrast identity:** diagnostic v0.2 binds one workload hash
  per environment but does not require the two members of an R2 contrast to
  consume identical scientific-workload bytes. It also does not verify that
  two lexically different environment identifiers are distinct physical
  hosts, or that their run/process/allocation identities are appropriately
  related. A successor must split the canonical scientific workload from
  launcher placement, require the former to be byte-identical across every R2
  contrast, and preregister one verified contrast type: same-host repeat,
  same-host SUMO-version contrast, cross-host common-runtime replay, or
  explicitly multi-axis robustness. Different scientific workloads cannot be
  interpreted as machine sensitivity.
- **SUMO-specific decomposition:** replaying SUMO 1.25 on both GPU hosts can
  remove the SUMO-version contrast, while replaying SUMO 1.18 and 1.25 on one
  host can estimate a within-host version sensitivity. The first contrast is
  still not a pure hardware effect until the Python/TraCI client, OS/runtime
  libraries, options, inputs, and process controls are also identical.
  The present formal compute-runtime contract accepts SUMO 1.25 only, so a
  same-host 1.18-versus-1.25 comparison needs a dedicated version-contrast
  contract and cannot import the existing diagnostic 1.18 role as formal R2
  evidence.
- **Scientific units and seeds:** distinct case identifiers and distinct input
  hashes are integrity checks, not proof that cities, events, or parent
  clusters are independent. The current `independent_scientific_unit_count`
  name therefore overstates its evidence and must become a declared-distinct
  count until the sampling frame, city/event hierarchy, parent clusters, and
  intervention assignment unit are bound. Repeating one seed measures
  same-initialization drift; it does not measure PINN variability across
  initializations. The next design must cross an algorithmic-seed axis with
  scientific units without treating seeds as scientific replicates.
- **Semantic execution evidence:** the present normalized result hash does not
  by itself bind the complete SUMO trajectory/event trace or PINN
  initialization, data order, prediction, loss trajectory, and checkpoint.
  Likewise, a self-reported epoch/optimizer/simulation-step count is not raw
  proof of fixed work. Workload-specific verifiers must replay semantic
  payload manifests and work counts from raw execution logs.
- **Runtime and performance closure:** formal GPU receipts still need loaded
  CUDA, cuDNN, cuBLAS, NCCL and driver-library byte identities; loader, glibc,
  libstdc++, complete import/search paths; PyTorch inter/intra-op threads,
  dtype/compile/determinism modes; and RNG/initial-checkpoint bindings.
  Wall-clock claims additionally require scheduler exclusivity, selected
  device/CPU-set and sampler provenance, bounded sampling gaps, and more than
  a three-point envelope. Candidate/baseline order must be blocked and
  alternated or randomized with a retained order receipt to avoid thermal,
  time-of-day, and shared-load confounding.

The candidate CPython/PINN wheel lock and the frozen SUMO executables are Linux
x86_64 artifacts. CPU1 and CPU2 are Windows hosts; installing an arbitrary
Windows Python or SUMO on `PATH` would not satisfy those hashes. Before either
CPU host can generate scientific results, the project must choose and verify
one explicit path: a Windows-specific runtime/wheel/SUMO lock plus the
group-aware collector, a fully attested Linux VM/WSL/container boundary, or
permanent restriction of those hosts to non-scientific preprocessing and
diagnostics.
- **Relative, not isolated, comparison:** evaluate whether the candidate's
  advantage over the strongest baseline is preserved, while also recording the
  absolute shift of each method.
- **No silent pooling:** results from different runtime identities are not
  pooled as interchangeable replicates. Equivalent-runtime reproduction and
  full-runtime robustness are separate conclusions.
- **No host-label substitution:** two runs carrying the same host alias are not
  equivalent unless the exact workload-bound interpreter, package, numerical
  library, SUMO/TraCI (when used), Git, input, and pre/post receipt identities
  also match.
- **Finite-value requirement:** NaN and infinite inputs, derived values, or
  metrics are hard failures.

## Current disposition

- Neither GPU host is formally admitted for PINN training.
- GPU1 lacks an admissible Python 3.11 PyTorch runtime.
- GPU2 has a usable diagnostic PyTorch runtime, but it differs from GPU1 and is
  below the project's declared `torch>=2.6` PINN dependency.
- Both selected diagnostic environments expose Pandas 3.x, outside the
  project's declared `pandas>=2.2,<3` runtime range; neither environment may be
  admitted by selectively ignoring that mismatch.
- The common candidate is Python 3.11 with PyTorch 2.6.0 and CUDA 11.8 wheels,
  subject to exact wheel hashing, import/execution tests, selected-device
  readback, deterministic-operation checks, and a trusted launcher. PyTorch
  publishes an official CUDA 11.8 wheel for 2.6.0, and NVIDIA documents CUDA
  11.x minor-version compatibility for Linux drivers at or above 450.80.02.
- The candidate CPython 3.11.15 Linux interpreter is separately identified by
  `configs/environments/cpython_31115_linux_artifact_lock_v0.1.json`. It is an
  Astral `python-build-standalone` third-party binary rather than a
  python.org-published binary. Matching hashes identify bytes but do not prove
  publisher authenticity, a reproducible build, host ELF compatibility, or
  cross-host numerical equivalence; the artifact lock therefore remains a
  non-authorizing draft.
- No SUMO traffic campaign or PINN experiment may begin merely because this
  diagnostic inventory replayed successfully.

Official compatibility references:

- https://docs.pytorch.org/get-started/previous-versions/
- https://docs.pytorch.org/docs/2.6/notes/randomness.html
- https://docs.pytorch.org/docs/2.6/notes/numerical_accuracy.html
- https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html
- https://www.python.org/downloads/release/python-31115/
- https://docs.astral.sh/uv/guides/install-python/
