# T2 v0.5 route XML red-team decision (2026-08-27)

## Decision

The deterministic route XML candidate closes the bounded software P0 only
when both paired arms share the same raw XML bytes and raw demand bytes, and
every consumer invokes the complete parser/reverification path. Artifact or
receipt objects are never evidence capabilities. `DB-SV01` remains `NOT_RUN`,
so execution status remains `HOLD`.

This review concerns road-traffic route input only. No SUMO, TraCI,
netconvert, or traffic step was run.

## Evidence

The targeted suite and independent repetition each produced `30 passed`. The
renderer consumes exact demand artifact bytes and regenerates them from the
fixed v0.5/v0.4 authorities. Every output contains one explicit vehicle type
with 13 ordered attributes, eight ordered routes, and either 1,500 or 2,000
vehicles with ten ordered explicit attributes. Twelve full-file SHA-256 values
and six vehicle-line known answers are frozen.

The Expat path does not call the renderer. It independently checks ordered
elements/attributes and reconstructs canonical bytes before comparing every
field against the regenerated demand bundle. Ordinary invalid cases covering
duplicate/extra/missing elements or attributes, route and departure changes,
order changes, noncanonical whitespace or escaping, DTD/entity/XInclude,
processing instructions, comments, BOM/CRLF, and size/depth/cardinality limits
were rejected.

Frozen files are:

- renderer/parser SHA-256:
  `d159bf2d3b077fca20248fb7b9e30e370c584864b054a67e5498ce86bf413c84`;
- test SHA-256:
  `8314e87f78d892d3eaac6997608a763a7c6064ed54b299102f8d5db9d28fbd74`;
- protocol SHA-256:
  `f395410aed6ec557420784d47006aab2ac19daae900e7c62c5363bd5c5e3d5b2`.

## Residual boundaries

The ordinary artifact/receipt dataclasses can be constructed or copied, so no
downstream component may trust their type or self-hash. It must reparse raw
XML alongside raw demand bytes and record the same XML SHA for both arms. The
Expat verifier is a separate parsing path, but it shares the frozen demand
preimage and is not a second independent demand implementation.

`DB-SV01` must still show that both frozen SUMO versions parse and read back
all explicit type and vehicle attributes exactly. No insertion, completion,
or traffic-dynamics claim is supported before that server-only gate passes.
