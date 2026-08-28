# T2 SUMO server runtime attestation protocol v0.1

## Scope and current evidence state

This protocol is only for SUMO simulation of a road transportation network.
It has no computer-network, remote-access, vulnerability, attack, or
penetration-testing scope. The collector contains no remote connection,
credential, or endpoint handling.

The implementation is software-complete for collection and raw-byte
verification. The authoritative 2026-08-28 server run produced verified PASS
receipts for T2-RUNTIME-SV01 through T2-RUNTIME-SV04 on all three frozen roles
and a narrow T2-RUNTIME-SV05 PASS. The sanitized result is retained in
`docs/audits/t2_server_runtime_attestation_result_2026-08-28.md`. No checked-in
fixture is a server capture. A verified receipt is evidence and is never a
SUMO-launch or first-step authorization capability; the immutable runtime lock
remains a pre-execution HOLD contract.

The implementation consists of:

- scripts/sumo/collect_server_runtime_attestation_v05.py, a self-contained
  Python-standard-library Linux collector;
- scripts/sumo/remote_server_runtime_capture_wrapper_v05.py, a Linux-only
  controlled-source wrapper whose stdout is reserved for exact receipt bytes;
- scripts/sumo/operator_server_runtime_capture_v05.py, a local operator whose
  default operation is a read-only plan and whose networked operation requires
  the explicit `execute` command plus an external frozen SSH/client policy;
- src/cascade_pinn/sumo/server_runtime_attestation_v05.py, the raw lock plus
  raw receipt verifier and the narrow SV05 aggregator; and
- tests/sumo/test_server_runtime_attestation_v05.py, software-only fail-closed
  tests whose gate fixtures all remain NOT_RUN.

## Runtime-lock binding

Every collection starts by reading the exact retained bytes of
configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml. The collector
rejects any byte-count, artifact SHA-256, canonical-JSON, embedded payload
SHA-256, scope, HOLD, or authorization mismatch. Its receipt binds:

- runtime-lock artifact byte count 15089;
- artifact SHA-256
  ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb;
- payload SHA-256
  dfb09040cfc78642faf34c23e17f232ee773ad7f15b5a6ae9691902f665845b4;
- one frozen role_id, its role_class, and its non-hostname host_id;
- a caller-assigned run_id, unique capture_id, and positive
  capture_sequence; and
- a UTC capture timestamp and Linux process identity.

The collector accepts a filesystem location for transporting the lock to the
server, but that path is not an authority input. The production verifier takes
the retained raw lock bytes again and re-verifies the frozen lock before it
parses any receipt:

    verify_server_runtime_attestation_bytes(
        runtime_lock_raw: bytes,
        attestation_raw: bytes,
    )

It accepts neither a caller-supplied expected digest nor a rewritten gate
status.

## SV01: platform, version, and path readback

For the selected SUMO, netconvert, duarouter, and Python executables, the
collector records:

- the contract path ID and contract logical-path label;
- the capture-time absolute logical path and resolved realpath;
- exact byte count and SHA-256;
- the first non-empty --version line, return code, stdout SHA-256, and the
  empty-byte stderr SHA-256; and
- the capture Python PID, parent PID, /proc/self/stat start ticks, executable
  paths, byte count, and SHA-256.

The collector must itself run under the Python executable frozen for the role.
It verifies Linux, x86_64, the exact Python semantic version, the exact SUMO
version line, and all frozen executable digests before emitting a receipt. A
mismatch fails collection and produces no valid receipt.

## SV02: ELF interpreter and resolved dependency closure

The collector obtains the executable identity and its ELF interpreter with a
bounded Python-standard-library parser; this step launches no measurement
subprocess. It opens the executable once with no-follow semantics, requires a
regular file no larger than 1 GiB, and uses bounded positional reads on that
same descriptor. The parser algorithm recorded in every artifact is
T2-ELF-PT-INTERP-STDLIB-v1 with status PASS. It supports ELF32 and ELF64 in
both little- and big-endian encodings and fails closed unless all of the
following hold:

- the ELF magic, class, data encoding, ident version, and header version are
  valid;
- the ELF and program-header entry sizes exactly match the selected class;
- the program-header count is from 1 through 1024, PN_XNUM is absent, and the
  bounded program-header table lies wholly inside the opened file;
- exactly one PT_INTERP exists and its payload is from 2 through PATH_MAX+1
  bytes and lies wholly inside the opened file;
- the interpreter payload is strict UTF-8 and NFC, contains exactly one final
  NUL and no embedded NUL, and names a safe absolute POSIX path with no control
  character, backslash, empty component, dot component, or parent component;
  and
- the same-descriptor metadata and complete SHA-256 are unchanged at a final
  recheck.

Executable symlinks are rejected. The identity bound into the receipt is the
identity of the descriptor actually parsed, not a second path-based read.
After this parser succeeds and the executable matches the frozen SHA-256, the
collector runs the read-only ldd dependency probe. For all four executables it
requires:

- exactly one requested ELF interpreter;
- the interpreter's logical path, realpath, byte count, and SHA-256;
- successful ldd completion;
- every output line to be classified;
- every file-backed dependency to have logical path, realpath, byte count, and
  SHA-256;
- an explicit virtual record for linux-vdso or linux-gate;
- no not-found, unparsed, duplicated, or statically-linked line;
- the ldd stderr SHA-256 to equal the empty-byte digest, with any non-empty
  warning or error stream rejected; and
- the parsed ELF interpreter to appear in the resolved ldd closure.

Dependency records are uniquely ordered by UTF-8 soname and realpath.
ldd_complete=true is accepted only with zero unparsed lines in the collector.
The collector invokes only the absolute path `/usr/bin/ldd`; PATH lookup is
not used. Before any dependency probe it opens that path with no-follow
semantics, requires a regular file, and records its descriptor-bound realpath,
byte count, and SHA-256 as top-level `tool_evidence`. It repeats the same
no-follow measurement immediately before and after each of the four ldd calls
and once after all remaining capture work. A valid receipt therefore has
exactly ten identical observations and matching final byte count and SHA-256;
any symlink, retargeting, byte drift, or missing checkpoint fails collection.
After every version, ldd, import-origin, and optional schema subprocess has
ended, the collector resolves and re-reads every captured executable,
interpreter, and file-backed dependency. The receipt retains final_byte_count
and final_sha256 beside each initial identity. Each final path resolution,
byte count, and SHA-256 must equal its earlier record. Any path retargeting or
byte drift fails collection before gate derivation and before receipt writing.

This closure is role evidence; it is not used to claim that two complete
runtimes are byte-identical.

## SV03: Python origins and frozen trees

The selected role Python performs a separate -B -S import-origin probe for only
traci and sumolib. The collector process itself never imports either module.
The receipt records the exact flags, return code, stdout SHA-256, and empty-byte
stderr SHA-256; a nonzero return or any stderr byte is rejected. Each origin
must be a non-symlink regular file resolving inside its matching frozen tree.
The origin logical path, realpath, relative path, byte count, and SHA-256 are
retained.

The collector independently re-computes the contract algorithm
T2-SOURCE-TREE-RECORDS-SHA256-v1 for:

- TraCI .py sources;
- sumolib .py sources;
- SUMO XSD .xsd files; and
- SUMO typemap .xml files.

Directory and file symlinks are rejected, __pycache__ is excluded, regular
files are UTF-8-byte ordered by relative POSIX path, and each aggregate uses:

    relative_path_UTF8 + NUL + size_base10 + NUL + file_sha256 + LF

File count, total bytes, suffix, tree kind, tree ID, and tree SHA-256 must
exactly match the runtime lock. After the optional schema probe, every tree
logical root is resolved again and the complete tree is rescanned. The receipt
retains final_realpath, final_file_count, final_total_bytes, and
final_tree_sha256; every initial and final value must equal the lock.

After that final tree scan, each traci and sumolib origin is again required to
be a non-symlink regular file under the final tree. Its final realpath, byte
count, and SHA-256 are retained and must equal the initial origin observation.

## SV04: environment and optional local-schema probe

The receipt preserves the effective raw SUMO_HOME, PYTHONPATH, PATH,
LD_LIBRARY_PATH, and LD_PRELOAD values. Formal capture is fail-closed unless
PATH is exactly `/usr/bin:/bin` and both LD_LIBRARY_PATH and LD_PRELOAD are
exactly empty; the production verifier independently requires those same
receipt values. PYTHONPATH may also contain the deployment source tree, but
the role's SUMO tools directory must be its first entry. The receipt also
records normalized logical and resolved SUMO_HOME, parsed PYTHONPATH entries,
and the resolved tools prepend, and requires the XSD and typemap trees to
resolve under that same SUMO_HOME.

By default the schema probe is NOT_RUN, so SV04 remains NOT_RUN. Passing
--schema-probe runs one server-only compiler probe:

    netconvert ... --xml-validation local

The `local` mode resolves each declared `/xsd/` URI only through the frozen,
hashed `SUMO_HOME/data/xsd` tree; it does not use the network as a fallback.
The inputs are two frozen, minimal plain-XML node and edge documents. No
warning-suppression option is passed. After
writing them to disk, the collector measures initial byte counts and SHA-256
values and requires exact equality with the built-in bytes. Immediately after
netconvert exits, it rereads both actual input files and records final byte
counts and SHA-256 values; replacement, symlinking, or byte drift fails. The
receipt also binds the compiler return code, stdout/stderr hashes, and generated
network byte count, SHA-256, and net root tag. This operation compiles a toy
road network only. It does not start SUMO traffic, import TraCI in the collector
process, open a TraCI connection, or advance simulation time. SV04 is PASS only
if the frozen probe completes successfully and stdout is exactly `Success.\n`.
The generated network is opened with no-follow semantics, must be a nonempty
regular file no larger than 1 MiB, and is read twice through the same descriptor
with unchanged file metadata and bytes before XML parsing. The production
verifier independently enforces the same byte-count cap.
The receipt explicitly binds profile
`T2-NETCONVERT-PLAINXML-LOCAL-XSD-v1`, local-only resolution, unsuppressed
warnings, and stdout/stderr byte counts and hashes.
Any netconvert stderr byte,
including a warning with return code zero, is a hard collection failure; the
verifier requires the PASS receipt's stderr SHA-256 to equal the empty-byte
digest.

## Canonical receipt and durable write

A role receipt uses schema
T2-SUMO-SERVER-RUNTIME-ATTESTATION-v0.1.3 and canonical UTF-8 JSON with sorted
keys, compact separators, no BOM/CR/TAB, and exactly one terminal LF. The parser
rejects duplicate keys, floats, non-finite values, noncanonical bytes, non-NFC
strings, control characters, endpoint- or credential-like text, unsafe POSIX
paths, oversized strings/nodes/dependency sets, extra keys, and wrong exact
types.

The output path must not exist. The collector uses exclusive no-follow create,
writes all bytes, calls fsync, closes, fsyncs the containing directory, reopens
the file without following a final symlink, and compares every byte. A failure
removes only the newly-created incomplete target and returns a nonzero status.
The canonical receipt records this exact durability method.

A generic server-side invocation is:

    ROLE_PYTHON -I -S -B collect_server_runtime_attestation_v05.py \
      --runtime-lock RETAINED_LOCK \
      --role-id FROZEN_ROLE_ID \
      --run-id UNIQUE_RUN_ID \
      --capture-id UNIQUE_CAPTURE_ID \
      --capture-sequence POSITIVE_SEQUENCE \
      --output NEW_RECEIPT_PATH \
      --sumo-home ROLE_SUMO_HOME \
      --sumo ROLE_NATIVE_SUMO \
      --netconvert ROLE_NETCONVERT \
      --duarouter ROLE_DUAROUTER \
      --python ROLE_PYTHON \
      --schema-probe

The placeholders must be resolved locally on the selected server. This protocol
stores no account, server address, port, secret, or remote endpoint.

## Controlled operator source and receipt transport

Formal capture is not performed with an ad hoc SSH command. The local operator
rejects every inherited `GIT_*` variable, a dirty working tree, a non-HEAD
commit, a non-blob source path, or working-tree bytes that differ from the
commit object. The operator process itself must be started with Python
`-I -S -B`; its resolved script path and executing bytes must equal the
operator path and blob at HEAD. It reads the runtime lock, collector, remote
wrapper, local operator, production runtime-lock verifier, and production
attestation verifier through exact `git cat-file` commit-object queries. A
deterministic tar archive contains only the lock, collector, and remote
wrapper. Its exact member paths, Git modes, byte counts, SHA-256 values, full
commit ID, bundle byte identity, and the three local controlled-source
identities are bound by a canonical deployment manifest.

The operator defaults to `plan`, which makes no SSH connection and writes no
ledger or receipt. A plan without a policy observes a resolved local Git client
and labels that observation non-formal; a plan supplied with the external
policy verifies the frozen client. `execute` and `transfer-only` are separate
explicit operations and accept one external policy-manifest path, never an
endpoint, login name, port, password, key material, host-key value, arbitrary
remote command, or caller-selected role path.

The policy manifest and every file it references must remain outside the
repository. It is canonical JSON and freezes absolute paths plus SHA-256 for
the exact Git, Python, SSH, and SCP client executables. Each of the two slots
freezes one private SSH config, known-hosts file, identity file, SSH alias,
expected host-key algorithm, and expected host-key fingerprint. The aliases
must differ, and the two expected fingerprints must differ even if their
algorithms differ. After both `ssh -G` queries, the SHA-256 bindings over the
effective host, port, and user must also differ; distinct aliases that resolve
to the same effective logical target are rejected. Every manifest, executable,
config, known-hosts file, and
identity file must be a bounded regular no-follow file outside the repository;
Windows reparse points and junctions in the file or any existing ancestor are
rejected. The operator verifies each byte snapshot before and after every
`ssh -G`, SSH, and SCP subprocess. A size, resolved-path, or SHA-256 change is
a hard session failure. No path or file content from this private policy is
written into a repository artifact or sanitized session audit.

After both local `ssh -G` queries succeed and before the first network
connection, `execute` creates a strict canonical `policy_binding.json` with
O_EXCL/fsync/readback semantics. It binds the policy-manifest byte count,
SHA-256, and hashed realpath; the byte count, SHA-256, and hashed realpath of
all four clients; and, for each ordered slot, the alias, config/known-hosts/
identity file byte identities and hashed realpaths, expected host-key
algorithm/fingerprint, complete effective-policy SHA-256, and effective-target
binding SHA-256. Its exact schema version is
T2-SUMO-RUNTIME-POLICY-BINDING-v0.1.0. The canonical campaign and every
immutable sequence reservation bind the SHA-256 of these exact policy-binding
bytes. Each accepted production session audit repeats that binding SHA-256.

SSH config text is required to be static. `Include`, `Match`,
`KnownHostsCommand`, `RemoteCommand`, `LocalCommand`, `ProxyCommand`,
`ProxyJump`, `SetEnv`, `SendEnv`, `CertificateFile`, `RevokedHostKeys`,
`HostKeyAlias`, every hostname-canonicalization directive, every local/remote/
dynamic forwarding directive, tunnel/tunnel-device directives, exec predicates,
and continuation/escape syntax are rejected, including keyword-equals forms.
The effective `ssh -G` result must bind exactly one retained known-hosts file
and one identity file and must report strict host-key checking, no DNS host-key
verification, no known-hosts command, no remote command, no identity agent, no
PKCS#11 provider, no dynamic security-key provider, batch-mode public-key-only
authentication, identities-only, canonicalization disabled, tunnel disabled,
only the inert absent-variable `SendEnv none` pattern, no certificate file, no
forwarding, no multiplexing, no local command, and no proxy. Policy bytes are
revalidated in a `finally` path even when `ssh -G` fails. Every actual SSH
or SCP diagnostic stream must identify exactly the slot's expected host key
and successful public-key authentication. Oversized or ambiguous diagnostics
fail before an audit is accepted. The safe session audit retains only the
expected/observed host-key identity, public-key authentication method,
policy/config/known-hosts/identity digests, hashed effective target binding, a
session identifier, and the SHA-256 of discarded raw stderr. Raw diagnostics
are not retained because they can contain an endpoint or login name.

OpenSSH normalizes `ssh -G` output differently across platforms. The packaged
Windows client omits `KnownHostsCommand none`, `RemoteCommand none`,
`PKCS11Provider none`, and `ControlPath none`, while other clients may print
them. These four effective fields alone are accepted either absent or as one
explicit `none` value. Their command-line `none` options remain mandatory and
their SSH-config directives are forbidden, so an explicit non-`none` value is
still a hard failure. No other required effective-policy field receives this
omission allowance.

Local SSH/SCP client subprocesses receive a reconstructed environment rather
than the caller environment: `LC_ALL=C`, existing `SYSTEMROOT`/`WINDIR`, and,
only on Windows when present, `PROGRAMDATA`. `PROGRAMDATA` is the minimum
compatibility input required by the packaged Windows OpenSSH client for a
successful local `ssh -G` policy query. PATH, Python variables, Git variables,
agent/askpass variables, passwords, cloud credentials, and all other caller
variables are excluded.

These checks establish two independently configured logical SSH targets with
two different observed host-key algorithm/fingerprint tuples. They do not
cryptographically prove that two physical machines, GPUs, or chassis are
independent; that bounded physical-provenance claim remains outside this
protocol.

Before any authority read, connection, or reservation, `execute` and
`transfer-only` open one pre-installed authority-lock anchor and acquire an
exclusive, nonblocking operating-system file lock. Windows uses a one-byte
`LockFileEx` range; POSIX uses `flock`. The descriptor and kernel lock remain live
over the complete operation, including repository and policy validation,
reservation, deployment or transfer, every SSH/SCP side effect, verification,
and the final durable local write. Release occurs only while leaving the
operation. This is a cross-process kernel lock over a persistent canonical
anchor, not an O_EXCL lockfile that can become stale. Lock contention fails
closed and does not inspect the authority state.

The lock, locator, mutable head, and durable fault state have fixed paths below
one non-overridable per-user platform-state base. On Windows the base comes
from the `FOLDERID_LocalAppData` Known Folder API after balanced COM
initialization. On POSIX it comes from `pwd.getpwuid(os.getuid()).pw_dir` plus
`.local/state`. `LOCALAPPDATA`, `HOME`, `USERPROFILE`, `XDG_STATE_HOME`, and all
other caller environment variables cannot redirect these paths. After
obtaining the kernel lock, the operator validates the canonical lock-anchor
bytes and loads the canonical locator. Locator schema
`T2-SUMO-RUNTIME-STATE-LOCATOR-v0.2.0` binds the lock-anchor digest, initial
clear-fault digest, normalized state-root realpath digest, one sequence-
namespace identifier, exact namespace-marker digest, and a frozen genesis
high-water mark plus byte inventory digest. The selected `--state-root` must
match it. The marker must carry the same namespace and exact digest. A missing
control file, uninitialized or empty root, changed marker, alternate path, and
even a byte-identical copy at a different path all fail before SSH policy use.
The operator has no initializer or migration operation and never creates a
state root or authority anchor automatically.

The fixed leaf names are
`runtime-attestation-v05-state-locator.json`,
`runtime-attestation-v05-state-head.json`,
`runtime-attestation-v05-authority.lock`, and
`runtime-attestation-v05-authority-fault.json`. Head and fault replacement use
their respective fixed `.pending.json` names; either pending path must be
absent at a clean startup.

The retained authoritative ledger entries 1 through 6 form the frozen genesis
prefix for this study. Its inventory digest is calculated from the ordered
reservation filename, byte count, and raw-byte SHA-256 records under the
`T2-SUMO-RUNTIME-LEDGER-INVENTORY-v1` domain. Installing the external locator,
namespace marker, authority-lock anchor, initial clear-fault record, and
initial mutable head is a one-time audited private-state action over that
retained prefix; the excluded fresh-root entries are not copied, merged, or
accepted. Relocation is deliberately unsupported in this operator revision.
Any future relocation requires a separately reviewed revision and a
byte-identical full-state migration before the locator can change.

Before every new reservation, the operator validates every ledger directory
entry. The names must be exactly the contiguous positive sequence range 1
through N with no unexpected entry. Every entry must be a bounded canonical
regular JSON file reached without a symlink or reparse point; its filename and
payload sequence must agree; its schema, status, run, capture, role, commit,
policy binding, and timestamp must be valid; and capture IDs and run/role pairs
must be unique. The frozen genesis prefix must reproduce the locator inventory
digest. Entries 1 through 6 retain their historical operator schema. Every
post-genesis entry uses
`T2-SUMO-RUNTIME-SEQUENCE-RESERVATION-v0.2.0` and additionally binds the exact
namespace identifier and a `previous_inventory` object containing predecessor
high-water, full-inventory digest, and tail-record digest. This forms a strict
post-genesis byte-identity chain without rewriting the retained prefix.

Ledger enumeration is streaming and fail-closed. The canonical mutable head is
read first only to supply an untrusted scan bound; trust is established later by
full ledger/head equality. The scanner never materializes a directory listing,
stops at the declared high-water plus one observation, and also enforces a fixed
limit of 4,096 reservations. Each reservation is limited to 16,384 bytes. The
ledger directory identity is compared before and after enumeration and again
after validation, while every accepted reservation receives an exact bounded
second readback. Replacement, deletion, an unexpected first entry, or an
over-limit inventory therefore fails before a result can be returned.

The mutable canonical head binds the namespace identifier, state-root binding,
locator digest, current high-water mark, complete 1-through-N inventory digest,
and raw tail-record digest. Startup calculates the full ledger independently
and requires field-for-field equality with this head. A post-genesis tail
rollback, head ahead or behind, inventory drift, tail drift, malformed pending
mutation, or any other ledger/head disagreement fails closed. Public execution
and transfer results use distinct v0.2 schemas and report the head digest plus
hashed path bindings for the head, locator, lock, and fault state, in addition
to namespace, state-root, ledger, and locator bindings. Private filesystem
paths are not disclosed.

Positive capture sequence N+1 is committed ledger-first and head-second. The
operator validates an exact startup head, creates the reservation by O_EXCL,
writes and fsyncs it, fsyncs the ledger directory where supported, closes and
reads back the bytes, and then revalidates the entire chain. Once O_EXCL has
created a ledger pathname, no write, fsync, close, readback, validation,
replacement, interruption, or later failure may unlink it. The head is written
to a fixed pending path, fsynced, atomically replaced, parent-fsynced where
supported, and read back. A write/fsync/replace failure leaves the created
ledger and any pending evidence in place. It never advances the head first and
never repairs a ledger/head mismatch automatically.

An incomplete mutation or ledger/head disagreement attempts to replace the
initial clear-fault record with a canonical durable
`LATCHED_MANUAL_REVIEW_REQUIRED` record. A latched fault, fault pending file, or
failed latch prohibits automatic recovery and all network side effects until a
separate manual forensic review. The reference, compatibility, and candidate
reservations are allocated in that order, so the candidate sequence exceeds
the reference sequence required by SV05. The allocator fails closed before
integer wrap. With the retained genesis at 6, the next failure-free three-role
reservation is 7, 8, and 9; every created entry remains consumed after any
later failure.

Recovery treats the campaign as an exact schema, not a loose lookup table. It
requires the original canonical policy-binding bytes and their campaign digest,
the exact ordered three-capture registry, and all three canonical ledger files.
Each ledger filename, run/commit/role/capture/sequence/status, timestamp, and
policy-binding digest, namespace, and predecessor inventory must agree. The
kernel lock, clear-fault state, locator, marker, full ledger, and exact mutable
head remain continuously valid. The currently supplied external manifest is
resolved and queried again, and its newly constructed policy binding must equal
the retained object field for field. A different manifest path or bytes,
client, effective target, host key, alias, config, known-hosts file, identity,
or effective policy therefore cannot recover an interrupted campaign merely
because it is independently valid.

Deployment uses an exclusive run/commit directory on each selected server.
The transferred bundle and manifest are hashed before extraction. Before
extracting, the remote command requires the tar listing to equal the three
frozen member names exactly; after extraction it recomputes and compares every
source SHA-256 before setting final permissions. Extra, missing, duplicated,
renamed, or changed members therefore fail deployment. The remote wrapper
accepts no executable or scientific-runtime path. Its internal role registry
selects exactly the three frozen role definitions; project-owned paths are
derived from the authenticated account home without retaining an account name.

Each completed host-slot deployment session set is written, fsynced, and read
back before the next slot is attempted. A later slot failure therefore cannot
erase the already completed slot's transport record. A slot failure, a
per-slot persistence failure, or failure to write the final deployment-session
aggregate creates a canonical run-level deployment failure record containing
all durably recoverable prior sessions. Because deployment failure occurs
before any capture, it is never eligible for `transfer-only` recovery.

All local SSH and SCP subprocess streams are consumed concurrently under
separate hard byte limits. Timeout or either-stream overflow terminates the
child and retains only the bounded observed prefix together with a conservative
lower bound on the observed byte count. No child stream is copied directly to
a final evidence descriptor. A successful transport requires zero return,
bounded stdout and stderr, the exact canonical summary, production byte
verification, durable final receipt readback, and an independently verified
session audit.

The downstream TLS-SV01 and DB-SV01 operators use the same hard-bounded process
runner for their SSH collection and SCP calls. Collection applies the declared
stdout and stderr limits while SCP permits no stdout and only bounded stderr.
Timeout, overflow, and process-error records retain bounded prefixes only and
cannot create a successful session record.

The operator starts the wrapper, and the wrapper starts the collector, under
the fixed role Python with `-I -S -B`. Before and after collection, the wrapper
remeasures the bundle, collector, runtime lock, wrapper, and absolute
`/usr/bin/ldd` bytes. It invokes the collector with exactly:

Remote deployment uses absolute `/bin/mkdir` and `/bin/chmod` commands; it
does not resolve these state-changing commands through remote PATH.

    PATH=/usr/bin:/bin
    LANG=C
    LC_ALL=C
    TZ=UTC
    SUMO_HOME=ROLE_SUMO_HOME
    PYTHONPATH=ROLE_SUMO_HOME/tools

No inherited variable is passed to the collector. In particular,
LD_LIBRARY_PATH and LD_PRELOAD are absent. The collector receipt and the
independent wrapper audit use different O_EXCL targets with no-follow,
file-fsync, directory-fsync, reopen, and byte-comparison semantics. Wrapper
stderr contains only a bounded canonical transfer summary. Wrapper stdout
contains only the retained raw receipt bytes. The local operator first saves
that stream to a unique O_EXCL attempt file, verifies its byte count and hash
against the remote summary, runs the production raw-byte verifier, and then
creates the final local receipt with O_EXCL/fsync/readback. It never performs a
text decode/re-encode of receipt bytes.

Local verification does not import the production verifier from the working
tree, an installed package, a pre-existing `sys.modules` entry, or a `.pyc`.
For each receipt and for SV05, the operator starts a new local Python
`-I -S -B` subprocess with no inherited Python path. That subprocess removes
any `cascade_pinn` module entry, compiles the exact two verifier blobs obtained
from the frozen commit into fresh modules, and accepts only bounded canonical
JSON output on empty stderr. Parent-process module poisoning, `sitecustomize`,
user site packages, and working-tree import resolution therefore cannot select
the production verification code.

The explicit `transfer-only` recovery operation looks up an already-reserved
run and capture only after the retained policy binding, exact campaign schema,
and sequence ledger have passed the checks above. It creates no new identifier
or sequence, performs no deployment, and never calls the collector. The remote
wrapper requires the pre-existing capture audit and receipt to bind the same
role, run, capture, sequence, commit, deployment manifest, ldd observation, and
receipt digest. It writes a separate transfer audit and streams those same raw
bytes. If a local final receipt already exists, recovery succeeds only when the
newly received bytes are exactly identical. Thus a transport interruption can
be recovered without rerunning a scientific measurement or overwriting either
copy.

The initial run-directory identity is retained across every recovery check.
Both run-level failure filenames are checked before the identity comparison so
that an extant failure record keeps unconditional precedence; replacement of
the directory between checks still fails closed. After the remote transfer, the
operator revalidates the state authority, rejects either failure record, reads
back the final receipt and session audit as exact bounded bytes, rejects either
failure record once more, and only then constructs the recovery result.

The receipts and session-audit directories are exact, bounded inventories.
Validation stops at the first unexpected item or after the expected count plus
one observation; it does not materialize an unbounded directory. Before the
operator returns a successful campaign result, it revalidates the state
authority and then revalidates the complete receipt, session-audit, and
verification byte set. Any final revalidation failure creates a canonical
campaign failure record with bounded expected and observed copies. Unexpected
regular files, nonregular entries, symlinks, reparse points, oversized files,
or a truncated inventory are enumerated only within fixed limits and force the
diagnostic-completeness claim to false.

TLS-SV01 and DB-SV01 apply the same final-byte principle to their complete
authoritative output sets. After control-state revalidation they re-read every
accepted role artifact, the cross-environment or paired verdict, and
`operator_result.json` and compare each with the expected bytes. They then make
one final runtime-failure check before returning. A verdict or result changed
after persistence cannot coexist with a returned PASS result.

A run-level deployment or campaign failure record has unconditional precedence
over any coexisting PASS-shaped verification file. Its presence prevents
`transfer-only` and prevents downstream zero-step validators from accepting the
runtime run. Likewise, a nonzero operator process exit invalidates any
PASS-shaped file written before the later failure. Failure records are never
reinterpreted as authorization evidence.

All operator tests use commit-byte fixtures, fake subprocess results, local
isolated verifier subprocesses, or in-process transport mocks. They open no SSH
connection and launch neither SUMO nor netconvert. Authority tests cover
environment-redirection resistance, balanced Windows COM handling, a live
Windows Known Folder call, competing kernel-lock processes, automatic lock
release after abrupt process/handle closure, full `execute` and `transfer-only`
lock coverage, missing or relocated state, locator/marker drift, post-genesis
tail rollback, head ahead/behind and digest drift, gaps, noncanonical entries,
write/fsync/replace crash injection, durable fault latching, exact historical
genesis compatibility, and chained continuation from sequence 6 through 9.
Other negative tests cover equal slot aliases or fingerprints, dynamic SSH
config, client-byte drift, reparse points, sequence saturation, failed `ssh -G`
final revalidation, interrupted recovery under changed manifests/targets/keys/
clients, exact campaign-ledger binding, oversized SSH diagnostics, absolute
deployment tools, exact tar-member/hash checks, and parent module/site
customization poisoning. A real receipt is
accepted locally only after the production verifier reports SERVER_CAPTURE
with SV01 through SV04 PASS for its reserved identity. After all three role
receipts pass, the operator invokes the production SV05 aggregator for only
the isolated reference and isolated candidate receipts.

## SV05: narrow cross-host aggregation

The aggregation API is:

    aggregate_sv05_selected_identity(
        runtime_lock_raw: bytes,
        reference_attestation_raw: bytes,
        candidate_attestation_raw: bytes,
    )

It requires, in order, the isolated 1.25 reference role and isolated 1.25
cross-host candidate role. Both receipts must:

- bind the same frozen runtime lock and run_id;
- have distinct capture IDs and an increasing capture sequence;
- be real SERVER_CAPTURE receipts; and
- have SV01 through SV04 all PASS.

SV05 then compares only these shared IDs:

- SUMO_125_SUMO_ELF;
- SUMO_125_NETCONVERT_ELF;
- SUMO_125_DUAROUTER_ELF;
- SUMO_125_TRACI_PY_TREE;
- SUMO_125_SUMOLIB_PY_TREE;
- SUMO_125_XSD_TREE; and
- SUMO_125_TYPEMAP_TREE.

A successful result has scope
SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY. It explicitly reports
complete_runtime_byte_identity_claim=false and
is_authorization_capability=false. Python differs across the two roles, and
dynamic loaders, shared libraries, kernel state, environment, processes, and
the complete runtimes are not asserted to be identical.

## Remaining evidence boundary

Software tests validate parsing, canonicalization, immutable receipt types,
lock binding, fail-closed NOT_RUN fixtures, frozen schema-probe preimages, the
tree digest known answer, all ELF32/ELF64 and LE/BE parser paths, malformed ELF
headers and tables, unsafe PT_INTERP payloads, executable symlink rejection,
same-descriptor digest drift, strict ldd-line accounting, warning rejection,
absolute no-follow ldd identity checkpoints, clean formal environment
rejection, schema-probe warning rejection,
executable and import-origin drift, tree-content and root drift, schema-input
replacement, complete synthetic SERVER_CAPTURE validation, missing or changed
final fields, exact Boolean/integer typing, bounded no-follow schema-output
reads, nonregular and symlink rejection, output drift, and evidence ordering.
They execute neither SUMO traffic nor a
real netconvert schema probe. Real gate status can change only after the
collector has run on each frozen server role and the retained raw receipts pass
the production verifier. Even then, a later paired-run authority must bind both
raw receipts before any first traffic step.

The receipt binds the observed `/usr/bin/ldd` bytes for each capture but does
not prescribe one cross-host digest or claim that the measurement tool's full
shell/runtime closure is identical across hosts. More fundamentally, canonical
bytes and fsync do not make a receipt unforgeable, do not prove a physical host
identity, and do not prevent replay. The receipt is bounded reproducibility
evidence only; run-ledger freshness and independent server provenance must be
established outside this module.

The operator additions strengthen controlled-source provenance, accidental
overwrite resistance, session continuity, and single-operator-domain replay
discipline. They are not cryptographic remote-host attestation. Git and
SHA-256 do not authenticate an author; an SSH host key authenticates possession
of that key rather than a physical machine; filesystem exclusivity does not
prevent privileged later modification or deletion; and the external locator,
namespace marker, mutable head, kernel-lock anchor, fault state, and sequence
ledger are neither distributed nor tamper-proof. The kernel lock serializes
cooperating operator processes but cannot exclude a privileged or deliberately
noncooperating writer. No TPM, TEE, secure-boot quote,
or server signature is asserted. These artifacts therefore remain bounded
reproducibility and operations evidence and never become a traffic-launch or
first-step authorization capability.
