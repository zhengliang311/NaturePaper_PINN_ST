# T1 downstream off-grid tensor challenge design (2026-09-20)

## Scientific question

The downstream-only experiment separated the two fixed mechanisms and selected
the target recovery profile when every reference was a member of the 54-profile
candidate library. This new result-blind challenge asks whether that finding
survives for predeclared profiles that are absent from both the original library
and the response-tensor knots.

The five-link network, known event location and onset, fundamental diagram,
source demand, two mechanism definitions, three downstream count channels,
original sparse-mask realisation, four issue times, 25 m CTM reference and
0.5-vehicle compatibility envelope are unchanged.

## References and estimator

Four pairwise-balanced off-grid profiles are fixed at
`(0.175,1875,375)`, `(0.175,2325,825)`, `(0.325,1875,825)` and
`(0.325,2325,375)`, where the coordinates are remaining supply fraction,
recovery-start time in seconds and recovery duration in seconds. Applying both
mechanisms gives eight references.

The common LTM response tensor has five knots per parameter and two mechanisms,
for 250 trajectories. It contains the previous 54-member library. Each
sensor--time output is interpolated trilinearly within the 64 parameter cells.
A deterministic four-by-four-by-four within-cell evaluation set gives 4,096
interpolated objective evaluations per search.

Every reference, candidate mechanism, information design and issue time has its
own interpolated optimum and best distinct-cell competitor. Both are re-run with
the exact LTM. A trajectory proposed more than once may be reused by its
mechanism and coordinates, but the maximum budget assumes no such reuse.

At 1500 s only mechanism separation and severity recovery are assessed. Future
recovery-start and duration values are not requirements. Estimates at 2100 and
2700 s are descriptive. The severity, recovery-start and recovery-duration
limits apply together only at 3600 s.

## Sequential execution and budget

Stage A completes the common tensor, all eight same-generator LTM references and
all issue-specific exact checks before any CTM call. Any physical invalidity,
surrogate/exact classification or ranking disagreement, correct-mechanism
envelope miss, early mechanism confusion, early severity miss, unresolved
compatible distinct-cell severity competitor, unresolved terminal parameter
competitor or terminal parameter miss stops the experiment with zero CTM
references.

Only a complete Stage A pass authorises the eight CTM references and their exact
checks. The maximum is 770 LTM and eight CTM runs, 2,800,800 solver steps,
13,860,000 LTM link-steps, 2,880,000 CTM cell-updates and 1,048,576 inexpensive
interpolated objective evaluations. Different machines or cached duplicate
proposals are computational details, not scientific replicates.

## Interpretation boundary

A pass means only that this fixed tensor-plus-trilinear estimator recovers the
eight predeclared mechanism--profile references under the retained synthetic
information design. Trilinear interpolation is not a rigorous bound excluding
hidden exact-LTM compatible regions. The experiment does not establish
continuous-domain uniqueness, performance under unknown incident location or
onset, robustness to field measurement error or structural traffic-model
mismatch, real-city validity, PINN necessity or publication readiness.
