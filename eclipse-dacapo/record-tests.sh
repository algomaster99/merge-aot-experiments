#!/usr/bin/env bash
# Runs JDT core's own test suites on JDK 25, one JVM per suite, each writing eclipse.jdt.core/jdk25/target/<suite>.classlist.
# The test bundles are Eclipse 4.27's prebuilt ones; JDT itself is the fork's build, as in the workload.
# usage: record-tests.sh [SUITE ...]   (builder parser compiler model dom formatter; default: all). JOBS: suites at a time.
set -euo pipefail
cd "$(dirname "$0")"
drop=https://archive.eclipse.org/eclipse/downloads/drops4/R-4.27-202303020300
sdk=eclipse-SDK-4.27-linux-gtk-x86_64.tar.gz
tests=eclipse-Automated-Tests-4.27.zip
lists=$PWD/eclipse.jdt.core/jdk25/target out=$PWD/build/tests home=$PWD/build/sdk/eclipse
mkdir -p downloads build

# Downloads an archive once and checks it against Eclipse's published SHA-512.
fetch() {
  [ -f "downloads/$1" ] || { curl -fsSL --retry 5 -o "downloads/$1.part" "$drop/$1" && mv "downloads/$1.part" "downloads/$1"; }
  echo "$2  downloads/$1" | sha512sum -c --quiet -
}
fetch $sdk 50a43f53784a6ff14a5d745dc5fe86713637d0f9901814d9346a42b678158f1362c14680f1bf532073ed01b6d571defb346eb92a524d1ef76e73317aeaf250cf
fetch $tests b847ce6bd1bd28d6ef4740021e561491ec8e3298b71052290f8792875d3257dad0f44f308827b10b47765dd7ddb51ed8cb9e4c31d4ab5bb225a1f4c85b072243

# The SDK with the test bundles, installed by p2's director as Eclipse's own test.xml does.
rm -rf build/sdk "$out" && mkdir -p build/sdk/repo "$out"
tar xzf "downloads/$sdk" -C build/sdk --warning=no-unknown-keyword
unzip -q "downloads/$tests" 'eclipse-testing/eclipse-junit-tests-*.zip' -d build/sdk
unzip -q build/sdk/eclipse-testing/eclipse-junit-tests-*.zip -d build/sdk/repo
(cd "$home" && java -jar plugins/org.eclipse.equinox.launcher_*.jar -nosplash -consoleLog \
  -application org.eclipse.equinox.p2.director -flavor tooling -repository "file:$PWD/../repo" -installIUs \
  org.eclipse.jdt.core.tests.builder,org.eclipse.jdt.core.tests.compiler,org.eclipse.jdt.core.tests.model,org.eclipse.test,org.eclipse.ant.optional.junit,org.eclipse.test.performance) \
  > "$out/director.log" 2>&1 || { tail -20 "$out/director.log"; exit 1; }
bash jdt.sh "$home/plugins"
rm -rf "$lists" && mkdir -p "$lists"

# The launcher and the bundles the workload has too.
cp=$PWD/build/tests-direct.jar
while read -r bundle; do cp+=:$(echo "$home/plugins/$bundle"_[0-9]*.jar); done < bundles.txt
rm -rf build/test-classes
javac -d build/test-classes -cp "$cp" TestsDirect.java FlatEclipse.java ClassPathBundles.java
jar --create --file build/tests-direct.jar -C build/test-classes . META-INF/services

# One suite: its test bundle, its class and the vmargs of the bundle's test.xml.
run() {
  local name=$1 bundle=$2 class=$3 t0=$SECONDS
  shift 3
  (cd "$home" && java -Xms256m -Xmx2048m "$@" -XX:DumpLoadedClassList="$lists/$name.classlist" -cp "$cp" \
    TestsDirect "$home" "$out/$name" "$bundle" -className "org.eclipse.jdt.core.tests.$class" \
    "formatter=org.apache.tools.ant.taskdefs.optional.junit.XMLJUnitResultFormatter,$out/$name.xml" \
    -os linux -ws gtk -arch x86_64 -consolelog -timeout 7200000 -junitReportOutput "$out") > "$out/$name.txt" 2>&1 || true
  [ -s "$out/$name.xml" ] && [ -s "$lists/$name.classlist" ] || { echo "$name wrote no results or no class list"; tail -40 "$out/$name.txt"; return 1; }
  echo "$name: $((SECONDS - t0)) s, $(grep -o -m1 '<testsuite [^>]*' "$out/$name.xml" | grep -oE '(tests|failures|errors)="[0-9]+"' | xargs)"
}

suite() {
  local model=org.eclipse.jdt.core.tests.model compiler=org.eclipse.jdt.core.tests.compiler c18=-Djdt.default.test.compliance=1.8
  case $1 in
    builder) run builder org.eclipse.jdt.core.tests.builder builder.BuilderTests ;;
    parser) run parser $compiler compiler.parser.TestAll ;;
    # JDT 4.27 takes JDK 25 for 19, its latest.
    compiler) run compiler $compiler compiler.regression.TestAll -Dcompliance.jre.19=1.8,11,17,19 ;;
    model) run model $model model.AllJavaModelTests $c18 ;;
    dom) run dom $model dom.RunAllTests $c18 ;;
    formatter) run formatter $model RunFormatterTests $c18 ;;
    *) echo "unknown suite $1"; return 2 ;;
  esac
}
export -f run suite
export lists out home cp
# The longest suites first.
printf '%s\n' ${*:-compiler model dom parser builder formatter} | xargs -P "${JOBS:-$(nproc)}" -I{} bash -euo pipefail -c 'suite {}'
