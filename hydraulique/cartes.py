"""Composer le plan cartographique et assembler le visualiseur autonome, sans fond en ligne."""
import base64
import io
import json
from pathlib import Path

import contourpy
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).parent
OUT=ROOT/"resultats"
m=json.loads((OUT/"simulation.json").read_text())
c=np.load(OUT/"couches.npz")
palette=[(-3,"afbfab"),(0,"bfcebc"),(2,"d4e1c8"),(5,"e8e6c7"),(10,"e8d2a8"),
         (20,"d8b586"),(40,"bc936e"),(80,"9a7661"),(150,"765c52")]

def font(size,serif=False):
    return ImageFont.truetype("Georgia.ttf" if serif else "Arial.ttf",size)
def terrain(z,facteur,detail=False):
    colors=np.array([list(bytes.fromhex(s)) for _,s in palette])
    stops=[a for a,_ in palette]
    ok=np.isfinite(z)
    z=np.where(ok,z,np.nanmedian(z))
    gy,gx=np.gradient(z)
    ombre=np.clip((gx+gy)*13,-45,40)
    rgb=np.stack([np.interp(z,stops,r)+ombre for r in colors.T],axis=-1)
    rgb[~ok]=[173,186,181]
    pic=Image.fromarray(np.uint8(np.clip(rgb,0,255))).resize(
        (z.shape[1]*facteur,z.shape[0]*facteur),Image.Resampling.BICUBIC)
    crayon=ImageDraw.Draw(pic,"RGBA")
    cg=contourpy.contour_generator(z=np.ma.array(z,mask=~ok))
    levels=list(range(-2,11,1 if detail else 2))+list(range(15,151,5))
    for niveau in levels:
        for seg in cg.lines(niveau):
            if len(seg)<(6 if detail else 14):
                continue
            pts=[(round((x+.5)*facteur),round((y+.5)*facteur)) for x,y in seg]
            crayon.line(pts,fill=(82,65,40,100 if niveau%5==0 else 50),
                        width=2 if detail and niveau%5==0 else 1)
    return pic
def repere(p,x,y,texte,size):
    d=ImageDraw.Draw(p)
    d.ellipse((x-2,y-2,x+2,y+2),fill="#294338")
    bbox=d.textbbox((0,0),texte,font=font(size))
    tx=x+6 if x+bbox[2]+10<p.width else x-6-bbox[2]
    d.text((tx,y-size-1),texte,font=font(size),fill="#24382a",stroke_width=2,stroke_fill="#ede9d2")
def echelle(im,metres,px):
    d=ImageDraw.Draw(im,"RGBA")
    y=im.height-28
    d.rounded_rectangle((12,y-19,px+36,y+17),radius=4,fill=(247,247,230,223))
    d.line((21,y+7,21+px,y+7),fill="#263d36",width=3)
    d.text((21,y-15),metres,font=font(15),fill="#263d36")

globalmap=terrain(c["terrain"],1)
d=ImageDraw.Draw(globalmap)
d.rectangle((m["x"],m["y"],m["x"]+m["taille"],m["y"]+m["taille"]),outline="#974426",width=4)
for l in m["communes"]:
    if l["nom"] in {"Calais","Fréthun","Coulogne","Guînes","Ardres","Marck","Guemps","Coquelles","Les Attaques"}:
        repere(globalmap,l["x"],l["y"],l["nom"],17)
echelle(globalmap,"2 km",100)
plan=Image.new("RGB",(1040,1080),"#faf7ed")
pd=ImageDraw.Draw(plan)
pd.text((40,24),"Relief du Calaisis",font=font(52,True),fill="#173d36")
pd.text((42,92),"Modèle du terrain IGN · Maille de 20 m · Nord en haut",font=font(22),fill="#476057")
plan.paste(globalmap,(92,148))
pd.text((98,958),"Altitude du sol",font=font(20),fill="#243e34")
for i,v in enumerate([0,2,5,10,20,40,80]):
    xx=250+i*94
    pd.rectangle((xx,957,xx+29,978),fill="#"+dict(palette)[v])
    pd.text((xx+34,955),f"{v} m",font=font(16),fill="#243e34")
pd.text((98,1015),"Cadre ocre : domaine hydraulique de 4,8 × 4,8 km autour de Fréthun.",font=font(22),fill="#476057")
plan.save(OUT/"plan_calais_2d.png")
n=m["taille"]
zoom=terrain(c["z"],3,True)
def legender(im):
    for l in m["communes"]:
        x,y=l["x"]-m["x"],l["y"]-m["y"]
        if 0<=x<n and 0<=y<n:
            repere(im,x*3,y*3,l["nom"],18)
    echelle(im,"500 m",75)
for_map=zoom.copy()
legender(for_map)
for_map.save(OUT/"secteur_2d.png")

def water_image(d):
    mm=c["depth_mm"][1,d]
    alpha=np.where(mm>=10,np.clip(155+mm*.45,0,245),0).astype("uint8")
    rgb=np.zeros((n,n,4),dtype="uint8")
    rgb[:,:,:3]=np.stack([np.interp(mm,[10,100,400],channel) for channel in
                           ([48,10,6],[165,111,58],[183,150,95])],axis=-1)
    rgb[:,:,3]=alpha
    im=Image.alpha_composite(zoom.convert("RGBA"),Image.fromarray(rgb).resize(zoom.size,Image.Resampling.NEAREST))
    legender(im)
    return im
plate=Image.new("RGB",(1516,972),"#faf7ed")
d=ImageDraw.Draw(plate)
d.text((30,20),"Comment l’eau se redistribue autour de Fréthun",font=font(46,True),fill="#173d36")
d.text((32,89),"Scénario à 2 m³/s pendant 90 min  ·  Terrain IGN à 20 m  ·  Nord en haut",font=font(24),fill="#4d6258")
for i,frame in enumerate((0,12)):
    x=30+i*740
    plate.paste(water_image(frame),(x,145))
    d.text((x,881),["Départ · Emprise initialisée par le U-Net","Après 3 h · Profondeurs simulées ≥ 1 cm"][i],font=font(24),fill="#173d36")
d.text((30,934),"Hauteur initiale supposée de 5 cm sur la fraction détectée. Aucun débit mesuré n’est utilisé.",font=font(19),fill="#516158")
plate.resize((1213,778),Image.Resampling.LANCZOS).save(OUT/"evolution.png")

def b64(b):
    return base64.b64encode(b).decode()
def png(img):
    f=io.BytesIO()
    img.save(f,format="PNG")
    return "data:image/png;base64,"+b64(f.getvalue())

# Encodage par plages de cellules humides ; lecture locale sans bibliothèque JS.
def plages(mm):
    pos=np.flatnonzero(mm.ravel()>=1)
    a=np.empty((len(pos),2),dtype="<u2")
    a[:,0]=pos
    a[:,1]=mm.ravel()[pos]
    return b64(a.tobytes())
pack=dict(meta=m,vue=png(globalmap),
          z=b64(np.rint(c["z"]*100).astype("<i2").tobytes()),
          seed=b64(np.rint(4*c["seed"]).astype("uint8").tobytes()),
          frames=[[plages(f) for f in run] for run in c["depth_mm"]])
html=(ROOT/"simulation.template.html").read_text().replace("__DONNEES__",json.dumps(pack,separators=(",",":")))
html=html.replace("__RELIEF__",(ROOT/"relief.js").read_text())
(OUT/"simulation.html").write_text(html)
