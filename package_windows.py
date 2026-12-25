"""Create release ZIPs and check extracted tools without GitHub API access."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile
from unittest.mock import patch
import zipfile
import portable

dist = Path("dist")
out = Path("packages")
out.mkdir(exist_ok=True)
sources = out / f"TubeDrop-{portable.VERSION}-Helper-Sources.zip"
with zipfile.ZipFile(sources, "w") as z:
    for name, url in {
        "ffmpeg.tar.gz":"https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/74e4393595",
        "yt-dlp.tar.gz":"https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp.tar.gz",
        "deno.tar.gz":"https://codeload.github.com/denoland/deno/tar.gz/refs/tags/v2.9.10"
    }.items():
        with portable._open(url) as r, z.open(name,"w") as f:
            shutil.copyfileobj(r, f)

notices = {
    "GPL-3.0.txt":"https://raw.githubusercontent.com/FFmpeg/FFmpeg/n9.1/COPYING.GPLv3",
    "yt-dlp-LICENSE.txt":"https://raw.githubusercontent.com/yt-dlp/yt-dlp/2026.12.12/LICENSE",
    "Deno-LICENSE.txt":"https://raw.githubusercontent.com/denoland/deno/v2.9.10/LICENSE.md",
}
manifest = json.dumps(portable.PINNED,indent=2)
license_files = {}
for name,url in notices.items():
    with portable._open(url) as r:
        license_files[name] = r.read()
for edition in ["Full","Lite"]:
    target = out / f"TubeDrop-{portable.VERSION}-Windows-x64-{edition}.zip"
    with zipfile.ZipFile(target,"w",zipfile.ZIP_DEFLATED) as z:
        for name in ["README.md","LICENSE","CHANGELOG.md","NOTICES.txt","HELPERS.md"]:
            z.write(name)
        for file in (dist/"TubeDrop").rglob("*"):
            if file.is_file():
                z.write(file,file.relative_to(dist/"TubeDrop"))
        if edition=="Full":
            z.writestr("licenses/releases.json",manifest)
            for name,data in license_files.items():
                z.writestr("licenses/"+name,data)
            for _,_,names in portable.TOOLS:
                for name in names:
                    z.write(dist/name,name)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(target) as z:
        z.extractall(tmp)
        root = Path(tmp)
        if edition=="Full":
            assert not portable.missing(root)
            with patch("portable._open",side_effect=AssertionError):
                portable.install(root, print)
            for name in ["yt-dlp","deno","ffmpeg","ffprobe"]:
                flag = "-version" if name.startswith("ff") else "--version"
                subprocess.run([root/(name+".exe"),flag],check=True,stdout=subprocess.DEVNULL)
        else:
            assert len(portable.missing(root))==4
        subprocess.run([root/"TubeDrop.exe","--smoke"],cwd=root,check=True,timeout=60)
        print("ZIP PASS",edition,target.stat().st_size)
with (out/"SHA256SUMS.txt").open("w",encoding="ascii",newline="\n") as sums:
    for path in sorted(out.glob("*.zip")):
        with path.open("rb") as f:
            line = hashlib.file_digest(f,"sha256").hexdigest()+"  "+path.name
            print(line)
            print(line,file=sums)
