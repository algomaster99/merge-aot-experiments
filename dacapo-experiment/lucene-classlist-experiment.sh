#!/bin/bash
# DaCapo 23.11-MR2 luindex and lusearch (both on Lucene 9.7.0) with
# names-only class lists, following the paper's methodology (main.tex,
# Sec. "Methodology"), K = 2 workloads:
#   none    no archive (the JDK's default CDS archive only)
#   single  archive from the class list recorded on the *other* benchmark
#           (cross-workload; K-1 = 1 archive per workload)
#   tree    archive from Lucene's own test-suite class lists
#           (record-lucene-classlists.sh)
# Every list is reduced to class names (no @cp/@lambda lines, no ids) and
# dumped with the same stock JDK and flags. Speedup = none mean / config mean.
#
# The benchmarks run through launcher/DacapoDirect.java, which calls the same
# entry points as DaCapo's harness with Lucene on the application class path
# (see the comment there for why the stock harness cannot be used).
#
# Inputs: DACAPO (fetch-dacapo-subset.py), lucene-classlists/*.classlist.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

JAVA_BIN="${JAVA_BIN:-$HOME/.sdkman/candidates/java/25.0.2-open/bin/java}"
DACAPO="$(cd "${DACAPO:-dacapo}" && pwd)"   # holds jar/ and dat/ as in the release
HARNESS_JAR="${HARNESS_JAR:-$DACAPO/dacapo-23.11-MR2-chopin.jar}"  # lusearch uses its LatencyReporter
LISTS="${LISTS:-lucene-classlists}"
OUT="$(mkdir -p "${OUT:-out}" && cd "${OUT:-out}" && pwd)"
RUNS="${RUNS:-30}"
read -r -a SIZES <<< "${SIZES:-small default}"
RECORD_SIZE="${RECORD_SIZE:-default}"
DUMP_FLAGS="${DUMP_FLAGS:--XX:+AOTClassLinking}"
BENCHMARKS=(luindex lusearch)
TREE_MODULES=(core backward-codecs queryparser demo)
SCRATCH="$OUT/scratch"
NPROC="$(nproc)"

log()  { printf '\033[1;34m[%s]\033[0m %s\n' "$(date +%H:%M:%S)" "$*"; }
fail() { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }
other_of() { [[ "$1" == luindex ]] && echo lusearch || echo luindex; }

# ── 0. launcher and class path (jars only: CDS refuses directories) ─────────
JDK_BIN="$(dirname "$JAVA_BIN")"
deps=("$DACAPO/jar/luindex/dacapo-luindex.jar" "$DACAPO/jar/lusearch/dacapo-lusearch.jar"
      "$DACAPO"/jar/lib/lucene/*.jar "$HARNESS_JAR")
for j in "${deps[@]}"; do [[ -f "$j" ]] || fail "missing $j (run fetch-dacapo-subset.py)"; done
deps_cp="$(IFS=:; echo "${deps[*]}")"
if [[ ! -f "$OUT/launcher.jar" ]]; then
  rm -rf "$OUT/launcher-classes"
  "$JDK_BIN/javac" -nowarn -d "$OUT/launcher-classes" -cp "$deps_cp" launcher/DacapoDirect.java
  "$JDK_BIN/jar" --create --file "$OUT/launcher.jar" -C "$OUT/launcher-classes" .
fi
CP="$OUT/launcher.jar:$deps_cp"
log "JDK: $("$JAVA_BIN" -version 2>&1 | head -1); $NPROC CPUs; dump flags: '$DUMP_FLAGS'"

# Arguments from META-INF/cnf/<benchmark>.cnf; THREADS = CPUs, capped by thread-limit.
bench_args() {  # bench_args BENCHMARK SIZE ARRAY_NAME
  local -n _args=$3
  local d="$DACAPO/dat" sets limit
  case "$1:$2" in
    luindex:small)    _args=(--linedoc "$d/luindex/enwiki-anarchism-abydos.md") ;;
    luindex:default)  _args=(--linedoc "$d/luindex/enwiki-anarchism-abydos.md"
                             "$d/luindex/enwiki-abydos-copleston.md") ;;
    lusearch:small)   sets=8;    limit=8 ;;
    lusearch:default) sets=2048; limit=2048 ;;
    *) fail "unsupported benchmark/size: $1/$2" ;;
  esac
  if [[ "$1" == lusearch ]]; then
    _args=(-index "$d/lusearch/index-default" -queries "$d/lusearch/queries"
           -output "$SCRATCH/lusearch.out" -totalquerysets "$sets" -querySetSize 256
           -threads "$(( NPROC < limit ? NPROC : limit ))")
  fi
}

# Runs one iteration in a fresh JVM; sets WALL_MS and ITER_MS.
run_one() {  # run_one BENCHMARK SIZE ARCHIVE(""=none) [EXTRA_JVM_FLAG...]
  local bm=$1 size=$2 jsa=$3 args=() flags=("${@:4}") s e
  [[ -n "$jsa" ]] && flags+=(-Xshare:on -XX:SharedArchiveFile="$jsa")
  bench_args "$bm" "$size" args
  rm -rf "$SCRATCH"; mkdir -p "$SCRATCH"
  s=$(date +%s%N)
  "$JAVA_BIN" "${flags[@]}" -cp "$CP" DacapoDirect "$bm" "$SCRATCH" "$DACAPO" "${args[@]}" \
    > "$OUT/run.out" 2> "$OUT/run.err" ||
    fail "$bm/$size archive=${jsa:-none} failed — see $OUT/run.err"
  e=$(date +%s%N)
  WALL_MS=$(( (e - s) / 1000000 ))
  ITER_MS=$(sed -n 's/^iteration_ms=//p' "$OUT/run.err")
}

names_only() {  # names_only OUT_LIST IN_LIST... : class names, first-seen order
  grep -hv '^[@#]' "${@:2}" | awk 'NF && !seen[$1]++ { print $1 }' > "$1"
}

dump() {  # dump LIST JSA
  # shellcheck disable=SC2086  # DUMP_FLAGS may be empty or hold several flags
  "$JAVA_BIN" -Xshare:dump $DUMP_FLAGS -XX:SharedClassListFile="$1" \
    -XX:SharedArchiveFile="$2" -cp "$CP" > "${2%.jsa}.dump.log" 2>&1 ||
    fail "dump of $1 failed — see ${2%.jsa}.dump.log"
  log "  $(basename "$2"): $(du -h "$2" | cut -f1), $(wc -l < "$1") names," \
      "$(grep -c 'Preload Warning' "${2%.jsa}.dump.log" || true) not found on the class path"
}

# ── 1. single: record each benchmark once, no archive ───────────────────────
for bm in "${BENCHMARKS[@]}"; do
  raw="$OUT/single-$bm.raw.classlist"
  if [[ ! -s "$raw" ]]; then
    log "Recording $bm ($RECORD_SIZE)"
    run_one "$bm" "$RECORD_SIZE" "" -XX:DumpLoadedClassList="$raw"
  fi
  names_only "$OUT/single-$bm-names.classlist" "$raw"
done

# ── 2. tree: union of Lucene's per-module test-suite lists ──────────────────
tree_in=()
for m in "${TREE_MODULES[@]}"; do
  [[ -s "$LISTS/$m.classlist" ]] || fail "missing $LISTS/$m.classlist (run record-lucene-classlists.sh)"
  tree_in+=("$LISTS/$m.classlist")
done
names_only "$OUT/tree-names.classlist" "${tree_in[@]}"

log "Dumping archives"
for base in tree single-luindex single-lusearch; do
  [[ -f "$OUT/$base-names.jsa" ]] || dump "$OUT/$base-names.classlist" "$OUT/$base-names.jsa"
done

# ── 3. correspondence: which needed classes each archive serves ─────────────
# needed  = classes the workload loads with no archive (hidden classes excluded)
# covered = needed classes served from the archive
# listed  = Lucene classes in the list that exist in DaCapo's jars, i.e. that
#           the archive can hold (Lucene's test classes are not counted)
# AOTClassLinking loads every archived class at startup, so the archive runs
# alone cannot tell needed from unneeded; the no-archive run defines "needed".
for j in "${deps[@]}"; do unzip -Z1 "$j"; done |
  sed -n 's#^\(META-INF/versions/[0-9]*/\)\{0,1\}\(.*\)\.class$#\2#p' | grep -v 'module-info$' |
  tr / . | sort -u > "$OUT/cp-classes.txt"
for size in "${SIZES[@]}"; do
  for bm in "${BENCHMARKS[@]}"; do
    other="$(other_of "$bm")"
    for c in "none|" "single|$OUT/single-$other-names.jsa" "tree|$OUT/tree-names.jsa"; do
      IFS='|' read -r cfg jsa <<< "$c"
      run_one "$bm" "$size" "$jsa" -Xlog:class+load=info:file="$OUT/classload-$size-$bm-$cfg.log"
    done
  done
done
python3 -I - "$OUT" "${SIZES[*]}" <<'EOF'
import csv, re, sys
out, sizes = sys.argv[1], sys.argv[2].split()
other = {"luindex": "lusearch", "lusearch": "luindex"}
cp = set(open(f"{out}/cp-classes.txt").read().split())
line = re.compile(r"\] (\S+) source: (.*)$")

def loaded(path):  # name -> source, hidden classes excluded
    res = {}
    for l in open(path):
        m = line.search(l)
        if m and "/0x" not in m.group(1):
            res[m.group(1)] = m.group(2)
    return res

def listed(path):
    return {n.replace("/", ".") for n in open(path).read().split()
            if n.startswith("org/apache/lucene/")} & cp

luc = lambda names: {n for n in names if n.startswith("org.apache.lucene.")}
pct = lambda a, b: f"{a} ({100 * a / b:.0f}%)" if b else str(a)
rows = []
print(f"\n{'size':<8}{'workload':<10}{'archive':<19}{'Lucene needed':>14}{'covered':>13}"
      f"{'listed':>8}{'listed, unused':>16}{'all needed':>12}{'covered':>13}")
for size in sizes:
    for wl in other:
        base = loaded(f"{out}/classload-{size}-{wl}-none.log")
        need_all, need_luc = set(base), luc(base)
        for cfg, lst in (("none", None), ("single", f"single-{other[wl]}"), ("tree", "tree")):
            got = loaded(f"{out}/classload-{size}-{wl}-{cfg}.log")
            served = {n for n, s in got.items() if "shared objects file" in s}
            lis = listed(f"{out}/{lst}-names.classlist") if lst else set()
            r = dict(size=size, workload=wl, config=cfg, train=other[wl] if cfg == "single" else "",
                     lucene_needed=len(need_luc), lucene_covered=len(need_luc & served),
                     lucene_listed=len(lis), lucene_listed_unused=len(lis - need_luc),
                     all_needed=len(need_all), all_covered=len(need_all & served))
            rows.append(r)
            name = cfg + (f" ({r['train']})" if r["train"] else "")
            print(f"{size:<8}{wl:<10}{name:<19}{r['lucene_needed']:>14}"
                  f"{pct(r['lucene_covered'], r['lucene_needed']):>13}{r['lucene_listed']:>8}"
                  f"{pct(r['lucene_listed_unused'], r['lucene_listed']):>16}{r['all_needed']:>12}"
                  f"{pct(r['all_covered'], r['all_needed']):>13}")
with open(f"{out}/correspondence.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
EOF

# ── 4. timing: interleaved rounds, first round is a discarded warmup ────────
CSV="$OUT/timing.csv"
echo "round,size,workload,config,train,ms,iteration_ms" > "$CSV"
log "Timing: $((RUNS + 1)) rounds x ${#SIZES[@]} sizes x ${#BENCHMARKS[@]} workloads x 3 configs"
for ((r = 0; r <= RUNS; r++)); do
  for size in "${SIZES[@]}"; do
    for bm in "${BENCHMARKS[@]}"; do
      other="$(other_of "$bm")"
      for c in "none||" "single|$other|$OUT/single-$other-names.jsa" "tree||$OUT/tree-names.jsa"; do
        IFS='|' read -r cfg train jsa <<< "$c"
        run_one "$bm" "$size" "$jsa"
        if (( r > 0 )); then echo "$r,$size,$bm,$cfg,$train,$WALL_MS,$ITER_MS" >> "$CSV"; fi
      done
    done
  done
  log "round $r/$RUNS done$( ((r == 0)) && echo ' (warmup, discarded)')"
done

# ── 5. summary in the paper's table format + significance ───────────────────
python3 -I - "$CSV" "$OUT/timing-table.tex" <<'EOF'
import csv, math, statistics as st, sys
rows = list(csv.DictReader(open(sys.argv[1])))
sizes = list(dict.fromkeys(r["size"] for r in rows))
wls = list(dict.fromkeys(r["workload"] for r in rows))

def xs(size, wl, cfg, col):
    return [int(r[col]) for r in rows if (r["size"], r["workload"], r["config"]) == (size, wl, cfg)]

def mwu(a, b):  # two-sided Mann-Whitney U (normal approx., tie-corrected) and Vargha-Delaney A12
    allv = sorted((v, i) for i, v in enumerate(a + b))
    ranks, i = [0.0] * len(allv), 0
    while i < len(allv):
        j = i
        while j + 1 < len(allv) and allv[j + 1][0] == allv[i][0]: j += 1
        for k in range(i, j + 1): ranks[allv[k][1]] = (i + j) / 2 + 1
        i = j + 1
    n1, n2 = len(a), len(b)
    u = sum(ranks[:n1]) - n1 * (n1 + 1) / 2
    ties = {}
    for v, _ in allv: ties[v] = ties.get(v, 0) + 1
    n = n1 + n2
    var = n1 * n2 / 12 * ((n + 1) - sum(t**3 - t for t in ties.values()) / (n * (n - 1)))
    z = (u - n1 * n2 / 2) / math.sqrt(var) if var > 0 else 0.0
    return math.erfc(abs(z) / math.sqrt(2)), u / (n1 * n2)

fmt = lambda v: f"${st.mean(v):.1f} \\pm {st.stdev(v):.1f}$"
bold = lambda v, w: f"\\textbf{{{v:.2f}x}}" if v >= w else f"{v:.2f}x"
ms = lambda v: f"{st.mean(v):8.1f} ± {st.stdev(v):6.1f}"
tex = []
for col, title in (("ms", "whole JVM run (paper metric)"), ("iteration_ms", "benchmark iteration only")):
    print(f"\n=== {title} ===")
    for size in sizes:
        print(f"\n[{size}]\n{'workload':<10}{'no cache':>19}{'single (cross)':>19}{'speedup':>9}"
              f"{'tree':>19}{'speedup':>9}{'tree vs single: p':>20}{'A12':>6}")
        if col == "ms":
            tex.append(f"\\multirow{{{len(wls) + 1}}}{{*}}{{DaCapo ({size})}}")
        sp_s, sp_t = [], []
        for wl in wls:
            no, si, tr = (xs(size, wl, c, col) for c in ("none", "single", "tree"))
            s_s, s_t = st.mean(no) / st.mean(si), st.mean(no) / st.mean(tr)
            sp_s.append(s_s); sp_t.append(s_t)
            p, a12 = mwu(tr, si)  # A12 < 0.5: tree runs tend to be faster than single runs
            print(f"{wl:<10}{ms(no):>19}{ms(si):>19}{s_s:8.2f}x{ms(tr):>19}{s_t:8.2f}x{p:20.2g}{a12:6.2f}"
                  f"   (n={len(no)}/{len(si)}/{len(tr)})")
            if col == "ms":
                tex.append(f"  & {wl} & {fmt(no)} & {fmt(si)} & {bold(s_s, s_t)} & {fmt(tr)} & {bold(s_t, s_s)} \\\\")
        a_s, a_t = st.mean(sp_s), st.mean(sp_t)
        print(f"{'Average':<10}{'':>19}{'':>19}{a_s:8.2f}x{'':>19}{a_t:8.2f}x")
        if col == "ms":
            tex += [f"  & \\textit{{Average}} & & & {bold(a_s, a_t)} & & {bold(a_t, a_s)} \\\\", "\\midrule"]
open(sys.argv[2], "w").write("\n".join(tex) + "\n")
print(f"\nLaTeX rows: {sys.argv[2]}")
EOF
