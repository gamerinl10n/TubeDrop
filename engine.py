import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
MODE = "1080p"
LANGUAGE = "한국어"
LANG_CODES = {"한국어": "ko", "English": "en", "简体中文": "zh-CN"}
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
            "--no-color", "--extractor-args", "youtube:lang=" + LANG_CODES.get(LANGUAGE, "ko"),
             "--js-runtimes", "deno:" + str(ROOT / "deno.exe"),
            "--ffmpeg-location", str(ROOT)]


def listing(url):
    target = normalize(url)
    if target.startswith(BASE + "/watch?"):
        return base() + selection(MODE) + ["--no-playlist", "--no-flat-playlist", "--dump-json",
                         "--skip-download", "--", target]
    return base() + ["--flat-playlist", "--lazy-playlist", "--dump-json",
                     "--extractor-args", "youtubetab:approximate_date",
                     "--skip-download", "--", target]


def selection(mode):
    if mode == "자막":
        return []
    if mode == "MP3":
        return ["-f","ba/b"]
    cap = "" if mode == "최고 화질" else "[height<=" + mode[:-1] + "]"
    selector = f"bv*{cap}+ba/b{cap}"
    if cap:
        selector += f"/b[height<=?{mode[:-1]}]"
    return ["-t","mp4","-f",selector]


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
        args += selection(mode)
    if mode != "자막":
        args += ["--progress-template",
                 "download:TD|%(info.format_id)s|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|%(progress.total_bytes_estimate)s|%(progress.speed)s|%(progress.eta)s|0",
                 "--no-simulate", "--print",
                 "before_dl:INFO|%(.{id,title,channel,upload_date,duration,filesize,filesize_approx})j|%(requested_formats.0.filesize,requested_formats.0.filesize_approx|0)s|%(requested_formats.1.filesize,requested_formats.1.filesize_approx|0)s"]
    return args + ["--", BASE + "/watch?v=" + video_id]
