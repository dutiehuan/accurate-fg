"""Opt-in live UIA ranking test with three disposable windows, no clicks."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import accurate_fg as fg


def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        procs = []
        keys = []
        try:
            base = f"京东[测试]*{os.getpid()}"
            for i, title in enumerate([base, base+" 订单", "我的 "+base]):
                p = subprocess.Popen([sys.executable, "-B", str(ROOT/"tests/fg_fixture.py"),
                                      str(Path(tmp)/str(i))], stdout=subprocess.PIPE)
                procs.append(p)
                info = json.loads(p.stdout.readline())
                keys.append(info["hwnd"])
                assert fg.u.SetWindowTextW(keys[-1], title)

            def check(rank, index):
                d = fg.uia_find(base, "windows")
                assert d["ok"] and d["hits"][0]["hwnd"] == keys[index]
                assert d["hits"][0]["match"] == rank
                print(rank, d["count"], d["ms"])

            check("exact", 0)
            assert fg.u.SetWindowTextW(keys[0], base + " 物流")
            d = fg.uia_find(base, "windows")
            assert not d["ok"] and d["count"] == 2 and d["error"] == "ambiguous"
            print("ambiguous", d["count"], d["ms"])
            assert fg.u.SetWindowTextW(keys[0], "fixture-0")
            check("prefix", 1)
            assert fg.uia_find(base, "windows", True)["error"] == "not_found"
            assert fg.u.SetWindowTextW(keys[1], "fixture-1")
            check("substring", 2)
        finally:
            for p in procs:
                if p.poll() is None:
                    p.terminate()
                p.wait()
                p.stdout.close()


if __name__ == "__main__":
    main()
