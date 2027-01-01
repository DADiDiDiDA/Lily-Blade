# 铃兰之剑 · 日常挂机

[![Release](https://img.shields.io/github/v/release/DADiDiDiDA/Lily-Blade?label=release)](https://github.com/DADiDiDiDA/Lily-Blade/releases/latest)
[![License](https://img.shields.io/github/license/DADiDiDiDA/Lily-Blade?label=license)](LICENSE)
[![MaaFramework](https://img.shields.io/badge/framework-MaaFramework-blueviolet)](https://github.com/MaaXYZ/MaaFramework)
![Platform](https://img.shields.io/badge/platform-Windows%20%2B%20Android-3ddc84)

> 个人自用存档：基于 [MaaFramework](https://github.com/MaaXYZ/MaaFramework) 把《铃兰之剑：为这和平的世界》的日常任务自动化。
> 任务逻辑都写在 `assets/` 里，欢迎直接 copy 改造，无需询问，也无需另行告知。
> 模拟器仅在 MuMu 模拟器上测试过；PC 端已配置 Win32 控制器。

## 它能做什么

基于 `assets/interface.json` 共提供 **9 项任务**，**默认全部勾选**；在 MAA 启动器（MFAAvalonia）的任务列表中勾选 / 取消对应项，即可自定义要运行的任务。

| 任务 | 说明 | 默认勾选 | 相关选项 |
| --- | --- | --- | --- |
| **🎮 登录游戏** | 启动并进入游戏主界面，可在选项中关闭自动启动 | 是 | 选择是否启动游戏 |
| **📧 领取邮件奖励** | 一键领取邮箱内的全部奖励 | 是 | — |
| **💗 友情点互送** | 领取好友赠送的友情点并自动回赠 | 是 | — |
| **⚔️ 记忆巡回** | 刷取体力，默认记忆巡回，可在选项中更换副本 | 是 | 记忆巡回选择 |
| **⚔️ 神兵试炼** | 刷取体力，默认神兵试炼，可在选项中更换副本 | 是 | 神兵试炼选择 |
| **⚔️ 光辉锻铸** | 刷取体力，默认光辉锻铸，可在选项中更换副本 | 是 | 光辉锻铸选择 |
| **⚔️ 荣耀之战一次** | 完成一次荣耀之战 | 是 | — |
| **📋 领取每日任务奖励** | 领取每日任务奖励 | 是 | — |
| **🌾 丰饶之角奖励领取** | 领取丰饶之角奖励 | 是 | — |

## 任务选项

| 适用任务 | 选项 | 可选值 | 默认 |
| --- | --- | --- | --- |
| 🎮 登录游戏 | 选择是否启动游戏 | 启动游戏 / 不启动游戏（游戏已在后台） | 启动游戏 |
| ⚔️ 记忆巡回 | 记忆巡回选择 | 记忆巡回 / 实战训练 / 星辰试炼 / 光辉锻铸 / 进阶试炼 / 神兵试炼 | 记忆巡回 |
| ⚔️ 神兵试炼 | 神兵试炼选择 | 神兵试炼 / 实战训练 / 记忆巡回 / 星辰试炼 / 光辉锻铸 / 进阶试炼 | 神兵试炼 |
| ⚔️ 光辉锻铸 | 光辉锻铸选择 | 光辉锻铸 / 星辰试炼 / 记忆巡回 / 实战训练 / 进阶试炼 / 神兵试炼 | 光辉锻铸 |

> 三项副本选择的可选内容相同（仅排序不同），默认值均为各自任务同名的副本；三个刷体力任务因此可互相切换副本。

## 使用前准备

- **控制器**（二选一，默认 **桌面端（Windows）**）：
    - 桌面端（Windows），匹配窗口标题含「铃兰之剑」或「Sword of Convallaria」、类名为 `UnityWndClass` 的客户端窗口；连接方式与其它 PC 项目一致（`PrintWindow` 截图、`Seize` 鼠键）
    - 安卓端（ADB），`display_short_side: 720`
- **模拟器**：MuMu 模拟器，分辨率建议 **1920 × 1080**
- **PC 端注意**：请先将「🎮 登录游戏」的选项「选择是否启动游戏」改为 **不启动游戏（游戏已在后台）**；默认的「启动游戏」走安卓 `StartApp`，不适用于 Win32 控制器。游戏由下方 pretask 自动启动。现有图像模板按安卓端截取，PC 端若窗口分辨率 / 布局不同可能需要自行补图或调整

### PC 端 TapTap 自动启动（pretask）

选择 **桌面端（Windows）** 控制器时，运行任务前会自动执行 `pretask` 脚本（`assets/resource/agent/`）；安卓端等非 Win32 控制器不会触发（`interface.json` 的 `pretask.controller` 限定「桌面端」，脚本另按 MFA 注入的 `PI_CONTROLLER` 控制器类型兜底校验，非 Win32 直接跳过并以退出码 0 结束）：

1. 游戏已在运行则直接跳过，不打扰当前游戏
2. 否则激活 TapTap（未运行则启动）；优先通过资源管理器打开同目录 `taptap.lnk`（等效用户双击，避免 TapTap 对非 Shell 父进程直接启动静默退出），快捷方式缺失或指向目标失效时自动降级从注册表 / 常见安装路径定位 `TapTap.exe`
3. OCR 点击顶部「游戏库」导航
4. OCR 在左侧边栏定位并点击「铃兰之剑」条目
5. OCR 定位「开始游戏」按钮并点击；若显示「更新 / 下载 / 安装」，等待其变为「开始游戏」再点
6. 等待游戏进程 `SoC.exe` 与游戏窗口（类名 `UnityWndClass`、标题含「铃兰之剑」或「Sword of Convallaria」）出现后结束预处理

使用要求：

- 安装 **Python 3** 并加入系统 PATH，安装依赖：`pip install psutil pyautogui opencv-python numpy pillow`
- OCR 使用 Windows 自带 `Windows.Media.Ocr`（中文版 Windows 默认带中文识别语言），无需额外安装 OCR 库
- 识别区域按 TapTap 窗口矩形相对计算，窗口移动 / 缩放不影响；若需绑定到指定快捷方式，可右键 TapTap 启动程序创建快捷方式，放到 `assets/resource/agent/` 并命名为 `taptap.lnk`（本机路径，不入库）
- 运行日志在 `assets/resource/agent/__pycache__/pretask_run.log`，失败时会在同目录打包现场截图与日志为 `pretask_fail_*.zip`

## 安装与运行

### 下载发布包（推荐）

1. 前往 [Releases](https://github.com/DADiDiDiDA/Lily-Blade/releases/latest)，按操作系统与架构下载对应压缩包：
    - Windows 通常选择 `Lily-Blade-win-x86_64-v*.zip`（ARM 设备选 `aarch64`）
    - macOS / Linux / Android 同理，按 `<os>-<arch>` 选择
2. 解压后运行目录中的 MFAAvalonia 启动器（Windows 为 `MFAAvalonia.exe`）。
    - 启动器为非自包含发布，若提示缺少运行时，请先安装 [.NET 10 Runtime](https://dotnet.microsoft.com/download/dotnet/10.0)
    - Android 平台压缩包不含桌面启动器，仅包含 MaaFramework 资源文件
3. 按「使用前准备」完成模拟器与游戏设置，在启动器中勾选任务后开始运行

### 从源码运行与打包

本仓库基于 [MaaPracticeBoilerplate](https://github.com/MaaXYZ/MaaPracticeBoilerplate) 模板：本地调试与构建流程见 [开发文档](docs/zh_cn/develop/how_to_develop.md)；推送 `v*` 标签后由 [install 工作流](.github/workflows/install.yml) 自动打包并发布 Release。

## 项目结构

```text
assets/
├── interface.json      # 任务、选项、控制器与 pretask 定义（Project Interface V2）
└── resource/
    ├── pipeline/       # 任务流水线
    ├── image/          # 图像模板
    ├── model/          # OCR 等模型
    └── agent/          # PC 端 pretask 脚本（TapTap 启动、OCR 辅助、taptap.lnk）
agent/                  # Python 自定义动作 / 识别器
docs/zh_cn/develop/     # 开发与打包说明
```

## 说明

- 自用稳定，日常够用；遇到问题会更新修复。
- 长期不更新，即视为弃坑。
- 本项目以 [MIT License](LICENSE) 开源，仅供学习与个人使用；请遵守游戏用户协议，使用脚本产生的账号风险由使用者自行承担。
