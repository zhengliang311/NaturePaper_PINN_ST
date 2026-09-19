# Moving-shock PINN development result

Server execution date: 2026-09-14. Review completed: 2026-09-19.

Source commit `97a3b09` ran on one RTX 3080 Ti under Python 3.11.15,
NumPy 2.4.4 and PyTorch 2.5.1+cu121. All eight fixed moving-shock scenarios
completed both the standard strong-form PINN and the weak control-volume plus
Kružkov-entropy candidate. Each method completed 4,096 Adam updates per
scenario; paired networks had identical initial parameters. The run used
117,440,512 network-point evaluations in total, produced no non-finite values
or density-domain violations, and wrote no checkpoint or field trajectory.

| Descriptive mean across the eight fixed scenarios | Strong form | Weak CV + entropy | Relative weak-minus-strong |
|---|---:|---:|---:|
| Space--time L1 error | 0.0312447 | 0.0353911 | +13.27% |
| Shock-position MAE | 0.0523668 | 0.0502940 | -3.96% |
| Maximum relative global mass residual | 0.0799239 | 0.1075310 | +34.54% |
| Mean normalized control-volume mass residual | 0.00729128 | 0.00724374 | -0.65% |
| Mean positive entropy defect | 0.00749655 | 0.00759490 | +1.31% |
| Optimizer wall time | 623.24 s | 999.18 s | +60.32% |

The weak candidate had the lower value in exactly four of eight scenarios for
each of L1 error, shock-position error, global mass residual, control-volume
mass residual and mean entropy defect. Every one of the 128 evaluation control
volumes exceeded the fixed `1e-8` positive-entropy-defect tolerance in every
method--scenario run. The common 400-cell Godunov comparator remained much
closer to the analytical solution: its scenario L1 means ranged from numerical
zero to 0.001725, with relative mass residuals below `1.6e-16`.

## Interpretation

This slice does not support a consistent accuracy, conservation or entropy
advantage for the weak candidate. Its much smaller training objectives in
several poorly performing scenarios, together with off-training-grid errors,
are compatible with insufficient space--time coverage by the 64 fixed control
volumes; they do not prove that sampling is the only cause. The result is kept
as a mixed/negative development outcome rather than converted into a success by
changing loss weights, thresholds or scenarios.

The highest status `DEVELOPMENT_COMPLETED` means execution completed, not that
GP1 passed. These eight deterministic scenario-specific fits are neither
statistical replicates nor a source-faithful reproduction of published weak-PINN
methods. They do not establish performance on rarefactions, stationary shocks,
network junctions, urban traffic data or traffic-signal control. Any structural
revision must retain this result, use a new non-overlapping development cohort
and be fixed before training.

## Subsequent diagnostic qualification (2026-09-20)

The exact-loss oracle later showed that the fixed four-point face quadrature
rejects all 16 known physical moving shocks because it aliases a discontinuity
crossing a control-volume face. Consequently, the control-volume mass and
Kruzkov-entropy rows above, including the `128/128` positive-defect observation,
are not scientifically interpretable as conservation or entropy evidence. The
L1, shock-position, global-mass, density-domain and computational-cost records
remain valid descriptive outputs; the overall absence of a consistent weak-
candidate advantage is not converted into a positive result.
