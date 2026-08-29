# T2 baseline-selection external chronology adapter v0.1

## Scope and permanent limitation

This adapter is a synthetic/offline diagnostic for the chronology boundary of
the native-SUMO baseline calibration. It uses the shared TEST_ONLY Ed25519
JSONL primitive and regenerates the complete v0.5 raw replay. A successful
report proves only that the supplied test journal has valid signatures, an
exact state-machine shape, and byte-for-byte bindings to the supplied raw
bundle.

It does **not** establish a production or independently trusted chronology,
formal baseline admission, a scientifically supported primary comparator,
SUMO execution authority, PINN execution authority, hidden-attempt absence,
launcher input consumption, or scientific inference. These values are fixed to
`false` or `null` in the contract, public result type, and canonical report.
The TEST_ONLY registry and signed timestamps cannot establish what happened
outside the supplied journal.

## Exact signed state machine

The journal domain is
`TEST_ONLY/CASCADE_PINN/T2_BASELINE_SELECTION_CHRONOLOGY/v0.1`; its sole
accepted purpose is
`TEST_ONLY_T2_BASELINE_SELECTION_CHRONOLOGY_V0.1`. The state sequence is:

1. one `INPUTS_FROZEN` record;
2. one `CALIBRATION_AUTHORITY_ISSUED` record for every frozen
   method-by-case execution, in roster order and with `attempt_index = 1`;
3. one `CALIBRATION_AUTHORITIES_ISSUED` closure;
4. one `CALIBRATION_EXECUTION_TERMINAL` record for every issued authority, in
   the same roster order;
5. one `CALIBRATION_EVIDENCE_CLOSED` closure;
6. one `PRIMARY_COMPARATOR_COMMITTED` record; and
7. optionally one `LOCKED_RESULTS_RELEASED` record.

The complete pre-outcome evidence index is an **external canonical exact-byte
object**. It is reconstructed deterministically from the raw evidence envelope;
`INPUTS_FROZEN` binds only its SHA-256 plus the bounded calibration roster id,
comparator-universe id, execution count, and execution-roster hash. The full
index is deliberately not embedded in one signed line. The index binds the
comparator registry, calibration roster, main experiment template, all nine
locked-design roles, all nine case-level raw artifact roles, all six
method-level comparator artifact roles, every scientific-input manifest, every
run authority, and the exact native-adapter and baseline-replay contracts.
The JSON schema closes this external index recursively, including exact nested
role sets, `additionalProperties: false` at fixed-role objects, and bounded
identifier maps.

An authority record contains only frozen execution identity and input hashes.
Unknown fields are rejected, so an outcome, winner, caller trust flag, or
generic selected-method field cannot be injected. Exact canonical-byte
comparison rejects booleans in integer fields.

Each terminal record binds all raw fields of `SumoNativeResultEvidence`, not a
runner-reported metric or status. The evidence closure requires the full roster
matrix. Missing, duplicated, reordered, or substituted authority/terminal
records fail closed. The payload schema names and requires exactly all twelve
native evidence roles and rejects any thirteenth role.

### Verified-time boundaries

Journal order alone is insufficient when adjacent semantic states carry the
same timestamp. The adapter therefore applies strict `<` to the verified
`journal_time_unix_ns` at all six group boundaries:

1. input freeze to the first authority;
2. the last authority to the authority closure;
3. the authority closure to the first terminal;
4. the last terminal to the evidence closure;
5. the evidence closure to the primary-comparator commit; and
6. the primary-comparator commit to an optional locked-results release.

Authorities within their group may share one verified journal time, and
terminals within their group may share one verified journal time. Equal or
intersecting adjacent group endpoints fail closed.

The primary-comparator commit is checked only after evidence closure. It binds
the exact candidate raw hash, the complete exact co-winner method-id list, and
the diagnostic unique method id or `null`. The adapter then calls the v0.5
candidate verifier, which fully regenerates the candidate from native evidence.
It never creates a generic “strongest” or “selected” field and never turns the
diagnostic result into scientific support.

If locked results are released, a separate canonical locked-result identity
manifest is required. Its parent-event clusters must exactly equal the frozen
locked cluster set and be disjoint from all calibration parent-event clusters.
The release is accepted only after the primary commit. Its signed record binds
the external manifest hash, roster hashes, counts, release id, and candidate
hash rather than embedding potentially large rosters.

## Explicit diagnostic scale domain

The raw baseline-replay v0.5 design permits as many as 8,192 executions. This
v0.1 signed chronology adapter intentionally supports at most **512**
calibration executions and does not claim coverage of the full v0.5 domain.
The execution count is rejected before the evidence index is built or the
candidate is regenerated. The smaller domain is a TEST_ONLY engineering bound,
not a scientific sampling rule.

At 512 executions, schema-maximal identifiers and the exact twelve-role
terminal payload remain below the shared 262,144-byte signed-line cap, and the
complete worst-shape diagnostic journal remains below the shared 8,388,608-byte
total cap. Focused tests construct and cryptographically verify this maximum
shape. The separate locked identity manifest permits at most 4,096 cluster ids
and 4,096 artifact hashes. A future adapter that needs the full 8,192-execution
domain requires a separately reviewed chunked/Merkle or content-addressed
design; this version must not be represented as that adapter.

## Files and hashes

- Contract:
  `configs/environments/t2_baseline_selection_external_chronology_contract_v0.1.json`
- Payload/identity schema:
  `configs/environments/schemas/t2_baseline_selection_chronology_v0.1.schema.json`
- Adapter:
  `src/cascade_pinn/sumo/baseline_selection_external_chronology_v01.py`
- Raw-bundle verifier:
  `scripts/remote/verify_t2_baseline_selection_chronology_v01.py`

The adapter source pins the exact SHA-256 bytes of the contract and payload
schema. The contract separately pins the payload-schema bytes.

## Python API

`verify_test_only_baseline_selection_chronology_v01(...)` accepts exact journal
and key-registry bytes, candidate bytes, the full
`BaselineSelectionRawEvidenceV05` envelope, the expected source commit, an
integer TEST_ONLY registry-verification time, and an optional locked-result
identity manifest. It returns an immutable wrapper containing one deterministic
canonical report. Its authority-related properties are literal `False`.

`derive_preoutcome_evidence_index_v01(...)` derives the external index object.
`derive_preoutcome_evidence_index_raw_v01(...)` returns its deterministic
canonical exact bytes. `INPUTS_FROZEN` binds the SHA-256 of those bytes; neither
function grants authority or ranks methods.

## Raw-bundle command

The remote verifier accepts:

```text
python scripts/remote/verify_t2_baseline_selection_chronology_v01.py \
  --bundle-manifest bundle.json \
  --output diagnostic-report.json
```

`bundle.json` uses schema
`T2-BASELINE-SELECTION-CHRONOLOGY-RAW-BUNDLE-v0.1.0`. Its top-level fields are
`journal_path`, `key_registry_path`, `selection_candidate_path`,
`locked_result_identity_manifest_path_or_null`,
`expected_generator_source_commit`, `verification_time_unix_ns`, and
`evidence_paths`. `evidence_paths` has exactly the field names of
`BaselineSelectionRawEvidenceV05`; scalar raw fields map to one relative path,
raw maps map identifiers to relative paths, and
`native_evidence_by_execution_id` maps each execution id to all exact
`SumoNativeResultEvidence` field paths. Relative paths must stay beneath the
bundle directory. The CLI deterministically reconstructs the external canonical
pre-outcome index from those files and verifies its signed hash binding; it does
not place the full index in a journal line.

Argument or bundle-structure failure exits `2`. Evidence, signature, state, or
regeneration failure also exits `2`. A structurally valid result is written and
the command deliberately exits `3`, never `0`, because successful TEST_ONLY
verification is still non-authorizing.

## Negative verification coverage

The focused tests cover raw signed-line tampering, signed-line reordering and
duplication, missing/duplicated/reordered authorities and terminals, incomplete
matrices, outcome-before-freeze, authority winner injection, unknown fields,
boolean-as-integer substitution, candidate mutation, wrong domain, wrong
purpose, wrong key, locked release before the primary commit, calibration/
locked cluster overlap, all six equal/intersecting verified-time boundaries,
same-time records within authority/terminal groups, strict recursive schema
closure, external-index non-embedding, the explicit 512-execution rejection,
shared line/journal caps at the maximum diagnostic shape, and the invariant
that TEST_ONLY success never becomes formal admission or a scientific
conclusion.
