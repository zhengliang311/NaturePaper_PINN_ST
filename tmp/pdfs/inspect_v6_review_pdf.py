from pathlib import Path
import json
import fitz
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[2]
pdf = root / 'tmp/pdfs/v6_review.pdf'
pages = root / 'tmp/pdfs/v6_review_pages'
out = root / 'tmp/pdfs/v6_review_sheets'
out.mkdir(parents=True, exist_ok=True)
files = sorted(pages.glob('page-*.png'), key=lambda p: int(p.stem.split('-')[-1]))
doc = fitz.open(pdf)
if len(files) != len(doc):
    raise RuntimeError(f'Rendered {len(files)} of {len(doc)} pages')
bad = []
for i, page in enumerate(doc):
    for block in page.get_text('dict')['blocks']:
        for line in block.get('lines', []):
            for span in line['spans']:
                x0, y0, x1, y1 = span['bbox']
                if x0 < 15 or y0 < 10 or x1 > page.rect.width - 15 or y1 > page.rect.height - 10:
                    bad.append({'page': i+1, 'bbox': span['bbox'], 'text': span['text']})
cells = []
for i, path in enumerate(files):
    im = Image.open(path).convert('RGB')
    im.thumbnail((380, 540))
    cell = Image.new('RGB', (400, 570), '#e9edf2')
    cell.paste(im, ((400-im.width)//2, 8))
    ImageDraw.Draw(cell).text((12, 551), f'PAGE {i+1}', fill='black')
    cells.append(cell)
for start in range(0, len(cells), 6):
    sheet = Image.new('RGB', (1200, 1140), 'white')
    for j, cell in enumerate(cells[start:start+6]):
        sheet.paste(cell, ((j%3)*400, (j//3)*570))
    sheet.save(out / f'sheet_{start+1:02d}.png')
text = '\n'.join(p.get_text() for p in doc)
print(json.dumps({'pages': len(doc), 'rendered':len(files), 'outside_page_margin':bad,
                  'replacement_chars':text.count('\ufffd'),
                  'first_page_excerpt': doc[0].get_text()[:180]}, ensure_ascii=False))
