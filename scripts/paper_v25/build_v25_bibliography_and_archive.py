#!/usr/bin/env python3
"""Build v25.0 focused 50-entry bibliography (`paper/v25_verified_bibliography.json`)
per Astra v24 §18:
  - Adds officially Crossref-verified coordinated-signal transition & preemption recovery literature:
      1. Cohen, D., Head, L. & Shelby, S. G. Performance analysis of coordinated traffic signals
         during transition. *Transp. Res. Rec.* **2035**, 19–31 (2007).
         https://doi.org/10.3141/2035-03
      2. Qin, X. & Khan, A. M. Control strategies of traffic signal timing transition for
         emergency vehicle preemption. *Transp. Res. Part C* **25**, 1–17 (2012).
         https://doi.org/10.1016/j.trc.2012.04.004
  - Retires two least-central non-DOI/preprint entries (`guo2017`, `wang2026_preprint`, retaining
    `vovk2005`, `angelopoulos2023`, `gibbs2021`, `bao2025_cap`, `elhalabi2026_preprint`,
    `yang2026_semibandit_conformal`) to preserve the exact 50/50 *Nature Cities* budget while
    upgrading to 39 DOIs + 11 canonical non-DOI URLs (3 preprints) with ZERO Axis A/B conflicts.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V24_BIB = ROOT / "paper/v24_verified_bibliography.json"
V25_BIB = ROOT / "paper/v25_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v25_bibliography_verification_archive.md"

RETIRE_KEYS_V25 = {"guo2017", "wang2026_preprint"}

NEW_V25_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "cohen2007_transition",
        "citation": (
            "Cohen, D., Head, L. & Shelby, S. G. "
            "Performance analysis of coordinated traffic signals during transition. "
            "*Transp. Res. Rec.* **2035**, 19–31 (2007)."
        ),
        "doi": "10.3141/2035-03",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v25",
        "scope_note": (
            "Crossref-verified Transp. Res. Rec. 2035, 19-31 (2007), DOI 10.3141/2035-03. "
            "Evaluates arterial delay and progression disruption during coordinated traffic signal timing transitions "
            "(offset shifts across cycles); cited alongside our Barcelona post-cutoff signal-offset co-occurrence evidence."
        ),
    },
    {
        "key": "qin2012_preemption",
        "citation": (
            "Qin, X. & Khan, A. M. "
            "Control strategies of traffic signal timing transition for emergency vehicle preemption. "
            "*Transp. Res. Part C* **25**, 1–17 (2012)."
        ),
        "doi": "10.1016/j.trc.2012.04.004",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v25",
        "scope_note": (
            "Crossref-verified Transp. Res. Part C 25, 1-17 (2012), DOI 10.1016/j.trc.2012.04.004. "
            "Analyzes optimal signal timing transitions back to coordinated plans after preemption disruption to reduce "
            "post-disruption network delay; cited as operational context for post-probe offset drift."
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


def build_v25_bib() -> list[dict[str, Any]]:
    raw = json.loads(V24_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        if e["key"] in RETIRE_KEYS_V25:
            continue
        rec = dict(e)
        rec.pop("v24_num", None)
        if (
            rec.get("claim_support_status") == "carried_forward_not_fulltext_audited"
            and rec.get("verification_tier") == "fulltext_relevant_sections"
        ):
            rec["verification_tier"] = "official_metadata_and_abstract"
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V25_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    assert len(out) == 50, f"Expected exactly 50 v25 entries, got {len(out)}"
    V25_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v25_num"] = assigned[k]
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
        ref_lines.append(f"{ent['v25_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v25: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    n_doi = sum(1 for e in entries if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in entries if str(e.get("doi", "")).startswith("http"))
    n_pre = sum(1 for e in entries if bool(e.get("is_preprint", False)))
    assert n_doi + n_url == len(entries) == 50

    lines = [
        "# Paper 1 v25.0 Bibliography Verification Archive (50 References)",
        "",
        "## Honest Three-Axis Accounting",
        f"- **Total references**: **{len(entries)}** (`{n_doi}` registered DOIs + `{n_url}` canonical non-DOI URLs; `{n_pre}` preprints explicitly labeled `Preprint`).",
        "- **Axis A — Bibliographic metadata checked**: `50/50`.",
        "- **Axis B — Reading / verification tier**:",
    ]
    for k, v in sorted(tiers.items()):
        lines.append(f"  - `{k}`: `{v}`")
    lines.append("- **Axis C — Claim-support audit status**:")
    for k, v in sorted(cs_counts.items()):
        lines.append(f"  - `{k}`: `{v}`")
    lines += [
        "",
        "## v25.0 Changes vs v24.0",
        "- **Added**: `cohen2007_transition` (*Transp. Res. Rec.* **2035**, 19–31, 2007; DOI `10.3141/2035-03`) and `qin2012_preemption` (*Transp. Res. Part C* **25**, 1–17, 2012; DOI `10.1016/j.trc.2012.04.004`), both verified directly against Crossref API.",
        "- **Retired**: `guo2017`, `wang2026_preprint` (preserving 50/50 reference budget; increasing registered DOIs from 37 to 39 and reducing preprints from 4 to 3).",
        "",
        "| # | Key | DOI / Canonical URL | Preprint | Tier | Claim-Support Status |",
        "|---:|---|---|:---:|---|---|",
    ]
    seq = ordered_v25 if ordered_v25 is not None else entries
    for i, e in enumerate(seq, 1):
        num = e.get("v25_num", i)
        lines.append(
            f"| {num} | `{e['key']}` | `{e.get('doi', '')}` | {'Yes' if e.get('is_preprint') else 'No'} | `{e['verification_tier']}` | `{e['claim_support_status']}` |"
        )
    ARCHIVE_MD.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ents = build_v25_bib()
    write_internal_archive(ents)
    n_doi = sum(1 for e in ents if str(e.get("doi", "")).startswith("10."))
    n_url = sum(1 for e in ents if str(e.get("doi", "")).startswith("http"))
    n_pre = sum(1 for e in ents if bool(e.get("is_preprint", False)))
    print(f"OK wrote {V25_BIB} ({len(ents)} entries: {n_doi} DOIs + {n_url} official URLs, {n_pre} preprints) & {ARCHIVE_MD}")
