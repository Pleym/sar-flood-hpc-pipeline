"""Calibrate the decision threshold of the gradient-boosting flood model with nested spatial cross-validation.

The model in suivi/adaptation.py is trained on every flooded pixel plus only 8 times as many dry pixels
(~11 % positives, against ~1.3 % in the scene) and thresholded at 0.5, so it over-detects. Here, for each
of the four west-east strips, the threshold maximising CSI is chosen by an inner cross-validation on the
three other strips only, then applied to the held-out strip. The replay maps use the median fold threshold.

Writes into OUT_DIR: <date>_crue.tif (same NoData mask as the original maps), validation_calibrated.tif
(0 agree, 1 hit, 2 false alarm, 3 miss, 255 nodata) and calibration.json.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path

import numpy as np
import rasterio
from scipy.ndimage import uniform_filter
from sklearn.ensemble import HistGradientBoostingClassifier

from scores import NODATA, confusion

SEED = 2023
NEGATIVES_PER_POSITIVE = 8
STRIPS = 4
BUFFER_PX = 50  # 500 m at 10 m
THRESHOLDS = np.round(np.arange(0.05, 0.96, 0.01), 2)
EVENT = "2023-11-07"
REFERENCE_BEFORE = "2023-10-26"
CHUNKS = 16


# --- features: mirrors suivi/adaptation.py (same windows, references and U-Net channel) ---
def boxcar_db(x: np.ndarray, size: int) -> np.ndarray:
    ok = np.isfinite(x) & (x > 0)
    weight = uniform_filter(ok.astype("float64"), size=(1, size, size))
    mean = uniform_filter(np.where(ok, x, 0).astype("float64"), size=(1, size, size))
    return np.where(weight > .9, 10 * np.log10(np.maximum(mean / np.maximum(weight, 1e-6), 1e-9)), np.nan).astype("float32")


def radar_features(path: Path) -> np.ndarray:
    with rasterio.open(path) as src:
        v = src.read()
    return np.concatenate([boxcar_db(v, size) for size in (5, 15)], axis=0)


def features(path: Path, dry_level: np.ndarray, unet_dir: Path) -> np.ndarray:
    v = radar_features(path)
    water = np.load(unet_dir / f"{path.stem}.npy").astype("float32")
    return np.moveaxis(np.concatenate((v, v - dry_level, uniform_filter(water, 15)[None])), 0, -1)


# --- model ---
def fit(x: np.ndarray, y: np.ndarray, selection: np.ndarray) -> HistGradientBoostingClassifier:
    rng = np.random.default_rng(SEED)
    pos, neg = np.flatnonzero(selection & y), np.flatnonzero(selection & ~y)
    idx = np.concatenate([pos, rng.choice(neg, min(len(neg), len(pos) * NEGATIVES_PER_POSITIVE), replace=False)])
    clf = HistGradientBoostingClassifier(max_iter=75, max_leaf_nodes=15, min_samples_leaf=80, random_state=SEED,
                                         early_stopping=False)
    return clf.fit(x.reshape(-1, x.shape[-1])[idx], y.ravel()[idx])


def proba(clf: HistGradientBoostingClassifier, x: np.ndarray) -> np.ndarray:
    return np.concatenate([clf.predict_proba(a.reshape(-1, a.shape[-1]))[:, 1].reshape(a.shape[:2])
                           for a in np.array_split(x, CHUNKS, axis=0)]).astype("float32")


def best_threshold(p: np.ndarray, y: np.ndarray, region: np.ndarray) -> tuple[float, float]:
    csis = [confusion(p >= t, y, region).csi or 0.0 for t in THRESHOLDS]
    k = int(np.argmax(csis))
    return float(THRESHOLDS[k]), float(csis[k])


def outside(col: np.ndarray, a: int, b: int) -> np.ndarray:
    return (col < a - BUFFER_PX) | (col >= b + BUFFER_PX)


def nested_cv(x: np.ndarray, y: np.ndarray, ok: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[dict]]:
    """Out-of-fold probabilities, calibrated predictions, and per-fold thresholds chosen without the test strip."""
    h, w = ok.shape
    col = np.broadcast_to(np.arange(w), (h, w))
    lim = np.linspace(0, w, STRIPS + 1, dtype=int)
    oof, calibrated, folds = np.zeros((h, w), "float32"), np.zeros((h, w), bool), []
    for k, (a, b) in enumerate(zip(lim[:-1], lim[1:])):
        train = ok & outside(col, a, b)
        inner = np.zeros((h, w), "float32")
        for j, (c, d) in enumerate(zip(lim[:-1], lim[1:])):
            if j == k:
                continue
            clf = fit(x, y, train & outside(col, c, d))
            inner[:, c:d] = proba(clf, x[:, c:d])
        t, inner_csi = best_threshold(inner, y, train)
        p = proba(fit(x, y, train), x[:, a:b])
        oof[:, a:b], calibrated[:, a:b] = p, p >= t
        folds.append({"strip": k + 1, "threshold": t, "inner_csi": inner_csi})
        logging.info("strip %d: threshold %.2f (inner CSI %.3f)", k + 1, t, inner_csi)
    return oof, calibrated, folds


def write_mask(path: Path, profile: dict, values: np.ndarray) -> None:
    with rasterio.open(path, "w", **{**profile, "count": 1, "dtype": "uint8", "nodata": NODATA}) as dst:
        dst.write(values.astype("uint8"), 1)


def run(root: Path, out: Path) -> None:
    rtc, unet_dir, maps = root / "calais-vv/rtc", root / "modele_v2", root / "modele_v2/atlas_local"
    dates = sorted(rtc.glob("*.tif"))
    reference = [p for p in dates if p.stem < REFERENCE_BEFORE]
    dry = np.nanmedian(np.stack([radar_features(p) for p in reference]), axis=0)
    with rasterio.open(root / "calais-vv/resultats_v1/accord_EMS_validation.tif") as src:
        codes, profile = src.read(1), src.profile
    y, ok = (codes == 1) | (codes == 3), codes != NODATA
    x = features(rtc / f"{EVENT}.tif", dry, unet_dir)
    oof, cv, folds = nested_cv(x, y, ok)
    default = confusion(oof >= 0.5, y, ok)
    calibrated = confusion(cv, y, ok)
    final_t = float(np.median([f["threshold"] for f in folds]))
    out.mkdir(parents=True, exist_ok=True)
    write_mask(out / "validation_calibrated.tif", profile,
               np.where(ok, np.select([cv & y, cv & ~y, ~cv & y], [1, 2, 3], default=0), NODATA))
    clf = fit(x, y, ok)
    areas = {}
    for p in dates:
        if p in reference:
            continue
        with rasterio.open(maps / f"{p.stem}_crue.tif") as src:
            original = src.read(1)
        flood = proba(clf, features(p, dry, unet_dir)) >= final_t
        valid = original != NODATA
        write_mask(out / f"{p.stem}_crue.tif", profile, np.where(valid, flood, NODATA))
        areas[p.stem] = {"default_ha": float((original == 1).sum() * .01), "calibrated_ha": float((flood & valid).sum() * .01)}
        logging.info("%s: %.0f ha -> %.0f ha", p.stem, areas[p.stem]["default_ha"], areas[p.stem]["calibrated_ha"])
    report = {"protocol": "nested 4-fold spatial CV; threshold chosen on the 3 training strips by inner CV",
              "folds": folds, "final_threshold": final_t, "ems_pixels": int((y & ok).sum()),
              "cv_default_0.5": default.as_dict(), "cv_calibrated": calibrated.as_dict(), "areas": areas,
              "slurm_job": os.environ.get("SLURM_JOB_ID")}
    (out / "calibration.json").write_text(json.dumps(report, indent=1))
    logging.info("CV CSI %.3f at 0.5 -> %.3f calibrated (final threshold %.2f)", default.csi, calibrated.csi, final_t)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    root = Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=root)
    parser.add_argument("--out", type=Path, default=root / "calibrated")
    args = parser.parse_args()
    run(args.root, args.out)


if __name__ == "__main__":
    main()
