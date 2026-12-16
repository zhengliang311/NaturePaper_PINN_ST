#!/usr/bin/env python3
"""Build v21.0 focused 50-entry bibliography (`paper/v21_verified_bibliography.json`)
per Astra v20 §16:
  - Adds two officially verified nearest-neighbor references:
      1. Keyvan-Ekbatani, M., Carlson, R. C., Knoop, V. L. & Papageorgiou, M.
         Optimizing distribution of metered traffic flow in perimeter control:
         Queue and delay balancing approaches.
         *Control Eng. Pract.* **110**, 104762 (2021). DOI 10.1016/j.conengprac.2021.104762.
      2. Jia, S., Kallus, N. & Yu, C. L.
         Clustered switchback designs for experimentation under spatio-temporal interference.
         Preprint at https://arxiv.org/abs/2312.15574 (2023).
  - Replaces two broad secondary references (`gentile2010`, `loder2019`; retaining `yperman2007`,
    `daganzo1994`, `daganzo1995`, `daganzo2007`, `geroliminis2013`, `kouvelas2017`, `boeing2025`)
    to maintain the focused 50/50 *Nature Cities* reference budget.
  - Keeps explicit preprint labels on `elhalabi2026_preprint`, `wang2026_preprint`, and
    `jia2023_clustered_switchback`.

Also writes `docs/audits/v21_bibliography_verification_archive.md` strictly separating
`verification_tier` (reading depth) from `claim_support_status`.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V20_BIB = ROOT / "paper/v20_verified_bibliography.json"
V21_BIB = ROOT / "paper/v21_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v21_bibliography_verification_archive.md"

RETIRE_KEYS_V21 = {"gentile2010", "loder2019"}

NEW_V21_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "keyvanekbatani2021_perimeter",
        "citation": (
            "Keyvan-Ekbatani, M., Carlson, R. C., Knoop, V. L. & Papageorgiou, M. "
            "Optimizing distribution of metered traffic flow in perimeter control: "
            "Queue and delay balancing approaches. "
            "*Control Eng. Pract.* **110**, 104762 (2021)."
        ),
        "doi": "10.1016/j.conengprac.2021.104762",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v21",
        "scope_note": (
            "Control Eng. Pract. 110:104762 (2021), DOI 10.1016/j.conengprac.2021.104762. "
            "Balances boundary queues and delays across competing perimeter approaches during metering; "
            "contrasted with our timing-and-approach accounting of temporarily withholding metering "
            "to observe unmetered queue feedback."
        ),
    },
    {
        "key": "jia2023_clustered_switchback",
        "citation": (
            "Jia, S., Kallus, N. & Yu, C. L. "
            "Clustered switchback designs for experimentation under spatio-temporal interference. "
            "Preprint at https://arxiv.org/abs/2312.15574 (2023)."
        ),
        "doi": "https://arxiv.org/abs/2312.15574",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": True,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v21",
        "scope_note": (
            "Preprint arXiv:2312.15574 (2023). Analyzes clustered switchback randomization for "
            "estimating network-level treatment effects under spatio-temporal interference; "
            "contrasted with our movement- and window-specific delay attribution during adaptive traffic probing."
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
    "heydecker2004_feedback",
    "arora2026_nc",
    "noaeen2021_spillback",
    "han2024_field_spillover",
    "haidarwehbe2025_holdout",
    "keyvanekbatani2021_perimeter",
}

URL_APPEND_KEYS = {
    "bao2025_cap",
    "perdomo2020_performative",
    "brown2022_stateful",
    "wei2021_selective_labels",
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


def build_v21_bib() -> list[dict[str, Any]]:
    raw = json.loads(V20_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        if e["key"] in RETIRE_KEYS_V21:
            continue
        rec = dict(e)
        rec.pop("v20_num", None)
        if rec["key"] == "arora2026_nc":
            rec["citation"] = (
                "Arora, N. et al. Urban congestion relief experiments through routing-app interventions. "
                "*Nat. Cities* **3**, 591–598 (2026), https://doi.org/10.1038/s44284-026-00443-x; "
                "author correction *Nat. Cities* https://doi.org/10.1038/s44284-026-00480-6 (2026)."
            )
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V21_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    assert len(out) == 50, f"Expected exactly 50 v21 entries, got {len(out)}"
    V21_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v21_num"] = assigned[k]
                ordered.append(ent)
            nums.append(assigned[k])
        return format_num_ranges(nums)

    body = re.sub(r"\[(@[A-Za-z0-9_]+(?:\s*[;,]\s*@[A-Za-z0-9_]+)*)\]", _repl, md_template)
    ref_lines = ["## References", ""]
    for ent in ordered:
        cit = ent["citation"]
        doi = str(ent.get("doi", ""))
        if doi.startswith("10.") and doi not in cit:
            cit = f"{cit} https://doi.org/{doi}"
        elif doi.startswith("http") and doi not in cit:
            cit = f"{cit} {doi}"
        ref_lines.append(f"{ent['v21_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v21: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v21_map = {e["key"]: e["v21_num"] for e in (ordered_v21 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v21.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Separates (A) `verification_tier` (reading depth) from (B) `claim_support_status`. "
        "Sequential numbering (`50/50`) does NOT claim sentence-by-sentence full-text reading of every entry. "
        "In v21.0, `gentile2010` and `loder2019` were replaced with two verified nearest-neighbor works: "
        "`keyvanekbatani2021_perimeter` (*Control Eng. Pract.* **110**, 104762, 2021, DOI `10.1016/j.conengprac.2021.104762`) "
        "and `jia2023_clustered_switchback` (Preprint `arXiv:2312.15574`, 2023). "
        "All three arXiv preprints (`elhalabi2026_preprint`, `wang2026_preprint`, `jia2023_clustered_switchback`) "
        "remain explicitly labeled as preprints.",
        "",
        "## Exact Counts (Two Separate Axes)",
        "",
        f"- Total entries in `paper/v21_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v21) if ordered_v21 else len(entries)} cited sequentially in `manuscript_v21_nature_cities.md`)",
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
    for e in (ordered_v21 if ordered_v21 else entries):
        n = v21_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v21_bib()
    write_internal_archive(bib)
    print(f"Wrote {V21_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")
