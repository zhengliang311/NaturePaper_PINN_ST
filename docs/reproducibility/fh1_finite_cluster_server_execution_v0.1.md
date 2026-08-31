# F-H1 finite-cluster server execution record v0.1

> Internal reproducibility and compute-audit record only. This record contains no
> connection details, authorizes no confirmatory analysis, and must not enter manuscript
> or Supplementary Information prose.

## Scope and present authority

The F-H1 finite-cluster inference and operating-characteristic laboratory are
CPU-oriented NumPy/SciPy workloads. GPU execution provides no algorithmic benefit. At
this stage, server runs are limited to synthetic method diagnostics, deterministic
replay, environment sensitivity and capacity measurement. They do not establish the
urban-traffic scientific result, validate a confirmatory method, freeze sample size or
authorize publication claims.

A machine, process, seed or Monte Carlo replicate is never an additional road-traffic
observation. Scientific parent-event clusters and cities remain the only candidate
observational and outer dependence units.

## Machine assignment

- Supercomputer CPU node001 is the reference environment for four clean-process
  benchmarks and the first complete registered scenario cells.
- CPU node002 repeats selected node001 scenarios with the same seed in a fresh process.
  These are deterministic reproducibility copies, not independent Monte Carlo evidence.
- CPU nodes003--006 receive different complete, prospectively enumerated scenario cells.
  A scenario's full Monte Carlo stream stays on one physical environment.
- GPU1 may run CPU-only heterogeneous-Linux sensitivity copies with CUDA disabled.
  These copies remain separate from the supercomputer results.
- GPU2 is reserved for the jump path, staging and return transfer. It must not run F-H1
  computation while serving that role.
- CPU1 and CPU2 do not produce scientific results until Windows processor-group, NUMA,
  affinity, thread-pool and runtime-closure evidence has been completed.
- Nominally identical CPU nodes are treated as distinct physical instances until their
  environment projections and deterministic canaries have been compared.

A preflight and compute-environment record must be captured inside the allocated compute
node. A login-node or jump-host record cannot stand in for the process that generated a
result.

## Random streams and non-pooling

Each canonical scenario binds its seed, PCG64 policy, complete scenario bytes, source
revision and runtime identity. Every staged scenario and result must also be bound to an
independently retained manifest SHA-256; a self-consistent reconstructed artifact is not
sufficient proof that it is the intended artifact. The same seed on another machine is a
deterministic copy and cannot increase Monte Carlo precision. Different seeds also cannot be concatenated
across environments unless a prospective shard-and-combine algorithm is separately
specified and validated; none is authorized in v0.1.

When precision is inadequate, a new complete scenario with a larger registered replicate
count is run. Old and appended counts are not added after looking at results. The
laboratory confidence level remains fixed at 99%; sampled-WCR decision stability uses
Bonferroni intervals over all requested decisions in both arms and cannot be relaxed to
make an otherwise inadequate cell pass.

PCG64 bit-stream identity alone does not guarantee identical downstream beta, binomial or
other distribution transforms across NumPy versions. NumPy, SciPy, BLAS, libm, CPU and
operating-system differences therefore define separate environment-specific results.
The semantic comparison reports exact equality, paired-finite binary64/ULP and absolute
differences, absolute-difference overflow, decision flips and failure categories. The
fixed runner and independent replay verifier now bind this projection to machine-specific
environment and raw-artifact evidence. Neither layer averages p-values, type-I-error
diagnostics, power diagnostics or coverage across machines.

## Environment-neutral semantic comparison

Raw scenario and result identities are intentionally machine-bound: the scenario embeds
the canonical compute-environment-record digest and live Python/NumPy/SciPy/platform
identity, and the result embeds that scenario digest. Exact raw hashes therefore cannot
be required to match across different environments.

Cross-machine comparison uses a positive-list semantic projection, never recursive
field deletion. The scenario projection retains every scientific, numerical, RNG,
no-pooling, authority and reason field; inside `identity` it retains only the design-plan,
scenario-source and simulation-code digests, excluding the caller environment digest and
live runtime identity. The result projection retains every field except the machine-bound
scenario digest. The planned separate machine-bound receipt will bind design, scenario,
result, environment-pair and projection hashes.

Two bundles are comparable only when design, source, simulation, seed and the complete
environment-neutral scenario configuration are identical. The configuration digest
excludes only the already-separate identity digests and seed. Materialization requires
independent expected values for all five identities; none may be selected by the
transported projection itself.

A manifest-loaded projection is transport evidence only. Until source replay or a future
independently verified machine-bound receipt promotes it, comparison status remains
`UNVERIFIED_TRANSPORT_ONLY`: exact transport-byte equality may be reported, but exact
scientific-semantic equality remains unavailable. Static non-authority, no-automatic-
recommendation, no-confirmatory-validity and scientific-unit-accounting invariants are
revalidated even at the transport layer. Result-leaf diagnostics compute binary64
absolute and ULP differences only when both values of a schema-marked
`*_binary64_hex` field are canonical finite values. The paired-finite count excludes
null-to-finite changes; recursive leaf differences still retain those changes. If the
binary64 subtraction overflows despite finite endpoints, the absolute value is null with
an explicit overflow flag while the exact ULP distance remains available. Status and
Boolean-decision changes are recorded separately.

A different identity or scenario configuration is hard-incomparable. With identical
comparability identities, `COMPARABLE_LOCAL_SOURCE_REPLAY_DIAGNOSTIC_ONLY` establishes
only deterministic consistency of caller-supplied local artifacts. Independent-manifest,
machine-bound-replay-receipt and scientific-repeatability flags remain false until the
fixed independent replay verifier validates the complete source and evidence bundle. No
status permits cross-machine Monte Carlo pooling, p-value averaging or an increase in
scientific sample size.

## Thread, affinity and process boundary

Every intended Linux process fixes Python hash behavior and sets BLIS, MKL, NumExpr,
OpenMP, OpenBLAS and VecLib thread counts to one. Dynamic MKL and OpenMP adjustment is
disabled. The run record retains exact thread variables, CPU affinity, NUMA placement,
argv, source commit, scenario identity, result identity, stdout, stderr and exit code.

Every benchmark or scientific diagnostic starts in a clean process. Failed attempts,
retries and duplicate-seed copies remain in the audit record and are never silently
relabelled as new Monte Carlo replicates.

## Fixed runner, exact replay count and completion semantics

The fixed server runner accepts no arbitrary command. For one canonical scenario it
performs exactly two complete numerical executions: the primary execution and one raw
scientific-artifact replay. The independent verifier likewise performs exactly two
complete executions: one replay while validating the transported runner receipt and one
fresh machine-local execution. In both programs, both executions occur between live PRE
and POST compute-environment observations. Factory-binding and transport-projection
validation are deliberately non-numerical and cannot add hidden executions.

The raw replay produces an immutable in-memory evidence object bound to the complete
seven-file scientific-artifact inventory and the replay-plan digest. Receipt assembly
reuses only this bound evidence; it cannot replay a different artifact set or silently
perform another numerical run. A transport projection never claims local source replay.

Runner and verifier publication is two-stage. Payloads are created without a completion
marker, flushed, closed, read again as exact bytes, replayed against their manifests and
validated as complete receipts. Live source, input and bytecode-cache conditions are then
rechecked. Only afterward is the completion marker created exclusively and the bundle
directory synchronized. Consequently, the marker means that a closed payload was
verified; it does not mean that a parent process subsequently observed worker exit. A
parent timeout may therefore leave a valid recoverable evidence bundle and must not
delete or invalidate its marker.

## Required clean-process benchmarks

Before scenario fan-out, every physical node intended for use runs four independent
process classes:

1. a small hand-checkable scenario;
2. the largest intended exact-Rademacher enumeration;
3. the largest intended G times B inference workload; and
4. the largest complete city/parent-cluster power-laboratory scenario and replicate
   count.

Each class retains the raw verbose process-resource report or controlled equivalent:
maximum resident set size, user and system CPU time, elapsed time, cgroup memory peak
when available, scheduler MaxRSS when available, thread environment, affinity/NUMA,
source revision, canonical input/output digests and every exit status.

The inference kernel's 64 MiB estimated working-array cap and 100,000,000 transformed-
element refusal are defensive safeguards, not whole-process capacity evidence. Planned
concurrency uses measured clean-process peak memory with at least approximately twofold
headroom, then compares a single-task and planned-concurrency same-seed canary. Timing is
used only for capacity planning, not cross-machine performance-superiority claims.

## Existing reusable records and tools

- configs/governance/compute_inventory.yaml
- docs/audits/cross_machine_reproducibility_gap_audit_2026-08-29.md
- docs/audits/machine_configuration_result_effects_and_v05_design_2026-08-30.md
- scripts/remote/read_only_preflight.py
- scripts/remote/collect_compute_environment_v03.py
- scripts/remote/verify_compute_environment_v03.py
- configs/environments/compute_environment_identity_contract_v0.3.json
- scripts/remote/compute_trusted_launcher_v03.py
- scripts/remote/compute_trusted_supervisor_v03.py
- scripts/remote/compute_trusted_run_common_v03.py
- scripts/remote/verify_compute_trusted_run_v03.py
- scripts/remote/verify_result_sensitivity_v03.py
- src/cascade_pinn/evaluation/fh1_finite_cluster_server_bundle.py
- tests/evaluation/test_fh1_finite_cluster_server_bundle.py
- scripts/remote/fh1_finite_cluster_replay_common_v01.py
- scripts/remote/run_fh1_finite_cluster_power_v01.py
- scripts/remote/verify_fh1_finite_cluster_replay_receipt_v01.py
- tests/workflows/test_fh1_finite_cluster_replay_common_v01.py
- tests/workflows/test_fh1_finite_cluster_replay_common_security_v01.py
- tests/workflows/test_run_fh1_finite_cluster_power_v01.py
- tests/workflows/test_verify_fh1_finite_cluster_replay_receipt_v01.py

The current trusted launcher still uses an earlier environment collector and must not be
treated as a complete v0.3 chain. SUMO-specific remote operators encode SUMO roles and
slot semantics and are not generic F-H1 launchers.

## Tools still required before deployment

1. a clean-process benchmark wrapper retaining process, cgroup and scheduler memory;
2. a fixed-policy double-hop HPC operator with host-key checking and no free-form remote
   command surface; and
3. a manifest-bound, no-overwrite, hash-verifying staged result puller.

The canonical-scenario runner, complete run-bundle validator and machine-bound replay
receipt verifier are implemented and locally regression-tested. They remain ineligible
for scientific deployment until their exact source revision is committed, the minimal
runtime closure is fixed and a Linux clean-process end-to-end canary is retained.

A minimal CPU-only CPython/NumPy/SciPy/BLAS runtime closure should be prepared instead of
deploying the much larger CUDA/PINN runtime for this statistical workload.

## Current disposition

The deployment design is scientifically reasonable for synthetic method evaluation only.
No remote F-H1 power-lab experiment should be interpreted as confirmatory evidence until
the scenario roster, seed map, machine assignment, environment closure, run-bundle
verifier and method-validation criteria are prospectively fixed and independently
verified.