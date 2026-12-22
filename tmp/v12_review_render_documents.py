"""Render existing submission PDFs for this read-only review."""
from pathlib import Path
import json
import fitz
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1]
out = root / 'tmp/pdfs/v12_original_review_20261208'
out.mkdir(parents=True, exist_ok=True)
receipt = {}
for name in ['manuscript_v12_nature_cities', 'supplementary_information_v12']:
    doc = fitz.open(root/'paper'/f'{name}.pdf')
    thumbs, outside = [], []
    for i, page in enumerate(doc):
        for b in page.get_text('blocks'):
            if b[0] < -0.5 or b[1] < -0.5 or b[2] > page.rect.width+0.5 or b[3] > page.rect.height+0.5:
                outside.append(i+1)
        pix = page.get_pixmap(matrix=fitz.Matrix(1.25,1.25))
        im = Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
        im.save(out/f'{name}_{i+1:02}.png')
        im.thumbnail((360,510)); thumbs.append(im)
    for start in range(0,len(thumbs),6):
        sheet=Image.new('RGB',(1140,1100),'#dddddd'); draw=ImageDraw.Draw(sheet)
        for j,im in enumerate(thumbs[start:start+6]):
            x=(j%3)*380+10; y=(j//3)*550+25
            sheet.paste(im,(x,y)); draw.text((x,y-18),str(start+j+1),fill='black')
        sheet.save(out/f'{name}_sheet{start//6+1}.png')
    receipt[name]={'pages':len(doc),'outside_physical_page':outside}
for i in range(1,6):
    im=Image.open(root/f'paper/figures_v12/Fig{i}.png').convert('RGB')
    im.thumbnail((1800,1800)); im.save(out/f'Fig{i}.png')
print(json.dumps(receipt))

