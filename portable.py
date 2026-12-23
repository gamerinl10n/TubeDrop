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
    return urlopen(Request(url, headers={"User-Agent": "TubeDrop/0.2"}), timeout=45)


def _fetch(repo, pattern, target, report):
    with _open(f"https://api.github.com/repos/{repo}/releases/latest") as response:
        assets = json.load(response)["assets"]
    matches = [a for a in assets if fnmatchcase(a["name"], pattern)]
    if len(matches) != 1:
        raise ValueError(f"{repo} 배포 파일을 확인할 수 없습니다.")
    asset = matches[0]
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


def install(root, report):
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        pending = []
        for repo, pattern, names in TOOLS:
            needed = [name for name in names if not (root / name).is_file()]
            if not needed:
                continue
            report(f"{repo} 최신 배포 확인 중…")
            payload = stage / (names[0] + ".payload")
            _fetch(repo, pattern, payload, report)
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


VERSION = "1.1.0"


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
        install(stage, report)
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
