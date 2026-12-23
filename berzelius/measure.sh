#!/usr/bin/env bash
# In the container: the archives, timings and diagnostics of portable-profile.yml, for every subject and size.
set -euo pipefail
export JAVA=/jdk/bin/java LC_ALL=C.UTF-8
HEAP="-Xms256m -Xmx4g"  # as on a 16 GB CI runner; the node's 1 TB would turn off compressed oops
SUBJECTS=${SUBJECTS:-zxing fop batik biojava h2} SIZES=${SIZES:-small default}

# measure SCRIPT NAME [CONFIG...]: foreground compilation as in CI, background as downstream users run
measure() {
  local script=$1 name=$2 s mode; shift 2
  for s in $SUBJECTS; do for SIZE in $SIZES; do for mode in foreground background; do
    JVM_FLAGS=$HEAP; [ $mode = background ] || JVM_FLAGS+=" -XX:-BackgroundCompilation"
    export SIZE JVM_FLAGS
    echo "== $name $s $SIZE $mode $(date +%T), load $(cat /proc/loadavg)"
    python3 "/exp/$script" "/exp/$s" "$@" | tee "/results/$s-$SIZE-$mode.$name.log"
    [ "$name" = diag ] || cp "/exp/$s/out/timing-$SIZE.csv" "/results/$s-$SIZE-$mode.csv"
  done; done; done
}

for s in $SUBJECTS; do
  cd "/exp/$s"
  dump() {
    $JAVA $HEAP -Xshare:dump -XX:+AOTClassLinking -XX:SharedClassListFile=profiles/test.classlist -Xlog:aot \
      -XX:SharedArchiveFile="profiles/$1.jsa" -cp "$(bash workload.sh classpath)" "${@:2}" > "/results/$s-dump-$1.log"
  }
  dump test
  dump test-profile -XX:PortableProfile=profiles/merged.profile
  grep -o 'PortableProfile: .* facts.*' "/results/$s-dump-test-profile.log"  # fails if no profile was read
  ln -f profiles/test.jsa profiles/test-again.jsa  # the same archive timed twice shows the noise
done
measure time_workload.py time
C2LOG=1 measure diag_workload.py diag none test-jsa test-profile-jsa
