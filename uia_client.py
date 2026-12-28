"""Local Windows UIA transport. No per-query PowerShell, no cached coordinates."""
import ctypes
from ctypes import wintypes
import hashlib
import json
import msvcrt
import os
import time

BASE = os.path.dirname(os.path.abspath(__file__))
FRAMEWORK = os.path.join(os.environ["WINDIR"], "Microsoft.NET/Framework64/v4.0.30319")
SOURCE = os.path.join(BASE, "uia_server.cs")
with open(SOURCE, "rb") as f:
    VERSION = hashlib.sha256(f.read() + BASE.encode()).hexdigest()[:16]
K = ctypes.WinDLL("kernel32", use_last_error=True)
K.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                          ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
K.CreateFileW.restype = wintypes.HANDLE
K.PeekNamedPipe.argtypes = (wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
                            ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p)
_session = wintypes.DWORD()
if not K.ProcessIdToSessionId(os.getpid(), ctypes.byref(_session)):
    raise ctypes.WinError(ctypes.get_last_error())
PIPE = f"accurate_fg_{_session.value}_{VERSION}"
ADDRESS = "\\\\.\\pipe\\" + PIPE


def build(source, version, references):
    from pathlib import Path
    import tempfile
    import subprocess
    source = Path(source)
    folder = Path(BASE) / ".build"
    target = folder / f"{source.stem}-{version}.exe"
    if target.is_file():
        return target
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        exe = Path(tmp) / target.name
        args = [str(Path(FRAMEWORK) / "csc.exe"), "/nologo", "/optimize+", "/codepage:65001",
                "/out:" + str(exe)] + ["/r:" + str(Path(FRAMEWORK) / dll) for dll in references]
        result = subprocess.run([*args, str(source)], capture_output=True,
                                creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
        if result.returncode:
            raise RuntimeError("build_failed")
        try:
            exe.rename(target)
        except FileExistsError:  # concurrent first launch
            pass
    return target


def launch():
    import subprocess
    exe = build(SOURCE, VERSION, ["System.Web.Extensions.dll", "WPF/WindowsBase.dll",
                                  "WPF/UIAutomationTypes.dll", "WPF/UIAutomationClient.dll"])
    return subprocess.Popen([str(exe), PIPE], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def request(op, *, start=True, timeout=5.0, **args):
    # Restrict impersonation by the pipe server (SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION).
    data = (json.dumps(dict(op=op, **args), ensure_ascii=False) + "\n").encode("utf-8")
    if len(data) > 4096:
        raise ValueError("request_too_large")
    deadline = time.monotonic() + timeout
    process = None
    while True:
        handle = K.CreateFileW(ADDRESS, 0xC0000000, 0, None, 3, 0x110000, None)
        if handle != wintypes.HANDLE(-1).value:
            break
        err = ctypes.get_last_error()
        if err == 2 and not start:
            return {"ok": False, "error": "not_running"}
        if err == 2 and process is None:
            process = launch()
        elif err not in (2, 231):
            raise ctypes.WinError(err)
        if time.monotonic() >= deadline:
            raise TimeoutError()
        time.sleep(0.005)
    fd = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
    with os.fdopen(fd, "r+b", buffering=0) as pipe:
        pipe.write(data)
        buf = bytearray()
        available = wintypes.DWORD()
        while not buf.endswith(b"\n"):
            if time.monotonic() >= deadline:
                raise TimeoutError()
            if not K.PeekNamedPipe(handle, None, 0, None, ctypes.byref(available), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if available.value:
                buf.extend(pipe.read(available.value))
            else:
                time.sleep(0.001)
        return json.loads(buf.decode("utf-8"))
