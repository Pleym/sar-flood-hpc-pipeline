"""Exporter les profondeurs, les bilans et les couches nécessaires à l'atlas."""
import csv
import json
import os
from pathlib import Path
import numpy as np
import rasterio
from affine import Affine

src=Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")/"hydraulique"
out=src/"resultats"
out.mkdir(exist_ok=True)
m=json.loads((src/"terrain.json").read_text())
n=m["taille"]
z=np.fromfile(src/"z.f32",dtype="<f4").reshape(n,n)
fraction=np.fromfile(src/"fraction.f32",dtype="<f4").reshape(n,n)
with rasterio.open(src/"calais_mnt_20m.tif") as dem:
    topo=dem.read(1)
    transform=dem.transform*Affine.translation(m["x"],m["y"])
    profile=dict(driver="GTiff",width=n,height=n,count=13,crs=dem.crs,transform=transform,
                 nodata=-9999.,dtype="float32",compress="deflate",predictor=3,tiled=True)
profils=[]
series=[]
for i,q in enumerate([0,2,6,2]):
    folder=src/f"run-{i}"
    a=np.stack([np.fromfile(folder/f"{k}.f32",dtype="<f4").reshape(n,n) for k in range(13)])
    with (folder/"bilan.csv").open() as f:
        bilan=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(f)]
    volumes=a.sum((1,2),dtype="float64")*400
    assert np.allclose(volumes,[r["volume_m3"] for r in bilan],rtol=1e-6)
    assert np.allclose(a[0],.05*fraction)
    if i==3:
        normal=np.fromfile(src/"run-1/12.f32",dtype="<f4").reshape(n,n)
        delta=np.abs(a[-1]-normal)
        m["sensibilite"]=dict(ecart_surface_ha=round(bilan[-1]["surface_ha"]-series[1][-1]["surface_ha"],3),
                              ecart_profondeur_max_m=float(delta.max()))
        break
    series.append(bilan)
    mm=np.rint(a*1000).astype("<u2")
    mm[(a < .01) & (mm == 10)] = 9
    profils.append(mm)
    with rasterio.open(out/f"hauteur_q{q}.tif","w",**profile) as dst:
        for k,frame in enumerate(a,1):
            dst.write(np.where(np.isfinite(z),frame,-9999.),k)
            dst.set_band_description(k,f"h_m_t{(k-1)*15:03d}min")
m["bilans"]=series
(out/"simulation.json").write_text(json.dumps(m,indent=2,ensure_ascii=False))
np.savez_compressed(out/"couches.npz",terrain=topo,z=z,seed=fraction,depth_mm=np.stack(profils))
