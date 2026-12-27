---
name: accurate-fg
description: 给 Muse 加双眼睛和手：UIA按名看清桌面元素+模板匹配认图标（眼睛），丝滑真鼠标亲手点击（手），只回JSON省额度。操作电脑、点托盘/任务栏图标、打开应用时用。
---

# accurate-fg 技能 — 给 Muse 加上一双眼睛和一双手

亮点在于给 Muse 加了双眼睛和手：眼睛用 UIA 按名字看清任务栏/托盘/桌面每个按钮在哪、模板匹配兜底认图标，不用截图猜坐标；手用丝滑真鼠标滑过去亲手点，用户能看清移动。让每个人的 Muse 都能像 boss 的 Muse 一样操作 Windows 电脑：快、准、省额度。

## 何时用
- 打开托盘/任务栏应用（微信、Codex 等）
- 点击桌面应用图标、窗口按钮
- 任何需要真鼠标前台操作、且要看清移动的场景

## 定位链（按序，成功即停）
1. UIA 按名字定位：`python accurate_fg.py uia-click <名字> <tray|taskbar|desktop>`
   - 精确匹配优先，子串其次；多匹配/没找到直接失败，绝不乱点
   - 托盘先点开「显示隐藏的图标」再找（工具内置）
2. 模板匹配兜底：UIA 找不到时用图标模板，分数≥0.90 才点
3. 丝滑真鼠标 120 步/秒滑到元素正中心
4. 本地验证前台窗口标题，JSON 返回

## 硬规矩
- 坐标全物理像素，禁止逻辑/物理混用
- 禁止盲点缓存坐标（任务栏会移位）
- 微信从托盘图标打开，不切窗口（会卡住）
- 只回 JSON 文本，失败才截局部图；一次约几百 token
- 多匹配停住上报，不猜

## 示例
```powershell
python accurate_fg.py uia-click 微信 tray
python accurate_fg.py uia-find ChatGPT taskbar
```
