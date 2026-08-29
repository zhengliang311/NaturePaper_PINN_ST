# PINN GPU environment provisioning and equivalence protocol v0.1

This document is an internal, non-submission reproducibility record for
physics-informed learning of urban road traffic dynamics. It is not manuscript
narrative and does not authorize an experiment.

## Supersession and current decision

This v0.1 runtime is a historical draft, not a current-project candidate. The
current base dependencies include `ruamel.yaml>=0.18.16,<0.19` and
`cryptography>=46.0,<47`; on CPython 3.11 their selected closures also require
`ruamel-yaml-clib`, `cffi`, and `pycparser`. None of those five distributions
exists in the immutable 34-wheel v0.1 closure. The original lock bytes are
therefore preserved, but current-project applicability is rejected rather
than inferred from the old `dependency_resolution_complete_for_target=true`
field.

The historical authority file is
`configs/environments/pinn_gpu_runtime_lock_v0.1.json`; its exact original
project binding is preserved at
`configs/environments/history/pinn_gpu_runtime_v0.1/pyproject.bound.toml`.
The canonical transition record is
`configs/environments/pinn_gpu_runtime_lock_v0.1_supersession_v0.1.json`.
Its second content-addressed revision binds the first record's SHA-256 and byte
count, preserves the prior `ruamel.yaml` transition digest, and then binds the
subsequent `cryptography`/project-description transition to the current
`pyproject.toml` bytes. Changing current project metadata therefore cannot
silently make the historical lock applicable or erase the earlier transition.
The frozen historical state remains:

- `status=DRAFT_NOT_PROVISIONED`;
- `formal_eligible=false`;
- `research_execution_authorized=false`;
- `admission.decision=HOLD`.

The integrated portable v0.2.1 lock is the current successor candidate, but its
`DRAFT_BYTES_FROZEN_NOT_STAGED` state is not formal admission and does not
authorize research. No remote connection, remote write, package installation,
CUDA call, or PINN training run was performed to create v0.1. A locally
resolved Linux wheel set is not evidence that either server can load or execute
it. Historical v0.1 must remain ineligible even if a later diagnostic
observation happens to match it.

The lock contains no account, credential, private remote address, or concrete
machine identifier. `GPU1` and `GPU2` are abstract execution roles only.

## Candidate stack and evidence basis

The target is Linux `x86_64`, glibc 2.28 or later, CPython 3.11.15 (`cp311`),
and PyTorch 2.6.0 built for CUDA 11.8. PyTorch's official previous-version page
publishes the 2.6.0 CUDA 11.8 installation family, and the official CUDA 11.8
wheel index contains
`torch-2.6.0+cu118-cp311-cp311-linux_x86_64.whl`. The lock pins that artifact to
SHA-256
`3e73419aab6dbcd888a3cc6a00d1f52f5950d918d7289ea6aeae751346613edc`.
See the [PyTorch 2.6.0 installation record](https://docs.pytorch.org/get-started/previous-versions/)
and [official CUDA 11.8 wheel index](https://download.pytorch.org/whl/cu118/torch/).

The historical project binding did not require torchvision or torchaudio, so
they were not added merely because the official release example showed the
three packages together. The lock closed that historical project's `pinn`
extra and the exact transitive dependencies of the selected torch wheel: 34
wheels, no source distributions, with filename and SHA-256 for every artifact.
It does not close the current base dependencies on `ruamel.yaml` or
`cryptography`. The 34-record
name/version projection and full wheel-identity projection each have an
independent digest. This is a candidate resolver closure for the declared
target, not a host installation receipt. Project source is not installed in
editable mode: it is imported from the exact committed `src` tree, avoiding an
otherwise unclosed setuptools/wheel build environment.

NVIDIA's minor-version compatibility table gives Linux driver 450.80.02 as the
minimum for the CUDA 11.x family. That threshold is only a necessary screening
condition: PTX or feature requirements can still require a newer driver, and a
real CUDA Driver API canary must succeed. Newer driver branches may run CUDA
11.8 applications through backward compatibility. See
[NVIDIA CUDA compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html).
The final reference environment must pin the exact observed driver version and
driver-library bytes; two roles with different driver versions are not an
identical-runtime replicate under this protocol.

PyTorch explicitly warns that complete reproducibility is not guaranteed
across releases, commits, platforms, or CPU/GPU execution. This is why package
pins alone are insufficient. See
[PyTorch reproducibility](https://docs.pytorch.org/docs/stable/notes/randomness.html)
and
[`torch.use_deterministic_algorithms`](https://docs.pytorch.org/docs/stable/generated/torch.use_deterministic_algorithms.html).
The cuBLAS reproducibility guidance also motivates the pre-launch
`CUBLAS_WORKSPACE_CONFIG=:4096:8` constraint; see
[cuBLAS results reproducibility](https://docs.nvidia.com/cuda/cublas/index.html#results-reproducibility).

## What must be identical, and what must be measured

The formal reference arm requires exact equality of the following software
closure on GPU1 and GPU2:

1. CPython distribution artifact, executable bytes, ABI and sysconfig record;
2. interpreter ELF loader and complete dependency-hash set;
3. all 34 wheel identities and the installed name/version set;
4. actual import origins, native extension bytes, and the shared objects loaded
   after a CUDA/PINN canary;
5. PyTorch, CUDA runtime, cuDNN and other NVIDIA user-space libraries;
6. project commit, full Git tree manifest and clean-worktree state;
7. driver version, driver-library bytes and CUDA Driver API readback;
8. deterministic/thread policy and actual thread-pool readback.

Hardware equivalence is a separate record. It compares GPU model, PCI device
class, compute capability, streaming-multiprocessor count, usable memory, VBIOS
version, ECC/MIG state, clock policy and power-limit policy. A selected-device
binding must also prove, inside the training process, that the scheduler
assignment, `CUDA_VISIBLE_DEVICES`, PyTorch current device, PCI device and
compute capability refer to the same physical accelerator. Raw scheduler and
device identifiers must not be committed to the repository; only the
restricted execution record may handle them, and the retained comparison
artifact uses role-scoped digests.

Two different physical GPUs are not expected to share a device identifier.
Cross-host equivalence concerns their frozen hardware-class records and runtime
closures, while each run's private binding proves that it used the assigned
device.

## Fail-closed provisioning sequence

The sequence below is a future server-side procedure. Every step produces a
read-only observation before the next step can be admitted. Any mismatch stops
that role; it is not repaired by silently changing a version or tolerance.

### 1. Freeze source and canary inputs

Create a clean, immutable project commit. Register its 40-hex commit, a
full-tree SHA-256 manifest, the exact `pyproject.toml` hash, the PINN canary
specification hash, and the registered seed-assignment hash. The current draft
has null values for all run-specific authority fields, so it cannot satisfy
this step.

The canary must be a small but genuine physics-informed road-traffic task. It
must exercise forward evaluation, automatic differentiation, PDE residuals,
boundary/initial constraints, optimizer updates and checkpoint serialization.
It must not access held-out scientific outcomes or tune a substantive model
choice.

### 2. Establish identical CPython bytes

Select one redistributable CPython 3.11.15 Linux `x86_64` artifact and pin its
archive SHA-256 before use. Provision each role from the same artifact into an
isolated runtime without bundled installer distributions. Capture the archive
hash, resolved executable hash,
`sys.version`, implementation, `SOABI`, sysconfig projection, ELF interpreter,
and every resolved native dependency with file SHA-256.

Python.org's 3.11.15 release does not itself supply an official Linux binary.
The final lock must therefore name and hash a selected redistributable Linux
artifact, or freeze a complete reproducible interpreter build toolchain. The
current null artifact fields correctly block either choice from being assumed.

An already-present `python3.11` is only a discovery candidate. Its version
string cannot substitute for archive, executable and dependency closure. If
GPU1 and GPU2 cannot produce identical interpreter evidence, they become
separate sensitivity environments.

### 3. Materialize and verify the wheelhouse

Fetch exactly the 34 filenames from their declared public registries into a
staging wheelhouse. Before any installation, reject an extra, missing,
renamed, source-distribution or hash-mismatched artifact. Record filename,
byte count and SHA-256 in canonical order; GPU1 and GPU2 must receive an
identical verified wheelhouse manifest.

Formal installation is offline and dependency resolution is disabled. The
installer consumes only the verified wheelhouse and exact pins, equivalent to
`--no-index`, `--only-binary=:all:` and `--require-hashes`. A normal online
`pip install` is not formal evidence, even if it happens to report the same
versions. Installation success is followed by a full `importlib.metadata`
name/version/RECORD projection and import-origin/native-extension hashing.

Use a separately pinned external provisioning tool to populate the no-pip
runtime, and retain that tool's binary hash and version in the provisioning
receipt. The scientific environment must contain exactly the locked 34
third-party distributions, with no undeclared pip, setuptools or wheel package.
The project itself is not editable-installed. Its verified repository-relative
`src` root is the sole project-source import root, and actual project import
origins must resolve into that clean committed tree.

### 4. Validate driver and accelerator compatibility

Read the real driver version and driver-library bytes, then run a CUDA Driver
API initialization/allocation/kernel/synchronization canary. Require exactly
one process-visible GPU and selected process device zero after visibility
remapping. Read hardware and device-binding fields from the same process that
will run the PINN canary.

The 450.80.02 floor must never be interpreted as proof of compatibility.
Failure of the API canary, an unsupported compiled architecture, an unexpected
MIG/ECC state, or a mismatch between assigned and selected GPU is a hard
failure.

### 5. Apply the pre-launch process contract

Before Python starts, set every static value exactly:

```text
BLIS_NUM_THREADS=1
CUBLAS_WORKSPACE_CONFIG=:4096:8
CUDA_DEVICE_ORDER=PCI_BUS_ID
MKL_DYNAMIC=FALSE
MKL_NUM_THREADS=1
NVIDIA_TF32_OVERRIDE=0
NUMEXPR_NUM_THREADS=1
OMP_DYNAMIC=FALSE
OMP_NUM_THREADS=1
OPENBLAS_NUM_THREADS=1
PYTHONDONTWRITEBYTECODE=1
PYTHONNOUSERSITE=1
PYTHONSAFEPATH=1
TORCH_ALLOW_TF32_CUBLAS_OVERRIDE=0
VECLIB_MAXIMUM_THREADS=1
```

`CUDA_VISIBLE_DEVICES` is one scheduler-assigned token and
`PYTHONHASHSEED` is the registered unsigned 32-bit decimal seed. Both are bound
per run rather than hard-coded in the repository. `PYTHONPATH` resolves to the
single verified repository `src` root and is retained only as the logical
readback `REPO_SRC_ONLY_VERIFIED`, never as a private absolute path. Use zero data-loader workers,
one PyTorch intra-op thread and one inter-op thread. Distributed training is
outside v0.1. After NumPy/PyTorch work has actually loaded native libraries,
read back active thread pools and require one thread in every pool.
Retain canonical hashes for the active thread-pool records, loaded BLAS
libraries, CPU affinity and NUMA topology. Also bind the Linux architecture,
kernel release, glibc version and bytes, and dynamic-loader bytes. A declaration
that environment variables were set is not a substitute for these readbacks.
Bind the non-unique CPU numerical execution class (vendor/family/model/stepping,
microcode and ISA projection), NumPy CPU dispatch and BLAS runtime dispatch.
`PATH`, `LD_LIBRARY_PATH`, `LD_PRELOAD`, `sys.path` and the working directory
must match their allowlisted logical bindings; raw private paths are not retained.

### 6. Apply and read back the PyTorch numeric contract

At process initialization, require:

```python
torch.set_default_dtype(torch.float64)
torch.use_deterministic_algorithms(True, warn_only=False)
torch.set_deterministic_debug_mode("error")
torch.backends.cudnn.benchmark = False
torch.backends.cudnn.deterministic = True
torch.backends.cuda.matmul.allow_tf32 = False
torch.backends.cudnn.allow_tf32 = False
torch.set_float32_matmul_precision("highest")
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
```

Automatic mixed precision and `torch.compile` are disabled. Seed Python,
NumPy's explicitly constructed generator, PyTorch CPU and all visible CUDA
generators from the registered seed assignment. A declaration or source-code
setting is not sufficient; the in-process receipt must read back every
available state and fail on an unsupported nondeterministic operation.

### 7. Execute deterministic canaries

Run the frozen PINN canary twice on each role, from fresh processes, with the
same registered seed and inputs. Predictions and checkpoints must be bitwise
equal within a role. Then run the same canary once per role and compare the
cross-host artifacts.

Cross-host bitwise equality is required even for the provisional label
`STRUCTURAL_RECEIPT_EQUIVALENT_CANDIDATE_NOT_ATTESTED`. A failure does not license a wider tolerance
after looking at the result. It triggers the preregistered cross-machine
sensitivity analysis and prohibits pooling the two executions as identical
replicates.

### 8. Keep history separate from current admission

The immutable v0.1 bytes are pinned by
`scripts/remote/verify_pinn_gpu_runtime_lock_v01.py`. Its default mode evaluates
current-project applicability and deliberately exits non-zero with
`REJECT_CURRENT_SUPERSEDED`. Historical archaeology must be requested
explicitly:

```text
python scripts/remote/verify_pinn_gpu_runtime_lock_v01.py --repo .
python scripts/remote/verify_pinn_gpu_runtime_lock_v01.py --repo . --historical-bytes-only
python -m pytest -q tests/workflows/test_pinn_gpu_runtime_lock_v01.py
```

Only the second command can return `PASS_HISTORICAL_BYTES_ONLY`; that result
still carries `current_project_applicable=false`, `formal_eligible=false`, and
`research_execution_authorized=false`. The validator is pure and read-only.
Its pair function consumes already-collected redacted observations;
it does not collect, sign or independently attest them. It requires positive
CUDA Driver API, selected-device binding, pre-launch environment, BLAS,
thread-pool, same-process PID and compiled-architecture evidence, but always
reports `diagnostic_equivalent=false` and `formal_eligible=false`. Matching
untrusted objects establish structural agreement only. A future trusted
collector and replay of the raw manifests are prerequisites for any diagnostic
equivalence label. The portable v0.2.1 successor must independently satisfy its
staging and admission evidence; it is not promoted by the existence of this
record. Do not rewrite this historical draft from `HOLD` to `PASS`.

## How machine differences affect scientific results

Different machines can change PINN trajectories despite identical source code
and seeds. GPU architectures select different kernels and reduction orders;
driver/cuDNN/cuBLAS builds may change algorithms; CPU BLAS, thread scheduling
and data loading can alter ordering; and floating-point non-associativity can
amplify small differences during non-convex optimization.

Therefore results are classified rather than assumed equivalent:

| Observation | Classification | Scientific handling |
| --- | --- | --- |
| Same full runtime and hardware-class records; same-host and cross-host canaries bitwise equal | diagnostic equivalent candidate | may proceed to final-lock review; still not admitted by this draft |
| Software identical but GPU/driver/loaded-library record differs | different compute environment | run preregistered cross-machine sensitivity; do not pool as identical replicates |
| Same environment but same-host repeat is not bitwise equal | nondeterministic execution | stop; locate nondeterministic operation or runtime state |
| Wheel version matches but artifact/import/native-library hash differs | incomplete or contaminated software closure | stop and reprovision from the verified wheelhouse |
| Primary conclusion changes across admissible environments | machine-sensitive scientific result | report the sensitivity and withhold a hardware-invariant claim |

The paired sensitivity analysis belongs to the internal compute-environment
and result-sensitivity framework. It should compare preregistered scientific
endpoints, effect estimates, uncertainty, sign/decision stability and numerical
drift; environment labels must not be chosen after inspecting which machine
produced the preferred result.

## Current hard blockers

The v0.1 closure omits the current `ruamel.yaml`, `ruamel-yaml-clib`,
`cryptography`, `cffi`, and `pycparser` requirements and is superseded for
current-project use. In
addition, the interpreter artifact, both installed wheel closures, driver and GPU
records, thread-pool/native-library readbacks, source commit, canary authority,
provisioning-tool binary, same-host repeats and cross-host canary are all unobserved. In addition, the
existing strict GPU compute-admission contract has no accepted complete GPU
lock and does not yet implement full lock-to-runtime semantic binding. This
historical v0.1 draft deliberately does not modify or bypass that contract.

Consequently, v0.1 documents a historically reproducible design and its
fail-closed checks. It is not the current environment design and does not claim
that either GPU role is provisioned, compatible, equivalent, or ready for
formal PINN evidence.
