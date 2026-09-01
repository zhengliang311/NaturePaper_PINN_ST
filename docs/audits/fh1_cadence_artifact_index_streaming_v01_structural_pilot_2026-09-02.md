# F-H1 cadence artifact-index streaming writer v0.1 structural pilot audit — 2026-09-02

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `be03792`.
> **Final root review:** no open P0 or P1 finding within the declared cooperative
> local-filesystem namespace and metadata-only scope.
> **Scientific authority:** none. This record does not establish that an urban
> road-traffic request was transmitted, that a response came from the declared
> source, that the source honoured a requested interval, that road events were
> completely enumerated, or that any traffic-system hypothesis was tested.

## Scope and authority boundary

Commit `be03792` adds the path-based production resource mode for the already frozen
`FH1-CADENCE-ARTIFACT-INDEX-v0.1` wire format. It does not change the nine-field
record schema or the canonical ordering defined by the bounded in-memory codec. For
the same complete evidence corpus, the streaming writer must produce byte-identical
JSONL or fail without publishing a new target.

The writer receives two exact, order-independent path mappings:

```text
(segment_manifest_file_sha256, segment_jsonl_path, segment_manifest_path)
(receipt_body_sha256, actual_window_path, transport_manifest_path)
```

It also receives one factory-issued cadence plan, one factory-issued corpus cut, an
output path, and a separate scratch parent. The returned immutable summary contains
only the exact record count, JSONL byte count, and complete-file SHA-256. It carries
no scientific qualification, machine-equivalence decision, source-authenticity
claim, or external-retention claim.

## Complete metadata replay

Before emitting records, the implementation replays the complete plan-to-corpus-cut
bridge and the exact corpus-cut segment index. Every indexed segment JSONL and
manifest is read from a bounded regular non-symbolic-link file. Each segment is
validated through the public v0.3 single-segment validator. Every successor also
replays the actual preceding manifest file, tail receipt, global extent, and four
terminal clocks; caller enumeration never supplies segment order.

The writer explicitly enforces both the aggregate segment-JSONL byte cap and the
aggregate receipt cap used by the bounded corpus replay. It reproduces contiguous
global receipt positions, the corpus-cut time relative to the replayed tail
observation, unique segment manifests, and unique receipt body digests. Empty and
non-empty cuts are both supported.

For each receipt, the exact actual requested-window file and transport-manifest file
are loaded separately. The actual window must reproduce its receipt digest and exact
plan, slot, source, city, query, and half-open boundary identity. The metadata-only
receipt/transport bridge replays the complete transport file digest and all shared
fields. Every transport separately reproduces the plan's frozen retry-policy digest.
Within-slot attempt ranks are derived only from the replayed global receipt order.
Actual-window endpoint regression is retained; classification remains the task of a
later versioned outcome layer.

This remains metadata correspondence. Raw-response and parser-input preimages are
not supplied, so their transformation, schema truth, pagination truth, and source
origin are not established.

## External sorting and strict readback

Records are accumulated under an explicit canonical-record-byte sort budget. Runs
are sorted by the fixed `(slot_index, role_order, attempt_rank,
receipt_body_sha256)` key and written with exclusive creation. A bounded fan-in,
bounded-chunk multi-generation merge rejects duplicate or unordered keys. Input map
permutation therefore cannot alter normative output bytes.

Final validation is streaming rather than a call to the all-memory index loader. It
checks canonical JSON-plus-LF framing, the exact nine-field schema, role-specific
types and bounds, strict ordering, contiguous slot indexes, bidirectional slot-ID
uniqueness, one expected record per slot, contiguous within-slot attempt ranks,
unique receipt locations, exact actual/transport pairs, aggregate counts, byte
count, and complete SHA-256. Deeply nested malformed JSON is classified as a
structural error rather than leaking a runtime recursion exception.

The sort budget is not a process-RSS guarantee. The frozen lower-layer segment API
requires one complete segment JSONL `bytes` preimage at a time. That file is bounded
by its exact corpus-cut declaration and protocol cap but lies outside the sort
budget. One actual-window and one transport-manifest preimage are likewise replayed
at a time; the writer does not retain collections of those preimages.

## Create-once publication and local resource states

All low-level file descriptors use binary mode on Windows so newline translation
cannot change a checksum domain. The candidate is copied into an exclusively
created temporary file in the output directory, synchronized, and strictly read
back. Publication uses a same-filesystem hard link that cannot overwrite an existing
target. Existing targets always raise `FH1CadenceArtifactIndexPublicationConflict`;
the exception separately records whether the existing target is the same complete
artifact, a different or invalid artifact, or could not be safely classified.

After linking, the writer verifies the two-link identity and strictly replays the
published bytes. It synchronizes the output directory where supported, removes the
exact temporary identity, synchronizes again, and performs a final strict readback
with link count one before returning. An equal-length post-link mutation therefore
cannot be hidden by an unchanged extent. Failures after publication attempt a
target-identity-checked rollback; if inspection, removal, or durability confirmation
cannot be established, the error states that local publication state is ambiguous.

Scratch runs are created inside a uniquely named directory. The implementation pins
the directory identity, registers every run and merge file identity, and refuses to
clean when directory membership or a tracked identity differs. Cleanup removes only
the files registered by this invocation. Output and scratch parents are distinct,
physical directories whose identities are rechecked during publication.

The portable Python path API does not provide a strong guarantee against a separate
process under the same operating-system account replacing a path in the interval
between a successful identity check and a path-based removal, particularly on
Windows. This writer therefore has an explicit cooperative local-namespace boundary.
POSIX directory-descriptor-relative removal and a frozen recovery policy for a
process termination that leaves the target and temporary name linked to the same
complete inode remain future hardening work. Windows directory synchronization is
best effort because the standard library exposes no portable directory-fsync
operation. None of these limitations is converted into a scientific-validity result.

## Error taxonomy

- `FH1CadenceArtifactIndexStreamingV01Error` means supplied evidence or generated
  index structure is invalid within the frozen contract.
- `FH1CadenceArtifactIndexStreamingResourceError` means local I/O, resource,
  durability, namespace, cleanup, or publication state could not be established;
  evidence validity remains unknown unless a separate structural error was already
  established.
- `FH1CadenceArtifactIndexPublicationConflict` means the create-once target already
  exists and was never replaced.

Resource failure, publication conflict, and structural invalidity are not
interchangeable conclusions.

## Verification evidence

- Root-directed streaming-writer suite: 39 passed, 1 skipped. The skipped case is a
  directory-symbolic-link permission case unavailable on the Windows validation
  host; the non-symbolic-link directory and file-path controls ran.
- Root cross-layer F-H1 suite spanning transport, receipt, both segment generations,
  corpus cut, cadence plan, bounded artifact index, and streaming writer: 430 passed,
  1 skipped.
- Ruff check, Ruff format check, Python compilation, and Git whitespace validation
  passed.
- The committed `be03792` snapshot verified 530 tracked files against
  `checksums.sha256` under `tracked_policy=head`.

Directed cases include byte identity with the bounded codec under tiny sort and I/O
chunks; empty cut; permuted maps; multi-segment predecessor replay; aggregate byte
and receipt limits; cut-before-tail rejection; missing, duplicate, orphan, aliased,
or swapped paths; actual-window identity and digest drift; per-transport retry-policy
drift; strict-readback order, duplicate, pair, rank, framing, and nesting mutations;
existing same and different targets; write, synchronization, readback, link, merge,
and rollback failures; equal-length post-link mutation; scratch-directory replacement;
and already-open merge-reader cleanup.

## Evidence still absent

1. Independently retained plan and corpus-cut anchors with policy-specific validation.
2. Raw-response and parser-input preimages plus source-specific transformation and
   semantic-schema replay.
3. Source authenticity, requested-interval execution, source-side completeness, and
   lawful prospective collection.
4. Versioned temporal-regression assessment, slot outcomes, reconciliation identity,
   and reconciliation manifest.
5. A restart/recovery contract for an interrupted two-link publication generation.
6. Any qualifying urban road-traffic sample, traffic-signal-control experiment,
   PINN result, resilience estimate, or publication-level scientific conclusion.

This audit closes only the cooperative local-filesystem streaming publication mode
for the metadata artifact index. All schema versions, writer states, validation
records, and internal execution terminology remain confined to the reproducibility
archive and must not enter the manuscript or Supplementary Information.
