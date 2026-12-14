#!/bin/bash
# Approach 1: libraries ship class names only. Every "@" line (@cp,
# @lambda-proxy, @lambda-form-invoker) is stripped from the recorded lists
# before the archives are dumped. Timing follows the paper's methodology
# (main.tex, Sec. "Methodology"):
#   - No cache:  each workload, RUNS runs.
#   - Single:    each workload w runs with each of the K-1 archives built from
#                the *other* workloads, RUNS runs each; mean/SD pooled over
#                RUNS x (K-1) runs.
#   - Tree:      each workload, RUNS runs.
#   - Speedup = no-cache mean / config mean, per workload and averaged.
# Rounds are interleaved (every config once per round) after one warmup round.
#
# Inputs: classlist-tree.classlist and single-classlist-<op>.classlist
# (create-classlist-tree.sh, create-single-classlist.sh).
# DUMP_FLAGS="" OUT=names-only-lazy ./names-only-experiment.sh dumps plain CDS.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
source ./classlist-env.sh
export PATH="$(dirname "$JAVA_BIN"):$PATH"

OUT="${OUT:-names-only}"
RUNS="${RUNS:-30}"
JDK21_BIN="${JDK21_BIN:-$HOME/.sdkman/candidates/java/21.0.6-tem/bin/java}"
CP="$(classlist_cp)"
mkdir -p "$OUT" "$TMP"

# ── 1. names-only lists and archives ─────────────────────────────────────────
names_archive() {  # names_archive BASE -> $OUT/BASE-names.jsa
  local base="$1"
  [[ -f "$base.classlist" ]] || fail "missing $base.classlist"
  grep -v '^@' "$base.classlist" > "$OUT/$base-names.classlist"
  [[ -f "$OUT/$base-names.jsa" ]] || dump_archive "$OUT/$base-names.classlist" "$OUT/$base-names.jsa" "$CP"
}
log "Dump flags: '${DUMP_FLAGS}'"
names_archive classlist-tree
for op in "${OPS[@]}"; do names_archive "single-classlist-${op//:/-}"; done

# ── 2. JDK 21 accepts the names-only list ────────────────────────────────────
if [[ -x "$JDK21_BIN" && ! -f "$OUT/jdk21-classlist-tree-names.jsa" ]]; then
  j="$OUT/jdk21-classlist-tree-names"
  "$JDK21_BIN" -Xshare:dump -XX:SharedClassListFile="$OUT/classlist-tree-names.classlist" \
    -XX:SharedArchiveFile="$j.jsa" -cp "$CP" > "$j.dump.log" 2>&1 || fail "JDK 21 dump failed — see $j.dump.log"
  "$JDK21_BIN" -Xshare:on -XX:SharedArchiveFile="$j.jsa" -Xlog:class+load=info:file="$j.classload.log" \
    -cp "$CP" "$MAIN" export:text --input "$PDF" --output "$TMP/j21.txt" >/dev/null
  log "JDK 21 names-only tree: export:text served $(grep -c 'shared objects file' "$j.classload.log")" \
      "/ $(grep -c 'source:' "$j.classload.log") classes from the archive"
fi

# ── 3. timing ────────────────────────────────────────────────────────────────
prepare_inputs "$CP"
run_one() {  # run_one TEST_OP ARCHIVE ("" = no cache)
  local args=() flags=()
  [[ -n "$2" ]] && flags=(-Xshare:on -XX:SharedArchiveFile="$2")
  op_args "$1" args
  java "${flags[@]}" -cp "$CP" "$MAIN" "${args[@]}" >/dev/null 2>"$TMP/err.log" \
    || fail "op=$1 archive=${2:-none} failed — see $TMP/err.log"
}
CSV="$OUT/timing.csv"; echo "round,test_op,config,train_op,ms" > "$CSV"
total=$(( (RUNS + 1) * ${#OPS[@]} * (${#OPS[@]} + 1) ))
log "Timing: $((RUNS + 1)) rounds x ${#OPS[@]} workloads x (no cache + tree + $(( ${#OPS[@]} - 1 )) single) = $total runs"
for ((r = 0; r <= RUNS; r++)); do
  for test in "${OPS[@]}"; do
    cfgs=("none||" "tree||$OUT/classlist-tree-names.jsa")
    for train in "${OPS[@]}"; do
      [[ "$train" == "$test" ]] || cfgs+=("single|$train|$OUT/single-classlist-${train//:/-}-names.jsa")
    done
    for c in "${cfgs[@]}"; do
      IFS='|' read -r cfg train jsa <<< "$c"
      s=$(date +%s%N); run_one "$test" "$jsa"; e=$(date +%s%N)
      if (( r > 0 )); then echo "$r,$test,$cfg,$train,$(( (e - s) / 1000000 ))" >> "$CSV"; fi
    done
  done
  log "round $r/$RUNS done$( ((r == 0)) && echo ' (warmup, discarded)')"
done

# ── 4. summary in the paper's table format + significance ────────────────────
python3 -I - "$CSV" "$OUT/timing-table.tex" <<'EOF'
import csv, math, statistics as st, sys
rows = list(csv.DictReader(open(sys.argv[1])))
ops = list(dict.fromkeys(r["test_op"] for r in rows))
xs = lambda op, cfg: [int(r["ms"]) for r in rows if r["test_op"] == op and r["config"] == cfg]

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
print(f"\n{'workload':<14}{'no cache':>17}{'single (cross)':>20}{'speedup':>9}{'tree':>17}{'speedup':>9}"
      f"{'tree vs single: p':>20}{'A12':>6}")
tex, sp_s, sp_t = [f"\\multirow{{{len(ops) + 1}}}{{*}}{{pdfbox}}"], [], []
for op in ops:
    no, si, tr = xs(op, "none"), xs(op, "single"), xs(op, "tree")
    s_s, s_t = st.mean(no) / st.mean(si), st.mean(no) / st.mean(tr)
    sp_s.append(s_s); sp_t.append(s_t)
    p, a12 = mwu(tr, si)  # A12 < 0.5: tree runs tend to be faster than single runs
    ms = lambda v: f"{st.mean(v):7.1f} ± {st.stdev(v):5.1f}"
    print(f"{op:<14}{ms(no):>17}{ms(si):>20}{s_s:8.2f}x{ms(tr):>17}{s_t:8.2f}x{p:20.2g}{a12:6.2f}"
          f"   (n={len(no)}/{len(si)}/{len(tr)})")
    b = lambda v, w: f"\\textbf{{{v:.2f}x}}" if v >= w else f"{v:.2f}x"
    tex.append(f"  & {op} & {fmt(no)} & {fmt(si)} & {b(s_s, s_t)} & {fmt(tr)} & {b(s_t, s_s)} \\\\")
a_s, a_t = st.mean(sp_s), st.mean(sp_t)
print(f"{'Average':<14}{'':>17}{'':>20}{a_s:8.2f}x{'':>17}{a_t:8.2f}x")
b = lambda v, w: f"\\textbf{{{v:.2f}x}}" if v >= w else f"{v:.2f}x"
tex += [f"  & \\textit{{Average}} & & & {b(a_s, a_t)} & & {b(a_t, a_s)} \\\\", "\\midrule"]
open(sys.argv[2], "w").write("\n".join(tex) + "\n")
print(f"\nLaTeX rows: {sys.argv[2]}")
EOF
