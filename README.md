# ZUT Campus

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

中原工学院校园网桌面连接工具。连接校园 Wi-Fi 后自动完成认证，也可以在应用窗口或菜单栏手动连接、断开和切换账号。

| 平台 | 进度 | 版本 |
| --- | --- | --- |
| macOS（Apple Silicon） | 已实现 | 2.17 |
| Windows（x64） | 已实现 | 2.0.0 |

## 下载与安装

进入 [Releases](https://github.com/hhggij/ZUT-Campus/releases)，下载 ZUT-Campus-Mac-2.17.dmg，打开后将 **ZUT Campus** 拖入“应用程序”。首次启动查看并同意使用须知，然后配置账号、密码和运营商。配置 2 可以暂时跳过。

当前版本面向 Apple Silicon Mac，最低部署目标为 macOS 13；新系统使用原生玻璃效果，旧系统使用磨砂外观。运行时需要 /usr/bin/python3，开发工具需提供 Python 3.9 或更高版本。安装包使用本地临时签名，尚未进行 Apple 开发者签名和公证；遇到系统拦截时，请先核验下载来源。

升级时自动退出旧界面再启动新版；设置页显示版本号与 MIT 开源标注。

## 功能

- 两个账号配置；账号、密码保存在本机钥匙串。
- 加入校园网络、断线或唤醒后自动尝试认证。
- 主按钮连接 / 断开，菜单栏快捷操作。
- 未连接时切换配置只保存选择；已连接时切换会注销并连接新配置。
- 本地联网计时、手动刷新状态、查看日志、暂停自动连接。
- 多种主题色及自定义颜色；成功连接状态显示为绿色。
- 首次使用确认使用须知，本地保存协议全文、同意时间及 SHA-256 校验记录。

关闭主窗口会隐藏窗口，菜单栏继续运行。退出菜单栏不会停止独立的后台认证服务；需要停止自动连接时，请先在设置中暂停。

## 适用网络与代理

当前实现针对中原工学院校园网：zut-stu、认证地址 `http://1.1.1.1`（80 / 801 端口）、Wi-Fi 接口 en0，校园 IPv4 范围 10.133.0.0/16。不保证兼容其他学校或网卡布局。

认证请求绕过系统 HTTP 代理并绑定 Wi-Fi 接口。如果使用接管路由的 TUN / VPN，仍需要在代理客户端中为认证地址设置直连。例如 Shadowrocket 的规则：

    IP-CIDR,1.1.1.1/32,DIRECT,no-resolve

将规则置于可能覆盖它的其他规则之前。此规则只控制流量去向，不提供认证连接的加密。

## 源码与构建

    macos/     macOS 应用、认证逻辑、测试与 DMG 打包脚本
    windows/   Windows 版开发计划

在安装了 Xcode Command Line Tools、支持相应 AppKit API 的 macOS SDK 及 Python 3 的 Mac 上：

    # 编译运行组件并执行模拟回归测试；不会安装后台服务
    make -C macos test

    # 从源码生成拖拽安装 DMG；不会安装或启动应用
    make -C macos dmg

DMG 输出到项目根目录，临时构建文件位于 dmg-build/。当前构建目标为 arm64-apple-macos13.0；Intel Mac 尚未构建验证。

## 使用须知

本项目为非官方辅助工具，与学校、网络运营商没有隶属或授权关系。请仅使用本人获授权的账号，并遵守校园网络规则。校园认证使用 HTTP，认证链路本身不加密。联网检测会访问百度、腾讯和 Apple 的公开检测地址。

账号、日志、外观配置及同意记录保存在本机；本仓库和发行包不包含用户账号密码或个人同意记录。哈希用于一致性校验，不是身份认证、电子签名或不可篡改证明。

完整内容见 [使用须知与免责声明](macos/notice.txt)。遇到问题可提交 Issue，请不要附带学号、密码、原始认证响应或未经脱敏的日志。

## Windows 版

Windows 2.0.0 基于 Mac 2.17 的认证逻辑，提供双配置、自动连接、托盘、登录启动、主题色、声明与哈希记录。使用系统凭据管理器保存密码，退出托盘会停止 Windows 版自动连接。下载 Windows Release 中的 Setup.exe 或 Portable.zip，详情见 [Windows 说明](windows/README.md)。

## 许可与参与

本项目采用 [MIT License](LICENSE)，Copyright (c) 2026 hhggij。欢迎在项目主页点 Star，或通过 [Issues](https://github.com/hhggij/ZUT-Campus/issues) 反馈问题、提出建议。应用设置也提供这两个入口，由用户主动打开浏览器，不会自动操作 GitHub 账号。
