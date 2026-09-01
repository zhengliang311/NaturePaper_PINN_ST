# F-H1 discovery-poll ledger v0.2 structural pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `ef116a2` (`Add homogeneous F-H1 ledger v0.2`).
> **Scientific authority:** none. This record does not establish source truth,
> complete event enumeration, cadence coverage, a prospective cohort, endpoint
> truth, predictive skill, a causal effect, or a journal-level scientific result.

## Scope

The candidate implementation adds a bounded, offline, homogeneous
`FH1-DISCOVERY-POLL-RECEIPT-v0.2` JSONL ledger and one canonical ledger manifest.
It applies to one segment only. Every non-empty segment starts at local
`poll_sequence = 0`, uses the v0.2 zero genesis marker, increments local sequence by
one, and binds every later receipt to the exact preceding receipt digest. The replay
also requires fixed ledger, source, city, source-registration, query, and polling-
interval identity throughout the segment.

Attempt start and ledger-observation clocks may not regress across records. Response
completion and retrieval clocks are intentionally not required to be monotone across
records because polling attempts may overlap. This distinction prevents a valid
overlap from being rejected while retaining the two clocks needed to order attempt
starts and append observations.

The manifest binds the exact JSONL byte count and digest, v0.2 receipt schema, receipt
count, local sequence extent, genesis and tail receipts, fixed identity, endpoint
clocks, endpoint requested-window and transport-manifest digests, and declarative
counts for all eight acquisition states. An empty manifest still binds the v0.2
receipt schema and the exact empty JSONL digest; it cannot be interpreted as a
version-neutral ledger.

Status counts summarize structurally valid receipt declarations. They are not counts
of traffic incidents, eligible road-supply losses, mother-event clusters, urban
traffic-network cascades, endpoints, or scientific samples.

## Exact-anchor boundary

The unanchored loader checks canonical receipt bytes, local sequence, receipt links,
fixed identity, duplicate receipt digests, byte and count ceilings, and the two
non-regressing clocks. The anchored validator rebuilds the entire manifest and
requires byte-for-byte equality with an independently retained factory-issued
manifest. Relative to that exact external anchor, it rejects tail deletion, record
replacement, reordering, and an alternative branch.

An unanchored, internally coherent shorter history or alternative branch remains
structurally valid. If the ledger and its only manifest are rolled back or replaced
together, this module cannot reveal the prior history. The manifest is therefore an
integrity anchor only when its exact bytes are retained independently; it is not an
external transparency service or evidence that every planned poll occurred.

## Version separation

The ledger is homogeneous v0.2. Frozen v0.1 receipts and a segment containing both
v0.2 and v0.1 records are rejected rather than reinterpreted. The module neither
migrates a v0.1 segment nor connects a v0.2 segment to the existing v0.1 cross-segment
chain. It does not authorize mixed-version operation or a downgrade path.

## Verification evidence

- The initial directed v0.2 ledger suite passed 21/21 cases.
- Root combined regression, before any subsequent root-added supplemental cases,
  passed 275/275 cases across the v0.2 ledger and the previously retained F-H1
  receipt, transport, segment-chain, append, and governance suites.
- Independent read-only red-team review reported P0 = 0 and P1 = 0 within the
  declared homogeneous, single-segment structural scope.
- Root then converted the red team's non-blocking exact-integer suggestion into 11
  additional adversarial cases covering the remaining top-level integer bindings
  and each of the eight status-count fields. The final directed suite passed 32/32,
  and the final combined regression passed 286/286.
- Ruff and Python bytecode compilation passed.
- After implementation commit `ef116a2`, repository checksum verification passed for
  all 512 files under `tracked_policy=head`.

The directed cases cover an empty manifest that explicitly binds receipt v0.2; exact
round trip and endpoint bindings; all eight declarative status counts; drift in each
fixed identity field; sequence, genesis, predecessor-link, reorder, and duplicate
failures; valid overlapping attempts; independent start- and observation-clock
regressions; v0.1 and mixed-version rejection; anchored deletion, replacement, and
branch rejection; unanchored branch limitations; canonical, self-hashing,
factory-issued immutable manifests; receipt-schema, exact-integer, and status-count
drift; exact-anchor disagreement even when altered counts retain the same sum;
noncanonical and unbounded JSONL; byte and record ceilings; and the absence of global
slot or scientific-sample fields.

These are software-verification observations, not traffic-system experiments or
independent scientific replicates. Test counts, executions, timings, and machines
cannot be pooled as evidence about urban traffic-network resilience.

## Deliberately absent capabilities

This structural pilot does not implement or validate:

1. incremental append, concurrent-writer exclusion, atomic replacement, directory
   synchronization, crash recovery, or release publication;
2. segment rotation, a v0.2 cross-segment chain, v0.1-to-v0.2 migration, global
   position, rollback resistance without an independent anchor, or external
   checkpoint retention;
3. a frozen polling-cadence plan, planned-slot reconciliation, missed-attempt
   evidence, requested-window continuity, or source-coverage measurement;
4. source-specific query, pagination, cursor, schema, row-identity, duplicate,
   active-event disappearance, or closure semantics;
5. lawful real-source access, durable raw-artifact retention, reviewer access, or
   any real urban road-traffic response capture; or
6. event eligibility, mother-event clustering, issue-time state construction,
   endpoint adjudication, model evaluation, or scientific inference.

No v0.2 receipt or ledger in this pilot is evidence of a real event or of a zero-event
interval. Before operational collection, the v0.2 ledger requires a safe append and
publication path, a successor cross-segment format and migration rule, cadence-slot
reconciliation, source-specific replay, independent checkpointing, target-filesystem
durability tests, and lawful access and retention controls. Internal schema, manifest,
chain, version, and verification language remains confined to the reproducibility
archive and does not enter manuscript or Supplementary Information prose.
