# T2 runtime local-schema diagnostic (2026-08-28)

## Scope

This non-submittable reproducibility record concerns only SUMO compilation of
a frozen two-node, one-edge toy road network. No SUMO traffic process was
started, TraCI was not imported by the diagnostic, no TraCI connection was
opened, and simulation time was not advanced.

The diagnostic used the three frozen runtime roles: the isolated SUMO 1.25
reference, the isolated SUMO 1.25 cross-host candidate, and the system SUMO
1.18 compatibility role. Connection endpoints, account names, home paths, and
credentials are intentionally excluded.

## Reproduced failure

The original probe passed `--xml-validation always --no-warnings true` to
`netconvert`. Each role returned code 1, produced empty stdout, emitted the
same substantive schema error (`no declaration found for element 'nodes'` and
`No nodes loaded`), and did not create a network file. Temporary path text made
the raw stderr hashes role/run specific. The failure was therefore a real
compiler failure, not a harmless warning.

SUMO 1.18 and 1.25 implement `always` with a cached grammar pool. That pool
preloads the additional, route, and network schemas, but not the plain node and
edge schemas used by this probe. The matching `local` mode dynamically resolves
the declared `/xsd/` locations through `SUMO_HOME/data/xsd` and does not use a
Web fallback. Relevant primary sources are the tagged SUMO
[`XMLSubSys.cpp`](https://github.com/eclipse-sumo/sumo/blob/v1_25_0/src/utils/xml/XMLSubSys.cpp)
and
[`SUMOSAXReader.cpp`](https://github.com/eclipse-sumo/sumo/blob/v1_25_0/src/utils/xml/SUMOSAXReader.cpp);
the 1.18 implementation has the same pertinent behavior.

## Corrected three-role matrix

The corrected diagnostic used `--xml-validation local` and did not pass a
warning-suppression option.

| Runtime role | Return code | stdout | stderr bytes | Network file | Network bytes |
| --- | ---: | --- | ---: | --- | ---: |
| isolated SUMO 1.25 reference | 0 | `Success.\n` | 0 | present, root `net` | 1,384 |
| isolated SUMO 1.25 cross-host candidate | 0 | `Success.\n` | 0 | present, root `net` | 1,384 |
| system SUMO 1.18 compatibility | 0 | `Success.\n` | 0 | present, root `net` | 1,359 |

The exact success stdout is nine bytes with SHA-256
`c5b6fd8211edd733614c0fcc956b64ff288d5876926ffe7291fcfa8bf3dbb887`.
The network output byte count and digest remain per-capture observations; they
are not asserted equal across SUMO versions because generated metadata differs.

## Identity-provenance boundary

This diagnostic changes only the schema-resolution interpretation and probe
command. It does not replace or newly claim the executable, Python-source,
schema-tree, typemap-tree, operating-system, architecture, or logical-path
observations frozen in the lock. Those observations remain sourced from
`docs/audits/t2_remote_environment_probe_2026-08-27.md`; formal attestations
must independently remeasure them before any runtime gate can pass.

## Decision

The runtime lock is revised to require `xml_validation_mode=local` and
`SUMO_HOME_DATA_XSD_LOCAL_ONLY_NO_NETWORK_FALLBACK`. The attestation collector
removes warning suppression and accepts a positive probe only when the return
code is zero, stdout is exactly `Success.\n`, stderr is empty, the inputs remain
byte-identical, and a nonempty well-formed `net` document is produced.

The failed capture attempt and its consumed sequence reservations remain failed
historical evidence. This diagnostic is not a runtime-gate PASS and does not
authorize a traffic launch. Formal evidence must be produced by a new frozen
commit, run identifier, and sequence set.
