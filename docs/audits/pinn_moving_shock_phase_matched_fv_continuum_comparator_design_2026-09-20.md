# Phase-matched finite-volume continuum comparator design (2026-09-20)

## Purpose

The earlier three-grid comparison mixed discretization error with the shock's
terminal position inside a cell.  This server-only experiment estimates a
phase-averaged continuum convergence rate for the Godunov comparator without
adding grids or training a neural network.

For every MS01--MS16 scenario and each of 400, 800 and 1,600 cells, sixteen
terminal phase midpoints are prescribed.  The initial discontinuity is shifted
to the nearest position that produces the requested phase at `T=0.24`; the
shift is at most half a cell.  Every run starts from exact cell averages of its
shifted Riemann solution and is compared with the corresponding exact terminal
cell averages.  All shifted shocks remain inside the unit road domain.

## Metric and decision

For cell width `h`, the terminal error is
`e=h sum_i |rho_i-rho_i^exact|`.  For each scenario and grid, `E_N` is the mean
of `e/(rho_R-rho_L)` over the sixteen phases.  The comparator passes a scenario
only when `log(E_400/E_1600)/log(4) >= 0.5`; every scenario must pass.  `E_800`
and the two adjacent-grid orders are reported but do not affect the decision.

The fixed budget is 768 Godunov runs, 215,040 time steps, 258,048,000 cell
updates and 768 terminal-error evaluations, with no optimizer step, backward
pass or training run.  Outputs are limited to a JSON summary and a log.

## Interpretation boundary

This experiment judges only the phase-matched finite-volume continuum
comparator.  A positive result must still be combined with the existing
analytic/smooth diagnostic qualification and the finite-volume arithmetic
certificate.  It cannot alone pass GP1, authorize PINN training or support a
publication claim.  The grid-dependent shifts define convergent nearby Riemann
problems, so the result is a phase-averaged comparator qualification rather
than a same-initial-discontinuity convergence theorem.
