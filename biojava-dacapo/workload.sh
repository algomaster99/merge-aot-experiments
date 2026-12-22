#!/usr/bin/env bash
# DaCapo biojava for .github/workflows/portable-profile.yml: `classpath`, or `args SIZE` for one run.
set -euo pipefail
cd "$(dirname "$0")"
JAR=$PWD/biojava/biojava-aa-prop/target/AAProperties-jar-with-dependencies.jar
case "${1:-}" in
  classpath) echo "$JAR" ;;
  args)
    # Sizes and arguments from DaCapo's biojava.cnf; its harness (org.dacapo.harness.BioJava) only calls CommandPrompt.main with them.
    case "${2:-}" in
      small) input=PF00104_small.fasta ;;
      default) input=human_assoc_gold_strains_gg16S_aligned.fasta ;;
      large) input=slice_28f_519R_gg_norm_tax.fasta ;;
      *) echo "biojava sizes: small default large" >&2; exit 1 ;;
    esac
    printf '%s\n' -cp "$JAR" org.biojava.nbio.aaproperties.CommandPrompt \
      -i "$PWD/dat/biojava/$input" -o "$PWD/scratch/biojava.out" -a ;;
  *) echo "usage: workload.sh classpath | args SIZE" >&2; exit 1 ;;
esac
