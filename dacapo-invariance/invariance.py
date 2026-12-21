"""Which parts of the JIT profile stay the same across workloads, from stock-JDK output only.

Reads VM logs written with -XX:+PrintMethodData -XX:+PrintCompilation -XX:LogFile=<f>, one directory
per source (e.g. tests-1/core.log + tests-1/javase.log, small-1/small.log), and compares every pair of
sources on the methods and bcis both executed, per feature, as raw counts, ratios and 3-state facts.
Methods whose class starts with one of the --app prefixes form the "app" group; the rest are "other".

Usage: python3 invariance.py LOGDIR OUTDIR --app com.google.zxing.[,PREFIX...] [--name zxing]
Writes OUTDIR/report.md (tables), metrics.csv (every pair), test-only-receivers.csv, test-only-mixed-branches.csv
and parsed/<source>.json.gz (the parsed MethodData and tiers, for further analysis)."""
import argparse, csv, gzip, html, itertools, json, math, re, statistics
from collections import Counter
from pathlib import Path

APP = ("",)  # class-name prefixes of the project under test; set from --app
SKIP = set()  # classes whose bytecode differs from DaCapo's (bytecode_check.py); set from --skip-classes

COMPILE = re.compile(r"^\s*\d+\s+\d+ ([ %sbn!]{5}) +([0-4]) +(\S+::\S+)")
DATA = re.compile(r"^\s*(?:\d+\s+)?bci:\s*(\d+)\s+(\w+Data)\s*(.*)$")
COUNTER = re.compile(r"^\s+(interpreter_invocation_count|invocation_counter|backedge_counter|decompile_count):\s+(\d+)")
ROW = re.compile(r"^\s+('[^']*'|\{[^}]*\})\((\d+) ")
CASE = re.compile(r"^\s+count\((\d+)\) displacement")
NOT_TAKEN = re.compile(r"^\s+not taken\((\d+)\)")
CALLS = {"CounterData", "CallTypeData", "VirtualCallData", "VirtualCallTypeData"}
RECEIVERS = {"VirtualCallData", "VirtualCallTypeData", "ReceiverTypeData"}


def field(name, s):
    m = re.search(rf"(?<![_a-z]){name}\((\d+)\)", s)
    return int(m.group(1)) if m else 0


def parse_log(path, methods, tiers):
    """Adds one log's MethodData (methods) and highest compile level per method name (tiers)."""
    method = entry = None
    for raw in open(path, errors="replace"):
        if raw.startswith("<"):
            continue
        line = html.unescape(raw.rstrip("\n"))
        if m := COMPILE.match(line):
            name = m.group(3)
            if "/0x" not in name:
                tiers[name] = max(tiers.get(name, 0), int(m.group(2)))
            continue
        if line.startswith("-" * 20):
            method = entry = "next"  # the method name follows
            continue
        if method == "next":
            name = line.strip()
            method = None if "/0x" in name or "::" not in name else methods.setdefault(
                name, {"inv": 0, "be": 0, "dc": 0, "e": {}})
            continue
        if method is None:
            continue
        if line.startswith("--- Extra data"):
            method = None
        elif m := COUNTER.match(line):
            key = {"invocation_counter": "inv", "backedge_counter": "be", "decompile_count": "dc"}.get(m.group(1))
            if key:
                method[key] += int(m.group(2))
        elif m := DATA.match(line):
            bci, kind, rest = int(m.group(1)), m.group(2), m.group(3)
            trap = re.search(r"trap\(([^)]*)\)", rest)
            new = {"k": kind, "trap": trap.group(1) if trap else None, "flags": field("flags", rest),
                   "taken": field("taken", rest), "not_taken": 0, "count": field("count", rest),
                   "default": field("default_count", rest), "cases": [], "rows": {}}
            old = method["e"].get(bci)
            if old is None or old["k"] != kind:
                method["e"][bci] = entry = new
            else:  # same method in another log of this source: sum
                entry = old
                for k in ("taken", "count", "default"):
                    old[k] += new[k]
                old["flags"] |= new["flags"]
                old["trap"] = old["trap"] or new["trap"]
                entry["_case"] = 0
        elif entry and entry != "next":
            if m := NOT_TAKEN.match(line):
                entry["not_taken"] += int(m.group(1))
            elif m := ROW.match(line):
                entry["rows"][m.group(1)] = entry["rows"].get(m.group(1), 0) + int(m.group(2))
            elif m := CASE.match(line):
                i = entry.pop("_case", len(entry["cases"]))
                if i < len(entry["cases"]):
                    entry["cases"][i] += int(m.group(1))
                    entry["_case"] = i + 1
                else:
                    entry["cases"].append(int(m.group(1)))


def load(src_dir):
    methods, tiers = {}, {}
    for log in sorted(src_dir.glob("*.log")):
        parse_log(log, methods, tiers)
    for m in methods.values():
        for e in m["e"].values():
            e.pop("_case", None)
    return methods, tiers


# ---- metrics

def spearman(xs, ys):
    if len(xs) < 3:
        return math.nan
    def ranks(v):
        order = sorted(range(len(v)), key=v.__getitem__)
        r = [0.0] * len(v)
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx, syy = sum((a - mx) ** 2 for a in rx), sum((b - my) ** 2 for b in ry)
    return sxy / math.sqrt(sxx * syy) if sxx and syy else math.nan


def med(v):
    return statistics.median(v) if v else math.nan


def frac(n, d):
    return n / d if d else math.nan


def log2r(a, b):
    return abs(math.log2((a + 1) / (b + 1)))


def branch_state(e):
    return "never" if e["taken"] == 0 else "always" if e["not_taken"] == 0 else "mixed"


def receiver_shape(e):
    r, c = len(e["rows"]), e["count"]
    return "none" if r == 0 else "mega" if c > 0 else "mono" if r == 1 else "poly"


def calls(e):
    return e["count"] + sum(e["rows"].values())


def group_of(name):
    n = name.split()[-1]  # skip "static "/"final " prefixes
    return "skip" if n.split("::")[0] in SKIP else "app" if n.startswith(APP) else "other"


def receiver_decision(e):
    """What C2 does with the site's receivers: inline one class (>= 90% of calls, TypeProfileMajorReceiverPercent),
    inline two (exactly two classes seen, no overflow), or neither."""
    rows, total = e["rows"], calls(e)
    if not rows or not total:
        return ("none",)
    top, n = max(rows.items(), key=lambda kv: kv[1])
    if n >= 0.9 * total:
        return ("mono", top)
    if len(rows) == 2 and e["count"] == 0:
        return ("bi", frozenset(rows))
    return ("poly",)


def compare(a, b, group):
    """Metrics for sources a, b (methods, tiers) on one group: list of (feature, form, metric, value)."""
    (ma, ta), (mb, tb) = a, b
    pick = lambda d: {k for k in d if group_of(k) == group or group == "all" and group_of(k) != "skip"}
    na, nb = pick(ma), pick(mb)
    shared = na & nb
    out = [("methods", "set", "A", len(na)), ("methods", "set", "B", len(nb)), ("methods", "set", "shared", len(shared)),
           ("methods", "set", "B_covered", frac(len(shared), len(nb))), ("methods", "set", "A_unused", frac(len(na - nb), len(na)))]
    hot = [(ma[m]["inv"] + ma[m]["be"], mb[m]["inv"] + mb[m]["be"]) for m in shared]
    out += [("hotness", "raw", "spearman", spearman(*zip(*hot)) if hot else math.nan),
            ("hotness", "raw", "median_abs_log2", med([log2r(x, y) for x, y in hot])),
            ("hotness", "raw", "frac_within_2x", frac(sum(log2r(x, y) <= 1 for x, y in hot), len(hot)))]
    loopy = [(ma[m]["be"] > 0, mb[m]["be"] > 0) for m in shared]
    trips = [(ma[m]["be"] / max(ma[m]["inv"], 1), mb[m]["be"] / max(mb[m]["inv"], 1)) for m in shared
             if ma[m]["be"] and mb[m]["be"]]
    out += [("loop", "state", "agree", frac(sum(x == y for x, y in loopy), len(loopy))),
            ("loop", "ratio", "trips_per_entry_within_2x",
             frac(sum(abs(math.log2((x + 1e-9) / (y + 1e-9))) <= 1 for x, y in trips), len(trips)))]
    ca, cb = pick(ta), pick(tb)
    both = ca & cb
    c2a, c2b = {m for m in ca if ta[m] == 4}, {m for m in cb if tb[m] == 4}
    out += [("tier", "set", "A_compiled", len(ca)), ("tier", "set", "B_compiled", len(cb)),
            ("tier", "set", "shared_executed", len(both)),
            ("tier", "set", "B_compiled_covered", frac(len(both), len(cb))), ("tier", "set", "A_compiled_unused", frac(len(ca - cb), len(ca))),
            ("tier", "state", "same_max_level", frac(sum(ta[m] == tb[m] for m in both), len(both))),
            ("tier", "state", "C2_both", len(c2a & c2b)), ("tier", "state", "C2_A_only", len(c2a - c2b)), ("tier", "state", "C2_B_only", len(c2b - c2a)),
            ("tier", "state", "C2_jaccard", frac(len(c2a & c2b), len(c2a | c2b)))]

    br, sw, rc, cl, ns, tr = [], [], [], [], Counter(), Counter()
    b_branches = b_branches_in_a = 0
    for m in shared:
        ea, eb = ma[m]["e"], mb[m]["e"]
        for bci, y in eb.items():
            if y["k"] == "BranchData" and y["taken"] + y["not_taken"] > 0:
                b_branches += 1
                x = ea.get(bci)
                b_branches_in_a += bool(x and x["k"] == y["k"] and x["taken"] + x["not_taken"] > 0)
        for bci in ea.keys() & eb.keys():
            x, y = ea[bci], eb[bci]
            if x["k"] != y["k"]:
                continue
            ta_, tb_ = bool(x["trap"]), bool(y["trap"])
            tr["both" if ta_ and tb_ else "A_only" if ta_ else "B_only" if tb_ else "neither"] += 1
            if ta_ and tb_:
                tr["same_reason"] += x["trap"].split()[0] == y["trap"].split()[0]
            if x["k"] in ("ReceiverTypeData", "BitData"):
                fa, fb = bool(x["flags"] & 1), bool(y["flags"] & 1)
                ns["both" if fa and fb else "A_only" if fa else "B_only" if fb else "neither"] += 1
            if x["k"] == "BranchData":
                sa, sb = x["taken"] + x["not_taken"], y["taken"] + y["not_taken"]
                if sa and sb:
                    br.append((sa, sb, x["taken"] / sa, y["taken"] / sb, branch_state(x), branch_state(y)))
            elif x["k"] == "MultiBranchData":
                va, vb = [x["default"], *x["cases"]], [y["default"], *y["cases"]]
                if sum(va) and sum(vb) and len(va) == len(vb):
                    tv = 0.5 * sum(abs(p / sum(va) - q / sum(vb)) for p, q in zip(va, vb))
                    sw.append((sum(va), sum(vb), tv, [p > 0 for p in va] == [q > 0 for q in vb],
                               va.index(max(va)) == vb.index(max(vb))))
            if x["k"] in CALLS and calls(x) and calls(y):
                cl.append((calls(x), calls(y), calls(x) / max(ma[m]["inv"], 1), calls(y) / max(mb[m]["inv"], 1)))
            if x["k"] in RECEIVERS and (x["rows"] or y["rows"]) and calls(x) and calls(y):
                ra, rb = x["rows"], y["rows"]
                tv = (0.5 * sum(abs(ra.get(c, 0) / sum(ra.values()) - rb.get(c, 0) / sum(rb.values())) for c in ra.keys() | rb.keys())
                      if ra and rb else math.nan)
                inter, union = len(ra.keys() & rb.keys()), len(ra.keys() | rb.keys())
                rc.append((calls(x), calls(y), tv, receiver_shape(x) == receiver_shape(y), ra.keys() == rb.keys(), inter / union,
                           receiver_decision(x) == receiver_decision(y), x["k"] == "ReceiverTypeData"))

    out += [("branch", "set", "B_executed", b_branches), ("branch", "set", "B_covered", frac(b_branches_in_a, b_branches)),
            ("branch", "set", "shared_executed", len(br))]
    if br:
        st = Counter("agree" if s == t else "A_onesided_B_mixed" if t == "mixed" else "A_mixed_B_onesided" if s == "mixed" else "opposite"
                     for *_, s, t in br)
        out += [("branch", "raw", "spearman", spearman([r[0] for r in br], [r[1] for r in br])),
                ("branch", "raw", "median_abs_log2", med([log2r(r[0], r[1]) for r in br])),
                ("branch", "raw", "frac_within_2x", frac(sum(log2r(r[0], r[1]) <= 1 for r in br), len(br))),
                ("branch", "ratio", "median_abs_dp", med([abs(r[2] - r[3]) for r in br])),
                ("branch", "ratio", "frac_abs_dp_le_0.1", frac(sum(abs(r[2] - r[3]) <= 0.1 for r in br), len(br)))]
        out += [("branch", "state", k, frac(st[k], len(br))) for k in ("agree", "A_onesided_B_mixed", "A_mixed_B_onesided", "opposite")]
    out += [("switch", "set", "shared_executed", len(sw))]
    if sw:
        out += [("switch", "raw", "spearman", spearman([r[0] for r in sw], [r[1] for r in sw])),
                ("switch", "ratio", "median_tv", med([r[2] for r in sw])),
                ("switch", "state", "same_cases_hit", frac(sum(r[3] for r in sw), len(sw))),
                ("switch", "state", "same_dominant_case", frac(sum(r[4] for r in sw), len(sw)))]
    out += [("receiver", "set", "shared_executed", len(rc))]
    if rc:
        out += [("receiver", "raw", "spearman", spearman([r[0] for r in rc], [r[1] for r in rc])),
                ("receiver", "ratio", "median_tv", med([r[2] for r in rc if not math.isnan(r[2])])),
                ("receiver", "state", "same_shape", frac(sum(r[3] for r in rc), len(rc))),
                ("receiver", "state", "same_class_set", frac(sum(r[4] for r in rc), len(rc))),
                ("receiver", "state", "median_jaccard", med([r[5] for r in rc])),
                ("receiver", "state", "same_c2_decision", frac(sum(r[6] for r in rc), len(rc)))]
        for kind, sites in (("call_receiver", [r for r in rc if not r[7]]), ("type_check", [r for r in rc if r[7]])):
            out += [(kind, "set", "shared_executed", len(sites)),
                    (kind, "state", "same_class_set", frac(sum(r[4] for r in sites), len(sites))),
                    (kind, "state", "same_c2_decision", frac(sum(r[6] for r in sites), len(sites)))]
    out += [("call", "set", "shared_executed", len(cl))]
    if cl:
        out += [("call", "raw", "spearman", spearman([r[0] for r in cl], [r[1] for r in cl])),
                ("call", "raw", "median_abs_log2", med([log2r(r[0], r[1]) for r in cl])),
                ("call", "ratio", "median_abs_log2_per_invocation", med([abs(math.log2((r[2] + 1e-9) / (r[3] + 1e-9))) for r in cl])),
                ("call", "raw", "frac_within_2x", frac(sum(log2r(r[0], r[1]) <= 1 for r in cl), len(cl))),
                ("call", "ratio", "frac_per_invocation_within_2x",
                 frac(sum(abs(math.log2((r[2] + 1e-9) / (r[3] + 1e-9))) <= 1 for r in cl), len(cl)))]
    out += [("null_seen", "set", "shared_executed", sum(ns.values()))]
    out += [("null_seen", "state", k, ns[k]) for k in ("both", "A_only", "B_only", "neither")]
    out += [("null_seen", "state", "agree", frac(ns["both"] + ns["neither"], sum(ns.values())))]
    out += [("trap", "set", "shared_executed", sum(tr[k] for k in ("both", "A_only", "B_only", "neither")))]
    out += [("trap", "state", k, tr[k]) for k in ("both", "A_only", "B_only", "same_reason")]
    out += [("trap", "state", "jaccard", frac(tr["both"], tr["both"] + tr["A_only"] + tr["B_only"]))]
    return out


def test_only(sources, out):
    """Receiver classes and mixed branches the tests show at sites every workload ran but never shows that way."""
    tests = [s for s in sources if s.startswith("tests")]
    loads = [s for s in sources if not s.startswith("tests")]
    if not tests or not loads:
        return [], []
    tm = sources[tests[0]][0]
    rows, mixed = [], []
    for m, tmeth in tm.items():
        wl = [sources[s][0].get(m) for s in loads]
        if any(w is None for w in wl):
            continue
        for bci, x in tmeth["e"].items():
            ys = [w["e"].get(bci) for w in wl]
            if any(y is None or y["k"] != x["k"] for y in ys):
                continue
            if x["k"] in RECEIVERS and all(calls(y) for y in ys):
                seen = set().union(*(y["rows"] for y in ys))
                rows += [(m, bci, c, n) for c, n in x["rows"].items() if c not in seen and n > 0]
            if x["k"] == "BranchData" and branch_state(x) == "mixed":
                states = {branch_state(y) for y in ys if y["taken"] + y["not_taken"]}
                if states and "mixed" not in states:
                    mixed.append((m, bci, x["taken"], x["not_taken"], " ".join(sorted(states))))
    with open(out / "test-only-receivers.csv", "w", newline="") as f:
        csv.writer(f).writerows([("method", "bci", "class", "count_in_tests"), *rows])
    with open(out / "test-only-mixed-branches.csv", "w", newline="") as f:
        csv.writer(f).writerows([("method", "bci", "taken", "not_taken", "workload_states"), *mixed])
    return rows, mixed


def main(logdir, out, name):
    out.mkdir(parents=True, exist_ok=True)
    (out / "parsed").mkdir(exist_ok=True)
    order = {"tests": 0, "small": 1, "default": 2, "large": 3, "vlarge": 4}
    names = sorted((d.name for d in logdir.iterdir() if d.is_dir() and any(d.glob("*.log"))),
                   key=lambda n: (order.get(n.split("-")[0], 9), n))
    sources = {n: load(logdir / n) for n in names}
    for n, (methods, tiers) in sources.items():
        with gzip.open(out / "parsed" / f"{n}.json.gz", "wt") as f:
            json.dump({"methods": methods, "tiers": tiers}, f)

    pairs = list(itertools.combinations(names, 2))
    rows = [(a, b, g, *r) for a, b in pairs for g in ("app", "other", "all") for r in compare(sources[a], sources[b], g)]
    with open(out / "metrics.csv", "w", newline="") as f:
        csv.writer(f).writerows([("A", "B", "group", "feature", "form", "metric", "value"), *rows])

    report = render(name, sources, rows, pairs, *test_only(sources, out))
    (out / "report.md").write_text(report)
    print(report)


# ---- report

TOL = 0.05  # a cross-source pair "varies" if it agrees this much less than the same source recorded twice
MIN_COVERED = 0.5  # inclusion: the tests run more than this share of the app methods the default workload runs
TABLE = [  # (label, feature, form, metric, meaning); every value is 1 when the two profiles are identical
    ("methods covered", "methods", "set", "B_covered", "share of the 2nd source's methods the 1st also ran"),
    ("method hot order", "hotness", "raw", "spearman", "same hot-to-cold order (rank correlation)"),
    ("method counts", "hotness", "raw", "frac_within_2x", "call+loop counts within 2x"),
    ("top tier", "tier", "state", "same_max_level", "compiled in both and reached the same top tier"),
    ("C2 set", "tier", "state", "C2_jaccard", "C2-compiled in both / in either"),
    ("branch direction", "branch", "state", "agree", "same never / always / both ways"),
    ("branch taken %", "branch", "ratio", "frac_abs_dp_le_0.1", "taken % within 10 points"),
    ("branch counts", "branch", "raw", "frac_within_2x", "execution counts within 2x"),
    ("switch cases", "switch", "state", "same_cases_hit", "same cases hit"),
    ("switch top case", "switch", "state", "same_dominant_case", "same most-hit case"),
    ("receiver classes", "receiver", "state", "same_class_set", "same receiver classes at the call site"),
    ("receiver shape", "receiver", "state", "same_shape", "same mono / poly / mega"),
    ("receiver C2 choice", "receiver", "state", "same_c2_decision", "same inlining choice: one class (>=90%), two classes, or none"),
    ("call receivers", "call_receiver", "state", "same_class_set", "same receiver classes at virtual/interface calls"),
    ("call C2 choice", "call_receiver", "state", "same_c2_decision", "receiver C2 choice at virtual/interface calls only"),
    ("type-check classes", "type_check", "state", "same_class_set", "same classes at checkcast / instanceof / aastore"),
    ("type-check C2 choice", "type_check", "state", "same_c2_decision", "receiver C2 choice at type checks only"),
    ("call counts", "call", "raw", "frac_within_2x", "call-site counts within 2x"),
    ("calls per entry", "call", "ratio", "frac_per_invocation_within_2x", "calls per method entry within 2x"),
    ("null seen", "null_seen", "state", "agree", "agree on whether null was seen"),
    ("has loop", "loop", "state", "agree", "agree on whether the method looped (backedges > 0)"),
    ("loop trips", "loop", "ratio", "trips_per_entry_within_2x", "backedges per entry within 2x, methods looping in both"),
    ("traps", "trap", "state", "jaccard", "trapped in both / in either"),
]
PM, PC = "PrintMethodData", "PrintCompilation"
SOURCE = {  # where each metric's input comes from: HotSpot flag, then the MethodData field it prints
    "methods covered": f"{PM}: methods that have a MethodData",
    "method hot order": f"{PM}: invocation_counter + backedge_counter",
    "method counts": f"{PM}: invocation_counter + backedge_counter",
    "top tier": f"{PC}: highest tier per method",
    "C2 set": f"{PC}: methods compiled at tier 4",
    "branch direction": f"{PM}: BranchData taken / not taken",
    "branch taken %": f"{PM}: BranchData taken / not taken",
    "branch counts": f"{PM}: BranchData taken + not taken",
    "switch cases": f"{PM}: MultiBranchData case counts",
    "switch top case": f"{PM}: MultiBranchData case counts",
    "receiver classes": f"{PM}: ReceiverTypeData / VirtualCallData receiver rows",
    "receiver shape": f"{PM}: receiver rows + overflow count",
    "receiver C2 choice": f"{PM}: receiver rows + overflow count",
    "call receivers": f"{PM}: VirtualCallData receiver rows",
    "call C2 choice": f"{PM}: VirtualCallData receiver rows + overflow count",
    "type-check classes": f"{PM}: ReceiverTypeData receiver rows",
    "type-check C2 choice": f"{PM}: ReceiverTypeData receiver rows + overflow count",
    "call counts": f"{PM}: CounterData / VirtualCallData count",
    "calls per entry": f"{PM}: call count / invocation_counter",
    "null seen": f"{PM}: BitData / ReceiverTypeData flags, null_seen bit",
    "has loop": f"{PM}: backedge_counter",
    "loop trips": f"{PM}: backedge_counter / invocation_counter",
    "traps": f"{PM}: ProfileData trap(...) state",
}
N = {f: (f, "set", "shared_executed") for f in  # the count each feature's share is taken over
     ("branch", "switch", "receiver", "call_receiver", "type_check", "call", "null_seen", "trap", "tier")}
SHORT = {"tests": "T", "small": "S", "default": "D", "large": "L", "vlarge": "V"}


def md_table(header, body):
    w = [max(len(str(r[i])) for r in [header, *body]) for i in range(len(header))]
    line = lambda r: "| " + " | ".join(str(c).ljust(w[i]) for i, c in enumerate(r)) + " |"
    return [line(header), "|" + "|".join("-" * (x + 2) for x in w) + "|", *map(line, body)]


def render(name, sources, rows, pairs, rec, mixed):
    """Markdown report: per metric, the worst repeat run, each cross-source pair, a verdict and a meaning."""
    val = {(a, b, g, f, fo, m): v for a, b, g, f, fo, m, v in rows}
    ok = lambda v: v is not None and not math.isnan(v)
    kind = lambda n: n.split("-")[0]
    tag = lambda a, b: f"{SHORT.get(kind(a), kind(a))}–{SHORT.get(kind(b), kind(b))}"
    noise = [(a, b) for a, b in pairs if kind(a) == kind(b)]
    cross = [(a, b) for a, b in pairs if kind(a) != kind(b) and a.endswith("-1") and b.endswith("-1")]
    count = lambda g, d: sum(group_of(m) == g for m in d)
    out = [f"# {name} profile invariance", "",
           "How to read the tables:",
           "- Each number is a share from 0 to 1: of the methods or sites both profiles have, the fraction where they "
           "agree on that metric. 1 = agree everywhere, 0.5 = agree on half, 0 = agree nowhere. "
           "Example: branch direction 0.91 under T–D means 91% of the branches both ran go the same way in both.",
           "- Three rows are not plain shares. *method hot order* is a rank correlation: 1 = same hot-to-cold order, "
           "0 = unrelated, below 0 = reversed. *C2 set* and *traps* are overlaps: the number in both ÷ the number in either.",
           "- T = tests, S = small, D = default. T–D compares the tests' profile with default's. In brackets: how many "
           "methods or sites both ran, which the share is taken over (methods compiled in both, for the tier rows).",
           "- *same source twice*: each source was recorded twice; this is the lowest agreement between its two "
           "recordings (over tests, small, default). It is the noise floor: what differs between two runs of the same thing.",
           f"- *varies*: some pair of different sources agrees more than {TOL} less than the noise floor.", ""]
    for t, d in [(a, b) for a, b in cross if kind(a) == "tests" and kind(b) == "default"]:
        cov, n = val.get((t, d, "app", "methods", "set", "B_covered")), val.get((t, d, "app", "methods", "set", "B"))
        if ok(cov):
            verdict = "include" if cov > MIN_COVERED else "exclude"
            out += [f"**Inclusion (tests must run most of the {name} methods the default workload runs):** "
                    f"{cov:.2f} of {n} → {verdict} (threshold > {MIN_COVERED}).", ""]
    out += md_table(["source", "app methods profiled", "other methods profiled", "methods compiled"],
                    [[n, count("app", m), count("other", m), len(t)] for n, (m, t) in sources.items()])
    for g in ("app", "other"):
        body = []
        for label, *key, meaning in TABLE:
            base = min([v for a, b in noise if ok(v := val.get((a, b, g, *key)))], default=math.nan)
            cv = [val.get((a, b, g, *key)) for a, b in cross]
            off = [tag(a, b) for (a, b), v in zip(cross, cv) if ok(v) and v < base - TOL]
            verdict = "–" if math.isnan(base) else f"varies ({', '.join(off)})" if off else "same"
            n = [val.get((a, b, g, *N.get(key[0], ("methods", "set", "shared")))) for a, b in cross]
            body.append([label, f"{base:.2f}", *(f"{v:.2f} ({k})" if ok(v) else "–" for v, k in zip(cv, n)), verdict, SOURCE[label], meaning])
        title = f"{name} methods ({', '.join(APP)})" if g == "app" else "other methods (JDK, dependencies, tests, harness)"
        out += ["", f"## {title}", ""]
        out += md_table(["metric", "same source twice", *(tag(a, b) for a, b in cross), "varies?", "source (-XX:+ flag: field)", "meaning"], body)
    if rec or mixed:
        out += ["", "## Only in the tests (at sites every workload ran)", "",
                f"{len(mixed)} branches go both ways only in the tests; {len({r[2] for r in rec})} receiver classes "
                f"appear only in the tests ({len(rec)} sites). Most frequent:", ""]
        out += md_table(["receiver class", "sites"], Counter(r[2] for r in rec).most_common(10))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("logdir", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--app", required=True, help="comma-separated class-name prefixes of the project, e.g. org.h2.")
    ap.add_argument("--name", default="app", help="project name for the report title")
    ap.add_argument("--skip-classes", type=Path, help="file of class names to leave out (bytecode differs from DaCapo's)")
    args = ap.parse_args()
    APP = tuple(p.strip() for p in args.app.split(",") if p.strip())
    SKIP = set(args.skip_classes.read_text().split()) if args.skip_classes else set()
    main(args.logdir, args.out, args.name)
