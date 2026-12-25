#!/usr/bin/env bash
# Runs Xalan's own test suite, which is in a repository of its own (xalan-test), against the Xalan built here. Every
# forked test JVM runs on $JAVA_HOME and writes a class list to xalan-java/build/classlists.
set -euo pipefail
cd "$(dirname "$0")"
ant=$PWD/ant.sh
git -C .. submodule update --init -- xalan-dacapo/xalan-test
(cd xalan-java && CLASSPATH=lib/endorsed/xercesImpl.jar:lib/endorsed/xml-apis.jar bash "$ant" -q jar)
lists=$PWD/xalan-java/build/classlists
rm -rf "$lists" && mkdir -p "$lists"
cd xalan-test
bash "$ant" -q -Dxalan.relpath=../xalan-java all
# alltest: harness (API), extensions, bugzilla, threads, perf, and conf/accept/contrib in every TrAX flavor.
bash "$ant" -Dxalan.relpath=../xalan-java -Dtest.jvm="$JAVA_HOME/bin/java" -Dclass.list.dir="$lists" \
  -Dfail-on-error=no alltest > "$lists/ant.txt" 2>&1 || { tail -40 "$lists/ant.txt"; exit 1; }
grep -E 'BUILD|Total time' "$lists/ant.txt"
