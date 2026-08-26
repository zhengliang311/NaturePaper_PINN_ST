# Wright et al. (2017) Example 1 arithmetic audit

Date: 2026-08-26
Status: `INTERNAL_REPRODUCIBILITY_FINDING / NOT_PUBLISHED_ERRATUM /`
`NEEDS_EXTERNAL_MATH_REVIEW`

## Scope and source boundary

This note checks only Example 1 of Wright et al., *Transportation Research
Part B* 105 (2017), 212--234, DOI
[`10.1016/j.trb.2017.09.001`](https://doi.org/10.1016/j.trb.2017.09.001).
The primary author-hosted
[`PDF`](https://www.me.berkeley.edu/~horowitz/Publications_files/All_papers_numbered/Wright_node_models_transportation_networks_Transportation_research_B_2017.pdf)
was transcribed from printed pages 226--229. The executable transcription is
`tests/reference/test_wright_2017_partial_fifo_example.py`.

This is an internal reproducibility finding. It has not been reviewed by an
independent mathematician, confirmed by the authors, or published as an
erratum. It must not be described as a known error in the literature until
that review and author contact occur.

## Frozen transcription

For inputs 1--4 and outputs 5--8, the paper gives

```text
S = (500, 2000, 800, 1700)
p = (1000, 2000, 1000, 2000)
R = (1000, 2000, 1000, 2000)

beta =
[[0,    1/10, 3/10, 3/5],
 [1/20, 0,    3/20, 4/5],
 [1/8,  1/8,  0,    3/4],
 [1/17, 8/17, 8/17, 0]]
```

Inputs 1 and 3 use full FIFO. The two-lane mutual-restriction tables for
inputs 2 and 4 are transcribed literally, with empty intervals represented by
`[0,0]`. Dimensions corresponding to zero-turning movements are completed
with `[0,0]`, except for the required diagonal `[0,1]`; those entries cannot
affect a positive movement in this case.

## Direct internal contradictions

The first contradiction requires no model interpretation. Printed page 228
shows the adjustment

```text
800 - 800 * (1/2) * (1 - 644.5/800) = 772.25
```

Exact arithmetic gives `722.25`, not `772.25`.

The second contradiction concerns input 3. The paper explicitly declares the
one-lane input to be full FIFO and gives oriented demands `(100, 100, 0, 600)`.
Its Table 1 row is `(67.8, 67.8, 0, 542.6)`. The positive service fractions
are therefore `0.678`, `0.678`, and approximately `0.904333`; they are not
equal, so the printed row does not preserve full-FIFO turning fractions.

These checks establish internal inconsistency in the printed derivation and
table. They do not establish where the original authors' implementation,
typesetting, or derivation diverged.

## Exact executable recomputation

The repository's standard-library `Fraction` reference executes the frozen
single-commodity hybrid event semantics without importing NumPy or production
physics. Its five events are:

| event | duration | cumulative clock | activated constraint |
|---:|---:|---:|---|
| 1 | `1/2` | `1/2` | input 1 horizon |
| 2 | `39/211` | `289/422` | output 7 saturation |
| 3 | `765/13082` | `4862/6541` | output 8 saturation |
| 4 | `1854/32705` | `4/5` | input 3 horizon |
| 5 | `1/20` | `17/20` | input 4 horizon |

The resulting exact flow matrix, with columns 5--8, is

```text
[[0,              50,             150,            300],
 [486200/6541,    0,              43350/211,      7473200/6541],
 [607750/6541,    607750/6541,    0,              3646500/6541],
 [100,            152400/211,     136000/211,     0]]
```

The production float64 solver matches this exact matrix within the frozen
software tolerance. Eight cells differ from the printed Table 1 values, so
the finding is not responsibly summarized as a two-cell typographical fix.

The paper's separate full-FIFO Table 2 benchmark is outside this discrepancy
and remains a distinct regression test in this repository.

## Decision and next controls

1. Do not use partial-FIFO Table 1 as a numerical gold standard.
2. Retain the paper as the primary source for the model formulation and use
   exact executable invariants for implementation verification.
3. Require an independent MATH review of the transcription, interval
   completion, event trace, and exact matrix.
4. Only after that review, contact the corresponding authors with a neutral
   reproducibility query before using the word "erratum" externally.
5. Preserve both confirming and disconfirming results; this finding cannot be
   used to imply that the proposed research mechanism is empirically valid.
