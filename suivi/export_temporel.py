"""Archiver les cartes du réseau et préparer les couches légères pour l'atlas."""
import base64
import csv
import json
import os
from pathlib import Path

import numpy as np
import rasterio

root = Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
run = root/"reseau_temporel"
source = root/"modele_v2"
sortie = run/"export"
sortie.mkdir(exist_ok=True)


def couche(mask):
    h, w = (n//10 for n in mask.shape)
    blocs = mask[:10*h,:10*w].reshape(h,10,w,10)
    valeurs = np.rint(255*blocs.mean(axis=(1,3))).astype("uint8")
    return base64.b64encode(valeurs.tobytes()).decode()


def sauvegarder(nom, image, profil):
    with rasterio.open(sortie/nom, "w", **profil) as dst:
        dst.write(image, 1)


donnees = {"dates":{}, "erreurs":{}}
precedent = None
chronique = []
for chemin in sorted((source/"atlas_local").glob("*_crue.tif")):
    date = chemin.name.split("_")[0]
    with rasterio.open(chemin) as src:
        ok = src.read(1) != 255
        profil = src.profile
    eau = np.load(run/(date+".npy")) & ok
    sauvegarder(chemin.name,np.where(ok,eau,255).astype("uint8"),profil)
    ligne = dict(date=date,hectares=round(eau.sum()*.01,2),ha_valides=round(ok.sum()*.01,2))
    if precedent is not None:
        commun = ok & ancien_ok
        for nom, m in (("apparition",eau&~precedent),("persistance",eau&precedent),("retrait",~eau&precedent)):
            ligne[nom] = round((commun&m).sum()*.01,2)
    chronique.append(ligne)
    donnees["dates"][date] = dict(**ligne,eau=couche(eau))
    precedent, ancien_ok = eau, ok

with rasterio.open(source/"validation_locale.tif") as src:
    codes = src.read(1)
    profil = src.profile
ok = codes != 255
y = (codes==1)|(codes==3)
p = np.load(run/"score_validation.npy") >= .5
codes_net = np.where(ok,np.select([p&y,p&~y,~p&y],[1,2,3],default=0),255).astype("uint8")
sauvegarder("validation.tif",codes_net,profil)
for nom, image in (("temporel",codes_net),("arbres",codes)):
    donnees["erreurs"][nom] = [couche(image==k) for k in (1,2,3)]
scores = json.loads((run/"validation.json").read_text())
assert [int((codes_net==k).sum()) for k in (1,2,3)] == [scores["temporel"]["total"][k] for k in ("VP","FP","FN")]
donnees["scores"] = dict(temporel=scores["temporel"]["total"],arbres=json.loads((source/"adaptation.json").read_text()))
(sortie/"couches.json").write_text(json.dumps(donnees,separators=(",",":")))
with (sortie/"chronique.csv").open("w",newline="") as f:
    writer = csv.DictWriter(f,fieldnames=chronique[-1])
    writer.writeheader()
    writer.writerows(chronique)
