import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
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
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        ready=Path(folder.name)/"ready"
        output=Path(folder.name)/"resumed"
        code="import pathlib,sys,time;pathlib.Path('ready').touch();sys.stdin.readline();pathlib.Path('resumed').touch();time.sleep(30)"
        with subprocess.Popen([sys.executable,"-c",code],cwd=folder.name,stdin=subprocess.PIPE) as proc:
            try:
                for _ in range(100):
                    if ready.exists():
                        break
                    time.sleep(.05)
                self.assertTrue(ready.exists())
                token=threading.Event()
                q.keys.add(key)
                q.active[token]=proc
                q.tokens[key]=token
                q.control(key,"pause")
                self.assertEqual(events[-1][-1],"paused")
                self.assertTrue(q.frozen[key])
                proc.stdin.write(b"go\n")
                proc.stdin.flush()
                time.sleep(.3)
                self.assertFalse(output.exists())
                q.control(key,"resume")
                for _ in range(100):
                    if output.exists():
                        break
                    time.sleep(.05)
                self.assertTrue(output.exists())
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
