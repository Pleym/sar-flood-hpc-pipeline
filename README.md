# SAR Flood HPC Pipeline

[![tests](https://github.com/Pleym/sar-flood-hpc-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/Pleym/sar-flood-hpc-pipeline/actions/workflows/tests.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-black)](LICENSE)

Flood segmentation from Sentinel-1 before/after radar images over the Calais polders (northern France, November 2023 – January 2024), computed on the ROMEO supercomputer and benchmarked against Copernicus EMS and GFM.

**[Open the 3D viewer →](https://pleym.github.io/sar-flood-hpc-pipeline/)**

[![3D viewer of the Calais polders](docs/viewer.jpg)](https://pleym.github.io/sar-flood-hpc-pipeline/)

## Results

7 November 2023, scored against the Copernicus EMS delineation (EMSR706), 4-fold spatial cross-validation with 500 m buffers:

| Method | CSI | Precision | Recall |
|---|---:|---:|---:|
| Gradient boosting, calibrated threshold (nested CV) | **0.368** | 51 % | 57 % |
| Copernicus GFM ensemble (operational, global) | 0.365 | 63 % | 46 % |
| Gradient boosting, default 0.5 threshold | 0.311 | 35 % | 74 % |
| VV change thresholds (baseline) | 0.255 | 42 % | 40 % |

- Eight Sentinel-1 passes replayed and compared with GFM per pass. GFM advisory flags plus ERA5 explain the false alarms of 1 Dec and 18 Jan (frost, wet snow).
- Limits: a single event, and a first-estimate reference drawn from the same radar pass. Details are in [docs/plausibility_review.md](docs/plausibility_review.md).

## Pipeline

| Stage | Where | Code |
|---|---|---|
| Scene inventory (STAC) and RTC warping onto a 10 m grid | Dask workers, 1–4 x64 nodes | `suivi/inventaire.py`, `suivi/preparer.py`, `suivi/dask.sbatch` |
| Change-detection baseline | 1 x64 core | `calais_v1/` |
| Water-likelihood network (Sen1Floods11) | NVIDIA GH200 | `suivi/modele.py`, `suivi/entrainer.sbatch` |
| Gradient-boosting segmentation, spatial CV | 4 x64 cores | `suivi/adaptation.py` |
| Threshold calibration, nested CV | 4 x64 cores | `benchmark/calibrate.py` |
| Copernicus GFM and ERA5 benchmark | 1 Slurm job, 19 s | `benchmark/collect.py` |
| Hydraulic what-if scenarios (C++17) | Slurm job array | `hydraulique/` |
| Viewer (WebGL 2, self-contained) | local | `benchmark/build_site.py` → `index.html` |

## Reproduce

```bash
export SBATCH_ACCOUNT=<slurm-project>
export SAR_FLOOD_ROOT=/scratch/<user>/sar-flood
pip install -r requirements.txt   # GPU nodes: requirements-gpu.txt
cp .env.example .env              # CDSE credentials
```

Per-stage commands are in each module README. Run the tests (no data needed) with:

```bash
pytest tests
```

## Repository layout

```
calais_v1/    baseline change detection, step-0 download
suivi/        RTC preparation (Dask), learning, replay
benchmark/    calibration, Copernicus benchmark, viewer builder
hydraulique/  DEM, C++ solver, scenarios
docs/         plausibility review
tests/        unit and smoke tests
```

## Data and licence

Code: [MIT](LICENSE). Data keep their own terms, see [DATA_LICENSES.md](DATA_LICENSES.md). Contains modified Copernicus Sentinel data 2023–2024 · © OpenStreetMap contributors.
