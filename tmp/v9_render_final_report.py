"""Render every review page and report physical page-boundary overflow."""
from pathlib import Path
import json
import fitz
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1]
pdf = root / 'output/pdf/paper1_v9_independent_review_and_revision_plan_20261205.pdf'
out = root / 'tmp/pdfs/v9_independent_review_render'
out.mkdir(parents=True, exist_ok=True)
doc = fitz.open(pdf)
thumbs, outside = [], []
for i, page in enumerate(doc):
    for block in page.get_text('blocks'):
        x0,y0,x1,y1 = block[:4]
        if x0 < -0.5 or y0 < -0.5 or x1 > page.rect.width + 0.5 or y1 > page.rect.height + 0.5:
            outside.append({'page':i+1,'bbox':[x0,y0,x1,y1],'text':block[4][:100]})
    pix = page.get_pixmap(matrix=fitz.Matrix(1.15,1.15))
    img = Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
    img.save(out/f'page_{i+1:03}.png')
    img.thumbnail((300,430)); thumbs.append(img)
for start in range(0,len(thumbs),8):
    sheet = Image.new('RGB',(1280,930),'#dddddd')
    draw = ImageDraw.Draw(sheet)
    for j,im in enumerate(thumbs[start:start+8]):
        x=(j%4)*320+10; y=(j//4)*465+25
        sheet.paste(im,(x,y)); draw.text((x,y-17),str(start+j+1),fill='black')
    sheet.save(out/f'contact_{start//8+1:02}.png')
receipt={'pages':len(doc),'bytes':pdf.stat().st_size,'outside_page':outside,'contacts':(len(doc)+7)//8}
(root/'docs/audits/paper1_v9_review_assets_20261205/report_render_receipt.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
