#!/usr/bin/env bash
# Builds petclinic from the tested sources, unpacks its fat jar into a flat class path and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the spring files from fetch_dacapo.py}"
# No clean, so target/test.classlist stays.
(cd petclinic && mvn -B -q --no-transfer-progress package -P class-list -DskipTests)
mkdir -p build/classes build/fat build/dacapo
(cd build/fat && jar --extract --file ../../petclinic/target/spring-petclinic-2.7.3.jar BOOT-INF)
# Jars, not class directories: -Xshare:dump rejects non-empty directories on the class path.
jar --create --file build/petclinic.jar -C build/fat/BOOT-INF/classes .
D=$DACAPO_DIR/dacapo-23.11-MR2-chopin
cp "$D.jar" "$D/jar/spring/dacapo-spring.jar" "$D/jar/spring/commons-httpclient.jar" \
  "$D/jar/lib/commons-codec/commons-codec.jar" "$D/dat/spring/requests.txt" build/dacapo/
javac -d build/classes -cp "$(bash workload.sh classpath)" SpringDirect.java
jar --create --file build/spring-direct.jar -C build/classes .
