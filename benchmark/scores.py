"""Pixel scores and raster helpers shared by the benchmark (pure NumPy, see tests/test_scores.py)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

NODATA = 255


@dataclass(frozen=True)
class Scores:
    tp: int
    fp: int
    fn: int

    @staticmethod
    def _ratio(num: int, den: int) -> float | None:
        return num / den if den else None

    @property
    def csi(self) -> float | None:
        """Critical Success Index, identical to the IoU of the flood class."""
        return self._ratio(self.tp, self.tp + self.fp + self.fn)

    @property
    def precision(self) -> float | None:
        return self._ratio(self.tp, self.tp + self.fp)

    @property
    def recall(self) -> float | None:
        return self._ratio(self.tp, self.tp + self.fn)

    @property
    def f1(self) -> float | None:
        return self._ratio(2 * self.tp, 2 * self.tp + self.fp + self.fn)

    def as_dict(self) -> dict:
        return {"tp": self.tp, "fp": self.fp, "fn": self.fn, "csi": self.csi,
                "precision": self.precision, "recall": self.recall, "f1": self.f1}


def confusion(pred: np.ndarray, ref: np.ndarray, valid: np.ndarray) -> Scores:
    """Count flood true positives, false positives and false negatives inside `valid`."""
    if not (pred.shape == ref.shape == valid.shape):
        raise ValueError(f"shape mismatch: {pred.shape}, {ref.shape}, {valid.shape}")
    p, r = pred & valid, ref & valid
    return Scores(int((p & r).sum()), int((p & ~r).sum()), int((~p & r).sum()))


def agreement_codes(codes: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Split a validation map (0 agree, 1 hit, 2 false alarm, 3 miss, 255 nodata) into pred, ref, valid."""
    return np.isin(codes, (1, 2)), np.isin(codes, (1, 3)), codes != NODATA


def mosaic(frames: list[np.ndarray], nodata: int = NODATA) -> np.ndarray:
    """Merge co-registered frames of one pass: highest valid value wins, nodata only where every frame is empty."""
    if not frames:
        raise ValueError("no frame to mosaic")
    stack = np.stack(frames)
    valid = stack != nodata
    merged = np.where(valid, stack, 0).max(axis=0).astype(np.uint8)
    return np.where(valid.any(axis=0), merged, nodata).astype(np.uint8)


def area_ha(mask: np.ndarray, pixel_m: float) -> float:
    return float(mask.sum()) * pixel_m * pixel_m / 10_000


def block_any(mask: np.ndarray, factor: int = 2) -> np.ndarray:
    """Downsample a boolean mask by `factor`, keeping a cell if any source pixel is set (thin features survive)."""
    h, w = mask.shape
    padded = np.zeros((-(-h // factor) * factor, -(-w // factor) * factor), dtype=bool)
    padded[:h, :w] = mask
    blocks = padded.reshape(padded.shape[0] // factor, factor, padded.shape[1] // factor, factor)
    return np.asarray(blocks.any(axis=(1, 3)))


def block_mean_db(linear: np.ndarray, factor: int = 2) -> np.ndarray:
    """Average linear backscatter over factor×factor blocks (NaN-aware), then convert to dB."""
    h, w = linear.shape
    padded = np.full((-(-h // factor) * factor, -(-w // factor) * factor), np.nan, dtype=np.float64)
    padded[:h, :w] = np.where(linear > 0, linear, np.nan)
    blocks = padded.reshape(padded.shape[0] // factor, factor, padded.shape[1] // factor, factor)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.nanmean(blocks, axis=(1, 3))
        return 10 * np.log10(mean)
