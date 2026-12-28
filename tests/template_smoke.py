"""Find a temporary alias for the Start button through the automatic template path."""
import argparse
import os
from pathlib import Path
import sys
import uuid
from PIL import ImageGrab

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import accurate_fg as fg


def main(start):
    target = fg.uia_find(start, "taskbar", True)
    assert target["ok"], target.get("error")
    hit = target["hits"][0]
    assert fg.under_pointer(hit)
    x, y, w, h = hit["rect"]
    alias = "临时测试-" + uuid.uuid4().hex
    path = ROOT/"templates/taskbar"/(alias + ".png")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as out:
            ImageGrab.grab(bbox=(x, y, x+w, y+h), all_screens=True).save(out, format="PNG")
        assert fg.uia_find(alias, "taskbar")["error"] == "not_found"
        d = fg.run_batch([dict(op="find", name=alias, scope="taskbar")])
        assert d["ok"], d.get("error")
        found = d["steps"][0]
        assert found["source"] == "template" and found["center"] == hit["center"]
        assert found["score"] >= 0.90
        print("template", found["score"], "error_px", 0, "ms", found["ms"])
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="开始")
    main(parser.parse_args().start)
