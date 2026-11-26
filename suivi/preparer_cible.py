import os
from pathlib import Path
import numpy as np
import rasterio

root = Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")
sortie = root / "reseau_temporel"
sortie.mkdir(exist_ok=True)
with rasterio.open(root / "calais-vv/resultats_v1/accord_EMS_validation.tif") as src:
    code = src.read(1)
cible = np.where(code == 255, -1, (code == 1) | (code == 3)).astype("int8")
np.save(sortie / "cible.npy", cible)
