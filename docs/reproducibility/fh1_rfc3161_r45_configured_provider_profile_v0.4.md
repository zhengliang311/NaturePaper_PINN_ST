# F-H1 RFC 3161 dedicated-R45 configured provider profile v0.4

> Internal reproducibility record only; not submission material. Version names,
> profile states, validation predicates and audit terminology in this document
> must not enter a Nature-family manuscript or Supplementary Information.

## Scope

Version 0.4 is a non-authorizing successor wrapper around the complete canonical
v0.3 configured-provider profile. It does not replace or copy the fixed
certificate and CRL configuration. Instead, it seals the exact v0.3 file, its
provider-material observation and every retained provider artifact, then adds
only rules that were previously underspecified:

- provenance of `initial_validation_at`;
- rejection of a generation-time uncertainty interval extending beyond the
  initial validation instant;
- precedence of an authenticated revocation fact over stale or below-floor CRL
  diagnostics; and
- permanent exclusion of non-project request preimages from project anchors.

No network request, clock capture, RFC 3161 response processing, CMS or
certificate signature verification, path construction, revocation assessment,
report issuance or scientific authorization is implemented here.

## Opaque source/runtime closure boundary

The v0.2 base-profile factories label caller-designated source and runtime as
opaque byte strings. Those labels are retained for exact replay, but they do not
prove that the bytes are complete files, a complete dependency manifest, the
code currently executing, or the runtime currently executing. Consequently,
v0.4 explicitly overrides the inherited
`base_validator_source_and_runtime_complete_files_bound` value to `false`.

Separate immutable fields record that source completeness, runtime
completeness, executing-source correspondence, executing-runtime correspondence
and combined execution identity have not been established. A future validator
must bind a complete source/runtime manifest and independently establish its
correspondence to the executing process before validation. Opaque closure labels
confer no execution identity and may not support `VALID`, report issuance,
project anchoring or any scientific claim.

## Time boundary

`initial_validation_at` may only be captured internally by the PRE side of the
runtime-identity bracket, after all required evidence has been sealed and before
the first validity predicate. A caller-supplied timestamp is forbidden. The
instant is retained for replay and is explicitly not an external time authority.

For the closed interval

```text
G = [genTime - accuracy, genTime + accuracy]
```

the future validator must require:

```text
G.upper <= initial_validation_at
```

The comparison uses integer UTC microseconds, includes equality and has zero
additional future-skew tolerance. TSA accuracy is already represented in `G`;
it is not reused as an undocumented tolerance. A historical replay may reproduce
the retained historical assessment but may not claim current CRL freshness.

## Authenticated revocation facts

A negative fact is applicable only when **all** registered conditions hold. The
configured project request preimage must first be bound as part of authenticating
the project target identity; the exact issuer role, issuer Name DER, AKI/SKI
linkage, issuer signature and complete direct base-CRL scope must then be
authenticated. Unknown critical semantics, an indirect or delta CRL, incomplete
reason scope, role drift, a non-project request preimage or an invalid signature
cannot produce the project-level `REJECTED`; they produce `INDETERMINATE`.

Once applicability is established, presence of the mapped target serial produces
`REJECTED` even if that CRL is stale or below the registered CRLNumber floor.
Freshness and the floor are necessary for a positive non-revocation result; they
cannot erase an authenticated adverse fact. Revocation date and reason code are
not interpreted favorably. An authenticated negative fact also dominates a
missing or stale second CRL role, while every unresolved condition remains in
the retained diagnostics.

## Non-project boundary

A future project-level `VALID` or `REJECTED` requires the exact configured project
request-envelope preimage to be bound before the target identity is
authenticated. The retained GlobalSign R45 capability fixture covers a
permanent non-project domain-plus-challenge preimage. Any later technical PKI
finding about that fixture is diagnostic only: it cannot create a project target
or enter the project-level rejection precedence. Its project-preimage,
project-artifact, external-anchor, report, authorization, research-execution and
scientific-claim states remain false, and its only admissible overall project
outcome is `INDETERMINATE`.

## Factory and replay boundary

The implementation accepts only an exact factory-issued v0.3 profile and its
complete canonical bytes. It replays that predecessor before and after v0.4
derivation, retains immutable snapshots of all provider material, and seals the
complete dependency domain. Retained v0.4 bytes load only when they are exactly
reproduced from the same v0.3 object and material. Re-self-hashing a changed
policy, clock rule, revocation rule or authority state cannot create a valid v0.4
artifact.

`provider_configured` means only that static choices are complete. Every
operational, validation, report, project-artifact, scientific and cross-machine
pooling state remains false. In particular, neither opaque closure replay nor a
matching closure digest changes any source/runtime completeness or execution
identity state from false.
