"""Build the self-contained project page (index.html at the repository root).

Inputs: benchmark/resultats/{benchmark.json, layers.npz, radar.npz} produced on ROMEO by collect.py,
the 20 m DEM and the existing result files. Needs only NumPy and Pillow.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import math
import statistics
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "benchmark/resultats"
TEMPLATE = REPO / "benchmark/site.template.html"
OUTPUT = REPO / "index.html"
DEM_NODATA = -32768
JPEG_QUALITY = 84
GRID_ORIGIN = (415500, 5648290)  # upper-left corner of the project grid, EPSG:32631
UTM31_CENTRAL_MERIDIAN = 3.0
BBOX_LATLON = (1.80, 50.84, 2.04, 50.98)
GRATICULE_LON = (1.85, 1.90, 1.95, 2.00)
GRATICULE_LAT = (50.86, 50.90, 50.94)
DS_VV, DS_DELTA, DS_STEP = (-26.0, -1.5), (-15.0, 8.5), 0.5  # decision-space histogram ranges (dB)
V1_THRESHOLDS = (-4.0, -18.0)  # final V1 map: ΔVV <= -4 dB and VV <= -18 dB (calais_v1/README.md)
STRIP_BOUNDS = [0, 427, 855, 1283, 1711]  # np.linspace(0, 1711, 5) in calais_v1/cartographier.py
STRIP_BUFFER = 50  # 500 m excluded around the test strip
TRANSFER_IOU = 0.014  # suivi/README.md: transferred U-Net minus usual water vs EMS
BENCH_JOB = {"id": "841063", "elapsed_s": 19, "node": "romeo-c022", "cpus": 2}  # from sacct
# Copernicus "Image of the Day", Sentinel-2, 11 Nov 2023 (Wikimedia Commons, attribution: European Union, Copernicus).
PRESS_IMAGE = REPO / "benchmark/assets/copernicus_2023-11-11_montreuil.jpg"
CALIBRATION = RESULTS / "calibration.json"
# OpenStreetMap waterways (Overpass, ODbL): [rank, x0, y0, x1, y1, ...] in 20 m grid pixels; rank 3 river/canal, 2 stream, 1 drain/ditch.
WATERWAYS = REPO / "benchmark/assets/osm_waterways.json"
DASK_JOBS = {"840727": 1, "840729": 2, "840730": 4}
ADVISORY_CODES = {"1": "low_backscatter", "2": "rough_water", "3": "both"}
# Published reference scores quoted in docs/plausibility_review.md (not like-for-like, see the page caveats).
SOTA = [
    {"name": "Copernicus GFM, 2025 quality report", "setting": "CSI on 12 large events (10 of 12)", "low": 72.7, "high": 89.1},
    {"name": "Kuro Siwo, UNet-ResNet50 (NeurIPS 2024)", "setting": "Unseen events, flood IoU", "low": 74, "high": 74},
    {"name": "Attentive U-Net, Sen1Floods11", "setting": "S1 VV/VH water IoU", "low": 67, "high": 67},
]


def image_uri(path: Path) -> str | None:
    """Embed a JPEG asset as a data URI (None when the asset is absent)."""
    return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode() if path.exists() else None


def b64_zlib(array: np.ndarray) -> str:
    return base64.b64encode(zlib.compress(np.ascontiguousarray(array).tobytes(), 9)).decode()


def jpeg_uri(gray: np.ndarray) -> str:
    buffer = io.BytesIO()
    Image.fromarray(np.where(gray == 255, 0, gray).astype(np.uint8), "L").save(buffer, "JPEG", quality=JPEG_QUALITY,
                                                                              optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def dem_blob(shape: tuple[int, int]) -> str:
    dem = np.array(Image.open(REPO / "hydraulique/calais_mnt_20m.tif"), dtype=np.float32)
    out = np.full(shape, DEM_NODATA, dtype=np.int16)
    h, w = min(shape[0], dem.shape[0]), min(shape[1], dem.shape[1])
    tile = dem[:h, :w]
    out[:h, :w] = np.where(np.isfinite(tile), np.round(tile * 10), DEM_NODATA).astype(np.int16)
    return b64_zlib(out.astype("<i2"))


def era5_daily(hourly: dict) -> dict:
    days: dict[str, dict[str, list]] = {}
    for i, stamp in enumerate(hourly["time"]):
        day = days.setdefault(stamp[:10], {k: [] for k in ("t", "snow", "wind", "rain")})
        day["t"].append(hourly["temperature_2m"][i])
        day["snow"].append(hourly["snow_depth"][i] or 0)
        day["wind"].append(hourly["wind_speed_10m"][i])
        day["rain"].append(hourly["precipitation"][i] or 0)
    return {"date": list(days),
            "tmin": [min(d["t"]) for d in days.values()], "tmax": [max(d["t"]) for d in days.values()],
            "snow_cm": [round(max(d["snow"]) * 100, 1) for d in days.values()],
            "wind_max": [max(d["wind"]) for d in days.values()],
            "rain_mm": [round(sum(d["rain"]), 1) for d in days.values()]}


def timeline_entry(t: dict) -> dict:
    entry = {k: t[k] for k in ("date", "gfm_available", "area_ha", "exclusion_fraction", "era5_at_pass")}
    if t["agreement_with_gfm"]:
        entry["csi_vs_gfm"] = {k: v["csi"] for k, v in t["agreement_with_gfm"].items()}
    if t["advisory"]:
        total = sum(t["advisory"]["values"].values())
        entry["advisory"] = {"fraction": t["advisory"]["fraction_of_area"],
                             "on_trees": t["advisory"]["fraction_of_trees_detections"],
                             "codes": {name: t["advisory"]["values"].get(code, 0) / total
                                       for code, name in ADVISORY_CODES.items()}}
    return entry


def hpc_facts() -> dict:
    medians = {}
    for job, nodes in DASK_JOBS.items():
        reps = json.loads((REPO / f"suivi/resultats/jobs/{job}/mesures.json").read_text())["repetitions_s"]
        medians[nodes] = {"median_s": statistics.median(reps), "runs_s": reps, "job": job}
    evaluation = json.loads((REPO / "suivi/resultats/evaluation.json").read_text())
    return {"dask": medians, "gpu": {"name": evaluation["gpu"], "gpu_s": evaluation["cuda_40_tuiles_s"],
                                     "cpu_s": evaluation["cpu_40_tuiles_s"], "cpu_threads": 3, "passes": 40},
            "sen1floods11": {"test_iou": evaluation["test"]["IoU"], "bolivia_iou": evaluation["bolivia"]["IoU"]}}


def hydraulics() -> dict:
    sim = json.loads((REPO / "hydraulique/resultats/simulation.json").read_text())
    final = [run[-1] for run in sim["bilans"]]
    return {"init_ha": sim["init_ha"], "inflow_m3s": [0, 2, 6],
            "final": [{"surface_ha": f["surface_ha"], "volume_m3": f["volume_m3"]} for f in final[:3]]}


def external(bench: dict) -> dict:
    unet = json.loads((REPO / "suivi/resultats/temporel/externe.json").read_text())
    trees = json.loads((REPO / "suivi/resultats/temporel/diagnostic_externe.json").read_text())["arbres_externes"]
    gfm = bench["external"]["gfm_inside_ems_aoi"]
    return {"aoi_fraction": bench["external"]["aoi_fraction"],
            "methods": [{"key": "gfm", "name": "Copernicus GFM ensemble", "csi": gfm["csi"],
                         "precision": gfm["precision"], "recall": gfm["recall"]},
                        {"key": "trees", "name": "Gradient boosting, frozen", "csi": trees["IoU"],
                         "precision": trees["precision"], "recall": trees["rappel"]},
                        {"key": "unet", "name": "Temporal U-Net, frozen", "csi": unet["IoU"],
                         "precision": unet["precision"], "recall": unet["rappel"]}]}


def utm31(lon: float, lat: float) -> tuple[float, float]:
    """WGS84 geographic -> UTM zone 31N (EPSG:32631), Snyder's series; checked in tests/test_site.py."""
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi, lam = math.radians(lat), math.radians(lon)
    n = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    t, c = math.tan(phi) ** 2, ep2 * math.cos(phi) ** 2
    big_a = math.cos(phi) * (lam - math.radians(UTM31_CENTRAL_MERIDIAN))
    m = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi
             - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi)
             - (35 * e2 ** 3 / 3072) * math.sin(6 * phi))
    easting = k0 * n * (big_a + (1 - t + c) * big_a ** 3 / 6
                        + (5 - 18 * t + t ** 2 + 72 * c - 58 * ep2) * big_a ** 5 / 120) + 500_000
    northing = k0 * (m + n * math.tan(phi) * (big_a ** 2 / 2 + (5 - t + 9 * c + 4 * c ** 2) * big_a ** 4 / 24
                                              + (61 - 58 * t + t ** 2 + 600 * c - 330 * ep2) * big_a ** 6 / 720))
    return easting, northing


def to_px(lon: float, lat: float, pixel_m: float) -> tuple[float, float]:
    easting, northing = utm31(lon, lat)
    return round((easting - GRID_ORIGIN[0]) / pixel_m, 1), round((GRID_ORIGIN[1] - northing) / pixel_m, 1)


def ring_centroid(ring: list[list[float]]) -> tuple[float, float, float]:
    area = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    area /= 2
    return (cx / (6 * area), cy / (6 * area), abs(area)) if area else (ring[0][0], ring[0][1], 0.0)


def basemap(pixel_m: float) -> dict:
    """Commune outlines, labels and graticule ticks in 20 m grid pixels, for the study-area figure."""
    geo = json.loads((REPO / "suivi/resultats/expertise/communes_18janvier.geojson").read_text())
    communes = []
    for feature in geo["features"]:
        geom = feature["geometry"]
        polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        rings = [[list(to_px(lon, lat, pixel_m)) for lon, lat, *_ in poly[0]] for poly in polygons]
        cx, cy, area = max((ring_centroid(r) for r in rings), key=lambda c: c[2])
        communes.append({"name": feature["properties"]["nom"], "rings": rings, "label": [round(cx, 1), round(cy, 1)],
                         "area_px": round(area)})
    south, west = BBOX_LATLON[1], BBOX_LATLON[0]
    return {"communes": communes,
            "lon_ticks": [[lon, to_px(lon, south + 0.003, pixel_m)[0]] for lon in GRATICULE_LON],
            "lat_ticks": [[lat, to_px(west + 0.003, lat, pixel_m)[1]] for lat in GRATICULE_LAT]}


def box_mean_db(db: np.ndarray, size: int = 3) -> np.ndarray:
    """size×size mean in linear power, NaN-aware, returned in dB (≈ the 50 m window of V1 at 20 m pixels)."""
    lin = np.where(np.isfinite(db), 10 ** (db / 10), 0.0)
    ok = np.isfinite(db).astype(float)
    pad = size // 2
    lin_p, ok_p = np.pad(lin, pad), np.pad(ok, pad)
    total = sum(lin_p[i:i + db.shape[0], j:j + db.shape[1]] for i in range(size) for j in range(size))
    count = sum(ok_p[i:i + db.shape[0], j:j + db.shape[1]] for i in range(size) for j in range(size))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(count == size * size, 10 * np.log10(total / count), np.nan)


def decision_space(radar: np.lib.npyio.NpzFile, layers: np.lib.npyio.NpzFile, db_range: list[float]) -> dict:
    """2D histograms of (VV on 7 Nov, ΔVV vs 26 Oct) inside and outside the EMS polygons: the V1 decision space."""
    to_db = lambda u: np.where(u == 255, np.nan, u / 254 * (db_range[1] - db_range[0]) + db_range[0])
    after, before = box_mean_db(to_db(radar["2023-11-07"])), box_mean_db(to_db(radar["2023-10-26"]))
    bits = layers["2023-11-07"]
    valid = np.isfinite(after) & np.isfinite(before) & ((bits >> 7) & 1 == 0)
    ems = (bits >> 6) & 1 == 1
    delta = after - before
    vv_edges, dl_edges = np.arange(*DS_VV, DS_STEP), np.arange(*DS_DELTA, DS_STEP)
    hist = lambda m: np.histogram2d(delta[m], after[m], bins=[dl_edges, vv_edges])[0].astype(int).tolist()
    inside, outside = valid & ems, valid & ~ems
    caught = inside & (delta <= V1_THRESHOLDS[0]) & (after <= V1_THRESHOLDS[1])
    return {"vv_edges": vv_edges.round(2).tolist(), "delta_edges": dl_edges.round(2).tolist(),
            "ems": hist(inside), "other": hist(outside), "thresholds": V1_THRESHOLDS,
            "ems_median_vv": float(np.median(after[inside])), "ems_median_delta": float(np.median(delta[inside])),
            "ems_caught_fraction": float(caught.sum() / inside.sum()), "pixel_m": 20, "window": "3×3 (60 m)"}


def v1_totals() -> dict[str, float]:
    with (REPO / "calais_v1/resultats/validation.csv").open() as handle:
        return {r["methode"]: float(r["IoU"]) for r in csv.DictReader(handle) if r["secteur"] == "ensemble"}


def iou(tp: int, fp: int, fn: int) -> float:
    return tp / (tp + fp + fn) if tp + fp + fn else 0.0


def strips() -> dict:
    """Per-sector scores of the 4-fold spatial cross-validation (west to east)."""
    v1 = {}
    with (REPO / "calais_v1/resultats/validation.csv").open() as handle:
        for r in csv.DictReader(handle):
            if r["secteur"] != "ensemble":
                v1.setdefault(r["methode"], []).append(float(r["IoU"]))
    temporal = json.loads((REPO / "suivi/resultats/temporel/validation.json").read_text())
    trees = json.loads((REPO / "suivi/resultats/adaptation.json").read_text())["secteurs_VP_FP_FN"]
    radar_only = json.loads((REPO / "suivi/resultats/ablation_radar.json").read_text())["secteurs_VP_FP_FN"]
    return {"bounds_10m": STRIP_BOUNDS, "buffer_10m": STRIP_BUFFER,
            "methods": {"V1 thresholds": v1["VV_local"], "Raw change threshold": v1["seuil_brut"],
                        "Mono-date U-Net": [s["IoU"] for s in temporal["une_date"]["secteurs"]],
                        "Temporal U-Net": [s["IoU"] for s in temporal["temporel"]["secteurs"]],
                        "Gradient boosting": [iou(*s) for s in trees],
                        "Gradient boosting, radar only": [iou(*s) for s in radar_only]}}


def learning() -> dict:
    evaluation = json.loads((REPO / "suivi/resultats/evaluation.json").read_text())
    adaptation = json.loads((REPO / "suivi/resultats/adaptation.json").read_text())
    radar_only = json.loads((REPO / "suivi/resultats/ablation_radar.json").read_text())
    temporal = json.loads((REPO / "suivi/resultats/temporel/validation.json").read_text())
    diag = json.loads((REPO / "suivi/resultats/temporel/diagnostic_externe.json").read_text())
    return {"val_iou": evaluation["validation"], "splits": evaluation["effectifs"],
            "ladder": [  # cross-validated (or direct-transfer) CSI at Calais, in the order the studies built them
                {"name": "U-Net transferred from Sen1Floods11", "csi": TRANSFER_IOU, "study": 2},
                {"name": "Raw change threshold", "csi": v1_totals()["seuil_brut"], "study": 1},
                {"name": "V1 thresholds (VV level + change)", "csi": v1_totals()["VV_local"], "study": 1},
                {"name": "Mono-date U-Net, fine-tuned", "csi": temporal["une_date"]["total"]["IoU"], "study": 2},
                {"name": "Gradient boosting + U-Net channel", "csi": adaptation["IoU"], "study": 3},
                {"name": "Gradient boosting, radar only", "csi": radar_only["IoU"], "study": 3},
                {"name": "Temporal U-Net, fine-tuned", "csi": temporal["temporel"]["total"]["IoU"], "study": 2}],
            "signal": {"calais_delta": diag["signal_local"]["mediane_delta_VV_dB_EMS"],
                       "external_delta": diag["signal_externe"]["mediane_delta_VV_dB_EMS"],
                       "calais_vv": diag["signal_local"]["mediane_VV_dB_EMS"],
                       "external_vv": diag["signal_externe"]["mediane_VV_dB_EMS"]}}


def pass_times() -> dict:
    with (REPO / "suivi/resultats/inventaire.csv").open() as handle:
        return {r["date"]: f"{r['grd'][26:28]}:{r['grd'][28:30]}:{r['grd'][30:32]}" for r in csv.DictReader(handle)}


def hydraulics_series() -> list[dict]:
    sim = json.loads((REPO / "hydraulique/resultats/simulation.json").read_text())
    return [{"inflow_m3s": q, "minutes": [b["secondes"] / 60 for b in run], "surface_ha": [b["surface_ha"] for b in run],
             "volume_m3": [b["volume_m3"] for b in run]} for q, run in zip((0, 2, 6), sim["bilans"])]


def main() -> None:
    bench = json.loads((RESULTS / "benchmark.json").read_text())
    layers, radar = np.load(RESULTS / "layers.npz"), np.load(RESULTS / "radar.npz")
    replay = [t["date"] for t in bench["timeline"]]
    shape = layers[replay[0]].shape
    data = {"grid": {"width": shape[1], "height": shape[0], "pixel_m": bench["web_pixel_m"],
                     "origin": list(GRID_ORIGIN), "epsg": 32631, "dem_nodata": DEM_NODATA},
            "dates": bench["dates"], "reference_dates": bench["reference_dates"], "replay": replay,
            "bits": bench["bits"], "db_range": bench["db_range"],
            "timeline": [timeline_entry(t) for t in bench["timeline"]],
            "event": bench["event"], "external": external(bench), "era5": era5_daily(bench["era5"]["hourly"]),
            "hpc": {**hpc_facts(), "benchmark_job": BENCH_JOB}, "hydraulics": hydraulics(),
            "hydro_series": hydraulics_series(), "sota": SOTA, "provenance": bench["provenance"],
            "basemap": basemap(bench["web_pixel_m"]), "decision": decision_space(radar, layers, bench["db_range"]),
            "strips": strips(), "learning": learning(), "pass_utc": pass_times(),
            "press": image_uri(PRESS_IMAGE),
            "waterways": json.loads(WATERWAYS.read_text()) if WATERWAYS.exists() else [], "calibration": json.loads(CALIBRATION.read_text()) if CALIBRATION.exists() else None}
    blobs = {"layers": b64_zlib(np.stack([layers[d] for d in replay])), "dem": dem_blob(shape)}
    images = {day: jpeg_uri(radar[day]) for day in radar.files}
    html = (TEMPLATE.read_text()
            .replace("/*__DATA__*/null", json.dumps(data, separators=(",", ":")))
            .replace("/*__BLOBS__*/null", json.dumps(blobs))
            .replace("/*__IMAGES__*/null", json.dumps(images)))
    OUTPUT.write_text(html)
    print(f"wrote {OUTPUT.relative_to(REPO)} ({OUTPUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
