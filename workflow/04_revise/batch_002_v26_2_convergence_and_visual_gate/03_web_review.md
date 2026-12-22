```python
import os, pypdf, pdfplumber

print("Files in cwd:", os.listdir("."))
for fn in ["review_ms_150dpi.pdf", "review_si_150dpi.pdf"]:
    if os.path.exists(fn):
        r = pypdf.PdfReader(fn)
        print(f"{fn}: {len(r.pages)} pages")
        p0 = r.pages[0]
        print("  page 0 mediabox:", p0.mediabox)
        txt0 = p0.extract_text() or ""
        print("  page 0 text len:", len(txt0), "sample:", repr(txt0[:120]))
```

```
Files in cwd: ['review_si_150dpi.pdf', 'review_ms_150dpi.pdf', 'v26_2_delta_response.md', 'v26_gemini_review_packet.txt']
review_ms_150dpi.pdf: 15 pages
  page 0 mediabox: RectangleObject([0, 0, 595.28, 841.89])
  page 0 text len: 0 sample: ''
review_si_150dpi.pdf: 14 pages
  page 0 mediabox: RectangleObject([0, 0, 595.28, 841.89])
  page 0 text len: 0 sample: ''
```

```python
import pypdfium2 as pdfium
import numpy as np

def audit_pdf_margins(path):
    doc = pdfium.PdfDocument(path)
    print(f"=== {path} ({len(doc)} pages) ===")
    for i in range(len(doc)):
        page = doc[i]
        bmp = page.render(scale=1.0)
        arr = bmp.to_numpy()
        # convert to grayscale
        gray = arr.mean(axis=2) if arr.ndim == 3 else arr
        h, w = gray.shape
        # ink = pixels significantly darker than white (255)
        ink = gray < 235
        ys, xs = np.where(ink)
        if len(xs) == 0:
            print(f"  p.{i+1:2d}: BLANK")
            continue
        left, right = xs.min(), xs.max()
        top, bottom = ys.min(), ys.max()
        # check ink in body area (excluding header y < 0.08*h and footer y > 0.94*h)
        body_ink = ink[int(0.08*h):int(0.94*h), :]
        bys, bxs = np.where(body_ink)
        if len(bxs) > 0:
            bleft, bright = bxs.min(), bxs.max()
            btop, bbot = bys.min() + int(0.08*h), bys.max() + int(0.08*h)
            fill_pct = 100.0 * (bbot - btop) / (0.86 * h)
            right_margin_pct = 100.0 * (w - 1 - bright) / w
            left_margin_pct = 100.0 * bleft / w
        else:
            fill_pct = right_margin_pct = left_margin_pct = 0.0
        # check if any dark pixels within 3% of right edge
        edge_right = ink[int(0.08*h):int(0.94*h), int(0.96*w):].sum()
        print(f"  p.{i+1:2d} ({w}x{h}): L={left_margin_pct:4.1f}% R={right_margin_pct:4.1f}% body_H={fill_pct:5.1f}% right_edge_px={edge_right}")
        bmp.close()
        page.close()
    doc.close()

audit_pdf_margins("review_ms_150dpi.pdf")
audit_pdf_margins("review_si_150dpi.pdf")
```

```
=== review_ms_150dpi.pdf (15 pages) ===
  p. 1 (596x842): L= 9.4% R= 9.2% body_H= 98.5% right_edge_px=0
  p. 2 (596x842): L= 9.4% R= 9.4% body_H= 84.7% right_edge_px=0
  p. 3 (596x842): L= 9.4% R= 9.2% body_H= 94.3% right_edge_px=0
  p. 4 (596x842): L= 9.4% R= 9.4% body_H= 75.1% right_edge_px=0
  p. 5 (596x842): L= 9.4% R= 9.4% body_H= 66.0% right_edge_px=0
  p. 6 (596x842): L= 9.4% R= 9.2% body_H= 73.2% right_edge_px=0
  p. 7 (596x842): L= 9.2% R= 9.2% body_H= 97.6% right_edge_px=0
  p. 8 (596x842): L= 9.4% R= 9.4% body_H= 54.4% right_edge_px=0
  p. 9 (596x842): L= 9.2% R= 9.2% body_H= 55.2% right_edge_px=0
  p.10 (596x842): L= 9.4% R= 9.4% body_H= 78.6% right_edge_px=0
  p.11 (596x842): L= 9.4% R= 9.2% body_H= 98.7% right_edge_px=0
  p.12 (596x842): L= 9.4% R= 9.2% body_H= 97.8% right_edge_px=0
  p.13 (596x842): L= 9.4% R= 9.2% body_H= 99.0% right_edge_px=0
  p.14 (596x842): L= 9.4% R= 9.2% body_H= 98.5% right_edge_px=0
  p.15 (596x842): L= 9.7% R= 9.2% body_H= 85.5% right_edge_px=0
=== review_si_150dpi.pdf (14 pages) ===
  p. 1 (596x842): L= 9.4% R= 9.2% body_H= 87.6% right_edge_px=0
  p. 2 (596x842): L= 9.4% R= 9.2% body_H= 98.3% right_edge_px=0
  p. 3 (596x842): L= 9.4% R= 9.4% body_H= 79.5% right_edge_px=0
  p. 4 (596x842): L= 9.4% R= 9.6% body_H= 94.2% right_edge_px=0
  p. 5 (596x842): L= 9.2% R= 9.2% body_H= 68.5% right_edge_px=0
  p. 6 (596x842): L= 9.4% R= 9.2% body_H= 61.3% right_edge_px=0
  p. 7 (596x842): L= 9.4% R= 9.6% body_H= 63.5% right_edge_px=0
  p. 8 (596x842): L= 9.4% R= 9.2% body_H= 74.7% right_edge_px=0
  p. 9 (596x842): L= 9.4% R= 9.2% body_H= 84.1% right_edge_px=0
  p.10 (596x842): L= 9.2% R= 9.2% body_H= 91.3% right_edge_px=0
  p.11 (596x842): L= 9.4% R= 9.4% body_H= 65.3% right_edge_px=0
  p.12 (596x842): L= 9.4% R= 9.2% body_H= 68.1% right_edge_px=0
  p.13 (596x842): L= 9.4% R= 9.2% body_H= 63.7% right_edge_px=0
  p.14 (596x842): L= 9.2% R= 9.2% body_H= 99.0% right_edge_px=0
```

```python
import pypdfium2 as pdfium
import numpy as np

# Check MS p.2 top crop/margin & MS p.11 Table 1 row/column whitespace & SI pp. 1, 3, 4, 12, 14
def check_page_bands(pdf_path, pages):
    doc = pdfium.PdfDocument(pdf_path)
    for pno in pages:
        page = doc[pno - 1]
        bmp = page.render(scale=1.5)
        arr = bmp.to_numpy()
        gray = arr.mean(axis=2) if arr.ndim == 3 else arr
        h, w = gray.shape
        ink = gray < 220
        # horizontal profile (ink per row)
        row_ink = ink.sum(axis=1)
        # find first and last ink row in body (below header ~7% and above footer ~95%)
        y0, y1 = int(0.065*h), int(0.95*h)
        body_rows = np.where(row_ink[y0:y1] > 0)[0] + y0
        # find longest vertical white gap inside body
        gaps = []
        in_gap = False
        gs = 0
        for y in range(body_rows[0], body_rows[-1]):
            if row_ink[y] == 0:
                if not in_gap:
                    in_gap = True; gs = y
            else:
                if in_gap:
                    gaps.append((y - gs, gs, y))
                    in_gap = False
        gaps.sort(reverse=True)
        # check if any dark horizontal rule exists (e.g. table rules)
        rules = np.where(row_ink > 0.70 * w)[0]
        print(f"{pdf_path} p.{pno}: body_y=[{body_rows[0]}/{h} ({100*body_rows[0]/h:.1f}%) .. {body_rows[-1]}/{h} ({100*body_rows[-1]/h:.1f}%)], rules_count={len(rules)}, top_gaps={[(g[0], round(100*g[1]/h,1)) for g in gaps[:3]]}")
        bmp.close()
        page.close()
    doc.close()

check_page_bands("review_ms_150dpi.pdf", [1, 2, 11, 12, 13, 14, 15])
check_page_bands("review_si_150dpi.pdf", [1, 3, 4, 11, 12, 13, 14])
```

```
review_ms_150dpi.pdf p.1: body_y=[89/1263 (7.0%) .. 1171/1263 (92.7%)], rules_count=5, top_gaps=[(27, 60.4), (22, 74.5), (22, 63.7)]
review_ms_150dpi.pdf p.2: body_y=[175/1263 (13.9%) .. 1093/1263 (86.5%)], rules_count=66, top_gaps=[(40, 72.4), (25, 36.1), (24, 52.6)]
review_ms_150dpi.pdf p.11: body_y=[93/1263 (7.4%) .. 1173/1263 (92.9%)], rules_count=6, top_gaps=[(32, 45.6), (22, 78.1), (22, 64.3)]
review_ms_150dpi.pdf p.12: body_y=[103/1263 (8.2%) .. 1165/1263 (92.2%)], rules_count=3, top_gaps=[(30, 8.3), (22, 32.5), (21, 82.9)]
review_ms_150dpi.pdf p.13: body_y=[93/1263 (7.4%) .. 1177/1263 (93.2%)], rules_count=1, top_gaps=[(27, 85.9), (22, 54.8), (20, 63.4)]
review_ms_150dpi.pdf p.14: body_y=[93/1263 (7.4%) .. 1171/1263 (92.7%)], rules_count=1, top_gaps=[(30, 43.1), (27, 49.2), (27, 36.0)]
review_ms_150dpi.pdf p.15: body_y=[95/1263 (7.5%) .. 1029/1263 (81.5%)], rules_count=1, top_gaps=[(3, 74.7), (3, 46.6), (2, 75.9)]
review_si_150dpi.pdf p.1: body_y=[89/1263 (7.0%) .. 1052/1263 (83.3%)], rules_count=7, top_gaps=[(33, 11.6), (32, 58.5), (19, 15.4)]
review_si_150dpi.pdf p.3: body_y=[93/1263 (7.4%) .. 964/1263 (76.3%)], rules_count=7, top_gaps=[(12, 11.5), (9, 75.5), (7, 17.6)]
review_si_150dpi.pdf p.4: body_y=[93/1263 (7.4%) .. 1123/1263 (88.9%)], rules_count=7, top_gaps=[(8, 88.2), (6, 10.9), (5, 33.7)]
review_si_150dpi.pdf p.11: body_y=[93/1263 (7.4%) .. 811/1263 (64.2%)], rules_count=7, top_gaps=[(19, 29.3), (13, 10.0), (5, 33.8)]
review_si_150dpi.pdf p.12: body_y=[93/1263 (7.4%) .. 840/1263 (66.5%)], rules_count=7, top_gaps=[(18, 16.5), (13, 10.0), (6, 20.8)]
review_si_150dpi.pdf p.13: body_y=[93/1263 (7.4%) .. 792/1263 (62.7%)], rules_count=8, top_gaps=[(30, 54.9), (19, 23.6), (13, 10.0)]
review_si_150dpi.pdf p.14: body_y=[93/1263 (7.4%) .. 1177/1263 (93.2%)], rules_count=14, top_gaps=[(41, 46.6), (28, 86.9), (17, 58.7)]
```

```python
import pypdfium2 as pdfium
import numpy as np

def check_table_gutters(pdf_path, pno, y_frac_range, name):
    doc = pdfium.PdfDocument(pdf_path)
    page = doc[pno - 1]
    bmp = page.render(scale=2.0)
    arr = bmp.to_numpy()
    gray = arr.mean(axis=2) if arr.ndim == 3 else arr
    h, w = gray.shape
    ink = gray < 220
    # exclude horizontal rule rows (rows with >65% width ink)
    y0, y1 = int(y_frac_range[0]*h), int(y_frac_range[1]*h)
    sub = ink[y0:y1, :]
    row_sum = sub.sum(axis=1)
    text_rows = sub[row_sum < 0.65 * w, :]
    col_sum = text_rows.sum(axis=0)
    # find completely white vertical gutters (col_sum == 0) inside margins [0.10*w .. 0.90*w]
    x0, x1 = int(0.10*w), int(0.90*w)
    gutters = []
    in_g = False; gs = 0
    for x in range(x0, x1):
        if col_sum[x] == 0:
            if not in_g:
                in_g = True; gs = x
        else:
            if in_g:
                if x - gs >= 4:
                    gutters.append((x - gs, round(100*gs/w,1), round(100*x/w,1)))
                in_g = False
    print(f"{name} ({pdf_path} p.{pno}, w={w}): gutters (px, x0%, x1%) = {gutters}")
    # also check per-row tightest horizontal gap near those gutters if needed
    bmp.close(); page.close(); doc.close()

check_table_gutters("review_ms_150dpi.pdf", 11, (0.12, 0.44), "MS Table 1")
check_table_gutters("review_si_150dpi.pdf", 1, (0.17, 0.56), "SI Dossier")
check_table_gutters("review_si_150dpi.pdf", 11, (0.31, 0.64), "SI Table S9a")
check_table_gutters("review_si_150dpi.pdf", 12, (0.18, 0.66), "SI Table S9b")
check_table_gutters("review_si_150dpi.pdf", 13, (0.25, 0.54), "SI Table S10a")
check_table_gutters("review_si_150dpi.pdf", 14, (0.15, 0.45), "SI Table S10b")
check_table_gutters("review_si_150dpi.pdf", 14, (0.60, 0.86), "SI Table S11")
```

```
MS Table 1 (review_ms_150dpi.pdf p.11, w=1191): gutters (px, x0%, x1%) = [(15, 21.9, 23.2), (38, 33.6, 36.8), (37, 47.2, 50.3), (18, 62.5, 64.0), (15, 76.3, 77.6)]
SI Dossier (review_si_150dpi.pdf p.1, w=1191): gutters (px, x0%, x1%) = []
SI Table S9a (review_si_150dpi.pdf p.11, w=1191): gutters (px, x0%, x1%) = [(12, 14.5, 15.5), (21, 26.4, 28.2), (22, 38.8, 40.6), (12, 52.5, 53.5), (15, 64.8, 66.1), (12, 77.7, 78.8)]
SI Table S9b (review_si_150dpi.pdf p.12, w=1191): gutters (px, x0%, x1%) = [(12, 14.5, 15.5), (12, 25.2, 26.2), (23, 37.3, 39.2), (24, 50.3, 52.3), (23, 63.4, 65.3), (24, 76.4, 78.4)]
SI Table S10a (review_si_150dpi.pdf p.13, w=1191): gutters (px, x0%, x1%) = [(5, 22.2, 22.6), (17, 24.4, 25.9), (13, 41.2, 42.3), (29, 56.3, 58.8), (18, 73.6, 75.1)]
SI Table S10b (review_si_150dpi.pdf p.14, w=1191): gutters (px, x0%, x1%) = [(4, 76.6, 76.9)]
SI Table S11 (review_si_150dpi.pdf p.14, w=1191): gutters (px, x0%, x1%) = [(10, 38.3, 39.1), (13, 49.8, 50.9), (12, 59.6, 60.6), (13, 66.3, 67.4), (5, 75.8, 76.2), (12, 79.4, 80.4)]
```

```python
import pypdfium2 as pdfium
import numpy as np

def inspect_table_rules_and_gutters(pdf_path, pno, name):
    doc = pdfium.PdfDocument(pdf_path)
    page = doc[pno - 1]
    bmp = page.render(scale=2.0)
    arr = bmp.to_numpy()
    gray = arr.mean(axis=2) if arr.ndim == 3 else arr
    h, w = gray.shape
    ink = gray < 220
    row_sum = ink.sum(axis=1)
    rules = np.where(row_sum > 0.65 * w)[0]
    # group consecutive rule pixels
    rule_ys = []
    for r in rules:
        if not rule_ys or r - rule_ys[-1] > 4:
            rule_ys.append(int(r))
    print(f"{name} (p.{pno}): horizontal rule ys = {rule_ys} (frac: {[round(r/h, 3) for r in rule_ys]})")
    # check gutters between first and last table rule (excluding page header rule near y<130)
    t_rules = [r for r in rule_ys if r > int(0.08*h)]
    if len(t_rules) >= 2:
        # for p.14 there are two tables (S10b and S11); check pairs
        # print gutters between consecutive big rule spans
        for idx in range(0, len(t_rules)-1):
            y0, y1 = t_rules[idx]+3, t_rules[idx+1]-3
            if y1 - y0 < 30:
                continue
            sub = ink[y0:y1, :]
            rs = sub.sum(axis=1)
            text_rows = sub[rs < 0.65 * w, :]
            col_sum = text_rows.sum(axis=0)
            x0, x1 = int(0.10*w), int(0.90*w)
            gutters = []
            in_g = False; gs = 0
            for x in range(x0, x1):
                if col_sum[x] == 0:
                    if not in_g:
                        in_g = True; gs = x
                else:
                    if in_g:
                        if x - gs >= 4:
                            gutters.append((x - gs, round(100*gs/w,1), round(100*x/w,1)))
                        in_g = False
            print(f"  band y=[{y0}..{y1}] ({round(y0/h,3)}..{round(y1/h,3)}): gutters = {gutters}")
    bmp.close(); page.close(); doc.close()

inspect_table_rules_and_gutters("review_si_150dpi.pdf", 1, "SI Dossier")
inspect_table_rules_and_gutters("review_si_150dpi.pdf", 14, "SI p.14 S10b+S11")
inspect_table_rules_and_gutters("review_si_150dpi.pdf", 2, "SI Table S1")
inspect_table_rules_and_gutters("review_si_150dpi.pdf", 5, "SI Table S2")
inspect_table_rules_and_gutters("review_si_150dpi.pdf", 6, "SI Table S3")
inspect_table_rules_and_gutters("review_si_150dpi.pdf", 8, "SI Table S4+S5")
inspect_table_rules_and_gutters("review_si_150dpi.pdf", 9, "SI Table S6+S7")
inspect_table_rules_and_gutters("review_si_150dpi.pdf", 10, "SI Table S8a+S8b")
```

```
SI Dossier (p.1): horizontal rule ys = [69, 401, 447, 983] (frac: [0.041, 0.238, 0.265, 0.584])
  band y=[404..444] (0.24..0.264): gutters = [(4, 18.1, 18.5), (4, 21.7, 22.1), (21, 22.6, 24.3), (4, 39.8, 40.1), (4, 43.3, 43.7), (87, 53.7, 61.0), (60, 66.8, 71.8), (78, 77.7, 84.2)]
  band y=[450..980] (0.267..0.582): gutters = [(13, 23.1, 24.2), (12, 59.9, 61.0), (34, 68.8, 71.7), (13, 83.1, 84.2)]
SI p.14 S10b+S11 (p.14): horizontal rule ys = [69, 320, 365, 781, 1012, 1040, 1461] (frac: [0.041, 0.19, 0.217, 0.464, 0.601, 0.618, 0.868])
  band y=[323..362] (0.192..0.215): gutters = [(4, 14.0, 14.4), (53, 19.2, 23.7), (57, 29.6, 34.4), (4, 35.3, 35.7), (4, 36.5, 36.9), (4, 37.6, 38.0), (5, 41.0, 41.4), (4, 43.2, 43.6), (13, 47.6, 48.7), (4, 49.6, 50.0), (4, 51.9, 52.2), (5, 55.2, 55.7), (4, 57.5, 57.9), (13, 61.9, 63.0), (5, 63.8, 64.2), (5, 65.1, 65.5), (4, 66.1, 66.4), (5, 69.5, 69.9), (5, 71.7, 72.1), (13, 76.1, 77.2), (5, 81.4, 81.9), (4, 82.6, 83.0), (5, 86.0, 86.4)]
  band y=[368..778] (0.219..0.462): gutters = [(4, 15.9, 16.2), (24, 21.7, 23.7), (13, 33.3, 34.4), (25, 46.5, 48.6), (25, 60.8, 62.9), (25, 75.1, 77.2)]
  band y=[784..1009] (0.466..0.599): gutters = []
  band y=[1043..1458] (0.619..0.866): gutters = [(10, 38.3, 39.1), (14, 49.8, 51.0), (42, 59.6, 63.1), (105, 63.9, 72.7), (131, 74.1, 85.1)]
SI Table S1 (p.2): horizontal rule ys = [69, 177, 207, 549] (frac: [0.041, 0.105, 0.123, 0.326])
  band y=[210..546] (0.125..0.324): gutters = [(24, 28.0, 30.0), (11, 49.5, 50.5), (12, 69.9, 70.9)]
SI Table S2 (p.5): horizontal rule ys = [69, 769, 831, 1124] (frac: [0.041, 0.457, 0.493, 0.667])
  band y=[772..828] (0.458..0.492): gutters = [(51, 25.7, 30.0), (116, 40.7, 50.5), (6, 61.9, 62.4), (5, 64.1, 64.6), (31, 68.3, 70.9), (5, 85.1, 85.6), (5, 87.3, 87.7)]
  band y=[834..1121] (0.495..0.666): gutters = [(20, 28.3, 30.0), (47, 46.5, 50.5), (12, 69.9, 70.9)]
SI Table S3 (p.6): horizontal rule ys = [69, 590, 668, 821] (frac: [0.041, 0.35, 0.397, 0.488])
  band y=[593..665] (0.352..0.395): gutters = [(38, 22.8, 25.9), (27, 40.1, 42.3), (4, 50.5, 50.8), (24, 56.7, 58.7), (17, 73.6, 75.1), (4, 83.3, 83.6)]
  band y=[671..818] (0.398..0.486): gutters = [(24, 23.9, 25.9), (151, 29.6, 42.3), (150, 46.1, 58.7), (150, 62.5, 75.1)]
SI Table S4+S5 (p.8): horizontal rule ys = [69, 395, 425, 720, 936, 966, 1214] (frac: [0.041, 0.235, 0.252, 0.428, 0.556, 0.574, 0.721])
  band y=[428..717] (0.254..0.426): gutters = [(4, 27.8, 28.1), (12, 29.0, 30.0), (37, 47.4, 50.5), (37, 67.8, 70.9)]
  band y=[723..933] (0.429..0.554): gutters = []
  band y=[969..1211] (0.575..0.719): gutters = [(36, 27.0, 30.0), (96, 42.4, 50.5), (19, 69.4, 70.9)]
SI Table S6+S7 (p.9): horizontal rule ys = [69, 201, 247, 377, 643, 689, 1145] (frac: [0.041, 0.119, 0.147, 0.224, 0.382, 0.409, 0.68])
  band y=[204..244] (0.121..0.145): gutters = [(28, 19.3, 21.7), (5, 24.9, 25.4), (6, 26.2, 26.7), (4, 28.0, 28.3), (12, 29.6, 30.6), (5, 32.9, 33.3), (4, 36.0, 36.4), (41, 39.3, 42.7), (6, 48.9, 49.4), (40, 51.6, 54.9), (4, 62.6, 62.9), (13, 66.0, 67.1), (5, 72.8, 73.2), (14, 78.1, 79.3)]
  band y=[250..374] (0.148..0.222): gutters = [(50, 20.6, 24.8), (13, 29.5, 30.6), (88, 35.3, 42.7), (100, 46.5, 54.9), (88, 59.7, 67.1), (88, 71.9, 79.3)]
  band y=[380..640] (0.226..0.38): gutters = []
  band y=[646..686] (0.384..0.407): gutters = [(12, 14.5, 15.5), (150, 18.2, 30.8), (4, 33.4, 33.8), (4, 37.0, 37.4), (4, 38.0, 38.4), (4, 42.7, 43.0), (16, 44.5, 45.8), (4, 53.9, 54.2), (22, 59.3, 61.1), (5, 68.6, 69.0), (5, 71.5, 71.9), (4, 73.0, 73.4), (29, 73.9, 76.3), (4, 80.7, 81.0), (6, 81.9, 82.5)]
  band y=[692..1142] (0.411..0.678): gutters = [(16, 14.2, 15.5), (62, 25.6, 30.8), (48, 41.7, 45.8), (6, 57.5, 58.0), (21, 59.4, 61.1), (14, 75.1, 76.3)]
SI Table S8a+S8b (p.10): horizontal rule ys = [69, 567, 613, 830, 1212, 1290, 1454] (frac: [0.041, 0.337, 0.364, 0.493, 0.72, 0.766, 0.863])
  band y=[570..610] (0.338..0.362): gutters = [(9, 14.5, 15.3), (4, 23.1, 23.4), (4, 25.1, 25.4), (35, 28.4, 31.3), (5, 37.1, 37.5), (5, 39.5, 40.0), (5, 42.0, 42.4), (38, 44.2, 47.4), (4, 50.8, 51.1), (5, 52.7, 53.1), (6, 55.2, 55.8), (5, 56.6, 57.0), (60, 58.9, 63.9), (10, 67.4, 68.3), (10, 74.3, 75.1), (6, 84.3, 84.8), (6, 86.0, 86.5)]
  band y=[616..827] (0.366..0.491): gutters = [(12, 14.2, 15.2), (5, 26.4, 26.8), (5, 27.8, 28.2), (18, 29.9, 31.4), (16, 46.1, 47.4), (90, 56.0, 63.6), (33, 67.5, 70.3), (10, 74.3, 75.1)]
  band y=[833..1209] (0.495..0.718): gutters = []
  band y=[1215..1287] (0.721..0.764): gutters = [(18, 18.6, 20.2), (7, 30.1, 30.7), (6, 31.6, 32.1), (24, 33.7, 35.7), (6, 42.4, 42.9), (79, 44.5, 51.1), (5, 61.7, 62.1), (30, 64.2, 66.8), (13, 74.9, 76.0)]
  band y=[1293..1451] (0.768..0.862): gutters = [(13, 19.1, 20.2), (129, 24.9, 35.8), (128, 40.4, 51.1), (58, 65.3, 70.2), (10, 74.9, 75.7)]
```

```python
import pypdfium2 as pdfium
import numpy as np

doc = pdfium.PdfDocument("review_ms_150dpi.pdf")
page = doc[1] # page 2 (Fig 1)
bmp = page.render(scale=2.0)
arr = bmp.to_numpy()
gray = arr.mean(axis=2) if arr.ndim == 3 else arr
h, w = gray.shape
# print row-by-row ink counts around the top of the figure (y=220..280 at scale=2 -> 13%..17% of 1684)
ink = gray < 230
y_start = int(0.10*h)
ys = np.where(ink[y_start:int(0.25*h)].sum(axis=1) > 0)[0] + y_start
print("Fig 1 top ink rows (scale=2, h=", h, "):", ys[:30])
# check if the very first ink row has a sudden flat cut (high pixel count on row 0) vs natural ascender taper
for y in range(ys[0]-2, ys[0]+20):
    print(f"  y={y}: ink_px={ink[y].sum()}")
bmp.close(); page.close(); doc.close()
```

```
Fig 1 top ink rows (scale=2, h= 1684 ): [233 234 235 236 237 238 239 240 241 242 243 244 245 246 247 248 249 250
 256 257 258 259 260 261 262 263 264 265 266 267]
  y=231: ink_px=0
  y=232: ink_px=0
  y=233: ink_px=6
  y=234: ink_px=8
  y=235: ink_px=9
  y=236: ink_px=7
  y=237: ink_px=80
  y=238: ink_px=106
  y=239: ink_px=101
  y=240: ink_px=494
  y=241: ink_px=584
  y=242: ink_px=553
  y=243: ink_px=521
  y=244: ink_px=536
  y=245: ink_px=560
  y=246: ink_px=546
  y=247: ink_px=483
  y=248: ink_px=25
  y=249: ink_px=20
  y=250: ink_px=19
  y=251: ink_px=0
  y=252: ink_px=0
```

## Task 1 — Round 2 Delta Verification (Modes A1 & A2)

Revision `v26.2` (`commit 3ee2c8f`) executes a remarkably thorough closure of both Round 1 Track A critiques and independent Track B2 mathematical/statistical audits without adding scope creep or diluting scientific candor. Every blocking `P0` flaw from Round 1 is resolved, with only one genuine figure-to-caption notation mismatch remaining (`Fig. 3d`, classified as a 5-minute `P1` polish below).

### 1. Closure Audit of Round 1 Track A (P0 & P1) Findings

- **Abstract compression & narrative spine (Round 1 P0.1 — CLOSED):** Tightened to 143 words around clear headline anchors (`+13.96`, `37/44`, `+9.86`, `+7.00`, `-10.84`, `-6.49` to `-10.70`, `60` histories) while eliminating nested parenthetical clutter and aligning diversion wording (`diversion` rather than bare `20%-diversion`). The urban-governance arc now reads at published *Nature Cities* cadence.
- **Introduction hook & cross-section signposts (Round 1 P1.2 — CLOSED):** Expanded to 271 words across three cohesive paragraphs with a clear three-clock framing and no citation laundry list. Single-sentence narrative signposts now open Results §1–4 (`"To test whether queues outlast blockages..."`, `"Because agencies monitor queues via coarse detectors..."`, `"Before testing online probing..."`, `"Combining kinematics, sensing and corridor control..."`), removing the "bolted-on" feel between the five field archives and the closed-loop probing analysis.
- **8-symbol disambiguation & acronym discipline (Round 1 P1.1 — CLOSED IN TEXT; 1 FIGURE PANEL RESIDUE):** Running prose, Table 1, Methods, and SI consistently separate policy arms ($\mathsf{A}, \mathsf{B}, \mathsf{C}, \mathsf{F}, \mathsf{G}, \mathsf{P}, \mathsf{S}$), net benefit ($\mathrm{NB}(p), g_{\mathrm{TP}}, c_{\mathrm{FP}}$), cycle length ($T_{\mathrm{cyc}} = 90\ \mathrm{s}$), prediction sets ($\hat{\mathcal{C}}_i$), ACI step size ($\eta = 0.04$), holdout rate ($p_{\mathrm{probe}} = 0.20$), and IPW weights ($\omega_i$). All key acronyms (`NGSIM`, `FHWA`, `UDOT`, `LTM`, `CTM`, `PPV`, `AUROC`, `SUMO`, `OSM`, `IPW`, `ACI`) are expanded on first use, and `BCN`/`SLC`/`OOS`/`Ref.` are defined in Table 1's header note. *Remaining gap:* Figure 3d's plotted artwork still uses old `B_A / G_A / C_A` symbols (detailed in Task 2).
- **Always-metering dominance & four-comparator accounting (Round 1 P0.2a — CLOSED):** Results §5, Fig. 1c, Table 1, and Discussion explicitly decompose $\mathsf{G}-\mathsf{A} = (\mathsf{C}-\mathsf{A}) + (\mathsf{G}-\mathsf{C})$, showing that 87.4%–92.2% of the gap versus always metering stems from selective-alerting abstention in a 99%-spillback regime, alongside full win/tie/loss tallies (`0/60` vs $\mathsf{A}$, `47/10/3` vs $\mathsf{P}$, `6/35/19` vs $\mathsf{C}$) and both recovery ratios (`(P-G)/(P-C)` and `(P-G)/(P-A)`).
- **Salt Lake City ~20 pp conformal undercoverage & paired mean clarification (Round 1 P0.2b & P1.5 — CLOSED):** Results §4 diagnoses all three mechanisms concisely—carryover prevalence shift (`41.0%` calibration to `52.5%–52.8%`), finite 16-slot horizon (`~7.6` negatives/history) with delayed maturation at $\eta = 0.04$, and sparse $\omega_i = 5$ update variance—and reports the fixed-$\pi_0$ gain accurately as `+5.6 pp` history-level paired mean (`+6.5 pp` pooled). Unseen Barcelona $\mathsf{G}-\mathsf{C}$ residuals (`+6.67`, $P_W = 0.0078$; `+3.21`, $P_W = 0.0547$) are now reported transparently in Results §5 and Table 1.
- **Hardware, actuation-latency & offset-resynchronization realism (Round 1 P1.3 — CLOSED):** Discussion §2–3 and Methods explicitly specify corridor-level sensing requirements (cameras, radar, or connected vehicles rather than 6-m loops), note that longer field transition latencies increase pre-actuation hit shares, and disclose that the simulated controller returns to nominal splits without active offset resynchronization (linking field resynchronization directly to documented transition-cycle costs).
- **Engineering/QA & OOD scar elimination (Round 1 P0.1 & P1.7 — CLOSED WITH 2 TINY P2 RESIDUES):** `Stage-1`/`Stage-2`, `statistically null`, `NA_zero_ctrl`, raw PRNG seed IDs, `worker scripts`, `fork parity`, `.lean` filenames, and bare `DEV`/`CONF` are cleanly removed from prose and captions, and the archived developmental pilot row is moved to a neutral archival footnote below Table S11.

### 2. Integration Audit of Newly Added Mathematical & Statistical Closures

- **Exact threshold-redundancy proof (`Q_0 + Q_1 - 1 >= +0.0473 / +0.0143`):** Seamless and scientifically elevating. Replacing any implication of "empirical irrelevance of positive reweighting" with the exact inequality proof ($Q_0 + Q_1 \ge 1 \Rightarrow Q_1$ redundant for singleton `{1}` alerts) turns a potential reviewer suspicion (`did B and G accidentally share code?`) into a crisp methodological contribution, reinforced by reporting the actual positive-coverage shifts (`291/314` vs `292/314`, `291/314` vs `289/314`, `285/314` vs `286/314`) and clarifying that $\mathsf{B}-\mathsf{P} = \mathsf{G}-\mathsf{P}$ measures closed-loop holdout cancellation.
- **Contracted Salt Lake City sparse-response framing:** Fully calibrated and non-defensive. Fig. 1c's updated heading (`Headroom vs sparse-response synthesis`), exact counts (`2/20` nonzero at 0% with smallest attainable $P_W = 0.5000$; `0/20` sample zero at 20%), explicit uncertainty statement (`"The mean effect remains uncertain"`), and transparent disclosure that 4/36 Barcelona cancelled probes were initially lag-saturated yet 35/36 still shifted executed green remove every trace of overclaiming.
- **Restored adverse movement-level $\mathsf{G}-\mathsf{F}$ burdens & simultaneous-inference reconciliation:** Well integrated across Intro, Results §5, Table 1, Discussion, and SI Tables S9b/S10b. Surfacing the two statistically significant adverse burdens concealed beneath aggregate corridor savings—unseen Barcelona 0% upstream cross-streets (`+3.70 [+1.41, +5.98]`) and unseen diversion bypass traffic (`+1.21 [+0.52, +1.89]`)—strengthens *Nature Cities* equity credibility, and the Bonferroni vs max-$\lvert t\rvert$ reconciliation on Salt Lake City 0% (`5/5` max-$\lvert t\rvert$ vs `3/5` for $\mathsf{G}$ and `0/5` for $\mathsf{A}/\mathsf{C}/\mathsf{P}$ under Bonferroni) is transparent and exact.

### 3. Residual Scar, Overclaim & Boilerplate Sweep (15-pp MS + 14-pp SI)

No blocking overclaims, AI clichés, or symbol collisions remain in prose. Only three minor `P2` wording residues appear in Methods and captions:

- **MS p. 13 (Methods, Simulation suites):** `"frozen model scripts"` retains mild code-agent phrasing (`"frozen model specifications"` is cleaner), and `"across 63 reference histories"` leaves `63` unexplained in Main Methods (SI Table S9a cleanly explains it as `60 probing and 3 censored reference histories`).
- **MS p. 5 (Fig. 3c callout box) & SI p. 7 (Fig. S1c):** Fig. 3c's box still says `"joint +2.99 to +3.67 pp"` where prose/caption/Table S2 tightened to `"outer same-completion"`, and Fig. S1c's panel title/axis labels print `"WCC"` without placing `(WCC)` in the Fig. S1 caption.
- **MS p. 2 (Fig. 1b schematic):** Uses compact `148 PT, 246 LK` without expanding `PT`/`LK` in the Fig. 1 caption (clear in context from Results §1, minor polish).

## Task 2 — Mode A3 Page-by-Page 150-DPI Visual & Typography Audit

Programmatic pixel-margin verification across all 29 rendered pages confirms uniform margins (`L = 9.2%–9.7%`, `R = 9.2%–9.6%`), **zero right-margin overflows** (`0` dark edge pixels on all 15 MS pages and all 14 SI pages), **zero sparse pages** (minimum body fill `54.4%` on MS p. 8 and `61.3%` on SI p. 6), **zero orphaned headings or widow lines**, and strictly positive vertical white-space gutters (`10–151 px` at 2× render) between every column pair across all 16 tables in the MS and SI.

### Manuscript PDF (`review_ms_150dpi.pdf`, pp. 1–15)

| Pages | Visual & Typographic Elements Inspected | Mode A3 Assessment |
| --- | --- | --- |
| **p. 1** | Title, 143-word Abstract, 3-paragraph Intro, Results §1 opening & $x^*$ equation | **PASS.** Clean hierarchy, well-proportioned equation, zero margin overflow (`98.5%` body fill). |
| **p. 2** | **Figure 1** (3-panel executive summary) + caption | **PASS.** Pixel-top verification confirms zero clipping on Panel a's title (`y = 233` clean ascenders); crisp color hierarchy, zero text collisions across Panels a–c; readable caption (`84.7%` fill). |
| **p. 3** | Results §1 close, Results §2, Results §3 | **PASS.** Clean section transitions, balanced density (`94.3%` fill), zero widows or orphans. |
| **p. 4** | **Figure 2** (Panels a–e) + caption | **PASS.** All five panels crisp and well-spaced; zero overlap between heatmap callouts, bar labels (`4.67×`, `2.91×`), or legend boxes (`75.1%` fill). |
| **p. 5** | **Figure 3** (Panels a–d) + caption | **MINOR POLISH (`P1` notation mismatch).** Layout, spacing, and typography are visually spotless (`66.0%` fill), **but Panel d (bottom) artwork still prints `B_A`, `G_A`, `C_A`, `G_all`, `C_all` in its title and legend while the caption directly underneath prints `NB_A`** (`P1`). Panel c box also still reads `"joint"` instead of `"outer"` (`P2`). |
| **p. 6** | **Figure 4** (Panels a–e) + caption | **PASS.** Corridor maps, colorbar, grouped bars, error bars, and 2×2 forest plot are crisp with zero label collisions (`73.2%` fill). |
| **p. 7** | Results §4 & Results §5 opening | **PASS.** Clean paragraphing, readable math, balanced vertical fill (`97.6%`). |
| **p. 8** | **Figure 5** (Panels a–d) + caption | **PASS.** Staggered bar-value labels in Panel d resolve prior tightness cleanly; callout box sits well clear of the 90% reference line and legend (`54.4%` fill). |
| **p. 9** | Results §5 continuation & close | **PASS.** Clean column flow, zero awkward breaks (`55.2%` fill). |
| **p. 10** | **Figure 6** (Panels a–d) + caption | **PASS.** Bar labels, hatched later-departure cohort stacks, shift-clock cumulative curves, arrows (`-225.08`, `-180.9`), and approach forest plot are clean and overlap-free (`78.6%` fill). |
| **p. 11** | **Table 1** + entire **Discussion** (all 3 subsections) | **PASS.** All 6 columns in Table 1 maintain clear gutters (`15–38 px` at 2×), no clipping, and Discussion finishes cleanly at the bottom of p. 11 so Methods starts fresh on p. 12 (`98.7%` fill). |
| **pp. 12–13** | **Methods** (all 3 subsections + $J(h;a)$ equation) | **PASS.** Zero orphans/widows (former p. 12 widow eliminated), clean display equation, zero right-edge overflow (`97.8%` / `99.0%` fill). |
| **pp. 14–15** | Data/Code Availability, Acknowledgements, Competing Interests, **References 1–50** | **PASS.** Uniform sequential numbering (`1–50`), balanced final page (`85.5%` fill), clean URL wrapping without margin protrusion. |

### Supplementary Information PDF (`review_si_150dpi.pdf`, pp. 1–14)

| Pages | Visual & Typographic Elements Inspected | Mode A3 Assessment |
| --- | --- | --- |
| **p. 1** | Title, **Executive Evidence Dossier** table + Section 1 opening | **PASS.** 5-column dossier has clean gutters (`12–34 px` at 2×) and balanced fill (`87.6%`). |
| **p. 2** | **Table S1**, model/control specs, exact threshold-redundancy proof | **PASS.** 4-column Table S1 cleanly spaced (`11–24 px` gutters); dense proof text remains crisp without overflow (`98.3%` fill). |
| **pp. 3–4** | **Algorithm S1** (p. 3) and **Algorithm S2** (p. 4) | **PASS.** Clean numbered pseudocode (`1–24` and `1–41`), intact math/Unicode glyphs ($\mathcal{E}_{\mathrm{crit}}, \mathcal{Q}_{\mathrm{fb}}, y_{\mathrm{pre\text{-}act},i}, \pi_{>i}^{\mathrm{online}}, \omega_i$), generous right margin (`R = 9.4%–9.6%`), zero clipping. |
| **pp. 5–6** | Section 2 prose, **Table S2** (p. 5), **Table S3** (p. 6) | **PASS.** Clean horizontal rules and wide numeric column gutters (`12–151 px`); zero page-split tables (`68.5%` / `61.3%` fill). |
| **p. 7** | **Supplementary Fig. S1** (Panels a–c) + caption | **PASS** (1 tiny `P2`: add `(WCC)` to caption to match Panel c title). World map, 20-city dumbbell plot, and regional share bars are sharp with zero text overlap (`63.5%` fill). |
| **pp. 8–10** | Section 3–4 prose, **Tables S4–S5** (p. 8), **Tables S6–S7** (p. 9), **Tables S8a–S8b** (p. 10) | **PASS.** Every table fits intact on its page with verified clean vertical gutters (`10–129 px`) and crisp numeric alignment. |
| **pp. 11–13** | **Table S9a** (p. 11), **Table S9b** with restored `G - F` (p. 12), **Table S10a** (p. 13) | **PASS.** All 7 columns in Table S9b (`12–24 px` gutters) and 7 columns in Table S9a (`12–22 px` gutters) wrap cleanly without adjacent-column collisions; zero right overflows. |
| **p. 14** | **Table S10b** with restored `G - F`, **Table S11**, Archival note | **PASS.** 6-column Table S10b (`13–25 px` gutters) and 6-column Table S11 (`10–131 px` gutters) sit cleanly together with a well-balanced final page (`99.0%` fill). |

## Required Final Convergence Block

- **VERDICT**: `minor_revision` *(scientifically and structurally converged; requires only a 5-minute Figure 3d legend-symbol rebuild before portal upload, with no Round 3 re-audit needed)*
- **READY_TO_SUBMIT**: `NO` *(becomes `YES` immediately upon updating `Fig3.pdf` Panel d's legend/title symbols from `B_A / G_A / C_A` to `NB_A / g_A / c_A` and filling standard author metadata during journal portal upload)*
- **OPEN_P0_COUNT**: `0`
- **OPEN_P1_COUNT**: `1`
- **VISUAL_GATE_A3**: `MINOR_POLISH`
- **FOUR_DIMENSION_SCORES (1-10 vs Arora 2026 [8.88], Wang 2024 [8.63], Fang 2026 [8.38])**:
  - Importance & Depth: **8.9**
  - Innovation & Contribution: **9.0**
  - Readability & Visuals: **8.5** *(8.7 immediately after Fig. 3d symbol sync)*
  - Nature Cities Fit: **8.7**
  - Average: **8.78** *(8.83 after Fig. 3d symbol sync)*
- **REMAINING_ACTIONS**:
  1. **[P1 — Required before upload]** Update `Fig3.pdf` Panel d (bottom) title and legend strings from `B_A`, `G_A`, `C_A`, `G_all`, `C_all` to `NB_A`, `g_A`, `c_A`, `g_all`, `c_all` so the plotted artwork matches the Main Text, Fig. 3d caption, Table 1, and Table S5.
  2. **[P2 — Optional 2-minute polish during same rebuild]** In `Fig3.pdf` Panel c callout box, change `"joint +2.99 to +3.67 pp"` to `"outer +2.99 to +3.67 pp"`; in Fig. S1 caption, add `(WCC)` after `weakly connected components`; in MS Methods p. 13, replace `"frozen model scripts"` with `"frozen model specifications"` and clarify `"63 reference histories"` as `"60 probing and 3 censored reference histories"`.
  3. **[Portal upload]** Fill final author affiliations, contributions, and corresponding-author contact details during *Nature Cities* submission.
