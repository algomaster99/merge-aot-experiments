"""Merge the class lists of the test JVMs into the one class list the tests give, used for every workload size.

Usage: python3 merge_classlists.py JAVA_HOME OUT LIST_DIR TARGET [TARGET ...]
Each LIST_DIR/*.classlist is -XX:DumpLoadedClassList output of one JVM that ran while the tests were recorded. Only the
JVMs whose profile merge_profiles.py merges count: surefire's (their list has its ForkedBooter) that loaded a class of
TARGET/test-classes. Maven's own JVM, JVMs the tests start and other modules' tests are left out.
JDK classes are left out, with their @cp and @lambda-proxy lines, and so are @lambda-form-invoker lines, which describe
JDK internals: the dump takes all of these from the JDK's own lib/classlist. @cp lines of other classes stay whole. Their
numbers index the class's own constant pool, so they do not depend on which JDK classes are listed.
No other class is dropped by name: -Xshare:dump skips each class that is not on the application's class path, so JUnit or a
test class gets into an archive only if the application has it too.
Left out: ids, which count classes within one JVM, and classes of custom loaders ("source:"), which need those ids."""
import sys
from pathlib import Path

from jdk_classes import jdk_class_test

BOOTER = "org/apache/maven/surefire/booter/ForkedBooter"
java_home, out, list_dir, *targets = map(Path, sys.argv[1:])
is_jdk = jdk_class_test(java_home)
tests = {t: {str(c.relative_to(t / "test-classes").with_suffix("")) for c in (t / "test-classes").rglob("*.class")} for t in targets}
classes, others, constants, jdk, seen, used, custom = {}, {}, {}, set(), set(), 0, 0  # dicts keep first-seen order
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
            if first == "@lambda-proxy" and not is_jdk(rest[0]):
                others[line] = None
        elif "source:" in rest:
            custom += 1
        elif is_jdk(first):
            jdk.add(first)
        else:
            classes[first] = None
if missing := [str(t) for t in targets if t not in seen]:
    raise SystemExit(f"no class list of a test JVM for {', '.join(missing)}")
cp = [f"@cp {c} {' '.join(map(str, sorted(i)))}" for c, i in constants.items() if c in classes]
out.write_text("\n".join([*classes, *others, *cp]) + "\n")
print(f"{out}: {len(classes)} classes, {len(cp)} @cp and {len(others)} @lambda-proxy lines from {used} test JVMs; "
      f"left out {len(jdk)} JDK classes and {custom} custom-loader classes")
