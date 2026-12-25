import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import jobs
import portable


class Manager(unittest.TestCase):
    def test_pause(self):
        key="abcdefghijk"
        events=[]
        q=jobs.Queue(lambda *args:events.append(args))
        q.paused=True
        q.save([{"id":key}],".","720p",1,"title","none")
        q.control(key,"pause")
        self.assertFalse(q.pending)
        q.control(key,"resume")
        self.assertEqual(q.pending[0][0],key)
        q.control(key,"stop")
        self.assertFalse(q.keys)
        with subprocess.Popen([sys.executable,"-c","import time;time.sleep(30)"]) as proc:
            try:
                token=threading.Event()
                q.keys.add(key)
                q.active[token]=proc
                q.tokens[key]=token
                q.control(key,"pause")
                self.assertEqual(events[-1][-1],"paused")
                self.assertTrue(q.frozen[key])
                q.control(key,"resume")
                self.assertFalse(q.frozen)
                self.assertEqual(events[-1][-1],"running")
                q.control(key,"stop")
                proc.wait(timeout=12)
            finally:
                proc.kill()

    def test_update(self):
        name="TubeDrop-2.0.0-Windows-x64-Full.zip"
        data=b"test"
        checksum=(hashlib.sha256(data).hexdigest()+"  "+name).encode()
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            with patch.object(portable,"_open",side_effect=[io.BytesIO(checksum),io.BytesIO(b"bad")]):
                with self.assertRaises(ValueError):
                    portable.fetch_app("v2.0.0",folder)
            self.assertFalse((folder/name).exists())
            with patch.object(portable,"_open",side_effect=[io.BytesIO(checksum),io.BytesIO(data)]):
                self.assertEqual(portable.fetch_app("v2.0.0",folder).read_bytes(),data)
