# ZUT Campus

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Windows 构建](https://github.com/hhggij/ZUT-Campus/actions/workflows/windows.yml/badge.svg)](https://github.com/hhggij/ZUT-Campus/actions/workflows/windows.yml)

**中原工学院校园网桌面连接工具，支持 macOS 和 Windows。**

连接 `zut-stu` 后自动尝试认证，也可以手动连接、断开和切换账号。

[下载与版本](docs/downloads.md) · [安装指南](docs/installation.md) · [常见问题](docs/faq.md) · [更新记录](CHANGELOG.md) · [参与开发](CONTRIBUTING.md)

## 下载

| 平台 | 当前发布版本 | 下载 | 支持情况 |
| --- | --- | --- | --- |
| macOS | [2.17](https://github.com/hhggij/ZUT-Campus/releases/tag/macos-v2.17) | [DMG 安装包](https://github.com/hhggij/ZUT-Campus/releases/download/macos-v2.17/ZUT-Campus-Mac-2.17.dmg) | Apple Silicon，macOS 13+，需要可用的 `/usr/bin/python3` |
| Windows | [2.0.5](https://github.com/hhggij/ZUT-Campus/releases/tag/windows-v2.0.5) | [EXE 安装版](https://github.com/hhggij/ZUT-Campus/releases/download/windows-v2.0.5/ZUT-Campus-Windows-2.0.5-Setup.exe) · [ZIP 便携版](https://github.com/hhggij/ZUT-Campus/releases/download/windows-v2.0.5/ZUT-Campus-Windows-2.0.5-Portable.zip) | Windows 10 1809+ / Windows 11 x64；校园网认证待实机验证 |

Windows 已完成本机离线外观和便携 EXE 启动验证。Mac 中的 Windows 虚拟机可用于界面测试，真实认证需要网卡取得校园 IP。Intel Mac 和 Windows 原生 ARM64 尚未构建验证。

安装包、校验信息及历史版本见 [下载与版本](docs/downloads.md)。两端版本独立编号，请按操作系统选择。

## 主要功能

- **双账号配置**：支持移动、电信、联通；在本机系统凭据存储中保存账号密码。
- **自动认证与重试**：加入校园网络后尝试登录，处理设备占用后的再次认证。
- **连接与账号切换**：离线切换保存选择，在线切换先注销再登录。
- **状态与日志**：联网计时、状态刷新、日志查看和暂停自动连接。
- **桌面常驻**：macOS 菜单栏、Windows 托盘，提供主题外观设置。
- **使用须知**：首次确认，协议变化后重新确认，同意记录及 SHA-256 保存在本机。

| 操作 | macOS | Windows |
| --- | --- | --- |
| 关闭主窗口 | 隐藏窗口，菜单栏继续运行 | 隐藏窗口，托盘继续运行 |
| 退出菜单栏 / 托盘 | 独立后台认证服务继续运行 | 自动连接随程序停止，不主动注销网络 |
| 暂停自动连接 | 在设置中暂停 | 在应用中暂停 |

## 开始使用

1. 下载对应平台安装包，安装或解压后打开应用。
2. 阅读使用须知，确认后填写账号、密码并选择运营商；第二个配置可稍后设置。
3. 连接 `zut-stu`，点击连接并查看状态。

详细操作见 [安装指南](docs/installation.md)；认证失败、代理直连、虚拟机联网等问题见 [常见问题](docs/faq.md)。

## 项目导航

| 位置 | 内容 |
| --- | --- |
| [macos/](macos/README.md) | Swift / AppKit 界面、Python 认证逻辑、测试、DMG 打包 |
| [windows/](windows/README.md) | Python / PySide6 界面、Windows 系统适配、测试、EXE / ZIP 打包 |
| [docs/](docs/README.md) | 下载、安装、常见问题与开发指南 |
| [.github/](.github/) | Windows 构建流程、问题反馈和 PR 模板 |
| [CHANGELOG.md](CHANGELOG.md) | 按平台、版本整理的更新记录 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 参与开发与反馈约定 |

构建命令、源码职责及发布流程见 [开发指南](docs/development.md)。安装包通过 [Releases](https://github.com/hhggij/ZUT-Campus/releases) 分发。

## 使用须知与许可

本项目是非官方辅助工具，与学校及运营商没有隶属或授权关系。当前适配 `zut-stu`、认证地址 `http://1.1.1.1`（80 / 801 端口）及 `10.133.0.0/16` 校园 IPv4 范围；不保证兼容其他学校或网卡布局。

校园认证使用 HTTP，认证链路本身不加密；联网检测会访问百度、腾讯和 Apple 的公开检测地址。账号、日志、配置和同意记录保存在本机。哈希用于一致性校验，不是身份认证、电子签名或不可篡改证明。

完整声明：[macOS 使用须知](macos/notice.txt) · [Windows 使用须知](windows/notice.txt)。项目采用 [MIT License](LICENSE)，第三方组件许可见 [Windows 第三方声明](windows/THIRD_PARTY_NOTICES.txt)。

欢迎给项目一颗 ⭐，或通过 [Issues](https://github.com/hhggij/ZUT-Campus/issues/new/choose) 反馈问题、提出建议。反馈时请先移除学号、密码及日志中的个人信息。
