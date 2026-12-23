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
ui.root.destroy()
print("PASS: lookup failure count, retained URL and localized empty state")
