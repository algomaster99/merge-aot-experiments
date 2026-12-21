"""Merge the profiles that the tests write (one portable.profile per module target directory) into the one the
project would ship: methods of the project's main classes and of JDK classes. Anything else (JUnit, surefire,
test classes, dependency jars, runtime proxies) is dropped.
Per method: the methods any test JVM ran; per branch, the taken share averaged over the test JVMs that ran it
(always = 100%, never = 0%); null_seen sites from any test JVM.
Also writes the same profile without the JDK methods (OUT with -nojdk before the suffix).

Usage: python3 merge_profiles.py --jdk JDK_HOME --out OUT TARGET [TARGET ...]
Each TARGET is a module's build directory holding classes/ (the project's main classes) and portable.profile."""
import argparse
import subprocess
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--jdk", type=Path, required=True, help="the JDK the tests ran on")
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("targets", type=Path, nargs="+")
args = ap.parse_args()
OUT_NOJDK = args.out.with_name(f"{args.out.stem}-nojdk{args.out.suffix}")

# JDK classes: every class in the JDK's runtime image (lib/modules), e.g. java/lang/String.
listing = subprocess.run([args.jdk / "bin/jimage", "list", args.jdk / "lib/modules"], capture_output=True, text=True, check=True).stdout
jdk = {l.strip().removesuffix(".class") for l in listing.splitlines() if l.endswith(".class")}
# Project classes: the main classes Maven compiled into TARGET/classes; test classes are in TARGET/test-classes.
app = {str(c.relative_to(t / "classes").with_suffix("")) for t in args.targets for c in (t / "classes").rglob("*.class")}
keep = app | jdk
owner = lambda method: method.split(".", 1)[0]  # "a/B.m(I)V" -> "a/B"

# A branch's taken share: always = 100, never = 0, mixed P% = P (50 without P%).
share = lambda fact, rest: {"always": 100, "never": 0}.get(fact, int(rest[0].rstrip("%")) if rest else 50)


def branch_line(bci, shares):
    """One branch line from the taken shares the test JVMs saw, averaged."""
    p = round(sum(shares) / len(shares))
    fact = "always" if p == 100 and min(shares) == 100 else "never" if p == 0 and max(shares) == 0 else f"mixed {min(max(p, 1), 99)}%"
    return f"    @{bci} branch {fact}"


branches, nulls = {}, {}  # method -> {bci: [taken share per JVM]}; method -> {(bci, kind)}
for t in args.targets:
    method = None
    for line in (l for l in (t / "portable.profile").read_text().splitlines() if l.strip()):
        if not line[0].isspace():  # a method line
            method = line.split()[0]
            if owner(method) not in keep:
                method = None
                continue
            branches.setdefault(method, {})
            nulls.setdefault(method, set())
            continue
        if method is None:
            continue
        bci, kind, fact, *rest = line.split()
        if kind == "branch":
            branches[method].setdefault(int(bci[1:]), []).append(share(fact, rest))
        elif fact == "null_seen":
            nulls[method].add((int(bci[1:]), kind))


def facts(m):
    lines = {b: branch_line(b, s) for b, s in branches[m].items()}
    lines.update({b: f"    @{b} {k} null_seen" for b, k in nulls[m]})
    return [lines[b] for b in sorted(lines)]


def write(path, methods):
    """One "# app" section (project classes), then one "# jdk" section; the JDK skips "#" lines."""
    sections = {"app": sorted(m for m in methods if owner(m) in app),
                "jdk": sorted(m for m in methods if owner(m) in jdk and owner(m) not in app)}
    lines = []
    for name, section in sections.items():
        if section:
            lines.append(f"# {name}")
            for m in section:
                lines += [m, *facts(m)]
    path.write_text("\n".join(lines) + "\n")
    print(f"{path}: " + ", ".join(f"{len(v)} {k}" for k, v in sections.items()) +
          f" methods; {sum(len(branches[m]) for m in methods)} branches, {sum(len(nulls[m]) for m in methods)} null_seen sites")


args.out.parent.mkdir(parents=True, exist_ok=True)
write(args.out, branches)
write(OUT_NOJDK, [m for m in branches if owner(m) in app])
