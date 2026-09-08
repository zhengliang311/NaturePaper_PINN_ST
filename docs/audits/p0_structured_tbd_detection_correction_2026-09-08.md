# P0 structured-TBD detection correction — 2026-09-08

## Scope

This is an internal reproducibility and governance audit record. It is not a
scientific result, manuscript narrative, Supplementary Information, a Gate
decision, or permission to run confirmatory urban road-traffic analyses.

## Finding

The P0 readiness checker previously classified only an exact `TBD` scalar or a
scalar beginning with `TBD_` as unresolved. Machine-readable identifiers with
the same marker in another underscore-delimited position were therefore not
counted. The live repository contained four such unresolved values:

- two outcome-threshold fields in `configs/governance/gp_test_matrix.csv` with
  suffix `_TBD`; and
- two binding-status fields in `configs/governance/project_freeze.yaml` with
  infix `_TBD_`.

The prior reported total of 315 structured placeholders was consequently a
lower bound. This was a reporting undercount, not a false ready decision: the
overall readiness state already remained false for these and other independent
reasons.

## Correction

An unresolved structured marker is now an exact `TBD` token or any
underscore-delimited `TBD` segment at the beginning, middle, or end of a scalar.
The checker therefore recognizes examples such as `TBD_PER_RESOURCE`,
`PATH_BOUND_TBD_UNTIL_FREEZE`, and `harm_margin_TBD`.

Natural-language prose such as `TBD after evidence` is deliberately not counted
by this generic token rule. Field-specific validators remain responsible for
deciding whether prose carries a substantive unresolved condition. Explicitly
marked template subtrees and declared future-stage placeholder files retain
their existing exclusions.

## Verification

The focused readiness suite passed 30 tests. It includes a new regression that
checks prefix, infix, and suffix structured markers while retaining the prose
and non-marker negative controls. Ruff static checking passed for the two
changed Python files.

On the live repository, the corrected strict audit reports:

```text
P0_READY=false
MISSING_FILES=0
FILES_WITH_TBD=15
structured TBD count=319
MACHINE_READ_ERRORS=0
SENSITIVE_ASSIGNMENTS=0
```

The four other literal text occurrences of `TBD` in the same three files are
sentences rather than structured placeholder identifiers. They are not added
to the generic scalar count. The readiness result remains fail-closed and no
scientific, statistical, data-access, city-role, safety, or independent-review
requirement is promoted by this correction.
