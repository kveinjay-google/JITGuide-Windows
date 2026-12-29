"""User-requested elevated tunnel helper. Child and helper exit with the owning GUI."""
import os,sys,time,subprocess
from pathlib import Path

def main():
 import psutil
 parent=psutil.Process(int(sys.argv[1]));created=parent.create_time()
 root=Path(__file__).resolve().parents[2];data=root/'data'
 for k,folder in {'HOME':'home','USERPROFILE':'home','TEMP':'temp','TMP':'temp','APPDATA':'appdata','LOCALAPPDATA':'localappdata'}.items():
  path=data/folder;path.mkdir(parents=True,exist_ok=True);os.environ[k]=str(path)
 print('JIT 轻启：管理员隧道正在运行。完成后可关闭此窗口；关闭主界面也会自动结束。',flush=True)
 process=subprocess.Popen([sys.executable,'-m','pymobiledevice3','remote','tunneld','--host','127.0.0.1','--port','49151'],cwd=str(root/'app'))
 try:
  while process.poll() is None:
   try:
    if not parent.is_running() or parent.create_time()!=created:break
   except psutil.Error:break
   time.sleep(.5)
 finally:
  if process.poll() is None:
   subprocess.run(['taskkill.exe','/PID',str(process.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
if __name__=='__main__':main()
