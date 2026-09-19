# T1 supply-loss versus demand-contraction design audit (2026-09-20)

## Decision

The next result-blind T1 experiment is a two-mechanism finite-library test. It asks whether the established five traffic-count channels distinguish a downstream primary-exit supply loss from an upstream demand contraction constructed to have the same quasi-steady total-throughput profile. This is a sharper next step than enlarging the continuous parameter domain: it tests a concrete causal confounder while retaining the validated road network, fundamental diagram, empty initial condition, numerical generators, observation operator and fixed information pattern.

The experiment is suitable for server execution only after its formula and structure checks pass. It remains a synthetic first-order traffic-flow development result, not evidence of general causal identifiability or field performance.

## Frozen scientific contract

- Network and traffic physics: the existing two-source, equal-priority merge, shared trunk and full-FIFO 0.75/0.25 diverge; five 500 m links; the existing triangular fundamental diagram; empty initial links; 1 s time step and 3,600 s horizon.
- Profile library: 3 plateau descriptors (0.15, 0.25, 0.35), 3 recovery starts (1,800, 2,100, 2,400 s) and 3 recovery durations (300, 600, 900 s).
- Mechanisms: 27 downstream supply-loss profiles plus 27 flow-equivalent upstream demand-contraction profiles, for 54 independent-LTM candidates.
- Supply-loss profile: each source requests 0.375 capacity; primary-exit supply follows the profile; bypass supply stays at capacity.
- Demand-contraction profile: both sink supplies stay at capacity; each source requests `0.375 m(t)` capacity, where `m(t)=min(1,16 s(t)/9)`. The descriptor carried by this branch names its throughput-equivalent supply profile and is not interpreted as an actual supply severity.
- Named target in both branches: descriptor 0.25, recovery start 2,100 s and recovery duration 600 s.
- External references: one 25 m Godunov CTM run for each named target. They are not rows of the LTM candidate tensor and are not replicates.
- Observations: the unchanged five 60 s vehicle-count channels—primary and bypass sink discharge, primary diverge movement, total merge inflow and total source admission—from 1,200 to 3,600 s.
- Information: the unchanged seed-20260920 sparse mask, delays of 0/1/2 minutes, issue times 1,500/2,100/2,700/3,600 s, and full zero-delay information upper bound.
- Compatibility: componentwise unrounded float64 residuals no larger than the unchanged ±0.5 vehicle tolerance. The compatible set is deterministic and finite; it is not a confidence set. Minimax residuals are explanatory only.

## Mandatory ordering and stopping

After the Linux/server acknowledgement and before any traffic evolution, the runner performs three formula-only checks:

1. For every one-second interval of all 27 profiles, exact piecewise-affine integration verifies `0.75 m(t) = min(0.75,s(t)/0.75)`. Kinks created when `m(t)` reaches one are integrated explicitly.
2. The local pre-spillback response of primary sink discharge and total source admission to supply factor and demand multiplier has the diagonal one-minute Jacobian `diag(60C,60·0.75C)`, which must have rank two.
3. The fixed information available at 1,500 s must include at least one upstream demand-sensitive channel and one downstream supply-sensitive channel.

Any failure stops before LTM or CTM execution with `ANALYTIC_SCREEN_FAILED`.

Stage A then runs all 54 LTM candidates once. Each named LTM target row is used only as an internal library-structure reference. Both full-information terminal compatible sets must equal their respective named singleton. Otherwise execution stops with `STRUCTURAL_LIBRARY_CONFUSION`, and the CTM call count remains zero. Sparse ambiguity does not stop Stage B.

Stage B runs exactly two external 25 m CTM references and compares each with the already computed 54-member LTM tensor. The final status is one of:

- `CROSS_GENERATOR_ENVELOPE_EXHAUSTED` if a full-information set is empty or excludes its correct target;
- `FULL_INFORMATION_MECHANISM_CONFUSION` if a retained opposite-mechanism candidate remains under full information;
- `FULL_INFORMATION_PROFILE_PARTIAL` if full information removes the opposite mechanism but not all same-mechanism profiles;
- `FULL_BIDIRECTIONAL_SINGLETON_SPARSE_MECHANISM_CONFUSION` or `FULL_BIDIRECTIONAL_SINGLETON_SPARSE_PROFILE_PARTIAL` for the corresponding sparse-only ambiguity after both full sets are correct singletons; or
- `SPARSE_BIDIRECTIONAL_MECHANISM_AND_PROFILE_SINGLETON` if both external references yield their correct singleton under both information designs.

`TECHNICAL_INVALID` is reserved for execution, physical-validity, information-nesting or budget inconsistency. The statuses are mutually exclusive, and minimax candidates cannot change them.

## Numerical-margin treatment

The preceding CTM25-to-LTM target residual was 0.480769171 vehicle, leaving only 0.019230829 vehicle below the fixed tolerance. This experiment does not widen the tolerance, round residuals before comparison or treat the slack as statistical confidence. It reports the raw correct-target maximum residual and `0.5 minus residual` for every mechanism, information design and issue time. If cross-generator discrepancy excludes the correct target, the scientific result is envelope exhaustion rather than demand–supply confusion.

## Accounting and outputs

Stage A is capped at 54 LTM runs, 194,400 solver steps and 54,864 candidate-cell comparisons across two internal references. Stage B adds two CTM runs, 7,200 solver steps, 720,000 cell updates and 54,864 external-reference comparisons. The maximum experiment therefore contains 56 traffic runs, 201,600 solver steps and 109,728 candidate-cell comparisons. A declared Stage A stop is checked against the Stage A budget rather than the maximum budget.

The only persisted artifacts are a line-oriented `run.log` and compact `run-summary.json`. No traffic state arrays or checkpoints are written or pulled locally.

## Interpretation boundary

A positive result supports finite, on-grid discrimination of these two predeclared mechanisms for two synthetic CTM references under shared first-order LWR physics and the fixed observation design. It does not establish continuous or off-grid identifiability, robustness to arbitrary demand or fundamental-diagram uncertainty, independence from first-order model form, empirical missingness validity, statistical coverage, real-network performance, or the performance or necessity of a PINN.
