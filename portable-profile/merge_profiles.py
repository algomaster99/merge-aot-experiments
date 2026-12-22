"""Merge the profiles that the tests write (one portable.profile per module target directory) into the one the
project would ship: methods of the project's main classes and of JDK classes. Anything else (JUnit, surefire,
test classes, dependency jars, runtime proxies) is dropped.
Per method: the methods any test JVM ran; per branch, the taken share averaged over the test JVMs that ran it
(always = 100%, never = 0%); null_seen sites, calls, exception handlers and switch cases from any test JVM.
Per type check or virtual call: the classes all test JVMs saw together, or "polymorphic" if one JVM says so, if they
are more than TypeProfileWidth, or if one of them is dropped (naming only the rest would say the site saw no other).
Per call, virtual or not: the highest level (rarely, sometimes, often) any test JVM saw.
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
WIDTH = 2  # HotSpot's default TypeProfileWidth: the most classes it records per site
LEVELS = ["rarely", "sometimes", "often"]  # how often a call ran per invocation of its method


def shippable(cls):
    """Whether a class named by a fact is a project or JDK class. An array ("[La/B;", "[I") counts as its element."""
    element = cls.lstrip("[")
    return element[1:-1] in keep if cls[0] == "[" and element[0] == "L" else cls[0] == "[" or cls in keep


# A branch's taken share: always = 100, never = 0, mixed P% = P (50 without P%).
share = lambda fact, rest: {"always": 100, "never": 0}.get(fact, int(rest[0].rstrip("%")) if rest else 50)


def branch_line(bci, shares):
    """One branch line from the taken shares the test JVMs saw, averaged."""
    p = round(sum(shares) / len(shares))
    fact = "always" if p == 100 and min(shares) == 100 else "never" if p == 0 and max(shares) == 0 else f"mixed {min(max(p, 1), 99)}%"
    return f"    @{bci} branch {fact}"


def classes_line(bci, kind, classes, level):
    """One type check or virtual call line from the classes any test JVM saw; None stands for "polymorphic"."""
    level = f" {level}" if level else ""  # only virtual calls have one
    if None in classes or len(classes) > WIDTH or not all(map(shippable, classes)):
        return f"    @{bci} {kind} polymorphic{level}"
    return f"    @{bci} {kind} classes{level} {' '.join(sorted(classes))}"


def switch_line(bci, cases):
    """One switch line from the cases any test JVM ran."""
    return f"    @{bci} switch hit {' '.join(sorted(cases, key=lambda c: (c == 'default', c != 'default' and int(c))))}"


branches, nulls = {}, {}  # method -> {bci: [taken share per JVM]}; method -> {(bci, kind)}
sites, switches = {}, {}  # method -> {(bci, kind): {class or None}}; method -> {bci: {case}}
ran = {}  # method -> {(bci, "call reached" or "handler entered")}
levels = {}  # method -> {(bci, kind): highest level any test JVM saw}
unknown = set()  # facts this script does not know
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
            sites.setdefault(method, {})
            switches.setdefault(method, {})
            ran.setdefault(method, set())
            levels.setdefault(method, {})
            continue
        if method is None:
            continue
        bci, kind, fact, *rest = line.split()
        bci = int(bci[1:])
        if kind in ("call", "virtual_call") and fact != "null_seen":
            if not rest or rest[0] not in LEVELS:
                raise SystemExit(f"{t}: no call level in: {line.strip()} (profile from an older JDK?)")
            level, *rest = rest
            levels[method][bci, kind] = max(level, levels[method].get((bci, kind), level), key=LEVELS.index)
        if kind == "branch":
            branches[method].setdefault(bci, []).append(share(fact, rest))
        elif fact == "null_seen":
            nulls[method].add((bci, kind))
        elif fact in ("classes", "polymorphic"):
            sites[method].setdefault((bci, kind), set()).update(rest if fact == "classes" else [None])
        elif (kind, fact) == ("switch", "hit"):
            switches[method].setdefault(bci, set()).update(rest)
        elif (kind, fact) in (("call", "reached"), ("handler", "entered")):
            ran[method].add((bci, f"{kind} {fact}"))
        else:
            unknown.add(f"{kind} {fact}")
if unknown:
    raise SystemExit(f"unknown facts: {', '.join(sorted(unknown))}")


def facts(m):
    """The method's fact lines by bci. A bci can have several: null_seen and classes, or a handler and its first bytecode."""
    lines = [(b, 0, branch_line(b, s)) for b, s in branches[m].items()]
    lines += [(b, 0, f"    @{b} {k} null_seen") for b, k in nulls[m]]
    lines += [(b, 1, classes_line(b, k, c, levels[m].get((b, k)))) for (b, k), c in sites[m].items()]
    lines += [(b, 1, switch_line(b, c)) for b, c in switches[m].items()]
    lines += [(b, 2, f"    @{b} {what}" + (f" {levels[m][b, 'call']}" if what == "call reached" else ""))
              for b, what in ran[m]]
    return [line for *_, line in sorted(lines)]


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
          f" methods; {sum(len(branches[m]) for m in methods)} branches, {sum(len(nulls[m]) for m in methods)} null_seen sites, "
          f"{sum(len(sites[m]) for m in methods)} class sites, {sum(len(switches[m]) for m in methods)} switches, "
          f"{sum(len(ran[m]) for m in methods)} calls and handlers")


args.out.parent.mkdir(parents=True, exist_ok=True)
write(args.out, branches)
write(OUT_NOJDK, [m for m in branches if owner(m) in app])
