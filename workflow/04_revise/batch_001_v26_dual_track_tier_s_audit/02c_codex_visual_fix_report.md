**Completed all requested P1 and P2 visual fixes.** Regenerated all seven PDF/PNG pairs successfully, with generator exit code `0`.

### Verification results

| Check | Result |
|---|---:|
| PDFs verified | 7/7 |
| Text spans inspected | 1,334 |
| Text overlaps | **0** |
| Clipped text | **0** |
| ASCII minus signs | **0** |
| ASCII `->` arrows | **0** |
| Fig. 6a `G−P` to `Gn−P` gap | **6.51 pt** |
| Fig. 6c arrow clearance | **3.05 pt** |
| Fig. 6 minimum embedded Arial | **6.29 pt** |
| Source Data numeric differences | **0/5,558** |
| Frozen v25 or earlier modifications | **0** |

Both Fig. 2 labels clear their respective red strokes. All 18 Fig. 5d bar values are individually readable at **4.71 pt** embedded. All seven figures were visually inspected at 100 DPI.

### Embedded minimum font sizes

Measured directly against `082ea87` using the requested `496 / PDF width` scaling. Values are in points.

| Figure | Arial before | Arial after | After including mathematical scripts |
|---|---:|---:|---:|
| Fig. 1 | 4.43 | **4.68** | 3.28 |
| Fig. 2 | 3.36 | **4.53** | 3.27 |
| Fig. 3 | 3.63 | **4.54** | 3.37 |
| Fig. 4 | 3.85 | **4.56** | 4.56 |
| Fig. 5 | 3.27 | **4.56** | 3.26 |
| Fig. 6 | 6.29 | **6.29** | 6.29 |
| Fig. S1 | 4.25 | **4.53** | 3.17 |

### Files modified

Only the four authorized scripts under `scripts/paper_v26/` were edited.

- `v26_fig1_framework.py`
- `v26_fig2_empirical.py`
- `v26_fig56_panels.py`
- `generate_nature_v26_figures.py`

Figs. 3, 4 and S1 use v26-local styling overrides. All eight Source Data CSVs and the plotted-series manifest match `082ea87`. Existing unrelated build-script and workflow edits were preserved. Manuscript and SI PDFs were left untouched.

**Output directory**

`D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\paper\figures_v26\`

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\paper\figures_v26\Fig1.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\paper\figures_v26\Fig2.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\paper\figures_v26\Fig3.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\paper\figures_v26\Fig4.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\paper\figures_v26\Fig5.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\paper\figures_v26\Fig6.pdf" purpose="output"}

:codex-file-citation{path="D:\FFFFFFFFFFFFFFF\NaturePaper_PINN_ST\paper\figures_v26\FigS1_osm40.pdf" purpose="output"}

