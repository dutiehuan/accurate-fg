# 安装说明（面向 Muse 用户）

让你的 Muse 也能准确操作 Windows 前台：快、准、省额度。

## 前提（先看这个）
- **手机 Muse**：需要先用 **MuseLink** 连上你的 Windows 电脑，电脑只装本工具，不用挂梯子。
- **Muse 桌面版**：直接在电脑上运行，不用 MuseLink；但桌面版在国内使用需要一直挂梯子。

## 1. 下载
从夸克网盘下载 accurate-fg.zip（链接见 README），解压。

## 2. 放到电脑
把解压出的 `accurate-fg` 文件夹放到你的 Windows 电脑任意目录，
例如 `D:\muse聊天\accurate-fg\`（路径尽量无空格）。

## 3. 告诉你的 Muse
把这句话发给你的 Muse：

> 把 accurate-fg 装成技能：读 SKILL.md，以后前台操作默认走 UIA 按名定位+丝滑鼠标，只回 JSON 不截图，禁止盲点缓存坐标。

你的 Muse 会读 `SKILL.md` 并按规矩执行。

## 4. 验证
让 Muse 执行：
```powershell
python accurate_fg.py uia-find 微信 tray
```
返回 ok=true、唯一命中、带中心坐标即装好。

## 依赖
Windows 10/11 + Python 3.10+（3.13 实测）；.NET Framework 4.x csc.exe 与 UIAutomation 系统自带，首次查询自动编译守护进程；模板匹配需 Pillow。
