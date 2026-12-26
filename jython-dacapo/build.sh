#!/usr/bin/env bash
# Builds Jython from the tested sources, puts its classes into a copy of DaCapo's jars and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
ant=$PWD/ant.sh
: "${DACAPO_DIR:?set DACAPO_DIR to the jython files from fetch_dacapo.py}"
(cd jython && bash "$ant" -q jar)
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build/classes && mkdir -p build/classes && cp -r "$DACAPO_DIR" dacapo
python3 ../classlist/replace_jars.py dacapo jython/jython.jar jython/dist/jython-dev.jar
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" JythonDirect.java
jar --create --file build/jython-direct.jar -C build/classes .
