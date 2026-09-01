# F-H1 transport/page-manifest structural pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `aff7500`.
> **Scientific authority:** none. This record does not establish source truth,
> complete traffic-event enumeration, a qualifying prospective cohort, endpoint
> truth, predictive skill, a causal effect, or a journal-level scientific result.

## Scope

The implementation adds a bounded, offline canonical structural manifest for one
future poll of a registered urban road-traffic data source. It separates physical
exchanges, logical pages, retry decisions, completed pages, and parser-accepted
pages. The separation prevents a terminal response from erasing earlier failed,
redirected, retried, partial, or successful exchanges.

The raw bundle is the direct concatenation, in exchange order, of every retained
transfer-decoded entity body before content decoding. Exchange offsets, lengths,
slice digests, total length, and total digest must agree exactly. A distinct
parser-input bundle contains content-decoded bytes for completed logical pages;
its completed-page offsets, lengths, slice digests, total length, and total digest
are checked independently. The generic validator deliberately does not infer or
prove the transformation between these two witnesses.

The canonical file has an internal body self-hash and a separately computed digest
of the complete canonical file. The frozen polling receipt binds the latter. The
receipt bridge replays both byte bundles and compares every shared source, city,
query, requested-window, timing, acquisition-status, page, row, schema, parser,
and raw-response field. Receipt `row_count` maps to declared schema-parsed rows,
not to the smaller diagnostic count of parser-accepted rows.

Request evidence uses an exact field schema without URLs, raw headers, cookies,
credentials, tokens, or secret-digest fields. Response-header evidence is limited
to allowlisted names, zero-based occurrence positions, and digests of separately
retained redacted artifacts. These structural restrictions do not prove that an
external artifact was correctly redacted. Sensitive opaque pagination locators
still require an externally managed keyed commitment rather than a bare digest.

## Status and page semantics

The manifest retains the same eight mutually exclusive acquisition outcomes as the
frozen receipt. Every non-success outcome has no scientific sample contribution.
`SUCCESS_ZERO` is only a declared conforming query with zero schema-parsed and
accepted rows; it does not establish that a city-time window contained no traffic
incident, congestion cascade, or road-supply loss.

Completed pages must form a prefix of logical pages, and accepted pages must form a
prefix of completed pages. Retry and redirect edges form one causal chain within
each page; page exchange partitions cannot interleave. A terminal HTTP 204 is
restricted across all compatible outcomes to one instantiated logical page, zero
raw and parser-input bytes, and no completed-page, accepted-page, or row artifacts.
Cross-page overlap remains structurally possible because some fixed-offset sources
permit parallel retrieval. A future source-specific rule must prohibit it for
cursor- or Link-dependent sources that require serial page discovery.

One real representational boundary remains explicit. Frozen receipt v0.1 cannot
honestly encode a poll with retained successful-response progress that terminates
in a non-success exchange before any complete page or schema-parsed row exists. The
detailed manifest may retain that history as `TRUNCATED`, but its receipt-v0.1
bridge fails with `UNREPRESENTABLE_BY_RECEIPT_V0.1`. The implementation does not
invent a completed page, parsed row, or zero-progress outage to force compatibility.
A future receipt v0.2 is required before this history can enter a valid ledger.

## Verification evidence

- Final root directed suite: 51/51 transport/page-manifest cases passed.
- Final root combined regression: 170/170 cases passed across the new manifest,
  frozen receipt ledger, cross-segment chain, and append command path in 8.06 s.
- Independent read-only review first reproduced two high-priority contradictions:
  a multi-page terminal-204 `PARSE_FAILURE` and retry numbering reversed relative
  to causal exchange order. Both were repaired and retained as regression tests.
- The independent review then reported no open P0/P1 finding in the declared
  bounded structural scope.
- Ruff and Python bytecode compilation passed after the repairs.
- The repository checksum manifest verified 505 tracked files against commit
  `aff7500`.

These are software-verification observations, not independent scientific
replicates. Their counts and timings do not measure urban traffic-system behaviour
and do not establish equivalence among local, CPU-server, GPU-server, or
supercomputer environments.

## Conditions still required before real prospective acquisition

1. Implement a source-specific validator that replays content decoding, parsing,
   schema checks, row identities, duplicate handling, page transitions, and
   pagination termination from retained artifacts.
2. Integrate canonical manifest loading, both bundle checks, and the receipt bridge
   into the collector's actual append path. The current append command only binds
   caller-supplied manifest bytes and metadata.
3. Resolve the receipt-v0.1 representational gap through an explicitly reviewed
   successor schema without reinterpreting or rewriting existing v0.1 receipts.
4. Freeze a cadence-slot plan and reconcile every due slot, missed attempt,
   retry, outage, requested window, latency, and source/city coverage. A chain of
   recorded attempts cannot reveal an attempt that was never started.
5. Add bounded publication, rotation, interrupted-write recovery, independent
   checkpoints, long-duration target-filesystem tests, lawful retention controls,
   and source-registration evidence before enabling production collection.

Until these conditions and the wider F-H1 source, event-definition, adjudication,
sampling-frame, modelling, and statistical requirements are met, this artifact is
non-authorizing reproducibility infrastructure. Manifest versions, hashes, internal
validation stages, regression records, and commit identifiers remain in the audit
archive. Any eventual manuscript and Supplementary Information must instead use
professional urban road-traffic network, traffic-signal-control resilience,
extreme-event simulation, PINN, prospective sampling, and statistical language.
