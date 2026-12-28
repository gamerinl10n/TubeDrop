"""Download missing tools from upstream GitHub releases on user request."""
import hashlib
import json
import os
import re
import shutil
import tempfile
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from urllib.request import Request, urlopen
from zipfile import ZipFile

TOOLS = (
    ("yt-dlp/yt-dlp", "yt-dlp.exe", ("yt-dlp.exe",)),
    ("denoland/deno", "deno-x86_64-pc-windows-msvc.zip", ("deno.exe",)),
    ("GyanD/codexffmpeg", "ffmpeg-*-essentials_build.zip", ("ffmpeg.exe", "ffprobe.exe")),
)


def missing(root):
    return [name for _, _, names in TOOLS for name in names if not (root / name).is_file()]


def _open(url):
    return urlopen(Request(url, headers={"User-Agent": f"TubeDrop/{VERSION}"}), timeout=45)


PINNED = {
    "GyanD/codexffmpeg": {
        "browser_download_url": "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip",
        "digest": "sha256:b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
        "size": 119467219
    },
    "yt-dlp/yt-dlp": {
        "browser_download_url": "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp.exe",
        "digest": "sha256:4ecf269cf8d492df9a1e5c8b52658a2b531bb18cb7739045229707fa3d8c76b6",
        "size": 23676803
    },
    "denoland/deno": {
        "browser_download_url": "https://github.com/denoland/deno/releases/download/v2.9.10/deno-x86_64-pc-windows-msvc.zip",
        "digest": "sha256:a450f28de01bcad49005eb4a1963883e871c19a0a1f642292882e5d079f3482d",
        "size": 44231544
    }
}


def _fetch(repo, pattern, target, report):
    if repo in PINNED:
        return _download(repo, PINNED[repo], target, report)
    return _latest(repo, pattern, target, report)


def _latest(repo, pattern, target, report):
    with _open(f"https://api.github.com/repos/{repo}/releases/latest") as response:
        assets = json.load(response)["assets"]
    matches = [a for a in assets if fnmatchcase(a["name"], pattern)]
    if len(matches) != 1:
        raise ValueError(f"{repo} 배포 파일을 확인할 수 없습니다.")
    return _download(repo, matches[0], target, report)


def _download(repo, asset, target, report):
    digest = asset.get("digest") or ""
    url = asset["browser_download_url"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError(f"{repo} SHA-256 정보가 없습니다.")
    if not url.lower().startswith(f"https://github.com/{repo}/releases/download/".lower()):
        raise ValueError(f"{repo} 다운로드 주소가 올바르지 않습니다.")
    sha = hashlib.sha256()
    size = 0
    with _open(url) as response, target.open("xb") as out:
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > asset["size"]:
                raise ValueError(f"{repo} 파일 크기 초과")
            sha.update(chunk)
            out.write(chunk)
            report(f"{repo} 다운로드 중  {size * 100 // asset['size']}%")
    if size != asset["size"] or "sha256:" + sha.hexdigest() != digest:
        raise ValueError(f"{repo} 다운로드 검증 실패")


def install(root, report, *, latest=False):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        pending = []
        for repo, pattern, names in TOOLS:
            needed = [name for name in names if not (root / name).is_file()]
            if not needed:
                continue
            report(f"{repo} 배포 파일 확인 중…")
            payload = stage / (names[0] + ".payload")
            (_latest if latest else _fetch)(repo, pattern, payload, report)
            if pattern.endswith(".zip"):
                with ZipFile(payload) as archive:
                    for name in needed:
                        entries = [e for e in archive.infolist() if not e.is_dir()
                                   and PurePosixPath(e.filename).name == name]
                        if len(entries) != 1:
                            raise ValueError(f"{name} 압축 파일 구성 오류")
                        with archive.open(entries[0]) as src, (stage / name).open("xb") as dst:
                            shutil.copyfileobj(src, dst, 1024 * 1024)
            else:
                payload.rename(stage / needed[0])
            pending.extend(needed)
        report("파일 배치 중…")
        for name in pending:
            if not os.path.lexists(root / name):
                os.rename(stage / name, root / name)
            if not (root / name).is_file():
                raise FileExistsError(root / name)


VERSION = "1.6.0"


def check_app():
    with _open("https://api.github.com/repos/gamerinl10n/TubeDrop/releases/latest") as response:
        tag = json.load(response)["tag_name"]
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        return ""
    return tag if tuple(map(int, tag[1:].split("."))) > tuple(map(int, VERSION.split("."))) else ""


def _digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def update(root, report):
    """Compare against clean upstream builds, restoring replaced tools on error."""
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        install(stage, report, latest=True)
        changes = []
        for _, _, names in TOOLS:
            for name in names:
                current = root / name
                if current.is_symlink():
                    raise ValueError(f"{name} 링크는 교체할 수 없습니다.")
                if current.exists() and _digest(current) == _digest(stage / name):
                    continue
                backup = stage / (name + ".old") if current.exists() else None
                if backup:
                    shutil.copyfile(current, backup)
                changes.append((current, backup))
        report(f"검증 완료 · 교체할 파일 {len(changes)}개")
        applied = []
        try:
            for current, backup in changes:
                os.replace(stage / current.name, current)
                applied.append((current, backup))
        except OSError:
            for current, backup in reversed(applied):
                if backup:
                    os.replace(backup, current)
                else:
                    current.unlink(missing_ok=True)
            raise

def tool_error(exc, lang):
    from datetime import datetime, timedelta, timezone
    from urllib.error import HTTPError
    if not isinstance(exc, HTTPError):
        return str(exc)
    i = {"English": 1, "简体中文": 2}.get(lang, 0)
    h = exc.headers or {}
    if exc.code == 429 or (exc.code == 403 and (h.get("X-RateLimit-Remaining") == "0"
            or h.get("Retry-After") or "rate limit" in str(exc.reason).lower())):
        msg = ("GitHub 요청 한도 초과. 전체판을 사용하거나 나중에 재시도하세요.",
               "GitHub rate limit reached. Use Full or retry later.",
               "GitHub 请求已达上限，请使用完整版或稍后重试。")[i]
        try:
            now = datetime.now(timezone.utc)
            at = (now + timedelta(seconds=int(h["Retry-After"])) if h.get("Retry-After")
                  else datetime.fromtimestamp(int(h.get("X-RateLimit-Reset","")), timezone.utc))
            if at > now:
                msg += (" 재시도 ", " Retry ", " 重试时间 ")[i] + at.astimezone().strftime("%m-%d %H:%M")
        except (ValueError, OverflowError, OSError):
            pass
        return msg
    return ("도구 서버 요청 실패", "Tool server request failed", "工具服务器请求失败")[i] + f" (HTTP {exc.code})"

def fetch_app(tag, folder):
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+",tag):
        raise ValueError("Invalid release")
    name=f"TubeDrop-{tag[1:]}-Windows-x64-Full.zip"
    base=f"https://github.com/gamerinl10n/TubeDrop/releases/download/{tag}/"
    folder.mkdir(parents=True,exist_ok=True)
    target=folder/name
    with _open(base+"SHA256SUMS.txt") as src:
        lines=src.read(16384).decode("ascii").splitlines()
    digest=next((line[:64] for line in lines if re.fullmatch("[a-f0-9]{64}  "+re.escape(name),line)),None)
    if not digest:
        raise ValueError("Missing checksum")
    if target.exists():
        if target.is_file() and _digest(target).hex()==digest:
            return target
        raise FileExistsError(str(target))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        part=Path(tmp)/name
        with _open(base+name) as src, part.open("xb") as out:
            shutil.copyfileobj(src,out)
        if _digest(part).hex()!=digest:
            raise ValueError("ZIP checksum mismatch")
        part.rename(target)
    return target
