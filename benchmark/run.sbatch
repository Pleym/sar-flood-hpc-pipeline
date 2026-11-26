#!/bin/bash
# Benchmark against Copernicus GFM + ERA5 QA flags. Submit from this folder: sbatch run.sbatch
#SBATCH --job-name=gfm-benchmark
#SBATCH --constraint=x64cpu
#SBATCH --cpus-per-task=2
#SBATCH --mem=6G
#SBATCH --time=00:20:00
set -euo pipefail
root="${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}"
"${SAR_FLOOD_CODE:-$HOME/sar-flood}/.venv/bin/python" collect.py --root "$root" \
  --trees-cv validation_locale.tif --out "$root/benchmark"
