"""Read-only rendering for the v9 independent review; no manuscript edits."""
from pathlib import Path
import json
import fitz
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/pdfs/v9_original_review'
OUT.mkdir(parents=True, exist_ok=True)
receipt = {}
for name in ['manuscript_v9_nature_cities', 'supplementary_information_v9']:
    doc = fitz.open(ROOT / 'paper' / (name + '.pdf'))
    thumbs, outside = [], []
    for i, page in enumerate(doc):
        for block in page.get_text('dict')['blocks']:
            for line in block.get('lines', []):
                if line['bbox'][0] < 0 or line['bbox'][2] > page.rect.width:
                    outside.append(i + 1)
        pix = page.get_pixmap(matrix=fitz.Matrix(1.35, 1.35))
        img = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
        img.save(OUT / f'{name}_{i+1:02}.png')
        img.thumbnail((360, 510)); thumbs.append(img)
    for start in range(0, len(thumbs), 6):
        canvas = Image.new('RGB', (1140, 1100), '#d0d0d0')
        draw = ImageDraw.Draw(canvas)
        for k, im in enumerate(thumbs[start:start+6]):
            x, y = k % 3 * 380 + 10, k // 3 * 550 + 25
            canvas.paste(im, (x, y)); draw.text((x,y-18), str(start+k+1), fill='black')
        canvas.save(OUT / f'{name}_sheet{start//6+1}.png')
    receipt[name] = {'pages': len(doc), 'text_outside_page': outside}
for n in range(1, 7):
    img = Image.open(ROOT / f'paper/figures_v9/Fig{n}.png').convert('RGB')
    img.thumbnail((1800, 1800)); img.save(OUT / f'Fig{n}.png')
print(json.dumps(receipt, ensure_ascii=False))
