"""Explicit, local-only pairing export; credentials never travel in diagnostic IPC."""
import os,plistlib,uuid
from pathlib import Path

def write_private_pairing(path,record):
 import win32api,win32security,win32con,win32file,pywintypes,ntsecuritycon
 target=Path(path)
 if target.suffix.lower()!='.mobiledevicepairing':raise ValueError('请选择 .mobiledevicepairing 文件。')
 if not target.parent.is_dir():raise ValueError('保存目录不存在。')
 token=win32security.OpenProcessToken(win32api.GetCurrentProcess(),win32con.TOKEN_QUERY)
 try:sid=win32security.GetTokenInformation(token,win32security.TokenUser)[0]
 finally:token.Close()
 dacl=win32security.ACL();dacl.AddAccessAllowedAce(win32security.ACL_REVISION,ntsecuritycon.FILE_ALL_ACCESS,sid)
 dacl.AddAccessAllowedAce(win32security.ACL_REVISION,ntsecuritycon.FILE_ALL_ACCESS,win32security.CreateWellKnownSid(win32security.WinLocalSystemSid))
 sd=win32security.SECURITY_DESCRIPTOR();sd.SetSecurityDescriptorDacl(1,dacl,0);sd.SetSecurityDescriptorControl(win32security.SE_DACL_PROTECTED,win32security.SE_DACL_PROTECTED)
 sa=pywintypes.SECURITY_ATTRIBUTES();sa.SECURITY_DESCRIPTOR=sd
 temp=target.with_name('.jitguide-'+uuid.uuid4().hex+'.tmp')
 try:
  handle=win32file.CreateFile(str(temp),win32con.GENERIC_WRITE,0,sa,win32con.CREATE_NEW,win32con.FILE_ATTRIBUTE_NORMAL,None)
  try:win32file.WriteFile(handle,plistlib.dumps(record,fmt=plistlib.FMT_XML))
  finally:handle.Close()
  os.replace(temp,target)
 finally:
  if temp.exists():temp.unlink()
 return str(target)

async def export_pairing(udid,output_path=''):
 if not udid or not output_path:raise ValueError('请先选择设备和保存位置。')
 from pymobiledevice3.lockdown import create_using_usbmux
 async with await create_using_usbmux(serial=udid,autopair=False) as lockdown:
  if not lockdown.paired:raise ValueError('请先在手机上信任此电脑并完成配对。')
  if not lockdown.pair_record:raise ValueError('没有可导出的配对记录。')
  path=write_private_pairing(output_path,lockdown.pair_record)
 return {'exported':True,'output_path':path}
