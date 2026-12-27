# accurate-fg — 给 Muse 加上一双眼睛和一双手

**亮点：给 Muse 加了双眼睛和手。**

Muse 本来只能聊天、写代码，看不见你的电脑桌面，也碰不到鼠标。装上 accurate-fg，你的 Muse 就有了：

- 👀 **眼睛**：UIA 按名字“看清”任务栏、托盘、桌面上每个按钮在哪，模板匹配兜底认图标——不用截图猜坐标，看得准。
- 🖐️ **手**：丝滑真鼠标滑过去点，120 步/秒缓入缓出，你能看清它怎么移动、点到哪。
- 🧠 **分寸**：多匹配/找不到就停住不乱点，点击后本地验证前台窗口，只回 JSON 文本，一次约几百 token，省额度。

让每个人的 Muse 都能像 boss 的 Muse 一样，亲手操作你的 Windows 电脑：开微信、点托盘、打开应用，快、准、省额度。免费公开，MIT。

## 前提（先看这个）
眼睛和手在你的 Windows 电脑上，Muse 得先能连上这台电脑，二选一：
- **手机 Muse**：需要先用 **MuseLink** 把手机 Muse 连上电脑，电脑只装本工具即可，**不用挂梯子**。
- **Muse 桌面版**：直接在电脑上运行，**不用 MuseLink**，装本技能包就能用；但桌面版在国内使用需要**一直挂梯子**。

## 原理
1. **UIA 按名字定位**（系统自带 .NET UI Automation，不用装库）：精确匹配优先，子串其次；**多匹配/没找到直接失败，绝不乱点**。
2. **模板匹配兜底**（C# NCC，阈值 0.90 门控）：UIA 找不到时用图标模板匹配，分数不够不点。
3. **丝滑真鼠标**：120 步/秒缓入缓出滑到元素正中心，能看清移动轨迹。
4. **本地验证**：点击后回读前台窗口标题确认。
5. **只回 JSON 文本**（<1KB），失败才截局部图——给 AI agent 调用省额度，一次约几百 token，旧截图流程 2–5 万。

## 硬规矩
- 坐标全物理像素（DPI-aware），禁止逻辑/物理混用。
- 禁止盲点缓存坐标（任务栏图标会移位，同日实测移位两次）。
- 托盘应用先点开「显示隐藏的图标」再按名字找；微信必须从托盘图标打开，不能切窗口（会卡住）。

## 用法
```powershell
# 查找（不点击）
python accurate_fg.py uia-find 微信 tray
python accurate_fg.py uia-find ChatGPT taskbar

# 查找并丝滑点击
python accurate_fg.py uia-click 微信 tray

# 模板匹配自测
python accurate_fg.py tpl-selftest
```
scope: `tray`（托盘，含溢出面板）/ `taskbar`（任务栏）/ `desktop`（桌面窗口）。

## 依赖
- Windows 10/11，Python 3.10+（标准库即可；模板匹配自测需 Pillow）
- PowerShell（系统自带，UIA 定位用）
- 模板匹配 exe 由 `tpl_match.cs` 用系统 csc 编译，无第三方库

## 下载
夸克网盘：https://pan.quark.cn/s/87fd3cfa649e （永久有效）

## 许可证
MIT，免费使用、修改、分发。
