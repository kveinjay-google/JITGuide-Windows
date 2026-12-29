"""Demo mode engine: provides testable scenarios without real devices."""
from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from jitguide.models import (
    AppInfo, DeviceInfo, DeveloperModeState,
    Debuggable, TaskResult, TaskResultStatus, TrustState,
)
from jitguide.errors import ErrorCode


class DemoScenario(enum.Enum):
    NO_DEVICE = "no_device"
    UNTRUSTED = "untrusted"
    DEVELOPER_MODE_OFF = "developer_mode_off"
    NOT_SUPPORTED = "not_supported"
    DISCONNECTED = "disconnected"
    FAILURE = "failure"
    SUCCESS = "success"


@dataclass
class DemoDevice:
    name: str = "Demo iPhone"
    udid: str = "00001111-22223333444455556666777788889990"
    product_type: str = "iPhone14,5"
    ios_version: str = "17.2.1"


@dataclass
class DemoAppState:
    devices: List[DemoDevice] = field(default_factory=list)
    current_device_index: int = 0
    scenario: DemoScenario = DemoScenario.NO_DEVICE
    trust_completed: bool = False
    developer_mode_enabled: bool = False
    apps_listed: bool = False
    jit_executed: bool = False

    def to_device_info(self) -> Optional[DeviceInfo]:
        if self.scenario == DemoScenario.NO_DEVICE:
            return None
        if 0 <= self.current_device_index < len(self.devices):
            d = self.devices[self.current_device_index]
            return DeviceInfo(
                udid=d.udid,
                name=d.name,
                product_type=d.product_type,
                ios_version=d.ios_version,
                trust_state=TrustState.PAIRED if self.trust_completed else TrustState.NOT_PAIRED,
                developer_mode=DeveloperModeState.ENABLED if self.developer_mode_enabled else DeveloperModeState.DISABLED,
            )
        return None

    def get_apps(self) -> List[AppInfo]:
        if not self.apps_listed:
            return []
        return [
            AppInfo(
                bundle_id="com.example.debugapp",
                display_name="Demo Debug App",
                version="1.0",
                debuggable=Debuggable.YES,
                supports_jit=True,
            ),
            AppInfo(
                bundle_id="com.apple.mobilesafari",
                display_name="Safari",
                version="17.0",
                debuggable=Debuggable.NO,
                supports_jit=False,
            ),
            AppInfo(
                bundle_id="com.example.unknownapp",
                display_name="Unknown App",
                version="2.1",
                debuggable=Debuggable.UNKNOWN,
                supports_jit=False,
            ),
        ]


def create_demo_state(scenario: DemoScenario = DemoScenario.SUCCESS) -> DemoAppState:
    state = DemoAppState()
    if scenario == DemoScenario.SUCCESS:
        state.devices = [DemoDevice()]
        state.scenario = scenario
        state.trust_completed = True
        state.developer_mode_enabled = True
        state.apps_listed = True
    elif scenario == DemoScenario.UNTRUSTED:
        state.devices = [DemoDevice()]
        state.scenario = scenario
        state.trust_completed = False
    elif scenario == DemoScenario.DEVELOPER_MODE_OFF:
        state.devices = [DemoDevice()]
        state.scenario = scenario
        state.trust_completed = True
        state.developer_mode_enabled = False
    elif scenario == DemoScenario.NOT_SUPPORTED:
        d = DemoDevice(ios_version="26.0")
        state.devices = [d]
        state.scenario = scenario
        state.trust_completed = True
        state.developer_mode_enabled = True
    elif scenario == DemoScenario.DISCONNECTED:
        state.devices = [DemoDevice()]
        state.scenario = DemoScenario.NO_DEVICE
    elif scenario == DemoScenario.FAILURE:
        state.devices = [DemoDevice()]
        state.scenario = scenario
        state.trust_completed = True
        state.developer_mode_enabled = True
    return state


def demo_step_result(scenario: DemoScenario, step_id: int) -> TaskResult:
    if scenario == DemoScenario.NO_DEVICE and step_id >= 2:
        return TaskResult(
            status=TaskResultStatus.FAIL,
            message="未检测到设备",
            data={"error_code": ErrorCode.NO_DEVICE},
            is_demo=True,
        )
    if scenario == DemoScenario.DISCONNECTED and step_id >= 2:
        return TaskResult(
            status=TaskResultStatus.FAIL,
            message="设备已断开",
            data={"error_code": ErrorCode.DEVICE_DISCONNECTED},
            is_demo=True,
        )
    if scenario == DemoScenario.UNTRUSTED and step_id == 3:
        return TaskResult(
            status=TaskResultStatus.FAIL,
            message="配对失败，请在设备上信任此电脑",
            data={"error_code": ErrorCode.PAIR_FAILED},
            is_demo=True,
        )
    if scenario == DemoScenario.DEVELOPER_MODE_OFF and step_id == 4:
        return TaskResult(
            status=TaskResultStatus.FAIL,
            message="开发者模式未开启",
            data={"error_code": ErrorCode.DEVELOPER_MODE_OFF},
            is_demo=True,
        )
    if scenario == DemoScenario.NOT_SUPPORTED and step_id >= 5:
        return TaskResult(
            status=TaskResultStatus.UNSUPPORTED,
            message="此 iOS 版本不支持当前 JIT 方案",
            data={"error_code": ErrorCode.JIT_NOT_SUPPORTED},
            is_demo=True,
        )
    if scenario == DemoScenario.FAILURE and step_id == 7:
        return TaskResult(
            status=TaskResultStatus.FAIL,
            message="JIT 执行失败（演示）",
            data={"error_code": ErrorCode.JIT_PROTOCOL_FAILED},
            is_demo=True,
        )
    return TaskResult(
        status=TaskResultStatus.SUCCESS,
        message=f"步骤 {step_id} 完成（演示）",
        is_demo=True,
    )
