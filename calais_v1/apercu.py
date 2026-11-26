"""Créer la planche de présentation à partir des cartes exportées (Pillow)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

racine = Path(__file__).parent / "resultats"
planche = Image.new("RGB", (1200, 835), "#fafaf7")
dessin = ImageDraw.Draw(planche)

def texte(x, y, valeur, taille):
    dessin.text((x, y), valeur, font=ImageFont.load_default(size=taille), fill="#152d32")

def carte(nom, couleurs, x):
    with Image.open(racine / nom) as src:
        image = src.convert("L")
    palette = Image.new("P", (1, 1))
    palette.putpalette([v for i in range(256) for v in couleurs.get(i, (244,244,239))])
    image = Image.frombytes("P", image.size, image.tobytes())
    image.putpalette(palette.getpalette())
    planche.paste(image.convert("RGB").resize((560,518), Image.Resampling.BOX), (x, 147))

texte(30, 18, "Crue du Calaisis", 37)
texte(30, 67, "Sentinel-1  |  26 octobre et 7 novembre 2023  |  Grille de 10 m, nord en haut", 21)
texte(30, 112, "Étendue détectée", 24)
texte(610, 112, "Accord avec Copernicus EMS en validation", 23)
fond = (217,223,220)
carte("inondation_calais.tif", {0: fond, 1: (0,83,150)}, 30)
carte("accord_EMS_validation.tif", {0: fond, 1: (0,115,85), 2: (193,78,15), 3: (65,84,175)}, 610)
for x,y,c,label in [(30,682,"#005396","Inondation détectée"),(610,682,"#007355","Accord"),
                     (750,682,"#c14e0f","Hors contours"),(945,682,"#4154af","Inondation manquée")]:
    dessin.rectangle((x,y+3,x+15,y+18), fill=c)
    texte(x+22,y,label,17)
dessin.line((30,740,194,740), fill="#152d32", width=3)
texte(30,747,"5 km",16)
texte(610,730,"Validation sur quatre bandes géographiques tenues à part.",18)
texte(610,761,"Référence : EMSR706, AOI01, première estimation.",18)
planche.save(racine / "carte_calais.png")
