"""Préparer les tuiles annotées et conserver les découpages officiels."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import csv
import os
import requests
import numpy as np
from rasterio.io import MemoryFile
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
root=Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")/"sen1"
root.mkdir(exist_ok=True)
base="https://storage.googleapis.com/sen1floods11/v1.1/"
def lire(session, url):
    res=session.get(base+url,timeout=60)
    res.raise_for_status()
    return res
def tuile(pair):
    a,b=pair
    dest=root/(a.removesuffix("_S1Hand.tif")+".npz")
    if dest.exists():
        return
    with requests.Session() as session:
        session.mount("https://",HTTPAdapter(max_retries=Retry(total=3,backoff_factor=1,status_forcelist=[429,500,502,503])))
        images=[]
        for folder,nom in zip(("S1Hand","LabelHand"),pair):
            raw=lire(session,"data/flood_events/HandLabeled/"+folder+"/"+nom)
            with MemoryFile(raw.content) as mem,mem.open() as src:
                images.append(src.read())
    x,y=images
    tmp=dest.with_suffix(".tmp.npz")
    np.savez_compressed(tmp,x=x.astype("float32"),y=y[0].astype("int8"))
    tmp.replace(dest)
for split in ("train","valid","test","bolivia"):
    content=lire(requests,"splits/flood_handlabeled/flood_"+split+"_data.csv").text
    pairs=list(csv.reader(content.splitlines()))
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(tuile,pairs))
    (root/(split+".txt")).write_text("\n".join(a.removesuffix("_S1Hand.tif") for a,b in pairs))
    print(split,len(pairs),flush=True)
