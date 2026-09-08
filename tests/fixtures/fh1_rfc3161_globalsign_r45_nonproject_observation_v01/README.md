# GlobalSign R45 non-project response observation v0.1

This directory is a permanently non-project, unvalidated capability
observation. It is not project evidence, an external time anchor, a validation
result, or a scientific artifact. It must never be promoted into a project
transaction or cited as scientific evidence.

## Retained acquisition

On 2026-09-08, the retained collector source was copied to the CPU2 Windows
host, its SHA-256 was checked before execution, and it made one source-level
HTTP POST to the fixed
`http://timestamp.globalsign.com/tsa/r45standard` endpoint. The fresh output
directory did not exist before the command. The command reported HTTP 200 and
retained a 7,668-octet response.

The exact executed source is
`r45_nonproject_acquirer_2fc56831.py` (20,459 octets, SHA-256
`2fc5683124d66cf4efa4fa50ea12a1fbe61ac398b6f5489c9d776f92f7a1ca48`).
It is retained because the maintained collector was hardened after this
observation and therefore intentionally has different bytes.

The acquisition manifest is the unmodified canonical JSON emitted by that
executed source. Later fields were not retrofitted into it. In particular:

- its 30-second value was a cooperative deadline, not a process-level hard
  wall-clock limit; DNS and address-level connection attempts were not measured;
- `response_headers.json` contains `http.client` parsed header fields in order,
  not original HTTP wire-header octets;
- the executed collector used exclusive final-name writes but not the later
  temporary-file, hard-link publication and failure-inventory hardening;
- its wall-clock observation and the HTTP `Date` field are non-authoritative;
- Windows ACL, reparse-point, path identity, link count, entropy provenance,
  and resistance to a same-privilege process were not established.

These limitations do not alter the exact retained response entity bytes. They
prevent any stronger custody, timeout, or header-forensics claim.

## Offline byte replay

Offline tests independently rebuild the strict-DER request from the retained
challenge, domain separator, SHA-256 message imprint, policy OID, 16-octet
positive nonce, and `certReq=TRUE`. The rebuild is byte-identical to
`timestamp_request.tsq`. The response parser then observes, without
cryptographic verification:

- PKI status `granted`, policy `1.3.6.1.4.1.4146.2.3.2.2`, matching request
  imprint and nonce, `genTime` `2026-09-08T01:01:11Z`, accuracy 1,000,000
  microseconds, `ordering=FALSE`, a TSA directory name, and no TSTInfo
  extensions;
- one SignerInfo, four required signed-attribute OIDs, SHA-384 CMS digest
  selection, a 384-octet signature field, and four embedded certificates;
- a dynamic candidate signer with SHA-256
  `832ad72e523fdeac83fa4694bce7c6cc261764882866566588c8adca3a838551`,
  subject common name `Globalsign R45 TSA for CodeSign 202510`, and issuer
  `GlobalSign Offline R45 Timestamping CA 2025`;
- the embedded fixed offline CA, inert R45-by-R6 cross certificate, and inert R6
  root are byte-identical by SHA-256 to the dedicated provider-material
  fixture. The dedicated self-signed R45 root is correctly not embedded.

This is a structural observation only. The current response shape shows no
detected mismatch with the configured R45 candidate profile, but that profile's
`dynamic_response_profile_empirically_confirmed` state remains false. No CMS
signature, ESS signer selection, certificate signature or path, dedicated root,
revocation status, CRL coverage, certificate time interval, authoritative time,
runtime identity, or report was validated.

## Exact primary hashes

- acquisition manifest:
  `2e90ed72d6ab1b63db3ecacf6a70ad473fe1afe728c2cb86052c4cd9cba52b74`
- challenge:
  `27aa2d99fe57326fbed03c2fbbbe0f45c2fc46cf614807994f8dc2760593e326`
- preimage:
  `8ff6f77ddb2c881dee63e8d7a9f4e4f8afd69e521b9a7f22c72127c3a1bbf8bc`
- request:
  `cd60b51763551588910544eb1dfb26cb5e87d81763adee1e9ad908159d8673ea`
- parsed header observation:
  `bdbed056027522ad97401aa1438e5746cf445eed8aefd6c9bd96f90e4aba2556`
- response:
  `2eee1c60f21f3b40b6195b23807375d38f1b6ec1232a32d399c8fb534e2c8371`
