# Contact-phase oracle: prospective audit design

Date fixed: 2026-09-20
Configuration: `configs/physics/pinn_lwr_contact_phase_oracle_v0.1.json`
Status: fixed before the first traffic evolution

## Diagnostic question

The earlier fixed-interface qualification remains negative and is not rewritten.
This independent experiment asks one narrower question: can the failed
integrated-L1 order checks be explained by the grid phase and first-order
representation of isolated linear contact waves, when both the continuum and
fully discrete solutions are known?

The experiment contains no discontinuous road parameter and no PINN. It
isolates the two linear branches of the same triangular LWR fundamental
diagram, so a positive result diagnoses a representation/phase mechanism only.

## Fixed physical problems

The fundamental diagram is

\[
q(\rho)=\min(v\rho,w(k_j-\rho)),\qquad
v=13.88888888888889\ {\rm m\,s^{-1}},\quad
w=4.166666666666667\ {\rm m\,s^{-1}},\quad
k_j=0.15\ {\rm veh\,m^{-1}}.
\]

Its derived capacity is 0.4807692307692308 veh s^-1. Two Riemann steps are
fixed at x=0 on [-2000,2000] m:

- congested contact: rho_L = k_j - 0.5 Q/w and rho_R = k_j - 0.25 Q/w;
  both states are strictly above critical density and the contact speed is -w;
- free-flow contact: rho_L = 0.5 Q/v and rho_R = 0.25 Q/v; both states are
  strictly below critical density and the contact speed is +v.

The Rankine-Hugoniot speed is checked from the derived states. Fixed initial
Riemann reservoirs are used at both external boundaries. The final observation
time is 72 s; the exact fronts remain at least 1000 m from either boundary, and
the largest possible numerical stencil extent is 1250 m.

## Numerical and analytic oracles

Five nested cell widths are fixed: 50, 25, 12.5, 6.25 and 3.125 m. For every
grid,

\[
\Delta t=0.8\Delta x/v,
\]

so the free-flow Courant number is 0.8 and the congested Courant number is
0.24. The finite-volume result uses the first-order demand-supply Godunov flux.
It is compared with both:

1. exact cell averages of the translated continuum step; and
2. the closed-form linear-upwind solution obtained from the appropriate
   binomial convolution after n steps.

For a right-going contact, the discrete left-state weight in cell j is
P(K>j), K ~ Binomial(n,0.8). For a left-going contact, the discrete
right-state weight is P(K>=-j), K ~ Binomial(n,0.24). Cell j=0 is the first
cell to the right of the initial interface. Thus the binomial oracle is
independent of the iterative Godunov update.

## Preregistered phase observations

Observations occur at the 25 common physical times t_m = 2.88m s,
m=1,...,25. The recorded phase is the fractional part of |s|t_m/Delta x.
At every grid, these times cover the full reachable phase cycle:

- the free-flow contact visits five phases, each five times;
- the congested contact visits 25 phases, each once.

No observation time, phase set, grid or tolerance may be changed after seeing
the result.

## Primary criteria and stopping rules

Each contact is evaluated separately. Integrated L1 error is first averaged
uniformly over the declared phase observations at each grid. Both Godunov and
the binomial oracle must then have strictly decreasing phase-mean error over
all five grids. A log-log least-squares regression on the finest four grids
(25, 12.5, 6.25 and 3.125 m) must have slope in [0.45,0.55] for both solutions.

Godunov and the binomial solution must agree at roundoff at every observation:
the pointwise tolerance is 4096 epsilon_64 max(1,k_j), and the integrated
tolerance is that value times the 4000 m domain length. All 10 runs must retain
0 <= rho <= k_j, satisfy relative open-boundary mass accounting <= 1e-12, and
realize the declared phase counts and budget.

A Godunov-binomial mismatch stops the experiment as an implementation failure.
A phase-cycle mismatch stops it as a design implementation failure. Failure of
monotonicity or the fixed regression interval is retained as a negative result;
no extra grid, altered phase set or relaxed tolerance is permitted.

## Exact derived budget

There are 2 contacts x 5 grids = 10 runs. The respective cell counts are 80,
160, 320, 640 and 1280, and the respective step counts are 25, 50, 100, 200
and 400. The configuration and code independently close on:

- 1,550 total finite-volume steps;
- 1,364,000 finite-volume cell updates;
- 250 scalar observation records;
- 124,000 binomial cell evaluations; and
- 124,000 continuum cell-average evaluations.

Only `run-summary.json` and `run.log` may be written; fields and checkpoints are
not retained.

## Runtime boundary

Traffic evolution is Linux-server-only and requires the exact acknowledgement
`ACK_LINUX_SERVER_ONLY_PINN_LWR_CONTACT_PHASE_ORACLE_V01`. Before configuration
reading, output creation, NumPy/project imports or solver entry, the runner also
requires Python >=3.11,<3.14, matching `pyproject.toml`. A machine is an
execution environment, not a scientific replicate.

Local tests are limited to configuration parsing, physical formulas, phase and
budget arithmetic, and mocked rejection paths that make solver entry an error.

## Theoretical design basis and claim boundary

Badwaik and Ruf establish an L1 convergence rate of order sqrt(Delta x) for
monotone finite-volume schemes under their stated assumptions for scalar
conservation laws with discontinuous flux
([arXiv:1908.08772](https://arxiv.org/abs/1908.08772);
[SIAM Journal on Numerical Analysis, DOI 10.1137/19M1283276](https://doi.org/10.1137/19M1283276)).
That result motivates the prospectively fixed half-order phase-mean target. It
does not establish a lower bound at each snapshot, and it is not claimed to
prove the outcome of this homogeneous, finite-grid diagnostic directly.

Passing this diagnostic would support only the stated contact
representation/phase explanation for the earlier failures. It would not
retroactively reclassify the prior qualification, and would authorize neither
a time-varying interface experiment, a PINN experiment, nor a publication
claim.
