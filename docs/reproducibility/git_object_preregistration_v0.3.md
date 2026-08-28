# Git-object two-stage preregistration integrity protocol v0.3

## Status and scope

This is a fail-closed repository-integrity protocol for future urban-traffic result-sensitivity
runs. It is not yet a formal preregistration-admission mechanism. The
checked-in v0.3 registry is intentionally empty and has status
`DRAFT_NO_REGISTERED_ANALYSIS`. The plan example is marked
`DRAFT_EXAMPLE_DO_NOT_EXECUTE`, uses zero placeholders, and does not register an experiment.
Nothing already performed by this project is retrospectively described as preregistered, and
the v0.3 verifier never returns formal preregistration admission.

The protocol closes the self-reference problem in v0.2. A registry blob cannot contain the
identifier of the commit that contains that same blob. Instead, the preregistration commit
`P` is an external verifier input. The immutable registry entry in `P` binds the canonical
plan commitment, raw plan-blob SHA-256, planned and registration times, and the raw blob
SHA-256 values for all frozen method, scientific-input, computational-budget, and metric
artifacts. The later execution commit `E` is also an external input.

This protocol is an internal reproducibility record. Version, admission, lock, and audit
language remains outside the scientific manuscript and Supplementary Information.

## Authority files

- `configs/environments/result_sensitivity_preregistration_contract_v0.3.json` is the
  hash-pinned semantic contract.
- `configs/environments/result_sensitivity_preregistration_schema_v0.3.json` is the
  hash-pinned structural schema catalog. The verifier additionally applies stricter semantic
  checks, including ordering and cross-file equality.
- `configs/environments/result_sensitivity_preregistration_registry_v0.3.json` is the fixed
  registry path replayed from Git objects.
- `configs/environments/result_sensitivity_preregistration_plan_example_v0.3.json` is a draft
  shape example only.
- `scripts/remote/verify_result_preregistration_v03.py` is the read-only verifier.

The contract raw bytes are pinned in the verifier. The contract in turn pins the schema
catalog path and raw SHA-256. Contract, schema, registry, plan, and every declared frozen
artifact are read from commit trees, never from the worktree.

## Two-stage model

### Stage 1: registration commit `P`

Before the first compute-environment pre-receipt or scientific result is produced:

1. Freeze every method implementation/configuration, scientific input, computational budget,
   and metric definition as a regular Git blob.
2. Create a canonical JSON plan with status `FROZEN_FOR_PREREGISTRATION`. It contains the
   four non-empty artifact groups and their raw SHA-256 values, plus canonical whole-second
   UTC plan and not-before times.
3. Calculate the raw plan-blob SHA-256 and the canonical commitment
   `SHA256_CANONICAL_JSON_PLAN_ENVELOPE-v1`. The envelope is canonical JSON containing the
   algorithm identifier and the complete plan; the plan contains no self-hash.
4. Add an `ACTIVE` registry entry with status `REGISTERED`. It duplicates the plan identity,
   times, and complete artifact set and stores both plan hashes. The entry does not store `P`.
5. Create commit `P` with its committer timestamp equal to `registered_at_utc`, then preserve
   the full object identifier outside the mutable experiment inputs before execution.

The external full identifier removes self-reference. A 40-hex identifier is required for a
SHA-1 object repository and a 64-hex identifier for a SHA-256 object repository; abbreviated
or symbolic revisions are rejected.

### Stage 2: execution commit `E`

`E` must be a strict Git descendant of `P`. Contract, schema, registry, plan, file modes, and
every planned artifact must be byte-identical at `P` and `E` and must match the declared raw
SHA-256. A changed, missing, renamed, symlinked, or submodule artifact fails integrity replay.
Files
not frozen in one of the four plan groups are not silently treated as frozen scientific
inputs.

The execution launcher should emit canonical boundary receipts with sequence index zero. Each
receipt directly binds the analysis and entry identifiers, full `P` and `E` object identifiers,
process nonce, event kind, and event time. The first `ENV_PRE` time must not precede the
registration, plan not-before time, or `E` timestamp. The first-result time must satisfy the
same constraints and must not precede the first `ENV_PRE` time.

## Verification modes

The verifier has two deliberately non-formal outcomes:

- `REGISTERED_PLAN_OBJECT_INTEGRITY_PREFLIGHT` replays the real Git objects but receives no
  future boundary receipts. `git_object_integrity_replay_passed` may be true, while every formal
  preregistration field remains false.
- `POST_EXECUTION_OBJECT_INTEGRITY_AND_DECLARED_CHRONOLOGY_AUDIT` additionally replays both
  canonical boundary receipts and checks their declared time and commit bindings.
  `declared_chronology_consistency_passed` may be true, but
  `formal_post_execution_preregistration_admission` and
  `formal_preregistration_admission` remain false.

Supplying only one boundary receipt is invalid. A draft/empty registry, a missing unique entry,
or a receipt for another commit pair fails closed. The report always retains the reason codes
`COMPLETE_RESULT_SENSITIVITY_PLAN_SEMANTIC_REPLAY_NOT_IMPLEMENTED` and
`INDEPENDENT_TRUSTED_TIMESTAMP_NOT_IMPLEMENTED`.

Example read-only invocation after a real future registration is:

```text
python scripts/remote/verify_result_preregistration_v03.py \
  --repository <repository> \
  --preregistration-commit <full-P-object-id> \
  --execution-commit <full-E-object-id> \
  --entry-id <registered-entry-id> \
  --environment-pre-boundary <canonical-env-pre-receipt.json> \
  --first-result-boundary <canonical-first-result-receipt.json>
```

The command writes no repository or evidence file. Its only successful output is a canonical
JSON report on standard output.

## Fail-closed boundaries and non-claims

The verifier disables Git replacement objects and lazy fetching, rejects shallow repositories,
promisor/partial clones, and configured alternate object stores, requires a self-contained
commit graph, and accepts only regular
`100644` or `100755` blobs at safe repository-relative paths. It rejects non-canonical JSON,
duplicate keys, non-whole-second UTC timestamps, reordered identifiers where ordering is
specified, duplicate frozen identifiers/paths, and any plan/registry/contract self-reference.

Git committer timestamps and event timestamps are immutable once their containing evidence is
preserved, but Git alone is not an independent trusted timestamping authority. An internally
consistent repository can be constructed after the fact. Therefore v0.3 proves only object
identity, declared chronology consistency, and ancestry; it cannot prove that `P` existed before
execution. A future formal version must preserve `P` before execution in an independently
timestamped archival service or signed transparency record and implement verification against a
repository-independent trust root. A boundary receipt identifies only the declared first event;
completeness still depends on trusted launcher/run-manifest controls.

The four generic artifact groups also do not establish that the full result-sensitivity analysis
was preregistered. Formal admission additionally requires semantic replay of a complete analysis
plan covering the environment matrix, scientific cases and independent units, seed assignments,
workload specifications, candidate and strongest baseline, R0/R1/R2 repetition and comparison
rules, tolerances and classification transitions, endpoints, statistical models, uncertainty,
and multiplicity handling. v0.3 does not implement that semantic replay, so even perfectly
unchanged method/input/budget/metric blobs cannot yield formal admission.

This object-integrity audit does not replace statistical inference, external validation,
scientific replication, or the cross-machine sensitivity analysis. It also makes no claim that
the current draft registry represents a completed or registered experiment.
