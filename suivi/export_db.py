import os
from pathlib import Path
import numpy as np
import rasterio
root=Path(os.environ.get("SAR_FLOOD_ROOT") or f"/scratch_p/{os.environ['USER']}/sar-flood")/"calais-vv/rtc"
for f in root.glob("*.tif"):
    with rasterio.open(f) as src:
        np.save(f.with_suffix(".npy"),10*np.log10(src.read()))
