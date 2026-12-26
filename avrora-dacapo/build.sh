#!/usr/bin/env bash
# Builds avrora from the tested sources, puts its classes into a copy of DaCapo's jar and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the avrora files from fetch_dacapo.py}"
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build && mkdir -p build/avrora build/classes && cp -r "$DACAPO_DIR" dacapo
# As method-data.sh compiles them for the tests.
(cd avrora && find src -name '*.java' -print0 | xargs -0 javac -nowarn -g -d ../build/avrora)
python3 ../classlist/replace_jars.py dacapo avrora/avrora-cvs-20131011.jar build/avrora
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" AvroraDirect.java
jar --create --file build/avrora-direct.jar -C build/classes .
