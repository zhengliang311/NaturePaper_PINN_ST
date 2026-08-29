# Strict PINN numerical policy v0.1

## Scope

This is an internal reproducibility protocol for the urban road traffic PINN
workload. It is not a manuscript or Supplementary Information artifact, does
not authorize training, and does not support a scientific claim. The policy is
bound to the current project dependency bytes and to the non-admitted common
Linux portable-runtime candidate. It does not reactivate the superseded PINN
GPU runtime v0.1 lock.

The executable verifier is
`scripts/remote/verify_pinn_strict_numerical_policy_v01.py`; the frozen policy
is `configs/environments/pinn_strict_numerical_policy_v0.1.json`.

## Required snapshot values

The `STRICT_GPU_REF` compute-environment v0.3 snapshot must show all of the
following values exactly:

| Component | Required value |
|---|---:|
| PyTorch default dtype | `torch.float64` |
| deterministic algorithms | enabled |
| deterministic algorithms warn-only | disabled |
| deterministic debug mode | `2` (`error`) |
| cuDNN deterministic | enabled |
| cuDNN benchmark | disabled |
| active automatic mixed precision/autocast | disabled |
| CUDA matmul TF32 | disabled |
| cuDNN TF32 | disabled |
| float32 matmul precision | `highest` |
| PyTorch intra-op threads | `1` |
| PyTorch inter-op threads | `1` |
| each active native thread-pool record | `1` thread |

`BLIS_NUM_THREADS`, `MKL_NUM_THREADS`, `NUMEXPR_NUM_THREADS`,
`OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, and `VECLIB_MAXIMUM_THREADS` must
each be represented by the exact intended prelaunch string `1`. `MKL_DYNAMIC`
and `OMP_DYNAMIC` must each be `FALSE`. `CUBLAS_WORKSPACE_CONFIG` must be
`:4096:8`, `NVIDIA_TF32_OVERRIDE` must be `0`, and `PYTHONHASHSEED` must be
`0`. Presence, parsed value, safe exact value, and value hash must all agree.
A missing, empty, malformed, differently typed, or differently hashed record
fails configuration compliance. The current receipt observes process
environment values only after interpreter start; it does not attest that those
values were inherited before Python, CUDA, cuBLAS, or PyTorch initialization.

For the currently bound candidate (`torch 2.6.0+cu118`, CUDA runtime 11.8),
`NVIDIA_TF32_OVERRIDE=0` is treated as sufficient to defeat a conflicting
`TORCH_ALLOW_TF32_CUBLAS_OVERRIDE=1`. The current PyTorch documentation says
the latter forces cuBLAS TF32 over PyTorch's matmul-precision setting, while it
also says the NVIDIA override disables TF32 globally and overrides PyTorch
settings. More importantly for the exact candidate, the archived CUDA 11.8
cuBLAS manual says the NVIDIA override defeats defaults and programmatic
library configuration. See the [PyTorch CUDA environment-variable reference](https://docs.pytorch.org/docs/stable/cuda_environment_variables.html)
and [CUDA 11.8 cuBLAS reference](https://docs.nvidia.com/cuda/archive/11.8.0/cublas/index.html#cublasComputeType_t).
This interpretation is bounded to the pinned CUDA/cuBLAS family and must be
re-reviewed after any runtime change; it does not admit the draft runtime.

The native thread-pool probe must succeed and return at least one active
record. An empty record list does not prove single-thread execution. Boolean
values do not satisfy integer thread-count fields.

## Compile boundary

The required scientific execution mode is eager-only and `torch.compile` is
forbidden. Compute-environment v0.3 records compile configuration but states
that actual workload compile invocations are unobserved and execution binding
is unimplemented. Those two `false` fields mean *unobserved/unimplemented*,
not that zero compile invocations were proved.

Consequently, even a snapshot in which every required value matches receives
`VERIFIED_SNAPSHOT_NONAUTHORIZING`, while
`compile_execution_binding_status` remains `UNIMPLEMENTED_FAIL_CLOSED`. The
verifier retains these blockers:

- `PYTORCH_COMPILE_EXECUTION_BINDING_UNIMPLEMENTED`;
- `PRELAUNCH_ENVIRONMENT_INHERITANCE_ATTESTATION_UNIMPLEMENTED`;
- `WORKLOAD_EXECUTION_BINDING_UNIMPLEMENTED`;
- `RNG_SEED_APPLICATION_ATTESTATION_UNIMPLEMENTED`;
- `CHECKPOINT_ARTIFACT_REPLAY_UNIMPLEMENTED`;
- `UNINITIALIZED_MEMORY_POLICY_READBACK_UNIMPLEMENTED`.

PyTorch 2.6 documents that
`torch.utils.deterministic.fill_uninitialized_memory` defaults to `True` when
deterministic algorithms are enabled, but applications may turn it off. The
v0.3 receipt does not read back that live value, so this policy cannot claim
that uninitialized-memory filling remained enabled. The explicit blocker is
retained until a successor collector observes and workload-binds the value.
See the [PyTorch 2.6 reproducibility reference](https://docs.pytorch.org/docs/2.6/notes/randomness.html#filling-uninitialized-memory).

No caller flag, self-declared eager-mode value, configuration hash, or matching
PRE/POST snapshot may remove those blockers. A future version must bind the
entire workload execution path and prove eager-only execution before it can
consider admission.

## Use

Contract and current-project binding validation performs no scientific work:

```text
python scripts/remote/verify_pinn_strict_numerical_policy_v01.py --contract-only
```

A previously collected compute-environment v0.3 receipt can be replayed with
`--receipt` and its exact `--phase`. The verifier emits a canonical decision
record that binds the upstream-verified receipt phase and raw-byte SHA-256. A
direct in-memory snapshot evaluation is explicitly marked as not having passed
upstream receipt replay. Both paths validate the exact frozen policy bytes and
current-project bindings; a reconstructed mapping cannot substitute for those
bytes while retaining the frozen policy digest. A matching configuration exits
with code `3`, deliberately signalling that execution remains on hold; a
malformed or mismatching snapshot exits with code `2`. The command neither
imports PyTorch directly nor changes any runtime setting.

## Explicit non-claims

This version does not bind the scientific workload, its input consumption,
RNG seed application, initial or final checkpoint, compile invocation history,
the live uninitialized-memory fill policy, or policy stability between capture
points. It does not prove bitwise
reproducibility across hosts, drivers, CUDA libraries, PyTorch builds, or
processor architectures. No training, SUMO traffic step, TraCI traffic
connection, or server scientific workload was executed to create this policy.
