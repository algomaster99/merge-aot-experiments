"""How much of a fresh zxing run (SIZE, no profile) is JIT warm-up?

1. Repeat.java runs the workload ITERATIONS times in one JVM: the first iteration minus a
   steady-state iteration is everything a fresh JVM pays (class loading, interpreting, C1 code).
2. perf samples one fresh run, as time_zxing.py runs it, and splits the CPU time of each thread
   group into interpreter, C1 code (tiers 1-3), C2 code (tier 4), JVM runtime (libjvm: class
   loading, linking, runtime calls), other native code and kernel."""
import os
import re
import statistics as st
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JDK = Path.home() / ".sdkman/candidates/java/jdk-25+aot-portable"
JAR = ROOT / "zxing/javase/target/javase-3.5.2-jar-with-dependencies.jar"
SIZE = os.environ.get("SIZE", "small")
DATA = {"small": ROOT / "dat/zxing/benchmark", "default": ROOT / "dat/zxing"}[SIZE]
ARGS = ["--recursive", "--brief", "--try_harder", str(DATA)]
ITERATIONS = int(os.environ.get("ITERATIONS", "20" if SIZE == "small" else "6"))
# PROFILE (a file in profiles/, e.g. merged-zxing.profile) runs both parts as time_zxing.py runs it.
PROFILE = os.environ.get("PROFILE")
FLAGS = [f"-XX:PortableProfile={ROOT / 'profiles' / PROFILE}", "-XX:PortableProfileNotifyFreqLog=7"] if PROFILE else []
HZ = 4000  # perf samples per CPU-second of each thread
TMP = Path(tempfile.mkdtemp(prefix="warmup-"))

# 1. Iterations in one JVM.
subprocess.run([JDK / "bin/javac", "-d", TMP, "-cp", JAR, ROOT / "Repeat.java"], check=True)
out = subprocess.run([JDK / "bin/java", *FLAGS, "-cp", f"{TMP}:{JAR}", "Repeat", str(ITERATIONS), *ARGS],
                     capture_output=True, text=True, check=True).stdout
its = [int(v) for v in re.findall(r"iteration_ms=(\d+)", out)]
steady = st.median(its[len(its) // 2:])
print(f"{SIZE}: iterations (ms) {its}")
print(f"first {its[0]} ms, steady state {steady:.0f} ms (median of the second half): "
      f"{its[0] - steady:.0f} ms ({(its[0] - steady) / its[0]:.0%}) of the first iteration is warm-up\n")

# 2. perf profile of one fresh run. DumpPerfMapAtExit names JIT code for perf; PrintCodeCache gives
# the code heaps' bounds: profiled nmethods hold tiers 2-3, non-profiled tiers 1 and 4.
jit_log, data = TMP / "jit.log", TMP / "perf.data"
run = subprocess.run(["perf", "record", "-q", "-e", "task-clock", "-F", str(HZ), "-o", data, "--",
                      JDK / "bin/java", "-XX:+UnlockDiagnosticVMOptions", "-XX:+DumpPerfMapAtExit",
                      "-XX:+PrintCodeCache", f"-Xlog:jit+compilation=debug:file={jit_log}", *FLAGS, "-jar", JAR, *ARGS],
                     capture_output=True, text=True, check=True).stdout
heaps = {name: (int(lo, 16), int(hi, 16)) for name, lo, hi in
         re.findall(r"CodeHeap '([\w -]+)'.*\n bounds \[(0x\w+), \w+, (0x\w+)\]", run)}
# Methods (class::name) that got C2 code; other non-profiled code is tier 1 (trivial methods).
log = jit_log.read_text()
c2 = set(re.findall(r"\]\s+\d+\s+[%sb!n]*\s*4\s+(\S+::\S+)", log))
print("compilations per tier:", dict(sorted(Counter(re.findall(r"\]\s+\d+\s+[%sb!n]*\s*(\d)\s+\S+::", log)).items())))

def code(ip, sym):
    """Category of a sample in the code cache, or None outside it."""
    inside = lambda h: heaps[h][0] <= ip < heaps[h][1]
    if inside("non-nmethods"):
        return "interpreter" if sym == "Interpreter" else "stubs"
    if inside("profiled nmethods"):
        return "C1 tier 2-3"
    if inside("non-profiled nmethods"):  # perf map: "ret pkg.Class.name(args)" -> "pkg.Class::name"
        name = re.sub(r"\.([\w<>$]+)$", r"::\1", sym.split("(")[0].split(" ")[-1])
        return "C2 tier 4" if name in c2 else "C1 tier 1"
    return None

def group(comm):
    if comm == "java" or comm.startswith("pool-"):
        return "app threads"  # main and decode worker threads
    for prefix, g in (("C1 Comp", "C1 compiler"), ("C2 Comp", "C2 compiler"), ("GC ", "GC"), ("G1 ", "GC")):
        if comm.startswith(prefix):
            return g
    return "other JVM threads"

script = subprocess.run(["perf", "script", "-i", data, "-F", "comm,tid,time,ip,sym,dso"],
                        capture_output=True, text=True, check=True).stdout
line = re.compile(r"^\s*(.+?)\s+\d+\s+([\d.]+):\s+([0-9a-f]+)\s+(.*?)\s+\((.*)\)$")
samples, timeline, t0 = defaultdict(Counter), defaultdict(Counter), None
for m in map(line.match, script.splitlines()):
    if not m:
        continue
    comm, t, ip, sym, dso = m.group(1), float(m.group(2)), int(m.group(3), 16), m.group(4), m.group(5)
    t0 = t0 or t
    cat = code(ip, sym) or ("JVM runtime" if dso.endswith("libjvm.so") else
                            "kernel" if "kernel" in dso else "native")
    samples[group(comm)][cat] += 1
    if group(comm) == "app threads":
        timeline[int((t - t0) * 10)][cat] += 1  # 100 ms buckets

cats = ["interpreter", "C1 tier 1", "C1 tier 2-3", "C2 tier 4", "stubs", "JVM runtime", "native", "kernel"]
print(f"CPU seconds of one fresh {SIZE} run by thread group (perf, {HZ} samples/s):")
print(f"{'':18}{'total':>7}" + "".join(f"{c:>13}" for c in cats))
for g, cnt in sorted(samples.items(), key=lambda kv: -sum(kv[1].values())):
    total = sum(cnt.values())
    print(f"{g:18}{total / HZ:7.2f}" + "".join(f"{cnt[c] / HZ:7.2f} {cnt[c] / total:4.0%}" for c in cats))
print("\napp threads over time (share of their CPU time in each 100 ms of the run):")
for b in sorted(timeline):
    cnt, total = timeline[b], sum(timeline[b].values())
    print(f"{b / 10:4.1f}s {total / HZ:5.2f} CPU-s " + " ".join(f"{c} {cnt[c] / total:3.0%}" for c in cats if cnt[c]))
