#!/bin/bash
set -euo pipefail
: "${SBATCH_ACCOUNT:?export SBATCH_ACCOUNT=<your Slurm project> first}"
cd "${SAR_FLOOD_CODE:-$HOME/sar-flood}/suivi"
umask 077
bin="${SAR_FLOOD_CODE:-$HOME/sar-flood}/.venv/bin"
[ -s inventaire.csv ] || "$bin/python" inventaire.py inventaire.csv
export RTC_TOKEN_FILE
RTC_TOKEN_FILE=$(mktemp "$PWD/.rtc.XXXXXX")
trap 'rm -f "$RTC_TOKEN_FILE"' EXIT
curl -fsS --retry 4 --max-time 60 https://planetarycomputer.microsoft.com/api/sas/v1/token/sentinel1euwestrtc/sentinel1-grd-rtc | "$bin/python" -c 'import json,sys; print(json.load(sys.stdin)["token"])' > "$RTC_TOKEN_FILE"
sbatch --wait -N 2 dask.sbatch
sbatch --wait -N 1 dask.sbatch
sbatch --wait -N 4 dask.sbatch
