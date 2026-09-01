# F-H1 artifact-mapping prerequisite bridges structural pilot audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit:** `530b581`.
> **Final structural red-team review:** P0 = 0; P1 = 0 within the declared
> requested-window loader and metadata-only receipt/transport bridge scope.
> **Scientific authority:** none. This record does not establish that a road-
> traffic request was transmitted, that a retained response originated from the
> declared source, that the source honoured a requested interval, or that any
> urban traffic-system hypothesis was tested.

## Scope and implementation boundary

The bound change adds two public, bounded prerequisites for the future
`FH1-CADENCE-ARTIFACT-INDEX-v0.1` implementation:

1. `load_fh1_requested_window_v01` loads one exact canonical
   `FH1-REQUESTED-WINDOW-v0.1` complete file into a factory-issued immutable view;
   and
2. `validate_discovery_poll_receipt_v02_metadata_against_transport_manifest`
   compares one factory-issued v0.2 receipt with one factory-issued transport
   manifest using their canonical metadata only.

This commit does not implement the cadence artifact index, a streaming index writer,
complete plan/slot/receipt mapping, an external-anchor validator, a slot outcome, a
reconciliation manifest, or collection from an urban road-traffic source. The
existing full receipt/transport bridge remains available and continues to require
the exact raw-response and parser-input bundles.

## Requested-window complete-file loader

The loader accepts exact `bytes`, rejects independently constructed or mutated
instances, and replays the complete required key set, strict types, identifiers,
timestamps, half-open boundary semantics, interval ordering, canonical UTF-8
JSON-plus-LF encoding, and the 16 KiB file cap. The immutable view retains the exact
canonical file bytes and derives its public digest as SHA-256 of those complete
bytes. It exposes the plan, slot, index, source, city, query, interval, and boundary
fields without treating them as proof of membership in any separately supplied plan.

This API closes only the standalone decoding and integrity prerequisite needed to
map actual requested-window files later. Plan identity, slot identity, expected-
window equality, actual-window deviation, and one-to-one receipt assignment remain
the future artifact-index validator's responsibility.

## Metadata-only receipt/transport bridge

The metadata bridge replays factory provenance and canonical bytes for both
artifacts. It computes the SHA-256 of the complete transport-manifest file and
requires the receipt's `transport_manifest_sha256` to equal that digest. It then
checks every shared field individually, including traffic-source and city identity,
source registration, query and requested window, polling interval, ledger and
attempt clocks, retrieved and source-update clocks, source-clock relation, raw-
response digest and byte count, parser and schema declarations, pagination and page/
row counts, completion and failure metadata, terminal exchange outcome and status,
prior HTTP 2xx history, and the mechanically derived receipt acquisition status.

The metadata-only call deliberately accepts neither raw-response bytes nor parser-
input bytes. Equality of the receipt and transport declarations for the raw-response
digest and byte count does not supply that preimage. The canonical parser-input
digest and byte-count declarations inside the transport manifest likewise do not
supply their preimage. Consequently, this bridge does not prove raw-response or
parser-input preimages, source authenticity, source-specific decoding or
transformation correctness, schema truth, traffic-event truth, or complete event
ascertainment. The full bridge adds exact bundle replay but still does not
authenticate the source or validate source-specific semantics.

## Digest domains and coherent replacement boundary

The bridge keeps the two digest domains distinct. A frozen receipt's
`receipt_sha256` is its body self-hash, including the body-domain trailing LF. Its
`transport_manifest_sha256` and `requested_window_sha256` bind complete canonical
files, including the file-domain trailing LF and, for a self-hashing transport
manifest, the verified internal body-hash field. A transport-manifest body self-hash
cannot substitute for its complete-file digest.

Replaying canonical bytes, internal self-hashes, complete-file hashes, and all shared
fields detects partial drift relative to the supplied pair. It does not authenticate
an independently observed origin. An adversary able to replace the receipt,
transport manifest, and all locally retained companions and coherently recompute
every self-hash and cross-reference (an overall local re-signing) can produce a new
internally consistent local corpus. Independent retention, external anchoring,
authenticated source exchange, and source-specific replay remain separate
requirements.

## Verification evidence

- The requested-window/cadence-plan directed suite passed 115/115 cases.
- The receipt v0.2 directed suite passed 59/59 cases.
- The combined cross-layer F-H1 regression passed 369/369 cases.
- Independent structural red-team review reported P0 = 0 and P1 = 0 within the two
  public API boundaries declared above.
- The repository checksum verifier reproduced all 524 tracked-file digests against
  the `530b581` HEAD snapshot.

Directed checks include exact round-trip bytes, complete-file digest derivation,
closed constructors, immutable sealed storage, provenance mutation, missing LF, CRLF,
BOM, insignificant whitespace, duplicate keys, and the distinction between complete-
file, body-hash, and query-digest domains. Receipt/transport checks include every
independently mutable shared field, terminal history and status derivation,
source-clock relation, full-file-versus-body-hash substitution, sealed-byte and
factory-provenance attacks, and the separation between metadata-only and full byte-
bundle replay.

These are software-verification observations. They are not independent traffic
experiments, road-event observations, scientific samples, or evidence that results
from different computing machines are scientifically interchangeable.

## Obligations retained for the artifact index

The future artifact-index implementation must replay the complete plan, planned-slot
corpus, complete supplied receipt corpus and its segment cut, every expected and
actual requested-window file, every transport manifest, and each receipt-to-slot
association. It must bind every shared plan field individually rather than assuming
that one matching digest makes the remaining fields equivalent. In particular,
each receipt must reproduce the plan's ledger, source, city, source-registration,
query, and polling-interval identities; each requested-window file must reproduce
the plan, slot, index, source, city, and query identities; and each transport must
reproduce the plan's ledger, source, city, source-registration, query, polling-
interval, and schema identities while binding the same actual requested-window
complete-file digest as its receipt. Every transport manifest's
`retry_policy_sha256` must additionally equal the plan's `retry_policy_sha256`; one
matching transport cannot stand in for the others.

That local replay does not itself establish independent anchoring. Anchor validation
and suffix-exclusion evidence remain separate requirements of the later complete
reconciliation.

The index must preserve actual requested-window endpoint regression as observed
evidence rather than reject or normalize it. The frozen downstream outcome vocabulary
cannot yet classify that deviation honestly, so the outcome and reconciliation layer
remains blocked on a versioned temporal-regression refinement. Large structurally
admissible corpora also require the planned bounded-memory external-sort and atomic
publication path; that production writer is not implemented by `530b581`.

Version identifiers, hashes, validation stages, resource transitions, publication
mechanics, and review records in this audit remain confined to the internal
reproducibility archive and do not enter the manuscript or Supplementary Information.
