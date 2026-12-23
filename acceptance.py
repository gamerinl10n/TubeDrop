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

# Exercise the lookup error state without a live service or user data.
import tkinter as tk
import sys
with patch.object(tk.Tk, "mainloop", lambda *_: None), patch.object(sys, "argv", ["TubeDrop", "--smoke"]):
    import TubeDrop as ui

for timer in ui.root.tk.call("after", "info"):
    ui.root.after_cancel(timer)
ui.root.geometry("940x620+0+0")
link = "https://youtu.be/abcdefghijk"
ui.entry.insert("1.0", link)
with patch.object(ui.portable, "missing", return_value=[]), patch.object(ui.work, "add"):
    ui.act("load")
ui.incoming.put(("error", "", "Sign in to confirm you’re not a bot"))
ui.poll()
ui.root.update_idletasks()
assert ui.note.get().startswith("조회 실패 1")
assert "본인 확인" in ui.explanation.cget("text")
assert ui.entry.get("1.0","end-1c") == link
assert ui.hint.winfo_ismapped()
for language in ui.LANG:
    ui.prefs["lang"] = language
    ui.build(link)
    ui.root.update_idletasks()
    assert ui.hint.winfo_ismapped()
    assert ui.hint.winfo_reqwidth() < ui.tree.winfo_width()
import io,base64
from PIL import ImageGrab
def capture(tag):
    r=ui.root
    r.update()
    x,y=r.winfo_rootx(),r.winfo_rooty()
    img=ImageGrab.grab((x,y,x+r.winfo_width(),y+r.winfo_height()))
    img.thumbnail((920,660))
    buf=io.BytesIO()
    img.convert("RGB").save(buf,"JPEG",quality=74)
    data=base64.b64encode(buf.getvalue()).decode()
    for i in range(0,len(data),3000):
        print(f"FRAME{tag}:",data[i:i+3000])
    def audit(w):
        for c in w.winfo_children():
            if c is not ui.verify_btn and c.winfo_class() in ("Button","TCombobox"):
                if not c.winfo_ismapped() or c.winfo_height()<c.winfo_reqheight()-3 or c.winfo_width()<c.winfo_reqwidth()-3:
                    raise AssertionError((tag,c,c.winfo_width(),c.winfo_height()))
            audit(c)
    audit(r)
    assert sum(ui.tree.column(k,"width") for k in ("#0", *ui.tree["columns"])) <= ui.tree.winfo_width()+2
ui.lookup_errors.clear()
ui.note.set("")
ui.prefs.update(lang="한국어",dark=False)
ui.build()
capture("A")
ui.prefs.update(lang="English",dark=True)
ui.root.geometry("1120x668+0+0")
ui.note.set("")
ui.build(link)
for i,title in enumerate(["Localizing games for global players","Building immersive worlds","Designing a soundscape","Art direction and lighting"]):
    key = f"abcdefghij{i}"
    ui.records[key]=dict(id=key,title=title,channel="Demo",duration=1830+i*120,date="20260617",size=320000000,status="idle")
    ui.pictures[key]=ui.icon("logo","#3454ff",32)
    if i%2==0:
        ui.selected.add(key)
ui.draw()
capture("B")
ui.root.destroy()
print("PASS: lookup failure count, retained URL and localized empty state")

# One explicit Windows integration probe, no browser identity or stored credentials.
events.clear()
live = jobs.Queue(lambda *e: events.append(e))
def wait_live():
    deadline = time.monotonic()+240
    while live.busy() and time.monotonic() < deadline:
        time.sleep(.2)
    if live.busy():
        live.cancel()
        raise TimeoutError()
    if live.paused:
        assert any(e[0]=="verify" for e in events)
        print("LIVE: verification requested; queue paused")
        raise RuntimeError("YouTube verification required")
    for e in events:
        if e[0]=="error":
            raise RuntimeError(e[2][:160])
with tempfile.TemporaryDirectory() as tmp:
    live.add(["https://www.youtube.com/watch?v=xBc7Nnc5tMM"])
    wait_live()
    video = next(e[2] for e in events if e[0]=="item" and e[1]=="xBc7Nnc5tMM")
    live.save([video],tmp,"720p",1,"title","none")
    wait_live()
    path = next(Path(tmp).glob("*.mp4"))
    print("LIVE:",path.name,path.stat().st_size)
    subprocess.run([tools/"ffprobe.exe","-v","error","-show_entries","stream=codec_name,width,height,duration",path],check=True)
    subprocess.run([tools/"ffmpeg.exe","-v","error","-xerror","-i",path,"-map","0:v:0","-map","0:a:0","-f","null","-"],check=True)
    print("LIVE: decoded audio and video")
