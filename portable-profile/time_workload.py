"""Time one workload size (SIZE) of an experiment with no archive (none), with an AppCDS archive of the classes the
project's tests loaded (test-jsa), and with the same archive plus the tests' profile as training data
(test-profile-jsa).
Each run is a fresh JVM, like `time java ...`; the configurations run in random order each round.

Usage: SIZE=small ROUNDS=30 python3 time_workload.py EXPERIMENT_DIR
EXPERIMENT_DIR/workload.sh args SIZE prints the arguments of one run, one per line (class path, main class, its
arguments); runs start in EXPERIMENT_DIR. Archives are read from EXPERIMENT_DIR/profiles, created as in
.github/workflows/portable-profile.yml:
  test.jsa          java -Xshare:dump -XX:+AOTClassLinking -XX:SharedClassListFile=<tests' list, merge_classlists.py>
                         -XX:SharedArchiveFile=profiles/test.jsa -cp <workload.sh classpath>
  test-profile.jsa  the same, plus -XX:PortableProfile=<the tests' profile, merge_profiles.py>
Both run with AOTCache, which replays training data if the archive has any; AOTMode=on fails the run if the
archive cannot be used. Each config runs only if its archive exists. ONLY: comma-separated config names or globs.
JVM_FLAGS: extra JVM flags of every run in all configs, e.g. -XX:-BackgroundCompilation.
JAVA: the java binary (default $JAVA_HOME/bin/java)."""
import fnmatch
import os
import random
import resource
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
JAVA = os.environ.get("JAVA") or str(Path(os.environ["JAVA_HOME"]) / "bin/java")
SIZE = os.environ.get("SIZE", "default")
ROUNDS = int(os.environ.get("ROUNDS", "30"))
JVM_FLAGS = os.environ.get("JVM_FLAGS", "").split()
APP = subprocess.run(["bash", ROOT / "workload.sh", "args", SIZE], capture_output=True, text=True, check=True).stdout.splitlines()
JSA = lambda name: ["-XX:AOTMode=on", f"-XX:AOTCache={ROOT / 'profiles' / name}"]
ARCHIVES = {"test-jsa": "test.jsa", "test-profile-jsa": "test-profile.jsa",
            "test-jsa-again": "test-again.jsa"}  # optional copy of test.jsa: how much equal configurations differ
CONFIGS = {"none": []} | {c: JSA(a) for c, a in ARCHIVES.items() if (ROOT / "profiles" / a).exists()}
if os.environ.get("ONLY"):
    CONFIGS = {c: f for c, f in CONFIGS.items() if any(fnmatch.fnmatch(c, g) for g in os.environ["ONLY"].split(","))}
CSV = ROOT / "out" / f"timing-{SIZE}.csv"  # every run, warm-up included


def run(flags):
    """Returns wall seconds, user+sys CPU seconds, and stdout of one JVM run."""
    r0, t0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.perf_counter()
    r = subprocess.run([JAVA, *JVM_FLAGS, *flags, *APP], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(f"java {' '.join(flags)} failed:\n{r.stderr[-4000:]}")
    t, r1 = time.perf_counter() - t0, resource.getrusage(resource.RUSAGE_CHILDREN)
    return t, r1.ru_utime - r0.ru_utime + r1.ru_stime - r0.ru_stime, r.stdout


results, outputs, rows = {c: [] for c in CONFIGS}, set(), ["round,config,real_s,cpu_s"]
for rnd in range(ROUNDS + 1):  # round 0 warms the page cache and is discarded
    for c in random.sample(list(CONFIGS), len(CONFIGS)):
        real, cpu, out = run(CONFIGS[c])
        outputs.add("".join(sorted(out.splitlines(True))))  # worker threads may print in any order
        print(f"round {rnd:2} {c:16} real {real:.3f}s  user+sys {cpu:.3f}s{'  (warm-up, discarded)' if not rnd else ''}", flush=True)
        rows.append(f"{rnd},{c},{real:.4f},{cpu:.4f}")
        if rnd:
            results[c].append((real, cpu))
CSV.parent.mkdir(exist_ok=True)
CSV.write_text("\n".join(rows) + "\n")
assert len(outputs) == 1, "configurations printed different results"

for c, rs in results.items():
    real, cpu = zip(*rs)
    print(f"{c:16} real {st.mean(real):.3f}s ± {st.stdev(real) if len(real) > 1 else 0:.3f}  median {st.median(real):.3f}s  "
          f"user+sys {st.mean(cpu):.3f}s  (n={len(rs)})")
mean_real = {c: st.mean(r for r, _ in rs) for c, rs in results.items()}
# (config, reference) pairs: each archive against none, and the profile's effect
PAIRS = [(c, "none") for c in CONFIGS if c != "none" and "none" in CONFIGS]
PAIRS += [("test-profile-jsa", "test-jsa")] if {"test-profile-jsa", "test-jsa"} <= CONFIGS.keys() else []
PAIRS += [("test-jsa-again", "test-jsa")] if {"test-jsa-again", "test-jsa"} <= CONFIGS.keys() else []
for c, ref in PAIRS:
    print(f"speedup {c:16} vs {ref:8} (mean real, {ref} / {c}): {mean_real[ref] / mean_real[c]:.3f}x")


def paired(c, ref):
    """Per-round wall-time ratios ref / c (above 1: c faster) and a two-sided Wilcoxon signed-rank test."""
    a, b = [r for r, _ in results[ref]], [r for r, _ in results[c]]
    ratios = [x / y for x, y in zip(a, b)]
    try:
        from scipy.stats import wilcoxon
        p = f"{wilcoxon(a, b).pvalue:.3f}"
    except ImportError:
        p = "n/a (no scipy)"
    print(f"paired  {c:16} vs {ref:8} median {st.median(ratios):.3f}x  faster in {sum(r > 1 for r in ratios)}/{len(ratios)} rounds  "
          f"Wilcoxon p={p}")


if ROUNDS > 1:
    for c, ref in PAIRS:
        paired(c, ref)
