"""Planche de validation : comparer les erreurs sur les mêmes secteurs exclus."""
from pathlib import Path
import json
from PIL import Image, ImageDraw, ImageFont

racine=Path(__file__).parent/"resultats"
image=Image.new("RGB",(1450,930),"#112429")
dessin=ImageDraw.Draw(image)
def texte(x,y,message,taille,couleur="#edf5f0"):
    dessin.text((x,y),message,font=ImageFont.truetype("Arial.ttf",taille),fill=couleur)
texte(40,25,"Calaisis  /  Ce que change le réseau temporel",47)
texte(40,93,"7 novembre 2023   ·   Prédictions évaluées sur quatre secteurs exclus de l’apprentissage",24,"#c2d9d4")
legende=[("Accord avec EMS",(48,204,152)),("Détection hors contours",(253,152,65)),("Inondation manquée",(194,142,255))]
palette=[(46,68,72),*[c for _,c in legende]]+[(21,39,44)]*252
scores=json.loads((racine/"temporel/validation.json").read_text())
comparaisons=[
 ("Arbres + radar","validation_locale.tif",json.loads((racine/"adaptation.json").read_text())),
 ("U-Net temporel","temporel/export/validation.tif",scores["temporel"]["total"])]
for i,(titre,nom,score) in enumerate(comparaisons):
    x=40+i*705
    texte(x,155,titre,34)
    texte(x,203,("IoU %.1f %%    Précision %.1f %%    Rappel %.1f %%"%tuple(100*score[k] for k in ("IoU","precision","rappel"))).replace(".",","),22,"#c2d9d4")
    with Image.open(racine/nom) as src:
        p=Image.frombytes("P",src.size,src.tobytes())
        p.putpalette([v for rgb in palette for v in rgb])
        image.paste(p.convert("RGB").resize((663,613),Image.Resampling.BOX),(x,247))
for i,(titre,c) in enumerate(legende):
    x=40+450*i
    dessin.rectangle((x,884,x+19,903),fill=c)
    texte(x+30,879,titre,23)
image.save(racine/"temporel/comparaison.png")
