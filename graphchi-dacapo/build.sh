#!/usr/bin/env bash
# Builds GraphChi from the tested sources, puts its classes into a copy of DaCapo's jar and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the graphchi files from fetch_dacapo.py}"
: "${BUILD_JAVA_HOME:?set BUILD_JAVA_HOME to a JDK 8: GraphChi targets Java 6}"
# No clean, so target/test.classlist stays.
(cd graphchi && JAVA_HOME=$BUILD_JAVA_HOME mvn -B -q --no-transfer-progress compile)
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build && mkdir -p build/classes && cp -r "$DACAPO_DIR" dacapo
python3 ../classlist/replace_jars.py dacapo graphchi/graphchi-0.2.2.jar graphchi/target/classes
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" GraphChiDirect.java
jar --create --file build/graphchi-direct.jar -C build/classes .
