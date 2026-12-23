"""Merge the profiles that the tests write (one portable.profile per module target directory) into the one the
project would ship: methods of the project's main classes and of JDK classes. Anything else (JUnit, surefire,
test classes, dependency jars, runtime proxies) is dropped.
Per method: the methods any test JVM ran, with one line per bytecode of attr=value facts (see portableProfiles.hpp):
taken=     the taken share averaged over the test JVMs that ran the branch (always = 100%, never = 0%)
freq=      the highest level (rarely, sometimes, often) any test JVM saw
null=yes   if any test JVM saw null
classes=   the classes all test JVMs saw together, or "many" if one JVM says so, if they are more than
           TypeProfileWidth, or if one of them is dropped (naming only the rest would say the site saw no other);
           left out if a test JVM ran the call without recording a class
dominant=  with classes=many, the class that dominated the call in every test JVM that ran it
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


MANY, UNRECORDED = "many", None  # for classes=many, and for a call without classes=


def share(taken):
    """A branch's taken share in percent."""
    return {"always": 100, "never": 0}.get(taken) if taken in ("always", "never") else int(taken.rstrip("%"))


def taken_value(shares):
    """The taken= value from the shares the test JVMs saw, averaged."""
    p = round(sum(shares) / len(shares))
    return "always" if min(shares) == 100 else "never" if max(shares) == 0 else f"{min(max(p, 1), 99)}%"


def class_attributes(kind, classes, dominant):
    """The classes= and dominant= attributes from the classes any test JVM saw (or MANY, UNRECORDED).
    dominant holds each test JVM's dominant class, or None for a JVM without one."""
    if UNRECORDED not in classes and MANY not in classes and len(classes) <= WIDTH and all(map(shippable, classes)):
        return [f"classes={','.join(sorted(classes))}"]
    if kind == "virtual_call" and len(dominant) == 1 and None not in dominant and shippable(*dominant):
        return ["classes=many", f"dominant={next(iter(dominant))}"]
    return [] if UNRECORDED in classes else ["classes=many"]


ATTRIBUTES = {"branch": {"taken"}, "call": {"freq"}, "virtual_call": {"freq", "classes", "dominant"},
              "type_check": {"null", "classes"}}
merged = {}  # method -> {(bci, kind): {"taken": [share per JVM], "freq": level, "null": bool, "classes": set, "dominant": set}}
for t in args.targets:
    method = None
    for line in (l for l in (t / "portable.profile").read_text().splitlines() if l.strip()):
        if not line[0].isspace():  # a method line
            method = line.split()[0]
            if owner(method) not in keep:
                method = None
                continue
            merged.setdefault(method, {})
            continue
        if method is None:
            continue
        bci, kind, *attributes = line.split()
        a = dict(x.split("=", 1) for x in attributes if "=" in x)
        if len(a) != len(attributes) or not a or not a.keys() <= ATTRIBUTES.get(kind, set()):
            raise SystemExit(f"{t}: not a known fact: {line.strip()} (profile from another JDK build?)")
        site = merged[method].setdefault((int(bci[1:]), kind), {"taken": [], "freq": None, "null": False,
                                                                "classes": set(), "dominant": set()})
        if "taken" in a:
            site["taken"].append(share(a["taken"]))
        if "freq" in a:
            site["freq"] = max(a["freq"], site["freq"] or a["freq"], key=LEVELS.index)
        site["null"] |= "null" in a
        seen = a["classes"].split(",") if "classes" in a else [UNRECORDED] if kind == "virtual_call" else []
        site["classes"].update(seen)
        if kind == "virtual_call":
            # With two classes, the profile does not say which one dominates.
            only = seen[0] if len(seen) == 1 and seen[0] != MANY else None
            site["dominant"].add(a.get("dominant", only))


def facts(m):
    """The method's fact lines by bci."""
    lines = []
    for (bci, kind), site in sorted(merged[m].items()):
        values = [f"taken={taken_value(site['taken'])}"] if site["taken"] else []
        values += [f"freq={site['freq']}"] if site["freq"] else []
        values += ["null=yes"] if site["null"] else []
        values += class_attributes(kind, site["classes"], site["dominant"]) if site["classes"] else []
        lines.append(f"    @{bci} {kind} {' '.join(values)}")
    return lines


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
          " methods; " + ", ".join(f"{sum(k == kind for m in methods for _, k in merged[m])} {kind}" for kind in ATTRIBUTES) +
          " facts")


args.out.parent.mkdir(parents=True, exist_ok=True)
write(args.out, merged)
write(OUT_NOJDK, [m for m in merged if owner(m) in app])
