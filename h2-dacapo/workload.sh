#!/usr/bin/env bash
# DaCapo h2 for .github/workflows/portable-profile.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/build/dacapo
J=$D/dacapo-23.11-MR2-chopin/jar
# The tested h2 classes in DaCapo's h2 jar, DaCapo's other h2 jars, and the harness jar for LatencyReporter.
CP=$PWD/build/h2-direct.jar:$J/lib/h2/h2-2.2.220.jar:$J/h2/dacapo-h2.jar:$J/lib/derby/derbyTesting.jar
CP=$CP:$J/lib/derby/derby.jar:$J/lib/derby/derbyclient.jar:$J/lib/derby/derbynet.jar:$J/lib/derby/derbytools.jar
CP=$CP:$J/lib/junit/junit-4.12.jar:$D/dacapo-23.11-MR2-chopin.jar
case "${1:-}" in
  classpath) echo "$CP" ;;
  args)
    # Arguments from DaCapo's h2.cnf; heaps above h2.yml's nominal minimum heap (GML 10.2 GB, GMV 20.6 GB).
    case "${2:-}" in
      small) a=(--total-transactions 400 --scale 2) ;;
      default) a=(--total-transactions 100000 --scale 16) ;;
      large) heap=(-Xmx13g); a=(--total-transactions 2500000 --scale 128) ;;
      vlarge) heap=(-Xmx26g); a=(--total-transactions 5000000 --scale 256) ;;
      *) echo "h2 sizes: small default large vlarge" >&2; exit 1 ;;
    esac
    printf '%s\n' ${heap[@]+"${heap[@]}"} -cp "$CP" H2Direct "$2" "$PWD/scratch" "${a[@]}" --cleanup-in-iteration ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
