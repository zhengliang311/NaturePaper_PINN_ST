# DB-SV02--DB-SV06 server microgate protocol v0.1

Status: `DRAFT_NOT_RUN`

Decision: `HOLD_BEFORE_SERVER_EXECUTION`

Domain: urban road-transportation networks only
Submission status: internal reproducibility/audit material; not manuscript or Supplementary Information

## Current conclusion

This version closes the byte-level fixture, collection grammar, raw replay,
negative tests, and machine-difference claim boundary. It does not authorize a
server launch and cannot issue a formal DB gate `PASS`. Even a semantically
complete future receipt is classified as `DIAGNOSTIC_REPLAY_COMPLETE_HOLD`,
with DB-SV02--DB-SV06 remaining `NOT_RUN`.

Two formal blockers are frozen in the contract:

- `CURRENT_COLLECTOR_PROCESS_EXECUTED_RUNTIME_BINDING_UNIMPLEMENTED`
- `TRUSTED_LAUNCHER_SOURCE_AND_CONSUMPTION_CLOSURE_UNIMPLEMENTED`

The present collector rechecks its source, Python executable, TraCI origin,
SUMO and netconvert before/after collection, binds them to a same-`run_id`
runtime receipt, and uses a clean child environment. Those checks are useful
diagnostics, but they do not independently prove that the currently executing
Python process consumed the complete pinned source/import tree or exclude
`sitecustomize`, `sys.modules`, bytecode, or launcher substitution. A later
trusted same-process launcher/consumption closure must remove both blockers in
a new version before formal gate activation.

No server connection, SUMO traffic process, or local `simulationStep` was used
to prepare or test this version.

## Controlled artifacts

- Contract: `configs/physics/t2_db_sv02_sv06_server_contract_v0.1.json`
- Pure fixture and replay implementation:
  `src/cascade_pinn/sumo/db_sv02_sv06_v01.py`
- Linux-only collector:
  `scripts/sumo/collect_server_db_sv02_sv06_v01.py`
- Read-only independent verifier:
  `scripts/sumo/verify_server_db_sv02_sv06_v01.py`
- Pure/static tests: `tests/sumo/test_db_sv02_sv06_v01.py`

The deterministic fixture embeds the contract, five pinned authority sources,
four network inputs, eight route cases, the runtime receipt/deployment
manifest, and the controlled source closure needed by this microgate. Fixture
reconstruction must be byte-identical to the received USTAR archive.

## Role design and machine-configuration boundary

The primary compatibility pair is:

1. `GPU1_ISOLATED_SUMO_1_25_REFERENCE`;
2. `GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY`.

This pair changes both host and SUMO version. Therefore it can support only the
combination-level statement “the frozen semantics were observed under both
configured host/software combinations.” It cannot identify a machine effect,
a SUMO-version effect, or attribute any difference between them. Every paired
diagnostic carries the fixed result
`MACHINE_EFFECT_NOT_IDENTIFIABLE_FROM_CONFOUNDED_ROLE_PAIR`.

The contract also reserves
`GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE` as an engineering-sensitivity
role. Comparing GPU1 and GPU2 with SUMO 1.25 reduces one source of confounding,
but Python/runtime and host differences may remain, so it is still not a
causal machine-effect experiment. A publishable machine-sensitivity claim
would require a pre-registered matched design: identical SUMO, TraCI, Python,
dependency/container bytes and clean environment on multiple hosts, plus a
same-host software-version contrast, repeated runs, and a frozen equivalence
policy.

The stable context fingerprint covers host ID, role class, kernel family and
release, architecture, and Python version. The runtime-receipt artifact hash is
kept separate so repeated captures on the same configuration do not
automatically look like different configurations. Child processes receive
only the frozen runtime paths plus `LANG=C`, `LC_ALL=C`, `TZ=UTC`,
`OMP_NUM_THREADS=1`, and `OPENBLAS_NUM_THREADS=1`; `LD_PRELOAD` must be empty.

## Frozen observations

Each target route uses one fresh isolated SUMO process, one vehicle scheduled
at 1.0 s, and the same-origin/same-destination alternate as its initial route.
The collector advances only on exact 500 ms target times.

- DB-SV02: the vehicle first appears on the exact 1,000 ms grid step;
  `vehicle.getDeparture` is exact positive 1.0 binary64 and the real frozen API
  `vehicle.getDepartDelay` is exact positive zero binary64.
- DB-SV03: the persisted receipt of
  `simulation.getDepartedIDList` precedes same-step vehicle ID addressability
  and the state getters, with no intervening `simulationStep`.
- DB-SV04: every one of the eight frozen target routes is supplied to
  `vehicle.setRoute`; its first edge equals the observed current source edge;
  the call has a normal return receipt.
- DB-SV05: the immediately following `vehicle.getRoute` exactly equals the
  complete requested edge sequence.
- DB-SV06: every state sample records road ID, lane ID, route index, lane
  position, lane length and complete route. External states must match the
  route edge/lane and frozen edge length. Internal states must match one exact
  compiled-network `fromLane`/`toLane`/`via` connection, the compiled internal
  lane length, ordered movement identity, and nondecreasing adjacent route
  index. A movement transition may contain multiple consecutive samples on
  the same internal lane, but cannot recur after leaving it. The verifier
  requires the exact route movement order and observes exit from the final
  internal connection onto the sink edge. The eight-session union, not an
  individual session, must cover all 12 frozen internal movements.

The compiled network must independently show every relevant internal lane is
strictly longer than `13.89 m/s × 0.5 s = 6.945 m`. This provides the structural
dwell-time basis for observing at least one post-step sample on each via at the
frozen speed upper bound; a network that violates the inequality fails closed.

`simulationStep` must return the exact empty list expected from the frozen
TraCI 1.18/1.25 connection implementation with zero subscriptions. The server
version text must contain the role's exact SUMO semantic version. SUMO stderr
must be empty, and stdout containing warning, collision, or error tokens is
rejected.

## Raw evidence and independent replay

Before every TraCI call the collector appends and `fsync`s an `INTENT` record.
After the call it appends and `fsync`s either a `RETURN` or `ERROR` receipt.
Records are canonical JSONL, binary64 values use `float.hex()`, and both record
self-hashes and the previous-record chain are verified. The verifier ignores
collector summaries and replays the complete call/result grammar.

TraCI's native Python trace is retained and must exactly reconstruct the call
sequence. It has no results or wire bytes, so it is explicitly only a
call-sequence consistency audit, not a second independent measurement source.

A complete per-role semantic replay still produces only a diagnostic HOLD.
The only paired API accepts both roles' raw receipts, runtime receipts and
deployment manifests and replays both inside one call. Direct aggregation of
Python observation objects is permanently rejected because in-process Python
objects are not security capabilities.

## Failure evidence boundary

The collector creates and durably persists `preflight.json` before fixture or
runtime work. On an exception it scans the final work directory, embeds every
regular file it observes, records a canonical inventory hash, and writes a
self-hashed failure envelope to a previously absent output path. The verifier
requires the exact external campaign/run/role/commit/fixture/runtime pins and
the embedded preflight record. Verified failure evidence always returns HOLD
and can never substitute for a successful semantic receipt.

This mechanism proves integrity of the collector-observed final directory
snapshot under a non-adversarial collector assumption. It cannot independently
prove that a compromised collector did not delete a file before scanning or
selectively omit a file while rewriting its self-declared inventory. Therefore
the project permanently forbids describing this envelope as independent
“complete failure evidence” or “proof of no silent omission.” An external
append-only creation ledger or trusted supervisor would be required for that
stronger claim.

## Future server sequence (not authorized in v0.1)

After a new version implements and verifies the trusted executed-runtime and
source-consumption closure, the operator may:

1. create one fresh shared campaign/run ID and capture the runtime receipt with
   that exact run ID on each role;
2. build the deterministic fixture from the fixed contract, runtime receipt,
   deployment manifest and source commit;
3. launch the collector through the trusted wrapper with externally pinned
   collector, fixture and runtime-receipt SHA-256 values;
4. preserve the raw success or failure receipt without editing;
5. run the independent verifier on a separate operator surface;
6. replay both primary raw evidence sets together; separately run the SUMO 1.25
   cross-host engineering-sensitivity comparison;
7. retain all outputs and any mismatch as HOLD without changing a threshold,
   route, step, seed, or evidence rule in place.

Until that successor version exists, the only valid command is the read-only
contract inspection:

```text
PYTHONPATH=src python scripts/sumo/verify_server_db_sv02_sv06_v01.py contract
```

Expected status is `DRAFT_NOT_RUN`, all five gates are `NOT_RUN`, and the
decision is `HOLD_BEFORE_SERVER_EXECUTION`.
