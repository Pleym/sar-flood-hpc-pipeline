"""Planche statique en projection oblique (Pillow)."""
import base64
import json
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

out=Path(__file__).parent/"resultats"
a=json.loads((out/"atlas_local/atlas.json").read_text())
img=Image.new("RGB",(1800,1060),"#112327")
draw=ImageDraw.Draw(img)
def label(x,y,text,size,color="#e5eee8"):
    draw.text((x,y),text,font=ImageFont.truetype("Arial.ttf",size),fill=color)
label(68,44,"Les crues du Calaisis",72)
label(72,146,"Sentinel-1  /  Novembre 2023",33,"#a7c3bc")
label(72,200,"Étendue détectée par le modèle adapté aux observations locales",26)
for side,n in enumerate([1,2]):
    day=a["dates"][n]
    eau=base64.b64decode(day["eau"])
    z=a["relief"]
    def point(x,y):
        X,Y=x-a["w"]/2,y-a["h"]/2
        return (465+side*860+4.2*(.97*X+.23*Y),560+4.2*(-.15*X+.65*Y-z[y][x]*.042))
    for y in range(a["h"]-1):
        for x in reversed(range(a["w"]-1)):
            lum=max(-40,min(40,2.6*(z[y][x]-z[y][x+1])+1.8*(z[y][x]-z[y+1][x])))
            f=math.sqrt(eau[y*a["w"]+x]/255)
            color=tuple(min(255,max(0,round((v+lum+z[y][x]*.15)*(1-f)+w*f)))
                        for v,w in zip((90,108,98),(15,248,217)))
            draw.polygon([point(x,y),point(x+1,y),point(x+1,y+1),point(x,y+1)],fill=color)
    label(78+side*860,833,day["date"]+"   /   "+str(round(day["hectares"]))+" ha détectés",32)
draw.line((70,915,1730,915),fill="#4e696c",width=2)
label(74,941,"Cyan : étendue détectée     /     Relief Copernicus GLO-30     /     Hauteurs amplifiées",24,"#b1cac4")
label(74,984,"Validation spatiale du 7 novembre : précision 34,9 % · rappel 73,8 %. Le 19 novembre reste à valider.",24,"#b1cac4")
img.resize((1260,742),Image.Resampling.LANCZOS).save(out/"calais_3d.png")
