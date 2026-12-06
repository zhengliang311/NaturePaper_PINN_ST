"""Render the new review only; never mutate the scientific manuscript."""
from pathlib import Path
import json
import fitz
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[3]
pdf = root / 'output/pdf/paper1_v10_1_independent_review_and_revision_plan_20261206.pdf'
out = root / 'tmp/pdfs/v10_1_independent_review_render'
out.mkdir(parents=True, exist_ok=True)
doc = fitz.open(pdf)
thumbs, outside = [], []
for i, page in enumerate(doc):
    for block in page.get_text('blocks'):
        x0, y0, x1, y1 = block[:4]
        if x0 < -0.5 or y0 < -0.5 or x1 > page.rect.width + 0.5 or y1 > page.rect.height + 0.5:
            outside.append({'page': i+1, 'bbox': [x0,y0,x1,y1], 'text': block[4][:100]})
    pix = page.get_pixmap(matrix=fitz.Matrix(1.15,1.15))
    img = Image.frombytes('RGB', [pix.width,pix.height], pix.samples)
    img.save(out/f'page_{i+1:03}.png')
    img.thumbnail((350,500))
    thumbs.append(img)
for start in range(0,len(thumbs),6):
    sheet = Image.new('RGB',(1140,1080),'#dddddd')
    draw = ImageDraw.Draw(sheet)
    for j,im in enumerate(thumbs[start:start+6]):
        x=(j%3)*380+12; y=(j//3)*540+25
        sheet.paste(im,(x,y)); draw.text((x,y-17),str(start+j+1),fill='black')
    sheet.save(out/f'contact_{start//6+1:02}.png')
receipt={'pages':len(doc),'bytes':pdf.stat().st_size,'outside_physical_page':outside,
         'contacts':(len(doc)+5)//6,'visual_review':'pending'}
(Path(__file__).parent/'report_render_receipt.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
