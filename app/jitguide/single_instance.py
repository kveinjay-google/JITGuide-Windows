"""Windows single-instance lock, independent of named-pipe reuse semantics."""
import ctypes,os
from ctypes import wintypes
_handle=None

def acquire():
 global _handle
 if os.name!='nt':return True
 kernel=ctypes.WinDLL('kernel32',use_last_error=True)
 kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR];kernel.CreateMutexW.restype=wintypes.HANDLE
 ctypes.set_last_error(0);handle=kernel.CreateMutexW(None,False,'Local\\JITGuide.Desktop.SingleInstance.v1')
 if not handle:raise ctypes.WinError(ctypes.get_last_error())
 if ctypes.get_last_error()==183:
  kernel.CloseHandle.argtypes=[wintypes.HANDLE];kernel.CloseHandle(handle);return False
 _handle=handle;return True
