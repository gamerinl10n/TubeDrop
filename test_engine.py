import unittest
import engine as e


class EngineTest(unittest.TestCase):
    def test_inputs(self):
        self.assertEqual(e.parse_urls("https://youtu.be/abcdefghijk https://www.youtube.com/watch?v=abcdefghijk&list=PL1"), [e.BASE+"/watch?v=abcdefghijk"])
        self.assertEqual(e.parse_urls("https://youtube.com/@NDCKR"), [e.BASE+"/@NDCKR/videos"])
        self.assertIn("--flat-playlist", e.listing(e.BASE+"/playlist?list=PL1"))
        for bad in ["", "https://youtube.com.example/watch?v=abcdefghijk","--exec","file:///tmp"]:
            with self.assertRaises(ValueError):
                e.parse_urls(bad)

    def test_formats(self):
        for mode in e.MODES:
            args = e.download("abcdefghijk", ".", mode)
            self.assertIn("--ignore-config", args)
            self.assertEqual("--skip-download" in args, mode=="자막")
            self.assertEqual(args[-1], e.BASE+"/watch?v=abcdefghijk")
        with self.assertRaises(ValueError):
            e.download("../bad", ".", "MP3")
