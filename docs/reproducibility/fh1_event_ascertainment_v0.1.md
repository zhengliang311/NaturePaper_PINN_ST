# F-H1 road-supply-loss event ascertainment and parent-event clustering v0.1

> Internal reproducibility and audit record only. This file is not manuscript or
> Supplementary Information text, does not state a publishable result, and does not
> authorize source access, scientific analysis or confirmatory use. Any eventual
> submission must restate only the prospectively frozen scientific method in
> professional urban road-traffic, traffic-signal-control resilience, event
> epidemiology and physics-informed modelling language.

## Scope and present status

The implementation audited here is
`src/cascade_pinn/evaluation/fh1_event_ascertainment.py`, with executable tests in
`tests/evaluation/test_fh1_event_ascertainment.py`. It implements a deterministic,
fail-closed contract from a caller-supplied urban road-traffic event source snapshot to
the complete `ScreenedEventManifest` consumed by the F-H1 issue-time landmark module.
It does not itself obtain an external event source, establish a lawful source census,
extract scientific facts from a source-specific schema, identify the prediction origin
time, compose landmark eligibility records, or authorize a scientific claim.

The v0.1 chain contains seven factory-issued artifacts:

1. `EventSourceRegistration`: metadata-only registration of a candidate traffic-event
   source;
2. `EventCensusSpec`: bounded event-time sampling window, information cutoff and
   caller-declared source-census counts;
3. `EventSourceIndex`: exact-byte commitments for every supplied revision and the
   mechanically selected latest supplied revision of every logical event;
4. `EventClassifierPolicy`: an explicitly draft, non-weakenable source-event
   classification policy;
5. `EventClassificationReceipt`: one criterion-level three-state classification for a
   logical event;
6. `ParentEventClusterAssignment`: a structurally separate assignment of the logical
   event to a parent event cluster; and
7. `FH1SourceScreenedRosterBridge`: exact-cover accounting from the supplied source
   index to the native landmark screened-event roster.

Every artifact remains non-authorizing. Passing local validation establishes internal
schema, identity, chronology and denominator consistency for the supplied bytes. It
does not establish that those bytes represent the complete or true external urban
traffic-event population.

## Target event population

The implemented candidate target class is exactly:

```text
unplanned_abrupt_localized_supply_loss
```

This corresponds to the v2.2 candidate F-H1/F-H2 source population of unplanned,
abrupt and spatially localized losses of road-network supply, such as incident-related
lane blockage, unplanned temporary lane closure, or unplanned temporary local full
closure. Event qualification is restricted to event-intrinsic operational evidence.
Downstream congestion, junction-blocking spillback, a later F-H1 endpoint decision,
future queues, reconstructed traffic states, model outputs and PINN outputs have no
accepted typed evidence channel into this classifier. This type-level exclusion does
not prove the semantic content of opaque non-spatial extracts; source-specific replay
and independent outcome blinding remain unresolved.

The exact required criterion roster is:

```text
ABRUPT
LOCALIZED
PRIMARY_EVENT_CLASS_ALLOWED
ROAD_SUPPLY_LOSS
SPATIALLY_IDENTIFIABLE
UNIQUE_FROZEN_LOCATION
UNPLANNED
```

The primary-class semantics explicitly exclude demand surges, multi-location events,
navigation-rerouting concentrations, permanent road-network destruction, pure traffic-
signal failure, and weather or disaster events from this main candidate population.
Those phenomena may belong to negative-control, stress-test or separate validation
populations, but this module cannot silently mix them into the unplanned localized
road-supply-loss roster. Planned construction or planned closure is likewise not an
allowed main-population class.

This is a software encoding of a draft scientific definition. The classifier policy
stores `draft=true`; `classifier_policy_frozen` is necessarily false. Therefore the
encoding cannot be cited as evidence that the final sampling-frame definition or
eligibility manual has been prospectively frozen.

## Source registration, census window and information cutoff

`EventSourceRegistration` binds the source identifier to digests of a registry record,
source metadata and a source-snapshot manifest. Registration deliberately stores no
raw sensitive bytes and conveys no permission to access or import the source. Public
registry metadata is treated only as feasibility metadata, never as research-use or
import authorization.

`EventCensusSpec` commits:

- one half-open source-event time window
  `[census_start_at_inclusive, census_end_at_exclusive)`;
- one immutable `evidence_cutoff_at`, with
  `start < end <= evidence_cutoff_at`;
- expected logical-event, source-version and source-page counts;
- the classification/census protocol digest; and
- exact-byte digests and byte counts for a source-query receipt and page-coverage
  manifest.

The source-query receipt and page-coverage manifest bytes are transiently hashed but
are not interpreted by the generic module. Consequently, count equality proves only
closure against the values declared by the caller. It does not prove that the query
covered every external page, that the upstream service-reported total was truthful,
that pagination tokens were closed, or that no eligible source record was omitted.
External source-census completeness remains false even when the local index closes
exactly to all declared counts.

The information cutoff is a source-ascertainment boundary, not the F-H1 prediction
issue time. Every supplied source revision must have an event time inside the frozen
census window and an `available_at` no later than the cutoff. A post-cutoff revision is
rejected rather than silently ignored or used to overwrite a pre-cutoff classification.
Typed outcome, future-traffic and model evidence is rejected regardless of timestamp.
The generic module cannot itself establish that a caller-labelled opaque extract is
semantically free of such information.

## Immutable revisions and latest-supplied-revision rule

Each `SourceEventVersion` carries a source identifier, immutable source-version
identifier, logical-event identifier, revision sequence, exact raw-record digest, and
the clocks `event_at`, `received_at` and `available_at`. The accepted chronology is:

```text
event_at <= received_at <= available_at <= evidence_cutoff_at
```

For one logical event, the implementation requires:

- revision sequences to be contiguous from zero;
- `event_at` to remain identical across revisions;
- both `received_at` and `available_at` to increase strictly;
- source-version identifiers, canonical version-entry digests and raw-record digests
  to be globally unique; and
- every supplied raw record to reproduce its registered SHA-256 digest exactly.

Raw event records are transient inputs. The index serializes only metadata, digests and
byte counts; it never serializes the source bytes. Events and revisions are sorted into
a canonical order, and the last supplied revision in the validated contiguous sequence
is selected. Every criterion evidence extract and every parent-cluster basis must cite
that selected revision. A stale earlier revision cannot be used to preserve a
superseded classification.

“Latest” here means latest in the supplied, caller-declared, cutoff-bounded index. It
does not mean that the module independently queried and proved the latest revision held
by the external source. That stronger statement depends on an externally verified
source-specific census and extractor.

## Strong-Kleene three-state event qualification

Each required criterion has one explicit state:

```text
PRESENT
ABSENT
UNKNOWN
```

The final event decision is the strong-Kleene conjunction expressed in event-screening
terms:

```text
all seven criteria PRESENT  -> ELIGIBLE
any criterion ABSENT        -> INELIGIBLE
otherwise                   -> UNKNOWN
```

An `ABSENT` criterion therefore remains decisive even if another criterion is
`UNKNOWN`; uncertainty is retained only when no criterion refutes eligibility and at
least one required criterion is unresolved. No scientific state has an implicit truth
value, so accidental Python truth testing is rejected.

Reasons are state-compatible. `PRESENT` requires intrinsic evidence satisfying the
criterion; `ABSENT` requires intrinsic evidence refuting it. `UNKNOWN` can represent
missing, insufficient, ambiguous or conflicting event-intrinsic evidence. An
evidence-free `UNKNOWN` is accepted only with the explicit missing-evidence reason.
Malformed input, parser failure, schema failure, a forbidden evidence kind or an
incomplete binding raises an exception and cannot be recoded as scientific
`UNKNOWN`. If a valid receipt cannot be produced, the exact-cover roster cannot be
built; technical failure is therefore a blocking condition rather than an event label.

Evidence-bearing assessments bind the exact evidence-extract digest, byte count,
allowlisted intrinsic evidence kind and selected source-version digest. The transient
extract bytes must reproduce the registered digest. The evidence-kind vocabulary is
closed, and each criterion has a still narrower compatibility list. Endpoint evidence,
spillback, future queues, post-cutoff facts, model output and PINN output are forbidden
as typed evidence channels.

The module validates supplied evidence extracts; it does not implement the
source-specific transformation from an operator report, incident log or road-authority
record to those extracts. Reproducible source-specific parsing, field mapping, unit
normalization, conflict resolution and adjudicator workflow remain external work. The
generic revision record also does not replace the v2.2 requirement to retain
field-level `observed_at`, `available_at` and `revised_at` clocks. A source-specific
successor must bind those clocks and document how corrected occurrence times are
normalized without retrospectively moving an event across the frozen census window.

## Frozen spatial envelope

A spatially qualified event is bound to one canonical frozen-location envelope
containing:

- `city_id`;
- frozen location reference identifier;
- controlled directed location-unit kind: directed road link, signal movement or a
  pre-specified directed corridor;
- road-network or map-version digest;
- selected source-event revision digest; and
- that selected revision's `available_at`.

The three spatial criteria `LOCALIZED`, `SPATIALLY_IDENTIFIABLE` and
`UNIQUE_FROZEN_LOCATION` must all be `PRESENT`, cite `EVENT_LOCATION` evidence from the
same selected revision, and carry byte-for-byte identical canonical location-envelope
extracts. Any `ELIGIBLE` event must have this spatial binding. A non-eligible event may
carry a location only when the same three spatial conditions are substantiated; a
caller cannot attach an unsupported location to an otherwise unresolved record.

The city and road-network/map version are part of event identity and are cross-checked
between classification and clustering. This prevents later silent substitution of a
different city, location granularity or network representation inside the same
artifact chain. It does not establish that the supplied geocode is externally correct.

The v2.2 scientific plan defines `t0` from the first immutable, versioned and lawfully
usable record that uniquely localizes the road-supply loss, and requires that first
qualifying location to remain fixed for the prediction. This v0.1 module instead binds
classification evidence to the latest supplied revision by the source-census cutoff.
It neither discovers the first qualifying version nor proves lawful availability at
that time. Later finer geocoding is prevented from silently changing an already built
artifact, but the required first-qualifying-record derivation has not yet been
implemented. Accordingly, the frozen spatial envelope is an internal identity
commitment, not a closed `t0`/origin contract.

## Parent-event clustering independent of event classification

Parent-event clustering is a separate typed operation over the registered source,
census and index. It does not consume the classification policy, criterion states,
classification decision, traffic-state trajectory, spillback endpoint or model output.
Classification therefore cannot directly create, split or merge a parent event
cluster.

The allowlisted clustering bases are:

```text
DUPLICATE_SOURCE_REPORT
SAME_OPERATIONAL_EPISODE
OVERLAPPING_EVENT_INTERVAL_AND_SHARED_DIRECTED_CORRIDOR
```

Every basis cites the selected latest revision. The overlap/corridor basis additionally
requires a positive interval, one frozen directed-corridor reference and an interval
end no later than the information cutoff. The assembled roster enforces that:

- every indexed logical event has exactly one assignment;
- all assignments use one common assignment-policy digest;
- a basis reference cannot be split across different parent event clusters;
- one parent event cluster cannot span cities or road-network/map versions;
- members of a cluster share one basis kind and reference;
- overlap/corridor members share the same directed corridor; and
- their recorded intervals have a non-empty common intersection.

Classification and clustering independently bind the logical event, city, frozen
location, location-unit kind, selected revision and network/map version. The bridge
requires these identities to agree exactly. The independent artifact structure and
replay invariants prevent several mechanical sources of pseudo-replication, but they do
not independently verify that two reports truly arise from one operational episode or
that separate parent event clusters are scientifically independent. The assignment
policy and every cluster decision still require prospective freeze and independent
external review. The present common-interval rule is deliberately conservative; it is
not a general pairwise-overlap graph or transitive connected-component algorithm. Any
broader clustering relation must be specified and frozen in a successor rather than
being inferred after inspecting event outcomes.

## Complete screening denominator and native roster handoff

Let `I` be the set of logical events in the validated source index. The bridge requires:

```text
classification-receipt keys = I
parent-cluster-assignment keys = I
screening-envelope keys = I
```

Missing, extra and duplicate receipts or assignments fail closed. The bridge retains
`ELIGIBLE`, `INELIGIBLE` and `UNKNOWN` events in one canonical logical-event order and
recomputes the three decision counts. Thus an unresolved or excluded event cannot be
silently removed from the screening denominator. Every row's screening-record digest
binds the complete source, census, selected-revision, policy, decision, frozen-location
and parent-cluster envelope.

The resulting native `ScreenedEventManifest` contains one `ScreenedEvent` for every
indexed logical event. Its compact rows contain the logical event identifier, parent
event cluster identifier and screening-record digest; the full three-state decision is
retained in the enclosing ascertainment bridge row and is cryptographically covered by
that digest.

This handoff is not yet the scientific landmark adapter. The current module does not
convert source-event `ELIGIBLE/INELIGIBLE/UNKNOWN` into an independently adjudicated
landmark `EligibilityAssessment`, does not derive `t0`, `tau0` or `issue_at`, and does
not compose the distinct issue-time cascade `PRESENT/ABSENT/UNKNOWN` state. It also
does not resolve other prospective landmark rules. Therefore source-event eligibility
`UNKNOWN`, issue-time cascade `UNKNOWN` and follow-up endpoint `UNKNOWN` remain
conceptually and operationally distinct. The native manifest is an exact denominator
and identity carrier, not proof that the final F-H1 prospective risk set has been
established.

## Deterministic integrity and threat model

The v0.1 implementation is designed to reject accidental or adversarial structural
drift in supplied local artifacts, including:

- direct construction or mutation of factory-only immutable artifacts;
- missing or extra fields, loose scalar coercion and non-canonical JSON;
- digest/body mismatch or raw-record/evidence-extract digest mismatch;
- duplicate source-version identity, duplicate raw record, gapped revisions, mutable
  event time, non-monotone revision clocks and stale-revision evidence;
- post-cutoff source revisions or post-cutoff cluster intervals;
- mixing a source, census, index or classifier policy from different chains;
- partial, duplicate or surplus screening coverage;
- evidence explicitly typed as outcome, future-traffic, model or PINN information;
- disagreement between independently built classification and clustering identities;
- cluster reuse across cities or map versions, split basis references and invalid
  overlap/corridor clusters; and
- unbounded inputs before expensive hashing, grouping or canonicalization.

Artifacts use exact built-in types, canonical newline-terminated UTF-8 JSON, lowercase
SHA-256 identities, fixed schemas, deterministic sorting and full regeneration. These
controls make internal tampering and inconsistent replay observable for the supplied
objects.

The threat model does **not** close malicious or incomplete upstream data acquisition,
false but self-consistent caller declarations, colluding classification and clustering
reviewers, incorrect source-specific extraction, compromised source systems,
cryptographic signing or trusted timestamps, external record deletion, SHA-256
collision assumptions, data-use permission, privacy protection, source-event truth or
scientific generalizability. A digest proves equality to supplied bytes, not truth,
lawfulness, provenance or independent adjudication.

## Authority flags and persistent unresolved conditions

All authority flags are exact booleans and must remain `false` in every v0.1 artifact:

```text
classifier_policy_frozen
confirmatory_use_authorized
ascertainment_bound_to_landmark_eligibility
event_classifications_verified
evidence_extraction_replayed_from_source_bytes
event_source_import_authorized
issue_time_origin_bound
outcome_blinding_verified
parent_event_cluster_assignments_verified
research_use_authorized
scientific_claim_established
source_census_completeness_verified
source_license_access_sensitivity_cleared
source_event_identifiers_verified_pseudonymized
```

The corresponding persistent reason-code roster keeps these limitations visible:

- the classifier is a draft and is not prospectively frozen;
- ascertainment is not bound to final landmark eligibility;
- classifications, outcome blinding and parent-event clustering are not independently
  verified;
- criterion extraction has not been replayed by a source-specific extractor from the
  original source bytes;
- event-source import and research/confirmatory use are not authorized;
- issue-time origin is not bound;
- public registry metadata is not source-import authorization;
- external source-census completeness is unverified;
- source license, access and sensitivity conditions are not cleared; and
- source-event identifiers are not verified as appropriately pseudonymized.

In practical terms, the following external closures remain mandatory before this chain
can support a confirmatory urban road-traffic resilience analysis:

1. lawful source access, license, privacy/sensitivity review and identifier handling;
2. source-specific query, pagination and external-total evidence sufficient to verify
   the complete target-population census;
3. a versioned, tested source-specific extractor that reproduces every criterion
   evidence extract from retained lawful source bytes;
4. independent, outcome-blinded classification and parent-event-cluster review under
   prospectively frozen manuals;
5. first-qualifying-location detection, `t0` derivation, frozen event-origin binding,
   `tau0` freeze and authenticated `issue_at` chronology; and
6. a typed adapter into independent landmark eligibility, issue-time cascade state and
   other prospective landmark rules, preserving all distinct `UNKNOWN` denominators.

No local digest, count equality or successful validator can substitute for these
closures.

## Compute-environment relevance

This module performs no traffic simulation, PINN training, stochastic sampling,
floating-point optimization or scientific aggregation. For identical canonical input
bytes and a conforming runtime, its operations are deterministic: exact timestamp and
identifier checks, byte counts, SHA-256 hashing, lexical sorting, integer counting and
canonical JSON serialization. CPU/GPU model, scheduler placement and numerical
precision are therefore not scientific factors in the v0.1 ascertainment contract.

That statement is a property of the software path, not an empirical claim that the
whole study is machine-independent. Source acquisition and source-specific extraction
may still differ across environments, and downstream simulation, PINN estimation and
probability scoring remain subject to the project's machine-stratified reproducibility
controls. Machines, random seeds and repeated executions never create additional
parent event clusters or scientific sample size. Ascertainment artifacts from different
input snapshots or extraction environments must not be naively concatenated or treated
as independent event populations.

## Scale caps and fail-closed replay

The implementation is non-streaming and applies conservative rejection caps:

```text
MAX_SOURCE_EVENT_VERSIONS              = 100,000
MAX_LOGICAL_EVENTS                     = 25,000
MAX_VERSIONS_PER_LOGICAL_EVENT         = 1,024
MAX_SOURCE_RECORD_BYTES                = 64 MiB
MAX_AGGREGATE_SOURCE_RECORD_BYTES      = 256 MiB
MAX_CANONICAL_BYTES                    = 64 MiB
```

Empty source records, empty evidence extracts when a digest is declared, zero census
counts and an empty source-version roster are rejected. Tuple length, per-record size,
aggregate size and logical-event counts are checked before costly canonicalization
where possible. These are software safety bounds, not a claim that a near-cap external
source has adequate epidemiological coverage or statistical power.

`validate_fh1_source_screened_roster_bridge` validates the supplied artifact,
regenerates the full source/census/index/policy/receipt/assignment chain from typed
inputs, rebuilds the native screened-event manifest, and requires exact canonical-byte
and digest equality. Lightweight artifact properties validate their own sealed payloads
but cannot authenticate external source truth; scientific consumption requires the
complete typed replay plus the unresolved external closures above.

## Minimal construction and validation API

```python
source = register_event_source(...)
census = build_event_census_spec(source, ...)
index = build_event_source_index(source, census, version_inputs)
policy = build_event_classifier_policy(source, census, index, ...)

receipts = tuple(
    issue_event_classification_receipt(source, census, index, policy, ...)
    for logical_event in index.logical_event_ids
)
assignments = tuple(
    assign_parent_event_cluster(source, census, index, ...)
    for logical_event in index.logical_event_ids
)

bridge = build_fh1_source_screened_roster_bridge(
    source,
    census,
    index,
    policy,
    receipts,
    assignments,
)

validate_fh1_source_screened_roster_bridge(
    bridge,
    source=source,
    census=census,
    index=index,
    policy=policy,
    receipts=receipts,
    assignments=assignments,
)

screened_manifest = bridge.screened_event_manifest
```

The ellipses must be replaced by the same complete typed inputs used throughout the
chain. Digest-only substitution, partial-roster construction, direct artifact creation,
mutable replacements and post-cutoff evidence are intentionally refused.

## Reproduction commands and required tests

Run from the repository root in the configured development environment:

```powershell
python -m ruff check src/cascade_pinn/evaluation/fh1_event_ascertainment.py tests/evaluation/test_fh1_event_ascertainment.py
python -m ruff format --check src/cascade_pinn/evaluation/fh1_event_ascertainment.py tests/evaluation/test_fh1_event_ascertainment.py
python -m py_compile src/cascade_pinn/evaluation/fh1_event_ascertainment.py
python -m pytest -q tests/evaluation/test_fh1_event_ascertainment.py
```

The focused suite must cover all three strong-Kleene decisions, complete denominator
retention, permutation determinism, exact raw-byte and evidence-extract hashing,
criterion/reason compatibility, technical-failure separation, forbidden hindsight
evidence, canonical frozen-location binding, latest-revision enforcement, revision and
clock invariants, declared-census count closure, source-chain isolation, exact receipt
and assignment coverage, classification/clustering separation, cross-city and cross-map
cluster refusal, complete screening-envelope hashing, factory-only immutability,
all-false authority, tamper rejection, canonical UTC/JSON and scale preflights.
Repository-wide regression and tracked-file checksum verification remain required before
any milestone commit.

## Audit disposition

The v0.1 implementation is scientifically aligned with the v2.2 plan on the narrow
principles of outcome-independent event qualification, a cutoff-bounded revision
history, explicit three-state uncertainty, complete screening-denominator retention,
frozen spatial identity and parent-event-cluster accounting. It is suitable as a
fail-closed internal software foundation for developing the F-H1 source sampling frame.

It is not yet sufficient to establish the confirmatory F-H1 event population or
issue-time prospective risk set. External census completeness, source rights,
source-specific extraction, policy freeze, independent review, first-qualifying `t0`
and origin, and the landmark adapter remain unresolved. Until those conditions are
closed prospectively and independently, every output must remain a non-authorizing
reproducibility artifact and must not be presented as a scientific finding, inferential
result or Nature-level publication evidence.
