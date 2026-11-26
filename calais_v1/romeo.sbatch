#!/bin/bash
#SBATCH --constraint=x64cpu
#SBATCH --time=00:10:00
#SBATCH --mem=3G
#SBATCH --cpus-per-task=1
set -eu
cd "${SAR_FLOOD_CODE:-$HOME/sar-flood}/calais_v1"
data="${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}/calais-vv"
"${SAR_FLOOD_CODE:-$HOME/sar-flood}/.venv/bin/python" cartographier.py "$data" "$data/resultats_v1"
