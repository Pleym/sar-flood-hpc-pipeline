"""Extraire VV/VH en puissance linéaire sur la grille du projet et contrôler les pixels."""
import csv
import sys
import os
import socket
import time
from pathlib import Path

import numpy as np
import rasterio
import requests
from urllib.parse import urlsplit
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
from rasterio.windows import Window
from distributed import Client, get_task_stream
import json


def preparer(row, data, tokens):
    date = row["date"]
    destination = data / "rtc" / f"{date}.tif"
    if destination.exists():
        return date
    tmp = destination.with_suffix(f".{os.getpid()}.tmp")
    with rasterio.open(data / "calais_VV_2023-11-07.tif") as ref:
        grid = dict(crs=ref.crs, transform=ref.transform, width=ref.width, height=ref.height)
    try:
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="3"), rasterio.open(
                tmp, "w", driver="GTiff", count=2, dtype="float32", nodata=np.nan,
                tiled=True, compress="deflate", **grid) as dst:
            for index, band in enumerate(("vv","vh"),1):
                asset = urlsplit(row[band])
                key = (asset.hostname, asset.path.split("/")[1])
                with rasterio.open(row[band]+"?"+tokens[key]) as src, WarpedVRT(
                        src, **grid, resampling=Resampling.bilinear, dtype="float32", nodata=np.nan) as vrt:
                    values = vrt.read(1)
                values[values <= 0] = np.nan
                if not np.isfinite(values).any():
                    raise ValueError(f"Bande vide {date} {band}")
                dst.write(values,index)
                dst.set_band_description(index,band.upper())
        os.replace(tmp,destination)
    finally:
        tmp.unlink(missing_ok=True)
    return date


def controle(path, row, col):
    import resource
    with rasterio.open(path) as src:
        w = Window(col,row,min(512,src.width-col),min(512,src.height-row))
        image = src.read(window=w)
    valides = np.all(np.isfinite(image) & (image>0),axis=0)
    return dict(date=path.stem,row=row,col=col,pixels=int(valides.sum()),
                somme_vv=float(np.sum(image[0][valides],dtype="float64")),
                noeud=socket.gethostname(),rss_pic_kio=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    scheduler, dossier, inventaire, sortie = sys.argv[1:]
    data = Path(dossier)
    out = Path(sortie)
    (data/"rtc").mkdir(exist_ok=True)
    rows = [r for r in csv.DictReader(open(inventaire)) if r["rtc"]]
    with Client(scheduler_file=scheduler) as client:
        client.wait_for_workers(int(os.environ["SLURM_JOB_NUM_NODES"]),timeout=90)
        debut = time.monotonic()
        tokens = {}
        if any(not (data/"rtc"/(r["date"]+".tif")).exists() for r in rows):
            token = Path(os.environ["RTC_TOKEN_FILE"]).read_text().strip()
            tokens[("sentinel1euwestrtc.blob.core.windows.net","sentinel1-grd-rtc")] = token
        client.gather([client.submit(preparer,r,data,tokens,retries=1) for r in rows])
        prep_sec = time.monotonic()-debut
        with rasterio.open(data / "rtc" / (rows[0]["date"]+".tif")) as src:
            h,w = src.shape
        repetitions = []
        etalon = None
        for essai in range(6):
            with get_task_stream(client=client) as trace:
                debut = time.monotonic()
                tiles = client.gather([
                    client.submit(controle, data/"rtc"/(r["date"]+".tif"), y, x, pure=False)
                    for r in rows for y in range(0,h,512) for x in range(0,w,512)
                ])
                elapsed = time.monotonic()-debut
            signature = [(t["date"],t["row"],t["col"],t["pixels"],t["somme_vv"]) for t in tiles]
            if etalon is not None and signature != etalon:
                raise ValueError("Résultats divergents lors de la répétition")
            etalon = signature
            if essai:
                repetitions.append(elapsed)
        elapsed = float(np.median(repetitions))
        (out/"taches.json").write_text(json.dumps(trace.data,default=str))
        with (out/"tuiles.csv").open("w",newline="") as f:
            writer = csv.DictWriter(f,fieldnames=tiles[0])
            writer.writeheader()
            writer.writerows(tiles)
        print(json.dumps(dict(job=os.environ["SLURM_JOB_ID"],preparation_s=prep_sec,
                         controle_s=elapsed,repetitions_s=repetitions,tuiles=len(tiles),tuiles_s=len(tiles)/elapsed,
                         pixels=sum(t["pixels"] for t in tiles),
                         noeuds=sorted({t["noeud"] for t in tiles})),indent=2),file=(out/"mesures.json").open("w"))
