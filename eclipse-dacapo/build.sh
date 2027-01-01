#!/usr/bin/env bash
# Builds JDT from the tested sources, puts its classes into a copy of DaCapo's Eclipse and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the eclipse files from fetch_dacapo.py}"
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build/classes && mkdir -p build/classes && cp -r "$DACAPO_DIR" dacapo
bash jdt.sh dacapo/dacapo-23.11-MR2-chopin/dat/eclipse/eclipse/plugins
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" EclipseDirect.java FlatEclipse.java ClassPathBundles.java
jar --create --file build/eclipse-direct.jar -C build/classes . META-INF/services
