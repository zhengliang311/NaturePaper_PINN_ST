#!/usr/bin/env python3
"""Build v16.0 62-entry bibliography (`paper/v16_verified_bibliography.json`)
upgrading nearest-neighbor arterial spillover literature per Astra v15 §8:
  + Adds Geroliminis & Skabardonis (2011, IEEE T-ITS 12:1107-1115)
  + Adds Wu, Liu & Gettman (2010, Transp. Res. Part C 18:626-638)
  - Retires unrelated broad urban-macro analogies (`wang2024_nc`, `fang2026_nc`)
    from the manuscript citation set (keeping `arora2026_nc` strictly for its
    direct field switchback contrast in Discussion).

Also writes the non-submission internal provenance archive
(`docs/audits/v16_bibliography_verification_archive.md`) explicitly separating
reading-scope tiers (`verification_tier`) from specific claim-support audits
(`claim_support_status`) without conflating the two axes.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V15_BIB = ROOT / "paper/v15_verified_bibliography.json"
V16_BIB = ROOT / "paper/v16_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v16_bibliography_verification_archive.md"

RETIRED_FROM_MANUSCRIPT = {"wang2024_nc", "fang2026_nc"}

NEW_V16_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "geroliminis2011_spillover",
        "citation": (
            "Geroliminis, N. & Skabardonis, A. Identification and analysis of queue spillovers "
            "in city street networks. *IEEE Trans. Intell. Transp. Syst.* **12**, 1107–1115 (2011)."
        ),
        "doi": "10.1109/TITS.2011.2141991",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v16",
        "scope_note": (
            "IEEE T-ITS 12(4):1107-1115, DOI 10.1109/TITS.2011.2141991. "
            "Identifies occurring queue spillovers on signalized urban arterials from sub-saturation "
            "discharge rates, loop counts and occupancy; does not price the downstream delay of actively "
            "withholding metering to observe an unmetered counterfactual."
        ),
    },
    {
        "key": "wu2010_oversaturated",
        "citation": (
            "Wu, X., Liu, H. X. & Gettman, D. Identification of oversaturated intersections "
            "using high-resolution traffic signal data. *Transp. Res. Part C* **18**, 626–638 (2010)."
        ),
        "doi": "10.1016/j.trc.2010.01.003",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v16",
        "scope_note": (
            "Transp. Res. Part C 18(4):626-638, DOI 10.1016/j.trc.2010.01.003. "
            "Uses high-resolution signal phase and advance-detector event logs to diagnose residual "
            "queues and intersection oversaturation; does not evaluate counterfactual holdout probing costs."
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


def build_v16_bib() -> list[dict[str, Any]]:
    raw = json.loads(V15_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        if e["key"] in RETIRED_FROM_MANUSCRIPT:
            continue
        rec = dict(e)
        rec.pop("v15_num", None)
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V16_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    V16_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v16_num"] = assigned[k]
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
        ref_lines.append(f"{ent['v16_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v16: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v16_map = {e["key"]: e["v16_num"] for e in (ordered_v16 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v16.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Explicitly separates two independent axes: (A) `verification_tier` (bibliographic metadata & reading depth) "
        "and (B) `claim_support_status` (whether specific in-text claims were freshly audited versus carried forward). "
        "Sentence-by-sentence full-text verification of all 62 references is explicitly not claimed. "
        "Note: `wang2024_nc` and `fang2026_nc` remain external benchmark anchors in internal audit reports but were "
        "replaced in the manuscript reference list by nearest-neighbor arterial spillover/oversaturation works "
        "`geroliminis2011_spillover` and `wu2010_oversaturated`.",
        "",
        "## Exact Counts (Two Separate Axes — Never Conflated)",
        "",
        f"- Total entries in `paper/v16_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v16) if ordered_v16 else len(entries)} cited sequentially in `manuscript_v16_nature_cities.md`)",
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
    for e in (ordered_v16 if ordered_v16 else entries):
        n = v16_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v16_bib()
    write_internal_archive(bib)
    print(f"Wrote {V16_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")
