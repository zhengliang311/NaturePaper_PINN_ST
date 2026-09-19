# Moving-shock control-volume diagnostic oracle (2026-09-20)

## Scientific question

The two completed moving-shock cohorts do not support an advantage for the
current weak control-volume PINN candidate. Before testing another PINN
formulation, this oracle asks whether the existing evaluation quantity itself
accepts an exact entropy solution and rejects a Rankine--Hugoniot weak
discontinuity with the opposite state ordering.

The sixteen previously fixed MS01--MS16 states are reused without modification.
For each state pair, the physical entropy shock and the state-swapped
anti-entropy discontinuity use their analytical Rankine--Hugoniot speed. Both
fields, together with a 400-cell Godunov reference, are evaluated on the same
16-by-8 control-volume grid, four-point face quadrature, Kruzkov entropy
supremum, face orientation and normalization used in the completed PINN runs.

## Decision rules and budget

If any exact entropy shock has a normalized control-volume mass residual above
0.001 or a positive entropy defect above `1e-8`, further Pure-PINN training is
paused while the evaluation definition is corrected. If an anti-entropy
discontinuity produces no positive-defect control volume, the same pause
applies because the diagnostic lacks the required discrimination. A successful
oracle would qualify only the diagnostic; it would not reverse either negative
PINN comparison or authorize GP1.

The server budget contains no training, optimizer step or backward pass. It
contains 65,536 analytical face values and sixteen 400-cell Godunov runs of 120
steps each, totalling 1,920 time steps and 768,000 cell updates. Only a compact
JSON summary and JSON-lines log are retained. The focused local tests replace
the Godunov solver and therefore execute no traffic evolution.

## Interpretation boundary

This is an evaluation-validity falsification for one triangular-LWR
moving-shock family. It does not compare new PINN methods, establish road-network
performance, provide independent field evidence, or change the project's
`DRAFT / P0` publication status.
