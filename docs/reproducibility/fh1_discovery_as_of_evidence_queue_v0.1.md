# F-H1 discovery-as-of evidence queue v0.1

> **Document class:** internal reproducibility and scientific protocol.
> **Status:** prospective protocol draft; no qualifying production cohort has been
> assembled and no scientific result is asserted here.
> **Not submission material:** terminology concerning software checks, internal
> records, or project administration belongs only in the reproducibility archive.
> Any eventual manuscript must use ordinary urban traffic-network, traffic-signal,
> incident-prognosis, endpoint-adjudication, and statistical language.

## 1. Scientific purpose and present boundary

This protocol operationalizes the next empirical milestone in research plan v2.2:
construct a continuously enumerated, discovery-as-of cohort of real, unplanned,
abrupt, localized road-supply losses in multiple cities, issue paired prospective
predictions from information genuinely available at the incident-aware issue time,
and adjudicate a model-independent junction-blocking spillback endpoint only after
the predictions have been sealed.

The target is evidence about real urban road traffic networks. Simulation, synthetic
incidents, software fixtures, and retrospective case selection cannot satisfy this
milestone. The current project and the authorized reference project do not yet contain
a qualifying cohort. This document therefore specifies acquisition and analysis; it
does not imply an unrecorded agency feed, partnership, licence, or event sample.

The primary F-H1 event population is limited to independently eligible unplanned
localized supply loss, such as a collision that blocks one or more movements, an
unplanned lane closure, or a localized complete road closure. Planned works, demand
surges, signal faults, severe weather, disasters, multi-site disturbances, and
navigation-induced rerouting remain separate controls, stress tests, or later
extensions. They do not enter the primary effect merely because congestion followed.

The v2.2 pilot values `K = 2` distinct physical intersection boundaries,
`D = 5 min` continuous qualifying blockage, and `H = 20 min` after issue time remain
endpoint-development candidates, not frozen scientific constants. They may be changed
only using the endpoint-development sample described below, before any discovery
event prediction or outcome is inspected.

## 2. Prospective source registry and continuous enumeration

Before the first eligible incident is observed, create a city-specific source registry
containing every source polled, its geographic and temporal coverage, query/API
version, authentication class, licence, update cadence, expected latency, known
backfills, and retention policy. A source is usable only if legally accessible and if
its time-of-availability semantics can be tested.

For each registered source, run a fixed query on a fixed cadence, including intervals
with zero returned incidents. Every poll must retain:

- `source_id`, city, query parameters, requested interval, and poll start/end time;
- HTTP/API status, pagination completion, row count, raw response bytes or a lawful
  immutable representation, content hash, schema identifier, and parser version;
- the source-reported update timestamp when present and the locally observed receipt
  timestamp from a synchronized clock;
- explicit zero-result, outage, truncation, schema-change, and access-denied states.

Continuous enumeration starts at the declared city start time and cannot be repaired
by retrospectively downloading only incidents that later became prominent. Downtime
is a coverage gap, not evidence of no incidents. A city-period enters the primary
sampling frame only if the prespecified source coverage and latency completeness
criteria can be evaluated. All discovered records, including ineligible, duplicate,
retracted, and scientifically unresolved records, remain in the enumeration ledger.

### 2.1 Current offline implementation status (2026-09-01)

The repository now contains an offline, bounded, single-segment polling-ledger pilot
in `src/cascade_pinn/evaluation/fh1_discovery_poll_ledger.py`, with a local append
utility in `scripts/append_fh1_discovery_poll_receipt.py`. It records eight mutually
exclusive outcomes: successful rows, successful zero rows, source outage, truncated
retrieval, schema change, parse failure, access denial, and request rejection. All
non-success outcomes are non-sample records and cannot support either an event or a
zero-event inference. The pilot binds the exact local raw-response bytes and an exact
transport/page-manifest artifact to each polling attempt, together with source,
city, query, requested-window, cadence specification, clock, and chain identity.

This implementation has no source adapter and has not captured real traffic-event
data. It does not prove first public availability, complete enumeration, gap-free
requested windows, realized polling cadence, lawful long-term retention, or source
coverage. Its transport/page manifest is digest-bound and now has a canonical generic
structural validator, but the current append path does not yet invoke that validator
and no source-aware semantic validator exists. The append path replays and replaces
the whole bounded segment; it is not a production collector or a power-loss-safe
two-artifact transaction.

Before any real prospective acquisition begins, the project must additionally freeze
source-specific transport replay rules; integrate the generic validator with the
collector; implement content-addressed raw-artifact retention; report window
continuity, missed polls, outages, latency, and city/source coverage; and validate
safe segment publication and recovery. The corresponding internal audit is
`docs/audits/fh1_discovery_poll_pilot_2026-09-01.md`. Neither the pilot nor its
software tests satisfy any scientific milestone in Section 13.

### 2.2 Cross-segment integrity status (2026-09-01)

The repository also contains an offline segment validator in
`src/cascade_pinn/evaluation/fh1_discovery_poll_segment_chain.py`. It preserves every
v0.1 receipt-ledger segment unchanged and connects those segments through self-hashing
manifests that bind exact bytes, fixed source identity, contiguous global positions,
predecessor manifests and receipt tails, and endpoint clocks. With an independently
retained expected tail, it can detect missing, reordered, duplicated, replaced, or
branched segments relative to that anchor.

This validator does not itself rotate or publish files, recover interrupted writes,
provide an independent off-host checkpoint, or prove that every planned polling slot
was attempted. Its global position counts only recorded attempts and is not a cadence
slot or scientific sample count. A separately frozen cadence-slot plan, source-aware
transport/page-manifest replay, safe segment publication, and long-duration target-
filesystem testing remain mandatory before production collection. The corresponding
internal audit is `docs/audits/fh1_discovery_segment_chain_2026-09-01.md`.

### 2.3 Canonical transport/page structure status (2026-09-01)

The repository now contains
`src/cascade_pinn/evaluation/fh1_transport_page_manifest.py`, a bounded offline
validator for one polling attempt. It separately represents physical exchanges,
logical pages, retry decisions, completed pages, and parser-accepted pages. Every
failed, retried, redirected, partial, empty, and successful exchange contributes its
entity-body bytes to an exchange-ordered raw bundle. A separate parser-input bundle
contains bytes for completed logical pages. Both bundles require exact, contiguous
offset coverage and per-slice and total digest agreement.

The validator also enforces canonical exact-schema JSON, page and acceptance prefixes,
within-page retry/redirect causality, terminal-page consistency, the eight acquisition
states, and a state-independent single-page/zero-artifact rule for terminal HTTP 204.
Its receipt bridge binds the digest of the complete canonical manifest and maps receipt
row count to schema-parsed rows. It does not treat diagnostic parser acceptance as
scientific sample admission.

Frozen receipt v0.1 cannot represent a retained successful response followed by a
non-success terminal exchange when no complete page or parsed row yet exists. The
detailed manifest preserves that history, but its v0.1 bridge validation fails
explicitly; page or row counts are never fabricated. A standalone manifest-derived
receipt v0.2 now represents that history, but no v0.2 JSONL ledger, append path, or
versioned segment migration yet exists.

This generic structure does not prove raw-to-parser transformation, actual source
provenance, source-specific cursor or Link semantics, pagination exhaustion, schema
truth, row identity, duplicate handling, cadence coverage, or complete event
enumeration. It is not wired into the append collector and has captured no real
traffic-event data. The corresponding internal audit is
`docs/audits/fh1_transport_page_manifest_structural_pilot_2026-09-01.md`.

### 2.4 Manifest-derived receipt v0.2 status (2026-09-01)

The repository now contains
`src/cascade_pinn/evaluation/fh1_discovery_poll_receipt_v02.py`, a standalone
canonical receipt derived from the generic transport/page manifest and both retained
byte bundles. It leaves the eight acquisition states unchanged but separates the
terminal exchange outcome, terminal HTTP status, and whether a prior HTTP 2xx exchange
was observed. The prior-history flag excludes the terminal exchange.

This separation permits an earlier partial 2xx response followed by an HTTP error,
timeout, cancellation, or transport failure to remain a zero-complete-page,
zero-schema-parsed-row `TRUNCATED` attempt. It cannot be relabelled as a zero-progress
outage, denial, or rejection, and the builder cannot accept caller-supplied page, row,
history, terminal, or status summaries. Frozen v0.1 receipts and their validator remain
unchanged and still reject this unrepresentable history.

The receipt module itself provides a canonical receipt, loader, raw-response binding,
and transport bridge. The separate single-segment ledger described in Section 2.5
does not add append publication, segment migration, cadence reconciliation, or source-
specific replay. No v0.2 receipt has been produced from a real traffic-data response.
The corresponding internal audit is
`docs/audits/fh1_discovery_poll_receipt_v02_structural_pilot_2026-09-01.md`.

### 2.5 Homogeneous single-segment ledger v0.2 status (2026-09-01)

The repository now contains
`src/cascade_pinn/evaluation/fh1_discovery_poll_ledger_v02.py`, a bounded offline
ledger for one homogeneous v0.2 receipt segment. It requires local sequence
`0..n-1`, the v0.2 genesis marker, exact predecessor links, fixed source and query
identity, and non-regressing attempt-start and ledger-observation clocks. Attempts may
overlap, so completion and retrieval clocks are not required to be monotone between
records. Frozen v0.1 receipts and mixed v0.1/v0.2 segments are rejected rather than
reinterpreted.

Its canonical manifest explicitly binds the v0.2 receipt schema even for an empty
ledger, along with exact JSONL bytes, receipt count, local extent, endpoints, tail,
fixed identity, and the eight declarative status counts. When the exact manifest is
retained independently, anchored replay detects deletion, replacement, reordering,
or an alternative branch relative to that anchor. Unanchored replay cannot reveal a
coherently removed suffix, and rollback of both the ledger and its only anchor remains
undetectable.

This module provides neither incremental append nor release publication. It does not
rotate or connect segments, migrate the existing v0.1 chain, assign global positions,
reconcile planned polling slots, replay source-specific semantics, retain real raw
artifacts, or prove polling or event-enumeration completeness. No real traffic-data
response has been captured by this implementation, and its status counts are not
traffic-event or scientific-sample counts. The corresponding internal audit is
`docs/audits/fh1_discovery_poll_ledger_v02_structural_pilot_2026-09-01.md`.

### 2.6 Pure-v0.2 cross-segment chain v0.3 status (2026-09-01)

The repository now contains
`src/cascade_pinn/evaluation/fh1_discovery_poll_segment_chain_v03.py`, a bounded
offline chain for non-empty segments containing only homogeneous v0.2 receipts. Each
segment remains an exact v0.2 JSONL ledger with local sequence and receipt links
restarting at genesis. Canonical v0.3 manifests bind those segment bytes and assign
separate contiguous global receipt positions, fixed stream and source identity,
predecessor manifest and receipt-tail links, terminal clocks, requested-window and
transport-manifest endpoints, and all eight receipt-status counts.

Only attempt-start and ledger-observation clocks must not regress across segments;
completion and retrieval clocks may regress when attempts overlap. Given the
complete ordered corpus and an independently retained exact expected tail, anchored
replay detects deletion, replacement, reordering, an alternative branch, or suffix
rollback relative to that tail. An unanchored coherent prefix remains valid, and
rollback of both the corpus and its only anchor is not detectable.

This implementation supersedes only the earlier status that a homogeneous v0.2
cross-segment chain did not exist. The chain module itself does not append or rotate
segments, publish or recover files, represent an empty receipt corpus, build a corpus
cut or external anchor, reconcile planned cadence slots, replay source-specific
semantics, capture real traffic-event data, or establish polling or event-enumeration
completeness. Section 2.7 records the separate later corpus-cut codec.
Global receipt positions count retained attempts, not cadence slots, road incidents,
eligible supply losses, traffic cascades, endpoints, or scientific samples. The
corresponding internal audit is
`docs/audits/fh1_discovery_poll_segment_chain_v03_structural_pilot_2026-09-01.md`.

### 2.7 Bounded receipt-corpus cut v0.1 status (2026-09-01)

The repository now contains
`src/cascade_pinn/evaluation/fh1_discovery_poll_corpus_cut_v01.py`, a bounded
offline codec that maps either an exact ordered v0.2-receipt/v0.3-segment corpus or
a genuinely empty corpus to one canonical segment index and corpus-cut manifest.
For a non-empty corpus it replays the complete segment chain, cross-checks fixed
stream and source identity, derives contiguous index records and global receipt
extent, binds complete segment-manifest file digests rather than internal body
self-hashes, and requires the declared cut not to precede the tail receipt's
ledger-observation time. The empty form has exact empty index bytes, zero counts, and
null segment and global-position endpoints while retaining explicit identity and
schema declarations.

This closes only a local byte-level segment-corpus-to-cut mapping. The module does
not validate canonical cadence-plan bytes: `plan_id` and the plan-manifest digest
remain caller declarations, and empty-corpus stream/source identity is declarative.
It pins the transport schema but does not replay requested-window, transport,
exchange, raw-response, or parser-input artifacts. It implements neither an external
anchor report nor planned-slot reconciliation. Consequently, the declared cut does
not prove when it existed, that no later segment or hidden suffix was omitted, that
a source request was sent, that retained bytes are an authentic and complete source
response, or that traffic events were enumerated completely.

At this standalone corpus-cut boundary, exact canonical plan bytes and their
identity/schema bridge remain outside the module; Section 2.8 records the separate
later local implementation. Before prospective evidence can be considered complete,
requested-window and transport replay, registered semantic-schema validation,
independent external anchoring, deterministic slot reconciliation, crash-safe
collection and durable retention, and source-specific integrity and completeness
checks remain required. The corresponding internal audit is
`docs/audits/fh1_discovery_poll_corpus_cut_v01_structural_pilot_2026-09-01.md`.

### 2.8 Bounded cadence-plan v0.1 status (2026-09-01)

The repository now contains
`src/cascade_pinn/evaluation/fh1_cadence_plan_v01.py`, a bounded offline codec for
one canonical cadence-plan manifest, its complete planned-slot JSONL, and the
mechanically derived expected requested-window file for every slot. It derives the
slot count over the half-open plan interval; due, earliest-start, latest-on-time, and
completion-deadline clocks; complete-file predecessor and endpoint links; window
relations and overlap durations; suspension-reason digests; semantic digests; and
the plan manifest self-hash. Planned expected windows must be non-empty and either
contiguous or overlapping; within- or cross-epoch expected gaps are rejected. Both
window endpoints must be non-regressing, so the recorded overlap duration is the
true half-open intersection rather than a false overlap caused by a reversed window.
Exact repeats, same-start expansions, same-end strict suffixes, and normal sliding
overlaps remain valid.

Successor replay binds the complete preceding plan-manifest file and freezes five
non-ledger discovery-stream identities: source, city, source-registration, query,
and polling-interval identity. Each successor must use a new ledger identifier that
is unique across the complete retained lineage. The first successor window may be
contiguous with or overlap the preceding tail, but it cannot create a gap or regress
either boundary. An identity change begins a new genesis rather than a successor.
The local lineage is bounded at 1,000 epochs and 64 MiB of aggregate plan-manifest
bytes; those local bounds do not constitute an external chronology or anchor.

The plan receives and retains the bounded canonical JSON-plus-LF encoding of one
finite JSON value for each source registration, query, polling interval, retry policy,
requested-window policy, and anchor-validation policy artifact, and derives all six
digests mechanically. This verifies only their generic encoding, 1 MiB per-artifact
bound, and exact-byte digest replay. The separately registered schemas and
source-specific semantics for all six artifacts remain unvalidated prerequisites.

The same module closes the local structural plan-to-corpus-cut bridge for both empty
and non-empty cuts. It requires the complete plan-manifest file digest, plan ID, all
six plan/corpus identity fields, and the frozen five-member receipt, segment, cut,
segment-index, and transport schema tuple. A cut before the final planned completion
deadline remains structurally valid but the deadline predicate is `False`; it cannot
qualify as complete observation evidence in a later reconciliation.

This implementation does not validate an external anchor, send a source request,
replay actual requested-window or transport artifacts, authenticate source bytes,
construct the artifact index or slot outcomes, or emit a reconciliation manifest.
It therefore proves neither prospective timing, source-response completeness,
traffic-event ascertainment, cadence qualification, nor any scientific endpoint.
Observed actual-window regression must remain retained deviation evidence rather
than be structurally rejected. Because the frozen v0.1 outcome enumeration does not
name that direction explicitly, a versioned plan, slot-outcome, and reconciliation
refinement is required before those downstream codecs are implemented. The
corresponding internal audit is
`docs/audits/fh1_cadence_plan_v01_structural_pilot_2026-09-01.md`; it is bound to
implementation commit `73d53ef`. The original cadence-slot contract audit remains
bound to the exact `79f8ac0` snapshot.

## 3. Event revisions and time semantics

A logical source report can have multiple immutable revisions. Each revision records:

- `event_at`: source-reported occurrence/onset time, with precision and time zone;
- `received_at`: time received by the source or operations system, if explicitly
  available;
- `available_at`: earliest independently evidenced time at which this exact revision
  could lawfully have been retrieved by the forecasting process;
- `revised_at`: source-reported revision time, if distinct and documented;
- local `retrieved_at`, source record identifier, immutable raw hash, previous-revision
  link, field-level changes, and retraction state.

The ordering required when all fields exist is
`event_at <= received_at <= available_at <= evidence_cutoff_at`. `available_at` is not
the file modification time, the study download time, the current portal's “last
updated” value, or a police-notification time unless the source documentation proves
that it is the first retrievable timestamp for that exact revision. If first
availability cannot be reconstructed without assumptions, it is `UNKNOWN`.

Revisions are never overwritten. A corrected occurrence time or finer geocode keeps
its own `available_at` and cannot be backdated into an earlier prediction snapshot.
Within a logical report, availability times must increase strictly. Conflicting
source clocks, silent backfills, or missing historical versions are recorded and
handled by the prespecified unknown/coverage analysis.

## 4. Eligibility and three-valued evidence

Eligibility must be established from event-intrinsic operational evidence, without
using downstream congestion, the candidate model, the comparator, or the eventual
endpoint. Each criterion has exactly one state:

- `PRESENT`: affirmative, source-traceable evidence meets the definition;
- `ABSENT`: affirmative evidence establishes that the definition is not met;
- `UNKNOWN`: evidence is missing, contradictory, too imprecise, or not available by
  the relevant as-of time.

Required primary-population criteria are: unplanned occurrence; abrupt localized
road-supply loss; unique city and frozen directed link, movement, or prespecified
contiguous corridor; affected direction; credible loss of lane/movement capacity;
and a report/recognition/response/clearance/recovery process that can be represented
without using the traffic outcome. Exact capacity loss may remain uncertain, but the
fact of localized supply loss cannot be inferred solely from low speed or high queue.

All criteria `PRESENT` implies eligible; any criterion `ABSENT` implies ineligible;
otherwise eligibility is `UNKNOWN`. Eligibility-unknown records remain in screening
counts but do not enter the primary risk set until resolved by information admissible
under the frozen rule. They are never silently treated as non-events.

## 5. Mother-event clusters and dependence

Repeated calls, amended incident reports, responder updates, linked collisions, and
clearance notices from one continuing supply-loss process form one **mother-event
cluster**. Reports are folded before modeling using only event-intrinsic fields:
source identifiers and explicit links, overlapping affected intervals, frozen
directed corridor/movement, affected direction, and a prespecified maximum temporal
gap. The rule and its ambiguous-case treatment must be fixed on development data.

Two reports that overlap in time and influence area and share a directed corridor are
not independent merely because they have different IDs. Conversely, distinct events
must not be merged because their downstream congestion patterns look similar.
Ambiguous linkage is `UNKNOWN` and is retained for sensitivity analysis.

The scientific unit is the mother-event cluster. Multiple records, intervals,
algorithm seeds, sensor resolutions, or machine runs do not increase scientific
sample size. A cluster crossing city boundaries is assigned according to a
prespecified operational origin and retained as cross-boundary dependence; it is not
duplicated.

Cities are not assumed independent. The analysis registry must record shared traffic
management authority, sensing platform, incident feed, vendor, regional weather,
commuter system, and cross-city event exposure. Melbourne, Geelong, and Bendigo, for
example, share the Victoria SCATS archive and cannot be presented as independent
technology platforms. The design must include multiple mother-event clusters within
at least one city so city and cluster effects are identifiable. Two cities support
only two-site transportability; broad claims require heterogeneous-city evidence or
an independently justified theory.

## 6. Incident-aware origin and issue-time snapshot

For each logical event, `t0` is the `available_at` of the first immutable revision for
which all issue-origin criteria are `PRESENT`, provided no earlier revision creates an
unresolved scientific origin. The issue time is `issue_at = t0 + tau0`, with `tau0`
fixed before discovery evaluation from realistic reporting and computation latency.
If an earlier revision could itself have defined the event origin but its location,
direction, or supply-loss status is `UNKNOWN`, the primary analysis marks the event
`ORIGIN_UNKNOWN`; it cannot wait for a cleaner later revision and then backdate or
silently restart the risk clock. A separately specified sensitivity analysis may use
the later revision at its true `available_at`.

The first qualifying revision's location resolution—directed link, movement, or
corridor—is frozen for that prediction. The issue-time state uses only the latest
revision whose `available_at <= issue_at`; later geocoding, confirmed lane count,
clearance, recovery, future SPaT, full trajectory, and complete event record are
excluded. Every traffic feature must carry `observed_at`, `available_at`, and, where
applicable, `revised_at`. A feature observed before issue time but delivered after it
is future information for that prediction.

At issue time, the target cascade state is assessed independently as:

- `PRESENT`: the endpoint definition is already met; exclude as prevalent cascade;
- `ABSENT`: adequate evidence establishes it is not yet met; only these records may
  enter the prospective risk set when all other criteria are satisfied;
- `UNKNOWN`: evidence cannot establish either state; retain in the screening
  denominator and uncertainty accounting, but do not fabricate an issue time or
  encode as absent.

The issue-time three-state assessment is immutable for the primary analysis. Future
evidence cannot retrospectively turn `UNKNOWN` into `ABSENT` or redefine the risk set.

## 7. Endpoint development, discovery isolation, and prediction sealing

Endpoint development uses events permanently excluded from subsequent discovery,
calibration, locked replication, and confirmation sets. Endpoint developers receive
traffic observations and operational evidence but no candidate/comparator model
outputs, scores, feature attribution, or method identity. They develop:

- a directed upstream spillback influence graph whose arcs run from a blocked
  downstream movement to the immediately upstream movement whose discharge it can
  obstruct, based on lane-to-lane turning connectivity fixed before follow-up;
- qualifying junction blockage, boundary-crossing, persistence, conflict, sensor
  sufficiency, and `UNKNOWN` rules;
- a source hierarchy and adjudication form; and
- inter-rater reliability and measurement-error studies on held-out development
  cases, including demand-surge and wrong-topology negative controls.

Discovery events begin only after endpoint definitions, `K/D/H`, source hierarchy,
models, baselines, and statistical outputs are fixed. Event identities and all
follow-up observations for the discovery set must remain inaccessible to model and
feature developers until paired prediction records have been sealed. Any event used
to alter endpoint definitions, graph construction, model features, hyperparameters,
probability mapping, missing-data handling, or thresholds is development data and
cannot later be relabeled as discovery or confirmation evidence.

At `issue_at`, the candidate and every comparator independently output a probability
or an explicit numerical/technical failure for every prespecified repeat. The sealed
record binds event/cluster/city identity, issue-time source and traffic snapshot,
model identity, software/environment, probability binary representation, failure
class, and timestamp. The forecasting interface must not accept endpoint state,
follow-up evidence, adjudication, or any proxy derived from them.

## 8. Follow-up and independent endpoint adjudication

Only after paired predictions are sealed may the endpoint evidence window be opened.
The candidate endpoint is junction-blocking spillback that, during `(issue_at,
issue_at + H]`, follows a simple path in the frozen directed influence graph across at
least `K` distinct physical intersection boundaries, with strictly increasing first
crossing times and at least `D` continuous qualifying blockage per boundary. Cycles
may exist in the network, but revisiting a physical boundary cannot increase the
count. Merge/diverge behavior follows the frozen lane-to-lane graph.

Endpoint adjudicators remain blind to method identity, probabilities, failures, and
aggregate scores. Independent evidence should combine, where lawfully available:

1. signal-controller/ATSPM or SPaT phase and detector event logs;
2. movement- or lane-mapped detector occupancy/flow and queue evidence;
3. independent probe/floating-vehicle speed or travel-time observations;
4. CCTV or operations logs assessed under a documented coding protocol; and
5. incident clearance and lane-reopening evidence used for event timing, not as a
   substitute for downstream cascade evidence.

A SCATS volume change, crash record, low probe speed, or model-reconstructed queue
alone is insufficient to prove the endpoint. Conflicting, incomplete, coarsely timed,
or topologically unmapped evidence yields endpoint `UNKNOWN`, not 0. The same event
endpoint is reused across all algorithmic repeats. A second blinded adjudicator and a
prespecified reconciliation process are required; agreement and the full pattern of
disagreement must be reported.

## 9. Candidate method, PINN role, and strong comparators

F-H1 is a prognosis comparison, not a contest against a weak baseline. All methods
receive the same issue-time information regime and computational deadline. Required
comparators include, subject to data support:

- city- and corridor-aware historical event-rate prediction with calibration;
- penalized logistic/generalized additive survival or landmark models using event
  report, upstream detector, storage, topology, time-of-day, and weather covariates;
- gradient-boosted trees or another strong tabular learner with nested event/cluster
  tuning and calibrated probabilities;
- a conservation-based CTM/LTM or queueing state estimator with Kalman/particle/data
  assimilation and incident-severity uncertainty; and
- ablations without incident information, topology, physics, or adaptive routing.

The PINN is a physics-informed measurement and inverse-inference candidate: estimate
issue-time traffic state, residual storage, local supply-loss severity, and recovery
uncertainty under conservation and admissibility constraints, then map the resulting
state to the frozen F-H1 probability. It is not the endpoint generator and cannot
define event eligibility. Superior forward simulation alone is irrelevant; a PINN
claim requires incremental prospective skill over the strongest hybrid,
conservation-plus-assimilation, and pure-data comparators under identical information.
If a simpler method wins, the scientific result is retained and PINN necessity is not
claimed.

## 10. Statistical estimand and required output

The primary paired score is candidate-minus-strongest-comparator Brier loss, negative
values favoring the candidate. The primary design assigns exactly one prespecified
incident-aware landmark to each mother-event cluster: the earliest admissible origin
under Section 6. First average algorithmic repeats at that landmark, then give each
mother-event cluster equal scientific weight. Later reports and revisions update the
same event record and do not create additional scored landmarks. If a scientific
extension permits multiple distinct landmarked events inside one mother cluster, its
selection rule and equal-within-cluster weights must be fixed before discovery follow-up
is opened; no cluster gains weight merely through more reports, revisions, intervals,
or model runs. Inference must preserve city membership and within-city dependence.

Before discovery outcomes are opened, specify the minimum important effect, one- or
two-sided decision rule, confidence level, multiplicity, cluster and city weighting,
small-cluster inference, and the maximum admissible endpoint-`UNKNOWN` fraction.
Required outputs are:

- complete enumeration flow by city/source and eligibility/landmark/endpoint state;
- paired cluster-level and city-specific Brier differences with 95% confidence sets;
- calibration-in-the-large, calibration slope/curve, reliability-resolution, and
  prespecified calibration constraints;
- discrimination as secondary evidence, prospective warning lead time, decision-curve
  net benefit at operationally specified thresholds, and abstention/failure rates;
- endpoint-`UNKNOWN` partial-identification bounds and prespecified MNAR/selection,
  reporting-delay, source-outage, cluster-linkage, and geocode-resolution sensitivity;
- heterogeneity by city, event type, severity, location resolution, sensor coverage,
  and model-by-city interaction, without hiding a city-specific reversal in a pooled
  mean; and
- computational latency and environment sensitivity, recognizing that machines and
  random seeds are not scientific replicates.

If the number of mother-event clusters is too small for the prespecified finite-cluster
procedure, report descriptive cluster-level results and uncertainty bounds; do not
manufacture precision through repeated runs. Locked confirmation cities/events must
remain separate from discovery analysis and are evaluated once under the frozen
model and analysis specification.

## 11. Current asset roles

### 11.1 SUMO networks and synthetic extremes

The LuST, BeST, InTAS, TuST, ETH-city, MoST, Nagoya, Ingolstadt, Cologne, Toronto, and
other SUMO assets may be used for mechanism exploration, code verification, topology
stress tests, negative controls, sensor-placement studies, and endpoint-adjudicator
training on explicitly simulated examples. Their `.net.xml` lane connections are
simulation topology. Synthetic holiday, lockdown, sports, weather, capacity-drop, and
major-incident scenarios remain simulated exposure.

They may not supply real events, real mother-event clusters, real endpoint labels,
real city replication, `available_at` history, or evidence for real-world predictive
performance. A scenario derived from a real city map is still simulation.

### 11.2 Victoria SCATS

The authorized reference archive contains 2020/2023 SCATS history, site metadata, and
schema samples. Official Transport Victoria documentation confirms 15-minute counts
for each traffic-signal site and detector loop, a daily update cadence, and a
CC BY 4.0 licence. It also documents a maximum of 24 volume detectors per site and
provides site-specific signal configuration sheets separately. These data may support
issue-time traffic features, detector quality studies, and blinded endpoint evidence
only after lawful versioned acquisition, detector-to-lane/movement mapping, latency
verification, and event-specific coverage are established.

SCATS volume is not SPaT, an incident feed, a lane-closure record, or proof of
junction-blocking spillback. Melbourne, Geelong, and Bendigo share this source system;
existing lockdown, holiday, sports, and storm analyses do not form the primary
unplanned supply-loss cohort.

Official references:

- [Transport Victoria Traffic Signal Volume Data](https://opendata.transport.vic.gov.au/dataset/traffic-signal-volume-data)
- [Transport Victoria Traffic Signal Configuration Data Sheets](https://opendata.transport.vic.gov.au/dataset/traffic-signal-configuration-data-sheets)

### 11.3 NYC and Chicago

NYC DOT Traffic Speeds supplies frequently updated link speed, travel time, geometry,
and `DATA_AS_OF`. It is the most direct current candidate for prospective issue-time
traffic covariates, but `DATA_AS_OF` identifies the latest link observation received by
the feed, not the first public availability of an immutable portal revision. A lawful
collector must therefore retain its own synchronized retrieval time, exact response
bytes, pagination/query identity, and explicit outage intervals from the start of the
prospective cohort.

The 511NY Events API documents incident fields including `Reported`, `LastUpdated`,
`LanesAffected`, `IsFullClosure`, location, and planned end time. Subject to obtaining
and freezing lawful API access, fixed-cadence snapshots could prospectively enumerate
reported lane-blockage candidates and preserve each observed revision. The current
active-event interface is not a historical revision ledger, however, and a planned end
time is not observed lane clearance. A record disappearing from the active feed cannot
be relabeled as physical reopening without independent operational evidence. Historical
event tables cannot retrospectively recreate revisions that were never captured.

NYC DOT traffic cameras provide live images rather than a public historical recording
archive, and feed access may require a traffic-management data-sharing agreement. They
could support a newly established prospective blinded-adjudication stream, but they do
not supply historical endpoint or clearance truth by themselves.

NYC crash records and Automated Traffic Volume Counts may otherwise be used for
source-schema testing, event-candidate discovery studies, sparse traffic context,
negative controls, or explicitly labeled field-proxy analyses. NYC DOT states that ATR
counts are samples that do not cover the full year and that counted days vary by
location. Chicago crash records include crash and police-notification fields, but these
do not establish a portal revision's first `available_at`; the official portal has also
documented schema/identifier changes and retrospective population of fields.

Neither city's current local package contains SPaT/controller logs, a verified
lane-blockage and reopening history, a real lane-to-lane movement graph, or sufficient
independent endpoint evidence. Crash occurrence must not be treated automatically as
exogenous supply loss or as the spillback endpoint. These files cannot support F-H1
confirmation without additional qualified sources and as-of capture.

Official references:

- [NYC DOT Traffic Speeds](https://data.cityofnewyork.us/Transportation/DOT-Traffic-Speeds/i4gi-tjb9)
- [511NY Events API](https://511ny.org/help/endpoint/event)
- [NYC DOT real-time traffic information and cameras](https://www.nyc.gov/html/dot/html/motorist/atis.shtml)
- [NYC Automated Traffic Volume Counts](https://data.cityofnewyork.us/Transportation/Automated-Traffic-Volume-Counts/7ym2-wayt)
- [NYC Motor Vehicle Collisions—Crashes](https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95)
- [Chicago Traffic Crashes—Crashes](https://data.cityofchicago.org/Transportation/Traffic-Crashes-Crashes/85ca-t3if)
- [Chicago notice of the 2026 crash-dataset column change](https://data.cityofchicago.org/stories/s/2yfw-kkzr)

### 11.4 Other current materials

Austin detector extracts may support volume, speed, and seconds-in-zone measurement
development after raw-source, licence, hash, availability, and detector-location
provenance are rebuilt. Existing weather, holiday, and sports windows are not primary
supply-loss events. NOAA storm records are exposure covariates or negative/stress
controls. The public Salt Lake City ATSPM aggregate probe is currently unusable for
the endpoint because tested detector/PCD series were empty or zero and other outputs
were daily or sparse. Empty THEA, UTD19, Memphis, and Utah source directories provide
no evidence.

## 12. Licence, provenance, and reviewer access

For every retained source, archive the dataset landing page, data dictionary, licence
text and version/date, attribution requirement, redistribution restrictions, API
terms, privacy limitations, and a contact route. Record raw hashes and lawful access
instructions. Public visibility does not by itself establish permission to redistribute
raw data or give reviewers access.

Before scientific analysis, demonstrate one of the following for every necessary raw
source: redistributable source data with attribution; a stable public query plus exact
version/as-of reconstruction instructions; or controlled reviewer access that the
data owner permits. Derived aggregates must not be presented as sufficient for review
when the event eligibility, issue-time snapshot, or endpoint cannot be audited from
them. Any licence or access condition that prevents independent verification is a
declared limitation and may block the corresponding claim.

## 13. Present blockers and milestone completion criterion

The following are currently absent or unverified:

1. a continuously polled, exhaustive, real unplanned supply-loss feed with immutable
   per-revision `available_at` evidence;
2. enough independently eligible mother-event clusters in multiple cities, including
   multiple clusters within a city and documented cross-city dependence;
3. event-time lane/movement blockage, clearance, and capacity-loss evidence;
4. real lane-to-lane turning connectivity and detector/movement mapping;
5. issue-time SPaT/controller or equivalent high-resolution state, plus independent
   probe/CCTV/operations evidence adequate for endpoint adjudication;
6. blinded endpoint-development reliability results and a permanently isolated
   discovery event set;
7. fixed strong comparators, realistic latency, probability calibration, and a
   cluster/city-aware prospective statistical specification; and
8. frozen licence, provenance, redistribution, and reviewer-access packages.

This milestone is complete only when a prospective discovery cohort has been
continuously enumerated under this protocol, every included prediction has a defensible
incident-aware as-of snapshot, all paired predictions precede follow-up access, and
independent blinded adjudication yields auditable `PRESENT`, `ABSENT`, or `UNKNOWN`
endpoints. Code passing, a completed SUMO experiment, retrospective SCATS patterns,
or a populated smoke fixture cannot substitute for those scientific conditions.

## 14. Pre-analysis deliverables

Before the first discovery endpoint is viewed, the reproducibility archive must contain:

- city/source registry and continuous-enumeration coverage report;
- immutable event-revision schema and time-semantics validation results;
- eligibility, mother-cluster, landmark, and endpoint adjudication manuals;
- lane/movement graph provenance and sensor-to-movement mapping audit;
- endpoint-development isolation list and blinded reliability report;
- frozen candidate/comparator inputs, model identities, latency budget, and prediction
  record schema;
- statistical analysis specification, power/precision assessment based on genuine
  mother-event clusters, and missing/unknown sensitivity plan; and
- source licences, attribution, raw hashes, lawful retrieval scripts/instructions,
  and reviewer-access plan.

Until these exist, all F-H1 numerical exercises remain method-development or software
reproducibility work and must not be narrated as evidence about real urban traffic
network cascade prognosis.
