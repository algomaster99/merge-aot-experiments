#!/usr/bin/env bash
# DaCapo fop for .github/workflows/portable-profile.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
JARS=$PWD/dacapo/dacapo-23.11-MR2-chopin/jar/fop
DATA=$PWD/dacapo/dacapo-23.11-MR2-chopin/dat

# The launcher, fop.jar with the fork's classes, then DaCapo's other fop jars (not its build/ tools).
classpath() {
  local cp=$PWD/build/dacapo-direct.jar:$JARS/fop.jar j
  for j in $(cd "$JARS" && LC_ALL=C ls -- *.jar); do
    [ "$j" = fop.jar ] || cp+=:$JARS/$j
  done
  echo "$cp"
}

case "${1:-}" in
  classpath) classpath ;;
  args)
    # Sizes and arguments from DaCapo's fop.cnf (no large size): INPUT SCRATCH -pdf.
    case "${2:-}" in
      small) input=$DATA/fop/alignment.fo ;;
      default) input=$DATA/fop ;;
      *) echo "fop sizes: small default" >&2; exit 1 ;;
    esac
    # The harness points java.util.logging at dat/logging.properties, which fop lacks, so FOP logs nothing.
    printf '%s\n' "-Djava.util.logging.config.file=$DATA/logging.properties" -cp "$(classpath)" \
      DacapoDirect "$input" "$PWD/scratch" -pdf ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
