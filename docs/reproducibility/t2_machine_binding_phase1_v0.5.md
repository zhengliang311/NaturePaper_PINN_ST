# T2 machine-binding v0.5 phase-1 foundation

> Internal reproducibility record only. This document is not manuscript or
> Supplementary Information text. Here, “network” means an urban road
> transportation network; computer-network security, exploitation and
> penetration testing are outside scope.

## Decision

Phase 1 specifies two deliberately narrow local components:

1. a bounded exact-byte canonical-JSON primitive; and
2. a static host-alias deployment-map preflight that cannot connect, dispatch
   or execute a command.

Their purpose is to prevent ambiguous local configuration from entering later
machine-evidence collection. Passing either component is not physical-machine
authentication, machine-binding admission, road-traffic simulation admission
or scientific evidence. All execution and inference authority remains false.

The authoritative phase-1 state is recorded in
`configs/environments/t2_machine_binding_phase1_contract_v0.5.json`. The
historical v0.3 and v0.4 contracts are not edited or promoted by this work.

## Status separation

Three states must never be collapsed:

- **implementation state** records whether the local parser and preflight code
  have passed their synthetic tests;
- **preflight state** records whether one local, non-secret deployment map is
  structurally resolvable; and
- **evidence state** records whether an externally authenticated physical
  instance, allocation and runtime evidence graph exists.

The first two may eventually become structurally valid while the third remains
`NOT_RUN`. No local boolean, alias, hostname, endpoint, account, port, device
model, caller digest or self-hash can advance the evidence state.

At this milestone, the exact-byte parser, closed bootstrap-record check,
nonconnecting alias-map preflight and fixed non-authorizing report have passed
local synthetic validation. This updates only the implementation state. No
deployment alias has been admitted for execution, and no production machine
evidence has been collected.

At this phase, production wire-schema coverage is exactly 0 of the 25 artifact
kinds required by v0.4. The complete evidence graph coverage is 0 of 36
instances. The closed parser-bootstrap record describes only this local
primitive. It is not a JSON Schema document, it is not the production
wire-schema registry, and it cannot authenticate itself.

## Exact-byte boundary

The public parser accepts only an exact built-in `bytes` object. It first
checks the byte limit and computes SHA-256; only then may it decode or parse.
It rejects a UTF-8 BOM, carriage return, missing or multiple terminal line
feeds, duplicate keys at any depth, floats, exponent notation, NaN/Infinity,
integers whose absolute value exceeds 2^63−1, non-NFC text, non-canonical escapes,
key-order differences, insignificant whitespace and tree-limit violations.
Canonical re-encoding must be byte-for-byte identical to the input.

The primitive does not accept a path, file descriptor, parsed mapping,
expected digest, verification key, status flag or caller-provided
`already_passed` value. Schema-specific exact-key and type checking remains a
separate caller-layer responsibility. Hashing before parsing is verified by a
spy test and by a sentinel hash failure that must prevent any parser call.

## Alias preflight boundary

An alias is only a local scheduling label. A structurally valid record maps one
alias to exactly one opaque physical-instance registry record identifier and
one opaque runtime-variant identifier. The map must not contain endpoints,
accounts, ports, credentials, private-key paths or command fragments. Wildcard,
node-pool, login and jump-host roles fail closed. Duplicate aliases or reuse of
one physical-instance record under multiple active aliases also fail closed.

The library exposes no callback, dispatch, shell, subprocess, socket, SSH or
remote-execution entry point. A successful diagnostic can return only fixed
non-authorizing status plus opaque record identifiers needed by a future,
separately reviewed collector. It must not launch that collector. Failure is
`NOT_RUN`; it is not downgraded to a warning or silently redirected to another
machine.

## Explicitly absent evidence

Phase 1 does not implement or claim any of the following:

- an out-of-band production trust root or trusted issuer registry;
- a frozen production wire-schema registry;
- a signed physical-instance registry;
- a role-neutral frozen pair specification;
- fresh v0.3 PRE/workload/POST replay;
- same-window scheduler allocation, launcher, runtime or complete process-
  lifecycle evidence;
- a core replay report, external release pin or final machine-binding envelope;
- SUMO/TraCI execution, PINN training or confirmatory statistical inference.

The local diagnostic therefore keeps at least these reason codes:
`EXTERNAL_TRUST_ROOT_UNAVAILABLE`,
`PRODUCTION_WIRE_SCHEMA_REGISTRY_UNAVAILABLE`,
`PHYSICAL_INSTANCE_BINDING_UNESTABLISHED`,
`V03_TRIPLET_REPLAY_NOT_PERFORMED`,
`SIGNED_ALLOCATION_LAUNCHER_LIFECYCLE_EVIDENCE_UNAVAILABLE`,
`FINAL_MACHINE_BINDING_ENVELOPE_UNAVAILABLE` and
`FORMAL_SCIENTIFIC_EXECUTION_NOT_AUTHORIZED`.

## Safe future reuse

The v0.3 `verify_run` logic may be reused only behind a future v0.5 wrapper
that parses the exact trusted contract bytes itself and obtains expected raw
hashes from a frozen external pair specification. The wrapper must not trust a
caller-supplied `(contract, contract_raw)` pair or the default repository path.
Generic v0.3 JSON and path readers do not satisfy the v0.5 NFC, resource-limit
or safe-ingestion profile and are not reused here.

Production code must not import the test-only signed-journal implementation.
Any future production signature verifier requires a separate domain,
key-purpose registry, verification-time policy and out-of-band trust root.

## Machine heterogeneity consequence

Different CPUs, GPUs, drivers, libraries, thread schedules and numerical
policies may change SUMO trajectories, PINN optimization paths and
threshold-adjacent statistical decisions. Each physical compute node and each
selected GPU is therefore a separate execution instance. Results from
different machines remain stratified unless a preregistered compute-environment
contrast and complete evidence establish the allowed comparison. Machine runs
and seeds never create additional urban-road-traffic scientific sampling units.

Version, gate, lock, fingerprint, pipeline, approval and release terminology in
this record belongs only to the non-submission audit archive. Nature-family
manuscript and Supplementary Information text must instead use the professional
language of urban road-traffic networks, traffic-signal control, resilience
under extreme events, traffic simulation, physics-informed neural networks,
statistical design and computational reproducibility—and may describe only
experiments and conclusions actually supported by completed evidence.
