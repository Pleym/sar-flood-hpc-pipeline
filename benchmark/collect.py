"""Benchmark the Calais detectors against Copernicus GFM and add GFM-style QA flags.

Runs on ROMEO (network + rasterio). Reads the project rasters under $SAR_FLOOD_ROOT, queries the
EODC STAC for the operational Global Flood Monitoring (GFM) layers and Open-Meteo for ERA5, then
writes into OUT_DIR:
  benchmark.json  scores, areas, QA statistics, ERA5 conditions and provenance
  layers.npz      one 20 m bitfield per acquisition date (see BITS) for the web view
  radar.npz       VV backscatter in dB at 20 m, scaled to uint8, plus the dry-reference median
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
import requests
from affine import Affine
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_geom

from scores import NODATA, agreement_codes, area_ha, block_any, block_mean_db, confusion, mosaic

STAC_SEARCH = "https://stac.eodc.eu/api/v1/search"
ERA5_URL = "https://archive-api.open-meteo.com/v1/archive"
BBOX = (1.80, 50.84, 2.04, 50.98)
ERA5_POINT = {"latitude": 50.88, "longitude": 1.92}
ERA5_VARS = ("temperature_2m", "soil_temperature_0_to_7cm", "snow_depth", "precipitation", "wind_speed_10m")
ERA5_PERIOD = ("2023-09-01", "2024-01-31")
S1_PASS_HOUR = "06:00"
GFM_QA = ("ensemble_flood_extent", "exclusion_mask", "advisory_flags", "reference_water_mask")
GFM_MEMBERS = ("dlr_flood_extent", "tuw_flood_extent", "list_flood_extent")
REFERENCE_COUNT = 4
EVENT_DATE = "2023-11-07"
EXTERNAL_SHIFT_M = 18_000
PIXEL_M = 10
WEB_FACTOR = 2
DB_RANGE = (-25.0, 0.0)
BITS = {"trees": 0, "unet": 1, "gfm": 2, "advisory": 3, "exclusion": 4, "ref_water": 5, "ems": 6, "nodata": 7}
GDAL_ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_MAX_RETRY": "4", "GDAL_HTTP_RETRY_DELAY": "2"}


@dataclass(frozen=True)
class Grid:
    crs: rasterio.crs.CRS
    transform: Affine
    width: int
    height: int

    def shifted(self, dx_m: float) -> Grid:
        return Grid(self.crs, Affine.translation(dx_m, 0) * self.transform, self.width, self.height)


def read_band(path: Path) -> np.ndarray:
    with rasterio.open(path) as src:
        return src.read(1)


def grid_of(path: Path) -> Grid:
    with rasterio.open(path) as src:
        return Grid(src.crs, src.transform, src.width, src.height)


def gfm_items(day: str) -> list[dict]:
    params = {"collections": "GFM", "bbox": ",".join(map(str, BBOX)),
              "datetime": f"{day}T00:00:00Z/{day}T23:59:59Z", "limit": 20}
    response = requests.get(STAC_SEARCH, params=params, timeout=60)
    response.raise_for_status()
    return response.json()["features"]


def warp(href: str, grid: Grid) -> np.ndarray:
    with rasterio.open(href) as src, WarpedVRT(src, crs=grid.crs, transform=grid.transform, width=grid.width,
                                               height=grid.height, resampling=Resampling.nearest,
                                               nodata=NODATA) as vrt:
        return vrt.read(1)


def gfm_layers(day: str, grid: Grid, assets: tuple[str, ...]) -> tuple[dict[str, np.ndarray], list[str]]:
    items = gfm_items(day)
    if not items:
        raise LookupError(f"no GFM item over the AOI on {day}")
    layers = {name: mosaic([warp(it["assets"][name]["href"], grid) for it in items if name in it["assets"]])
              for name in assets}
    return layers, [it["id"] for it in items]


def ems_aoi(zip_path: Path, grid: Grid) -> np.ndarray:
    with zipfile.ZipFile(zip_path) as archive:
        name = next(n for n in archive.namelist() if n.endswith("areaOfInterestA_v1.json"))
        features = json.loads(archive.read(name))["features"]
    shapes = [transform_geom("EPSG:4326", grid.crs, f["geometry"]) for f in features]
    return rasterize(shapes, out_shape=(grid.height, grid.width), transform=grid.transform).astype(bool)


def era5() -> dict:
    # Open-Meteo "best match": ERA5 for the atmosphere, ERA5-Land where available (snow depth is null in plain ERA5)
    params = {**ERA5_POINT, "start_date": ERA5_PERIOD[0], "end_date": ERA5_PERIOD[1],
              "hourly": ",".join(ERA5_VARS), "timezone": "UTC"}
    response = requests.get(ERA5_URL, params=params, timeout=60)
    response.raise_for_status()
    return response.json()["hourly"]


def conditions_at_pass(hourly: dict, day: str) -> dict:
    index = hourly["time"].index(f"{day}T{S1_PASS_HOUR}")
    return {var: hourly[var][index] for var in ERA5_VARS}


def event_scores(root: Path, trees_cv: Path, gfm: dict[str, np.ndarray]) -> dict:
    """7 Nov against Copernicus EMS: our cross-validated maps versus GFM, in two evaluation zones."""
    v1_pred, ref, valid = agreement_codes(read_band(root / "calais-vv/resultats_v1/accord_EMS_validation.tif"))
    methods = {"V1 thresholds (CV)": v1_pred,
               "Temporal U-Net (CV)": agreement_codes(read_band(root / "reseau_temporel/export/validation.tif"))[0],
               "Gradient boosting (CV)": agreement_codes(read_band(trees_cv))[0],
               "GFM ensemble": gfm["ensemble_flood_extent"] == 1}
    methods.update({f"GFM {m.split('_')[0].upper()}": gfm[m] == 1 for m in GFM_MEMBERS})
    zone = valid & (gfm["ensemble_flood_extent"] != NODATA)
    sensitive = zone & (gfm["exclusion_mask"] == 0) & (gfm["reference_water_mask"] != 1)
    zones = {"evaluation_zone": zone, "gfm_sensitive_zone": sensitive}
    return {"ems_pixels": int((ref & zone).sum()),
            "zone_pixels": {k: int(v.sum()) for k, v in zones.items()},
            "scores": {z: {m: confusion(p, ref, mask).as_dict() for m, p in methods.items()}
                       for z, mask in zones.items()}}


def external_scores(root: Path, grid: Grid, ems_zip: Path) -> tuple[dict, list[str]]:
    """GFM on the +18 km held-out rectangle, on the whole rectangle and inside the EMS area of interest."""
    gfm, ids = gfm_layers(EVENT_DATE, grid, ("ensemble_flood_extent",))
    ref = np.load(root / "reseau_temporel/externe/cible.npy") == 1
    valid = gfm["ensemble_flood_extent"] != NODATA
    aoi = ems_aoi(ems_zip, grid)
    pred = gfm["ensemble_flood_extent"] == 1
    return {"aoi_fraction": float(aoi.mean()), "ems_pixels_outside_aoi": int((ref & ~aoi).sum()),
            "gfm_whole_rectangle": confusion(pred, ref, valid).as_dict(),
            "gfm_inside_ems_aoi": confusion(pred, ref, valid & aoi).as_dict()}, ids


def date_record(day: str, maps: dict[str, np.ndarray], gfm: dict[str, np.ndarray] | None, hourly: dict) -> dict:
    trees, unet = maps["trees"], maps["unet"]
    if gfm is None:  # GFM published no product for this pass
        base = (trees != NODATA) & (unet != NODATA)
        return {"date": day, "gfm_available": False,
                "area_ha": {"trees": area_ha((trees == 1) & base, PIXEL_M), "unet": area_ha((unet == 1) & base, PIXEL_M),
                            "gfm": None, "trees_qa": None},
                "agreement_with_gfm": None, "advisory": None, "exclusion_fraction": None,
                "era5_at_pass": conditions_at_pass(hourly, day)}
    common = (trees != NODATA) & (unet != NODATA) & (gfm["ensemble_flood_extent"] != NODATA)
    sensitive = common & (gfm["exclusion_mask"] == 0) & (gfm["reference_water_mask"] != 1)
    flagged = common & (gfm["advisory_flags"] != NODATA) & (gfm["advisory_flags"] > 0)
    t, u, g = trees == 1, unet == 1, gfm["ensemble_flood_extent"] == 1
    values, counts = np.unique(gfm["advisory_flags"][common], return_counts=True)
    return {"date": day, "gfm_available": True,
            "area_ha": {"trees": area_ha(t & common, PIXEL_M), "unet": area_ha(u & common, PIXEL_M),
                        "gfm": area_ha(g & common, PIXEL_M),
                        "trees_qa": area_ha(t & sensitive & ~flagged, PIXEL_M)},
            "agreement_with_gfm": {"trees": confusion(t, g, sensitive).as_dict(),
                                   "unet": confusion(u, g, sensitive).as_dict()},
            "advisory": {"fraction_of_area": float(flagged.sum() / common.sum()),
                         "fraction_of_trees_detections": float((t & flagged).sum() / max((t & common).sum(), 1)),
                         "values": {int(v): int(c) for v, c in zip(values, counts)}},
            "exclusion_fraction": float((common & (gfm["exclusion_mask"] == 1)).sum() / common.sum()),
            "era5_at_pass": conditions_at_pass(hourly, day)}


def bitfield(maps: dict[str, np.ndarray], gfm: dict[str, np.ndarray] | None, ems: np.ndarray | None) -> np.ndarray:
    masks = {"trees": maps["trees"] == 1, "unet": maps["unet"] == 1, "nodata": maps["trees"] == NODATA}
    if gfm is not None:
        adv = gfm["advisory_flags"]
        masks.update({"gfm": gfm["ensemble_flood_extent"] == 1, "advisory": (adv != NODATA) & (adv > 0),
                      "exclusion": gfm["exclusion_mask"] == 1, "ref_water": gfm["reference_water_mask"] == 1})
    if ems is not None:
        masks["ems"] = ems
    out = np.zeros(block_any(masks["trees"], WEB_FACTOR).shape, dtype=np.uint8)
    for name, mask in masks.items():
        out |= block_any(mask, WEB_FACTOR).astype(np.uint8) << BITS[name]
    return out


def radar_uint8(path: Path) -> np.ndarray:
    db = block_mean_db(read_band(path).astype(np.float64), WEB_FACTOR)
    scaled = (np.clip(db, *DB_RANGE) - DB_RANGE[0]) / (DB_RANGE[1] - DB_RANGE[0]) * 254
    return np.where(np.isfinite(db), scaled, 255).astype(np.uint8)


def run(root: Path, trees_cv: Path, out: Path, trees_dir: Path) -> None:
    dates = sorted(p.stem for p in (root / "calais-vv/rtc").glob("*.tif"))
    replay = dates[REFERENCE_COUNT:]
    grid = grid_of(root / f"calais-vv/rtc/{EVENT_DATE}.tif")
    hourly = era5()
    gfm_event, event_ids = gfm_layers(EVENT_DATE, grid, GFM_QA + GFM_MEMBERS)
    external, external_ids = external_scores(root, grid.shifted(EXTERNAL_SHIFT_M),
                                             root / "calais-vv/EMSR706_AOI01_FEP.zip")
    ems = agreement_codes(read_band(root / "calais-vv/resultats_v1/accord_EMS_validation.tif"))[1]
    timeline, layers, provenance = [], {}, {EVENT_DATE: event_ids}
    for day in replay:
        logging.info("date %s", day)
        try:
            gfm, ids = (gfm_event, event_ids) if day == EVENT_DATE else gfm_layers(day, grid, GFM_QA)
        except LookupError as missing:
            logging.warning("%s", missing)
            gfm, ids = None, []
        provenance[day] = ids
        maps = {"trees": read_band(trees_dir / f"{day}_crue.tif"),
                "unet": read_band(root / f"reseau_temporel/export/{day}_crue.tif")}
        timeline.append(date_record(day, maps, gfm, hourly))
        layers[day] = bitfield(maps, gfm, ems if day == EVENT_DATE else None)
    radar = {day: radar_uint8(root / f"calais-vv/rtc/{day}.tif") for day in dates}
    reference = np.median(np.stack([radar[d] for d in dates[:REFERENCE_COUNT]]).astype(np.float64), axis=0)
    radar["reference"] = reference.astype(np.uint8)
    out.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out / "layers.npz", **layers)
    np.savez_compressed(out / "radar.npz", **radar)
    summary = {"event": event_scores(root, trees_cv, gfm_event), "external": external, "timeline": timeline,
               "era5": {"point": ERA5_POINT, "hourly": hourly}, "bits": BITS, "db_range": DB_RANGE,
               "web_pixel_m": PIXEL_M * WEB_FACTOR, "dates": dates, "reference_dates": dates[:REFERENCE_COUNT],
               "provenance": {"gfm_items": provenance, "gfm_external_items": external_ids, "stac": STAC_SEARCH,
                              "era5": ERA5_URL, "slurm_job": os.environ.get("SLURM_JOB_ID"),
                              "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}}
    (out / "benchmark.json").write_text(json.dumps(summary, indent=1))
    logging.info("wrote %s", out)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    default_root = Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=default_root)
    parser.add_argument("--trees-cv", type=Path, required=True, help="cross-validated trees map (validation_locale.tif)")
    parser.add_argument("--trees-dir", type=Path, default=default_root / "modele_v2/atlas_local",
                        help="folder of <date>_crue.tif gradient-boosting maps (default: original 0.5 threshold)")
    parser.add_argument("--out", type=Path, default=default_root / "benchmark")
    args = parser.parse_args()
    with rasterio.Env(**GDAL_ENV):
        run(args.root, args.trees_cv, args.out, args.trees_dir)


if __name__ == "__main__":
    main()
