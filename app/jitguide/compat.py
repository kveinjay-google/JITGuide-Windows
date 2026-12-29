"""Compatibility matrix and version routing.

Version routing rules per review:
- 14–16: traditional lockdown developer service (no DeveloperMode check needed)
- 16+: DeveloperMode must be checked/enabled
- 17.0–17.3: needs admin tunnels on Windows; explicit guidance, no silent elevation
- 17.4–18: user-space tunnel (PreferredRsdTunnel)
- 19–25: unverified, do NOT auto-apply any method
- 26/27: JITserver desktop core with app-specific TXM scripts
- >=28: unverified, do NOT auto-apply any method
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import List


IOS_14_TO_16 = "14-16"
IOS_17_0_TO_17_3 = "17.0-17.3"
IOS_17_4_TO_18 = "17.4-18"
IOS_19_TO_25 = "19-25"
IOS_26_TO_27 = "26-27"
IOS_28_PLUS = "28+"
IOS_UNKNOWN = "unknown"


class CompatMethod(enum.Enum):
    TRADITIONAL_LOCKDOWN = "traditional_lockdown"   # iOS 14-16
    LEGACY_DEBUG = "legacy_debug"                   # iOS 17.0-17.3 (needs admin)
    USER_SPACE = "user_space"                       # iOS 17.4-18
    STIKDEBUG = "stikdebug"                         # Optional on-phone alternative
    JITSERVER = "jitserver"                         # Desktop engine with TXM scripts
    UNSUPPORTED = "unsupported"                     # unknown/unverified


@dataclass
class CompatEntry:
    version_range: str
    method: CompatMethod
    needs_admin: bool = False
    needs_tunnel: bool = False
    needs_developer_mode: bool = False
    notes: str = ""


COMPAT_MATRIX: List[CompatEntry] = [
    CompatEntry(
        version_range=IOS_14_TO_16,
        method=CompatMethod.TRADITIONAL_LOCKDOWN,
        needs_admin=False,
        needs_tunnel=False,
        needs_developer_mode=False,  # iOS <16 has no DeveloperMode toggle
        notes="传统 lockdown developer 服务，无需开发者模式开关",
    ),
    CompatEntry(
        version_range="16.0-16.7",
        method=CompatMethod.TRADITIONAL_LOCKDOWN,
        needs_admin=False,
        needs_tunnel=False,
        needs_developer_mode=True,
        notes="需要开启开发者模式（iOS 16+）",
    ),
    CompatEntry(
        version_range=IOS_17_0_TO_17_3,
        method=CompatMethod.LEGACY_DEBUG,
        needs_admin=True,
        needs_tunnel=True,
        needs_developer_mode=True,
        notes="Windows 需要管理员 tunnels；请确认已安装并以管理员身份运行，或参考官方文档",
    ),
    CompatEntry(
        version_range=IOS_17_4_TO_18,
        method=CompatMethod.USER_SPACE,
        needs_admin=False,
        needs_tunnel=True,
        needs_developer_mode=True,
        notes="推荐用户态隧道 (PreferredRsdTunnel)",
    ),
    CompatEntry(
        version_range=IOS_19_TO_25,
        method=CompatMethod.UNSUPPORTED,
        notes="未经测试的版本范围，不自动套用任何方法",
    ),
    CompatEntry(
        version_range=IOS_26_TO_27,
        method=CompatMethod.JITSERVER,
        needs_admin=False,
        needs_tunnel=False,
        needs_developer_mode=True,
        notes="JITserver 电脑直连，按目标 App 执行 TXM 脚本，无需安装 StikDebug",
    ),
    CompatEntry(
        version_range=IOS_28_PLUS,
        method=CompatMethod.UNSUPPORTED,
        notes="未知未来版本，不自动套用任何方法",
    ),
]


def parse_ios_version(version_str: str) -> tuple:
    try:
        parts = version_str.strip().split(".")
        return tuple(int(p) for p in parts)
    except (ValueError, AttributeError):
        return (0,)


def resolve_compat(ios_version: str) -> CompatEntry:
    """Resolve compatibility entry for an iOS version string."""
    ver = parse_ios_version(ios_version)
    if ver == (0,) or len(ver) < 1:
        return CompatEntry(
            version_range=IOS_UNKNOWN,
            method=CompatMethod.UNSUPPORTED,
            notes="无法解析 iOS 版本，不套用旧版附加方法",
        )

    major = ver[0]
    minor = ver[1] if len(ver) > 1 else 0

    if major < 14:
        return CompatEntry(
            version_range="<14.0",
            method=CompatMethod.UNSUPPORTED,
            notes="iOS < 14.0 不支持当前方案",
        )

    if major < 16:
        return CompatEntry(
            version_range=IOS_14_TO_16,
            method=CompatMethod.TRADITIONAL_LOCKDOWN,
            needs_admin=False,
            needs_tunnel=False,
            needs_developer_mode=False,
            notes="传统 lockdown developer 服务",
        )

    if major == 16:
        return CompatEntry(
            version_range="16.0-16.7",
            method=CompatMethod.TRADITIONAL_LOCKDOWN,
            needs_admin=False,
            needs_tunnel=False,
            needs_developer_mode=True,
            notes="需要开启开发者模式",
        )

    if major == 17 and minor <= 3:
        return CompatEntry(
            version_range=IOS_17_0_TO_17_3,
            method=CompatMethod.LEGACY_DEBUG,
            needs_admin=True,
            needs_tunnel=True,
            needs_developer_mode=True,
            notes="Windows 需要管理员 tunnels",
        )

    if 17 <= major <= 18:
        return CompatEntry(
            version_range=IOS_17_4_TO_18,
            method=CompatMethod.USER_SPACE,
            needs_admin=False,
            needs_tunnel=True,
            needs_developer_mode=True,
            notes="推荐用户态隧道",
        )

    if 19 <= major <= 25:
        return CompatEntry(
            version_range=IOS_19_TO_25,
            method=CompatMethod.UNSUPPORTED,
            notes="未经测试的版本范围，不自动套用任何方法",
        )

    if 26 <= major <= 27:
        return CompatEntry(
            version_range=IOS_26_TO_27,
            method=CompatMethod.JITSERVER,
            needs_admin=False,
            needs_tunnel=False,
            needs_developer_mode=True,
            notes="JITserver 电脑直连，无需安装 StikDebug；目标 App 需支持当前系统的 JIT 脚本",
        )

    # >=28
    return CompatEntry(
        version_range=IOS_28_PLUS,
        method=CompatMethod.UNSUPPORTED,
        notes="未知未来版本，不自动套用任何方法",
    )
