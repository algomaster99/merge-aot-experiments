#!/bin/bash
# What Lucene would ship: one class list per Lucene module that DaCapo bundles
# (core, backward-codecs, queryparser, demo), recorded from that module's own
# test suite at the release DaCapo 23.11-MR2 builds (Lucene 9.7.0).
#
# Lucene 9.7.0's Gradle 7.6 cannot run on JDK 25, so Gradle and javac run on
# GRADLE_JAVA_HOME (JDK 17) and only the test JVMs run on TEST_JAVA, the JDK
# that later dumps and runs the archives. One test JVM per module
# (tests.jvms=1), so each module's list is written by exactly one JVM.
#
# Output: lucene-classlists/<module>.classlist
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

LUCENE_TAG="${LUCENE_TAG:-releases/lucene/9.7.0}"
LUCENE="${LUCENE:-lucene}"
LISTS="${LISTS:-$SCRIPT_DIR/lucene-classlists}"
GRADLE_JAVA_HOME="${GRADLE_JAVA_HOME:?set GRADLE_JAVA_HOME to a JDK 17 home (runs Gradle 7.6)}"
TEST_JAVA="${TEST_JAVA:-${JAVA_BIN:-$HOME/.sdkman/candidates/java/25.0.2-open/bin/java}}"
SEED="${SEED:-DEADBEEF}"
MODULES=(core backward-codecs queryparser demo)

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
[[ -x "$TEST_JAVA" ]] || fail "TEST_JAVA not executable: $TEST_JAVA"

[[ -d "$LUCENE/.git" ]] ||
  git clone -q --depth 1 --branch "$LUCENE_TAG" https://github.com/apache/lucene.git "$LUCENE"

mkdir -p "$LISTS"
init="$LISTS/test-jdk.init.gradle"
cat > "$init" <<'EOF'
// Test JVMs only: run on TEST_JAVA and record the classes they load.
allprojects {
  tasks.withType(Test).configureEach {
    executable = System.getenv("TEST_JAVA")
    jvmArgs "-XX:DumpLoadedClassList=${project.buildDir}/cache.classlist"
  }
}
EOF

tasks=()
for m in "${MODULES[@]}"; do
  tasks+=(":lucene:$m:test")
  rm -f "$LUCENE/lucene/$m/build/cache.classlist"
done

(
  cd "$LUCENE"
  export JAVA_HOME="$GRADLE_JAVA_HOME" TEST_JAVA
  [[ -f gradle.properties ]] || ./gradlew --no-daemon -q localSettings
  # Test failures on JDK 25 do not matter here, only the loaded classes do.
  ./gradlew --no-daemon --continue -I "$init" \
    -Ptests.jvms=1 -Ptests.seed="$SEED" \
    -Ptests.useSecurityManager=false -Ptests.haltonfailure=false \
    "${tasks[@]}" || echo "gradle exited with $? (test failures are ignored)"
)

for m in "${MODULES[@]}"; do
  f="$LUCENE/lucene/$m/build/cache.classlist"
  [[ -s "$f" ]] || fail "no class list for $m ($f)"
  cp "$f" "$LISTS/$m.classlist"
  echo "$m: $(grep -c '^org/apache/lucene/' "$f") Lucene classes, $(grep -vc '^[@#]' "$f") classes"
done
