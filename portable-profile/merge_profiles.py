"""Merge the profiles that the tests write (one portable.profile per module target directory) into one.
Methods of JDK classes are left out, so the result holds only what a project could ship for any JDK. Facts of other
methods keep the JDK classes they name (classes=java/util/ArrayList). Nothing else is left out by name: tests, JUnit,
surefire and dependency jars are in the result. The dump that reads it skips each method whose class is not on its
class path, and takes a site that saw such a class as one that saw many.
Per method: the methods any test JVM ran, with one line per bytecode of attr=value facts (see portableProfiles.hpp):
taken=     the taken share averaged over the test JVMs that ran the branch (always = 100%, never = 0%)
freq=      the highest level (rarely, sometimes, often) any test JVM saw
null=yes   if any test JVM saw null
classes=   the classes all test JVMs saw together, or "many" if one JVM says so or if they are more than
           TypeProfileWidth; left out if a test JVM ran the call without recording a class
dominant=  with classes=many, the class that dominated the call in every test JVM that ran it

Usage: python3 merge_profiles.py --jdk JAVA_HOME --out OUT TARGET [TARGET ...]
Each TARGET is a module's build directory holding portable.profile."""
import argparse
from collections import Counter
from pathlib import Path

from jdk_classes import jdk_class_test

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("--jdk", type=Path, required=True, help="the JDK the tests ran on")
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("targets", type=Path, nargs="+")
args = ap.parse_args()

WIDTH = 2  # HotSpot's default TypeProfileWidth: the most classes it records per site
LEVELS = ["rarely", "sometimes", "often"]  # how often a call ran per invocation of its method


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
    if UNRECORDED not in classes and MANY not in classes and len(classes) <= WIDTH:
        return [f"classes={','.join(sorted(classes))}"]
    if kind == "virtual_call" and len(dominant) == 1 and None not in dominant:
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
            merged.setdefault(method, {})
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


is_jdk = jdk_class_test(args.jdk)
recorded = len(merged)
merged = {m: sites for m, sites in merged.items() if not is_jdk(m.partition("(")[0].rpartition(".")[0])}
if not merged:
    raise SystemExit("no method of a class outside the JDK")
args.out.parent.mkdir(parents=True, exist_ok=True)
lines = [line for m in sorted(merged) for line in (m, *facts(m))]
args.out.write_text("\n".join(lines) + "\n")
kinds = Counter(kind for sites in merged.values() for _, kind in sites)
print(f"{args.out}: {len(merged)} methods; " + ", ".join(f"{kinds[k]} {k}" for k in ATTRIBUTES) + " facts; "
      f"left out {recorded - len(merged)} JDK methods")
