#!/usr/bin/env bash
# DaCapo tomcat for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/dacapo/dacapo-23.11-MR2-chopin
J=$D/jar/tomcat

# The launcher, the jars tomcat.cnf names, the jars DaCapo gives Tomcat's common loader, and the harness jar for
# LatencyReporter and the response digests.
classpath() {
  local cp=$PWD/build/tomcat-direct.jar j
  local first=(dacapo-tomcat bootstrap tomcat-juli commons-daemon commons-httpclient commons-logging commons-codec)
  for j in "${first[@]}"; do cp+=:$J/$j.jar; done
  for j in "$J"/*.jar; do case ":$cp:" in *":$j:"*) ;; *) cp+=:$j ;; esac; done
  echo "$cp:$PWD/dacapo/dacapo-23.11-MR2-chopin.jar"
}

case "${1:-}" in
  classpath) classpath ;;
  args)
    # Times the list of pages is requested, and the thread limit, from DaCapo's tomcat.cnf.
    case "${2:-}" in
      small) a=(4 4) ;;
      default) a=(2000 512) ;;
      large) a=(20000 4096) ;;
      *) echo "tomcat sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$(classpath)" TomcatDirect "$D" "$PWD/scratch" "${a[@]}" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
