"""Typeset every retained Table 3 data row; no scientific calculation."""
from __future__ import annotations

import argparse
import html
from pathlib import Path
import re

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle


OBSERVATIONS = {
    "Uniform prior": "P",
    "Boundary counts": "C",
    "Boundary counts + two spatial-mean density zones": "CD",
}


def cell_markup(cell):
    """Render source exponents with the font's ordinary digits and minus sign."""
    superscripts = str.maketrans("⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "-0123456789")
    return re.sub(r"10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
                  lambda match: "10<super>" + match[1].translate(superscripts) + "</super>",
                  html.escape(cell))


def tables_from_markdown(text):
    tables, current = [], []
    for line in text.splitlines() + [""]:
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                current.append(cells)
        elif current:
            tables.append(current)
            current = []
    if len(tables) != 4 or [len(table) - 1 for table in tables] != [9] * 4:
        raise ValueError("all four nine-row source panels are required")
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--font-dir", type=Path, default=Path("C:/Windows/Fonts"))
    args = parser.parse_args()
    tables = tables_from_markdown(args.source.read_text(encoding="utf-8"))
    pdfmetrics.registerFont(TTFont("Arial", str(args.font_dir / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Arial-Bold", str(args.font_dir / "arialbd.ttf")))
    normal = ParagraphStyle("table", fontName="Arial", fontSize=7, leading=8.4)
    bold = ParagraphStyle("header", parent=normal, fontName="Arial-Bold")
    title_style = ParagraphStyle("title", parent=bold, leading=9)
    notes_style = ParagraphStyle("notes", parent=normal, leading=8.4)
    width, height, margin = 180 * mm, 170 * mm, 3 * mm
    args.output.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(args.output), pagesize=(width, height))
    c.setTitle("Extended Data Table 3 | Finite-candidate supply inference")
    c.setAuthor("")

    def paragraph(text, x, top, box_width, style=normal):
        p = Paragraph(text, style)
        _, h = p.wrap(box_width, height)
        p.drawOn(c, x, top - h)
        return top - h

    def panel(index, heading, headers, col_mm, x, top):
        box_width = sum(col_mm) * mm
        top = paragraph(heading, x, top, box_width, bold) - 2
        rows = [[Paragraph(html.escape(label).replace("\n", "<br/>"), bold)
                 for label in headers]]
        for original in tables[index][1:]:
            # Only shorten the repeated observation labels; preserve every numeric cell.
            row = list(original)
            row[1] = OBSERVATIONS[row[1]]
            rows.append([Paragraph(cell_markup(cell), normal) for cell in row])
        table = Table(rows, colWidths=[value * mm for value in col_mm])
        style = [
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 2),
            ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ("TOPPADDING", (0, 0), (-1, -1), .4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), .4),
            ("LINEABOVE", (0, 0), (-1, 0), .6, colors.black),
            ("LINEBELOW", (0, 0), (-1, 0), .5, colors.black),
            ("LINEBELOW", (0, -1), (-1, -1), .6, colors.black),
        ]
        table.setStyle(TableStyle(style))
        _, h = table.wrap(box_width, height)
        table.drawOn(c, x, top - h)
        return top - h

    top = paragraph("Extended Data Table 3 | Finite-candidate inference with represented "
                    "and unrepresented supply histories", margin, height - margin,
                    width - 2 * margin, title_style) - 7
    score_headers = ["Issue time\n(s)", "Observations", "State\nCRPS", "Severity\nCRPS",
                     "Recovery\nCRPS", "Overall\nCRPS", "Available\nobservations", "Effective\natoms"]
    score_widths = [14, 30, 23, 24, 23, 23, 19, 18]
    top = panel(0, "a  Represented history: marginal scores", score_headers,
                score_widths, margin, top) - 8
    top = panel(2, "c  Unrepresented history: marginal scores", score_headers,
                score_widths, margin, top) - 8
    left = panel(1, "b  Represented history: 95% interval containment",
                 ["Time\n(s)", "Obs.", "State\n/ 3", "Loss\n/ 1", "Future\n/ 3"],
                 [11, 17, 10, 14, 15], margin, top)
    right = panel(3, "d  Unrepresented history: continuous-state scores and containment",
                  ["Time\n(s)", "Obs.", "Reference\nstate CRPS", "Reference\noverall CRPS",
                   "CTM\nstate\n/ 3", "Ref.\nstate\n/ 3", "Loss\n/ 1", "Future\n/ 3"],
                  [11, 12, 18, 18, 9, 9, 11, 12], margin + 74 * mm, top)
    bottom = min(left, right) - 8
    notes = (
        "CRPS, continuous ranked probability score (lower is better). State averages three road "
        "inventories divided by 37.5 vehicles; severity is current capacity loss; recovery averages "
        "loss at 2,250, 2,450 and 2,650 s. Overall weights these components equally. All scores are "
        "dimensionless. P denotes the prior over eight equally weighted supply histories; C uses "
        "boundary counts; CD adds two spatial-mean density zones. Only observations available at the issue time enter "
        "inference; no sensor noise is added. Primary state truth and observations use the "
        "6.25-m/0.25-s cell transmission model (CTM). Reference-state evaluation changes only state "
        "truth, retaining predictions and observations. Containment uses unrounded central 95% "
        "weighted-CDF intervals without tolerance; intervals may be degenerate. In panels b and d, "
        "Loss and Future denote severity and recovery, respectively. Effective atoms "
        "measure finite weight support, not calibration. Each history is deterministic; repeated "
        "times and targets are not independent incidents. Full supply profiles, observation "
        "definitions and all source values accompany this table in Supplementary Information "
        "and Source Data."
    )
    bottom = paragraph(notes, margin, bottom, width - 2 * margin, notes_style)
    if bottom < margin:
        raise ValueError(f"table extends below the 170-mm page: bottom={bottom / mm:.2f} mm")
    c.showPage()
    c.save()
    print(f"36 data rows, one 180 x 170 mm page, 7 pt text; lower clearance {bottom / mm:.2f} mm")


if __name__ == "__main__":
    main()
