"""Make the class list that a Maven package publishes: merge class lists and leave out what does not belong in it.

Usage: python3 merge_classlists.py JAVA_HOME OUT LIST [LIST ...]
Each LIST is the output of -XX:DumpLoadedClassList, e.g. target/test.classlist of each module's test JVM. A published
list has the same format, so it can be merged again.
Left out:
- JDK classes, with their @cp and @lambda-proxy lines, and @lambda-form-invoker lines, which describe JDK internals:
  the dump takes all of these from the JDK's own lib/classlist, so the published list works with any JDK build
- classes of custom loaders ("source:"), which need ids, and all ids, which count classes within one JVM
@cp lines of other classes stay whole: their numbers index the class's own constant pool. They only fit the jar the
classes came from, so publish the list with exactly that jar.
No other class is dropped by name: -Xshare:dump skips each class that is not on the application's class path, so JUnit
or a test class gets into an archive only if the application has it too."""
import sys
from pathlib import Path

from jdk_classes import jdk_class_test

if len(sys.argv) < 4:
    raise SystemExit("usage: merge_classlists.py JAVA_HOME OUT LIST [LIST ...]")
java_home, out, *lists = map(Path, sys.argv[1:])
is_jdk = jdk_class_test(java_home)
classes, lambdas, constants, jdk, custom = {}, {}, {}, set(), 0  # dicts keep first-seen order
for path in lists:
    before = len(classes)
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        first, *rest = line.split()
        if first == "@cp":  # "@cp CLASS INDEX...": constant-pool entries this JVM resolved
            constants.setdefault(rest[0], set()).update(map(int, rest[1:]))
        elif first.startswith("@"):  # @lambda-proxy, @lambda-form-invoker
            if first == "@lambda-proxy" and not is_jdk(rest[0]):
                lambdas[line] = None
        elif "source:" in rest:
            custom += 1
        elif is_jdk(first):
            jdk.add(first)
        else:
            classes[first] = None
    print(f"{path}: {len(classes) - before} new classes")
if not classes:
    raise SystemExit("no class outside the JDK in these lists")
cp = [f"@cp {c} {' '.join(map(str, sorted(i)))}" for c, i in constants.items() if c in classes]
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join([*classes, *lambdas, *cp]) + "\n")
print(f"{out}: {len(classes)} classes, {len(cp)} @cp and {len(lambdas)} @lambda-proxy lines; "
      f"left out {len(jdk)} JDK classes and {custom} custom-loader classes")
