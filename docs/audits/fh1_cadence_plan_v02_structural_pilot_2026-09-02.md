# F-H1 cadence plan v0.2 structural pilot audit — 2026-09-02

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `1d1a2c8`.
> **Integrated evidence head:** `cff764f`; the later commit adds only the bounded
> artifact-index bridge described in its separate audit.
> **Structural review:** no open P0 or P1 finding within the declared homogeneous,
> bounded, offline plan-wrapper and plan-to-cut scope.
> **Scientific authority:** none. This record does not establish that an urban
> road-traffic observation plan existed prospectively, that a request was sent or
> executed by the declared source, that traffic events were completely enumerated,
> or that any traffic-signal-control, resilience, simulation, PINN, predictive, or
> causal hypothesis was tested.

## Scope and frozen version delta

Commit `1d1a2c8` adds the factory-issued
`FH1-CADENCE-PLAN-MANIFEST-v0.2` wrapper. Relative to the frozen v0.1 plan, exactly
three manifest values change:

```text
schema_version = FH1-CADENCE-PLAN-MANIFEST-v0.2
slot_outcome_schema_version = FH1-CADENCE-SLOT-OUTCOME-v0.2
reconciliation_manifest_schema_version = FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2
```

The planned-slot, requested-window, cadence artifact-index, receipt, segment,
corpus-cut, segment-index, transport-manifest, and external-anchor-report schema
values remain their frozen v0.1-compatible values. Planned-slot JSONL, expected
requested-window files, semantic preimages, and suspension-reason artifacts remain
byte-identical to those produced by the public v0.1 plan factory for the same
inputs. No v0.2 requested-window or artifact-index wire format is introduced.

This is a compatibility wrapper around unchanged plan semantics, not a new traffic
collection method. The wrapper neither constructs slot outcomes nor interprets the
three endpoint-regression states introduced by the separate temporal classifier.

## Native v0.2 manifest validation

The v0.2 loader validates the original v0.2 bytes before using a v0.1 projection.
It requires one bounded canonical JSON object followed by exactly one LF, exact
UTF-8 and key set, no CR or BOM, no duplicate keys, no non-finite values, and no
non-canonical re-encoding. The three v0.2 schema values are exact strings. The
native `plan_manifest_body_sha256` is recomputed over the canonical body without
the self-hash field before shared v0.1 validation begins.

After native validation, the implementation changes only the three frozen schema
values and the context-specific predecessor digest, recomputes the surrogate body
hash, and calls the public v0.1 manifest loader or plan factory. Reverse projection
must recreate the original v0.2 file byte for byte. This catches an unsupported
lower-layer schema value, an additional or missing field, a changed semantic value,
or any supposedly equivalent but non-canonical representation.

The body digest and the SHA-256 of the complete canonical file are separate
domains. A body digest cannot stand in for the complete-file digest, and changing
the schema tuple necessarily changes both the body digest and complete-file digest.

## Dual complete-file digest and lineage domains

Every v0.2 bundle seals two complete lineages:

1. the original v0.2 manifest files, which are the only v0.2 plan evidence; and
2. a factory-issued v0.1 surrogate bundle used internally to replay the unchanged
   plan, slot, requested-window, semantic-preimage, and lineage semantics.

For lineage position `i > 0`, the original v0.2 manifest binds the SHA-256 of the
complete original v0.2 manifest at `i - 1`. The surrogate manifest at the same
position binds the complete surrogate v0.1 manifest at `i - 1`. These predecessor
digests are intentionally unequal. Each positional v0.2-to-v0.1 projection and
v0.1-to-v0.2 reverse projection is rechecked against the exact sealed bytes.

Both lineages independently enforce their count and aggregate-byte caps. Replay
also requires contiguous plan indexes from genesis, exact epoch boundaries, five
stable non-ledger discovery-stream identity fields, one lineage-unique `ledger_id`
per epoch, and the current manifest as the exact lineage tail. Every public bundle
property replays the original lineage, surrogate lineage, projection, provenance,
and shared plan evidence before returning data.

Only homogeneous lineage transitions are supported:

```text
None -> v0.2 genesis
v0.2 -> v0.2 successor
```

An exact v0.1 bundle cannot be used as a v0.2 predecessor, and a v0.2 bundle cannot
be supplied to the v0.1 successor factory. The implementation does not infer or
authorize a v0.1-to-v0.2 migration. The internal surrogate is not exposed as a
public plan property and is not an alternative evidence lineage.

## Original plan-to-corpus-cut binding

The public v0.2 plan-to-cut bridge accepts the unchanged factory-issued v0.1
corpus-cut wire only when its `plan_manifest_file_sha256` equals the SHA-256 of the
complete original v0.2 manifest file. It explicitly does not accept the v0.2 body
digest or the complete surrogate v0.1 plan digest. Empty and non-empty cuts follow
the same comparison path.

The bridge also replays cut provenance and segment-index integrity, then compares
the exact plan ID, all six plan/cut identity fields, and the inherited
receipt/segment/cut/index/transport compatibility tuple. The separate final-deadline
predicate compares the cut's locally declared time with the final slot deadline to
microsecond precision. That predicate does not establish prospective retention,
independent anchoring, source execution, or collection completeness.

Commit `cff764f` later uses this original binding as the first half of a bounded
artifact-index adapter. Its private surrogate and shadow-cut mechanics are not part
of the public plan evidence and are audited separately.

## Bounded resource and semantic-preimage boundary

The wrapper inherits the frozen per-manifest, per-slot, requested-window, slot-JSONL,
semantic-artifact, slot-count, suspension-count, and timestamp bounds from v0.1.
The original v0.2 lineage and surrogate v0.1 lineage are separately capped at 1,000
epochs and 64 MiB of manifest bytes. These checks bound the accepted protocol
objects; they are not a general process-RSS, storage-durability, or distributed-
execution guarantee.

Source registration, query, polling interval, retry policy, requested-window policy,
and anchor-validation policy are replayed only as canonical semantic preimages with
exact digests. The plan wrapper does not validate their source-specific meaning,
lawfulness, or adequacy for an urban road-traffic acquisition campaign.

## Verification evidence

- Directed v0.2 plan suite at the implementation milestone: **55 passed**.
- Root cross-layer suite after `1d1a2c8`: **323 passed, 1 skipped**. The skipped
  case remains recorded as a skip and is not counted as a pass.
- Ruff lint, Ruff format, Python compilation, and Git whitespace checks passed for
  the implementation and test files.
- The later integrated HEAD `cff764f` contains **539 tracked checksum entries** and
  was recorded under the repository's `tracked_policy=head` checksum procedure.
  This count describes the integrated HEAD, not a claim that the earlier
  `1d1a2c8` tree contained 539 entries.

Directed coverage includes genesis build/load/validate, a three-epoch dual-lineage
chain, native framing and canonical-JSON rejection before projection, exact body and
complete-file hash domains, positional projection and reverse-projection bytes,
original/surrogate predecessor separation, mixed-version rejection, identity and
epoch drift, transitive ledger reuse, lineage deletion and reordering, factory
provenance and immutability bypass, independent v0.2 and surrogate-v0.1 caps, empty
and non-empty original cuts, body/surrogate cut-digest rejection, exact deadline
boundaries, and frozen v0.1 plan/index regression.

These checks establish deterministic local structure for the supplied bytes only.
They are not independent retention, source validation, a real traffic experiment,
or evidence of machine-independent scientific equivalence.

## Evidence and implementation still absent

1. Mechanical construction of v0.2 slot outcomes from the complete cut-bound
   artifact corpus and application of the temporal-regression classifier.
2. `FH1-CADENCE-RECONCILIATION-ID-v0.2` and
   `FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2` construction and replay.
3. A policy-specific external-anchor validator and independently retained plan and
   corpus-cut anchors.
4. A v0.2-aware path-based streaming artifact-index bridge and atomic writer.
5. Any frozen cross-version lineage-migration contract.
6. Raw-response and parser-input replay, source authentication, requested-interval
   execution, source-side schema and pagination truth, and complete road-event
   ascertainment.
7. A qualifying urban road-traffic sample, traffic-signal-control simulation, PINN
   evaluation, resilience estimate under an extreme traffic event, predictive
   assessment, causal inference, or publication-level scientific conclusion.

All schema versions, implementation commits, verification counts, checksum records,
and internal review terminology remain confined to the reproducibility archive and
must not enter the manuscript or Supplementary Information.
