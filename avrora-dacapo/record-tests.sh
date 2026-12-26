#!/usr/bin/env bash
# Runs avrora's own tests on $JAVA_HOME: its regression suites (.tst files) and JUnit tests, one JVM per suite. Each
# JVM writes a class list to avrora/classlists.
set -euo pipefail
cd "$(dirname "$0")/avrora"
lists=$PWD/classlists  # not in build/, which method-data.sh deletes
rm -rf build "$lists" && mkdir -p "$lists"
PATH=$JAVA_HOME/bin:$PATH JAVA=$JAVA_HOME/bin/java \
  FLAGS="-XX:+UnlockDiagnosticVMOptions -XX:DumpLoadedClassList=$lists/%p.classlist" \
  bash method-data.sh "$lists/out" > "$lists/log.txt" 2>&1 || { tail -40 "$lists/log.txt"; exit 1; }
grep -hE 'Passed|^OK|^Tests run' "$lists"/out/*.out
n=$(find "$lists" -name '*.classlist' | wc -l)
[ "$n" = 7 ] || { echo "$n class lists instead of 7"; exit 1; }
