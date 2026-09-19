# GP1 finite-volume arithmetic and phase certificate design

## Purpose

The representation-specific GP1 qualification remains
`PAUSE_FINITE_VOLUME_ROUTE_REJECTED`.  This independent diagnostic does not
change that result, its thresholds or any authorization.  It asks two narrow
questions raised by the completed run:

1. Can the three binary64 entropy flags at `MS06`, `MS15` and `MS16` on the
   1600-cell grid be enclosed by measured conservative-update arithmetic?
2. What shock-to-grid phase accompanies the non-monotone L1 sequences for
   `MS07`, `MS11`, `MS12`, `MS13` and `MS14` on the existing three grids?

No other scenario or grid is evaluated.

The prior valid qualification summary recorded one positive control volume for
MS06, two for MS15 and one for MS16.  These counts are frozen inputs to this
diagnostic.  Reproducing fewer or more positive control volumes is a result
mismatch, not evidence that a missing positive was resolved.

## Arithmetic certificate

For each marked entropy case the runner searches the fixed 16-by-8 control
volume geometry and retains every Kružkov candidate whose original entropy
excess is positive.  Every positive candidate receives a targeted rational
replay.  The conservative-update enclosure is computed once per positive
control volume and shared only by candidates in that same control volume.
Consequently, one enclosed global maximum cannot hide a second unresolved
positive control volume.  The global maximum additionally retains the signed
binary64 values in the four contributing classes: top and bottom temporal
terms and right and left numerical-entropy-flux terms.  These saved values are
recombined with `math.fsum` and with an exact `Fraction.from_float` sum; other
positive candidates retain only compact scalar results.

The targeted exact replay treats every saved binary64 state and model
parameter as an exact rational number.  It recomputes the Godunov flux,
Kružkov numerical entropy flux and argmax defect with rational arithmetic.  At
every cell update in that same space-time control volume it also computes

`r_i^n = u_i^{n+1} - [u_i^n + (dt/dx)(G_{i-1/2}^n-G_{i+1/2}^n)]`.

The a-posteriori enclosure is

`dx * sum(|r_i^n|) / (rho_j * control-volume width)`.

This follows from the one-Lipschitz property of the Kružkov entropy
`|u-k|`; it is not an enlarged empirical tolerance.  A marked defect is
reported as `ARITHMETICALLY_ENCLOSED` only when the rational entropy defect is
no larger than this measured enclosure.  A marked scenario is described as
`ALL_LEGACY_POSITIVES_ENCLOSED` only if every original positive candidate is
enclosed and the observed positive-control-volume count exactly matches the
frozen 1/2/1 counts.  A count mismatch is reported separately as
`LEGACY_POSITIVE_CV_COUNT_MISMATCH`; an arithmetic miss remains
`LEGACY_POSITIVES_UNRESOLVED`.

## Phase descriptor

For each of the fifteen predeclared scenario-grid combinations, the runner
reports at 0.06, 0.12, 0.18 and 0.24 the L1 error against exact cell averages,
the analytical shock position and its fractional cell phase.  These values
describe alignment only.  They cannot change a qualification decision or
automatically replace the original mesh rule.

## Computation and outputs

The maximum computation is 18 Godunov runs, 5,640 time steps and 7,344,000 cell
updates.  The arithmetic search examines 384 control volumes and at most
170,112 Kružkov candidates.  Before seeing the result, rational replay is
bounded by the same 170,112 candidates, 384 positive-control-volume
enclosures and 2,304,000 enclosed cell updates.  Actual counts are reported.
Only the three global argmax candidates retain full raw arrays, totalling 960
values.  The expected prior positive-control-volume count is four; this is a
result-consistency count and does not change the 18-run solver budget.  The
phase route contains 60 evaluation points.  Training,
optimization and backward passes are zero.

Only `run.log` and `run-summary.json` are allowed.  Histories and checkpoints
remain in memory and are not written.  Linux and the exact server
acknowledgement are required before configuration access, output creation or
solver construction.  Local tests replace the solver constructor with a
failure sentinel and cover only configuration, formulae, arithmetic replay,
budget accounting and orchestration.

## Decision boundary

The only overall statuses are `DIAGNOSTIC_COMPLETED` and
`DIAGNOSTIC_UNRESOLVED`.  The first means every legacy-positive candidate in
all three marked scenarios fits its control volume's measured update-residual
enclosure; it does not revise GP1.  The second means at least one positive
candidate remains unexplained or any scenario does not reproduce its frozen
positive-control-volume count.
GP1 decision, PINN training and publication authorization are always false.
