# Software verification reports

Once committed through the protocol below, files in this directory are treated
as immutable software/numerical verification artifacts. They are necessary
engineering evidence, not scientific Gate decisions, real-world validation, or
paper evidence. This protocol description does not assert that a current
formal bundle has been generated, committed, or accepted.

## Formal v8 two-commit protocol

The current canonical v8 evidence path is
`reports/verification/t0_t1_software_verification_v8.json`. The historical
v7 artifact remains
`reports/verification/t0_t1_software_verification.json`, Git mode `100644`,
with sealed SHA-256
`9e9b9c97bd37df04765a38a30316d3393ef99eb1f8a15ba6aee613e1a8701e80`.
No formal v8 report is claimed to exist merely because this protocol and its
software are present.

The v8 sequence is exactly one source commit and one evidence commit after the
accepted historical v7 evidence commit
`8ef56c4ac5f62b18f64f998d23d601fe028fa01c`. At that accepted base:

- the v7 report entry is mode `100644`, blob
  `b4646b0201e94b0a2de17c8f504d50501e986e8d`, with SHA-256
  `9e9b9c97bd37df04765a38a30316d3393ef99eb1f8a15ba6aee613e1a8701e80`;
- the historical manifest entry is mode `100644`, blob
  `bb32c34f375a4b6d9df1cf895cd57ba7fe4ce17c`, with SHA-256
  `61a8742262b34859f53c610e909957c7ed4a0e5ed1b72bb637760bdfdfa07d4b`.

The required sequence deliberately evolves, rather than replaces, that bundle:

1. Commit all v8 source, configuration, tests, and documentation as a clean
   source commit. It must have exactly one raw parent, and that parent must be
   the accepted v7 evidence commit above. Its v7 report and historical manifest
   tree entries must exactly equal the accepted base entries, including mode and
   blob object ID; their bytes must match the two SHA-256 values above. The v8
   report path must be absent.
2. Record the source commit and create a unique detached linked worktree:

   ```powershell
   git worktree add --detach "$linkedWorktree" "$sourceCommit"
   ```

3. From that linked worktree, create the formal report at a new regular path
   outside the repository:

   ```powershell
   python -I -B -X utf8 "$linkedWorktree\scripts\run_t0_t1_verification.py" `
     --evidence-mode --output "$externalV8Report"
   ```

   The complete literal `--evidence-mode` must be present before imports.
   The same isolation, snapshot-drift, create-if-absent publication, and
   no-overwrite rules documented for v7 below continue to apply.
4. Inspect the external report for credentials and local absolute paths, copy
   it to the canonical v8 path, and stage it. Rebuild the single manifest from
   stage-zero index blobs; this updates the historical manifest so that it
   covers the retained v7 artifact, the new v8 artifact, and the current
   checksum scope:

   ```powershell
   git add -- reports/verification/t0_t1_software_verification_v8.json
   python -I -B -X utf8 scripts/build_checksums.py
   git add -- checksums.sha256
   python -I -B -X utf8 scripts/verify_t0_t1_evidence.py --phase index
   ```

   Exactly two paths may differ from the source commit: addition of the v8
   report and modification of `checksums.sha256`. Both target blobs must use
   mode `100644`; the manifest object must actually change. A preseeded v8
   report, a replaced or missing source manifest, a non-direct source commit,
   mutation or deletion of the sealed v7 report, or any third path is rejected.
5. Create one evidence commit containing exactly those two path changes. It
   must have exactly one raw parent, the attested source commit. Then verify
   the clean committed state:

   ```powershell
   python -I -B -X utf8 scripts/verify_t0_t1_evidence.py --phase committed
   ```

The verifier parses the report's exact canonical UTC `Z` timestamp and raw Git
commit headers. In index phase, generation must be no earlier than the source
committer epoch and no later than the verifier's current UTC clock. In committed
phase it must fall between the source and evidence committer epochs. A two-second
upper-bound allowance covers Git's whole-second timestamp granularity. These
local Git headers and the verifier host clock provide an ordering sanity check,
not an externally authenticated timestamp or trusted-time attestation.

A report accepted by the v8 verifier uses schema and runner version `1.8.0`,
report ID `T0-T1-SOFTWARE-VERIFICATION-v8`, exactly 17 ordered required
`PASS` checks, and one nonrequired calibrated/empirical real-city `BLOCKED`
check. Its implemented coverage includes the integrated road-network
software-model falsification v8; the only blocked T1 coverage is the calibrated
empirical campaign. Formal repository replay is therefore not listed as an
unblock condition in that record. Disconnected component checks are not
represented as an integrated-model claim.

The required
`T1_URBAN_JUNCTION_INTEGRATED_SOFTWARE_FALSIFICATION_V8` check embeds the
complete 28-arm CF1--CF3 development report with nested schema `0.8.1`.
Acceptance binds specification
`499de9e682fc337f7a4baa0a9677d3627605e460ba214e1c2b185f809513f126`,
analysis contract
`8a886752d8373579d6bb0f8a0b1311ba40983cb4504e7ab3dd253781f06d5269`,
and arm-definition manifest
`b91d13520a3be025d9fe87531f83130d7d9d3bd03988195d38e31af12fb3e9a1`.
It recomputes, but does not freeze to a development-result value, the
canonical content digest; formal replay compares the complete nested report.
The runner and verifier both explicitly invoke the shared public nested-report
validator; the verifier does so during direct semantic validation before formal
replay and also retains its independent outer-contract checks. It requires every
scheduled arm to be retained without `ERROR`, validates
horizon-union and per-step cycle witnesses, complete boundary records, mass
closure and all hard constraints, and requires all three case assessments to
pass. The nested report must keep
`formal_replay_claimed=false`: formal identity is supplied only by the outer
repository two-commit evidence protocol. Physical calibration remains
`BLOCKED`, and empirical, causal, field-control, and Nature-readiness flags
must remain false.

`PASSED_WITH_BLOCKED_SCOPE` means every implemented required check passed
while that explicitly excluded calibrated/empirical scope remains blocked.
It must not be shortened to `PASSED`, and it cannot transition G3
automatically.

## Historical formal v7 two-commit protocol

The following protocol is retained for lineage and applies to the accepted v7
source/verifier revision. The current v8 verifier deliberately enforces the
evolved v8 paths and must not be substituted into these historical commands.

The canonical evidence paths are `checksums.sha256` and
`reports/verification/t0_t1_software_verification.json`. The required
sequence is:

1. Commit the source, configuration, tests, and documentation. Both canonical
   evidence paths must be absent from this clean source commit, rather than
   retained and overwritten later. Registries and digests frozen in this same
   source commit are auditable version-control anchors, not external
   preregistration or independent confirmation.
2. Record that source commit and create a unique detached linked worktree:

   ```powershell
   git worktree add --detach "$linkedWorktree" "$sourceCommit"
   ```

3. Run the attested runner from that linked worktree and write the report to a
   regular file outside the repository:

   ```powershell
   python -I -B -X utf8 "$linkedWorktree\scripts\run_t0_t1_verification.py" `
     --evidence-mode --output "$externalReport"
   ```

   The complete literal `--evidence-mode` must be present on the process
   command line before imports. `-I -B` is mandatory; `-X utf8` pins text
   handling. Formal output cannot use stdout, an in-repository path, or a
   symbolic-link destination. The runner writes a unique same-directory
   external pending file, repeats the source/Git snapshot, and then uses a
   same-directory hard link as an atomic create-if-absent publication on
   supported filesystems. It never overwrites an existing destination. The
   pending link is removed after publication; cleanup failure triggers
   rollback, while drift or finalization failure leaves no accepted report.
4. Inspect the external report for credentials and local absolute paths, copy
   it to the canonical report path in the main worktree, and stage that report.
5. Build the manifest from stage-zero index blobs, stage it, and run the index
   verifier:

   ```powershell
   git add -- reports/verification/t0_t1_software_verification.json
   python -I -B -X utf8 scripts/build_checksums.py
   git add -- checksums.sha256
   python -I -B -X utf8 scripts/verify_t0_t1_evidence.py --phase index
   ```

   The index phase requires exactly those two staged additions, each Git mode
   `100644`, with no unstaged or untracked residue. Here `HEAD` is the
   attested source revision.
6. Create a separate evidence commit containing exactly those two additions.
   It must have exactly one raw parent: the source commit. Do not amend or
   rewrite the report or source commit.
7. From the clean committed worktree, run:

   ```powershell
   python -I -B -X utf8 scripts/verify_t0_t1_evidence.py --phase committed
   ```

   The committed phase reads the raw commit object, requires its sole parent to
   be the attested source revision, requires the commit diff to contain exactly
   the two mode-`100644` evidence blobs, binds the report and manifest to
   immutable Git blobs, and requires a clean index and worktree. A successful
   index phase alone is not a valid evidence artifact.

`PASSED_WITH_BLOCKED_SCOPE` means every implemented required check passed
while an explicitly excluded scope remains blocked. It must not be shortened
to `PASSED`, and it cannot transition G3 automatically.

A report accepted by the v7 verifier must use schema and runner version
`1.7.0`, the exact ordered registry of 16 required `PASS` checks, one
integrated-scope `BLOCKED` check, boolean criterion results, and the recomputed
summary. Strict parsing rejects duplicate JSON keys and non-finite values,
including overflow such as `1e9999`.

The report distinguishes a bidirectional direct-static-dependency guard from
independent-human replication. The weighted-leximin/HiGHS oracle uses a
different code and optimization path; runtime callable origins and reverse
production dependencies are checked, but authorship still does not supply an
external review signature. Partial FIFO additionally has a 240-case
exact-rational reference; exact arithmetic removes small-case floating
ambiguity but still does not supply an external review signature. Only required
scalar subsets of the YAML contract are mechanically bound by these checks;
complete YAML semantic validation is not claimed.

Standalone partial-FIFO, exact represented-rational event-ordering probes, one
frozen signal trajectory with eight fail-closed cases, and cyclic
topology/factor-propagation plus mass-conservation smoke/stress do not imply
their network integration or real-world validity. The calibrated integrated
falsification campaign remains the separate `BLOCKED` record.

## Trusted boundary

`--tracked-policy none` is diagnostic-only. Repository evidence uses the
stage-zero `index` before the evidence commit and `HEAD` after it. The report
and manifest are not independently signed: authenticity ultimately depends on
the trusted Git history and object database.

Formal report generation runs in the detached linked worktree. The bundle
verifier runs in the selected clean repository worktree and materializes the
runner's declared source-revision blobs into a private temporary directory for
an isolated `-I -B -X utf8` replay. The replay subprocess has a 600-second
execution budget; this operational timeout is not a scientific acceptance
threshold. The verifier does not require its worktree itself to be linked.

The trusted computing boundary includes the Git executable initially resolved
through `PATH` and then held by absolute path (its binary hash is not pinned),
repository-local Git configuration, the current Python interpreter and
installed NumPy/SciPy stack, and the operating system and filesystem. Global
and system Git configuration are disabled, unsupported `GIT_*` environment
overrides are rejected, replace-object interpretation is disabled, and each
Git call disables `core.fsmonitor` and `core.untrackedCache`; diff operations
also disable external diff drivers. These controls do not constitute a
hermetic or externally signed reproducible build.

Replay compares the deterministic report contract, coverage, checks, metrics,
criteria, and summary with type-sensitive canonical JSON. Provenance uses exact
top-level and nested key registries. The stable subset
`repository_root`, `python_version`, `platform`, `numpy_version`,
`scipy_version`, `floating_dtype`, and `determinism` is compared exactly with
the isolated replay; deterministic random-seed keys are also closed. Git
provenance, source hashes, preconditions, and execution snapshots are validated
and bound separately. `generated_at_utc` and snapshot-specific fields are not
required to replay byte-for-byte, so complete report bytes are not claimed
deterministic.

A nominally successful formal Git inspection or attested-runner replay that
emits any stderr is rejected. Import roots used by the formal runner, bundle
files, and checksum-listed files reject hard links, but the formal protocol
does not claim a blanket hard-link guarantee for every code-root path. The create-if-absent
publication link closes the destination-overwrite race on supported
filesystems; the remaining filesystem and trusted-platform assumptions are
defense in depth, not a cryptographic guarantee. The committed verifier, not
manual inspection of JSON or manifest text, is the authoritative
in-repository bundle check.
