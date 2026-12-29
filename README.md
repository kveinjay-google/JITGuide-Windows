# JIT 轻启 · Windows

面向 Windows 的中文 iOS 设备助手。连接 USB 后，向导检查 Apple 驱动、信任状态、开发者模式和开发镜像，再列出应用。由你选择目标并确认操作。授权结果需在目标应用内验证，应用重启后可能需要重新授权。

## 运行演示

在 Windows x64 上安装 Python 3.11。在本文件所在目录打开 PowerShell，执行以下命令。演示模式使用模拟数据，无需手机、驱动或原生核心。

```powershell
py -3.11 -m venv venv
.\venv\Scripts\python.exe -m pip install -r .\app\requirements-runtime.txt
.\venv\Scripts\python.exe .\desktop_bootstrap.py --demo
```

## 连接自己的设备

先安装 Rust stable MSVC、Visual Studio C++ Build Tools 和 CMake。首次构建需要联网，脚本会将原生核心写入本目录下的 `bin`。

```powershell
.\app\native\jitserver-engine\build.ps1
.\venv\Scripts\python.exe .\desktop_bootstrap.py
```

如缺少驱动，向导会尝试通过 WinGet 安装 Microsoft 商店中的 Apple Devices。仅在自己的设备上确认信任，按手机提示完成解锁。只选择具备调试权限且明确支持对应方案的应用。未知系统版本会停止自动准备。

## 测试

从本目录执行。测试使用模拟设备和本地子进程，不需要实际连接手机。

```powershell
.\venv\Scripts\python.exe -m pip install pytest
Set-Location app
$env:QT_QPA_PLATFORM = "offscreen"
..\venv\Scripts\python.exe -m pytest -q tests
```

## 本次改动

- 选择应用时，即使 USB 扫描正在进行，也能结束等待并继续。设备列表不变时跳过界面刷新。
- 按应用名称或 Bundle ID 搜索时复用卡片，支持忽略大小写和首尾空格。
- 按整行解码子进程输出，保留中文和表情字符。支持超过 64 KiB 的应用列表。
- 取消安装后等待旧进程退出再重试，避免旧计时器终止新任务。
- 诊断日志省略请求和响应正文，遮盖敏感字段。`app.log` 每份上限约 2 MiB，另保留三份备份。

## 项目文件与许可

桌面向导位于 [app/jitguide](app/jitguide)，Python 部分保留 [GPL v3](app/LICENSE)。原生核心基于 [CelloSerenity/JITserver](https://github.com/CelloSerenity/JITserver)，保留 [AGPL v3](app/native/jitserver-engine/LICENSE)、[上游声明](app/native/jitserver-engine/UPSTREAM_README.md)和[修改记录](app/native/jitserver-engine/UPSTREAM.json)。请查看上游关于商业用途的说明。依赖版本见 [Python 环境快照](app/requirements-lock.txt)与 [Rust 锁文件](app/native/jitserver-engine/Cargo.lock)。

本仓库只包含源码、测试和构建说明。请勿提交本机运行数据、配对文件、证书或日志。
