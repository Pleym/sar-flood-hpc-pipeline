"""Adapter la segmentation avec les changements radar observés depuis la référence."""
import json
import os
import argparse
from pathlib import Path

import joblib
import numpy as np
import rasterio
from scipy.ndimage import uniform_filter
from sklearn.ensemble import HistGradientBoostingClassifier

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--sans-unet",action="store_true",help="Évaluer les seules variables radar")
sans_unet=parser.parse_args().sans_unet
root=Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
data=root/"calais-vv/rtc"
out=root/"modele_v2"
dates=sorted(data.glob("*.tif"))
reference=[p for p in dates if p.stem<"2023-10-26"]

def filtrer(x,cote):
    ok=np.isfinite(x)&(x>0)
    poids=uniform_filter(ok.astype("float64"),size=(1,cote,cote))
    v=uniform_filter(np.where(ok,x,0).astype("float64"),size=(1,cote,cote))
    return np.where(poids>.9,10*np.log10(np.maximum(v/np.maximum(poids,1e-6),1e-9)),np.nan).astype("float32")

def lire(path):
    with rasterio.open(path) as src:
        v=src.read()
    return np.concatenate([filtrer(v,c) for c in (5,15)],axis=0)

niveau=np.nanmedian(np.stack([lire(p) for p in reference]),axis=0)
def variables(path):
    v=lire(path)
    if sans_unet:
        return np.moveaxis(np.concatenate((v,v-niveau)),0,-1)
    eau=np.load(out/(path.stem+".npy")).astype("float32")
    return np.moveaxis(np.concatenate((v,v-niveau,uniform_filter(eau,15)[None])),0,-1)

with rasterio.open(root/"calais-vv/resultats_v1/accord_EMS_validation.tif") as src:
    codes=src.read(1)
    profile=src.profile
y=(codes==1)|(codes==3)
ok=codes!=255
x=variables(data/"2023-11-07.tif")
h,w=ok.shape
col=np.arange(w)
def ajuster(selection):
    rng=np.random.default_rng(2023)
    pos=np.flatnonzero(selection & y)
    neg=np.flatnonzero(selection & ~y)
    # Tous les positifs et un échantillon de fond pour un coût CPU borné.
    idx=np.concatenate([pos,rng.choice(neg,min(len(neg),len(pos)*8),replace=False)])
    clf=HistGradientBoostingClassifier(max_iter=75,max_leaf_nodes=15,min_samples_leaf=80,
                                       random_state=2023,early_stopping=False)
    return clf.fit(x.reshape(h*w,-1)[idx],y.ravel()[idx])
def predire(clf,features):
    # Le seuil 0,5 est fixé avant évaluation, sur des scores issus du fond sous-échantillonné.
    H,W,C=features.shape
    return np.concatenate([clf.predict(a.reshape(-1,C)).reshape(a.shape[:2])
                           for a in np.array_split(features,16,axis=0)])
cv=np.zeros(ok.shape,bool)
stats=[]
lim=np.linspace(0,w,5,dtype=int)
for i,(a,b) in enumerate(zip(lim[:-1],lim[1:]),1):
    clf=ajuster(ok & ((col<a-50)|(col>=b+50)))
    cv[:,a:b]=predire(clf,x[:,a:b])
    s=ok & (col>=a) & (col<b)
    stats.append([int((s&cv&y).sum()),int((s&cv&~y).sum()),int((s&~cv&y).sum())])
tp,fp,fn=map(int,np.sum(stats,axis=0))
nom_score="ablation_radar.json" if sans_unet else "adaptation.json"
(out/nom_score).write_text(json.dumps(dict(secteurs_VP_FP_FN=stats,VP=tp,FP=fp,FN=fn,
        IoU=tp/(tp+fp+fn),F1=2*tp/(2*tp+fp+fn),precision=tp/(tp+fp),rappel=tp/(tp+fn)),indent=2))
if sans_unet:
    raise SystemExit(0)
with rasterio.open(out/"validation_locale.tif","w",**profile) as dst:
    dst.write(np.where(ok,np.select([cv&y,cv&~y,~cv&y],[1,2,3],default=0),255).astype("uint8"),1)
clf=ajuster(ok)
joblib.dump(clf,out/"adaptation.joblib")
for p in dates:
    if p in reference:
        continue
    np.save(out/(p.stem+"_adapte.npy"),predire(clf,variables(p)))
