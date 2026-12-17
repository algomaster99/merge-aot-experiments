"""Merge the profiles that `mvn clean test -P portable-profile` writes into the one
zxing would ship: methods of zxing's main classes and of JDK classes. Anything else
(JUnit, surefire, test classes, dependency jars, runtime proxies) is dropped.
Per method: highest tier; counters summed across the test JVMs; the MethodData lines
(indented, under the method) from the test JVM whose MethodData saw the most invocations.
Also writes the same profile without the JDK methods, to measure what they add."""
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JDK = Path.home() / ".sdkman/candidates/java/jdk-25+aot-portable"  # the JDK the tests ran on
TARGETS = [ROOT / "zxing" / m / "target" for m in ("core", "javase")]
OUT = ROOT / "profiles" / "merged-zxing.profile"              # zxing + JDK methods
OUT_NOJDK = ROOT / "profiles" / "merged-zxing-nojdk.profile"  # zxing methods only

# JDK classes: every class in the JDK's runtime image (lib/modules), e.g. java/lang/String,
# javax/imageio/ImageIO, com/sun/imageio/plugins/png/PNGImageReader.
listing = subprocess.run([JDK / "bin/jimage", "list", JDK / "lib/modules"], capture_output=True, text=True, check=True).stdout
jdk = {l.strip().removesuffix(".class") for l in listing.splitlines() if l.endswith(".class")}
# zxing classes: zxing's main source as compiled by Maven into core/ and javase/target/classes,
# e.g. com/google/zxing/common/BitMatrix. Test classes go to target/test-classes, so they are not here.
zxing = {str(c.relative_to(t / "classes").with_suffix("")) for t in TARGETS for c in (t / "classes").rglob("*.class")}
keep = zxing | jdk
owner = lambda method: method.split(".", 1)[0]  # "a/B.m(I)V" -> "a/B"

# "  mdo invocations=N ..." -> N; -1 without MethodData lines
mdo_invocations = lambda lines: int(lines[0].split()[1].removeprefix("invocations=")) if lines else -1

merged, mdos = {}, {}  # method -> fields; method -> its MethodData lines
for t in TARGETS:
    blocks, method = {}, None  # method -> its MethodData lines in this profile
    for line in (l for l in (t / "portable.profile").read_text().splitlines() if l.strip()):
        if line[0].isspace():  # a MethodData line of the method above
            if method:
                blocks[method].append(line)
            continue
        method, *fields = line.split()
        if owner(method) not in keep:  # also skips the "# portable profile" header
            method = None
            continue
        f = {k: int(v) for k, v in (p.split("=") for p in fields)}
        if old := merged.get(method):
            f = {k: max(old[k], v) if k == "tier" else old.get(k, 0) + v for k, v in f.items()}
        merged[method], blocks[method] = f, []
    for m, lines in blocks.items():
        if mdo_invocations(lines) > mdo_invocations(mdos.get(m, [])):
            mdos[m] = lines

def write(path, methods):
    """One "# app" section (zxing classes), then one "# jdk" section; the JDK skips "#" lines."""
    sections = {"app": sorted(m for m in methods if owner(m) in zxing),
                "jdk": sorted(m for m in methods if owner(m) in jdk and owner(m) not in zxing)}
    lines = ["# portable profile v3"]
    for name, section in sections.items():
        if section:
            lines.append(f"# {name}")
            for m in section:
                lines += [f"{m} " + " ".join(f"{k}={v}" for k, v in merged[m].items()), *mdos.get(m, [])]
    path.write_text("\n".join(lines) + "\n")
    print(f"{path}: " + ", ".join(f"{len(v)} {k}" for k, v in sections.items()) +
          f" methods ({sum(m in mdos for m in methods)} with MethodData), tiers {dict(sorted(Counter(merged[m]['tier'] for m in methods).items()))}")


OUT.parent.mkdir(exist_ok=True)
write(OUT, merged)
write(OUT_NOJDK, [m for m in merged if owner(m) in zxing])
