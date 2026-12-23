#!/usr/bin/env bash
# Builds Lucene from the tested sources, puts its classes into a copy of DaCapo's Lucene jars and builds the launchers.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the luindex and lusearch files from fetch_dacapo.py}"
: "${BUILD_JAVA_HOME:?set BUILD_JAVA_HOME to a JDK 11: Gradle 7.6 cannot run on JDK 25}"
# No clean, so build/test.classlist stays.
(cd lucene && JAVA_HOME=$BUILD_JAVA_HOME ./gradlew --no-daemon -q -Pvalidation.errorprone=false \
  :lucene:core:jar :lucene:queryparser:jar :lucene:demo:jar :lucene:backward-codecs:jar)
# Copies of the harness and jars, so the cached DaCapo files stay as DaCapo ships them; the data is only read.
D=dacapo-23.11-MR2-chopin
rm -rf dacapo build && mkdir -p dacapo/$D build/classes
cp "$DACAPO_DIR/$D.jar" dacapo/
cp -r "$DACAPO_DIR/$D/jar" dacapo/$D/
ln -s "$DACAPO_DIR/$D/dat" dacapo/$D/dat
for m in core queryparser demo backward-codecs; do
  python3 ../classlist/replace_jars.py dacapo lib/lucene/lucene-$m-9.7.0-SNAPSHOT.jar \
    lucene/lucene/$m/build/libs/lucene-$m-9.7.0-SNAPSHOT.jar
done
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" LuindexDirect.java LusearchDirect.java
jar --create --file build/lucene-direct.jar -C build/classes .
