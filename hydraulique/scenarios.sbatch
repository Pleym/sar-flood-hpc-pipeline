#!/bin/bash
#SBATCH --constraint=x64cpu
#SBATCH --array=0-3
#SBATCH --cpus-per-task=1
#SBATCH --mem=512M
#SBATCH --time=00:10:00
set -eu
cd "${SAR_FLOOD_CODE:-$HOME/sar-flood}/hydraulique"
data="${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}/hydraulique"
flux=(0 2 6 2)
pas=(4 4 4 2)
n=$("${SAR_FLOOD_CODE:-$HOME/sar-flood}/.venv/bin/python" -c 'import json,sys;print(json.load(open(sys.argv[1]))["taille"])' "$data/terrain.json")
"$data/simuler" "$data" "$n" "${flux[$SLURM_ARRAY_TASK_ID]}" "${pas[$SLURM_ARRAY_TASK_ID]}" "$data/run-$SLURM_ARRAY_TASK_ID"
