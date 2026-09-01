# F-H1 511NY Events source-adapter contract v0.1

> **Status:** prospective, non-authorizing draft; official documentation only.
> No developer credential has been requested, no endpoint response has been
> downloaded, no real event has been inspected, and no city role has been assigned.
> This internal reproducibility record is not submission material.

## 1. Intended scientific role

The 511NY Events interface is the current first-choice source-adapter target for
prospective enumeration of active road-event candidates. Its documented fields can
describe source identity, roadway and direction, report/update times, lane impact,
full closure, location, event type, and planned end time. Repeated snapshots could
preserve study-observed revisions from a declared future start date.

That role is deliberately narrow. A source record is not automatically an abrupt
road-supply loss, an eligible mother event, a congestion cascade, a physical clearance,
or an independent endpoint. `PlannedEndDate` is not observed reopening, and removal
from an active feed is not proof of traffic recovery. This source alone cannot provide
complete traffic state, SPaT/controller trajectories, physical capacity loss, or an
independent spillback endpoint.

## 2. Documentation observed on 2026-09-01

The official v2 Events page documents `https://511ny.org/api/v2/get/event`, a required
developer key, an optional `format` parameter, and JSON or XML output. The project
selects JSON only. The general developer page states a limit of ten calls per 60
seconds. The developer resources page describes a current-event feed whose entries are
updated while active and removed when they expire.

The public documentation is not a sufficient executable schema:

- no cursor, offset, page-number, `Link`, total-count, or other pagination parameter is
  documented, but absence from the page does not prove that one response is an
  exhaustive or stable snapshot;
- the v2 resource table describes `ID` as an integer while its JSON example uses a
  string-like identifier;
- the field table, JSON example, and legacy interface are not identical; and
- nullable fields, error envelopes, response character encoding, compression, maximum
  response size, consistency during an update, and feed-level update time are not
  frozen.

The adapter must therefore fail closed on type or envelope ambiguity. It may not be
made permissive after inspecting scientifically interesting events.

Official documentation retained by reference:

- <https://511ny.org/help/endpoint/event>
- <https://511ny.org/developers/doc>
- <https://511ny.org/developers/resources>
- <https://511ny.org/developers/daa>

## 3. Access and retention boundary

The interface requires an approved account and developer key. The Developer's Access
Agreement governs access and may change. Before any response capture, the project must
retain the exact agreement and request form applicable on that date and obtain a
written determination covering research use, raw-response retention, derived data,
redistribution, manuscript Source Data, independent audit, reviewer access, retention
period, and required attribution or disclaimers.

The API key is never written to a request artifact, manifest, log, exception, command
line, URL snapshot, or bare digest. The transport request witness records only
`authentication_class=API_KEY` and an opaque credential-epoch label. Access approval
does not establish source completeness, accuracy, uninterrupted availability, or
scientific eligibility.

## 4. Fixed request semantics

Before a zero-outcome schema probe, freeze one request specification with:

- source ID `511NY-EVENTS-API` and a stable endpoint ID that contains no credential;
- method `GET`, JSON content negotiation, timeout, retry policy, collector identity,
  header-redaction specification, and credential epoch;
- an exact public query artifact containing only documented non-secret semantics;
- the intended polling slot and locally declared observation interval as separate
  artifacts; and
- no claim that the active-event interface executed a historical time-window query.

If the documented endpoint returns a statewide active-event snapshot, the complete
lawfully retained response must precede any deterministic New York City spatial or
agency classification. A city-filtered subset cannot replace the source response.
Classification, event eligibility, geocoding, map matching, and free-text lane-impact
interpretation are downstream operations and do not belong in transport parsing.

The ten-calls-per-60-seconds limit is an upper access bound, not the study cadence.
The prospective cadence must be slower than the service limit after accounting for
retries and other endpoints, and its missed slots and delayed attempts must remain
visible.

## 5. Transport and pagination mapping

Every physical exchange, including 401/403, 429, 5xx, timeout, cancellation, partial
transfer, redirect, and retry, is retained through the canonical generic
transport/page manifest. The raw bundle contains transfer-decoded entity bytes before
content decoding. The parser-input bundle contains the complete content-decoded bytes
actually supplied to the JSON parser. Content type, content encoding, character
encoding, decompression limits, and raw-to-parser derivation require exact replay.

Until a lawful real probe resolves the interface, pagination mode remains
`SOURCE_SPECIFIC` and non-authorizing. A documented single response does not yet prove
complete enumeration. If the response or headers expose a cursor, `Link`, offset,
next-page token, truncation marker, or total-count discrepancy, the probe stops and the
contract is revised before another attempt. Any locator derived from a prior response
requires serial cross-page causality; dependent pages cannot be fetched in parallel.

No successful or zero-result receipt is valid unless source-specific replay proves the
declared closure for that exact retained response. A response too large for the
bounded collector is `TRUNCATED`, not a smaller complete census.

## 6. JSON and record-schema rules

The parser must consume exactly one UTF-8 JSON document after validated content
decoding. It rejects duplicate object keys, non-finite numbers, invalid Unicode,
unbounded depth or size, trailing documents, and an unexpected top-level envelope.
The currently documented top-level JSON form is an array, but it remains provisional
until a lawful response fixture confirms it.

A prespecified, content-blind fixture matrix freezes only the presence, nullability,
and exact JSON types that it actually establishes. Unobserved optional fields and
unresolved type or nullability domains remain `UNKNOWN` and block a successful adapter
status; absence from one response is not evidence that a field cannot occur. The
documented `ID` type contradiction is resolved by an official schema or a sufficiently
broad, outcome-independent pre-acquisition fixture batch. The versioned union must be
frozen before prospective collection and cannot later be relaxed because a
scientifically interesting event fails. Unknown, missing, or retyped fields then
produce an explicit schema-change record. Original record bytes or a canonical
lossless record artifact are retained so later parsers cannot rewrite history.

`row_count` is the number of source records parsed under the frozen source schema. It
is not the number of eligible incidents, supply losses, mother-event clusters, or
endpoints. Every row is preserved before eligibility review. Duplicate logical
identities, duplicate bytes, and repeated rows across polls are reported rather than
silently removed.

A provisional revision identity may combine the documented source identity and event
ID, with `LastUpdated`, exact record digest, and first local observation retained as
revision evidence. That identity is not frozen until real fixtures establish field
availability and uniqueness.

## 7. Time and zero-result semantics

`Reported`, `LastUpdated`, `StartDate`, and `PlannedEndDate` remain source fields with
their original representation and a separately versioned parse result. None is called
`available_at` until its time zone, update semantics, revision behaviour, and relation
to local retrieval have been validated. The maximum event-level `LastUpdated` must not
be substituted for an absent feed-level source update time.

An empty conforming array can support only the statement that the fixed active-feed
query returned zero source rows at the recorded retrieval. It cannot establish zero
incidents in the city, zero unreported events, zero road-supply losses, zero cascades,
or complete coverage. Outage, denial, rejection, schema drift, parse failure, and
truncation remain distinct non-sample outcomes.

## 8. Required zero-outcome fixture matrix

Before implementing or enabling the adapter, assemble under approved terms a content-
blind fixture set. Negative transport examples may come only from official or
provider-supplied fixtures, naturally occurring exchanges lawfully retained during an
approved probe, or a completely local synthetic transport harness. The project must
not deliberately cause access denial, exceed the documented request limit, induce
server errors, interrupt the service, or perturb a real endpoint merely to obtain a
fixture. The matrix includes:

1. a conforming non-empty JSON response selected without outcome review;
2. a conforming empty response, if the source can produce one without manipulating the
   scientific query;
3. response headers and bodies for 401/403, 429, 5xx, and any documented error envelope;
4. compressed and identity-encoded success responses when both are possible;
5. redirect and retry behaviour, including `Retry-After` evidence;
6. large-response and interrupted-transfer cases in a non-production test setting;
7. repeated polls spanning an ordinary source update, correction, and disappearance;
8. records covering every observed nullable/optional field and type; and
9. explicit evidence for pagination or the absence of any source-side pagination
   mechanism and truncation condition.

Fixtures are acquisition-engineering evidence only. They do not enter model training,
event selection, endpoint adjudication, power estimation, or city-role assignment.

## 9. Activation conditions

The adapter remains blocked until access and retention terms are approved, the request
and schema contracts are independently reviewed, the fixture matrix is retained, the
source-specific raw-to-parser and closure validator passes adversarial replay, receipt
v0.2 and its versioned segment boundary are implemented, cadence-slot reconciliation
is operational, and interrupted publication is tested on the intended storage system.

Even after activation, 511NY is only one component of the F-H1 evidence chain. A
Nature-level urban traffic-signal-control resilience claim still requires qualified
traffic-state data, signal/control state where scientifically necessary, independently
adjudicable cascade outcomes, multi-city sampling, prespecified inference, and external
replication.
