"""Worker subprocess: handles async pymobiledevice3 operations.

Reads JSON commands from stdin (one per line), writes JSON responses to stdout.
Uses importlib.metadata for version, async APIs per pymobiledevice3 11.70.0.
All device operations carry the selected UDID except detect_devices/ping.
"""
from __future__ import annotations

import asyncio
import json
import sys
import traceback
from importlib.metadata import version as pkg_version
from typing import Any, Dict, Optional

from jitguide.diagnostics import redact_string
from jitguide.errors import ErrorCode


def log(msg: str) -> None:
    print(f"[worker] {redact_string(msg)}", file=sys.stderr, flush=True)


def send_response(request_id: str, command: str, status: str = "success",
                  message: str = "", data: Optional[Dict] = None,
                  error_code: str = "") -> None:
    resp = {
        "request_id": request_id,
        "command": command,
        "status": status,
        "message": message,
        "data": data or {},
        "error_code": error_code,
    }
    print(json.dumps(resp, ensure_ascii=False, default=str), flush=True)


def get_pmd3_version() -> str:
    try:
        return pkg_version("pymobiledevice3")
    except Exception:
        return "unknown"


async def detect_devices() -> Dict[str, Any]:
    """Detect connected iOS devices. No UDID required. USB only."""
    from pymobiledevice3.usbmux import list_devices
    devices = await list_devices()
    result = []
    for dev in devices:
        conn_type = getattr(dev, "connection_type", "")
        if conn_type and conn_type != "USB":
            continue  # USB only per design
        result.append({
            "udid": getattr(dev, "serial", str(dev)),
            "connection_type": conn_type or "Unknown",
            "address": getattr(dev, "address", ""),
            "port": getattr(dev, "port", 0),
        })
    return {"devices": result, "count": len(result)}


async def get_device_info(udid: str) -> Dict[str, Any]:
    from pymobiledevice3.lockdown import create_using_usbmux
    async with await create_using_usbmux(serial=udid, autopair=False) as lockdown:
        vals = lockdown.all_values
        return {
            "udid": udid,
            "name": vals.get("DeviceName") or "",
            "product_type": vals.get("ProductType") or "",
            "ios_version": vals.get("ProductVersion") or "",
            "model": vals.get("ModelName") or "",
        }


async def pair_device(udid: str, check_only: bool=False) -> Dict[str, Any]:
    from pymobiledevice3.lockdown import create_using_usbmux
    async with await create_using_usbmux(serial=udid, autopair=False) as lockdown:
        # The factory already validates existing records and starts a session,
        # even with autopair=False. Never send StartSession twice.
        if not lockdown.paired:
            if check_only:return {'error':'等待在 iPhone 上完成信任并解锁。','code':ErrorCode.PAIR_FAILED}
            await lockdown.pair(timeout=30)
            valid = await lockdown.validate_pairing()
        else:
            valid = True
        if not valid:
            return {"error": "pairing validation failed", "code": ErrorCode.PAIR_FAILED}
        vals = lockdown.all_values
        return {
            "paired": True,
            "info": {
                "udid": udid,
                "name": vals.get("DeviceName") or "",
                "product_type": vals.get("ProductType") or "",
                "ios_version": vals.get("ProductVersion") or "",
            },
        }


async def check_developer_mode(udid: str) -> Dict[str, Any]:
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.services.mobile_image_mounter import MobileImageMounterService
    async with await create_using_usbmux(serial=udid, autopair=False) as lockdown:
        # iOS <16 has no developer mode toggle
        ios_ver = lockdown.all_values.get("ProductVersion", "0")
        try:
            major = int(ios_ver.split(".")[0])
        except (ValueError, IndexError):
            major = 0
        if major < 16:
            return {"developer_mode": "not_applicable", "ios_version": ios_ver}
        async with MobileImageMounterService(lockdown) as mounter:
            try:
                enabled = await mounter.query_developer_mode_status()
                state = "enabled" if enabled else "disabled"
            except Exception:
                state = "unknown"
        return {"developer_mode": state, "ios_version": ios_ver}


async def list_apps(udid: str) -> Dict[str, Any]:
    from jitguide.jitserver_engine import request
    info=await get_device_info(udid)
    if int(info['ios_version'].split('.')[0])>=17:return await request('apps',udid)
    return await legacy_list_apps(udid)


async def legacy_list_apps(udid: str) -> Dict[str, Any]:
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.services.installation_proxy import InstallationProxyService
    async with await create_using_usbmux(serial=udid, autopair=False) as lockdown:
        async with InstallationProxyService(lockdown) as proxy:
            apps_dict = await proxy.get_apps()
            apps = []
            for bundle_id, info in apps_dict.items():
                display = info.get("CFBundleDisplayName") or info.get("CFBundleName") or bundle_id
                version = info.get("CFBundleShortVersionString") or ""
                ents = info.get("Entitlements") or {}
                gta = ents.get("get-task-allow")
                if gta is True:
                    debuggable = "yes"
                elif gta is False:
                    debuggable = "no"
                else:
                    debuggable = "unknown"
                apps.append({
                    "bundle_id": bundle_id,
                    "display_name": str(display),
                    "version": str(version),
                    "debuggable": debuggable,
                })
            return {"apps": apps, "count": len(apps)}


async def mount_developer_image(udid: str) -> Dict[str, Any]:
    from jitguide.jitserver_engine import request
    info=await get_device_info(udid)
    if int(info['ios_version'].split('.')[0])<17:return await legacy_mount_developer_image(udid)
    return await request('prepare',udid)


async def legacy_mount_developer_image(udid: str) -> Dict[str, Any]:
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.services.mobile_image_mounter import auto_mount
    from pymobiledevice3.exceptions import AlreadyMountedError
    async with await create_using_usbmux(serial=udid, autopair=False) as lockdown:
        try:
            await auto_mount(lockdown)
            return {"mounted": True}
        except AlreadyMountedError:
            return {"mounted": True, "already_mounted": True}
        except Exception as e:
            return {"error": str(e), "code": ErrorCode.TUNNEL_FAILED}


async def execute_jit(udid: str,bundle_id: str='',script: str='auto'):
    from jitguide.jitserver_engine import request
    info=await get_device_info(udid)
    if int(info['ios_version'].split('.')[0])<17:
        from jitguide.device_jit import enable_for_app
        return await enable_for_app(udid,bundle_id)
    return await request('execute',udid,bundle_id=bundle_id,script=script)


# Commands that do NOT require a UDID
NO_UDID_COMMANDS = {"ping", "detect_devices", "cancel", "shutdown"}


async def handle_command(cmd: Dict[str, Any]) -> Dict[str, Any]:
    command = cmd.get("command", "")
    udid = cmd.get("udid", "")
    params = cmd.get("params", {})
    request_id = cmd.get("request_id", "")

    log(f"Handling: {command} rid={request_id}")

    if command == "ping":
        from jitguide.apple_support import probe_apple_support
        support=probe_apple_support();data={'pmd3_version':get_pmd3_version(),'apple_support':support}
        if data['pmd3_version']=='unknown':return {'status':'fail','message':'设备支持组件未安装，请修复软件。','error_code':ErrorCode.PYTHON_DEPENDENCY_MISSING,'data':data}
        if support['needs_install']:return {'status':'fail','message':'缺少 Apple 驱动或设备服务，将引导安装官方组件。','error_code':ErrorCode.MISSING_DRIVER,'data':data}
        if support['needs_start']:return {'status':'fail','message':'Apple 驱动已安装，设备服务需要启动。','error_code':ErrorCode.NO_AMDS,'data':data}
        from jitguide.jitserver_engine import request as engine_request
        try:data['jitserver_core']=await engine_request('version')
        except Exception as error:return {'status':'fail','message':'JITserver 核心不可用：'+str(error),'error_code':'engine_missing','data':data}
        try:
            result=await detect_devices();data.update(usb_service_available=True,device_count=result['count'])
            return {'status':'success','message':'pong','data':data}
        except Exception:
            return {'status':'fail','message':'Apple 驱动已安装，但设备服务暂时无法连接，请重新检测或修复。','error_code':ErrorCode.NO_USBMUX,'data':data}

    if command in ("cancel", "shutdown"):
        return {"status": "success", "message": command}

    if command == "detect_devices":
        try:
            result = await detect_devices()
            return {"status": "success", "message": "devices detected", "data": result}
        except Exception as e:
            return {"status": "fail", "message": str(e),
                    "error_code": ErrorCode.NO_USBMUX}

    # All other commands require UDID
    if not udid:
        return {"status": "fail", "message": "UDID required",
                "error_code": ErrorCode.NO_DEVICE}

    from jitguide.pairing_export import export_pairing
    handlers = {
        "export_pairing":lambda:export_pairing(udid,**params),
        "get_device_info": lambda: get_device_info(udid),
        "pair_device": lambda: pair_device(udid,**params),
        "check_developer_mode": lambda: check_developer_mode(udid),
        "list_apps": lambda: list_apps(udid),
        "mount_developer_image": lambda: mount_developer_image(udid),
        "execute_jit": lambda: execute_jit(udid, **params),
    }

    handler = handlers.get(command)
    if handler is None:
        return {"status": "fail", "message": f"Unknown command: {command}",
                "error_code": ErrorCode.UNKNOWN}

    try:
        result = await handler()
    except ImportError as e:
        return {"status": "fail", "message": f"Import error: {e}",
                "error_code": ErrorCode.PYTHON_DEPENDENCY_MISSING}
    except Exception as e:
        log(f"Error in {command}: {traceback.format_exc()}")
        name=type(e).__name__
        code=ErrorCode.DEVICE_DISCONNECTED if name in ('NoDeviceConnectedError','DeviceNotFoundError','ConnectionFailedError','ConnectionTerminatedError','ConnectionAbortedError','ConnectionResetError') else ErrorCode.PAIR_FAILED if name in ('NotPairedError','InvalidHostIDError','UserDeniedPairingError','PairingDialogResponsePendingError') else ErrorCode.UNKNOWN
        return {"status": "fail", "message": str(e), "error_code": code}

    if isinstance(result, dict) and "error" in result:
        return {"status": "fail", "message": result["error"],
                "error_code": result.get("code", ErrorCode.UNKNOWN)}

    return {"status": "success", "message": f"{command} completed", "data": result}


async def main_async() -> None:
    current=None
    async def respond(cmd):
        try:result=await handle_command(cmd)
        except asyncio.CancelledError:result={'status':'cancelled','message':'操作已取消','error_code':ErrorCode.JIT_CANCELLED}
        except Exception as error:result={'status':'fail','message':str(error),'error_code':ErrorCode.UNKNOWN}
        send_response(cmd.get('request_id',''),cmd.get('command',''),status=result.get('status','fail'),message=result.get('message',''),data=result.get('data'),error_code=result.get('error_code',''))
    async def cleanup():
        if current and not current.done():
            current.cancel()
            try:await asyncio.wait_for(current,2.0)
            except (asyncio.CancelledError,asyncio.TimeoutError):pass
    try:
        while True:
            line=await asyncio.to_thread(sys.stdin.readline)
            if not line:break
            try:cmd=json.loads(line)
            except (ValueError,TypeError,RecursionError):continue
            if not isinstance(cmd, dict) or not isinstance(cmd.get('command'), str):
                continue
            if cmd.get('command') in ('cancel','shutdown'):
                await cleanup()
                if cmd.get('command')=='shutdown':break
                continue
            if current and not current.done():
                send_response(cmd.get('request_id',''),cmd.get('command',''),'fail','上一步仍在执行，请等待。');continue
            current=asyncio.create_task(respond(cmd))
    finally:await cleanup()


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
