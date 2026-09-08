# F-H1 RFC 3161 dedicated-R45 response semantic snapshot v0.3

> Internal reproducibility record only; not submission material. Version,
> profile, replay, seal and denial-state terminology in this document must not
> enter a Nature-family manuscript or Supplementary Information.

## Scope

Version 0.3 is a bounded, offline parser for one exact RFC 3161
`TimeStampResp`. It accepts only a factory-issued dedicated-R45 configured
provider profile v0.4 and the complete canonical bytes of that same profile.
It emits an immutable `UNVALIDATED` semantic snapshot and retains the exact
response, CMS ContentInfo, TSTInfo, signed-attribute signature input, signature
octets and embedded certificates required by a later diagnostic stage.

The snapshot binds the v0.4 profile, its v0.3 predecessor, the provider-material
observation and every retained provider artifact. Profile and material state is
replayed before issuance, after parsing and whenever a public snapshot property
is read. A v0.3 configured profile, subclass, caller-declared certificate role,
caller-declared parsed value or replacement verification byte string is not an
admissible input.

## Module-owned dynamic-certificate semantics

The response-controlled dynamic certificate path does not import or call the
high-level `cryptography.x509` decoder. The complete Certificate and embedded
PKCS#1 public key are parsed as strict DER with bounded depth, node and byte
counts. Serial number, issuer and subject Names, validity encodings, RSA modulus
and exponent, extension criticality and extension values are derived directly
from those exact bytes. RSA modulus size is the integer bit length and the
public exponent must equal the configured value; no `public_key()` or
`public_numbers()` operation participates in acceptance.

All eight registered dynamic-leaf extensions have module-owned typed parsers:

- BasicConstraints is the exact empty sequence representing `CA=FALSE`;
- KeyUsage is the exact digital-signature-only bit string;
- ExtendedKeyUsage contains only the timestamping OID;
- SubjectKeyIdentifier is one 20-octet OCTET STRING;
- AuthorityKeyIdentifier contains only a primitive keyIdentifier and equals the
  exact Offline R45 CA SubjectKeyIdentifier;
- CertificatePolicies contains unique configured policy identifiers;
- AuthorityInformationAccess contains the exact unique OCSP and CA-issuers URI
  entries; and
- CRLDistributionPoints contains one full-name URI and no relative name,
  reasons or CRL issuer.

The outer extension sequence independently rejects duplicate OIDs, an explicit
default `critical=FALSE`, a changed exact OID set or changed critical-extension
set. Every extnValue must be exactly one strict-DER object.

Certificate-policy qualifiers have an explicit acceptance domain. CPS pointers
must be bounded ASCII HTTP(S) URIs. UserNotice values must follow the RFC 5280
NoticeReference and DisplayText shapes, with supported IA5String,
VisibleString, UTF8String and BMPString choices. Any other qualifier OID,
duplicate qualifier, malformed text or malformed qualifier structure is
rejected. Qualifiers are retained as untrusted semantics and do not grant policy
or certificate validity.

## Preserved configured response boundary

The v0.2 response constraints remain active: one granted response, one token,
SignedData v3, one SHA-384 digest algorithm, one SignerInfo, exact signed
attributes, message-digest equality over the retained TSTInfo, no unsigned
attributes, no embedded CRLs, configured R45 policy, SHA-256 message imprint,
an exactly 16-octet positive nonce magnitude, configured accuracy bounds,
absent default ordering, one TSA directoryName and no TSTInfo extensions.

The dynamic leaf is selected jointly by CMS SID and ESSCertIDv2 identity. Its
TSA Name, issuer, subject, validity encoding, RSA profile and eight extension
profiles are checked without pinning a permanent rotating-leaf DER hash. The
configured two-certificate and four-certificate role sets remain the only
admissible sets; the optional R45-by-R6 and R6 pair remains all-or-none and
inert.

## Permanent non-authority boundary

This module contains no signature verification, certificate-path construction,
CRL interpretation, revocation decision, clock capture, temporal-validity
decision or project request comparison. A changed certificate signatureValue or
CMS signature can therefore remain structurally admissible when all bound
semantic bytes are updated consistently. That behavior demonstrates separation
of stages; it is not evidence of validity.

Every CMS/certificate validation, path, revocation, present-freshness,
initial-validation-time, runtime-identity, project-preimage, report,
external-anchor, authorization, research-execution, scientific-claim,
machine-equivalence and cross-machine-pooling state remains exactly false. The
permanently non-project fixture cannot become a project artifact, `VALID` or
project-level `REJECTED` at this layer.

The v0.4 profile and its provider-material predecessor still replay their own
declared implementations. Consequently, removal of the response-controlled
high-level X.509 decoder is not a claim that the complete upstream dependency
chain is independent of `cryptography` or equivalent across machines.

## Structural verification

The final focused suite contains 53 passing tests. It covers the real
four-certificate fixture, the two-certificate form, all 24 certificate orders,
joint SID/ESS selection in the certificate-hash, issuer and serial dimensions,
exact binary retention, replay and tamper resistance, positive-nonce DER and
1/15/16/17-octet magnitude boundaries, changed unverified signatures, strict
PKCS#1 DER, duplicate extensions, each of the eight typed extension parsers,
explicit certificate-policy qualifier support and rejection, BMPString
surrogate rejection, exact v0.4-only input, and every denial state through an
independently frozen expected set. Static source inspection also rejects any
high-level X.509, public-key-number or signature-verification call in this
module.
