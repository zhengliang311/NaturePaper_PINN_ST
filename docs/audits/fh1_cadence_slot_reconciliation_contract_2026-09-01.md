# F-H1 cadence-slot reconciliation contract red-team audit — 2026-09-01

> **Document class:** internal reproducibility audit; not submission material.
> **Bound contract commit:** `79f8ac0`.
> **Bound contract:**
> `docs/reproducibility/fh1_cadence_slot_reconciliation_v0.1.md`.
> **Bound contract SHA-256:**
> `EA9AA52982A61369C277640D60FB22EB50E44CE502831BC3045F264C82A27905`.
> **Final red-team result:** P0 = 0; P1 = 0.
> **Scientific authority:** none. This audit concerns a prospective internal
> implementation contract. It is not evidence of real traffic-event capture,
> continuous source coverage, a prospective cohort, endpoint truth, predictive skill,
> a causal effect, or a journal-level scientific result.

## Scope

The independent review was read-only with respect to the bound contract. It tested
whether the text gives one mechanically reproducible interpretation for:

- every canonical schema, digest domain, count, identifier, timestamp, null, and
  ordering rule;
- plan, slot, receipt, transport, retry, artifact-index, and reconciliation levels;
- zero-, one-, and multiple-attempt slot mapping;
- homogeneous receipt, segment, transport, corpus-cut, and segment-index version
  compatibility;
- missing attempts, source outage, successful zero-row responses, and predeclared
  suspensions without relabelling one as another;
- exhaustive requested-window equality, adjacency, and assessment states;
- structural rejection, `INCOMPLETE_EVIDENCE`, and `NONCONFORMING` precedence; and
- the boundary between byte-level replay claims and scientific claims about urban
  road-traffic events.

The review compared the contract with the frozen receipt v0.1 and segment-manifest
v0.2 interfaces, the standalone receipt and ledger v0.2 status, the canonical
transport/page-manifest interface, and the 511NY adapter activation boundary. It did
not treat an intended future interface as implemented software.

## P1 convergence

No P0 defect arose. Successive prospective draft revisions closed the following P1
classes before the bound contract was committed:

1. **Canonical-byte and schema determinism.** Early text did not fully freeze all
   downstream schema values, JSON encoding, byte caps, self-hash preimages, aggregate
   key sets, null rules, or the reconciliation identifier. The bound contract now
   fixes exact schema markers, UTF-8 JSON-plus-LF encoding, integer and timestamp
   domains, record and file caps, complete count objects, an exact domain-separated
   reconciliation-ID preimage, and replay-time-independent `evidence_ready_at`.

2. **Body hashes, full-file hashes, and frozen compatibility.** Early names could
   conflate an artifact's internal body self-hash with the digest of its complete
   canonical file. The final suffix rules distinguish `*_body_sha256`,
   `*_file_sha256`, and `*_jsonl_sha256`; requested-window and transport bindings use
   full-file bytes; receipt assignment uses the frozen receipt body hash; and explicit
   exceptions preserve, rather than reinterpret, frozen receipt and segment v0.2
   fields. Opaque anchor tokens and binary validators have separate exact-byte domains
   and bounds.

3. **Plan epochs and corpus scope.** An initial whole-chain interpretation made a
   later plan inherit receipts belonging to earlier plans, while an intermediate
   previous-corpus-cut dependency would have forced a successor to wait until after
   the earlier epoch closed before it could be prospectively anchored. The final
   contract binds only the preceding plan manifest, requires successor
   `plan_start_at` to equal the preceding `plan_end_at`, and starts a new ledger,
   segment genesis, and global position zero for every plan epoch. One reconciliation
   therefore has one plan-specific homogeneous corpus without filtering cross-plan
   orphans.

4. **Empty and non-empty corpus cuts.** A segment tail cannot represent an epoch with
   no receipt or establish the declared observation cut. The final corpus-cut schema
   represents an exact empty segment index with zero counts and null endpoints, or a
   contiguous non-empty segment chain with exact file digests and global positions.
   It requires the retained tail receipt's ledger-observation time not to exceed the
   cut, and the external-anchor predicate requires a cut at or after the final slot's
   completion deadline.

5. **Artifact index and multiple attempts.** Early mapping language left room for
   input-order ranks and ambiguous receipt/artifact digest domains. The final index
   has one expected-window mapping per slot and one actual-window plus one transport
   mapping per receipt. Within-slot attempt order is the ascending global receipt
   position, with an exact role order and receipt body-hash key. Identical artifact
   bytes may be reused only under distinct legitimate mapping keys. Retries and
   redirects remain exchanges within one transport manifest and never become slots or
   receipts.

6. **Requested-window single authority and exhaustive relations.** The final text
   requires each expected-window artifact to reproduce every cached plan/slot
   identity and interval field. It derives actual-window uniqueness from exact bound
   digests and uses a current-slot-first cardinality table, eliminating overlapping
   missing-versus-multiple classifications. Planned expected gaps were removed;
   expected windows are non-empty and adjacent as genesis, contiguous, or an exact
   overlap. Actual gaps remain visible nonconforming observations rather than
   structural rejects.

7. **Suspension semantics.** A suspension is now one uniquely identified maximal
   contiguous run with one reason digest. Planned current or preceding suspensions
   have dedicated non-evaluable window assessments, so planned absence does not become
   a window deviation. A due slot without a receipt remains
   `NO_RECORDED_ATTEMPT`; an outage exists only in an actual receipt; and
   `SUCCESS_ZERO` remains only a zero-row source-query result.

8. **Evidence-state precedence.** Early wording could classify the same anchor digest
   mismatch as either structural invalidity or incomplete evidence. The bound contract
   now rejects malformed bytes, broken self-hashes, missing mandatory artifacts,
   incomplete corpus reproduction, and inconsistent mappings without a reconciliation
   manifest. A well-formed but semantically unvalidated external-anchor report instead
   derives `SUPPLIED_NOT_VALIDATED`, and either non-validated anchor yields
   `INCOMPLETE_EVIDENCE` before visible cadence deviations are considered.

9. **Version and readiness honesty.** Compatibility is a complete homogeneous tuple,
   not a receipt/segment filename inference. The contract records the v0.1 receipt
   representational limit, prohibits it from qualifying the proposed 511NY pilot, and
   keeps the v0.2 receipt blocked until its v0.3 global-position segment chain,
   corpus-cut/index bridge, anchor validation, and source-specific replay exist.

10. **Scientific-claim boundary.** The final contract limits replay conclusions to
    supplied and validated bytes. It does not equate a missing receipt with no request,
    an outage or suspension with no event, a zero-row response with no incident, a
    continuous requested window with source compliance, or cadence conformance with
    source coverage or scientific eligibility.

## Final assessment

At the bound bytes, the planned-slot, receipt, transport, and retry levels are
separate; all retained receipts have one deterministic slot assignment; all artifact
index and multiple-attempt mappings have canonical order; the empty-corpus case is
representable; the requested-window relation table is mutually exclusive and
exhaustive; and structural rejection has an implementable priority over incomplete
and nonconforming outcomes.

The contract is also explicit that the currently implemented receipt v0.1 and
segment-manifest v0.2 pair is historical compatibility infrastructure, while the
prospective v0.2/v0.3 path is incomplete. No open P0 or P1 finding remained in the
declared contract-only scope: **P0 = 0; P1 = 0**.

## Text-consistency verification

The final read-only consistency pass observed:

- 842 lines and exact SHA-256
  `EA9AA52982A61369C277640D60FB22EB50E44CE502831BC3045F264C82A27905`;
- balanced fenced blocks;
- no duplicate heading and no duplicate field within an exact schema block;
- no trailing whitespace, UTF-8 BOM, or CR byte; and
- one final LF.

These checks establish textual consistency only. They do not execute a cadence
reconciler, validate a future anchor provider, or constitute a software or scientific
replication.

## Deliberately absent implementation and evidence

As of the bound commit, this audit does not claim completion of:

1. `FH1-DISCOVERY-POLL-SEGMENT-MANIFEST-v0.3` or its v0.2-receipt bridge;
2. the receipt-corpus-cut manifest, segment-manifest index, or external-anchor
   validator described by the contract;
3. cadence-plan construction, collector integration, slot reconciliation, or
   adversarial implementation tests;
4. crash-safe publication, durable independent retention, credentialed source access,
   or source-specific transport, pagination, schema, and row replay; or
5. any lawful real-source capture, complete urban road-event enumeration, qualifying
   cohort, model evaluation, endpoint adjudication, or scientific inference.

Future code must receive its own implementation audit against the exact bound
contract. This record remains internal reproducibility material and must not be used
as manuscript or Supplementary Information evidence.
