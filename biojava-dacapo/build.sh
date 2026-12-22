#!/usr/bin/env bash
# Builds DaCapo biojava's fat jar from the tested classes and links DaCapo's biojava data.
set -euo pipefail
cd "$(dirname "$0")"
# aa-prop's package phase builds AAProperties-jar-with-dependencies.jar (assembly:single); no clean, so target/portable.profile stays.
(cd biojava && mvn -B -q --no-transfer-progress -DskipTests install -pl biojava-aa-prop -am)
# fetch_dacapo.py put the FASTA inputs of every size in $DACAPO_DIR.
mkdir -p dat scratch
ln -sfn "$(realpath "${DACAPO_DIR:?run fetch_dacapo.py and set DACAPO_DIR}")/dacapo-23.11-MR2-chopin/dat/biojava" dat/biojava
for f in PF00104_small.fasta human_assoc_gold_strains_gg16S_aligned.fasta slice_28f_519R_gg_norm_tax.fasta; do
  test -s "dat/biojava/$f"
done
