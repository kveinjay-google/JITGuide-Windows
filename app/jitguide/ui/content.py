"""Step content pages: 8 step pages rendered as StepPage subclasses.

Each page reads WizardState, emits controller actions via callbacks.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QLineEdit, QScrollArea, QButtonGroup, QComboBox,
)
from PySide6.QtCore import Qt, Signal

from jitguide.compat import CompatMethod, resolve_compat
from jitguide.models import AppInfo, Debuggable, DeviceInfo, StepStatus
from jitguide.wizard_state import WizardState, StepEvidence

from jitguide.ui.widgets import (
    StepPage, make_card, make_status_card, make_error_card,
    make_label, make_primary_button, make_secondary_button,
    make_danger_button, make_search_field,
    ACCENT, TEXT_PRIMARY, TEXT_SECONDARY, SUCCESS, WARNING, ERROR,
)


# ── Step 1: Environment Check ───────────────────────────────────

class Step1Env(StepPage):
    """Step 1: PING the worker to verify dependencies."""

    action_ping = Signal()
    action_install_driver=Signal()

    def __init__(self, state: WizardState, parent=None):
        super().__init__(1, "环境检测", parent)
        self._state = state
        self.set_description(
            "启动时自动检查 Apple 驱动和设备服务。"
            "缺少组件时自动进入官方安装流程，完成后重新检测。"
        )

        self._status_card, self._status_layout = make_status_card()
        self._status_text = make_label("尚未检测", color=TEXT_SECONDARY)
        self._status_layout.addWidget(self._status_text)
        self.add_widget(self._status_card)

        self._btn = make_primary_button("开始检测")
        self._btn.clicked.connect(self.action_ping)
        self.add_widget(self._btn)
        self._component_line=make_label('正在检查 Apple 驱动…',size=13,color=TEXT_SECONDARY);self.add_widget(self._component_line)
        self._driver_help=QFrame();links=QVBoxLayout(self._driver_help)
        self._install_progress=make_label('',size=13);links.addWidget(self._install_progress)
        self._install_driver=make_primary_button('自动下载并安装 Apple 官方组件');self._install_driver.clicked.connect(self.action_install_driver);links.addWidget(self._install_driver)
        links.addWidget(make_label('安装由 Windows 官方通道完成，需要时请确认系统权限提示。安装结束后软件会自动复测。',size=13))
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        for title,url in [('获取 Apple Devices（Microsoft 商店）','https://apps.microsoft.com/detail/9np83lwlpz9k'),('获取 iTunes（Apple 官网）','https://www.apple.com/itunes/download/win64')]:
            button=make_secondary_button(title);button.clicked.connect(lambda checked=False,u=url:QDesktopServices.openUrl(QUrl(u)));links.addWidget(button)
        self._driver_help.hide();self.add_widget(self._driver_help)
        self.add_stretch()

    def refresh(self) -> None:
        ev = self._state.evidence(1)
        self._driver_help.setVisible(ev.status==StepStatus.FAIL)
        support=ev.data.get('apple_support',{})
        if support:
            self._component_line.setText('USB 驱动：'+('已安装' if support.get('driver_installed') else '未确认安装')+'   ·   Apple 设备服务：'+('运行中' if support.get('service_status')=='running' else '未运行 / 未安装'))
            core=ev.data.get('jitserver_core',{})
            if core:self._component_line.setText(self._component_line.text()+'\nJITserver '+core.get('version','')+' · USB 设备 '+str(ev.data.get('device_count',0))+' 台')
            self._install_driver.setText('启动 Apple 设备服务' if support.get('needs_start') else '自动下载并安装 Apple 官方组件')
            self._install_driver.setEnabled(support.get('architecture_supported',True))
        elif self._state.is_demo:self._component_line.setText('演示环境 · 不检查或安装真实驱动')
        if ev.status == StepStatus.OK:
            self._status_text.setText(f"✅ {ev.message}")
            self._status_text.setStyleSheet(
                f"font-size: 14px; color: {SUCCESS};")
        elif ev.status == StepStatus.FAIL:
            self._status_text.setText(f"❌ {ev.message}")
            self._status_text.setStyleSheet(
                f"font-size: 14px; color: {ERROR};")
        elif ev.status == StepStatus.RUNNING:
            self._status_text.setText("⏳ 检测中…")
        else:
            self._status_text.setText("尚未检测")
            self._status_text.setStyleSheet(
                f"font-size: 14px; color: {TEXT_SECONDARY};")


# ── Step 2: Connect Device ──────────────────────────────────────

class Step2Connect(StepPage):
    """Step 2: Scan + select device."""

    action_scan = Signal()
    action_select_device = Signal(str)  # udid

    def __init__(self, state: WizardState, parent=None):
        super().__init__(2, "连接设备", parent)
        self._state = state
        self.set_description(
            "用可传输数据的 USB 线连接 iPhone 或 iPad，解锁后软件会自动扫描。"
            "如果弹出「信任此电脑」，请点击信任。"
        )

        self._btn_scan = make_primary_button("扫描设备")
        self._btn_scan.clicked.connect(self.action_scan)
        self.add_widget(self._btn_scan)

        # Device cards container
        self._cards_layout = QVBoxLayout()
        self._cards_layout.setSpacing(8)
        self.add_layout(self._cards_layout)

        self._empty_label = make_label(
            "尚未扫描。连接设备后点击上方按钮。",
            color=TEXT_SECONDARY, size=13)
        self._cards_layout.addWidget(self._empty_label)

        self._add_stretch()
        self._device_cards: list = []

    def _add_stretch(self):
        self.add_stretch()

    def refresh(self) -> None:
        # Remove old cards
        for c in self._device_cards:
            c.setParent(None)
            c.deleteLater()
        self._device_cards.clear()

        devices = self._state.device_list
        sel = self._state.selected_device

        if not devices:
            self._empty_label.show()
            self._empty_label.setText(
                "未检测到设备。请确认 USB 连接、解锁屏幕后重新扫描。")
            return

        self._empty_label.hide()

        for raw in devices:
            card = make_card()
            card.setMinimumHeight(76)
            lay = QHBoxLayout(card)
            lay.setContentsMargins(14, 10, 14, 10)

            udid = raw.get("udid", "")
            name = raw.get("name", udid[:8] if udid else "未知设备")
            info_parts = []
            if raw.get("product_type"):
                info_parts.append(raw["product_type"])
            if raw.get("ios_version"):
                info_parts.append(f"iOS {raw['ios_version']}")
            info_text = " · ".join(info_parts) if info_parts else ""

            label_text = name
            if info_text:
                label_text += f"\n{info_text}"
            if udid:
                label_text += f"\n{udid[:8]}…{udid[-4:]}" if len(udid) > 12 else udid

            lbl = make_label(label_text, size=13)
            lay.addWidget(lbl, stretch=1)

            is_selected = sel and sel.udid == udid
            btn = make_secondary_button("已选择 ✓" if is_selected else "选择")
            btn.setEnabled(not is_selected)
            btn.clicked.connect(lambda checked, u=udid: self.action_select_device.emit(u))
            lay.addWidget(btn)

            self._cards_layout.addWidget(card)
            self._device_cards.append(card)

        self._add_stretch()


# ── Step 3: Trust & Pair ────────────────────────────────────────

class Step3Trust(StepPage):
    """Step 3: Explicit pair operation."""

    action_pair = Signal()

    def __init__(self, state: WizardState, parent=None):
        super().__init__(3, "信任与配对", parent)
        self._state = state
        self.set_description(
            "软件会自动验证信任状态；首次配对时 iPhone 可能弹出「信任此电脑」对话框。"
            "请点击「信任」并输入设备密码。配对记录不会上传。"
        )

        self._status_card, self._status_layout = make_status_card()
        self._status_text = make_label("尚未配对", color=TEXT_SECONDARY)
        self._status_layout.addWidget(self._status_text)
        self.add_widget(self._status_card)

        self._btn = make_primary_button("开始配对")
        self._btn.clicked.connect(self.action_pair)
        self.add_widget(self._btn)
        self.add_stretch()

    def refresh(self) -> None:
        ev = self._state.evidence(3)
        if ev.status == StepStatus.OK:
            self._status_text.setText(f"✅ {ev.message}")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {SUCCESS};")
        elif ev.status == StepStatus.FAIL:
            self._status_text.setText(f"❌ {ev.message}\n"
                                      "请解锁设备，在弹窗中点击「信任」后重试。")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {ERROR};")
        else:
            self._status_text.setText("尚未配对")
            self._status_text.setStyleSheet(
                f"font-size: 14px; color: {TEXT_SECONDARY};")


# ── Step 4: Developer Mode ──────────────────────────────────────

class Step4DevMode(StepPage):
    """Step 4: Check developer mode."""

    action_check = Signal()

    def __init__(self, state: WizardState, parent=None):
        super().__init__(4, "开发者模式", parent)
        self._state = state
        self.set_description(
            "检测 iPhone 上的开发者模式状态。"
            "iOS 16 及以上需要开启：设置 → 隐私与安全 → 开发者模式。"
        )

        self._status_card, self._status_layout = make_status_card()
        self._status_text = make_label("尚未检测", color=TEXT_SECONDARY)
        self._status_layout.addWidget(self._status_text)
        self.add_widget(self._status_card)

        # Guidance card (shown when disabled)
        self._guide_card, self._guide_layout = make_error_card()
        self._guide_text = make_label(
            "请在 iPhone 上操作：\n"
            "1. 打开「设置」\n"
            "2. 进入「隐私与安全」\n"
            "3. 找到「开发者模式」并开启\n"
            "4. 设备会提示重启，重启后解锁并确认\n"
            "软件会自动复查，通过后继续下一步；也可点击「重新检测」。",
            color=TEXT_PRIMARY, size=13)
        self._guide_layout.addWidget(self._guide_text)
        self._guide_card.hide()
        self.add_widget(self._guide_card)

        self._btn = make_primary_button("检测开发者模式")
        self._btn.clicked.connect(self.action_check)
        self.add_widget(self._btn)

        self._btn_retry = make_secondary_button("重新检测")
        self._btn_retry.clicked.connect(self.action_check)
        self._btn_retry.hide()
        self.add_widget(self._btn_retry)

        self.add_stretch()

    def refresh(self) -> None:
        ev = self._state.evidence(4)
        compat = self._state.compat_entry

        if ev.status == StepStatus.SKIPPED:
            self._status_text.setText(f"✅ {ev.message}")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {SUCCESS};")
            self._guide_card.hide()
            self._btn_retry.hide()
        elif ev.status == StepStatus.OK:
            self._status_text.setText(f"✅ {ev.message}")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {SUCCESS};")
            self._guide_card.hide()
            self._btn_retry.hide()
        elif ev.status == StepStatus.FAIL:
            self._status_text.setText(f"❌ {ev.message}")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {ERROR};")
            self._guide_card.show()
            self._btn_retry.show()
        else:
            self._status_text.setText("尚未检测")
            self._status_text.setStyleSheet(
                f"font-size: 14px; color: {TEXT_SECONDARY};")
            self._guide_card.hide()
            self._btn_retry.hide()


# ── Step 5: Prepare Dev Environment ─────────────────────────────

class Step5Prepare(StepPage):
    """Step 5: Mount developer image (or StikDebug guidance for 26/27)."""

    action_mount = Signal()
    action_start_tunnel=Signal()
    action_export_pairing=Signal()
    action_external_result=Signal()

    def __init__(self, state: WizardState, parent=None):
        super().__init__(5, "准备开发环境", parent)
        self._state = state
        self.set_description("")

        # Compat info card
        self._compat_card, self._compat_layout = make_status_card()
        self._compat_text = make_label("", color=TEXT_PRIMARY, size=13)
        self._compat_layout.addWidget(self._compat_text)
        self._compat_card.hide()
        self.add_widget(self._compat_card)
        self._legacy_button=make_secondary_button('启动此版本需要的管理员隧道')
        self._legacy_button.clicked.connect(self.action_start_tunnel);self._legacy_button.hide();self.add_widget(self._legacy_button)

        # StikDebug guidance card (for 26/27)
        self._stik_card, self._stik_layout = make_status_card()
        self._stik_text = make_label(
            "使用 JITserver 电脑直连，无需在手机安装 StikDebug。\n\n"
            "1. 保持 USB 连接并解锁 iPhone\n"
            "2. 软件自动下载和准备开发镜像\n"
            "3. 下一步选择 App，再执行匹配的 JIT 脚本\n\n"
            "App 必须支持当前 iOS 的 JIT 机制，普通可调试 App 不一定适用。",
            color=TEXT_PRIMARY, size=13)
        self._stik_layout.addWidget(self._stik_text)
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        for text,url in [('查看 JITserver 官方说明','https://github.com/CelloSerenity/JITserver')]:
            link=make_secondary_button(text);link.clicked.connect(lambda checked=False,u=url:QDesktopServices.openUrl(QUrl(u)));self._stik_layout.addWidget(link)
        self._stik_card.hide()
        self.add_widget(self._stik_card)

        # Mount status
        self._status_card, self._status_layout = make_status_card()
        self._status_text = make_label("尚未挂载", color=TEXT_SECONDARY)
        self._status_layout.addWidget(self._status_text)
        self.add_widget(self._status_card)

        self._btn = make_primary_button("自动准备开发环境（JITserver）")
        self._btn.clicked.connect(self.action_mount)
        self.add_widget(self._btn)
        self.add_stretch()

    def refresh(self) -> None:
        compat = self._state.compat_entry
        self._legacy_button.hide()
        ev = self._state.evidence(5)

        if compat:
            self._compat_card.show()
            if compat.method == CompatMethod.JITSERVER:
                self._stik_card.show()
                self._btn.show()
                self._compat_text.setText(
                    f"ℹ iOS {self._state.selected_device.ios_version if self._state.selected_device else ''}"
                    f" — {compat.notes}")
            elif compat.method == CompatMethod.UNSUPPORTED:
                self._stik_card.hide()
                self._btn.hide()
                self._compat_text.setText(
                    f"⚠ {compat.notes}\n版本范围：{compat.version_range}")
            else:
                self._stik_card.hide()
                self._btn.show()
                extra = ""
                if compat.needs_admin:
                    extra = "\n⚠ 此版本范围需要管理员隧道，请确认已正确配置。"
                self._compat_text.setText(
                    f"ℹ {compat.notes}{extra}")
        else:
            self._compat_card.hide()
            self._stik_card.hide()
            self._btn.show()

        if ev.status == StepStatus.OK:
            self._status_text.setText(f"✅ {ev.message}")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {SUCCESS};")
        elif ev.status == StepStatus.FAIL:
            self._status_text.setText(f"❌ {ev.message}")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {ERROR};")
        else:
            self._status_text.setText("尚未挂载")
            self._status_text.setStyleSheet(
                f"font-size: 14px; color: {TEXT_SECONDARY};")


# ── Step 6: Select App ──────────────────────────────────────────

class Step6App(StepPage):
    """Step 6: List apps, search, select for JIT."""

    action_list_apps = Signal()
    action_select_app = Signal(str)  # bundle_id

    def __init__(self, state: WizardState, parent=None):
        super().__init__(6, "选择 App", parent)
        self._state = state
        self.set_description(
            "获取设备上已安装的应用列表。"
            "「可调试」表示允许调试，应用本身仍须支持 JIT；"
            "「不可调试」或「未知」的应用不能直接用于授权。"
        )

        self._search = make_search_field("搜索应用名称或 Bundle ID…")
        self._search.textChanged.connect(self._on_search)
        self.add_widget(self._search)

        self._btn = make_primary_button("获取应用列表")
        self._btn.clicked.connect(self.action_list_apps)
        self.add_widget(self._btn)

        # App cards
        self._app_cards_layout = QVBoxLayout()
        self._app_cards_layout.setSpacing(6)
        self.add_layout(self._app_cards_layout)

        self._empty_label = make_label("尚未获取应用列表。", color=TEXT_SECONDARY, size=13)
        self._app_cards_layout.addWidget(self._empty_label)

        self.add_stretch()
        self._app_cards: list = []
        self._search_keys: list[tuple[str, str]] = []
        self._rendered_signature = None

    def _on_search(self, text: str) -> None:
        # Keep the widgets and their signal connections while typing.
        query = text.strip().casefold()
        found = False
        for card, (name, bundle) in zip(self._app_cards, self._search_keys):
            match = query in name or query in bundle
            card.setVisible(match)
            found |= match
        self._empty_label.setVisible(not found)
        if not found:
            self._empty_label.setText("没有匹配的应用。" if query else "尚未获取应用列表。")

    def refresh(self) -> None:
        apps = self._state.app_list
        sel = self._state.selected_app
        signature = (sel.bundle_id if sel else None,
                     tuple((a.bundle_id, a.display_name, a.version, a.debuggable) for a in apps))
        if signature == self._rendered_signature:
            return
        self._rendered_signature = signature
        for c in self._app_cards:
            c.setParent(None)
            c.deleteLater()
        self._app_cards.clear()
        self._search_keys.clear()

        for app in apps:
            card = make_card()
            card.setMinimumHeight(76)
            lay = QHBoxLayout(card)
            lay.setContentsMargins(14, 8, 14, 8)

            # Debuggable badge
            if app.debuggable == Debuggable.YES:
                badge = make_label("可调试", color=SUCCESS, size=12, bold=True)
            elif app.debuggable == Debuggable.NO:
                badge = make_label("不可调试", color=ERROR, size=12)
            else:
                badge = make_label("未知", color=WARNING, size=12)

            info = make_label(
                f"{app.display_name}\n{app.bundle_id}"
                + (f"  v{app.version}" if app.version else ""),
                size=13)

            lay.addWidget(badge)
            lay.addWidget(info, stretch=1)

            is_sel = sel and sel.bundle_id == app.bundle_id
            btn = make_secondary_button("已选 ✓" if is_sel else "选择")
            btn.setEnabled(not is_sel and app.debuggable == Debuggable.YES)
            btn.clicked.connect(
                lambda checked, b=app.bundle_id: self.action_select_app.emit(b))
            lay.addWidget(btn)

            self._app_cards_layout.addWidget(card)
            self._app_cards.append(card)
            self._search_keys.append((app.display_name.casefold(), app.bundle_id.casefold()))

        self._on_search(self._search.text())


# ── Step 7: Execute JIT ─────────────────────────────────────────

class Step7Execute(StepPage):
    """Step 7: Execute JIT for the selected app."""

    action_execute = Signal()

    def __init__(self, state: WizardState, parent=None):
        super().__init__(7, "执行", parent)
        self._state = state
        self.set_description(
            "对选中的应用执行 JIT 调试授权。"
            "授权完成后，需要在目标 App 中确认 JIT 功能正常。"
        )

        # App info
        self._app_info = make_label("", color=TEXT_SECONDARY, size=13)
        self.add_widget(self._app_info)
        self._script_choice=QComboBox()
        self._script_choice.setStyleSheet('QComboBox {color:#1d1d1f;background:#ffffff;border:1px solid #d2d2d7;border-radius:8px;padding:8px;} QComboBox QAbstractItemView {color:#1d1d1f;background:#ffffff;selection-background-color:#007aff;selection-color:#ffffff;}')
        for title,value in [('自动匹配 JITserver 脚本（推荐）','auto'),('Universal：App 已适配通用脚本','universal'),('Legacy：UTM / DolphiniOS 等','legacy'),('Geode 专用脚本','geode'),('maciOS 专用脚本','macios')]:self._script_choice.addItem(title,value)
        self.add_widget(self._script_choice)
        self._script_app=''
        self.add_widget(make_label('首次执行会启动所选 App。手动脚本仅适用于已确认兼容的 App；执行成功后仍需在 App 内验证。',size=12,color=TEXT_SECONDARY))

        self._status_card, self._status_layout = make_status_card()
        self._status_text = make_label("尚未执行", color=TEXT_SECONDARY)
        self._status_layout.addWidget(self._status_text)
        self.add_widget(self._status_card)

        self._btn = make_primary_button("执行 JIT")
        self._btn.clicked.connect(self.action_execute)
        self.add_widget(self._btn)

        # Note about hardware verification
        self._note = make_label(
            "请在目标 App 中查看 JIT 指示或实际运行效果。"
            "本工具检查调试授权结果，不会把它当作 App 内实际运行已验证。",
            color=WARNING, size=12)
        self.add_widget(self._note)
        self.add_stretch()

    def refresh(self) -> None:
        app = self._state.selected_app
        app_id=app.bundle_id if app else ''
        if app_id!=self._script_app:self._script_choice.setCurrentIndex(0);self._script_app=app_id
        if app:
            self._app_info.setText(
                f"目标应用：{app.display_name} ({app.bundle_id})")
        else:
            self._app_info.setText("未选择应用")

        ev = self._state.evidence(7)
        if ev.status == StepStatus.OK:
            self._status_text.setText(
                f"✅ {ev.message}\n"
                "请在目标 App 中确认 JIT 功能。"
                "关闭或重启 App 后可能需要重新授权。")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {SUCCESS};")
        elif ev.status == StepStatus.FAIL:
            self._status_text.setText(f"❌ {ev.message}")
            self._status_text.setStyleSheet(f"font-size: 14px; color: {ERROR};")
        else:
            self._status_text.setText("尚未执行")
            self._status_text.setStyleSheet(
                f"font-size: 14px; color: {TEXT_SECONDARY};")


# ── Step 8: Result & Reuse ──────────────────────────────────────

class Step8Result(StepPage):
    """Step 8: Summary, retry, export diagnostics."""

    action_restart = Signal()
    action_export = Signal()

    def __init__(self, state: WizardState, parent=None):
        super().__init__(8, "结果与复用", parent)
        self._state = state
        self.set_description(
            "查看本次操作结果。成功仅对当前 App 进程有效，"
            "关闭 App 或重启设备后可能需要重新授权。"
        )

        self._summary_card, self._summary_layout = make_status_card()
        self._summary_text = make_label("暂无结果", color=TEXT_SECONDARY)
        self._summary_layout.addWidget(self._summary_text)
        self.add_widget(self._summary_card)

        btn_row = QHBoxLayout()
        self._btn_restart = make_secondary_button("重新开始")
        self._btn_restart.clicked.connect(self.action_restart)
        btn_row.addWidget(self._btn_restart)

        self._btn_export = make_secondary_button("导出脱敏诊断")
        self._btn_export.clicked.connect(self.action_export)
        btn_row.addWidget(self._btn_export)

        self.add_layout(btn_row)
        self.add_stretch()

    def refresh(self) -> None:
        ev = self._state.evidence(7)
        dev = self._state.selected_device
        app = self._state.selected_app

        lines = []
        if dev:
            lines.append(f"设备：{dev.name} (iOS {dev.ios_version})")
        if app:
            lines.append(f"应用：{app.display_name} ({app.bundle_id})")

        if ev.data.get('external_flow'):
            lines.append('状态：'+('你已在手机中确认 JIT 生效（用户确认，未自动验证）。' if ev.data.get('user_confirmed') else '已展示手机操作指引，结果仍待验证。'))
        elif ev.status == StepStatus.OK:
            lines.append(f"状态：✅ {ev.message}")
            lines.append("注意：成功仅限本次 App 进程，关闭或重启可能失效。")
        elif ev.status == StepStatus.FAIL:
            lines.append(f"状态：❌ {ev.message}")
        else:
            lines.append("状态：尚未执行 JIT")

        if self._state.is_demo:lines.insert(0,"演示结果 · 未操作任何真实设备")
        self._summary_text.setText("\n".join(lines) if lines else "暂无结果")
