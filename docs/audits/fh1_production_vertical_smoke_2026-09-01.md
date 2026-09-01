# F-H1 production vertical smoke internal audit — 2026-09-01

> **INTERNAL REPRODUCIBILITY AUDIT — NOT SUBMISSION MATERIAL**
>
> This record is excluded from the manuscript, supplementary information, figures,
> tables, cover letter, reporting summary, and all other submission materials.

## Frozen audit identity

- Bound repository commit: `44b4613`
- Audit scope: production-path software integration smoke only
- Fixed fixture dimensions: 2 parent-event clusters, 7 events, 2 algorithmic repeats,
  and 14 paired attempts
- Forecast failure-category counts (`NONE / CANDIDATE_ONLY / COMPARATOR_ONLY / JOINT`):
  `11 / 1 / 1 / 1`
- Repository checks at the recorded head: Ruff formatting/checks passed; checksum audit
  count `492`; working tree clean

The two algorithmic repeats are not independent scientific units and do not increase
the scientific sample size. The scientific-unit count remains two parent-event
clusters.

## Audited execution order

The smoke exercised the following strict public-path order:

1. Construct issue-time traffic and road-network context.
2. Produce candidate and comparator probabilities without accepting follow-up
   endpoint information through the forecast interface.
3. Seal all 14 paired prediction records in one batch.
4. Only after the sealing call returns, adjudicate each of the seven future endpoints
   exactly once.
5. Build the public score-bridge manifest.
6. Materialize parent-cluster Brier evidence through the public implementation.
7. Invoke public finite-parent-cluster inference evaluation.

The endpoint-flip test held the issue-time forecast source, failure pattern, and
receipt identities fixed while reversing future endpoint states. It verified that
the 28 embedded probability-result canonical byte records and all 14 sealed
prediction-record canonical byte records remained identical.

## Recorded verification results

| Verification target | Result | Elapsed time |
|---|---:|---:|
| Forecast fixture tests | 26 passed | 3.30 s |
| Finite-cluster inference tests | 51 passed | 88.95 s |
| Score-bridge tests | 39 passed | 288.98 s |
| Vertical baseline and strict-order test | 1 passed | 540.76 s |
| Future-endpoint flip invariance test | 1 passed | 1342.01 s |
| Quick boundary test | 1 passed | 1.50 s |

The vertical baseline duration consisted predominantly of fixture setup
(`539.18 s`). The endpoint-flip run reported `540.10 s` setup and `801.08 s` test-call
time. These timings are audit observations, not performance benchmarks.

## Scientific and operational limitations

- This is a deterministic software smoke test, not an effect-grid experiment, an
  operating-characteristic study, or confirmatory evidence.
- With only two parent-event clusters, the fixture cannot support scientific
  inference, uncertainty quantification, effect claims, power claims, or
  generalization to an urban population.
- External clock integrity, source chronology, prospective registration timing, and
  endpoint-adjudication blinding were not externally verified by this fixture.
- The forecast interface does not accept follow-up endpoint inputs; this interface
  boundary does not independently establish the chronology or semantics of opaque
  externally supplied source bytes.
- No cross-machine, cross-architecture, cross-operating-system, accelerator, or
  numerical-environment equivalence claim was tested or established.
- Passing results authorize neither a scientific claim nor submission to a journal.
- This audit record and its internal workflow language must not enter any paper or
  supplementary-material narrative.

## Performance gap and next-batch direction

The public-path vertical tests remain slow: a baseline build requires roughly nine
minutes, and the counterfactual endpoint-flip check requires more than twenty-two
minutes because it includes the baseline fixture plus a second complete build. This
is an unresolved performance gap.

The next optimization batch should profile public validation/materialization call
counts and wall time by seal, manifest, Brier-evidence, inference, and deterministic
replay stage. Candidate work should focus on eliminating demonstrably redundant
same-call re-materialization while preserving fresh public replay, exact attachment
binding, fail-closed tamper detection, and the issue-time/seal/endpoint ordering.
No such next-batch optimization is claimed as completed in this record.
