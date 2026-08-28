# Trusted local workload supervision and raw replay v0.3

This document is part of the non-submission reproducibility archive for urban
road traffic simulation and physics-informed neural-network experiments.  It
does not belong in a manuscript or supplementary scientific narrative.  It
contains no server address, account, credential, or private host identity.

## Scope and current decision

Version 0.3 adds a separately versioned parent launcher, same-process Python
supervisor, raw result copier, hash-chained event stream, and independent
verifier.  It does not modify or reinterpret v0.1 or v0.2 artifacts.  Its
implemented evidence can detect accidental source replacement, use of a dirty
Git tree, a changed workload specification, an argv mismatch, a changed
supervisor PID, reordered events, a substituted environment receipt, and a
changed result byte copy.

The current v0.3 implementation is deliberately **not formally admissible**.
`implemented_evidence_replay_complete` may be true after every implemented raw
check passes, but `launcher_replay_complete` and `formal_admission` remain
false for two independent reasons:

1. `DESCENDANT_PROCESS_OS_CLOSURE_UNIMPLEMENTED`: a workload executed by
   `runpy` in the supervisor PID can still start `subprocess`, `fork`,
   `multiprocessing`, or native descendants.  A short-lived descendant can
   escape before an after-the-fact `/proc` inventory.  Polling is not treated
   as proof.  Formal closure requires a pre-created, launcher-owned Linux
   cgroup or PID namespace with kernel-observed membership and an empty,
   durably captured terminal state.
2. `SCIENTIFIC_INPUT_CONSUMPTION_BINDING_UNIMPLEMENTED`: the present workload
   specification binds the entrypoint, argv, environment, and expected result
   paths, but it cannot prove which bytes were actually consumed as traffic
   demand, road-network topology, event configuration, method configuration,
   seed assignment, initialization state, or model checkpoint.  A path in argv
   or a hash reported by the workload is not consumption evidence.  Formal
   closure requires a launcher-controlled raw input manifest plus an execution
   mechanism that restricts and records actual file access before any workload
   code runs.

The pinned v0.2 compute-environment contract also remains fail-closed for its
own software-lock and runtime-semantic reasons.  V0.3 can replace only the two
v0.2 unavailable observations that it actually supplies: trusted parent
launch and prelaunch `PYTHONHASHSEED`.  Every other v0.2 profile reason is
carried into the v0.3 report with an `ENVIRONMENT_` prefix.

## Threat model

The evidence addresses accidental replacement and self-certification errors.
It is not a digital signature.  The external operator challenge binds 256 raw
bits, the exact workload-specification bytes, and the preregistered source
commit, but it does not authenticate the operator.  The design does not claim
resistance to deliberate artifact fabrication, a malicious workload, a
privileged administrator, or root.  Those limits appear in the contract and
the replay report.

Formal process identity is Linux-only.  The parent must read the child PID,
PPID, process start ticks, boot identifier, PID namespace, executable bytes,
command-line bytes, and initial environment bytes from `/proc` before writing
the GO record.  The child independently reads the same identity and remains at
the same PID for ENV_PRE, workload execution, and ENV_POST.  Other operating
systems may be used for pure schema and tamper tests, but the diagnostic
adapter cannot satisfy formal identity.

## Raw evidence sequence

The authoritative contract is
`configs/environments/compute_trusted_launcher_contract_v0.3.json`.
The operator prepares two canonical JSON files outside the repository:

- a workload specification with a clean full Git commit, profile, minimal
  numeric environment, Python entrypoint, argv, timeout, and result paths;
- an independently supplied challenge binding that specification's raw
  SHA-256 and source commit.

The parent launcher then performs this sequence without a shell:

1. require evidence and output directories outside the Git repository and
   create both as new directories;
2. capture raw PRE Git commit, object format, zero-byte clean status, full
   NUL-delimited tree, and top-level records;
3. copy the exact contract, specification, challenge, implementation closure,
   and tracked entrypoint bytes into the private evidence directory, checking
   each raw copy against its Git blob object identifier;
4. start the supervisor with a minimal allowlisted environment and exact argv;
5. wait for HELLO, observe the child through Linux `/proc`, save the raw proc
   bytes, and only then write GO;
6. let the supervisor collect the raw v0.2 ENV_PRE receipt, execute the Python
   entrypoint in the same PID, copy every regular result file once, collect raw
   ENV_POST, and write the seven-event monotonic SHA-256 chain;
7. wait for the exact exit status, capture stdout and stderr bytes, and record
   a raw POST Git snapshot.

The supervisor refuses shells, native entrypoints, symlinks, special output
files, missing preregistered artifacts, undeclared artifacts when the
specification forbids them, and a file whose stat identity changes while its
bytes are copied.  Each copied result is retained under `raw_results/`.

The verifier accepts neither a standalone manifest nor self-declared hashes.
It reloads an external authoritative v0.3 contract, requires byte equality
with the captured contract, replays both raw Git snapshots and every captured
Git blob, parses raw `/proc` command line and environment records, reconstructs
the seven-event chain from the canonical launch-request genesis, replays every
raw result copy against the complete manifest, and calls the v0.2 production
receipt verifier on raw ENV_PRE and ENV_POST.  Any structural mismatch is an
error rather than a downgraded warning.

## Interfaces

The launcher is invoked only after the source commit containing all v0.3 files
has been committed and independently preregistered:

```text
python scripts/remote/compute_trusted_launcher_v03.py \
  --repo <clean-repository> \
  --spec <canonical-workload-spec.json> \
  --challenge <canonical-operator-challenge.json> \
  --run-dir <new-private-evidence-directory> \
  --output-root <new-private-workload-output-directory>
```

Replay is separate:

```text
python scripts/remote/verify_compute_trusted_run_v03.py \
  --repo <repository> \
  --run-dir <private-evidence-directory>
```

The verifier exits nonzero while `formal_admission` is false.  This is the
expected state of v0.3, even when all implemented evidence is internally
consistent.  Synthetic unit tests do not step a SUMO simulation and do not
train a PINN.
