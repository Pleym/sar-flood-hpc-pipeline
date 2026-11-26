#!/bin/bash
# Threshold calibration of the gradient-boosting model (nested spatial CV). Submit from this folder.
#SBATCH --job-name=gb-calibrate
#SBATCH --constraint=x64cpu
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
#SBATCH --time=00:40:00
set -euo pipefail
export OMP_NUM_THREADS=4
root="${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}"
"$root/ml-cpu/bin/python" calibrate.py --root "$root" --out "$root/calibrated"
