"""Which archived application classes one workload size (SIZE) never needs, by package, as Markdown.

Usage: SIZE=small python3 unused_classes.py EXPERIMENT_DIR
Runs the workload once. EXPERIMENT_DIR/workload.sh args SIZE gives the run's arguments, as for time_workload.py.
Archived: the app-loader classes in out/archived-classes.log, which the dump writes with -Xlog:cds+class=debug.
Needed: the classes a run with classlists/test.jsa loads from the archive.
Hidden classes (lambdas) are left out, as their names differ from run to run.
Writes out/unused-SIZE.md, and every unused class to out/unused-SIZE.txt."""
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

# "klasses[ 1234] = 0x0000000800a1b2c3 app   a.b.C interface"
ARCHIVED = re.compile(r"klasses\[ *\d+\] = \S+ app +(\S+)(.*)")

root = Path(sys.argv[1]).resolve()
java = os.environ.get("JAVA") or str(Path(os.environ["JAVA_HOME"]) / "bin/java")
size = os.environ.get("SIZE", "default")
out = root / "out"
app = subprocess.run(["bash", root / "workload.sh", "args", size], capture_output=True, text=True, check=True).stdout.splitlines()

log = out / "archived-classes.log"
found = ARCHIVED.findall(log.read_text())
if "klasses[" not in log.read_text():
    raise SystemExit(f"no classes in {log}")
archived = {name for name, attrs in found if " hidden" not in attrs}

loads = out / f"loaded-{size}.log"
flags = ["-Xshare:on", f"-XX:SharedArchiveFile={root / 'classlists/test.jsa'}", f"-Xlog:class+load:file={loads}:none:filesize=0"]
r = subprocess.run([java, *flags, *app], capture_output=True, text=True, cwd=root)
if r.returncode != 0:
    raise SystemExit(f"the run failed:\n{r.stderr[-4000:]}")
loaded = {line.split()[0] for line in loads.read_text().splitlines() if " source: shared objects file" in line}
if "java.lang.Object" not in loaded:
    raise SystemExit(f"no archived classes in {loads}")

unused = archived - loaded
package = lambda name: (name.rpartition(".")[0] or "(default package)") + ".*"
total, never = Counter(map(package, archived)), Counter(map(package, unused))
(out / f"unused-{size}.txt").write_text("".join(f"{c}\n" for c in sorted(unused)))
lines = [f"### {root.name} {size}: archived app classes the workload never loads", "",
         "| archived | needed | never needed |", "|---|---|---|",
         f"| {len(archived)} | {len(archived) - len(unused)} | {len(unused)} ({len(unused) / max(1, len(archived)):.0%}) |"]
if unused:
    lines += ["", "| package | never needed | archived |", "|---|---|---|"]
    lines += [f"| `{p}` | {n} | {total[p]} |" for p, n in sorted(never.items(), key=lambda kv: (-kv[1], kv[0]))]
text = "\n".join(lines) + "\n"
(out / f"unused-{size}.md").write_text(text)
print(text)
