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
- **PC 端注意**：请先将「🎮 登录游戏」的选项「选择是否启动游戏」改为 **不启动游戏（游戏已在后台）** 并手动启动游戏——默认的「启动游戏」走安卓 `StartApp`，不适用于 Win32 控制器；现有图像模板按安卓端截取，PC 端若窗口分辨率 / 布局不同可能需要自行补图或调整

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
├── interface.json      # 任务、选项与控制器定义（Project Interface V2）
└── resource/
    ├── pipeline/       # 任务流水线
    ├── image/          # 图像模板
    └── model/          # OCR 等模型
agent/                  # Python 自定义动作 / 识别器
docs/zh_cn/develop/     # 开发与打包说明
```

## 说明

- 自用稳定，日常够用；遇到问题会更新修复。
- 长期不更新，即视为弃坑。
- 本项目以 [MIT License](LICENSE) 开源，仅供学习与个人使用；请遵守游戏用户协议，使用脚本产生的账号风险由使用者自行承担。
