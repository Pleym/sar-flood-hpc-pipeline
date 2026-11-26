"""Cartographier la crue à partir des deux images VV linéaires sur grille commune."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import geometry_mask

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("donnees", type=Path)
parser.add_argument("sorties", type=Path)
args = parser.parse_args()
args.sorties.mkdir(parents=True, exist_ok=True)


def lire_vv(date):
    with rasterio.open(args.donnees / f"calais_VV_{date}.tif") as src:
        vv = src.read(1, masked=True).astype("float64").filled(np.nan)
        vv[vv <= 0] = np.nan
        return vv, (src.shape, src.transform, src.crs)


def masque(fichier, attribut=None, valeur=None):
    contenu = json.loads((args.donnees / fichier).read_text())
    nom_crs = contenu.get("crs", {}).get("properties", {}).get("name")
    if not nom_crs or rasterio.crs.CRS.from_string(nom_crs) != crs:
        raise ValueError(f"Projection à vérifier pour {fichier}")
    formes = [f["geometry"] for f in contenu["features"]
              if attribut is None or f["properties"][attribut] == valeur]
    if not formes:
        return np.zeros(shape, dtype=bool)
    return geometry_mask(formes, shape, transform, invert=True)


def moyenne_5x5(image):
    # Somme par fenêtre via une image intégrale. Exiger 25 mesures valides.
    def somme(tableau):
        padded = np.pad(tableau, 2)
        integral = np.pad(padded.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        return integral[5:, 5:] - integral[:-5, 5:] - integral[5:, :-5] + integral[:-5, :-5]

    complet = somme(np.isfinite(image)) == 25
    return np.where(complet, somme(np.nan_to_num(image)) / 25, np.nan)


def regler(selection, delta, niveau, seuils_delta, seuils_niveau):
    # Les sommes cumulées donnent les effectifs sous chaque paire de seuils.
    i = np.searchsorted(seuils_delta, delta[selection], side="left")
    j = np.searchsorted(seuils_niveau, niveau[selection], side="left")
    dims = (len(seuils_delta) + 1, len(seuils_niveau) + 1)
    index = i * dims[1] + j

    def effectifs(indices):
        grille = np.bincount(indices, minlength=np.prod(dims)).reshape(dims)
        return grille.cumsum(0).cumsum(1)[:-1, :-1]

    labels = reference[selection]
    if not labels.any():
        raise ValueError("Aucun pixel EMS dans la zone de réglage")
    vp = effectifs(index[labels])
    iou = vp / (labels.sum() + effectifs(index) - vp)
    a, b = np.unravel_index(iou.argmax(), iou.shape)
    return seuils_delta[a], seuils_niveau[b]


def mesures(nom, secteur, selection, pred, seuil, intensite):
    ref = reference[selection]
    p = pred[selection]
    vp = int(np.sum(ref & p))
    fp = int(np.sum(~ref & p))
    fn = int(np.sum(ref & ~p))
    def ratio(a, b):
        return a / b if b else None
    return dict(methode=nom, secteur=secteur, pixels=int(ref.size), VP=vp, FP=fp, FN=fn,
                precision=ratio(vp, vp+fp), rappel=ratio(vp, vp+fn),
                IoU=ratio(vp, vp+fp+fn), F1=ratio(2*vp, 2*vp+fp+fn),
                seuil_delta=seuil, seuil_novembre=intensite)


def ecrire(nom, valeurs):
    with rasterio.open(args.sorties / nom, "w", driver="GTiff", width=shape[1],
                       height=shape[0], count=1, dtype="uint8", nodata=255,
                       transform=transform, crs=crs, compress="deflate", tiled=True) as dst:
        dst.write(valeurs.astype("uint8"), 1)


avant, grille = lire_vv("2023-10-26")
apres, grille2 = lire_vv("2023-11-07")
if grille != grille2:
    raise ValueError("Les images doivent partager la même grille")
shape, transform, crs = grille
zone = masque("zone_etude.geojson") & masque("couverture.geojson", "obj_type", "Image Footprint")
zone &= ~masque("couverture.geojson", "obj_type", "Not Analysed - No data")
reference = masque("reference_calais.geojson", "notation", "Flooded area")
brut = 10 * np.log10(apres / avant)
octobre = 10 * np.log10(moyenne_5x5(avant))
novembre = 10 * np.log10(moyenne_5x5(apres))
delta = novembre - octobre
valides = zone & np.isfinite(delta) & np.isfinite(brut)
colonnes = np.arange(shape[1])
limites = np.linspace(0, shape[1], 5, dtype=int)
resultats = []
seuils = np.arange(-20, 1)
for nom, changement, niveau, niveaux in [
    ("seuil_brut", brut, np.zeros(shape), [0]),
    ("VV_local", delta, novembre, np.arange(-26, -9)),
]:
    prediction = np.zeros(shape, dtype=bool)
    for numero, (debut, fin) in enumerate(zip(limites[:-1], limites[1:]), 1):
        test = valides & (colonnes >= debut) & (colonnes < fin)
        train = valides & ((colonnes < debut - 50) | (colonnes >= fin + 50))
        a, b = regler(train, changement, niveau, seuils, niveaux)
        prediction[test] = (changement[test] <= a) & (niveau[test] <= b)
        resultats.append(mesures(nom, numero, test, prediction, a, b if nom == "VV_local" else ""))
    resultats.append(mesures(nom, "ensemble", valides, prediction, "", ""))
    if nom == "VV_local":
        erreurs = np.select([reference & prediction, ~reference & prediction, reference & ~prediction],
                            [1, 2, 3], default=0)
        ecrire("accord_EMS_validation.tif", np.where(valides, erreurs, 255))
        a, b = regler(valides, changement, niveau, seuils, niveaux)
        finale = (changement <= a) & (niveau <= b)
        ecrire("inondation_calais.tif", np.where(valides, finale, 255))
        print(f"Carte finale : variation <= {a} dB et VV novembre <= {b} dB")

with (args.sorties / "validation.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=resultats[0])
    writer.writeheader()
    writer.writerows(resultats)
