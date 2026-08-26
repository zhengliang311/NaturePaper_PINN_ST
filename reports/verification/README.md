# Software verification reports

Once committed through the protocol below, files in this directory are treated
as immutable software/numerical verification artifacts. They are necessary
engineering evidence, not scientific Gate decisions, real-world validation, or
paper evidence. This protocol description does not assert that a current
formal bundle has been generated, committed, or accepted.

## Formal v7 two-commit protocol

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
an isolated `-I -B -X utf8` replay. It does not require the verifier worktree
itself to be a linked worktree.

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
files, and checksum-listed files reject hard links, but v7 does not claim a
blanket hard-link guarantee for every code-root path. The create-if-absent
publication link closes the destination-overwrite race on supported
filesystems; the remaining filesystem and trusted-platform assumptions are
defense in depth, not a cryptographic guarantee. The committed verifier, not
manual inspection of JSON or manifest text, is the authoritative
in-repository bundle check.
