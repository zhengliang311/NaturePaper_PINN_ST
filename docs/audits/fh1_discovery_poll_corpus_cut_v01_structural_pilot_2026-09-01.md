# F-H1 discovery-poll corpus cut v0.1 structural pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `6106d57` (`Add bounded F-H1 corpus cut
> v0.1`).
> **Final structural review:** P0 = 0; P1 = 0 within the declared local-codec
> scope.
> **Scientific authority:** none. This record does not establish that a source
> request was transmitted, that every retained response came from the declared
> source, that no receipt or segment suffix is hidden, that road events were
> enumerated completely, or that any traffic-system hypothesis was tested.

## Scope and compatibility boundary

The candidate implementation adds a bounded offline codec for
`FH1-DISCOVERY-POLL-CORPUS-CUT-MANIFEST-v0.1` and
`FH1-CORPUS-CUT-SEGMENT-INDEX-v0.1`. It accepts either a genuinely empty corpus or
one exact, ordered, non-empty chain of
`FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.3` manifests whose segment bytes contain
only `FH1-DISCOVERY-POLL-RECEIPT-v0.2` records. It pins
`FH1-TRANSPORT-PAGE-MANIFEST-v0.1` as the transport schema value, but it does not
load or validate any transport-manifest bytes.

This audit covers only the local mapping from supplied v0.2/v0.3 corpus bytes to
one deterministic segment index and corpus-cut manifest. It does not cover a
cadence-plan codec, plan-to-cut bridge, requested-window or transport replay,
external anchoring, planned-slot reconciliation, collector operation, or real
urban road-traffic data.

## Mechanical bindings

For a non-empty corpus, the builder first bounds declared segment and receipt
counts, checks the homogeneous receipt/segment schema pair and the six
ledger/source identity fields, and then replays the complete v0.3 segment chain.
It derives one canonical index record per segment in contiguous order. Each record
binds the complete canonical segment-manifest file digest, exact segment JSONL byte
count and digest, contiguous global receipt endpoints, and replayed receipt count.
An internal segment-manifest body self-hash cannot substitute for the digest of the
complete manifest file.

The corpus-cut manifest binds the exact index bytes and digest, segment and receipt
counts, first and tail complete-manifest digests, global receipt extent, declared
cut time, fixed stream/source identity, declared plan identity, and the frozen
receipt, segment, transport, and index schema values. A non-empty cut is rejected
when it precedes the validated tail receipt's `ledger_observed_at`. Rebuilding from
the supplied corpus must reproduce both the exact index bytes and the exact expected
manifest bytes.

The empty-corpus representation has zero segment and receipt counts, exact empty
index bytes, the SHA-256 digest of that empty byte string, and null segment and
global-position endpoints. It still carries explicit plan, ledger, source, city,
registration, query, cadence, and schema declarations; those declarations are not
inferred from absent receipts.

Canonical JSON-plus-LF, exact key sets and types, strict UTC timestamps, body
self-hashes, immutable factory-issued artifacts, and explicit byte and cardinality
caps are enforced. The pilot caps one cut at 10,000 segments and 200,000 receipts,
with separate 4 KiB index-record, 64 MiB index-JSONL, and 256 KiB manifest limits.

## Verification evidence

- Independent structural review reported P0 = 0 and P1 = 0 within the bounded
  local-codec scope.
- The final directed corpus-cut suite passed 43/43 cases.
- The final cross-layer F-H1 regression passed 380/380 cases.
- Ruff, Python bytecode compilation, and repository diff checking passed.
- After implementation commit `6106d57`, repository checksum verification passed
  for all 520 files under `tracked_policy=head`.

The directed cases cover 2/2/1-receipt segments; exact complete-manifest digest
domains; deterministic non-empty and empty cuts; deletion, reordering, duplication,
replacement, and same-length index tampering; identity drift; a cut before the tail
observation; unsupported schema versions; Boolean and integer-boundary attacks;
segment, receipt, record, index, and manifest caps; duplicate keys, non-finite JSON,
blank records, BOM, CR, invalid UTF-8, non-canonical bytes, recursion, unknown keys,
bad self-hashes, exact-type violations, artifact forgery and mutation, normalized
cross-layer failures, and bundle aggregate and endpoint disagreement.

These are software-verification observations. They are not independent traffic
experiments, road-event observations, scientific samples, or evidence that different
computing machines yield scientifically interchangeable results.

## Evidence that remains absent

The implementation deliberately does **not** establish any of the following:

1. **Canonical plan bridge.** `plan_id` and
   `plan_manifest_file_sha256` are caller declarations. The module does not receive
   canonical cadence-plan bytes, validate their schema or self-hash, or prove that
   the plan identity, six stream/source fields, and compatibility tuple agree with
   one prospectively frozen plan. For an empty corpus, all six stream/source fields
   are declarations as well.
2. **Transport or request evidence.** The transport schema marker is pinned, but no
   requested-window, transport/page-manifest, exchange, raw-response, or parser-input
   artifact is replayed. A receipt or cut therefore does not prove that a request
   was transmitted, received, completed, or answered by the declared source.
3. **External anchor or suffix exclusion.** `corpus_cut_at` is a local declaration.
   There is no independently retained anchor-validation report, timestamping or
   retention service, or cryptographic proof that the cut existed at that time. A
   coherent prefix, an omitted later segment, rollback of both corpus and local cut,
   or another hidden suffix cannot be excluded.
4. **Cadence reconciliation.** There is no canonical plan/slot constructor, anchor
   validator, artifact index, receipt-to-slot assignment, slot outcome, or
   reconciliation manifest. The codec cannot identify a planned attempt that has no
   receipt or classify cadence conformance.
5. **Source integrity and complete ascertainment.** The codec does not authenticate
   the source, prove raw bytes are a complete source response, exhaust pagination,
   detect an omitted source revision, establish source-window compliance, or prove
   complete enumeration of traffic incidents or localized road-supply losses.
6. **Collection and science.** It does not implement crash-safe publication,
   concurrent-writer exclusion, off-host retention, lawful credentialed acquisition,
   long-duration operation, event eligibility, mother-event clustering, endpoint
   adjudication, predictive evaluation, or causal inference.

The implementation therefore closes the bounded segment-corpus-to-local-cut codec
only. The prospective path remains not evidence-ready until exact canonical plan
bytes and identity/schema bridges, requested-window and transport replay, external
anchor validation, complete slot reconciliation, safe collection, source-specific
validation, and real prospective acquisition are independently implemented and
audited. Version, manifest, chain, internal verification, and project-control
language remains confined to this reproducibility archive and must not enter the
manuscript or Supplementary Information.
