#!/usr/bin/env bash
# DaCapo pmd for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
JARS=$PWD/dacapo/dacapo-23.11-MR2-chopin/jar
DATA=$PWD/dacapo/dacapo-23.11-MR2-chopin/dat

# The launcher, DaCapo's pmd jars in the harness's order (sorted), and the harness jar for its report digest.
classpath() {
  local cp=$PWD/build/pmd-direct.jar j
  for j in $(cd "$JARS" && LC_ALL=C ls -- lib/*/*.jar pmd/*.jar); do cp+=:$JARS/$j; done
  echo "$cp:$PWD/dacapo/dacapo-23.11-MR2-chopin.jar"
}

case "${1:-}" in
  classpath) classpath ;;
  args)
    # Input, rule sets and report digest of each size, from DaCapo's pmd.cnf.
    rules=java-basic,java-braces,java-clone,java-codesize,java-comments,java-controversial,java-design,java-empty
    rules+=,java-finalizers,java-imports,java-naming,java-optimizations
    case "${2:-}" in
      small)
        input=pmd-core/src/main/java/net/sourceforge/pmd/cli rules=java-comments
        digest=ea2e1a48188add23c773aa6d01a562af829b29cf ;;
      default) input=pmd-core digest=9ac4266f6d867118bf6365f3c935b97526705c2c ;;
      large) input=eclipse digest=38f073cf66d7da60fef23346de5b1bc2f5fbd0b6 ;;
      *) echo "pmd sizes: small default large" >&2; exit 1 ;;
    esac
    # The harness points java.util.logging at dat/logging.properties, which pmd's data lacks.
    printf '%s\n' "-Djava.util.logging.config.file=$DATA/logging.properties" -cp "$(classpath)" \
      PmdDirect "$PWD/scratch" "$digest" -d "$DATA/pmd/$input" -f text -language java -shortnames \
      -failOnViolation false -rulesets "$rules" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
