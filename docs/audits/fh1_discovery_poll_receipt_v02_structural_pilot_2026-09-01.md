# F-H1 discovery-poll receipt v0.2 structural pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `7f976ef`.
> **Scientific authority:** none. This record does not establish source truth,
> complete event enumeration, a prospective cohort, endpoint truth, predictive
> skill, a causal effect, or a journal-level scientific result.

## Scope

The implementation adds one standalone canonical receipt for a retained urban
road-traffic source polling attempt. It closes a representational gap in frozen
receipt v0.1 without changing any v0.1 bytes, validators, status names, append
behaviour, ledger manifests, or segment manifests.

Frozen v0.1 records one terminal HTTP status and infers earlier progress from complete
pages or schema-parsed rows. It cannot honestly represent a history in which an
earlier HTTP 2xx response is retained, no complete page or parsed row yet exists, and
a retry terminates with an HTTP error, timeout, cancellation, or transport failure.
Such a history must be `TRUNCATED`; relabelling it as outage, access denial, or request
rejection would erase observed progress, while inventing a page or row would fabricate
evidence.

Receipt v0.2 replaces the ambiguous terminal `http_status_code` field with:

- `terminal_exchange_outcome`;
- `terminal_http_status_code`; and
- `prior_http_2xx_exchange_observed`.

The prior-2xx flag excludes the terminal exchange itself. The eight acquisition
states remain unchanged. The special zero-page, zero-row history is represented as
`TRUNCATED` with explicit prior 2xx evidence and its actual terminal outcome.

## Mechanical derivation boundary

The only builder accepts a factory-issued canonical transport/page manifest, its exact
raw bundle, its exact parser-input bundle, and only three chain-local caller values:
poll sequence, previous-receipt digest, and ledger-observation time. It derives source,
city, query, requested window, attempt clocks, acquisition status, terminal outcome,
terminal HTTP status, prior 2xx history, complete-page count, schema-parsed row count,
pagination state, schema/parser identity, raw-response digest and length, and complete
transport-manifest-file digest from the validated transport evidence.

The builder then replays the receipt against the same manifest and byte bundles. A
caller cannot use this API to supply a contradictory terminal status, prior-history
flag, page count, row count, or acquisition state. Loading an independently supplied
receipt proves only canonical structure and self-consistency; transport-derived truth
requires the explicit bridge.

`page_count` continues to count completed logical pages, and `row_count` continues to
count declared schema-parsed source rows. Neither is an eligible traffic-event count,
mother-event-cluster count, cascade endpoint, or scientific sample size. Every
non-success receipt remains non-sample evidence.

## Version separation

The v0.1 and v0.2 loaders reject each other's schema. The serialized v0.2 field set is
exactly the v0.1 set with `http_status_code` removed and the three separated terminal-
history fields added. Existing v0.1 receipts are not re-signed, reinterpreted, or
backfilled.

The present implementation deliberately does not define a v0.2 JSONL ledger, ledger
manifest, append command, publication transaction, mixed-version reader, segment
rotation, or cross-segment migration. A future versioned segment boundary must prohibit
mixed receipt schemas within one segment and must not permit a later downgrade from
v0.2 to v0.1.

## Verification evidence

- Implementer directed suite: 50/50 v0.2 receipt cases passed.
- Implementer combined regression: 164/164 cases passed across v0.2, the canonical
  transport/page manifest, and frozen v0.1 receipt behaviour.
- Root review added five missing status-priority cases for prior 2xx followed by
  terminal 403, 400, 404, 422, or 429; the final directed suite passed 55/55.
- Final root combined regression: 254/254 cases passed across v0.2, transport,
  frozen v0.1, the cross-segment chain, the existing append command, and governance
  readiness in 11.36 s.
- Independent read-only red-team review reported no open P0/P1 finding in the
  declared standalone receipt scope.
- Ruff and Python bytecode compilation passed.
- The repository checksum manifest verified 509 tracked files against commit
  `7f976ef`.

Tests include all eight statuses; prior partial 200 followed by terminal 500, 401,
403, 400, 404, 422, 429, timeout, cancellation, or transport failure; a lone partial
500 error response remaining an outage; terminal 2xx excluded from prior history;
incomplete schema drift with prior 2xx requiring truncation; exact booleans; canonical
JSON and self-hash checks; cross-version rejection; byte-bundle replay; full transport-file
digest binding; shared-field drift; and a minimal builder signature.

These are software-verification observations, not traffic-system experiments or
independent scientific replicates. Counts, repetitions, timings, and machines cannot
be pooled as urban traffic-network evidence.

## Remaining blockers

1. Define and validate a homogeneous v0.2 JSONL ledger and ledger manifest without
   changing the v0.1 formats.
2. Define a successor cross-segment manifest that binds receipt schema, anchors the
   first v0.2 segment to the existing stream, and rejects mixed versions, downgrade,
   deletion, branching, and rollback relative to an independently retained tail.
3. Implement an append path that loads the canonical transport manifest, verifies both
   bundles, derives the v0.2 receipt, and publishes no new generation after any failed
   read, validation, synchronization, or replacement step.
4. Implement and validate source-specific decoding, schema, record identity, duplicate,
   pagination, and closure rules before any successful source receipt is authoritative.
5. Freeze and reconcile every planned polling slot; a chain of recorded attempts cannot
   reveal an attempt that was never started.
6. Complete access, retention, reviewer-access, safe-publication, independent-checkpoint,
   and target-filesystem durability requirements before real acquisition.

Until these conditions are met, receipt v0.2 remains non-authorizing reproducibility
infrastructure. Its versions, hashes, chain fields, implementation stages, and test
records remain in the internal archive and do not enter manuscript or Supplementary
Information prose.
