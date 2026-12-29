"""Desktop bootstrap. The installed app and its Python runtime stay on D:."""
import os,sys,subprocess,ctypes
from pathlib import Path

def main():
 root=Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent
 python=root/'venv/Scripts/pythonw.exe';app=root/'app'
 if not python.exists() or not (app/'jitguide/__main__.py').exists():
  ctypes.windll.user32.MessageBoxW(None,'程序组件缺失，请使用源码包中的安装说明修复。','JIT 轻启',16);return 1
 logs=root/'data/logs';logs.mkdir(parents=True,exist_ok=True);temp=root/'data/temp';temp.mkdir(parents=True,exist_ok=True)
 env=os.environ.copy();env.update(PYTHONPATH=str(app),PYTHONUTF8='1',TEMP=str(temp),TMP=str(temp),APPDATA=str(root/'data/appdata'),LOCALAPPDATA=str(root/'data/localappdata'))
 with (logs/'launch.log').open('ab') as log:subprocess.Popen([str(python),'-m','jitguide',*sys.argv[1:]],cwd=app,env=env,stdout=log,stderr=log,creationflags=0x08000000)
 return 0
if __name__=='__main__':sys.exit(main())
