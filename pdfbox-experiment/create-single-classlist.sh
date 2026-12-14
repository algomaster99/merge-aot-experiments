#!/bin/bash
# Single-workload baseline for the classlist experiment: for each pdfbox op,
# record the classes the app loads (-XX:DumpLoadedClassList) and dump
# single-classlist-<op>.jsa. The same normalize + dump pipeline as
# create-classlist-tree.sh, so the two archives differ only in the class set.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
source ./classlist-env.sh

log "Java binary: $JAVA_BIN"
"$JAVA_BIN" -version 2>&1 | head -1

CP="$(classlist_cp)"
prepare_inputs "$CP"

for op in "${OPS[@]}"; do
  safe="${op//:/-}"
  raw="single-classlist-${safe}.raw.classlist"
  list="single-classlist-${safe}.classlist"
  jsa="single-classlist-${safe}.jsa"
  if [[ -f "$jsa" ]]; then
    log "$jsa already exists, skipping."
    continue
  fi
  args=(); op_args "$op" args
  log "Recording $raw (op: $op)"
  rm -f "$raw"
  "$JAVA_BIN" -XX:DumpLoadedClassList="$raw" -cp "$CP" "$MAIN" "${args[@]}" >/dev/null
  [[ -s "$raw" ]] || fail "$raw was not produced for op=$op"
  normalize_classlists "$list" "$raw"
  dump_archive "$list" "$jsa" "$CP"
done
