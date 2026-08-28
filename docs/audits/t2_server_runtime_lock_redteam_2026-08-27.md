# T2 server runtime lock red-team decision (2026-08-27)

## Decision

The first runtime-lock candidate is conditionally consumable only as raw bytes
that are reverified at each initial-state or paired-authority boundary. It is
not an execution capability. The decision remains `DRAFT_NOT_RUN / HOLD` and
`T2-RUNTIME-SV01` through `T2-RUNTIME-SV05` remain `NOT_RUN`.

This review concerns reproducible road-traffic simulation environments only.
No SUMO traffic process, `simulationStep`, or netconvert compile was run.

## Confirmed properties

The candidate pins its artifact and self-excluding payload SHA-256 internally,
has no caller-selected path or digest, and passed 37 strict parser tests. The
three logical roles bind the observed Linux/x86_64, SUMO, Python, selected
executable, TraCI, sumolib, XSD, typemap, and logical-path records. The two
isolated SUMO 1.25 roles share the selected executable/tree identities; the
SUMO 1.18 compatibility role has separate identities.

The frozen bytes contain no account, domain, IP address, remote endpoint, home
user path, or credential. GPU1 and GPU2 are logical research-compute labels.

## Findings

1. `VerifiedServerRuntimeLock` could be copied and have an internal field
   replaced, or be directly constructed with the module token. Therefore the
   object label cannot be trusted. Consumers must take raw bytes, call the
   complete verifier locally, and bind those exact bytes and both digests.
2. The current contract proves identity only for selected files and source
   trees. It does not yet prove ELF magic/realpath, symlink resolution, dynamic
   loader closure, the complete SUMO_HOME, locale, environment variables, or
   all runtime dependencies. Cross-host wording must be limited to selected
   artifact/tree identity until the server gates collect that evidence.
3. The tree-record helper accepted control-character or backslash path forms
   that make its delimiter preimage ambiguous. Path grammar and input sizes
   need strict bounds.
4. Generic de-identification and parser guards need broader ordinary-input
   coverage, including bare domains, IPv6/host-port forms, credential-like
   keys, maximum artifact size/depth/cardinality, and normalized exceptions.
5. Exact artifact/tree/path target mappings should have a second semantic
   validator in addition to whole-file SHA pinning.

None of these findings changes the observed candidate file digests. They block
only stronger claims and any type-only consumption. Even after software
correction, all five server gates must still execute and pass before this lock
can support a first traffic step.
## Corrected candidate closure

The corrected candidate closed the software P0 under one explicit boundary:
downstream components consume the fixed raw bytes and invoke the complete
verifier at their own boundary; no returned object or receipt is an execution
capability. Ordinary construction, mutation, copying, deep copying, and
serialization of the verifier result are rejected.

The corrected suite produced `62 passed`, and independent reproduction found
no remaining software P0 in the bounded checklist. Tree path grammar, parser
budgets, de-identification, exception normalization, and exact
artifact/tree/path/role mappings are now secondarily enforced. Cross-host
wording is restricted to `SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY`.

Corrected frozen bytes are:

- contract artifact SHA-256:
  `e24ffa133bb27a1e1f7a92fcf1d692a218fd231165c20c249a1bee239060189f`;
- self-excluding payload SHA-256:
  `bc92929cca089f58e025f805c0e8a4895c8e3e50d44c58fb59bd78089a1a355f`;
- verifier source SHA-256:
  `129bfa031aa7c19c9e7644bb8597f0096d1fd20ff9cbcd3579b5f8441f2d4407`;
- test source SHA-256:
  `0da1f8e1870fd5439b4a62e2d833514cfdc4f1f41f66d867836fcbfda4905878`;
- protocol SHA-256:
  `d59ea5fd14c13cb15d3a4fc9f40fb171334e70549648994fbad2125381ed6d20`.

The remaining P1 is empirical environment closure: realpath/native-file,
dynamic-loader, complete SUMO_HOME, locale/environment, and the five server
receipts have not been executed. Therefore status remains `HOLD_NOT_RUN` and
this software closure cannot authorize SUMO or a first traffic step.
