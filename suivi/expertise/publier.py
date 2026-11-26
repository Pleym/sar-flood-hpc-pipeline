"""Vérifier le bilan surfacique et publier la synthèse consultable hors ligne."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from PIL import Image
import numpy as np

base=Path(__file__).resolve().parent
out=base.parent/"resultats/expertise"
def lignes(nom):
    with (out/nom).open() as f:
        return list(csv.DictReader(f))
groupes=defaultdict(list)
for r in lignes("communes.csv"):
    groupes[r["date"]].append(r)
for modele,cle,dossier in (("arbres","arbres_seuls_ha","atlas_local"),("reseau","reseau_seul_ha","temporel/export")):
    with (out.parent/dossier/"chronique.csv").open() as f:
        for r in csv.DictReader(f):
            records=groupes[r["date"]]
            total=next(v for v in records if v["code"]=="TOTAL")
            for k in ("valides_ha","deux_ha","arbres_seuls_ha","reseau_seul_ha"):
                assert abs(sum(float(v[k]) for v in records if v["code"]!="TOTAL")-float(total[k]))<.005
            assert abs(float(total[cle])+float(total["deux_ha"])-float(r["hectares"]))<.005
with Image.open(out/"classes_sentinel2.tif") as src:
    scl=np.array(src)
with Image.open(out/"comparaison_radar.tif") as src:
    radar=np.array(src)
for r in lignes("controle_optique.csv"):
    mask={"valides":radar!=255,"deux":radar==3,"arbres_seuls":radar==1,"reseau_seul":radar==2}[r["groupe"]]
    assert mask.sum()==int(r["pixels_radar"])
    for champ,code in (("eau",6),("neige_glace",11),("vegetation",4),("sol_nu_ou_non_vegetalise",5)):
        assert np.sum(mask & (scl==code))==int(r[champ])
page=(base/"controle.template.html").read_text()
(out/"controle.html").write_text(page.replace("__TABLE__",json.dumps(groupes,ensure_ascii=False).replace("<","\\u003c")))
