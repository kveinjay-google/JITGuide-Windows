"""Evidence-driven automatic preparation; never selects an app or executes JIT."""
from PySide6.QtCore import QObject,QTimer
from jitguide.compat import CompatMethod
from jitguide.models import StepStatus

class AutoFlow(QObject):
    def __init__(self,window,enabled=True):
        super().__init__(window);self.window=window;self.state=window._state;self.controller=window._controller
        self.enabled=enabled;self.active=enabled;self.closed=False;self.attempted=set();self.scanned=False;self.blocked=0;self.device_context=None
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.drive)
        self.poller=QTimer(self);self.poller.setInterval(5000);self.poller.timeout.connect(self.poll);self.poller.start()
        self.controller.state_changed.connect(self.queue)
    def queue(self):
        if self.active and not self.closed and not self.timer.isActive():self.timer.start(0)
    def start(self):
        if self.closed:return
        self.window._automatic=True;self.window._flow_pause.show()
        self.enabled=True;self.active=True;self.attempted.clear();self.scanned=self.state.step_passed(2);self.blocked=0;self.queue()
    def pause(self):
        self.active=False;self.timer.stop();self.window._flow_status.setText('自动检测已暂停，可查看已完成步骤');self.window._flow_resume.show()
    def close(self):self.closed=True;self.active=False;self.timer.stop();self.poller.stop()
    def goto(self,step):
        while self.state.current_step<step and self.state.can_advance():self.state.advance()
        self.window._navigate_to_step(step)
    def wait(self,step,message):
        self.blocked=step;self.window._flow_status.setText(message);self.window._show_guidance(step)
    def once(self,key,action):
        if key in self.attempted:return False
        self.attempted.add(key);self.window._flow_error.hide();action();return True
    def drive(self):
        if self.closed or not self.active or self.state.busy:return
        s=self.state;w=self.window;self.blocked=0;w._flow_resume.hide();w._guidance.hide()
        step=next((n for n in range(1,6) if not s.step_passed(n)),6)
        context=(s.selected_device.udid,s.selected_device.ios_version) if s.selected_device else None
        if context!=self.device_context:
            self.attempted.clear()
            if self.device_context is not None and context is None:self.scanned=False
            self.device_context=context
        self.goto(step);generation=context
        if step==1:
            if not self.once(('env',generation),self.controller.do_ping):self.wait(1,'电脑环境需要处理，完成后自动复查')
        elif step==2:
            if not self.scanned:
                self.scanned=True;self.controller.do_detect_devices();return
            devices=s.device_list
            if not devices:self.wait(2,'等待连接设备，每 5 秒自动扫描');return
            if not s.selected_device:
                if len(devices)!=1:self.wait(2,'发现多台设备，请选择需要使用的一台');return
                self.once(('select',devices[0]['udid']),lambda:w._on_select_device(devices[0]['udid']));return
            if not self.once(('info',generation),lambda:self.controller.do_get_device_info(s.selected_device.udid)):self.wait(2,'设备信息读取失败，请保持解锁后重试')
        elif step in (3,4,5):
            compat=s.compat_entry
            if step==5 and compat and compat.method==CompatMethod.UNSUPPORTED:self.wait(5,'当前系统尚无已验证的自动授权路径');return
            action={3:w._on_pair,4:w._on_check_developer_mode,5:w._on_mount}[step]
            if step==3:w._show_guidance(3)
            if not self.once((step,generation),action):self.wait(step,{3:'等待在 iPhone 上完成信任',4:'等待开启开发者模式，每 5 秒自动复查',5:'开发环境准备未完成，请按指引处理后重试'}[step])
        else:
            if s.step_passed(7):self.goto(8);w._flow_status.setText('电脑端授权检查完成，请在目标 App 确认效果');return
            if s.step_passed(6):
                self.goto(7)
                if s.evidence(7).status==StepStatus.FAIL:self.wait(7,'目标 App 授权未完成，请按指引处理')
                else:w._flow_status.setText('准备完成，请确认脚本后点击“执行 JIT”')
                return
            self.goto(6)
            if self.once(('apps',generation),w._on_list_apps):return
            self.wait(6,'准备已自动完成，请选择目标 App')
    def poll(self):
        if not self.active or self.closed or self.state.busy:return
        if self.blocked==2:
            self.attempted={key for key in self.attempted if key[0]!='info'}
            self.scanned=False;self.queue()
        elif self.blocked==1:self.controller.do_ping()
        elif self.blocked==3 and self.state.selected_device:self.controller.do_pair(self.state.selected_device.udid,check_only=True)
        elif self.blocked==4 and self.state.selected_device:self.window._on_check_developer_mode()

GUIDES={
1:('检查电脑环境',['连接网络，等待 Apple 官方组件安装；Windows 弹出权限提示时请手动确认。','安装失败可点击本页官方商店入口；安装后软件会自动复测，已安装的驱动不会重复替换。'],['联网','安装组件','重新检测']),
2:('连接并解锁 iPhone',['用支持数据传输的 USB 线连接电脑，保持 iPhone 屏幕解锁。','若只充电而未识别，请换一根数据线或换电脑 USB 口；弹出“信任此电脑”时选择信任。','软件每 5 秒自动扫描；若连接多台设备，请在下方选择一台。'],['USB 数据线','解锁屏幕','信任电脑']),
3:('在 iPhone 上完成信任',['保持屏幕解锁，查看手机上的“信任此电脑？”提示，点击“信任”并在手机上输入锁屏密码。','没有弹窗时先解锁并重新插拔 USB；已信任的设备会直接通过，不一定再次弹窗。','首次配对最多等待 30 秒；超时后软件只检查信任是否完成，不会反复创建配对。'],['解锁屏幕','点击信任','输入手机密码']),
4:('开启开发者模式',['在 iPhone 打开“设置”，进入“隐私与安全”，向下找到“开发者模式”。','打开开关，按提示重启手机；重启后解锁，再确认“开启”并输入手机密码。','重连 USB 并保持解锁，软件会自动复查。没有此开关时请先安装开发签名 App，按 Apple 的设备开发流程开启。'],['设置','隐私与安全','开发者模式']),
5:('准备开发环境',['保持 USB 稳定连接并解锁手机，联网下载开发镜像；首次下载可能较久。','下载或挂载失败时检查网络和剩余磁盘空间，再点击“重新检测并继续”；不要在下载期间拔线。','未知系统版本会停在此处说明限制，不会套用不兼容的授权方法。'],['保持连接','准备镜像','再次检测']),
6:('选择需要 JIT 的 App',['电脑准备工作已完成。请在下方选择需要运行 JIT 的应用；软件不会替你随意选择。','只列出已确认调试权限的 App。没有目标应用时，先在手机安装支持当前系统 JIT 的开发签名版本，再刷新列表。'],['确认应用','选择目标','检查脚本']),
7:('检查目标 App 与脚本',['先查看上方实际错误原因。具有调试权限并不代表 App 已实现当前系统需要的 JIT 接口。','自动匹配不到脚本时，请查看目标 App 开发者说明和 JITserver 支持列表，确认兼容后再手动选择脚本，不要随机尝试。','保持手机解锁及 USB 连接；若 App 本身不需要 JIT，可直接运行，无需进行此项授权。'],['查看原因','确认兼容','匹配脚本']),
}
