"""Collect licenses for runtime components shipped inside the frozen app."""
from pathlib import Path
from importlib.metadata import distribution
import sys

base = Path(sys.base_prefix)
notices = []
for name, path in [("Python",base/"LICENSE.txt"),("Tcl",base/"tcl/tcl8.6/license.terms"),
                   ("Tk",base/"tcl/tk8.6/license.terms")]:
    if path.is_file():
        notices.append(name+"\n"+path.read_text(encoding="utf-8", errors="replace"))
for name in ["psutil", "Pillow", "PySide6-Essentials", "shiboken6", "pyinstaller"]:
    package = distribution(name)
    for path in package.files or []:
        if path.name.lower().startswith(("license", "copying", "notice","lgpl","gpl")) and path.suffix in ("",".txt",".md",".html"):
            notices.append(name + " " + str(path) + "\n" +
                           path.locate().read_text(encoding="utf-8", errors="replace"))
Path("NOTICES.txt").write_text("\n\n".join(notices), encoding="utf-8")

from urllib.request import urlopen
with Path("NOTICES.txt").open("a", encoding="utf-8") as out:
    out.write("""
TubeDrop uses unmodified Qt 6.9.3, PySide6 and Shiboken6 shared libraries under LGPLv3.
Replace the corresponding DLLs in _internal with interface-compatible versions.
Reverse engineering for debugging modifications to these libraries is permitted.
Sources: https://download.qt.io/archive/qt/6.9/6.9.3/single/
https://download.qt.io/archive/qtforpython/pyside6/PySide6-6.9.3-src/
""")
    for name in ["LGPL-3.0-only","GPL-3.0-only"]:
        with urlopen("https://raw.githubusercontent.com/qt/qtbase/v6.9.3/LICENSES/"+name+".txt",timeout=45) as r:
            out.write(r.read().decode("utf-8"))
