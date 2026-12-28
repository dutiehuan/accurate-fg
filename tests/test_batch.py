"""Batch contract tests. No desktop actions, screen captures or live UIA queries."""
import unittest
from unittest.mock import patch

import accurate_fg as fg


def hit(x=1):
    return {"name": "测试窗口", "type": "ControlType.Button", "center": [x, 2],
            "rect": [x - 1, 0, 2, 4], "hwnd": 123}


def find_step():
    return {"op": "find", "name": "测试窗口", "scope": "windows", "exact": True}


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.find = self.enterContext(patch.object(fg, "uia_find"))
        self.click = self.enterContext(patch.object(fg, "click"))
        self.send = self.enterContext(patch.object(fg, "send_text"))
        self.shot = self.enterContext(patch.object(fg, "fail_shot", return_value=None))
        self.enterContext(patch.object(fg, "u"))
        self.enterContext(patch.object(fg, "fg_title", return_value="无关窗口"))
        self.enterContext(patch.object(fg.uia_client, "request",
                                       side_effect=AssertionError("unexpected IPC")))
        self.find.side_effect = lambda *args, **kwargs: {
            "ok": True, "count": 1, "hits": [hit()], "ms": 1
        }

    def assert_no_input(self):
        self.click.assert_not_called()
        self.send.assert_not_called()

    def test_preflight_checks_later_steps_before_first_query(self):
        invalid = [
            {"op": "unknown"},
            {"op": "find", "name": " "},
            {"op": "find", "name": "测试", "scope": "desktop"},
            {"op": "find", "name": "测试", "exact": "false"},
            {"op": "verify", "title": "测试", "timeout_ms": -1},
            {"op": "verify", "title": "测试", "exact": "true"},
        ]
        for step in invalid:
            with self.subTest(step=step):
                result = fg.run_batch([find_step(), step])
                self.assertFalse(result["ok"])
                self.find.assert_not_called()
                self.assert_no_input()
                self.shot.assert_not_called()

    def test_hits_require_verbose(self):
        compact = fg.run_batch([find_step()])
        self.assertTrue(compact["ok"])
        self.assertEqual(len(compact["steps"]), 1)
        self.assertNotIn("hits", compact["steps"][0])
        verbose = fg.run_batch([find_step()], verbose=True)
        self.assertTrue(verbose["ok"])
        self.assertEqual(verbose["steps"][0]["hits"], [hit()])
        self.assert_no_input()
        self.shot.assert_not_called()

    def test_ambiguous_find_stops_before_click_and_remaining_steps(self):
        self.find.side_effect = [
            {"ok": True, "count": 1, "hits": [hit()], "ms": 1},
            {"ok": False, "error": "ambiguous", "count": 2,
             "hits": [hit(), hit(30)], "ms": 1},
        ]
        result = fg.run_batch([find_step(), {"op": "find", "name": "测试"},
                               {"op": "click"}, find_step()])
        self.assertFalse(result["ok"])
        self.assertEqual(self.find.call_count, 2)
        self.assertEqual(len(result["steps"]), 2)
        self.assertTrue(result["steps"][0]["ok"])
        self.assertEqual(result["steps"][1]["error"], "ambiguous")
        self.assertNotIn("hits", result["steps"][1])
        self.assert_no_input()

    def test_type_requires_confirmed_focus(self):
        for steps in ([], [find_step()]):
            with self.subTest(prior_steps=len(steps)):
                result = fg.run_batch([*steps, {"op": "type", "text": "测试😀"}])
                self.assertFalse(result["ok"])
                self.assert_no_input()


if __name__ == "__main__":
    unittest.main()
