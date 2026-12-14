#!/usr/bin/env python3
"""Build v19.0 focused 50-entry bibliography (`paper/v19_verified_bibliography.json`)
per Astra v18 §14 & §16:
  - Replaces 6 broad/redundant background entries (`ambuhl2020`, `mahmassani2013`,
    `boeing2019`, `godunov1959`, `nie2008`, `han2014`) with 3 officially verified
    nearest-neighbor works to hit the 50-reference *Nature Cities* guideline:
      1. Noaeen, M., Mohajerpoor, R., Far, B. H. & Ramezani, M. (2021, Transp. Res. Part C
         133:103407, DOI 10.1016/j.trc.2021.103407) — decentralized queue-spillback signal control.
      2. Han, Y., Han, Z., Ding, F., Li, F., Wang, H. & Wang, X. (2024, Comput.-Aided Civ.
         Infrastruct. Eng. 39:1354-1369, DOI 10.1111/mice.13144) — field-tested trajectory-driven
         spillover signal controller (13 intersections, before-after field evaluation).
      3. Wei, D. (2021, Proc. 38th ICML, PMLR 139:11035-11046) — decision-making under
         selective labels.
  - Preserves explicit preprint labels on `elhalabi2026_preprint` and `wang2026_preprint`.
  - Updates `ngsim2017` and `gou2025_traffident` scope notes per Astra §14.

Also writes `docs/audits/v19_bibliography_verification_archive.md` strictly separating
`verification_tier` (reading depth) from `claim_support_status`.
"""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
V18_BIB = ROOT / "paper/v18_verified_bibliography.json"
V19_BIB = ROOT / "paper/v19_verified_bibliography.json"
ARCHIVE_MD = ROOT / "docs/audits/v19_bibliography_verification_archive.md"

RETIRE_KEYS_V19 = {
    "ambuhl2020",
    "mahmassani2013",
    "boeing2019",
    "godunov1959",
    "nie2008",
    "han2014",
}

NEW_V19_ENTRIES: list[dict[str, Any]] = [
    {
        "key": "noaeen2021_spillback",
        "citation": (
            "Noaeen, M., Mohajerpoor, R., Far, B. H. & Ramezani, M. "
            "Real-time decentralized traffic signal control for congested urban networks "
            "considering queue spillbacks. *Transp. Res. Part C* **133**, 103407 (2021)."
        ),
        "doi": "10.1016/j.trc.2021.103407",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v19",
        "scope_note": (
            "Transp. Res. Part C 133:103407 (2021), DOI 10.1016/j.trc.2021.103407. "
            "Decentralized real-time signal control mitigating queue spillback in congested networks; "
            "contrasted against our cross-window, cross-approach accounting of withholding protection to observe feedback."
        ),
    },
    {
        "key": "han2024_field_spillover",
        "citation": (
            "Han, Y., Han, Z., Ding, F., Li, F., Wang, H. & Wang, X. "
            "Field-tested signal controller to mitigate spillover using trajectory data. "
            "*Comput.-Aided Civ. Infrastruct. Eng.* **39**, 1354–1369 (2024)."
        ),
        "doi": "10.1111/mice.13144",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v19",
        "scope_note": (
            "Comput.-Aided Civ. Infrastruct. Eng. 39(9):1354-1369 (2024), DOI 10.1111/mice.13144. "
            "Field-tested trajectory-driven spillover mitigation across 13 intersections (before-after field study, "
            "distinct from randomized switchbacks); prevents overclaiming novelty in linking trajectories to spillover control "
            "and sharpens our focus on the cross-window and cross-approach cost of withholding protection for feedback."
        ),
    },
    {
        "key": "wei2021_selective_labels",
        "citation": (
            "Wei, D. Decision-making under selective labels: optimal finite-domain policies and beyond. "
            "In *Proc. 38th Int. Conf. Mach. Learn. (PMLR)* **139**, 11035–11046 (2021)."
        ),
        "doi": "https://proceedings.mlr.press/v139/wei21a.html",
        "verification_tier": "official_metadata_and_abstract",
        "is_preprint": False,
        "bib_metadata_checked": True,
        "claim_support_status": "verified_for_specific_claim_in_v19",
        "scope_note": (
            "ICML 2021, PMLR 139:11035-11046, https://proceedings.mlr.press/v139/wei21a.html. "
            "Analyzes online decision policies balancing exploration under selective labels against utility; "
            "contrasted with coupled arterial queues where withholding protection alters post-window arrivals and competing approaches."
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


def build_v19_bib() -> list[dict[str, Any]]:
    raw = json.loads(V18_BIB.read_text(encoding="utf-8"))
    out: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for e in raw:
        if e["key"] in RETIRE_KEYS_V19:
            continue
        rec = dict(e)
        rec.pop("v18_num", None)
        if rec["key"] == "ngsim2017":
            rec["scope_note"] = (
                "FHWA ITS DataHub recommended dataset year 2016 (portal record created 2017), "
                "DOI 10.21949/1504477. Supports dataset provenance and year only; the Lankershim "
                "stop-to-move release heuristic is an author analysis rule, not endorsed by the dataset citation."
            )
        elif rec["key"] == "gou2025_traffident":
            rec["scope_note"] = (
                "NeurIPS 38 (2025), DOI 10.52202/085713-2796; project repository "
                "https://github.com/XAITraffic/XTraffic and author dataset portal "
                "https://www.kaggle.com/datasets/gpxlcj/xtraffic/ (evaluated months: May & Oct 2023; "
                "May, Oct & Nov 2024). Does not establish real-time version-arrival timestamps for catalog incident type."
            )
        out.append(rec)
        seen_keys.add(rec["key"])
    for ne in NEW_V19_ENTRIES:
        if ne["key"] not in seen_keys:
            out.append(dict(ne))
            seen_keys.add(ne["key"])
    assert len(out) == 50, f"Expected exactly 50 v19 entries, got {len(out)}"
    V19_BIB.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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
                ent["v19_num"] = assigned[k]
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
        ref_lines.append(f"{ent['v19_num']}. {cit}")
    ref_block = "\n".join(ref_lines) + "\n"
    assert "<!-- REFERENCES_AUTO -->" in body, "Missing <!-- REFERENCES_AUTO --> marker!"
    final_md = body.replace("<!-- REFERENCES_AUTO -->", ref_block)
    assert "[@" not in final_md, "Unresolved [@key] token remains!"
    return final_md, ordered


def write_internal_archive(
    entries: list[dict[str, Any]], ordered_v19: list[dict[str, Any]] | None = None
) -> None:
    tiers = Counter(e["verification_tier"] for e in entries)
    cs_counts = Counter(e["claim_support_status"] for e in entries)
    v19_map = {e["key"]: e["v19_num"] for e in (ordered_v19 or [])}
    lines = [
        "# Internal Bibliography Provenance & Reading-Scope Archive (v19.0)",
        "",
        "> **Editorial Status**: Non-submission internal provenance record (strictly outside submission SI). "
        "Explicitly separates two independent axes: (A) `verification_tier` (reading depth) and "
        "(B) `claim_support_status` (whether specific in-text claims were freshly audited versus carried forward). "
        "Sequential numbering (`50/50`) does NOT claim sentence-by-sentence full-text reading of every entry or "
        "exhaustive coverage of every adjacent paper. "
        "In v19.0, 6 redundant background entries (`ambuhl2020`, `mahmassani2013`, `boeing2019`, `godunov1959`, "
        "`nie2008`, `han2014`) were replaced with 3 officially verified nearest-neighbor works: "
        "`noaeen2021_spillback` (DOI `10.1016/j.trc.2021.103407`), `han2024_field_spillover` "
        "(DOI `10.1111/mice.13144`), and `wei2021_selective_labels` (`PMLR 139:11035-11046`). "
        "Both arXiv preprints (`elhalabi2026_preprint`, `wang2026_preprint`) are explicitly marked as preprints.",
        "",
        "## Exact Counts (Two Separate Axes — Never Conflated)",
        "",
        f"- Total entries in `paper/v19_verified_bibliography.json`: **{len(entries)}** "
        f"({len(ordered_v19) if ordered_v19 else len(entries)} cited sequentially in `manuscript_v19_nature_cities.md`)",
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
    for e in (ordered_v19 if ordered_v19 else entries):
        n = v19_map.get(e["key"], "—")
        lines.append(
            f"| {n} | `{e['key']}` | {'yes' if e.get('bib_metadata_checked') else 'no'} | "
            f"`{e['verification_tier']}` | `{e['claim_support_status']}` | "
            f"{'yes' if e.get('is_preprint') else 'no'} | `{e.get('doi','')}` | {e.get('scope_note','')} |"
        )
    ARCHIVE_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    bib = build_v19_bib()
    write_internal_archive(bib)
    print(f"Wrote {V19_BIB} ({len(bib)} entries) & {ARCHIVE_MD}")
