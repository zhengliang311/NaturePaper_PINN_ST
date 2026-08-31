# Compute-environment evidence and fail-closed admission v0.2

This document belongs to the non-submission reproducibility archive. It
describes evidence controls for urban road traffic simulation and PINN
workloads. It contains no server address, account, credential, or private
filesystem location.

Version 0.1 remains a useful diagnostic inventory and cross-machine
sensitivity prototype. Version 0.2 is a separate, fail-closed evidence core;
it does not reinterpret an earlier v0.1 receipt as formal evidence. In this
revision, raw receipt replay can establish internal consistency only. Formal
admission is deliberately unavailable until trusted-launcher attestation,
result-artifact replay, and full lock-to-runtime semantic binding are
implemented.

## Authority and trust boundary

The authoritative contract is
`configs/environments/compute_runtime_contract_v0.2.json`. The collector pins
the SHA-256 of its exact raw bytes and then validates every security-relevant
field, including required capabilities, deterministic-algorithm state,
TF32/AMP restrictions, source policy, process semantics, and pair replay
semantics. A caller cannot weaken one field while retaining the v0.2 name.

Receipt and pair self-hashes are integrity checks only. They are not trusted
launcher or scheduler attestations and cannot establish the provenance of a
complete replacement receipt. This limitation is stated in every receipt and
pair artifact. The pair verifier therefore emits `internal_consistency` but
always emits `formal_admission: false` and `eligible: false` in v0.2.

The v0.2 API binds an observed environment to a declared workload and its
claimed result; calling the API is not proof that the workload actually
executed. A future formal campaign must use a trusted launcher to start the
registered workload, retain launcher/process evidence, and cross-validate the
POST result-manifest SHA-256 against the independently verified scientific
result artifact. The current absence of that implementation is the explicit
hard-failure reason `TRUSTED_LAUNCHER_ATTESTATION_UNAVAILABLE`.

## Evidence modes

`OUT_OF_PROCESS_DIAGNOSTIC` is the only command-line collection mode. It is
always formally ineligible. In particular, the CLI exposes no evidence-mode or
container-digest option.

`IN_PROCESS_FORMAL` describes how a receipt was collected; it is not a formal
admission decision. It is available only through the importable API:

1. the workload process calls `begin_formal_evidence(...)` before `ENV_PRE`;
2. that call creates a 256-bit process nonce and records the current PID;
3. the same process calls `collect_in_process_receipt(..., phase="ENV_PRE")`;
4. after the workload succeeds and its result manifest is durably available,
   the same context is used for `ENV_POST`, with exit code zero and the result
   manifest SHA-256.

Collection fails if the context PID differs from the current collector PID.
Each receipt binds the run identifier, workload identifier, workload
specification SHA-256, process nonce, context and collector PIDs, evidence mode,
source identity, monotonic timestamp, and human-readable UTC time. These are
consistency bindings; v0.2 does not treat caller-provided identifiers or a
process nonce as trusted-launcher evidence.

## Source and software identity

The source observation requires a Git repository with successful status
probes, a clean worktree, an exact full commit equal to the preregistered
commit, and a SHA-256 manifest of `git ls-tree -r --full-tree -z <observed
commit>`. It never asks the moving `HEAD` symbol for the tree after observing a
commit. Each source snapshot sandwiches the tree read between repeated HEAD
and status observations, and equal snapshots are required before and after all
runtime probes. A mixed or changing snapshot is formally ineligible.
Deployment-manifest admission is deliberately not implemented; its absence
cannot be filled by a caller assertion.

A declared lock is read exactly once. Its SHA-256 and parsed status are derived
from the same immutable byte string, eliminating a digest/status split read. A
complete lock document is structurally accepted only when all of the following
match the fixed profile contract:

- repository-relative path;
- exact file SHA-256;
- parsed document status equal to the required final status.

The existing SUMO server runtime lock has the pinned bytes but its recorded
status is `DRAFT_NOT_RUN`; it is therefore rejected. Presence at an accepted
path alone is insufficient. More importantly, accepting the lock document is
not the same as proving that the loaded Python executable, actual TraCI and
sumolib import trees, and dynamic dependency closure match its records. The
software-runtime semantic binding required by this v0.2 admission mechanism is
not yet implemented; this is distinct from environment-neutral scientific-
artifact projection modules. Every receipt therefore records
`SOFTWARE_RUNTIME_SEMANTIC_BINDING_UNIMPLEMENTED` and remains formally
ineligible. Likewise, v0.2 has no caller-supplied container digest. A trusted
runtime container readback is not yet implemented, so it cannot rescue an
incomplete binding.

## Runtime completeness

Environment assessment checks CPU identity, NUMA topology, process affinity,
actual loaded BLAS-library evidence after matrix multiplication,
`PYTHONHASHSEED`, thread control, SUMO/TraCI observations, and the complete
PyTorch numeric policy when PyTorch is present. Every declared thread-control
variable must have an explicit accepted value: the six backend thread-count
variables are fixed to one, `OMP_DYNAMIC` and `MKL_DYNAMIC` must explicitly be
`0` or `FALSE`, and missing values or the former sentinel `NONE` are rejected.
The CPU profile requires an explicitly empty `CUDA_VISIBLE_DEVICES`; both
profiles require an accepted cuBLAS workspace value. `PYTHONHASHSEED` is
range-checked, but an in-process environment read cannot prove it existed at
interpreter launch, so
`PYTHONHASHSEED_PRELAUNCH_ATTESTATION_UNAVAILABLE` remains a hard failure until
the launcher supplies that evidence.

Environment variables are not accepted as proof of the active native runtime.
After the NumPy matrix multiplication, v0.2 calls `threadpoolctl` in the same
process, hashes its module and every reported native library, requires a
non-empty readback, requires every active pool to report one thread, and binds
the loaded BLAS-library hashes to those records. Missing `threadpoolctl`, an
unhashed library, an unobserved thread count, or a BLAS/thread-pool mismatch is
ineligible. The strict GPU profile additionally requires a single visible CUDA
device, deterministic cuDNN, disabled AMP/TF32, and an accepted cuBLAS workspace
setting.

The v0.1 inventory records the host GPU list but not a same-process binding
between PyTorch's selected device and its GPU UUID, PCI address, and compute
capability. Consequently, v0.2 reports
`GPU_SELECTED_DEVICE_BINDING_EVIDENCE_INCOMPLETE` and refuses formal GPU
admission. This explicit refusal prevents a whole-host inventory from being
mistaken for the accelerator actually used by a training process.

Module discovery is not module availability. The v0.2 collector performs the
actual NumPy/BLAS and PyTorch imports. If a missing CUDA or BLAS runtime makes
an import raise `ImportError`, `OSError`, `ValueError`, or another supported
runtime-load exception, the collector emits an unavailable runtime plus a
formal-failure record containing only the exception type and a SHA-256 of its
message. The raw message is not retained because it can contain private paths.
The same rule covers a PyTorch failure while applying the process-local numeric
policy before `ENV_PRE`.

Actual-import tree binding for TraCI and sumolib is intentionally not claimed:
the current inventory still observes discovery origins rather than replaying a
complete imported package tree against the runtime lock. This is one of the
required semantic bindings above and is therefore an explicit formal hard
failure, not an inferred pass from a non-null origin hash.

SUMO identity does not use a loose search for the word `Version`. The parser
accepts only a fixed, exact first non-empty header (`Eclipse SUMO sumo 1.25.0`
for the strict reference, with a separately listed legacy header grammar), and
rejects a second conflicting SUMO header. License text after the header may
legitimately contain `Version 2` and is not interpreted as the SUMO semantic
version. The evidence retains the full stdout SHA-256, stderr SHA-256, binary
SHA-256, and a hash of the resolved executable path. The v0.2 runtime
observation cross-binds the version, binary hash, and full stdout hash to the
frozen 1.25 observation; an altered build is ineligible, while path identity is
retained for comparison rather than treated as semantic runtime closure.

## Pair verification

The public verifier interface is:

```python
verify_pair(
    pre_raw=pre_bytes,
    post_raw=post_bytes,
    contract=contract,
    contract_raw=contract_bytes,
)
```

It strictly parses and replays both canonical receipts. It checks equal
run/workload/source/nonce/PID/profile bindings, equal stable identity, a
strictly later POST monotonic timestamp, workload exit code zero, and a POST
result-manifest SHA-256. `verify_pair_artifact(...)` also requires both raw
receipts and accepts the pair artifact only when it is byte-for-byte identical
to the replay result. These checks produce `internal_consistency` and its own
reason list. They never produce admission: `formal_admission` and the legacy
`eligible` field are fixed to false, and the formal reason list includes
`TRUSTED_LAUNCHER_ATTESTATION_UNAVAILABLE`. No API treats raw self-consistent
receipts or a standalone pair self-hash as formal proof. The downstream result
sensitivity engine now requires `formal_admission: true`; consequently, it
fails closed with the current v0.2 verifier until a separate trusted launcher
implementation exists.

The pair comparison values retain complete source, lock, container, operating
system, affinity, thread-environment, software-identity, and PyTorch-runtime
structures, together with the active thread-pool readback and explicit
software semantic-binding status, in addition to the v0.1 classification fields. Downstream
cross-machine analysis must therefore classify every stable leaf difference;
it cannot label two environments identical merely because a short allowlist
matched.
