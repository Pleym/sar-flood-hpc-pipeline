"""Checks for the page builder's geodesy. Run with pytest, or directly: python tests/test_site.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
from build_site import iou, ring_centroid, utm31  # noqa: E402

GRID_EAST_EDGE = 415_500 + 1711 * 10  # project raster: origin 415 500 m, 1711 columns of 10 m
TOLERANCE_M = 20


def test_utm31_central_meridian_has_false_easting() -> None:
    easting, _ = utm31(3.0, 50.9)
    assert abs(easting - 500_000) < 1e-6


def test_utm31_is_symmetric_about_central_meridian() -> None:
    east, west = utm31(3.4, 50.9), utm31(2.6, 50.9)
    assert abs((east[0] - 500_000) + (west[0] - 500_000)) < 1e-6 and abs(east[1] - west[1]) < 1e-6


def test_utm31_matches_project_raster_bounds() -> None:
    # The README bounding box reprojects onto the raster edges. West of the central meridian, easting grows
    # with latitude, so the west edge comes from the SW corner and the east edge from the NE corner.
    assert abs(utm31(1.80, 50.84)[0] - 415_500) < TOLERANCE_M
    assert abs(utm31(2.04, 50.98)[0] - GRID_EAST_EDGE) < TOLERANCE_M


def test_ring_centroid_of_unit_square() -> None:
    cx, cy, area = ring_centroid([[0, 0], [1, 0], [1, 1], [0, 1]])
    assert (cx, cy, area) == (0.5, 0.5, 1.0)


def test_iou_handles_empty_confusion() -> None:
    assert iou(0, 0, 0) == 0.0 and iou(1, 1, 2) == 0.25


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
