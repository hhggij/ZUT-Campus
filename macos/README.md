# ZUT Campus · macOS

[返回首页](../README.md) · [下载](../docs/downloads.md) · [安装](../docs/installation.md#macos) · [开发指南](../docs/development.md)

当前发布版本 **2.17**，面向 Apple Silicon、macOS 13+，需要可用的 `/usr/bin/python3`。

Swift / AppKit 提供桌面与菜单栏界面，Python 负责认证、联网检测与后台服务。账号密码保存在本机钥匙串，数据位于 `~/Library/Application Support/ZUTAutoLogin`。

## 源码导航

| 文件 | 职责 |
| --- | --- |
| [CampusUI.swift](CampusUI.swift)、[Appearance.swift](Appearance.swift) | 主窗口、菜单栏、设置及外观 |
| [UsageNotice.swift](UsageNotice.swift)、[notice_core.py](notice_core.py)、[notice.txt](notice.txt) | 使用须知及本地同意记录 |
| [campus.py](campus.py) | 账号配置、认证、检测与后台循环 |
| [campus_metrics.py](campus_metrics.py) | 联网统计 |
| [install.py](install.py) | 本地组件和后台服务安装 |
| [packaging/](packaging/) | DMG 构建、安装入口与 Finder 布局 |
| [Makefile](Makefile)、`test_*.py`、`*Tests.swift` | 编译与验证入口 |

## 测试与打包

在具备 Xcode Command Line Tools、相应 macOS SDK 和 Python 3 的 Mac 上，从仓库根目录执行：

```sh
make -C macos test
make -C macos dmg
```

测试命令会先编译组件，不会安装后台服务。DMG 位于仓库根目录，临时产物位于 `dmg-build/`。当前目标为 `arm64-apple-macos13.0`；生成包使用本地临时签名。

关闭窗口会隐藏界面，退出菜单栏也不会停止独立后台服务；请在设置中暂停自动连接。用户操作见 [使用说明](使用说明.txt)，完整声明见 [notice.txt](notice.txt)。
