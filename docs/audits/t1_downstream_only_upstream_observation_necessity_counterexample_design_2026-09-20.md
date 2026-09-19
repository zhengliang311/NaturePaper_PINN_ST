# T1 downstream-only counterexample design (2026-09-20)

## Question and frozen comparison

This result-blind development experiment asks whether the previously observed
supply-loss versus flow-equivalent demand-contraction separation survives when
all upstream observations are removed. It reuses the v0.2 candidate library,
the two named targets, the LTM candidate generator, the external 25 m CTM
references, the simulation and observation clocks, the four issue times, the
0.5-vehicle compatibility tolerance, and the physical-validity limits.

The only changed factor is the information structure. The retained channels
are `PRIMARY_SINK_DISCHARGE`, `BYPASS_SINK_DISCHARGE`, and
`DIVERGE_PRIMARY_MOVEMENT`. The sparse design is columns 0--2 of the already
realised seed-20260920 v0.2 mask, including its realised delays; no new mask is
sampled. The resulting sparse counts are 27 observed cells, with 2, 11, 18,
and 26 cells available at the four issue times. The downstream full-information
counts are 15, 45, 75, and 120.

Stage A evaluates all 54 LTM candidates and uses the two named LTM target rows
only to diagnose the downstream information structure. The ordered terminal
conditions are empty set, non-target singleton, target excluded, mechanism
confusion, profile ambiguity, and target singleton. Any condition other than
target singleton for either target stops the experiment with zero CTM runs.
Only two target singletons permit Stage B, which then evaluates the two external
25 m CTM references with the same ordered classification. Sparse and full
mechanism/profile projections are recorded at every issue time. The maximum
traffic budget is 54 LTM plus 2 CTM runs; machine identity and the mask seed are
not replicates.

## Focused local checks

The local tests never execute traffic evolution. Each check has a direct action:

- Exact source-mask slicing detects resampling, column reordering, or delay loss;
  a failure changes the mask-view implementation and blocks deployment.
- Parent-source drift detects changes to the frozen seed and reused contracts;
  a failure requires a new design rather than silently inheriting the change.
- Budget derivation detects incorrect three-channel cell/check accounting or
  more than 56 runs; a failure changes the frozen budget before deployment.
- Ordered classification detects overlapping or unreachable terminal statuses;
  a failure changes the classifier so each realised terminal structure has one
  status.
- The server guard detects local traffic reachability; a failure moves the guard
  ahead of all output and traffic-capable calls.
- The Stage A stub detects accidental CTM execution after downstream ambiguity;
  a failure changes the orchestration to stop after 54 LTM calls.
- The passing stub detects loss of either information design, issue time, or
  mechanism/profile projection and verifies the exact 54-plus-2 call order; a
  failure changes reporting or orchestration before any server experiment.

## Interpretation boundary

A realised ambiguity would support upstream-observation necessity only for this
fixed five-link network, known event location and onset, finite candidate set,
two-mechanism family, and the three declared downstream channels. It would not
establish necessity in real road networks, under continuous or unknown event
parameters, for PINNs, or for publication readiness. Conversely, target
singletons would only show that these downstream channels suffice within the
same restricted setting.
