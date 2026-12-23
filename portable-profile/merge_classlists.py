"""Merge the class lists of the test JVMs into the one class list the tests give, used for every workload size.

Usage: python3 merge_classlists.py OUT LIST_DIR TARGET [TARGET ...]
Each LIST_DIR/*.classlist is -XX:DumpLoadedClassList output of one JVM that ran while the tests were recorded. Only the
JVMs whose profile merge_profiles.py merges count: surefire's (their list has its ForkedBooter) that loaded a class of
TARGET/test-classes. Maven's own JVM, JVMs the tests start and other modules' tests are left out.
No class is dropped by name: -Xshare:dump skips each class that is not on the application's class path, so JUnit or a
test class gets into an archive only if the application has it too.
Left out: ids, which count classes within one JVM, and classes of custom loaders ("source:"), which need those ids."""
import sys
from pathlib import Path

BOOTER = "org/apache/maven/surefire/booter/ForkedBooter"
out, list_dir, *targets = map(Path, sys.argv[1:])
tests = {t: {str(c.relative_to(t / "test-classes").with_suffix("")) for c in (t / "test-classes").rglob("*.class")} for t in targets}
classes, others, constants, seen, used, custom = {}, {}, {}, set(), 0, 0  # dicts keep first-seen order
for path in sorted(list_dir.glob("*.classlist")):
    lines = [l for l in path.read_text().splitlines() if l.strip() and not l.startswith("#")]
    names = {l.split()[0] for l in lines}
    modules = {t for t in targets if names & tests[t]}
    if BOOTER not in names or not modules:
        continue
    seen |= modules
    used += 1
    for line in lines:
        first, *rest = line.split()
        if first == "@cp":  # "@cp CLASS INDEX...": constant-pool entries this JVM resolved
            constants.setdefault(rest[0], set()).update(map(int, rest[1:]))
        elif first.startswith("@"):  # @lambda-proxy, @lambda-form-invoker
            others[line] = None
        elif "source:" in rest:
            custom += 1
        else:
            classes[first] = None
if missing := [str(t) for t in targets if t not in seen]:
    raise SystemExit(f"no class list of a test JVM for {', '.join(missing)}")
cp = [f"@cp {c} {' '.join(map(str, sorted(i)))}" for c, i in constants.items() if c in classes]
out.write_text("\n".join([*classes, *others, *cp]) + "\n")
print(f"{out}: {len(classes)} classes, {len(cp)} @cp and {len(others)} @lambda lines from {used} test JVMs; "
      f"left out {custom} custom-loader classes")
