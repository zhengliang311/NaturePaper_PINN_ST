# M-Core v0.1 dual-CPU execution protocol v0.1

## Status, purpose and scope

Status: `INTERNAL_NON_SUBMISSION_EXECUTION_PROTOCOL_NOT_YET_RUN`.

This protocol specifies a four-execution compatibility exercise for the
uncalibrated M-Core v0.1 urban **road traffic network** software model. In this
document, "network" means a road transportation network only. It never means a
computer or communications network.

The workload is invoked through:

`scripts/run_m_core_finite_amplitude_v01.py`

The per-host fixed roster and evidence capture are invoked through:

`scripts/run_m_core_host_roster_v01.py`

This file records no execution outcome. It contains no report SHA, receipt SHA,
pass count, numerical result or claim that a remote run has occurred. Empty or
future fields must remain visibly unobserved until returned artifacts are
available and independently verified.

M-Core v0.1 is an uncalibrated software-model falsification exercise. A
successful execution does not establish an empirical road-cascade mechanism,
a causal effect, a field-control benefit, a safety guarantee, cross-machine
equivalence, or publication readiness. Internal archive, checksum, lock and
execution-approval language in this file belongs only to the non-submission
reproducibility archive.

## Non-interference boundary

Only CPU1 and CPU2 participate. GPU1 and GPU2 remain reserved and untouched:

- do not connect to GPU1 or GPU2;
- do not upload the source archive or output there;
- do not start, stop, inspect or reschedule their processes;
- do not query their runtime, load, storage or GPU state; and
- do not use a GPU result as a substitute for either CPU run.

No SUMO traffic process, PINN training or GPU workload is part of this
protocol. The v0.1 workload is the deterministic Python/NumPy CTM development
campaign exposed by the named runner.

## Required four-run roster

Exactly two new runs are attempted on each CPU role:

| Run label | Host role | Repeat index | Report filename | Receipt filename |
| --- | --- | ---: | --- | --- |
| `cpu1_r1` | CPU1 | 1 | `m_core_v01_cpu1_r1.report.json` | `m_core_v01_cpu1_r1.receipt.json` |
| `cpu1_r2` | CPU1 | 2 | `m_core_v01_cpu1_r2.report.json` | `m_core_v01_cpu1_r2.receipt.json` |
| `cpu2_r1` | CPU2 | 1 | `m_core_v01_cpu2_r1.report.json` | `m_core_v01_cpu2_r1.receipt.json` |
| `cpu2_r2` | CPU2 | 2 | `m_core_v01_cpu2_r2.report.json` | `m_core_v01_cpu2_r2.receipt.json` |

The four rows are fixed before execution. A failed attempt remains evidence and
is not overwritten. A retry outside these four rows receives a new attempt ID,
new output directory and new filenames and cannot silently replace the
scheduled row.

## One commit, one archive and one checksum manifest

All four runs must consume byte-for-byte the same source snapshot:

1. Select one exact Git commit that contains the v0.1 runner and all required
   source, configuration and checksum entries. Dirty working-tree files are not
   implicitly part of the snapshot.
2. Record the exact commit object ID and its exact tree object ID.
3. Export one source archive from that commit. Do not independently rebuild an
   archive for CPU1 and CPU2.
4. Compute the archive byte count and SHA-256 before transfer.
5. Transfer the same archive bytes to CPU1 and CPU2.
6. On each host, rehash the received archive before extraction. A byte-count or
   SHA mismatch is a hard stop and the archive is not executed.
7. Extract into a new, empty, host-local source directory. Do not overlay an
   existing checkout, virtual environment or previous attempt.

The origin-side archive operation produces a separate canonical origin record
before transfer. That record retains the clean-worktree observation, checksum
verification stdout/stderr/exit/timestamps, exact Git executable and archive
arguments, HEAD commit/tree, manifest and verifier hashes, archive byte
count/SHA, and a duplicate-free per-member path/byte/SHA roster. Its member
set must equal the regular-file set exported from the selected HEAD. The
origin record and its external file digest are retained beside, not embedded
into, the archive so that the archive identity is not circular.

The archive must contain the same `checksums.sha256` bytes on both hosts. The
manifest must describe the selected committed snapshot, including
`scripts/run_m_core_finite_amplitude_v01.py` and its imported v0.1 sources. A
checksum file from another commit is not repaired on the remote host.

The following identities are operator inputs to every invocation and must be
identical across all four receipts:

- `source_archive_sha256`;
- `source_commit`;
- `source_tree`; and
- the M-Core v0.1 configuration SHA recorded by the runner.

No concrete value is inserted in this protocol before the archive is actually
selected and hashed.

## Mandatory remote preflight

On each CPU host, after extraction and before either repeat, run from the
extracted source root:

```text
python -s -B scripts/verify_checksums.py --root . --manifest checksums.sha256 --tracked-policy none
```

`--tracked-policy none` is mandatory because the execution input is an
extracted archive rather than a trusted Git index or working tree. It does not
weaken byte verification of the listed files and must not be replaced by an
assumption that the archive came from Git.

Before this command, hash the actual host-local source archive bytes and record
the archive path, byte count and lowercase SHA-256. The observed digest must
equal the common pre-transfer `source_archive_sha256`; an operator-supplied
digest in a runner argument is not evidence about the received file. Archive
byte or digest inequality is a preflight failure and no repeat may start.

Retain the raw preflight standard output, standard error, exit code, start/end
timestamps, the verifier source SHA and the manifest SHA in the host evidence
directory. If verification is nonzero, incomplete, interrupted, or run against
a different manifest, neither repeat is authorized on that host. Do not edit a
remote file to make verification pass.

After both scheduled repeat attempts, run the identical checksum verification
again and retain the same raw logs, exit code, timestamps and source/manifest
hashes as a postflight record. A failed postflight does not erase either
attempt, but it makes that host's returned evidence unresolved until the input
tree change is explained. Preflight and postflight metadata are independent
records; a successful preflight must not be copied forward as a postflight.

The preflight occurs before creation of result files in the extracted source
tree. Report, receipt and raw log directories **must** be outside that root.
Resolved source and evidence roots may not contain one another and may not
traverse links or Windows reparse points. This separation prevents execution
products from changing the verified input tree.

## Independent CPU runtime stacks

CPU1 and CPU2 use separately provisioned host-local runtime stacks. The two
stacks are not copied from one another and do not share a virtual environment,
Conda prefix, `site-packages` directory, wheel cache treated as an installed
lock, or writable source directory. Each Python executable is addressed by an
explicit host-local path selected by the operator; PATH discovery alone is not
runtime identity.

For every run, the runner's receipt independently records Python
implementation/version/executable, platform and processor observations, NumPy
and SciPy versions, thread-related environment variables, structured NumPy
runtime information, interpreter flags, user-site state, and the resolved path,
regular-file status and SHA-256 of the actually imported NumPy, SciPy,
`cascade_pinn` and M-Core modules. The source modules must resolve inside the
verified extracted source root. Installed-distribution metadata with the same
package name is not a substitute for the imported module identity. The receipt
is the observation of the actual workload interpreter; a separate probe in
another process cannot replace it.

### CPU1 stack

CPU1 uses its own independently provisioned CPU execution environment. Its
exact Python, NumPy, SciPy, import origins and loaded numerical runtime must be
captured at execution time. The selected CPU1 environment should satisfy the
project declaration `Python >=3.11,<3.14` and `NumPy >=2.0,<3`. If it does not,
CPU1 is reclassified as a compatibility diagnostic rather than silently
upgraded or called a project-compliant reproduction.

No CPU1 package version is asserted by this protocol before the actual receipt
is obtained.

### CPU2 stack and fixed compatibility limitation

The observed CPU2 candidate stack contains Python 3.12.7 and NumPy 1.26.4.
NumPy 1.26.4 is below the project's declared `NumPy >=2.0,<3` range. CPU2 is
therefore a `BELOW_PROJECT_NUMPY_BOUND_COMPATIBILITY_DIAGNOSTIC` in this
protocol.

CPU2 is not upgraded in place for these two runs. Changing its NumPy version
would create a different runtime condition and require a new protocol row. A
successful CPU2 execution, even with report bytes identical to CPU1, cannot
qualify the CPU2 environment, establish runtime equivalence, or be merged with
CPU1 as an additional scientific repeat.

### Thread and processor observations

The runner records `OMP_NUM_THREADS`, `MKL_NUM_THREADS`,
`OPENBLAS_NUM_THREADS` and `NUMEXPR_NUM_THREADS`. Their exact values must be
fixed within a host before repeat 1 and held unchanged for repeat 2. A
cross-host difference remains a runtime sensitivity and is not normalized away
after results are seen.

For this roster, all four thread variables equal `1`, `PYTHONHASHSEED=0`,
`PYTHONNOUSERSITE=1`, and `PYTHONPATH` and `PYTHONHOME` are absent. Verifier and
workload subprocesses use the same explicit interpreter with `-s -B`. The
receipt must confirm the effective interpreter flags and environment. A drift
does not get repaired after a result is observed; the attempt is retained and
classified as runtime-nonconforming.

CPU1 and CPU2 are Windows hosts that may expose more than one processor group.
The runner's visible logical-CPU count is not a complete processor-group or
NUMA attestation. This protocol therefore does not make performance,
exclusive-resource, full-affinity or machine-admission claims. Elapsed time is
retained in receipts but is not a scientific endpoint.

## Separate report and receipt records

`scripts/run_m_core_finite_amplitude_v01.py` intentionally produces two files:

- the **report** is canonical deterministic JSON for the scientific software
  output; and
- the **receipt** contains run label, repeat index, source identities,
  host/runtime observations, wall-clock timestamps, elapsed time and report
  hashes.

The report path and receipt path must differ. Each must be a new path. The
runner uses exclusive creation and refuses an existing output. Operators must
not concatenate a receipt onto a report, inject host metadata into report
bytes, reserialize a report, rename a receipt as a report, or compare receipts
as though they should be byte-identical.

Reports are compared by both:

- SHA-256 of the exact report file bytes, including the terminal LF; and
- the internal `report_content_sha256` recorded in the report and echoed in the
  receipt.

Receipts are expected to differ across repeats and hosts because they contain
timestamps, elapsed duration, run identity and runtime observations. Each
receipt is verified on its own by exact bytes, its internal
`receipt_content_sha256`, and its binding to the corresponding report file
SHA. Receipt inequality is not report non-reproducibility.

Both embedded self-hashes detect accidental byte or serialization changes only.
They do not prove that an execution occurred, that a host has an asserted
identity, or that the record has an independent source. Externally retained
origin-record, transfer and execution-log digests are required for those audit
links.

## Per-host execution procedure

Perform these logical steps independently on CPU1 and CPU2; the committed
wrapper owns the mandatory preflight in step 3 rather than relying on a prior
operator assertion:

1. Create one new host evidence parent containing two new empty run
   directories, `r1` and `r2`. Do not reuse a directory from a failed or prior
   campaign.
2. Record the explicit Python executable path and the four thread-environment
   values that will apply to both repeats.
3. Run and retain the mandatory checksum preflight; stop both repeats if it is
   nonzero.
4. Invoke repeat 1 using the common archive SHA, commit and tree, host-specific
   run label, and repeat index 1.
5. Compute SHA-256 and byte count for the report, receipt and retained raw
   stdout/stderr logs without rewriting them.
6. Invoke repeat 2 in the separate empty directory with the same source and
   runtime, changing only run label, repeat index and output paths.
7. Compute the same hashes and counts for repeat 2.
8. Execute the mandatory postflight checksum verification.
9. Rehash all artifacts once more immediately before return transfer.

The committed host-roster wrapper performs these steps as one failure-aware
operation. It requires a new evidence root outside the source tree, compares
the actual received ZIP member bytes with every extracted regular file before
execution, invokes the checksum verifier and both fixed runner rows without
shell redirection, repeats the ZIP-to-source-tree comparison after execution,
and writes the complete inventory plus self-hashed host manifest. Its CLI is:

```text
python -s -B scripts/run_m_core_host_roster_v01.py \
  --host-role <cpu1|cpu2> \
  --source-root <new-extracted-source-root> \
  --evidence-root <new-host-evidence-root-outside-source> \
  --source-archive <actual-received-source-zip> \
  --source-archive-sha256 <common-archive-sha256> \
  --source-commit <common-commit-id> \
  --source-tree <common-tree-id>
```

The wrapper owns the two runner invocations below. Operators do not issue a
second ad hoc pair under the same four labels if the wrapper returns nonzero.

The invocation template is:

```text
python -s -B scripts/run_m_core_finite_amplitude_v01.py \
  --output <new-run-directory>/<fixed-report-filename> \
  --receipt <new-run-directory>/<fixed-receipt-filename> \
  --source-archive-sha256 <common-archive-sha256> \
  --source-commit <common-commit-id> \
  --source-tree <common-tree-id> \
  --run-label <cpu1_r1|cpu1_r2|cpu2_r1|cpu2_r2> \
  --repeat-index <1|2>
```

Only these label/index pairs are valid: `cpu1_r1/1`, `cpu1_r2/2`,
`cpu2_r1/1`, and `cpu2_r2/2`. A free-form label or a Boolean, fractional or
mismatched repeat index is rejected before model execution. The receipt's
model-and-validation timestamps and duration exclude outer process setup and
file-transfer time; process-level start/end/elapsed observations belong to the
host wrapper metadata.

The exact shell syntax may be adapted to the Windows command environment, but
the runner arguments and their values may not be omitted. Raw stdout and stderr
are captured to new, uniquely named files; log redirection must not target an
existing path. The runner's one-line stdout summary is not a substitute for
the report or receipt.

If the process fails before producing both files, retain the raw logs and
partial attempt directory. The runner is designed to avoid publishing only one
of its two authoritative output files, but the operator must still record the
observed directory state. Do not synthesize a receipt for a failed process.

## Remote hash manifest and return transfer

Each CPU host prepares a plain artifact inventory after both attempts. For
every returned file it records:

- relative filename;
- byte count;
- lowercase SHA-256; and
- role from the closed registry: received-source observation, checksum
  preflight log/metadata, report, receipt, run stdout/stderr/metadata, checksum
  postflight log/metadata, or host manifest.

At minimum, the unconditional return set contains checksum preflight and
postflight stdout/stderr plus their exit/timestamp metadata, the observed
host-local source-archive identity, and two run stdout/stderr pairs (four log
files) plus process-exit/timestamp metadata. A successful run must additionally
contain its report and receipt. A failed run must instead retain its exact
partial output-state inventory; missing report or receipt is then expected
failure evidence, not silently synthesized. Empty stderr is retained as a
zero-byte artifact if that was the raw outcome. A strictly serialized host
manifest binds this complete inventory, including every file's relative path,
byte count and digest, and carries its own accidental-corruption hash. The
manifest is not a substitute for the external copy retained by the receiver.

Transfer does not alter or normalize the JSON or log bytes. After transfer, the
receiver rehashes every file and compares it with the remote inventory. A
missing, extra, truncated or hash-mismatched file is `TRANSFER_UNRESOLVED`; it
is not replaced by the other host's copy. The remote inventory and receiver's
comparison result are themselves retained.

The receiver uses a committed validator rather than visual inspection. It
strictly parses canonical JSON with duplicate-key and non-finite-number
rejection, refuses links/reparse points/hard links, rejects missing and extra
files, recomputes every inventory digest, binds the observed archive to the
origin record, checks both checksum passes, validates each receipt against its
exact report bytes and fixed run identity, and applies the comparison classes
below. Its output is a new canonical comparison record with a separately fixed
external digest.

The receiver binds its locally imported project validation sources to the same
source archive before parsing receipts. It validates report and receipt
canonical bytes, internal hashes, exact schemas, completion counts and
identities. It also recomputes every diagnostic projection from the retained
road-density trajectories under a fixed tight tolerance. It does **not** make
receiver-side CTM traffic-solver replay a prerequisite for cross-runtime
comparison. Such solver replay would reject a genuine finite CPU/runtime
difference before it could reach the predeclared numerical-sensitivity
classification. The bound runner performs deterministic solver replay on the
originating host before it can publish the paired report and receipt; execution
authenticity remains outside the authority of these self-hashed records. Any
optional receiver-stack solver replay is a separately labelled diagnostic and
cannot replace the returned bytes.

The phrase "returned SHA" in later records must identify whether it is the
source archive SHA, exact report-file SHA, internal report-content SHA,
receipt-file SHA or internal receipt-content SHA. These values are not
interchangeable.

## Comparison and decision rules

Comparisons are made only after all available artifacts pass transfer hashing
and receipt-to-report binding checks.

### Within-host repeatability

Only runs with process exit zero, report status `DEVELOPMENT_COMPLETE`, zero
simulation errors, zero measurement errors, a strict-valid receipt and
`report_execution_complete=true` enter successful repeatability comparison.
For two such runs on one host, compare report bytes:

- exact equality is `WITHIN_HOST_REPORT_BYTES_EQUAL`;
- inequality is `WITHIN_HOST_REPORT_BYTES_DIFFER` and holds any claim of
  deterministic repeatability on that host.

Equal reports that retain an internal error or were emitted by a nonzero
process are `EQUAL_INCOMPLETE_FAILURE_REPORTS`, never successful
repeatability. A missing or invalid record remains `INCOMPLETE_OR_INVALID_RUN`.

Receipts are not required to match. Timing differences remain receipt data.
CPU2 equality is still only compatibility evidence because its NumPy release
is below the project bound.

### Cross-host compatibility

Compare all four exact report-file hashes and internal report-content hashes
only after all four satisfy the complete zero-error rule above. If all match,
record
`CROSS_HOST_REPORT_BYTES_EQUAL_COMPATIBILITY_OBSERVATION`. This does not erase
the runtime difference or admit pooling. If CPU1 matches within host and CPU2
matches within host but the two host report hashes differ, record
`CROSS_HOST_NUMERICAL_SENSITIVITY` only when a strict structural diff proves
that schemas, identifiers, categorical values, roster and error states are
identical and every differing leaf is a finite numerical result field. Retain
both outputs without choosing the more attractive one.

Equal incomplete reports are `EQUAL_INCOMPLETE_FAILURE_REPORTS`. Any unequal
report involving an error, nonnumeric/categorical change, schema difference,
invalid receipt or incomplete transfer is
`NONNUMERICAL_OR_INCOMPLETE_DIVERGENCE`, not numerical sensitivity.

If a host run errors, has a report/receipt binding failure, or lacks transfer
evidence, its status remains explicit. Do not calculate an average from the
remaining runs and do not replace it with a third run under an existing label.

## Scientific repeat and inference prohibition

CPU1 repeat 1, CPU1 repeat 2, CPU2 repeat 1 and CPU2 repeat 2 are process-level
repeatability or compatibility observations. They are not four independent
road incidents, road networks, cities or scientific samples. They cannot be
averaged, pooled, treated as `n=4`, used to form a confidence interval, or used
to increase inferential power.

In particular:

- CPU2's NumPy 1.26.4 outputs cannot be merged with a project-compliant CPU1
  output as scientific repeats;
- identical bytes across machines do not validate the mathematical mechanism;
- different bytes do not authorize selecting one host's preferred result; and
- timing measurements are descriptive because processor-group, NUMA,
  exclusive-resource and stable-load evidence are outside this protocol.

## Required final evidence table

The post-execution audit must populate, from returned bytes rather than operator
memory, one row per scheduled attempt:

| Run | Archive observation | Checksum pre/post | Process exit | Report status | Simulation/measurement errors | Execution complete | Report bytes/SHA | Internal report SHA | Receipt bytes/SHA | Internal receipt SHA | Report-receipt binding | Runtime classification |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| cpu1_r1 | UNOBSERVED | UNOBSERVED/UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED/UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED |
| cpu1_r2 | UNOBSERVED | UNOBSERVED/UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED/UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED |
| cpu2_r1 | UNOBSERVED | UNOBSERVED/UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED/UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | BELOW_PROJECT_NUMPY_BOUND_COMPATIBILITY_DIAGNOSTIC |
| cpu2_r2 | UNOBSERVED | UNOBSERVED/UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED/UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | UNOBSERVED | BELOW_PROJECT_NUMPY_BOUND_COMPATIBILITY_DIAGNOSTIC |

The `UNOBSERVED` cells are deliberate. This protocol must not be revised to
pre-fill outcomes before the artifacts are obtained.

## Exit condition

This protocol is complete when its four-row roster, source identity,
preflight and postflight, separation of report and receipt, no-overwrite
policy, failure-aware completion classification, independent runtime treatment,
CPU2 compatibility limitation, return hashing and GPU
non-interference are all followed and a separate result audit is written from
verified returned bytes. The protocol itself remains a non-submission planning
artifact and never becomes evidence that the four runs occurred.
