#!/usr/bin/env python3
"""Build v10.0 verified 54-entry bibliography (`paper/v10_verified_bibliography.json`)
and separate internal provenance archive (`docs/audits/v10_bibliography_verification_archive.md`,
kept strictly OUTSIDE submission SI per Nature Cities editorial standards).

Also provides `renumber_markdown_citations(md_text, bib_entries)` which converts semantic keys
`[@key1; @key2]` into strictly sequential Nature-style superscript bracket ranges `[1–3]` ordered
by exact first appearance and builds the matching numbered `## References` list!
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V8_BIB = ROOT / "paper/v8_verified_bibliography.json"
V10_BIB = ROOT / "paper/v10_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v10_bibliography_verification_archive.md"

SEMANTIC_KEYS_V8 = {
    1: "daganzo2007", 2: "geroliminis2008", 3: "helbing2001", 4: "mahmassani2013",
    5: "loder2019", 6: "ambuhl2020", 7: "saberi2020", 8: "duan2023",
    9: "zhang2019", 10: "boeing2019", 11: "louf2014", 12: "wang2024_nc",
    13: "fang2026_nc", 14: "arora2026_nc", 15: "lighthill1955", 16: "richards1956",
    17: "newell1993", 18: "taylor2017", 19: "daganzo1994", 20: "daganzo1995",
    21: "yperman2007", 22: "gentile2010", 23: "godunov1959", 24: "nie2008",
    25: "wu2011", 26: "liu2009", 27: "han2014", 28: "han2015",
    29: "skabardonis2003", 30: "knoop2008", 31: "chung2012", 32: "barmpounakis2020",
    33: "gou2025_traffident", 34: "fonod2025", 35: "smaglik2007", 36: "ngsim2017",
    37: "haghani2010", 38: "guo2017", 39: "vovk2005", 40: "angelopoulos2023",
    41: "gibbs2021", 42: "geifman2017", 43: "papageorgiou2003", 44: "varaiya2013",
    45: "gregoire2015", 46: "kouvelas2017", 47: "geroliminis2013", 48: "wu2025_nc",
    49: "sumo2018", 50: "samandar2023",
}

NEW_V10_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "boeing2025",
        "v8_num": None,
        "citation": "Boeing, G. Topological graph simplification solutions to the street intersection miscount problem. *Trans. GIS* **29**, e70037 (2025).",
        "doi": "10.1111/tgis.70037",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "scope_note": "Supports connected-component intersection consolidation preserving grade-separated overpasses.",
    },
    {
        "key": "bao2025_cap",
        "v8_num": None,
        "citation": "Bao, Y., Huo, Y., Ren, H. & Zou, C. CAP: a general algorithm for online selective conformal prediction with FCR control. *J. Mach. Learn. Res.* **26**(287), 1–74 (2025).",
        "doi": "https://www.jmlr.org/papers/v26/24-0452.html",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "scope_note": "Contextualizes post-selection online conformal risk (FCR differs from PPV and per-direction control delay; guarantee not transferred).",
    },
    {
        "key": "elhalabi2026_preprint",
        "v8_num": None,
        "citation": "El Halabi, L. & Brandt, A. Adaptive conformal inference under delayed feedback: coverage guarantees and a delay-to-memory diagnostic. Preprint at https://arxiv.org/abs/2609.07251 (2026).",
        "doi": "https://arxiv.org/abs/2609.07251",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": True,
        "scope_note": "Preprint (`arXiv:2609.07251v1`); studies fixed-horizon delayed feedback. Guarantee is NOT transferred to our stopping-time, censored, Mondrian update.",
    },
    {
        "key": "wang2026_preprint",
        "v8_num": None,
        "citation": "Wang, B. & Simeone, O. Capacity-constrained delayed feedback for online conformal risk control. Preprint at https://arxiv.org/abs/2611.17059 (2026).",
        "doi": "https://arxiv.org/abs/2611.17059",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": True,
        "scope_note": "Preprint (`arXiv:2611.17059v1`); models delayed and missing feedback. Cited strictly for context; skipped censored outcomes carry no theoretical transfer.",
    },
]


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


def renumber_markdown_citations(md_template: str, bib_entries: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Replace every `[@k1; @k2]` with strictly sequential `[1–2]` ordered by exact first appearance,
    and append/replace `<!-- REFERENCES_AUTO -->` with the formatted numbered `## References` list."""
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
                ent["v10_num"] = assigned[k]
                ordered.append(ent)
            nums.append(assigned[k])
        return format_num_ranges(nums)

    body = re.sub(r"\[(@[A-Za-z0-9_]+(?:\s*[;,]\s*@[A-Za-z0-9_]+)*)\]", _repl, md_template)
    ref_lines = ["## References", ""]
    for ent in ordered:
        cit = ent["citation"]
        doi = str(ent.get("doi", ""))
        if doi.startswith("10.") and doi not in cit:
            if ent["key"] in ("gou2025_traffident", "ngsim2017", "samandar2023", "boeing2025"):
                cit = f"{cit} https://doi.org/{doi}"
        elif doi.startswith("http") and doi not in cit and ent["key"] == "bao2025_cap":
            cit = f"{cit} {doi}"
        ref_lines.append(f"{ent['v10_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def build_base_bibliography() -> list[dict[str, Any]]:
    raw = json.loads(V8_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    for row in raw:
        n = int(row["num"])
        key = SEMANTIC_KEYS_V8[n]
        cit = row["citation"]
        doi = row["doi"]
        note = ""
        if key == "arora2026_nc":
            cit = (
                "Arora, N. et al. Urban congestion relief experiments through routing-app interventions. "
                "*Nat. Cities* **3**, 591–598 (2026); author correction *Nat. Cities* https://doi.org/10.1038/s44284-026-00480-6 (2026)."
            )
            note = "Includes author correction DOI 10.1038/s44284-026-00480-6 (Atlanta road-class correction)."
        elif key == "guo2017":
            note = "Cited strictly for expected calibration error (ECE) / probability calibration metric only."
        elif key == "wu2025_nc":
            note = "Cited strictly for large-scale data-driven signal control context, NOT for max-pressure defects."
        out.append({
            "key": key,
            "v8_num": n,
            "citation": cit,
            "doi": doi,
            "verification_tier": row["verification_tier"],
            "is_preprint": False,
            "scope_note": note,
        })
    out.extend(NEW_V10_ENTRIES)
    V10_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def write_internal_archive(entries: list[dict[str, Any]], ordered_v10: list[dict[str, Any]] | None = None) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    v10_map = {e["key"]: e["v10_num"] for e in (ordered_v10 or [])}
    lines = [
        "# Internal Bibliography Verification & Reading-Tier Archive (v10.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (moved out of the Supplementary Information "
        "to conform to *Nature Cities* submission conventions). Lists the exact reading tier, DOI/URL, preprint flag, "
        "and usage scope restriction for every verified reference.",
        "",
        "## Exact Reading-Tier Counts",
        "",
        f"- Total entries in `paper/v10_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v10) if ordered_v10 else len(entries)} cited sequentially in `manuscript_v10_nature_cities.md`)",
    ]
    for tier, cnt in sorted(tiers.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"- `{tier}`: **{cnt}**")
    lines.extend([
        f"- Note: The 50 carried-forward v8 entries have exact counts `official_metadata_and_abstract = 32`, "
        f"`fulltext_relevant_sections = 11`, `author_manuscript_and_metadata = 3`, `repository_record_and_metadata = 3`, "
        f"`official_metadata_only = 1` (correcting the v8/v9 SI Note 5 typo of 10/33).",
        "",
        "## Reference Verification Ledger",
        "",
        "| v10 # | v8 # | Key | Tier | Preprint | DOI / URL | Scope / Usage Note |",
        "|---:|---:|---|---|---|---:|---|",
    ])
    for e in (ordered_v10 if ordered_v10 else entries):
        v10n = v10_map.get(e["key"], "—")
        v8n = e["v8_num"] if e["v8_num"] is not None else "NEW"
        pre = "Yes" if e.get("is_preprint") else "No"
        note = e.get("scope_note", "") or "Standard domain reference."
        lines.append(f"| {v10n} | {v8n} | `{e['key']}` | `{e['verification_tier']}` | {pre} | `{e['doi']}` | {note} |")
    ARCHIVE_MD.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ents = build_base_bibliography()
    write_internal_archive(ents)
    print(f"Built {V10_BIB.name} ({len(ents)} entries) and {ARCHIVE_MD.name}. Tiers:", Counter(e["verification_tier"] for e in ents))
