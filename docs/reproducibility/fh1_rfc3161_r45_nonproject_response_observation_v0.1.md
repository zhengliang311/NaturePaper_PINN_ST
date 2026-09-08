# FH1 RFC 3161 R45 non-project response observation v0.1

## Purpose and hard boundary

This record documents one bounded GlobalSign R45 timestamp-service capability
observation. The challenge domain and retained manifest permanently classify it
as non-project material. It cannot be promoted into an FH1 anchor transaction,
used to establish a publication-plan time, or support a scientific statement.

The useful result is narrower: the current service returned bytes whose
unvalidated structure can exercise the next dedicated-R45 semantic parser and
adversarial tests. HTTP transport and HTTP metadata confer no authenticity.

## Acquisition design

The standalone standard-library collector fixes all transport and request
choices in source:

- endpoint `http://timestamp.globalsign.com/tsa/r45standard`;
- one source-level POST path, with no application retry or redirect path and no
  proxy-discovery API;
- explicit `Host`, `Accept`, `Content-Type`, `Accept-Encoding`, `User-Agent`,
  `Content-Length`, and `Connection` fields;
- SHA-256 message imprint, R45 CodeSign policy OID, a 16-octet positive nonce,
  `certReq=TRUE`, and no request extensions;
- a 256 KiB response-entity cap and 64 KiB canonical parsed-header cap;
- a fresh absolute directory and no overwrite of an existing generation;
- all project, validation, scientific, publication, time-authority, and
  cross-machine-pooling states denied.

The execution used `python -I -S -B` on the CPU2 Windows host. The uploaded
source hash was checked before execution. The destination directory was checked
absent before the command. The collector performed no automatic retry; the
single invocation returned HTTP 200.

## Executed-source limitations

The exact executed source is retained beside the response. Independent review
after the observation identified three limitations, all recorded rather than
retroactively hidden:

1. The 30-second mechanism was a cooperative deadline around blocking standard
   library operations, not a process-level wall-clock kill. DNS resolution and
   address-level connection attempts were not hard bounded or counted.
2. The retained header document contains parsed `http.client` fields, not raw
   wire-header bytes.
3. The executed version published directly to exclusive final names. It did not
   yet isolate a possible partial write behind an atomic publication name or
   enumerate retained members in a failure manifest.

The maintained v0.2 collector
`scripts/acquire_rfc3161_nonproject_r45_response_v02.py` now labels cooperative
timing and parsed-header semantics explicitly. It also writes through a binary,
same-directory temporary file, synchronizes it, creates the final name by
exclusive hard link, rereads the bytes, and records a bounded failure
inventory. This hardening deliberately changes the schema, request-domain, and
maintained-source hash; the fixture therefore retains the exact v0.1 source used
for the observation.

Neither version proves Windows path identity, ACL sufficiency, reparse-point
absence, directory-entry durability, random-source provenance, or exclusion of
a same-privilege mutator. Missing a complete success manifest remains a hard
failure for any future consumer.

## Retained artifact inventory

| Artifact | Octets | SHA-256 |
| --- | ---: | --- |
| executed collector source | 20,459 | `2fc5683124d66cf4efa4fa50ea12a1fbe61ac398b6f5489c9d776f92f7a1ca48` |
| acquisition manifest | 3,200 | `2e90ed72d6ab1b63db3ecacf6a70ad473fe1afe728c2cb86052c4cd9cba52b74` |
| challenge | 32 | `27aa2d99fe57326fbed03c2fbbbe0f45c2fc46cf614807994f8dc2760593e326` |
| message-imprint preimage | 85 | `8ff6f77ddb2c881dee63e8d7a9f4e4f8afd69e521b9a7f22c72127c3a1bbf8bc` |
| timestamp request | 90 | `cd60b51763551588910544eb1dfb26cb5e87d81763adee1e9ad908159d8673ea` |
| parsed header observation | 308 | `bdbed056027522ad97401aa1438e5746cf445eed8aefd6c9bd96f90e4aba2556` |
| timestamp response | 7,668 | `2eee1c60f21f3b40b6195b23807375d38f1b6ec1232a32d399c8fb534e2c8371` |

The manifest and header observation replay as canonical JSON. All file hashes
and lengths are checked offline. The manifest has no body self-hash because the
executed source predates that hardening; the repository checksum inventory and
fixture replay bind its exact bytes without altering it.

## Unvalidated offline semantic observation

Independent request rebuilding produces the exact retained 90-byte DER file.
The retained preimage hash and nonce equal the values observed by the bounded
response semantic parser. That parser reports:

- PKI status 0, one timestamp token and one SignerInfo;
- TSTInfo version 1, the requested R45 policy and SHA-256 imprint algorithm,
  `genTime` `2026-09-08T01:01:11Z`, 1,000,000-microsecond accuracy,
  `ordering=FALSE`, one TSA directory name, and no TSTInfo extensions;
- SHA-384 CMS digest selection, four expected signed-attribute OIDs, a
  384-octet signature field, and no embedded CRL;
- four embedded certificates with SHA-256 values for the dynamic signer,
  offline R45 CA, inert R45-by-R6 cross certificate, and inert R6 root.

Three embedded fixed-certificate hashes are byte-identical to the dedicated R45
provider-material fixture. The candidate signer bytes describe
`Globalsign R45 TSA for CodeSign 202510`, issued by the fixed offline R45 CA,
with the extension shape anticipated by the configured provider profile. A
second offline decoder observed RSA-3072 with exponent 65537, a 16-octet
positive serial, SHA384-with-RSA, the expected issuer name and AKI/SKI relation,
eight expected extension OIDs, three expected critical extension OIDs,
digital-signature-only key usage, timestamping-only EKU, `CA=FALSE`, both
expected certificate-policy OIDs, and the expected AIA and CRL-distribution
URIs. These remain descriptions of untrusted certificate bytes.

These facts are parser observations over untrusted bytes. They do not verify the
CMS signature, ESS binding, certificate signatures, dedicated self-signed R45
root path, certificate intervals, CRLs, revocation, authoritative time, runtime
identity, or a validation report. Consequently, the configured profile's
empirical-confirmation field remains false and no authorization state changes.
Moreover, the request imprint covers the permanent non-project
domain-plus-challenge preimage, not a configured request-envelope canonical
file. It therefore cannot satisfy the configured profile's project request
semantics even if every future cryptographic check on these bytes were to pass.

## Permitted downstream use

The fixture may be used only as an unvalidated regression and adversarial-test
input while implementing the fresh R45 semantic/CMS/path validator. It must not
be accepted by a production report factory. A future project transaction needs
a newly authorized request envelope, exact current policy/profile bindings,
fresh request and response bytes, both bounded CRL acquisitions, runtime
identity bracketing, and fully offline validation against the dedicated
self-signed R45 root.
