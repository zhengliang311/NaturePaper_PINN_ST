# F-H1 RFC 3161 non-project request capability probe v0.1

> **Internal reproducibility record — not submission material.** This document
> describes a request-construction diagnostic. Its identifiers, state labels,
> implementation controls, and audit terminology must not be copied into the
> scientific narrative, Methods, figures, tables, or Supplementary Information
> of a Nature-family submission.

## Purpose and permanent evidence boundary

`scripts/probe_rfc3161_nonproject_capability_v01.py` creates and then inspects one
RFC 3161 request bundle using bytes returned by two `secrets.token_bytes` calls.
The retained metadata claims the fixed scope
`PERMANENT_NONPROJECT_CAPABILITY_ONLY`. Its challenge preimage is separated from
the registered project-artifact domains by the fixed byte string
`CASCADE-PINN/RFC3161/NONPROJECT-CAPABILITY-PROBE/v0.1\0`.

`NONPROJECT` is a scope label and domain-separation rule enforced by this
implementation. It is not proof of the real-world origin, custody, or subsequent
use of the bytes. In particular, the public hashes and self-hashes in the bundle
can be recomputed by any party who can replace the files; they establish internal
byte consistency during a replay under the same implementation, not external
authenticity, trusted provenance, or tamper resistance.

The utility has exactly two commands, `prepare` and `inspect-request`. It contains
no timestamp-service endpoint, RFC 3161 transport, response input, response parser,
certificate or CRL processing, CMS verifier, report factory, or project-artifact
adapter. The implementation imports no socket, HTTP, or child-process execution
module and neither command implements RFC 3161 transport or a subprocess
operation. Filesystem access may itself use a remote or network-backed filesystem;
`rfc3161_transport_performed = false` does not assert that the host generated no
network packets. This source-level boundary is not a host-level network trace or
an attestation of the surrounding Python process.

The highest state emitted by this utility is the exact value
`REQUEST_STRUCTURE_MATCHED_UNVALIDATED`: only the retained request's structure and
registered byte relationships matched. It is a structure-matched/unvalidated
state, never `VALID`, a timestamp
validation result, an external time claim, or an external anchor. The utility does
not establish that a timestamp request was transmitted or received; it does not
support any conclusion about road-traffic observations, urban traffic-signal
control, extreme-event resilience, simulation, PINN performance, or scientific
validity.

## Runtime and invocation

The script uses only the Python standard library and requires Python 3.11 or
later. The formal CLI is POSIX-only. It fails closed unless all three interpreter
flags are active (`isolated`, `no_site`, and `dont_write_bytecode`) and the script
argument is a normalized absolute path. The only supported invocation shape is:

```text
python -I -S -B /absolute/path/to/probe_rfc3161_nonproject_capability_v01.py ...
```

Run both commands with the exact same script bytes. The target bundle's direct
parent must already exist, and the bundle directory itself must not exist. For
example, from the repository root on a POSIX host:

```sh
PROBE_REPOSITORY_ROOT=$(pwd -P)
PROBE_PARENT=$(mktemp -d /tmp/fh1-rfc3161-nonproject.XXXXXX)
chmod 700 "$PROBE_PARENT"
PROBE_BUNDLE="$PROBE_PARENT/request-bundle"
python3 -I -S -B "$PROBE_REPOSITORY_ROOT/scripts/probe_rfc3161_nonproject_capability_v01.py" prepare --bundle-dir "$PROBE_BUNDLE"
python3 -I -S -B "$PROBE_REPOSITORY_ROOT/scripts/probe_rfc3161_nonproject_capability_v01.py" inspect-request --bundle-dir "$PROBE_BUNDLE"
```

`PROBE_BUNDLE` above is an absolute, initially absent path. Use a new parent and
bundle path for every generation. Never reuse an earlier path. Do not redirect
either command's stdout into the bundle directory because an extra member makes
the bundle fail closed. On success, each command writes one canonical JSON object
to stdout and exits with status 0. A controlled probe failure writes
`NONPROJECT_PROBE_ERROR: <reason>` to stderr and exits with status 2.

Windows is not a supported execution platform. Even this fully flagged negative
invocation must return status 2 before creating the bundle:

```powershell
python.exe -I -S -B C:\absolute\path\probe_rfc3161_nonproject_capability_v01.py prepare --bundle-dir C:\absolute\fresh-probe-bundle
```

The CLI accepts no challenge, nonce, request, response, provider URI, certificate,
CRL, trust store, policy override, or validation-time argument. The only CLI input
is `--bundle-dir`. The implementation also reads its own source bytes through a
fixed POSIX directory descriptor to bind the request-profile implementation
digest.

## `prepare`: request construction

`prepare` creates the directory and calls `secrets.token_bytes` for:

- a 32-octet challenge with `secrets.token_bytes`; and
- a 16-octet nonce magnitude with `secrets.token_bytes`, resampling a value whose
  first octet is zero so that the retained unsigned magnitude is exactly 16 octets.

The manifest records only
`claimed_random_generation_api_called = "secrets.token_bytes"`. It also fixes
`fresh_random_generation_established = false` and
`nonproject_origin_established = false`. Calling the API is the implementation's
source choice, but retained replay does not independently attest the
operating-system entropy source, freshness, unpredictability, byte origin, or
absence of process-level substitution. Those properties require separately bound
runtime and execution evidence.

The message-imprint preimage is exactly the 54-octet domain separator followed by
the 32-octet challenge, for a total of 86 octets. The request's `hashedMessage` is
SHA-256 over those complete 86 bytes. The generated canonical DER request has the
following exact profile:

```text
TimeStampReq SEQUENCE
  version INTEGER = 1
  messageImprint SEQUENCE
    hashAlgorithm SEQUENCE
      algorithm OBJECT IDENTIFIER = 2.16.840.1.101.3.4.2.1 (SHA-256)
      parameters NULL
    hashedMessage OCTET STRING = SHA256(complete 86-octet preimage)
  reqPolicy OBJECT IDENTIFIER = 1.3.6.1.4.1.4146.2.3.2.2
  nonce INTEGER = positive, minimal, unsigned magnitude exactly 16 octets
  certReq BOOLEAN = DER TRUE (0xff)
```

No extension or trailing field is generated. The script immediately parses and
reconstructs the request with its own strict DER codec before publishing it.

After a successful `prepare`, the directory contains exactly four members:

| Member | Content and bound |
|---|---|
| `challenge.bin` | Exactly 32 challenge octets. |
| `message_imprint_preimage.bin` | Exact domain separator plus challenge; at most 256 bytes and currently exactly 86 bytes. |
| `timestamp_request.tsq` | Canonical request DER; maximum 16 KiB. |
| `prepare_manifest.json` | Canonical, single-line UTF-8 JSON with one terminal LF; maximum 64 KiB. |

`prepare_manifest.json` has the exact schema
`RFC3161-NONPROJECT-PROBE-PREPARE-v0.1`,
`claimed_probe_scope = "PERMANENT_NONPROJECT_CAPABILITY_ONLY"`, and outcome
`REQUEST_PREPARED_UNVALIDATED`. It records the fixed request profile, member names,
byte lengths, SHA-256 digests, nonce magnitude, the claimed API call, both explicit
non-establishment fields, implementation filename and complete-file SHA-256, a
non-authoritative local preparation timestamp, and the exact POSIX permission
assessment. `prepare_manifest_body_sha256` is SHA-256 over the canonical JSON
object with that field removed.

The body self-hash detects accidental or uncoordinated changes when the expected
implementation replays the bytes. It is not a signature, MAC, timestamp, external
anchor, or authorization boundary: replacing content and recomputing public hashes
can create another internally consistent object.

## `inspect-request`: one-shot request-structure inspection

Run `inspect-request` only on the untouched four-member output of `prepare`, with
the same implementation bytes. The command performs no RFC 3161 transport and
accepts no response. Before writing anything, it requires:

- a real POSIX directory reached from the root through `O_DIRECTORY` and
  `O_NOFOLLOW` directory descriptors;
- exactly the four expected member names and no response or auxiliary file;
- bounded regular files, one filesystem link per file, and stable file identity,
  size, and modification time across each read;
- canonical JSON framing, exact keys, finite JSON values, no duplicate keys, and a
  matching public body self-hash;
- the implementation digest recorded at preparation to equal the currently
  executing script's complete-file SHA-256;
- exact challenge, preimage, request, size, nonce, and digest relationships; and
- a strict parse and exact reconstruction of the complete DER request.

If every structural predicate passes, the command exclusively creates
`inspect_request_manifest.json` and fsyncs the fixed bundle directory descriptor.
It then replays the original four members, compares all captured bytes, strictly
loads the inspection manifest, reads it back, and requires the bundle to contain
exactly five members. The new manifest uses schema
`RFC3161-NONPROJECT-PROBE-REQUEST-INSPECTION-v0.1` and outcome
`REQUEST_STRUCTURE_MATCHED_UNVALIDATED`. It records the request, preimage, challenge,
and preparation-manifest digests; the fixed TSA policy OID; a non-authoritative
local inspection timestamp; and these explicit negative declarations:

```text
rfc3161_transport_performed = false
response_inspection_performed = false
cryptographic_verification_performed = false
project_artifact_eligibility_assessed = false
fresh_random_generation_established = false
nonproject_origin_established = false
```

The inspection also repeats `claimed_probe_scope` and binds the complete-file
implementation digest. These fields describe the command's implemented operation
and declared result; they are not independently authenticated observations of all
host, process, filesystem-backend, or network activity.
`inspection_manifest_body_sha256` is another public consistency hash, with the
same non-authentication boundary as the preparation self-hash.

Inspection is deliberately one-shot. A second invocation fails because
`inspect_request_manifest.json` already exists, and the utility never overwrites a
generation or inspection artifact. It also does not provide a command for loading
or validating a completed five-member bundle.

## Filesystem and failure semantics

The utility opens the POSIX root once, walks every parent component with
`O_DIRECTORY | O_NOFOLLOW`, retains the complete descriptor chain, and opens one
fixed bundle dirfd. Directory creation, member `open`, `scandir`, `stat`, cleanup
`unlink`, and directory `fsync` operations are relative to held descriptors. It
compares each held directory's device/inode identity with the name binding in its
held parent before and after material operations. A concurrent parent-directory or
bundle-directory rename/replacement therefore fails closed rather than redirecting
member access.

All writes use exclusive creation, complete-write loops, file `fsync`, and fixed
bundle-dirfd `fsync`. Existing artifact names are never overwritten. Reads use
`O_NOFOLLOW`, reject non-regular members and files with more than one filesystem
link, enforce byte caps, and compare the held file identity, size, modification
time, change time, and directory name binding before and after reading.

The utility enforces exact mode `0700` on the bundle directory and `0600` on every
retained file. Windows and other non-POSIX platforms are rejected; no Windows ACL
or cross-platform permission equivalence is claimed. The request-structure result
also does not establish properties of a remote filesystem server, storage device,
hypervisor, kernel, or same-privilege process.

Directory creation and publication of the four preparation members are not a
transactional filesystem commit. If a command fails after creating a directory or
some members, a partial directory may remain. Treat it as failed diagnostic
material; do not repair it in place or reuse its path for another generation.

## What the inspection does not verify

The use of SHA-256 for request construction and byte-consistency checks is not
timestamp cryptographic validation. In particular, neither command verifies:

- an RFC 3161 `TimeStampResp`, PKI status, TSTInfo, request nonce echo, or token
  generation time;
- a CMS signature, signed attributes, ESSCertIDv2, or signer identity;
- a certificate signature, unique certificate path, EKU, KU, policy, validity
  interval, trust anchor, or provider rotation;
- a CRL signature, issuer role, freshness interval, CRL number, scope, or
  revocation state;
- the GlobalSign endpoint's availability, routing, transport, or present behavior;
  or
- runtime identity, host network activity, project provenance, plan/corpus role,
  or temporal precedence over an acquisition event.

The dedicated-R45 certificate-path, dynamic signer, inert auxiliary certificates,
and two-CRL rules in
`docs/audits/fh1_rfc3161_v02_dedicated_r45_path_threat_model_2026-09-08.md` belong
to a future response-validation boundary. They are intentionally absent from this
request-only utility. A separate bounded acquisition stage and a fail-closed
cryptographic validator are required before any exact retained subject digest can
be described as covered by a validated timestamp token.

## Test coverage and independent checks

The directed test module is
`tests/scripts/test_probe_rfc3161_nonproject_capability_v01.py`. It checks the
exact request round trip against a fixed independent hex fixture; strict DER
negative cases; zero-leading nonce resampling and malformed API output; challenge,
request, manifest, and post-inspection-publication tampering; public-self-hash
semantic-promotion attempts; strict inspection-manifest loading; non-overwrite and
exact-member behavior; absence of transport/process imports and an execution
command; canonical nonce/time/JSON rules; implementation identity; POSIX modes,
hardlinks, normalized `OSError` messages, and exact public argument types; isolated
CLI behavior with hostile `PYTHONPATH`/`sitecustomize`; every missing isolation
flag and a relative script path; and concurrent parent/bundle directory rebinding
at deterministic barriers.

Run the complete suite on a POSIX host from the repository root with a Python
environment that already contains pytest:

```sh
PROBE_TEST_ROOT=$(pwd -P)
PYTHONPATH="$PROBE_TEST_ROOT" python3 -B -m pytest -q -p no:cacheprovider --basetemp /tmp/fh1-rfc3161-probe-pytest tests/scripts/test_probe_rfc3161_nonproject_capability_v01.py
```

The pytest process itself need not be the formal probe CLI. The directed test
spawns the formal `prepare` and `inspect-request` commands with `-I -S -B` and the
absolute script path, and separately proves that the other invocation shapes fail.
On a non-POSIX host, only pure DER/static checks and the required CLI-rejection
case run; POSIX filesystem cases are skipped rather than emulated.

The tests confirm implementation-level structural behavior. They do not turn a
probe bundle into scientific evidence or an externally authenticated record.
