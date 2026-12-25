#!/usr/bin/env bash
# Runs Ant on BUILD_JAVA_HOME (a JDK 8: Xalan compiles with -source 1.3), fetching Ant if the machine has none.
set -euo pipefail
: "${BUILD_JAVA_HOME:?set BUILD_JAVA_HOME to a JDK 8}"
if ! command -v ant > /dev/null; then
  dir=${RUNNER_TEMP:-$(dirname "$(realpath "$0")")/build}/ant
  [ -x "$dir/apache-ant-1.10.15/bin/ant" ] || { mkdir -p "$dir"
    curl -sSfL https://archive.apache.org/dist/ant/binaries/apache-ant-1.10.15-bin.tar.gz | tar xz -C "$dir"; }
  PATH=$dir/apache-ant-1.10.15/bin:$PATH
fi
JAVA_HOME=$BUILD_JAVA_HOME exec ant "$@"
