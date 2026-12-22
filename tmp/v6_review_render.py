from pathlib import Path
import fitz
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
out = ROOT / 'tmp/pdfs/v6_independent_review'
out.mkdir(parents=True, exist_ok=True)
for label, name in [('main','manuscript_v6_nature_cities.pdf'),('si','supplementary_information_v6.pdf')]:
    doc = fitz.open(ROOT / 'paper' / name)
    thumbs = []
    for i, page in enumerate(doc):
        pix = page.get_pixmap(matrix=fitz.Matrix(0.75,0.75), alpha=False)
        img = Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
        img.thumbnail((360,500))
        cell=Image.new('RGB',(380,530),'#e5e7eb')
        cell.paste(img,((380-img.width)//2,20))
        ImageDraw.Draw(cell).text((10,510),f'{label} page {i+1}', fill='black')
        thumbs.append(cell)
    for start in range(0,len(thumbs),6):
        sheet=Image.new('RGB',(1140,1060),'white')
        for j,im in enumerate(thumbs[start:start+6]): sheet.paste(im,((j%3)*380,(j//3)*530))
        sheet.save(out/f'{label}_{start+1}.png')
    print(label,len(doc))
