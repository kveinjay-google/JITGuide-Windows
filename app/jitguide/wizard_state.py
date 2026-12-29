"""WizardState: unified state machine for the 8-step JIT guide.

Owns selected_device/app, per-step evidence, busy flag, context_generation.
Changing device or disconnecting clears all downstream evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from jitguide.compat import CompatMethod, resolve_compat
from jitguide.models import (
    AppInfo, Debuggable, DeviceInfo, DeveloperModeState, StepStatus, TrustState,
)


STEP_LABELS = [
    (1, "环境检测"),
    (2, "连接设备"),
    (3, "信任与配对"),
    (4, "开发者模式"),
    (5, "准备开发环境"),
    (6, "选择 App"),
    (7, "确认并执行 JIT"),
    (8, "结果与复用"),
]

STEP_IDS = [s[0] for s in STEP_LABELS]


@dataclass
class StepEvidence:
    step_id: int
    status: StepStatus = StepStatus.PENDING
    message: str = ""
    data: Dict[str, Any] = field(default_factory=dict)
    is_demo: bool = False

    @property
    def passed(self) -> bool:
        return self.status in (StepStatus.OK, StepStatus.SKIPPED)


class WizardState:
    """Central state for the wizard. All UI pages read/write through this."""

    def __init__(self, is_demo: bool = False):
        self._is_demo = is_demo
        self._context_generation: int = 0

        # Navigation
        self._current_step: int = 1
        self._unlocked_steps: set = {1}

        # Device / App
        self._selected_device: Optional[DeviceInfo] = None
        self._device_list: List[Dict[str, Any]] = []
        self._selected_app: Optional[AppInfo] = None
        self._app_list: List[AppInfo] = []

        # Per-step evidence keyed by step_id
        self._evidence: Dict[int, StepEvidence] = {
            sid: StepEvidence(sid,is_demo=self._is_demo) for sid in STEP_IDS
        }

        # Busy / connection summary
        self._busy: bool = False
        self._busy_action: str = ""

        # Demo scenario tag
        self._demo_scenario: str = ""

    # ── properties ──────────────────────────────────────────────

    @property
    def is_demo(self) -> bool:
        return self._is_demo

    @property
    def context_generation(self) -> int:
        return self._context_generation

    @property
    def current_step(self) -> int:
        return self._current_step

    @property
    def unlocked_steps(self) -> frozenset:
        return frozenset(self._unlocked_steps)

    @property
    def selected_device(self) -> Optional[DeviceInfo]:
        return self._selected_device

    @property
    def device_list(self) -> List[Dict[str, Any]]:
        return list(self._device_list)

    @property
    def selected_app(self) -> Optional[AppInfo]:
        return self._selected_app

    @property
    def app_list(self) -> List[AppInfo]:
        return list(self._app_list)

    @property
    def busy(self) -> bool:
        return self._busy

    @property
    def busy_action(self) -> str:
        return self._busy_action

    @property
    def demo_scenario(self) -> str:
        return self._demo_scenario

    @demo_scenario.setter
    def demo_scenario(self, val: str):
        self._demo_scenario = val

    @property
    def compat_entry(self):
        if self._selected_device and self._selected_device.ios_version:
            return resolve_compat(self._selected_device.ios_version)
        return None

    def evidence(self, step_id: int) -> StepEvidence:
        return self._evidence.get(step_id, StepEvidence(step_id))

    def all_evidence(self) -> Dict[int, StepEvidence]:
        return dict(self._evidence)

    # ── step navigation ─────────────────────────────────────────

    def can_navigate_to(self, step_id: int) -> bool:
        return step_id in self._unlocked_steps and not self._busy

    def navigate_to(self, step_id: int) -> bool:
        if not self.can_navigate_to(step_id):
            return False
        self._current_step = step_id
        return True

    def step_passed(self, step_id: int) -> bool:
        return self._evidence[step_id].passed

    def can_advance(self) -> bool:
        """Next step is allowed only when current step has real evidence."""
        if self._busy:
            return False
        cur = self._current_step
        if cur >= 8:
            return False
        return self._evidence[cur].passed

    def advance(self) -> bool:
        if not self.can_advance():
            return False
        nxt = self._current_step + 1
        self._unlocked_steps.add(nxt)
        self._current_step = nxt
        return True

    # ── device selection ────────────────────────────────────────

    def select_device(self, udid: str) -> bool:
        """Select a device from the list. Clears all downstream evidence."""
        for raw in self._device_list:
            if raw.get("udid") == udid:
                self._clear_downstream(2)
                self._selected_device = DeviceInfo(
                    udid=udid,
                    name=raw.get("name", ""),
                    product_type=raw.get("product_type", ""),
                    ios_version=raw.get("ios_version", ""),
                )
                return True
        return False

    def set_device_info(self, info: DeviceInfo) -> None:
        """Update selected device with info from GET_DEVICE_INFO."""
        if self._selected_device and self._selected_device.udid == info.udid:
            if self._selected_device.ios_version!=info.ios_version:self._clear_downstream(2)
            self._selected_device = info
            # Re-route evidence for steps that depend on device info
            self._evidence[2] = StepEvidence(2, StepStatus.OK,
                                           f"已读取设备信息：{info.name}",
                                           {"ios_version": info.ios_version},is_demo=self._is_demo)
            self._unlocked_steps.add(3)
        else:
            self._clear_downstream(2)
            self._selected_device = info

    def set_device_list(self, devices: List[Dict[str, Any]]) -> None:
        selected=self._selected_device.udid if self._selected_device else None
        self._device_list=list(devices)
        if selected and not any(d.get('udid')==selected for d in devices):self.reset_for_device_change()
        elif not devices:self._clear_downstream(2)

    # ── app selection ───────────────────────────────────────────

    def set_app_list(self, apps: List[AppInfo]) -> None:
        self.set_apps(apps)

    def select_app(self, bundle_id: str) -> bool:
        app=next((a for a in self._app_list if a.bundle_id==bundle_id),None)
        if app is None:return False
        self._clear_downstream(6)
        if app.debuggable!=Debuggable.YES:
            self._evidence[6]=StepEvidence(6,StepStatus.FAIL,'此应用未确认调试权限，请选择开发签名且支持 JIT 的版本。',is_demo=self._is_demo)
            return False
        self._selected_app=app
        self._evidence[6]=StepEvidence(6,StepStatus.OK,'已选择：'+app.display_name,{'bundle_id':bundle_id},is_demo=self._is_demo)
        self._unlocked_steps.add(7);return True

    # ── trust / pair ────────────────────────────────────────────

    def set_pair_result(self, paired: bool, info: Optional[DeviceInfo] = None) -> None:
        self._clear_downstream(3)
        ev = self._evidence[3]
        if paired:
            ev.status = StepStatus.OK
            ev.message = "设备已信任此电脑"
            ev.data = {"paired": True}
            if info:
                self._selected_device = info
            self._unlocked_steps.add(4)
        else:
            ev.status = StepStatus.FAIL
            ev.message = "配对未成功，请在设备上点击信任"
            ev.data = {"paired": False}

    # ── developer mode ──────────────────────────────────────────

    def set_developer_mode(self, state_str: str, ios_version: str = "") -> None:
        self._clear_downstream(4)
        ev = self._evidence[4]
        if state_str == "not_applicable":
            ev.status = StepStatus.SKIPPED
            ev.message = "iOS < 16 无需开发者模式开关，已跳过"
            ev.data = {"developer_mode": "not_applicable"}
            self._unlocked_steps.add(5)
        elif state_str == "enabled":
            ev.status = StepStatus.OK
            ev.message = "开发者模式已开启"
            ev.data = {"developer_mode": "enabled"}
            self._unlocked_steps.add(5)
        elif state_str == "disabled":
            ev.status = StepStatus.FAIL
            ev.message = "开发者模式未开启"
            ev.data = {"developer_mode": "disabled"}
        else:
            ev.status = StepStatus.FAIL
            ev.message = "无法确定开发者模式状态"
            ev.data = {"developer_mode": "unknown"}

    # ── mount developer image ───────────────────────────────────

    def set_mount_result(self, mounted: bool, message: str = "") -> None:
        self._clear_downstream(5)
        ev = self._evidence[5]
        if mounted:
            ev.status = StepStatus.OK
            ev.message = "开发镜像已挂载"
            ev.data = {"mounted": True}
            self._unlocked_steps.add(6)
        else:
            ev.status = StepStatus.FAIL
            ev.message = message or "开发镜像挂载失败"
            ev.data = {"mounted": False}

    # ── app list ────────────────────────────────────────────────

    def set_apps(self, apps: List[AppInfo]) -> None:
        self._clear_downstream(6);self._app_list=list(apps)
        self._evidence[6].message=f'已读取 {len(apps)} 个应用，请选择可调试的目标应用。' if apps else '此设备未返回应用，请解锁后重试。'

    # ── JIT execution ───────────────────────────────────────────

    def set_jit_result(self, debug_authorized: bool, pid: int = 0,
                       bundle_id: str = "", message: str = "",
                       error_code: str = "") -> None:
        self._clear_downstream(7)
        ev = self._evidence[7]
        if debug_authorized:
            ev.status = StepStatus.OK
            ev.message = "调试授权完成，请在目标 App 确认 JIT"
            ev.data = {
                "debug_authorized": True,
                "hardware_verified": False,
                "pid": pid,
                "bundle_id": bundle_id,
            }
            self._unlocked_steps.add(8)
        else:
            ev.status = StepStatus.FAIL
            ev.message = message or "JIT 执行未成功"
            ev.data = {
                "debug_authorized": False,
                "hardware_verified": False,
                "error_code": error_code,
            }

    # ── busy ────────────────────────────────────────────────────

    def set_busy(self, busy: bool, action: str = "") -> None:
        self._busy = busy
        self._busy_action = action if busy else ""

    # ── environment check ───────────────────────────────────────

    def set_env_check(self, passed: bool, message: str = "") -> None:
        ev = self._evidence[1]
        if passed:
            ev.status = StepStatus.OK
            ev.message = message or "环境检测通过"
            self._unlocked_steps.add(2)
        else:
            ev.status = StepStatus.FAIL
            ev.message = message or "环境检测未通过"

    # ── clear downstream ────────────────────────────────────────

    def _clear_downstream(self, from_step: int) -> None:
        self._context_generation+=1
        for sid in STEP_IDS:
            if sid>=from_step:self._evidence[sid]=StepEvidence(sid,is_demo=self._is_demo)
            if sid>from_step:self._unlocked_steps.discard(sid)
        if self._current_step>from_step:self._current_step=from_step
        if from_step<=6:self._selected_app=None
        if from_step<=5:self._app_list=[]
        if from_step<=2:self._selected_device=None

    def reset_for_device_change(self) -> None:
        """Called when device changes or disconnects."""
        self._clear_downstream(2)
        self._current_step = 1
        self._unlocked_steps = {1}

    def restart(self) -> None:
        """Full restart: clear everything."""
        self._context_generation += 1
        self._current_step = 1
        self._unlocked_steps = {1}
        self._selected_device = None
        self._device_list = []
        self._selected_app = None
        self._app_list = []
        self._evidence = {sid: StepEvidence(sid,is_demo=self._is_demo) for sid in STEP_IDS}
        self._busy = False
        self._busy_action = ""

    # ── export diagnostics ──────────────────────────────────────

    def export_summary(self) -> Dict[str, Any]:
        """Return a redaction-safe summary for diagnostic export."""
        from jitguide.diagnostics import redact_dict
        ev = {}
        for sid, e in self._evidence.items():
            ev[str(sid)] = {
                "status": e.status.value,
                "message": e.message,
                "is_demo": e.is_demo,
            }
        return redact_dict({
            "context_generation": self._context_generation,
            "current_step": self._current_step,
            "selected_device": self._selected_device.to_dict() if self._selected_device else None,
            "selected_app": self._selected_app.to_dict() if self._selected_app else None,
            "steps": ev,
            "is_demo": self._is_demo,
            "demo_scenario": self._demo_scenario,
        })
