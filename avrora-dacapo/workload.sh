#!/usr/bin/env bash
# DaCapo avrora for .github/workflows/maven-classlist.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
D=$PWD/dacapo/dacapo-23.11-MR2-chopin
CP=$PWD/build/avrora-direct.jar:$D/jar/avrora/avrora-cvs-20131011.jar
case "${1:-}" in
  classpath) echo "$CP" ;;
  args)
    # Nodes per program, and the programs, from DaCapo's avrora.cnf.
    programs=(CntToRfm RfmToLeds)
    case "${2:-}" in
      small) nodes=2,1 ;;
      default) nodes=6,3 ;;
      large)
        nodes=21,9,21,6
        programs+=(Surge Blink_mica2 XnpOscopeRF OscilloscopeRF HighFrequencySampling SenseToLeds XnpRfmToLeds
          RadioSenseToLeds_mica2 SecureTOSBase) ;;
      *) echo "avrora sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$CP" AvroraDirect "$PWD/scratch" -seconds=30 -platform=mica2 -simulation=sensor-network \
      "-nodecount=$nodes" -stagger-start=1000000 "${programs[@]/#/$D/dat/avrora/tinyos/}" | sed '/tinyos\//s/$/.elf/' ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
