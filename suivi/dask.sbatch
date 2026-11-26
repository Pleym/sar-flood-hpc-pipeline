#!/bin/bash
#SBATCH --constraint=x64cpu
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=3
#SBATCH --mem=5G
#SBATCH --time=00:15:00
set -eu
cd "${SAR_FLOOD_CODE:-$HOME/sar-flood}/suivi"
bin="${SAR_FLOOD_CODE:-$HOME/sar-flood}/.venv/bin"
data="${SAR_FLOOD_ROOT:-/scratch_p/$USER/sar-flood}/calais-vv"
run="$PWD/jobs/$SLURM_JOB_ID"
mkdir -p "$run"
"$bin/dask" scheduler --host "$(hostname -i | cut -d' ' -f1)" --port 0 --no-dashboard --scheduler-file "$run/scheduler.json" > "$run/scheduler.log" 2>&1 &
sched=$!
trap 'kill "$sched" 2>/dev/null || true' EXIT
srun "$bin/dask" worker --scheduler-file "$run/scheduler.json" --nthreads 2 --memory-limit 3GiB --no-dashboard > "$run/workers.log" 2>&1 &
"$bin/python" preparer.py "$run/scheduler.json" "$data" inventaire.csv "$run"
