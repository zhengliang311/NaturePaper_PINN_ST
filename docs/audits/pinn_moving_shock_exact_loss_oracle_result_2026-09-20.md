# Moving-shock control-volume diagnostic oracle result (2026-09-20)

## Outcome

Source commit `d32658ddf6513e5a92deb0a85576629f491cbef7` completed the
fixed zero-training oracle on GPU1. Planned and realised budgets were identical:
65,536 analytical face values, sixteen 400-cell Godunov runs, 1,920 finite-
volume time steps and 768,000 cell updates. No optimizer step, backward pass or
neural-network training was performed.

The formal status is `PAUSE_PHYSICAL_ORACLE_REJECTED`. All 16 exact physical
entropy shocks were rejected by the current four-point face diagnostic. Their
maximum normalized control-volume mass residuals ranged from `0.0024` to
`0.14764`, above the fixed `0.001` limit, and 8--11 of 128 control volumes per
scenario had a positive entropy defect above `1e-8`. All 16 state-swapped
anti-entropy discontinuities were detected, and every arm used the same
evaluator. The Godunov reconstructions also showed 8--16 positive-defect
volumes, consistent with the same discontinuity-sampling limitation.

## Cause

Independent piecewise-exact face integration confirms that the rejection is
not caused by the Rankine--Hugoniot speed, face orientation or entropy sign.
For MS01, exact segmentation gives physical mass and entropy residuals of about
`3.33e-16`, whereas the unchanged four-point rule gives `0.14764` and nine
false-positive volumes. The exact anti-entropy field still produces nine
positive-defect volumes with a maximum of about `0.14933`.

The fixed Gauss rule is exact for smooth polynomial traces, not for a moving
step crossing a face. Its samples therefore alias the crossing time and create
an artificial imbalance. Increasing neural-network coverage cannot correct an
evaluation error of this kind.

## Decision and scientific boundary

No third round of tuning or training is authorised for the current weak
control-volume PINN candidate. Before any future moving-shock PINN comparison,
the evaluation must use a discontinuity-consistent face integration procedure
and demonstrate acceptance of exact entropy shocks and rejection of
anti-entropy weak solutions.

The earlier L1, shock-location, global-mass, cost and density-domain observations
remain descriptive. Their four-point control-volume mass and entropy summaries
are not valid evidence about conservation or entropy admissibility and must not
enter a manuscript claim. This result does not pass GP1, evaluate a new PINN
method, establish road-network performance or change `DRAFT / P0` status.
