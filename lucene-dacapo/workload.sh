#!/usr/bin/env bash
# DaCapo luindex and lusearch for .github/workflows/maven-classlist.yml: `classpath`, or `args BENCHMARK-SIZE` for one
# run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/dacapo/dacapo-23.11-MR2-chopin
DATA=$D/dat
# The launchers, DaCapo's benchmark classes, the fork's Lucene, and the harness jar for LatencyReporter.
CP=$PWD/build/lucene-direct.jar:$D/jar/luindex/dacapo-luindex.jar:$D/jar/lusearch/dacapo-lusearch.jar
for m in core queryparser demo backward-codecs; do CP+=:$D/jar/lib/lucene/lucene-$m-9.7.0-SNAPSHOT.jar; done
CP+=:$PWD/dacapo/dacapo-23.11-MR2-chopin.jar

luindex() {  # FILE...: arguments from DaCapo's luindex.cnf
  printf '%s\n' -cp "$CP" LuindexDirect "$DATA" "$PWD/scratch" "${@/#/$DATA/luindex/}"
}
lusearch() {  # QUERY_SETS THREAD_LIMIT: arguments from DaCapo's lusearch.cnf; one thread per CPU up to the limit
  local threads; threads=$(nproc); [ "$threads" -le "$2" ] || threads=$2
  printf '%s\n' -cp "$CP" LusearchDirect "$PWD/scratch" -index "$DATA/lusearch/index-default" \
    -queries "$DATA/lusearch/queries" -output "$PWD/scratch/lusearch.out" -totalquerysets "$1" -querySetSize 256 \
    -threads "$threads"
}

case "${1:-}" in
  classpath) echo "$CP" ;;
  args)
    case "${2:-}" in
      luindex-small) luindex enwiki-anarchism-abydos.md ;;
      luindex-default) luindex enwiki-anarchism-abydos.md enwiki-abydos-copleston.md ;;
      lusearch-small) lusearch 8 8 ;;
      lusearch-default) lusearch 2048 2048 ;;
      *) echo "lucene sizes: luindex-small luindex-default lusearch-small lusearch-default" >&2; exit 1 ;;
    esac ;;
  *) echo "usage: workload.sh classpath | args BENCHMARK-SIZE" >&2; exit 1 ;;
esac
