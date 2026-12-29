"""Controller: bridges BackendWorker signals to WizardState and emits UI signals.

One controller per MainWindow. Owns a BackendWorker. Routes responses
through context_generation checks so stale responses are discarded.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtCore import QObject, Signal

from jitguide.backend import BackendCommand, BackendRequest, BackendResponse, BackendWorker
from jitguide.errors import UserError
from jitguide.models import AppInfo, Debuggable, DeviceInfo, StepStatus

from jitguide.wizard_state import WizardState


class WizardController(QObject):
    """Connects BackendWorker to WizardState, emits signals for UI updates."""

    # ── signals ─────────────────────────────────────────────────
    state_changed = Signal()          # WizardState changed; UI should refresh
    busy_changed = Signal(bool, str)  # (busy, action_description)
    step_ready = Signal(int)          # step N passed, advance available
    error_shown = Signal(object)      # UserError
    log_line = Signal(str)

    def __init__(self, state: WizardState, logger=None, parent=None):
        super().__init__(parent)
        self._state = state
        self._logger = logger
        self._worker: Optional[BackendWorker] = None
        self._pending_request_id: str = ""
        self._pending_command: str = ""
        self._pending_generation: int = 0  # generation at time of request
        self._quiet=False

    # ── lifecycle ───────────────────────────────────────────────

    def start_worker(self) -> bool:
        """Start the backend worker process. Returns True on success."""
        if self._worker and self._worker.running:return True
        if self._worker:
            self._worker.response_ready.disconnect();self._worker.error_occurred.disconnect();self._worker.process_finished.disconnect();self._worker.stop()
        if self._state.is_demo:
            from jitguide.demo_backend import DemoBackend
            self._worker=DemoBackend(self._state.demo_scenario or 'success')
        else:self._worker = BackendWorker(logger=self._logger)
        self._worker.response_ready.connect(self._on_response)
        self._worker.error_occurred.connect(self._on_error)
        self._worker.process_finished.connect(self._on_process_finished)
        self._worker.log_line.connect(self.log_line)
        ok = self._worker.start()
        if ok:
            self._state.set_busy(False)
        return ok

    def stop_worker(self) -> None:
        if self._worker:
            self._worker.stop()
            self._worker = None

    def cancel_current(self) -> None:
        self._pending_request_id='';self._pending_command=''
        if self._worker:self._worker.cancel()
        self._clear_pending();self._state_changed()

    # ── helpers ─────────────────────────────────────────────────

    def _state_changed(self) -> None:
        self.state_changed.emit()

    def _send(self, command: BackendCommand, udid: str = "",
              params: Optional[Dict] = None,
              busy_action: str = "",background: bool=False) -> str:
        """Send a request. Returns request_id or empty string on failure."""
        if self._state.busy:return ''
        if (not self._worker or not self._worker.running) and not self.start_worker():
            self.error_shown.emit(UserError.from_code('unknown','设备后端未能启动，请修复安装后重试。'));return ''

        gen = self._state.context_generation
        req = BackendRequest(command=command, udid=udid, params=params)
        self._pending_request_id = req.request_id
        self._pending_command = command.value
        self._pending_generation = gen
        self._quiet=background

        self._state.set_busy(True, busy_action)
        if not background:self.busy_changed.emit(True, busy_action)
        self._worker.send_request(req)
        return req.request_id

    def _clear_pending(self) -> None:
        self._pending_request_id = ""
        self._pending_command = ""
        self._state.set_busy(False, "")
        if not self._quiet:self.busy_changed.emit(False, "")
        self._quiet=False

    # ── signal handlers ─────────────────────────────────────────

    def _on_response(self, resp: BackendResponse) -> None:
        if not self._pending_request_id or resp.request_id != self._pending_request_id:
            return

        # A user can change selection during a quiet poll. The worker has
        # finished this request even if its result no longer applies.
        stale = self._pending_generation != self._state.context_generation
        was_busy = self._state.busy
        quiet = self._quiet
        self._clear_pending()
        if stale:
            if was_busy:
                self._state_changed()
            return

        if resp.status!='success' and resp.error_code=='device_disconnected':self._state.reset_for_device_change()

        cmd = resp.command
        data = resp.data or {}

        if cmd == BackendCommand.PING.value:
            self._handle_ping(resp)
        elif cmd == BackendCommand.DETECT_DEVICES.value:
            if (quiet and resp.is_success and self._state.selected_device
                    and data.get("devices") == self._state.device_list):
                return
            self._handle_detect_devices(resp)
        elif cmd == BackendCommand.GET_DEVICE_INFO.value:
            self._handle_device_info(resp)
        elif cmd == BackendCommand.PAIR_DEVICE.value:
            self._handle_pair(resp)
        elif cmd == BackendCommand.CHECK_DEVELOPER_MODE.value:
            self._handle_developer_mode(resp)
        elif cmd == BackendCommand.MOUNT_DEVELOPER_IMAGE.value:
            self._handle_mount(resp)
        elif cmd == BackendCommand.LIST_APPS.value:
            self._handle_list_apps(resp)
        elif cmd == BackendCommand.EXECUTE_JIT.value:
            self._handle_jit(resp)
        elif cmd=="export_pairing" and resp.status=="success":
            self.log_line.emit("配对文件已保存到你选择的位置，请只导入自己的设备。")
        else:
            if resp.status != "success":
                self.error_shown.emit(UserError.from_code(
                    resp.error_code or "unknown", resp.message))

        self._state_changed()

    def _on_error(self, error: UserError) -> None:
        self._clear_pending()
        self.error_shown.emit(error)
        self._state_changed()

    def _on_process_finished(self, exit_code: int) -> None:
        if not self._pending_request_id:
            return
        self._clear_pending()
        self._state_changed()

    # ── command handlers ────────────────────────────────────────

    def _handle_ping(self, resp: BackendResponse) -> None:
        if resp.status == "success":
            self._state.set_env_check(True, "电脑环境检测通过，可以继续连接设备。")
        else:
            self._state.set_env_check(False, resp.message)
            if resp.error_code and resp.error_code not in ("missing_driver","no_amds","no_usbmux"):
                self.error_shown.emit(UserError.from_code(
                    resp.error_code, resp.message))
        self._state.evidence(1).data=resp.data or {}

    def _handle_detect_devices(self, resp: BackendResponse) -> None:
        if resp.status != "success":
            self._state.set_env_check(False, resp.message)
            self.error_shown.emit(UserError.from_code(
                resp.error_code or "no_device", resp.message))
            return

        devices_raw = resp.data.get("devices", []) if resp.data else []
        # Store raw list; step 2 will show cards and allow selection
        self._state.set_device_list(devices_raw)

    def _handle_device_info(self, resp: BackendResponse) -> None:
        if resp.status != "success":
            self.error_shown.emit(UserError.from_code(
                resp.error_code or "unknown", resp.message))
            return
        d = resp.data or {}
        info = DeviceInfo(
            udid=d.get("udid", ""),
            name=d.get("name", ""),
            product_type=d.get("product_type", ""),
            ios_version=d.get("ios_version", ""),
        )
        self._state.set_device_info(info)

    def _handle_pair(self, resp: BackendResponse) -> None:
        if resp.status == "success":
            data = resp.data or {}
            paired = data.get("paired", False)
            info_raw = data.get("info", {})
            info = None
            if info_raw:
                info = DeviceInfo(
                    udid=info_raw.get("udid", ""),
                    name=info_raw.get("name", ""),
                    product_type=info_raw.get("product_type", ""),
                    ios_version=info_raw.get("ios_version", ""),
                )
            self._state.set_pair_result(paired, info)
        else:
            self._state.set_pair_result(False)
            self.error_shown.emit(UserError.from_code(
                resp.error_code or "pair_failed", resp.message))

    def _handle_developer_mode(self, resp: BackendResponse) -> None:
        if resp.status == "success":
            data = resp.data or {}
            self._state.set_developer_mode(
                data.get("developer_mode", "unknown"),
                data.get("ios_version", ""),
            )
        else:
            self._state.set_developer_mode("unknown")
            self.error_shown.emit(UserError.from_code(
                resp.error_code or "unknown", resp.message))

    def _handle_mount(self, resp: BackendResponse) -> None:
        if resp.status == "success":
            data = resp.data or {}
            self._state.set_mount_result(data.get("mounted", False),
                                         resp.message)
        else:
            self._state.set_mount_result(False, resp.message)
            self.error_shown.emit(UserError.from_code(
                resp.error_code or "tunnel_failed", resp.message))

    def _handle_list_apps(self, resp: BackendResponse) -> None:
        if resp.status == "success":
            data = resp.data or {}
            raw_apps = data.get("apps", [])
            apps = []
            for a in raw_apps:
                dbg = a.get("debuggable", "unknown")
                apps.append(AppInfo(
                    bundle_id=a.get("bundle_id", ""),
                    display_name=a.get("display_name", ""),
                    version=a.get("version", ""),
                    debuggable=Debuggable(dbg) if dbg in ("yes", "no", "unknown")
                    else Debuggable.UNKNOWN,
                ))
            self._state.set_apps(apps)
        else:
            self.error_shown.emit(UserError.from_code(
                resp.error_code or "unknown", resp.message))

    def _handle_jit(self, resp: BackendResponse) -> None:
        if resp.status == "success":
            data = resp.data or {}
            self._state.set_jit_result(
                debug_authorized=(data.get("debug_authorized") is True and isinstance(data.get("pid"),int) and data["pid"]>0 and self._state.selected_app is not None and data.get("bundle_id")==self._state.selected_app.bundle_id),
                pid=data.get("pid", 0),
                bundle_id=data.get("bundle_id", ""),
                message=data.get("message", ""),
            )
        else:
            self._state.set_jit_result(
                debug_authorized=False,
                message=resp.message,
                error_code=resp.error_code,
            )
            self.error_shown.emit(UserError.from_code(
                resp.error_code or "jit_protocol_failed", resp.message))

    # ── public action methods (called by UI) ────────────────────

    def do_ping(self) -> None:
        self._send(BackendCommand.PING, busy_action="环境检测")

    def do_detect_devices(self,background: bool=False) -> None:
        self._send(BackendCommand.DETECT_DEVICES, busy_action="检测设备",background=background)

    def do_get_device_info(self, udid: str) -> None:
        self._send(BackendCommand.GET_DEVICE_INFO, udid=udid,
                   busy_action="读取设备信息")

    def do_pair(self, udid: str, check_only: bool=False) -> None:
        if self._state.busy:return
        self._state._clear_downstream(3)
        self._state_changed()
        self._send(BackendCommand.PAIR_DEVICE, udid=udid,params={'check_only':check_only},
                   busy_action="配对中")

    def do_check_developer_mode(self, udid: str) -> None:
        if self._state.busy:return
        self._state._clear_downstream(4)
        self._state_changed()
        self._send(BackendCommand.CHECK_DEVELOPER_MODE, udid=udid,
                   busy_action="检测开发者模式")

    def do_mount(self, udid: str) -> None:
        if self._state.busy:return
        self._state._clear_downstream(5)
        self._state_changed()
        self._send(BackendCommand.MOUNT_DEVELOPER_IMAGE, udid=udid,
                   busy_action="挂载开发镜像")

    def do_list_apps(self, udid: str) -> None:
        if self._state.busy:return
        self._state._clear_downstream(6)
        self._state_changed()
        self._send(BackendCommand.LIST_APPS, udid=udid,
                   busy_action="获取应用列表")

    def do_execute_jit(self, udid: str, bundle_id: str, script: str='auto') -> None:
        if self._state.busy:return
        self._state._clear_downstream(7)
        self._state_changed()
        self._send(BackendCommand.EXECUTE_JIT, udid=udid,
                   params={"bundle_id": bundle_id,"script":script},
                   busy_action="执行 JIT")
