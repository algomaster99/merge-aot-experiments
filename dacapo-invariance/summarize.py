"""One table across subjects: per metric, tests vs default agreement on the project's own methods.

Usage: python3 summarize.py DIR [DIR ...]   (each DIR holds one subject's invariance.py output: metrics.csv)
A cell is the T–D value; * marks "varies" (more than TOL below the lowest same-source repeat).
"""
import csv, math, sys
from pathlib import Path

from invariance import MIN_COVERED, TABLE, TOL


def load(d):
    val = {}
    for r in csv.DictReader(open(Path(d) / "metrics.csv")):
        if r["group"] == "app":
            val[(r["A"], r["B"], r["feature"], r["form"], r["metric"])] = float(r["value"])
    return val


def cell(val, key):
    kind = lambda n: n.rsplit("-", 1)[0]
    pairs = {(a, b) for a, b, *_ in val}
    noise = [v for a, b in pairs if kind(a) == kind(b) and not math.isnan(v := val.get((a, b, *key), math.nan))]
    td = val.get(("tests-1", "default-1", *key), math.nan)
    if math.isnan(td):
        return "–"
    return f"{td:.2f}" + ("*" if noise and td < min(noise) - TOL else "")


def main(dirs):
    subjects = [(Path(d).name, load(d)) for d in dirs]
    rows = [["metric", *(n for n, _ in subjects)]]
    cov = lambda v: v.get(("tests-1", "default-1", "methods", "set", "B_covered"), math.nan)
    rows += [["inclusion (> %s)" % MIN_COVERED, *(("include" if cov(v) > MIN_COVERED else "exclude") for _, v in subjects)]]
    rows += [[label, *(cell(v, key) for _, v in subjects)] for label, *key, _ in TABLE]
    w = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    line = lambda r: "| " + " | ".join(c.ljust(w[i]) for i, c in enumerate(r)) + " |"
    print("\n".join([line(rows[0]), "|" + "|".join("-" * (x + 2) for x in w) + "|", *map(line, rows[1:])]))


if __name__ == "__main__":
    main(sys.argv[1:])
