#!/usr/bin/env bash
# DaCapo jython for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/dacapo/dacapo-23.11-MR2-chopin
# The launcher, then DaCapo's jars in the harness's order (by name); jython.jar holds the fork's classes.
CP=$PWD/build/jython-direct.jar
for j in $(LC_ALL=C ls "$D/jar/jython"); do CP+=:$D/jar/jython/$j; done
case "${1:-}" in
  classpath) echo "$CP" ;;
  args)
    # Rounds (-n) and warp factor (-w, higher is less work) of pybench, from DaCapo's jython.cnf.
    case "${2:-}" in
      small) rounds=1 warp=300 ;;
      default) rounds=2 warp=20 ;;
      large) rounds=16 warp=5 ;;
      *) echo "jython sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$CP" JythonDirect "$D" "$PWD/scratch" "$rounds" "$warp" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
