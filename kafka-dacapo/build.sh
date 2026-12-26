#!/usr/bin/env bash
# Builds Kafka from the tested sources, puts its classes into a copy of DaCapo's kafka jars and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the kafka files from fetch_dacapo.py}"
: "${BUILD_JAVA_HOME:?set BUILD_JAVA_HOME to a JDK 17: Gradle 7.4.2 cannot run on JDK 25}"
# No clean, so build/test.classlist stays.
(cd kafka && JAVA_HOME=$BUILD_JAVA_HOME ./gradlew --no-daemon -q jar)
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build && mkdir -p build/classes && cp -r "$DACAPO_DIR" dacapo
D=dacapo/dacapo-23.11-MR2-chopin
# Every module's jar that DaCapo has too.
find kafka -path '*/build/libs/*.jar' | LC_ALL=C sort | while read -r jar; do
  name=$(basename "$jar")
  if [ -f "$D/jar/kafka/$name" ]; then python3 ../classlist/replace_jars.py dacapo "kafka/$name" "$jar"; fi
done
# The logging configuration that DaCapo's harness sets.
echo .level=OFF > "$D/dat/logging.properties"
# The harness classes the workload needs. The harness jar also holds a JAXB that fails on JDK 25 once Jersey finds it.
harness=$PWD/$D.jar
mkdir -p build/harness
(cd build/harness && jar --extract --file "$harness" org/dacapo/harness org/HdrHistogram)
jar --create --file build/dacapo-harness.jar -C build/harness .
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" KafkaDirect.java
jar --create --file build/kafka-direct.jar -C build/classes .
