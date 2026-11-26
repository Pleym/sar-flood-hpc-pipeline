"""Step 0: download the Sentinel-1 VV scenes read by cartographier.py and suivi/preparer.py.

Writes calais_VV_<date>.tif (linear VV, EPSG:32631, 10 m) into OUT_DIR through openEO on CDSE.
Credentials: CDSE_CLIENT_ID and CDSE_CLIENT_SECRET, from the environment or a .env file.
"""
import argparse
import logging
import os
from datetime import date, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import openeo

OPENEO_URL = "https://openeo.dataspace.copernicus.eu"
AOI = {"west": 1.80, "south": 50.84, "east": 2.04, "north": 50.98}
DATES = ("2023-10-26", "2023-11-07")
RELATIVE_ORBIT = 110
EPSG_UTM31N = 32631
RESOLUTION_M = 10
CREDENTIALS = ("CDSE_CLIENT_ID", "CDSE_CLIENT_SECRET")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out_dir", type=Path, help="destination folder, e.g. $SAR_FLOOD_ROOT/calais-vv")
    parser.add_argument("--dates", nargs="+", type=date.fromisoformat, default=[date.fromisoformat(d) for d in DATES],
                        help="acquisition dates, YYYY-MM-DD (default: %(default)s)")
    return parser.parse_args()


def connect() -> "openeo.Connection":
    import openeo
    from dotenv import load_dotenv

    load_dotenv()
    missing = [name for name in CREDENTIALS if not os.environ.get(name)]
    if missing:
        raise SystemExit(f"Missing {', '.join(missing)}: copy .env.example to .env and fill it in.")
    connection = openeo.connect(OPENEO_URL)
    connection.authenticate_oidc_client_credentials(client_id=os.environ[CREDENTIALS[0]],
                                                    client_secret=os.environ[CREDENTIALS[1]])
    return connection


def download(connection: "openeo.Connection", day: date, out_dir: Path) -> Path:
    cube = connection.load_collection(
        "SENTINEL1_GRD",
        spatial_extent=AOI,
        temporal_extent=[day.isoformat(), (day + timedelta(days=1)).isoformat()],
        bands=["VV"],
        properties={"sat:relative_orbit": lambda orbit: orbit == RELATIVE_ORBIT},
    ).resample_spatial(resolution=RESOLUTION_M, projection=EPSG_UTM31N)
    target = out_dir / f"calais_VV_{day.isoformat()}.tif"
    partial = target.with_suffix(".part.tif")
    cube.download(str(partial), format="GTiff")
    partial.replace(target)
    return target


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    connection = connect()
    for day in args.dates:
        logging.info("Requesting %s", day)
        logging.info("Saved %s", download(connection, day, args.out_dir))


if __name__ == "__main__":
    main()
