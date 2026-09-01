# GlobalSign RFC 3161 offline canary fixture

These files are public-protocol test evidence captured on 2026-09-01 from a request
over a fixed non-project SHA-256 canary digest. They contain no traffic data, source
query, access credential, project plan, unpublished result, or personal data.

Files:

- `historical_request.tsq`: exact historical RFC 3161 `TimeStampReq` DER bytes;
- `timestamp_response.tsr`: exact RFC 3161 `TimeStampResp` bytes;
- `timestamp_token_signer.der`, `signer_issuer.der`, `timestamping_root.der`, and
  `trust_anchor.der`: the embedded public certificates, normalized to strict DER and
  stored in the policy's semantic path order;
- `signer_issuer.crl`: CRL issued by the signer certificate's issuer;
- `intermediate_issuer.crl`: CRL issued by the next timestamping CA; and
- `timestamp_root_issuer.crl`: CRL issued by the pinned R6 trust anchor.

The `TimeStampResp` already contains the CMS token; no separately extracted CMS-token
file belongs to the retained fixture set. The response uses the same registered
GlobalSign R45 hierarchy as the v0.1 policy, but
`historical_request.tsq` omits `reqPolicy` and has an eight-byte nonce. It is
therefore not a positive fixture for the project's exact 16-octet, explicit-policy
`TimeStampReq` profile.

This fixture is limited to structural parsing/retention and is a permanent negative
case for project-anchor validation. The historical request/response transaction and
any bundle that substitutes a separately generated strict request must never issue
`VALID`. If a structural bundle records `evidence_collected_at`, that value is
non-authoritative collector metadata: it cannot prove request transmission,
response receipt, token generation time, certificate validity, CRL freshness, or
temporal precedence.
