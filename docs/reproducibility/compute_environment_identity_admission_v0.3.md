# Compute-environment identity and fail-closed admission v0.3

This document belongs to the non-submission reproducibility archive for urban
road traffic simulation and PINN experiments. It is not manuscript narrative.
It contains no server address, account, credential, or private filesystem
location.

Version 0.3 does not revise or reinterpret v0.1 or v0.2 evidence. It creates a
new identity model so that a result difference is not casually attributed to
"the machine" when the physical host, allocation, software stack, numerical
policy, or several of these changed together. Its raw replay can establish
internal consistency, not formal provenance. Every v0.3 receipt and pair has
`formal_admission: false` and `eligible: false`.

## Three independent identities

The authoritative contract is
`configs/environments/compute_environment_identity_contract_v0.3.json`. Its
exact raw-byte SHA-256 is
`a209971e70ebf763a0a7767fca451f355d7c1d04f0cfbcfe40ab12f297c17a0f`
and is pinned by the collector.

The receipt keeps three hashes with different scientific meanings:

1. `physical_instance_identity_sha256` answers whether observations are tied
   to the same physical/virtual host instance. Raw machine identifiers are
   forbidden. The collector hashes OS-installation and SMBIOS anchors
   separately, and host verifiability requires at least two independent anchor
   groups. This identity is not part of numerical runtime equivalence.
2. `runtime_equivalence_identity_sha256` describes the seven factor axes that
   can affect numerical or traffic-simulation output. It excludes physical
   serials and the scheduler allocation. The pair-level identity uses the
   workload-specific POST scientific-library closure, as described below.
3. `allocation_identity_sha256` describes what this process was actually
   assigned: exact process affinity, CPU-to-socket/core/NUMA topology,
   cgroup/cpuset and memory limits, scheduler environment hashes, Windows
   processor groups/CPU Sets, and the selected accelerator binding. NVIDIA
   UUID/PCI and visibility values are retained only as hashes. It does not
   retain a raw hardware serial or raw GPU instance identifier.

Consequently, two receipts can show a different physical instance while
retaining equal runtime-equivalence and allocation identities. Conversely,
the same host can have different allocation or runtime identities. A self-hash
does not authenticate any of these claims; it only detects accidental byte
changes.

## Seven factor axes

The runtime-equivalence composite contains exactly these independently hashed
axes:

- `physical_hardware`: CPU architecture/model/flags/topology, NUMA topology,
  GPU model/capability/memory, and the de-instanced topology/capacity class
  actually exposed to the workload, but no serial anchor;
- `firmware_driver`: CPU microcode, BIOS identity hashes, and instance-free
  NVIDIA driver/vBIOS classes;
- `os_kernel`: kernel/OS/libc identity plus a stable deployment class (WSL,
  untrusted-image container, or non-containerized/unobserved-VM boundary);
- `interpreter_runtime`: CPython executable/ABI/version and ordered hashed
  identities for `sys.path`, `PYTHONPATH`, and `LD_LIBRARY_PATH`;
- `sumo_traci_runtime`: exact SUMO binary/path/output identity and actual
  imported `sumolib` and TraCI origin/version identities;
- `scientific_libraries`: actual imported scientific packages, BLAS dispatch,
  native thread pools, and same-process loaded dynamic-library mappings;
- `numerical_policy`: seed-registry identity, Python/NumPy/PyTorch policy,
  threads, dtype/device, deterministic mode, TF32/AMP, compile configuration,
  and all frozen numerical environment identities.

Path hashes intentionally participate in strict identity. Equal package
versions at different interpreter, import, or loaded-library paths are not
called a common runtime. A cross-machine path-hash difference is classified as
interpreter or scientific-library drift. It must not be erased to manufacture
an apparently controlled comparison.

Microcode and vBIOS remain in `firmware_driver`. A typical cross-hardware
comparison changes both `physical_hardware` and `firmware_driver`; it must be
reported as a joint hardware-stack change unless evidence genuinely isolates
one axis. A seven-axis-equal comparison is a common-runtime comparison. A
comparison with multiple unequal axes cannot identify a pure hardware,
driver, SUMO, or library effect.

Equality of missing firmware values is not firmware equivalence. If CPU
microcode or any BIOS date/vendor/version identity is unavailable, the pair
adds `FIRMWARE_IDENTITY_INCOMPLETE`; a GPU profile also requires its selected
driver and vBIOS identity. This reason blocks a common-firmware or
common-runtime diagnostic interpretation even when both receipts contain the
same null fields.

## Numerical and dynamic-loader closure

The numerical environment identity includes, at minimum:

- instance-free `CUDA_VISIBLE_DEVICES` selection semantics and
  `CUBLAS_WORKSPACE_CONFIG`;
- OMP, MKL, OpenBLAS, BLIS, NumExpr, and VecLib thread controls;
- `NVIDIA_TF32_OVERRIDE`;
- TorchInductor, Triton, Torch compile/debug/cache controls;
- NCCL algorithm, protocol, transport, and blocking-wait controls; and
- `PYTHONHASHSEED`.

`CUDA_VISIBLE_DEVICES` is a deliberate exception to the generic hashed-value
rule. Its generic numerical parser retains only presence/explicit-empty state,
ordered token kinds, token count, and whether each token mapped to the observed
inventory; parser support is not admission. The CPU profile accepts only an
explicitly empty value, and the GPU profile accepts only one canonical GPU UUID
selection semantic. It retains neither raw UUID/PCI tokens, their hashes, nor
GPU model/capability/memory. Thus two hosts with the same single-device
UUID-selection strategy can retain the same numerical policy even when their
GPU UUIDs or models differ. GPU model/capability/memory
belong only to `physical_hardware`; UUID/PCI hashes and the exact visibility
value hash remain only in the allocation and selected-device binding. This
prevents one hardware change from being counted again as a numerical-policy
change.

Other potentially private or instance-specific values are retained only as hashes.
Safe booleans, integer counts, and cuBLAS workspace forms have separate parsed
readback fields. The PyTorch identity records intra-op and inter-op threads,
default device and dtype, float32 matmul precision, deterministic-algorithm
state and debug mode, cuDNN benchmark/determinism, TF32/AMP, build versions,
and selected Dynamo/Inductor configuration. The collector records that actual
workload compile invocations are unobserved; it never infers "not compiled"
from an empty cache.

The loaded-library mapping includes file and path hashes for the actual
process mappings, not merely package metadata. Categories cover the CUDA
driver and runtime, cuBLAS, cuDNN, NCCL, CUDA solver/sparse/FFT/random/compiler
and JIT components, loader, glibc/UCRT, libstdc++/MSVC runtime, OpenMP, Python,
Torch, and BLAS. Unhashable mappings are counted and fail completeness.
Category assignment is recomputed from anchored, whole-basename patterns.
Substring lookalikes such as `totally_not_cudart_fake.so` and
`darktorchmalware.dll` remain unclassified and cannot satisfy CUDA or Torch
closure.

Importing PyTorch or calling `cuda.is_available()` does not necessarily load
cuBLAS, cuDNN, or NCCL. Therefore v0.3 does not require PRE and POST
`scientific_libraries` axes to be byte-identical. It applies these rules:

1. the profile defines a minimum PRE mapping closure;
2. the raw workload receipt binds a sorted set of required POST categories;
3. PRE mappings and thread-pool records may remain or gain classified POST
   mappings, but may not disappear or change identity;
4. a newly loaded mapping with no recognized category is unknown drift and
   fails internal consistency;
5. imported-package and BLAS-dispatch core evidence must remain equal; and
6. the pair's `scientific_libraries_identity_sha256` and seven-axis composite
   use the POST workload-specific closure.

The single-device GPU profile does not require NCCL. A distributed workload
must explicitly bind `nccl` in its workload-specific required POST categories.
This prevents a single-device run from failing solely because NCCL was never
loaded, while also preventing an unregistered distributed-library dependency
from being silently accepted.

## Allocation and selected-device evidence

Linux is the primary formal-candidate platform. The collector binds
`sched_getaffinity`, `/proc/self/status` CPU and memory-node lists, cgroup v1 or
v2 path hash, and the effective cpuset/memset. The verifier parses the CPU-list
grammar, requires consistent affinity and status sets, and requires the
process set to be contained in the effective cgroup cpuset. It independently
replays an exact allocation-only mapping from each logical CPU to socket,
physical core, and NUMA node, validates memory-node identifiers against that
mapping, requires one physical core to belong to only one NUMA node, and
rebuilds the full-machine de-instanced NUMA class to require equality with the
`physical_hardware` axis. Scheduler values are hashed individually.

Exact CPU identifiers do not enter a factor axis. From the allocation mapping,
the verifier deterministically rebuilds an instance-free selected-resource
class containing the selected logical and physical-core counts, the
threads-per-core multiset, per-socket logical/core-count multiset, per-NUMA
logical/core-count multiset, SMT policy, allowed-node capacity multiset and
total, and cgroup `memory.high`, `memory.max`, and `memory.swap.max` classes.
Thus two topologically isomorphic CPU-ID selections may share a factor class,
while SMT siblings versus separate cores, one versus multiple sockets/NUMA
nodes, or different capacity/limits cannot.

Namespace inode targets, `/proc/self/mountinfo`, process cgroup files, and
Slurm/container instance paths belong to the allocation/execution envelope,
not `os_kernel`. They must remain equal across one execution's PRE and POST
receipts, so an in-run namespace or cgroup transition fails replay. They are
excluded from the seven-axis runtime composite, so two otherwise equal jobs in
different Slurm cgroup instances are not mislabeled as an OS change. A trusted
container image digest is unavailable and remains a blocker; namespace inode
hashes are never used as a substitute image identity.

For a GPU profile, `CUDA_VISIBLE_DEVICES` must contain exactly one trimmed,
canonical uppercase GPU UUID token that maps to the runtime current device and
the allocation-only NVIDIA joint inventory. Numeric ordinals are rejected:
without a separately frozen and verified CUDA enumeration order, an ordinal
cannot be assumed to equal an `nvidia-smi` index. The whole visibility-value
digest must equal its sole token digest and the selected joint-record UUID
digest. The verifier rejects digests of known unavailable/sentinel values,
requires UUID/PCI format classes produced by the collector's raw-value checks,
and requires selected hardware, driver, and vBIOS fields to match one and the
same joint device record. Physical and firmware factor classes are
independently recomputed from that joint inventory after removing instance
identifiers. A CPU profile requires an explicitly empty visibility value and
no runtime-current CUDA device.

Because a hash does not reveal whether an arbitrary unknown preimage had valid
UUID/PCI syntax, the verifier does not treat the persisted format label as
attestation. Raw identifiers remain forbidden, and
`GPU_IDENTIFIER_PREIMAGE_FORMAT_ATTESTATION_UNIMPLEMENTED` remains a fixed
formal blocker.

On Windows with more than 64 logical processors, a single affinity bit mask is
not host-wide evidence. v0.3 requires active group counts, process group IDs,
a complete thread count, one unique thread-level group-affinity record per
process thread, and complete CPU Set evidence. The current collector does not
implement thread/CPU-Set enumeration and therefore always reports incomplete
group-aware evidence on such a host. The verifier can structurally replay a
future complete record but cannot convert it into formal admission.

Static topology and memory limits do not close performance-state control.
Dynamic frequency, temperature, power, thermal throttling, and co-tenant load
belong in workload telemetry rather than stable identity; GPU ECC, compute
mode, MIG, power/application-clock and negotiated PCIe-mode closure is also not
implemented here. Every v0.3 pair therefore carries
`WALL_CLOCK_RESOURCE_POLICY_INCOMPLETE` and must not claim that wall-clock
differences are machine-independent. Missing topology or memory-capacity
readback additionally produces `WORKLOAD_RESOURCE_TOPOLOGY_CLASS_INCOMPLETE`
or `WORKLOAD_MEMORY_CAPACITY_CLASS_INCOMPLETE` instead of silently collapsing
to a count-only class.

## PRE/workload/POST raw replay

The complete API is:

```python
verify_run(
    pre_raw=pre_bytes,
    workload_raw=workload_bytes,
    post_raw=post_bytes,
    expected_workload_spec_raw_sha256=spec_digest,
    expected_scientific_input_manifest_sha256=scientific_input_digest,
)
```

The verifier strictly parses canonical JSON and replays all three exact byte
strings. PRE and POST must retain equal run/workload/spec, process nonce,
process identity, physical instance, allocation, and all static axes. The raw
workload receipt must bind the exact PRE and POST raw-byte hashes, strict
monotonic bounds, result manifest, scientific-input manifest, command
manifest, checkpoint input/output identities, RNG PRE/POST identities, and
exit code zero.

The result-sensitivity v0.3 adapter uses the authoritative `verify_run`
triplet API above and passes the preregistered workload-specification digest.
The following two-receipt helper exists only for historical diagnostics and is
explicitly non-authoritative:

```python
verify(
    pre_raw=pre_bytes,
    post_raw=post_bytes,
    expected_workload_spec_raw_sha256=spec_digest,
    expected_scientific_input_manifest_sha256=scientific_input_digest,
)
```

Because it has no workload bytes, it deterministically reports
`WORKLOAD_RECEIPT_RAW_REQUIRED`, `raw_replay_complete: false`, and
`formal_admission: false`. It never reconstructs or guesses the missing
workload artifact.

The pair schema is `COMPUTE_ENVIRONMENT_PAIR-v0.3`. In addition to the three
aggregate identities, it exposes these top-level classification fields:

- `physical_hardware_identity_sha256`;
- `firmware_driver_identity_sha256`;
- `os_kernel_identity_sha256`;
- `interpreter_runtime_identity_sha256`;
- `sumo_traci_runtime_identity_sha256`;
- `scientific_libraries_identity_sha256`; and
- `numerical_policy_identity_sha256`.

It also retains the raw PRE/workload/POST SHA-256 values, run and process
bindings, full comparison evidence, the PRE-to-POST loader transition, and an
integrity-only pair self-hash. The pair directly exposes workload start/end
monotonic bounds, the scientific-input-manifest digest, and hashes of the
de-instanced workload-exposed resource and firmware classes. A standalone pair
artifact is accepted only when it is byte-for-byte equal to a fresh replay of
all three raw artifacts.

## Fixed formal blockers

Even a structurally complete triplet remains formally ineligible. The
authoritative blockers are:

- `CHECKPOINT_ARTIFACT_REPLAY_UNIMPLEMENTED`;
- `CONTAINER_NAMESPACE_BOUNDARY_ATTESTATION_UNIMPLEMENTED`;
- `DESCENDANT_PROCESS_OS_CLOSURE_UNIMPLEMENTED`;
- `DYNAMIC_LOADER_WORKLOAD_BOUNDARY_ATTESTATION_UNIMPLEMENTED`;
- `GPU_IDENTIFIER_PREIMAGE_FORMAT_ATTESTATION_UNIMPLEMENTED`;
- `PYTORCH_COMPILE_EXECUTION_BINDING_UNIMPLEMENTED`;
- `RNG_SEED_APPLICATION_ATTESTATION_UNIMPLEMENTED`;
- `SCIENTIFIC_INPUT_CONSUMPTION_BINDING_UNIMPLEMENTED`;
- `TRUSTED_SCHEDULER_ALLOCATION_ATTESTATION_UNIMPLEMENTED`; and
- `WORKLOAD_EXECUTION_BINDING_UNIMPLEMENTED`.

These blockers are code and contract constants, not caller-supplied status.
The current process can observe itself, but it cannot prove that a trusted
launcher started the registered workload, that every descendant inherited the
same closure, that the scheduler allocation is authentic, or that the
scientific program consumed exactly the registered inputs and checkpoints.
No v0.3 API can emit `formal_admission: true`.
