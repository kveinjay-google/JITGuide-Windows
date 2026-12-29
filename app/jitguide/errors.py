"""Error mapping: convert raw backend errors to user-friendly messages."""
from __future__ import annotations

from dataclasses import dataclass


class ErrorCode:
    NO_AMDS = "no_amds"
    NO_USBMUX = "no_usbmux"
    MISSING_DRIVER = "missing_driver"
    PYTHON_DEPENDENCY_MISSING = "python_dependency_missing"
    NO_DEVICE = "no_device"
    DEVICE_LOCKED = "device_locked"
    DEVICE_DISCONNECTED = "device_disconnected"
    PAIR_FAILED = "pair_failed"
    DEVELOPER_MODE_OFF = "developer_mode_off"
    APP_NOT_FOUND = "app_not_found"
    APP_NOT_DEBUGGABLE = "app_not_debuggable"
    JIT_NOT_SUPPORTED = "jit_not_supported"
    JIT_PROTOCOL_FAILED = "jit_protocol_failed"
    JIT_ATTACH_FAILED = "jit_attach_failed"
    JIT_TIMEOUT = "jit_timeout"
    JIT_CANCELLED = "jit_cancelled"
    TUNNEL_FAILED = "tunnel_failed"
    UNKNOWN = "unknown"
    UNSUPPORTED_VERSION = "unsupported_version"


ERROR_MESSAGES: dict[str, dict[str, str]] = {
    'engine_missing':{'title':'JITserver 核心不可用','message':'电脑端 JIT 核心未能运行。','remedy':'请修复 JIT轻启安装后重新检测，无需在手机上安装 StikDebug。'},
    ErrorCode.NO_AMDS: {
        "title": "Apple Mobile Device Service 未运行",
        "message": "请确认已安装 Apple Devices 或 iTunes，并在服务列表中启动 Apple Mobile Device Service。",
        "remedy": "下载 Apple Devices: https://apps.microsoft.com/detail/9np83lwlpz9k",
    },
    ErrorCode.NO_USBMUX: {
        "title": "usbmuxd 连接失败",
        "message": "无法连接到 Apple 移动设备服务。请检查驱动安装和设备连接。",
        "remedy": "确认已安装 Apple Devices/iTunes 并重新插拔设备。",
    },
    ErrorCode.MISSING_DRIVER: {
        "title": "缺少 Apple 移动设备驱动",
        "message": "Windows 未正确识别 iOS 设备驱动。",
        "remedy": "请从 Microsoft Store 安装 Apple Devices: https://apps.microsoft.com/detail/9np83lwlpz9k",
    },
    ErrorCode.PYTHON_DEPENDENCY_MISSING: {
        "title": "Python 依赖缺失",
        "message": "缺少必要的 Python 包。请运行: pip install -r requirements-lock.txt",
        "remedy": "在项目目录中安装依赖。",
    },
    ErrorCode.NO_DEVICE: {
        "title": "未检测到设备",
        "message": "未找到已连接的 iOS 设备。请确认 USB 连接、解锁屏幕并信任此电脑。",
        "remedy": "1. 用 USB 线连接设备\n2. 解锁 iPhone\n3. 点击'信任此电脑'\n4. 点击重新检测",
    },
    ErrorCode.DEVICE_LOCKED: {
        "title": "设备已锁定",
        "message": "设备处于锁屏状态。请解锁屏幕后重试。",
        "remedy": "解锁 iPhone 屏幕，如果有密码请输入密码解锁。",
    },
    ErrorCode.DEVICE_DISCONNECTED: {
        "title": "设备已断开",
        "message": "设备连接已断开。请重新连接 USB 并重试。",
        "remedy": "重新插拔 USB 线，确认设备解锁后点击重新检测。",
    },
    ErrorCode.PAIR_FAILED: {
        "title": "配对失败",
        "message": "设备配对未成功。请在设备上点击'信任'并输入密码。",
        "remedy": "1. 解锁设备\n2. 在弹窗中点击'信任'\n3. 输入设备密码\n4. 点击重试",
    },
    ErrorCode.DEVELOPER_MODE_OFF: {
        "title": "开发者模式未开启",
        "message": "设备上的开发者模式未启用。",
        "remedy": "在 iPhone 上：设置 → 隐私与安全 → 开发者模式 → 开启\n开启后设备会重启，重启后解锁确认。",
    },
    ErrorCode.APP_NOT_FOUND: {
        "title": "应用未找到",
        "message": "在设备上未找到目标应用。",
        "remedy": "确认应用已安装并在设备上可见。",
    },
    ErrorCode.APP_NOT_DEBUGGABLE: {
        "title": "应用不可调试",
        "message": "目标应用的 get-task-allow = false，无法进行 JIT 调试。",
        "remedy": "仅支持 get-task-allow = true 的应用。App Store 应用通常不支持。",
    },
    ErrorCode.JIT_NOT_SUPPORTED: {
        "title": "JIT 不支持此 iOS 版本",
        "message": "当前 iOS 版本不在已知兼容范围内。不套用旧版附加方法。",
        "remedy": "请查看上游项目文档确认兼容性：\nhttps://github.com/StikDebug/StikDebug",
    },
    ErrorCode.JIT_PROTOCOL_FAILED: {
        "title": "JIT 协议执行失败",
        "message": "JIT 附加流程未能完成。",
        "remedy": "1. 确认设备已解锁\n2. 确认开发者模式已开启\n3. 重试操作",
    },
    ErrorCode.JIT_ATTACH_FAILED: {
        "title": "调试附加失败",
        "message": "无法附加到目标应用进程。",
        "remedy": "确认目标应用正在运行且 get-task-allow = true。",
    },
    ErrorCode.JIT_TIMEOUT: {
        "title": "操作超时",
        "message": "操作在规定时间内未完成。",
        "remedy": "检查设备连接状态后重试。",
    },
    ErrorCode.JIT_CANCELLED: {
        "title": "操作已取消",
        "message": "用户取消了操作。",
        "remedy": "如需执行，请点击重试。",
    },
    ErrorCode.TUNNEL_FAILED: {
        "title": "隧道建立失败",
        "message": "无法建立到设备的隧道连接。",
        "remedy": "1. 确认设备解锁\n2. 确认 USB 连接稳定\n3. 重试",
    },
    ErrorCode.UNSUPPORTED_VERSION: {
        "title": "不支持的 iOS 版本",
        "message": "无法识别此 iOS 版本的兼容方案。",
        "remedy": "请查看上游文档或等待后续版本支持。",
    },
    ErrorCode.UNKNOWN: {
        "title": "未知错误",
        "message": "发生了未知错误。",
        "remedy": "请导出诊断信息并联系开发者。",
    },
}


@dataclass
class UserError:
    code: str
    title: str
    message: str
    remedy: str = ""

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "title": self.title,
            "message": self.message,
            "remedy": self.remedy,
        }

    @staticmethod
    def from_code(code: str, detail: str = "") -> "UserError":
        entry = ERROR_MESSAGES.get(code, ERROR_MESSAGES[ErrorCode.UNKNOWN])
        remedy = entry["remedy"]
        if detail:
            remedy = remedy + f"\n详细信息: {detail}"
        return UserError(
            code=code,
            title=entry["title"],
            message=entry["message"],
            remedy=remedy,
        )
