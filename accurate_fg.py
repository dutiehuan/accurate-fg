#!/usr/bin/env python3
"""Accurate foreground automation, quota-saving (boss 2026-12-27).
Chain: UIA by name (exact>substring, ambiguity=fail, never blind-click)
-> template match fallback (C# NCC, threshold gate) -> smooth real mouse
(120 steps/s deadline-scheduled, boss-approved feel) -> local verify.
Return JSON text only (<1KB); screenshot only on failure, cropped JPEG.
All coords physical pixels: process is DPI-aware, UIA rects are physical.
"""
import ctypes, json, math, os, subprocess, sys, time
u = ctypes.windll.user32
ctypes.windll.shcore.SetProcessDpiAwareness(2)
HERE = os.path.dirname(os.path.abspath(__file__))

class POINT(ctypes.Structure): _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
def pos():
    p = POINT(); u.GetCursorPos(ctypes.byref(p)); return p.x, p.y
def smooth(x, y, dur=None):
    sx, sy = pos(); dist = math.hypot(x-sx, y-sy)
    if dur is None: dur = min(0.9, max(0.35, 0.35 + dist/2500.0))
    steps = max(24, int(dur*120)); t0 = time.perf_counter()
    for i in range(1, steps+1):
        t = i/steps; e = t*t*(3-2*t)
        u.SetCursorPos(int(round(sx+(x-sx)*e)), int(round(sy+(y-sy)*e)))
        dl = t0 + dur*i/steps
        while True:
            left = dl - time.perf_counter()
            if left <= 0: break
            if left > 0.002: time.sleep(left-0.001)
    u.SetCursorPos(x, y)
    return {"dist": round(dist), "err_px": round(math.hypot(pos()[0]-x, pos()[1]-y), 1)}
def click(x, y):
    m = smooth(x, y)
    if pos() != (x, y): u.SetCursorPos(x, y)
    u.mouse_event(2,0,0,0,0); time.sleep(0.06); u.mouse_event(4,0,0,0,0)
    return m
def fg_title():
    h = u.GetForegroundWindow(); b = ctypes.create_unicode_buffer(200)
    u.GetWindowTextW(h, b, 200); return b.value
def uia_find(name, scope="taskbar", exact=False):
    t0 = time.perf_counter()
    cmd = ["powershell","-ExecutionPolicy","Bypass","-File",os.path.join(HERE,"uia_find.ps1"),
           "-Name",name,"-Scope",scope] + (["-Exact"] if exact else [])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    line = [l for l in r.stdout.splitlines() if l.strip().startswith("{")]
    if not line: return {"ok": False, "error": "uia_no_json", "rc": r.returncode}
    d = json.loads(line[-1]); d["ms"] = round((time.perf_counter()-t0)*1000)
    d["ok"] = d["count"] == 1
    if d["count"] != 1: d["error"] = "ambiguous" if d["count"] > 1 else "not_found"
    return d
def tpl_match(roi_png, tpl_png, roi_origin=(0,0), threshold=0.90):
    exe = os.path.join(HERE, "tpl_match.exe")
    r = subprocess.run([exe, roi_png, tpl_png], capture_output=True, text=True, timeout=60)
    d = json.loads(r.stdout.strip().splitlines()[-1])
    d["center"] = [d["cx"]+roi_origin[0], d["cy"]+roi_origin[1]]
    d["ok"] = d["score"] >= threshold
    if not d["ok"]: d["error"] = "below_threshold"
    return d
def fail_shot(name="fail.jpg"):
    try:
        from PIL import ImageGrab
        x, y = pos(); img = ImageGrab.grab(all_screens=True)
        c = img.crop((max(0,x-400), max(0,y-300), x+400, y+300))
        c.save(os.path.join(HERE, name), quality=70); return name
    except Exception as e: return None

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "uia-find":
        print(json.dumps(uia_find(sys.argv[2], sys.argv[3] if len(sys.argv)>3 else "taskbar",
                                  len(sys.argv)>4 and sys.argv[4]=="exact"), ensure_ascii=False))
    elif cmd == "uia-click":
        d = uia_find(sys.argv[2], sys.argv[3] if len(sys.argv)>3 else "taskbar",
                     len(sys.argv)>4 and sys.argv[4]=="exact")
        if not d["ok"]:
            d["shot"] = fail_shot(); print(json.dumps(d, ensure_ascii=False)); sys.exit(2)
        cx, cy = d["hits"][0]["center"]; d["mouse"] = click(cx, cy)
        time.sleep(1.2); d["fg"] = fg_title()
        print(json.dumps(d, ensure_ascii=False))
    elif cmd == "tpl-selftest":
        # crop a patch from current screen, match it back in a ROI: score~1, err 0
        from PIL import ImageGrab
        img = ImageGrab.grab(all_screens=True)
        roi = img.crop((1800, 1000, 2300, 1400)); roi.save(os.path.join(HERE,"_roi.png"))
        tpl = img.crop((2000, 1150, 2040, 1190)); tpl.save(os.path.join(HERE,"_tpl.png"))
        d = tpl_match(os.path.join(HERE,"_roi.png"), os.path.join(HERE,"_tpl.png"), (1800,1000))
        d["expect_center"] = [2020, 1170]
        d["err_px"] = round(math.hypot(d["center"][0]-2020, d["center"][1]-1170), 1)
        print(json.dumps(d, ensure_ascii=False))
    else:
        print(json.dumps({"cmds":["uia-find NAME SCOPE [exact]","uia-click NAME SCOPE [exact]","tpl-selftest"]}))
