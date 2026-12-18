"""Leave-one-out variants of profiles/merged-zxing.profile (plan step 1b): each removes one group of
data and is written to profiles/ablation/<variant>.profile. A MethodData line that loses all its
fields is dropped; the JDK reads it the same as a missing line."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FULL = ROOT / "profiles" / "merged-zxing.profile"
OUT = ROOT / "profiles" / "ablation"

# Keys that are fields or flags; any other key on a virtual_call/type_check line is a receiver class.
FIELD = re.compile(r"count|taken|not_taken|default|case\d+|trap|slot\d+|ret|null_seen")
HEADER = {"invocations", "backedges", "loops", "blocks", "would_profile"}
BRANCH = re.compile(r"taken|not_taken|default|case\d+")


def without(line, kinds, drop):
    """line minus the tokens whose key drop() accepts, if its kind ("mdo", "branch", ...) is in kinds."""
    words = line.split()
    head = 1 if words[0] in ("mdo", "parameters") else 2  # "mdo"/"parameters", or "@<bci> <kind>"
    if words[head - 1] not in kinds:
        return line
    kept = [w for w in words[head:] if not drop(w.split("=", 1)[0])]
    if len(kept) == len(words) - head:
        return line
    if not kept and words[0] != "mdo":  # the mdo line creates the MethodData, so it stays
        return None
    return line[:len(line) - len(line.lstrip())] + " ".join(words[:head] + kept)


VARIANTS = {
    "no-jdk": None,  # the "# app" section only
    "tier-only": lambda l: None,
    "no-header": lambda l: without(l, {"mdo"}, HEADER.__contains__),
    "no-receivers": lambda l: without(l, {"virtual_call", "type_check"}, lambda k: not FIELD.fullmatch(k)),
    "no-branches": lambda l: without(l, {"branch", "jump", "switch"}, BRANCH.fullmatch),
    "no-traps": lambda l: without(l, {"mdo", "bit", "counter", "jump", "branch", "switch", "type_check",
                                      "virtual_call", "call", "ret", "speculative"}, {"trap", "traps"}.__contains__),
    "no-types": lambda l: None if l.split()[0] == "parameters" or l.split()[1:2] == ["speculative"]
                          else without(l, {"virtual_call", "call"}, lambda k: k == "ret" or re.fullmatch(r"slot\d+", k)),
}

def compose(*names):
    """The variants names applied in turn."""
    def f(line):
        for n in names:
            line = VARIANTS[n](line) if line is not None else None
        return line
    return f


# Plan step 1c: minus every group whose removal stayed within noise or helped on both sizes (2026-12-17 laptop run)
VARIANTS["minimal"] = compose("no-receivers", "no-branches", "no-traps", "no-types")
# minimal lost ~10% on small: add back the groups whose leave-one-out leaned slower on both sizes
VARIANTS["minimal+traps"] = compose("no-receivers", "no-branches", "no-types")
VARIANTS["minimal+branches"] = compose("no-receivers", "no-traps", "no-types")
VARIANTS["minimal+branches+traps"] = compose("no-receivers", "no-types")


def fold_receivers(line):
    """A virtual_call/type_check line without its receiver rows, their counts added to count=."""
    words = line.split()
    if words[0] in ("mdo", "parameters") or words[1] not in ("virtual_call", "type_check"):
        return line
    rows = [w for w in words[2:] if "=" in w and not FIELD.fullmatch(w.split("=", 1)[0])]
    total = sum(int(w.rsplit("=", 1)[1]) for w in rows)
    kept = [f"count={int(w[6:]) + total}" if w.startswith("count=") else w for w in words[2:] if w not in rows]
    return line[:len(line) - len(line.lstrip())] + " ".join(words[:2] + kept)


# no-receivers, but the sites keep their call totals: only the receiver classes go
VARIANTS["no-receivers+count"] = fold_receivers

full = FULL.read_text().splitlines()
OUT.mkdir(exist_ok=True)
for name, f in VARIANTS.items():
    if f is None:
        lines = full[:full.index("# jdk")]
    else:
        lines = [l if not l[:1].isspace() else f(l) for l in full]
        lines = [l for l in lines if l is not None]
    text = "\n".join(lines) + "\n"
    (OUT / f"{name}.profile").write_text(text)
    tokens = sum(len(l.split()) for l in lines)
    print(f"{name:13} {len(lines):6} lines  {tokens:7} tokens  {len(text) / 1e6:5.2f} MB")
print(f"{'full':13} {len(full):6} lines  {sum(len(l.split()) for l in full):7} tokens  {FULL.stat().st_size / 1e6:5.2f} MB")
