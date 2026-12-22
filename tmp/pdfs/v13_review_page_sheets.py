from pathlib import Path
import sys
import fitz
from PIL import Image, ImageDraw

out = Path('tmp/pdfs/v13_review_visual_20261208')
out.mkdir(parents=True, exist_ok=True)
for name in sys.argv[1:]:
    p = Path(name)
    doc = fitz.open(p)
    for start in range(0,len(doc),8):
        sheet = Image.new('RGB',(1280,956),'#dde1e6')
        draw = ImageDraw.Draw(sheet)
        for i in range(start,min(start+8,len(doc))):
            pg = doc[i]; px=pg.get_pixmap(matrix=fitz.Matrix(.87,.87), alpha=False)
            im=Image.frombytes('RGB',(px.width,px.height),px.samples); im.thumbnail((306,445))
            x=(i-start)%4*320+6; y=(i-start)//4*478+20
            sheet.paste(im,(x,y)); draw.text((x,y-15),str(i+1),fill='black')
        sheet.save(out/f'{p.stem}_{start+1}.png')
    print(p.name,len(doc),'pages, pages without extractable text:',[i+1 for i,pg in enumerate(doc) if not pg.get_text().strip()])
