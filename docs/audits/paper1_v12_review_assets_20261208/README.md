# v12 independent review assets

This directory contains the three scoped review notes, one artificial finite fixture,
and the PDF layout/render helpers for the 2026-12-08 independent review.
No traffic data, manuscript sources, original results or production settings were changed.

The main self-contained report is:

../paper1_v12_independent_review_and_revision_plan_20261208.md

PDF output:

../../../output/pdf/paper1_v12_independent_review_and_revision_plan_20261208.pdf

Run from the project root:

~~~powershell
D:/miniconda3/python.exe docs/audits/paper1_v12_review_assets_20261208/v12_information_finite_fixture.py
pandoc -f markdown+tex_math_single_backslash docs/audits/paper1_v12_independent_review_and_revision_plan_20261208.md -o output/pdf/paper1_v12_independent_review_and_revision_plan_20261208.pdf --pdf-engine=xelatex --pdf-engine-opt=--disable-installer --lua-filter=docs/audits/paper1_v12_review_assets_20261208/review_filter.lua -H docs/audits/paper1_v12_review_assets_20261208/review_header.tex -V documentclass=article -V CJKmainfont=SimSun -V "mainfont=Times New Roman" -V geometry:margin=19mm -V fontsize=10pt -V colorlinks=true
D:/miniconda3/python.exe docs/audits/paper1_v12_review_assets_20261208/render_review.py
~~~

The fixture extracts current production functions and the actual mixed-label assignment
using AST. Its toy examples are not scientific traffic results. The archived copy changes
only its root-relative location from the originally executed temporary copy.

The PDF build first encountered inline-math parsing because single-backslash math was
not enabled; the explicit Pandoc input-format option above resolves that layout issue.
MiKTeX may emit a denied-user-log warning in the sandbox; compilation success is assessed
from its actual exit and output, not from that warning alone.

The review does not certify a from-scratch rerun of all remote simulations or a new
sentence-by-sentence full-text audit of all 55 references. Reading scope and substantive
findings are stated in the main report.
