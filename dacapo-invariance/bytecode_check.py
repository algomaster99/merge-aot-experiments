"""Compares the bytecode of the classes the tests ran with the classes in a DaCapo jar.

Usage: python3 bytecode_check.py OURS DACAPO_JAR [--prefix org/apache/fop/,...] [--javap PATH] [--diff FILE]
OURS is a class directory or jar. Profiles are keyed by bytecode index, so a class whose code differs
(e.g. compiled by another javac) cannot be compared; --diff appends such class names for invariance.py --skip-classes.
"""
import argparse, hashlib, re, subprocess, zipfile
from pathlib import Path


def class_files(path, prefixes):
    p = Path(path)
    names = ([str(f.relative_to(p)) for f in p.rglob("*.class")] if p.is_dir()
             else [n for n in zipfile.ZipFile(p).namelist() if n.endswith(".class")])
    return {n[:-6].replace("/", ".") for n in names
            if n.startswith(prefixes) and not n.startswith("META-INF") and "module-info" not in n}


def code_hashes(path, classes, javap):
    """Per class: hash of `javap -c -p` without constant-pool indices and whitespace."""
    out, cur, lines = {}, None, []
    names = sorted(classes)
    for i in range(0, len(names), 300):
        txt = subprocess.run([javap, "-c", "-p", "-cp", str(path), *names[i:i + 300]],
                             capture_output=True, text=True).stdout
        for line in txt.splitlines() + ["Compiled from"]:
            if line.startswith("Compiled from") or (cur is None and not line.startswith(" ")):
                if cur is not None:
                    out[cur] = hashlib.md5("\n".join(lines).encode()).hexdigest()
                cur, lines = None, []
                m = re.match(r"^(?:[\w.]+ )*(?:class|interface|enum|record) ([\w.$]+)", line)
                if m:
                    cur = m.group(1)
            if cur is not None:
                lines.append(re.sub(r"\s+", " ", re.sub(r"#\d+(:#\d+)?", "#", line)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ours")
    ap.add_argument("dacapo")
    ap.add_argument("--prefix", default="", help="comma-separated class-file path prefixes, e.g. org/apache/fop/")
    ap.add_argument("--javap", default="javap")
    ap.add_argument("--diff", type=Path, help="file to append the names of differing classes to")
    a = ap.parse_args()
    prefixes = tuple(p.strip() for p in a.prefix.split(",")) if a.prefix else ("",)
    common = class_files(a.ours, prefixes) & class_files(a.dacapo, ("",))
    ours, theirs = code_hashes(a.ours, common, a.javap), code_hashes(a.dacapo, common, a.javap)
    diff = sorted(c for c in common if ours.get(c) != theirs.get(c))
    if a.diff:
        with open(a.diff, "a") as f:
            f.writelines(c + "\n" for c in diff)
    shown = ", ".join(f"`{c}`" for c in diff[:10]) + (", …" if len(diff) > 10 else "")
    print(f"- `{a.ours}` vs DaCapo `{Path(a.dacapo).name}`: {len(common) - len(diff)} of {len(common)} classes have "
          f"identical bytecode" + (f"; {len(diff)} differ ({shown})" if diff else ""))


if __name__ == "__main__":
    main()
