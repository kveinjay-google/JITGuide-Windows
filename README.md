<p align="center"><img src="app/jitguide/icon.svg" width="78" alt="JIT 轻启"></p>
<h1 align="center">JIT 轻启 · Windows 版</h1>
<p align="center">在 Windows 上通过 USB 为支持调试的 iPhone 和 iPad 应用开启 JIT。</p>

<p align="center">
  <strong><a href="https://github.com/kveinjay-google/JITGuide-Windows/releases/download/v0.4.0/JITGuide-Windows-v0.4.0-x64.zip">下载 Windows x64 免安装版 · v0.4.0 · 76.5 MiB</a></strong>
  <br>
  <a href="https://github.com/kveinjay-google/JITGuide-Windows/releases/tag/v0.4.0">发行说明</a> ·
  <a href="https://github.com/kveinjay-google/JITGuide-Windows/releases/download/v0.4.0/SHA256SUMS.txt">SHA-256 校验值</a> ·
  <a href="#常见问题">常见问题</a>
</p>

中文向导会检查驱动、信任状态和开发者模式，自动准备开发镜像。你可以按名称或 Bundle ID 查找 App，核对适配方案后再确认执行。

| 选择可调试的 App | 确认适配方案 |
| --- | --- |
| [![演示模式下的应用搜索和选择界面](docs/apps.png)](docs/apps.png) | [![演示模式下的适配方案确认界面](docs/confirm.png)](docs/confirm.png) |

两张截图均使用演示数据，点击可查看大图。

## 第一次使用

1. **解压运行。** 将整个 ZIP 解压到有写入权限的文件夹，双击 `JIT轻启.exe`。保留同目录的配套文件。免安装版已包含运行环境，无需另装 Python 或 Rust。
2. **连接手机。** 用支持数据传输的 USB 线连接并解锁 iPhone。若电脑缺少 Apple 驱动，向导会尝试通过 WinGet 安装 Microsoft 商店中的 Apple Devices，请按 Windows 提示确认。连接多台设备时，手动选择要使用的一台。
3. **完成手机上的操作。** 在自己的电脑上配对时，在手机上确认信任。如需开发者模式，打开「设置 → 隐私与安全性 → 开发者模式」，按提示重启并确认。首次准备开发镜像可能需要联网下载，请保持 USB 连接。
4. **选择并验证。** 按应用名称或 Bundle ID 搜索，选中可调试的目标应用。优先保留自动匹配，核对后点击「执行 JIT」。在目标应用内查看 JIT 状态或运行自测。应用完全退出后可能需要重新授权。

> 电脑端显示授权完成，只表示调试流程已完成。应用能否使用 JIT 还取决于系统、签名和应用本身的支持情况。

## 常见问题

| 遇到的情况 | 可以怎么做 |
| --- | --- |
| 想先看看界面，手边没有手机 | 关闭已运行的助手，在解压目录打开 PowerShell，运行 `.\JIT轻启.exe --demo`。演示模式使用模拟数据。 |
| 一直没有检测到设备 | 解锁手机，换一根数据线或 USB 端口，确认 Apple Devices 能识别手机。向导等待设备时每 5 秒自动扫描一次。 |
| 找不到应用，或无法选择 | 确认安装的是允许调试且支持 JIT 的版本，再刷新应用列表。普通商店版本通常没有调试权限。 |
| Windows 提示发布者未知 | 此版本未做代码签名。请核对仓库地址，并按发行说明验证 ZIP 的 SHA-256。若校验不符，请勿运行。 |
| 没有匹配到脚本 | 先核对应用开发者提供的兼容说明。只有明确知道目标应用支持哪种脚本时，才手动选择该方案。 |

## 诊断与隐私

反馈问题时，可以在结果页点击「导出脱敏诊断」，分享前请先检查内容。配对文件含有设备连接凭证，请勿上传 `*.mobiledevicepairing`、证书、原始日志或整个 `data` 目录。移动免安装版时，使用全新解压的副本可避免一并复制个人数据。

<details>
<summary><strong>开发者指南 · 从源码运行和测试</strong></summary>

在 Windows x64 上安装 Python 3.11。在仓库根目录打开 PowerShell，先运行演示模式。

```powershell
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r .\app\requirements-runtime.txt
.\venv\Scripts\python.exe .\desktop_bootstrap.py --demo
```

要连接设备，还需安装 Rust stable MSVC、Visual Studio C++ Build Tools 和 CMake。首次构建需要联网，脚本会将原生核心写入仓库的 `bin` 目录。

```powershell
.\app\native\jitserver-engine\build.ps1
.\venv\Scripts\python.exe .\desktop_bootstrap.py
```

从仓库根目录执行以下命令，使用模拟设备和本地子进程运行测试，无需连接手机。

```powershell
.\venv\Scripts\python.exe -m pip install pytest
Set-Location app
$env:QT_QPA_PLATFORM = "offscreen"
..\venv\Scripts\python.exe -m pytest -q tests
```

### 构建免安装版

使用 Windows x64 的 CPython 3.11 和独立虚拟环境。先按上文构建原生核心，再回到仓库根目录执行以下命令。脚本从 Python 安装目录获取解释器，按锁定版本收集依赖，并将压缩包和校验文件写入 `build/release`。未使用的 Qt WebEngine、视频解码和开发工具不会随包分发。

```powershell
.\venv\Scripts\python.exe -m pip install -r .\app\requirements-lock.txt
.\venv\Scripts\python.exe .\tools\package_windows.py
```

</details>

## 项目文件与许可

桌面向导位于 [app/jitguide](app/jitguide)，Python 部分保留 [GPL v3](app/LICENSE)。原生核心基于 [CelloSerenity/JITserver](https://github.com/CelloSerenity/JITserver)，保留 [AGPL v3](app/native/jitserver-engine/LICENSE)、[上游声明](app/native/jitserver-engine/UPSTREAM_README.md)和[修改记录](app/native/jitserver-engine/UPSTREAM.json)。请查看上游关于商业用途的说明。依赖版本见 [Python 环境快照](app/requirements-lock.txt)与 [Rust 锁文件](app/native/jitserver-engine/Cargo.lock)。
