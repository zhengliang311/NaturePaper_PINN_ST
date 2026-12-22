**v26.1 fixes completed.** The figure generator exited successfully with code `0`.

| Verification | Result |
|---|---|
| Seven standalone PDFs | 0 overlaps, 0 clipped text spans, 0 ASCII minus errors |
| Fig. 6 Arial floor | 6.25 pt standalone, 6.1125 pt at manuscript width |
| Source Data | 176 series, 3,326 rows, 7,290 matching entries |
| Fig. 5d | 18/18 labels verified, including 66.447368% → 66.4% |
| Fig. 6 | W = 94.5, P = 0.9839, min_frac = 0.00, −225.084816 veh-h / −21.85% |
| Fig. S1 | 40/40 city one-way shares verified |
| Bibliography | 50 entries preserved, exactly two page-range insertions |
| Ledger | 26.1.0, YAML validation passed |

**File ownership.** My changes stayed within the six authorized files and two generated-output directories. No v10–v25 files were modified. The shared Git diff also contains concurrent changes to the three prose/PDF builders, verifier and v26 test file. I left those untouched.

Neither prohibited builder was run. The regenerated Fig. 6 embedding check was performed in memory.

[Figures](D:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/figures_v26/) · [Source Data](D:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/source_data_v26/) · [Bibliography](D:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/paper/v26_verified_bibliography.json) · [Ledger](D:/FFFFFFFFFFFFFFF/NaturePaper_PINN_ST/evidence_ledger/claim_evidence_ledger.yaml)

