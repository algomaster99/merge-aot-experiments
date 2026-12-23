"""Keep only the profile's methods whose class is in a class list, so a dump with both loads no class the list lacks.
A type check or virtual call that saw a class outside the list becomes "classes=many": naming only the other classes
would say the site saw no other.

Usage: python3 filter_profile.py PROFILE CLASSLIST OUT
CLASSLIST is -XX:DumpLoadedClassList output: one class per line ("a/B id: 3 ..."); "#" and "@" lines are skipped."""
import sys
from pathlib import Path

profile, classlist, out = map(Path, sys.argv[1:4])
classes = {l.split()[0] for l in classlist.read_text().splitlines() if l[:1].isalpha()}



def listed(cls):
    """Whether a class named by a fact is in the list. An array ("[La/B;", "[I") counts as its element."""
    element = cls.lstrip("[")
    return element[1:-1] in classes if cls[0] == "[" and element[0] == "L" else cls[0] == "[" or cls in classes


kept, dropped, widened, lines, section, keep = 0, 0, 0, [], None, False
for line in (l for l in profile.read_text().splitlines() if l.strip()):
    if line.startswith("#"):
        section = line  # written before the section's first kept method
    elif not line[:1].isspace():  # a method line, "a/B.m(I)V"
        keep = line.split(".", 1)[0] in classes
        kept, dropped = kept + keep, dropped + (not keep)
        if keep and section:
            lines.append(section)
            section = None
        if keep:
            lines.append(line)
    elif keep:  # a fact of a kept method
        attributes = line.split()[2:]
        named = [c for a in attributes for c in a.split("=", 1)[1].split(",")
                 if a.startswith(("classes=", "dominant=")) and c != "many"]
        if not all(map(listed, named)):
            head = [a for a in line.split() if not a.startswith(("classes=", "dominant="))]
            line = "    " + " ".join([*head, "classes=many"])
            widened += 1
        lines.append(line)
out.write_text("\n".join(lines) + "\n")
print(f"{out}: kept {kept} methods of classes in {classlist.name} ({len(classes)} classes), dropped {dropped}; "
      f"{widened} class sites made classes=many")
