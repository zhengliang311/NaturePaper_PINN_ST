# T2 SUMO server runtime lock protocol v0.1

## Scope and present decision

This protocol applies only to SUMO simulation of the road transportation
network. It has no computer-network, security-testing, or penetration-testing
scope.

The machine contract is
`configs/environments/t2_sumo_server_runtime_lock_v0.1.yaml`. The `.yaml` file
contains canonical JSON, which is a YAML 1.2 subset. Its current governance is
`DRAFT_NOT_RUN`, `HOLD`, and `research_authorized=false`. Every runtime gate is
`NOT_RUN`. Validation does not authorize a SUMO launch or a first traffic
step. The internal lock schema is
`T2-SUMO-SERVER-RUNTIME-LOCK-v0.1.1`.

## Frozen logical roles

| Role | Label | SUMO | Python | Purpose |
| --- | --- | --- | --- | --- |
| `GPU1_ISOLATED_SUMO_1_25_REFERENCE` | `GPU1` | 1.25.0 | 3.11.15 | reference |
| `GPU2_SYSTEM_SUMO_1_18_COMPATIBILITY` | `GPU2` | 1.18.0 | 3.12.3 | compatibility |
| `GPU2_ISOLATED_SUMO_1_25_CROSS_HOST_CANDIDATE` | `GPU2` | 1.25.0 | 3.12.3 | selected IDs |

All roles require Linux on `x86_64`, explicit `SUMO_HOME`, the matching
`SUMO_HOME/data/xsd` schema tree, `local` XML validation without a network
fallback, and an explicit tools-tree
prepend for importing `traci` and `sumolib`. Project-owned paths are expressed
through logical root labels. No account name, address, domain, credential, or
remote endpoint is stored. Logical roots require later server-side resolution;
they cannot redirect the repository contract or trust-root digest.

The isolated wheel's environment-specific top-level launcher is not an
authority object. The lock selects the executable under `sumo/bin/sumo`, plus
`netconvert`, `duarouter`, and the selected Python executable.

The 2026-08-28 source authority is a three-role server schema diagnostic, not a
runtime-gate result. It established that plain node/edge XML must use
`xml_validation_mode=local` and
`SUMO_HOME_DATA_XSD_LOCAL_ONLY_NO_NETWORK_FALLBACK`. The diagnostic and its
traffic-safety boundary are retained in
`docs/audits/t2_runtime_schema_probe_diagnosis_2026-08-28.md`.
The unchanged executable, source-tree, schema-tree, typemap-tree, platform,
and logical-path observations retain their original provenance in
`docs/audits/t2_remote_environment_probe_2026-08-27.md`; the schema diagnostic
links that earlier record explicitly and does not supersede it.

## Trust and API boundary

The verifier is `src/cascade_pinn/sumo/server_runtime_v05.py`. Its only exported
pair/initial-state-facing operation is
`verify_server_runtime_lock_bytes(raw: bytes)`. It accepts no path, expected
hash, status, or authorization argument. Verification requires exactly 15,089
canonical artifact bytes and the external artifact SHA-256:

`ec191cc22a50e6af7f28f92406479a908ead0934d7100abd454c4dbcf08a41eb`

The self-excluding payload SHA-256 is:

`dfb09040cfc78642faf34c23e17f232ee773ad7f15b5a6ae9691902f665845b4`

The parser rejects duplicate keys, floats, non-finite values, BOM/CR/TAB
bytes, noncanonical whitespace, non-NFC or surrogate strings, controls,
endpoint- or credential-like text, unsafe paths, wrong exact types, rewritten
status, and non-frozen registries. It also has fixed byte, nesting, node,
string, integer, tree-record, tree-path, and aggregate-size limits. Parser,
Unicode, memory, recursion, and overflow failures become
`ServerRuntimeLockError`.

Successful verification returns an immutable `VerifiedServerRuntimeLock`
receipt. Normal construction, assignment, shallow/deep copy, and serialization
are forbidden. The former module token construction route does not exist. The
receipt always reports `research_authorized=false`, `gate_decision=HOLD`, and
`is_authorization_capability=false`; its type must never be treated as a launch
capability.

Artifact, tree, path, role, gate, and cross-host registries each have an
independent frozen section root in addition to the complete payload root. This
freezes every `component_kind`, tree kind/suffix/count/size/hash, and role-path
`target_kind`/`target_id` mapping.

## Tree-summary algorithm

`T2-SOURCE-TREE-RECORDS-SHA256-v1` traverses regular files only. Directory and
file symlinks are forbidden, Python cache directories are excluded, and each
tree selects its declared suffix. Relative POSIX paths are ordered by UTF-8
bytes. NUL, CR, LF, backslash, controls, non-NFC text, traversal, duplicates,
and over-limit records are rejected.

Each record preimage is:

```text
relative_path_UTF8 + NUL + size_base10 + NUL + file_sha256_lowerhex + LF
```

The digest is SHA-256 over concatenated records. File count and total bytes are
also frozen. Tests use a hard-coded independent two-record known answer.

## Exact scope of the cross-host observation

`T2-RUNTIME-SV05` is scoped to
`SELECTED_ARTIFACT_AND_TREE_IDENTITY_ONLY`. The two isolated 1.25 candidates
currently reference the same selected SUMO, netconvert, and duarouter artifact
IDs and the same selected TraCI, sumolib, XSD, and typemap tree IDs.

This is not a claim that the complete runtimes are byte-identical. In
particular it does not yet close resolved executable paths, complete ELF bytes
at launch, interpreter realpaths, dynamic loaders, shared-library closure,
kernel/runtime ABI, or the effective `SUMO_HOME`, `PYTHONPATH`, `PATH`, and
library-search environment. The contract explicitly forbids that broader
claim until the required receipts exist.

## Server gates and future receipts

All five gates remain `NOT_RUN` and server-only:

- `T2-RUNTIME-SV01`: version, OS/architecture, logical path, and resolved
  realpath readback.
- `T2-RUNTIME-SV02`: selected ELF bytes, dynamic-loader identity, and complete
  dependency-hash closure.
- `T2-RUNTIME-SV03`: Python, TraCI, sumolib import origins and source-tree
  readback.
- `T2-RUNTIME-SV04`: effective environment, `SUMO_HOME`, schema resolution,
  and XML-validation readback.
- `T2-RUNTIME-SV05`: selected artifact/tree identity across the isolated
  candidates.

A future gate receipt must be run- and role-scoped and include the logical path
and resolved realpath, exact file byte count and SHA-256, executable/version
readback, Python import origins, tree summaries, relevant environment values in
redacted canonical form, schema resolution result, dynamic-loader and
shared-library records, capture process identity, capture sequence, and durable
close/fsync/readback evidence. Receipts must exist before any traffic process
or first traffic step and must be independently bound into each paired arm.
A prior read-only observation is not a gate PASS.

Changing `NOT_RUN` to `PASS`, changing `HOLD`, or rewriting authorization is a
hard failure under this version.

## Allowed use now

Consumers pass the exact retained artifact bytes to the verifier:

```python
from cascade_pinn.sumo.server_runtime_v05 import (
    verify_server_runtime_lock_bytes,
)

def consume_runtime_lock(raw: bytes) -> None:
    receipt = verify_server_runtime_lock_bytes(raw)
    assert receipt.gate_decision == "HOLD"
    assert receipt.research_authorized is False
    assert receipt.is_authorization_capability is False
```

The module imports neither SUMO nor TraCI and provides no process-launch API.

## Remaining limitation

This lock freezes selected candidate observations, not a completed execution
environment. Its diagnostic compiled only frozen toy road networks to validate
local XSD resolution; it has not run traffic, called `simulationStep`, or
passed a server gate. A later paired authority must
consume the raw contract bytes, verify them on site, bind the future durable
receipts from both arms, and remain fail-closed until all required gates carry
real evidence.
