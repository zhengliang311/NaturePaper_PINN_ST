# F-H1 cadence artifact-index v0.2 bridge structural pilot audit — 2026-09-02

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit and integrated evidence head:** `cff764f`.
> **Structural review:** no open P0 or P1 finding within the declared bounded,
> in-memory original-v0.2-to-frozen-v0.1 artifact-index bridge scope.
> **Scientific authority:** none. This record does not establish that an urban
> road-traffic request was sent, that a response came from the declared source, that
> the source executed the requested interval, that road events were completely
> enumerated, or that any traffic-signal-control, resilience, simulation, PINN,
> predictive, or causal hypothesis was tested.

## Purpose and exact wire boundary

Commit `cff764f` adds a bounded adapter that lets an original factory-issued v0.2
cadence plan and an original cut bound to that plan drive the already frozen public
v0.1 artifact-index codec. It does **not** define an
`FH1-CADENCE-ARTIFACT-INDEX-v0.2` wire. Successful build and validation return the
exact factory-issued `FH1CadenceArtifactIndexV01`, with byte-identical v0.1 JSONL for
the same planned slots, requested-window files, receipts, and transport manifests.

The bridge is required because the frozen v0.1 index codec correctly accepts only
an exact v0.1 plan bundle paired with a cut that binds that v0.1 plan's complete-file
digest. An original v0.2 cut instead binds the complete original v0.2 plan digest.
Silently substituting either digest would weaken both validators, so the adapter
keeps both bindings and verifies the transformation explicitly.

## Original v0.2 evidence path

Before creating any private compatibility object, the adapter requires exact types
for the v0.2 plan, v0.1-format corpus-cut bundle, and complete segment tuple. It then:

1. replays the complete original v0.2 plan bundle and both of its plan lineages;
2. applies the v0.2 plan-to-cut bridge, under which the cut must bind the complete
   original v0.2 plan file;
3. replays the complete segment corpus against the original cut manifest and exact
   segment-index bytes; and
4. obtains the already sealed, fully replayed v0.1 plan surrogate only from the
   v0.2 plan bundle's internal compatibility context.

The original cut is rejected if its plan digest is the v0.2 body digest or the
complete v0.1 surrogate digest. The original v0.2 manifest and its original lineage
remain the sole public plan evidence. No caller-supplied surrogate, projected
manifest, or shadow cut is accepted.

## Private shadow-cut transformation

The adapter uses the public v0.1 corpus-cut builder to construct one private shadow
cut from the same complete segment corpus. The shadow binds the complete v0.1
surrogate plan file so that the public v0.1 plan-to-cut and artifact-index validators
can replay their unchanged contract.

The transformation permits changes to exactly two manifest fields:

```text
plan_manifest_file_sha256
corpus_cut_manifest_body_sha256
```

Changing those fields also changes the shadow cut's complete-file SHA-256, which is
a digest of the file rather than a manifest field. The exact segment-index bytes,
key set, segment and receipt extents, endpoint digests, cut time, plan and discovery-
stream identities, and every other manifest field must equal the original cut.
The shadow body digest and complete-file digest must remain distinct from the
original cut's corresponding digest domains.

The adapter replays the resulting surrogate-to-shadow relation through the public
v0.1 plan bridge. The surrogate and shadow exist only inside one bridge call; neither
is returned, serialized as v0.2 evidence, or accepted as an alternative to the
original v0.2 plan and cut.

## Frozen bounded artifact-index replay

After both evidence paths agree, the adapter calls only the public bounded v0.1
artifact-index builder or validator. That codec retains authority for exact
planned-slot and expected-window replay, receipt-to-slot assignment, actual-window
and transport-manifest correspondence, retry-policy equality, within-slot attempt
ranks, canonical record order, record uniqueness, and byte-exact JSONL validation.
Mapping enumeration order cannot change the normative index bytes.

The bridge returns no plan projection, shadow-cut digest, shadow manifest, or new
summary field. A failure in original-plan/cut/segment replay, shadow equivalence, or
receipt-artifact replay produces no artifact-index object. A v0.1 plan passed in
place of the exact v0.2 plan type is rejected rather than treated as an implicit
migration.

This establishes only deterministic metadata correspondence among supplied local
bytes. Actual requested-window and transport-manifest evidence does not establish
that the traffic-data source received or executed the interval, that raw responses
possess the declared origin, or that source pagination and event enumeration were
complete.

## Resource and streaming boundary

This adapter exposes only the bounded in-memory v0.1 build and validation APIs.
Segments, receipt-artifact mappings, expected-window files, actual-window files,
transport manifests, and generated or supplied index JSONL follow the resident-
preimage accounting of the bounded codec. At the exact admitted budget the replay
succeeds; below it, `FH1CadenceArtifactIndexStreamingRequired` and its exact required
byte count pass through unchanged rather than being misreported as invalid evidence.

No path-based streaming adapter is implemented. In particular, `cff764f` does not
adapt the existing v0.1 streaming writer to an original v0.2 plan/cut pair, does not
perform external sorting, and does not atomically publish an output path. The
cooperative local-filesystem guarantees and limitations of the separate v0.1
streaming writer therefore do not apply to this in-memory bridge.

## Verification evidence

- Directed v0.2 bounded-bridge suite: **10 passed**.
- Root cross-layer suite after `cff764f`: **333 passed, 1 skipped**. The skipped
  case remains recorded as a skip and is not counted as a pass.
- Ruff lint, Ruff format, Python compilation, and Git whitespace checks passed for
  the bridge implementation and tests.
- The bound HEAD `cff764f` contains **539 tracked checksum entries** and was recorded
  under the repository's `tracked_policy=head` checksum procedure.

Directed cases cover non-empty build/validate byte equality with the frozen v0.1
wire; empty-cut expected-window-only output; rejection of surrogate and body digest
substitutions in the original cut; segment, receipt-artifact, and canonical index
tampering; mapping-order determinism; exact v0.1-plan type rejection; private-shadow
drift; and exact build and validation budget boundaries with streaming-required
signal preservation.

The 333-test cross-layer result covers applicable inherited plan, cut, segment,
receipt, transport, bounded-index, and related F-H1 structural tests at that head.
It does not convert unit or cross-layer replay into an independent traffic-data
replication or scientific qualification.

## Evidence and implementation still absent

1. A v0.2-aware path-based streaming artifact-index bridge and atomic publication
   path.
2. V0.2 slot-outcome construction and mechanical derivation of digest-distinct
   adjacent-window states from the complete index.
3. V0.2 reconciliation-ID and reconciliation-manifest construction and replay.
4. Policy-specific external-anchor validation and independently retained plan and
   corpus-cut evidence.
5. Raw-response and parser-input preimages, source-specific transformation replay,
   source authentication, requested-interval execution, schema and pagination truth,
   and complete urban road-event ascertainment.
6. A qualifying traffic-signal-control experiment, urban road-network simulation,
   PINN evaluation, resilience estimate under an extreme event, predictive result,
   causal inference, or publication-level scientific conclusion.

All compatibility-object names, schema versions, implementation commits, budget
signals, verification counts, checksum records, and internal review terminology
remain confined to the reproducibility archive and must not enter the manuscript or
Supplementary Information.
