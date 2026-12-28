"""Local Win32 test target. Run with a fresh output path, then delete that file after use."""
import argparse
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path


def bind(dll, name, result, *args):
    func = getattr(dll, name)
    func.restype, func.argtypes = result, args
    return func


user = c.WinDLL("user32", use_last_error=True)
kernel = c.WinDLL("kernel32", use_last_error=True)
module = bind(kernel, "GetModuleHandleW", w.HINSTANCE, w.LPCWSTR)
default_proc = bind(user, "DefWindowProcW", w.LPARAM, w.HWND, w.UINT, w.WPARAM, w.LPARAM)
create = bind(user, "CreateWindowExW", w.HWND, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD,
              c.c_int, c.c_int, c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID)
get_client = bind(user, "GetClientRect", w.BOOL, w.HWND, c.POINTER(w.RECT))
get_text = bind(user, "GetWindowTextW", c.c_int, w.HWND, w.LPWSTR, c.c_int)
set_text = bind(user, "SetWindowTextW", w.BOOL, w.HWND, w.LPCWSTR)
get_message = bind(user, "GetMessageW", w.BOOL, w.LPMSG, w.HWND, w.UINT, w.UINT)
translate = bind(user, "TranslateMessage", w.BOOL, w.LPMSG)
dispatch = bind(user, "DispatchMessageW", w.LPARAM, w.LPMSG)
set_timer = bind(user, "SetTimer", w.WPARAM, w.HWND, w.WPARAM, w.UINT, w.LPVOID)
destroy = bind(user, "DestroyWindow", w.BOOL, w.HWND)
is_window = bind(user, "IsWindow", w.BOOL, w.HWND)
show = bind(user, "ShowWindow", w.BOOL, w.HWND, c.c_int)
metric = bind(user, "GetSystemMetrics", c.c_int, c.c_int)


class WindowClass(c.Structure):
    _fields_ = [
        ("style", w.UINT), ("proc", w.LPVOID), ("class_extra", c.c_int),
        ("window_extra", c.c_int), ("instance", w.HINSTANCE), ("icon", w.HICON),
        ("cursor", w.HANDLE), ("background", w.HBRUSH), ("menu", w.LPCWSTR),
        ("name", w.LPCWSTR),
    ]


register = bind(user, "RegisterClassW", w.ATOM, c.POINTER(WindowClass))


def checked(result):
    if not result:
        raise c.WinError(c.get_last_error())
    return result


def run(output):
    prefix = f"AccurateFG-{os.getpid()}-"
    ready, clicked = prefix + "就绪", prefix + "已点击"
    instance = checked(module(None))
    wc = WindowClass(proc=c.cast(default_proc, w.LPVOID), instance=instance,
                     name="AccurateFGFixture")
    checked(register(c.byref(wc)))
    width, height = 480, 200
    # Topmost, caption and system menu. The full client area is one native EDIT.
    window = checked(create(0x8, wc.name, ready, 0x00C80000, (metric(0) - width) // 2,
                            (metric(1) - height) // 2, width, height, None, None, instance, None))
    rect = w.RECT()
    checked(get_client(window, c.byref(rect)))
    edit = checked(create(0, "EDIT", "", 0x50000080, 0, 0, rect.right, rect.bottom,
                          window, None, instance, None))
    timeout = checked(set_timer(None, 0, 60_000, None))
    show(window, 5)
    print(json.dumps(dict(pid=os.getpid(), hwnd=window, ready=ready, clicked=clicked)), flush=True)

    message = w.MSG()
    buf = c.create_unicode_buffer(4096)
    previous = ""
    armed = False
    while True:
        result = get_message(c.byref(message), None, 0, 0)
        if result < 0:
            raise c.WinError(c.get_last_error())
        if result == 0:
            break
        if message.hWnd == window and message.message == 0x10:  # WM_CLOSE
            break
        if message.message == 0x113 and message.wParam == timeout:  # WM_TIMER
            break
        if message.hWnd == edit and message.message == 0x201:  # WM_LBUTTONDOWN
            checked(set_text(window, clicked))
            armed = True
        translate(c.byref(message))
        dispatch(c.byref(message))
        if not is_window(window):
            return
        if armed and message.hWnd == edit:
            get_text(edit, buf, len(buf))
            if buf.value != previous:
                previous = buf.value
                output.seek(0)
                output.write(previous.encode("utf-8", errors="replace"))
                output.truncate()
                output.flush()
    destroy(window)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("xb") as stream:
        run(stream)
