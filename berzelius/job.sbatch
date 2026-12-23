#!/bin/bash
# The archives, timings and diagnostics of portable-profile.yml for all five subjects, on one unshared CPU node.
# Submit next to aot-profile.tar (bundle.sh): sbatch -A <project> job.sbatch
#SBATCH -J aot-profile
#SBATCH -p berzelius-cpu
#SBATCH -N 1
#SBATCH --exclusive
#SBATCH -t 16:00:00
#SBATCH -o aot-profile-%j.out
set -euo pipefail
SUBJECTS=${SUBJECTS:-zxing fop batik biojava h2} SIZES=${SIZES:-small default}
OUT=$PWD/results-$SLURM_JOB_ID; mkdir "$OUT"
W=$(mktemp -d -p "${SNIC_TMP:-/scratch/local}")  # node-local disk
trap 'rm -rf "$W" /tmp/aot-profile' EXIT
tar xf aot-profile.tar -C "$W"
ln -sfn "$W" /tmp/aot-profile
export JAVA=$W/jdk/bin/java FONTCONFIG_FILE=$W/fonts.conf LC_ALL=C.UTF-8
HEAP="-Xms256m -Xmx4g"  # as on a 16 GB CI runner; the node's 1 TB would turn off compressed oops
taskset -cp 8-15 $$  # 8 physical cores of one NUMA node, for everything below
lscpu -e > "$OUT/cpus.txt"
$JAVA -Xshare:on -version  # fails if the JDK's CDS archive is unusable

# measure NAME [CONFIG...]: foreground compilation as in CI, background as downstream users run
measure() {
  local name=$1 s mode; shift
  for s in $SUBJECTS; do for SIZE in $SIZES; do for mode in foreground background; do
    JVM_FLAGS=$HEAP; [ $mode = background ] || JVM_FLAGS+=" -XX:-BackgroundCompilation"
    export SIZE JVM_FLAGS
    echo "== $name $s $SIZE $mode $(date +%T), load $(cat /proc/loadavg)"
    "$W/python/bin/python3" "$W/${name}_workload.py" "$W/$s" "$@" | tee "$OUT/$s-$SIZE-$mode.$name.log"
    [ "$name" = diag ] || cp "$W/$s/out/timing-$SIZE.csv" "$OUT/$s-$SIZE-$mode.csv"
  done; done; done
}

for s in $SUBJECTS; do
  cd "$W/$s"
  dump() {
    $JAVA $HEAP -Xshare:dump -XX:+AOTClassLinking -XX:SharedClassListFile=profiles/test.classlist -Xlog:aot \
      -XX:SharedArchiveFile="profiles/$1.jsa" -cp "$(bash workload.sh classpath)" "${@:2}" > "$OUT/$s-dump-$1.log"
  }
  dump test
  dump test-profile -XX:PortableProfile=profiles/merged.profile
  grep -o 'PortableProfile: .* facts.*' "$OUT/$s-dump-test-profile.log"  # fails if no profile was read
  ln profiles/test.jsa profiles/test-again.jsa  # the same archive timed twice shows the noise
done
measure time
C2LOG=1 measure diag none test-jsa test-profile-jsa
