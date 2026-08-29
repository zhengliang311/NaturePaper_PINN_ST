# T2 baseline registered-seed and SUMO-argv diagnostic binding v0.1

Status: `DIAGNOSTIC_ONLY_NON_AUTHORIZING`

Scientific execution authorized: `false`
Formal scientific use authorized: `false`

> Internal non-submission reproducibility record. This file is not manuscript
> text or Supplementary Information. Version identifiers, raw hashes, replay
> states, blockers, and authorization terms remain in the audit archive only.

## Purpose and boundary

This companion closes one diagnostic evidence gap between the frozen central
seed registry and the five random-seed fields accepted by T2 baseline raw
replay v0.5. It does not modify the frozen v0.5 contract or its hashes. It also
does not run SUMO, parse a SUMO configuration, attest a launcher, prove which
inputs a process consumed, or change any existing authorization state.

The implementation is
`src/cascade_pinn/sumo/baseline_registered_seed_argv_binding_v01.py`. The exact
canonical successor registry is
`configs/environments/t2_baseline_sumo_seed_registry_v0.2.json`, SHA-256
`d89ad49cc12c59dadb8cd0e7a448e8c8ebc19ca8aaa9f7afd30b9c94f8a44583`.
It binds the predecessor registry bytes at
`configs/environments/seed_registry_v0.1.json`, SHA-256
`5fbb1c22433272f3a39407774acc3faae90e141fa22eb624a298ebfb0b8bff9c`.

## Explicit domain mapping

The old registry does not contain distinct route-choice and SUMO-simulation
domains. Reusing `sumo_demand` for unrelated random processes would hide seed
coupling. The independent successor therefore uses five separate domains:

| T2 baseline v0.5 field | Successor registered domain | Repeat index |
|---|---|---|
| `algorithmic_initialization_seed` | `controller_initialization` | actual algorithmic repeat index |
| `event_realization_seed` | `incident_realization` | fixed `0` |
| `route_choice_seed` | `route_choice` | fixed `0` |
| `sumo_simulation_seed` | `sumo_simulation` | fixed `0` |
| `traffic_demand_seed` | `traffic_demand` | fixed `0` |

The successor retains the predecessor root seed but changes the domain prefix
to `CASCADE_PINN_T2_BASELINE_SUMO_SEED_V2`. It uses the same length-framed
`SHA256_DOMAIN_SEPARATED_UINT31-v1` construction implemented by
`scripts/remote/derive_registered_seeds_v01.py`. Consequently, controller
initialization is the only seed allowed to change across algorithmic repeats.
The four traffic/event/simulation seeds remain properties of the declared
scientific replicate rather than of optimizer repetition. Seeds and machines
remain measurement conditions, not additional scientific replicates.

## Exact argv-intent checks

Every repeat must provide canonical raw bytes for the existing
`T2-BASELINE-RANDOM-SEED-SPECIFICATION-v0.5.0` and
`T2-BASELINE-SUMO-COMMAND-SPECIFICATION-v0.5.0` objects. The adapter requires:

- exactly one canonical two-token `--seed <sumo_simulation_seed>` pair;
- exactly one each of `--threads 1`, `--thread-rngs 1`,
  `--device.rerouting.threads 0`, `--weights.random-factor 1`, and
  `--weights.random-factor.dynamic false`;
- no `--random`, `--random=*`, `--load-state`, or `--load-state=*` token;
- no SUMO `+option` grammar and no bare `--` token; in particular, `+random`
  cannot override or append to the registered randomness controls;
- no help/version/configuration-save/template/schema meta-exit option that
  would terminate before the intended simulation workload;
- byte-identical command specifications across controller repeats; and
- canonical JSON, exact registry hashes, unique repeat identities, unique
  controller seeds, and five non-colliding seed values per repeat.

These choices use one simulation thread, one preallocated RNG stream, disable
parallel rerouting, and disable randomized routing weights. They follow the
official [SUMO option reference](https://sumo.dlr.de/docs/sumo.html) and its
[reproducibility guidance](https://sumo.dlr.de/docs/Simulation/Randomness.html).
This check is scoped only to the registered randomness options; it does not
establish process liveness, parse every other SUMO option, or close runtime
semantics. The report therefore fixes `original_inputs_replayed_verified=false`;
the envelope-only verifier cannot upgrade that field or substitute a self-hash
for replay of the predecessor registry, successor registry, seed records and
command records supplied to the builder.
The official
[random-number option rules](https://sumo.dlr.de/docs/Basics/Using_the_Command_Line_Applications.html#random-number-options)
state that `--random` takes precedence over `--seed`. `--load-state` is
rejected for this fresh-process baseline path because a saved state can carry
simulation state, including the
[saved RNG state](https://sumo.dlr.de/docs/Simulation/SaveAndLoad.html#random-number-generators-rng),
that is not represented by the registered startup seed.

Combined `--option=value` spellings are rejected for every controlled option.
Duplicate, missing, conflicting, Boolean-as-integer, noncanonical, re-ordered
repeat, and re-signed envelope drift cases all fail closed.

## Why a passing report is not runtime closure

The report status is always
`PASS_NON_AUTHORIZING_ARGV_INTENT_ONLY`. A conforming argv proves only declared
startup intent. It does not establish the resolved option state because this
adapter neither parses the referenced `.sumocfg` bytes nor obtains a trusted
post-start option readback. In particular, a configuration file could still
enable time-randomized initialization. The report therefore fixes the
following blockers in every output:

- `CONFIGURATION_RANDOM_STATE_UNVERIFIED`;
- `SUMO_STARTUP_OPTION_READBACK_UNIMPLEMENTED`;
- `TRUSTED_LAUNCHER_AND_INPUT_CONSUMPTION_UNVERIFIED`;
- `T2_BASELINE_RAW_REPLAY_V0_5_REMAINS_REQUIRED`; and
- `FORMAL_SCIENTIFIC_EXECUTION_NOT_AUTHORIZED`.

The canonical report contains exact input hashes and a `report_sha256` over
the canonical report without that self-hash field. The envelope verifier
checks the self-hash, exact types, fixed non-authorizing semantics, repeat
relations and record structure. Without the original registry, seed and
command bytes it does not replay those inputs, and it cannot authorize a run.

Runtime closure requires a separately trusted launcher plus either verified
resolved configuration semantics or a startup option readback from the exact
bound SUMO process. It also requires all pre-existing v0.5, machine, runtime,
input-consumption and scientific admission conditions; this companion cannot
bypass any of them.

## Local verification scope

Focused tests are in
`tests/sumo/test_baseline_registered_seed_argv_binding_v01.py`. They are pure
Python contract tests. They do not import TraCI, start SUMO, advance a traffic
simulation step, train a PINN, access locked outcomes, or contact a server.
