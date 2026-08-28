# T2 demand and behaviour v0.5 red-team decision (2026-08-27)

## Decision

The v0.5 demand, route, and B0/B1/B2 semantics are normatively coherent at
the static contract/reference-test level after a failed first draft was
corrected. The decision is
`NORMATIVE_P0_PASS / PRODUCTION_SOFTWARE_P0_PASS / EXECUTION_HOLD_NOT_RUN`.

“Network” means only the road transportation network: roads, lanes,
movements, vehicles, routes, and traffic signals. Computer networks and all
computer-security activities are outside scope.

No SUMO traffic run was used in this review. Passing parser or reference tests
does not constitute DB-SV evidence, a scientific result, or publication
readiness.

## P0 counterexamples found in the first draft

The first v0.5 draft treated the PARTIAL event as blocking only the `U1_ST`
entry movement. That was false: `LU_VIA_X1` enters the event edge through
`u_c_0` but exits through affected lane `u_c_1` at `U2_ST`. The route was
therefore incorrectly labelled feasible. The same draft allowed
`LU_VIA_X1` to be its own B1 target and could block an entire edge in B2,
which conflated new-route availability with the grandfathered exit authority.

These counterexamples invalidated the first hashes and prohibited execution.
They are retained here rather than silently erased.

## Corrected normative closure

The corrected freeze has these properties:

1. all twelve movement records embed exact v0.4 TLS/from-lane/to-lane bindings;
2. v0.5 movement lanes equal the complete 14-lane v0.4 topology enumeration;
3. an event route is affected when any ordered movement enters from or exits
   to an impaired lane;
4. PARTIAL has exactly three destination-preserving B1 replacements, and FULL
   has exactly four;
5. B2 unavailable movements are independently derived from frozen movement
   records and impaired lanes;
6. B2 restricts upstream new route choice only and never revokes a
   grandfathered vehicle's exit authority;
7. all eight routes are checked against NO_EVENT, PARTIAL, and FULL, and all
   four OD pairs are tested under adversarial deterministic weights;
8. the 1,500 s sample is the completed pre-event interval
   `[1499.5,1500.0]`, and a 1,560 s departure is active before B1/B2
   classification;
9. all four generator algorithms are explicit machine-readable identifiers;
   and
10. every traffic micro-gate, smoke run, and campaign run is server-only.

The static reference suite produced `24 passed`. Frozen bytes are:

- contract file SHA-256:
  `7eef4f885a6374941a1c0ee1900419a97b4d1c4f393ed0cb9b7635b439cb954e`;
- self-excluding contract payload SHA-256:
  `36f53291b124d0e6df38907ca7bb303c919ce0a4a0802a197914ccf68782500a`;
- protocol SHA-256:
  `1d5ace49b636bb9d4d0e0f7f6de137460c7d6d7f118c54caf5e4df75159c092b`;
- executable reference source SHA-256:
  `fb85b43bdbd1e2e2b476b67941183c4d8afe20a7b8f784030a9515480353ece0`.

## First production demand-bundle candidate

The first strict production candidate pinned both contract digests and validated the
complete governance and topology statements, rejected missing algorithm IDs,
used exact nested schemas, distinguished verified from unverified bundles,
and included independent counter and full-record known answers. Its targeted
suite produced `50 passed`; the contract plus implementation suites produced
`74 passed`.

The first production-candidate bytes before correction were:

- module SHA-256:
  `b950476e2e7fc2553ac212aa11905ee78b16955a72702532ba19a2a59c74ffa5`;
- test SHA-256:
  `a0c8fc43f33b259bc89a8b44cc7a7607f51d0c9f360cd32dbb6d1fbfe60cf702`.

These passing tests do not yet close independent same-origin review and do not
make the campaign generator status executable. The contract intentionally
remains `NOT_IMPLEMENTED`, `HOLD`, and `NOT_RUN`.

## Independent production-candidate review

The independent review retained `HOLD`. It confirmed strong deterministic
road-demand generation, complete v0.4 topology binding, twelve golden bundles,
and strict ordinary input parsing, but found two authority-level P0 gaps.

First, `dataclasses.replace` could preserve the in-memory verification marker
while replacing bundle bytes and recomputing their self-hash. The module marker
could also be passed directly. The complete public byte loader correctly
rejected those altered bytes, so the required correction is clear: paired
consumers must accept candidate bytes and regenerate them at the consumption
boundary; an in-memory type or marker is never sufficient evidence.

Second, the module accepted a caller-provided contract file digest. With a
caller-recomputed digest, several self-consistent changes to DB-SV assumptions,
the paired-arm difference rule, or a TLS pass condition survived because those
sentences were schema-checked rather than value-frozen. Production entry points
must additionally pin the externally frozen contract, payload, and structural
contract digests and validate every governance value.

The review also required immutable algorithm identifiers, revalidation of any
in-memory authority object, bounded parser sizes/cardinalities, and an explicit
record that an independent second implementation was absent at that review
checkpoint. That historical absence did not change the deterministic algorithm
results, but it had to close before claiming a software crosscheck.

## Corrected production closure

The corrected generator closed the bounded software P0 checklist. Public
production entry points pin the v0.5 artifact, self-excluding payload, and v0.4
structural artifact digests. They reject caller re-rooting and semantically
validate the DB-SV01 assumption, paired-arm difference rule, TLS pass
condition, and all other frozen governance values.

The paired-facing interface accepts only raw bytes and regenerates the bundle
from frozen authority at the consumption boundary. Verified and authority
objects cannot be directly constructed or field-replaced, and algorithm
identifiers are deeply immutable. Parser size, depth, node, string, integer,
and cardinality budgets are fail-closed while the valid 2,000-vehicle HIGH
bundle remains accepted.

The corrected test suite at that checkpoint produced `61 passed`; contract plus
generator produced `85 passed`. Independent repetition of the bounded
old-problem checklist found no remaining software P0. Checkpoint bytes were:

- module SHA-256:
  `b6f4b0e4cbe4c8ed7facdc17e601c8f09cd54e52fb71b30f8005a0ea66257e6f`;
- test SHA-256:
  `847f038eb5cdb542f4c67279c77b50e1097768eb85f3eda84fb98ed8a8c840d4`.

## Second-implementation software-crosscheck alignment (2026-08-28)

A repository-local second implementation is now available with the exact status
`AVAILABLE_SOFTWARE_CROSSCHECK_NOT_EXTERNAL`. The oracle implementation has no
production-generator dependency. Its comparison harness intentionally imports
and calls production solely to require byte-for-byte agreement. The harness is
therefore not an externally independent implementation.

This closes the historical `NOT_AVAILABLE` software-evidence gap only at the
repository-local crosscheck level. The different-agent/no-copy statement is a
process declaration that repository contents cannot prove, and the known answers
share frozen repository authorities and same-task provenance. This is not
external replication, independent empirical evidence, DB-SV evidence, or a
scientific result.

The availability constants are metadata only and are not serialized into the
bundle preimage or artifact. A dedicated regression test retains the NOMINAL
preimage digest, final artifact digest, and exact final byte count. The combined
production-demand and oracle suites produced `119 passed` (`62` production,
`57` oracle); all twelve frozen preimages and artifacts remained byte-for-byte
equal across the two implementations.

Current aligned implementation/test bytes are:

- production module SHA-256:
  `066a93efde0ffe27b933c8a63a2903bfa70c3e982e88e14c7b3ab05b56272b34`;
- production test SHA-256:
  `c18d03dccbb52ea900460c638d8421a2be76cd3939191b83ab2ebcff8c0fc2e3`;
- oracle implementation SHA-256:
  `dbe3b9309134e06d246cffe1fef18ddffff1437a1de7408551579787d2829f82`;
- oracle test SHA-256:
  `9bca82d84a753ebbce563b294d86602cb4449d147de11baa9148eb54bc61291a`.

All traffic execution gates remain `NOT_RUN`; this status change cannot
authorize a smoke or campaign run and does not lift `HOLD_NOT_RUN`.

## Residual gates

The behaviour controller, production route XML/readback validator, real TraCI
port, durable paired runner, and completion verifier are not complete.
DB-SV01--DB-SV13 and `T2-TLS-SV01` remain `NOT_RUN`; isolated route
completion, same-time traces, and the grandfather/router cross-layer case must
pass on the frozen servers. No local SUMO traffic step is permitted.

Accordingly, smoke and campaign status remains `HOLD_NOT_RUN`.
