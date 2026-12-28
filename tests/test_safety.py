"""Regression tests without live UI or input."""
import ast
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import accurate_fg as fg


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(fg, "u"))
        self.find = self.enterContext(patch.object(fg, "uia_find"))
        self.vision = self.enterContext(patch("vision.fallback"))
        self.press = self.enterContext(patch.object(fg, "click"))
        self.send = self.enterContext(patch.object(fg, "send_text"))
        self.step = dict(op="click", name="京东", template="sample.png")
        self.hit = dict(name="京东", center=[30, 50], rect=[20, 40, 20, 20], hwnd=13)

    def test_ambiguous_cannot_use_template(self):
        for ok in (False, True):
            self.find.return_value = dict(ok=ok, error="ambiguous", count=2, hits=[self.hit]*2)
            self.assertEqual(fg.run_batch([self.step])["error"], "ambiguous")
        self.vision.assert_not_called()
        self.press.assert_not_called()

    def test_visual_ambiguity_or_low_score_stops_click(self):
        self.find.return_value = dict(ok=False, error="not_found", count=0)
        for error in ("ambiguous", "below_threshold"):
            self.vision.return_value = dict(ok=False, error=error)
            self.assertEqual(fg.run_batch([self.step])["error"], error)
        self.assertEqual(self.vision.call_count, 2)
        self.press.assert_not_called()

    def test_focus_loss_stops_typing(self):
        with patch.object(fg, "fg_title", return_value="本地测试"), \
                patch.object(fg, "foreground", side_effect=[13, 13, 77]):
            result = fg.run_batch([dict(op="verify", title="本地测试", exact=True),
                                   dict(op="type", text="不发送")])
        self.assertEqual(result["error"], "focus_unverified")
        self.send.assert_not_called()

    def test_pointer_hit_must_belong_to_target(self):
        self.find.return_value = dict(ok=True, count=1, hits=[self.hit])
        with patch.object(fg, "under_pointer", return_value=False):
            self.assertEqual(fg.run_batch([self.step])["error"], "target_obscured")
        self.press.assert_not_called()

    def test_query_is_repeated_before_button_down(self):
        self.find.side_effect = [dict(ok=True, count=1, hits=[self.hit]),
                                 dict(ok=False, count=2, error="ambiguous")]
        self.press.side_effect = lambda x, y, guard: guard()
        with patch.object(fg, "under_pointer", return_value=True):
            self.assertEqual(fg.run_batch([self.step])["error"], "ambiguous")
        self.vision.assert_not_called()
        self.assertEqual(self.find.call_count, 2)

    def test_title_and_roi_validation(self):
        for step in (dict(op="verify", title="就绪", template="x"),
                     dict(self.step, roi=[10, 20, -1, 20]),
                     dict(self.step, roi=[10, 20, 15, False])):
            self.assertFalse(fg.run_batch([step])["ok"])
        self.find.assert_not_called()

    def test_unchanged_mouse_curve(self):
        def get_curve(path):
            source = path.read_text(encoding="utf-8-sig")
            function = next(n for n in ast.parse(source).body
                            if isinstance(n, ast.FunctionDef) and n.name == "smooth")
            return ast.get_source_segment(source, function)
        root = Path(fg.HERE)
        self.assertEqual(get_curve(root/"baseline/accurate_fg.py"), get_curve(root/"accurate_fg.py"))

    def test_invalid_requests_emit_only_utf8_json(self):
        for data in (b"[", b"\xff", b'[{"op":"type","text":"\\ud800"}]', b'[]'):
            result = subprocess.run([sys.executable, str(Path(fg.HERE)/"accurate_fg.py"), "batch", "-"],
                                    input=data, capture_output=True, timeout=5)
            self.assertFalse(json.loads(result.stdout.decode("utf8"))["ok"])
            self.assertEqual(result.stdout.count(b"\n"), 1)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(result.stderr)


if __name__ == "__main__":
    unittest.main()
