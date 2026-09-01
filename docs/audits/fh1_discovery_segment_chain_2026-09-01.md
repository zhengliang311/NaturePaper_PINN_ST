# F-H1 discovery-poll segment-chain audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `a886752`.
> **Scientific authority:** none. This record does not establish complete polling,
> a real incident cohort, source truth, endpoint truth, prediction skill, a causal
> effect, or a journal-level scientific result.

## Scope and compatibility

The implementation adds a bounded, offline v0.2 manifest chain that connects
immutable v0.1 discovery-poll receipt-ledger segments. It deliberately leaves the
v0.1 receipt schema and validation semantics unchanged. Every segment remains a
valid v0.1 JSONL ledger whose local `poll_sequence` is `0..n-1` and whose first
receipt uses the v0.1 zero genesis marker.

The v0.2 manifest assigns each retained polling attempt a separate global position.
It binds the global stream identity, segment index, local line-position extent,
global-position extent, exact segment bytes and digest, receipt count, first and
tail receipt digests, fixed source/city/registration/query/cadence identity, status
counts, endpoint clocks and requested-window/transport-manifest digests, and the
previous segment manifest, receipt tail, last global position, and terminal clocks.
The manifest chain—not the v0.1 receipt chain—provides the cross-segment link.

Global position counts recorded polling attempts. It is not a scheduled polling
slot, source row, incident, eligible road-supply loss, mother-event cluster, endpoint,
or scientific sample size.

## Verification evidence

- Root combined regression: 119/119 passed in 8.74 s.
- Implementer combined regression: 119/119 passed in 8.09 s.
- Independent scientific-semantics review reported no open P0/P1 finding in the
  declared offline, bounded integrity scope.
- Ruff and Python bytecode compilation passed.
- The repository checksum manifest verified 502 tracked files against commit
  `a886752`.

These are software-verification observations. Test counts, repetitions, machines,
and timings are not scientific replicates and cannot be pooled as traffic-system
evidence.

## Closed integrity failures

Given the complete ordered segment corpus and an independently retained exact tail
manifest, the validator rejects:

- missing, duplicated, or reordered segments and non-contiguous segment indexes;
- segment-byte replacement, local receipt-chain corruption, and receipt reuse across
  segments;
- fixed stream/source/city/registration/query/cadence identity drift;
- predecessor manifest, receipt-tail, global-position, or terminal-clock drift;
- cross-segment regression of attempt-start or ledger-observation time, while still
  allowing legitimate overlap in which completion and retrieval order differ; and
- an alternative branch or suffix rollback that differs from the independently
  retained expected tail.

Every segment is replayed through the frozen v0.1 ledger loader. The v0.2 module does
not silently broaden the receipt sequence limit or reinterpret v0.1 receipt bytes.

## Residual boundaries

An unanchored, internally coherent prefix cannot reveal that a later suffix once
existed. Coherent rollback of both the corpus and its only tail anchor is likewise
undetectable. Independent checkpoint retention or an external transparency witness
is therefore required for a production claim.

The module validates supplied immutable segment bytes; it does not publish or rotate
files, exclude concurrent writers, recover an interrupted rotation, synchronize a
directory entry, or guarantee power-loss durability. It also does not provide an
incremental collector. The limits of 10,000 segments, 1,000,000 receipts, and 1 GiB
of JSONL are software safety ceilings, not recommended production dimensions or
scientific sample-size targets.

Most importantly, continuity among recorded attempts cannot reveal a planned polling
attempt that was never started. A separately frozen cadence-slot plan and coverage
reconciliation are still required. Requested-window and transport-manifest digests
do not prove window continuity, pagination exhaustion, schema interpretation, source
coverage, first availability, or lawful retention. `SUCCESS_ZERO` means only that a
declared conforming query returned zero rows; it does not establish zero traffic
incidents or zero eligible road-supply losses.

Until source-specific transport replay, cadence-slot coverage, safe publication,
independent external checkpoints, licence controls, and real prospective acquisition
are complete, this code remains non-authorizing reproducibility infrastructure. Its
manifest, hash, checkpoint, and software-verification terminology belongs only in
the internal archive and must not replace domain-level methods in a manuscript or
supplementary information.
