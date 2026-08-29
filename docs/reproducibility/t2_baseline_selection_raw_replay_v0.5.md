# T2 baseline-selection raw replay v0.5

> Internal reproducibility and audit record only. This document is not manuscript or
> Supplementary Information text. Internal contract, replay, chronology, release and
> authorization terminology must not be copied into submission prose.

## Purpose and current boundary

The v0.5 implementation derives a diagnostic primary-comparator candidate directly from a
complete frozen matrix of native SUMO calibration evidence. It does not accept a
runner-reported score or a caller-provided native receipt. It closes three earlier gaps:

1. the claimed comparator is bound through an exact scientific-input manifest to its
   configuration, dependency lock, implementation artifact, build manifest, entry point and
   fixed-work budget;
2. every comparison uses paired nominal `EVENT` and `NO_EVENT` inputs within a frozen
   urban road traffic scientific unit and controller-initialization repeat; and
3. every score is rederived from the complete planned-vehicle universe with exact rational
   arithmetic.

The implementation remains diagnostic. External signed chronology, trusted launcher
closure, formal machine binding and the city-scale streaming native-result adapter do not
yet exist. Production baseline selection, SUMO or PINN execution authority, formal
admission and scientific inference therefore remain false in every output.

## Frozen comparator and calibration evidence

The comparator registry contains at least two methods in ascending method-id order. Each
method binds exact raw bytes for:

- configuration;
- dependency lock;
- implementation artifact;
- fixed-work budget specification;
- build manifest; and
- entry-point arguments.

The calibration roster contains only `CALIBRATION` cases. Each case records its city,
parent traffic-event cluster, traffic-demand replicate, scientific unit,
controller-initialization repeat and event arm. For every
scientific-unit/repeat coordinate there is exactly one `EVENT` case followed by exactly one
`NO_EVENT` case. The repeat roster is identical across scientific units. Positive reduced
rational unit weights sum exactly to one and define the intended calibration target
distribution; seeds and repeats do not become additional scientific units. The repeat type
is exactly `CONTROLLER_INITIALIZATION_ONLY`. Within one scientific unit, the road network,
traffic-demand realization, planned vehicle routes, event realization, SUMO configuration,
time grid and traffic/SUMO/event random streams must remain identical across repeats. Only
the controller-initialization seed changes, and it must be unique across repeat ids. A new
demand or event realization must therefore receive a different scientific-unit/demand-
replicate identity; it cannot be disguised as an algorithmic repeat.

Every case binds a canonical case specification and exact raw bytes for the road network,
traffic demand, planned-route vehicle plan, extreme-event specification, signal-control
evaluation specification, random-seed specification, SUMO configuration and exact SUMO
command specification. The native route ledger must reproduce the frozen planned vehicle
records exactly. The native run authority's full SUMO argv must equal the case command;
method-specific SUMO traffic options are not permitted. Runs use isolated working
directories, so output namespaces do not require argv differences. Within an
`EVENT`/`NO_EVENT` pair, all of those inputs and the finite time grid are identical. Only
the nominal extreme-event specification and event-arm label may differ.

This exact-command diagnostic supports a common SUMO traffic process controlled through
the frozen comparator entry point. It does not yet implement a general parser that splits
method-specific internal TLS-program files from common traffic semantics, recursively
proves every `.sumocfg` dependency was consumed, or observes process reads. A comparator
that requires method-specific SUMO configuration is outside this v0.5 comparison until
that production semantic-input parser exists.

The execution roster is the exact method-by-case Cartesian product in method-major order.
There may be no missing, extra or duplicate coordinate. Run-authority hashes,
scientific-input-manifest hashes, execution ids, attempt ids and output namespaces are all
unique. Exactly one attempt is frozen for each method-case coordinate. Result-conditional
retry and same-campaign replacement are forbidden; a new attempt requires a new externally
ordered campaign, which is not yet implemented.

## Method-to-run binding

Each execution has one canonical scientific-input manifest. It binds:

- the exact case specification;
- the method id;
- all six comparator artifact hashes;
- the source commit;
- the output namespace; and
- the complete locked-design template that existed before baseline selection;
- the exact SUMO command specification; and
- the one-attempt identity and policy.

The locked-design template includes raw-hash-checked artifacts for the locked case roster,
scientific-unit weights, split/purge/embargo design, candidate artifacts, eligibility and
analysis plans, inference/multiplicity policy, statistical code, terminal horizons and
sensitivity analyses. It freezes disjoint calibration and locked parent event-cluster
rosters and retains every baseline. v0.5 validates the exact role-complete hash bundle and
raw-byte availability, but it does not yet parse the internal schemas of those nine design
artifacts. It therefore reports only a diagnostic raw-role-set and hash check, not
scientific design validity. No external pre-outcome commitment or exclusion of
locked-result access is established.

The native SUMO run authority must bind the exact raw hash of this scientific-input
manifest. The source output manifest and every native ledger must then replay against that
run authority through `native_result_adapter.derive_native_result_receipt`. Consequently,
an already valid native bundle cannot simply be relabelled as another comparator without
breaking the scientific-input-manifest and run-authority chain.

This is still not proof that the operating-system process executed the bound implementation
bytes. Production use needs an independently observed launcher/process-tree closure that
binds the Python controller, SUMO child process, TraCI session and exact executable bytes.
That mechanism is not implemented, so the output remains non-authorizing.

## Native metric derivation and feasibility

For every execution, the verifier requires successful native derivation, work-count replay
and efficiency-metric derivation. It independently cross-checks the planned vehicle count
among:

- the denominator of `completion_rate`;
- arrived plus failed plus unfinished vehicle counts; and
- unique vehicle ids in the planned route ledger.

The finite-horizon traffic metric is

```text
planned_demand_finite_horizon_system_time_lower_bound_sum_ms.
```

For case `c` and method `m`, the exact case score is the metric numerator divided by the
planned vehicle count. The value is a reduced rational number in milliseconds per planned
vehicle. Floating-point conversion and rounding are forbidden.

The metric retains unfinished and unsuccessfully removed demand through the frozen terminal
time. It is a finite-horizon measure of cumulative planned-demand service exposure. It is
not complete trip time, full recovery time or long-run traffic performance; it saturates at
the terminal horizon. Scientific reporting must therefore include completion, failure,
unfinished demand, recovery trajectories, tail outcomes and prespecified terminal-horizon
sensitivity analyses.

Native safety or traffic-feasibility violations are scientific method outcomes, not parser
errors. Their exact collision, emergency-braking, emergency-stop and teleport reason codes
remain in the execution records and make the affected method ineligible for primary
selection. The frozen policy also enforces a non-vacuous minimum completion rate and
maximum failed-vehicle fraction in every case.

Missing bytes, malformed evidence, adapter failure or a broken cross-binding is different:
no candidate is emitted. Without an independent fault-attribution authority, process
crashes, timeouts, OOMs and incomplete artifacts are treated as unattributed failures, not
as caller-labelled method outcomes. Such failures may not be deleted, replaced with a
successful run, imputed or converted into a score. A partial matrix is never ranked.
Trusted attempt chronology, failure attribution and absence of hidden earlier attempts all
remain false.

## Paired hierarchy and primary ranking

Within each scientific unit and algorithmic repeat, the implementation retains:

```text
event absolute performance,
no-event absolute performance,
paired degradation = EVENT - NO_EVENT.
```

It first averages the complete repeat roster within a scientific unit. It then combines
unit means using the positive exact weights frozen in the roster. This prevents algorithmic
seeds from inflating the scientific sample size and makes the calibration target
distribution explicit.

Ranking uses a feasibility-first nominal-event-performance rule:

1. every native execution for the method must satisfy the frozen safety, completion and
   failure constraints;
2. every repeat-case, every scientific-unit repeat mean and the global weighted `NO_EVENT`
   excess relative to a frozen reference comparator must stay within its exact point-
   estimate margin, with no cross-repeat or cross-unit compensation;
3. the weighted absolute `NO_EVENT` mean must also stay below its conservative ceiling; and
4. among eligible methods, the lower weighted nominal `EVENT` mean is preferred.

The weighted `NO_EVENT` mean and paired event degradation are always reported. Paired
degradation is deliberately not the sole ranking target because a controller with poor
normal-condition performance can otherwise appear artificially resilient merely by having
little remaining performance to lose.

These three-level normal-condition guards are frozen diagnostic point-estimate checks, not
formal non-inferiority tests. The permitted description is a primary nominal-event-arm
performance comparator within the frozen feasible universe. Event-ledger equality proves
nominal input pairing, not that a road disruption was applied and read back. Likewise the
signal ledger is not proof that the bound controller actions were executed. Trusted input
consumption, event actuation/readback and traffic-signal action readback all remain false.

The result does not establish a globally strongest method, a
state-of-the-art method or a strongest resilience baseline. All major frozen public
baselines remain listed in the locked-evaluation template and must be reported in the final
study; calibration only identifies the primary comparator.

## Exact ties

All methods with the exact minimum primary score are reported as co-winners. If there is no
unique winner, `diagnostic_primary_comparator_method_id_or_null` is null. Ascending ASCII
method-id order supplies only an administrative representative for scheduling or file
layout. It is not a scientific tie-break and may not be described as evidence that one tied
method is stronger. All tied methods remain in locked evaluation.

Practical equivalence is broader than an exact arithmetic tie. A future production design
must prespecify a scientifically meaningful near-tie margin and cluster-level stability
analysis; neither is implemented in v0.5. Therefore an exact unique minimum remains only a
diagnostic id: the scientifically supported comparator is always null, and scientific
uniqueness and selection stability remain false.

## Machine and chronology boundary

The diagnostic replay requires a common source commit, SUMO binary hash and SUMO semantic
version across calibration executions. Distinct runtime-receipt hashes are expected for
distinct execution windows and are retained; receipt reuse is not treated as equivalence.
Matching these narrow fields does not prove that two machines or allocations are equivalent.
Any cross-machine use requires the separate T2 machine-binding admission protocol, including
physical-instance, allocation, process-tree, seven-axis runtime and scheduler evidence.

The registry, roster and template are currently exact-byte bound but not externally ordered
in time. Caller fields, local timestamps, self-contained public keys and self-hashes do not
prove that calibration inputs were frozen before results or that primary-comparator
commitment preceded locked-result access. Production use requires an externally signed
sequence:

1. inputs frozen;
2. calibration authorities issued;
3. calibration evidence closed;
4. primary comparator committed; and
5. locked results released.

The external trust root, issuer and signed-journal verifier are not implemented. Trusted
chronology therefore remains false.

## Scale boundary

The paired-event native adapter contract v0.2 uses the bounded complete-XML implementation
for diagnostic validation. Synthetic fixtures validate parser and cross-binding logic but
are not city-scale traffic evidence. Production use requires a streaming v0.3 adapter that
preserves the same planned-demand universe, exact metric, safety, provenance and deterministic
receipt semantics with bounded memory. Until that implementation and real server evidence
exist, city-scale replay and scientific inference remain false.
