#!/usr/bin/env bash
# DaCapo spring for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
B=$PWD/build

# The launcher, petclinic, its libraries in the fat jar's order, then DaCapo's client with its libraries and the harness
# jar for LatencyReporter. DaCapo's commons-logging.jar is left out: Spring's spring-jcl has the same API.
classpath() {
  local cp=$B/spring-direct.jar:$B/petclinic.jar j
  while read -r j; do cp+=:$B/fat/$j; done < <(sed 's/^- "\(.*\)"$/\1/' "$B/fat/BOOT-INF/classpath.idx")
  for j in dacapo-spring commons-httpclient commons-codec dacapo-23.11-MR2-chopin; do cp+=:$B/dacapo/$j.jar; done
  echo "$cp"
}

case "${1:-}" in
  classpath) classpath ;;
  args)
    # Requests and stride, from DaCapo's spring.cnf.
    case "${2:-}" in
      small) a=(32 2) ;;
      default) a=(8192 8) ;;
      large) a=(131072 16) ;;
      *) echo "spring sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$(classpath)" SpringDirect "$B/dacapo/requests.txt" "$PWD/scratch" "${a[@]}" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
