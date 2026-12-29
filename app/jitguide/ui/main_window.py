"""MainWindow: step navigation, device summary, controller wiring."""
from __future__ import annotations

import json
from typing import Optional
from pathlib import Path

from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QStackedWidget, QFrame,
    QProgressBar, QScrollArea, QFileDialog, QMessageBox,
)
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QFont, QIcon

from jitguide import __version__
from jitguide.diagnostics import DiagnosticLogger, redact_dict
from jitguide.demo import DemoAppState
from jitguide.models import DeviceInfo
from jitguide.wizard_state import WizardState, STEP_LABELS
from jitguide.controller import WizardController
from jitguide.errors import UserError

from jitguide.ui.content import (
    Step1Env, Step2Connect, Step3Trust, Step4DevMode,
    Step5Prepare, Step6App, Step7Execute, Step8Result,
)
from jitguide.ui.widgets import (
    make_label, make_primary_button, make_secondary_button,
    make_danger_button, BG_LIGHT, CARD_BG, CARD_BORDER,
    ACCENT, TEXT_PRIMARY, TEXT_SECONDARY,
)


class MainWindow(QMainWindow):
    """Main application window with 8-step wizard."""

    def __init__(self, is_demo: bool = False,
                 demo_state: Optional[DemoAppState] = None,
                 logger: Optional[DiagnosticLogger] = None,
                 parent=None, automatic: Optional[bool]=None):
        super().__init__(parent)
        self._is_demo = is_demo
        self._automatic=(not is_demo) if automatic is None else automatic
        self._demo_state = demo_state
        self._logger = logger or DiagnosticLogger("jitguide.ui")

        self._state = WizardState(is_demo=is_demo)
        if is_demo and demo_state:
            self._state.demo_scenario = demo_state.scenario.value

        self._controller = WizardController(self._state, logger=self._logger)
        self._controller.state_changed.connect(self._on_state_changed)
        self._controller.busy_changed.connect(self._on_busy_changed)
        self._controller.error_shown.connect(self._on_error)
        self._controller.log_line.connect(self._on_notice)

        from jitguide.driver_setup import DriverSetup
        self._driver_setup=DriverSetup(self);self._driver_attempted=False
        self._driver_setup.progress.connect(self._on_driver_progress);self._driver_setup.finished.connect(self._on_driver_finished)
        self._setup_ui()
        self._wire_step_signals()
        self._navigate_to_step(1)
        self._refresh_all()
        from jitguide.auto_flow import AutoFlow
        self._auto=AutoFlow(self,self._automatic)
        self._flow_resume.clicked.connect(self._auto.start);self._flow_pause.clicked.connect(self._auto.pause)
        self._connection_timer=QTimer(self);self._connection_timer.setInterval(5000)
        self._connection_timer.timeout.connect(self._poll_connection);self._connection_timer.start()
        if self._automatic:QTimer.singleShot(0,self._auto.queue)
        elif not self._is_demo:QTimer.singleShot(0,self._controller.do_ping)

    def _poll_connection(self):
        if not self._is_demo and self._state.selected_device and self._state.current_step>2 and not self._state.busy:self._controller.do_detect_devices(background=True)

    # ── UI setup ────────────────────────────────────────────────

    def _setup_ui(self) -> None:
        self.setWindowTitle(f"JIT 轻启 {__version__}  ·  iPhone 与 iPad 调试助手")
        self.resize(1000, 740)
        self.setMinimumSize(1000, 720)

        central = QWidget()
        central.setObjectName("GuideCentral");central.setStyleSheet(f"QWidget#GuideCentral {{background: {BG_LIGHT};}}")
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Left nav ──
        nav_frame = QFrame()
        nav_frame.setObjectName("GuideNav")
        nav_frame.setFixedWidth(200)
        nav_frame.setStyleSheet(
            f"QFrame#GuideNav {{ background: {CARD_BG}; border-right: 1px solid {CARD_BORDER}; }}")
        nav_layout = QVBoxLayout(nav_frame)
        nav_layout.setContentsMargins(12, 16, 12, 16)
        nav_layout.setSpacing(4)

        brand = QHBoxLayout()
        brand.setContentsMargins(6, 4, 0, 0)
        logo = QLabel()
        logo.setPixmap(QIcon(str(Path(__file__).parents[1] / "icon.svg")).pixmap(37, 37))
        brand.addWidget(logo)
        brand.addWidget(make_label("JIT 轻启", bold=True, size=22), 1)
        nav_layout.addLayout(brand)
        nav_layout.addWidget(make_label("  iPhone 与 iPad 调试助手", color=TEXT_SECONDARY, size=12))
        nav_layout.addSpacing(20)
        self._nav_buttons: list = []
        for step_id, label in STEP_LABELS:
            btn = QPushButton(f"{step_id}. {label}")
            btn.setCheckable(True)
            btn.setStyleSheet(
                "QPushButton { text-align:left; padding:10px 12px; border:none; border-radius:8px; background:transparent; color:#1d1d1f; font-size:13px; }"
                'QPushButton[phase="done"] {background:#eaf6ee;color:#245b3b;}'
                "QPushButton:hover:!checked {background:#e8e8ed;color:#1d1d1f;}"
                "QPushButton:disabled {color:#6e6e73;background:transparent;}"
                'QPushButton[phase="done"]:disabled {background:#eaf6ee;color:#245b3b;}'
                "QPushButton:checked,QPushButton:checked:disabled {background:#007aff;color:#ffffff;}"
            )
            btn.clicked.connect(lambda checked, s=step_id: self._on_nav_click(s))
            nav_layout.addWidget(btn)
            self._nav_buttons.append(btn)

        nav_layout.addStretch()
        nav_layout.addWidget(make_label(f"  Windows  ·  v{__version__}", color=TEXT_SECONDARY, size=12))
        layout.addWidget(nav_frame)

        # ── Right content ──
        right = QWidget()
        right.setObjectName("GuideMain");right.setStyleSheet(f"QWidget#GuideMain {{background: {BG_LIGHT};}}")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(20, 16, 20, 16)
        right_layout.setSpacing(10)

        # Demo banner
        if self._is_demo:
            banner = QLabel("⚠ 演示模式 · 不会连接真实设备 · 所有结果仅供参考")
            banner.setStyleSheet(
                "QLabel { padding: 8px 12px; background: #fff3cd; color: #856404;"
                " border-radius: 8px; font-weight: bold; font-size: 13px; }")
            right_layout.addWidget(banner)

        # Device summary bar
        self._device_summary = QLabel("未连接设备")
        self._device_summary.setStyleSheet(
            f"QLabel {{"
            f" padding: 10px 14px; background: {CARD_BG};"
            f" border: 1px solid {CARD_BORDER}; border-radius: 8px;"
            f" font-size: 13px; color: {TEXT_SECONDARY}; }}")
        right_layout.addWidget(self._device_summary)
        flow_bar=QHBoxLayout();self._flow_status=make_label('自动检查准备中…' if self._automatic else '手动检查模式',size=13)
        flow_bar.addWidget(self._flow_status,1)
        self._flow_resume=make_secondary_button('重新检测并继续');self._flow_resume.hide();flow_bar.addWidget(self._flow_resume)
        self._flow_pause=make_secondary_button('暂停自动检测');flow_bar.addWidget(self._flow_pause);self._flow_pause.setVisible(self._automatic)
        right_layout.addLayout(flow_bar)
        self._flow_error=make_label('',color='#b42318',size=12);self._flow_error.hide();right_layout.addWidget(self._flow_error)
        self._guidance=QFrame();self._guidance.setStyleSheet('QFrame {background:#ffffff;border:1px solid #b9d5fa;border-radius:12px;} QLabel {border:none;}')
        guidance_layout=QVBoxLayout(self._guidance);guidance_layout.setContentsMargins(14,10,14,10)
        self._guidance_title=make_label('',bold=True,size=15);guidance_layout.addWidget(self._guidance_title)
        from jitguide.ui.guidance import GuidanceDiagram
        self._guidance_diagram=GuidanceDiagram();guidance_layout.addWidget(self._guidance_diagram)
        self._guidance_steps=make_label('',size=12);guidance_layout.addWidget(self._guidance_steps)
        guidance_layout.addWidget(make_label('上图为操作示意，手机实际界面可能随系统版本略有不同。',size=10,color=TEXT_SECONDARY))
        self._guidance.hide();right_layout.addWidget(self._guidance)

        # Step stack
        self._stack = QStackedWidget()
        self._step_pages: dict = {}

        self._step_pages[1] = Step1Env(self._state)
        self._step_pages[2] = Step2Connect(self._state)
        self._step_pages[3] = Step3Trust(self._state)
        self._step_pages[4] = Step4DevMode(self._state)
        self._step_pages[5] = Step5Prepare(self._state)
        self._step_pages[6] = Step6App(self._state)
        self._step_pages[7] = Step7Execute(self._state)
        self._step_pages[8] = Step8Result(self._state)

        for page in self._step_pages.values():
            self._stack.addWidget(page)

        right_layout.addWidget(self._stack, stretch=1)

        # ── Bottom bar ──
        bottom = QHBoxLayout()
        bottom.setSpacing(10)

        self._progress = QProgressBar()
        self._progress.setRange(1, len(STEP_LABELS))
        self._progress.setValue(1)
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(6)
        self._progress.setStyleSheet(
            "QProgressBar { background: #e8e8ed; border-radius: 3px; }"
            "QProgressBar::chunk { background: #007aff; border-radius: 3px; }")
        bottom.addWidget(self._progress, stretch=1)

        self._btn_cancel = make_danger_button("取消")
        self._btn_cancel.hide()
        self._btn_cancel.clicked.connect(self._on_cancel)
        bottom.addWidget(self._btn_cancel)

        self._btn_next = make_secondary_button("下一步")
        self._btn_next.clicked.connect(self._on_next)
        bottom.addWidget(self._btn_next)

        right_layout.addLayout(bottom)
        layout.addWidget(right, stretch=1)

    # ── Wire step page signals to controller ────────────────────

    def _wire_step_signals(self) -> None:
        p1 = self._step_pages[1]
        p1.action_ping.connect(self._controller.do_ping)
        p1.action_install_driver.connect(self._begin_driver_setup)

        p2 = self._step_pages[2]
        p2.action_scan.connect(self._controller.do_detect_devices)
        p2.action_select_device.connect(self._on_select_device)

        p3 = self._step_pages[3]
        p3.action_pair.connect(self._on_pair)

        p4 = self._step_pages[4]
        p4.action_check.connect(self._on_check_developer_mode)

        p5 = self._step_pages[5]
        p5.action_mount.connect(self._on_mount)
        p5.action_start_tunnel.connect(self._on_start_tunnel)
        p5.action_export_pairing.connect(self._on_export_pairing)
        p5.action_external_result.connect(self._on_external_result)

        p6 = self._step_pages[6]
        p6.action_list_apps.connect(self._on_list_apps)
        p6.action_select_app.connect(self._on_select_app)

        p7 = self._step_pages[7]
        p7.action_execute.connect(self._on_execute_jit)

        p8 = self._step_pages[8]
        p8.action_restart.connect(self._on_restart)
        p8.action_export.connect(self._on_export)

    # ── Navigation ──────────────────────────────────────────────

    def _on_nav_click(self, step_id: int) -> None:
        if self._state.can_navigate_to(step_id):
            self._auto.pause()
            self._navigate_to_step(step_id)

    def _navigate_to_step(self, step_id: int) -> None:
        if not self._state.navigate_to(step_id):return
        for i, btn in enumerate(self._nav_buttons):
            btn.setChecked(i + 1 == step_id)
        if step_id in self._step_pages:
            self._stack.setCurrentWidget(self._step_pages[step_id])
        self._progress.setValue(step_id)
        self._refresh_all()

    def _on_next(self) -> None:
        if self._state.advance():
            self._navigate_to_step(self._state.current_step)

    def _on_cancel(self) -> None:
        self._auto.pause()
        if self._driver_setup.active:self._driver_setup.cancel()
        else:self._controller.cancel_current()

    # ── Action handlers ─────────────────────────────────────────

    def _on_select_device(self, udid: str) -> None:
        if self._state.select_device(udid):
            self._controller.do_get_device_info(udid)

    def _on_pair(self) -> None:
        dev = self._state.selected_device
        if dev:
            self._controller.do_pair(dev.udid)

    def _on_check_developer_mode(self) -> None:
        dev = self._state.selected_device
        if dev:
            self._controller.do_check_developer_mode(dev.udid)

    def _on_mount(self) -> None:
        dev = self._state.selected_device
        if dev:
            self._controller.do_mount(dev.udid)

    def _begin_driver_setup(self):
        if self._is_demo or self._state.busy:return
        self._driver_attempted=True
        data=dict(self._state.evidence(1).data);support=data.get('apple_support',{})
        self._state._clear_downstream(1);self._state.set_env_check(False,'正在准备 Apple 官方组件…');self._state.evidence(1).data=data
        self._state.set_busy(True,'安装 Apple 组件');self._on_busy_changed(True,'安装 Apple 组件');self._refresh_all()
        self._driver_setup.start('start' if support.get('needs_start') else 'install')

    def _on_driver_progress(self,message):
        self._step_pages[1]._install_progress.setText('安装进度：'+message)

    def _on_driver_finished(self,ok,message):
        self._state.set_busy(False);self._state.set_env_check(False,message);self._on_busy_changed(False,'');self._refresh_all()
        self._step_pages[1]._install_progress.setText(message)
        if ok:QTimer.singleShot(300,self._controller.do_ping)
        self._auto.queue()

    def _on_notice(self,text):
        if '[JITserver]' in text and self._state.busy:
            page=self._step_pages.get(self._state.current_step)
            if hasattr(page,'_status_text'):page._status_text.setText(text.split('[JITserver]',1)[1].strip())
        if text.startswith('配对文件已保存'):QMessageBox.information(self,'已导出私密配对文件',text)

    def _on_start_tunnel(self):
        if self._is_demo:QMessageBox.information(self,'演示模式','演示不会提权或启动真实隧道。');return
        import ctypes,os,subprocess,socket
        from pathlib import Path
        try:
            with socket.create_connection(('127.0.0.1',49151),timeout=.2):
                QMessageBox.information(self,'已有本地隧道服务','检测到本地隧道端口，请直接重试准备开发环境。');return
        except OSError:pass
        root=Path(__file__).resolve().parents[3]
        python=root/'venv/Scripts/python.exe'
        parameters=subprocess.list2cmdline(['-m','jitguide.admin_tunnel',str(os.getpid())])
        shell=ctypes.WinDLL('shell32');shell.ShellExecuteW.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_int];shell.ShellExecuteW.restype=ctypes.c_void_p
        result=shell.ShellExecuteW(None,'runas',str(python),parameters,str(root/'app'),1)
        if not result or result<=32:QMessageBox.warning(self,'隧道未启动','权限请求可能已取消。你可以稍后重试。')
        else:QMessageBox.information(self,'管理员隧道','请完成 Windows 权限确认，待隧道窗口启动后，再点击准备开发环境。此窗口会随本软件关闭而结束。')

    def _on_export_pairing(self):
        dev=self._state.selected_device
        if not dev:return
        if self._is_demo:QMessageBox.information(self,'演示模式','演示不会读取或导出真实配对凭证。');return
        answer=QMessageBox.question(self,'私密配对文件','配对文件含有设备连接凭证，请只导入自己的设备，不要公开或附在诊断中。是否继续导出？',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)
        if answer!=QMessageBox.Yes:return
        from pathlib import Path
        root=Path(__file__).resolve().parents[3]/'data/exports';root.mkdir(parents=True,exist_ok=True)
        path,_=QFileDialog.getSaveFileName(self,'保存私密配对文件',str(root/'device.mobiledevicepairing'),'Pairing (*.mobiledevicepairing)')
        if not path:return
        from jitguide.backend import BackendCommand
        self._controller._send(BackendCommand.EXPORT_PAIRING,udid=dev.udid,params={'output_path':path},busy_action='导出配对文件')

    def _on_external_result(self):
        answer=QMessageBox.question(self,'记录手机验证结果','你是否已按官方流程操作，并在目标 App 中确认 JIT 已生效？\n此处只记录你的确认，不代表电脑自动验证。',QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel,QMessageBox.No)
        if answer==QMessageBox.Cancel:return
        from jitguide.wizard_state import StepEvidence
        from jitguide.models import StepStatus
        self._state._evidence[7]=StepEvidence(7,StepStatus.SKIPPED,'手机端流程结果',{'external_flow':True,'user_confirmed':answer==QMessageBox.Yes,'hardware_verified':False,'debug_authorized':False},is_demo=self._is_demo)
        self._state._unlocked_steps.add(8);self._navigate_to_step(8)

    def _on_list_apps(self) -> None:
        dev = self._state.selected_device
        if dev:
            self._controller.do_list_apps(dev.udid)

    def _on_select_app(self, bundle_id: str) -> None:
        self._state.select_app(bundle_id)
        self._refresh_all()
        self._auto.queue()

    def _on_execute_jit(self) -> None:
        dev = self._state.selected_device
        app = self._state.selected_app
        if dev and app:
            self._controller.do_execute_jit(dev.udid, app.bundle_id,self._step_pages[7]._script_choice.currentData())

    def _on_restart(self) -> None:
        self._state.restart()
        self._navigate_to_step(1)
        self._refresh_all()
        if self._auto.enabled:self._auto.start()

    def _on_export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "导出脱敏诊断", "jitguide_diagnostics.json",
            "JSON (*.json)")
        if not path:
            return
        summary = self._state.export_summary()
        redacted = redact_dict(summary)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(redacted, f, ensure_ascii=False, indent=2, default=str)
            QMessageBox.information(self, "导出成功",
                                    f"诊断已保存到：\n{path}")
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))

    # ── State change handlers ───────────────────────────────────

    def _on_state_changed(self) -> None:
        self._refresh_all()
        support=self._state.evidence(1).data.get('apple_support',{})
        if not self._is_demo and not self._state.busy and not self._driver_attempted and support.get('architecture_supported',False) and (support.get('needs_install') or support.get('needs_start')):
            self._driver_attempted=True;QTimer.singleShot(0,self._begin_driver_setup)

    def _on_busy_changed(self, busy: bool, action: str) -> None:
        if busy:self._flow_status.setText('正在自动处理：'+action if self._automatic else action)
        self._btn_cancel.setVisible(busy)
        # Disable nav buttons while busy
        for btn in self._nav_buttons:
            btn.setEnabled(not busy)
        self._btn_next.setEnabled(not busy and self._state.can_advance())
        if busy:
            self._device_summary.setText(f"⏳ {action}…")
        else:
            self._update_device_summary()

    def _on_error(self, error: UserError) -> None:
        self._logger.error(f"UI error: {error.title} - {error.message}")
        # Show in a message box for now; could be a toast later
        if hasattr(self,'_auto') and self._auto.enabled:
            self._flow_error.setText(error.title+'：'+error.message+'\n'+error.remedy);self._flow_error.show()
            self._show_guidance(self._state.current_step)
        else:QMessageBox.warning(self, error.title, error.message+"\n\n"+error.remedy)

    def _show_guidance(self,step):
        from jitguide.auto_flow import GUIDES
        title,steps,labels=GUIDES.get(step,('请检查目标应用',['确认目标 App 支持当前系统的 JIT，检查脚本后再执行。'],['确认 App','检查脚本','重新执行']))
        self._guidance_title.setText(title);self._guidance_steps.setText('\n'.join(f'{i+1}. {text}' for i,text in enumerate(steps)))
        self._guidance_diagram.set_labels(labels);self._guidance.show()
        self._flow_resume.setVisible(step not in (6,7,8))

    # ── Refresh ─────────────────────────────────────────────────

    def _refresh_all(self) -> None:
        self._update_device_summary()
        self._update_nav_buttons()
        self._btn_next.setEnabled(self._state.can_advance())
        self._stack.setCurrentWidget(self._step_pages[self._state.current_step])
        for i,button in enumerate(self._nav_buttons):button.setChecked(i+1==self._state.current_step)
        for page in self._step_pages.values():page.setEnabled(not self._state.busy)
        self._step_pages[self._state.current_step].refresh()

    def _update_device_summary(self) -> None:
        dev = self._state.selected_device
        if dev:
            self._device_summary.setText(
                f"📱 {dev.name} | 系统 {dev.ios_version} | {dev.masked_udid}")
        else:
            count=self._state.evidence(1).data.get('device_count',0)
            self._device_summary.setText(f"已检测到 {count} 台 USB 设备，请在下一步选择" if count else "未检测到 USB 设备")

    def _update_nav_buttons(self) -> None:
        unlocked = self._state.unlocked_steps
        for i, btn in enumerate(self._nav_buttons):
            step_id = i + 1
            done=self._state.step_passed(step_id)
            btn.setText(('✓ ' if done else f'{step_id}. ')+STEP_LABELS[i][1]);btn.setProperty('phase','done' if done else 'pending')
            btn.style().unpolish(btn);btn.style().polish(btn)
            btn.setEnabled(step_id in unlocked and not self._state.busy)

    # ── Window close ────────────────────────────────────────────

    def closeEvent(self, event) -> None:
        self._auto.close()
        self._driver_setup.close()
        self._controller.stop_worker()
        super().closeEvent(event)
