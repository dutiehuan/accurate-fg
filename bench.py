"""Real Windows lookups. Keep timings and error codes, never desktop contents."""
import argparse
from collections import Counter
import datetime
import json
import locale
import math
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time

import accurate_fg as fg
import uia_client

ROOT = Path(__file__).resolve().parent
DEFAULTS = {"tray": "微信", "taskbar": "开始", "windows": "Program Manager"}
LIMITS = {"tray": 400, "taskbar": 150}
MODES = {"baseline": "原版默认", "utf8": "原版加 UTF-8", "cli": "优化版 CLI",
         "resident": "优化版进程内"}
PANELS = ("TopLevelWindowForOverflowXamlIsland", "NotifyIconOverflowWindow")


def panel_visible():
    return any(fg.u.IsWindowVisible(fg.u.FindWindowW(cls, None)) for cls in PANELS)


def collapse():
    if panel_visible():
        closed = uia_client.request("collapse")
        if not closed["ok"] or not fg.poll(lambda: not panel_visible(), 1500):
            raise RuntimeError("cannot_collapse_tray")


def cli(mode, scope, name):
    script = ROOT/"accurate_fg.py" if mode == "cli" else ROOT/"baseline/accurate_fg.py"
    cmd = [sys.executable]
    if mode == "utf8":
        cmd += ["-X", "utf8"]
    cmd += [str(script), "uia-find", name, scope]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=35, cwd=ROOT)
    except subprocess.TimeoutExpired:
        return fg.failure("process_timeout")
    if b"UnicodeDecodeError" in r.stderr or b"UnicodeEncodeError" in r.stderr:
        return fg.failure("unicode_error")
    try:
        data = json.loads(r.stdout.decode("utf-8"))
    except (UnicodeError, ValueError):
        return fg.failure("invalid_output")
    if data.get("ok") and r.returncode:
        return fg.failure("process_error")
    return data


def sample(mode, scope, name, opened=False):
    if scope == "tray":
        if not opened:
            collapse()
        elif not panel_visible():
            fg.uia_find(name, "tray")
            if not panel_visible():
                raise RuntimeError("cannot_open_tray")
    t = time.perf_counter()
    if mode == "resident":
        d = fg.run_batch([{"op": "find", "scope": scope, "name": name}])["steps"][0]
    else:
        d = cli(mode, scope, name)
    elapsed = round((time.perf_counter()-t)*1000, 2)
    if d.get("ok"):
        hit = d["hits"][0] if d.get("hits") else d
        if (d.get("count") != 1 or name.casefold() not in hit.get("name", "").casefold()
                or len(hit.get("center", [])) != 2):
            return {"ms": elapsed, "error": "incorrect_hit"}
        return {"ms": elapsed}
    return {"ms": elapsed, "error": d.get("error", "failed")}


def summary(rows):
    times = sorted(r["ms"] for r in rows)
    n = len(times)
    errors = Counter(r["error"] for r in rows if "error" in r)
    success = n - sum(errors.values())
    return {"n": n, "ok": success, "success_pct": round(100*success/n, 1),
            "avg_ms": round(statistics.fmean(times), 1),
            "p95_ms": round(times[math.ceil(.95*n)-1], 1), "errors": dict(errors)}


def run(names, runs, modes):
    was_open = panel_visible()
    results = {}
    try:
        uia_client.request("ping")
        for scope, name in names.items():
            fg.uia_find(name, scope)
            for mode in modes:
                results[f"{scope}/{mode}"] = [sample(mode, scope, name) for _ in range(runs)]
            if scope == "tray":
                for mode in ("cli", "resident"):
                    results[f"tray_open/{mode}"] = [
                        sample(mode, scope, name, opened=True) for _ in range(runs)]
    finally:
        if not was_open:
            collapse()
        elif not panel_visible():
            fg.uia_find(names["tray"], "tray")
    return results


def markdown(env, stats, defaults):
    queries = "托盘查找「微信」，任务栏查找「开始」，顶层窗口查找「Program Manager」。" if defaults else (
        "使用命令行指定的查询名，报告不保存自定义标题。")
    lines = [
        "# accurate-fg 实机基准",
        "",
        f"{env['date']} · Windows {env['windows']} · Python {env['python']} · 系统编码 {env['encoding']}。",
        "", queries,
        "", "每组先预热，计时只包含实际查找。托盘默认从关闭状态开始，收起面板的准备时间不计入。另列面板已展开时的结果。",
        "", "| 场景 | 入口 | 成功数 | 成功率 | 平均 ms | p95 ms | 失败原因 |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for key, s in stats.items():
        scope, mode = key.split("/")
        scene = {"tray": "tray 关闭", "tray_open": "tray 已开"}.get(scope, scope)
        err = "、".join(f"{k} × {v}" for k, v in s["errors"].items()) or "—"
        lines.append(f"| {scene} | {MODES[mode]} | {s['ok']}/{s['n']} | {s['success_pct']:.1f}% | "
                     f"{s['avg_ms']:.1f} | {s['p95_ms']:.1f} | {err} |")
    lines += ["", "## 验收口径", "",
              "CLI 从启动 Python 前计时，直到取得并解析输出。进程内通过已加载的 Python 调用同一套查找逻辑，包含管道往返和实时 UIA 枚举。两者都复用已启动的 UIA 服务。",
              "",
              "原版默认直接运行未修改的副本。加 UTF-8 的对照组只增加 Python 启动参数 -X utf8，便于单独判断原版的解码问题。",
              "",
              "成功要求唯一命中、有中心坐标且名称包含查询词。平均和 p95 均包含失败用时，p95 使用最近秩法，取升序第 ⌈0.95n⌉ 项。判断耗时使用严格小于。",
              ""]
    for scope, limit in LIMITS.items():
        for mode in ("cli", "resident"):
            s = stats[f"{scope}/{mode}"]
            mean = "达标" if s["avg_ms"] < limit else "未达标"
            tail = "达标" if s["p95_ms"] < limit else "未达标"
            lines.append(f"- {scope} {MODES[mode]} 的目标为 <{limit} ms，平均{mean}，p95 {tail}。")
    lines += ["", "不计首次编译和启动服务。预热后不缓存目标坐标。基准会打开和收起托盘面板，全程不点击匹配到的应用。",
              "", f"本次每组 {env['runs']} 次。原始样本仅记录各次耗时和错误码。"]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--optimized-only", action="store_true")
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--samples", type=Path)
    for scope, name in DEFAULTS.items():
        parser.add_argument("--"+scope, default=name)
    args = parser.parse_args()
    names = {key: getattr(args, key) for key in DEFAULTS}
    if args.runs < 2 or not all(n.strip() for n in names.values()):
        raise ValueError("invalid_parameters")
    env = dict(date=datetime.date.today().isoformat(), windows=platform.version(),
               python=platform.python_version(), encoding=locale.getencoding(), runs=args.runs)
    rows = run(names, args.runs, ("cli", "resident") if args.optimized_only else MODES)
    stats = {k: summary(v) for k, v in rows.items()}
    if args.samples:
        args.samples.write_text(json.dumps(dict(env=env, samples=rows), indent=2)+"\n", encoding="utf8")
    if args.markdown:
        args.markdown.write_text(markdown(env, stats, names == DEFAULTS), encoding="utf8")
    return {"ok": True, "results": stats}


if __name__ == "__main__":
    try:
        result = main()
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as exc:
        reason = str(exc) if type(exc) in (RuntimeError, ValueError) else type(exc).__name__
        result = {"ok": False, "error": reason}
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(0 if result["ok"] else 2)
