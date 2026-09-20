# Project-native strong-form comparator qualification: prospective design

Date: 2026-09-20

Status: prospective and not executed

## Question and scope

The consumed homogeneous triangular-LWR cohort `LWR-SF-A01`--`A06` is used to
decide whether the existing project-native sigmoid strong-form PINN is a
technically adequate comparator, and whether one learnable *global* artificial
viscosity coefficient improves it without materially degrading the two
rarefaction cases. These four algorithmic seeds per scenario measure optimizer
stability; they are not independent traffic realizations and cannot enter a
future confirmation cohort.

The artificial-viscosity motivation follows Coutinho et al., *Physics-Informed
Neural Networks with Adaptive Localized Artificial Viscosity*
([arXiv:2203.08802](https://arxiv.org/abs/2203.08802)). That work includes a
learnable global-viscosity construction. The present experiment adapts only
that general idea to triangular LWR traffic flow; it is not a reproduction of
their Burgers or Buckley--Leverett experiments, and it implements no localized
viscosity map.

## Frozen comparison

Exactly two methods are compared in paired order for every scenario and seed:

1. `PROJECT_NATIVE_SIGMOID_INVISCID`, with residual
   \(\rho_t+\partial_x f(\rho)\).
2. `PROJECT_NATIVE_SIGMOID_LEARNABLE_GLOBAL_AV`, with residual
   \(\rho_t+\partial_x f(\rho)-\nu\rho_{xx}\),
   \(\nu=\operatorname{softplus}(\eta)\), initial \(\nu=0.0025\), and
   unit-weight \(\nu^2\) penalty.

Both use the v0.2 project-native profile: four hidden layers of width 64, tanh,
float64, \(\rho_j\operatorname{sigmoid}(\cdot)\), fixed 4096 interior points,
128 initial cells with four-point Gauss--Legendre cell-average quadrature, 128
boundary times per side, Adam at 0.001 for exactly 4096 steps, no early stop,
and IC/BC/PDE weights 10/10/1. The same scenario seed is reset immediately
before each method. Seed offsets are 0, 10000, 20000 and 30000.

Validation uses a fixed independent batch of the same size at step 0 and every
256 optimizer steps through step 4096. Its initial-condition cells use an
independently jittered stratified partition; its boundary times and interior
points come from a separate fixed random stream. A strict loss reduction is
required to replace the saved best state. The terminal model is evaluated
before restoring the exact best model and viscosity states.

## Evaluation and numerical reference

Terminal and restored-best states are evaluated at \(t=0,0.12,0.24\) using
400 spatial cells and four-point quadrature within every cell. Positive-time
relative L1 and relative mass errors are primary; the initial-time error is
reported separately. Shock non-detection remains `null` with a false detection
flag and is never imputed. Zero-field collapse is evaluated separately at every
snapshot; a nonzero initial field therefore cannot hide collapse at either
positive time.

For each scenario and positive time, one fresh 800-cell Godunov CTM run at CFL
0.9 supplies a mature numerical reference. Every call logs a started event and
exactly one completed or failed event; every scenario logs a reference-level
completed or failed event. The analytical triangular-LWR Riemann solution is
still the accuracy target. A failed call, a non-finite or out-of-domain field,
an unexpected field shape, or a finite-volume budget overrun terminates the
whole qualification before neural training. The reference check therefore
changes the execution decision rather than serving as a passive log. At every
positive time, the 800-cell Godunov field must also have relative L1 error no
greater than 0.015 against the analytical Riemann cell averages. This is a
consistency limit for the numerical reference and analytical target, not a
neural-method threshold; a non-finite or larger error means those references do
not agree closely enough to support comparator qualification, so execution
stops before training.

## Prospective qualification rule

Technical validity is evaluated separately for each method, so a failure of the
global-viscosity arm cannot disqualify an otherwise valid inviscid comparator.
For each method and each of `A01`--`A04`, at least three of four seeds must detect
the shock at both positive times, and the median localization error over those
fully detecting seeds must not exceed 0.02. In every scenario, at least three of
four seeds must individually satisfy both the best-state positive-time relative
L1 threshold (0.15 for shocks or 0.10 for rarefactions) and the relative mass
error threshold (0.02). The corresponding four-seed medians must satisfy the
same limits; the median check is retained and is not replaced by the count.

The global-viscosity method is selected only if it is eligible, has a lower
median of the six equally weighted scenario medians than the inviscid method,
wins at least 12 of 16 paired shock scenario-seed comparisons, and degrades
neither rarefaction scenario median by more than 5%. All lower-error comparisons
are strict. In addition, the equally weighted aggregate median must improve by
at least 0.005 in absolute relative-L1 units. This half-percentage-point
requirement is small relative to the 0.10/0.15 eligibility limits but too large
to treat floating-point jitter as a scientific advantage. Otherwise the
inviscid method is selected if eligible; if it is not, the qualification is
negative.

## Exact planned budget

- 48 neural runs, 196,608 optimizer steps and backward passes.
- 956,301,312 training network-point evaluations.
- 816 validation calls and 3,969,024 validation network-point evaluations.
- 96 terminal/best state evaluations and 460,800 metric network-point evaluations.
- 960,731,136 total neural network-point evaluations.
- 12 finite-volume calls, at most 1,926 time steps and 1,540,800 cell updates.

These values are derived and asserted from the frozen dimensions. Wall time is
recorded separately and is not treated as scientific budget.

## Claim boundary

A positive outcome selects only the comparator for later development. It does
not authorize GP1, a holdout claim, WE-PINN superiority, discontinuous-flux or
city-scale traffic claims, or publication claims. A negative outcome remains a
valid finding and ends this comparator route without changing thresholds or
replacing seeds.
