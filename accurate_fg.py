#!/usr/bin/env python3
"""Accurate foreground automation for Windows. One UTF-8 JSON response per call."""
import ctypes
import json
import math
import os
import sys
import time

import uia_client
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


def click(x, y, guard):
    m = smooth(x, y)
    if pos() != (x, y) or not guard() or pos() != (x, y):
        raise ActionError("target_moved")
    u.mouse_event(2,0,0,0,0); time.sleep(0.06); u.mouse_event(4,0,0,0,0)
    return m


def fg_title():
    h = u.GetForegroundWindow()
    b = ctypes.create_unicode_buffer(1024)
    u.GetWindowTextW(h, b, len(b))
    return b.value


def poll(probe, timeout_ms=1200):
    end = time.monotonic() + timeout_ms / 1000
    while True:
        value = probe()
        if value:
            return value
        left = end - time.monotonic()
        if left <= 0:
            return None
        time.sleep(min(0.05, left))


def uia_find(name, scope="taskbar", exact=False, *, timeout=5.0):
    t0 = time.perf_counter()
    try:
        d = uia_client.request("find", name=name.strip(), scope=scope, exact=exact, timeout=timeout)
    except TimeoutError:
        d = {"ok": False, "error": "uia_timeout"}
    except (OSError, ValueError, RuntimeError):
        d = {"ok": False, "error": "uia_unavailable"}
    if d.get("ok"):
        d.pop("error", None)
    d["ms"] = round((time.perf_counter()-t0)*1000)
    return d


class ActionError(Exception):
    pass


def fail_shot(name="fail.jpg"):
    """Capture the area around the pointer, including negative monitor origins."""
    try:
        from PIL import ImageGrab
        x, y = pos()
        ox, oy, w, h = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        left = max(ox, min(x - 400, ox + w - 800))
        top = max(oy, min(y - 300, oy + h - 600))
        image = ImageGrab.grab(bbox=(left, top, left + 800, top + 600), all_screens=True)
        image.resize((400, 300)).save(os.path.join(HERE, name), quality=70)
        return name
    except (ImportError, OSError, ValueError):
        return None


def foreground():
    return u.GetForegroundWindow()


def under_pointer(hit):
    hwnd = u.WindowFromPoint(POINT(*hit["center"]))
    return bool(hwnd and hit["hwnd"] and u.GetAncestor(hwnd, 2) == hit["hwnd"])


def send_text(text, hwnd):
    """Send literal UTF-16 code units to the verified foreground, without the clipboard."""
    from ctypes import wintypes as w

    class Keyboard(ctypes.Structure):
        _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                    ("time", w.DWORD), ("extra", w.WPARAM)]

    class Payload(ctypes.Union):
        _fields_ = [("key", Keyboard), ("mouse", ctypes.c_byte * (32 if ctypes.sizeof(w.WPARAM)==8 else 24))]

    class Input(ctypes.Structure):
        _fields_ = [("kind", w.DWORD), ("payload", Payload)]

    encoded = text.encode("utf-16-le")
    units = (w.WORD * (len(encoded)//2)).from_buffer_copy(encoded)
    events = (Input * (len(units)*2))()
    for index, unit in enumerate(units):
        for up in (0, 1):
            event = events[index*2 + up]
            event.kind = 1
            event.payload.key = Keyboard(0, unit, 4 | (2 if up else 0), 0, 0)
    if not hwnd or foreground() != hwnd:
        raise ActionError("focus_changed")
    if u.SendInput(len(events), events, ctypes.sizeof(Input)) != len(events):
        raise ActionError("input_failed")


def title_matches(title, exact):
    text = fg_title().casefold()
    return text == title.casefold() if exact else title.casefold() in text


def failure(error, **fields):
    return dict(ok=False, error=error, **fields)


def validate(steps):
    """Validate the entire plan before any side effects."""
    if not isinstance(steps, list) or not 1 <= len(steps) <= 100:
        raise ActionError("invalid_batch")
    query = {"name", "scope", "exact", "template", "roi"}
    allowed = {"find": query, "click": query | {"expect", "timeout_ms"},
               "type": {"text", "title", "exact"},
               "verify": query | {"title", "timeout_ms"}}
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ActionError("invalid_step")
        op = step.get("op")
        if not isinstance(op, str) or op not in allowed or set(step) - allowed[op] - {"op"}:
            raise ActionError("invalid_step")
        if step.get("scope", "taskbar") not in ("taskbar", "tray", "windows"):
            raise ActionError("invalid_scope")
        if type(step.get("exact", False)) is not bool:
            raise ActionError("invalid_exact")
        timeout = step.get("timeout_ms", 1200)
        if type(timeout) is not int or not 0 <= timeout <= 30000:
            raise ActionError("invalid_timeout")
        if "roi" in step:
            roi = step["roi"]
            if (not isinstance(roi, list) or len(roi) != 4 or
                    not all(type(n) is int and abs(n) <= 100000 for n in roi)
                    or min(roi[2:]) <= 0):
                raise ActionError("invalid_roi")
        for key in ("name", "expect", "title", "text", "template"):
            if key not in step:
                continue
            value = step[key]
            if (not isinstance(value, str) or not value or "\0" in value or
                    (key != "text" and not value.strip()) or
                    len(value.encode("utf-8")) > (16384 if key == "text" else 1024)):
                raise ActionError("invalid_" + key)
        if op == "find" and "name" not in step:
            raise ActionError("invalid_name")
        if op == "click" and "name" not in step:
            if not i or steps[i-1]["op"] != "find" or set(step) & query:
                raise ActionError("missing_target")
        if op == "type" and "text" not in step:
            raise ActionError("invalid_text")
        if op == "verify" and (("name" in step) == ("title" in step) or
                               ("title" in step and set(step) & {"scope", "template", "roi"})):
            raise ActionError("invalid_verify")


def tpl_match(roi_png, tpl_png, roi_origin=(0, 0), threshold=0.90):
    from vision import tpl_match as match
    return match(roi_png, tpl_png, roi_origin, threshold)


def template_for(step):
    if "template" in step:
        return os.path.abspath(step["template"])
    name = step["name"].strip()
    if name in (".", "..") or any(c in name for c in '<>:"/\\|?*'):
        return None
    path = os.path.join(HERE, "templates", step.get("scope", "taskbar"), name + ".png")
    return path if os.path.isfile(path) else None


def find_step(step, *, timeout=5.0):
    start = time.monotonic()
    result = uia_find(step["name"], step.get("scope", "taskbar"), step.get("exact", False),
                      timeout=timeout)
    if result.get("ok"):
        if result.get("count") != 1 or len(result.get("hits", ())) != 1:
            return failure("ambiguous")
        return result
    # Ambiguity and an unstable target are terminal, even with a valid template.
    if result.get("error") not in ("not_found", "uia_unavailable", "uia_error", "uia_timeout",
                                   "uia_stale", "overflow_timeout", "overflow_unavailable",
                                   "taskbar_unavailable"):
        return result
    template = template_for(step)
    if not template:
        return result
    import subprocess
    from vision import fallback
    try:
        remaining = timeout - (time.monotonic() - start)
        if remaining <= 0:
            return result
        return fallback(step, template, remaining)
    except (subprocess.TimeoutExpired, TimeoutError):
        return failure("template_timeout")
    except (OSError, ImportError, ValueError, RuntimeError):
        return failure("template_unavailable")


def trim(result, verbose=False):
    out = {k: v for k, v in result.items() if k != "hits"}
    if result["ok"] and "hits" in result:
        hit = result["hits"][0]
        out.update(name=hit["name"], center=hit["center"])
    if verbose and "hits" in result:
        out["hits"] = result["hits"]
    return out


def checked_click(step, query, result):
    hit = result["hits"][0]

    def still_valid():
        if not under_pointer(hit):
            return False
        fresh = find_step(query)
        if not fresh["ok"]:
            raise ActionError(fresh["error"])
        new = fresh["hits"][0]
        return (all(hit[k] == new[k] for k in ("hwnd", "name", "center"))
                and under_pointer(new))

    if not under_pointer(hit):
        raise ActionError("target_obscured")
    before = (foreground(), fg_title())
    mouse = click(*hit["center"], guard=still_valid)
    timeout = step.get("timeout_ms", 1200)
    if "expect" in step:
        if not poll(lambda: title_matches(step["expect"], False), timeout):
            raise ActionError("verify_timeout")
    else:
        poll(lambda: (foreground(), fg_title()) != before, timeout)
    current = (foreground(), fg_title())
    # Only a known focus may receive a following type operation.
    focus = current[0] if (current[0] == hit["hwnd"] or "expect" in step) else None
    return dict(result, mouse=mouse, changed=current != before), focus


def verify(step):
    timeout = step.get("timeout_ms", 1200)
    if "title" in step:
        def verified_window():
            hwnd = foreground()
            if hwnd and title_matches(step["title"], step.get("exact", False)) and hwnd == foreground():
                return hwnd
        hwnd = poll(verified_window, timeout)
        return ({"ok": True}, hwnd) if hwnd else (failure("verify_timeout"), None)
    deadline = time.monotonic() + timeout / 1000
    last = None

    def check():
        nonlocal last
        last = find_step(step, timeout=max(0.001, deadline - time.monotonic()))
        return last["ok"] or last.get("error") not in ("not_found", "uia_timeout", "uia_stale")

    if not poll(check, timeout):
        return failure("verify_timeout"), None
    return last, None


def run_batch(steps, verbose=False):
    rows = []
    try:
        validate(steps)
    except (ActionError, UnicodeError) as exc:
        return failure(str(exc) if isinstance(exc, ActionError) else "invalid_unicode", steps=rows)
    focus = None
    previous = None
    for i, step in enumerate(steps):
        start = time.perf_counter()
        op = step["op"]
        try:
            if op == "find":
                result = find_step(step)
                previous = result
            elif op == "click":
                query = step if "name" in step else steps[i - 1]
                result = find_step(query) if "name" in step else previous
                if result["ok"]:
                    result, focus = checked_click(step, query, result)
            elif op == "verify":
                result, focus = verify(step)
            else:
                if "title" in step:
                    focus = foreground()
                    if not title_matches(step["title"], step.get("exact", False)):
                        raise ActionError("focus_mismatch")
                if not focus or focus != foreground():
                    raise ActionError("focus_unverified")
                send_text(step["text"], focus)
                result = {"ok": True}
        except ActionError as exc:
            result = failure(str(exc))
        row = trim(result, verbose)
        row.update(op=op, ms=round((time.perf_counter()-start)*1000))
        rows.append(row)
        if not result["ok"]:
            return failure(result["error"], failed=i, steps=rows)
    return {"ok": True, "steps": rows}


def read_steps(source):
    if source == "-":
        raw = sys.stdin.buffer.read(1048577)
    elif source.startswith("@"):
        with open(source[1:], "rb") as f:
            raw = f.read(1048577)
    else:
        raw = source.encode("utf-8")
    if len(raw) > 1048576:
        raise ActionError("batch_too_large")
    return json.loads(raw.decode("utf-8-sig"))


def main(args):
    verbose = len(args) >= 3 and args[-1] == "--hits"
    if verbose:
        args = args[:-1]
    cmd = args[0] if args else "help"
    if cmd == "help":
        return {"ok": True, "cmds": ["uia-find NAME [SCOPE] [exact] [--hits]",
            "uia-click NAME [SCOPE] [exact] [--hits]", "batch JSON|-|@FILE [--hits]",
            "daemon start|status|stop", "tpl-selftest"]}
    if cmd == "daemon" and len(args) == 2 and args[1] in ("start", "stop", "status"):
        return uia_client.request("stop" if args[1] == "stop" else "ping", start=args[1] == "start")
    if cmd == "batch" and len(args) == 2:
        result = run_batch(read_steps(args[1]), verbose)
    elif cmd in ("uia-find", "uia-click") and 2 <= len(args) <= 4:
        if len(args) == 4 and args[3] != "exact":
            return failure("invalid_arguments")
        step = dict(op=cmd[4:], name=args[1], scope=args[2] if len(args) >= 3 else "taskbar",
                    exact=len(args) == 4)
        batch = run_batch([step], verbose)
        if not batch["steps"]:
            return failure(batch["error"])
        result = batch["steps"][0]
        del result["op"]
    elif cmd == "tpl-selftest" and len(args) == 1:
        from vision import selftest
        return selftest()
    else:
        return failure("invalid_arguments")
    if not result["ok"] and cmd != "uia-find" and result.get("steps", True):
        shot = fail_shot()
        if shot:
            result["shot"] = shot
    return result


if __name__ == "__main__":
    try:
        output = main(sys.argv[1:])
    except (ValueError, UnicodeError, RecursionError):
        output = failure("invalid_json")
    except ActionError as exc:
        output = failure(str(exc))
    except TimeoutError:
        output = failure("timeout")
    except (OSError, RuntimeError):
        output = failure("unavailable")
    except Exception:
        output = failure("internal_error")
    line = json.dumps(output, ensure_ascii=False, separators=(",", ":")) + "\n"
    sys.stdout.buffer.write(line.encode("utf-8", errors="backslashreplace"))
    sys.exit(0 if output["ok"] else 2)

