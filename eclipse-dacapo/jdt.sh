#!/usr/bin/env bash
# Builds the fork's two JDT bundles on JDK 25 and puts their classes into the bundles in PLUGINS_DIR.
# usage: jdt.sh PLUGINS_DIR
set -euo pipefail
plugins=$(realpath "$1")
cd "$(dirname "$0")"
mvn -B -q --no-transfer-progress -f eclipse.jdt.core/jdk25/pom.xml clean compile
# -Xshare:dump skips the classes of signed jars.
while read -r bundle; do
  zip -q -d "$plugins/$bundle"_[0-9]*.jar 'META-INF/*.SF' 'META-INF/*.RSA' > /dev/null || true
done < bundles.txt
for kv in core=org.eclipse.jdt.core batch=org.eclipse.jdt.core.compiler.batch; do
  jar=$(echo "$plugins/${kv#*=}"_[0-9]*.jar) classes=eclipse.jdt.core/jdk25/${kv%%=*}/target/classes
  theirs=$(unzip -l "$jar" | grep -c '\.class$')
  zip -q -d "$jar" '*.class'
  jar --update --file "$jar" -C "$classes" .
  echo "- $(basename "$jar"): $theirs classes replaced by our $(unzip -l "$jar" | grep -c '\.class$')"
done
