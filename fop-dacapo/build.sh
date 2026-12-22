#!/usr/bin/env bash
# Puts the fork's tested fop classes into a copy of DaCapo's fop.jar and builds the DacapoDirect launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the fop files from fetch_dacapo.py}"
# No clean, so target/portable.profile stays.
(cd fop && mvn -B -q --no-transfer-progress -DskipTests -Dcheckstyle.skip -pl fop-core -am process-classes)
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo && cp -r "$DACAPO_DIR" dacapo
(cd fop && python3 ../../portable-profile/replace_jars.py ../dacapo fop/fop.jar \
  fop-core/target/classes fop-events/target/classes fop-util/target/classes)
rm -rf build && mkdir -p build/classes
javac -d build/classes DacapoDirect.java
jar --create --file build/dacapo-direct.jar -C build/classes .
