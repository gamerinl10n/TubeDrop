import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
BASE = "https://www.youtube.com"
VIDEO = re.compile(r"[a-zA-Z0-9_-]{11}")
MODES = {"1080p":"1080p", "720p":"720p", "최고 화질":"best", "MP3":"mp3", "자막":"subs"}


def normalize(raw):
    u = urlsplit(raw)
    host = u.netloc.lower()
    path = u.path.rstrip("/")
    q = parse_qs(u.query)
    if u.scheme not in ("https", "http"):
        raise ValueError("http 또는 https 링크를 넣어 주세요.")
    vid = ""
    if host == "youtu.be":
        vid = path[1:]
    elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
        if path == "/watch":
            vid = q.get("v", [""])[0]
        elif re.fullmatch(r"/(?:shorts|live|embed)/[\w-]+", path):
            vid = path.rsplit("/", 1)[1]
        elif path == "/playlist":
            pid = q.get("list", [""])[0]
            if re.fullmatch(r"[a-zA-Z0-9_-]+", pid):
                return BASE + "/playlist?list=" + pid
        elif re.fullmatch(r"/(?:@[\w.-]+|(?:channel|user|c)/[\w.-]+)(?:/videos)?", path):
            return BASE + path.removesuffix("/videos") + "/videos"
    if VIDEO.fullmatch(vid):
        return BASE + "/watch?v=" + vid
    raise ValueError("지원하지 않는 YouTube 링크입니다. " + raw[:60])


def parse_urls(text):
    links = list(dict.fromkeys(normalize(s) for s in text.split()))
    if not links:
        raise ValueError("YouTube 링크를 입력해 주세요.")
    return links


def base():
    return [str(ROOT / "yt-dlp.exe"), "--ignore-config", "--encoding", "utf-8",
            "--no-color", "--js-runtimes", "deno:" + str(ROOT / "deno.exe"),
            "--ffmpeg-location", str(ROOT)]


def listing(url):
    return base() + ["--flat-playlist", "--lazy-playlist", "--dump-json",
                     "--skip-download", "--", normalize(url)]


def download(video_id, folder, mode):
    if not VIDEO.fullmatch(video_id) or mode not in MODES:
        raise ValueError("영상 ID 또는 저장 형식을 확인해 주세요.")
    tag = MODES[mode]
    dest = Path(folder).resolve()
    args = base() + [
        "--no-playlist", "--windows-filenames", "--no-overwrites",
        "--newline", "--progress", "--retries", "3", "--fragment-retries", "3",
        "-P", str(dest), "-o", "%(title).110s [%(id)s] " + tag + ".%(ext)s",
    ]
    if mode == "MP3":
        args += ["-x", "--audio-format", "mp3", "--audio-quality", "0"]
    elif mode == "자막":
        args += ["--skip-download", "--write-subs", "--write-auto-subs",
                 "--sub-langs", "ko.*,en.*", "--convert-subs", "srt"]
    else:
        cap = "" if tag == "best" else "[height<=" + tag[:-1] + "]"
        selector = f"bv*{cap}+ba/b{cap}"
        if cap:
            # Direct MP4 sources can omit height until the media is opened.
            selector += f"/b[height<=?{tag[:-1]}]"
        args += ["-t", "mp4", "-f", selector]
    return args + ["--", BASE + "/watch?v=" + video_id]
