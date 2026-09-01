# F-H1 cadence reconciliation identity v0.2 structural pilot audit — 2026-09-02

> **Document class:** internal reproducibility audit; not submission material.
> **Bound implementation commit and evidence head:** `c27626c`.
> **Structural review:** no open P0 or P1 finding within the declared bounded,
> homogeneous, offline identity-derivation scope.
> **Scientific authority:** none. This record does not establish that an urban
> road-traffic request was transmitted or executed by a declared source, that the
> supplied evidence was retained independently, that traffic events were completely
> enumerated, or that any traffic-signal-control, resilience, simulation, PINN,
> predictive, or causal hypothesis was tested.

## Scope and exact identity domain

Commit `c27626c` adds the factory-issued
`FH1-CADENCE-RECONCILIATION-ID-v0.2` preimage implementation. The reconciliation ID
is the lowercase SHA-256 of one bounded, canonical JSON object followed by exactly
one LF. Its exact seven-key preimage is:

```text
schema_version = FH1-CADENCE-RECONCILIATION-ID-v0.2
plan_manifest_file_sha256
receipt_corpus_cut_manifest_file_sha256
artifact_index_jsonl_sha256
anchor_validation_policy_sha256
plan_anchor_validation_report_file_sha256
corpus_cut_anchor_validation_report_file_sha256
```

The derivation API has no argument for a caller-supplied reconciliation ID or any of
the six binding digests. The plan digest is computed from the complete original v0.2
plan-manifest file, the cut digest from the complete original corpus-cut manifest
file, and the index digest from the complete validated canonical JSONL. The policy
digest is read from the validated original plan bytes. Body digests, individual
artifact digests, the private v0.1 surrogate plan, and the private shadow cut occupy
different domains and cannot substitute for these mechanically derived bindings.

Both anchor-report fields are present and null in the currently derivable preimage.
Any non-null report argument fails closed because no policy-specific external-anchor
validator is registered. A structural loader can inspect a future canonical
preimage containing syntactically valid non-null report digests, but its contract is
explicitly limited to encoding and digest syntax; only evidence validation performs
mechanical derivation and byte-exact comparison.

This artifact is an evidence-addressing identity. It is not a slot outcome,
reconciliation manifest, anchor validation report, cadence-conformance state, or
scientific result.

## Complete bounded replay and homogeneous lineage

Derivation accepts only exact factory-issued v0.2 plan and original corpus-cut
bundle types. Before issuing an identity, it calls the bounded v0.2 artifact-index
bridge, which completely replays the original plan-to-cut binding, segment corpus,
receipt artifacts, actual requested-window files, transport manifests, and supplied
index JSONL. The cut must name the complete original v0.2 plan-file digest. A v0.1
plan, a cut bound to the v0.1 surrogate, a cut bound to the original v0.2 plan body
digest, a foreign index-artifact digest, malformed segment bytes, a changed actual
window, a changed transport manifest, or reordered segment-chain evidence fails
before an identity can be issued.

The bridge uses a private v0.1 compatibility projection internally because the
artifact-index wire remains frozen at v0.1. Neither the surrogate nor its shadow cut
is returned or hashed into the v0.2 identity. The v0.2 plan domain marker and the
complete original v0.2 plan digest make the v0.2 identity distinct from v0.1 even
when all reused lower-layer artifact bytes are equal.

The in-memory path inherits the artifact-index bridge's bounded replay condition. A
budget too small for complete replay raises the exact
`FH1CadenceArtifactIndexStreamingRequired` type rather than being converted into an
identity error. `MemoryError` likewise propagates unchanged. The implementation does
not yet provide a path-based atomic identity writer, a process-RSS guarantee, or an
external durability guarantee.

## Evidence-snapshot consistency

The initial review identified one P1 time-of-check/time-of-use weakness: after the
artifact-index bridge returned, plan or cut sealed storage could be replaced with a
different but internally valid bundle whose lower artifact-index bytes were equal.
If identity fields were then read only from the replacement, one preimage could mix
the replayed old index with new plan or cut bindings.

The committed implementation closes that finding by fully revalidating and
capturing complete original plan and cut canonical bytes before bridge replay,
fully revalidating them again afterwards, and requiring byte equality. The preimage
is built only from the immutable pre-replay snapshots and the bridge-validated index
bytes. Parameterized attack tests replace plan only, cut only, or both with another
complete valid v0.2 evidence set that deliberately emits identical index JSONL; all
three substitutions fail closed. The independent read-only re-review found no open
P0 or P1 issue after this correction.

This protection establishes invocation-local consistency for the sealed objects
under the declared cooperative process boundary. It is not a cryptographic proof of
independent external retention, a source timestamp, or protection against every
malicious same-process concurrent mutation.

## Canonical codec and factory boundary

The loader requires exact `bytes`, a single canonical UTF-8 JSON object, exactly one
terminal LF, no CR or BOM, no duplicate or unknown keys, no non-finite value, the
exact v0.2 marker, lowercase 64-character digests, and a 4 KiB preimage cap. Missing
keys, additional keys, alternate whitespace, uppercase or short digests, and a v0.1
domain marker are rejected.

Instances can be issued only by the module factory. Every public property rechecks
factory provenance, exact concrete type, canonical sealed bytes, and the SHA-256 of
the complete preimage. Sealed-byte, stored-ID, or provenance replacement is detected;
a subclass cannot cross the exact-type boundary. The `bindings` mapping is a fresh
read-only view and cannot mutate sealed storage.

## Verification evidence

- Final directed identity suite: **39 passed**.
- Root cross-layer F-H1 suite at the bound evidence head: **435 passed, 1 skipped**.
  The skipped case remains a skip and is not counted as a pass.
- Ruff lint and format checks and Git whitespace checks passed for the implementation
  and test files.
- The bound HEAD passed repository checksum verification for **546** tracked entries
  under `tracked_policy=head`.
- Independent review after the evidence-snapshot correction reported **P0 = 0** and
  **P1 = 0**.

The directed result was reproduced with Python 3.13.12, pytest 9.1.1, and:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest tests/evaluation/test_fh1_cadence_reconciliation_identity_v02.py --basetemp 'C:\tmp\fh1_identity_v02_root_20260902_c' -p no:cacheprovider
```

The exact cross-layer selection was:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest tests/evaluation/test_fh1_cadence_reconciliation_identity_v02.py tests/evaluation/test_fh1_discovery_poll_corpus_cut_v01.py tests/evaluation/test_fh1_cadence_artifact_index_v02_bridge.py tests/repro/test_fh1_cadence_artifact_index_streaming_v02_bridge.py tests/evaluation/test_fh1_cadence_plan_v02.py tests/evaluation/test_fh1_cadence_plan_v01.py tests/evaluation/test_fh1_cadence_artifact_index_v01.py tests/evaluation/test_fh1_cadence_temporal_relation_v02.py tests/repro/test_fh1_cadence_artifact_index_streaming_v01.py --basetemp 'C:\tmp\fh1_identity_v02_root_20260902_d' -p no:cacheprovider
```

Directed coverage includes non-empty and empty cuts; exact preimage and ID hashing;
all six binding-field mutations; canonical framing and schema attacks; absent and
unsupported non-null anchors; v0.1 marker and plan rejection; surrogate, body,
complete-file, and JSONL digest-domain attacks; receipt-mapping permutation;
factory, storage, provenance, immutability, and subclass bypass attempts; bounded
streaming-required and memory-exhaustion propagation; direct segment, actual-window,
and transport tampering; multi-segment order attack; and valid plan-only, cut-only,
or joint storage replacement after bridge replay.

These checks establish deterministic local structure and one internally consistent
identity for supplied bytes only. They are not an independent traffic-data
replication, source validation, external timestamp, requested-interval execution
proof, or scientific qualification.

## Evidence and implementation still absent

1. Mechanical v0.2 slot-outcome construction, including complete derivation of
   digest-distinct window cardinalities and all endpoint-regression assessments.
2. `FH1-CADENCE-RECONCILIATION-MANIFEST-v0.2` construction and replay.
3. A policy-specific external-anchor validator and independently retained plan and
   corpus-cut anchors.
4. Source-specific raw-response and parser-input replay, source authentication,
   requested-interval execution, source-side schema and pagination truth, and
   complete urban road-event ascertainment.
5. A qualifying traffic-signal-control experiment, urban road-network simulation,
   PINN evaluation, resilience estimate under an extreme traffic event, predictive
   assessment, causal inference, or publication-level scientific conclusion.

All schema versions, implementation commits, verification counts, checksum records,
review priorities, evidence gates, and internal execution terminology remain
confined to the reproducibility archive and must not enter the manuscript or
Supplementary Information.
