import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
import portable


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.messages = []

    def test_reject_wrong_digest(self):
        asset = dict(name="x", size=1, digest="sha256:"+"0"*64,
                     browser_download_url="https://github.com/a/b/releases/download/tag/x")
        replies = [io.BytesIO(json.dumps({"assets":[asset]}).encode()), io.BytesIO(b"x")]
        with tempfile.TemporaryDirectory() as tmp, patch("portable._open", side_effect=replies):
            with self.assertRaisesRegex(ValueError, "검증 실패"):
                portable._fetch("a/b", "x", Path(tmp)/"x", self.messages.append)

    def test_repair(self):
        def fake(repo, pattern, target, report):
            if pattern.endswith(".zip"):
                with ZipFile(target,"w") as z:
                    for name in ["deno.exe","ffmpeg.exe","ffprobe.exe","other.exe"]:
                        z.writestr("bin/"+name,b"new")
            else:
                target.write_bytes(b"new")

        with tempfile.TemporaryDirectory() as tmp, patch("portable._fetch", side_effect=fake) as fetch:
            root = Path(tmp)
            (root/"ffmpeg.exe").write_bytes(b"keep")
            portable.install(root, self.messages.append)
            self.assertEqual(portable.missing(root), [])
            self.assertEqual((root/"ffmpeg.exe").read_bytes(), b"keep")
            self.assertFalse((root/"other.exe").exists())
            portable.install(root, self.messages.append)
            self.assertEqual(fetch.call_count, 3)

    def test_update_rollback(self):
        def stage(root, report, **kwargs):
            for name in portable.missing(root):
                (root / name).write_bytes(b"latest")

        real = portable.os.replace

        def replace(src, dst):
            if src.name == "deno.exe":
                raise PermissionError("in use")
            real(src, dst)

        with tempfile.TemporaryDirectory() as tmp, patch("portable.install", side_effect=stage):
            root = Path(tmp)
            (root/"yt-dlp.exe").write_bytes(b"old")
            with patch("portable.os.replace", side_effect=replace):
                with self.assertRaises(PermissionError):
                    portable.update(root, self.messages.append)
            self.assertEqual((root/"yt-dlp.exe").read_bytes(), b"old")
            portable.update(root, self.messages.append)
            self.assertFalse(portable.missing(root))
            self.assertEqual((root/"yt-dlp.exe").read_bytes(), b"latest")

    def test_pinned_setup(self):
        with patch("portable._open", side_effect=AssertionError), patch("portable._download") as fetch:
            for repo, pattern, _ in portable.TOOLS:
                portable._fetch(repo, pattern, None, print)
            self.assertEqual(fetch.call_count, 3)

    def test_limit(self):
        from urllib.error import HTTPError
        exc = HTTPError("https://api.github.com",403,"rate limit exceeded",{"Retry-After":"60"},None)
        self.assertIn("재시도 ", portable.tool_error(exc, "한국어"))
