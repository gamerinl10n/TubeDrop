import unittest
import engine
import jobs
from transfer import clock, estimate, merge, Meter


class DisplayTests(unittest.TestCase):
    def test_clock(self):
        self.assertEqual(clock(10511),"2:55:11")
        self.assertEqual(clock(61),"1:01")

    def test_streams(self):
        m=Meter()
        m.planned=10000
        m.update("TD|video|1050|9000|0|500|16|0")
        self.assertEqual(m.pct,10.5)
        m.update("TD|video|9000|9000|0|500|0|0")
        m.update("TD|audio|250|1000|0|100|7|0")
        self.assertEqual(m.pct,92.5)
        self.assertIn("ETA 0:07",m.detail)

    def test_metadata(self):
        row=dict(id="abcdefghijk",playlist_channel="Owner",upload_date="20251205")
        self.assertFalse(jobs.metadata(row,flat=True)["channel"])
        item=jobs.metadata(row,channel_tab=True,flat=True)
        self.assertEqual(item["channel"],"Owner")
        self.assertTrue(item["date_approx"])
        exact=merge(item,dict(date="20251208",channel=""))
        self.assertEqual(merge(exact,item)["date"],"20251208")
        self.assertEqual(exact["channel"],"Owner")
        self.assertFalse(exact["date_approx"])

    def test_size(self):
        item=dict(duration=100,size=555,size_mode="720p")
        self.assertEqual(estimate(item,"720p"),555)
        self.assertNotEqual(estimate(item,"1080p"),555)
        self.assertEqual(estimate(item,"자막"),0)

    def test_language(self):
        old=engine.LANGUAGE
        self.addCleanup(setattr,engine,"LANGUAGE",old)
        for lang,code in engine.LANG_CODES.items():
            engine.LANGUAGE=lang
            self.assertIn("youtube:lang="+code,engine.listing(engine.BASE+"/@NDCKR"))
