# T2 v0.5 paired authority red-team decision (2026-08-27)

## Decision

The first paired pre-step authority implementation is rejected from the
traffic-run gate. Its 26 pure-software tests passed, but executable
counterexamples show that it can attest opaque fixtures and caller-rewritten
authority rather than two independently verified road-traffic simulation
arms. The decision is `HOLD_NOT_RUN`.

This review concerns road-transport simulation evidence only. No local or
server SUMO traffic step was executed.

## P0 findings

1. One shared naked initial-state record was reused by both arms. It did not
   bind two independent run/arm-scoped captures, traces, or durable receipts.
2. The positive fixture contained no real TLS topology and no 1,500-vehicle
   route population. Arbitrary runtime bytes, placeholder mapping rows, and
   30 empty prelaunch payloads were nevertheless accepted as verified input.
3. The adapter-only difference was self-asserted. A plan containing a
   nonexistent lane and an unauthorized `vehicle.setRoute` operation passed
   after its self-hash was recomputed.
4. EVENT and NO_EVENT could use the same run identity and the same shared
   Python object. Labels therefore did not prove independent SUMO processes.
5. Durability checks omitted the NO_EVENT shared receipt. A NO_EVENT sequence
   of 1000 followed by a pair sequence of 200 passed, and artifact paths or
   sequence numbers could be reused without entering the attestation digest.
6. The contract trust root was supplied by the caller. A rewritten contract
   with draft gates changed to fabricated PASS states was accepted when its
   newly computed hash was passed back as the expected hash.
7. TLS setup/readback, `T2-TLS-SV01`, server identity, and all SV/DB-SV gate
   results were copied declarations rather than execution evidence.

## Additional strictness findings

Python numeric equality admitted Booleans as integers and binary floats in
fields declared as exact integer milliseconds. Schedule rows were not bound
to adapter operations, paths were not frozen globally, durability receipts
were caller-constructible declarations, and the tests largely used the same
implementation to generate and verify their oracle data. Control characters
in paths, truncated pair identifiers, silent duplicate-golden overwrite, and
duplicated common-input digest labels also need correction.

## Required correction

The authority must consume strict verified component types rather than opaque
bytes: the frozen demand bundle, semantic mapping, exact prelaunch trace,
compiled network and route population, exact EVENT/NO_EVENT adapter plans,
complete TLS setup/readback evidence, and two independent rich initial-state
captures. It must reject any contract other than the externally pinned
`DRAFT_NOT_RUN`/`HOLD`/`NOT_RUN` state while gates remain unexecuted.

Each arm needs a distinct run, process, capture, and artifact namespace. The
two verified rich captures may be compared only through their extracted naked
four-key canonical initial-state records. Durable close, readback, global
path uniqueness, and monotone causal ordering must be verified with exact
types and canonical bytes.

`FIRST_STEP_AUTHORIZATION_STATUS` correctly remains
`NOT_IMPLEMENTED_FAIL_CLOSED`; no authorization API currently exists. A
future first-step capability must remain impossible until all required
server-only micro-gates and paired evidence checks have passed.
## Independent raw-boundary re-review (2026-08-28)

### Decision

The corrected module passes the declared non-authorizing software boundary:
`NON_AUTHORIZING_RAW_CONSISTENCY_P0_PASS / EXECUTION_HOLD_NOT_RUN`.
This is not paired-run authority readiness, server attestation, global durable
uniqueness, a first-step capability, or empirical road-traffic evidence.

No local or server SUMO traffic step was executed in this review.

### Corrections independently exercised

1. The public pair verifier accepts exact raw bytes only. It re-verifies the
   pinned demand contract and bundle, route XML, structural contract,
   complete TLS plan, latent schedule, semantic mapping and compiled network,
   prelaunch trace and runtime options, both rich initial-state bundles, and
   the frozen server-runtime lock at the call boundary.
2. EVENT and NO_EVENT must carry byte-identical physical common inputs,
   including the demand preimage and artifact, route XML, SUMO config,
   environment, contracts, TLS plan, schedule, mapping, and prelaunch bundle.
   The SUMO config and environment raw-byte hashes are bound back to both
   launch manifests.
3. The physical initial-state and TLS-state preimage bytes must match, while
   run, launch, process, session, connection, receipt-chain, and adapter bytes
   remain arm-distinct. Only the statically re-derived adapter semantics may
   differ between arms.
4. Adapter plans are now passed through the adapter module's complete live
   semantic loader and exact-byte rebuild. Forbidden route mutation,
   simulation advancement, or caller-rehashed substitute plans fail closed.
5. The returned result is verifier-issued, immutable, non-copyable,
   non-deep-copyable, non-pickleable, and not a dataclass replacement target.
   It expressly reports `HOLD`, `research_execution_authorized=False`, and
   `is_authorization_capability=False`.
6. Runtime attestation, server gates, global uniqueness, and first-step status
   are each frozen at `NOT_IMPLEMENTED_FAIL_CLOSED`; rewriting any to `PASS`
   is rejected.

### Global-ledger boundary

The embedded hash-chained JSONL is only a caller-supplied consistency snapshot.
It detects duplicate identities and truncated or internally discontinuous
snapshots, but it does not open the declared path, acquire an OS single-writer
lock, append and fsync, reopen, or reserve an identity across processes.
Accordingly the implementation now exposes the exact statuses
`PAIR_GLOBAL_UNIQUENESS_STATUS=NOT_IMPLEMENTED_FAIL_CLOSED` and
`PAIR_LEDGER_EVIDENCE_STATUS=
CALLER_SUPPLIED_CONSISTENCY_SNAPSHOT_NOT_DURABILITY_PROOF`.
Repeated verification of the same snapshot is deliberately accepted but can
never claim a global reservation or authorize execution.

### Verification history

The first independent run produced 27 passes and 23 failures because a broken
fixture helper prevented all new raw-boundary cases from entering the
verifier. After repairing that fixture, a second latent mismatch exposed a
manual adapter re-derivation drift. Replacing it with the complete semantic
loader closed the mismatch. The final targeted run executed the actual paths:

```text
59 passed in 160.28s
```

### Residual P1 / execution obligations

1. A real OS-backed global pair/run/arm ledger with single-writer locking,
   append, fsync, reopen/readback, crash-tail handling, and fresh-process
   continuation is not implemented in this module.
2. Server runtime attestation, `T2-TLS-SV01`, and all required SV/DB-SV gates
   remain unexecuted and fail closed.
3. `FIRST_STEP_AUTHORIZATION_STATUS` remains
   `NOT_IMPLEMENTED_FAIL_CLOSED`; no first-step API exists.
4. The evidence exercised here is development-only fixture evidence, not
   server-produced paired-run evidence and not empirical support for a paper.

There are no remaining P0 defects for the narrowly declared, non-authorizing
raw-byte consistency boundary. The unresolved items above prevent any
production, first-step, or submission-evidence claim.
