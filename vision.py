"""Local template matching. Search only the visible target surface, never the whole desktop."""
import ctypes
from ctypes.wintypes import RECT
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

import uia_client

HERE = Path(__file__).resolve().parent
u = ctypes.windll.user32


def tpl_match(roi_png, tpl_png, roi_origin=(0, 0), threshold=0.90, *, timeout=5):
    source = HERE / "tpl_match.cs"
    version = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    exe = uia_client.build(source, version, ["System.Drawing.dll"])
    proc = subprocess.run([str(exe), str(roi_png), str(tpl_png)], capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout)
    result = json.loads(proc.stdout.decode("utf-8"))
    if result.get("ok"):
        if result.get("count") != 1:
            return {"ok": False, "error": "ambiguous"}
        if not max(0.90, threshold) <= result["score"] <= 1.000001:
            return {"ok": False, "error": "below_threshold"}
        result["center"] = [result["cx"] + roi_origin[0], result["cy"] + roi_origin[1]]
    return result


def surface(scope, roi):
    if scope == "windows":
        hwnd = u.GetForegroundWindow()
    else:
        classes = (["Shell_TrayWnd"] if scope == "taskbar" else
                   ["TopLevelWindowForOverflowXamlIsland", "NotifyIconOverflowWindow"])
        hwnd = next((h for h in (u.FindWindowW(cls, None) for cls in classes)
                     if h and u.IsWindowVisible(h)), 0)
    rect = RECT()
    if not hwnd or not u.IsWindowVisible(hwnd) or not u.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    ox, oy, w, h = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
    left, top = max(rect.left, ox), max(rect.top, oy)
    right, bottom = min(rect.right, ox + w), min(rect.bottom, oy + h)
    if roi:
        x, y, w, h = roi
        left, top = max(x, left), max(y, top)
        right, bottom = min(x + w, right), min(y + h, bottom)
    if right <= left or bottom <= top:
        return None
    return hwnd, (left, top, right, bottom)


def fallback(step, template, timeout):
    from PIL import Image, ImageGrab

    deadline = time.monotonic() + timeout
    region = surface(step.get("scope", "taskbar"), step.get("roi"))
    if not region:
        return {"ok": False, "error": "surface_unavailable"}
    hwnd, bounds = region
    with Image.open(template) as image:
        w, h = image.size
        if image.format != "PNG" or not 1 < w <= bounds[2]-bounds[0] or not 1 < h <= bounds[3]-bounds[1]:
            return {"ok": False, "error": "invalid_template"}
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        crop = Path(tmp)/"roi.png"
        ImageGrab.grab(bbox=bounds, all_screens=True).save(crop)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError()
        data = tpl_match(crop, template, bounds[:2], timeout=remaining)
    if not data["ok"]:
        return data
    if surface(step.get("scope", "taskbar"), step.get("roi")) != region:
        return {"ok": False, "error": "target_moved"}
    hit = dict(name=step["name"], type="template", hwnd=hwnd,
               rect=[bounds[0]+data["x"], bounds[1]+data["y"], w, h], center=data["center"])
    return {"ok": True, "count": 1, "hits": [hit], "source": "template", "score": round(data["score"], 5)}


def selftest():
    """Use a deterministic patch. No personal desktop image is retained."""
    from PIL import Image
    import random

    rng = random.Random(124)
    image = Image.frombytes("L", (160, 120), rng.randbytes(160*120))
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        roi, tpl = Path(tmp)/"roi.png", Path(tmp)/"tpl.png"
        image.save(roi)
        image.crop((28, 46, 60, 70)).save(tpl)
        d = tpl_match(roi, tpl, (100, 200))
    if d["ok"]:
        d["expect_center"] = [144, 258]
        d["err_px"] = sum((a-b)**2 for a, b in zip(d["center"], d["expect_center"]))**0.5
        if d["err_px"]:
            d.update(ok=False, error="wrong_center")
    return d
