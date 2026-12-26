#!/usr/bin/env bash
# Runs Tomcat's own JUnit tests with the NIO connector, the one the workload uses. Ant forks a JVM per test class, and
# each writes a class list to tomcat/output/classlists. Arguments go to Ant, e.g. -Dtest.name='**/el/**/Test*.java'.
set -euo pipefail
cd "$(dirname "$0")"
lists=$PWD/tomcat/output/classlists
rm -rf "$lists" && mkdir -p "$lists" build
# runtests.librarypath is a JVM argument of every test JVM, by default a dummy (-Dtest.4=4); %p is the process id.
bash ant.sh -Dtest.threads="$(nproc)" -Dtest.verbose=false \
  -Druntests.librarypath="-XX:DumpLoadedClassList=$lists/%p.classlist" "$@" test-nio > build/tests.txt 2>&1 \
  || { tail -40 build/tests.txt; exit 1; }
echo "$(grep -c 'Tests run:' build/tests.txt) test classes, $(find "$lists" -name '*.classlist' | wc -l) class lists," \
  "$(grep -cE '(Failures|Errors): [1-9]' build/tests.txt || true) test classes with failures"
grep -E 'BUILD|Total time' build/tests.txt
