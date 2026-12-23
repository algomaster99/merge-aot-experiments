"""Which classes belong to the JDK: merge_profiles.py and merge_classlists.py leave them out of what the tests give."""
import subprocess
from pathlib import Path

PROXIES = ("jdk/proxy", "com/sun/proxy/")  # generated: jdk/proxy1/$Proxy5, com/sun/proxy/jdk/proxy1/$Proxy3


def jdk_class_test(java_home):
    """Returns a function that says whether a class (java/lang/String) is the JDK's.
    It goes by package, not by class, so that classes the JVM generates in a JDK package (lambdas, lambda forms) count.
    The packages are those of the JDK's runtime image, so a library's own javax/... or org/w3c/... package is not one."""
    home = Path(java_home)
    listing = subprocess.run([home / "bin/jimage", "list", home / "lib/modules"], capture_output=True, text=True, check=True).stdout
    entries = (line.strip() for line in listing.splitlines())
    packages = {e.rpartition("/")[0] for e in entries if e.endswith(".class") and "/" in e}
    if "java/lang" not in packages:
        raise SystemExit(f"no JDK classes found in {home}/lib/modules")
    return lambda name: name.rpartition("/")[0] in packages or name.startswith(PROXIES)
