# Moving-shock PINN development vertical slice

## Purpose

This experiment supplies the smallest trainable comparison that was absent from the
repository: a standard strong-form PINN and a weak control-volume plus entropy candidate
solve the same single-link triangular-LWR moving shocks. It is a development experiment,
not the four-class, 200-scenario GP1 pilot and not a reproduction of wPINN, WEPINN, or the
2026 weak-entropy preprints. Those methods remain future comparators requiring their own
source-faithful implementations.

## Fixed comparison

Eight cross-critical Riemann states are listed explicitly in
`configs/physics/pinn_moving_shock_vertical_slice_v0.1.json`. Both methods use the same
four-layer, width-64 network, Xavier initialization, float64 arithmetic, scenario seed,
4,096 Adam updates, initial and boundary constraints, and 1,024 interior network
evaluations per update. The two networks are required to start from byte-for-byte equal
parameter arrays in memory; no parameter digest is written.

The reference solution is the Rankine--Hugoniot discontinuity with exact finite-volume
cell averages. A 400-cell Godunov CTM supplies a common numerical comparator. Scenario,
model and optimizer settings do not adapt to the observed results.

CUDA execution requires `CUBLAS_WORKSPACE_CONFIG=:4096:8` to be present before
Python starts. The runner stops before importing PyTorch when this is absent and
records the value in the runtime summary.

## Weak and entropy losses

For each rectangular space--time control volume,

\[
R_K=\int_{x_l}^{x_r}[\rho(x,t_1)-\rho(x,t_0)]\,dx
    +\int_{t_0}^{t_1}[f(\rho(x_r,t))-f(\rho(x_l,t))]\,dt .
\]

All face integrals use the fixed Gauss--Legendre rule in the configuration. The weak
conservation loss is the mean squared value of
`R_K / (rho_j * control-volume width)`.

The entropy term uses the complete Kružkov family
`eta_k(rho)=abs(rho-k)`. For the continuous single-network trace, its numerical entropy
flux is

\[
Q_k(\rho)=G(\max(\rho,k),\max(\rho,k))
          -G(\min(\rho,k),\min(\rho,k)).
\]

With the triangular fundamental diagram and fixed quadrature values, the integrated
entropy defect is piecewise affine in `k`. Its discrete supremum is therefore evaluated
exactly at zero, critical density, jam density and all face density values. Face-derived
breakpoints are detached from differentiation. The loss penalizes only the positive
cellwise supremum, as required by the entropy inequality.

## Outputs and interpretation

The server runner writes only `run-summary.json` and a short `run.log`. It records L1
state error, shock-location error, whole-domain mass-balance residual, control-volume
mass residual, entropy-defect summaries, density-domain violations, failures, optimizer
updates, backward passes, network evaluations, parameter count, training time and peak
accelerator memory. It saves no checkpoint, training history or field trajectory.

Shock location is the unique increasing crossing of the two Riemann states' midpoint,
linearly interpolated between cell centres. The sampled field must first span the fixed
central 50% of the state contrast; otherwise the location is unavailable. This prevents
small prediction oscillations from being reported as a resolved shock.

The only successful run status is `DEVELOPMENT_COMPLETED`. Paired differences are
descriptive; no 15% criterion, confidence interval, GP1 decision, urban-network claim or
publication claim is produced.
