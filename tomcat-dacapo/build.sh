#!/usr/bin/env bash
# Builds Tomcat from the tested sources, puts its classes into a copy of DaCapo's jars and builds the launcher.
set -euo pipefail
cd "$(dirname "$0")"
: "${DACAPO_DIR:?set DACAPO_DIR to the tomcat files from fetch_dacapo.py}"
mkdir -p build
bash ant.sh deploy > build/ant.txt 2>&1 || { tail -40 build/ant.txt; exit 1; }
# A copy, so the cached DaCapo files stay as DaCapo ships them.
rm -rf dacapo build/classes && mkdir -p build/classes && cp -r "$DACAPO_DIR" dacapo
for j in tomcat/output/build/bin/{bootstrap,tomcat-juli}.jar tomcat/output/build/lib/*.jar; do
  # Third-party jars, which the build only downloads.
  case "$j" in */ecj-*|*/jakartaee-migration-*) continue ;; esac
  python3 ../classlist/replace_jars.py dacapo "tomcat/$(basename "$j")" "$j"
done
# A jar, not a class directory: -Xshare:dump rejects non-empty directories on the class path.
javac -d build/classes -cp "$(bash workload.sh classpath)" TomcatDirect.java
jar --create --file build/tomcat-direct.jar -C build/classes .
