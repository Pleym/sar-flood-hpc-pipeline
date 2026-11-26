"""Exporter la chronique, les masques géoréférencés et un aperçu allégé pour le navigateur."""
import base64
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np
import rasterio
from affine import Affine
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.vrt import WarpedVRT

root=Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
data=root/"calais-vv"
out=root/"modele_v2"
adapte="--adapte" in sys.argv
produits=out/"atlas_local" if adapte else out
produits.mkdir(exist_ok=True)
rasters=sorted((data/"rtc").glob("*.tif"))
names=[p.stem for p in rasters]
with rasterio.open(rasters[0]) as src:
    grid=src.profile
    shape=src.shape
    transform=src.transform
    crs=src.crs

def masque(file,condition):
    d=json.loads((data/file).read_text())
    assert rasterio.crs.CRS.from_string(d["crs"]["properties"]["name"])==crs
    return geometry_mask([f["geometry"] for f in d["features"] if condition(f["properties"])],
                         shape,transform,invert=True)

zone=masque("zone_etude.geojson",lambda p:True)
ems=masque("reference_calais.geojson",lambda p:p["notation"]=="Flooded area")
refzone=zone & masque("couverture.geojson",lambda p:p["obj_type"]=="Image Footprint")
refzone &= ~masque("couverture.geojson",lambda p:p["obj_type"]=="Not Analysed - No data")
# État de référence sur les quatre dates précédant le 26 octobre.
pre=[p for p in rasters if p.stem<"2023-10-26"]
votes=np.zeros(shape,np.uint8)
observations=votes.copy()
for path in pre:
    with rasterio.open(path) as src:
        ok=np.all(np.isfinite(src.read()),axis=0)
    votes+=np.load(out/(path.stem+".npy")) & ok
    observations+=ok
habituelle=votes*2>=observations
profil={**grid,"count":1,"dtype":"uint8","nodata":255}
# Une cellule visuelle résume dix pixels de côté. Les hectares utilisent la pleine résolution.
pas=10
h,w=shape[0]//pas,shape[1]//pas
def moyenne(x):
    return x[:h*pas,:w*pas].reshape(h,pas,w,pas).mean((1,3))
def octets(x):
    return base64.b64encode(x.astype("uint8").tobytes()).decode()
relief=np.full((h,w),np.nan,np.float32)
for lon in (1,2):
    name=f"Copernicus_DSM_COG_10_N50_00_E{lon:03d}_00_DEM"
    url=f"https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(url) as src, WarpedVRT(
        src,crs=crs,transform=transform*Affine.scale(pas),width=w,height=h,dtype="float32",
        nodata=np.nan,resampling=Resampling.bilinear) as vrt:
        arr=vrt.read(1)
        ok=np.isfinite(arr)
        relief[ok]=arr[ok]
if not np.isfinite(relief).all():
    raise ValueError("Le relief doit couvrir la scène")
atlas=dict(h=h,w=w,relief=np.round(relief,1).tolist(),dates=[],ems=octets(255*moyenne(ems)))
chronique=[]
prev=None
for path in rasters:
    with rasterio.open(path) as src:
        x=src.read()
    ok=zone & (observations>=3) & np.all(np.isfinite(x),axis=0)
    water=np.load(out/(path.stem+".npy"))
    flood=water & ~habituelle & ok
    if adapte:
        if path in pre:
            continue
        flood = np.load(out/(path.stem+"_adapte.npy")) & ok
    mask=np.where(ok,flood,255).astype("uint8")
    with rasterio.open(produits/(path.stem+"_crue.tif"),"w",**profil) as dst:
        dst.write(mask,1)
    row=dict(date=path.stem,hectares=round(flood.sum()*.01,2),ha_valides=round(ok.sum()*.01,2))
    if prev is not None:
        commun=ok & last_ok
        for nom,sel in [("apparition",flood & ~prev),("persistance",flood & prev),("retrait",prev & ~flood)]:
            row[nom]=round((commun & sel).sum()*.01,2)
    chronique.append(row)
    vv=np.nan_to_num(x[0],nan=0)
    radar=np.clip((10*np.log10(np.maximum(moyenne(vv),1e-8))+25)/23,0,1)
    atlas["dates"].append(dict(**row,radar=octets(radar*255),eau=octets(moyenne(flood)*255),
                               valide=octets(moyenne(ok)*255)))
    if path.stem=="2023-11-07" and not adapte:
        with rasterio.open(data/"resultats_v1/accord_EMS_validation.tif") as src:
            evaluation=ok & refzone & (src.read(1)!=255)
        tp=int((evaluation&flood&ems).sum())
        fp=int((evaluation&flood&~ems).sum())
        fn=int((evaluation&~flood&ems).sum())
        (out/"calais.json").write_text(json.dumps(dict(VP=tp,FP=fp,FN=fn,IoU=tp/(tp+fp+fn),
                                precision=tp/(tp+fp),rappel=tp/(tp+fn),pixels=int(evaluation.sum())),indent=2))
    prev,last_ok=flood,ok
with (produits/"chronique.csv").open("w",newline="") as f:
    writer=csv.DictWriter(f,fieldnames=chronique[-1])
    writer.writeheader()
    writer.writerows(chronique)
(produits/"atlas.json").write_text(json.dumps(atlas,separators=(",",":")))
