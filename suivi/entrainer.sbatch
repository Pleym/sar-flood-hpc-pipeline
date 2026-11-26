#!/bin/bash
#SBATCH --constraint=armgpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=14G
#SBATCH --time=00:25:00
set -eu
cd "${SAR_FLOOD_CODE:-$HOME/sar-flood}/suivi"
"${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}/env-arm/bin/python" modele.py
