# F-H1 bounded cadence-slot reconciliation v0.2 — temporal-relation delta

> **Status:** prospective versioned delta; the pure temporal-relation classifier,
> homogeneous v0.2 cadence-plan wrapper, and bounded bridge from a v0.2 plan to the
> frozen v0.1 artifact index are implemented. A path-based v0.2 streaming bridge to
> the frozen v0.1 atomic writer and the bounded v0.2 reconciliation-identity
> derivation are also implemented, together with bounded mechanical v0.2 slot
> outcomes and the no-anchor v0.2 reconciliation manifest. Policy-specific external-
> anchor validation is not implemented.
> **Document class:** internal reproducibility record; not submission material.
> **Scientific authority:** none. No qualifying urban road-traffic collection,
> traffic-signal-control experiment, traffic-system-resilience result, simulation,
> PINN evaluation, predictive inference, or causal conclusion is established here.

## 1. Scope and inheritance

This document is the normative v0.2 delta to
`fh1_cadence_slot_reconciliation_v0.1.md`. It does not copy or amend the complete
v0.1 contract. Unless this delta explicitly replaces a rule, v0.2 inherits the v0.1
definitions for canonical JSON-plus-LF encoding, exact types, canonical UTC clocks,
half-open intervals, count and byte bounds, digest domains, plan/slot assignment,
receipt ordering, artifact-index ordering, timing classes, suspension semantics,
anchor-status precedence, evidence incompleteness, and scientific-claim limits.

For v0.2, the final v0.1 phrase “fails closed on incomplete evidence” retains the
normative Section 8 distinction: structurally valid evidence with either anchor not
validated may emit a manifest only as `INCOMPLETE_EVIDENCE`; it cannot be promoted
to `CONFORMING`, `NONCONFORMING`, or a scientific conclusion. Malformed, missing,
incompatible, or inconsistently mapped mandatory local evidence emits no manifest.

The sole semantic change is an exhaustive successor vocabulary for a valid observed
actual requested window whose start, end, or both endpoints regress relative to the
unique actual window of the immediately preceding slot. Such evidence remains an
evaluable cadence deviation. It is neither structural invalidity nor an ordinary
forward overlap.

The frozen v0.1 protocol remains unchanged. A v0.1 outcome or reconciliation must
continue to use only the v0.1 state vocabulary and cannot silently acquire the v0.2
states defined here.

## 2. Homogeneous version tuple

The v0.2 reconciliation path freezes the following exact schema tuple:

| Layer | Exact schema version |
|---|---|
| cadence plan manifest | `FH1-CADENCE-PLAN-MANIFEST-v0.2` |
| planned slot | `FH1-CADENCE-PLANNED-SLOT-v0.1` |
| requested-window artifact | `FH1-REQUESTED-WINDOW-v0.1` |
| cadence artifact index | `FH1-CADENCE-ARTIFACT-INDEX-v0.1` |
| cadence slot outcome | `FH1-CADENCE-SLOT-OUTCOME-v0.2` |
| cadence reconciliation manifest | `FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2` |
| cadence reconciliation ID preimage | `FH1-CADENCE-RECONCILIATION-ID-v0.2` |
| discovery-poll receipt | `FH1-DISCOVERY-POLL-RECEIPT-v0.2` |
| discovery-poll segment manifest | `FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.3` |
| receipt-corpus-cut manifest | `FH1-DISCOVERY-POLL-CORPUS-CUT-MANIFEST-v0.1` |
| corpus-cut segment index | `FH1-CORPUS-CUT-SEGMENT-INDEX-v0.1` |
| transport/page manifest | `FH1-TRANSPORT-PAGE-MANIFEST-v0.1` |
| external-anchor validation report | `FH1-EXTERNAL-ANCHOR-VALIDATION-REPORT-v0.1` |

The planned-slot, requested-window, artifact-index, receipt, segment, corpus-cut,
segment-index, transport, and anchor-report wire formats are reused without
reinterpretation. Their existing body hashes, complete-file hashes, JSONL hashes,
counts, ordering, and factory provenance remain mandatory. Reuse does not elevate
their authority or imply that their validators implement this v0.2 tuple.

The plan, outcome, reconciliation manifest, and reconciliation-ID versions form one
inseparable v0.2 group. A validator must reject every mixed combination, including a
v0.2 plan with a v0.1 outcome or reconciliation, a v0.1 plan with v0.2 states, or a
v0.2 manifest whose ID preimage uses the v0.1 domain marker. Versions are read from
validated canonical content, never inferred from filenames or caller labels.

No cross-version plan-lineage validator is currently specified or implemented. The
first operational v0.2 plan should therefore be a new genesis rather than naming a
v0.1 plan manifest as its predecessor. Until a separately frozen migration contract
exists, a v0.2 validator must not accept v0.1-to-v0.2 or v0.2-to-v0.1 predecessor
lineage. This restriction avoids treating a schema transition as an ordinary epoch
continuation and does not prove that an alternative or omitted genesis is absent.

## 3. Distinct actual-window state

Let `u[i]` be the number of distinct complete-file SHA-256 digests of actual
requested-window artifacts assigned to slot `i` by complete replay of the frozen
plan, corpus cut, segment corpus, receipts, and artifact index. Multiple receipts
that bind the same complete requested-window file leave `u[i] = 1`; receipt
multiplicity remains a separate slot-outcome deviation. Digest-distinct cardinality
is not computed from caller enumeration or interval text.

Window endpoints are available for temporal classification exactly when `u[i] = 1`.
Each such window is non-empty and half-open, `[start, end)`, with exact canonical UTC
boundaries. A zero-attempt or multiple-distinct state has no selected endpoints. No
attempt may be selected after observing its response to force an evaluable relation.

The v0.1 `actual_window_match` states and byte-exact comparison rules remain
unchanged. This delta changes only the adjacent actual-window relation and its
assessment when both adjacent slots have exactly one distinct actual window.

## 4. Ten-state adjacent relation

`actual_previous_window_relation` in a v0.2 slot outcome is exactly one of:

```text
GENESIS
CONTIGUOUS
GAP
OVERLAP
START_ENDPOINT_REGRESSION
END_ENDPOINT_REGRESSION
BOTH_ENDPOINTS_REGRESSION
NOT_EVALUABLE_NO_ATTEMPT
NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT
NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS
```

Classification compares adjacent slot indexes and uses the following exhaustive
precedence after all mandatory evidence has passed structural validation:

1. `u[i] = 0` yields `NOT_EVALUABLE_NO_ATTEMPT`.
2. `u[i] > 1` yields `NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS`.
3. Otherwise, slot zero yields `GENESIS` and has no preceding state.
4. For a later unique current window, `u[i-1] = 0` yields
   `NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT`.
5. For a later unique current window, `u[i-1] > 1` yields
   `NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS`.
6. With two unique windows, let `(s_p, e_p)` be the previous boundaries and
   `(s_c, e_c)` the current boundaries. If `s_c < s_p` and `e_c < e_p`, return
   `BOTH_ENDPOINTS_REGRESSION`.
7. Otherwise, if `s_c < s_p`, return `START_ENDPOINT_REGRESSION`.
8. Otherwise, if `e_c < e_p`, return `END_ENDPOINT_REGRESSION`.
9. Only when neither endpoint regresses, `e_p = s_c` is `CONTIGUOUS`,
   `e_p < s_c` is `GAP`, and `e_p > s_c` is `OVERLAP`.

Current-slot cardinality therefore precedes genesis and previous-slot cardinality.
Endpoint regression precedes ordinary adjacency. Equality of corresponding starts
or ends is not regression. Exact repeats, same-start expansion, same-end strict
suffix, and forward sliding overlap remain `OVERLAP`. A wholly backward,
non-overlapping current window is `BOTH_ENDPOINTS_REGRESSION`; it is not relabelled
as a forward gap.

Because intervals are half-open, equality of previous end and current start is
contiguous with zero intersection. Moving either side by one microsecond produces a
one-microsecond gap or overlap. These boundary rules are exact integer-microsecond
relations rather than floating-point duration comparisons.

## 5. Window-relation assessment delta

The v0.2 `window_relation_assessment` vocabulary inherits every v0.1 assessment and
adds exactly:

```text
UNEXPECTED_START_ENDPOINT_REGRESSION
UNEXPECTED_END_ENDPOINT_REGRESSION
UNEXPECTED_BOTH_ENDPOINTS_REGRESSION
```

The mapping is exact:

| Raw v0.2 relation | v0.2 assessment |
|---|---|
| `START_ENDPOINT_REGRESSION` | `UNEXPECTED_START_ENDPOINT_REGRESSION` |
| `END_ENDPOINT_REGRESSION` | `UNEXPECTED_END_ENDPOINT_REGRESSION` |
| `BOTH_ENDPOINTS_REGRESSION` | `UNEXPECTED_BOTH_ENDPOINTS_REGRESSION` |

Expected requested windows remain non-regressing and retain only the v0.1 planned
relations `GENESIS`, `CONTIGUOUS`, and `EXPECTED_OVERLAP`. Consequently, no endpoint
regression can be as planned. The three new assessments are evaluable window
deviations, not non-evaluable states.

All v0.1 assessment precedence otherwise remains unchanged. In particular, current
and immediately preceding predeclared suspensions retain their dedicated planned-
absence assessments; current no-attempt, missing adjacent attempt, and multiple
distinct windows retain their non-evaluable mappings; and a missing slot is never
skipped to compare windows on either side.

For structurally valid, completely mapped evidence, an observed endpoint regression
must be retained in the slot outcome. It must not cause structural rejection and
must not be discarded, repaired, or replaced with a selected attempt. When both
required anchors validate, any of the three regression assessments contributes a
window deviation and therefore yields `NONCONFORMING` under the inherited cadence-
conformance rule. If either anchor is not validated, `INCOMPLETE_EVIDENCE` retains
precedence while the visible regression remains recorded. Malformed, missing,
incompatible, or inconsistently mapped mandatory bytes still fail structurally and
emit no reconciliation manifest.

## 6. Versioned hashes and reconciliation identity

The v0.2 plan, outcome, and reconciliation artifacts retain the v0.1 distinction
between an internal `*_body_sha256`, a digest of a complete canonical `*_file`, and a
digest of complete canonical JSONL bytes. Changing only a schema marker requires
recomputing the artifact's canonical body hash and complete-file digest. A v0.1 body
hash or complete-file digest cannot be reused as a v0.2 value.

The v0.2 reconciliation ID is the lowercase SHA-256 of the canonical JSON-plus-LF
encoding of the same six binding fields used by v0.1, but with the exact domain
marker below:

```text
schema_version = FH1-CADENCE-RECONCILIATION-ID-v0.2
plan_manifest_file_sha256
receipt_corpus_cut_manifest_file_sha256
artifact_index_jsonl_sha256
anchor_validation_policy_sha256
plan_anchor_validation_report_file_sha256
corpus_cut_anchor_validation_report_file_sha256
```

Both report fields remain present and null when their report is not supplied. The
object has no additional keys. Because the v0.2 plan complete-file digest differs
from a v0.1 plan digest and the ID domain marker also differs, v0.1 and v0.2 IDs
cannot be interchangeable even when every reused lower-layer artifact is identical.
The v0.2 outcome JSONL and reconciliation manifest must be derived mechanically; no
caller-supplied regression classification or aggregate count is authoritative.

## 7. Present implementation boundary

Seven structural implementation increments are present:

1. Commit `6d590e5` implements the pure
   `classify_fh1_cadence_temporal_relation_v02` primitive and its immutable
   digest-distinct state input. It runs with `O(1)` additional storage, performs no
   I/O, and revalidates supplied state shape and canonical timestamps. It does not
   derive cardinalities or prove slot adjacency.
2. Commit `1d1a2c8` implements factory-issued construction, loading, and replay of
   `FH1-CADENCE-PLAN-MANIFEST-v0.2`. Each bundle retains the original v0.2 manifest
   lineage and a separately hashed, factory-issued v0.1 surrogate lineage used only
   to replay the unchanged plan semantics. At every lineage position, the original
   successor binds the preceding original v0.2 complete-file digest, while the
   surrogate successor binds the preceding surrogate v0.1 complete-file digest.
   Projection and reverse projection must be byte-exact. Genesis-to-v0.2 and
   v0.2-to-v0.2 are supported; v0.1/v0.2 predecessor mixing is not.
3. Commit `cff764f` implements a bounded bridge from an original v0.2 plan and its
   original cut-bound segment corpus to the unchanged
   `FH1-CADENCE-ARTIFACT-INDEX-v0.1` wire. The supplied cut must bind the complete
   original v0.2 plan file, never its body digest or the surrogate plan digest. A
   private v0.1 shadow cut is constructed solely for calling the public bounded
   v0.1 index codec; neither that shadow nor the surrogate is returned or promoted
   to external evidence.
4. The current
   `src/cascade_pinn/repro/fh1_cadence_artifact_index_streaming_v02_bridge.py`
   implementation provides the path-based
   `write_fh1_cadence_artifact_index_v02_bridge_atomic` adapter. It first validates
   the original v0.2 plan-to-cut binding, obtains the already replayed private v0.1
   plan surrogate, and uses the public corpus-cut plan-binding projection to
   construct a private shadow cut. The projection
   requires the cut's current binding to equal the complete original v0.2 plan-file
   digest, replaces it with the complete surrogate v0.1 plan-file digest, recomputes
   the cut body and complete-file digests, and preserves the exact segment-index
   bytes and every other manifest field. Body, surrogate, or caller-projected
   digests cannot replace the original binding.
5. Commit `c27626c` implements factory-issued construction, structural loading,
   mechanical derivation, and evidence validation of the exact seven-key
   `FH1-CADENCE-RECONCILIATION-ID-v0.2` preimage. Derivation first replays the
   complete bounded v0.2 artifact-index bridge, then binds the complete original
   v0.2 plan file, complete original corpus-cut manifest file, complete canonical
   artifact-index JSONL, and the plan's anchor-validation-policy digest. The two
   anchor-report fields are present and null. Non-null report inputs fail closed
   until a registered policy-specific validator exists. The loader validates only
   exact canonical encoding and digest syntax; it does not validate referenced
   evidence. To prevent a mixed evidence snapshot, original plan and cut canonical
   bytes are fully revalidated and compared before and after the bridge replay;
   identity bytes are constructed only from the immutable pre-replay snapshots and
   the validated index bytes. A v0.1 plan, surrogate plan digest, plan or cut body
   digest, private shadow cut, caller-supplied ID, or caller-supplied binding digest
   cannot enter derivation. Bounded replay exhaustion retains the exact streaming-
   required condition, and `MemoryError` is not normalized as structural invalidity.
6. Commit `981ec8b` implements factory-issued construction, structural loading, and
   complete evidence validation of canonical `FH1-CADENCE-SLOT-OUTCOME-v0.2` JSONL.
   It derives one outcome for every original v0.2 planned slot after mechanically
   deriving the reconciliation identity and replaying the exact original plan, cut,
   segment corpus, receipts, requested-window artifacts, transport manifests, and
   artifact-index mappings. Every attempt is ranked only by global receipt position;
   all five slot outcomes and eight acquisition states remain orthogonal to exact
   start and completion timing. Digest-distinct complete requested-window files feed
   the ten-state v0.2 temporal classifier, including all endpoint-regression states,
   and the sixteen-state assessment preserves current and previous suspension
   precedence without skipping missing slots. Structural loading recomputes every
   contradiction decidable from outcome-contained fields, including complete global
   and segment position replay, nondecreasing frozen receipt clocks, uniform-cadence
   and timing-parameter integer satisfiability, and timestamp headroom. Evidence
   validation reconstructs the complete outcome corpus and requires byte equality.
   Per-record, corpus, and serialized-residency bounds yield an explicit streaming-
   required resource condition rather than a validity conclusion. The implementation
   does not construct a reconciliation manifest, validate an external anchor, or
   establish cadence conformance.
   Follow-up commit `71307ee` corrects the serialized-residency lower bound to include
   the largest simultaneous canonical outcome record. Standalone parsing and
   construction require `2N + Rmax` bytes for an `N`-byte JSONL corpus. During
   evidence validation, retained supplied bytes of length `N` plus regenerated bytes
   of length `M` require `N + 2M + Rmax_generated`; the initial supplied parse
   independently requires `2N + Rmax_supplied`. Framing, record-count, and per-record
   caps precede resource classification, LF offsets are scanned without record
   copies, and final comparison uses the already validated original supplied bytes
   rather than reparsing a supplied factory artifact. Streaming-required and
   `MemoryError` conditions retain their resource meaning.
7. Commit `15c9022` implements factory-issued construction, structural loading, and
   complete evidence validation of canonical
   `FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2`. The current builder accepts only absent
   anchor reports, derives one manifest from the exact original v0.2 plan, corpus
   cut, frozen v0.1 artifact index, and mechanically generated v0.2 outcomes, and
   therefore emits `INCOMPLETE_EVIDENCE` while retaining every local cadence
   deviation in the outcomes and aggregate fields. It binds all 42 frozen manifest
   fields, the exact seven-key v0.2 reconciliation identity, complete-file and JSONL
   digests, endpoint and extent summaries, all five slot outcomes, all eight receipt
   statuses, both timing partitions, all sixteen window-relation assessments, retry
   edges, and `evidence_ready_at = corpus_cut_at` when no reports exist. Structural
   loading verifies canonical encoding, self-hash, identity, status/report
   precedence, count and byte feasibility, segment capacity, and the exact linear
   realizability of the joint slot/window aggregates. Loading future non-null anchor
   syntax does not validate a report or referenced evidence. Complete validation
   rebuilds the supplied outcomes and manifest and requires both exact byte strings.
   The returned bundle seals the issued manifest and outcome bytes separately, and
   all public properties recheck both seals and their aggregate binding. Evidence is
   snapshotted before outcome replay, after outcome replay, and after manifest
   derivation; any valid replacement during either interval is rejected. Lower-
   layer streaming-required and `MemoryError` conditions retain their resource
   meaning.

After the original and private bindings are revalidated, the streaming adapter
passes the supplied segment-evidence paths, receipt-artifact paths, output path,
scratch directory, sort budget, merge fan-in, and I/O chunk bound unchanged to the
frozen v0.1 atomic writer. That writer retains authority for regular-file and
symbolic-link checks, path aliases, complete segment and receipt-artifact replay,
external sorting, strict streaming readback, temporary-file cleanup, durability,
and create-once non-overwriting publication. The adapter returns only the v0.1
content summary of record count, JSONL byte count, and JSONL SHA-256. It exposes
neither the surrogate nor the shadow cut and introduces no v0.2 artifact-index wire.

Exact-type violations remain type errors. Structural failures in the original-v0.2
to private-v0.1 projection use
`FH1CadenceArtifactIndexStreamingV02BridgeError`. Once delegation begins,
`FH1CadenceArtifactIndexStreamingV01Error`,
`FH1CadenceArtifactIndexStreamingResourceError`, and
`FH1CadenceArtifactIndexPublicationConflict` pass through without normalization. In
particular, local I/O, bounded-resource, durability, cleanup, or ambiguous post-
publication state remains a streaming resource error; an existing create-once
target remains a publication conflict, including its
same/different/unclassifiable target state. These categories do not establish or
negate evidence validity beyond their declared local structural meaning. The v0.1
writer's cooperative local-namespace boundary and best-effort Windows directory
synchronization boundary remain unchanged.

The six relevant structural-pilot records are
`docs/audits/fh1_cadence_plan_v02_structural_pilot_2026-09-02.md`,
`docs/audits/fh1_cadence_artifact_index_v02_bridge_structural_pilot_2026-09-02.md`,
`docs/audits/fh1_cadence_artifact_index_streaming_v02_bridge_structural_pilot_2026-09-02.md`,
`docs/audits/fh1_cadence_reconciliation_identity_v02_structural_pilot_2026-09-02.md`,
`docs/audits/fh1_cadence_slot_outcome_v02_structural_pilot_2026-09-02.md`, and
`docs/audits/fh1_cadence_reconciliation_manifest_v02_structural_pilot_2026-09-02.md`.
They record implementation and verification details, not scientific findings.

The repository does **not** yet implement:

1. the policy-specific external-anchor validator required by either version; or
2. any cross-version plan-lineage or migration validator.

The existing v0.1 planned-slot, requested-window, corpus-cut, receipt, segment,
transport, artifact-index, and streaming-writer codecs retain their declared scopes.
The explicit v0.2 wrapper, classifier, adapters, identity, slot-outcome, and
reconciliation-manifest implementation do not reinterpret those frozen bytes or
modify the v0.1 writer.
These implemented increments complete only the locally replayable, no-anchor
structural portion of the v0.2 tuple. They do not validate an external anchor or
establish source-specific traffic semantics. With both anchor reports absent, the
manifest is necessarily `INCOMPLETE_EVIDENCE`; it is not an anchored cadence-
conformance result. A non-null report input remains unsupported and fails before
manifest issuance. Structurally invalid mandatory evidence likewise emits neither
an outcome corpus nor a reconciliation manifest.

## 8. Scientific and submission boundary

Passing the temporal classifier proves only one deterministic relation among
caller-supplied, structurally valid interval states. It does not prove source
authenticity, request transmission, source-side interval execution, source schema or
pagination truth, independent retention, complete traffic-event ascertainment,
eligibility of an urban road disruption, traffic-signal-control-system resilience,
PINN skill, generalization across city road networks, or a causal effect.

Likewise, successful bounded replay or path-based atomic publication proves only
that supplied local plan, cut, path evidence, and frozen index bytes satisfied their
declared structural contracts at that invocation. Local create-once publication is
not an independent timestamp or external anchor and does not establish source
authenticity, requested-interval execution, event completeness, or scientific
qualification.

All version identifiers, compatibility checks, implementation-stage labels,
execution records, verification counts, checksum references, and internal approval
language belong only to the reproducibility archive. They must not enter the main
manuscript or Supplementary Information; any future submission must use the
professional scientific language of urban road-traffic networks, traffic signal
control, traffic-system simulation, resilience under extreme events, and
physics-informed modelling.
