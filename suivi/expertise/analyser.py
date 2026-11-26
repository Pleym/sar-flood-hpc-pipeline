"""Croiser deux cartes radar et la classification optique sur le même support géographique."""
import argparse
import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import rasterio
import requests
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.vrt import WarpedVRT
from shapely.geometry import box, mapping, shape
from shapely.ops import transform as projeter
from pyproj import Transformer

parser = argparse.ArgumentParser()
parser.add_argument("--racine",type=Path,default=Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood"))
parser.add_argument("--inventaire",type=Path,default=Path(__file__).resolve().parents[1]/"inventaire.csv")
args = parser.parse_args()
root = args.racine
out = root/"expertise_geospatiale"
out.mkdir(exist_ok=True)
radar = root/"calais-vv/rtc"
arbres = root/"modele_v2/atlas_local"
reseau = root/"reseau_temporel/export"
jour = "2024-01-18"
with rasterio.open(radar/(jour+".tif")) as src:
    grid=dict(crs=src.crs,transform=src.transform,width=src.width,height=src.height)
    emprise=box(*src.bounds)
    profil=src.profile
affine=grid["transform"]
if grid["crs"].to_epsg()!=32631 or affine.a!=10 or affine.e!=-10 or affine.b or affine.d:
    raise ValueError("Grille UTM 31N à 10 m attendue")
pixel_ha=abs(affine.determinant)/10000
def lire_masque(path):
    with rasterio.open(path) as src:
        if any(getattr(src,k)!=v for k,v in grid.items()) or src.count!=1:
            raise ValueError(f"Grille incompatible : {path}")
        a=src.read(1)
        if src.nodata!=255 or not np.isin(a,[0,1,255]).all():
            raise ValueError(f"Encodage de masque inattendu : {path}")
        return a

def ecrire_tif(nom,a,description,no_data=255):
    with rasterio.open(out/nom,"w",**{**profil,"count":1,"dtype":"uint8","nodata":no_data}) as dst:
        dst.write(a.astype("uint8"),1)
        dst.set_band_description(1,description)

def lire_json(url,**kw):
    r=requests.get(url,timeout=60,**kw)
    r.raise_for_status()
    return r.json()

item_id="S2B_MSIL2A_20240118T110309_R094_T31UDS_20240118T142953"
stac="https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a/items/"+item_id
item=lire_json(stac)
scl_url=item["assets"]["SCL"]["href"]
parts=urlsplit(scl_url)
jeton=lire_json("https://planetarycomputer.microsoft.com/api/sas/v1/token/"+
                 parts.hostname.split(".")[0]+"/"+parts.path.split("/")[1])["token"]
with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",GDAL_HTTP_MAX_RETRY="3"):
    with rasterio.open(scl_url+"?"+jeton) as original:
        resolution=list(original.res)
        with WarpedVRT(original,**grid,resampling=Resampling.nearest,nodata=0) as vrt:
            scl=vrt.read(1)
ecrire_tif("classes_sentinel2.tif",scl,"Sentinel-2 SCL, plus proche voisin",0)

# Archive source des contours communaux retenus, en particulier pour figer leur millésime d'accès.
url_communes="https://geo.api.gouv.fr/communes"
param=dict(codeDepartement="62",fields="nom,code",format="geojson",geometry="contour")
limites=lire_json(url_communes,params=param)
direct=Transformer.from_crs(4326,grid["crs"],always_xy=True).transform
inverse=Transformer.from_crs(grid["crs"],4326,always_xy=True).transform
communes=[]
for f in limites["features"]:
    g=shape(f["geometry"])
    if not g.envelope.intersects(box(1.7,50.75,2.15,51.08)):
        continue
    g=projeter(direct,g)
    portion=g.intersection(emprise)
    if portion.area>=100:
        communes.append((f["properties"],portion))
communes.sort(key=lambda s:s[0]["code"])
labels=rasterize([(g,i) for i,(_,g) in enumerate(communes,1)],out_shape=scl.shape,
                 transform=affine,fill=0,dtype="uint16",all_touched=False)
domaines=[("TOTAL","Emprise entière",None),("HORS","Hors contours communaux",0)]
domaines.extend((p["code"],p["nom"],i) for i,(p,_) in enumerate(communes,1))

def ventiler(selection):
    """Totaux par centre de pixel. La classe 0 de labels conserve le solde géographique."""
    return np.bincount(labels[selection],minlength=len(communes)+1)

def exporter_csv(nom,lignes):
    with (out/nom).open("w",newline="") as f:
        wr=csv.DictWriter(f,fieldnames=lignes[0])
        wr.writeheader()
        wr.writerows(lignes)

series=[]
optique=[]
features=[]
dates=sorted(p.name[:10] for p in arbres.glob("*_crue.tif"))
if dates!=sorted(p.name[:10] for p in reseau.glob("*_crue.tif")) or jour not in dates:
    raise ValueError("Paires de dates incomplètes")
for date in dates:
    a=lire_masque(arbres/(date+"_crue.tif"))
    u=lire_masque(reseau/(date+"_crue.tif"))
    ok=(a!=255)&(u!=255)
    # Quatre états. Les accords expriment un accord entre méthodes, sans calibration de confiance.
    code=np.where(ok,(a==1).astype("uint8")+2*(u==1),255)
    categories={"valides":ok,"deux":code==3,"arbres_seuls":code==1,"reseau_seul":code==2}
    if date==jour:
        ecrire_tif("comparaison_radar.tif",code,"0 ni l'un ni l'autre, 1 arbres seuls, 2 réseau seul, 3 accord positif")
        for nom,sel in categories.items():
            groupes=[int((sel & (scl==k)).sum()) for k in (4,5,6,11)]
            n=int(sel.sum())
            optique.append(dict(groupe=nom,pixels_radar=n,vegetation=groupes[0],sol_nu_ou_non_vegetalise=groupes[1],
                                eau=groupes[2],neige_glace=groupes[3],inexploitable=n-sum(groupes)))
        categories["neige_sous_arbres_seuls"]=(code==1)&(scl==11)
        categories["eau_sous_arbres_seuls"]=(code==1)&(scl==6)
        categories["inexploitable_sous_arbres_seuls"]=(code==1)&~np.isin(scl,[4,5,6,11])
    comptages={k:ventiler(sel) for k,sel in categories.items()}
    for insee,nom,i in domaines:
        row=dict(date=date,code=insee,nom=nom)
        for k,counts in comptages.items():
            row[k+"_ha"]=round(float(counts.sum() if i is None else counts[i])*pixel_ha,2)
        if date==jour and i is not None and i>0:
            features.append(dict(type="Feature",geometry=mapping(projeter(inverse,communes[i-1][1])),
                                 properties=dict(row)))
        series.append(row)
for r in series:
    for k in ("neige","eau","inexploitable"):
        r.setdefault(k+"_sous_arbres_seuls_ha","")
exporter_csv("communes.csv",series)
exporter_csv("controle_optique.csv",optique)
(out/"communes_18janvier.geojson").write_text(json.dumps(dict(type="FeatureCollection",features=features),ensure_ascii=False))
with args.inventaire.open() as f:
    nom_radar=next(row["grd"] for row in csv.DictReader(f) if row["date"]==jour)
t1=datetime.strptime(nom_radar.split("_")[4],"%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
t2=datetime.fromisoformat(item["properties"]["datetime"].replace("Z","+00:00"))
meta=dict(date=jour,radar=nom_radar,utc_debut_s1=t1.isoformat(),optique=item_id,utc_s2=t2.isoformat(),
          ecart_minutes=round((t2-t1).total_seconds()/60,2),resolution_scl_m=resolution,stac=stac,
          communes=requests.Request("GET",url_communes,params=param).prepare().url,
          date_extraction=datetime.now(timezone.utc).date().isoformat(),crs=grid["crs"].to_string(),
          pixel_ha=pixel_ha,transform=list(affine)[:6],largeur=grid["width"],hauteur=grid["height"])
(out/"sources.json").write_text(json.dumps(meta,indent=2))
print(meta)
print(optique)
