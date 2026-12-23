"""Exercise the download queue using only generated media on loopback."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import tempfile
import threading
import time
from unittest.mock import patch

import engine
import jobs

tools = Path("dist").resolve()
engine.ROOT = tools
events = []
queue = jobs.Queue(lambda *event: events.append(event))
item = dict(id="abcdefghijk", title="Fixture", channel="TubeDrop", date="20261223",
            size=0, duration=2, thumbnail="")
command = jobs.command


def save(expected, mode="720p"):
    events.clear()
    queue.save([item], str(dest), mode, 1, "title", "none")
    deadline = time.monotonic() + 60
    while queue.busy() and time.monotonic() < deadline:
        time.sleep(.1)
    if queue.busy():
        queue.cancel()
        raise RuntimeError("Download timed out")
    print(mode, expected, events[-4:])
    if ("status", item["id"], expected) not in events:
        raise AssertionError(events[-10:])


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    dest = root / "저장 폴더"
    dest.mkdir()
    source = root / "abcdefghijk.mp4"
    subprocess.run([tools/"ffmpeg.exe", "-loglevel","error", "-f","lavfi","-i",
                    "testsrc2=size=320x180:rate=24", "-f","lavfi","-i","sine=frequency=440",
                    "-t","2","-c:v","libx264","-c:a","aac",source], check=True)
    with ThreadingHTTPServer(("127.0.0.1",0), partial(SimpleHTTPRequestHandler, directory=tmp)) as web:
        threading.Thread(target=web.serve_forever, daemon=True).start()

        def local(*args, **kwargs):
            argv = command(*args, **kwargs)
            argv[-1] = f"http://127.0.0.1:{web.server_port}/{source.name}"
            argv[argv.index("-o")+1] = argv[argv.index("-o")+1].replace("%(id)s", item["id"])
            return argv

        with patch.object(jobs, "command", local):
            save("done")
            saved = next(dest.rglob("*.mp4"))
            subprocess.run([tools/"ffmpeg.exe","-v","error","-xerror","-i", saved,
                            "-f","null","-"], check=True)
            save("exists")
            saved.unlink()
            save("done")
            save("done","MP3")
            mp3 = next(dest.rglob("*.mp3"))
            subprocess.run([tools/"ffprobe.exe","-v","error","-show_format",mp3],check=True)
        web.shutdown()
print("PASS: loopback download, decode, duplicate, recovery, MP3")

# Temporary, isolated PR desktop check. Media stays on the ephemeral runner.
import tkinter as tk
import base64, io, os
from PIL import ImageGrab
with patch.object(tk.Tk, "mainloop", lambda *_: None):
    import TubeDrop as ui
ui.ROOT = tools
ui.prefs["dest"] = str(Path(os.environ["RUNNER_TEMP"]) / "NDC")
ui.prefs["mode"] = "720p"
key = "xBc7Nnc5tMM"
ui.entry.insert("1.0", "https://www.youtube.com/watch?v="+key)

def pump(seconds):
    end = time.monotonic()+seconds
    while time.monotonic()<end:
        ui.root.update()
        time.sleep(.04)
        if not ui.work.busy() and ui.incoming.empty() and not ui.setup:
            time.sleep(.2)
            ui.root.update()
            return
    ui.work.cancel()
    raise TimeoutError()

def snap(tag):
    ui.root.update()
    r = ui.root
    x,y = r.winfo_rootx(),r.winfo_rooty()
    im = ImageGrab.grab((x,y,x+r.winfo_width(),y+r.winfo_height()))
    im.thumbnail((900,700))
    buf = io.BytesIO()
    im.convert("RGB").save(buf,"JPEG",quality=68)
    data = base64.b64encode(buf.getvalue()).decode()
    for i in range(0,len(data),3000):
        print(f"FRAME{tag}:",data[i:i+3000])
    def check(w):
        for child in w.winfo_children():
            if child.winfo_class() in ("TButton","TCombobox") and (not child.winfo_ismapped() or child.winfo_width()+2<child.winfo_reqwidth()):
                print("CLIPPED",tag,child,child.winfo_width(),child.winfo_reqwidth(),child.cget("text") if child.winfo_class()=="TButton" else "")
            check(child)
    check(r)

ui.root.geometry("1080x740+0+0")
pump(2)
ui.act("load")
pump(100)
print("NDC LIST",len(ui.records),ui.errors[-1:])
if key in ui.records:
    ui.toggle(key)
    ui.act("save")
    pump(270)
    print("NDC RESULT",ui.records[key]["title"],ui.records[key]["status"],ui.errors[-1:])
    for video in Path(ui.prefs["dest"]).glob("*.mp4"):
        print("NDC BYTES",video.stat().st_size)
        subprocess.run([tools/"ffprobe.exe","-v","error","-show_entries","stream=codec_name,width,height,duration",video],check=True)
snap("A")
ui.prefs.update(lang="English",dark=True)
ui.build()
ui.root.geometry("940x620+0+0")
pump(2)
snap("B")
ui.root.destroy()
