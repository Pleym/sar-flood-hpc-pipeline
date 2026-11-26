"""Planche de contrôle optique. Même emprise, même projection et même orientation."""
from pathlib import Path
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFont

out=Path(__file__).resolve().parents[1]/"resultats/expertise"
meta=json.loads((out/"sources.json").read_text())
with Image.open(out/"comparaison_radar.tif") as src:
    code=np.array(src)
with Image.open(out/"classes_sentinel2.tif") as src:
    scl=np.array(src)
assert code.shape==scl.shape==(meta["hauteur"],meta["largeur"])
base=Image.new("RGB",(1530,1050),"#102025")
dessin=ImageDraw.Draw(base)
def texte(x,y,t,n,c="#edf4eb"):
    dessin.text((x,y),t,font=ImageFont.truetype("Arial.ttf",n),fill=c)
texte(38,22,"Calaisis   /   Contrôle croisé du 18 janvier 2024",48)
texte(40,91,"Sentinel-1 et Sentinel-2  ·  5 h 04 entre les acquisitions  ·  Nord en haut",25,"#b5ccc4")
def carte(values,colors,x,title,subtitle,legend):
    texte(x,151,title,29)
    texte(x,193,subtitle,19,"#bdccc5")
    palette=np.tile([52,72,74],(256,1)).astype("uint8")
    for k,v in colors.items(): palette[k]=bytes.fromhex(v)[0],bytes.fromhex(v)[1],bytes.fromhex(v)[2]
    rgb=Image.fromarray(palette[values]).resize((710,656),Image.Resampling.BOX)
    base.paste(rgb,(x,235))
    dessin.rectangle((x+14,840,x+113,881),fill="#132c30")
    dessin.line((x+21,868,x+104,868),fill="white",width=3)
    texte(x+22,841,"2 km",16)
    px=x
    for color,label in legend:
        dessin.rectangle((px,919,px+15,934),fill="#"+color)
        texte(px+21,914,label,18)
        px+=int(dessin.textlength(label,font=ImageFont.truetype("Arial.ttf",18)))+44
carte(code,{1:"f4b264",2:"bc9ced",3:"54dcbd",255:"15262b"},40,
      "Détections radar · 05 h 59 UTC","Deux modèles appliqués aux mêmes bandes VV et VH",
      [("f4b264","Arbres seuls"),("bc9ced","U-Net seul"),("54dcbd","Les deux")])
carte(np.where(code==255,0,scl),{4:"819f77",5:"bca981",6:"459bc5",11:"eef4fa"},779,
      "Classification optique · 11 h 03 UTC","Couche SCL native à 20 m, reportée sur la grille radar",
      [("819f77","Végétation"),("bca981","Autre sol"),("459bc5","Eau"),("eef4fa","Neige / glace"),("34484a","Exclu")])
texte(40,987,"Sur 2 937,09 ha détectés uniquement par les arbres, 36,70 ha sont classés en eau par Sentinel-2.",23)
base.save(out/"comparaison_18janvier.png")
