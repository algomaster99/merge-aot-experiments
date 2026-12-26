#!/usr/bin/env bash
# DaCapo kafka for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/dacapo/dacapo-23.11-MR2-chopin

# The launcher, DaCapo's kafka jars in the harness's order (by name), and the harness classes for LatencyReporter.
classpath() {
  local cp=$PWD/build/kafka-direct.jar j
  for j in $(cd "$D/jar/kafka" && LC_ALL=C ls -- *.jar); do cp+=:$D/jar/kafka/$j; done
  echo "$cp:$PWD/build/dacapo-harness.jar"
}

case "${1:-}" in
  classpath) classpath ;;
  args)
    # Task spec, messages to send and stdout digest, from DaCapo's kafka.cnf.
    case "${2:-}" in
      small) a=(simple_produce_bench-small.json 10000 43d55a01e5ea2c3aeb74dcac80310147e69d47a5) ;;
      default) a=(simple_produce_bench.json 1000000 a0856f589629f19b188ceea01c3f1772e3c783e1) ;;
      large) a=(simple_produce_bench-large.json 10000000 8966ac69fc5f9e1c3535c1fc4bacfdc84c473938) ;;
      *) echo "kafka sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$(classpath)" KafkaDirect "$D" "${a[@]}" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
