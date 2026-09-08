# F-H1 RFC 3161 dedicated-R45 configured provider profile v0.4 structural pilot — 2026-09-08

## Decision

The v0.4 configured-provider profile is structurally admissible as a static,
non-authorizing successor to the exact v0.3 profile. It resolves the outstanding
policy ambiguities for the initial validation instant, future generation time,
authenticated revocation facts, non-project evidence, and inherited opaque
source/runtime labels. It performs no validation and creates no project anchor.

## Exact successor boundary

The factory accepts only an exact factory-issued v0.3 object plus its complete
canonical bytes. It snapshots and seals the predecessor bytes, provider-material
observation, and every retained provider artifact. Derivation captures the
predecessor before and after construction; every later accessor replays the live
predecessor, compares it with the snapshot, reconstructs the expected v0.4
bytes, verifies the artifact seal, and validates the exact top-level key and
authority-state set.

For the fixed ordinary-test source/runtime labels, the predecessor profile has
SHA-256
`9df4359ca560f6ad8b9d4e1cfad64e3229eeddbb95fb88d368898713b8fc29ad`.
Its 19,647-byte v0.4 successor has SHA-256
`af416024e327f2928b7b929325a07951c1c83240e4e3b2ef2a14cbdbd1a471c4`.
These values identify that test construction only; the opaque labels do not
identify the executing code or runtime.

## Closed policy ambiguities

The prospective validator must obtain `initial_validation_at` internally from
the PRE side of a runtime-identity bracket, after all required evidence is
sealed and before the first validity predicate. Callers cannot supply or
override it. The closed token-time interval must satisfy
`G.upper <= initial_validation_at` at integer-microsecond resolution with zero
additional future skew. Historical replay cannot claim present CRL freshness.

An authenticated applicable revocation fact requires the conjunction of every
registered condition. Stale or below-floor CRL status does not erase a target
serial proven by a strict, authenticated, complete-scope direct base CRL. Such
an adverse fact takes precedence over a missing or stale second CRL role, while
all unresolved evidence remains diagnostic.

The outcome scope is explicitly the configured project artifact. The configured
project request preimage must be bound before project target identity can be
authenticated and before either project `VALID` or project `REJECTED` is
admissible. A non-project response can therefore produce technical PKI
diagnostics only; its project outcome remains `INDETERMINATE`. This explicit
scope closes the review ambiguity between adverse-fact precedence and the
permanent non-project boundary.

## Opaque closure correction

The initial implementation inherited v0.3's
`base_validator_source_and_runtime_complete_files_bound=true`. Independent
review showed that the v0.2 base factories actually bind caller-designated
opaque byte strings, not a module-owned complete file set or the executing
runtime. Before acceptance, v0.4 was corrected to override that inherited value
to false and to keep source completeness, runtime completeness, correspondence
to the executing source, correspondence to the executing runtime, and combined
execution identity false.

The profile further states that opaque closure labels confer no execution
identity and cannot support validation. A separately implemented runtime
bracket must measure a module-owned source/runtime closure and establish PRE/POST
equality before any later validator can consume the profile.

## Independent adversarial review

The review exercised exact predecessor binding, pre/post predecessor snapshots,
live-access replay, complete provider-material sealing, canonical JSON, duplicate
keys, factory-only construction, subclass rejection, immutable views, exact key
and boolean types, self-hash forgery, internal raw/snapshot/seal tampering, and
predecessor material drift. It found no P0 or P1 defect.

One P2 semantic ambiguity was closed before this record was frozen. The list of
negative-fact prerequisites now declares an exact `ALL` combiner, and the
project-level outcome profile explicitly places request-preimage binding before
rejection precedence. Re-self-hashed mutations of those new fields are covered
by the adversarial suite.

The final v0.3 plus v0.4 regression comprised:

```text
78 passed
```

The v0.4 implementation and both v0.4 test modules pass Ruff. A separate focused
review observed deterministic rejection when the predecessor raw bytes or
retained material parts were altered after derivation. No cross-machine pooling
or dependency equivalence follows from these structural results.

The same-repository evaluation regression selected by `rfc3161 or r45` then
completed with 756 passed, 12 intentionally skipped, and 1,473 deselected tests.
The two non-project probe-script modules added 69 passed and 21 intentionally
skipped tests. The combined recorded regression is therefore 825 passed and 33
skipped, with no failure. A first sandboxed evaluation run was discarded because
pytest could not access its temporary directory; the exact unrestricted rerun
produced the counts above.

## Exact cross-machine compatibility replay

Commit `279acefea041e28fec0af2d63488653e938d3c1b` was exported as a
5,651,228-byte Git archive with SHA-256
`70242fcb848239069eecfa61dab996fb34799160423d34dd447cb3828e66cf69`.
Each remote host independently reproduced that archive hash and verified all 640
tracked manifest entries before collecting tests. The identical four-file
v0.3/v0.4 selection then produced:

| Host | Software environment | Processor identity | Result |
| --- | --- | --- | --- |
| local `TrafficS` | Windows 11; Python 3.13.12; `cryptography` 46.0.7; pytest 9.1.1 | Intel64 Family 6 Model 189 Stepping 1 | 78 passed |
| CPU1 `DESKTOP-Q963DSF` | Windows 10; Python 3.13.13; `cryptography` 45.0.7; pytest 9.1.1 | AMD64 Family 25 Model 1 Stepping 1 | 78 passed |
| CPU2 `DESKTOP-HVSQKOI` | Windows 10; Python 3.12.7; `cryptography` 43.0.0; pytest 7.4.4 | AMD64 Family 25 Model 1 Stepping 1 | 78 passed |

CPU1's first harness invocation used an incorrect existing virtual-environment
directory name and stopped before checksum verification or test collection. The
corrected invocation used the previously isolated environment and completed the
full sequence above. This was a harness-path diagnostic, not a test failure.

The two remote `cryptography` releases are below the declared project range
`>=46.0,<47`. Their results are adverse compatibility observations only. Exact
agreement on this bounded static-profile suite neither proves dependency or
machine equivalence nor authorizes pooling of road-traffic simulation or
scientific results.

## Residual blockers

This profile is policy, not an evaluator. Its clock source, source/runtime
identity claims, CMS verification, certificate signatures, path construction,
CRL signatures, temporal predicates, project request/response binding, and
outcome logic still require separately sealed implementations and adversarial
tests. The current non-project response remains a capability fixture only.

Every acquisition, validation, report, authorization, research-execution,
scientific-claim, production-qualification, and cross-machine-pooling state
remains false. Nothing in this structural pilot belongs in the scientific
manuscript or Supplementary Information.
