from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
out=Path(__file__).resolve().parent
scale=3
im=Image.new('RGB',(2560*scale,1440*scale),'#f7f5f0')
d=ImageDraw.Draw(im)
def text(value,x,y,size,font,spacing=0,color='#181818'):
    f=ImageFont.truetype(font,size*scale)
    x*=scale
    baseline=y*scale-d.textbbox((0,0),value,font=f,anchor="ls")[1]
    for i,ch in enumerate(value):
        d.text((x,baseline),ch,font=f,fill=color,anchor='ls')
        advance=f.getlength(value[i:i+2])-f.getlength(value[i+1:i+2]) if i+1<len(value) else f.getlength(ch)
        x+=advance+spacing*size*scale
    return x/scale
georgia='/System/Library/Fonts/Supplemental/Georgia.ttf'
arial='/System/Library/Fonts/Supplemental/Arial.ttf'
d.line((620*scale,565*scale,1940*scale,565*scale),fill='#181818',width=scale)
text('UNE EXPÉRIENCE PERSONNELLE EN FRANÇAIS',620,594,18,arial,.09,'#6f6c66')
right=text('Niel Parle',620,644,160,georgia,-.065)
text('J’apprends le français en public.',620,808,42,georgia,0,'#6f6c66')
d.line((620*scale,875*scale,1940*scale,875*scale),fill='#cfcbc2',width=scale)
im=im.resize((2560,1440),Image.Resampling.LANCZOS)
im.save(out/'niel-parle-youtube-banner-final.png')
im.crop((507,509,2053,932)).save(out/'niel-parle-youtube-banner-mobile-preview.png')
print(f'Exported 2560 × 1440; Georgia regular; title tracking -10.4px (-.065em at 160px); title right edge {right:.1f}px')
