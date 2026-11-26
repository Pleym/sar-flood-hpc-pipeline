import json
import numpy as np
import torch
from reseau_temporel import OUT, DATE, normaliser, predire, reseau, mesurer

src=OUT/"externe"
ref=np.nanmedian([np.load(p) for p in sorted(src.glob("2023-*.npy")) if p.stem<DATE],axis=0)
db=np.load(src/(DATE+".npy"))
x=np.concatenate([normaliser(db),np.clip(np.nan_to_num(db-ref,nan=0),-20,20)/10])
net=reseau(True)
net.load_state_dict(torch.load(OUT/"unet_temporel.pt",weights_only=True))
score=predire(net.eval(),torch.from_numpy(x).cuda())
y=np.load(src/"cible.npy")
result=mesurer(y,score)
result.update(pixels=int((y>=0).sum()),pixels_ems=int((y==1).sum()),decalage_est_metres=18000)
(OUT/"externe.json").write_text(json.dumps(result,indent=2))
print(result)

# L'ancienne chaîne utilise la segmentation d'eau mono-date comme variable auxiliaire.
eau = reseau(False).eval()
np.save(src/"unet_eau.npy",predire(eau,torch.from_numpy(normaliser(db)).cuda())>=.5)
