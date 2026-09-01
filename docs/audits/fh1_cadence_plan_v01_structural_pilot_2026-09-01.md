# F-H1 bounded cadence plan v0.1 structural pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `73d53ef` (the `ced4a1e` plan codec plus
> the expected-window regression correction).
> **Final structural review:** P0 = 0; P1 = 0 within the declared bounded,
> offline plan-codec and plan-to-cut bridge scope.
> **Scientific authority:** none. This record does not establish when a plan
> existed, that a traffic-data request was transmitted, that a retained response
> came from the declared source, that road events were enumerated completely, or
> that any traffic-system hypothesis was tested.

## Scope and compatibility boundary

The candidate implementation adds a bounded offline codec for
`FH1-CADENCE-PLAN-MANIFEST-v0.1`,
`FH1-CADENCE-PLANNED-SLOT-v0.1`, and `FH1-REQUESTED-WINDOW-v0.1`.
It constructs or replays one canonical plan manifest, its complete planned-slot
JSONL, the mechanically derived expected requested-window file for every slot,
prespecified suspension-reason bytes, and the complete locally supplied plan-manifest
lineage. It also validates the structural bridge from such a plan to a factory-issued
`FH1-DISCOVERY-POLL-CORPUS-CUT-MANIFEST-v0.1` bundle.

This audit covers only deterministic reconstruction and equality of supplied local
bytes. It does not cover the cadence artifact index, actual requested-window or
transport replay, external-anchor validation, slot outcomes, a reconciliation
manifest, collector operation, or real urban road-traffic observations. The original
cadence-slot contract audit remains bound to the exact `79f8ac0` contract snapshot;
this later implementation audit neither rebinds nor retrospectively edits that
record.

## Mechanical plan and slot bindings

The builder materializes every due time in the half-open plan interval and rejects a
slot count that is not mechanically implied by the start, end, and cadence. It derives
each slot's earliest permissible start, latest on-time start, completion deadline,
predecessor complete-file digest, expected requested-window complete-file bytes and
digest, expected relation to the preceding window, and overlap duration. The
manifest binds the exact slot JSONL byte count and digest, slot count, first and tail
complete-slot digests, frozen schema values, six semantic digests, plan and
discovery-stream identity, timing parameters, and its own canonical body hash.

Expected windows must be non-empty. Within an epoch, the first is `GENESIS`; every
later window is exactly contiguous with or overlaps its predecessor, and a planned
gap is rejected. Both the start and end boundary must be non-regressing. For adjacent
windows this is exactly `previous_start <= current_start`,
`previous_end <= current_end`, and `current_start <= previous_end`. Consequently, a
declared overlap of `previous_end - current_start` is the true half-open intersection
length rather than a false overlap produced by a reversed window. Exact repeats,
same-start expansions, same-end strict suffixes, normal sliding overlaps, and exact
contiguity remain valid. Due slots cannot carry suspension fields. A predeclared
suspension must bind exact canonical reason bytes, and each maximal suspension run
has one identifier and reason digest. Slot records, manifests, requested-window
files, and factory-issued bundles are replayed from sealed bytes rather than trusted
from caller-supplied summaries.

The implementation caps one epoch at 100,000 planned slots and 1,000 suspension
intervals. It separately caps a plan manifest at 64 KiB, each slot and requested-
window file at 16 KiB, and planned-slot JSONL at 1 GiB. Exact types, canonical
JSON-plus-LF, strict UTC timestamps, full key sets, integer domains, body hashes,
complete-file predecessor digests, endpoint digests, and outer bounds are enforced.

## Semantic preimages and their unresolved schemas

The builder receives the exact raw bytes for six semantic artifacts: source
registration, source query, polling interval, retry policy, requested-window policy,
and anchor-validation policy. Each supplied preimage must be exactly one finite,
canonical JSON value followed by one LF and no CR, BOM, duplicate key, invalid UTF-8,
non-finite value, or non-canonical re-encoding; each is capped at 1 MiB. The six plan
digests are derived from those exact bytes, and validation replays every preimage
rather than accepting a digest declaration alone.

This is generic encoding and digest replay only. The module does not know or validate
the separately registered schema for any of the six artifacts and does not establish
source-specific query, cadence, retry, requested-window, or anchor-policy semantics.
Registered semantic-schema validators therefore remain a prerequisite before the
plan can support prospective road-event acquisition.

## Plan-epoch lineage

Each successor binds the complete canonical preceding plan-manifest file, increments
the plan index, and starts exactly at the preceding epoch's end. The retained lineage
replays every manifest from genesis, including contiguous indexes, complete-file
predecessor digests, epoch boundaries, and the current manifest as the exact tail.
The implementation bounds that lineage at 1,000 epochs and 64 MiB of aggregate
manifest bytes, with outer count and byte checks preceding deep replay where the
extent is already knowable.

Five non-ledger discovery-stream identities are frozen across a successor lineage:
`source_id`, `city_id`, `source_registration_sha256`, `query_sha256`, and
`poll_interval_sha256`. Every successor uses a new `ledger_id`, and that identifier
must be unique across the complete retained lineage, including an A-to-B-to-A reuse
attempt. The first expected window of a successor may begin exactly at the preceding
tail window end or earlier within the non-regressing overlap relation, but it may not
create a cross-epoch gap or regress either endpoint. A change to any of the five
frozen identities must therefore begin a new genesis rather than be linked as a
successor epoch.

This locally replayed lineage is not independently anchored. It cannot exclude an
alternative genesis, an omitted epoch, rollback of the complete local lineage, or
replacement of both a plan and its only local copy.

## Plan-to-corpus-cut bridge and deadline predicate

The bridge applies the same structural comparison to empty and non-empty corpus
cuts. It replays both factory-issued bundles and requires equality of the plan ID,
the SHA-256 digest of the complete canonical plan-manifest file, all six identity
fields (`ledger_id` plus the five frozen non-ledger fields), and the five-member
receipt/segment/cut/index/transport schema tuple. A plan-manifest body self-hash
cannot masquerade as the complete-file digest.

An early corpus cut is structurally valid when all bridge fields agree. A separate
predicate then returns `False` if the locally declared cut time precedes the final
planned slot's completion deadline, and `True` only when it reaches or exceeds that
deadline. `False` must lead to incomplete evidence in a future reconciliation; it is
not a reason to falsify or discard the structurally valid early cut. Conversely,
`True` is only a necessary local time relation and does not prove independent
retention, observation coverage, or corpus completeness.

## Verification evidence

- Independent structural review reported P0 = 0 and P1 = 0 within the bounded
  offline plan-codec and structural-bridge scope.
- The final directed cadence-plan suite passed 105/105 cases.
- The final cross-layer F-H1 regression passed 485/485 cases.
- Ruff, Python bytecode compilation, and repository diff checking passed.

The directed cases cover deterministic construction and replay; complete-file versus
body-hash domains; canonical manifest, slot, window, semantic-artifact, and
suspension-reason bytes; half-open slot materialization; exact timing boundaries;
contiguous and overlapping expected windows; planned gaps; start/end regression and
false-overlap attacks; predecessor and endpoint tampering; slot deletion,
duplication, and reordering; unknown fields; duplicate keys; BOM, CR, invalid UTF-8,
non-finite values, non-canonical bytes, Boolean integer
impersonation, and exact bounds. They also cover successor identity drift, ledger-ID
reuse across a transitive lineage, lineage storage tampering and caps, cross-epoch
gaps, full-file plan-to-cut binding, empty and non-empty cuts, compatibility-tuple
drift, a coherently re-signed false-overlap attack, and the early-cut deadline
relation.

These are software-verification observations. They are not independent traffic
experiments, road-event observations, scientific samples, or evidence that results
from different computing machines are scientifically interchangeable.

## Evidence that remains absent

The implementation deliberately does **not** establish any of the following:

1. **Prospective or external anchoring.** `declared_frozen_at` and
   `corpus_cut_at` remain local declarations. No external token, independently
   retained timestamp, anchor-validation report, or policy-specific validator is
   executed, so plan timing and suffix exclusion are not proved.
2. **Request transmission or source authenticity.** The codec does not contact a
   road-traffic source, authenticate a response, replay physical exchanges, or prove
   that a request was sent, received, completed, or answered by the declared source.
3. **Complete requested-window and transport evidence.** Expected window files are
   derived, but there is no canonical artifact index and no replay of actual
   requested-window, transport/page-manifest, raw-response, or parser-input bytes.
4. **Source-specific integrity or complete ascertainment.** The generic semantic
   checks do not validate registered schemas, pagination exhaustion, source-window
   compliance, row identity, update semantics, or complete enumeration of traffic
   incidents and localized road-supply losses.
5. **Cadence qualification.** No receipt-to-slot assignment, slot outcome, anchor
   assessment, or reconciliation manifest is constructed. The module cannot certify
   cadence conformance, evidence readiness, or completion of the F-H1 qualification
   stage. The frozen downstream v0.1 outcome relation also lacks an explicit state
   for an observed actual-window endpoint regression. Actual evidence must not be
   structurally discarded or mislabeled; a versioned plan, outcome, and
   reconciliation refinement is required before that layer is implemented.
6. **Collection and scientific inference.** It does not implement crash-safe
   publication, concurrent-writer exclusion, off-host retention, lawful credentialed
   acquisition, long-duration operation, event eligibility, mother-event clustering,
   endpoint adjudication, predictive evaluation, or causal inference.

The implementation therefore closes only the bounded local cadence-plan codec and
its structural plan-to-corpus-cut bridge. External anchoring, source-specific
semantic validation, request and transport replay, complete artifact indexing, slot
reconciliation, safe prospective collection, and real traffic evidence remain
mandatory. Version, manifest, chain, verification, and project-control language
remains confined to this internal reproducibility archive and must not enter the
manuscript or Supplementary Information.
