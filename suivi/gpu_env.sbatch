#!/bin/bash
#SBATCH --constraint=armgpu
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=3
#SBATCH --mem=12G
#SBATCH --time=00:25:00
set -eu
d="${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}"
python3 -m venv "$d/env-arm"
p="$d/env-arm/bin/python"
export TMPDIR="$d/tmp-arm"
mkdir -p "$TMPDIR"
"$p" -m pip install --no-cache-dir --quiet --upgrade 'pip<26'
"$p" -m pip install --no-cache-dir --quiet -r "${SAR_FLOOD_CODE:-$HOME/sar-flood}/requirements-gpu.txt"
"$p" -c 'import torch; print(torch.__version__,torch.cuda.get_device_name())'
