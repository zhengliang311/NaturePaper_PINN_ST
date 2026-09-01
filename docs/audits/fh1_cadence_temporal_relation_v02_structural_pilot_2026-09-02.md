# F-H1 cadence temporal-relation v0.2 structural pilot audit — 2026-09-02

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `6d590e5`.
> **Declared implementation scope:** pure adjacent actual requested-window
> classification only.
> **Scientific authority:** none. This record does not establish that an urban
> road-traffic request was transmitted, that a response came from the declared
> source, that the source applied the requested interval, that traffic events were
> completely enumerated, that a cadence plan was prospectively retained, or that any
> traffic-signal-control, traffic-system-resilience, simulation, PINN, predictive, or
> causal hypothesis was tested.

## Scope and version boundary

Commit `6d590e5` adds
`src/cascade_pinn/evaluation/fh1_cadence_temporal_relation_v02.py`, a constant-space,
no-I/O classifier for the relation between the distinct actual requested-window
state of one cadence slot and that of its immediately preceding slot. The module is
the minimal versioned successor needed to retain an observed start-boundary,
end-boundary, or joint endpoint regression as explicit deviation evidence rather
than rejecting it or describing it as an ordinary forward overlap.

The implementation does not derive slot assignment, receipt order, window-file
digests, distinct-window cardinality, or adjacency. The caller remains responsible
for deriving those inputs mechanically from the complete cadence evidence. The
classifier does not construct a v0.2 cadence plan, slot outcome, reconciliation ID,
reconciliation manifest, or anchor-validation report. It neither changes the frozen
v0.1 relation vocabulary nor authorizes v0.1/v0.2 mixing.

The versioned protocol delta is recorded separately in
`docs/reproducibility/fh1_cadence_slot_reconciliation_v0.2.md`. This audit binds only
the classifier implementation at `6d590e5`; it is not an implementation audit for
the still-absent v0.2 plan, outcome, reconciliation, or external-anchor layers.

## Exact input state and digest-distinct cardinality

`FH1CadenceDistinctWindowStateV02` is an immutable three-field value:

```text
distinct_window_count
window_start_at
window_end_at
```

`distinct_window_count` is the number of distinct complete-file SHA-256 digests of
actual `FH1-REQUESTED-WINDOW-v0.1` artifacts assigned to one slot. Multiple receipts
that bind the same complete window file therefore retain count one. Count zero means
no recorded attempt supplies an actual window. A count greater than one means that
selecting one observed window would be ambiguous. It is not a receipt count and is
not inferred from interval text alone.

Endpoints are present exactly when the count is one and are null otherwise. A unique
window must use the repository's exact six-microsecond canonical UTC representation
and satisfy `window_start_at < window_end_at`. Counts and slot indexes must be exact
integers rather than Booleans or integer-like substitutes. The cardinality cap is
the retained-receipt-per-slot cap of the frozen artifact index, and the slot-index
cap is the cadence-plan slot cap minus one. The classifier revalidates a supplied
state at use time rather than relying only on dataclass construction.

These checks establish input shape only. They do not prove that the count was
derived from a complete corpus, that SHA-256 references possess their preimages,
that the supplied previous state belongs to the immediately preceding plan slot, or
that either requested interval was executed by the traffic-data source.

## Frozen ten-state relation

The classifier returns exactly one of ten string states:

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

Classification uses the following strict precedence after all supplied state is
structurally validated:

| Priority | Mechanical condition | Returned relation |
|---:|---|---|
| 1 | current distinct-window count is zero | `NOT_EVALUABLE_NO_ATTEMPT` |
| 2 | current count is greater than one | `NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS` |
| 3 | current count is one and current slot index is zero | `GENESIS` |
| 4 | both slots are non-genesis, current count is one, and previous count is zero | `NOT_EVALUABLE_MISSING_ADJACENT_ATTEMPT` |
| 5 | both slots are non-genesis, current count is one, and previous count is greater than one | `NOT_EVALUABLE_MULTIPLE_DISTINCT_WINDOWS` |
| 6 | both windows are unique and both current endpoints are strictly earlier than their previous counterparts | `BOTH_ENDPOINTS_REGRESSION` |
| 7 | both windows are unique and only the current start is strictly earlier | `START_ENDPOINT_REGRESSION` |
| 8 | both windows are unique and only the current end is strictly earlier | `END_ENDPOINT_REGRESSION` |
| 9 | neither endpoint regresses and previous end equals current start | `CONTIGUOUS` |
| 10 | neither endpoint regresses and previous end is earlier than current start | `GAP` |
| 11 | neither endpoint regresses and previous end is later than current start | `OVERLAP` |

Priority rows 1–2 intentionally precede genesis and previous-slot cardinality. The
three regression rows intentionally precede ordinary interval adjacency. Equality
of corresponding starts or ends is not regression. A regression is returned as a
valid observed relation state; it is not raised as malformed evidence.

## Half-open boundary semantics

Every classified interval is half-open, `[start, end)`. Thus
`previous_end == current_start` is exact contiguity with zero intersection;
`previous_end == current_start + 1 microsecond` is a one-microsecond overlap; and
`previous_end + 1 microsecond == current_start` is a one-microsecond gap. Only after
excluding all endpoint regression does the previous-end/current-start comparison
derive `CONTIGUOUS`, `GAP`, or `OVERLAP`.

Exact repeated windows, same-start expansion, same-end strict suffix, and normal
forward sliding overlap remain ordinary overlap because neither endpoint regresses.
Start-only, end-only, and joint regressions remain distinct even when a comparison
of only the previous end with the current start would otherwise appear to indicate
overlap. A wholly backward, non-overlapping current window is therefore retained as
`BOTH_ENDPOINTS_REGRESSION`, not relabelled as a forward gap or malformed input.

## Resource semantics

The classifier holds two validated window states and a fixed number of parsed
timestamps and comparisons. Its work and additional storage are `O(1)` with respect
to plan length, receipt count, segment count, and artifact-index size. It performs no
file, network, source, database, or clock I/O. This constant-space property does not
extend to the upstream work required to reproduce the plan, corpus cut, segment
chain, artifact index, or digest-distinct states.

## Verification evidence

- Directed temporal-relation suite: **75 passed**.
- Cadence-plan plus bounded artifact-index regression: **154 passed**.
- Combined executed total: **229 passed**.
- Ruff lint checking, Ruff format checking, Python bytecode compilation, and Git
  whitespace/diff checking passed.
- The bound HEAD snapshot verified **533 tracked checksum entries** under the
  repository checksum policy.

The directed cases cover all ten returned states and the complete priority table;
slot zero with absent, unique, and multiple current windows; required absence of a
previous state at genesis and required presence later; current-versus-previous
missing and multiple combinations; digest-distinct count boundaries at zero, one,
two, the cap, and outside both bounds; null/non-null endpoint coherence; exact-type
rejection including Boolean integer impersonation; canonical UTC syntax; invalid,
empty, and reversed intervals; exact contiguity; one-microsecond gap and overlap;
exact repeats; same-start expansion; same-end strict suffix; normal overlap;
start-only, end-only, and both-endpoint regression; equality of the non-regressing
counterpart; one-microsecond endpoint regression; wholly backward non-overlap; and
revalidation of an immutability-bypassed state.

The plan/index regression confirms that the new module does not reinterpret the
frozen v0.1 expected-window or artifact-index codecs. The style, compilation, diff,
and checksum checks establish repository consistency only. None is an independent
traffic experiment, external replication, real-source validation, or finding about
machine-independent scientific equivalence.

## Evidence and implementation still absent

1. A factory-issued `FH1-CADENCE-PLAN-MANIFEST-v0.2` and a validator for its complete
   schema, semantic preimages, body hash, complete-file identity, and lineage.
2. A v0.2 slot-outcome constructor that derives distinct-window states from the
   complete cut-bound artifact corpus and applies the versioned assessment states.
3. A v0.2 reconciliation-ID and reconciliation-manifest implementation with exact
   byte, count, hash, compatibility, and conformance replay.
4. Policy-specific external-anchor validation, independent retention, and evidence
   that a planned observation period was prospectively covered.
5. Raw-response and parser-input replay, traffic-source authenticity, requested-
   interval execution, pagination and schema truth, and complete urban road-event
   ascertainment.
6. Lawful prospective collection, traffic-signal-control simulation, PINN training
   or evaluation, resilience estimation under extreme traffic events, predictive
   assessment, causal inference, or publication-level scientific evidence.

The implementation therefore closes only the pure adjacent-window relation
enumeration gap. All schema-version, verification-stage, execution, checksum, and
internal project-control terminology remains confined to the reproducibility archive
and must not enter the manuscript or Supplementary Information.
