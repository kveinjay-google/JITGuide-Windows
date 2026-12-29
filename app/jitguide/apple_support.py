"""Read-only Apple component checks; phone presence is a separate condition."""
import os, platform
from pathlib import Path
import psutil

def driver_files_present():
    root=Path(os.environ.get('SystemRoot','C:/Windows'))
    if any((root/'System32/drivers'/name).is_file() for name in ('usbaapl64.sys','usbaapl.sys')):return True
    try:return any((root/'System32/DriverStore/FileRepository').glob('usbaapl*.inf_*'))
    except OSError:return False

def service_snapshot():
    try:return True,psutil.win_service_get('Apple Mobile Device Service').as_dict().get('status','unknown')
    except (psutil.Error,OSError,AttributeError):return False,'missing'

def probe_apple_support():
    exists,status=service_snapshot();driver=driver_files_present()
    return {'driver_installed':driver,'service_exists':exists,'service_status':status,
            'needs_install':not driver or not exists,
            'needs_start':driver and exists and status!='running',
            'architecture_supported':platform.machine().lower() in ('amd64','x86_64')}
