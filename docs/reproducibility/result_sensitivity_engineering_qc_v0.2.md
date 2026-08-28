# Cross-machine result-sensitivity engineering QC v0.2

This document is part of the non-submission reproducibility archive. It is not
scientific manuscript or supplementary-material prose. The protocol concerns
urban road traffic simulation, traffic-signal control, and physics-informed
neural-network computations only.

## Scope and interpretation

Machine configuration can affect SUMO event ordering, floating-point
reductions, optimization trajectories, wall-clock performance, and the
resulting urban-traffic metrics. A common random seed does not remove CPU ISA,
NUMA, BLAS, Python ABI, SUMO/TraCI, CUDA, GPU, driver, PyTorch, affinity, thread,
clock, and power effects. Version 0.2 therefore treats cross-machine checks as
engineering quality control. A pass does not replace city/event-level
replication, uncertainty quantification, effect estimation, or the
preregistered multiple-comparison procedure used for scientific inference.

The implementation is
`scripts/remote/aggregate_result_sensitivity_v02.py`. It does not accept a
standalone environment-pair assertion. Each environment is supplied as its raw
`ENV_PRE` and `ENV_POST` bytes, and the v0.2 compute-environment verifier
rebuilds the pair during aggregation. The public API has no replaceable
verifier parameter. The rebuilt pair must report internal consistency and
trusted-launcher formal admission. The analysis binds the clean source commit
in both `source_commit` and `preregistered_source_commit`.

The current compute-environment v0.2 verifier deliberately keeps
`formal_admission=false` until trusted-launcher attestation and software-runtime
semantic closure are implemented. Therefore the production sensitivity-v0.2
CLI cannot currently emit a diagnostic QC pass from real compute-v0.2 receipts.
Synthetic unit tests exercise downstream calculations only; they are not
admission evidence. This blocked state is intentional and fail-closed.

## Frozen analysis plan and later observations

The analysis plan and observations are different canonical JSON artifacts. The
plan includes the source commit; candidate and strongest-baseline
implementation and configuration hashes; all environments, scientific cases,
methods, metrics, repeats, and expected observation identifiers; scientific
sampling units and input hashes; domain-separated seed-assignment artifact
hashes; budget semantics; metric formula, unit, and direction; primary and
secondary endpoints; tolerance rationale; permitted three-class transitions;
the multiple-comparison strategy; and an environment-specific workload
identifier and workload-specification hash. Aggregation also requires the raw
bytes for every scientific input, method implementation/configuration, and
workload specification and replays every declared SHA-256. A digest-shaped
string alone is not evidence of those bytes.

The plan carries a SHA-256 commitment calculated after replacing only its
`preregistered_plan_sha256` field with 64 zeroes. A repository-controlled
registry records that commitment, analysis identifier, source commit, and
whole-second UTC registration time. Aggregation requires the registry's
SHA-256 as an independent operator/audit input. That trusted value is not read
from the plan or observations. This avoids both a circular hash construction
and an input that can bless its own newly fabricated registry. The registry
time must precede every normalized result artifact and the observations seal.

This external SHA-256 mode is explicitly diagnostic in v0.2; it is not code-
self-proving formal preregistration. Consequently every v0.2 report sets
`formal_preregistration_admission=false` and
`formal_engineering_qc_pass=false`, even when its diagnostic R0/R1/R2 checks
pass. A later formal revision must accept a separately recorded
preregistration commit, replay the fixed registry path from that Git object,
prove ancestry from the implementation source commit, and bind the execution
receipt to the corresponding source/workload manifest. The registry cannot
contain the SHA of the same Git commit that contains it because that would be
a cryptographic self-reference.

This is a deliberate two-commit gap, not a field that may be flipped after a
diagnostic pass. Formal admission needs an implementation/execution source
commit and a later immutable preregistration commit containing the plan and
registry commitment, plus independently retained chronology and a proved
ancestry/content relation. Version 0.2 implements neither Git-object replay nor
that dual-commit proof, so both formal fields always fail closed.

The checked-in registry is intentionally empty until a concrete analysis plan
is frozen. Adding a real entry and recording its artifact SHA must happen
before any associated result is generated.

The observations manifest contains only observation identifiers plus hashes of
normalized result artifacts and seed-start receipts. It has no metric-value
field. The aggregator reads the canonical result artifact, verifies its exact
byte hash, checks every plan/source/case/method/seed/budget binding, and then
extracts the binary64-hex value. A modified value therefore changes the result
artifact hash and cannot be substituted without also violating the frozen
observations binding.

The observations seal must be no earlier than every result-production time and
every `ENV_POST` collection time. Each seed-start receipt records an
interpreter-start time after registration. For every result the required order
is `ENV_PRE <= interpreter start <= result <= ENV_POST`, and the result must
carry the same process nonce as its seed-start receipt.

## Scientific units, methods, and seeds

R0 requires the full Cartesian matrix of candidate and strongest baseline,
environment, preregistered scientific case, metric, and the frozen three
execution repeats. Repeats for one case use the same scientific input, seed
assignment, and budget. Repeat index identifies a fresh execution, not a new
algorithmic seed, and every repeat has an independent process nonce.
SUMO canaries use bitwise identity of the normalized scientific result;
physics-informed neural-network canaries use preregistered absolute and
relative numerical tolerances.

R1 pairs candidate and strongest baseline on the same host, case, seed
assignment, scientific input, budget, source commit, and preregistered
method-specific implementation/configuration. Scientific-unit identifiers and
replayed raw-input hashes must each be distinct. Renaming a case or unit while
reusing byte-identical input therefore cannot create a new city, event, or
independent sampling unit. Distinct identifiers and bytes remain necessary but
not sufficient scientific evidence of independence; the sampling design is
assessed separately.

Seed-assignment bytes are parsed rather than accepted by hash shape. The
aggregator validates the seed registry, rebuilds each domain-separated
assignment, verifies its self-hash and exact canonical bytes, detects within-
assignment and across-batch domain collisions, and checks the
`PYTHONHASHSEED` value. A separate launcher receipt must record the ordered
events `PYTHONHASHSEED_EXPORTED`, `INTERPRETER_STARTED`, and
`PYTHONHASHSEED_READ_BACK`, with export and process-start readback equal to the
registered assignment. Seeds control algorithmic randomness; they are not
scientific replicates.

Each environment pair must bind the plan's workload identifier and the
raw-replayed workload-specification hash. Its `ENV_POST` result manifest binds
the plan, environment run/process nonce, workload, and exact normalized-result
artifact set. Hashes close the recorded campaign chain but remain integrity
evidence rather than remote-host signatures.

## Budget semantics

Every budget is explicitly `FIXED_WORK` or `WALL_CLOCK`.

`FIXED_WORK` is the reference for formal numerical comparisons. It specifies
epochs, episodes, optimizer steps, or simulation steps, and each result must
report the exact completed count. Candidate and baseline point to the same
preregistered budget identifier.

`WALL_CLOCK` is allowed only for performance questions. It requires exclusive
resources and raw, monotonically ordered load-envelope and clock/power sample
artifacts. The aggregator derives the observed load and clock/power variation
from those samples and compares them with preregistered thresholds. Missing
samples, insufficient samples, coarsely asserted hashes, excessive background
load, or excessive clock/power variation fails closed.

The result carries integer monotonic start and finish times. Their difference
must equal the declared actual duration, which must match the planned duration
within a preregistered fractional bound below one. The first and last raw load
and clock/power samples must equal the execution-window endpoints. Samples from
an unrelated short interval cannot certify a longer run, and materially
different candidate/baseline durations cannot share a nominal budget.

## R2 runtime classification and outcome preservation

`IDENTICAL_STABLE_IDENTITY` is used only when the complete verified stable-
identity SHA-256 values and preimages match. Otherwise, all leaf differences in
the raw stable identities must be covered by a changed, contract-classified
identity field. Digest fields classify their complete recorded section. Any
remaining leaf becomes `UNCLASSIFIED_STABLE_IDENTITY_DIFFERENCE` and fails R2.

Python ABI/implementation/version or SUMO binary/version/TraCI differences are
`FULL_RUNTIME_SENSITIVITY`. Hardware and software-runtime classifications
remain explicit, and the full mismatch list is retained. Only
`IDENTICAL_STABLE_IDENTITY` can produce an
`equivalent_runtime_reproduction_verdict`. Every other classified difference
is reported only as `different_runtime_robustness_verdict`.

Each paired candidate advantage is categorized as `BETTER`, `EQUIVALENT`, or
`WORSE` using the preregistered practical-equivalence margin. The authoritative
contract requires exact category invariance and a plan cannot bless an off-
diagonal transition. In particular, `BETTER->EQUIVALENT` is not silently
treated as success. R2 also
requires identical paired case sets, bounded relative-advantage change, and
bounded absolute machine shift for both candidate and strongest baseline.

Every input value and derived spread, advantage, mean, tolerance, delta, and
method shift must remain finite binary64. Overflow to infinity or a subsequent
`inf-inf` NaN is a validation error, never an implicit comparison pass.

## Fail-closed boundary

The v0.2 report records raw environment-receipt hashes, plan/observations/
registry hashes, all normalized result artifact hashes, R0/R1/R2 rows, runtime
classifications, separate robustness/reproduction verdicts, and reason codes.
It states `engineering_qc_only=true` and
`scientific_inference_required_separately=true`. Environment hashes and
artifact hashes are integrity evidence, not remote-host signatures.

The command-line exit status is `0` only for a diagnostic overall engineering-
QC pass and `2` for a fully parsed diagnostic QC failure; malformed or
untrusted evidence also exits nonzero. Exit `0` never implies formal admission
because both formal report fields remain false in v0.2.
