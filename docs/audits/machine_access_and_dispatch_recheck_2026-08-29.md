# Machine access and dispatch recheck — 2026-08-29

## Scope

This internal, non-submission audit records a read-only connectivity recheck for
the compute resources designated for urban road traffic simulation and PINN
experiments.  It contains no password, private key, host fingerprint, command
history, scientific input, model output or traffic result.  The probe did not
start SUMO, TraCI, a traffic simulation step, PINN training or PINN inference.

The machine labels below are scheduling aliases only.  They are not runtime
identities and cannot be used to pool scientific results.

## Observation

| Resource | Non-interactive access observation | Dispatch disposition |
|---|---|---|
| GPU1 | Public-key authentication succeeded. | Eligible only for later workload-specific admission; no scientific run authorized by this probe. |
| GPU2 | Public-key authentication succeeded. | Eligible only for later workload-specific admission and as the designated supercomputer jump host; no scientific run authorized by this probe. |
| CPU1 | Public-key authentication succeeded.  The remote command environment is Windows rather than a POSIX shell. | Hold for scientific execution until a Windows processor-group-aware collector and an explicit Windows/WSL/container runtime boundary are verified. |
| CPU2 | SSH banner exchange timed out during this observation. | Temporarily unavailable; do not infer host failure or substitute another machine's evidence. |
| Supercomputer through GPU2 | The jump path reached the supercomputer authentication boundary, but non-interactive key authentication was not available. | No autonomous dispatch until a non-secret, non-interactive credential path and scheduler/node evidence are established. |

An `echo`-only follow-up confirmed that CPU1 authentication itself succeeded;
the earlier POSIX `printf` diagnostic failed because the remote command shell is
Windows.  That failure is a shell-semantics mismatch, not a failed login.

## Result-integrity consequence

Different machines can alter both numerical trajectories and elapsed time.
CPU microcode, GPU model and physical instance, driver and firmware, operating
system, glibc or Windows runtime, Python, SUMO/TraCI, numerical libraries,
thread placement, reduction order, deterministic-algorithm settings, device
selection, thermal state and shared load are therefore recorded separately.
A fixed random seed does not make changed runtime stacks interchangeable.

The experimental analysis must retain these distinctions:

1. candidate and strongest baseline are paired within the same admitted
   allocation and traffic input;
2. same-host repetitions estimate repeatability and use independent execution
   nonces;
3. cross-host comparisons replay the complete method pair and are labelled by
   the exact preregistered changed axes;
4. EVENT and NO_EVENT remain paired for the urban traffic resilience estimand;
5. machines and algorithmic seeds are not counted as independent scientific
   units;
6. fixed-work traffic metrics and wall-clock performance are analysed
   separately;
7. failed and not-launched slots remain in the frozen terminal roster and may
   not be removed by complete-case filtering; and
8. no result is pooled across runtime identities merely because two resources
   carry similar hardware names.

For a resilience cell that crosses two traffic-event arms, two methods and two
compute environments, the complete execution unit contains eight retained SUMO
slots.  This is an execution-coverage requirement, not an eightfold increase in
scientific sample size.

## Current decision

GPU1 and GPU2 are the only resources with confirmed non-interactive access in
this recheck, but neither is admitted by connectivity alone.  CPU1 requires a
different runtime and affinity evidence path; CPU2 requires a fresh successful
connection; the supercomputer requires non-interactive authentication plus
scheduler allocation, node identity and per-execution PRE/workload/POST
evidence.  Until those conditions are met, unavailable or incomparable
resources are excluded from dispatch rather than silently substituted.

## Controlled runtime recapture attempt

A later controlled zero-traffic recapture at source commit
`300cc3722abf30674901036e13ca08eca20f5b3b` passed the local frozen-policy,
two-slot target-separation, clean-commit, state-authority and deployment-bundle
checks. The persistent external sequence ledger advanced from 18 to 21 and
retains all three reservations.

The first GPU1 deployment session was closed by the remote side during SSH key
exchange. Authentication did not complete, no deployment session succeeded,
GPU2 was not contacted, SUMO was not started, no TraCI connection was opened,
and no traffic step was advanced. The bounded stdout/stderr and canonical
campaign-failure records were persisted outside the repository; the authority
fault state remains clear. This is a current access-availability failure, not
evidence that the earlier independently verified runtime receipts are false.
It also demonstrates why a successful historical login cannot be used as a
machine-admission decision for a later allocation.

The retained diagnostic inventory further confirms that nominally similar
machines are not interchangeable. GPU1 and GPU2 reported the same GPU model
class but different NVIDIA driver versions, Python patch releases, CPU
microcode identities and physical-instance digests. Those observed differences
remain explicit machine-factor axes. The diagnostic inventory itself is
formal-admission false and therefore informs contrast design only; it does not
authorize pooling or workload dispatch.
