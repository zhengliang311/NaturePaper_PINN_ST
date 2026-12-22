"""Render existing manuscripts for independent layout review, without modifying them."""
from pathlib import Path
import fitz
from PIL import Image, ImageDraw
R=Path(__file__).resolve().parents[1]
out=R/'tmp/pdfs/v7_original_review'
out.mkdir(parents=True,exist_ok=True)
for name in ['manuscript_v7_nature_cities','supplementary_information_v7']:
    doc=fitz.open(R/'paper'/f'{name}.pdf')
    print(name,'pages',len(doc))
    thumbs=[]
    for i,page in enumerate(doc):
        pix=page.get_pixmap(matrix=fitz.Matrix(1.3,1.3))
        img=Image.frombytes('RGB',[pix.width,pix.height],pix.samples)
        img.save(out/f'{name}_{i+1:02}.png')
        img.thumbnail((360,510))
        thumbs.append(img)
    for start in range(0,len(thumbs),6):
        sheet=Image.new('RGB',(1140,1100),'#d0d0d0');d=ImageDraw.Draw(sheet)
        for k,im in enumerate(thumbs[start:start+6]):
            x=(k%3)*380+10;y=(k//3)*550+25
            sheet.paste(im,(x,y));d.text((x,y-18),str(start+k+1),fill='black')
        sheet.save(out/f'{name}_sheet{start//6+1}.png')
for n in range(1,6):
    im=Image.open(R/f'paper/figures_v7/Fig{n}.png').convert('RGB')
    im.thumbnail((1600,1600));im.save(out/f'Fig{n}.png')
