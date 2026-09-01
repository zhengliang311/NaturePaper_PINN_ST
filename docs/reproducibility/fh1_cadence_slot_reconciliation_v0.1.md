# F-H1 bounded cadence-slot reconciliation v0.1

> **Status:** prospective protocol and implementation contract; no production
> cadence plan, real polling corpus, or qualifying cohort exists.
> **Document class:** internal reproducibility record; not submission material.

## 1. Purpose and level separation

Continuous prospective event discovery requires evidence for attempts that were due
but never recorded. A receipt chain can order retained attempts, but it cannot reveal
a missing attempt. This contract therefore separates four evidence layers:

1. a bounded cadence-plan manifest and explicit planned-slot JSONL;
2. one canonical requested-window artifact for each expected or actual request;
3. one receipt-corpus-cut manifest, the independently anchored receipt-segment
   corpus it binds, and the bound transport manifests; and
4. one outcome per planned slot plus a reconciliation manifest.

A planned slot is one prespecified acquisition obligation. A receipt is one recorded
collector attempt. Retry and redirect exchanges remain inside that receipt's
transport manifest. They do not create another slot or receipt.

Each planned slot has exactly one reconciliation outcome. Every receipt in the
declared, independently anchored corpus appears in exactly one outcome and one slot.
A slot may contain zero, one, or multiple receipts so that missed and repeated starts
remain visible; this v0.1 contract permits exactly one expected attempt per due slot.
Multiple attempts are retained as a protocol deviation, never reduced to the most
favourable response.

## 2. Bounded cadence-plan manifest

The canonical plan manifest contains exactly:

```text
schema_version
receipt_schema_version
segment_manifest_schema_version
corpus_cut_manifest_schema_version
segment_manifest_index_schema_version
planned_slot_schema_version
requested_window_artifact_schema_version
transport_manifest_schema_version
artifact_index_schema_version
slot_outcome_schema_version
reconciliation_manifest_schema_version
anchor_validation_report_schema_version
anchor_validation_policy_sha256
plan_id
plan_index
previous_plan_manifest_file_sha256
ledger_id
source_id
city_id
source_registration_sha256
query_sha256
poll_interval_sha256
plan_start_at
plan_end_at
cadence_microseconds
early_start_tolerance_microseconds
late_start_tolerance_microseconds
completion_deadline_microseconds
expected_max_recorded_attempts_per_slot
retry_policy_sha256
requested_window_policy_sha256
slot_count
slots_jsonl_byte_count
slots_jsonl_sha256
genesis_slot_file_sha256
tail_slot_file_sha256
declared_frozen_at
plan_manifest_body_sha256
```

All intervals are half-open and all clocks use the project's one canonical UTC
representation. `plan_start_at < plan_end_at`; cadence and completion deadline are
positive exact integers; tolerances are non-negative exact integers. Every slot is
materialized before use, and `slot_count` equals the exact JSONL record count. The
bounded pilot maximum is 100,000 slots per plan epoch and 1,000 prespecified
suspension intervals. Canonical files have explicit byte limits.

The plan pins every evidence schema before collection. A completed cross-segment
reconciliation accepts only one explicitly registered homogeneous compatibility
pair. The repository now implements the historical
`FH1-DISCOVERY-POLL-RECEIPT-v0.1` with
`FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.2` pair and a pure, non-empty
`FH1-DISCOVERY-POLL-RECEIPT-v0.2` with
`FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.3` structural chain. It also implements a
bounded local codec for `FH1-DISCOVERY-POLL-CORPUS-CUT-MANIFEST-v0.1` and
`FH1-CORPUS-CUT-SEGMENT-INDEX-v0.1`, including both non-empty and exact empty-corpus
forms. A later bounded implementation at commit `73d53ef` now also constructs and
replays `FH1-CADENCE-PLAN-MANIFEST-v0.1`,
`FH1-CADENCE-PLANNED-SLOT-v0.1`, and `FH1-REQUESTED-WINDOW-v0.1`, and validates the
local structural bridge between a factory-issued plan and either corpus-cut form.
Commit `530b581` additionally exposes a strict public loader for one complete
canonical `FH1-REQUESTED-WINDOW-v0.1` file and a metadata-only bridge from a
factory-issued v0.2 receipt to a factory-issued transport manifest. The latter
replays the complete transport-manifest-file digest and every shared receipt/
transport metadata field without accepting raw-response or parser-input bytes.
Commit `d31b505` composes those prerequisites in a bounded metadata-only in-memory
codec for `FH1-CADENCE-ARTIFACT-INDEX-v0.1`. It maps every planned slot to its exact
expected-window file and every receipt in the supplied cut-reproducing segment corpus
to its actual-window and transport-manifest files. It is an artifact-index codec, not
a complete plan/slot/receipt reconciliation.
Commit `be03792` adds a path-based streaming resource mode for the same frozen index
wire format. It replays the exact plan, cut, segment chain, actual-window files, and
transport manifests; externally sorts the mechanically derived records; and uses
create-once local publication with streaming readback. The bounded and streaming
modes are required to emit byte-identical JSONL for the same complete evidence.
This addition changes neither the artifact-index schema nor its scientific authority.
These codecs still do not complete the cadence-reconciliation tuple. Unsupported or
incomplete tuples are rejected without emitting a reconciliation manifest, and
implementation readiness remains blocked. Receipt and segment versions are never
inferred from file names, and no mixed-version corpus is accepted. The original
contract audit remains bound to the exact `79f8ac0` snapshot; this later
implementation-status update does not rebind that audit. It leaves the field sets and
compatibility tuple unchanged while recording a conservative directed-window
constraint and an unresolved downstream temporal-regression state.

Compatibility is registered as a complete tuple, not only a receipt/segment pair.
The historical tuple is `FH1-DISCOVERY-POLL-RECEIPT-v0.1`,
`FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.2`, and
`FH1-TRANSPORT-PAGE-MANIFEST-v0.1`; it has neither the corpus-cut nor segment-index
artifacts required here. The prospective 511NY tuple is
`FH1-DISCOVERY-POLL-RECEIPT-v0.2`,
`FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.3`,
`FH1-TRANSPORT-PAGE-MANIFEST-v0.1`,
`FH1-DISCOVERY-POLL-CORPUS-CUT-MANIFEST-v0.1`, and
`FH1-CORPUS-CUT-SEGMENT-INDEX-v0.1`. Local structural codecs now exist for those five
schema members and for the segment-corpus-to-cut/index mapping. The corpus-cut codec
by itself still accepts `plan_id` and the plan-manifest digest as declarations. The
separate cadence-plan module now receives exact canonical plan bytes and requires the
complete plan-manifest file digest, plan ID, all six plan/corpus identity fields, and
the exact receipt, segment, cut, segment-index, and transport schema tuple to agree.
That plan-to-cut bridge does not itself replay actual requested-window or transport
artifacts. The later bounded artifact-index codec composes the public requested-
window loader and receipt/transport metadata bridge with the complete plan, cut, and
supplied segment corpus. It now maps the complete supplied metadata-artifact corpus
to every planned slot and receipt within its explicit in-memory budget. The separate
streaming resource mode now provides the same mapping without retaining the complete
artifact-index or complete artifact collection in memory. External-anchor validation,
raw-response and parser-input replay, source-specific semantics, and slot
reconciliation remain unimplemented.
Until every remaining layer of the tuple is implemented and audited, reconciliation
construction fails closed.

The implemented v0.1 receipt/segment pair has a known representational limit: it
cannot encode a history with an earlier HTTP 2xx exchange followed by a terminal
failed exchange. It is retained only as historical compatibility infrastructure and
cannot qualify the proposed 511NY prospective pilot. That pilot remains blocked on
external-anchor validation, complete slot reconciliation, safe collection,
registered semantic-schema validation, source-specific replay, and source-facing
collector integration. Its homogeneous v0.2 segment chain, bounded local
corpus-cut/index codec, cadence-plan codec, local plan-to-cut bridge, strict
requested-window loader, metadata-only receipt/transport bridge, and bounded
metadata-only in-memory and streaming cadence artifact-index modes are now
implemented.

The cadence contract additionally requires a canonical receipt-corpus-cut manifest
that can bind either an exact ordered segment corpus or a genuinely empty corpus at a
declared cut time. The implemented v0.1 codec now provides that local representation:
its empty form has exact empty index bytes, zero counts, and null endpoints, and its
non-empty form mechanically reproduces the complete supplied v0.3 segment corpus.
Its plan identity remains declarative inside that standalone codec, but the separate
cadence-plan module now verifies the exact plan-to-cut identity and schema bridge.
Its external-anchor validator is still prospective. The local cut therefore cannot
prove how long the collector remained under observation, exclude a coherently hidden
suffix, establish that a request was sent, or establish source-response integrity.
It is not yet part of a complete qualifying cadence-reconciliation tuple.

The current cadence-plan implementation conservatively refines successor replay.
Across a retained successor lineage it freezes `source_id`, `city_id`,
`source_registration_sha256`, `query_sha256`, and `poll_interval_sha256`; a change to
any of those five non-ledger discovery-stream identities requires a new genesis.
Every successor binds the complete preceding plan-manifest file, starts at the
preceding plan end, and uses a new `ledger_id` that is unique across the complete
lineage. The first expected window of the successor may be contiguous with or overlap
the preceding tail window, but it cannot create a cross-epoch gap or regress either
window endpoint. The retained lineage is bounded at 1,000 epochs and 64 MiB of
aggregate manifest bytes. These are local replay bounds, not evidence that the
lineage was independently retained or prospectively frozen.

The plan implementation also receives the exact source-registration, query,
polling-interval, retry-policy, requested-window-policy, and anchor-validation-policy
artifact bytes. It requires each to be the bounded canonical JSON-plus-LF encoding
of one finite JSON value and derives or replays the six corresponding digests. This
generic byte-level check does not validate any separately registered semantic schema,
so schema-specific and source-specific validators remain prerequisites. The
plan-to-cut bridge applies to both empty and non-empty cuts and compares the complete
plan file digest, plan ID, all six identity fields, and the five-member compatibility
tuple. A structurally valid cut before the final slot deadline is retained, while the
separate deadline predicate returns false; such a cut cannot support a completed
evidence assessment.

`expected_max_recorded_attempts_per_slot` is the exact integer `1` in this v0.1
contract. A later schema may generalize the threshold, but it must also replace the
outcome matrix and conformance rules rather than reinterpret an existing plan.

`declared_frozen_at` is a declaration. A prospective claim additionally requires the
complete plan manifest to have been independently retained or externally anchored
before the first slot's earliest permissible start. A self-hash cannot prove when the
plan existed.

Successor plan epochs link the previous complete plan manifest. A future maintenance
interval can be declared only in a successor plan whose external anchor predates every
affected slot. A missed slot cannot be retrospectively converted into a suspension.

The plan's own schema is `FH1-CADENCE-PLAN-MANIFEST-v0.1`; its downstream schema
fields freeze the exact slot, request-window, artifact-index, outcome,
reconciliation, corpus-cut, segment-index, and anchor-report formats.
`anchor_validation_policy_sha256`
is therefore fixed before collection, not selected after the observed result.
`plan_index` is zero with an all-zero previous-plan file digest for the first epoch.
Each successor increments by one, binds the exact preceding plan manifest, satisfies
`plan_start_at = previous plan_end_at`, and uses a new `ledger_id` with a new
receipt/segment genesis. The preceding plan is already frozen, so a successor can be
anchored before its own first permissible start without waiting for the preceding
epoch's later corpus cut. Thus each reconciliation corpus
contains receipts for exactly one plan epoch; receipts from earlier or later epochs
are never treated as orphans or silently filtered from a shared chain. The plan has
at least one slot. Its `genesis_slot_file_sha256` and `tail_slot_file_sha256` bind the
complete first and last record files, while slot zero has an all-zero
`previous_slot_file_sha256` and every later slot binds the complete preceding slot
file.

### 2.1 Canonical encodings and bounds

The v0.1 schemas fixed by the plan are:

```text
FH1-CADENCE-PLAN-MANIFEST-v0.1
FH1-CADENCE-PLANNED-SLOT-v0.1
FH1-REQUESTED-WINDOW-v0.1
FH1-CADENCE-ARTIFACT-INDEX-v0.1
FH1-CADENCE-SLOT-OUTCOME-v0.1
FH1-CADENCE-RECONCILIATION-MANIFEST-v0.1
FH1-CADENCE-RECONCILIATION-ID-v0.1
FH1-DISCOVERY-POLL-CORPUS-CUT-MANIFEST-v0.1
FH1-CORPUS-CUT-SEGMENT-INDEX-v0.1
FH1-EXTERNAL-ANCHOR-VALIDATION-REPORT-v0.1
```

Every schema object and JSONL record defined by this contract is UTF-8 JSON with
lexicographically sorted keys, ASCII escaping, no insignificant whitespace, and
exactly one trailing LF. JSONL is the
exact concatenation of those records. Unknown or duplicate keys, a BOM, CR, blank
line, invalid UTF-8, non-finite number, Boolean in an integer field, and a
non-canonical re-encoding are rejected. For a self-hashing artifact `A`, the two
digest domains are exactly:

```text
body_bytes = canonical_json(A without its *_body_sha256 field) || LF
A.*_body_sha256 = SHA256(body_bytes)
file_bytes = canonical_json(A including the verified *_body_sha256 field) || LF
artifact_file_sha256 = SHA256(file_bytes)
```

Thus the body hash includes the body's trailing LF, and the full-file hash includes
the self-hash field and the file's trailing LF. A field ending `_body_sha256` always
uses the first domain; a field ending `_file_sha256` always uses the second;
`*_jsonl_sha256` binds the exact complete JSONL byte string. The frozen receipt field
`receipt_sha256` is recorded as `receipt_body_sha256`, whereas its frozen
`requested_window_sha256` and `transport_manifest_sha256` values are recorded as
full-file digests. Policy, query, source-registration, reason, validator, token, and
similar semantic digests bind the exact bytes of the specifically registered
artifact named by their field and policy; they are never substituted for a body or
file digest.

Digest-bound semantic artifacts are a separate byte domain. Query,
source-registration, polling-interval, retry, requested-window-policy,
anchor-validation, suspension-reason, and failure-detail artifacts are canonical
JSON-plus-LF under
their separately registered schemas and are capped at 1 MiB each. Validator
artifacts may be executable or binary exact bytes and are capped at 64 MiB. External
anchor tokens are opaque exact bytes, are never JSON-normalized, and are capped at
4 MiB. Their SHA-256 is computed over the supplied raw byte string. Missing bytes,
digest mismatch, or a cap violation is structural failure; the digest alone is not a
substitute for the registered artifact.

Fields described as digests are lowercase 64-character hex strings. Identifiers
match `[A-Za-z0-9][A-Za-z0-9._:-]{0,127}`. Integers are
exact, timestamps use `YYYY-MM-DDTHH:MM:SS.ffffffZ` after UTC normalization, and null
is legal only where this contract says so.
Non-negative counts, byte offsets, durations, indexes, and positions do not exceed
`2^63 - 1`; signed time deltas lie in `[-2^63, 2^63 - 1]`.

Except for the explicitly registered semantic-digest fields and receipt body link
above, every cross-artifact reference uses an `_file_sha256` field and binds complete
canonical file bytes. Internal body self-hashes and full-file digests are never
interchangeable.

This suffix rule applies to the new cadence schemas in this contract and to the
now-implemented segment-manifest v0.3; it does not retroactively reinterpret frozen
artifacts.
Both frozen receipt versions use `receipt_sha256` and predecessor receipt fields for
receipt body self-hashes. Frozen segment-manifest v0.2 uses `manifest_sha256` for its
own body self-hash, `previous_segment_manifest_sha256` for the preceding manifest's
body self-hash, and its receipt endpoint fields for receipt body self-hashes. Those
legacy artifacts are replayed only under their frozen validators. A new corpus-cut
index bridges either allowed segment format by hashing each complete validated
segment-manifest file into `segment_manifest_file_sha256`; no legacy body hash is
silently copied into that field.

The bounded implementation caps are exact: 100,000 slots, 1,000 suspension
intervals, 200,000 receipts per plan corpus, 1,000 retained receipts per slot, and
10,000 segments. The implemented plan lineage has separate outer caps of 1,000
epochs and 64 MiB of aggregate plan-manifest bytes. Canonical byte caps are 64 KiB
for a plan manifest, 16 KiB for a slot or requested-window file, 1 GiB for planned-
slot JSONL, 2 KiB per artifact-index record and 2 GiB for its JSONL, 32 MiB per
outcome and 4 GiB for outcome JSONL, 4 KiB per segment-index record and 64 MiB for
its JSONL, and 256 KiB each for corpus-cut, anchor-report, and reconciliation
manifests. Inputs are rejected before unbounded allocation whenever their outer byte
or record cap can be checked first.

## 3. Planned-slot record

Each canonical slot record contains:

```text
schema_version
plan_id
slot_id
slot_index
previous_slot_file_sha256
due_at
earliest_start_at
latest_on_time_start_at
completion_deadline_at
slot_disposition
suspension_id
suspension_reason_sha256
expected_requested_window_file_sha256
expected_window_start_at
expected_window_end_at
expected_previous_window_relation
expected_overlap_microseconds
slot_body_sha256
```

`slot_index` is contiguous from zero and
`due_at[i] = plan_start_at + i * cadence`. Exactly the integer indexes whose due
times satisfy `plan_start_at <= due_at[i] < plan_end_at` are materialized, so the
plan interval cannot hide an omitted terminal slot. Timing boundaries are derived
only as:

```text
earliest_start_at[i] = due_at[i] - early_start_tolerance
latest_on_time_start_at[i] = due_at[i] + late_start_tolerance
completion_deadline_at[i] = due_at[i] + completion_deadline
```

The plan must satisfy
`late_start_tolerance_microseconds <= completion_deadline_microseconds`. Slots form
a self-hashing predecessor chain and must all share the plan and traffic-source
identity bound by the plan manifest.

`slot_disposition` is one of:

- `DUE`; or
- `PREDECLARED_SUSPENSION`.

Only a suspension carries a suspension ID and reason digest. It retains its original
due time and expected requested window so the resulting coverage loss remains
measurable. A due slot cannot carry suspension fields.

`expected_previous_window_relation` is one of:

- `GENESIS`;
- `CONTIGUOUS`;
- `EXPECTED_OVERLAP`.

A normal plan contains no unexplained gap. An expected overlap declares its exact
duration in microseconds; `expected_overlap_microseconds` is zero for all other
relations. Slot zero must be `GENESIS`, and no later slot may be `GENESIS`. Every
expected window satisfies `expected_window_start_at < expected_window_end_at`. The
expected relation is derived from the exact adjacent expected-window boundaries, not
caller supplied; a planned gap is invalid even across a suspension. A different
actual overlap or any actual gap remains a deviation.

The implemented plan codec conservatively disambiguates the directed adjacency rule
by requiring, within and across plan epochs,
`previous_start <= current_start`, `previous_end <= current_end`, and
`current_start <= previous_end`. Thus an expected overlap satisfies
`previous_start <= current_start < previous_end <= current_end`, and its declared
duration `previous_end - current_start` equals the true half-open intersection.
Exact repeats, same-start expansions, same-end strict suffixes, normal sliding
overlaps, and exact contiguity remain representable; either endpoint regressing is
structural plan invalidity. This is a conservative implementation refinement after
the original contract audit bound to `79f8ac0`.

A suspension interval is one maximal contiguous run of
`PREDECLARED_SUSPENSION` slots carrying one unique `suspension_id` and one identical
reason digest. The same ID cannot recur in another run, and a run cannot mix reasons.
The 1,000-interval cap counts these maximal runs, not individual suspended slots.

## 4. Requested-window artifact and receipt mapping

Each expected or actual request window is an exact canonical JSON file containing:

```text
schema_version
plan_id
slot_id
slot_index
source_id
city_id
query_sha256
interval_start_at
interval_end_at
boundary_semantics
```

Its `schema_version` is exactly the value frozen in
`requested_window_artifact_schema_version` in the plan; the first supported value is
`FH1-REQUESTED-WINDOW-v0.1`.

`boundary_semantics` is exactly `HALF_OPEN`. The artifact identifier is the SHA-256 of
the complete canonical file bytes; no second internal self-hash is used. The planned
slot binds the expected artifact digest. A receipt's
`requested_window_sha256` binds the actual artifact digest, and the associated
transport request witness must bind that same actual digest.

The complete expected artifact is mandatory. Its plan, slot, index, source, city,
query, boundary semantics, interval start, and interval end must equal the
corresponding plan and slot fields exactly. The slot's expected interval fields are
therefore cached derivations of the digest-bound artifact, not a second authority.

The actual artifact always retains its intended `plan_id`, `slot_id`, and
`slot_index`. Consequently, an incorrect or late request can still be assigned to the
slot it was intended to satisfy while its interval mismatch remains explicit. Slot
assignment is never guessed from attempt time: overlapping and delayed attempts make
time-only assignment ambiguous.

Every receipt must match the plan's ledger, source, city, source-registration, query,
and cadence identity exactly, and its actual requested-window artifact must match the
same plan identity and one materialized slot. This digest-bound mapping is the only
slot assignment authority.

The window is a study request declaration. Its continuity does not prove that an
upstream source obeyed the window. For an active-snapshot source such as the proposed
511NY event feed, the locally associated observation interval must not be described as
a historical filter executed by the source.

The repository implements this mapping in the bounded metadata-only in-memory
artifact-index codec at `d31b505`. Its public requested-window v0.1 loader preserves
and revalidates one exact canonical complete file and exposes its complete-file
SHA-256; it does not by itself establish plan or slot membership, source-specific
request semantics, transmission, or execution. The
v0.2 metadata-only receipt/transport bridge replays factory provenance, canonical
bytes, the receipt's complete transport-manifest-file digest, and every shared
receipt/transport metadata field. It intentionally accepts no raw-response or
parser-input bundle. Equality of the declared raw-response digest and byte count
does not supply its preimage, and the canonical parser-input declaration inside the
transport manifest does not supply that preimage. The bridge therefore does not
prove source authenticity, source-specific transformation correctness, or schema
truth. The existing full bridge additionally requires both exact byte bundles, but
still does not establish source authenticity or semantic truth.

The artifact-index builder composes those lower-layer checks with complete plan-to-
cut replay and the exact supplied segment corpus. It derives receipt order from the
replayed global receipt positions rather than caller map enumeration, enforces exact
plan/slot/source identity, and emits the canonical nine-field record set described
below. Its standalone loader additionally requires slot identities to be unique in
both directions: one slot index cannot carry multiple slot IDs, and one slot ID
cannot map to multiple slot indexes.

For every indexed transport manifest, the implemented bounded artifact-index builder
and validator require its `retry_policy_sha256` to equal the cadence plan's
`retry_policy_sha256`. Equality is checked for each transport, not inferred from one
representative receipt, one segment, or the common schema version. The exact
plan-bound retry-policy preimage remains a separate required semantic artifact.

An actual requested window whose start or end regresses relative to the preceding
actual window remains retained evidence. The artifact index records its exact bytes
and receipt association without rejecting or relabelling that temporal deviation.
The later outcome layer remains blocked until the versioned temporal-regression
states described below exist.

### 4.1 Canonical artifact index

Set digests are not constructed from an unordered in-memory set. One exact canonical
artifact-index JSONL maps every slot and receipt to its supplied bytes. Each record
contains exactly:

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

`artifact_role` is `EXPECTED_REQUESTED_WINDOW`, `ACTUAL_REQUESTED_WINDOW`, or
`TRANSPORT_MANIFEST`. Every slot has exactly one expected-window record, for which
attempt sequence and receipt body digest are null. Every retained receipt has exactly
one actual-window record and one transport-manifest record; both carry its within-slot
attempt sequence and receipt body digest. The expected record digest must equal the
planned slot binding. The two receipt-level digests must equal the corresponding
receipt fields, and the complete artifact bytes must reproduce both digest and byte
count.

Records are sorted uniquely by `(slot_index, artifact_role_order,
attempt_sequence_within_slot, receipt_body_sha256)`, where the fixed role order is
expected window = 0, actual window = 1, and transport manifest = 2; null sorts before
any integer or digest. The exact record count is `slot_count + 2 * receipt_count`.
Duplicate mapping keys, missing mappings, orphan mappings, and mappings to
the wrong plan or slot are invalid. Identical artifact bytes may be referenced by
different legitimate mapping keys and are not silently deduplicated. The
reconciliation manifest binds the exact LF-terminated index bytes, byte count,
record count, and SHA-256 digest.

The structural maxima are not a promise that every conforming input can be held in
memory by the implemented bounded local codec. In particular, the transport-
manifest cap permits as many as 200,000 manifests of 16 MiB each
(`200,000 * 16 MiB ~= 3.05 TiB`) in aggregate,
before counting requested-window files, receipts, segments, indexes, and validation
state. A runtime memory, temporary-storage, or process budget is operational resource
state, not a structural property of otherwise valid evidence. The implemented budget
is a deterministic serialized-residency measure over canonical expected-window,
actual-window, transport-manifest, and index bytes held by this codec; it is not a
platform-independent process-RSS bound and excludes Python object overhead, the
already caller-resident plan/cut/segment corpus, and lower-layer replay objects. When
the observed lower bound exceeds the selected budget, the codec raises
`FH1CadenceArtifactIndexStreamingRequired`. That condition leaves structural validity
unknown: a streaming replay may still reject the evidence. It must not be reported as
either structural validity or structural invalidity.

The path-based streaming writer is implemented at commit `be03792`. It validates one
bounded evidence file at a time, enforces the complete segment-chain and receipt-
artifact bridges, and externally sorts canonical records under a fixed record-byte
budget and bounded merge fan-in. Its aggregate receipt and segment-byte limits,
canonical key order, uniqueness, completeness, exact counts, artifact digests, and
per-transport plan retry-policy equality reproduce the bounded codec. Empty and
non-empty corpora are supported, and the same supplied corpus must produce byte-
identical JSONL in both resource modes.

Publication uses an exclusively created temporary file in the destination directory,
binary file descriptors, file synchronization, streaming structural readback,
non-overwriting same-filesystem hard-link publication, directory synchronization
where supported, removal of the exact temporary identity, and a final link-count-one
streaming readback. Existing same and different targets both remain publication
conflicts and are never replaced. Scratch cleanup is restricted to identities
registered by the invocation and stops if the pinned directory or membership changes.

These controls have a cooperative local-filesystem namespace boundary. Portable
path-based removal, especially on Windows, cannot guarantee against a separate
same-account process replacing a checked path immediately before removal. POSIX
directory-descriptor-relative cleanup and a frozen restart policy for an interrupted
two-link generation remain future hardening. Windows directory synchronization is
best effort. The sort budget covers retained canonical index-record bytes, not
platform-independent process RSS; exact lower-layer replay still retains one complete
bounded segment JSONL at a time. A resource or durability failure leaves validity
unknown and is not evidence invalidity. The writer still supplies no external anchor,
raw-response or parser-input preimage, source-specific semantic validation, slot
outcome, reconciliation manifest, or scientific qualification.

## 5. Slot-outcome record

Each canonical outcome contains:

```text
schema_version
reconciliation_id
plan_manifest_file_sha256
slot_id
slot_index
planned_slot_file_sha256
slot_disposition
slot_outcome
attempt_count
attempts
receipt_status_counts
expected_requested_window_file_sha256
actual_window_match
actual_previous_window_relation
window_relation_assessment
outcome_body_sha256
```

Every attempt item contains:

```text
attempt_sequence_within_slot
receipt_schema_version
receipt_body_sha256
global_receipt_position
segment_index
segment_position
receipt_status
started_at
completed_at
retrieved_at
ledger_observed_at
start_timing_class
start_delta_microseconds
completion_timing_class
actual_requested_window_file_sha256
transport_manifest_file_sha256
exchange_count
retry_edge_count
```

These fields and all counts are derived from the plan, window artifact, receipt,
segment manifest, and transport manifest. Caller-supplied classifications are not
authoritative.

Each outcome's `receipt_status_counts` has the exact eight-state key set and sums to
`attempt_count`; every value is zero when the slot has no receipt. Outcome records
are sorted by contiguous `slot_index`, and their exact full-file hashes define the
manifest's first and tail outcome fields.

Within each slot, `attempt_sequence_within_slot` is the zero-based rank of the
receipt's `global_receipt_position` in ascending order. Neither input enumeration nor
possibly overlapping start, completion, retrieval, or observation clocks may change
that rank. The artifact index uses the same rank. Reordering supplied maps while
holding the anchored corpus fixed must therefore reproduce identical outcome and
artifact-index bytes.

`slot_outcome` is one of:

- `ONE_RECORDED_ATTEMPT`;
- `MULTIPLE_RECORDED_ATTEMPTS`;
- `NO_RECORDED_ATTEMPT`;
- `PREDECLARED_SUSPENSION`; or
- `UNEXPECTED_ATTEMPT_DURING_SUSPENSION`.

`start_timing_class` is `ON_TIME`, `EARLY`, or `LATE`.
Starts from `earliest_start_at` through `latest_on_time_start_at`, inclusive, are on
time; one microsecond outside either boundary is early or late.
`start_delta_microseconds` is the signed exact integer
`started_at - due_at` in microseconds. `completion_timing_class` is `ON_TIME` when
`completed_at <= completion_deadline_at`, including equality, and `LATE` otherwise.
An outcome with no attempt has no attempt-level timing item. Timing class does not
replace acquisition status: an attempt may simultaneously be `LATE` and `OUTAGE`.

## 6. Outcome matrix

| Planned disposition | Receipts | Derived slot outcome | Interpretation |
|---|---:|---|---|
| `DUE` | 1 | `ONE_RECORDED_ATTEMPT` | One retained attempt; its receipt status remains separate. |
| `DUE` | 0 | `NO_RECORDED_ATTEMPT` | No receipt in the supplied anchored corpus; not proof that no request was sent. |
| `DUE` | >1 | `MULTIPLE_RECORDED_ATTEMPTS` | All attempts retained; planned cardinality was violated. |
| `PREDECLARED_SUSPENSION` | 0 | `PREDECLARED_SUSPENSION` | Planned absence; neither outage nor zero result. |
| `PREDECLARED_SUSPENSION` | >=1 | `UNEXPECTED_ATTEMPT_DURING_SUSPENSION` | Attempts retained and suspension violation reported. |

An outage exists only when a receipt's acquisition state is `OUTAGE`. A due slot with
no receipt is never relabelled as an outage. `SUCCESS_ZERO` remains only a zero-row
source-query result and does not imply zero road incidents, zero supply losses, or zero
traffic cascades. Retry edges change neither slot nor receipt counts.

## 7. Window reconciliation

Three orthogonal classifications are retained: expected-window equality, the raw
relation between adjacent actual windows, and the comparison of that raw relation
with the frozen plan.

`actual_window_match` is one of:

- `EXACT`;
- `MISMATCH`;
- `NOT_EVALUABLE_NO_ATTEMPT`; or
- `NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS`.

Let `u[i]` be the number of distinct actual requested-window digests among receipts
assigned to slot `i`. `actual_window_match` is no-attempt when `u[i] = 0`, exact or
mismatch by byte-bound interval comparison when `u[i] = 1`, and multiple-distinct
when `u[i] > 1`. Multiple receipts that bind one identical window therefore remain a
multiple-attempt deviation but do not make window equality ambiguous.

Relations compare adjacent slot indexes, not adjacent retained receipts. Skipping a
missing slot and comparing the receipts on either side would conceal the missed
obligation. An expected overlap is conforming only when the actual boundaries and
overlap duration agree exactly. Multiple attempts with distinct actual windows are
reported as non-evaluable; no attempt is selected after observing its response.

`actual_previous_window_relation` is mechanically derived and is one of:

- `GENESIS`;
- `CONTIGUOUS`;
- `GAP`;
- `OVERLAP`;
- `NOT_EVALUABLE_NO_ATTEMPT`;
- `NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT`; or
- `NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS`.

The raw relation uses one exhaustive precedence table. If `u[i] = 0`, it is
`NOT_EVALUABLE_NO_ATTEMPT`; if `u[i] > 1`, it is
`NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS`. Otherwise, slot zero is `GENESIS`. For a
later slot with `u[i] = 1`, previous `u[i-1] = 0` gives
`NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT`, previous `u[i-1] > 1` gives
`NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS`, and previous `u[i-1] = 1` permits the
boundary derivation: equal previous end and current start is contiguous, a smaller
previous end is a gap, and a larger previous end is an overlap. Current-slot
cardinality is evaluated before previous-slot cardinality, so combined missing and
multiple cases cannot match two classes. A predeclared suspension never turns a
missing actual window into an observed gap.

This frozen v0.1 table does not distinguish an observed actual window whose start or
end regresses from the preceding actual window. Such supplied evidence must not be
structurally rejected, because it is an observed deviation rather than an invalid
plan. It also must not be silently described as an ordinary overlap when the windows
do not overlap in the forward direction. A versioned successor
plan/outcome/reconciliation tuple must add explicit temporal-regression relation and
assessment states before the slot-outcome layer is implemented. The current local
plan codec does not elevate this incomplete downstream enumeration.

Implementation-status update, 2026-09-02: commit `6d590e5` adds only the standalone
v0.2 adjacent actual-window classifier specified by the versioned delta in
`fh1_cadence_slot_reconciliation_v0.2.md`. It does not implement a v0.2 plan,
slot-outcome corpus, reconciliation ID, reconciliation manifest, or anchor validator,
and it does not amend or reinterpret this frozen v0.1 relation table.

`window_relation_assessment` is one of:

- `AS_PLANNED_GENESIS`;
- `GENESIS_WINDOW_BOUNDARY_MISMATCH`;
- `AS_PLANNED_CONTIGUOUS`;
- `AS_PLANNED_EXPECTED_OVERLAP`;
- `UNEXPECTED_CONTIGUITY`;
- `UNEXPECTED_GAP`;
- `UNEXPECTED_OVERLAP`;
- `WINDOW_BOUNDARY_MISMATCH_WITH_SAME_RELATION`;
- `NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION`;
- `NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION`;
- `NOT_EVALUABLE_NO_ATTEMPT`;
- `NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT`; or
- `NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS`.

An as-planned assessment requires the actual window boundary or boundaries and, when
applicable, overlap duration to equal the frozen expected values exactly. A
raw relation with the planned category but different boundaries is a boundary
mismatch. A different raw category is the corresponding unexpected relation.
Non-evaluable raw relations map to the same non-evaluable assessment; the planned
suspension is the only exception. A suspended current slot with no attempt maps to
`NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION`; a current slot with one unique window
whose immediately preceding suspended slot has no attempt maps to
`NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION`. These two planned absences are not
window deviations. For a due current slot, no attempt remains
`NOT_EVALUABLE_NO_ATTEMPT` and is already a slot-outcome deviation; a missing adjacent
due attempt remains `NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT` but does not add a second
window deviation. Evaluable `MISMATCH`, genesis or same-relation boundary mismatch,
and any unexpected contiguity, gap, or overlap are window deviations. Multiple
distinct windows remain non-evaluable and are already a multiple-attempt deviation.

## 8. Reconciliation manifest

The canonical reconciliation manifest binds:

```text
schema_version
reconciliation_id
plan_manifest_file_sha256
slots_jsonl_sha256
receipt_schema_version
segment_manifest_schema_version
corpus_cut_manifest_schema_version
segment_manifest_index_schema_version
receipt_corpus_cut_manifest_file_sha256
requested_window_artifact_schema_version
transport_manifest_schema_version
artifact_index_schema_version
slot_outcome_schema_version
reconciliation_manifest_schema_version
anchor_validation_report_schema_version
first_segment_manifest_file_sha256
tail_segment_manifest_file_sha256
segment_count
first_global_receipt_position
last_global_receipt_position
receipt_count
artifact_index_record_count
artifact_index_jsonl_byte_count
artifact_index_jsonl_sha256
anchor_validation_policy_sha256
plan_anchor_status
plan_anchor_validation_report_file_sha256
corpus_cut_anchor_status
corpus_cut_anchor_validation_report_file_sha256
slot_outcome_count
outcomes_jsonl_byte_count
outcomes_jsonl_sha256
first_outcome_file_sha256
tail_outcome_file_sha256
slot_outcome_counts
receipt_status_counts
timing_counts
window_relation_counts
retry_edge_count
cadence_conformance
evidence_ready_at
reconciliation_manifest_body_sha256
```

`reconciliation_id` is the lowercase SHA-256 of the canonical JSON-plus-LF bytes of
one exact object:

```text
schema_version = FH1-CADENCE-RECONCILIATION-ID-v0.1
plan_manifest_file_sha256
receipt_corpus_cut_manifest_file_sha256
artifact_index_jsonl_sha256
anchor_validation_policy_sha256
plan_anchor_validation_report_file_sha256
corpus_cut_anchor_validation_report_file_sha256
```

Both report keys remain present and null when their report is not supplied. This
domain-separated object has no other keys. The identifier is not caller
selected and contains no wall-clock execution time. `evidence_ready_at` is the
maximum of the corpus cut time and every supplied report's validation time; it
records the latest evidence timestamp, not when a replay happened. Fixed input bytes
therefore reproduce the same reconciliation ID, outcome bytes, manifest body, and
self-hash regardless of map enumeration or replay time.

The canonical corpus-cut manifest contains exactly:

```text
schema_version
plan_id
plan_manifest_file_sha256
ledger_id
source_id
city_id
source_registration_sha256
query_sha256
poll_interval_sha256
receipt_schema_version
segment_manifest_schema_version
transport_manifest_schema_version
segment_manifest_index_schema_version
corpus_cut_at
segment_count
receipt_count
first_segment_manifest_file_sha256
tail_segment_manifest_file_sha256
first_global_receipt_position
last_global_receipt_position
segment_manifest_index_jsonl_byte_count
segment_manifest_index_jsonl_sha256
corpus_cut_manifest_body_sha256
```

`receipt_count = 0` if and only if segment count is zero,
the ordered index is empty, and all four segment/global-position endpoints are null.
For a non-empty corpus, segment count and receipt count are positive exact integers;
both segment digests and both global positions are non-null, the first position is
zero, the last is `receipt_count - 1`, and every field
must reproduce the validated ordered
segment chain. `corpus_cut_at` is the collector's declared cut time; only the external
anchor report below can elevate it beyond a local declaration.
For a non-empty corpus, the validated tail receipt's `ledger_observed_at` must not be
later than `corpus_cut_at`; monotone ledger-observation clocks then place every
retained receipt within the declared cut. A later receipt cannot be hidden behind an
earlier cut time.

The exact segment-manifest-index JSONL has one record per segment containing exactly
`schema_version`, `segment_index`, `segment_manifest_file_sha256`,
`segment_jsonl_byte_count`, `segment_jsonl_sha256`,
`first_global_receipt_position`, `last_global_receipt_position`, and `receipt_count`.
Records are in
strict contiguous segment-index order from zero, with no caller-selected ordering.
The first supported index schema is
`FH1-CORPUS-CUT-SEGMENT-INDEX-v0.1`; its empty canonical byte string represents zero
segments.

Aggregate objects have exact complete key sets. `slot_outcome_counts` contains all
five slot outcomes and sums to slot count. `receipt_status_counts` contains all eight
receipt states and sums to receipt count. `timing_counts` is exactly a nested object:

```text
start: EARLY, ON_TIME, LATE
completion: ON_TIME, LATE
```

Every listed key is always present with an exact non-negative integer; each nested
object sums independently to receipt count. `window_relation_counts` contains every
Section 7 assessment and sums to slot count. When receipt count is zero, all
receipt-status and timing counts and `retry_edge_count` are zero, while slot-outcome
and window-relation counts still describe every planned slot.

Structural invalidity and evidence incompleteness are distinct. A non-canonical or
missing mandatory file, unsupported schema pair, malformed mapping, duplicate or
unassigned receipt, absent required artifact-index entry, digest disagreement, or
failure to reproduce the expected corpus tail is rejected and emits no
reconciliation manifest. Actual-window and transport artifacts are mandatory once a
receipt exists, but are not invented for a zero-attempt slot. The expected-window
artifact is mandatory for every slot.

Here, structural digest disagreement means that supplied bytes do not reproduce the
digest that purports to identify those same bytes, or that an internal self-hash
fails. A well-formed anchor report whose role, subject digest, policy digest, times,
provider, token, or validation result does not satisfy the expected anchor predicate
is not structurally reinterpreted or rejected as a different report; it derives
`SUPPLIED_NOT_VALIDATED` and hence `INCOMPLETE_EVIDENCE`.

For otherwise structurally valid supplied bytes, `plan_anchor_status` and
`corpus_cut_anchor_status` are each `VALIDATED_EXTERNAL_ANCHOR`, `NOT_SUPPLIED`, or
`SUPPLIED_NOT_VALIDATED`. A validation-report digest is null exactly for
`NOT_SUPPLIED`; otherwise it binds the exact canonical validator report, whose
validation method is frozen by `anchor_validation_policy_sha256`. These statuses and
digests are mechanically derived from supplied reports, not accepted as caller
classifications. This contract binds the reports but does not itself confer trust on
an external timestamping or retention service.

The canonical anchor-validation report schema frozen by the plan contains exactly:

```text
schema_version
anchor_role
subject_file_sha256
anchor_validation_policy_sha256
anchor_provider_id
anchor_token_sha256
anchored_at
corpus_cut_at
validator_sha256
validated_at
validation_result
failure_detail_sha256
anchor_report_body_sha256
```

`anchor_role` is `PLAN_MANIFEST` or `RECEIPT_CORPUS_CUT` and
`validation_result` is `VALID`, `INVALID`, or `UNVERIFIABLE`. A plan report binds the
exact plan-manifest digest, has null `corpus_cut_at`, matches the plan-frozen policy,
and is validated only when `VALID`, `declared_frozen_at <= anchored_at`, and
`anchored_at` strictly predates the first slot's earliest start. A corpus-cut report
binds the exact corpus-cut-manifest digest,
repeats that manifest's `corpus_cut_at`, matches the frozen policy, and is validated
only when `VALID`, the reported cut is at or after the final slot's completion
deadline, and the anchor token cryptographically binds the subject and cut under the
registered validator. It additionally requires
`corpus_cut_at <= anchored_at <= validated_at`. For a plan report, `validated_at` may
not predate `anchored_at`. For either role, the failure digest is null exactly for
`VALID`, and the report self-hash and complete
bytes must validate. `VALIDATED_EXTERNAL_ANCHOR` is derived only from this predicate;
any well-formed supplied report that fails it is `SUPPLIED_NOT_VALIDATED`.
The exact policy, anchor-token, and non-null report bytes are mandatory supplied
artifacts whose digests must reproduce these bindings.

`cadence_conformance` is `CONFORMING`, `NONCONFORMING`, or
`INCOMPLETE_EVIDENCE`, with one fixed precedence rule:

1. either anchor status not being `VALIDATED_EXTERNAL_ANCHOR` yields
   `INCOMPLETE_EVIDENCE`, even if a visible plan deviation also exists;
2. otherwise, any missing due attempt, early/late start, late completion, repeated
   attempt, suspension violation, or window deviation yields `NONCONFORMING`; and
3. only complete evidence with no such deviation yields `CONFORMING`.

Visible deviations remain in their outcome records when incompleteness has
precedence. This is the exhaustive v0.1 meaning of `INCOMPLETE_EVIDENCE`; malformed,
missing, incompatible, or inconsistently mapped mandatory bytes are never converted
into a valid incomplete record.

An on-time `OUTAGE` can be cadence-conforming while still representing missing source
data. Cadence conformance is not traffic-event coverage, source availability, or sample
eligibility.

## 9. What a successful replay can and cannot establish

Given a plan independently anchored before its first slot, a receipt corpus with an
independently retained corpus cut at or after the final completion deadline, and
every bound window and transport artifact,
replay can establish within those supplied bytes:

- exactly one outcome per planned slot;
- exactly one slot assignment per retained receipt;
- which due slots have no recorded receipt;
- early, on-time, late, repeated, suspended, or outage attempts;
- exact requested-window matches, gaps, and overlaps; and
- retry counts that remain inside their original attempts.

It cannot establish:

- when an unanchored plan was actually created;
- that `NO_RECORDED_ATTEMPT` means no request was sent;
- that the source honoured a requested window;
- that adjacent windows completely enumerate source events;
- that no event occurred during outage or suspension;
- that local or source clocks are synchronized;
- source schema, pagination, decoding, or row truth without source-specific replay;
- absence of whole-corpus rollback without an independently retained corpus-cut
  anchor; or
- event uniqueness, eligibility, outcome truth, or scientific sample membership.

## 10. Required adversarial verification

Implementation must reject non-canonical or oversized files, duplicate keys,
non-finite values, Boolean integer impersonation, invalid UTC values, unknown fields or
states, slot deletion/reordering/duplication, predecessor or tail mismatch, identity or
cadence drift, malformed suspension fields, an illegal expected gap or overlap
encoding in the frozen plan, window hashes that differ from their exact canonical
preimages, unsupported or mixed
receipt/segment schema combinations, and an artifact index with non-canonical order,
duplicate keys, absent entries, orphan entries, or byte-count/digest disagreement.
An actual gap, overlap, overlap-duration mismatch, or boundary mismatch is retained
in a valid `NONCONFORMING` outcome and is never rejected merely because it departs
from the plan.

Receipt reconciliation must reject an absent window artifact, cross-plan or absent
slot reference, receipt/hash disagreement, one receipt assigned twice, one retained
receipt not assigned, duplicate global position, an incomplete corpus relative to the
bound corpus-cut manifest, or caller counts/classifications that differ from mechanical
derivation. Multiple receipts for one slot must remain a multiple-attempt deviation.

Boundary tests include the exact early/on-time/late microseconds; on-time outage;
missing due attempt; suspension with and without an unexpected attempt; every receipt
status; repeated attempts with identical and distinct windows; exact continuity and
expected overlap; overlap duration off by one microsecond; unexpected gap/overlap;
and a missing adjacent slot that remains non-evaluable rather than being bridged.
They also include signed start deltas at `-1`, `0`, and `+1` microsecond relative to
the due time; completion exactly at and one microsecond after the deadline; and
permuted input mappings that must reproduce the same within-slot ranks and bytes.
They include an all-zero-receipt plan with null corpus endpoints and complete zero
count objects, plus a corpus cut before the final completion deadline followed by a
later reconciliation; the latter remains `INCOMPLETE_EVIDENCE` and cannot use the
late computation time as a substitute for observation coverage.

Expected-window tests additionally include start regression, end regression, a
wholly reversed non-overlap, same-start expansion, same-end strict suffix, exact
repeat, one-microsecond true overlap, and coherently re-signed false-overlap records.
Actual-window temporal regression remains retained input and blocks implementation
of the frozen v0.1 outcome layer until the versioned states described in Section 7
are defined.

The implementation must preserve a valid nonconforming record. It fails closed on
incomplete evidence and never converts cadence success, `SUCCESS_ZERO`, or continuous
requested windows into a claim of complete traffic-event ascertainment.
