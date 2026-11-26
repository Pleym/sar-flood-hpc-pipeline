"""Comparer des U-Net ajustés sur une date et sur le changement temporel."""
import json
import os
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from modele import UNet, normaliser

ROOT = Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
RTC = ROOT / "calais-vv/rtc"
OUT = ROOT / "reseau_temporel"
OUT.mkdir(exist_ok=True)
DATE = "2023-11-07"
PUCE = 96
PAS = 48
ITERATIONS = 240
DATE_REFERENCE = "2023-10-26"


def entrees(date, reference, temporel):
    db = np.load(RTC / f"{date}.npy")
    actuel = normaliser(db)
    if temporel:
        ecart = np.clip(np.nan_to_num(db - reference, nan=0), -20, 20) / 10
        actuel = np.concatenate([actuel, ecart])
    return torch.from_numpy(actuel).cuda()


def reseau(temporel):
    net = UNet()
    net.load_state_dict(torch.load(ROOT / "modele_v2/unet.pt", weights_only=True))
    if temporel:
        origine = net.a[0]
        net.a[0] = nn.Conv2d(4, 16, 3, padding=1)
        with torch.no_grad():
            net.a[0].weight.zero_()
            net.a[0].weight[:, :2].copy_(origine.weight)
            net.a[0].bias.copy_(origine.bias)
    return net.cuda()


def entrainer(x, cible, debut, fin):
    rng = np.random.default_rng(42)
    torch.manual_seed(42)
    net = reseau(x.shape[0] == 4)
    optim = torch.optim.AdamW(net.parameters(), lr=0.0006)
    h, w = cible.shape
    puces, positives = [], []
    for j in range(0, h-PUCE+1, PAS):
        for i in range(0, w-PUCE+1, PAS):
            if debut is not None and i < fin+50 and i+PUCE > debut-50:
                continue
            bloc = cible[j:j+PUCE, i:i+PUCE]
            if np.mean(bloc >= 0) < .75:
                continue
            puces.append((j, i))
            if np.sum(bloc == 1) >= 60:
                positives.append((j, i))
    y = torch.from_numpy(cible).cuda()
    for _ in range(ITERATIONS):
        idx = [positives[k] for k in rng.integers(len(positives), size=6)]
        idx += [puces[k] for k in rng.integers(len(puces), size=10)]
        batch = torch.stack([x[:, j:j+PUCE, i:i+PUCE] for j, i in idx])
        labels = torch.stack([y[j:j+PUCE, i:i+PUCE] for j, i in idx])
        if rng.random() < .5:
            batch, labels = batch.flip([-1]), labels.flip([-1])
        logits = net(batch)[labels >= 0]
        truth = labels[labels >= 0].float()
        prob = logits.sigmoid()
        perte = F.binary_cross_entropy_with_logits(logits, truth)
        perte += 1 - (2*(prob*truth).sum()+1)/(prob.sum()+truth.sum()+1)
        optim.zero_grad()
        perte.backward()
        optim.step()
    return net.eval()


@torch.inference_mode()
def predire(net, x):
    h, w = x.shape[-2:]
    x = F.pad(x[None], (0,(-w)%4,0,(-h)%4), mode="replicate")
    return net(x)[0,:h,:w].sigmoid().cpu().numpy()


def mesurer(cible, score):
    ok = cible >= 0
    p, y = score[ok] >= .5, cible[ok] == 1
    tp, fp, fn = (int(a.sum()) for a in (p & y, p & ~y, ~p & y))
    return dict(VP=tp, FP=fp, FN=fn, precision=tp/max(1,tp+fp), rappel=tp/(tp+fn),
                IoU=tp/(tp+fp+fn), F1=2*tp/(2*tp+fp+fn))


if __name__ == "__main__":
    cible = np.load(OUT / "cible.npy")
    dates = sorted(p.stem for p in RTC.glob("*.npy"))
    ref = np.nanmedian([np.load(RTC / f"{d}.npy") for d in dates if d < DATE_REFERENCE], axis=0)
    resultats = {}
    for nom in ("une_date", "temporel"):
        temporel = nom == "temporel"
        x = entrees(DATE, ref, temporel)
        scores = np.zeros(cible.shape, dtype=np.float32)
        secteurs = []
        bords = np.linspace(0, cible.shape[1], 5, dtype=int)
        for debut, fin in zip(bords[:-1], bords[1:]):
            net = entrainer(x, cible, debut, fin)
            scores[:,debut:fin] = predire(net, x)[:,debut:fin]
            secteurs.append(mesurer(cible[:,debut:fin], scores[:,debut:fin]))
        resultats[nom] = dict(total=mesurer(cible, scores), secteurs=secteurs)
        print(nom, resultats[nom]["total"], flush=True)
        if temporel:
            np.save(OUT/"score_validation.npy", scores)
            final = entrainer(x, cible, None, None)
            torch.save(final.state_dict(), OUT/"unet_temporel.pt")
            for d in dates:
                if d >= DATE_REFERENCE:
                    np.save(OUT/f"{d}.npy", predire(final, entrees(d, ref, True)) >= .5)
    (OUT/"validation.json").write_text(json.dumps(resultats, indent=2))
