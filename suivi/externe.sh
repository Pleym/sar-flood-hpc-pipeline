#!/bin/bash
set -euo pipefail
: "${SBATCH_ACCOUNT:?export SBATCH_ACCOUNT=<your Slurm project> first}"
cd "${SAR_FLOOD_CODE:-$HOME/sar-flood}/suivi"
umask 077
export RTC_TOKEN_FILE
RTC_TOKEN_FILE=$(mktemp "$PWD/.rtc.XXXXXX")
trap 'rm -f "$RTC_TOKEN_FILE"' EXIT
curl -fsS --retry 3 https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel1euwestrtc/sentinel1-grd-rtc | "${SAR_FLOOD_CODE:-$HOME/sar-flood}/.venv/bin/python" -c 'import json,sys; print(json.load(sys.stdin)["token"])' > "$RTC_TOKEN_FILE"
cpu="${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}/ml-cpu/bin"
sbatch --wait -C x64cpu -c1 --mem=2G -t 00:06:00 --wrap="$cpu/python secteur_externe.py"
sbatch --wait -C armgpu --gres=gpu:1 -c2 --mem=3G -t 00:03:00 --wrap="${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}/env-arm/bin/python test_externe.py"
sbatch --wait -C x64cpu -c3 --mem=3G -t 00:04:00 --wrap="OMP_NUM_THREADS=3 $cpu/python diagnostic_externe.py"
