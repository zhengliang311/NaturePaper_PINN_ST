# F-H1 prospective origin and landmark risk-set successor v0.2

> Internal reproducibility and audit record only. This file is not manuscript or
> Supplementary Information text, does not report a scientific result, and does not
> authorize source access, research use, confirmatory analysis, or a publication claim.
> Passing the software checks described below is necessary for internal consistency but
> is not evidence that the study has reached the standard of *Nature* or any other
> journal.

## Scope and present status

This record audits two candidate modules:

- `src/cascade_pinn/evaluation/fh1_origin_landmark_bridge.py`, which replays every
  immutable source-event revision, derives a candidate prediction origin, and retains
  both issue-time and later census-cutoff classifications; and
- `src/cascade_pinn/evaluation/fh1_landmark_risk_set_v02.py`, which transfers that
  chronology into a complete prospective landmark roster and accepts an issue-time
  traffic-state snapshot only through a replayable latest-as-of selection receipt.

The successor leaves the existing landmark v0.1 implementation unchanged. It is needed
because v0.1 requires an issue time and snapshot for every screened event and therefore
cannot honestly represent an event for which no defensible prediction origin exists.
The v0.2 successor instead keeps every screened event in the denominator while allowing
ineligible, scientifically unresolved, or technically blocked events to have no
invented `t0`, `issue_at`, or issue-time snapshot.

All v0.2 artifacts are factory-issued, immutable, explicitly candidate and unfrozen,
and carry an exact all-false authority map. Local validation establishes only canonical
serialization, digest binding, chronology, exact-cover accounting, state-machine
consistency, and deterministic regeneration for caller-supplied inputs. It does not
establish external source completeness, source truth, lawful data use, independent
adjudication, outcome blinding, traffic-system generalizability, or scientific validity.
The upstream limitations in the [event ascertainment audit](fh1_event_ascertainment_v0.1.md)
remain inherited.

## Four distinct time concepts

The implementation separates four scientific time concepts that must never be used as
substitutes for one another.

| Time concept | Implemented field or rule | Scientific meaning | Prohibited substitution |
| --- | --- | --- | --- |
| Source-event occurrence | `event_at` | When the road-supply-loss event is recorded as occurring. Source revisions retain this event clock under the upstream chronology contract. | `event_at` is not the prediction origin and cannot be used merely because it is earlier. |
| Candidate prediction origin | `t0_at` | The `available_at` of the first immutable revision classified `ELIGIBLE`, provided no earlier revision for that logical event is scientifically `UNKNOWN`. | A later corrected occurrence time, finer geocode, or census-latest record cannot retrospectively replace `t0`. |
| Issue-time/as-of boundary | `issue_at = t0_at + tau0`; `as_of_issue_available_at` | `issue_at` is the candidate prediction issuance boundary. The as-of event state comes from the latest revision whose `available_at <= issue_at`; its own availability clock is retained separately. | The first qualifying state is not assumed to remain valid through issue time, and a post-issue revision cannot enter the issue-time state or traffic snapshot. |
| Census information boundary | `evidence_cutoff_at` and the latest supplied cutoff-bounded revision | The later information boundary used to close and audit the caller-declared event census. It may include revisions that became available after `issue_at`. | The census-latest decision is audit information only and cannot stand in for the as-of-issue eligibility state or rewrite the origin. |

For each source revision, the upstream ordering remains
`event_at <= received_at <= available_at <= evidence_cutoff_at`. A candidate issue time
must not follow the evidence cutoff. These inequalities do not make the clocks
scientifically interchangeable: the prediction origin is an information-availability
clock, not a physical event-occurrence clock.

## Per-version qualification and origin rule

Every indexed source-event revision receives its own seven-criterion qualification
receipt using the unchanged, non-weakenable event criteria and strong-Kleene
three-state conjunction:

```text
all criteria PRESENT -> ELIGIBLE
any criterion ABSENT -> INELIGIBLE
otherwise            -> UNKNOWN
```

Receipts must exactly cover every revision in the source index. For one logical event,
the history scan has three outcomes:

1. If no revision is `ELIGIBLE`, origin status is `NOT_REQUIRED`; no origin or as-of
   bundle is created.
2. If a scientific `UNKNOWN` occurs before the first `ELIGIBLE` revision, origin status
   is `SCIENTIFIC_UNKNOWN_HOLD`; the code refuses to infer when qualification first
   became knowable and creates no origin or as-of bundle.
3. Otherwise, the first `ELIGIBLE` revision defines candidate `t0` from its
   `available_at`, the offset defines `issue_at`, and the latest revision available by
   that issue time supplies the as-of-issue state. That as-of state can independently be
   `ELIGIBLE`, `INELIGIBLE`, or `UNKNOWN`.

Earlier `INELIGIBLE` revisions therefore do not prevent a later first qualification;
an earlier `UNKNOWN` does. Conversely, a later retraction or unresolved revision does
not erase a previously defensible first qualifying record, but it can make the event
ineligible or unknown as of issue time when it became available by then.

The bridge also commits a domain-separated digest of the complete per-version receipt
roster, ordered by logical event, revision, and source-version identity. Consequently,
changing the evidence or criterion details of an intermediate revision is observable
even when that revision is neither the first qualifying, issue-time, nor census-latest
version and its three-state decision does not change.

The city identifier must remain unchanged across revisions. The origin's directed road
link, signal movement, directed corridor, and road-network/map-version binding are
copied from the first qualifying revision. A later location or map refinement remains
visible in the later revision and census audit but cannot replace the fixed origin
identity. This is an internal replay invariant, not proof that either geocode is
externally correct.

## Exact landmark state machine

Screening eligibility is issued independently of an issue-time traffic snapshot. For a
`FOUND` origin it is copied only from the as-of-issue source-event decision. When no
revision ever qualifies, the census state is retained only to account for the screened
denominator; it does not create an issue time. When an earlier scientific `UNKNOWN`
prevents a defensible first-qualification clock despite a later qualifying revision,
the event remains `ELIGIBLE` solely for routing to `ORIGIN_UNKNOWN_HOLD`. Its later
census decision remains audit information and cannot retrospectively relabel that
origin uncertainty as screened ineligibility or ordinary eligibility uncertainty.

The record-level flow is exact and mutually exclusive:

| Screening/origin and downstream condition | Disposition | Origin, snapshot, and downstream rule |
| --- | --- | --- |
| Screening state `INELIGIBLE`, including a later as-of-issue retraction after a candidate origin was found | `SCREENED_INELIGIBLE` | Record-level origin is `NOT_REQUIRED`; issue time, snapshot, and all downstream stages are null/not required. |
| Screening state `UNKNOWN` | `SCREENED_ELIGIBILITY_UNKNOWN` | No record-level origin or snapshot; no downstream traffic-state inference. |
| Screening state `ELIGIBLE` with unresolved first qualifying origin | `ORIGIN_UNKNOWN_HOLD` | Scientific origin uncertainty is retained; no issue time or snapshot is fabricated. |
| `ELIGIBLE` plus `FOUND`, but required snapshot receipt is absent | `TECHNICAL_HOLD` | Downstream stages stop. An invalid receipt raises rather than entering the manifest. |
| Valid snapshot, but issue-time cascade assessment is missing or technically invalid | `TECHNICAL_HOLD` | Other prospective rules are not evaluated. |
| Issue-time cascade `PRESENT` | `EXCLUDED_PREVALENT_CASCADE` | Event is excluded as already exhibiting the target cascade at issuance; later rules are not evaluated. |
| Issue-time cascade `UNKNOWN` | `LANDMARK_STATE_UNKNOWN_HOLD` | Scientific uncertainty is retained; later rules are not evaluated. |
| Issue-time cascade `ABSENT`, but other prospective-rule assessment is missing or technically invalid | `TECHNICAL_HOLD` | No admission is inferred. |
| Other prospective rules `FAIL` | `OTHER_PROSPECTIVE_RULE_FAILED` | Event is excluded by the prespecified prospective rules. |
| Other prospective rules `UNKNOWN` | `OTHER_PROSPECTIVE_RULE_UNKNOWN_HOLD` | Scientific uncertainty is retained. |
| Other prospective rules `PASS` | `ADMITTED` | Event enters the candidate primary prospective risk set. |

An `ELIGIBLE` state with origin status `NOT_REQUIRED` is inconsistent and rejected.
Only `ELIGIBLE` plus `FOUND` can require a snapshot. Although the foundation bridge
retains the first qualifying history for audit when the as-of-issue revision later
becomes `INELIGIBLE` or `UNKNOWN`, the v0.2 landmark record deliberately copies no
origin, issue time, or snapshot for those non-admitted screening states.

## Artifact dependency graph

```mermaid
flowchart TD
    SRC["Event source registration"] --> IDX["Census-bounded immutable source index"]
    CEN["Event census specification"] --> IDX
    POL["Draft source-event classifier policy"] --> PVR["Per-version qualification receipts"]
    IDX --> PVR
    LCR["Census-latest classification receipts"] --> ORG["Origin and eligibility foundation bridge"]
    PVR --> ORG
    ROSTER["Complete source-screened roster bridge"] --> ORG
    TAU["Candidate tau0 specification"] --> ORG
    IDX --> ORG

    ORG --> ELI["Per-event screening eligibility assessment"]
    ELI -->|"only ELIGIBLE + FOUND"| SEL["Issue-time snapshot-selection receipt"]
    IDX --> SEL
    UNI["Caller-declared complete observation-version universe"] --> SEL
    SEL --> SNAP["Mechanically selected latest-as-of snapshot"]

    ELI --> REC["v0.2 landmark event record"]
    SNAP --> CAS["Issue-time traffic-cascade assessment"]
    CAS --> REC
    CAS -->|"only when cascade ABSENT"| PRO["Other prospective-rule assessment"]
    PRO --> REC
    LPOL["Unfrozen landmark candidate policy"] --> CAS
    LPOL --> PRO
    LPOL --> REC

    RSM["Complete screened-event manifest"] --> MAN["v0.2 landmark manifest"]
    ORG --> MAN
    REC --> MAN
```

Every join binds exact event identity, parent-event cluster, screened-event digest,
screening-record digest, policy digest, origin-row digest, and relevant upstream
artifact digest. The final manifest requires exactly one v0.2 record for every event
in both the screened-event manifest and origin bridge. It recomputes counts for
eligibility, foundation origin, record origin, snapshot status, issue-time cascade,
other prospective rules, final disposition, admitted events, admitted parent-event
clusters, and technical holds.

## Later revisions cannot rewrite prospective history

For every logical source event, revision sequences must be contiguous from zero and
their `available_at` clocks must increase strictly. Per-version receipts must exactly
cover the indexed revision history, and the final receipt must exactly replay the
census-latest classification receipt. Input order is canonicalized before deterministic
replay.

Once the first defensible qualifying revision has established candidate origin fields,
later revisions can change the census-latest classification, the classification as of
issue time when available early enough, or the current location/map representation.
They cannot change:

- which immutable revision first qualified;
- that revision's `available_at` used as `t0`;
- its frozen directed traffic-location identity and map binding;
- the candidate offset used to calculate `issue_at`; or
- which revisions and traffic observations were knowable by `issue_at`.

A post-issue or post-origin retraction remains audit evidence and may affect later
descriptive analyses, but it is not backdated into the prospective information set.
A revision available before issue is not ignored: it becomes the as-of-issue source
state even when it reverses qualification.

## Complete observation-version universe and latest-as-of rule

The snapshot-selection builder accepts an immutable tuple of
`ImmutableIssueTimeRecord` objects as the caller-declared observation-version universe.
The universe is bounded and nonempty and must satisfy all of the following:

- unique record identifiers and record digests;
- unique logical-observation/revision pairs;
- exact contiguous revisions from zero for every logical observation;
- strictly increasing `available_at` across revisions of one observation;
- canonical ordering and valid immutable-record chronology; and
- exact coverage of every indexed source-event revision for the focal event, including
  the source record identifier, raw-record digest, revision number, and source clocks.

At `issue_at`, the builder partitions the declared universe without dropping rows:

```text
selected latest pre-issue records
+ superseded pre-issue records
+ post-issue records
= complete caller-declared universe
```

For each logical observation with at least one record available by issue time, exactly
the latest such record is selected. Earlier available revisions are retained in the
superseded partition, and every record with `available_at > issue_at` is retained in the
post-issue partition. Counts and canonical digests bind all three partitions. The
attached v0.1 `IssueTimeSnapshot` is regenerated only from the selected records; callers
cannot substitute a separately constructed snapshot. The selected source-event record
must exactly equal the bridge's latest indexed as-of-issue version.

The word “complete” here means complete relative to the tuple supplied by the caller
and exact relative to the focal event's local source index. The generic module cannot
independently prove that all external detector, signal-controller, connected-vehicle,
road-authority, weather, or other relevant urban traffic observations were acquired.
`observation_universe_completeness_verified` therefore remains false. A locally valid
selection receipt cannot be used as evidence of external data completeness.

## Scientific `UNKNOWN` versus technical failure

Scientific `UNKNOWN` is a valid, explicit state supported by a well-formed receipt. It
can arise in source-event qualification, issue-time cascade adjudication, or other
prospective-rule assessment. It remains in the complete denominator and maps to a
named scientific hold. It is never coerced to `PRESENT`, `ABSENT`, `ELIGIBLE`, or
`INELIGIBLE`, and it is never removed by a complete-case filter.

Technical failure means that a required artifact cannot be trusted or evaluated: for
example, missing or extra revision receipts, a digest mismatch, malformed timestamps,
noncontiguous revision history, incomplete source lineage, missing required snapshot,
invalid schema, or unavailable downstream assessment. Technical missingness in the
origin foundation aborts construction. At the successor landmark stages, an explicitly
missing required artifact produces `TECHNICAL_HOLD`, while an invalid snapshot artifact
is rejected outright. Technical failure must never be recoded as scientific
`UNKNOWN`, because doing so would change the scientific denominator and uncertainty
interpretation.

## Deterministic integrity boundary

The modules use exact built-in scalar and artifact types, canonical newline-terminated
UTF-8 JSON, lowercase SHA-256 identities, bounded inputs, canonical sorting, factory-only
construction, immutable sealed fields, exact roster coverage, and full regeneration in
public validators. The origin bridge, snapshot-selection receipt, landmark event record,
and landmark manifest also retain their exact factory-bound parent artifacts and repeat
deterministic dependency replay when read. These controls make accidental or
adversarial local drift observable for the supplied objects.

They do not authenticate an external data provider, prove that an internally consistent
record is true, establish a trusted timestamp, provide a digital signature, verify a
scheduler claim, certify a source-specific extractor, or resolve the threat of false but
self-consistent caller declarations. A digest proves equality to bytes, not truth,
lawfulness, scientific relevance, or independence.

## Heterogeneous machine configuration audit

Machine configuration can affect scientific results. SUMO execution, traffic-demand
realizations, PINN training, GPU kernels, multithreaded numerical libraries, compiler
choices, CPU instruction sets, CUDA/cuDNN versions, drivers, reduced-precision modes,
and floating-point reduction order can alter trajectories, optimization convergence,
failure rates, and aggregated metrics even when nominal seeds match.

The two modules audited here primarily perform canonical metadata processing and should
replay byte-identically under the same supported Python semantics. That property does
not make downstream simulation or PINN results machine-independent. When workloads are
distributed across CPU and GPU hosts, the required audit rule is:

1. capture stable runtime and hardware identity plus pre/post transient environment
   evidence for every run;
2. preserve machine/runtime identity as a separate analysis stratum;
3. run same-host repeatability canaries and keep scenario and domain-separated seed
   assignments fixed;
4. compare candidate and comparator methods on the same host with paired scenarios and
   seeds before any cross-host comparison;
5. repeat paired contrasts on another qualified machine using prospectively specified,
   metric-specific numerical and practical-equivalence tolerances; and
6. never concatenate or naively average results from heterogeneous machine strata.

Hardware is not a new independent traffic event, city, road-network replicate, or
scientific sampling unit. Cross-machine differences are numerical-sensitivity evidence
unless the scientific estimand prospectively defines otherwise. Machine names,
scheduler claims, and equal seeds do not establish equivalence. Server addresses,
accounts, credentials, and private paths must never enter this archive. The companion
[compute-environment and cross-machine sensitivity protocol](compute_environment_and_cross_machine_sensitivity_v0.1.md)
defines the detailed R0/R1/R2 evidence sequence.

## Focused tests and required validation

The focused origin suite is
`tests/evaluation/test_fh1_origin_landmark_bridge.py`. It exercises first qualification
after ineligibility, earlier scientific uncertainty, later retraction or unresolved
classification, later map/location refinement, all three as-of-issue eligibility
states, no-qualifying-version histories, input-order determinism, offset bounds and
datetime overflow, cutoff chronology, exact revision coverage, latest-receipt replay,
evidence digest binding, non-authorization, factory-only construction, and rehashed
tampering attempts.

The required focused successor-suite path is
`tests/evaluation/test_fh1_landmark_risk_set_v02.py`. Its presence and passing status
must be verified against the exact milestone tree; absence blocks milestone admission.
It must cover the full disposition table, the rule that only as-of-issue `ELIGIBLE` plus
`FOUND` can receive a snapshot, exact source-index lineage, complete universe
partitioning, latest-as-of selection, post-issue exclusion, superseded-revision
retention, caller-built snapshot rejection, dependency substitution, exact manifest
coverage and counts, deterministic replay, non-authorization, and serialized tampering.

The required commands from the repository root are:

```powershell
python -m ruff check src/cascade_pinn/evaluation/fh1_origin_landmark_bridge.py src/cascade_pinn/evaluation/fh1_landmark_risk_set_v02.py tests/evaluation/test_fh1_origin_landmark_bridge.py tests/evaluation/test_fh1_landmark_risk_set_v02.py
python -m ruff format --check src/cascade_pinn/evaluation/fh1_origin_landmark_bridge.py src/cascade_pinn/evaluation/fh1_landmark_risk_set_v02.py tests/evaluation/test_fh1_origin_landmark_bridge.py tests/evaluation/test_fh1_landmark_risk_set_v02.py
python -m py_compile src/cascade_pinn/evaluation/fh1_origin_landmark_bridge.py src/cascade_pinn/evaluation/fh1_landmark_risk_set_v02.py
python -m pytest -q tests/evaluation/test_fh1_origin_landmark_bridge.py tests/evaluation/test_fh1_landmark_risk_set_v02.py
python -m pytest -q tests/evaluation
python -m pytest -q
```

No passing count is asserted in this record until those commands have been run against
the exact committed tree. Focused success does not replace the evaluation suite,
repository-wide regression, checksum verification, or external scientific validation.

## Persistent external blockers

The following conditions remain open even when every local validator and test passes:

- the candidate offset, source-event classifier, issue-time classifier, landmark risk
  set, other prospective rules, and full statistical analysis plan are not
  prospectively frozen;
- event-source import, research use, and confirmatory use are not authorized;
- source license, access, privacy, sensitivity, and pseudonymization conditions are not
  independently cleared;
- external event-census completeness and observation-universe completeness are not
  established;
- source-specific extraction has not been independently replayed from original bytes;
- per-version qualification, the first qualifying version, eligibility transfer,
  source-event identity, frozen traffic location, and parent-event clustering are not
  independently verified;
- outcome blinding, external evidence provenance, issue-time authenticity, and
  adjudication are not independently verified;
- snapshot selection and the complete primary risk set are not independently verified;
- downstream SUMO/PINN numerical equivalence, cross-machine sensitivity, comparator
  parity, statistical power, uncertainty inference, external validation, and
  generalization across cities and road-network conditions remain to be demonstrated;
  and
- no scientific claim, confirmatory conclusion, or publication readiness is
  established by these artifacts.

Closing these items requires independent source, legal/ethical, scientific, numerical,
and statistical evidence. It cannot be achieved by changing an authority flag, adding
a digest, or obtaining a locally green test result.

## Separation from submission narrative

This document and its schema names, version numbers, state labels, digests, reason
codes, authority flags, qualification stages, locks, fingerprints, gates, internal
process thresholds, pipelines, certificates, and approval records belong only to the
non-submission reproducibility/audit archive. They must not be copied into the main
manuscript or
Supplementary Information as project-management or software-governance narrative.

Any eventual manuscript and Supplementary Information must restate the prospectively
specified scientific method in professional terminology from urban road-traffic
networks, urban traffic-signal control, traffic-control-system resilience under extreme
events, urban traffic-system simulation, causal/prospective event analysis, and
physics-informed neural networks. The scientific text should explain the traffic event
population, information-availability chronology, prospective risk-set definition,
issue-time traffic state, simulation design, PINN formulation, estimands, uncertainty,
and validation without referring to internal version gates, approval workflows,
artifact certificates, or audit-state machinery.

## Audit disposition

The present modules provide a coherent fail-closed candidate boundary between
revision-aware urban road-supply-loss ascertainment and prospective issue-time traffic
state assessment. They are suitable for continued software validation and for exposing
missing external evidence. They are not a completed study, do not establish that the
research design is scientifically sufficient, and do not by themselves support a
submission to *Nature* or a *Nature* research journal.
