# Urban traffic resilience × compute-environment estimand v0.1

## Purpose and scope

This internal reproducibility specification defines how machine sensitivity is
separated from an urban road traffic resilience comparison.  It does not
authorize SUMO execution and does not establish a scientific sampling frame,
independent city/event replication, a superiority claim or a compute-runtime
equivalence claim.

The specification applies only to road traffic networks.  Compute environments
are measurement conditions for a numerical experiment; they are not
scientific units.

## Complete paired execution cell

For scientific unit \(u\), algorithmic repeat \(r\), method \(m\), event arm
\(a\), and compute environment \(e\), let

\[
Y_{u r m a e}
\]

be the exact integer numerator of the lower-is-better finite-horizon traffic
metric
`planned_demand_finite_horizon_system_time_lower_bound_sum_ms`.  Its denominator
is one and its unit is milliseconds.  Conversion to floating-point seconds is
not permitted in the evidence projection.

One complete cell contains exactly

\[
2\ \text{event arms}\times 2\ \text{methods}\times
2\ \text{compute environments}=8
\]

retained SUMO executions:

- event arms: `EVENT`, `NO_EVENT`;
- methods: `CANDIDATE`, `STRONGEST_BASELINE`; and
- compute environments: `REFERENCE`, `TARGET`.

All eight executions must share the same scientific-unit identity, parent
cluster, city, traffic demand, road network, event definition, finite time
grid, algorithmic repeat identity and scientific design.  Only the event arm,
method identity and preregistered compute-environment contrast may vary in
their designated dimensions.

The eight executions are coverage members, not eight independent observations.

## Nested paired contrasts

For each method and compute environment, define event-induced traffic-system
degradation as

\[
L_{u r m e}=Y_{u r m,\mathrm{EVENT},e}
             -Y_{u r m,\mathrm{NO\_EVENT},e}.
\]

Positive \(L\) means that the extreme event increased finite-horizon system
time.  Both arms are retained even if the observed difference is negative.

Define the candidate method's resilience advantage within one compute
environment as

\[
D_{u r e}=L_{u r,\mathrm{STRONGEST\_BASELINE},e}
           -L_{u r,\mathrm{CANDIDATE},e}.
\]

Positive \(D\) favours the candidate because it indicates a smaller
event-induced increase in total system time.  This is a paired
difference-in-differences across event arm and method.

Define the method-by-compute-environment interaction as

\[
I_{u r}=D_{u r,\mathrm{TARGET}}-D_{u r,\mathrm{REFERENCE}}.
\]

This third difference measures how much the estimated candidate advantage
changes with the preregistered compute environment.  It is not automatically a
pure hardware effect: interpretation is restricted to the exact factor axes
that differ between the two verified environments.

Every contrast is computed with exact signed integer arithmetic before any
statistical transformation.  Numerators must remain within the verified
integer range; overflow, missing values, NaN substitutions and infinity
substitutions are prohibited.

## Repetition and scientific inference

Algorithmic repeats estimate numerical or initialization sensitivity.  They
are first retained at execution level and then collapsed within the same
scientific unit using the prespecified repeat rule.  Seeds, devices, hosts and
processes do not increase the scientific sample size.

Confirmatory inference requires an independently justified hierarchy of city,
parent event cluster and scientific unit.  Cluster-robust uncertainty uses the
prespecified highest defensible independent level.  Repeated scenarios derived
from the same event, traffic-demand record or city cannot be relabelled as
independent units merely because their identifiers or seeds differ.

Method superiority and environment robustness answer different questions:

- candidate superiority concerns the distribution of \(D\) in the primary
  environment and uses a directionally prespecified superiority test; and
- machine robustness concerns \(I\) and requires a prespecified equivalence
  margin with two one-sided tests, plus bounds on high quantiles of absolute
  unit-level and repeat-level interactions.

A non-significant difference in \(I\) is not evidence of equivalence.  Average
interaction near zero also cannot hide large positive and negative
unit-specific shifts.

## Failure and retention policy

The frozen execution roster contains one terminal record for every planned
slot.  A started slot ends in exactly one success or failure record; a slot not
started after a campaign-wide stop receives an explicit not-launched terminal
record.  Failed or not-launched executions cannot be removed, replaced by a
successful rerun, or omitted by complete-case analysis.

Until a finite, metric-scale worst-score rule is scientifically prespecified
and shown not to favour either method, any incomplete eight-run cell is
retained but is ineligible for numerical method comparison.  Coverage auditing
may still pass when all terminal records are present; scientific estimability
does not.

## Machine interpretation rules

The compute evidence separates at least physical instance, physical hardware
class, firmware/driver, operating system/runtime, Python interpreter,
scientific libraries, SUMO/TraCI and numerical policy.  Allocation identity,
CPU set, selected device and process identity are execution-specific evidence,
not stable environment labels.

The following interpretations are permitted only when supported by the exact
verified contrast:

- same-host repeatability when the stable runtime projection is unchanged;
- SUMO-version sensitivity when only the SUMO/TraCI axis changes;
- cross-host common-runtime reproduction when numerical-runtime identities are
  equal but physical instances differ;
- hardware-stack sensitivity when the declared hardware/firmware axes change
  and every other required axis is held equal; or
- multi-axis robustness when two or more axes change, without attributing the
  interaction to any single component.

Wall-clock performance is not part of \(Y\), \(L\), \(D\) or \(I\).  Runtime
claims require separate exclusive-allocation, clock, load, thermal and sampling
evidence.

## Current status

The eight-run estimand and pairing semantics are specified here. A local pure
v0.6.1 generator now enumerates the 1,056 structural arm-by-method-by-environment
coordinates, but there is no project binding plan with trusted baseline and
machine-admission evidence, no contract-pinned companion and no bridge that
derives these contrasts from an externally sealed complete roster. Existing
four-run method-by-environment diagnostics do not contain the two traffic-event
arms and therefore cannot be promoted to this resilience estimand. Production
use requires a reviewed versioned companion campaign roster, pre-execution
external authority, complete terminal coverage and raw PRE/workload/POST
replay.
