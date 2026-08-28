# T2 v0.5 initial-state evidence red-team decision (2026-08-27)

## Decision

The first initial-state evidence implementation is rejected from the paired
first-step gate. Its 46 pure-software tests passed, but independently
executable counterexamples placed it on `HOLD` before any SUMO traffic run.

This review concerns road-transport simulation evidence only. No local or
server SUMO traffic step was executed.

## P0 findings

1. `initial_state_record.json` had two incompatible meanings. The capture
   module wrote a rich 12/13-key wrapper while the paired authority required a
   naked four-key object under the same name. Their TLS-state digest preimages
   and TLS order also differed, so the modules could not integrate.
2. The staggered TLS initial states were supplied by the caller rather than
   derived or independently verified. A plan with 0/15/30/45 s offsets but
   all four signals at phase 0, `GGr`, next switch 28 s was accepted.
3. The 38 getter records branched directly from the prelaunch head, omitted
   active-program setup, and were neither an unambiguous run/arm-scoped trace
   nor part of the adapter-plan chain.
4. Getter arguments were stored in mutable global dictionaries. Mutating the
   declared TLS ID could make the trace claim `L2` while the actual call still
   queried `U1`; capture and verification nevertheless passed.
5. Pair attestation consumed one shared naked record rather than two
   independently captured arm artifacts with their traces and durable
   receipts. It therefore could not establish pre-step equality of two SUMO
   processes.

## P1/P2 findings

Floating-point values passed fields declared as exact integers, integer zero
passed a Boolean authorization field, and nested hashes were compared through
Python numeric equality rather than exact canonical bytes. `-0.0`, missing
NFC checks, declarative receipts without readback, a single time getter around
18 non-atomic calls, ambiguous `getIDList` registration wording, and non-
run-scoped artifact paths were also reproducible gaps.

## Required correction

The rich per-arm evidence and naked four-key paired record need distinct
artifact identities and one canonical TLS-state preimage. Capture must bind a
durably verified active-program setup/readback artifact and the server-only
`T2-TLS-SV01` verdict. The capture trace must be run/arm scoped, include exact
immutable call specifications, have beginning and ending time checks, and be
durably closed and read back. Strict parsing must reject all numeric/type and
canonical-byte substitutions.

Pair attestation must eventually bind both arms' rich evidence artifacts and
prove their extracted naked records are byte-identical. Until that correction
and the server micro-gate pass, first-step status remains
`NOT_IMPLEMENTED_FAIL_CLOSED`.

## Second-round decision

The v0.5.1 rewrite passed 54 targeted pure-software tests and corrected rich
versus bare artifact identity, TLS-state ordering, strict clock/type checks,
and the fixed 20-call/40-record capture trace. Its theoretical offset formula
matches the SUMO traffic-light offset documentation [SUMO-TLS].
This does not establish the result of an actual `setProgram` on either server.
The independent second-round decision remains `HOLD`.

Executable counterexamples found six remaining P0 gaps:

1. a caller could synthesize all setup returns offline, pass `gate_status=PASS`,
   and obtain setup evidence without invoking a setup port or `setProgram`;
2. setup genesis omitted the prelaunch, compiled network, server runtime,
   process, session, connection, and launch identities, so a trace could be
   replayed across processes;
3. one fake port object could be relabelled to produce EVENT and NO_EVENT rich
   artifacts with equal bare records, without proving two SUMO processes;
4. `dataclasses.replace` could substitute forged rich, trace, and TLS-preimage
   bytes into an exact `ValidatedInitialStateEvidence` instance;
5. the exported nested TLS offset dictionary remained mutable and could
   redefine what the authority considered frozen; and
6. durability receipts could be self-constructed with Boolean fsync/readback
   assertions and no actual file write.

The pair layer must therefore re-run each arm's complete byte verifier and
must not trust a validated-object label. A trusted setup path must execute the
frozen setter/getter sequence itself, derive rather than accept PASS, bind the
same per-arm process/session/environment chain through setup and capture, and
use a real write-close-fsync-reopen-readback ledger with monotone causal
receipts. The two arms must have distinct process, session, connection, run,
trace, and rich-artifact identities. Frozen TLS literals also need immutable
storage, a fixed digest, and an exact cross-bind to the compiled-network TLS
report.

No SUMO traffic step was executed in either review. Until these findings and
`T2-TLS-SV01` close on the required servers, the component remains
non-authorizing development evidence.

[SUMO-TLS]: https://sumo.dlr.de/docs/Simulation/Traffic_Lights.html
## Third-round decision

The next candidate passed 67 targeted tests and correctly fixed the 4-setter,
16-getter setup sequence, the subsequent 20-getter capture, immutable TLS
literals, and complete 4-by-2 compiled-TLS semantic parsing. It still received
`HOLD` because the scientific source chain remained declarative.

The module accepted an arbitrary server-runtime digest instead of reverifying
the frozen runtime-lock raw bytes, and the pair accepted different runtime
digests across arms. Caller-provided fake ports and memory writers could also
produce evidence labelled module-executed even though they had no SUMO session
or operating-system fsync. Setup on one port object followed by capture on a
new object was accepted. Module-visible validation markers could again be used
with field replacement; complete byte revalidation caught the substitutions,
but object identity did not.

Pair process/session/connection identities were caller-provided digests rather
than reverified raw launch receipts, and only a small prelaunch subset was
compared. The artifact ledger was an in-memory list rather than a durable,
reloadable canonical ledger artifact. The correct correction is to treat all
local fake-port output as explicitly non-authoritative development evidence,
consume only raw runtime/launch/connection/artifact/ledger bytes, and reverify
those bytes at every boundary. If the real server receipt chain is absent,
the paired authority must be `NOT_IMPLEMENTED_FAIL_CLOSED` rather than fill the
gap with declarations.

`T2-TLS-SV01` and all DB-SV gates remain `NOT_RUN`; no traffic step was run.

## Final-round decision (2026-08-28)

The development-only initial-state boundary now closes all P0 findings within
its explicitly non-authorizing scope. It passed 82 complete module tests plus
163 related runtime-lock, prelaunch, run-manifest, and run-evidence regression
tests. No SUMO traffic step was executed.

The reviewed files and exact SHA-256 digests were:

- src/cascade_pinn/sumo/initial_state_v05.py:
  89b91a318d83f143c591053f943e7c13b52ae08eb596e42db979276feb06a711
- tests/sumo/test_initial_state_v05.py:
  ef7510ab6e16050d92fa7152a39a9f69d457d2201f208d6c9b902cbdb38fbf80

The final candidate revalidates the complete raw bundle before serialization,
normalizes bounded-parser failures, enforces byte/depth/node/string/integer and
cardinality limits, distinguishes EVENT and NO_EVENT process/session receipt
bytes, and provides a local OS single-writer ledger that can be reverified and
continued from a fresh process. Truncated, duplicated, reordered, and crash
half-line ledger tails fail closed.

P0 is therefore zero for this development-only boundary. One explicit P1
remains: the ledger is an unsigned hash chain and cannot prove server origin.
It is not runtime attestation, is not an execution capability, and cannot
authorize a first traffic step. The evidence role remains
NON_AUTHORITATIVE_DEVELOPMENT_NOT_RUN, server-origin proof remains false, and
the decision remains HOLD / NOT_IMPLEMENTED_FAIL_CLOSED until future
server-side attestation and gates are implemented and independently verified.
