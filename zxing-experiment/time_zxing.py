"""Time a DaCapo zxing workload (SIZE) with the JDK's default CDS archive, with an AppCDS archive of the
classes the small workload loaded (base-jsa), and with the JSA created from the merged portable test
profile (profile-jsa).
Each run is a fresh JVM, like `time java ...`; the configurations run in random
order each round because the laptop throttles."""
import fnmatch
import os
import random
import resource
import statistics as st
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JAVA = Path.home() / ".sdkman/candidates/java/jdk-25+aot-portable/bin/java"
JAR = ROOT / "zxing/javase/target/javase-3.5.2-jar-with-dependencies.jar"  # built as DaCapo does
# Sizes from DaCapo's zxing.cnf (zxing has no large size).
SIZES = {"small": ROOT / "dat/zxing/benchmark", "default": ROOT / "dat/zxing"}
SIZE = os.environ.get("SIZE", "default")  # the CI workflow sets SIZE and ROUNDS
# DaCapo's harness (org.dacapo.harness.Zxing) only calls CommandLineRunner.main with these arguments.
APP = ["-jar", str(JAR), "--recursive", "--brief", "--try_harder", str(SIZES[SIZE])]
# Archives, created with the same command apart from what lists the classes:
#   base.jsa              java -Xshare:dump -XX:+AOTClassLinking -XX:SharedClassListFile=profiles/small.classlist
#                              -XX:SharedArchiveFile=profiles/base.jsa -cp <JAR>
#                         where the class list is from one run of small: java -XX:DumpLoadedClassList=profiles/small.classlist <APP>
#   portable-profile.jsa  java -Xshare:dump -XX:+AOTClassLinking -XX:PortableProfile=profiles/merged-zxing.profile
#                              -XX:SharedArchiveFile=profiles/portable-profile.jsa -cp <JAR>
#   ablation/<v>.jsa      as portable-profile.jsa, from profiles/ablation/<v>.profile (ablate_profile.py)
# Both run with AOTCache, which replays training data if the archive has any; AOTMode=on fails the run
# if the archive cannot be used. Each config runs only if its archive exists.
JSA = lambda name: ["-XX:AOTMode=on", f"-XX:AOTCache={ROOT / 'profiles' / name}"]
CONFIGS = {"none": []}
CONFIGS |= {c: JSA(a) for c, a in {"base-jsa": "base.jsa", "profile-jsa": "portable-profile.jsa"}.items()
            if (ROOT / "profiles" / a).exists()}
# profile-jsa with the standard tier 2 -> 3 thresholds for trained methods instead of 250x them
if "profile-jsa" in CONFIGS:
    CONFIGS["profile-jsa-t2"] = [*CONFIGS["profile-jsa"], "-XX:+UnlockDiagnosticVMOptions", "-XX:Tier2ProfileDelayFactor=1"]
# Leave-one-out profiles (plan step 1b), e.g. abl-no-traps
CONFIGS |= {f"abl-{a.stem}": JSA(f"ablation/{a.name}") for a in sorted((ROOT / "profiles" / "ablation").glob("*.jsa"))}
# ONLY: comma-separated config names or globs to run, e.g. ONLY='none,profile-jsa,abl-*'
if os.environ.get("ONLY"):
    CONFIGS = {c: f for c, f in CONFIGS.items() if any(fnmatch.fnmatch(c, g) for g in os.environ["ONLY"].split(","))}
ROUNDS = int(os.environ.get("ROUNDS", "30"))
assert JAR.exists(), f"{JAR} is missing: build it as in .github/workflows/zxing-portable-profile.yml"
CSV = ROOT / "out" / f"timing-{SIZE}.csv"  # every run, warm-up included


def run(flags):
    """Returns wall seconds, user+sys CPU seconds, and stdout of one JVM run."""
    r0, t0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.perf_counter()
    r = subprocess.run([JAVA, *flags, *APP], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"java {' '.join(flags)} failed:\n{r.stderr}")
    out = r.stdout
    t, r1 = time.perf_counter() - t0, resource.getrusage(resource.RUSAGE_CHILDREN)
    return t, r1.ru_utime - r0.ru_utime + r1.ru_stime - r0.ru_stime, out


results, outputs, rows = {c: [] for c in CONFIGS}, set(), ["round,config,real_s,cpu_s"]
for rnd in range(ROUNDS + 1):  # round 0 warms the page cache and is discarded
    for c in random.sample(list(CONFIGS), len(CONFIGS)):
        real, cpu, out = run(CONFIGS[c])
        outputs.add("".join(sorted(out.splitlines(True))))  # decode threads print in any order
        print(f"round {rnd:2} {c:14} real {real:.3f}s  user+sys {cpu:.3f}s{'  (warm-up, discarded)' if not rnd else ''}", flush=True)
        rows.append(f"{rnd},{c},{real:.4f},{cpu:.4f}")
        if rnd:
            results[c].append((real, cpu))
CSV.parent.mkdir(exist_ok=True)
CSV.write_text("\n".join(rows) + "\n")
assert len(outputs) == 1, "configurations decoded different results"

for c, rs in results.items():
    real, cpu = zip(*rs)
    print(f"{c:14} real {st.mean(real):.3f}s ± {st.stdev(real) if len(real) > 1 else 0:.3f}  median {st.median(real):.3f}s  "
          f"user+sys {st.mean(cpu):.3f}s  (n={len(rs)})")
mean_real = {c: st.mean(r for r, _ in rs) for c, rs in results.items()}
for c in CONFIGS:
    if c != "none" and "none" in CONFIGS:
        print(f"speedup {c:14} (mean real, none / {c}): {mean_real['none'] / mean_real[c]:.3f}x")


def paired(c, ref):
    """Per-round wall-time ratios ref / c (above 1: c faster) and a two-sided Wilcoxon signed-rank test."""
    a, b = [r for r, _ in results[ref]], [r for r, _ in results[c]]
    ratios = [x / y for x, y in zip(a, b)]
    try:
        from scipy.stats import wilcoxon
        p = f"{wilcoxon(a, b).pvalue:.3f}"
    except ImportError:
        p = "n/a (no scipy)"
    print(f"paired {c:16} vs {ref:12} median {st.median(ratios):.3f}x  faster in {sum(r > 1 for r in ratios)}/{len(ratios)} rounds  "
          f"Wilcoxon p={p}")


if ROUNDS > 1:
    for c in CONFIGS:
        for ref in ("none", "profile-jsa") if c.startswith("abl-") else ("none",):
            if ref in CONFIGS and ref != c:
                paired(c, ref)
