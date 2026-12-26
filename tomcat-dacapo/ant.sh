#!/usr/bin/env bash
# Runs Tomcat's Ant build on JDK 25, fetching Ant if the machine has none; its downloads stay in build/tomcat-libs.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
if ! command -v ant > /dev/null; then
  dir=${RUNNER_TEMP:-$here/build}/ant
  [ -x "$dir/apache-ant-1.10.15/bin/ant" ] || { mkdir -p "$dir"
    curl -sSfL https://archive.apache.org/dist/ant/binaries/apache-ant-1.10.15-bin.tar.gz | tar xz -C "$dir"; }
  PATH=$dir/apache-ant-1.10.15/bin:$PATH
fi
cd "$here/tomcat"
exec ant -Dbase.path="$here/build/tomcat-libs" "$@"
