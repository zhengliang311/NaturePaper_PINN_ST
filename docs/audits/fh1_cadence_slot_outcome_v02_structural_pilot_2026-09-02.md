# F-H1 cadence slot outcome v0.2 structural pilot audit — 2026-09-02

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commits:** initial slot outcomes `981ec8b`; serialized-
> resource hardening and evidence head `71307ee`.
> **Structural review:** no open P0 or P1 finding within the declared bounded,
> homogeneous, offline slot-outcome scope.
> **Scientific authority:** none. This record does not establish that an urban
> road-traffic request was transmitted or executed by a declared source, that the
> supplied evidence was retained independently, that traffic events were completely
> enumerated, or that any traffic-signal-control, resilience, simulation, PINN,
> predictive, or causal hypothesis was tested.

## Scope and exact artifact

Commit `981ec8b` implements factory-issued construction, structural loading, and
evidence validation of canonical `FH1-CADENCE-SLOT-OUTCOME-v0.2` JSONL. Exactly one
self-hashing outcome is emitted for every slot in one exact original v0.2 cadence
plan. Outcome records are ordered by contiguous `slot_index` from zero; deletion,
duplication, reordering, cross-record reconciliation-ID drift, and plan-binding
drift fail closed.

Every outcome retains the exact planned-slot identity and disposition, all assigned
attempts, the complete eight-state receipt-status count object, expected and actual
requested-window classifications, one of the ten v0.2 adjacent temporal-relation
states, and one of the sixteen v0.2 relation assessments. The five exact slot
outcomes are:

```text
ONE_RECORDED_ATTEMPT
MULTIPLE_RECORDED_ATTEMPTS
NO_RECORDED_ATTEMPT
PREDECLARED_SUSPENSION
UNEXPECTED_ATTEMPT_DURING_SUSPENSION
```

The artifact records supplied evidence at the declared cut. It is not a
reconciliation manifest, external-anchor report, source-authentication result,
cadence-conformance determination, or scientific result.

## Complete mechanical derivation and evidence binding

The builder accepts only an exact factory-issued original v0.2 plan, its exact
original corpus-cut bundle, complete artifact-index JSONL, the complete ordered
segment corpus, and the complete receipt-artifact mapping. It mechanically derives
the v0.2 reconciliation identity through the original-plan/original-cut v0.2
artifact-index bridge. There is no argument for a caller-supplied reconciliation ID,
plan binding, slot aggregate, timing class, window cardinality, temporal relation,
or assessment.

The cut must bind the complete original v0.2 plan file. The implementation replays
the planned-slot files, expected requested-window files, v0.2 receipts, v0.3 segment
chain, complete actual requested-window files, transport manifests, and every
artifact-index record. A v0.1 plan, private surrogate plan, shadow cut, body digest,
foreign complete-file digest, omitted or duplicated receipt, orphaned mapping,
changed requested-window artifact, changed transport artifact, or incomplete index
cannot issue an outcome corpus.

Evidence is captured as complete canonical bytes before reconciliation-identity
derivation, revalidated and compared after identity replay, and revalidated again
after outcome derivation. A valid plan-only, cut-only, or joint sealed-storage
replacement after identity replay is therefore rejected even when the replacement
would reproduce identical lower artifact-index JSONL. The outcome bytes are derived
only from the initial immutable snapshot and the exact factory-issued identity.

Attempts are ranked solely by `global_receipt_position`; caller enumeration and
attempt clocks do not affect rank. Every global position must occur exactly once and
form `0..receipt_count-1`. Duplicate positions are rejected before insertion into
the global replay map. In global order, `(segment_index, segment_position)` must
start at `(0, 0)`, advance contiguously within a segment, and advance to exactly the
next segment with position reset to zero. Global position, segment position, total
receipt count, segment count, and per-slot attempt count retain their frozen
lower-layer bounds.

The frozen receipt and segment contracts order attempts by nondecreasing
`started_at` and require nondecreasing `ledger_observed_at`. The self-contained
loader reproduces both monotonic-clock checks after restoring global receipt order;
completion and retrieval clocks remain allowed to overlap across attempts. Within
each attempt it separately requires
`started_at <= completed_at <= retrieved_at <= ledger_observed_at`.

## Timing derivation and bounded integer satisfiability

For evidence-backed construction, timing classes are derived from exact canonical
UTC clocks and the plan's frozen integer-microsecond tolerances. Start timing uses
inclusive early and late on-time boundaries; completion is on time at exact deadline
equality. Timing remains orthogonal to acquisition status, so an outage receipt can
also be early, on time, or late.

The structural loader does not possess the external plan bytes, but it rejects every
timing contradiction decidable from the outcome corpus itself. For each attempt it
recovers the implied due time as the exact integer relation
`started_at - start_delta_microseconds`. All attempts in one slot must imply the same
due time. `EARLY` requires a negative delta and `LATE` a positive delta. Two or more
observed slots must imply one uniform positive integer cadence whose due-time
differences exactly equal slot-index differences times that cadence. With one
observed slot, cadence is not inferred as evidence; cadence one is used only as the
most permissive witness for existence of some bounded internal plan. With no
observed slot, a compatible internal plan remains selectable.

Across the complete corpus, the loader solves integer feasibility for one shared
early tolerance `E`, late tolerance `L`, and completion deadline `D`, with
`E >= 0`, `L >= 0`, `D >= 1`, and `L <= D`. The exact classification inequalities
are retained:

```text
EARLY:   start_delta < -E
ON_TIME: -E <= start_delta <= L
LATE:    start_delta > L

completion ON_TIME: completed_at - due_at <= D
completion LATE:    completed_at - due_at > D
```

The inferred timeline must admit a canonical slot-zero due time and a canonical
plan end strictly after the last due slot. A plan end is not required to align with
the next cadence instant: the minimal existence condition is that `due_tail` is
earlier than `datetime_max`. This correctly retains legal plans whose final cadence
period is partial.
Timestamp headroom is joined to the classification bounds by requiring
`E <= due_zero - datetime_min` and both `L` and `D` to be no greater than
`datetime_max - due_tail`. All calculations use integer ordinal, second, and
microsecond components; no floating timestamp, platform epoch, or timezone
conversion participates.

## Requested-window and adjacent-relation replay

Distinct actual windows are counted by complete requested-window file SHA-256, not
interval text or receipt multiplicity. Zero distinct files is not evaluable for no
attempt, one distinct file is exact or mismatched against the expected complete-file
digest, and more than one distinct file is not evaluable for multiple distinct
windows. Multiple attempts that bind the same complete file remain a
multiple-attempt slot outcome while retaining one evaluable actual window.

Current-slot cardinality precedes genesis and previous-slot cardinality. Current and
immediately previous predeclared suspensions retain their dedicated assessments. A
missing slot is never skipped to compare windows on either side. With unique actual
windows in adjacent slots, v0.2 retains contiguous, gap, overlap, start-endpoint
regression, end-endpoint regression, and both-endpoints regression. Endpoint
regression is an evaluable deviation rather than structural invalidity.

An as-planned genesis, contiguity, or expected overlap requires the actual start and
end endpoints to equal the expected endpoints exactly. Matching only the raw
relation category is insufficient. The structural loader recomputes all relations
that are decidable from outcome-contained digest cardinalities and classifications;
the evidence validator performs complete requested-window byte replay and rejects a
re-signed outcome whose endpoint relation or assessment differs from mechanical
derivation.

## Canonical codec, factory boundary, and resource semantics

Each outcome is one canonical UTF-8 JSON object followed by exactly one LF, with no
CR, BOM, duplicate key, unknown key, non-finite value, alternate whitespace, or
foreign version marker. Its `outcome_body_sha256` covers the exact canonical body.
The JSONL loader requires exact `bytes`, complete contiguous records, exact schemas,
bounded integers, canonical UTC timestamps, lowercase digests, complete count
objects, and internally consistent disposition, attempt, timing, window, segment,
and clock states.

Instances can be issued only by the module factory. Public access rechecks exact
concrete type, provenance, canonical sealed bytes, complete corpus structure, and
every self-hash. Duck-typed reconciliation identities, subclasses, replaced sealed
storage, and replaced provenance cannot cross the factory boundary. Structural
loading deliberately has less authority than evidence validation: successful
loading establishes only self-contained canonical structure, while evidence
validation reconstructs the complete corpus mechanically and requires byte equality.

One outcome record is capped at 32 MiB and one JSONL corpus at 4 GiB. The default
serialized in-memory budget is 64 MiB. For a standalone load or build, let `N` be
the complete outcome JSONL byte count and `Rmax` the largest LF-terminated outcome
record. The exact serialized-residency requirement is `2N + Rmax`: parser input plus
complete record snapshots plus one current canonical-record temporary, or generated
record parts plus final concatenation followed by the same factory replay peak. The
parser obtains `Rmax` with a no-copy LF-offset scan after framing, record-count, and
per-record caps pass, but before any record slice is allocated.

For evidence validation, let `N` be the retained supplied JSONL byte count and `M`
the mechanically regenerated JSONL byte count. Regeneration and final direct byte
comparison require `N + 2M + Rmax_generated`. The initial supplied parse separately
requires `2N + Rmax_supplied`, so unequal supplied and regenerated lengths are
covered by the greater of these two phase requirements. The validator compares the
already structurally validated original supplied bytes directly with regenerated
canonical bytes; it does not reparse a supplied factory artifact during the final
comparison. This serialized measure does not claim a process-RSS bound and excludes
Python object overhead, already caller-resident non-outcome evidence, and lower-layer
replay objects.

Evidence outer tuple extents are checked before allocating snapshot lists. If the
selected serialized-residency budget is insufficient, the exact
`FH1CadenceSlotOutcomeV02StreamingRequired` condition reports required and selected
bytes. Lower-layer streaming-required conditions and `MemoryError` retain their
resource meaning rather than being relabelled as structural invalidity. A future
streaming writer may evaluate evidence that the current bounded in-memory outcome
writer cannot; resource exhaustion establishes neither validity nor invalidity.

## Review findings and corrections

Read-only adversarial review and attack tests identified and closed the following
material structural issues before the bound evidence head:

1. The first structural loader verified canonical encoding and self-hashes but did
   not recompute every contradiction decidable from outcome-contained attempt
   digests, disposition, expected-window digest, and adjacent cardinalities. The
   loader now recomputes these states and rejects re-signed internal contradictions;
   endpoint relations requiring actual window bytes remain the evidence validator's
   authority.
2. Evidence snapshot construction initially checked segment and receipt-artifact
   outer bounds after iterable materialization. Both extents are now checked before
   list allocation. Reconciliation identity also now requires the exact factory-
   issued identity type.
3. Timing labels were initially validated individually but not as one shared cadence
   plan. The loader now performs full integer satisfiability for implied due times,
   cadence, `E`, `L`, `D`, sign boundaries, same-slot agreement, and timestamp
   headroom. Re-signed attacks cover sign reversal, within-slot due drift,
   cross-slot cadence drift, incompatible early and late tolerances, and completion
   deadline conflicts.
4. Timeline existence initially omitted slot-zero and tail extrapolation. It now
   rejects a nonzero observed slot at the timestamp minimum, fixed-cadence head or
   tail overflow, and insufficient early, late, or deadline headroom.
5. The first tail check then treated `due_zero + slot_count * cadence` as the only
   possible plan end. That would falsely reject a valid partial final cadence period.
   The check now requires only `due_tail < datetime_max`. A real v0.2 plan-builder
   regression case with cadence 10 microseconds, `due_zero = max - 11 microseconds`,
   `due_tail = max - 1 microsecond`, and `plan_end = max` passes complete
   evidence-to-outcome construction and loading; a true `due_tail = max` case fails.
6. Final self-contained review added explicit total-receipt and position bounds,
   duplicate-global-position rejection before mapping, complete segment-position
   replay, and nondecreasing start and observation clocks in global receipt order.
7. Final resource review found one P1 undercount: parser and generator budgets counted
   two complete JSONL copies but omitted the largest simultaneous canonical-record
   temporary. Follow-up commit `71307ee` performs a no-copy LF scan before record
   slicing, sets standalone parser and builder requirements to `2N + Rmax`, and sets
   validation regeneration to supplied `N + 2M + Rmax_generated`. It also replaces
   final supplied-artifact reparsing with direct comparison against already validated
   original bytes. Required-minus-one and exact-required tests now cover load, build,
   validation, unequal supplied and regenerated lengths, a near-32-MiB single record,
   structural framing and cap precedence, lower-layer streaming conditions, and
   unwrapped `MemoryError`.

Independent final read-only review reported **P0 = 0** and **P1 = 0** after these
corrections.

## Verification evidence

- Final directed slot-outcome suite: **53 passed in 5.70 s**.
- Root ten-file cross-layer suite: **488 passed, 1 skipped in 13.87 s**. The skipped
  case remains a skip and is not counted as a pass.
- An additional seven-file outcome-focused cross-layer selection: **318 passed in
  11.02 s**.
- Ruff lint and format checks and Git whitespace checks passed for the implementation
  and directed test files.
- The bound HEAD passed repository checksum verification for **549** tracked files.
- Independent final resource review reproduced the **7** resource-focused tests and
  reported **P0 = 0** and **P1 = 0**.

The exact root directed command was:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest tests/evaluation/test_fh1_cadence_slot_outcome_v02.py --basetemp 'C:\tmp\naturepinn_outcome_v02_resourcefix_directed' -p no:cacheprovider
```

The exact root ten-file command was:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest tests/evaluation/test_fh1_cadence_slot_outcome_v02.py tests/evaluation/test_fh1_cadence_reconciliation_identity_v02.py tests/evaluation/test_fh1_discovery_poll_corpus_cut_v01.py tests/evaluation/test_fh1_cadence_artifact_index_v02_bridge.py tests/repro/test_fh1_cadence_artifact_index_streaming_v02_bridge.py tests/evaluation/test_fh1_cadence_plan_v02.py tests/evaluation/test_fh1_cadence_plan_v01.py tests/evaluation/test_fh1_cadence_artifact_index_v01.py tests/evaluation/test_fh1_cadence_temporal_relation_v02.py tests/repro/test_fh1_cadence_artifact_index_streaming_v01.py --basetemp 'C:\tmp\naturepinn_outcome_v02_resourcefix_broad' -p no:cacheprovider
```

The additional seven-file selection was:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest tests/evaluation/test_fh1_cadence_slot_outcome_v02.py tests/evaluation/test_fh1_cadence_reconciliation_identity_v02.py tests/evaluation/test_fh1_cadence_artifact_index_v02_bridge.py tests/evaluation/test_fh1_cadence_plan_v02.py tests/evaluation/test_fh1_cadence_temporal_relation_v02.py tests/evaluation/test_fh1_cadence_artifact_index_v01.py tests/evaluation/test_fh1_discovery_poll_corpus_cut_v01.py --basetemp 'C:\tmp\fh1_slot_outcome_v02_resource_cross' -p no:cacheprovider -q
```

The exact static checks were:

```powershell
& '.\.venv\Scripts\python.exe' -m ruff check src/cascade_pinn/evaluation/fh1_cadence_slot_outcome_v02.py tests/evaluation/test_fh1_cadence_slot_outcome_v02.py
& '.\.venv\Scripts\python.exe' -m ruff format --check src/cascade_pinn/evaluation/fh1_cadence_slot_outcome_v02.py tests/evaluation/test_fh1_cadence_slot_outcome_v02.py
git diff --check -- src/cascade_pinn/evaluation/fh1_cadence_slot_outcome_v02.py tests/evaluation/test_fh1_cadence_slot_outcome_v02.py
```

Directed coverage includes non-empty and empty cuts; all five slot outcomes; all
eight receipt statuses; exact timing boundaries; all ten raw temporal states and
sixteen assessments; suspension precedence; exact and shifted endpoints; expected
overlap; exchange and retry counts; mapping permutation; canonical framing,
self-hash, schema, factory, exact-type, and storage attacks; v0.1 plan rejection;
valid evidence replacement during replay; outcome deletion, reordering, identity
drift, and position attacks; bounded-resource propagation; and every re-signed
timing, headroom, segment, and clock contradiction described above.

These checks establish deterministic local structure and complete mechanical replay
for supplied bytes only. They are not an independent urban road-traffic data
replication, source validation, external timestamp, requested-interval execution
proof, traffic-event completeness assessment, traffic-signal-control experiment,
road-network resilience result, simulation validation, PINN evaluation, predictive
assessment, causal inference, or publication-level scientific conclusion.

## Evidence and implementation still absent

1. `FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2` construction and replay.
2. A policy-specific external-anchor validator and independently retained plan and
   corpus-cut anchors.
3. A frozen cross-version plan-lineage or migration validator.
4. Source-specific raw-response and parser-input replay, source authentication,
   requested-interval execution, source-side schema and pagination truth, and
   complete urban road-event ascertainment.
5. A qualifying traffic-signal-control experiment, urban road-network simulation,
   PINN evaluation, resilience estimate under an extreme traffic event, predictive
   assessment, causal inference, or publication-level scientific conclusion.

All schema versions, implementation commits, verification counts, checksum records,
review priorities, and internal execution terminology remain confined to the
reproducibility archive and must not enter the manuscript or Supplementary
Information.
