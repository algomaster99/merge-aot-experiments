#!/usr/bin/env bash
# Puts the tested h2 classes into a copy of DaCapo's h2 jar and compiles the H2Direct launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the fetch_dacapo.py directory of h2}"
# No clean, so h2/target/portable.profile stays.
mvn -B -q --no-transfer-progress -f h2database/h2/pom.xml -DskipTests compile
rm -rf build && mkdir -p build/dacapo
cp -r "$DACAPO_DIR/dacapo-23.11-MR2-chopin.jar" "$DACAPO_DIR/dacapo-23.11-MR2-chopin" build/dacapo/
python3 ../portable-profile/replace_jars.py build/dacapo lib/h2/h2-2.2.220.jar h2database/h2/target/classes
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/launcher -cp build/dacapo/dacapo-23.11-MR2-chopin/jar/h2/dacapo-h2.jar H2Direct.java
jar cf build/h2-direct.jar -C build/launcher .
