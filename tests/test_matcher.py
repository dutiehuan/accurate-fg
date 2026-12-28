"""Synthetic-only matcher contract tests. Does not capture or interact with a desktop."""
import json
import math
import os
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]


def noise(size, seed=10):
    return Image.frombytes("RGB", size, random.Random(seed).randbytes(math.prod(size) * 3))


def samples(*values):
    return Image.frombytes("L", (len(values), 1), bytes(values))


class MatcherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)
        csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        cls.exe = cls.folder / "match.exe"
        subprocess.run([csc, "/nologo", "/optimize+", "/codepage:65001", "/r:System.Drawing.dll",
                        "/out:" + str(cls.exe), ROOT/"tpl_match.cs"], check=True, timeout=30)

    def match(self, image, template):
        paths = [self.folder / "任务.png", self.folder / "样本.png"]
        for path, value in zip(paths, (image, template)):
            if value is None:
                path.write_bytes(b"bad image")
            else:
                value.save(path)
        proc = subprocess.run([self.exe, *paths], capture_output=True, check=True, timeout=10)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(proc.stdout.count(b"\n"), 1)
        raw = proc.stdout.decode("utf-8")
        self.assertNotIn(str(self.folder), raw)
        result = json.loads(raw)
        if not result["ok"]:
            self.assertTrue({"cx", "cy", "x", "y"}.isdisjoint(result))
        return result

    def test_unique_at_final_pixel(self):
        image = noise((95, 78))
        template = noise((19, 18), 19)
        image.paste(template, (76, 60))
        found = self.match(image, template)
        self.assertTrue(found["ok"])
        self.assertAlmostEqual(found["score"], 1)
        self.assertEqual([found[k] for k in ("x", "y", "cx", "cy", "count")], [76, 60, 85, 69, 1])

    def test_separate_matches_block_even_if_scores_differ(self):
        image = noise((84, 43))
        template = noise((17, 13), 31)
        for p in ((4, 5), (21, 5), (57, 27)):
            image.paste(template, p)
        image.putpixel((27, 6), (0, 0, 0))
        result = self.match(image, template)
        self.assertEqual((result["error"], result["count"]), ("ambiguous", 3))

    def test_adjacent_translations_are_one_match(self):
        image = Image.new("L", (34, 32))
        image.paste(255, (7, 3, 24, 28))
        result = self.match(image, image.crop((1, 0, 33, 32)))
        self.assertTrue(result["ok"])
        self.assertEqual(result["x"], 1)

    def test_threshold_uses_unrounded_score(self):
        template = samples(129, 127, 128, 128)
        for a, b, ok in [(64, 31, False), (95, 46, True)]:
            with self.subTest(a=a, b=b):
                result = self.match(samples(128+a, 128-a, 128+b, 128-b), template)
                self.assertAlmostEqual(result["score"], a / math.hypot(a, b))
                self.assertEqual(round(result["score"], 4), 0.9)
                self.assertEqual(result["ok"], ok)
        # 5% balanced sign flips yield NCC exactly equal to 0.90.
        exact = self.match(samples(*([0, 2]*19+[2, 0])), samples(*([0, 2]*20)))
        self.assertTrue(exact["ok"])
        self.assertEqual(exact["score"], 0.9)

    def test_invalid_inputs_and_low_confidence(self):
        image = noise((50, 40))
        cases = [
            (image, None, "invalid_template"),
            (None, image, "invalid_image"),
            (image, noise((51, 5)), "invalid_template"),
            (image, Image.new("RGB", (9, 8), "white"), "invalid_template"),
            (image, noise((16, 16), 32), "below_threshold"),
            (Image.new("RGB", (51, 41), "gray"), image, "below_threshold"),
        ]
        for roi, template, error in cases:
            with self.subTest(error=error):
                result = self.match(roi, template)
                self.assertFalse(result["ok"])
                self.assertEqual((result["error"], result["count"]), (error, 0))


if __name__ == "__main__":
    unittest.main()
