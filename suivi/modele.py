"""Petit U-Net VV/VH. Sélection par IoU de validation et test des poids figés."""
import json
import os
import random
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset

racine=Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
data=racine/"sen1"
out=racine/"modele_v2"
out.mkdir(exist_ok=True)
torch.manual_seed(42)
random.seed(42)
np.random.seed(42)
torch.set_num_threads(3)

def bloc(a,b):
    return nn.Sequential(nn.Conv2d(a,b,3,padding=1),nn.BatchNorm2d(b),nn.ReLU(),
                         nn.Conv2d(b,b,3,padding=1),nn.BatchNorm2d(b),nn.ReLU())

class UNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.a=bloc(2,16)
        self.b=bloc(16,32)
        self.c=bloc(32,64)
        self.d=bloc(96,32)
        self.e=bloc(48,16)
        self.fin=nn.Conv2d(16,1,1)
        self.pool=nn.MaxPool2d(2)
        self.up=nn.Upsample(scale_factor=2,mode="nearest")
    def forward(self,x):
        a=self.a(x)
        b=self.b(self.pool(a))
        c=self.c(self.pool(b))
        d=self.d(torch.cat((self.up(c),b),dim=1))
        return self.fin(self.e(torch.cat((self.up(d),a),dim=1)))[:,0]

def normaliser(x):
    return (np.clip(np.nan_to_num(x,nan=-35),-35,5)+15)/10

class Tuiles(Dataset):
    def __init__(self, ids, apprentissage=False):
        self.images=[]
        self.apprentissage=apprentissage
        for id_ in ids:
            with np.load(data/(id_+".npz")) as z:
                x,y=z["x"],z["y"]
                y[~np.all(np.isfinite(x)&(x>-100),axis=0)]=-1
                self.images.append((normaliser(x),y))
    def __len__(self):
        return len(self.images)
    def __getitem__(self,i):
        x,y=self.images[i]
        if self.apprentissage:
            a,b=np.random.randint(0,257,2)
            return x[:,a:a+256,b:b+256],y[a:a+256,b:b+256]
        return x,y

@torch.no_grad()
def evaluer(loader):
    net.eval()
    tp=fp=fn=0
    ious=[]
    for x,y in loader:
        pred=(net(x.cuda())>=0).cpu()
        for p,ref in zip(pred,y):
            t=int((p&(ref==1)).sum())
            f=int((p&(ref==0)).sum())
            n=int((~p&(ref==1)).sum())
            tp+=t
            fp+=f
            fn+=n
            if t+f+n:
                ious.append(t/(t+f+n))
    return dict(VP=tp,FP=fp,FN=fn,IoU=tp/(tp+fp+fn),IoU_moyenne_tuiles=float(np.mean(ious)),
                precision=tp/(tp+fp) if tp+fp else 0,rappel=tp/(tp+fn),F1=2*tp/(2*tp+fp+fn))

if __name__=="__main__":
    ids={s:(data/(s+".txt")).read_text().splitlines() for s in ("train","valid","test","bolivia")}
    bol=set(ids["bolivia"])
    for s in ("train","valid","test"):
        ids[s]=[i for i in ids[s] if i not in bol]
    assert sum(map(len,ids.values()))==len(set().union(*ids.values()))
    loaders={s:DataLoader(Tuiles(names,s=="train"),batch_size=8,shuffle=s=="train")
             for s,names in ids.items()}
    net=UNet().cuda()
    opt=torch.optim.AdamW(net.parameters(),lr=0.001)
    best=-1
    historique=[]
    for epoch in range(18):
        net.train()
        for x,y in loaders["train"]:
            y=y.cuda()
            ok=y>=0
            if not ok.any():
                continue
            z=net(x.cuda())[ok]
            label=y[ok].float()
            p=z.sigmoid()
            loss=nn.functional.binary_cross_entropy_with_logits(z,label)+(1-(2*(p*label).sum()+1)/(p.sum()+label.sum()+1))
            opt.zero_grad()
            loss.backward()
            opt.step()
        score=evaluer(loaders["valid"])["IoU"]
        historique.append(score)
        if score>best:
            best=score
            torch.save(net.state_dict(),out/"unet.pt")
        print(epoch+1,round(score,4),flush=True)
    net.load_state_dict(torch.load(out/"unet.pt",weights_only=True))
    result=dict(gpu=torch.cuda.get_device_name(),effectifs={s:len(v) for s,v in ids.items()},
                validation=historique,test=evaluer(loaders["test"]),bolivia=evaluer(loaders["bolivia"]))
    (out/"evaluation.json").write_text(json.dumps(result,indent=2))
    net.eval()
    with torch.no_grad():
        sample=next(iter(loaders["test"]))[0][:4]
        for device in ("cpu","cuda"):
            net.to(device)
            batch=sample.to(device)
            net(batch)
            if device=="cuda":
                torch.cuda.synchronize()
            start=time.perf_counter()
            for _ in range(10):
                net(batch)
            if device=="cuda":
                torch.cuda.synchronize()
            result[device+"_40_tuiles_s"]=time.perf_counter()-start
        (out/"evaluation.json").write_text(json.dumps(result,indent=2))
        for path in sorted((racine/"calais-vv/rtc").glob("*.npy")):
            x=torch.from_numpy(normaliser(np.load(path))).unsqueeze(0).cuda()
            h,w=x.shape[-2:]
            x=nn.functional.pad(x,(0,(-w)%4,0,(-h)%4),mode="replicate")
            np.save(out/(path.stem+".npy"),(net(x)[0,:h,:w]>=0).cpu().numpy())
