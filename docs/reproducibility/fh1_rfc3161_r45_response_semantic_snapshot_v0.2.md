# F-H1 RFC 3161 dedicated-R45 response semantic snapshot v0.2

## Scope

This component replays exact RFC 3161 response bytes against the exact
dedicated-R45 configured provider profile v0.3 and emits a factory-issued,
canonical `UNVALIDATED` semantic snapshot. It is an offline parsing and byte-
retention layer, not a timestamp validator.

The only public construction path accepts:

1. one exact `TimeStampResp` byte string;
2. one factory-issued configured provider profile v0.3; and
3. the complete canonical bytes of that same profile.

Callers cannot provide a leaf-certificate role, expected certificate hash,
parsed field, CMS signature, signed-attribute input, validation outcome, or
authority flag.

## Configured semantic checks

The outer response and CMS containers are parsed with the bounded BER reader
already exercised by the v0.1 structural layer. `TSTInfo`, every embedded
certificate, CMS signed attributes, and the dynamic leaf certificate fields are
required to be strict DER. The active resource caps are inherited and checked
against the exact configured profile:

- response: 256 KiB;
- `TSTInfo`: 16 KiB;
- BER depth and node count: 32 and 4,096;
- certificates: four total, 64 KiB each and 256 KiB aggregate;
- signature: 8 KiB; and
- certificate serial magnitude: 32 octets.

The parser requires one granted response, one token, SignedData v3, one
SHA-384 digest algorithm, one SignerInfo, the exact four signed attributes,
SHA-384 message-digest equality over the retained `TSTInfo`, no unsigned
attributes, no embedded CRLs, the configured R45 policy, SHA-256 message
imprint, an exactly 16-octet positive nonce magnitude, configured accuracy
bounds, absent default ordering, one TSA directoryName, and no `TSTInfo`
extensions. The nonce-length check is a response-shape constraint only;
request/response nonce equality remains deliberately unevaluated at this
layer.

## Dynamic signer and certificate roles

The dynamic timestamp-token signer is not pinned to one permanent DER hash. It
must instead be selected uniquely by the conjunction of:

- SignerInfo issuer and serial;
- ESSCertIDv2 certificate SHA-256;
- ESS issuer and serial; and
- one exact embedded certificate.

The selected leaf then must have the configured issuer Name, AKI/SKI link,
three single-valued PrintableString subject RDNs, RSA-3072 through RSA-4096 with
exponent 65537, SHA384-with-RSA AlgorithmIdentifiers with explicit NULL,
positive bounded serial, canonical validity encodings, `CA=FALSE`, digital-
signature-only key usage, timestamping-only EKU, the exact two policy OIDs,
exact SKI/AKI shapes, exact AIA and CRL-distribution locations, eight exact
extension OIDs, and three exact critical extension OIDs. The embedded PKCS#1
`RSAPublicKey` and every registered extension value are independently reparsed
as one strict-DER object. The RSA modulus and exponent are compared with the
high-level decoder, and raw DER is checked in addition to that decoder for the
key-usage, EKU, and BasicConstraints shapes. Duplicate extensions and
unsupported GeneralName forms are normalized to this component's bounded
domain error rather than escaping from lazy X.509 decoding. The `TSTInfo` TSA
Name must equal the selected leaf subject as complete Name DER, not merely as
formatted text.

The embedded certificate set is unordered and admits exactly two role sets:

```text
{dynamic signer, exact Offline R45 Timestamping CA 2025}
```

or:

```text
{dynamic signer, exact Offline R45 Timestamping CA 2025,
 exact inert R45-by-R6 cross-certificate, exact inert R6 root}
```

The auxiliary pair is all-or-none and inert. The dedicated self-signed R45
root is provider material for later path validation and is deliberately not an
admissible embedded token certificate.

## Exact downstream material

The snapshot retains and replays, without accepting caller replacements:

- the complete response;
- the complete CMS ContentInfo BER;
- the exact `TSTInfo` DER;
- the complete DER SET OF encoding used as the signed-attribute signature
  input;
- the CMS signature OCTET STRING content; and
- every actually present certificate, exposed by its deterministic role.

Only lengths, SHA-256 identities, parsed semantics, limitations, and denial
states appear in canonical JSON. Raw binary material remains in the sealed
factory object. The profile, provider-material files, response, derived parts,
and canonical record are replayed when any public property is accessed.

## Permanent non-authority boundary

This layer contains no signature-verification call. In particular, a test leaf
whose certificate signatureValue is changed, with the ESS hash changed to
identify those new untrusted bytes, remains admissible at this layer when all
configured semantic fields are unchanged. The later certificate-signature
stage must reject it.

All request matching, CMS and certificate signature validation, certificate
path trust, CRL currentness, revocation, temporal validity, external time,
external-anchor validity, report issuance, research authorization, scientific
claims, machine equivalence, and cross-machine pooling states remain false.
The snapshot never returns `VALID`.

The current regression fixture is permanently non-project material. Its
message imprint covers the non-project acquisition domain and random challenge,
not a configured project request-envelope canonical file. No later successful
signature or path diagnostic can promote it to project anchor evidence.
