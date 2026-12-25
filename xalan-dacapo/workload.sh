#!/usr/bin/env bash
# DaCapo xalan for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/dacapo/dacapo-23.11-MR2-chopin
# The launcher, DaCapo's benchmark classes, the fork's Xalan, and DaCapo's Xerces.
CP=$PWD/build/xalan-direct.jar:$D/jar/xalan/dacapo-xalan.jar:$D/jar/xalan/xalan.jar:$D/jar/xalan/serializer.jar
CP+=:$D/jar/lib/xerces/xercesImpl.jar:$D/jar/lib/xerces/xml-apis.jar
case "${1:-}" in
  classpath) echo "$CP" ;;
  args)
    # Times each input file is transformed, from DaCapo's xalan.cnf.
    case "${2:-}" in
      small) runs=2 ;;
      default) runs=512 ;;
      large) runs=8192 ;;
      *) echo "xalan sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$CP" XalanDirect "$D/dat" "$PWD/scratch" "$runs" ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
