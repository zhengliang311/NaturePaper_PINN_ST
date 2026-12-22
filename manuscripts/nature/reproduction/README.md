# Reproducing Figures 1–3 from the supplied scientific tables

This material reproduces the reporting layer of Figures 1–3: layout, labels,
schematics and plotted values from six existing scientific JSON tables. It does
not generate traffic histories, integrate traffic curves, recalculate losses or
repeat the 400-event evaluation. Figure 2a is an analytical schematic, not a
reconstruction of sampled observations.

## Contents and requirements

Keep the following paths relative to the repository or extracted material root.
The six JSON files retain the complete comparisons used by these figures.

| Figure | Formatting script in `scripts/` | Input files in `manuscripts/nature/figures/` |
| --- | --- | --- |
| 1 | `plot_t1_closure_duration_main.py` | `source_data_extended_data_table_10.json` |
| 2 | `plot_t1_information_action_main.py` | `source_data_competing_service.json`; `source_data_causal_service_window.json`; `source_data_clearance_message_reselection.json` |
| 3 | `plot_t1_historical_service_main.py` | `source_data_historical_closure_evaluation.json`; `source_data_service_benefit_bounds.json` |

The scripts use Python standard-library modules and Matplotlib. They do not
import the traffic-model package or require its full scientific or neural-network
dependencies. The observed local formatting environment is Python 3.13.12 and
Matplotlib 3.10.8. Compatibility with other versions has not been independently
established. The scripts request Arial; a font substitution can change text
layout. No font file is included.

## Formatting commands

Run these commands from the repository or extracted material root with the
chosen Python interpreter. The separate output directory leaves supplied figures
and scientific tables unchanged.

```text
python scripts/plot_t1_closure_duration_main.py --source-data manuscripts/nature/figures/source_data_extended_data_table_10.json --output-dir reproduced_figures
python scripts/plot_t1_information_action_main.py --source-data-dir manuscripts/nature/figures --output-dir reproduced_figures
python scripts/plot_t1_historical_service_main.py --source-data-dir manuscripts/nature/figures --output-dir reproduced_figures
```

The output is `reproduced_figures/figure_1.svg`, `figure_1.png`, `figure_2.svg`,
`figure_2.png`, `figure_3.svg` and `figure_3.png`. Figure 3 also prints a short JSON
description of the formatted population, supported decisions and benefit labels.
The scripts check the required rows and selected relationships before rendering;
these checks do not replace validation of the underlying traffic calculations.
Exact image bytes are not the reproduction target, because renderer metadata and
font availability can differ.

## Scientific provenance and server-side reconstruction

Full scientific reconstruction is a separate operation requiring the historical
source, its complete dependencies, fixed physical and observation configurations,
original upstream inputs and server-side records. The table-formatting material
alone cannot reconstruct the physical calculations or the independent population.
Repository references below identify the relevant studies; their full contents
are not included in the minimal figure material.

| Scientific component | Fixed source revision | Repository configuration or record |
| --- | --- | --- |
| Four closure-duration histories shown in Figure 1 | `bef2bc2fa591d6529da7d1417dc46f9cc277130e` | `configs/physics/t1_closure_duration_development_design.json`; `docs/audits/t1_closure_duration_result_2026-10-11.md` |
| Competing-service comparisons in Figure 2 | `2e0ef425b9d8698821d3faf7244d650336564c98` | `configs/physics/t1_competing_service_development_design.json`; `docs/audits/t1_competing_service_result_2026-10-13.md` |
| Message decisions in Figure 2 | `74c3d32b999354e7f1e08683efc1900161e62fb7` | `docs/audits/t1_clearance_message_result_2026-10-13.md` |
| Exact-past service window in Figure 2 | `bc9b8e77890c8c5bc554cb1a5caf694db20994d6` | `configs/physics/t1_causal_service_window_readout_design.json`; `docs/audits/t1_causal_service_window_pre_run_2026-10-15.md` |
| Conditional independent evaluation in Figure 3 | `4281dd282ebeb174310a58db477c5aef5cc1e421` | `configs/physics/t1_historical_closure_independent_evaluation_design.json`; `artifacts/deployment/t1_closure_4281dd2/manifest.json`; `artifacts/deployment/t1_closure_4281dd2/dispatch-record.json` |
| Analytical execution-range endpoints in Figure 3 | Analytical derivation, not additional traffic runs | `docs/theory/causal_service_window_readout_design.md`; `source_data_service_benefit_bounds.json` |

The independent evaluation contains 400 mother events, with LOW and HIGH crossing
loads paired within each event. The full physical histories, event-level ledgers
and original constructor/independent-reader records remain on the servers. Its
terminal records document 400/400 evaluable events, 802 new continuous solutions
and actual parent, constructor, independent-reader and final merge exits. The
original failed attempt is retained separately. A prospective configuration's
historical status field is not evidence of current completion; the terminal
records and corresponding scientific summary establish that status.

Existing completed studies are not resubmitted by this recipe. Any future
scientific reconstruction needs a separately arranged server environment and
input access, with complete mother-event pairing and identity-preserving merging;
local figure formatting is not such a reconstruction.

## Scope and access

The reported findings concern the stated synthetic models and information and
execution assumptions. The 78 supported transfers out of 400 events, the 322
unchanged-service decisions, all method comparisons and adverse directional
outcomes are retained in the supplied tables. The analytical execution range in
Figure 3 is not a confidence interval. Neither the small tables nor these plots
establish field effectiveness or transfer to another network.

This is a local preparation of reproduction materials. Public release, a
persistent identifier, a distribution licence and reviewer access to the complete
server-side evidence have not been arranged. The presence of these files is not
a claim that the full code or data are publicly available.
