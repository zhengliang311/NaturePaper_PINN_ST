#!/usr/bin/env python3
"""Build v17.0 focused 52-entry bibliography (`paper/v17_verified_bibliography.json`)
per Astra v16 §7-§8:
  + Adds direct traffic dual-control predecessor Huang, Viti & Tampère (2016,
    J. Adv. Transp. 50:1386-1412, DOI 10.1002/atr.1407).
  + Updates `arora2026_nc` archive note to record its 2026 Author Correction
    (`10.1038/s44284-026-00480-6`) and targeted-corridor vs surrounding-area framing.
  - Retires 11 generic broad-catalog background citations from the overcrowded
    Introduction list (`helbing2001`, `saberi2020`, `duan2023`, `zhang2019`,
    `louf2014`, `barmpounakis2020`, `fonod2025`, `haghani2010`, `geifman2017`,
    `wu2025_nc`, `chung2012`), tightening the reference list to 52/52 near Nature
    Cities' ~50-reference recommendation without dropping any load-bearing work.

Also writes `docs/audits/v17_bibliography_verification_archive.md` strictly separating
`verification_tier` (reading depth) from `claim_support_status`.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V16_BIB = ROOT / "paper/v16_verified_bibliography.json"
V17_BIB = ROOT / "paper/v17_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v17_bibliography_verification_archive.md"

RETIRED_IN_V17 = {
    "helbing2001",
    "saberi2020",
    "duan2023",
    "zhang2019",
    "louf2014",
    "barmpounakis2020",
    "fonod2025",
    "haghani2010",
    "geifman2017",
    "wu2025_nc",
    "chung2012",
}

NEW_V17_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "huang2016_dualcontrol",
        "citation": (
            "Huang, W., Viti, F. & Tampère, C. M. J. A dual control approach for repeated "
            "anticipatory traffic control with estimation of network flow sensitivity. "
            "*J. Adv. Transp.* **50**, 1386–1412 (2016)."
        ),
        "doi": "10.1002/atr.1407",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v17",
        "scope_note": (
            "J. Adv. Transp. 50(7):1386-1412, DOI 10.1002/atr.1407. "
            "Establishes dual traffic control for repeated anticipatory signal optimization with "
            "simultaneous probing/estimation of network flow sensitivities; our incremental object "
            "is specifically quantifying, on the same exogenous history with queue carryover, which "
            "counterfactual label withholding metering alters, when full-demand delay accrues "
            "(in-window vs post-window), and which competing approaches bear it."
        ),
    },
]

DOI_APPEND_KEYS = {
    "gou2025_traffident",
    "ngsim2017",
    "samandar2023",
    "boeing2025",
    "horvitz1952",
    "lakkaraju2017_selective",
    "bojinov2023_switchback",
    "murphy2003_dtr",
    "shapley1953_value",
    "lei2021_conformal_ite",
    "geroliminis2011_spillover",
    "wu2010_oversaturated",
    "huang2016_dualcontrol",
    "arora2026_nc",
}

URL_APPEND_KEYS = {
    "bao2025_cap",
    "perdomo2020_performative",
    "brown2022_stateful",
}


def format_num_ranges(nums: list[int]) -> str:
    s = sorted(set(nums))
    if not s:
        return ""
    parts: list[str] = []
    a = b = s[0]
    for x in s[1:]:
        if x == b + 1:
            b = x
        else:
            parts.append(f"{a}–{b}" if b >= a + 2 else (f"{a}, {b}" if b == a + 1 else f"{a}"))
            a = b = x
    parts.append(f"{a}–{b}" if b >= a + 2 else (f"{a}, {b}" if b == a + 1 else f"{a}"))
    return "[" + ", ".join(parts) + "]"


def build_v17_bib() -> list[dict[str, Any]]:
    raw = json.loads(V16_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        if e["key"] in RETIRED_IN_V17:
            continue
        rec = dict(e)
        rec.pop("v16_num", None)
        if rec["key"] == "arora2026_nc":
            rec["scope_note"] = (
                "Nat. Cities 3:591-598 (2026), DOI 10.1038/s44284-026-00443-x; Author Correction "
                "DOI 10.1038/s44284-026-00480-6. Ten-city routing-app switchback trial (not signal "
                "control) demonstrating why urban interventions must separate targeted-link speed "
                "gains (~2% on target segments, not city-wide travel time) from surrounding-area impacts."
            )
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V17_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    V17_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def renumber_markdown_citations(
    md_template: str, bib_entries: list[dict[str, Any]]
) -> tuple[str, list[dict[str, Any]]]:
    by_key = {e["key"]: e for e in bib_entries}
    assigned: dict[str, int] = {}
    ordered: list[dict[str, Any]] = []

    def _repl(m: re.Match) -> str:
        raw_items = [x.strip() for x in re.split(r"[;,]", m.group(1)) if x.strip()]
        nums = []
        for it in raw_items:
            if not it.startswith("@"):
                raise ValueError(f"Malformed citation token: {m.group(0)}")
            k = it[1:].strip()
            if k not in by_key:
                raise KeyError(f"Unknown citation key: {k}")
            if k not in assigned:
                assigned[k] = len(ordered) + 1
                ent = dict(by_key[k])
                ent["v17_num"] = assigned[k]
                ordered.append(ent)
            nums.append(assigned[k])
        return format_num_ranges(nums)

    body = re.sub(r"\[(@[A-Za-z0-9_]+(?:\s*[;,]\s*@[A-Za-z0-9_]+)*)\]", _repl, md_template)
    ref_lines = ["## References", ""]
    for ent in ordered:
        cit = ent["citation"]
        doi = str(ent.get("doi", ""))
        if doi.startswith("10.") and doi not in cit:
            if ent["key"] in DOI_APPEND_KEYS:
                cit = f"{cit} https://doi.org/{doi}"
        elif doi.startswith("http") and doi not in cit and ent["key"] in URL_APPEND_KEYS:
            cit = f"{cit} {doi}"
        ref_lines.append(f"{ent['v17_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v17: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v17_map = {e["key"]: e["v17_num"] for e in (ordered_v17 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v17.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Explicitly separates two independent axes: (A) `verification_tier` (reading depth) and "
        "(B) `claim_support_status` (whether specific in-text claims were freshly audited versus carried forward). "
        "Sentence-by-sentence full-text verification of all 52 references is explicitly not claimed. "
        "In v17.0, direct traffic dual-control predecessor `huang2016_dualcontrol` was added and 11 broad generic "
        "catalog citations were retired to focus the reference list near *Nature Cities*' ~50-reference guidance.",
        "",
        "## Exact Counts (Two Separate Axes — Never Conflated)",
        "",
        f"- Total entries in `paper/v17_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v17) if ordered_v17 else len(entries)} cited sequentially in `manuscript_v17_nature_cities.md`)",
        "",
        "### Axis A: Reading-Scope Tier (`verification_tier`)",
    ]
    for tier, cnt in sorted(tiers.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"- `{tier}`: **{cnt}**")
    lines.extend(["", "### Axis B: Specific Claim-Support Audit Status (`claim_support_status`)"])
    for cs, cnt in sorted(cs_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"- `{cs}`: **{cnt}**")
    lines.extend([
        "",
        "## Per-Entry Ledger",
        "",
        "| # | Key | Metadata | Reading tier | Claim-support status | Preprint | DOI / URL | Scope / usage note |",
        "|---:|---|---|---|---|---|---|---|",
    ])
    for e in (ordered_v17 if ordered_v17 else entries):
        n = v17_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v17_bib()
    write_internal_archive(bib)
    print(f"Wrote {V17_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")
