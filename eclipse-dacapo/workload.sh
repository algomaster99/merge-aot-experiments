#!/usr/bin/env bash
# DaCapo eclipse for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/dacapo/dacapo-23.11-MR2-chopin

# The launcher, DaCapo's Eclipse bundles, and the harness jar for the stdout digest.
classpath() {
  local cp=$PWD/build/eclipse-direct.jar j
  for j in $(cd "$D/dat/eclipse/eclipse/plugins" && LC_ALL=C ls -- *.jar); do cp+=:$D/dat/eclipse/eclipse/plugins/$j; done
  echo "$cp:$D.jar"
}

case "${1:-}" in
  classpath) classpath ;;
  args)
    # Workspace, stdout digest and arguments, from DaCapo's eclipse.cnf.
    case "${2:-}" in
      small) a=(default 9d0460a842b72206720942a60581729eaed17d9f setup) ;;
      default) a=(default 883c142aebf68c13c630dae7dcc488b32d565e3d setup alltests) ;;
      large) a=(large eb944ed9d5fa5c9d772cac9bc27d2981e19a2518 setup alltests) ;;
      *) echo "eclipse sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$(classpath)" EclipseDirect "$D" "$PWD/scratch" "${a[@]}" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
