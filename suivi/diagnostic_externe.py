"""Comparer numériquement les deux emprises et appliquer les arbres déjà figés."""
import json
import os
from pathlib import Path

import joblib
import numpy as np
from scipy.ndimage import uniform_filter

root=Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
out=root/"reseau_temporel"
src=out/"externe"

def niv(db):
    puissance=np.power(10., db/10.)
    valeurs=[]
    for cote in (5,15):
        finite=np.isfinite(puissance)
        poids=uniform_filter(finite.astype("float64"),size=(1,cote,cote))
        som=uniform_filter(np.where(finite,puissance,0).astype("float64"),size=(1,cote,cote))
        valeurs.append(np.where(poids>.9,10*np.log10(np.maximum(som/np.maximum(poids,1e-6),1e-9)),np.nan))
    return np.concatenate(valeurs).astype("float32")
def signal(path,y):
    obs=niv(np.load(path/"2023-11-07.npy"))
    ref=np.nanmedian([niv(np.load(p)) for p in sorted(path.glob("2023-*.npy")) if p.stem<"2023-10-26"],axis=0)
    delta=obs-ref
    return obs,delta,{"mediane_VV_dB_EMS":float(np.nanmedian(obs[0,y==1])),
                     "mediane_delta_VV_dB_EMS":float(np.nanmedian(delta[0,y==1])),
                     "mediane_delta_VV_dB_hors_EMS":float(np.nanmedian(delta[0,y==0]))}
y=np.load(src/"cible.npy")
obs,delta,s=signal(src,y)
_,_,local=signal(root/"calais-vv/rtc",np.load(out/"cible.npy"))
eau=np.load(src/"unet_eau.npy").astype("float32")
x=np.moveaxis(np.concatenate([obs,delta,uniform_filter(eau,15)[None]]),0,-1)
clf=joblib.load(root/"modele_v2/adaptation.joblib")
p=np.concatenate([clf.predict(v.reshape(-1,x.shape[-1])).reshape(v.shape[:2]) for v in np.array_split(x,16)])
tp,fp,fn=(int(m.sum()) for m in (p&(y==1),p&(y==0),~p&(y==1)))
(out/"diagnostic_externe.json").write_text(json.dumps(dict(signal_local=local,signal_externe=s,
    arbres_externes=dict(VP=tp,FP=fp,FN=fn,IoU=tp/(tp+fp+fn),precision=tp/max(1,tp+fp),rappel=tp/(tp+fn))),indent=2))
