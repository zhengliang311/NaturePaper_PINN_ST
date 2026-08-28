# T2 DB-SV01 isolated-authority startup correction audit

Status: local correction verified; formal server DB-SV01 replay pending on the
new source commit.

This document is a non-submission reproducibility record. Internal execution
stage names and evidence-control terminology in this file are not scientific
manuscript language.

## Observed startup failure

The first formal DB-SV01 attempt on source commit
`eb5bf0a576663d798c751643f783126b1c4e3db5` stopped while building the first
local fixture. The formal operator deliberately launches Python with isolated
site-package loading, while the frozen demand authority was still parsed from
YAML at run time. No YAML implementation was consequently importable.

Forensic inspection established all of the following before any correction:

- no SSH session was initiated;
- no remote collector was launched;
- no SUMO or TraCI process was launched;
- no simulation step was called;
- no runtime-attestation sequence was allocated; and
- no PASS or research-authority artifact was created.

The attempt therefore provides infrastructure-failure evidence only and does
not constitute traffic-simulation evidence.

## Correction

The two frozen YAML authority artifacts remain the human-auditable sources.
Their exact bytes and SHA-256 identities are unchanged. A commit-tracked,
canonical JSON semantic projection is now generated only when PyYAML and
ruamel.yaml independently produce identical ordered semantics for both YAML
files. The generator rejects duplicate mapping keys and noncanonical source
bytes.

Formal production code uses only the Python standard library to read the
projection. It verifies, fail closed:

- the exact SHA-256 of both original YAML artifacts;
- the exact SHA-256 and canonical bytes of the projection artifact;
- the projection payload self-hash;
- the byte count and SHA-256 binding back to each YAML source;
- exact mapping order, duplicate-key absence, type and resource bounds; and
- the complete pre-existing demand and structural domain contracts.

The projection is part of the DB operator's controlled source closure. The
development-only builder depends on two YAML implementations; neither parser
is imported by the isolated production execution path.

The DB operator was also changed to complete prevalidation, construction,
deterministic archive creation and postvalidation for both runtime roles before
starting either remote role. A failure in any startup stage now writes the
canonical campaign-failure artifact and leaves the remote-session map empty.

## Local verification

The following checks passed before the formal replay:

- dual-parser projection regeneration check: PASS;
- isolated `python -I -S -B` generation of all 12 frozen demand bundles: all
  bundle digests equal their pre-existing golden values and no YAML module is
  imported;
- projection tamper, rehashed source-forgery and duplicate ordered-key tests:
  fail closed;
- startup failure injection for all four fixture stages in both runtime roles:
  canonical failure persisted with zero remote calls;
- focused demand, DB and startup-failure tests: 113 passed after the final
  symmetric cases were added;
- complete traffic-simulation verification directory before the last three
  symmetric test parameters were added: 1,567 passed; and
- the final expanded startup-failure test file: 23 passed.

An independent code review reported zero remaining P0 or P1 findings. The
formal runtime attestation, TLS-SV01 and DB-SV01 sequence must nevertheless be
repeated on the new commit; results from the earlier commit cannot authorize
the changed source tree.
