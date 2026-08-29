# Unified compute-evidence graph v0.4: structural slice

This document belongs only to the non-submission reproducibility archive for
urban road traffic simulation and physics-informed neural-network experiments.
It is not scientific manuscript or Supplementary Information text. It contains
no server address, account, credential, or private host identity.

## Decision and scope

Version 0.4 defines the first unified evidence graph joining five evidence
families that were previously separate:

1. the analysis/registry identity (`analysis_id`, `entry_id`, external
   preregistration commit `P`, execution commit `E`, and canonical plan
   commitment);
2. an immutable Git-object execution-root manifest and exact workload command;
3. the raw PRE/workload/POST byte triplet from the seven-axis v0.3 compute
   environment verifier;
4. a trusted-supervisor receipt and declared process-tree raw materials; and
5. scientific-input and result manifests whose entries retain the actual raw
   bytes, not only caller-supplied hashes.

The authoritative contract is
`configs/environments/compute_evidence_graph_contract_v0.4.json`. Its exact
raw-byte SHA-256 is
`74eac407eb8712b4af8eb641c30f74e98ffb9c314a4ce0bc004aa7b1e41e1135`.
The read-only verifier is
`scripts/remote/verify_compute_evidence_graph_v04.py`.

This is a **structural binding slice**, not execution attestation. A complete
report can state only that all supplied raw materials are mutually bound and
that the production v0.3 verifier accepted the exact environment triplet as an
internally consistent diagnostic. It cannot state that the immutable root was
the root actually executed, that the declared process tree is complete, or
that the scientific program consumed the supplied bytes. Therefore:

- `formal_admission` is always `false`;
- the verifier cannot emit `PASS` for any formal blocker;
- caller-supplied blocker or formal status fields are rejected; and
- v0.3 artifacts retain their original diagnostic, formally ineligible
  meaning.

## Authoritative graph edges

The graph contains no status claims. It contains only raw references and
identity values. Every raw reference has exactly four fields: a private-root
relative path, role, byte length, and SHA-256. The verifier rejects absolute or
non-normal paths, path reuse, missing files, symlinks in any path component,
special files, byte-length drift, and hash drift.

The analysis node binds one canonical preregistration replay report. The report
must identify the same `P`, `E`, analysis, entry, and plan commitment; show Git
object replay and declared chronology consistency; and retain the independent
timestamp and semantic-plan blockers. This graph does not independently prove
that `P` predates execution.

The workload-specification node repeats the five analysis identities and binds
the run, workload, strict workload kind, compute profile, input-manifest raw
SHA-256, entrypoint, and trusted-supervisor path. `P` and `E` are full object
identifiers of the declared repository object format and must differ.

The execution-root node requires:

- `IMMUTABLE_GIT_OBJECT_MATERIALIZATION` rather than worktree execution;
- the complete raw execution Git tree;
- the exact raw bytes, Git blob object identifier, mode, byte length, and
  SHA-256 for every declared execution-root entry; and
- the workload entrypoint and trusted supervisor among those entries.

The verifier recomputes every Git blob identifier and matches it to the raw
tree. `read_only_observed: true` remains a structural declaration, explicitly
labelled `STRUCTURAL_DECLARATION_NOT_KERNEL_ATTESTED`; it does not close
workload execution binding.

The command node requires shell-free immutable-root execution, working
directory `.`, exact entrypoint argv, `python -I -B -X utf8`, a raw canonical
environment object and its recomputed hash, canonical `PYTHONHASHSEED`, and the
workload-specification, execution-root, and scientific-input manifest hashes.

The scientific-input manifest has one or more actual raw Git blobs for every
role required by the workload kind. The verifier recomputes their Git object
identifiers and matches them to the execution tree. A declared digest without
the raw bytes fails replay. The result manifest likewise requires actual raw
copies for every required result role. These checks establish byte presence,
not byte consumption or scientific estimand semantics.

The graph passes the exact PRE/workload/POST raw bytes to the production a209
v0.3 `verify_run` API. Run, workload, profile, process nonce, process identity,
workload-specification digest, scientific-input digest, command digest, result
digest, and all three raw receipt hashes must agree with the other graph nodes.
This prevents a standalone pair artifact or a spliced triplet from substituting
for raw replay.

The process-tree node retains raw executable, NUL-delimited argv, and
NUL-delimited environment bytes for each declared process. A SUMO traffic
workload must contain a root trusted supervisor and one declared SUMO traffic
simulator process, and every declared child ancestry must terminate at that
supervisor without a cycle. The verifier matches the raw supervisor executable
to the v0.3 process-executable identity, requires its raw argv to name the
frozen supervisor, and requires its raw environment to cover every command
environment setting. For SUMO, the declared simulator executable bytes must
also match the v0.3 SUMO binary identity. The current node explicitly records
that launcher-owned cgroup capture, lossless kernel event replay, and an empty
terminal cgroup are not implemented. The supervisor node binds the process
identity and nonce plus the raw hashes of every graph component, but its
semantics remain `STRUCTURAL_BINDING_NOT_TRUSTED_ATTESTATION`.

## Workload applicability

`SUMO_TRAFFIC_CPU` is restricted to `STRICT_CPU_REF`, an explicitly empty
`CUDA_VISIBLE_DEVICES`, checkpoint mode `NONE`, and compile mode
`NOT_APPLICABLE_NO_TORCH`. It requires these input roles:

- road network;
- traffic demand;
- SUMO configuration;
- extreme-event configuration;
- traffic-signal control method configuration; and
- seed registry.

It requires metrics and traffic-trajectory results. Only the checkpoint, GPU
identifier, and PyTorch compile blockers are verifier-derived `N_A`. Process
closure, namespace/container, dynamic loader, RNG seed application, scientific
input consumption, scheduler allocation, and workload execution remain
`BLOCK` and cannot be made `N_A` by a caller.

`PINN_SINGLE_GPU_EAGER` is restricted to `STRICT_GPU_REF`, one canonical raw
uppercase GPU UUID selection token, checkpoint mode `REQUIRED`, and compile
mode `EAGER_ONLY`. It requires road-network, training-data, physics,
traffic-signal control method, seed-registry, and checkpoint-input roles, plus
metrics, model predictions, and checkpoint output. All ten blockers remain
`BLOCK` in this structural slice. `EAGER_ONLY` is a declared intended mode; no
compile-invocation interception or cache replay has yet been implemented.

`N_A` means only that a capability is outside the strict scientific workload
kind. It is not a passed attestation and does not move the graph toward formal
admission by itself.

## Fixed blocker derivation

The verifier derives exactly one of `BLOCK`, `N_A`, or `PASS` for each of the
ten v0.3 blockers. In this implementation it can derive only `BLOCK` or the
three narrowly authorized SUMO `N_A` values. A defensive code assertion rejects
any `PASS` result. The following remain unimplemented when applicable:

- checkpoint artifact replay;
- container/namespace boundary attestation;
- complete descendant-process operating-system closure;
- dynamic-loader closure during the workload and across descendants;
- GPU identifier raw-preimage origin attestation;
- PyTorch compile invocation/graph/kernel binding;
- RNG seed application, generator, worker and resume-state attestation;
- domain-specific scientific-input consumption;
- scheduler/control-plane allocation attestation; and
- proof that the declared immutable root was the root actually executed.

Even future closure of these ten items would not close independent
preregistration trusted-time, complete result-sensitivity plan semantics,
scientific estimand, sampling, statistical inference, or wall-clock resource
policy requirements.

## Read-only replay

The graph JSON and every JSON raw artifact must use canonical JSON bytes. A
private raw-material directory is supplied separately:

```text
python scripts/remote/verify_compute_evidence_graph_v04.py \
  --graph <canonical-compute-evidence-graph.json> \
  --raw-root <private-no-symlink-raw-material-directory>
```

A structurally valid graph returns or exclusively writes its canonical report
while retaining `formal_admission: false`, then exits with status `3`,
`STRUCTURAL_ONLY_NOT_FORMALLY_ADMITTED`. Exit status zero is never emitted by
this v0.4 CLI. Structural, raw-replay, parsing, or exclusive-output failure
exits with status `2` and a sanitized error digest; an existing output is never
overwritten. The verifier does not start SUMO, step a traffic simulation, train
a PINN, contact a scheduler, or access a remote server.

## Negative-test boundary

The v0.4 tests use the production a209 triplet verifier and cover both strict
workload kinds. They reject caller-forged PASS/formal claims, PRE/workload/POST
splicing, P/E mismatch, digest-only scientific inputs with missing bytes,
mutable-worktree execution, missing process raw material, SUMO/GPU profile
confusion, forged supervisor/SUMO executable bytes, command-environment
mismatch, noncanonical graph JSON, and reuse of one raw path across evidence
roles. These tests validate the structural boundary only; a later Linux
end-to-end slice must add launcher-owned cgroup, kernel process events, actual
loader events, trusted input loaders, seed application, and checkpoint replay
before any formal scientific server run can be considered.
