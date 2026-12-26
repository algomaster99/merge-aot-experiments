#!/usr/bin/env bash
# Runs Jython's own tests, the JUnit tests (ant javatest) and the Python regression tests (as ant regrtest does), on
# $JAVA_HOME. Every test JVM, also the ones the regression tests start, writes a class list to jython/build/classlists.
set -euo pipefail
cd "$(dirname "$0")/jython"
lists=$PWD/build/classlists reports=$PWD/reports/junit/raw
rm -rf "$lists" reports && mkdir -p "$lists" "$reports"
record=-XX:DumpLoadedClassList=$lists
bash ../ant.sh -Dtest.jvm="$JAVA_HOME/bin/java" -Dtest.jvmarg="$record/junit-%p.classlist" -Dtest.haltonfailure=no \
  -Dtest.timeout=600000 javatest > "$lists/ant.txt" 2>&1 || { tail -40 "$lists/ant.txt"; exit 1; }
grep 'Tests run:' "$lists/ant.txt" | tr -d , | awk '{ r += $4; f += $6; e += $8 } END { print "JUnit: " r " run, " f " failures, " e " errors" }'
# Failing tests make regrtest exit with 1; the timeout ends a hanging one.
JAVA_OPTS="-Duser.language=en -Duser.region=US $record/regrtest-%p.classlist" timeout -k 30 3600 \
  dist/bin/jython dist/Lib/test/regrtest.py --expected -j "$reports" --use network,subprocess > "$lists/regrtest.txt" 2>&1 < /dev/null \
  || echo "regrtest exit status $?"
grep -E '^[0-9]+ tests? ' "$lists/regrtest.txt"
