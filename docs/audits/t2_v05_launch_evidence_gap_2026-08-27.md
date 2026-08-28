# T2 v0.5 launch-evidence integration audit (2026-08-27)

## Decision

The schema 0.4.0 launch/completion manifest is valid for its frozen structural
scope but is not, by itself, authority to launch a v0.5 paired traffic run.
The integration decision is `HOLD_NOT_RUN` until a versioned v0.5 companion
authority closes the gaps below. The existing v0.4 schema and digest must not
be silently reinterpreted.

This is an audit of road-transport simulation evidence, not computer-network
or security work.

## P0 gaps

1. The launch manifest does not bind the v0.5 demand/behaviour contract,
   complete demand-route bundle, selected profile and behaviour, TLS plan,
   six-boundary latent event schedule, initial state, pair identity, and arm
   execution identity.
2. Pair equality is not established by calling the same constructor twice.
   EVENT and NO_EVENT require separately produced arm artifacts, exact shared
   byte equality, a durable two-party prelaunch barrier, and explicit proof
   that the adapter arm is the only exogenous difference.
3. The current prelaunch evidence covers options and lane baselines but not
   time, registered vehicle IDs, and the exact TLS program, phase, state, and
   next switch required for a paired initial-state record.
4. Completion can currently succeed without v0.5 behaviour/state traces,
   route-decision evidence, pair attestation, and the exact DB-SV/SV gate set.
5. The compiled TLS file contains both frozen programs for every signal, but
   no pre-step transaction or separately compiled single-plan artifact proves
   which program is active. A plan ID string alone is not selection evidence.

## Required companion artifacts

The versioned integration layer must durably bind at least:

- `demand_route_bundle.json` and the actual route/additional XML bytes;
- `latent_event_schedule.json` with all six exact boundaries;
- `initial_state_record.json` captured after validated prelaunch and before
  the first `simulationStep`;
- a complete TLS-plan artifact plus durable setup/readback evidence showing
  the selected program is active at all four signals;
- `paired_input_identity.json`, separate arm execution identities, and a
  `pair_prelaunch_attestation.json` containing exactly EVENT and NO_EVENT;
- `behavior_execution_trace.jsonl`, `behavior_state_trace.jsonl`, and
  `route_decision.csv`; and
- durable artifact receipts, chain counts/tips, terminal evidence, and the
  exact local/remote gate verdicts required for completion.

The companion verifier must reject a draft/hold contract, missing generator,
any non-passing DB-SV01--DB-SV13 or SV01--SV13 gate, arbitrary prelaunch record
counts, non-canonical bytes, mismatched arm artifacts, or re-hashed forgeries.

No first simulation step is authorized by the current artifacts.
