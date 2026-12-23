#!/bin/bash
# Times all five subjects on one unshared CPU node. In a directory with aot-profile.tar:
#   sbatch -A <project> job.sbatch
#SBATCH -J aot-profile
#SBATCH -p berzelius-cpu
#SBATCH -N 1
#SBATCH --exclusive
#SBATCH -t 16:00:00
#SBATCH -o aot-profile-%j.out
set -euo pipefail
W=$(mktemp -d -p "${SNIC_TMP:-/scratch/local}")
trap 'chmod -R u+w "$W"; rm -rf "$W"' EXIT
OUT=$PWD/results-$SLURM_JOB_ID; mkdir "$OUT"
export APPTAINER_TMPDIR=$W APPTAINER_CACHEDIR=$W/cache
lscpu -e > "$OUT/cpus.txt"
apptainer build --sandbox "$W/image" docker-archive:aot-profile.tar
# 8 physical cores of one NUMA node
taskset -c 8-15 apptainer exec --cleanenv --no-home --bind "$W/image/exp:/exp,$OUT:/results" \
  "$W/image" bash /exp/measure.sh
