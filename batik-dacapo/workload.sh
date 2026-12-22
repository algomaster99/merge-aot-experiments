#!/usr/bin/env bash
# DaCapo batik for .github/workflows/portable-profile.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
JARS=$PWD/dacapo-run/dacapo-23.11-MR2-chopin/jar/batik
classpath() {
  echo "$PWD/dacapo-run/batik-direct.jar:$JARS/batik-all-1.16.jar:$JARS/serializer-2.7.2.jar:$JARS/xml-apis-ext-1.3.04.jar:$JARS/xmlgraphics-commons-2.7.jar"
}
case "${1:-}" in
  classpath) classpath ;;
  args)
    # Input files per size from DaCapo's META-INF/cnf/batik.cnf.
    case "${2:-}" in
      small) svgs="mapWaadt" ;;
      default) svgs="bavaria" ;;
      large) svgs="usMetro mapVASR bavaria lakeTauca river tenerife france nrwpTopography velhop polytopeCube ukRef btw
                   lyon ohridTopographic dcStreet chicoutimi usElection moldova mapPolitical hague locGermany mowbrayOSM
                   mapWorld sierpinski phi simplex mapLakes Tettstedskart mapSanFran serbia" ;;
      *) echo "batik sizes: small default large" >&2; exit 1 ;;
    esac
    # No XML depth limit: JDK 25's default of 100 rejects large's mapPolitical.svg.
    printf '%s\n' -Djdk.xml.maxElementDepth=0 -cp "$(classpath)" BatikDirect "$PWD/scratch" -d "$PWD/scratch" -scriptSecurityOff
    for s in $svgs; do echo "$PWD/dat/$s.svg"; done ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
