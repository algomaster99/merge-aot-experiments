#!/usr/bin/env bash
# Builds DaCapo zxing's jar from the tested classes and copies DaCapo's zxing data.
set -euo pipefail
cd "$(dirname "$0")"
# Same as DaCapo's build.xml; no clean, so target/portable.profile stays.
(cd zxing
 mvn -B -q --no-transfer-progress -DskipTests -Dmaven.javadoc.skip=true -Dcheckstyle.skip install
 mvn -B -q --no-transfer-progress -f javase/pom.xml -DskipTests -Dmaven.javadoc.skip=true -Dcheckstyle.skip package assembly:single)
# DaCapo's data target copies the .png/.jpg files of core/src/test/resources into dat/zxing;
# dacapo-zxing.MD5 is DaCapo 23.11-MR2's checksum list for them.
mkdir -p dat/zxing
rsync -a --include='*/' --include='*.png' --include='*.jpg' --exclude='*' --prune-empty-dirs \
  zxing/core/src/test/resources/ dat/zxing/
md5sum -c --quiet dacapo-zxing.MD5
test "$(find dat/zxing -type f | wc -l)" -eq "$(wc -l < dacapo-zxing.MD5)"
