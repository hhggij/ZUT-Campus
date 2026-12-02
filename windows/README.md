# ZUT Campus Windows 2.0.5

[返回首页](../README.md) · [下载与校验](../docs/downloads.md) · [常见问题](../docs/faq.md) · [开发指南](../docs/development.md)

根据 Mac 2.17 版制作，复用其已经验证的校园认证表单、错误识别和重试规则。

## 安装与使用

从仓库 Releases 下载 Windows Setup.exe 安装，或解压 Portable.zip 后运行其中的 ZUT-Campus.exe。无需安装 Python。首次启动请阅读使用须知并自主确认，再配置账号、密码和运营商。

支持 Windows 10 1809+ / Windows 11 x64，使用系统内置 curl.exe。Windows 11 ARM 可尝试 x64 模拟运行；未构建原生 ARM64 版本。先连接 zut-stu 并取得 10.133.x.x 地址。自动优先选择校园 Wi-Fi，也支持符合相同认证逻辑的实体以太网接口。

## 功能

- 两个账号，密码仅存 Windows 凭据管理器，配置与日志不保存密码。
- 手动或自动连接，设备占用后再登录一次，密码和运营商错误提示。
- 离线切换只保存选择；在线切换先注销，再登录所选账号。
- 主窗口关闭后继续驻留托盘；托盘“退出”会停止本软件的自动连接，不主动注销网络。
- 暂停、断开后不会因网络切换自行恢复自动连接。
- 可选登录 Windows 后启动、主题色、日志、联网计时与刷新。
- 跟随 Windows 浅色与深色模式，半透明磨砂背景保留主题色光晕。原生 Acrylic 需要 Windows 11 build 22621 或更新版本并开启系统透明效果，其他系统使用实色背景。
- 可在设置中开关鼠标跟随光晕，位置缓慢过渡。无边框玻璃按钮悬停时平滑变色，红绿指示灯显示连接状态。
- 新版 11 条声明、文档与同意记录 SHA-256、本地历史记录。
- GitHub Star、Issues 和 MIT 开源标注。

普通数据位于 %LOCALAPPDATA%\ZUTCampus，程序默认安装到 %LOCALAPPDATA%\Programs\ZUT Campus。卸载保留账号和个人配置，以免误删。需彻底清除时，可手动删除本应用数据，并在 Windows 凭据管理器删除 ZUTCampus/Windows/v2/profile1 和 profile2。

## 源码导航

| 文件 | 职责 |
| --- | --- |
| [app.py](app.py) | 主窗口、托盘、设置与外观 |
| [campus.py](campus.py)、[campus_metrics.py](campus_metrics.py) | 认证、联网检测与统计 |
| [win_platform.py](win_platform.py)、[scheduler.py](scheduler.py) | 系统凭据、网卡、文件锁与自动连接调度 |
| [consent.py](consent.py)、[notice_core.py](notice_core.py)、[notice.txt](notice.txt) | 使用须知及本地同意记录 |
| [tests/](tests/)、[ui_layout_check.py](ui_layout_check.py) | 协议、原生 API 与布局检查 |
| [build_windows.py](build_windows.py)、[installer.iss](installer.iss) | EXE、便携 ZIP 和安装包构建 |
| [local_ui_build.cmd](local_ui_build.cmd) | Windows 本机外观检查与预览构建 |

## 构建

在 Windows x64 安装 Python 3.12 与 Inno Setup 6，然后在 windows 目录执行：

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python build_windows.py
```

构建会生成安装 EXE、便携 ZIP、SHA256SUMS.txt、EXE 界面检查截图和报告，输出到 `windows/release/`。GitHub Actions 在 Windows runner 上执行相同流程；主分支与手动运行只保留构建产物，`windows-v*` 标签通过后上传到对应 Release。

## 测试与限制

本地可执行不依赖 GUI 的协议、调度、同意记录及统计测试；Windows runner 另执行原生网卡 API、凭据读写和 EXE 界面检查。模拟测试不替代 Windows 校园网实机测试。Mac 中的 Windows 虚拟机可测试界面；真实认证需 Windows 网卡获得校园 IP，NAT 模式通常不符合此条件。

认证请求绑定校园网卡 IP 并直连 1.1.1.1；只向固定认证地址发送表单。HTTP 协议由学校认证系统决定。TUN/VPN 仍可能接管路由，需自行将认证地址设为直连。

本项目代码为 MIT。Qt/PySide6 等组件遵循各自许可证，见 THIRD_PARTY_NOTICES.txt 与 third_party_licenses。当前安装包未做商业代码签名。
