# SUMO internal-links witness result

## Execution

The GPU2 deployment of source commit `68e5f75` completed the single planned run and all 1,000 SUMO steps. The recorded numerical environment was Linux, Python 3.12.3 and Eclipse SUMO/netconvert 1.25.0. GPU2 and this software stack are measurement conditions, not an independent scientific replicate.

## Technical result

The run returned `INTERNAL_LINKS_WITNESS_TECHNICALLY_ADMISSIBLE`. Road-traffic warnings, errors, fatal messages, collisions, teleports, vehicle-ledger residuals and signal-readback mismatches were all zero. The commanded `GG/Gy/Gr` state counts were exactly 100/200/700. The inclusive 158--168 s diagnostic window contained the required 51 samples.

Both A inputs used explicit internal lanes. SOURCE contributed 12 distinct vehicles and 168 vehicle-steps; RETURN_IN contributed 4 distinct vehicles and 53 vehicle-steps. The target RETURN_IN-to-A-internal entry and subsequent A-internal-to-UPSTREAM exit were both observed.

## Interpretation and boundary

Restoring SUMO's default internal links across the whole frozen network removed the warning seen in the preceding no-internal-links witness. Because the representation change applies at every junction, this one run does not isolate junction A as the causal location of the prior warning.

The result authorizes design of a fresh post-internal-links service calibration only. It does not execute or reuse the prior 21-point calibration and does not support event-propagation, control-resilience, PINN-performance or publication-readiness claims.

## Compact evidence

- `artifacts/remote_evidence/sumo_internal_links_68e5f75_gpu2_r1/run.log`
- `artifacts/remote_evidence/sumo_internal_links_68e5f75_gpu2_r1/run-summary.json`
- `artifacts/remote_evidence/sumo_internal_links_68e5f75_gpu2_r1/traffic-errors.log`
