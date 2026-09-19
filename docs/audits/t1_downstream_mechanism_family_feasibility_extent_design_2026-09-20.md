# T1 mechanism-family feasibility and parameter-set extent design (2026-09-20)

## Scientific question

Point recovery under a finite optimizer does not establish that the observed
downstream cumulative counts identify a unique mechanism or a narrow parameter
set. This exact-LTM experiment therefore estimates two finite compatibility
sets, one for supply loss and one for flow-equivalent demand contraction, and
measures lower bounds on the extent of every nonempty set. It uses the same
three downstream count channels, frozen sparse observation realization,
full-information reference and 0.5-vehicle residual tolerance as the preceding
T1 studies. No interpolated response surface or CTM calculation enters the
experiment.

## Development and holdout references

OG01--OG04 form an eight-reference development cohort after crossing four
profiles with the two generating mechanisms. The one-shot holdout contains
eight new profiles. For index `i=0,...,7`, their normalized coordinates are

`((i+0.5)/8, ((3i mod 8)+0.5)/8, ((5i mod 8)+0.5)/8)`.

These coordinates are mapped affinely to the original severity,
recovery-start and recovery-duration bounds. Each cohort is assessed at 1500 s
and 3600 s under both sparse and full observation designs, giving 32
development rows and 64 holdout rows. All 32 development rows must retain only
the generating mechanism before any holdout reference is simulated. A failed
holdout remains a failed holdout; later modifications require a newly declared
study rather than relabelling this cohort.

## Frozen finite search

Both mechanisms share a 4,096-point additively shifted Halton design with bases
2, 3 and 5, indices 1--4,096, and shifts `sqrt(2)-1`, `sqrt(3)-1` and
`sqrt(5)-2`. The design is generated without truth coordinates and contains
none of the 12 development or holdout truth profiles. For every
reference--information--time row and candidate mechanism, exact LTM residuals
select four starts separated by at least 1/16 in normalized L-infinity
distance. Each start completes six axial-search levels with steps 1/32 through
1/1024. Every evaluated global and local point is retained. The finite
compatibility set is the retained subset with maximum componentwise residual
no greater than 0.5 vehicle.

Two empty mechanism sets indicate `SEARCH_FAILURE`; two nonempty sets indicate
`MECHANISM_AMBIGUITY`; only the generating set being nonempty indicates
`FINITE_MECHANISM_SEPARATED`; and only the other set being nonempty indicates
`MECHANISM_MISCLASSIFICATION`. The fourth state is kept distinct because it is
neither an absence of candidates nor evidence of mechanism ambiguity.

## Parameter-set extent

For each nonempty mechanism set, at most two feasible anchors are chosen at
maximum pairwise normalized L-infinity distance. From each anchor, six further
axial-search levels pursue both extremes of severity at 1500 s and both
extremes of all three parameters at 3600 s while accepting only feasible moves.
All boundary-search evaluations remain in the finite set. The compact result
reports parameter spans and the normalized L-infinity diameter, not raw
trajectories or candidate tables.

The truth profile is not available to global generation, start selection,
local refinement or boundary refinement. Only after both mechanism searches
for a row finish is the generating profile added to a diagnostic diameter for
the correct mechanism. Consequently the mechanism decision and reported
search extent cannot improve by inserting the known truth.

## Maximum computation

The no-deduplication maximum comprises 24 reference trajectories, 8,192 shared
global trajectories, 27,648 local evaluations and 55,296 boundary evaluations:
91,160 LTM runs, 328,176,000 solver steps, 1,640,880,000 link-steps and 869,376
exact objective evaluations. Cache reuse may lower realized traffic evolution
but cannot expand the declared search. Machines, observation-mask seed and
deterministic search points are not scientific replicates.

## Execution and interpretation boundary

The server acknowledgement precedes contract validation, output creation and
traffic evolution. The runner writes only `run.log` and compact
`run-summary.json`. Local tests exercise sequence generation, formulas and
mocked control flow while explicitly blocking LTM and CTM calls.

Any reported span or diameter is a lower bound on the corresponding continuous
compatible-set extent, not an exhaustive description of that set. Even a
successful one-shot holdout would not establish continuous-domain
identifiability, robustness to noisy field measurements or model mismatch,
real-city performance, PINN necessity, or publication readiness.
