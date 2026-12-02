按 macOS 2.17 的认证逻辑制作的 Windows 桌面版。

- 双账号配置、移动 / 电信 / 联通，Windows 凭据管理器保存密码。
- 自动认证、设备占用后重试、错误提示、断开与账号切换。
- 托盘驻留、登录 Windows 后启动选项、主题色、日志与联网计时。
- 新版 11 条使用须知、同意记录 SHA-256 及历史记录。
- 给作者一颗 ⭐️、加入改进、MIT 开源标注。

下载 `Setup.exe` 安装，或下载 Portable.zip 解压后运行文件夹内的 `ZUT-Campus.exe`。无需安装 Python。

面向 Windows 10（1809+）/ Windows 11 x64。Windows 11 ARM 设备可尝试 x64 模拟运行，未验证原生 ARM64。校园网内请先连接 zut-stu，需获得 10.133.x.x 地址。虚拟机需桥接到校园网络后才可测试真实认证，NAT 模式可测试界面。

Windows CI 执行协议回归、Windows 原生 API 检查及打包后 EXE 界面检查。真实校园网络认证仍需在 Windows 校园网环境验证。

当前 EXE 未进行商业代码签名。未签名程序可能被 SmartScreen 提示；下载来源和 SHA-256 可在本发布页核对。
