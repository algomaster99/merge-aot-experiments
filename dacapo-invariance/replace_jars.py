"""Puts the classes the tests ran into a DaCapo jar, so the workload runs the same bytecode, and updates the harness checksum.

Usage: python3 replace_jars.py DACAPO_DIR JAR SRC [SRC ...]
DACAPO_DIR holds dacapo-23.11-MR2-chopin.jar (fetch_dacapo.py layout); JAR is relative to its jar/ dir, e.g. fop/fop.jar.
Each SRC is a class directory or jar built from the fork; earlier SRCs win, and DaCapo's own entries fill in the rest.
"""
import hashlib, os, sys, zipfile
from pathlib import Path

from fetch_dacapo import HARNESS, trim_md5_list

SKIP = ("META-INF/MANIFEST.MF",)  # DaCapo's manifest stays


def entries(src):
    """(name, bytes) of a class directory or jar, without signatures."""
    p = Path(src)
    if p.is_dir():
        items = ((str(f.relative_to(p)), f.read_bytes) for f in sorted(p.rglob("*")) if f.is_file())
    else:
        z = zipfile.ZipFile(p)
        items = ((i.filename, (lambda i=i: z.read(i))) for i in z.infolist() if not i.is_dir())
    for name, read in items:
        if name in SKIP or name.startswith("META-INF/") and name.endswith((".SF", ".RSA", ".DSA")):
            continue
        yield name, read()


def main(dacapo_dir, jar, srcs):
    root = Path(dacapo_dir) / "dacapo-23.11-MR2-chopin"
    path = root / "jar" / jar
    orig = zipfile.ZipFile(path)
    theirs = {i.filename for i in orig.infolist() if not i.is_dir()}
    seen, tmp = set(), str(path) + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
        for name in SKIP:
            if name in theirs:
                out.writestr(name, orig.read(name))
                seen.add(name)
        for src in srcs:
            for name, data in entries(src):
                if name not in seen:
                    out.writestr(name, data)
                    seen.add(name)
        ours = seen - set(SKIP)
        for name in sorted(theirs - seen):
            out.writestr(name, orig.read(name))
    os.replace(tmp, path)
    md5 = hashlib.md5(path.read_bytes()).hexdigest()
    harness = str(Path(dacapo_dir) / HARNESS)
    with zipfile.ZipFile(harness) as h:
        lists = {n: h.read(n).decode() for n in h.namelist() if n.startswith("META-INF/md5/") and n.endswith(".MD5")}
    for name, text in lists.items():
        lines = text.splitlines(keepends=True)
        new = "".join(f"{md5} jar/{jar}\n" if l.rstrip("\n").endswith(f" jar/{jar}") else l for l in lines)
        if new != text:
            trim_md5_list(harness, name, new)
    cls = lambda s: sum(n.endswith(".class") for n in s)
    print(f"- `jar/{jar}`: {cls(ours & theirs)} classes replaced by ours, {cls(ours - theirs)} added, "
          f"{cls(theirs - ours)} kept from DaCapo (not built by the fork)")


if __name__ == "__main__":
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
