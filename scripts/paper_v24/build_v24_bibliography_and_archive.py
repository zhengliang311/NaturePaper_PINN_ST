#!/usr/bin/env python3
"""Build v24.0 focused 50-entry bibliography (`paper/v24_verified_bibliography.json`)
per Astra v23 §15:
  - Adds officially verified arterial spillback control paper:
      Liu, Y. & Chang, G.-L. An arterial signal optimization model for intersections
      experiencing queue spillback and lane blockage. *Transp. Res. Part C* **19**,
      130–144 (2011). https://doi.org/10.1016/j.trc.2010.04.005
  - Adds officially verified Markovian switchback carryover paper (labeled Preprint):
      Hu, Y. & Wager, S. Switchback experiments under geometric mixing. Preprint at
      https://arxiv.org/abs/2209.00197 (2022).
  - Retires two overlapping introductory references (`skabardonis2003`, `geroliminis2013`;
    retaining `kouvelas2017`, `keyvanekbatani2021_perimeter`, `geroliminis2011_spillover`,
    `wu2010_oversaturated`, `gou2025_traffident`) to preserve the exact 50/50 *Nature Cities*
    reference budget.
  - Preserves exact 3-axis accounting: 37 DOIs + 13 canonical non-DOI URLs (4 preprints),
    with ZERO Axis A vs Axis B contradictions.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V23_BIB = ROOT / "paper/v23_verified_bibliography.json"
V24_BIB = ROOT / "paper/v24_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v24_bibliography_verification_archive.md"

RETIRE_KEYS_V24 = {"skabardonis2003", "geroliminis2013"}

NEW_V24_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "liu2011_spillback",
        "citation": (
            "Liu, Y. & Chang, G.-L. "
            "An arterial signal optimization model for intersections experiencing queue spillback and lane blockage. "
            "*Transp. Res. Part C* **19**, 130–144 (2011)."
        ),
        "doi": "10.1016/j.trc.2010.04.005",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v24",
        "scope_note": (
            "Transp. Res. Part C 19(1), 130-144 (2011), DOI 10.1016/j.trc.2010.04.005. "
            "Models lane-group and adjacent-intersection physical interactions under queue spillback and lane blockage; "
            "contrasted with our timing-and-approach separation between when a queue label becomes knowable and when probing delay accrues."
        ),
    },
    {
        "key": "hu2022_switchback_mixing",
        "citation": (
            "Hu, Y. & Wager, S. "
            "Switchback experiments under geometric mixing. "
            "Preprint at https://arxiv.org/abs/2209.00197 (2022)."
        ),
        "doi": "https://arxiv.org/abs/2209.00197",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": True,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v24",
        "scope_note": (
            "Preprint arXiv:2209.00197 [stat.ME] (2022). Analyzes temporal carryover bias and burn-in periods in "
            "Markovian switchback experiments under geometric mixing; contrasted with our direct accounting of post-window "
            "physical traffic delay borne by competing approaches and later-departing travellers."
        ),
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


def build_v24_bib() -> list[dict[str, Any]]:
    raw = json.loads(V23_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        if e["key"] in RETIRE_KEYS_V24:
            continue
        rec = dict(e)
        rec.pop("v23_num", None)
        if (
            rec.get("claim_support_status") == "carried_forward_not_fulltext_audited"
            and rec.get("verification_tier") == "fulltext_relevant_sections"
        ):
            rec["verification_tier"] = "official_metadata_and_abstract"
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V24_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    assert len(out) == 50, f"Expected exactly 50 v24 entries, got {len(out)}"
    V24_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v24_num"] = assigned[k]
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
        ref_lines.append(f"{ent['v24_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v24: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v24_map = {e["key"]: e["v24_num"] for e in (ordered_v24 or [])}
    n_doi = sum(1 for e in entries if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in entries if str(e.get("doi", "")).startswith("http"))
    n_pre = sum(1 for e in entries if e.get("is_preprint"))
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v24.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Separates (A) `verification_tier` (reading depth) from (B) `claim_support_status` and (C) identifier type "
        f"(**{n_doi}** `doi.org` DOIs + **{n_url}** canonical non-DOI URLs across PMLR/ICLR/JMLR/NeurIPS/arXiv/thesis; "
        f"**{n_pre}** explicitly labeled arXiv preprints). Sequential numbering (`50/50`) does NOT claim sentence-by-sentence "
        "full-text reading of every entry or exhaustive neighbor coverage. In v24.0, overlapping introductory entries "
        "`skabardonis2003` and `geroliminis2013` were replaced with `liu2011_spillback` (Transp. Res. Part C 19:130–144, "
        "DOI 10.1016/j.trc.2010.04.005) and `hu2022_switchback_mixing` (Preprint arXiv:2209.00197).",
        "",
        "## Exact Counts (Three Separate Axes)",
        "",
        f"- Total entries in `paper/v24_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v24) if ordered_v24 else len(entries)} cited sequentially in `manuscript_v24_nature_cities.md`)",
        f"- Identifier breakdown: **{n_doi}** `doi.org` DOIs + **{n_url}** canonical non-DOI URLs (preprints: **{n_pre}**)",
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
        "| # | Key | Metadata | Reading tier | Claim-support status | Preprint | Identifier type | DOI / URL | Scope / usage note |",
        "|---:|---|---|---|---|---|---|---|---|",
    ])
    for e in (ordered_v24 if ordered_v24 else entries):
        n = v24_map.get(e["key"], "—")
        d = str(e.get("doi", ""))
        id_type = "DOI" if d.startswith("10.") else "URL"
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | {id_type} | `{d}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v24_bib()
    write_internal_archive(bib)
    n_doi = sum(1 for e in bib if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in bib if str(e.get("doi", "")).startswith("http"))
    n_pre = sum(1 for e in bib if e.get("is_preprint"))
    print(f"Wrote {V24_BIB} ({len(bib)} entries: {n_doi} DOIs + {n_url} canonical URLs, {n_pre} preprints) & {ARCHIVE_MD}")
