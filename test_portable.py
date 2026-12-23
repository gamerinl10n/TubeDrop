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
