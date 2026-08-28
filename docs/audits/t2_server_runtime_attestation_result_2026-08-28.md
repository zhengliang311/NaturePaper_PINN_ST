# T2 server runtime attestation result (2026-08-28)

## Scope and evidence boundary

This non-submittable reproducibility record concerns the frozen SUMO runtime
for urban road-traffic simulation. It contains no server endpoint, account,
credential, private filesystem root, or host name. The retained raw receipts,
deployment bundle, policy binding, session records, and append-only sequence
ledger remain in operator-private storage outside the repository.

The authoritative capture is bound to source commit
`f0259951ba95c5ac40a0252af64a775b854e9cfa` and runtime-lock identity:

- artifact byte count: `15089`;
- artifact SHA-256:
  `ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb`;
- payload SHA-256:
  `dfb09040cfc78642faf34c23e17f232ee773ad7f15b5a6ae9691902f665845b4`.

The deployment-manifest SHA-256 is
`91019df721403925a91e72782905cb2e995e99eae3eb41a78bb1be9ddee08c60`,
the policy-binding SHA-256 is
`7337fa91667135fa75613eceb5422061a253d25d97c4f8112252f6fa0d1fa21f`,
and the retained run identifier is
`rta-20260828T031935Z-f0259951ba95-6367f44dc40fc3563f5848fc`.

## Sequence continuity and excluded attempt

The earlier failed cached-grammar run permanently consumed capture sequences
1--3. The authoritative corrected run appended sequences 4--6 to the same
persistent external ledger; all six reservation files remain present and no
sequence or capture identifier was overwritten.

An otherwise successful diagnostic capture created under a newly initialized
state root also numbered its reservations 1--3. Because those values duplicated
the already consumed global sequence range, that run is excluded from the
authoritative evidence set. Its files remain preserved as historical evidence,
but none of its receipts or aggregate result is used below.

## Independently reverified receipts

Each retained receipt was re-read as raw bytes by the isolated production
verifier after the operator completed. The local XSD compiler probe produced a
nonempty, bounded, well-formed `net` document with exact `Success.\n` stdout and
empty stderr.

| Runtime role | Sequence | Receipt bytes | Receipt SHA-256 | Network bytes | SV01--SV04 |
| --- | ---: | ---: | --- | ---: | --- |
| isolated SUMO 1.25 reference | 4 | 108116 | `1d704412a6d48217c8408322f9cffd47fc1446d13502279bd87470da07891f4a` | 1882 | PASS / PASS / PASS / PASS |
| system SUMO 1.18 compatibility | 5 | 105897 | `5c9a92bc43a0d16c18f13ac07cea3943c8ec350df36f7fbbdd92adf144383e9c` | 1857 | PASS / PASS / PASS / PASS |
| isolated SUMO 1.25 cross-host candidate | 6 | 108461 | `f0d557529ac5c8cf44fe56a04f67209dc197a3f58ce34517ac02d88523d2869a` | 1882 | PASS / PASS / PASS / PASS |

The narrow cross-host aggregate `T2-RUNTIME-SV05` is PASS for
`SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY`. It does not claim complete runtime
byte identity and is not an authorization capability.

## Traffic-safety result and next boundary

All three verified receipts record:

- `netconvert_schema_probe_only=true`;
- `simulation_step_called=false`;
- `sumo_traffic_process_started=false`; and
- `traci_imported_in_collector_process=false`.

The operator result independently records `traffic_process_started=false` and
`research_authorized=false`. These receipts close the frozen runtime identity
and local-XSD resolution checks only. They do not authorize a first traffic
simulation step. The next admissible work is the server-only TLS-SV01
traffic-light state readback and DB-SV01 frozen demand/route loading
micro-validation under the paired-run authority.
