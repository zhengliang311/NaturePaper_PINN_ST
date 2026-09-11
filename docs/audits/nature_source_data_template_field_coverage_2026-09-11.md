# Nature Source Data template field-coverage audit

Date: 2026-09-11

Scope: result-neutral submission preparation only. This record is an internal
reproducibility audit and is not part of the manuscript or Supplementary
Information. No observation, simulated traffic result, effect estimate,
author identity or publication-readiness claim was added.

## Closure achieved

The five planned Main Figures contain 25 ordered panels (1a--5e). Mechanical
parsing of each panel's `Minimum Source Data fields` cell yields 209 field
mentions and 129 unique fields. Every panel has at least one field and no panel
contains a duplicate field.

The header-only Source Data union schema contains 139 unique columns. It is the
stable ordered union of 27 common lineage fields and the 129 panel fields, with
17 overlapping names. It has exactly one CSV row and therefore contains no
illustrative or fabricated result. In particular,
`source_event_time_utc`, `receipt_time_utc`, `available_time_utc` and
`issue_time_utc` remain four distinct information clocks; `time_utc` is a
separate generic lineage field.

The display-item documentation now requires completed Source Data exports to
retain the common lineage fields and only the panel-applicable scientific
columns. Blanks in applicable columns require an explicit applicability,
missingness, unknown-outcome, exclusion or failure explanation. Computing
devices, operating systems, random seeds and repeated evaluations are not
independent scientific samples.

## Fail-closed review boundary

The governance tests now:

- parse all 25 panel tables and require the exact panel order;
- require the exact ordered CSV union and the four distinct information
  clocks;
- reject duplicate fields within a panel;
- bind the ordered panel-to-field mapping to a fixed SHA-256;
- bind all five result-neutral template files to reviewed SHA-256 identities;
- scan for configured non-submission language and unsupported scientific
  result or publication-readiness claims; and
- exercise explicit adversarial sentences covering quantified, active,
  passive and qualitative comparative claims.

The fixed byte identities make prose or schema drift visible. They do not make
future scientific claims valid: any deliberate template update must receive a
new explicit content review, and actual findings may only be populated from
validated study evidence.

## Verification

- Result-neutral template suite: 20 passed with warnings treated as errors.
- Complete governance suite: 131 passed with warnings treated as errors.
- Ruff lint and format checks: passed.
- CSV import through an independent spreadsheet parser: one sheet, range
  `A1:EI1`, one row and 139 columns.
- Independent adversarial review after correction: P0 = 0, P1 = 0, P2 = 0.

Reviewed artifact SHA-256 identities:

- `nature_source_data_empty.csv`:
  `ba8d601b3cc84211d52d8ccfcfc3e1ff9f20b87fa75bbe49e5b5dbb0b67619f8`
- `nature_display_item_architecture.md`:
  `3da5b51ef6033622142543f3a67c0f2515774a6793d80f32cba298d99fee32d8`
- `test_nature_result_neutral_templates.py`:
  `744c25c94ad9e7f17ed4efab097c09a7aaf1d08d5f6a7e0ba17894aaa7d8162a`

## Remaining submission work

This closure establishes only an empty, internally consistent data interface.
It does not supply the observations, simulations, uncertainty estimates,
figures, legends, reporting summary, author metadata or manuscript evidence
needed for a Nature-family submission. Those materials remain contingent on
the corresponding scientific stages and independent validation.
