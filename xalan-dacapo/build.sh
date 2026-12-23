#!/usr/bin/env bash
# Builds Xalan from the tested sources, puts its classes into a copy of DaCapo's jars and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
ant=$PWD/ant.sh
: "${DACAPO_DIR:?set DACAPO_DIR to the xalan files from fetch_dacapo.py}"
(cd xalan-java && CLASSPATH=lib/endorsed/xercesImpl.jar:lib/endorsed/xml-apis.jar bash "$ant" -q jar)
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build/classes && mkdir -p build/classes && cp -r "$DACAPO_DIR" dacapo
for j in xalan serializer; do python3 ../classlist/replace_jars.py dacapo xalan/$j.jar xalan-java/build/$j.jar; done
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" XalanDirect.java
jar --create --file build/xalan-direct.jar -C build/classes .
