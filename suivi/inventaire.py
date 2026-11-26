"""Inventorier les acquisitions couvrant entièrement le secteur de Calais."""
import csv
import sys
from pathlib import Path

import requests
from pystac_client import Client
from shapely.geometry import box, shape

bbox = [1.80, 50.84, 2.04, 50.98]
periode = "2023-09-01T00:00:00Z/2024-01-31T23:59:59Z"
catalogues = [
    ("grd", "https://stac.dataspace.copernicus.eu/v1", "sentinel-1-grd"),
    ("rtc", "https://planetarycomputer.microsoft.com/api/stac/v1", "sentinel-1-rtc"),
]
dates = {}
for produit, url, collection in catalogues:
    items = Client.open(url).search(collections=[collection], bbox=bbox, datetime=periode, limit=100)
    for item in items.items():
        p = item.properties
        if p.get("sat:relative_orbit") != 110 or p.get("sat:orbit_state") != "descending":
            continue
        if not shape(item.geometry).covers(box(*bbox)) or not {"vv", "vh"} <= item.assets.keys():
            continue
        date = p["datetime"][:10]
        r = dates.setdefault(date, dict(date=date, utc=p["datetime"], orbite=110, emprise_complete=True,
                                       polarisations="VV/VH", grd="", rtc="", vv="", vh="",
                                       reference_locale="EMSR706_AOI01_FEP" if date=="2023-11-07" else ""))
        if r[produit] and r[produit] != item.id:
            raise ValueError(f"Acquisition ambiguë {date} {produit}")
        r[produit] = item.id
        if produit == "rtc":
            for band in ("vv","vh"):
                r[band] = item.assets[band].href
if not dates:
    raise ValueError("Inventaire vide")
with Path(sys.argv[1]).open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=next(iter(dates.values())).keys())
    writer.writeheader()
    writer.writerows(dates[d] for d in sorted(dates))
