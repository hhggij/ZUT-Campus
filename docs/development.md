# 开发指南

[返回首页](../README.md) · [贡献约定](../CONTRIBUTING.md)

## 目录与职责

| 路径 | 内容 |
| --- | --- |
| `macos/` | Swift 界面、Python 认证与统计、后台安装、测试 |
| `macos/packaging/` | DMG 构建与安装入口 |
| `windows/` | PySide6 界面、认证、统计、凭据与网卡适配 |
| `windows/tests/` | 协议、统计、调度、同意记录及原生 API 测试 |
| `docs/` | 用户与开发文档 |
| `.github/workflows/windows.yml` | Windows 构建、验证和标签发布 |

两端目前分别维护认证及统计模块，修改协议时请检查另一平台是否需要同步。Windows 打包复用 `macos/Icon.png`，调整资源路径时应同时检查构建脚本。

## macOS

需要 Apple Silicon Mac、Xcode Command Line Tools、支持所用 AppKit API 的 SDK 及 Python 3.9+。在仓库根目录执行：

```sh
# 编译界面并执行回归测试，不安装后台服务
make -C macos test

# 生成拖拽安装 DMG，不安装或启动应用
make -C macos dmg
```

输出：仓库根目录的 `ZUT-Campus-Mac-2.17.dmg`；中间产物：`dmg-build/`。版本目前在 `macos/packaging/build_dmg.py` 和界面等文件中维护，发布前需检查一致性。完整原生测试与 DMG 构建需要 macOS。

## Windows

需要 Windows x64、Python 3.12；生成安装程序还需 Inno Setup 6。在仓库根目录执行：

```powershell
cd windows
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe build_windows.py
```

版本来自 `windows/win_platform.py`。输出到 `windows/release/`：安装 EXE、便携 ZIP、`SHA256SUMS.txt`、EXE 界面截图及检查报告；PyInstaller 中间产物位于 `windows/build/` 和 `windows/dist/`。

`windows/local_ui_build.cmd` 是本机外观检查辅助入口：会按需下载安装 Python 和依赖，在 `%LOCALAPPDATA%\ZUTCampusDev` 准备环境，检查多种缩放并构建预览，结果位于 `windows/local-test/`。该入口不会上传 GitHub，也不生成正式安装版。

## 构建与发布

| 触发方式 | Windows 流程 |
| --- | --- |
| 主分支的 Windows、工作流或相关资源发生变动 | 测试、构建并保留 Actions 产物，不发布 Release |
| 手动运行工作流 | 测试、构建并保留 Actions 产物，不发布 Release |
| 推送 `windows-v*` 标签 | 测试、构建，通过后上传并发布对应 Release |

发布前先核对 `windows/win_platform.py`、`windows/RELEASE_NOTES.md`、根目录 `CHANGELOG.md` 以及首页与下载页的版本。标签使用 `windows-v<版本>`；macOS 使用 `macos-v<版本>`，目前在 Mac 本机构建后上传。

安装包通过 Releases 分发，源码仓库保留源文件。主分支产物不等于已完成校园网实机验证，发布说明应明确记录验证范围。

## 验证范围

| 检查 | 环境与作用 |
| --- | --- |
| 协议与状态测试 | 主要使用模拟数据，检查认证表单、重试及状态逻辑 |
| 原生 API 检查 | 对应系统，检查凭据、网卡或界面 API |
| EXE 界面检查 | Windows，检查冻结后的程序能否启动及布局 |
| 真实认证 | 校园网络内的对应平台，检查网卡、路由与实际账号认证 |

模拟、离线及 CI 检查不替代真实校园网认证。反馈和提交记录应区分“通过”“跳过”和“尚未验证”。
