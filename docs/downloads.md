# 下载与版本

[返回首页](../README.md) · [安装指南](installation.md)

## 当前发布版本

| 平台 | 版本说明 | 安装包 |
| --- | --- | --- |
| macOS · Apple Silicon | [2.17 发布说明](https://github.com/hhggij/ZUT-Campus/releases/tag/macos-v2.17) | [ZUT-Campus-Mac-2.17.dmg](https://github.com/hhggij/ZUT-Campus/releases/download/macos-v2.17/ZUT-Campus-Mac-2.17.dmg) |
| Windows · x64 | [2.0.5 发布说明](https://github.com/hhggij/ZUT-Campus/releases/tag/windows-v2.0.5) | [安装版 EXE](https://github.com/hhggij/ZUT-Campus/releases/download/windows-v2.0.5/ZUT-Campus-Windows-2.0.5-Setup.exe) · [便携版 ZIP](https://github.com/hhggij/ZUT-Campus/releases/download/windows-v2.0.5/ZUT-Campus-Windows-2.0.5-Portable.zip) |

Windows 真实校园网认证仍待实机验证。两端版本独立，不能按数字大小跨平台比较新旧。

macOS 安装包面向 Apple Silicon、macOS 13+，依赖可用的 `/usr/bin/python3`，当前为本地临时签名，未进行 Apple 开发者签名与公证。Windows 安装包支持 Windows 10 1809+ / Windows 11 x64，无需另装 Python，当前未做商业代码签名。

Release 的 **Assets** 中，`.dmg`、`Setup.exe`、`Portable.zip` 是可运行分发包；GitHub 自动附带的 **Source code** 是源码。截图、`smoke-report.json` 及校验文件供查看构建结果。

## 校验安装包

macOS 2.17 DMG 的 SHA-256（来自该版本发布记录）：

```text
5c19de0b54df1b7a4550cf621ee335c128e046fe54e3d910a6037b65b8b369c9
```

在下载目录运行：

```sh
shasum -a 256 ZUT-Campus-Mac-2.17.dmg
```

Windows 校验值见该版本的 [SHA256SUMS.txt](https://github.com/hhggij/ZUT-Campus/releases/download/windows-v2.0.5/SHA256SUMS.txt)。在 PowerShell 中运行并比对对应文件的值：

```powershell
Get-FileHash .\ZUT-Campus-Windows-2.0.5-Setup.exe -Algorithm SHA256
```

哈希用于比对文件内容，不能替代开发者签名。

## 历史版本

| 平台 | 已发布版本（新到旧） |
| --- | --- |
| macOS | [2.17](https://github.com/hhggij/ZUT-Campus/releases/tag/macos-v2.17) · [2.16](https://github.com/hhggij/ZUT-Campus/releases/tag/macos-v2.16) · [2.15](https://github.com/hhggij/ZUT-Campus/releases/tag/macos-v2.15) |
| Windows | [2.0.5](https://github.com/hhggij/ZUT-Campus/releases/tag/windows-v2.0.5) · [2.0.0](https://github.com/hhggij/ZUT-Campus/releases/tag/windows-v2.0.0) |

完整列表见 [Releases](https://github.com/hhggij/ZUT-Campus/releases)，变化摘要见 [更新记录](../CHANGELOG.md)。主分支源码可能包含尚未随安装包发布的修改。
