# Moving-shock PINN fixed-coverage revision result

Server execution date: 2026-09-19. Source commit: `fe486ea`.

The fixed MS09--MS16 cohort completed on one NVIDIA GeForce RTX 3080 Ti under
Python 3.11.15, NumPy 2.4.4 and PyTorch 2.5.1+cu121. All 16 method--scenario
runs completed 4,096 Adam updates with paired identical initial parameters.
Each run used 19,922,944 training network-point evaluations, giving the exact
declared total of 318,767,104 evaluations and 65,536 backward passes. No run
produced a non-finite value or a density-domain violation.

The execution status `DEVELOPMENT_COMPLETED` records technical completion only.
The predeclared scientific rule required the weak candidate to have lower
space--time L1 error and lower off-training-grid normalized control-volume mass
residual in at least six of eight scenarios for each metric, with lower
equal-weight cohort means for both metrics.

| Scenario | Strong L1 | Weak L1 | Strong CV mass | Weak CV mass |
|---|---:|---:|---:|---:|
| MS09 | 0.0175455 | 0.0573687 | 0.00473497 | 0.00973978 |
| MS10 | 0.0278914 | 0.0387913 | 0.00745601 | 0.0130502 |
| MS11 | 0.0250823 | 0.0383656 | 0.00517855 | 0.00712825 |
| MS12 | 0.0328781 | 0.0476404 | 0.00808236 | 0.0113891 |
| MS13 | 0.0172868 | 0.0400569 | 0.00443627 | 0.00752206 |
| MS14 | 0.0335118 | 0.0123352 | 0.00921203 | 0.00342537 |
| MS15 | 0.0156762 | 0.0219705 | 0.00307671 | 0.00445942 |
| MS16 | 0.00975353 | 0.0103088 | 0.00255837 | 0.00263860 |

The weak candidate was lower in only one of eight scenarios for L1 and one of
eight for the control-volume mass residual. Its cohort mean was higher for both
predeclared metrics, so all four required conditions fail.

| Descriptive mean across MS09--MS16 | Strong form | Weak CV + entropy | Relative weak-minus-strong | Weak lower |
|---|---:|---:|---:|---:|
| Space--time L1 error | 0.0224532 | 0.0333547 | +48.55% | 1/8 |
| Shock-position MAE | 0.0175136 | 0.0578037 | +230.05% | 1/8 |
| Maximum relative global mass residual | 0.00814484 | 0.107734 | +1222.73% | 0/8 |
| Mean normalized control-volume mass residual | 0.00559191 | 0.00741910 | +32.68% | 1/8 |
| Mean positive entropy defect | 0.00574406 | 0.00762596 | +32.76% | 1/8 |
| Optimizer wall time | 643.65 s | 1023.78 s | +59.06% | -- |

The common 400-cell Godunov references remained close to the analytical
solutions: their largest scenario-mean L1 error was `8.71e-4`, their largest
relative mass residual was `2.10e-16`, and they had no density-domain
violations.

## Interpretation

This result does not support the explanation that increasing fixed
space--time coverage from 64 to 256 control volumes is sufficient to rescue the
weak control-volume plus Kružkov-entropy candidate. The conclusion follows the
rule fixed before training; the isolated MS14 result does not override the
cohort outcome.

The coverage-only revision route is therefore closed. The project will not add
512 or 1,024 control volumes, change seeds or loss weights, append scenarios, or
select favourable subsets for this candidate. The original and revised
negative results remain part of the development record. Future work on the
pure-PINN branch, if retained, must use an independently motivated and
source-faithful method rather than another result-driven revision of this
candidate.

This deterministic single-road experiment is not a literature reproduction,
statistical replication, network-junction result, GP1 decision, field-data
result or publication-level claim. It does not impede the hybrid and reference
physics routes.

## Subsequent diagnostic qualification (2026-09-20)

The exact-loss oracle later established that the unchanged four-point face
quadrature falsely rejects exact moving entropy shocks. The control-volume mass
and Kruzkov-entropy comparisons in this report therefore remain computational
descriptions but cannot support conservation or entropy-admissibility claims.
The L1, shock-location, global-mass, density-domain and cost results are not
affected, and the fixed coverage-only revision still fails its L1 criterion;
the oracle does not rescue the current weak candidate.
