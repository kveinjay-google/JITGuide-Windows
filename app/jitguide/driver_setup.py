"""Official Windows package-manager installation, with post-install verification by the GUI."""
import os,re,shutil
from pathlib import Path
from PySide6.QtCore import QObject,QProcess,QProcessEnvironment,QTimer,Signal

APPLE_DEVICES_ID='9NP83LWLPZ9K'
ROOT=Path(__file__).resolve().parents[2]

def install_command(winget):
    return [winget,'install','--id',APPLE_DEVICES_ID,'--source','msstore','--exact',
            '--accept-source-agreements','--accept-package-agreements','--silent','--disable-interactivity',
            '--log',str(ROOT/'data/logs/apple-install.log')]

class DriverSetup(QObject):
    progress=Signal(str)
    finished=Signal(bool,str)
    def __init__(self,parent=None):
        super().__init__(parent);self.process=QProcess(self);self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.readyReadStandardOutput.connect(self._read);self.process.finished.connect(self._done)
        self.process.errorOccurred.connect(self._error);self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self._timeout)
        self._kill_timer = QTimer(self)
        self._kill_timer.setSingleShot(True)
        self._kill_timer.timeout.connect(self._kill_cancelled)
        self.active=False;self.cancelled=False;self.mode='';self.tail=''
    def start(self,mode='install'):
        if self.active:return
        # The cancelled process may still be exiting. Never reuse it in that window.
        if self.process.state() != QProcess.NotRunning:
            self.finished.emit(False, '上一次操作正在退出，请稍后重试。')
            return
        self._kill_timer.stop()
        self.cancelled=False;self.mode=mode;self.tail=''
        if mode=='start':command=[str(Path(os.environ.get('SystemRoot','C:/Windows'))/'System32/sc.exe'),'start','Apple Mobile Device Service']
        else:
            winget=shutil.which('winget.exe')
            if not winget:self.finished.emit(False,'此电脑缺少 Windows 安装管理器。请点击“获取 Apple Devices（Microsoft 商店）”使用官方安装窗口。');return
            command=install_command(winget)
        (ROOT/'data/logs').mkdir(parents=True,exist_ok=True);(ROOT/'downloads/apple').mkdir(parents=True,exist_ok=True)
        env=QProcessEnvironment.systemEnvironment();env.insert('TEMP',str(ROOT/'downloads/apple'));env.insert('TMP',str(ROOT/'downloads/apple'))
        self.process.setProcessEnvironment(env);self.process.setProgram(command[0]);self.process.setArguments(command[1:])
        self.active=True;self.progress.emit('正在从 Microsoft 商店下载并安装 Apple 官方组件，请在 Windows 提示时确认权限。' if mode=='install' else '正在启动 Apple 设备服务…')
        self.timer.start(30*60*1000 if mode=='install' else 30000);self.process.start()
    def _read(self):
        text=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace')
        text=re.sub(r'\x1b\[[0-9;?]*[A-Za-z]','',text);self.tail=(self.tail+text)[-2000:]
        lines=[x.strip() for x in text.replace('\r','\n').splitlines() if x.strip()]
        if lines:self.progress.emit(lines[-1][:240])
    def _done(self,code,status):
        self._kill_timer.stop()
        if not self.active:return
        self.active=False;self.timer.stop()
        if self.cancelled:return
        ok=code==0
        msg='安装程序已结束，正在重新检测驱动与服务。' if ok else ('启动服务失败。请在 Windows 服务中启动 Apple Mobile Device Service，或以管理员身份重新打开本软件后重试。' if self.mode=='start' else '官方安装未完成。可能是商店网络、系统策略、权限或用户取消；请重试或打开 Microsoft 商店安装。')
        self.finished.emit(ok,msg)
    def _error(self,error):
        if self.process.state()==QProcess.NotRunning and self.active:
            self.active=False;self.timer.stop();self.finished.emit(False,'安装管理器未能启动：'+self.process.errorString())
    def cancel(self):
        if not self.active:return
        self.cancelled=True;self.active=False;self.timer.stop()
        if self.process.state() != QProcess.NotRunning:
            self._kill_timer.start(1500)
            self.process.terminate()
        self.finished.emit(False,'已停止等待；Windows 系统安装可能仍在继续。稍后可重新检测，不会把取消当作安装成功。')
    def _kill_cancelled(self):
        if self.cancelled and self.process.state() != QProcess.NotRunning:
            self.process.kill()
    def _timeout(self):
        self.cancel()
    def close(self):
        if self.active:self.cancel()
        self._kill_timer.stop()
        if self.process.state()!=QProcess.NotRunning:
            self.process.terminate()
            if not self.process.waitForFinished(1000):self.process.kill();self.process.waitForFinished(1000)
