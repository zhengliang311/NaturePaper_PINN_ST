# Compute-environment and cross-machine sensitivity protocol v0.1

This document belongs to the non-submission reproducibility archive. It defines
how machine-dependent numerical effects are separated from the urban road
traffic scientific comparison. It contains no server address, account name,
credential, or private filesystem location.

## Why machine configuration is a scientific concern

CPU instruction sets, NUMA placement, BLAS libraries, GPU architecture, CUDA
and driver combinations, Python ABI, PyTorch numerical modes, and SUMO/TraCI
versions can all change execution order or floating-point results. A result is
therefore not treated as machine-independent merely because the same random
seed was used.

The audit records stable runtime identity separately from transient machine
load. Stable identity includes CPU and NUMA topology, GPU UUID/model/compute
capability, Python ABI and import origins, SUMO and TraCI artifacts, loaded BLAS
libraries after a matrix multiplication, thread settings, PyTorch deterministic
and TF32/AMP state, and software-lock or container identity. Transient load
includes available memory, disk space, load average, GPU utilization,
temperature, and power draw.

## Reference profiles

`STRICT_CPU_REF` is the CPU numerical-reference profile. It requires a recorded
Python runtime, SUMO runtime, and software identity, forbids AMP and TF32, and
requires deterministic numerical settings when PyTorch is present.

For v0.1, the CPU profile recognizes the existing complete SUMO runtime-lock
artifact or an immutable container digest. A project metadata file such as
`pyproject.toml` by itself is not a complete environment lock. The GPU profile
does not yet name a complete dependency-lock file; until one is added, it needs
an immutable container digest and otherwise reports `SOFTWARE_LOCK_INCOMPLETE`.

`STRICT_GPU_REF` is the single-GPU numerical-reference profile. In addition to
the CPU-profile evidence, it requires a visible CUDA GPU and PyTorch CUDA
runtime. Deterministic algorithms must be enabled, cuDNN benchmarking must be
disabled, and AMP and TF32 must be disabled. Production AMP/TF32 runs, if later
scientifically justified, are a separate sensitivity condition and cannot be
reported as strict-reference runs.

The collector is importable so that an experiment can configure and read back
process-local PyTorch settings in the same interpreter. A standalone collector
process cannot attest settings in a different Python process.

## Evidence sequence

1. Record `ENV_PRE` immediately before the workload and `ENV_POST` immediately
   after it. The verifier requires identical stable-identity hashes; transient
   load is retained but is not required to match.
2. R0 repeats an identical canary at least three times on the same machine with
   the same scenario and seed assignment. SUMO canaries may require bitwise
   artifact identity. PINN canaries use prespecified numerical equivalence and
   effect equivalence; neural-network weights are not required to be bitwise
   identical. R0 tests numerical repeatability, not scientific uncertainty.
3. R1 runs the candidate method and the strongest baseline on the same host,
   with identical scenario and seed-assignment sets. This paired contrast is the
   primary protection against host speed and runtime confounding.
4. R2 repeats the paired contrast on another machine and tests whether the
   direction and magnitude of the candidate's relative advantage are stable
   within prespecified, metric-specific tolerances.

The metric tolerances and practical-equivalence margins must be fixed in the
sensitivity input before aggregation. Each metric declares whether its source
is measurement resolution or a prespecified minimum practically important
difference and identifies the corresponding analysis-plan entry. R2 separately
checks the absolute cross-machine shift of each method and the cross-machine
change in paired relative advantage. Thresholds are encoded as Python binary64
hex strings; decimal JSON floating-point values are rejected. The aggregator
reports paired means and worst-case shifts and cannot derive a threshold from
the observed results.

## Runtime classification

A Python major/minor or ABI difference, a SUMO version/binary difference, or a
TraCI source difference is labelled `FULL_RUNTIME_SENSITIVITY`. Such a
comparison is useful robustness evidence but is not equivalent-runtime
reproduction. With matching Python/SUMO identities, differences in the
software lock, BLAS, executable, or PyTorch build are labelled
`SOFTWARE_RUNTIME_SENSITIVITY`. If those match but CPU/GPU/NUMA identity differs,
the comparison is `HARDWARE_SENSITIVITY`.

## Seed interpretation

Seeds are derived with domain-separated SHA-256 for SUMO demand, incident
realization, observation missingness, Python hashing, and model initialization.
`PYTHONHASHSEED` must be set by the launcher before Python starts. A collection
of different seeds controls algorithmic randomness; it does not create new
traffic scenarios, observed events, cities, or other independent scientific
replicates. Scientific replicate identifiers and their sampling unit must be
declared independently.

## Limits

The artifact hashes prove byte identity of the recorded evidence under the
project collector. They are not remote-host signatures. Scheduler placement,
container digest, and experiment-process readback must be supplied by the
actual launcher; missing information remains visible and cannot be inferred
from a host name or GPU model.
