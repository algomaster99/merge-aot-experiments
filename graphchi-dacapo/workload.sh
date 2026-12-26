#!/usr/bin/env bash
# DaCapo graphchi for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/dacapo/dacapo-23.11-MR2-chopin
# The launcher, DaCapo's jar with the fork's classes, and the harness jar for its output digest.
CP=$PWD/build/graphchi-direct.jar:$D/jar/graphchi/graphchi-0.2.2.jar:$PWD/dacapo/dacapo-23.11-MR2-chopin.jar
case "${1:-}" in
  classpath) echo "$CP" ;;
  args)
    # Input, shards and stdout digest, from DaCapo's graphchi.cnf.
    case "${2:-}" in
      small) a=(netflix_mm_10K 2 6a08dea2a5b755413590be90c078c46371a918ba) ;;
      default) a=(netflix_mm_1M 2 126f6aeacab78c149301e53aad35bd5bfead5686) ;;
      large) a=(netflix_mm 4 22e79e51adda8d0c43debd137f3497d6cf9e5813) ;;
      *) echo "graphchi sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$CP" GraphChiDirect "$PWD/scratch" "${a[2]}" "$D/dat/graphchi/${a[0]}" "${a[1]}" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
