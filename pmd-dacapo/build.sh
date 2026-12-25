#!/usr/bin/env bash
# Builds PMD from the tested sources, puts its classes into a copy of DaCapo's pmd jars and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the pmd files from fetch_dacapo.py}"
: "${BUILD_JAVA_HOME:?set BUILD_JAVA_HOME to a JDK 17: PMD targets release 7, which the javac of JDK 25 rejects}"
# The flags of the tests' build; package, as pmd-core's jar shades jaxen. No clean, so target/test.classlist stays.
(cd pmd && JAVA_HOME=$BUILD_JAVA_HOME mvn -B -q --no-transfer-progress package -DskipTests -Dcheckstyle.skip \
  -pl pmd-java -am -Dpmd.skip -Dcpd.skip -Djapicmp.skip -Danimal.sniffer.skip -Dmaven.javadoc.skip -Ddokka.skip \
  -Dmaven.source.skip)
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build && mkdir -p build/classes && cp -r "$DACAPO_DIR" dacapo
for m in core java; do
  python3 ../classlist/replace_jars.py dacapo pmd/pmd-$m-6.55.0.jar pmd/pmd-$m/target/pmd-$m-6.55.0.jar
done
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
"$JAVA_HOME/bin/javac" -d build/classes -cp "$(bash workload.sh classpath)" PmdDirect.java
"$JAVA_HOME/bin/jar" --create --file build/pmd-direct.jar -C build/classes .
