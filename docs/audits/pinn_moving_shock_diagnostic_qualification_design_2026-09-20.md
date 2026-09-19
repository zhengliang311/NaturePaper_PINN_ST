# Moving-shock representation-specific diagnostic qualification

## Purpose

The exact-loss oracle showed that fixed four-point face sampling rejects exact
moving entropy shocks. This zero-training experiment tests a corrected
diagnostic definition before any further PINN work. It retains the fixed
MS01--MS16 triangular-LWR problems and the 16-by-8 evaluation geometry, but it
does not force discontinuous analytical fields, smooth neural fields and
finite-volume cell averages through one numerical integration route.

## Representation-specific diagnostics

Analytical Rankine--Hugoniot fields use exact face segmentation at the known
interface crossing. Mass and Kružkov entropy fluxes are integrated on each
constant trace segment. For the triangular fundamental diagram the integrated
entropy defect is piecewise affine in the entropy parameter; its exact maximum
is attained among zero, critical density, jam density and the two trace states.
All physical shocks must have only roundoff-scale mass residuals and no resolved
positive entropy defect. Every state-swapped weak discontinuity must retain
mass balance and have at least one resolved positive entropy defect.

Smooth fields use composite eight-point Gauss--Legendre integration with the
panel sequence `1, 2, 4, 8, 16`, fixed before formal execution. At each level,
the exact maximum of that discrete entropy integral is computed from all face
values and the three fundamental-diagram breakpoints. The uncertainty is the
sum of the last two refinement differences plus a condition-scaled roundoff
term. The final difference must not exceed the preceding difference and the
uncertainty must not exceed `1e-5`, one percent of the former `1e-3` mass
diagnostic scale. No additional panel level is allowed. Failure of either rule
is `INDETERMINATE`, not a prompt to increase quadrature. Two exact travelling
waves, one on each linear flux branch, must be consistent with zero mass and
entropy residual. A free-flow wave propagated at the wrong characteristic
speed must produce a resolved mass imbalance.

Finite-volume fields use saved cell averages and native Godunov interface
fluxes. The consistent numerical Kružkov flux is

`Q_k(a,b) = G(max(a,k),max(b,k)) - G(min(a,k),min(b,k))`.

The discrete control-volume entropy functional is piecewise affine in `k`; its
maximum is evaluated at zero, critical density, jam density and all native
states touching that control volume. The 400-, 800- and 1600-cell grids align
exactly with every evaluation rectangle. Native mass and entropy checks must
hold on all three grids. Per-scenario mean L1 error must be non-increasing under
both refinements; otherwise the native diagnostic is retained but the continuum
comparator is marked indeterminate, with no fourth grid added.

These routes share a conservation-law definition, geometry and reporting
structure, but their residual magnitudes are not treated as one interchangeable
cross-representation score.

## Frozen computation

The analytical route contains 32 scenario arms, 16,384 face integrals and
16,946 exact constant-trace segments. The three smooth fields require 380,928
field-value evaluations over the full frozen refinement sequence. The
finite-volume route contains 48 server runs, 13,440 time steps and 16,128,000
cell updates. Training runs, optimizer steps and backward passes are all zero.
Only a compact JSON summary and JSON-lines log are retained.

The formal runner requires Linux and the exact server acknowledgement before
it reads the execution config, creates an output directory or constructs a
traffic solver. Local tests replace the solver constructor with a failure
sentinel and execute only configuration, geometry and formula checks.

## Decision boundary

An analytical false rejection or anti-entropy miss stops the experiment. A
smooth positive-control miss or exact-field inconsistency rejects that route;
failure of its frozen convergence rule is indeterminate. Any native
finite-volume conservation or entropy failure rejects that route, while failed
mesh convergence only makes the continuum comparison indeterminate. Full
qualification does not reverse the two earlier negative PINN cohorts, pass GP1,
authorize PINN training, or support a publication claim.
