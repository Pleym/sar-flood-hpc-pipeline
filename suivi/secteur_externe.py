"""Test spatial prédéfini à +18 km vers l'est, avec les vecteurs EMS complets."""
import csv
import json
import os
from pathlib import Path
import zipfile

import numpy as np
import rasterio
import requests
import shapefile
from affine import Affine
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_geom

root = Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
data = root/"calais-vv"
out = root/"reseau_temporel/externe"
out.mkdir(exist_ok=True)
with rasterio.open(data/"rtc/2023-11-07.tif") as src:
    h, w = src.shape
    transform = Affine.translation(18000,0) * src.transform
    grid = dict(crs=src.crs,transform=transform,width=w,height=h)
def masque(suffix,champ=None,valeur=None):
    with zipfile.ZipFile(data/"EMSR706_AOI01_FEP.zip") as archive:
        shp=next(n for n in archive.namelist() if n.endswith(suffix+"_v1.shp"))
        with archive.open(shp) as geom, archive.open(shp[:-4]+".dbf") as attr:
            lecteur=shapefile.Reader(shp=geom,dbf=attr)
            formes=[transform_geom("EPSG:4326",grid["crs"],f.shape.__geo_interface__)
                    for f in lecteur.iterShapeRecords() if champ is None or f.record[champ]==valeur]
    return geometry_mask(formes,(h,w),transform,invert=True)

zone = masque("areaOfInterestA") & masque("imageFootprintA","obj_type","Image Footprint")
zone &= ~masque("imageFootprintA","obj_type","Not Analysed - No data")
ems = masque("observedEventA","notation","Flooded area")
signed=Path(os.environ["RTC_TOKEN_FILE"]).read_text().strip()
dates = csv.DictReader((Path(__file__).resolve().parent/"inventaire.csv").open())
for r in dates:
    if r["date"] >= "2023-10-26" and r["date"]!="2023-11-07":
        continue
    bands=[]
    for pol in ("vv","vh"):
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"),rasterio.open(r[pol]+"?"+signed) as src, WarpedVRT(
                src,**grid,resampling=Resampling.bilinear,dtype="float32",nodata=np.nan) as vrt:
            a=vrt.read(1)
        zone &= np.isfinite(a) & (a>0)
        bands.append(10*np.log10(np.where(a>0,a,np.nan)))
    np.save(out/(r["date"]+".npy"),np.stack(bands))
np.save(out/"cible.npy",np.where(zone,ems,-1).astype("int8"))
