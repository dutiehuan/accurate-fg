"""Opt-in Windows desktop test. Uses a disposable Win32 EDIT control only."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import accurate_fg as fg


def batch(steps, verbose=False):
    args = [sys.executable, str(ROOT/"accurate_fg.py"), "batch", "-"]
    if verbose:
        args.append("--hits")
    data = json.dumps(steps, ensure_ascii=False).encode("utf8")
    r = subprocess.run(args, input=data, capture_output=True, timeout=12)
    assert r.stdout.count(b"\n") == 1 and not r.stderr
    result = json.loads(r.stdout.decode("utf-8"))
    assert r.returncode == (0 if result["ok"] else 2)
    return result, len(r.stdout)


def main():
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        path = Path(folder)/"value"
        proc = subprocess.Popen([sys.executable, "-B", str(ROOT/"tests/fg_fixture.py"), str(path)],
                                stdout=subprocess.PIPE)
        try:
            info = json.loads(proc.stdout.readline())
            text = "京东任务 ● 微信 🧪"
            query = dict(op="find", name=info["ready"], scope="windows", exact=True)
            verbose, size_verbose = batch([query], True)
            assert verbose["ok"] and verbose["steps"][0]["hits"][0]["hwnd"] == info["hwnd"]
            compact, size = batch([query])
            assert compact["ok"] and size < size_verbose and "hits" not in compact["steps"][0]
            steps = [query, dict(op="click", expect=info["clicked"]),
                     dict(op="type", title=info["clicked"], exact=True, text=text),
                     dict(op="verify", title=info["clicked"], exact=True, timeout_ms=600),
                     dict(op="verify", name=info["clicked"], scope="windows", exact=True)]
            result, total = batch(steps)
            assert result["ok"], (result.get("error"), result.get("failed"))
            assert result["steps"][1]["mouse"]["err_px"] == 0
            assert text not in json.dumps(result, ensure_ascii=False)
            assert fg.poll(lambda: path.read_bytes() == text.encode("utf8"), 800)
            assert fg.fail_shot(str(Path(folder)/"test.jpg"))
            with Image.open(Path(folder)/"test.jpg") as im:
                assert im.size == (400, 300)
            start = time.monotonic()
            timeout = fg.run_batch([dict(op="verify", title=info["ready"], exact=True,
                                         timeout_ms=150)])
            assert timeout["error"] == "verify_timeout" and .14 < time.monotonic()-start < .5
            print(json.dumps(dict(ok=True, steps=len(steps), bytes=total, compact=size,
                                  verbose=size_verbose, unicode=True, shot=[400,300],
                                  click_ms=result["steps"][1]["ms"])))
        finally:
            if proc.poll() is None:
                fg.u.PostMessageW(info["hwnd"], 0x10, 0, 0) if "info" in locals() else proc.terminate()
                try:
                    proc.wait(1)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait()
            proc.stdout.close()


if __name__ == "__main__":
    main()
