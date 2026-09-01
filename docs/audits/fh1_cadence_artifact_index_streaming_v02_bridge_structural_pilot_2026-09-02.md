# F-H1 cadence artifact-index streaming v0.2 bridge structural pilot audit — 2026-09-02

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit and evidence head:** `2b769c1`.
> **Structural review:** no open P0 or P1 finding within the declared path-based,
> cooperative-local-filesystem, metadata-only bridge scope.
> **Scientific authority:** none. This record does not establish that an urban
> road-traffic request was transmitted, that a response came from the declared
> source, that the source executed the requested interval, that traffic events were
> completely enumerated, or that any traffic-signal-control, resilience, simulation,
> PINN, predictive, or causal hypothesis was tested.

## Scope and unchanged artifact-index wire

Commit `2b769c1` adds the path-based
`write_fh1_cadence_artifact_index_v02_bridge_atomic` adapter and the public
`project_discovery_poll_corpus_cut_plan_binding_v01` helper. The adapter lets a
factory-issued v0.2 cadence plan and an original cut bound to that plan drive the
already frozen v0.1 atomic artifact-index writer.

No `FH1-CADENCE-ARTIFACT-INDEX-v0.2` wire is introduced. On success the adapter
returns the existing immutable `FH1CadenceArtifactIndexWriteSummaryV01`, containing
only record count, JSONL byte count, and JSONL SHA-256 for the published frozen v0.1
index bytes. Paths, machine identity, resource budgets, the private surrogate, and
the private shadow cut do not enter those normative bytes or the returned summary.

This is a local structural adapter. It does not construct a cadence slot outcome,
reconciliation ID, reconciliation manifest, or external-anchor report.

## Original v0.2 binding before projection

The adapter first requires exact v0.2-plan and corpus-cut bundle types. Before any
path replay or publication attempt it:

1. fully replays the original v0.2 plan bundle, including its original v0.2 and
   private surrogate v0.1 plan-manifest lineages;
2. applies the v0.2 plan-to-cut bridge, requiring the cut to bind the SHA-256 of the
   complete original v0.2 plan-manifest file rather than its body digest or the
   complete surrogate plan digest; and
3. obtains the already sealed and replayed v0.1 plan surrogate only from the v0.2
   bundle's internal compatibility context.

An exact v0.1 plan supplied directly to the v0.2 adapter fails its exact-type
boundary. A cut bound to the surrogate plan or to the original v0.2 plan body hash
fails before the v0.1 path writer is invoked and therefore publishes no target.
Neither a caller-supplied surrogate nor a caller-supplied projected cut is accepted
as original evidence.

## Public plan-binding projection and private shadow cut

The public corpus-cut projection helper revalidates the complete factory-issued cut
bundle before changing a digest. It requires the caller to name the exact current
complete plan-file digest, requires a distinct exact replacement digest, and changes
only these manifest fields:

```text
plan_manifest_file_sha256
corpus_cut_manifest_body_sha256
```

The projected cut's complete-file SHA-256 necessarily changes as a third digest
domain; it is a digest of the canonical file rather than another manifest field.
The exact segment-index JSONL bytes, manifest key set, segment and receipt extents,
endpoint digests, cut time, plan and discovery-stream identities, and every other
manifest field remain byte- or value-identical to the original cut.

The streaming adapter uses this helper to replace the complete original v0.2 plan
digest with the complete private v0.1 surrogate plan digest. It then independently
checks that only the plan-binding, body-hash, and consequent complete-file-hash
domains differ, that the segment-index bytes are unchanged, and that the private
surrogate-to-shadow relation passes the public v0.1 plan-to-cut bridge.

The projected cut is a private shadow used for one delegated write call. It and the
surrogate never escape the adapter, never supersede the original v0.2 plan/cut
binding, and are not alternative externally retainable evidence.

## Path replay and bounded external sorting

After both plan-binding domains are validated, the adapter passes the supplied
segment-evidence paths, receipt-artifact paths, output path, scratch directory, sort
budget, merge fan-in, and I/O chunk bound unchanged to the frozen v0.1 path writer.
That writer retains authority for all regular-file, symbolic-link, non-regular-file,
path-alias, digest-key, missing/orphan mapping, segment-chain, actual-window,
transport-manifest, retry-policy, slot-assignment, and attempt-rank checks.

The writer does not require all segment JSONL and receipt-artifact preimages to be
resident simultaneously. It reads and replays one complete segment JSONL plus its
manifest at a time, then one actual-window and transport-manifest pair per receipt.
Each such file remains subject to its protocol cap. A complete individual segment
is resident while its frozen lower-layer validator runs, so the sort budget is not a
general process-RSS bound.

Generated index records accumulate only to the fixed sort-memory budget before an
exclusively created sorted run is written to scratch. Bounded-fan-in, multi-generation
merge produces the canonical order. The directed tiny-budget case used one-byte I/O
chunks and fan-in two, forced more than one sorted run, and still produced bytes
identical to the bounded v0.2 bridge. Reordering either input path mapping does not
change the published bytes or returned summary.

## Atomic non-overwriting publication and error semantics

The v0.2 adapter does not reimplement publication. It delegates the complete v0.1
sequence: exclusive temporary creation in the output directory, incremental count
and SHA-256, flush and file synchronization, strict streaming readback, same-
filesystem non-overwriting hard-link publication, target identity and byte/hash
verification, exact temporary cleanup, directory synchronization where supported,
and final link-count-one strict readback.

Errors before delegation that concern the original-v0.2/private-v0.1 transformation
use `FH1CadenceArtifactIndexStreamingV02BridgeError`; exact-type violations remain
type errors. Once the v0.1 writer is called, its exception taxonomy passes through
without normalization:

- `FH1CadenceArtifactIndexStreamingV01Error` reports invalid path evidence or
  mechanically invalid generated index structure.
- `FH1CadenceArtifactIndexStreamingResourceError` reports local I/O, resource,
  durability, namespace, cleanup, or publication state that could not be
  established.
- `FH1CadenceArtifactIndexPublicationConflict` reports an existing create-once
  target and retains whether that target is the same complete artifact, different
  or invalid, or could not be safely classified.

A path or sealed-storage tamper fails without publishing a new target. Repeating a
successful write to the same output raises the original publication-conflict type
and leaves the target unchanged. Resource-bound violations retain the exact v0.1
resource-error type rather than being relabelled as evidence invalidity.

The inherited portable path implementation has a cooperative local-namespace
boundary. It does not claim a strong guarantee against a malicious same-account
concurrent pathname replacement. Windows directory synchronization remains best
effort, and an indeterminate post-publication cleanup or durability state remains a
resource error rather than a success or scientific-validity result.

## Verification evidence

- Agent-directed corpus-cut projection plus streaming command: **63 passed**; the
  v0.2 streaming-bridge suite contributed **16 passed**.
- Root cross-layer F-H1 suite at `2b769c1`: **396 passed, 1 skipped**. The skipped
  case remains recorded as a skip and is not counted as a pass.
- The bound HEAD `2b769c1` passed repository checksum verification for **541**
  tracked entries under `tracked_policy=head`.

Directed coverage includes public projection of empty and non-empty cuts; exact
current and distinct replacement plan digests; unchanged segment-index bytes and
non-binding fields; projection storage tampering; empty and non-empty streaming
output; original-v0.2 digest acceptance; surrogate- and body-digest attacks before
publication; input-path permutation; mixed v0.1-plan type rejection; private
projection drift; cut sealed-storage and path evidence tampering; exact resource
bounds; tiny-budget multi-run merge; atomic existing-target conflict; target
preservation; scratch cleanup; and byte-identical v0.1 streaming regression.

These checks establish deterministic local structure, bounded replay, and local
publication behavior for the supplied evidence only. They are not an independent
traffic-data replication, source validation, external retention proof, or scientific
qualification.

## Evidence and implementation still absent

1. V0.2 slot-outcome construction and mechanical derivation of digest-distinct
   adjacent-window states from the complete artifact index.
2. `FH1-CADENCE-RECONCILIATION-ID-v0.2` and
   `FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2` construction and replay.
3. Policy-specific external-anchor validation and independently retained plan and
   corpus-cut anchors.
4. Raw-response and parser-input preimages, source-specific transformation replay,
   source authenticity, requested-interval execution, source-side schema and
   pagination truth, and complete urban road-event ascertainment.
5. A qualifying traffic-signal-control experiment, urban road-network simulation,
   PINN evaluation, resilience estimate under an extreme traffic event, predictive
   assessment, causal inference, or publication-level scientific conclusion.

All compatibility-object names, schema versions, implementation commits, path and
publication states, resource bounds, verification counts, checksum records, and
internal review terminology remain confined to the reproducibility archive and must
not enter the manuscript or Supplementary Information.
