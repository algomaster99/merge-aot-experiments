"""Combine the repeats of one project's timing jobs. Each repeat is a job of its own: a new build, new archives, usually
another machine. The tests' class list and profile are the same in all.

Usage: python3 combine_repeats.py NAME DIR   (needs scipy)
DIR holds one directory per job, NAME-SIZE-rN, each with out/timing-SIZE.csv from time_workload.py.
Per size and pair: every job's speedup (mean of the reference / mean of the config, warm-up round left out), their
geometric mean, and its 95% confidence interval over the jobs (Student's t on the log speedups). A pair differs if the
interval leaves out 1. With 3 jobs the interval is wide, so a small real difference can show as "no".
"rounds won" counts, over all jobs, the rounds in which the config was faster than the reference."""
import csv
import math
import re
import statistics as st
import sys
from pathlib import Path

from scipy.stats import t as student

name, root = sys.argv[1], Path(sys.argv[2])
PAIRS = [("test-jsa", "none"), ("test-profile-jsa", "none"), ("test-profile-jsa", "test-jsa")]
sizes = {}  # size -> {repeat: {config: mean seconds}}
rounds = {}  # size -> {repeat: {config: [seconds per round]}}
for d in root.iterdir():
    if not (m := re.fullmatch(rf"{re.escape(name)}-(\w+)-r(\d+)", d.name)):
        continue
    size, repeat = m[1], int(m[2])
    path = d / "out" / f"timing-{size}.csv"
    if not path.exists():
        print(f"- {d.name}: no timings, the job failed")
        continue
    times = {}
    for row in csv.DictReader(path.open()):
        if row["round"] != "0":
            times.setdefault(row["config"], []).append(float(row["real_s"]))
    sizes.setdefault(size, {})[repeat] = {c: st.mean(ts) for c, ts in times.items()}
    rounds.setdefault(size, {})[repeat] = times
if not sizes:
    raise SystemExit(f"no timings of {name} in {root}")


def interval(speedups):
    """Geometric mean of the jobs' speedups and its 95% confidence interval."""
    logs = [math.log(s) for s in speedups]
    mean = st.mean(logs)
    if len(logs) < 2:
        return math.exp(mean), 0.0, math.inf
    half = student.ppf(0.975, len(logs) - 1) * st.stdev(logs) / math.sqrt(len(logs))
    return math.exp(mean), math.exp(mean - half), math.exp(mean + half)


for size, jobs in sorted(sizes.items(), key=lambda kv: ["small", "default", "large"].index(kv[0]) if kv[0] in ("small", "default", "large") else 9):
    order = sorted(jobs)
    print(f"\n### {name} {size}, {len(jobs)} jobs\n")
    print("| speedup | " + " | ".join(f"job {r}" for r in order) + " | mean | 95% interval | differs | rounds won |")
    print("|---|" + "---|" * (len(order) + 4))
    for config, ref in PAIRS:
        if not all({config, ref} <= jobs[r].keys() for r in order):
            continue
        speedups = [jobs[r][ref] / jobs[r][config] for r in order]
        mean, low, high = interval(speedups)
        verdict = "faster" if low > 1 else "slower" if high < 1 else "no"
        pairs = [p for r in order for p in zip(rounds[size][r][ref], rounds[size][r][config])]
        won = f"{sum(a > b for a, b in pairs)}/{len(pairs)}"
        print(f"| {config} vs {ref} | " + " | ".join(f"{s:.3f}x" for s in speedups) + f" | **{mean:.3f}x** | {low:.3f}–{high:.3f} | {verdict} | {won} |")
    configs = [c for c in jobs[order[0]] if all(c in jobs[r] for r in order)]
    print("\n| mean seconds | " + " | ".join(f"job {r}" for r in order) + " |\n|---|" + "---|" * len(order))
    for c in configs:
        print(f"| {c} | " + " | ".join(f"{jobs[r][c]:.3f}" for r in order) + " |")
