#!/usr/bin/env bash
# DaCapo zxing for .github/workflows/portable-profile.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
JAR=$PWD/zxing/javase/target/javase-3.5.2-jar-with-dependencies.jar
case "${1:-}" in
  classpath) echo "$JAR" ;;
  args)
    # Sizes from DaCapo's zxing.cnf (no large size); its harness only calls CommandLineRunner.main with these arguments.
    case "${2:-}" in
      small) data=$PWD/dat/zxing/benchmark ;;
      default) data=$PWD/dat/zxing ;;
      *) echo "zxing sizes: small default" >&2; exit 1 ;;
    esac
    printf '%s\n' -jar "$JAR" --recursive --brief --try_harder "$data" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
