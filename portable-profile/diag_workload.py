"""Where one workload size (SIZE) of an experiment spends its JIT effort, per time_workload.py config: wall and CPU
time, compile time and methods per tier (-XX:+CITime), and uncommon traps by reason
(-Xlog:deoptimization=debug). Each config runs REPS times; the table shows medians.
C2LOG=1 also logs each C2 compile (-XX:+LogCompilation, ~30% slower runs; JFR would load jdk.jfr, which the
AOT cache rejects): mean time and inlined bytes per C2 compile, and per-method C2 time against the first config.
Usage: SIZE=default C2LOG=1 python3 diag_workload.py EXPERIMENT_DIR none base-jsa base-profile-jsa
EXPERIMENT_DIR/workload.sh args SIZE gives the run's arguments, as for time_workload.py."""
import os
import re
import resource
import statistics as st
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
JAVA = os.environ.get("JAVA") or str(Path(os.environ["JAVA_HOME"]) / "bin/java")
SIZE = os.environ.get("SIZE", "default")
REPS = int(os.environ.get("REPS", "3"))
C2LOG = os.environ.get("C2LOG") == "1"
APP = subprocess.run(["bash", ROOT / "workload.sh", "args", SIZE], capture_output=True, text=True, check=True).stdout.splitlines()
OUT = ROOT / "out"
# "  C2 {speed: ...; standard:  0.076 s, 5159 bytes, 34 methods; osr:  0.000 s, 0 bytes, 0 methods; ...}"
# The JVM prints decimals in the locale: "0,076" on a Swedish laptop.
TIER = re.compile(r"^[ \t]+(C1|C2|Tier\d) \{.*standard:\s*([\d.,]+) s, \d+ bytes, (\d+) methods; osr:\s*([\d.,]+) s, \d+ bytes, (\d+) methods", re.M)
# "... trap_bci=1 unstable_if reinterpret pc=..."
TRAP = re.compile(r"trap_bci=\d+ (?:osr_bci=\d+ )?(\S+) \S+ pc=")
# "<task compile_id='1156' compile_kind='osr' method='a.b.C m ()V' ... stamp='0,868'>"
# C1 tasks carry level='1'..'3'; C2 tasks have no level.
TASK = re.compile(r"^<task (?=.*method='([^']+)')(?=.*stamp='([\d.,]+)')(.*)")
# "<task_done success='1' nmsize='1568' ... inlined_bytes='72' stamp='0,868'/>"; inlined_bytes is absent when 0
DONE = re.compile(r"^<task_done (?=.*stamp='([\d.,]+)')(?:.*inlined_bytes='(\d+)')?")
JSAS = {"base-jsa": "base.jsa", "base-profile-jsa": "base-profile.jsa",
        "test-jsa": "test.jsa", "test-profile-jsa": "test-profile.jsa"}  # as in time_workload.py
JSAS |= {f"{a.stem}-jsa": a.name for a in (ROOT / "profiles").glob("cross-*.jsa")}
COLS = ["wall", "cpu", "C1 s", "C2 s", "Tier1 std", "Tier2 std", "Tier3 std", "Tier4 std", "Tier3 osr", "Tier4 osr", "traps"]
C2COLS = ["C2 ms/std", "C2 ms/osr", "C2 inl/std"]
DECIMALS = {"wall": 2, "cpu": 2, "C1 s": 2, "C2 s": 2, "C2 ms/std": 1, "C2 ms/osr": 1}


def archive(config):
    """The AOTCache flags of a time_workload.py config."""
    return [] if config == "none" else ["-XX:AOTMode=on", f"-XX:AOTCache={ROOT / 'profiles' / JSAS[config]}"]


def c2_compiles(log):
    """C2 compiles in a LogCompilation file as (method, seconds, inlined bytes); OSR methods end in %."""
    compiles, task = [], None
    for line in log.open(errors="replace"):
        if m := TASK.match(line):
            method, stamp, attrs = m.groups()
            cls, name, desc = method.split(" ")
            c2 = "level='" not in attrs
            task = (f"{cls}.{name}{desc}" + ("%" if "compile_kind='osr'" in attrs else ""), float(stamp.replace(",", "."))) if c2 else None
        elif task and (m := DONE.match(line)):
            compiles.append((task[0], float(m.group(1).replace(",", ".")) - task[1], int(m.group(2) or 0)))
            task = None
    return compiles


def run(config, rep):
    """One run's numbers; the raw CITime output, trap log and compilation log stay in out/."""
    deopt = OUT / f"diag-{SIZE}-{config}-{rep}.deopt.log"
    log = OUT / f"diag-{SIZE}-{config}-{rep}.compilation.xml"
    flags = [*archive(config), "-XX:+CITime", f"-Xlog:deoptimization=debug:file={deopt}"]
    if C2LOG:
        flags += ["-XX:+UnlockDiagnosticVMOptions", "-XX:+LogCompilation", f"-XX:LogFile={log}"]
    r0, t0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.perf_counter()
    r = subprocess.run([JAVA, *flags, *APP], capture_output=True, text=True, cwd=ROOT)
    wall, r1 = time.perf_counter() - t0, resource.getrusage(resource.RUSAGE_CHILDREN)
    if r.returncode != 0:
        raise SystemExit(f"{config} failed:\n{r.stderr}{r.stdout[-2000:]}")
    (OUT / f"diag-{SIZE}-{config}-{rep}.citime.txt").write_text(r.stdout)
    n = {"wall": wall, "cpu": r1.ru_utime - r0.ru_utime + r1.ru_stime - r0.ru_stime}
    for name, std_s, std_n, osr_s, osr_n in TIER.findall(r.stdout):
        n[f"{name} s"] = float(std_s.replace(",", ".")) + float(osr_s.replace(",", "."))
        n[f"{name} std"], n[f"{name} osr"] = int(std_n), int(osr_n)
    traps = Counter(TRAP.findall(deopt.read_text()))
    n["traps"] = sum(traps.values())
    c2 = c2_compiles(log) if C2LOG else []
    std, osr = [c for c in c2 if not c[0].endswith("%")], [c for c in c2 if c[0].endswith("%")]
    n["C2 ms/std"] = 1000 * st.mean(c[1] for c in std) if std else 0
    n["C2 ms/osr"] = 1000 * st.mean(c[1] for c in osr) if osr else 0
    n["C2 inl/std"] = st.mean(c[2] for c in std) if std else 0
    return n, traps, c2


def short(method):
    """Method without its descriptor."""
    return method.split("(")[0] + ("%" if method.endswith("%") else "")


OUT.mkdir(exist_ok=True)
cols = COLS + (C2COLS if C2LOG else [])
print(f"{ROOT.name} {SIZE}, median of {REPS} runs; compile seconds are compiler-thread time; std/osr = methods compiled")
if C2LOG:
    print("C2 ms = mean time per C2 compile; C2 inl = mean inlined bytecode bytes per standard C2 compile")
print(f"{'config':24}" + "".join(f"{c:>11}" for c in cols) + "  top trap reasons (all runs)")
per_method = {}  # config -> method -> [seconds, compiles, inlined bytes] summed over runs
for config in sys.argv[2:]:
    runs, traps, methods = [], Counter(), {}
    for rep in range(REPS):
        n, t, c2 = run(config, rep)
        runs.append(n)
        traps += t
        for name, secs, inl in c2:
            acc = methods.setdefault(name, [0.0, 0, 0])
            acc[0], acc[1], acc[2] = acc[0] + secs, acc[1] + 1, acc[2] + inl
    per_method[config] = methods
    row = "".join(f"{st.median(r.get(c, 0) for r in runs):>11.{DECIMALS.get(c, 0)}f}" for c in cols)
    print(f"{config:24}{row}  " + ", ".join(f"{k}:{v}" for k, v in traps.most_common(4)), flush=True)

base = sys.argv[2]
for config in sys.argv[3:] if C2LOG else []:
    a, b = per_method[base], per_method[config]
    both = a.keys() & b.keys()
    secs = lambda d, keys: sum(d[k][0] for k in keys) / REPS
    inl = lambda d, keys: sum(d[k][2] for k in keys) / max(1, sum(d[k][1] for k in keys))
    print(f"\nC2 seconds per run, {config} vs {base} (% = OSR):")
    print(f"  C2-compiled in both: {secs(a, both):.2f} -> {secs(b, both):.2f} s over {len(both)} methods; "
          f"inlined bytes per compile {inl(a, both):.0f} -> {inl(b, both):.0f}")
    print(f"  only in {config}: {secs(b, b.keys() - both):.2f} s over {len(b.keys() - both)} methods; "
          f"only in {base}: {secs(a, a.keys() - both):.2f} s over {len(a.keys() - both)} methods")
    print("  largest increases among methods in both:")
    for k in sorted(both, key=lambda k: a[k][0] - b[k][0])[:5]:
        print(f"    {1000 * (b[k][0] - a[k][0]) / REPS:+8.0f} ms  {short(k)}  ({1000 * a[k][0] / REPS:.0f} -> {1000 * b[k][0] / REPS:.0f} ms, "
              f"compiles {a[k][1] / REPS:.1f} -> {b[k][1] / REPS:.1f}, inlined {a[k][2] / max(1, a[k][1]):.0f} -> {b[k][2] / max(1, b[k][1]):.0f} B)")
