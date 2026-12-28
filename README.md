# accurate-fg — 给 Muse 加上一双眼睛和一双手

**亮点：给 Muse 加了双眼睛和手。**

Muse 本来只能聊天、写代码，看不见你的电脑桌面，也碰不到鼠标。装上 accurate-fg，你的 Muse 就有了：

- 👀 **眼睛**：UIA 按名字“看清”任务栏、托盘、顶层窗口每个按钮在哪，模板匹配兜底认图标——不用截图猜坐标，看得准。
- 🖐️ **手**：丝滑真鼠标滑过去点，120 步/秒缓入缓出，你能看清它怎么移动、点到哪。
- 🧠 **分寸**：多匹配/找不到就停住不乱点，点击后本地验证前台窗口，只回紧凑 JSON，一次约几百 token，省额度。

让每个人的 Muse 都能像 boss 的 Muse 一样，亲手操作你的 Windows 电脑：开微信、点托盘、打开应用，快、准、省额度。免费公开，MIT。

## 前提（先看这个）
眼睛和手在你的 Windows 电脑上，Muse 得先能连上这台电脑，二选一：
- **手机 Muse**：需要先用 **MuseLink** 把手机 Muse 连上电脑，电脑只装本工具即可，**不用挂梯子**。
- **Muse 桌面版**：直接在电脑上运行，**不用 MuseLink**，装本技能包就能用；但桌面版在国内使用需要**一直挂梯子**。

## 2026-12-28 优化版
- **UIA 常驻守护**：当前 Windows 会话命名管道服务查询，不再每次启动 PowerShell 冷启动；托盘面板 50ms 轮询等坐标稳定，不再固定等待。
- **三级匹配**：精确 > 前缀 > 子串；最高级仍多命中返回 `ambiguous`，绝不乱点。
- **batch 链式批处理**：一次完成 find/click/type/verify 多步，只回紧凑 JSON；失败即停，失败截图缩为 400×300。
- **模板兜底接链**：UIA 找不到时用 `templates/<scope>/<name>.png` 本地 PNG 模板，NCC 阈值 0.90，低分/多目标失败不点。
- **UTF-8 全入口**：修复原版中文输出 `UnicodeDecodeError`。
- 鼠标 120 步/秒丝滑手感不变。

实测（每组 10 次，详见 [BENCH.md](BENCH.md)）：托盘找微信 1535.5ms → **398.8ms**（p95 461.7ms，尾延迟未达 <400ms 目标，如实标注）；任务栏 551.7ms → **87.8ms**；顶层窗口 498.0ms → **73.5ms**；优化版成功率 10/10，17 项单元测试通过。

## 原理
1. **UIA 按名字定位**（系统自带 .NET UI Automation，常驻守护进程）：精确/前缀/子串三级评分；**多匹配/没找到直接失败，绝不乱点**。
2. **模板匹配兜底**（C# NCC，阈值 0.90 门控）：UIA 找不到时用图标模板匹配，分数不够不点。
3. **丝滑真鼠标**：120 步/秒缓入缓出滑到元素正中心，能看清移动轨迹；点击前复查鼠标下仍是目标窗口。
4. **本地验证**：点击后回读前台窗口标题确认。
5. **只回紧凑 JSON**，失败才截 400×300 局部图——给 AI agent 调用省额度，一次约几百 token，旧截图流程 2–5 万。

## 硬规矩
- 坐标全物理像素（DPI-aware），禁止逻辑/物理混用。
- 禁止盲点缓存坐标（任务栏图标会移位，同日实测移位两次）。
- 托盘应用先展开「显示隐藏的图标」再按名字找（工具内置自愈展开）；微信必须从托盘图标打开，不能切窗口（会卡住）。

## 用法
```powershell
python accurate_fg.py daemon start
python accurate_fg.py uia-find 微信 tray
python accurate_fg.py uia-click 微信 tray
python accurate_fg.py uia-find 开始 taskbar --hits
python accurate_fg.py tpl-selftest
python accurate_fg.py daemon stop
```
scope：`tray`（托盘，含溢出面板）/ `taskbar`（任务栏）/ `windows`（顶层窗口）。

批处理（JSON 数组，整批预校验，任一步失败立即停）：
```powershell
$steps = @'
[
  {"op":"find","name":"准确窗口标题","scope":"windows","exact":true},
  {"op":"click","expect":"准确窗口标题已打开"},
  {"op":"type","title":"准确窗口标题已打开","exact":true,"text":"要输入的文字"},
  {"op":"verify","title":"准确窗口标题已打开","exact":true}
]
'@
$steps | python accurate_fg.py batch -
```

## 验证与基准
```powershell
python -B -m unittest discover -s tests -v
python -B tests/desktop_smoke.py
python -B tests/ranking_smoke.py
python -B tests/template_smoke.py
python -B bench.py --runs 10 --markdown BENCH.md --samples bench_samples.json
```

## 依赖
- Windows 10/11 桌面会话，Python 3.10+（优化版在 3.13.14 实测）
- .NET Framework 4.x 的 `csc.exe` 与 UIAutomation 程序集（系统自带，首次查询自动编译守护进程）
- 模板匹配需 Pillow

## 下载
夸克网盘：https://pan.quark.cn/s/14e5cf9672a9 （永久有效，文件夹分享）

## 许可证
MIT，免费使用、修改、分发。
