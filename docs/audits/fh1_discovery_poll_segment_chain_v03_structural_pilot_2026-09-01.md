# F-H1 discovery-poll segment chain v0.3 structural pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `9675a61` (`Add pure-v0.2 F-H1 segment
> chain v0.3`).
> **Scientific authority:** none. This record does not establish a transmitted
> source request, complete event enumeration, cadence coverage, a real traffic-event
> corpus, endpoint truth, predictive skill, a causal effect, or a journal-level
> scientific result.

## Scope and version boundary

The candidate implementation adds a bounded, offline
`FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.3` chain for non-empty segments containing
only canonical `FH1-DISCOVERY-POLL-RECEIPT-v0.2` records. Every supplied segment is
replayed as one exact homogeneous v0.2 ledger. Local receipt sequence and receipt
predecessor links restart at zero and the v0.2 genesis marker in every segment; the
v0.3 manifests provide the separate cross-segment chain and contiguous global
receipt positions.

This audit covers only a pure-receipt-v0.2, non-empty, cross-segment structural
chain. It does not cover a v0.1/v0.2 migration, mixed receipt versions, an empty
receipt corpus, incremental append, file rotation, publication, recovery, a corpus
cut, cadence-slot reconciliation, source-specific replay, real source acquisition,
or scientific evidence.

## Structural bindings and replay boundary

Each canonical manifest binds the exact segment JSONL bytes and digest, the v0.2
receipt schema, segment and global extents, receipt count, first and tail receipt
digests, fixed ledger/source/city/registration/query/cadence identity, all eight
receipt-status counts, endpoint clocks and requested-window and transport-manifest
digests, and the complete preceding segment manifest file, receipt tail, global
position, and terminal clocks. Predecessor links use the SHA-256 digest of the
complete preceding canonical manifest file; the current manifest body self-hash is a
different digest domain.

The corpus replay requires contiguous segment indexes and global positions, exact
predecessor bindings, fixed identity, no receipt replay across segments, and
non-regressing attempt-start and ledger-observation clocks. Completion and retrieval
clocks may regress between segments because polling attempts may overlap. The
anchored validator reproduces the exact expected tail manifest and therefore detects
a missing or reordered segment, segment-byte replacement, a different branch, or
suffix rollback relative to that independently retained tail.

An unanchored coherent prefix or alternative branch remains structurally valid. A
coherent rollback of both the segment corpus and its only retained tail anchor is
also undetectable. The chain records retained polling attempts; global receipt
position is not a planned cadence slot, source event, eligible road-supply loss,
mother-event cluster, traffic cascade, endpoint, or scientific sample count.

## Verification evidence

- The initial directed v0.3 segment-chain suite passed 49/49 cases.
- The initial combined regression passed 169/169 cases.
- Independent read-only red-team review reported P0 = 0 and P1 = 0 within the
  declared pure-v0.2, non-empty, cross-segment structural scope.
- Root added two supplemental adversarial cases. The final directed suite passed
  51/51, and the broader final combined regression passed 337/337.
- Ruff and Python bytecode compilation passed.
- After implementation commit `9675a61`, repository checksum verification passed
  for all 517 files under `tracked_policy=head`.

The directed cases cover multi-segment local genesis and contiguous global extent;
the full-file predecessor digest domain; the representable prior-2xx-then-terminal-
failure history; all eight receipt states; rejection of empty segments and an empty
corpus; fixed identity; the two required non-regressing clocks while permitting
overlapping completion and retrieval; exact segment-byte binding; missing,
reordered, replaced, branched, and rolled-back corpora relative to an expected tail;
v0.1, mixed, and foreign-version rejection; manifest exactness, canonicalization,
self-hash, integer, status-count, container-type, and boundedness checks; duplicate
receipt replay; and global-position exhaustion.

These are software-verification observations, not traffic-system experiments or
independent scientific replicates. Test counts, repeated executions, and computing
machines cannot be pooled as evidence about urban traffic-network resilience.

## Deliberately absent capabilities

This structural pilot does not implement or validate:

1. incremental append, concurrent-writer exclusion, atomic publication, segment
   rotation, crash recovery, directory synchronization, or target-filesystem
   durability;
2. v0.1-to-v0.2 migration, mixed-version operation, an empty-corpus representation,
   a receipt-corpus-cut manifest, segment-manifest index, or independent external
   anchor service;
3. a frozen cadence plan, planned-slot assignment, missing-attempt evidence,
   requested-window continuity, polling-coverage measurement, or a complete cadence
   reconciliation tuple;
4. source-specific request, pagination, cursor, active-event disappearance, schema,
   row-identity, duplicate, or closure semantics;
5. lawful credentialed source access, real urban road-traffic response capture,
   durable raw-artifact retention, reviewer access, or complete event enumeration;
   or
6. event eligibility, mother-event clustering, issue-time snapshot construction,
   endpoint adjudication, model evaluation, or scientific inference.

The v0.3 chain closes only the pure-v0.2 non-empty cross-segment structural link. A
qualifying prospective acquisition path remains blocked on the corpus-cut/index and
external-anchor artifacts, safe collection and publication, source-specific replay,
lawful durable retention, and real prospective validation. Manifest, chain, version,
anchor, and software-verification language remains confined to the internal
reproducibility archive and must not enter manuscript or Supplementary Information
prose.
