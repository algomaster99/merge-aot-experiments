#!/usr/bin/env bash
# DaCapo jme for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
JARS=$PWD/dacapo/dacapo-23.11-MR2-chopin/jar/jme

# The launcher, the examples jar with the workload, DaCapo's other jme jars, and the harness jar for LatencyReporter.
classpath() {
  local cp=$PWD/build/jme-direct.jar:$JARS/jMonkeyEngine3.jar j
  for j in $(cd "$JARS" && LC_ALL=C ls -- *.jar); do
    [ "$j" = jMonkeyEngine3.jar ] || cp+=:$JARS/$j
  done
  echo "$cp:$PWD/dacapo/dacapo-23.11-MR2-chopin.jar"
}

case "${1:-}" in
  classpath) classpath ;;
  args)
    # Frames to render, from DaCapo's jme.cnf.
    case "${2:-}" in
      small) frames=10 ;;
      default) frames=400 ;;
      large) frames=8000 ;;
      *) echo "jme sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$(classpath)" JmeDirect TestMultiPostWater "$frames" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
