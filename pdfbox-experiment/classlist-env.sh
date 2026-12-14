# Shared settings for the classlist experiment. Sourced by
# create-classlist-tree.sh and create-single-classlist.sh; not run directly.
#
# The artifact that each library ships is a class list
# (-XX:DumpLoadedClassList). It is plain text with class names only, so it is
# not tied to a JDK build, OS, CPU or GC. The downstream build unions the lists
# and dumps the archive locally, from its own jars, with its own stock JDK.

JAVA_BIN="${JAVA_BIN:-$HOME/.sdkman/candidates/java/25.0.2-open/bin/java}"
# -XX:+AOTClassLinking needs JDK 24+. Set DUMP_FLAGS="" to dump plain CDS
# (e.g. JAVA_BIN pointing at JDK 21).
DUMP_FLAGS="${DUMP_FLAGS:--XX:+AOTClassLinking}"

APP_JAR="pdfbox/app/target/pdfbox-app-3.0.7.jar"
MAIN="org.apache.pdfbox.tools.PDFBox"
PDF="pdfbox/test.pdf"
TMP="workload-tmp"
OPS=(export:text export:images render fromtext split merge decode overlay)

log()  { echo -e "\033[1;32m[$(date '+%H:%M:%S')] $*\033[0m"; }
fail() { echo -e "\033[1;31mERROR: $*\033[0m" >&2; exit 1; }

# Stock CDS archives app classes only from JAR files and refuses a non-empty
# directory on -cp, so deps are taken as packaged jars, not target/classes.
_one_jar() {
  local dir="$1" f m=()
  for f in "$dir"/target/*.jar; do
    case "$f" in *-sources.jar|*-javadoc.jar|*-tests.jar|*-test-sources.jar) continue ;; esac
    [[ -f "$f" ]] && m+=("$f")
  done
  (( ${#m[@]} == 1 )) \
    || fail "expected one jar in $dir/target, found ${#m[@]} — run: (cd $dir && mvn package -DskipTests)"
  echo "${m[0]}"
}

# The dump-time -cp is recorded in the archive; the runtime -cp must match it.
classlist_cp() {
  [[ -f "$APP_JAR" ]] || fail "$APP_JAR not found — run: (cd pdfbox && mvn install -DskipTests)"
  local jbig2 cio
  jbig2="$(_one_jar pdfbox-deps/pdfbox-jbig2)" || exit 1
  cio="$(_one_jar pdfbox-deps/apache-commons-io)" || exit 1
  echo "$APP_JAR:$jbig2:$cio"
}

# normalize_classlists OUT IN... — union of the inputs in first-seen order.
# "id: N" is only unique within its own file, so ids are stripped. Custom-loader
# lines ("source:") refer to those ids and are dropped. Comments are dropped.
# A class line always precedes its @cp/@lambda-proxy lines in its own file, so
# first-seen order keeps that invariant in the union.
normalize_classlists() {
  local out="$1"; shift
  cat "$@" \
    | grep -v -e '^#' -e '^$' -e ' source: ' \
    | sed -E 's/ id: [0-9]+$//' \
    | awk '!seen[$0]++' > "$out"
}

# dump_archive LIST JSA CP — static dump; classes not on CP are skipped with
# a "Preload Warning" (test classes, junit, mockito, ...).
dump_archive() {
  local list="$1" jsa="$2" cp="$3" dlog="${2%.jsa}.dump.log"
  rm -f "$jsa"
  # shellcheck disable=SC2086
  "$JAVA_BIN" -Xshare:dump $DUMP_FLAGS \
    -XX:SharedClassListFile="$list" -XX:SharedArchiveFile="$jsa" \
    -cp "$cp" > "$dlog" 2>&1 || fail "dump failed — see $dlog"
  [[ -f "$jsa" ]] || fail "$jsa was not created — see $dlog"
  log "$jsa: $(du -h "$jsa" | cut -f1), $(grep -c . "$list") list entries," \
      "$(grep -c 'Preload Warning' "$dlog" || true) skipped (see $dlog)"
}

# op_args OP ARRAYNAME — same pdfbox invocations as workload-timed.sh.
op_args() {
  local op="$1"
  local -n _arr="$2"
  case "$op" in
    export:text)   _arr=(export:text   --input "$PDF" --output "$TMP/cl-text.txt") ;;
    export:images) _arr=(export:images --input "$PDF") ;;
    render)        _arr=(render        --input "$PDF") ;;
    fromtext)      _arr=(fromtext      --input "$TMP/cl-text.txt"
                           --output "$TMP/cl-from-text.pdf" -standardFont Times-Roman) ;;
    split)         _arr=(split         --input "$PDF" -split 3 -outputPrefix "$TMP/cl-split") ;;
    merge)         _arr=(merge         --input "$TMP/cl-split-1.pdf" --output "$TMP/cl-merged.pdf") ;;
    decode)        _arr=(decode "$PDF" "$TMP/cl-decoded.pdf") ;;
    overlay)       _arr=(overlay       -default "$PDF" --input "$PDF" --output "$TMP/cl-overlay.pdf") ;;
    *) fail "unknown op: $op" ;;
  esac
}

# fromtext and merge read files produced by export:text and split.
prepare_inputs() {
  local cp="$1" args=()
  [[ -f "$PDF" ]] || fail "$PDF not found"
  mkdir -p "$TMP"
  for op in export:text split; do
    op_args "$op" args
    "$JAVA_BIN" -cp "$cp" "$MAIN" "${args[@]}" >/dev/null 2>&1 || fail "prepare: $op failed"
  done
}
