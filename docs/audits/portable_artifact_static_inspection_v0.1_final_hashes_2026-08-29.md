# Phase A0 static archive inspection final hash checklist

> INTERNAL REPRODUCIBILITY/AUDIT RECORD — NOT A MANUSCRIPT OR SUPPLEMENTARY-MATERIAL FILE.

Recorded on 2026-08-29 after the synthetic-only local verification run. No remote host,
network download, real 39-artifact bundle, archive extraction, artifact execution, SUMO run,
or PINN run was used.

## Frozen component bytes

| Component | Bytes | SHA-256 |
|---|---:|---|
| `configs/environments/portable_artifact_static_inspection_contract_v0.1.json` | 4,704 | `c212d5228a6dbf7e448d7e0b786aa79bfeaa71bff59b063fa5d40ce6eefe9a36` |
| `scripts/remote/inspect_portable_artifact_archives_v01.py` | 82,283 | `aed3e1efc2644d341d3751a60194b8cde7c522a44af355c88228edf8f7ebbd05` |
| `scripts/remote/verify_portable_artifact_static_inspection_v01.py` | 10,964 | `369eafe73c8165e6324acb4b7489af67d035470f26694e8d73a624b4020d2b2f` |
| `tests/workflows/test_portable_artifact_static_inspection_v01.py` | 32,333 | `75148fd124d7a037dee68962dcb40dac974ed056cd66bb6cc6844b3d118c3814` |
| `docs/reproducibility/portable_artifact_static_inspection_v0.1.md` | 8,311 | `0114aaa18193d6db4c71fde7992bb79b96f199003880e2be90adbdbc56c721f2` |

The verifier pins the inspector source SHA-256 shown above before compiling or executing the
adjacent source. This is a same-pinned-implementation replay, not an independent parser.

## Verification record

- Target: `90 passed, 8 skipped`.
- Target plus adjacent portable/scientific runtime and locked-artifact staging/verification:
  `260 passed, 12 skipped`.
- Ruff 0.12.11 check and format check: passed for inspector, verifier, and target tests.
- Python 3.6 AST parse: passed for inspector and verifier.
- ZIP resource-boundary regression: five metadata-limit cases rejected with zero local-header,
  raw-DEFLATE, and payload replay calls.

## Boundaries retained

Formal eligibility and research execution authorization remain false. The contract retains:

- `ARCHIVE_EXTRACTION_NOT_IMPLEMENTED_OR_ALLOWED`;
- `ELF_DYNAMIC_LOADING_AND_DEPENDENCY_RESOLUTION_NOT_PERFORMED`;
- `FORMAL_RUNTIME_ADMISSION_NOT_IMPLEMENTED`;
- `PUBLISHER_AUTHENTICATION_AND_REPRODUCIBLE_BUILD_PROOF_UNAVAILABLE`;
- `REAL_39_ARTIFACT_BUNDLE_NOT_INSPECTED`;
- `TRUSTED_PROCESS_EXECUTION_ATTESTATION_UNAVAILABLE`.

Configuration independence is not proven, and Windows skips do not substitute for Linux
filesystem evidence or a real-bundle inspection.
