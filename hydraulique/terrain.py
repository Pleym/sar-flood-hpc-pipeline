"""Aligner le MNT de l'IGN et la détection U-Net du 7 novembre sur une grille de 20 m."""
import json
import os
from pathlib import Path

import numpy as np
import rasterio
import requests
from rasterio.transform import Affine
from rasterio.warp import transform
from scipy.ndimage import uniform_filter
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

racine = Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
out = racine / "hydraulique"
out.mkdir(exist_ok=True)
masque = racine / "reseau_temporel/export/2023-11-07_crue.tif"
with rasterio.open(masque) as src:
    raw = src.read(1)
    grille = src.transform * Affine.scale(2)
    crs = src.crs
assert crs.to_epsg() == 32631 and grille.a == 20 and grille.e == -20
h, w = (n//2 for n in raw.shape)
blocs = raw[:h*2,:w*2].reshape(h,2,w,2)
fraction = np.mean(blocs==1, axis=(1,3)).astype("<f4")
valides = np.all(blocs!=255, axis=(1,3))

session = requests.Session()
session.mount("https://",HTTPAdapter(max_retries=Retry(total=3,backoff_factor=1,status_forcelist=[429,500,502,503,504])))
mnt = out/"calais_mnt_20m.tif"
if not mnt.exists():
    terrain = np.empty((h,w),np.float32)
    for y in range(0,h,256):
        for x in range(0,w,256):
            largeur, hauteur = min(256,w-x), min(256,h-y)
            ouest,nord = grille*(x,y)
            est,sud = grille*(x+largeur,y+hauteur)
            params = dict(SERVICE="WMS",VERSION="1.3.0",REQUEST="GetMap",CRS="EPSG:32631",
                          LAYERS="ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES",STYLES="",
                          BBOX=f"{ouest},{sud},{est},{nord}",WIDTH=largeur,HEIGHT=hauteur,
                          FORMAT="image/x-bil;bits=32")
            r=session.get("https://data.geopf.fr/wms-r/wms",params=params,timeout=60)
            r.raise_for_status()
            if "bil" not in r.headers.get("Content-Type","") or len(r.content)!=largeur*hauteur*4:
                raise ValueError("Réponse IGN incompatible avec la grille demandée")
            terrain[y:y+hauteur,x:x+largeur]=np.frombuffer(r.content,"<f4").reshape(hauteur,largeur)
    terrain[~np.isfinite(terrain)|(terrain<-30)|(terrain>400)] = np.nan
    tmp=mnt.with_suffix(".tmp.tif")
    with rasterio.open(tmp,"w",driver="GTiff",width=w,height=h,count=1,dtype="float32",nodata=np.nan,
                       crs=crs,transform=grille,compress="deflate") as dst:
        dst.write(terrain,1)
    tmp.replace(mnt)
with rasterio.open(mnt) as src:
    terrain=src.read(1)
# Fenêtre de 4,8 km autour de la plus forte concentration locale de pixels détectés.
taille=240
densite=uniform_filter(fraction,size=41,mode="constant")
cy,cx=np.unravel_index(densite.argmax(),densite.shape)
y0,x0=[int(np.clip(v-taille//2,0,n-taille)) for v,n in ((cy,h),(cx,w))]
region=np.s_[y0:y0+taille,x0:x0+taille]
z=terrain[region].copy()
ok=valides[region]&np.isfinite(z)
f=fraction[region].copy()
f[~ok]=0
z[~ok]=np.nan
z.astype("<f4").tofile(out/"z.f32")
f.tofile(out/"fraction.f32")
r=session.get("https://geo.api.gouv.fr/communes",params={"codeDepartement":"62","fields":"nom,centre"},timeout=30)
r.raise_for_status()
lieux=[]
for commune in r.json():
    if "centre" not in commune:
        continue
    lon,lat=commune["centre"]["coordinates"]
    xs,ys=transform(4326,crs,[lon],[lat])
    col,row=(~grille)*(xs[0],ys[0])
    if 0<=col<w and 0<=row<h:
        lieux.append(dict(nom=commune["nom"],x=round(col,1),y=round(row,1)))
meta=dict(w=w,h=h,dx=20,taille=taille,x=x0,y=y0,epsg=32631,origine=grille*(0,0),
          communes=lieux,z_min=float(np.nanmin(z)),z_max=float(np.nanmax(z)),
          init_ha=float(np.sum(f)*.04),cellules_valides=int(ok.sum()))
(out/"terrain.json").write_text(json.dumps(meta,ensure_ascii=False))
print(meta)
