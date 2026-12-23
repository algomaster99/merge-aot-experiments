#!/usr/bin/env bash
# Builds batik from the tested sources, puts its classes into a copy of DaCapo's batik jars and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?DACAPO_DIR must hold fetch_dacapo.py batik output}"
# No clean, so target/portable.profile stays.
(cd batik && mvn -B -q --no-transfer-progress -DskipTests -Dcheckstyle.skip -Dmaven.javadoc.skip=true install)
# Copy of DaCapo's harness and batik jars; batik-all gets the fork's classes.
rm -rf dacapo-run && mkdir -p dacapo-run/dacapo-23.11-MR2-chopin/jar
cp "$DACAPO_DIR/dacapo-23.11-MR2-chopin.jar" dacapo-run/
cp -r "$DACAPO_DIR/dacapo-23.11-MR2-chopin/jar/batik" dacapo-run/dacapo-23.11-MR2-chopin/jar/
python3 ../portable-profile/replace_jars.py dacapo-run batik/batik-all-1.16.jar batik/batik-all/target/batik-all-1.16.jar
ln -sfn "$DACAPO_DIR/dacapo-23.11-MR2-chopin/dat/batik" dat
# CDS needs jars on the class path, not class directories.
javac -d dacapo-run/classes -cp "$(bash workload.sh classpath)" BatikDirect.java
jar --create --file dacapo-run/batik-direct.jar -C dacapo-run/classes .
