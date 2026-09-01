# F-H1 batch atomicity hardening audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `3a03912`.
> **Scientific authority:** none. This record does not establish a qualifying
> real-world cohort, endpoint truth, prediction skill, causal effect, or
> confirmatory result.

## Scope

This audit records the call-local hardening of the F-H1 paired-prediction batch
sealer in `fh1_score_bridge_v02.py`. The change preserves the single-record and
legacy public paths while making one batch issuance call consume a bounded,
caller-bound entrance state.

The entrance state explicitly binds the complete v0.2 landmark input graph,
reusable score design and repeat roster, prediction-execution policy, every
issuance input, both probability-result arms, and the four endpoint dependencies.
Official validation stages are separated by full no-callback state sweeps. The
final dependency and entrance sweeps are followed directly by tuple return.

## Closed failure modes

- Caller artifacts used later in a batch are captured before raw-record parsing
  or any official artifact callback.
- An event outside the exact validated master and a duplicate event-repeat key
  are rejected before dependency or probability-result validation.
- The reusable score design and repeat roster are validated after master
  membership checks but before per-cell dependency and probability work.
- Master, design, and policy bindings use the payload produced by their first
  official validation; later property callbacks are not used to rebuild them.
- Each exact probability-result object is officially validated once per batch,
  and its validated payload is reused only within that call stack.
- Final sealed-record checks use the cached prediction-policy binding and do not
  invoke a late policy callback.
- Repeated object identities, repeated tuple members, shared record universes,
  and oversized manifest-record or revision rosters cannot bypass the bounded
  entrance traversal.

## Software resource bounds

The call-local entrance ledger uses these software limits:

- stateful object nodes: 2,000,000;
- explicitly traversed tuple edges: 4,000,000;
- descriptor visits: 6,001,024, derived from the edge ceiling, ten visits per
  allowed landmark event, seven visits per allowed prediction cell, and fixed
  roots;
- latest event-classification receipts: 25,000;
- per-version qualification receipts: 100,000;
- issue-time record-universe members: 100,000.

These are implementation resource limits. They do not define a scientific
sample size, permit partitioning a prohibited batch, or support cross-machine
equivalence.

## Verification evidence

All tests below used the project virtual environment, disabled the pytest cache,
and used independent temporary directories.

- Current v0.2 score bridge: 66/66 passed in 179.26 s.
- Legacy score bridge: 55/55 passed in 2.21 s.
- Independent entrance-ledger red-team subset: 9/9 passed in 15.97 s; no P0/P1
  finding remained in the reviewed scope.
- Production vertical strict phase ordering and one endpoint per event: 1/1
  passed in 409.65 s.
- Production vertical forecast fixture: 26/26 passed in 1.88 s.
- Ruff, Python bytecode compilation, and staged diff-format checks passed.
- The committed repository checksum manifest verified 494 tracked files against
  commit `3a03912`.

The strict vertical test had previously taken 540.76 s on the same local host.
The observed reduction to 409.65 s is approximately 24.2% and is reported only
as a same-host software performance observation. It is not a hardware
equivalence result or a scientific effect estimate.

## Residual boundaries

The ledger is call-local and does not provide process isolation, persistent
transaction storage, or protection from replacement of the executing module or
its class descriptors inside the same Python process. It fails closed when a
configured software bound is exceeded and does not authorize sharding to evade
that bound.

Most importantly, the vertical fixture still contains only two synthetic event
clusters. It is a software integration witness, not evidence for urban
traffic-signal control resilience, real extreme-event generalization, PINN
benefit, or journal-level scientific claims.
