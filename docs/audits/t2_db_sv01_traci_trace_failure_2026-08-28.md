# DB-SV01 TraCI tracing failure audit (2026-08-28)

Status: non-submission reproducibility record. This document is not manuscript or supplementary-material prose.

## Scope

This record preserves the failed DB-SV01 production attempt on source commit
`904ef92ed5a6f5d8f669bbc1c3a1fbc8c13cdc85` and the independent root-cause
review. It does not report a scientific result and does not authorize a traffic
simulation experiment.

The failed run identifier was
`dbsv01-20260828T144119Z-904ef92ed5a6-65972b701326466b8a249036`.
The production verifier rejected the reference-role receipt because the
collector reported `gate_observation_status=OBSERVED_FAIL`. No compatibility
role receipt, paired verdict, or accepted operator result was produced.

## Preserved observation

All 12 reference-role cases showed the same sequence:

1. the isolated SUMO process started and accepted a TraCI connection;
2. `connection.getVersion()` succeeded;
3. the first `connection.simulation.getTime()` raised
   `FatalTraCIError: Not connected.`;
4. the collector closed the connection and owned SUMO process;
5. SUMO exited with return code 0 and empty stderr.

Every retained TraCI trace contained only the attempted time getter followed by
close. Process-start and process-end records both stated that no simulation step
was called. No trace contained `simulationStep`, `simulation.step`,
`executeMove`, `CMD_SIMSTEP`, or `CMD_EXECUTEMOVE`.

The failed attempt therefore provides no scientific DB-SV01 result. It also
does not show traffic-time advancement: the getter wrapper failed before the
time query reached the SUMO connection. The old aggregate value
`all_sessions_remained_at_time_zero=false` means that the zero-time readback was
incomplete, not that time advanced. Subsequent schemas must distinguish
`OBSERVED_ZERO`, `UNOBSERVED`, and `ADVANCED`, or carry an equivalent explicit
observation-completeness field.

## Root cause

The deployed collector used `traci.connect(..., traceFile=..., label=None)`.
In SUMO 1.18 and 1.25, `Connection.__init__` starts tracing against the global
domain objects before registering connection-specific domain copies. The
tracing wrapper closes over the original globally bound method. The copied
`simulation.getTime` wrapper therefore invokes the global simulation domain,
whose connection is unset for an unlabeled object connection, and fails before
`_sendCmd`.

This conclusion is an inference jointly supported by the retained run evidence
and the corresponding official SUMO source implementations:

- <https://github.com/eclipse-sumo/sumo/blob/v1_25_0/tools/traci/connection.py>
- <https://github.com/eclipse-sumo/sumo/blob/v1_25_0/tools/traci/step.py>
- <https://github.com/eclipse-sumo/sumo/blob/v1_25_0/tools/traci/domain.py>
- <https://eclipse.dev/sumo/docs/TraCI/Interfacing_TraCI_from_Python.html>

The failure is a TraCI tracing/object-binding defect in the collector. It is not
attributable to road-network data, server connectivity, CPU/GPU differences, or
traffic-dynamics behavior.

## Evidence integrity

The failure archive retained process-start, process-end, stdout, stderr,
connection diagnostics, and trace evidence for all 12 attempted cases. All
retention-failure lists were empty. The deployed collector matched the source
hash bound into the attempt, and the attempt, staging copy, and local acceptance
copy were byte-identical. The role and campaign failure records were canonical
and persisted without a secondary error.

This evidence establishes the failed control flow and preservation behavior; it
does not convert the failed attempt into a passing result.

## Required remediation and acceptance checks

The replacement must establish a connection without wrapping global TraCI
domains, durably record each permitted getter intent before invocation, record
its receipt afterward, and independently verify the exact getter order and
values. A protocol-bound allowlist must also reject every traffic-advancing
command; getter-only logging is insufficient to prove that no unobserved step
was attempted.

Before a new formal DB-SV01 result can be accepted, the implementation must:

- pass strict canonical/hash-chain parsing and observation cross-binding tests;
- reject missing, duplicated, reordered, transplanted, truncated, or rehashed
  getter records;
- reject `simulationStep`, `simulation.step`, and `executeMove` injection at the
  protocol or method boundary;
- preserve partial intent/receipt evidence and the original exception on every
  failure path;
- verify repeated connection isolation without global-domain state leakage;
- complete all 12 cases on both reference and compatibility SUMO runtimes;
- show time-before and time-after as binary64 zero for every completed session;
- rerun the prerequisite runtime and TLS attestations on the new source commit
  before DB-SV01 is executed.

The failed run remains preserved and must not be overwritten or described as a
pass after remediation.
