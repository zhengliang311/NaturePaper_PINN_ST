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

CPU1 and CPU2 were not included in this inventory because no frozen private
transport policy for those aliases was available in this collection. Their
absence is recorded as missing evidence, not inferred compatibility.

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

## Required comparison design

- **Within-machine repeatability:** rerun identical candidate and baseline
  workloads on the same machine with the same input and seed, but independent
  execution nonces.
- **Cross-machine sensitivity:** replay the complete candidate/baseline matrix
  on a second admitted machine. Every stable identity difference must be
  classified before comparing outcomes.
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
- https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html
- https://www.python.org/downloads/release/python-31115/
- https://docs.astral.sh/uv/guides/install-python/
