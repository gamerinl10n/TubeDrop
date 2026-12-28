import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication
import controller
import jobs


class RecoveryTests(unittest.TestCase):
    def test_restore_mixed_queue(self):
        app = QCoreApplication.instance() or QCoreApplication([])
        keys = ["A" * 11, "B" * 11, "C" * 11]
        rows = [dict(id=keys[0], status=[], title={}, duration="bad"),
                dict(id=keys[1], status="running"),
                dict(id=keys[2], status="done", title="서울 上海")]
        with TemporaryDirectory() as folder:
            state = Path(folder) / "queue.json"
            state.write_text(json.dumps(dict(items=rows, checked=keys)), "utf-8")
            with patch.object(controller, "STATE", state):
                session = controller.Controller(None, smoke=True)
                session._restore()
        self.assertEqual(session.selected, set(keys))
        self.assertEqual([r["status"] for r in session.records.values()],
                         ["idle", "stopped", "done"])
        self.assertFalse(session.records[keys[0]].get("title"))
        self.assertFalse(session.records[keys[0]].get("duration"))
        self.assertEqual(session.records[keys[2]]["title"], "서울 上海")

    def test_cancel_large_pending_queue_and_retry(self):
        queue = jobs.Queue(lambda *args: None)
        queue.paused = True
        items = [dict(id=f"{i:011}") for i in range(3000)]
        queue.save(items * 2, ".", "720p", 3, "title", "none")
        self.assertEqual(len(queue.pending), len(items))
        queue.control(items[0]["id"], "pause")
        queue.cancel()
        self.assertFalse(queue.keys or queue.pending or queue.held)
        queue.paused = True
        queue.save(items[:1], ".", "720p", 1, "title", "none")
        self.assertEqual(len(queue.pending), 1)
