#!/bin/bash
# Classlist variant of orchestrate-combine-4.sh: instead of merging per-artifact
# AOT caches with a custom JVM, union the per-artifact class lists and dump one
# static archive (classlist-tree.jsa) against the pdfbox app classpath with a
# stock JDK (classlist-env.sh: JAVA_BIN, default JDK 25 LTS).
#
# Record each cache.classlist with the same JAVA_BIN before running this:
#   pdfbox/                    mvn install -DskipTests
#                              mvn test -P classlist-merge -pl io,fontbox,pdfbox,tools
#   pdfbox-deps/pdfbox-jbig2/  mvn test -P classlist-merge && mvn package -DskipTests
#   pdfbox-deps/apache-commons-io/
#                              mvn test -P classlist-merge && mvn package -DskipTests
#   pdfbox-deps/commons-logging-workload/
#                              mvn package
#                              java -XX:DumpLoadedClassList=cache.classlist \
#                                   -jar target/commons-logging-workload-1.0-SNAPSHOT.jar
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
source ./classlist-env.sh

CLASSLIST_NAME="${CLASSLIST_NAME:-cache.classlist}"
CLASSLIST_PATHS=(
  "pdfbox/io/${CLASSLIST_NAME}"
  "pdfbox/fontbox/${CLASSLIST_NAME}"
  "pdfbox/pdfbox/${CLASSLIST_NAME}"
  "pdfbox/tools/${CLASSLIST_NAME}"
  "pdfbox-deps/pdfbox-jbig2/${CLASSLIST_NAME}"
  "pdfbox-deps/apache-commons-io/${CLASSLIST_NAME}"
  "pdfbox-deps/commons-logging-workload/${CLASSLIST_NAME}"
)

OUTPUT_JSA="${OUTPUT_JSA:-classlist-tree.jsa}"
MERGED="${OUTPUT_JSA%.jsa}.classlist"
CLASSLOAD_LOG="${OUTPUT_JSA%.jsa}.classload.log"

log "Java binary: $JAVA_BIN"
"$JAVA_BIN" -version 2>&1 | head -1

for path in "${CLASSLIST_PATHS[@]}"; do
  [[ -f "$path" ]] || fail "Missing class list: $path"
  printf "  %-50s %6d lines\n" "$path" "$(wc -l < "$path")"
done
CP="$(classlist_cp)"

normalize_classlists "$MERGED" "${CLASSLIST_PATHS[@]}"
log "$MERGED: $(wc -l < "$MERGED") unique entries from ${#CLASSLIST_PATHS[@]} lists"

dump_archive "$MERGED" "$OUTPUT_JSA" "$CP"

# -Xshare:on makes the JVM exit if the archive cannot be mapped or the -cp
# does not match the one recorded at dump time.
prepare_inputs "$CP"
args=(); op_args export:text args
"$JAVA_BIN" -Xshare:on -XX:SharedArchiveFile="$OUTPUT_JSA" \
  -Xlog:class+load=info:file="$CLASSLOAD_LOG" \
  -cp "$CP" "$MAIN" "${args[@]}" >/dev/null
log "Sanity check (export:text): $(grep -c 'source: shared objects file' "$CLASSLOAD_LOG")" \
    "/ $(grep -c 'source:' "$CLASSLOAD_LOG") classes from $OUTPUT_JSA"
