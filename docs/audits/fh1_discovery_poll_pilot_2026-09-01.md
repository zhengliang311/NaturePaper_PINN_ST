# F-H1 discovery-poll ledger pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `95529a5`.
> **Scientific authority:** none. This record does not establish a qualifying
> real-world incident cohort, first-availability provenance, complete source
> coverage, endpoint truth, predictive skill, causal effect, or a journal-level
> scientific result.

## Scope

This audit records a bounded, offline, single-segment evidence-ledger pilot for
future prospective polling of registered urban road-traffic incident sources. It
does not connect to a source, collect a real incident, create a discovery cohort,
or authorize production acquisition.

Each canonical polling receipt binds the registered source, city, fixed-query
digest, fixed-cadence-specification digest, requested-window digest, acquisition
clocks, source-clock relation, HTTP and pagination observations, row count, parser
and schema identities, exact raw-response-byte digest and length, exact local
transport/page-manifest digest, previous-receipt digest, poll sequence within the
pilot segment, and its own digest. An external canonical manifest binds the exact
JSONL bytes, count, tail, sequence extent, fixed identity, and status counts.

The eight mutually exclusive receipt states are `SUCCESS_ROWS`, `SUCCESS_ZERO`,
`OUTAGE`, `TRUNCATED`, `SCHEMA_CHANGE`, `PARSE_FAILURE`, `ACCESS_DENIED`, and
`REQUEST_REJECTED`. Every non-success state is non-sample evidence: it cannot
contribute an incident or a zero-incident interval. Empty or otherwise
uninterpretable successful HTTP responses cannot be silently relabelled as a valid
zero-result poll.

## Verification evidence

- Root verification: 86/86 focused tests passed in 8.88 s.
- Independent implementation verification: 86/86 passed in 8.00 s.
- Independent scientific-semantics review: 86/86 passed in 8.02 s, with no open
  P0/P1 finding in the declared pilot scope.
- Independent ledger red-team review: 86/86 passed in 8.84 s, with no open P0/P1
  finding in the declared pilot scope.
- Ruff, Python bytecode compilation, staged diff-format checks, and the targeted
  sensitive-string scan passed.
- The repository checksum manifest verified 499 tracked files against commit
  `95529a5`.

These are software-verification observations, not independent scientific
replicates. Timing from one machine cannot establish cross-machine equivalence or
traffic-system performance.

## Publication and recovery boundaries

The append utility creates the next manifest exclusively and synchronizes that
file, then replaces the JSONL through a same-directory temporary file. This order
supports recovery of the previously anchored generation and leaves a verifiable
orphan manifest if JSONL replacement fails. It is not a two-file atomic
transaction, a power-loss durability guarantee, or a substitute for an independent
off-host anchor. If an attacker or operator rolls back both the ledger and its only
external manifest coherently, the pair cannot prove that a newer generation once
existed.

The transport/page manifest is presently retained only as exact bytes whose digest
is bound into the receipt. Its internal schema and pagination claims are not yet
parsed by a canonical validator. The ledger therefore preserves a claim artifact
but does not independently prove that all requested pages were fetched, that the
requested windows are gap-free, that polling followed its declared cadence, or that
the source exposed every eligible traffic event.

Every append replays, copies, and replaces the full single-segment JSONL. A
development benchmark of 5,000 receipts (about 7.21 MB) took 4.399 s to build a
manifest and 8.993 s to validate on the reviewing host. These values characterize
only that software run. Cumulative repeated append work is quadratic in segment
length, and the 100,000-receipt bound is a safety ceiling rather than a recommended
production segment size or scientific sample size.

## Conditions still required before real prospective acquisition

1. Define and validate a canonical, source-aware transport/page manifest, including
   request/response ordering, pagination termination, retries, and exact raw-byte
   membership.
2. Retain the raw responses, transport manifests, requested-window artifacts,
   source registration, parser/schema specifications, and licence evidence in a
   content-addressed archive, with source-specific replay validation.
3. Produce auditable requested-window continuity, realized-cadence, missed-poll,
   outage, latency, and city/source coverage reports. Digest binding alone cannot
   demonstrate completeness.
4. Implement bounded segment rotation, immutable cross-segment predecessor
   anchors, global sequence and clock continuity, incremental validation, and
   recovery from every interrupted publication state.
5. Complete long-duration testing at the intended polling cadence on the target
   operating system and storage configuration. Hardware differences and filesystem
   semantics must be reported rather than pooled or assumed equivalent.

Until all conditions are met and a lawful source-specific acquisition protocol is
frozen, this pilot remains reproducibility infrastructure only. Its internal
manifests, hashes, publication sequence, and verification records must remain in
the non-submission archive. Any eventual manuscript or supplementary information
must instead describe the scientifically relevant urban traffic-network data,
sampling frame, timing, coverage, missingness, endpoint adjudication, models, and
statistical analysis in domain language.
