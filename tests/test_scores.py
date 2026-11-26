"""Unit tests for benchmark/scores.py. Run with pytest, or directly: python tests/test_scores.py"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
from scores import Scores, agreement_codes, area_ha, block_any, block_mean_db, confusion, mosaic  # noqa: E402


def test_confusion_counts_only_valid_pixels() -> None:
    pred = np.array([[1, 1, 0, 0]], dtype=bool)
    ref = np.array([[1, 0, 1, 1]], dtype=bool)
    valid = np.array([[1, 1, 1, 0]], dtype=bool)
    assert confusion(pred, ref, valid) == Scores(tp=1, fp=1, fn=1)


def test_scores_are_none_when_undefined() -> None:
    empty = Scores(0, 0, 0)
    assert empty.csi is None and empty.precision is None and empty.recall is None and empty.f1 is None


def test_csi_matches_iou_definition() -> None:
    s = Scores(tp=2, fp=1, fn=1)
    assert s.csi == 0.5 and s.precision == 2 / 3 and s.recall == 2 / 3 and s.f1 == 4 / 6


def test_agreement_codes_round_trip() -> None:
    codes = np.array([0, 1, 2, 3, 255], dtype=np.uint8)
    pred, ref, valid = agreement_codes(codes)
    assert pred.tolist() == [False, True, True, False, False]
    assert ref.tolist() == [False, True, False, True, False]
    assert valid.tolist() == [True, True, True, True, False]
    assert confusion(pred, ref, valid) == Scores(tp=1, fp=1, fn=1)


def test_mosaic_prefers_valid_and_flood() -> None:
    a = np.array([0, 1, 255, 255], dtype=np.uint8)
    b = np.array([1, 255, 0, 255], dtype=np.uint8)
    assert mosaic([a, b]).tolist() == [1, 1, 0, 255]


def test_area_ha_of_10m_pixels() -> None:
    assert area_ha(np.ones((10, 10), dtype=bool), 10) == 1.0


def test_block_any_keeps_thin_features_and_pads() -> None:
    mask = np.zeros((3, 3), dtype=bool)
    mask[2, 2] = True
    assert block_any(mask).tolist() == [[False, False], [False, True]]


def test_block_mean_db_averages_in_linear_space() -> None:
    linear = np.array([[0.1, 0.1], [0.1, np.nan]])
    assert np.isclose(block_mean_db(linear)[0, 0], -10.0)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
