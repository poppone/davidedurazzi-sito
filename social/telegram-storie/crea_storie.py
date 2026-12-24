import json, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
F='/mnt/project-files/'
B=lambda s: ImageFont.truetype(F+'Outfit-Bold.ttf', s)
R=lambda s: ImageFont.truetype(F+'InstrumentSans-Regular.ttf', s)
SB=lambda s: ImageFont.truetype(F+'InstrumentSans-Bold.ttf', s)
voci=json.load(open(sys.argv[1])); out=sys.argv[2]
W,H=1080,1920
# background drawn once
bg=Image.new('RGB',(W,H),(6,10,20)); d=ImageDraw.Draw(bg)
for y in range(H):
    t=y/H; d.line([(0,y),(W,y)],fill=(int(6+10*t),int(12+20*(1-abs(t-.45)*2)),int(24+50*(1-abs(t-.45)*2))))
glow=Image.new('RGB',(W//4,H//4),(0,0,0)); gd=ImageDraw.Draw(glow)
gd.ellipse([-60,330,200,560],fill=(90,40,10)); glow=glow.filter(ImageFilter.GaussianBlur(30)).resize((W,H))
bg=Image.blend(bg,Image.composite(glow,bg,Image.new('L',(W,H),255)),.0); 
from PIL import ImageChops; bg=ImageChops.add(bg,glow)
def wrap(d,txt,font,maxw):
    words=txt.split(); lines=[]; cur=''
    for w in words:
        t=(cur+' '+w).strip()
        if d.textlength(t,font=font)<=maxw: cur=t
        else: lines.append(cur); cur=w
    lines.append(cur); return lines
def ctext(d,y,txt,font,fill,stroke=0):
    w=d.textlength(txt,font=font); d.text(((W-w)/2,y),txt,font=font,fill=fill,stroke_width=stroke,stroke_fill=(0,0,0))
for i,v in enumerate(voci):
    im=bg.copy(); d=ImageDraw.Draw(im)
    gaming=i>=14
    cat='GAMING' if gaming else 'AUTO'
    # badge
    bt='OFFERTA DEL GIORNO · '+cat; f=SB(40); bw=d.textlength(bt,font=f)+80
    d.rounded_rectangle([(W-bw)/2,250,(W+bw)/2,330],radius=40,fill=(255,138,61)); ctext(d,262,bt,f,(15,15,20))
    title=v['titolo'].split(' (')[0].upper()
    size=118
    while True:
        tf=B(size); lines=wrap(d,title,tf,940)
        if len(lines)<=4 or size<70: break
        size-=8
    y=520
    for ln in lines:
        ctext(d,y,ln,tf,(240,242,250),stroke=5); y+=int(size*1.08)
    y+=50
    for ln in wrap(d,v['perche'],R(52),900):
        ctext(d,y,ln,R(52),(200,206,225)); y+=66
    # CTA box
    top=1370
    d.rounded_rectangle([90,top,990,top+330],radius=40,fill=(42,171,238))
    # arrow up triangle
    d.polygon([(540,top+30),(500,top+80),(580,top+80)],fill=(255,255,255))
    ctext(d,top+95,'LINK IN BIO',B(92),(255,255,255))
    ctext(d,top+205,'oppure storia in evidenza "Offerte"',SB(40),(235,245,255))
    ctext(d,top+260,'canale Telegram gratis',R(36),(225,240,255))
    ctext(d,1770,'@offerteautogaming · un\'offerta ogni giorno',SB(40),(200,206,225))
    im.save(f'{out}/offerta-{i:02d}.jpg',quality=88)
