# F-H1 cadence reconciliation manifest v0.2 structural pilot audit — 2026-09-02

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit and evidence head:** `15c9022`.
> **Structural review:** no open P0 or P1 finding within the declared bounded,
> homogeneous, offline, no-anchor reconciliation-manifest scope.
> **Scientific authority:** none. This record does not establish source authenticity,
> request transmission, source-side interval execution, independent retention,
> complete urban road-traffic event ascertainment, traffic-signal-control-system
> resilience, simulation validity, PINN performance, prediction, or causality.

## Scope and current evidence state

Commit `15c9022` implements factory-issued construction, structural loading, and
complete evidence validation of canonical
`FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2`. The exact manifest contains the 42 fields
frozen by Section 8 of the v0.1 protocol and the homogeneous schema substitutions in
the v0.2 delta.

The current builder accepts only an exact factory-issued original v0.2 cadence plan,
its exact corpus-cut bundle, complete canonical artifact-index JSONL, the complete
ordered segment corpus, and the complete receipt-artifact mapping. It mechanically
builds one v0.2 outcome per plan slot and derives the manifest; callers cannot supply
an identity, digest, aggregate, status, conformance state, or evidence-ready time.

Policy-specific external-anchor validation is not implemented. Both report inputs
must therefore be absent, both report digests are null, both statuses are
`NOT_SUPPLIED`, and every builder-issued manifest has
`cadence_conformance = INCOMPLETE_EVIDENCE`. `evidence_ready_at` is the exact
corpus-cut time because no report validation time exists. This is a structurally
valid record of incomplete evidence, not a failed local replay and not an anchored
cadence-conformance result.

## Exact binding and complete replay

The manifest binds the complete original v0.2 plan file and planned-slot JSONL, the
complete original corpus-cut manifest and its segment/global-position endpoints,
the complete frozen v0.1 artifact-index JSONL, the plan-frozen anchor-policy digest,
the exact v0.2 reconciliation ID, and the complete generated outcome JSONL. It also
binds artifact and outcome record counts, byte counts, first/tail complete-file
digests, all slot, receipt-status, timing, window-relation, and retry aggregates,
and its own canonical body hash.

Complete validation first structurally loads the supplied manifest. It then
validates and regenerates the supplied outcome JSONL against the exact plan, cut,
segments, requested-window artifacts, transport manifests, and artifact index.
Finally it regenerates the manifest and requires byte equality for both supplied
artifacts. A structurally valid standalone manifest can only establish
self-contained canonical structure; it cannot validate any referenced digest or
future anchor report without that complete replay.

Plan, cut, index, segment, and receipt evidence is captured in complete canonical
byte snapshots before outcome replay, revalidated after outcome replay, and
revalidated again after manifest derivation. The manifest is derived only from the
initial snapshot and the mechanically summarized outcome corpus. A valid plan-only,
cut-only, joint-evidence, or redundant-field replacement during either interval is
rejected.

## Aggregate mathematics and conformance precedence

Every aggregate object has its exact complete key set and sum. The loader additionally
checks all locally decidable joint constraints. In particular:

```text
artifact_index_record_count = slot_outcome_count + 2 * receipt_count
NOT_EVALUABLE_NO_ATTEMPT = NO_RECORDED_ATTEMPT
NOT_EVALUABLE_CURRENT_PREDECLARED_SUSPENSION = PREDECLARED_SUSPENSION
NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION <= PREDECLARED_SUSPENSION
NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT <= NO_RECORDED_ATTEMPT
receipt_count <= segment_count * MAX_POLL_RECEIPTS_PER_SEGMENT
retry_edge_count <= receipt_count * MAX_RETRIES_PER_ATTEMPT
```

The five slot-outcome counts also determine exact lower and upper bounds on receipt
multiplicity. The two genesis assessments total at most one. To verify the full
linear adjacency constraint, every positive slot is abstracted as `D` when it has
multiple distinct actual-window files and `U` when it has one distinct file. If `Q`
is the multiple-distinct-window assessment count, then `Q` equals the number of `D`
slots plus the number of `D -> U` transitions. The loader solves the exact bounded
integer witness interval for the unknown `D` count while respecting the available
multiple-attempt slots and the number of `U -> U` transitions. This rejects
individually well-summed but jointly impossible records, including an adjacent
unique-window relation with only one unique positive slot.

Anchor completeness has fixed precedence. If either status is not
`VALIDATED_EXTERNAL_ANCHOR`, conformance must be `INCOMPLETE_EVIDENCE`. With two
syntactically validated statuses, any deviation visible in the manifest aggregates
requires `NONCONFORMING`. If no visible deviation exists and there is no
`NOT_EVALUABLE_PREVIOUS_PREDECLARED_SUSPENSION`, the only possible state is
`CONFORMING`. When that previous-suspension assessment is present, a current
`actual_window_match = MISMATCH` can be visible only in the outcome corpus, so the
standalone manifest loader correctly permits either conformance value; complete
evidence validation must decide it. The current builder cannot enter this future
anchored branch because non-null reports are unsupported.

## Canonical codec, factory boundary, and resources

The manifest is one bounded canonical UTF-8 JSON object followed by exactly one LF.
The loader rejects CR, missing or extra LF records, duplicate or unknown keys,
non-finite values, alternate whitespace, foreign versions, noncanonical UTC,
Boolean integer impersonation, invalid lowercase digests, self-hash drift, v0.2
identity drift, impossible endpoint/count/byte combinations, and status/report or
anchor/conformance contradictions.

Manifest and bundle instances can be issued only by their factories. Every public
manifest access rechecks exact concrete type, provenance, canonical bytes, schema,
identity, self-hash, and all self-contained mathematics. A bundle separately seals
the exact manifest and outcome bytes captured at issuance. All three bundle access
paths recheck both seals and every outcome-to-manifest aggregate. Replacing only the
manifest or outcome object with another separately valid object is rejected even
when the substituted object has been canonically re-signed.

The wrapper inherits the outcome codec's exact serialized-residency conditions.
Lower-layer artifact-index streaming requirements and outcome
`FH1CadenceSlotOutcomeV02StreamingRequired` exceptions pass through unchanged.
`MemoryError` likewise remains a resource condition and is not converted into a
claim that evidence is valid or invalid. No process-RSS, streaming manifest writer,
durable publication, or external-retention guarantee is claimed here.

## Review findings and corrections

Review found and closed two material classes of issue before the evidence head:

1. The first bundle comparison covered the manifest fields summarized from outcomes
   but did not independently seal every manifest field. Replacing the stored
   manifest with another valid, re-signed object that changed only
   `evidence_ready_at` could pass. The bundle now seals the exact issued manifest and
   outcome byte strings and checks both at every public access. Tests also replace
   valid plan/cut redundancy fields and the entire valid outcome corpus.
2. The first loader checked each aggregate's key set and sum independently but did
   not reject all contradictions visible only across aggregate objects. It also
   enforced only one direction of future two-anchor conformance. The final loader
   adds exact zero-state equalities, predecessor and multiple-window bounds, segment
   capacity, a complete linear-adjacency witness, and the decidable reverse
   conformance rule while preserving the one genuine previous-suspension ambiguity.

An initial independent read-only review reported **P0 = 0, P1 = 2** for the joint-
aggregate and decidable reverse-conformance gaps. Both finding classes were closed.
Final root re-review, the implementing-agent review, canonical attack cases, and the
cross-layer regression found no open P0 or P1 issue in the declared scope.

## Verification evidence

- Final directed manifest suite: **40 passed in 5.55 s**.
- Root eleven-file cross-layer suite: **528 passed, 1 skipped in 18.47 s**. The
  skipped case remains a skip and is not counted as a pass.
- Ruff lint, Ruff format, and Git whitespace checks passed for the implementation
  and directed tests.
- The bound HEAD passed checksum verification for **552** tracked files.
- A supplemental abstract-state enumeration covered all **97,655** sequences of
  length one through seven over zero-due, zero-suspension, distinct-multiple,
  same-window-multiple, and single-attempt states; the linear witness admitted every
  valid sequence. Exhaustive aggregate comparison through length six found no false
  admission among the checked state/count combinations. This supplemental check was
  a review calculation, not a committed scientific experiment.

The exact directed and cross-layer commands were:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest tests/evaluation/test_fh1_cadence_reconciliation_manifest_v02.py --basetemp 'C:\tmp\naturepinn_manifest_v02_root_directed_r4' -p no:cacheprovider

& '.\.venv\Scripts\python.exe' -m pytest tests/evaluation/test_fh1_cadence_reconciliation_manifest_v02.py tests/evaluation/test_fh1_cadence_slot_outcome_v02.py tests/evaluation/test_fh1_cadence_reconciliation_identity_v02.py tests/evaluation/test_fh1_discovery_poll_corpus_cut_v01.py tests/evaluation/test_fh1_cadence_artifact_index_v02_bridge.py tests/repro/test_fh1_cadence_artifact_index_streaming_v02_bridge.py tests/evaluation/test_fh1_cadence_plan_v02.py tests/evaluation/test_fh1_cadence_plan_v01.py tests/evaluation/test_fh1_cadence_artifact_index_v01.py tests/evaluation/test_fh1_cadence_temporal_relation_v02.py tests/repro/test_fh1_cadence_artifact_index_streaming_v01.py --basetemp 'C:\tmp\naturepinn_manifest_v02_root_broad_r2' -p no:cacheprovider
```

These checks establish deterministic local structure and exact replay for supplied
bytes only. They are not an independent urban road-traffic collection, source
validation, traffic signal control experiment, road-network resilience estimate,
simulation validation, PINN evaluation, predictive assessment, causal inference,
or publication-level scientific conclusion.

## Evidence and implementation still absent

1. A registered policy-specific validator for the exact external-anchor policy and
   independently retained plan and corpus-cut anchor reports.
2. Source-specific raw-response and parser-input replay, source authentication,
   requested-interval execution, source schema and pagination truth, and complete
   urban road-event ascertainment.
3. A frozen cross-version plan-lineage or migration validator.
4. A qualifying traffic-signal-control experiment, urban road-network simulation,
   PINN evaluation, resilience estimate under an extreme traffic event, predictive
   assessment, causal inference, or publication-level scientific conclusion.

All schema versions, implementation commits, verification counts, checksum records,
review priorities, internal execution terminology, and this audit itself remain
confined to the reproducibility archive and must not enter the manuscript or
Supplementary Information.
