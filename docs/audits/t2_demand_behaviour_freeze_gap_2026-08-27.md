# T2 demand and behaviour pre-execution audit (2026-08-27)

## Decision

T2 contract schema 0.4.0 is not yet sufficient authority for a smoke or
campaign run. The road-network topology and event-adapter contract can be
tested at software level, but the demand generator and B1/B2 route-choice
semantics remain underdetermined. All SUMO traffic simulations therefore stay
NOT_RUN until a versioned replacement freezes the missing choices.

This audit concerns an urban road transportation network only. It does not
concern computer networks or security testing.

## Evidence in schema 0.4.0

The current demand clause fixes two rates per external source, one passenger
vehicle class, deterministic generation conditional on profile and seed, and
zero invalid or rejected trips. It does not uniquely determine:

- the exact planned vehicle count at each source;
- the departure-time algorithm, half-second quantization, or tie handling;
- vehicle-ID construction and canonical ordering;
- origin-destination shares and route shares;
- the complete destination-preserving route universe;
- vehicle-type, depart-lane, and depart-speed records;
- the counter-based randomization or other cross-version deterministic rule;
- the complete per-vehicle pre-step demand artifact and its digest preimage.

The behaviour clause names B0, B1, and B2, but does not uniquely determine the
B1 OD-to-route decision table or the B2 graph weights, lagged observation
aggregation, update order, unavailable-edge rule, or deterministic tie-break.
A route-set hash alone is insufficient when the complete route and decision
records are not embedded in the preimage.

The current six development routes also do not by themselves establish a
destination-preserving detour for every affected origin-destination pair.
Changing a destination to avoid the event edge would violate the B2 fixed-OD
rule and would not be a valid incident response.

## Required replacement freeze

Before any smoke run, a versioned contract must add all of the following:

1. A canonical demand-generator schema, version, source bytes hash, and exact
   integer count equation for every profile and source.
2. An exact deterministic departure rule on the 0.5 s simulation grid over
   the left-closed, right-open release interval [300, 3300).
3. A canonical planned-vehicle table containing vehicle ID, source, fixed
   destination, type, depart time, depart lane/speed source, and initial route.
4. A complete loop-free route table with endpoints and declared movement
   resolution, including destination-preserving alternatives where required.
5. An exact B1 decision map, information clock, eligibility predicate,
   one-reroute limit, TraCI methods, call order, and deterministic tie-break.
6. An exact B2 update schedule, lagged observation window, edge-weight formula,
   unavailable-edge rule, Dijkstra tie-break, adaptation state, and call order.
7. A demand-and-route bundle SHA-256 whose retained preimage embeds the complete
   route, vehicle, and behaviour records rather than only subhashes.
8. A paired-arm identity gate proving byte-identical vehicle IDs, departures,
   OD, types, latent routes, seed, TLS plan, and initial state between EVENT and
   NO_EVENT; only the event adapter may differ.
9. Unit and metamorphic tests for counts, interval bounds, uniqueness,
   determinism, seed separation, OD preservation, route reachability, and
   event/no-event byte identity.

## Execution consequence

Local netconvert compatibility checks remain valid software observations.
They do not resolve this demand/behaviour ambiguity. SV01-SV13, remote smoke,
the 12 development pairs, and the 120 frozen pairs remain NOT_RUN until the
replacement contract and executable generator pass their pre-execution tests.

No empirical cascade, intervention, external-validity, Gate, or publication
claim follows from this audit.
