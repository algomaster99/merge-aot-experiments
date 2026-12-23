#!/usr/bin/env bash
# Builds jMonkeyEngine from the tested sources, puts its classes into a copy of DaCapo's jme jars and builds the
# launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the jme files from fetch_dacapo.py}"
: "${BUILD_JAVA_HOME:?set BUILD_JAVA_HOME to a JDK 11: Gradle 6.9.2 cannot run on JDK 25}"
# The modules on the tests' class paths. No clean, so build/test.classlist stays.
modules="core desktop effects plugins terrain"
(cd jme && JAVA_HOME=$BUILD_JAVA_HOME ./gradlew --no-daemon -q $(printf ':jme3-%s:classes ' $modules))
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build && mkdir -p build/classes && cp -r "$DACAPO_DIR" dacapo
for m in $modules; do
  python3 ../classlist/replace_jars.py dacapo jme/jme3-$m.jar jme/jme3-$m/build/classes/java/main
done
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" JmeDirect.java
jar --create --file build/jme-direct.jar -C build/classes .
