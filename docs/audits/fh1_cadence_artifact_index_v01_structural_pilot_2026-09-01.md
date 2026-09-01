# F-H1 bounded cadence artifact index v0.1 structural pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `d31b505`.
> **Final structural review:** P0 = 0; P1 = 0 within the declared bounded,
> metadata-only, in-memory artifact-index scope.
> **Scientific authority:** none. This record does not establish that a
> road-traffic request was transmitted, that a retained response came from the
> declared source, that road events were enumerated completely, that the plan or
> corpus cut was independently retained, or that any traffic-system hypothesis was
> tested.

## Scope and compatibility boundary

Commit `d31b505` adds a bounded in-memory codec for
`FH1-CADENCE-ARTIFACT-INDEX-v0.1`. It deterministically maps every materialized
cadence slot to its expected requested-window file and every v0.2 receipt in one
exact v0.3 segment corpus to its actual requested-window and v0.1 transport-manifest
files. The implementation composes the previously audited plan-to-corpus-cut bridge,
strict requested-window loader, and metadata-only receipt-to-transport bridge; it
does not reinterpret those lower-layer artifacts or elevate their scientific
authority.

This audit covers canonical local construction, loading, and byte-identical replay
within an explicit serialized-residency budget. It does not cover a production
streaming writer, raw-response or parser-input preimages, external anchoring,
source-specific semantics, slot outcomes, a reconciliation manifest, collector
operation, or real urban road-traffic observations. The cadence-slot contract audit
remains bound to its own earlier snapshot; this implementation audit records a later
bounded realization without retroactively rebinding that record.

## Canonical nine-field mapping

Every LF-terminated JSONL record contains exactly nine fields:

```text
schema_version
artifact_role
plan_id
slot_id
slot_index
attempt_sequence_within_slot
receipt_body_sha256
artifact_file_sha256
artifact_byte_count
```

The only roles are `EXPECTED_REQUESTED_WINDOW`, `ACTUAL_REQUESTED_WINDOW`, and
`TRANSPORT_MANIFEST`. Every planned slot has exactly one expected-window record,
whose attempt rank and receipt body digest are null. Every retained receipt has one
actual-window record and one transport-manifest record carrying the same mechanically
derived within-slot rank and receipt body digest. The exact aggregate count is
`slot_count + 2 * receipt_count`.

Records are uniquely sorted by slot index, the fixed role order, attempt rank, and
receipt body digest. Slot indexes are contiguous from zero; attempt ranks are
contiguous from zero within each slot; every receipt body digest has one location;
and each receipt location has the exact actual-window/transport pair. The loader
also enforces slot-identity uniqueness in both directions: one slot index cannot
carry two slot IDs, and one slot ID cannot identify two slot indexes. This latter
bidirectional check was added during the root review before the bound commit.
Missing, orphan, duplicate, role-incomplete, cross-plan, cross-slot, or internally
incoherent mappings fail closed.

## Complete structural replay and deterministic ordering

Construction first replays the complete factory-issued cadence plan and corpus-cut
bridge. It then receives the exact ordered segment corpus, validates that corpus
against the cut manifest and segment index, and derives global receipt positions
from that replay. Receipt order is never accepted from the enumeration order of a
caller-supplied mapping. Within-slot attempt ranks are the ascending replayed global
receipt positions, so different insertion orders for the same receipt-artifact map
reproduce identical canonical index bytes.

Every expected requested-window file is replayed against its complete plan, slot,
traffic-source, query, boundary, and interval identity. Each actual requested window
is loaded from complete canonical bytes, must bind the receipt's complete-window
digest, and must name the exact plan, slot index, slot ID, source, city, query, and
half-open boundary semantics. Each transport manifest is replayed through the
metadata-only receipt/transport bridge and must reproduce the receipt's complete
transport-manifest digest and all shared metadata. For every transport separately,
the implementation requires `retry_policy_sha256` to equal the cadence plan's
frozen retry-policy digest; equality is not inferred from a representative receipt
or a common schema version.

The receipt field `receipt_sha256` is a body self-hash and is recorded in the index
as `receipt_body_sha256`. In contrast, expected-window, actual-window, and transport
references are SHA-256 digests of the complete canonical artifact files, including
their LF framing and any verified internal self-hash field. The codec recomputes
these full-file digests and exact byte counts from supplied bytes and never
substitutes a receipt body digest, manifest body self-hash, or semantic-policy digest
for a complete-file digest.

An actual requested window whose start or end regresses relative to the preceding
actual window is retained unchanged. The artifact index proves only the exact local
association of those supplied bytes; it neither rejects the observation as malformed
nor mislabels it as an ordinary forward overlap. Classification remains blocked on
the versioned temporal-regression states required by the later outcome and
reconciliation layers.

## Bounded resource semantics

The in-memory budget is a deterministic **serialized-residency** accounting domain:
it counts canonical expected-window, actual-window, and transport-manifest preimages
held by this codec together with generated index bytes. During validation it also
accounts for both the supplied and regenerated index byte strings. It is not a
platform-independent process-RSS limit. Python object overhead, the already
caller-resident plan/cut/segment corpus, and lower-layer replay objects lie outside
this reproducible byte measure.

Contract-size inputs that exceed the selected in-memory budget raise
`FH1CadenceArtifactIndexStreamingRequired`. This is a resource-mode condition with
**validity unknown**, not a structural-validity result: the reported value is the
observed serialized-residency lower bound at the point replay stops, and a future
streaming replay may still reject malformed or mismatched evidence. Contract byte
and record-cap violations remain distinct structural failures.

The production streaming writer is not implemented. There is no present claim of
bounded-memory external sorting, crash-safe temporary-file publication, concurrent-
writer exclusion, byte identity between streaming and in-memory modes, filesystem
durability, or off-host retention.

## Verification evidence

- The final root-directed artifact-index suite passed 39/39 cases.
- The final cross-layer F-H1 regression passed 407/407 cases.
- The final adversarial review reported P0 = 0 and P1 = 0 within the declared
  bounded metadata-only codec scope.
- The bound `d31b505` repository snapshot has 527 tracked checksum entries.

The directed cases exercise exact construction and replay; all three roles and the
nine-field key set; empty and non-empty receipt corpora; canonical framing and exact
types; role-specific byte caps; full-file versus body-hash domains; missing, orphan,
duplicate, and rank-tampered mappings; deterministic behavior under map permutation;
slot-ID/index drift in both directions; complete plan/cut/segment replay; actual-
window identity and digest drift; receipt/transport pairing; per-transport retry-
policy drift; preserved actual endpoint regression; sealed-storage tampering;
contract-cap failures; and the separate streaming-required resource state.

These are software-verification observations, not independent traffic experiments,
road-event observations, scientific samples, or evidence that results produced on
different computing machines are scientifically interchangeable.

## Evidence that remains absent

1. **External retention and prospective timing.** No independently retained plan or
   corpus-cut anchor, trusted timestamp, opaque token, or policy-specific anchor
   validator is supplied or assessed.
2. **Raw-response and parser-input replay.** The metadata-only codec does not receive
   either preimage and therefore does not establish response-body integrity,
   transformation correctness, parser truth, or pagination exhaustion.
3. **Source-specific semantics and authenticity.** Generic canonical-byte and digest
   replay does not establish that a request reached the traffic-data source, that a
   response came from that source, that the source honoured the requested window, or
   that registered traffic-event schemas and update semantics were satisfied.
4. **Production streaming publication.** Inputs beyond the local in-memory budget
   have no implemented streaming validator/writer or crash-safe publication path.
5. **Outcome and reconciliation layers.** No slot outcome, temporal-regression
   classification, anchor status, cadence-conformance assessment, reconciliation ID,
   or reconciliation manifest is constructed.
6. **Scientific qualification.** No lawful prospective collection, eligibility
   adjudication, traffic-event completeness assessment, PINN experiment, predictive
   evaluation, or causal analysis is performed.

The implementation therefore closes only the bounded metadata-only in-memory
artifact-index layer. All version, manifest, codec, verification, resource-mode, and
project-control language remains confined to this internal reproducibility archive
and must not enter the manuscript or Supplementary Information.
