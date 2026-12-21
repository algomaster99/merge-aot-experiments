#!/usr/bin/env bash
# Runs JDT core's own test suites from Eclipse R-4.27-202303020300 (the SDK build DaCapo eclipse runs) on
# $JAVA25 with $FLAGS: one test JVM per suite, launched as Eclipse's library.xml does, one -XX:LogFile each.
# usage: record-tests.sh DOWNLOADS WORKDIR LOGDIR [SUITE ...]
#   SUITE: builder parser compiler model dom formatter (default: all six)
#   LOGDIR gets <suite>.log per JVM and junit/<suite>.{txt,xml} (test output and results).
set -euo pipefail

drop=https://archive.eclipse.org/eclipse/downloads/drops4/R-4.27-202303020300
sdk=eclipse-SDK-4.27-linux-gtk-x86_64.tar.gz
sdk_sha512=50a43f53784a6ff14a5d745dc5fe86713637d0f9901814d9346a42b678158f1362c14680f1bf532073ed01b6d571defb346eb92a524d1ef76e73317aeaf250cf
tests=eclipse-Automated-Tests-4.27.zip
tests_sha512=b847ce6bd1bd28d6ef4740021e561491ec8e3298b71052290f8792875d3257dad0f44f308827b10b47765dd7ddb51ed8cb9e4c31d4ab5bb225a1f4c85b072243

dl=$1 work=$2 logs=$3
shift 3
suites=${*:-builder parser compiler model dom formatter}
java=${JAVA25:?JAVA25 must point to the JDK 25 home}/bin/java
: "${FLAGS:?FLAGS must hold the recording flags}"
mkdir -p "$dl" "$logs/junit"
dl=$(cd "$dl" && pwd) logs=$(cd "$logs" && pwd)

# Downloads each archive once and checks it against Eclipse's published SHA-512.
fetch() {
  [ -f "$dl/$1" ] || { curl -fsSL --retry 5 -o "$dl/$1.part" "$drop/$1" && mv "$dl/$1.part" "$dl/$1"; }
  echo "$2  $dl/$1" | sha512sum -c --quiet -
}
fetch $sdk $sdk_sha512
fetch $tests $tests_sha512

# Fresh SDK per recording, with the JDT test bundles installed by p2's director as Eclipse's test.xml does.
rm -rf "$work"
mkdir -p "$work/repo"
work=$(cd "$work" && pwd)
tar xzf "$dl/$sdk" -C "$work" 2>/dev/null
unzip -q "$dl/$tests" 'eclipse-testing/eclipse-junit-tests-*.zip' -d "$work"
unzip -q "$work"/eclipse-testing/eclipse-junit-tests-*.zip -d "$work/repo"
home=$work/eclipse
launcher=$(ls "$home"/plugins/org.eclipse.equinox.launcher_*.jar)
(cd "$home" && "$java" -jar "$launcher" -nosplash -application org.eclipse.equinox.p2.director -consoleLog \
  -flavor tooling -repository "file:$work/repo" -installIUs \
  org.eclipse.jdt.core.tests.builder,org.eclipse.jdt.core.tests.compiler,org.eclipse.jdt.core.tests.model,org.eclipse.test,org.eclipse.ant.optional.junit,org.eclipse.test.performance) \
  > "$work/director.log" 2>&1 || { tail -20 "$work/director.log"; exit 1; }

# One suite = one JVM: name, test plugin, suite class, data dir, then the plugin test.xml's vmargs.
run() {
  local name=$1 plugin=$2 class=$3 data=$home/$4 t0=$SECONDS
  shift 4
  rm -rf "$data"
  (cd "$home" && "$java" -Xms256m -Xmx2048m "$@" $FLAGS -XX:LogFile="$logs/$name.log" \
    -cp "$launcher" org.eclipse.core.launcher.Main -application org.eclipse.test.coretestapplication \
    -data "$data" formatter=org.apache.tools.ant.taskdefs.optional.junit.XMLJUnitResultFormatter,$logs/junit/$name.xml \
    -testPluginName "$plugin" -className "$class" -os linux -ws gtk -arch x86_64 -consolelog -timeout 7200000 \
    -junitReportOutput "$logs/junit") > "$logs/junit/$name.txt" 2>&1 || echo "$name: test JVM exited with $?"
  echo "$name: $((SECONDS - t0)) s, $(grep -c '^------' "$logs/$name.log" || true) MethodData," \
    "$(grep -o -m1 '<testsuite [^>]*' "$logs/junit/$name.xml" 2>/dev/null | grep -oE '(tests|failures|errors|skipped)="[0-9]+"' | tr '\n' ' ')"
}

compliance=1.8
for s in $suites; do
  case $s in
    builder)   run builder org.eclipse.jdt.core.tests.builder org.eclipse.jdt.core.tests.builder.BuilderTests jdt_builder_folder ;;
    parser)    run parser org.eclipse.jdt.core.tests.compiler org.eclipse.jdt.core.tests.compiler.parser.TestAll jdt_parser_folder ;;
    # JDT 3.33 treats JDK 25 as 19 (its latest); 1.8,11,17,19 mirrors the CI's compliance.jre.17=1.8,11,16,17.
    compiler)  run compiler org.eclipse.jdt.core.tests.compiler org.eclipse.jdt.core.tests.compiler.regression.TestAll jdt_compiler_folder \
                 -Dcompliance.jre.11=1.8,9,10,11 -Dcompliance.jre.16=1.8,11,15,16 -Dcompliance.jre.17=1.8,11,16,17 -Dcompliance.jre.19=1.8,11,17,19 ;;
    model)     run model org.eclipse.jdt.core.tests.model org.eclipse.jdt.core.tests.model.AllJavaModelTests jdt_model_folder/data \
                 -Xmx800M -XX:+HeapDumpOnOutOfMemoryError -DstoreMemory=jdtcoremodel_mem_trace,dir=$home -Djdt.default.test.compliance=$compliance ;;
    dom)       run dom org.eclipse.jdt.core.tests.model org.eclipse.jdt.core.tests.dom.RunAllTests jdt_dom_folder/data -Djdt.default.test.compliance=$compliance ;;
    formatter) run formatter org.eclipse.jdt.core.tests.model org.eclipse.jdt.core.tests.RunFormatterTests formatter-folder -Djdt.default.test.compliance=$compliance ;;
    *) echo "unknown suite $s"; exit 2 ;;
  esac
done
