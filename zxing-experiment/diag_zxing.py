"""Where a DaCapo zxing workload (SIZE) spends its JIT effort, per time_zxing.py config: wall and CPU
time, compile time and methods per tier (-XX:+CITime), and uncommon traps by reason
(-Xlog:deoptimization=debug). Each config runs REPS times; the table shows medians.
Usage: SIZE=default python3 diag_zxing.py none profile-jsa abl-no-receivers"""
import os
import re
import resource
import statistics as st
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JAVA = Path.home() / ".sdkman/candidates/java/jdk-25+aot-portable/bin/java"
JAR = ROOT / "zxing/javase/target/javase-3.5.2-jar-with-dependencies.jar"
SIZES = {"small": ROOT / "dat/zxing/benchmark", "default": ROOT / "dat/zxing"}
SIZE = os.environ.get("SIZE", "default")
REPS = int(os.environ.get("REPS", "3"))
APP = ["-jar", str(JAR), "--recursive", "--brief", "--try_harder", str(SIZES[SIZE])]
OUT = ROOT / "out"
# "  C2 {speed: ...; standard:  0.076 s, 5159 bytes, 34 methods; osr:  0.000 s, 0 bytes, 0 methods; ...}"
# The JVM prints decimals in the locale: "0,076" on a Swedish laptop.
TIER = re.compile(r"^[ \t]+(C1|C2|Tier\d) \{.*standard:\s*([\d.,]+) s, \d+ bytes, (\d+) methods; osr:\s*([\d.,]+) s, \d+ bytes, (\d+) methods", re.M)
# "... trap_bci=1 unstable_if reinterpret pc=..."
TRAP = re.compile(r"trap_bci=\d+ (?:osr_bci=\d+ )?(\S+) \S+ pc=")


def archive(config):
    """The AOTCache flags of a time_zxing.py config, e.g. abl-minimal -> profiles/ablation/minimal.jsa."""
    if config == "none":
        return []
    jsa = "portable-profile.jsa" if config == "profile-jsa" else f"ablation/{config.removeprefix('abl-')}.jsa"
    return ["-XX:AOTMode=on", f"-XX:AOTCache={ROOT / 'profiles' / jsa}"]


def run(config, rep):
    """One run's numbers; the raw CITime output and trap log stay in out/."""
    deopt = OUT / f"diag-{SIZE}-{config}-{rep}.deopt.log"
    flags = [*archive(config), "-XX:+CITime", f"-Xlog:deoptimization=debug:file={deopt}"]
    r0, t0 = resource.getrusage(resource.RUSAGE_CHILDREN), time.perf_counter()
    r = subprocess.run([JAVA, *flags, *APP], capture_output=True, text=True)
    wall, r1 = time.perf_counter() - t0, resource.getrusage(resource.RUSAGE_CHILDREN)
    if r.returncode != 0:
        raise SystemExit(f"{config} failed:\n{r.stderr}")
    (OUT / f"diag-{SIZE}-{config}-{rep}.citime.txt").write_text(r.stdout)
    n = {"wall": wall, "cpu": r1.ru_utime - r0.ru_utime + r1.ru_stime - r0.ru_stime}
    for name, std_s, std_n, osr_s, osr_n in TIER.findall(r.stdout):
        n[f"{name} s"] = float(std_s.replace(",", ".")) + float(osr_s.replace(",", "."))
        n[f"{name} std"], n[f"{name} osr"] = int(std_n), int(osr_n)
    traps = Counter(TRAP.findall(deopt.read_text()))
    n["traps"] = sum(traps.values())
    return n, traps


OUT.mkdir(exist_ok=True)
COLS = ["wall", "cpu", "C1 s", "C2 s", "Tier1 std", "Tier2 std", "Tier3 std", "Tier4 std", "Tier3 osr", "Tier4 osr", "traps"]
print(f"zxing {SIZE}, median of {REPS} runs; compile seconds are compiler-thread time; std/osr = methods compiled")
print(f"{'config':24}" + "".join(f"{c:>10}" for c in COLS) + "  top trap reasons (all runs)")
for config in sys.argv[1:]:
    runs, traps = [], Counter()
    for rep in range(REPS):
        n, t = run(config, rep)
        runs.append(n)
        traps += t
    row = "".join(f"{st.median(r.get(c, 0) for r in runs):>10.2f}" if c in ("wall", "cpu", "C1 s", "C2 s")
                  else f"{st.median(r.get(c, 0) for r in runs):>10.0f}" for c in COLS)
    print(f"{config:24}{row}  " + ", ".join(f"{k}:{v}" for k, v in traps.most_common(4)), flush=True)
