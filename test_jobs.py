import sys
import tempfile
import time
import threading
from pathlib import Path
import unittest
from unittest.mock import patch

import jobs


class QueueTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.events = []
        self.queue = jobs.Queue(lambda *parts: self.events.append(parts))
        self.key = "abcdefghijk"
        self.item = {"id": self.key, "channel": "../test", "date": "20260202"}

    def wait_idle(self):
        end = time.monotonic() + 12
        while self.queue.busy() and time.monotonic() < end:
            time.sleep(.02)
        self.assertFalse(self.queue.busy())

    def save(self, rows):
        self.queue.save(rows, str(self.root), "720p", 1, "title", "none")

    def test_output_detection(self):
        args = jobs.command(self.key, self.root, "720p", "date")
        self.assertNotIn("--download-archive", args)
        self.assertEqual(jobs.destination(self.root, self.item, "channel").parent, self.root)
        self.assertEqual(jobs.destination(self.root, self.item, "year").name, "2026")
        name = self.root / "Title [abcdefghijk] 720p.mp4"
        name.touch()
        self.assertFalse(jobs.complete(self.root, self.key, "720p"))
        name.write_bytes(b"saved")
        self.save([self.item])
        self.wait_idle()
        self.assertIn(("status", self.key, "exists"), self.events)
        name.unlink()
        self.assertFalse(jobs.complete(self.root, self.key, "720p"))

    def test_missing_file_is_not_success(self):
        with patch("jobs.command", return_value=[sys.executable, "-c", "pass"]):
            self.save([self.item])
            self.wait_idle()
        self.assertIn(("status", self.key, "failed"), self.events)

    def test_cancel_and_resume(self):
        started = threading.Event()
        def emit(*parts):
            self.events.append(parts)
            if parts[0] == "progress":
                started.set()
        self.queue.emit = emit
        code = "import time; print('[download] 1%', flush=True); time.sleep(20)"
        with patch("jobs.command", return_value=[sys.executable, "-c", code]):
            self.save([self.item])
            self.assertTrue(started.wait(8))
            self.save([{"id":"12345678901"}])
            self.queue.cancel()
            self.wait_idle()
        self.assertIn(("status", self.key, "stopped"), self.events)
        self.assertIn(("status", "12345678901", "stopped"), self.events)
        with patch("engine.listing", return_value=[sys.executable, "-c",
                "import json; print(json.dumps({'id':'abcdefghijk','duration':10}))"]):
            self.queue.add(["test"])
            self.wait_idle()
        self.assertTrue(any(e[0]=="item" and e[2]["duration"]==10 for e in self.events))

    def test_verification_pauses_and_resume_keeps_pending(self):
        self.assertTrue(jobs.verification_required("Sign in to confirm you’re not a bot"))
        self.assertFalse(jobs.verification_required("video unavailable"))
        blocked = [sys.executable, "-c", "import sys; sys.exit('Sign in to confirm')"]
        ok = [sys.executable, "-c", "print('ok')"]
        with patch("engine.listing", side_effect=[blocked,ok]) as launch:
            self.queue.add(["first","next"])
            self.wait_idle()
            self.assertTrue(self.queue.paused)
            self.assertEqual(launch.call_count,1)
            self.assertIn(("verify","","first"),self.events)
            self.queue.resume()
            self.wait_idle()
            self.assertEqual(launch.call_count,2)

    def test_verification_during_save(self):
        blocked = [sys.executable, "-c", "import sys; sys.exit('Sign in to confirm')"]
        with patch("jobs.command",return_value=blocked):
            self.save([self.item,{"id":"12345678901"}])
            self.wait_idle()
            self.assertTrue(self.queue.paused)
            self.assertIn(("verify",self.key,"https://www.youtube.com/watch?v="+self.key),self.events)
            self.queue.cancel()
            self.assertFalse(self.queue.paused)
            self.assertIn(("status","12345678901","stopped"),self.events)
