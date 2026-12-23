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
for name in ["Pillow", "tkinterdnd2", "pyinstaller"]:
    package = distribution(name)
    for path in package.files or []:
        if path.name.lower().startswith(("license", "copying", "notice")):
            notices.append(name + " " + str(path) + "\n" +
                           path.locate().read_text(encoding="utf-8", errors="replace"))
Path("NOTICES.txt").write_text("\n\n".join(notices), encoding="utf-8")
