# T1 exact-LTM off-grid inversion design (2026-09-20)

## Scientific question

The fixed trilinear response tensor failed the same-generator off-grid
challenge, including exact re-evaluations that reversed compatibility and
candidate ordering. This result-blind follow-up therefore removes that tensor
from all compatibility, ranking and pass/fail decisions. It asks whether a
finite deterministic search of the exact LTM response can recover the same
eight predeclared mechanism--profile references.

The two mechanisms, four off-grid profiles, three downstream count channels,
original sparse-mask realisation, full-information reference, four issue
times, 0.5-vehicle compatibility tolerance, physical-validity conditions and
25 m CTM reference are unchanged.

## Frozen exact search

Each mechanism first evaluates 256 points from an unscrambled three-dimensional
Halton sequence with bases 2, 3 and 5 and a fixed skip of 31. The sequence is
shared across references and contains none of the four truth coordinates. For
each reference, information design, issue time and candidate mechanism, exact
LTM residuals select two spatially separated primary starts. Both receive
coordinate pattern refinement at normalized steps 1/16, 1/32 and 1/64.

After the provisional primary solution is known, two additional starts are
selected outside a normalized L-infinity ball of radius 0.20. Their local
refinement remains outside that ball. The final primary and best separated
competitor are ranked only by exact LTM residual, with normalized coordinates
as a deterministic tie-break. All step levels are executed; caching can reuse
an identical mechanism--profile trajectory but cannot change the frozen
maximum budget.

At 1500 s, only mechanism and severity are assessed. Estimates at 2100 and
2700 s remain descriptive apart from the retained correct-mechanism
compatibility requirement. Severity, recovery-start and recovery-duration
limits apply together at 3600 s.

## Sequential execution and budget

Stage A completes the 512-trajectory exact global bank, eight same-generator
LTM references and every exact local search before any CTM call. Any Stage A
failure stops execution with zero CTM references. Only a complete Stage A pass
allows the eight Stage B CTM references.

The no-deduplication maximum is 18,952 LTM and eight CTM runs, 68,256,000
solver steps, 341,136,000 LTM link-steps, 2,880,000 CTM cell-updates and 83,968
exact objective evaluations. The realised record separately counts trajectory
runs, cache requests, search calls and objective evaluations.

## Interpretation boundary

A pass would mean only that this frozen finite-budget exact-LTM algorithm
recovers the eight predeclared references under the retained synthetic
information design. The Halton sample, four local starts and fixed pattern
steps do not prove continuous-domain global uniqueness or exclude every
unsearched compatible basin. The design does not establish robustness to
unknown event location, field measurement error, traffic-model mismatch,
real-city conditions, PINN necessity or publication readiness.
