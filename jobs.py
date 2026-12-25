"""Thread-safe TubeDrop queue. emit must enqueue messages, never call widgets directly."""
from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading

import psutil
import engine
from transfer import estimate


def number(value):
    try:
        return max(0, int(float(value)))
    except (ValueError, TypeError, OverflowError):
        return 0


def metadata(row, *, channel_tab=False, flat=False):
    key = row.get("id")
    if not isinstance(key, str) or not engine.VIDEO.fullmatch(key):
        return None
    date = str(row.get("upload_date") or "")
    if not re.fullmatch(r"[0-9]{8}", date):
        stamp = number(row.get("timestamp"))
        date = datetime.fromtimestamp(stamp, timezone.utc).strftime("%Y%m%d") if 0 < stamp < 4102444800 else ""
    duration = number(row.get("duration"))
    size = number(row.get("filesize"))
    estimated = False
    streams = row.get("requested_formats") or []
    if not size and streams:
        parts = [number(stream.get("filesize") or stream.get("filesize_approx"))
                 for stream in streams]
        if all(parts):
            size = sum(parts)
            estimated = any(not number(stream.get("filesize")) for stream in streams)
    if not size:
        size = number(row.get("filesize_approx"))
        estimated = bool(size)
    # The playlist owner is only a reliable fallback on a channel's own Videos tab.
    channel = row.get("channel") or row.get("uploader") or ""
    if channel_tab and not channel:
        channel = row.get("playlist_channel") or row.get("playlist_uploader") or ""
    return dict(id=key, title=row.get("title") or key, channel=channel,
                date=date, date_approx=bool(date and flat), duration=duration,
                size=size, size_estimated=estimated, detailed=not flat,
                thumbnail=f"https://i.ytimg.com/vi/{key}/mqdefault.jpg")


def destination(folder, item, grouping):
    root = Path(folder).resolve()
    if grouping == "none":
        return root
    if grouping == "channel":
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", item.get("channel") or "")[:48].strip(" .")
        if not name or Path(name).is_reserved():
            name = "Unknown"
    elif grouping == "year":
        date = item.get("date") or ""
        name = date[:4] if re.fullmatch("[0-9]{8}", date) else "Unknown"
    else:
        raise ValueError("Invalid grouping")
    dest = (root / name).resolve()
    if dest.parent != root:
        raise ValueError("Unsafe output folder")
    return dest


def command(key, dest, mode, naming):
    args = engine.download(key, dest, mode)
    prefix = {"title": "", "date": "%(upload_date|Unknown)s - ",
              "channel": "%(channel|Unknown).36s - "}[naming]
    i = args.index("-o") + 1
    args[i] = prefix + args[i].replace("110s", "85s")
    return args


def matches_output(p, key, mode):
    tag = engine.MODES[mode]
    pattern = re.escape(f"[{key}] {tag}") + {
        "mp3": r"\.mp3", "subs": r"\.[\w.-]+\.srt"
    }.get(tag, r"\.mp4") + "$"
    try:
        return bool(re.search(pattern,p.name) and not p.is_symlink() and p.is_file() and p.stat().st_size>0)
    except OSError:
        return False


def output_file(dest,key,mode):
    return next((p for p in dest.iterdir() if matches_output(p,key,mode)),None)


def complete(dest, key, mode):
    return output_file(dest,key,mode) is not None


def terminate(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        killer = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        try:
            subprocess.run([str(killer), "/PID", str(proc.pid), "/T", "/F"],
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=8,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if proc.poll() is None:
        proc.kill()


def verification_required(message):
    text = str(message).casefold().replace("’", "'")
    return "sign in to confirm" in text or "not a bot" in text


class Queue:
    def __init__(self, emit):
        self.emit = emit
        self.lock = threading.RLock()
        self.pending = deque()
        self.active = {}
        self.tokens = {}
        self.held = {}
        self.frozen = {}
        self.keys = set()
        self.limit = 1
        self.paused = False

    def busy(self):
        with self.lock:
            return bool(self.active or (self.pending and not self.paused))

    def add(self, urls):
        with self.lock:
            for url in urls:
                self.pending.append(("", url))
            self._pump()

    def details(self, ids):
        keys = list(dict.fromkeys(ids))
        if any(not engine.VIDEO.fullmatch(key) for key in keys):
            raise ValueError("Invalid video ID")
        self.add([engine.BASE + "/watch?v=" + key for key in keys])

    def save(self, items, folder, mode, workers, naming, grouping):
        with self.lock:
            self.limit = min(3, max(1, int(workers)))
            for item in items:
                key = item["id"]
                if key in self.keys:
                    continue
                if not engine.VIDEO.fullmatch(key):
                    raise ValueError("Invalid video ID")
                self.keys.add(key)
                self.pending.append((key, (dict(item), folder, mode, naming, grouping)))
                self.emit("status", key, "queued")
            self._pump()

    def control(self, key, action):
        with self.lock:
            if not key or key not in self.keys:
                return
            if key in self.held:
                if action == "resume":
                    self.pending.appendleft((key,self.held.pop(key)))
                    self.emit("status",key,"queued")
                    self._pump()
                elif action == "stop":
                    self.held.pop(key)
                    self.keys.discard(key)
                    self.emit("status",key,"stopped")
                return
            for entry in self.pending:
                if entry[0] == key:
                    if action in ("pause","stop"):
                        self.pending.remove(entry)
                        self.held[key] = entry[1]
                        self.emit("status",key,"paused")
                        if action == "stop":
                            self.control(key,"stop")
                    return
            token = self.tokens.get(key)
            proc = self.active.get(token)
            if action == "stop" and token:
                token.set()
                if proc is not None:
                    threading.Thread(target=terminate,args=(proc,),daemon=True).start()
            elif action == "resume" and key in self.frozen:
                self._thaw(key)
                self.emit("status",key,"running")
            elif action == "pause" and key not in self.frozen and proc is not None and proc.poll() is None:
                self.frozen[key] = []
                try:
                    root = psutil.Process(proc.pid)
                    root.suspend()
                    self.frozen[key].append(root)
                    for child in root.children(recursive=True):
                        child.suspend()
                        self.frozen[key].append(child)
                    self.emit("status",key,"paused")
                except psutil.Error as exc:
                    self._thaw(key)
                    self.emit("error",key,str(exc))

    def _thaw(self,key):
        while self.frozen.get(key):
            try:
                self.frozen[key][-1].resume()
            except psutil.NoSuchProcess:
                pass
            self.frozen[key].pop()
        self.frozen.pop(key,None)

    def cancel(self):
        with self.lock:
            self.paused = False
            for key in list(self.held):
                self.control(key,"stop")
            for token in self.active:
                token.set()
            while self.pending:
                key, _ = self.pending.popleft()
                if key:
                    self.keys.discard(key)
                    self.emit("status", key, "stopped")
            for proc in self.active.values():
                if proc is not None:
                    threading.Thread(target=terminate, args=(proc,), daemon=True).start()

    def resume(self):
        with self.lock:
            self.paused = False
            self._pump()

    def _pump(self):
        if self.paused:
            return
        while self.pending and len(self.active) < self.limit:
            key, task = self.pending.popleft()
            token = threading.Event()
            if key:
                self.tokens[key] = token
            self.active[token] = None
            threading.Thread(target=self._run, args=(token, key, task), daemon=True).start()

    def _run(self, token, key, task):
        stop = token
        result = "failed"
        try:
            if key:
                self.emit("status", key, "running")
                item, folder, mode, naming, grouping = task
                dest = destination(folder, item, grouping)
                dest.mkdir(parents=True, exist_ok=True)
                saved = output_file(dest,key,mode)
                if saved:
                    self.emit("saved",key,(mode,str(saved)))
                    result = "exists"
                    return
                required = estimate(item,mode)
                if shutil.disk_usage(dest).free < required + 16 * 1024**2:
                    raise OSError("Insufficient disk space")
                args = command(key, dest, mode, naming)
            else:
                list_mode = engine.MODE
                args = engine.listing(task)
                flat = "--flat-playlist" in args
                channel_tab = flat and args[-1].endswith("/videos")
            with self.lock:
                if stop.is_set():
                    return
                proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        encoding="utf-8", errors="replace",
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                self.active[token] = proc
            last = ""
            with proc:
                for raw in proc.stdout:
                    if stop.is_set():
                        continue
                    line = raw.strip()
                    if not key and line.startswith("{"):
                        row = metadata(json.loads(line), channel_tab=channel_tab, flat=flat)
                        if row:
                            if not flat:
                                row["size_mode"] = list_mode
                            self.emit("item", row["id"], row)
                    elif key and line.startswith("INFO|"):
                        payload, a, b = line[5:].rsplit("|",2)
                        row = metadata(json.loads(payload))
                        if row:
                            if number(a) and number(b):
                                row["size"] = number(a)+number(b)
                            row["size_mode"] = mode
                            self.emit("item",key,row)
                            self.emit("plan",key,row["size"])
                    elif key and line.startswith("TD|"):
                        self.emit("progress",key,line)
                    elif key and line.startswith("[download]") and "%" in line:
                        self.emit("progress", key, line[10:].strip()[:150])
                    elif line:
                        last = line[:400]
                if proc.wait():
                    raise RuntimeError(last or f"yt-dlp error {proc.returncode}")
            saved = output_file(dest,key,mode) if key else None
            if key and not saved:
                if mode == "자막":
                    result = "nosubs"
                    return
                raise OSError("Output file missing or empty")
            if key:
                self.emit("saved",key,(mode,str(saved)))
            result = "done"
        except Exception as exc:
            if not stop.is_set():
                with self.lock:
                    if not stop.is_set():
                        if verification_required(exc):
                            self.paused = True
                            self.emit("verify", key, engine.BASE + "/watch?v=" + key if key else task)
                        self.emit("error", key, str(exc))
        finally:
            with self.lock:
                del self.active[token]
                self.tokens.pop(key,None)
                self.frozen.pop(key,None)
                if key:
                    self.keys.discard(key)
                    self.emit("status", key, "stopped" if stop.is_set() else result)
                self._pump()
