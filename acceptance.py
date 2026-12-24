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
            assert any(e[0]=="progress" and e[2].startswith("TD|") for e in events), events[-6:]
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

