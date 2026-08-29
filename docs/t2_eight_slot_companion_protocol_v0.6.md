# T2 eight-slot companion protocol v0.6.1

Internal reproducibility and audit record only. This document and its internal
version, binding, freeze, authorization and validation terminology must not
enter a manuscript or Supplementary Information.

## Purpose

The v0.6.1 companion converts the contract-pinned T2 v0.5 paired urban road-
traffic scenario roster into the complete execution coordinates required to
measure traffic-control resilience and compute-environment sensitivity. It is
a pure file transformation. It imports neither SUMO nor TraCI, starts no
traffic simulation, performs no PINN training and grants no execution
authority.

The T2 v0.5 roster contains 132 scientific cells and 264 planned traffic-event
arm runs. For each original `EVENT` or `NO_EVENT` planned run, the companion
creates exactly four descendants:

```text
2 traffic-control method roles x 2 compute-environment roles = 4
```

Thus each scientific cell has

```text
2 traffic-event arms x 2 methods x 2 environments = 8 slots,
```

and the two campaigns contain 96 and 960 slots, respectively, for 1,056 in
total. These slots are coverage members, not independent scientific units.

## Evidence boundaries

The generator accepts three exact byte inputs:

1. the T2 v0.5 manifest whose raw SHA-256 is pinned by the external execution-
   authority contract;
2. a canonical v0.6.1 binding plan; and
3. the fail-closed external execution-authority contract.

The binding plan must define exactly two method rows, `CANDIDATE` and
`STRONGEST_BASELINE`, with distinct implementation/configuration identities
and identical fixed-work budgets. A label alone is insufficient. A claim that
the strongest baseline was selected requires a non-null selection-report hash
and an exact chronology flag; inconsistency fails closed.

It must also define exactly two compute-environment rows, `REFERENCE` and
`TARGET`, with fixed host roles, physical-instance identities, runtime-
equivalence identities, SUMO binary/version/command identities and v0.3
environment-contract hashes. The declared contrast is limited to one of:

- same-host repeat;
- same-host SUMO-version sensitivity;
- cross-host common-runtime reproduction;
- cross-host hardware-stack sensitivity; or
- multi-axis robustness.

Each environment carries one exact component hash for every frozen factor axis:
`physical_hardware`, `firmware_driver`, `os_kernel`, `interpreter_runtime`,
`sumo_traci_runtime`, `scientific_libraries` and `numerical_policy`. Both the
factor-axis identity and the runtime-equivalence composite are independently
recomputed from that same closed seven-axis component object under separate
v0.6.1 domain separators. A runtime-equivalence digest supplied by the caller
is therefore only a claimed value to be checked; it cannot override, omit or
collapse any component-axis difference. The component-wise reference/target
differences must equal the preregistered changed-axis list exactly.

The five contrast types have the following fail-closed meanings:

- `SAME_HOST_REPEAT` maps both roles to the same host and exact physical
  instance. Zero factor axes may change. The recomputed factor identity,
  runtime-equivalence composite, explicit SUMO command/binary/version, v0.3
  environment-contract hash must all agree.
- `SAME_HOST_SUMO_VERSION` also maps both roles to the same host and exact
  physical instance, but exactly and only `sumo_traci_runtime` changes. The
  SUMO command hash, binary hash and semantic version must each differ, the
  recomputed runtime-equivalence composites must differ. Requiring an equal
  composite here would contradict the seven-axis definition and is expressly
  rejected.
- `CROSS_HOST_COMMON_RUNTIME` maps the roles to different hosts and different
  physical instances while changing zero factor axes. The recomputed runtime-
  equivalence composites and all explicit SUMO command/binary/version and v0.3
  environment-contract fields must agree.
- `CROSS_HOST_HARDWARE_STACK_BUNDLE` maps the roles to different hosts and
  different physical instances. `physical_hardware` must change;
  `firmware_driver` may additionally change, but no other factor axis may
  change. The recomputed factor identities and runtime-equivalence composites
  must differ.
- `MULTI_AXIS_ROBUSTNESS` preregisters at least two changed factor axes. It
  may use the same or different physical instances, but that exact relationship
  is fixed by the two environment bindings before execution. It cannot support
  attribution to a single hardware or software component.

The SUMO explicit-identity rule applies across all five contrasts: if
`sumo_traci_runtime` changes, the command hash, binary hash and semantic
version must all change; otherwise all three must agree. Same-host declarations
require the same host and physical instance, whereas cross-host declarations
require both to differ. A digest cannot conceal contradictory explicit fields.
The normalized execution-environment hash is retained as a role-specific
deployment binding and includes `environment_role`; it is therefore not used
as a direct REFERENCE-versus-TARGET equivalence identity. Cross-role scientific
environment equivalence is determined by the closed seven-axis projection.

## Pre-freeze v0.6.1 correction

Version 0.6.1 is a corrective schema revision made before any project binding
plan or companion output was frozen for execution. It removes the possibility
of accepting a self-consistent caller-supplied runtime composite and corrects
the former same-host SUMO-version rule, which could not simultaneously require
a changed SUMO/TraCI axis and an unchanged composite derived from that axis.
The companion schema, binding-plan schema and both identity-domain separators
are versioned as v0.6.1 so an earlier v0.6 object cannot be silently
reinterpreted under the corrected semantics.

## Identities and one-to-four preservation

The original T2 v0.5 `run_id` is copied verbatim to
`t2_v05_planned_run_id`. It appears exactly four times, once for every
method-by-environment descendant. It is never silently renamed or treated as a
globally unique descendant execution id.

The scientific-unit identity hashes the complete canonical T2 pair record,
the pinned T2 manifest, campaign, pair order and original roster-pair id. The
same identity is present in all eight slots. Each companion coordinate has a
separate domain-separated hash and companion slot id. Actual execution-slot,
execution-run, output-namespace and one-time authority identities are created
later by the external frozen roster and central issuer; the companion does not
invent them.

## Canonical and execution order

Canonical roster order remains:

```text
T2 pair order -> EVENT, NO_EVENT ->
CANDIDATE, STRONGEST_BASELINE -> REFERENCE, TARGET.
```

Execution order is a separate complete permutation. A public frozen
randomization-key digest ranks scientific-cell blocks with SHA-256 and then
ranks the eight slots within each block. Every block remains contiguous, every
within-block order is 0 through 7 and every campaign execution order is a
gapless permutation. The generator never uses a platform random-number
library, wall clock, machine name, directory enumeration or observed result.

## Failure retention and interpretation

Every slot requires a retained terminal record. Failed, timed-out, lost,
cancelled or not-started slots cannot be deleted or replaced by a successful
rerun. The companion itself provides no terminal outcome and no scientific
estimand for a missing traffic metric.

Candidate resilience advantage is evaluated only after complete trusted raw
evidence supplies both traffic-event arms, both methods and both environments.
Machines and algorithmic seeds remain technical repetitions. Wall-clock
performance is separate from the finite-horizon urban traffic-system metric.
A non-significant method-by-environment interaction is not evidence of machine
equivalence; equivalence requires a prespecified traffic-metric margin and two
one-sided testing with unit-level sensitivity bounds.

## Implementation and current status

The implementation is
`src/cascade_pinn/sumo/eight_slot_companion_v06.py`; the isolated writer is
`scripts/sumo/generate_eight_slot_companion_v06.py`. The verifier regenerates
all bytes from the same inputs and rejects a changed, missing, duplicate or
reordered slot even when an attacker recomputes nested payload hashes.

The generator can report only that the plan declares all structural binding
prerequisites. It does not receive or replay the baseline-selection and
machine-admission evidence bytes, so `binding_evidence_raw_replay_established`
and `production_binding_complete` always remain false. Its output also always
retains:

- `authorizes_sumo_execution = false`;
- `external_frozen_roster_established = false`;
- `formal_admission = false`; and
- `scientific_inference_supported = false`.

At this milestone no project binding plan has valid strongest-baseline
chronology and admitted reference/target machine evidence, no companion raw
hash is pinned in the external authority contract, and no central issuer or
external frozen roster exists. Therefore no server traffic simulation may be
dispatched from this generator alone.
