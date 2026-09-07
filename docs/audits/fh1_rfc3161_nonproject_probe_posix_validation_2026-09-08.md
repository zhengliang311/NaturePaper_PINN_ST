# F-H1 RFC 3161 non-project probe POSIX validation — 2026-09-08

> **Internal audit and reproducibility record — not submission material.** This
> file records a software-contract smoke test. Its identifiers, qualification
> states, invocation controls, hashes, and cleanup diagnostics must not appear in
> a Nature-family manuscript, Methods narrative, figures, tables, or
> Supplementary Information.

## Audit decision

The fixed probe implementation and its directed tests passed the available
Windows negative/pure-function checks and a complete POSIX test run on GPU1. A
separate explicit POSIX invocation also created and inspected one five-member
request-only bundle under the required isolated interpreter flags.

This establishes only the tested software's request-construction and structural
replay behavior on the recorded machine/runtime. The sample did not contact a
timestamp authority, perform HTTP or RFC 3161 transport, accept or inspect a
`TimeStampResp`, validate CMS or PKI material, run an urban road-traffic
simulation, train or evaluate a PINN, or process any project research artifact.
It is not a formal external time anchor and supplies no scientific evidence.

## Frozen implementation identities

The runs used these exact complete-file SHA-256 identities:

| Object | SHA-256 |
|---|---|
| `scripts/probe_rfc3161_nonproject_capability_v01.py` | `ace4f3cb9e7425decf174d105c2ad191ad09ef95d60e96c6711655b5870c4022` |
| `tests/scripts/test_probe_rfc3161_nonproject_capability_v01.py` | `5081df3f83160eff14b5bed29277e72c67d1c53dbbd9fdc788da6c8d16516128` |

The GPU1 interpreter identity was:

| Property | Recorded value |
|---|---|
| Kernel | `Linux 5.4.0-150-generic x86_64` |
| Python executable | `/home/erzhu419/mine_code/venvs/acfqp-v180r18/bin/python3.11` |
| Python version | `3.11.13` |
| Python executable SHA-256 | `ef3a2439524dde37f3e9a45fb4504396d571ce8f7abfd2a368182334f7534bf6` |
| pytest version | `8.4.2` |

These runtime observations bind this audit run only. They do not make results
from different machines interchangeable and do not attest the host, kernel,
filesystem server, hypervisor, or same-privilege process.

## Directed test results

The local Windows run exercised pure DER/static behavior and the mandatory
non-POSIX CLI rejection branch:

```text
19 passed, 21 skipped
```

The 21 skipped cases require POSIX directory-descriptor and permission semantics;
they were not emulated on Windows. The complete GPU1 POSIX run produced:

```text
39 passed, 1 skipped
```

The one GPU1 skip is the non-POSIX-only CLI rejection case. The POSIX run included
strict DER positive and negative cases, exact member and canonical-manifest
checks, isolation-flag failures, hostile `PYTHONPATH`/`sitecustomize` rejection,
hardlink and permission checks, post-publication replay, and concurrent parent and
bundle directory rebinding barriers.

## Explicit isolated CLI smoke test

The probe was invoked with the exact required interpreter controls:

```text
/home/erzhu419/mine_code/venvs/acfqp-v180r18/bin/python3.11 -I -S -B <absolute-script> prepare --bundle-dir <fresh-absolute-bundle>
/home/erzhu419/mine_code/venvs/acfqp-v180r18/bin/python3.11 -I -S -B <absolute-script> inspect-request --bundle-dir <same-absolute-bundle>
```

Both commands returned successfully. The generated `timestamp_request.tsq` was
exactly 90 bytes. The terminal structural outcome was exactly:

```text
REQUEST_STRUCTURE_MATCHED_UNVALIDATED
```

The bundle directory had exact POSIX mode `0700`, and all five retained files had
exact mode `0600`. The inspection manifest fixed the following negative or
non-establishment fields:

```text
rfc3161_transport_performed = false
response_inspection_performed = false
cryptographic_verification_performed = false
project_artifact_eligibility_assessed = false
fresh_random_generation_established = false
nonproject_origin_established = false
```

It also recorded
`claimed_probe_scope = "PERMANENT_NONPROJECT_CAPABILITY_ONLY"`. The word
`claimed` is material: neither the scope label nor the public hashes independently
prove the real-world origin or later use of the bytes.

## Five-member sample record

The explicit smoke-test bundle produced these complete-file/member SHA-256
digests:

| Member | SHA-256 |
|---|---|
| `challenge.bin` | `f7a60a4cca001bdbd2fdbcbcec606aa8a6909d6e1ea09f1e70e284fff7ffd763` |
| `message_imprint_preimage.bin` | `61c8cf741f323c9167c7c60f77e07761ab7eed5b5c8d0562d91c02148e9e8fc5` |
| `timestamp_request.tsq` | `f732e84e90025500e65f0a522d2fed2dfb2d90902619383c0e55c6f35f887fb7` |
| `prepare_manifest.json` (complete file) | `b4e6bef03220f390a5c5f3ce67be0c6d72c8d32365371117a8d1c0d5ad3b50b6` |
| `inspect_request_manifest.json` (complete file) | `e4ee12df1a7e8c1649d90830bc4019f729c6adb84f247e88b427d166cd2420ca` |

The manifests recorded these explicitly non-authoritative process-clock values:

```text
prepare: 2026-09-07T19:03:05.978750Z
inspect: 2026-09-07T19:03:06.173725Z
```

These values are local audit metadata, not trusted UTC, TSA generation time, or
proof of temporal precedence. Only prefixes were retained for the two public body
self-hashes, so this audit intentionally omits them rather than presenting
incomplete prefixes as full SHA-256 values. Even complete public self-hashes would
show internal consistency only: a party able to replace the files can recompute
them.

The sample is a structure smoke test. Calls to `secrets.token_bytes`, the retained
challenge, the domain-separation label, and matching self-hashes do not provide
third-party proof of entropy quality, random freshness, non-project origin,
custody, or immutability.

## Cleanup and anomalous empty-directory record

The intended remote POSIX test roots and the local Windows pytest temporary root
were removed after the runs. Remote recursive cleanup was restricted to a
resolved, run-specific temporary root; local cleanup likewise resolved and checked
the test-specific path before removal. No retained project artifact was deleted.

An earlier PowerShell quoting error caused four empty directories to be created in
`/home/erzhu419`. The shell diagnostic escaped displays were, in order:

```text
\;
\\
printf
%s\n
```

These strings are recorded only as **shell diagnostic escaped display**, not as a
claim about otherwise unobserved raw filename bytes. Before deletion, each exact
target was verified to be an empty ordinary directory and not a symbolic link.
Only those four verified empty directories were removed; no user file or non-empty
directory was touched.

## Qualification boundary

The successful tests authorize no state above
`REQUEST_STRUCTURE_MATCHED_UNVALIDATED`. In particular, this audit does not prove:

- that a TSA received or answered the request;
- that HTTP routing, endpoint identity, CMS signatures, certificate paths, CRLs,
  revocation, token policy, nonce echo, `genTime`, or accuracy are valid;
- that the API-returned challenge or nonce was fresh, unpredictable, or generated
  on the recorded host;
- that the retained bytes have a third-party-authenticated non-project origin;
- that any road-traffic acquisition plan or corpus existed at a particular time;
  or
- that any urban traffic-signal-control, extreme-event resilience, simulation, or
  PINN result is correct.

A separately bounded RFC 3161 evidence-acquisition stage and a fail-closed
cryptographic validator remain mandatory before an exact project subject digest
can be considered for an external-time-anchor result.
